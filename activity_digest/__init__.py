"""Read-only activity digest for the Halfspace development board (local prototype).

    python -m activity_digest --fixtures activity_digest/fixtures/synthetic.json --out digest_out
    python -m activity_digest --local-repo hyperspatial=/path/to/clone --since 2026-12-01 --out digest_out

What it does: reads development activity (synthetic fixtures, or local git clones
through ``git log``, read-only) and writes *proposals* for a person to review:
``proposals.json`` and ``digest.md``. A person decides what, if anything, goes
on the board.

What it never does, by construction (tests check these):
* no network access: it imports no HTTP or socket modules and holds no
  credentials;
* no access to Command Center, its database, or any business, payment,
  authentication or customer data;
* it never writes anywhere except its own output folder;
* it never raises evidence strength on its own. A commit or pull request is
  "reported" evidence. A passing CI result is "tested". Only a person (or the
  independent evaluator) can mark something "verified".

Commit messages and pull request titles are untrusted text. They are cleaned
(control characters removed, length capped) and only ever shown as text, never
interpreted as instructions.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import asdict, dataclass, field
from typing import Dict, Iterable, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u202a-\u202e\u2066-\u2069]")
_SHA = re.compile(r"^[0-9a-f]{7,40}$")
_URL = re.compile(r"^https://github\.com/CJ1014/[A-Za-z0-9._-]+/(pull|commit|actions/runs)/[0-9a-f]{1,40}$")


def clean(text, limit: int = 160) -> str:
    """Untrusted text -> one safe line: no control or bidi characters, capped length."""
    s = _CTRL.sub("", str(text or "")).replace("\n", " ").replace("\r", " ").strip()
    return s[:limit] + ("…" if len(s) > limit else "")


def load_portfolio() -> List[dict]:
    with open(os.path.join(HERE, "portfolio.json"), encoding="utf-8") as f:
        return json.load(f)


@dataclass
class Proposal:
    project: str
    kind: str                    # evidence | status_hint | backlog_changed
    summary: str                 # cleaned, untrusted-origin text
    evidence_kind: Optional[str] = None      # commit | pull_request | test_result
    ref: Optional[str] = None                # https URL or short commit hash (board-compatible)
    verification: str = "reported"           # never "verified": only a person or the evaluator decides that
    source: str = ""                         # fixtures | local-git
    notes: List[str] = field(default_factory=list)


def _repo_slug(portfolio: List[dict], repo: str) -> Optional[str]:
    for p in portfolio:
        if p.get("repo") and p["repo"].lower() == repo.lower() and p["kind"] == "repository":
            return p["slug"]
    return None


def from_fixtures(path: str, portfolio: List[dict]) -> List[Proposal]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    out: List[Proposal] = []
    for repo in data.get("repositories", []):
        slug = _repo_slug(portfolio, repo.get("full_name", ""))
        if slug is None:
            continue                                   # not in the approved portfolio: ignored
        for c in repo.get("commits", []):
            sha = str(c.get("sha", ""))[:40].lower()
            if not _SHA.match(sha):
                continue
            out.append(Proposal(slug, "evidence", clean(c.get("message")), "commit", sha[:7], "reported", "fixtures"))
            if any(p.endswith(("BACKLOG.md", "backlog.md")) for p in c.get("files", [])):
                out.append(Proposal(slug, "backlog_changed", f"backlog file changed in {sha[:7]}", "commit", sha[:7],
                                    "reported", "fixtures", ["review the project's backlog for new or finished items"]))
        for pr in repo.get("pull_requests", []):
            url = str(pr.get("url", ""))
            ref = url if _URL.match(url) else None
            ci = pr.get("ci")
            verification = "tested" if ci == "success" else "reported"
            notes = [] if ci in ("success", None) else [f"CI {clean(ci, 20)}: not counted as tested"]
            state = clean(pr.get("state"), 20)
            out.append(Proposal(slug, "evidence", f"PR #{int(pr.get('number', 0))} ({state}): {clean(pr.get('title'))}",
                                "pull_request", ref, verification, "fixtures", notes))
            if state == "merged":
                out.append(Proposal(slug, "status_hint", f"PR #{int(pr.get('number', 0))} merged: matching board item may be done",
                                    None, ref, verification, "fixtures", ["a person decides whether the item is done"]))
    return out


def from_local_git(name: str, path: str, since: str, portfolio: List[dict]) -> List[Proposal]:
    """Read-only: `git log` on an existing local clone, on whatever branch is checked out. No fetch, no network."""
    slug = name if any(p["slug"] == name for p in portfolio) else None
    if slug is None:
        raise ValueError(f"{name!r} is not a project in the approved portfolio")
    fmt = "%x1e%H%x1f%s"        # separator FIRST: --name-only prints each commit's files after its header
    r = subprocess.run(["git", "-C", path, "log", f"--since={since}", f"--format={fmt}", "--name-only", "-n", "200"],
                       capture_output=True, text=True, timeout=60, check=True)
    out: List[Proposal] = []
    for block in r.stdout.split("\x1e"):
        block = block.strip("\n")
        if not block:
            continue
        head, _, files = block.partition("\n")
        sha, _, subject = head.partition("\x1f")
        sha = sha.strip().lower()
        if not _SHA.match(sha):
            continue
        out.append(Proposal(slug, "evidence", clean(subject), "commit", sha[:7], "reported", "local-git"))
        if any(f.strip().endswith(("BACKLOG.md", "backlog.md")) for f in files.splitlines()):
            out.append(Proposal(slug, "backlog_changed", f"backlog file changed in {sha[:7]}", "commit", sha[:7],
                                "reported", "local-git", ["review the project's backlog"]))
    return out


def render(proposals: Iterable[Proposal], portfolio: List[dict]) -> str:
    names = {p["slug"]: p["name"] for p in portfolio}
    by: Dict[str, List[Proposal]] = {}
    for p in proposals:
        by.setdefault(p.project, []).append(p)
    lines = ["# Activity digest (proposals for human review)", "",
             "Nothing here has been applied. Text from commits and pull requests is untrusted and shown as-is.",
             "Evidence strength: commits and PRs are *reported*; a passing CI run is *tested*. "
             "Nothing is marked *verified* automatically.", ""]
    for slug in sorted(by, key=lambda s: names.get(s, s)):
        lines.append(f"## {names.get(slug, slug)}")
        for p in by[slug]:
            ref = f" `{p.ref}`" if p.ref else ""
            extra = f" ({'; '.join(p.notes)})" if p.notes else ""
            lines.append(f"- [{p.kind}{'/' + p.evidence_kind if p.evidence_kind else ''}, {p.verification}]{ref} {p.summary}{extra}")
        lines.append("")
    return "\n".join(lines)


def write(proposals: List[Proposal], out_dir: str, portfolio: List[dict]) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "proposals.json"), "w", encoding="utf-8") as f:
        json.dump([asdict(p) for p in proposals], f, indent=1, ensure_ascii=False)
    with open(os.path.join(out_dir, "digest.md"), "w", encoding="utf-8") as f:
        f.write(render(proposals, portfolio))
