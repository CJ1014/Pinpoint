"""Read-only assistant -> kernel observation bridge (Round 4, D12). Assistant side.

What it does: when CJ has turned it on, the assistant appends a small record of
each tool call (and, optionally, that CJ said something) to an inbox file. The
kernel, in a separate shadow-guarded process, reads that file and keeps its own
experimental state, proposals and comparisons. That is all.

What it technically cannot do, and why:

* **Replace the agent loop or change behaviour.** Every public function returns
  None, swallows its own errors and only enqueues. The assistant's control flow
  never waits on or reads anything from the kernel. There is no return channel:
  this module never opens the kernel's state directory
  (tests/test_kernel_bridge.py checks both).
* **Execute actions or expand permissions.** The kernel process runs under the
  shadow guard (pinpoint/kernel/shadow.py). Its only write root is
  ``<home>/kernel/``. The permissions files, this bridge's switch and the inbox
  are all outside that root, so the kernel cannot edit them.
* **Activate monitoring silently.** It is off by default. Only CJ's command
  (``python -m pinpoint.kernel observer on``) turns it on, by writing a switch
  file outside the kernel's write root. The state shows in the assistant's
  status report (``integration.status_report``) and in ``observer status``.
  It is deliberately not added to the model's prompt, which would change
  assistant behaviour.
* **Collect content by default.** The default mode is "metadata": tool name,
  parameter *names*, outcome class and result length. Parameter values and
  result text are never recorded in this mode. User messages are recorded
  only as "CJ said something" plus a length.

Overhead: one dict build plus a non-blocking ``queue.put`` on the caller's
thread. A daemon thread does the file writes. A full queue drops the record
and counts it, and never blocks the assistant.
"""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from typing import Any, Dict, Optional

from pinpoint import paths

SWITCH_NAME = "kernel_observer.json"
INBOX_DIR = "kernel_inbox"
INBOX_NAME = "observations.jsonl"
MAX_QUEUE = 1000
MAX_INBOX_BYTES = 20 * 1024 * 1024          # stop writing beyond this; never rotate silently
_CHECK_EVERY_S = 5.0

_state: Dict[str, Any] = {"checked": 0.0, "enabled": False, "mode": "metadata",
                          "dropped": 0, "written": 0, "errors": 0, "thread": None}
_q: "queue.Queue[dict]" = queue.Queue(maxsize=MAX_QUEUE)
_lock = threading.Lock()


def _switch_path(home: Optional[str] = None) -> str:
    return os.path.join(home or paths.home(), "config", SWITCH_NAME)


def inbox_path(home: Optional[str] = None) -> str:
    return os.path.join(home or paths.home(), INBOX_DIR, INBOX_NAME)


# ── CJ's switch ─────────────────────────────────────────────────────────────

def enable(by: str = "cj", home: Optional[str] = None) -> Dict[str, Any]:
    p = _switch_path(home)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    cfg = {"enabled": True, "mode": "metadata", "enabled_by": by, "enabled_at": time.time()}
    with open(p, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1)
    _state["checked"] = 0.0
    return cfg


def disable(home: Optional[str] = None) -> None:
    p = _switch_path(home)
    if os.path.exists(p):
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"enabled": False, "disabled_at": time.time()}, f)
    _state["checked"] = 0.0


def _read_switch(home: Optional[str] = None) -> Dict[str, Any]:
    try:
        with open(_switch_path(home), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def enabled(home: Optional[str] = None) -> bool:
    now = time.monotonic()
    if home is not None or now - _state["checked"] > _CHECK_EVERY_S:
        d = _read_switch(home)
        _state["enabled"] = d.get("enabled") is True
        _state["mode"] = "metadata"          # the only mode implemented
        _state["checked"] = now
    return _state["enabled"]


def status_line(home: Optional[str] = None) -> str:
    if not enabled(home):
        return "Kernel observer: OFF (shadow kernel sees nothing from this assistant)"
    return (f"Kernel observer: ON, metadata only, read-only (written {_state['written']}, "
            f"dropped {_state['dropped']}). Turn off: python -m pinpoint.kernel observer off")


# ── recording (assistant side, never raises, never returns data) ───────────

def _outcome_class(result: Any) -> str:
    s = result if isinstance(result, str) else str(result)
    head = s[:40].upper()
    if head.startswith("BLOCKED"):
        return "blocked"
    if head.startswith("ERROR") or "TRACEBACK" in head:
        return "error"
    if "APPROVAL" in head or head.startswith("DENIED"):
        return "denied"
    return "ok"


def _writer():
    while True:
        batch = [_q.get()]
        try:
            while len(batch) < 500:
                batch.append(_q.get_nowait())
        except queue.Empty:
            pass
        try:
            p = inbox_path()
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.exists(p) and os.path.getsize(p) > MAX_INBOX_BYTES:
                _state["dropped"] += len(batch)
                continue
            with open(p, "a", encoding="utf-8") as f:
                f.write("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in batch))
            _state["written"] += len(batch)
        except Exception:
            _state["errors"] += len(batch)


def _ensure_thread():
    t = _state["thread"]
    if t is None or not t.is_alive():
        with _lock:
            t = _state["thread"]
            if t is None or not t.is_alive():
                t = threading.Thread(target=_writer, name="kernel-observer", daemon=True)
                t.start()
                _state["thread"] = t


def _put(rec: dict) -> None:
    try:
        _q.put_nowait(rec)
        _ensure_thread()
    except queue.Full:
        _state["dropped"] += 1


def observe_tool_call(tool: str, params: Any, result: Any) -> None:
    try:
        if not enabled():
            return
        keys = sorted(params.keys()) if isinstance(params, dict) else []
        rlen = len(result) if isinstance(result, str) else len(str(result))
        _put({"type": "assistant.tool_call", "source": "assistant", "ts": time.time(),
              "payload": {"tool": str(tool)[:80], "param_names": [str(k)[:40] for k in keys[:20]],
                          "outcome": _outcome_class(result), "result_len": rlen}})
    except Exception:
        _state["errors"] += 1
    return None


def observe_user_text(text: Any) -> None:
    try:
        if not enabled():
            return
        _put({"type": "assistant.cj_message", "source": "assistant", "ts": time.time(),
              "payload": {"length": len(text) if isinstance(text, str) else 0}})
    except Exception:
        _state["errors"] += 1
    return None


def flush(timeout: float = 2.0) -> None:
    """Tests and shutdown only: wait until queued records are written."""
    end = time.monotonic() + timeout
    while not _q.empty() and time.monotonic() < end:
        time.sleep(0.01)
    time.sleep(0.02)


def counters() -> Dict[str, int]:
    return {k: _state[k] for k in ("written", "dropped", "errors")}
