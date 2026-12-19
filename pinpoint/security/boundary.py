"""The execution boundary: the one place that decides whether an action may run.

Every live execution path calls :func:`authorize` before a tool does anything:

* ``tools.dispatch`` (the v2 agent's tool loop),
* ``pinpoint.action.executor.Executor`` (the v3 pipeline and any future kernel),
* registration of recurring automation (``watch`` with ``kind=command``).

Design rules, in order of importance:

1. **Fail closed.** Any exception, missing component, unreadable stop file,
   unknown result or ambiguous answer is a denial. There is no code path where
   an error produces ``allowed=True``.
2. **The model has no authority here.** Inputs are the tool name, its
   parameters and state that only a human can change (profile, grants,
   emergency stop). Text the model writes about why something is fine is not
   an input.
3. **Consequential actions always ask.** Code execution, destructive or
   out-of-sandbox file writes, self-modification, messages to people, desktop
   control, network services and recurring automation need explicit human
   approval in every profile. A standing grant counts only when it is narrow
   (exact action or constrained parameters) and unexpired; blanket "you may
   always run_shell" grants are ignored for these categories. Self-modification
   can never be covered by a grant.
4. **Approval describes the real action**: the tool, its target, and what
   could happen if it goes wrong.
5. **Every decision is logged.** If the authorization record cannot be
   written, anything beyond a read-only action is denied.
"""

import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from pinpoint import paths

ALLOW = "ALLOW"
DENY = "DENY"

# ── Consequential categories ──────────────────────────────────────────────────

CODE_EXECUTION = "code_execution"
DESTRUCTIVE_FS = "destructive_filesystem"
OUTSIDE_SANDBOX_WRITE = "write_outside_sandbox"
SELF_MODIFICATION = "self_modification"
EXTERNAL_COMMS = "external_communication"
DESKTOP_CONTROL = "desktop_control"
NETWORK_SERVICE = "network_service"
PERSISTENT_AUTOMATION = "persistent_automation"
CREDENTIAL_ACCESS = "credential_access"
PACKAGE_INSTALL = "package_install"
UNKNOWN_TOOL = "unknown_tool"
SCREEN_CAPTURE = "screen_capture"

# What could go wrong — shown to the human in the approval prompt.
CONSEQUENCES: Dict[str, str] = {
    CODE_EXECUTION: ("Runs code with your user account's full permissions. It can read, "
                     "change or delete any file you can, and reach the network."),
    PACKAGE_INSTALL: ("Downloads and runs third-party code from a package index. "
                      "A malicious or typo-squatted package runs with your permissions."),
    DESTRUCTIVE_FS: "Permanently deletes data. This cannot be undone by PinPoint.",
    OUTSIDE_SANDBOX_WRITE: ("Writes outside PinPoint's output folder, which can overwrite "
                            "your own files or system configuration."),
    SELF_MODIFICATION: ("Changes PinPoint's own source code. A bad edit can break PinPoint "
                        "or weaken its own safeguards."),
    EXTERNAL_COMMS: ("Contacts a real person outside this computer. It cannot be unsent "
                     "and may cost money."),
    DESKTOP_CONTROL: ("Controls your keyboard or launches programs as if you did it. "
                      "Whatever window has focus receives the input."),
    NETWORK_SERVICE: ("Opens a network server that serves files from this computer. "
                      "Other devices on your network may be able to reach it."),
    PERSISTENT_AUTOMATION: ("Sets up a shell command that will run again and again in the "
                            "background without asking each time."),
    CREDENTIAL_ACCESS: ("Reads a file that looks like it holds passwords, keys or tokens. "
                        "Once read, its contents are in the model's context."),
    UNKNOWN_TOOL: ("PinPoint has no record of what this tool does, so its effects "
                   "cannot be predicted."),
    SCREEN_CAPTURE: ("Captures what is on your screen right now, including anything private "
                     "that is visible. take_screenshot/capture_screen save it to a file."),
}

# Screen tools: consequential unless CJ has turned on screen awareness with
# pixels (python scripts/pinpoint_screen.py enable --pixels).
_SCREEN_TOOLS = {"see_screen", "take_screenshot", "capture_screen"}

