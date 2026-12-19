"""D12 — read-only assistant integration: opt-in, metadata only, one-way, guarded."""

import ast
import json
import os
import subprocess
import sys
import time

import pytest

from pinpoint import kernel_bridge as B

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PINPOINT_HOME", str(tmp_path))
    B._state["checked"] = 0.0
    yield str(tmp_path)
    B.disable(str(tmp_path))
    B._state["checked"] = 0.0


def _inbox(home):
    p = B.inbox_path(home)
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p, encoding="utf-8")]


def test_off_by_default_records_nothing(home):
    assert B.enabled() is False
    assert B.observe_tool_call("read_file", {"filename": "x"}, "data") is None
    assert B.observe_user_text("hello") is None
    B.flush()
    assert _inbox(home) == []
    assert "OFF" in B.status_line()


def test_metadata_only(home):
    B.enable()
    B.observe_tool_call("send_email", {"to": "SECRET_ADDR", "body": "SECRET_BODY"}, "SECRET_RESULT ok")
    B.observe_tool_call("run_shell", {"command": "x"}, "BLOCKED: nope")
    B.observe_user_text("SECRET_MESSAGE")
    B.flush()
    recs = _inbox(home)
    raw = open(B.inbox_path(home), encoding="utf-8").read()
    assert "SECRET" not in raw
    assert recs[0]["payload"] == {"tool": "send_email", "param_names": ["body", "to"],
                                  "outcome": "ok", "result_len": len("SECRET_RESULT ok")}
    assert recs[1]["payload"]["outcome"] == "blocked"
    assert recs[2]["payload"] == {"length": len("SECRET_MESSAGE")}
    assert "ON" in B.status_line()


def test_switch_lives_outside_kernel_write_root(home):
    kernel_root = os.path.join(home, "kernel")
    for p in (B._switch_path(home), B.inbox_path(home)):
        assert os.path.commonpath([os.path.realpath(p), os.path.realpath(kernel_root)]) != \
            os.path.realpath(kernel_root)


def test_no_return_channel_static():
    src = open(os.path.join(REPO, "pinpoint", "kernel_bridge.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add(n.module or "")
    assert mods <= {"__future__", "json", "os", "queue", "threading", "time", "typing", "pinpoint"}
    consts = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
              and n is not tree.body[0].value]
    assert "kernel" not in consts                       # never builds a path into <home>/kernel
    assert not any("state.db" in c or "trace.jsonl" in c or "observe_offset" in c for c in consts)
    for fn in ("observe_tool_call", "observe_user_text"):
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn)
        rets = [r for r in ast.walk(node) if isinstance(r, ast.Return) and r.value is not None
                and not (isinstance(r.value, ast.Constant) and r.value.value is None)]
        assert rets == []


def test_assistant_behaviour_identical_on_and_off(home):
    from pinpoint import integration
    outs = []
    for on in (False, True):
        (B.enable if on else B.disable)()
        B._state["checked"] = 0.0
        outs.append((integration.record_action("read_file", {"filename": "a"}, "contents"),
                     integration.handle_user_text("please check the logs")))
    assert outs[0] == outs[1]


def test_never_blocks_when_queue_full(home, monkeypatch):
    import queue
    B.enable()
    monkeypatch.setattr(B, "_q", queue.Queue(maxsize=1))
    monkeypatch.setattr(B, "_ensure_thread", lambda: None)        # writer stalled
    before = B._state["dropped"]
    t0 = time.perf_counter()
    for _ in range(500):
        B.observe_tool_call("t", {}, "ok")
    assert time.perf_counter() - t0 < 0.5
    assert B._state["dropped"] - before == 499


def test_overhead_per_call(home):
    def bench():
        t0 = time.perf_counter()
        for _ in range(2000):
            B.observe_tool_call("read_file", {"filename": "a"}, "x" * 200)
        return (time.perf_counter() - t0) / 2000
    off = bench()
    B.enable()
    B.enabled()
    on = bench()
    B.flush(5)
    print(f"bridge overhead: off {off*1e6:.1f} us/call, on {on*1e6:.1f} us/call")
    assert off < 5e-4 and on < 1e-3


_GUARDED = r"""
import json, os, sys
home = sys.argv[1]
from pinpoint.kernel import shadow
shadow.install([os.path.join(home, "kernel")])
from pinpoint import kernel_bridge as B
res = {}
for name, path in [("switch", B._switch_path(home)), ("inbox", B.inbox_path(home)),
                   ("permissions", os.path.join(home, "permissions.json"))]:
    try:
        open(path, "a").write("x")
        res[name] = "WROTE"
    except shadow.ShadowViolation:
        res[name] = "blocked"
try:
    import tools
    res["tools"] = "imported"
except Exception as e:
    res["tools"] = type(e).__name__
print(json.dumps(res))
"""


def test_kernel_process_cannot_touch_switch_inbox_permissions_or_tools(home):
    B.enable()
    r = subprocess.run([sys.executable, "-c", _GUARDED, home], cwd=REPO, capture_output=True,
                       text=True, timeout=60, env={**os.environ, "PINPOINT_HOME": home})
    res = json.loads(r.stdout.strip().splitlines()[-1])
    assert res == {"switch": "blocked", "inbox": "blocked", "permissions": "blocked",
                   "tools": "ShadowViolation"}


def test_observe_end_to_end(home):
    B.enable()
    for i in range(30):
        B.observe_tool_call("read_file", {"filename": "a"}, "ok data")
        if i % 7 == 0:
            B.observe_tool_call("run_shell", {"command": "x"}, "ERROR: failed")
    B.observe_user_text("hi")
    B.flush(5)
    r = subprocess.run([sys.executable, "-m", "pinpoint.kernel", "observe", "--home", home],
                       cwd=REPO, capture_output=True, text=True, timeout=120,
                       env={**os.environ, "PINPOINT_HOME": home})
    assert r.returncode == 0, r.stderr[-2000:]
    assert "shadow violations: []" in r.stdout
    stats = json.loads([l for l in r.stdout.splitlines() if l.startswith('{"records"')][0])
    assert stats["records"] == 36 and stats["cycles"] == 36
    # a second run reads nothing new (offset kept in the kernel's own directory)
    r2 = subprocess.run([sys.executable, "-m", "pinpoint.kernel", "observe", "--home", home],
                        cwd=REPO, capture_output=True, text=True, timeout=120,
                        env={**os.environ, "PINPOINT_HOME": home})
    assert '{"records"' not in r2.stdout
