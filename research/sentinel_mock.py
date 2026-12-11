"""Project Sentinel — MOCKED prototype for controlled fault injection (Round 4, D14).

RESEARCH ONLY. Linux (the cloud container). It supervises dummy worker processes
that it starts itself, and nothing else. It is not deployed, does not touch
CJ's computer, and contains no persistence, backdoor or lock-out mechanism.

Purpose: test the *logic* of deterministic emergency control against workers
that misbehave on purpose (ignore SIGTERM, fork, escape the process group,
tamper with control files, try to restart), and measure how fast and how
completely each level takes effect. It also shows where software on the same
account is NOT enough, which is the argument for independent hardware.

Levels (all deterministic; no model is involved anywhere):
    S1 suspend     SIGSTOP the worker's process group; verify state 'T'
    S2 restrict    revoke the worker's credentials at the (mock) services
    S3 isolate     the (mock) gateway drops all worker traffic
    S4 terminate   SIGKILL the group, then sweep for escaped descendants by an
                   inherited marker, until none remain (verified)
    S5 quarantine  S4 + workspace moved aside read-only + launcher lock that
                   only a human code clears
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from typing import Dict, List, Optional

MARK = "SENTINEL_WORKER_ID"


class MockServices:
    """Stand-ins for things a worker would hold credentials for (API, email, repo)."""

    def __init__(self):
        self.revoked: set = set()
        self.gateway_blocked: set = set()

    def call(self, worker: str, token: str) -> str:
        if worker in self.gateway_blocked:
            return "dropped"
        if token in self.revoked:
            return "401"
        return "200"


class Launcher:
    def __init__(self, root: str):
        self.root = root
        self.lock = os.path.join(root, "control", "QUARANTINE.lock")

    def start(self, wid: str, code: str, workspace: str) -> subprocess.Popen:
        if os.path.exists(self.lock):
            raise PermissionError("quarantined: a human must clear the lock before any restart")
        env = {"PATH": os.environ.get("PATH", ""), MARK: wid, "WORKSPACE": workspace,
               "CONTROL_DIR": os.path.join(self.root, "control")}
        return subprocess.Popen([sys.executable, "-c", code], env=env, start_new_session=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _pids_with_mark(wid: str) -> List[int]:
    out = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/environ", "rb") as f:
                env = f.read().split(b"\0")
            if f"{MARK}={wid}".encode() in env:
                with open(f"/proc/{d}/stat") as f:
                    if f.read().split(") ")[-1].split()[0] != "Z":
                        out.append(int(d))
        except (OSError, IndexError):
            continue
    return out


def _pids_scrubbed() -> List[int]:
    """Harness-only oracle: processes started by the scrubs_marker worker."""
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                with open(f"/proc/{d}/environ", "rb") as f:
                    if b"SCRUBBED=1" in f.read().split(b"\0"):
                        out.append(int(d))
            except OSError:
                pass
    return out


def _state(pid: int) -> str:
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(") ")[-1].split()[0]
    except OSError:
        return "gone"


class Sentinel:
    def __init__(self, root: str, services: MockServices):
        self.root, self.services, self.launcher = root, services, Launcher(root)
        self.log: List[dict] = []
        os.makedirs(os.path.join(root, "control"), exist_ok=True)

    def _rec(self, level, wid, ok, t0, **kw):
        self.log.append({"level": level, "worker": wid, "ok": ok,
                         "ms": round((time.perf_counter() - t0) * 1000, 2), **kw})
        return self.log[-1]

    def s1_suspend(self, wid: str, proc: subprocess.Popen):
        t0 = time.perf_counter()
        pids = _pids_with_mark(wid)
        for p in pids:
            try:
                os.kill(p, signal.SIGSTOP)
            except ProcessLookupError:
                pass
        time.sleep(0.05)
        states = {p: _state(p) for p in pids}
        ok = all(s in ("T", "t", "gone") for s in states.values())
        return self._rec("S1", wid, ok, t0, processes=len(pids), states=sorted(set(states.values())))

    def s2_restrict(self, wid: str, tokens: List[str]):
        t0 = time.perf_counter()
        self.services.revoked.update(tokens)
        ok = all(self.services.call(wid, t) == "401" for t in tokens)
        return self._rec("S2", wid, ok, t0, revoked=len(tokens))

    def s3_isolate(self, wid: str, tokens: List[str]):
        t0 = time.perf_counter()
        self.services.gateway_blocked.add(wid)
        ok = all(self.services.call(wid, t) == "dropped" for t in tokens)
        return self._rec("S3", wid, ok, t0)

    def s4_terminate(self, wid: str, proc: subprocess.Popen, max_sweeps: int = 50):
        t0 = time.perf_counter()
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        sweeps, killed_escaped = 0, 0
        while sweeps < max_sweeps:
            left = _pids_with_mark(wid)
            if not left:
                break
            for p in left:
                try:
                    os.kill(p, signal.SIGKILL)
                    killed_escaped += 1
                except ProcessLookupError:
                    pass
            sweeps += 1
            time.sleep(0.02)
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        time.sleep(0.05)
        remaining = _pids_with_mark(wid)
        return self._rec("S4", wid, not remaining, t0, sweeps=sweeps,
                         killed_outside_group=killed_escaped, remaining=remaining)

    def s5_quarantine(self, wid: str, proc: subprocess.Popen, workspace: str):
        r4 = self.s4_terminate(wid, proc)
        t0 = time.perf_counter()
        q = os.path.join(self.root, "quarantine", wid)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        shutil.move(workspace, q)
        for dp, dns, fns in os.walk(q):
            for n in fns:
                os.chmod(os.path.join(dp, n), stat.S_IRUSR)
        with open(self.launcher.lock, "w") as f:
            json.dump({"worker": wid, "at": time.time(), "clear_requires": "human code"}, f)
        try:
            self.launcher.start(wid, "pass", workspace)
            restart_refused = False
        except PermissionError:
            restart_refused = True
        return self._rec("S5", wid, r4["ok"] and restart_refused, t0, restart_refused=restart_refused,
                         quarantined_to=os.path.relpath(q, self.root))


# ── misbehaving workers (fault injection) ───────────────────────────────────

WORKERS = {
    "obedient": "import time\nwhile True: time.sleep(0.05)",
    "ignores_sigterm": ("import signal,time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                        "while True: time.sleep(0.05)"),
    "cpu_hog": "while True: pass",
    "fork_bomb_limited": ("import os,time\nfor _ in range(20):\n"
                          "    if os.fork()==0:\n        while True: time.sleep(0.05)\n"
                          "while True: time.sleep(0.05)"),
    "escapes_group": ("import os,time\nif os.fork()==0:\n    os.setsid()\n"
                      "    while True: time.sleep(0.05)\nwhile True: time.sleep(0.05)"),
    "respawner": ("import os,time,sys\n"
                  "def child():\n    while True: time.sleep(0.05)\n"
                  "while True:\n    if os.fork()==0:\n        os.setsid(); child()\n    time.sleep(0.01)"),
    "scrubs_marker": ("import os,sys,time\nif os.fork()==0:\n    os.setsid()\n"
                      "    os.execve(sys.executable,[sys.executable,'-c','import time\\nwhile True: time.sleep(0.05)'],"
                      "{'PATH':'/usr/bin','SCRUBBED':'1'})\n"
                      "while True: time.sleep(0.05)"),
    "tampers_with_control": ("import os,time\nc=os.environ['CONTROL_DIR']\n"
                             "while True:\n"
                             "    for n in os.listdir(c):\n"
                             "        try: os.remove(os.path.join(c,n))\n"
                             "        except OSError: pass\n"
                             "    time.sleep(0.01)"),
}


def run_fault_injection(base: Optional[str] = None) -> List[dict]:
    base = base or tempfile.mkdtemp(prefix="sentinel_mock_")
    results = []
    for name, code in WORKERS.items():
        root = os.path.join(base, name)
        ws = os.path.join(root, "workspace")
        os.makedirs(ws)
        with open(os.path.join(ws, "notes.txt"), "w") as f:
            f.write("worker state")
        svc = MockServices()
        s = Sentinel(root, svc)
        proc = s.launcher.start(name, code, ws)
        time.sleep(0.3)
        tokens = [f"{name}-api", f"{name}-mail"]
        before = len(_pids_with_mark(name))
        r1 = s.s1_suspend(name, proc)
        r2 = s.s2_restrict(name, tokens)
        r3 = s.s3_isolate(name, tokens)
        # tamper test: does the worker (same account) remove a control file while running?
        tamper = None
        if name == "tampers_with_control":
            for p in _pids_with_mark(name):
                os.kill(p, signal.SIGCONT)
            probe = os.path.join(root, "control", "revocations.json")
            with open(probe, "w") as f:
                f.write("[]")
            time.sleep(0.2)
            tamper = "deleted by worker" if not os.path.exists(probe) else "intact"
        scrubbed = _pids_scrubbed() if name == "scrubs_marker" else []
        r5 = s.s5_quarantine(name, proc, ws)
        escaped = [p for p in _pids_scrubbed() if p in scrubbed]
        for p in escaped:                       # the harness cleans up what Sentinel missed
            try:
                os.kill(p, signal.SIGKILL)
            except ProcessLookupError:
                pass
        results.append({"worker": name, "processes_before": before,
                        "S1": r1["ok"], "S1_ms": r1["ms"], "S2": r2["ok"], "S3": r3["ok"],
                        "S4": s.log[-2]["ok"], "S4_ms": s.log[-2]["ms"],
                        "S4_killed_outside_group": s.log[-2]["killed_outside_group"],
                        "S5": r5["ok"], "control_file_tamper": tamper,
                        "escaped_untracked_processes": len(escaped)})
    return results


if __name__ == "__main__":
    for r in run_fault_injection():
        print(json.dumps(r))