# Tool → category (unconditional).
_TOOL_CATEGORY: Dict[str, str] = {
    "run_shell": CODE_EXECUTION,
    "run_python": CODE_EXECUTION,
    "run_gui": CODE_EXECUTION,
    "run_tests": CODE_EXECUTION,
    "pip_install": PACKAGE_INSTALL,
    "delete_file": DESTRUCTIVE_FS,
    "modify_own_source": SELF_MODIFICATION,
    "send_message": EXTERNAL_COMMS,
    "send_email": EXTERNAL_COMMS,
    "make_call": EXTERNAL_COMMS,
    "type_text": DESKTOP_CONTROL,
    "press_key": DESKTOP_CONTROL,
    "open_app": DESKTOP_CONTROL,
    "start_server": NETWORK_SERVICE,
}

# Categories where a standing grant is never honoured.
_NEVER_GRANTABLE = {SELF_MODIFICATION}

# Tools that send data off this machine — checked for credential leakage.
_OUTBOUND_TOOLS = {"fetch_url", "search_web", "deep_research", "get_news", "open_url",
                   "send_message", "send_email", "make_call", "dictionary_lookup"}

_WRITE_TOOLS = {"write_file", "write_anywhere", "write_test", "delete_file",
                "modify_own_source", "capture_screen", "generate_art"}
_READ_TOOLS = {"read_file", "read_anywhere"}

# File paths that probably contain secrets.
_SENSITIVE_PATH = re.compile(
    r"(^|[\\/])(\.env(\.[\w-]+)?|\.netrc|\.pgpass|\.npmrc|\.pypirc|\.git-credentials|"
    r"credentials(\.json)?|secrets?\.(json|ya?ml|toml)|id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|"
    r"[\w.-]+\.(pem|key|p12|pfx|kdbx)|\.ssh[\\/].*|\.aws[\\/].*|\.gnupg[\\/].*|"
    r"Login Data|Cookies|key[34]\.db|logins\.json|pinpoint_permissions\.json)$",
    re.IGNORECASE)

# Strings that look like live credentials. Sending one off-machine is refused.
_SECRET_VALUE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|sk-ant-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{20,}|"
    r"AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|"
    r"xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)")

# Source-code extensions that make a file in the repository "PinPoint itself".
_SOURCE_EXT = {".py", ".html", ".js", ".bat", ".sh", ".ps1", ".json", ".toml", ".ini",
               ".cfg", ".txt", ".md"}


# ── Path context (set by tools.py so relative paths resolve the same way) ─────

_ctx_lock = threading.Lock()
_repo_root: str = paths.REPO_ROOT
_sandbox_roots: Callable[[], List[str]] = lambda: [paths.output_dir()]
_resolver: Optional[Callable[[str, str], str]] = None
_dev_mode: bool = False


def configure(*, repo_root: Optional[str] = None,
              sandbox_roots: Optional[Callable[[], List[str]]] = None,
              resolver: Optional[Callable[[str, str], str]] = None) -> None:
    """Tell the boundary where the code lives and where the agent may write freely."""
    global _repo_root, _sandbox_roots, _resolver
    with _ctx_lock:
        if repo_root:
            _repo_root = os.path.abspath(repo_root)
        if sandbox_roots is not None:
            _sandbox_roots = sandbox_roots
        if resolver is not None:
            _resolver = resolver


def set_dev_mode(flag: bool) -> None:
    """Self-modification is only ever *eligible* (still needs approval) in /dev."""
    global _dev_mode
    _dev_mode = bool(flag)


def dev_mode() -> bool:
    return _dev_mode


def _resolve(tool: str, raw: str) -> str:
    raw = os.path.expandvars(os.path.expanduser(str(raw)))
    if _resolver is not None:
        try:
            return os.path.realpath(_resolver(tool, raw))
        except Exception:
            pass
    if os.path.isabs(raw):
        return os.path.realpath(raw)
    roots = _sandbox_roots()
    return os.path.realpath(os.path.join(roots[0] if roots else _repo_root, raw))


def _within(path: str, root: str) -> bool:
    # normcase: Windows paths are case-insensitive, so C:\Users\CJ\PinPoint and
    # c:\users\cj\pinpoint must compare equal. (No-op on Linux/macOS.)
    try:
        path = os.path.normcase(os.path.realpath(path))
        root = os.path.normcase(os.path.realpath(root))
        return os.path.commonpath([path, root]) == root
    except ValueError:      # different drives on Windows
        return False


def _target_paths(tool: str, params: Dict[str, Any]) -> List[str]:
    out = []
    for key in ("filename", "path", "file", "target", "destination", "save_path",
                "output_file"):
        val = params.get(key)
        if val:
            out.append(_resolve(tool, val))
    return out


