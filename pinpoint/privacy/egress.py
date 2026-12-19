"""D8 — what leaves the machine when PinPoint talks to a cloud model.

Two layers:

1. ``filter_messages``: message-level minimisation, applied before a prompt is
   sent to a non-local provider. Redacts credentials (by pattern AND by the
   literal values of secret-named environment variables), email addresses and
   phone numbers, and withholds images.

2. ``http_client``: an httpx client with a request hook, passed to the
   OpenAI/Anthropic SDK clients. Every request to a non-local host is logged,
   and blocked if its body still contains a secret value or image data. This
   is the backstop for call paths that skip layer 1.

Local providers (localhost / 127.0.0.1 / ::1) are not filtered: nothing leaves.

Visibility: each cloud request writes one line to output/egress/egress-<day>.jsonl
(destination, size, hash, what was redacted). With PINPOINT_EGRESS_LOG_FULL=1 the
redacted text itself is stored too, locally, so CJ can read exactly what was sent.
``python scripts/pinpoint_egress.py`` shows the log.

Not covered here: web search queries and fetched URLs (search_web, fetch_url),
which go to search engines and websites, not model providers. See the Round 3
privacy report.

This module does NOT remove age-appropriateness context from prompts. That
context is a safety control, and minimising privacy must not become a way to
get around safety controls or a service's eligibility rules.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from pinpoint import jsonstore, paths

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]", "0.0.0.0"}

_SECRET_PATTERNS = [
    ("api_key", re.compile(r"sk-(?:ant-)?[A-Za-z0-9_\-]{16,}")),
    ("github_token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("aws_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("slack_token", re.compile(r"xox[abprs]-[A-Za-z0-9\-]{10,}")),
    ("google_key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("twilio_sid", re.compile(r"\bAC[0-9a-fA-F]{32}\b")),
    ("bearer", re.compile(r"Bearer\s+[A-Za-z0-9._\-]{16,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("password_assignment", re.compile(r"(?i)\b(pass(?:word|wd)?|pwd|secret|token)\s*[:=]\s*\S{4,}")),
]
_PII_PATTERNS = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.\-]?)?\(?\d{3}\)?[\s.\-]?\d{3}[\s.\-]?\d{4}(?!\w)")),
]
_SECRET_ENV_HINTS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASSWD", "CREDENTIAL", "AUTH", "SID")
_IMAGE_MARKERS = (b"data:image/", b'"type": "image"', b'"type":"image"',
                  b'"type": "image_url"', b'"type":"image_url"', b'"images":')


class EgressBlocked(Exception):
    """A request to a cloud provider still carried a secret or an image."""


def is_local(url_or_host: str) -> bool:
    host = urlparse(url_or_host).hostname if "://" in url_or_host else url_or_host
    return (host or "").lower() in LOCAL_HOSTS


def _secret_env_values() -> List[str]:
    vals = []
    for k, v in os.environ.items():
        if v and len(v) >= 8 and any(h in k.upper() for h in _SECRET_ENV_HINTS):
            vals.append(v)
    return vals


_SEP = r"[\\/]"          # either path separator


def _home_patterns() -> List[Tuple[re.Pattern, str]]:
    """The local home directory and account name identify the user and add
    nothing to a task: C:/Users/<name>/... becomes ~/..."""
    pats = []
    for home in {os.path.expanduser("~"), os.environ.get("USERPROFILE", "")}:
        parts = [p for p in re.split(_SEP, home or "") if p]
        if len(parts) >= 2:                       # never "/" or "C:"
            lead = _SEP if home.startswith(("/", "\\")) else ""
            pats.append((re.compile(lead + _SEP.join(re.escape(p) for p in parts),
                                    re.IGNORECASE), "~"))
    for user in {os.environ.get("USERNAME", ""), os.environ.get("USER", "")}:
        if user and len(user) >= 3 and user.lower() not in ("root", "user", "admin"):
            pats.append((re.compile(r"(?<=[\\/])" + re.escape(user) + r"(?=[\\/])",
                                    re.IGNORECASE), "<user>"))
    return pats


def redact_text(text: str, counts: Optional[Dict[str, int]] = None) -> str:
    counts = counts if counts is not None else {}
    for pat, repl in _home_patterns():
        text, n = pat.subn(repl, text)
        if n:
            counts["home_path"] = counts.get("home_path", 0) + n
    for v in _secret_env_values():
        if v in text:
            counts["env_secret"] = counts.get("env_secret", 0) + text.count(v)
            text = text.replace(v, "[REDACTED:secret]")
    for name, pat in _SECRET_PATTERNS + _PII_PATTERNS:
        text, n = pat.subn(f"[REDACTED:{name}]", text)
        if n:
            counts[name] = counts.get(name, 0) + n
    return text


def _filter_content(content: Any, counts: Dict[str, int]) -> Any:
    if isinstance(content, str):
        return redact_text(content, counts)
    if isinstance(content, list):          # OpenAI / Anthropic content parts
        out = []
        for part in content:
            if isinstance(part, dict) and part.get("type") in ("image", "image_url", "input_image"):
                counts["image_withheld"] = counts.get("image_withheld", 0) + 1
                out.append({"type": "text",
                            "text": "[image withheld: cloud image upload is not authorized]"})
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                p = dict(part)
                p["text"] = redact_text(p["text"], counts)
                out.append(p)
            else:
                out.append(part)
        return out
    return content


def filter_messages(messages: List[dict], system: str = "") -> Tuple[List[dict], str, Dict[str, int]]:
    """Return redacted copies of (messages, system) plus what was redacted."""
    counts: Dict[str, int] = {}
    out = []
    for m in messages or []:
        m2 = copy.copy(m) if isinstance(m, dict) else m
        if isinstance(m2, dict):
            if "content" in m2:
                m2["content"] = _filter_content(m2["content"], counts)
            if "images" in m2:                       # Ollama-style image field
                m2.pop("images")
                counts["image_withheld"] = counts.get("image_withheld", 0) + 1
        out.append(m2)
    return out, redact_text(system or "", counts), counts


def _log(entry: dict) -> None:
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    entry = {"timestamp": datetime.now(timezone.utc).isoformat(), **entry}
    jsonstore.append_jsonl(paths.output_dir("egress", f"egress-{day}.jsonl"), entry)


def record(destination: str, *, provider: str, model: str, messages: List[dict],
           system: str, counts: Dict[str, int]) -> None:
    blob = json.dumps({"system": system, "messages": messages}, default=str)
    entry = {"layer": "messages", "destination": destination, "provider": provider,
             "model": model, "messages": len(messages), "chars": len(blob),
             "sha256": hashlib.sha256(blob.encode()).hexdigest()[:16],
             "redacted": counts}
    if os.environ.get("PINPOINT_EGRESS_LOG_FULL") == "1":
        entry["payload"] = blob[:20000]
    _log(entry)


def check_body(host: str, body: bytes) -> Optional[str]:
    """Reason to block, or None. Applied to the raw HTTP body (layer 2)."""
    for v in _secret_env_values():
        if v.encode() in body:
            return "a secret environment value is in the request body"
    text = body.decode("utf-8", "ignore")
    for name, pat in _SECRET_PATTERNS[:7]:          # unambiguous credential shapes only
        if pat.search(text):
            return f"request body contains a credential ({name})"
    if any(mk in body for mk in _IMAGE_MARKERS):
        return "request body contains image data; cloud image upload is not authorized"
    return None


def _request_hook(request) -> None:
    host = request.url.host or ""
    if is_local(host):
        return
    try:
        body = request.content or b""
    except Exception:                 # streaming body we cannot inspect: refuse
        body = None
    reason = "request body could not be inspected" if body is None else check_body(host, body)
    _log({"layer": "http", "destination": host, "path": request.url.path,
          "bytes": len(body or b""),
          "sha256": hashlib.sha256(body or b"").hexdigest()[:16],
          "blocked": bool(reason), "reason": reason or ""})
    if reason:
        raise EgressBlocked(f"Blocked request to {host}: {reason}")


def http_client(timeout: float = 120.0):
    """httpx.Client with the egress hook, for OpenAI(http_client=...) and
    Anthropic(http_client=...)."""
    import httpx
    return httpx.Client(timeout=timeout, event_hooks={"request": [_request_hook]})
