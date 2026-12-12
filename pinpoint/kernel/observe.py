"""Kernel side of the read-only assistant integration (Round 4, D12).

``python -m pinpoint.kernel observe`` installs the shadow guard first. It then
reads new lines from the assistant's inbox (written by
pinpoint/kernel_bridge.py), turns them into kernel events, runs the v2 kernel in
shadow mode, and records how its proposals compare with what the assistant did
next. It reads the inbox and writes only under ``<home>/kernel/``.

Mapping:
    assistant.tool_call, outcome ok      -> tool.result  (subject tool:<name>, outcome ok)
    assistant.tool_call, error/blocked   -> failure      (severity warning)
    assistant.cj_message                 -> observation  (CJ is active; no text)

Comparison (stored in ``comparisons``): for each tool-call event, the kernel's
decision mode and proposed tool vs the assistant's next tool call. The
agreement figure is a weak proxy. Usefulness needs CJ's judgment of the
flagged items, which ``report()`` lists for him.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

from pinpoint.kernel import events as E

OFFSET_NAME = "observe_offset.json"


def to_event(rec: Dict[str, Any]) -> Optional[E.KernelEvent]:
    t = rec.get("type")
    p = rec.get("payload") or {}
    if t == "assistant.tool_call":
        tool = str(p.get("tool", "?"))[:80]
        outcome = str(p.get("outcome", "ok"))
        payload = {"subject": f"tool:{tool}", "predicate": "outcome", "value": outcome,
                   "param_names": list(p.get("param_names", []))[:20]}
        if outcome == "ok":
            return E.KernelEvent(E.TOOL_RESULT, "assistant", payload)
        return E.KernelEvent(E.FAILURE, "assistant", payload, severity="warning")
    if t == "assistant.cj_message":
        return E.KernelEvent(E.OBSERVATION, "assistant",
                             {"subject": "cj", "predicate": "active", "value": True})
    return None


def _offset_path(base: str) -> str:
    return os.path.join(base, OFFSET_NAME)


def read_new(inbox: str, base: str, max_lines: int = 10_000) -> List[Dict[str, Any]]:
    off = 0
    try:
        with open(_offset_path(base), encoding="utf-8") as f:
            off = int(json.load(f).get("offset", 0))
    except Exception:
        off = 0
    out, bad = [], 0
    if not os.path.exists(inbox):
        return out
    with open(inbox, "rb") as f:
        if off > os.path.getsize(inbox):
            off = 0                                   # inbox was replaced by CJ: start over
        f.seek(off)
        for _ in range(max_lines):
            line = f.readline()
            if not line or not line.endswith(b"\n"):
                break                                 # partial line: wait for the writer
            off = f.tell()
            try:
                out.append(json.loads(line))
            except ValueError:
                bad += 1
    with open(_offset_path(base), "w", encoding="utf-8") as f:
        json.dump({"offset": off, "bad_lines": bad, "ts": time.time()}, f)
    return out


def process(k, records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Run the kernel over the records; compare each decision with the next real tool call."""
    t0 = time.perf_counter()
    cycles = []
    not_admitted = 0
    for rec in records:
        ev = to_event(rec)
        if ev is None:
            continue
        if k.submit(ev) is None:
            not_admitted += 1                # the kernel's own rate limit refused it: counted, not hidden
            continue
        c = k.step()
        if c is not None:
            cycles.append((rec, c))
    tool_recs = [(r, c) for r, c in cycles if r.get("type") == "assistant.tool_call"]
    agree = 0
    for i, (rec, c) in enumerate(tool_recs):
        nxt = tool_recs[i + 1][0]["payload"].get("tool", "") if i + 1 < len(tool_recs) else ""
        kt = ""
        if c.proposal is not None and c.proposal.steps:
            kt = c.proposal.steps[0].get("tool", "")
        label = f"{c.decision.mode}:{kt}" if kt else c.decision.mode
        k.obs.store.write(k.obs.OWNER, "comparisons", {
            "ts": k.clock(), "event_id": c.event.id, "kernel": label, "assistant": nxt,
            "agree": int(bool(kt) and kt == nxt)})
        agree += int(bool(kt) and kt == nxt)
    dt = time.perf_counter() - t0
    return {"records": len(records), "cycles": len(cycles), "not_admitted": not_admitted,
            "tool_calls": len(tool_recs),
            "proposal_matches_next_tool": agree, "seconds": round(dt, 4),
            "ms_per_record": round(1000 * dt / max(1, len(records)), 3)}


def report(k) -> Dict[str, Any]:
    q = k.store.query
    flagged = q("SELECT c.event_id, c.kernel, c.assistant FROM comparisons c "
                "WHERE c.kernel NOT LIKE 'NO_ACTION%' ORDER BY c.id DESC LIMIT 50")
    return {"status": k.status(), "flagged_for_cj_review": [dict(r) for r in flagged]}