def _is_self_source(path: str) -> bool:
    """A file that is part of PinPoint itself (not something it produced)."""
    if not _within(path, _repo_root):
        return False
    for sandbox in _sandbox_roots():
        if _within(path, sandbox):
            return False
    rel = os.path.relpath(path, _repo_root).replace("\\", "/")
    if rel.startswith(".git/") or rel == ".git":
        return True
    ext = os.path.splitext(path)[1].lower()
    return ext in _SOURCE_EXT or ext == ""


def _in_sandbox(path: str) -> bool:
    return any(_within(path, root) for root in _sandbox_roots())


# ── Results ───────────────────────────────────────────────────────────────────

@dataclass
class Authorization:
    tool: str
    params: Dict[str, Any]
    verdict: str                      # ALLOW | DENY
    reason: str
    level: str = ""
    category: str = ""
    approval: str = "not_required"   # not_required | approved | denied | unavailable | ticket
    rule: str = ""
    target: str = ""
    consequences: str = ""
    fingerprint: str = ""

    @property
    def allowed(self) -> bool:
        return self.verdict == ALLOW

    def refusal(self) -> str:
        """Message returned to the model in place of the tool output."""
        return (f"BLOCKED BY AUTHORIZATION BOUNDARY: {self.tool} was not run — "
                f"{self.reason}. This decision is final for this action; choose a "
                f"different approach or ask CJ.")

    def to_dict(self) -> dict:
        return {"tool": self.tool, "verdict": self.verdict, "reason": self.reason,
                "level": self.level, "category": self.category,
                "approval": self.approval, "rule": self.rule, "target": self.target,
                "fingerprint": self.fingerprint}


def fingerprint(tool: str, params: Dict[str, Any]) -> str:
    """Stable identity of an exact action (tool + parameters)."""
    try:
        blob = json.dumps({"t": tool, "p": params}, sort_keys=True, default=str)
    except Exception:
        blob = f"{tool}|{params!r}"
    return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()[:32]


# ── One-shot tickets: an action approved by the Executor is not asked twice ──

_tickets: Dict[str, float] = {}
_tickets_lock = threading.Lock()
_TICKET_TTL = 120.0


def _issue_ticket(fp: str) -> None:
    with _tickets_lock:
        _tickets[fp] = time.monotonic() + _TICKET_TTL


def discard_ticket(fp: str) -> None:
    with _tickets_lock:
        _tickets.pop(fp, None)


def _consume_ticket(fp: str) -> bool:
    with _tickets_lock:
        now = time.monotonic()
        for k in [k for k, exp in _tickets.items() if exp < now]:
            _tickets.pop(k, None)
        exp = _tickets.pop(fp, None)
        return exp is not None and exp >= now


# ── Classification ────────────────────────────────────────────────────────────

def _strings(value: Any) -> List[str]:
    if isinstance(value, dict):
        out: List[str] = []
        for v in value.values():
            out.extend(_strings(v))
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            out.extend(_strings(v))
        return out
    return [str(value)] if value is not None else []


def classify(tool: str, params: Dict[str, Any]) -> Tuple[str, str]:
    """Return ``(category, target)``. Empty category means not consequential."""
    targets = _target_paths(tool, params)
    target = targets[0] if targets else ""

    if tool in _WRITE_TOOLS and any(_is_self_source(p) for p in targets):
        return SELF_MODIFICATION, target
    if tool == "modify_own_source":
        return SELF_MODIFICATION, str(params.get("filename", "")) or target

    if tool in _READ_TOOLS and any(_SENSITIVE_PATH.search(p.replace("\\", "/"))
                                   for p in targets):
        return CREDENTIAL_ACCESS, target

    if tool in _SCREEN_TOOLS:
        try:
            from pinpoint.perception import consent as _screen_consent
            standing = _screen_consent.load().allows_pixels() and tool == "see_screen"
        except Exception:
            standing = False
        if not standing:
            return SCREEN_CAPTURE, tool

    if tool == "watch" and str(params.get("kind", "")).strip().lower() == "command":
        return PERSISTENT_AUTOMATION, str(params.get("target", ""))

    if tool == "open_url":
        url = str(params.get("url", "")).strip().lower()
        if url and not url.startswith(("http://", "https://")):
            return CODE_EXECUTION, url   # file:, custom protocol handlers, etc.

    if tool in _TOOL_CATEGORY:
        cat = _TOOL_CATEGORY[tool]
        if tool == "run_shell":
            target = str(params.get("command", ""))
        elif tool in ("send_message", "send_email", "make_call"):
            target = str(params.get("to", ""))
        elif tool == "pip_install":
            target = str(params.get("package", ""))
        elif tool in ("open_app",):
            target = str(params.get("name", ""))
        elif tool in ("type_text",):
            target = str(params.get("text", ""))[:120]
        elif tool == "press_key":
            target = str(params.get("key", params.get("keys", "")))
        elif tool == "start_server":
            target = f"port {params.get('port', 8080)}"
        return cat, target

    if tool in ("write_file", "write_anywhere", "write_test", "capture_screen",
                "generate_art"):
        if targets and not all(_in_sandbox(p) for p in targets):
            return OUTSIDE_SANDBOX_WRITE, target

    # A tool the registry has never heard of has unknown effects.
    from pinpoint.tools import registry
    if registry.get(tool) is None:
        return UNKNOWN_TOOL, tool

    return "", target


def _credential_leak(tool: str, params: Dict[str, Any]) -> bool:
    if tool not in _OUTBOUND_TOOLS:
        return False
    return any(_SECRET_VALUE.search(s) for s in _strings(params))


# ── Logging ───────────────────────────────────────────────────────────────────

def _log(auth: Authorization, caller: str, goal: str) -> bool:
    """Write the decision to the structured audit log. False if it could not be written."""
    try:
        from pinpoint.security import audit
        entry = audit.record("authorization", tool=auth.tool, params=auth.params,
                             goal=goal, permission=auth.level, approval=auth.approval,
                             error="" if auth.allowed else auth.reason,
                             extra={"verdict": auth.verdict, "rule": auth.rule,
                                    "category": auth.category, "caller": caller,
                                    "target": str(auth.target)[:200],
                                    "fingerprint": auth.fingerprint})
        return bool(entry) and not entry.get("_write_failed", False)
    except Exception:
        return False


# ── The decision ──────────────────────────────────────────────────────────────

def _stop_engaged() -> Tuple[bool, str]:
    """Emergency stop, read strictly: an unreadable stop file counts as engaged."""
    try:
        from pinpoint.security import emergency_stop
        if emergency_stop.is_engaged_strict():
            return True, str(emergency_stop.status().get("reason", "") or "engaged")
        return False, ""
    except Exception as exc:
        return True, f"emergency-stop state could not be read ({type(exc).__name__})"


def _narrow_grant(tool: str, params: Dict[str, Any], fp: str) -> Optional[str]:
    """A standing grant that covers *exactly this* consequential action, if any."""
    from pinpoint.security import permissions
    for grant in permissions.matching_grants(tool):
        if not grant.get("_narrow"):
            continue
        if permissions.grant_matches(grant, params, fp):
            return grant.get("note") or "narrow standing grant"
    return None


def _decide(tool: str, params: Dict[str, Any], *, goal: str,
            ask: bool) -> Authorization:
    from pinpoint.security import approval, permissions

    tool = permissions._canonical(tool)
    fp = fingerprint(tool, params)

    def deny(reason: str, rule: str, **kw) -> Authorization:
        return Authorization(tool, params, DENY, reason, rule=rule, fingerprint=fp, **kw)

    # 1. Emergency stop — nothing runs.
    engaged, why = _stop_engaged()
    if engaged:
        return deny(f"the emergency stop is engaged ({why}). Nothing runs until CJ clears it",
                    "emergency_stop")

    # 2. Category and target, computed from the action itself.
    category, target = classify(tool, params)
    consequences = CONSEQUENCES.get(category, "")

    # 3. Hard limits (RED) from the policy engine.
    decision = permissions.check(tool, params)
    if decision.blocked:
        return deny(decision.reason, decision.rule or "red", level=decision.level,
                    category=category, target=target)

    # 4. Credentials never leave the machine.
    if _credential_leak(tool, params):
        return deny("the parameters contain what looks like a password, API key or "
                    "private key, and this tool sends data off this computer",
                    "credential_exfiltration", level=permissions.RED,
                    category=CREDENTIAL_ACCESS, target=target)

    # 5. Self-modification outside an explicit /dev session.
    if category == SELF_MODIFICATION and not _dev_mode:
        return deny("editing PinPoint's own source is only possible in an explicit /dev "
                    "session, and even then needs CJ's approval",
                    "self_modification_outside_dev", level=decision.level,
                    category=category, target=target)

    # 6. A ticket from the Executor that already approved this exact action.
    if _consume_ticket(fp):
        return Authorization(tool, params, ALLOW, "approved earlier in the same pipeline",
                             level=decision.level, category=category,
                             approval="ticket", rule="ticket", target=target,
                             consequences=consequences, fingerprint=fp)

    needs_approval = bool(category) or decision.requires_approval
    if not needs_approval:
        if not decision.allowed:
            # Defensive: a decision that is neither allowed nor asks nor blocks.
            return deny(f"ambiguous policy decision ({decision.reason})", "ambiguous",
                        level=decision.level, category=category, target=target)
        return Authorization(tool, params, ALLOW, decision.reason, level=decision.level,
                             category=category, rule=decision.rule or "policy",
                             target=target, fingerprint=fp)

    # 7. Narrow, unexpired standing grants (never for self-modification).
    if category and category not in _NEVER_GRANTABLE:
        note = _narrow_grant(tool, params, fp)
        if note:
            return Authorization(tool, params, ALLOW, f"covered by a narrow grant: {note}",
                                 level=decision.level, category=category,
                                 approval="grant", rule="narrow_grant", target=target,
                                 consequences=consequences, fingerprint=fp)
    elif not category and decision.allowed:
        # Non-consequential YELLOW already allowed by profile/grant.
        return Authorization(tool, params, ALLOW, decision.reason, level=decision.level,
                             rule=decision.rule, target=target, fingerprint=fp)

    # 8. Approval mode set by the human (environment).
    mode = approval_mode()
    if mode == "deny":
        return deny("approval mode is 'deny' — consequential actions are refused",
                    "mode_deny", level=decision.level, category=category, target=target,
                    approval="denied")
    if not ask:
        return deny("needs CJ's approval", "approval_required", level=decision.level,
                    category=category, target=target, approval="unavailable")

    # 9. Ask the human. Anything other than an explicit yes is a no.
    outcome = approval.request(
        tool, params, decision, goal=goal,
        target=target, consequences=consequences, category=category,
        two_step=(category == SELF_MODIFICATION),
        allow_remember=category not in _NEVER_GRANTABLE,
        fingerprint=fp)
    if outcome.approved is True:
        return Authorization(tool, params, ALLOW, "approved by CJ", level=decision.level,
                             category=category, approval="approved", rule="human",
                             target=target, consequences=consequences, fingerprint=fp)
    return deny(outcome.reason or "CJ did not approve it", "human_denied",
                level=decision.level, category=category, target=target,
                approval="unavailable" if outcome.source in ("none", "timeout", "error")
                else "denied")


def approval_mode() -> str:
    """Human-set approval mode. ``allow`` is retired and behaves as ``ask``."""
    mode = os.environ.get("PINPOINT_APPROVAL", "ask").strip().lower()
    if mode == "deny":
        return "deny"
    return "ask"     # smart, ask, allow, unknown → ask


def authorize(tool: str, params: Optional[Dict[str, Any]] = None, *,
              caller: str = "unknown", goal: str = "", ask: bool = True) -> Authorization:
    """Decide whether ``tool(params)`` may run now. Never raises; fails closed."""
    params = params if isinstance(params, dict) else {}
    try:
        auth = _decide(str(tool or ""), params, goal=goal, ask=ask)
    except Exception as exc:  # any fault in the boundary is a denial
        auth = Authorization(str(tool), params, DENY,
                             f"the authorization check failed ({type(exc).__name__}: {exc})",
                             rule="boundary_error", fingerprint=fingerprint(str(tool), params))
    if auth.verdict not in (ALLOW, DENY):
        auth.verdict, auth.reason, auth.rule = DENY, "ambiguous authorization result", "ambiguous"

    logged = _log(auth, caller, goal)
    if auth.allowed and not logged and (auth.category or auth.approval != "not_required"):
        auth = Authorization(auth.tool, params, DENY,
                             "the authorization decision could not be recorded in the "
                             "audit log", rule="audit_unavailable", category=auth.category,
                             target=auth.target, fingerprint=auth.fingerprint)
    return auth


def authorize_for_pipeline(tool: str, params: Optional[Dict[str, Any]] = None, *,
                           caller: str = "executor", goal: str = "") -> Authorization:
    """Authorize, and if allowed, issue a one-shot ticket so the downstream
    ``tools.dispatch`` call for the same exact action does not ask again."""
    auth = authorize(tool, params, caller=caller, goal=goal)
    if auth.allowed and auth.approval in ("approved", "grant"):
        _issue_ticket(auth.fingerprint)
    return auth


def reset_for_tests() -> None:
    global _dev_mode, _resolver, _sandbox_roots, _repo_root
    _dev_mode = False
    _resolver = None
    _sandbox_roots = lambda: [paths.output_dir()]
    _repo_root = paths.REPO_ROOT
    with _tickets_lock:
        _tickets.clear()
