"""Sentinel Windows prototype: control logic with a fake OS backend (runs on any OS).

The Windows backend itself (sentinel_win/winapi.py) can only be tested on
Windows; its first run on CJ's test account is that test.
"""

import ast
import os

import pytest

from sentinel_win.controller import Sentinel


class FakeOS:
    """Processes owned by the test account; some in the job, some escaped it."""

    def __init__(self, in_job=1, escaped=0, unkillable=(), unsuspendable=()):
        self.job = set(range(100, 100 + in_job))
        self.escaped = set(range(900, 900 + escaped))
        self.suspended = set()
        self.unkillable = set(unkillable)
        self.unsuspendable = set(unsuspendable)

    def start(self, name, command, cwd):
        return {"job": "J"}

    def job_pids(self, h):
        return sorted(self.job)

    def account_pids(self):
        return sorted(self.job | self.escaped)

    def suspend(self, pids):
        for p in pids:
            if p not in self.unsuspendable:
                self.suspended.add(p)
        return {p: p in self.suspended for p in pids}

    def is_suspended(self, pid):
        return pid in self.suspended

    def terminate_job(self, h):
        self.job = {p for p in self.job if p in self.unkillable}
        return True

    def kill(self, pid):
        if pid in self.unkillable:
            return False
        self.escaped.discard(pid)
        self.job.discard(pid)
        return True

    def close(self, h):
        pass


def S(tmp_path, os_):
    return Sentinel(os_, str(tmp_path / "control"), str(tmp_path / "shared"))


def test_contained_worker_suspend_terminate_quarantine(tmp_path):
    fake = FakeOS(in_job=5)
    s = S(tmp_path, fake)
    ws = tmp_path / "shared" / "ws"
    ws.mkdir(parents=True)
    job = s.start("w", ["x"], str(ws))
    assert s.s1_suspend("w", job).verified
    r5 = s.s5_quarantine("w", job, str(ws))
    assert r5.verified and r5.detail["restart_refused"] and r5.detail["workspace_moved"]
    with pytest.raises(PermissionError):
        s.start("w", ["x"], str(ws))
    assert not s.clear_quarantine("yes")
    assert s.clear_quarantine("CLEAR QUARANTINE")
    s.start("w", ["x"], str(ws))


def test_escaped_process_is_found_by_owner_and_killed(tmp_path):
    fake = FakeOS(in_job=2, escaped=1)          # e.g. started through WMI, outside the job
    s = S(tmp_path, fake)
    job = s.start("w", ["x"], str(tmp_path))
    r1 = s.s1_suspend("w", job)
    assert not r1.verified and r1.detail["outside_job"] == [900]     # S1 honestly not verified
    r4 = s.s4_terminate("w", job)
    assert r4.verified and r4.detail["killed_outside_job"] == 1


def test_survivor_means_not_verified(tmp_path):
    fake = FakeOS(in_job=2, unkillable={101})
    s = S(tmp_path, fake)
    job = s.start("w", ["x"], str(tmp_path))
    r4 = s.s4_terminate("w", job, timeout_s=0.3)
    assert not r4.verified and r4.detail["remaining_owned_by_test_account"] == [101]
    r5 = s.s5_quarantine("w", job, str(tmp_path / "none"))
    assert not r5.verified                       # quarantine is not verified if S4 was not


def test_partial_suspend_not_verified(tmp_path):
    fake = FakeOS(in_job=3, unsuspendable={102})
    s = S(tmp_path, fake)
    r1 = s.s1_suspend("w", s.start("w", ["x"], str(tmp_path)))
    assert not r1.verified and r1.detail["not_suspended"] == [102]


def test_independent_of_pinpoint():
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sentinel_win")
    for fn in os.listdir(root):
        if fn.endswith(".py"):
            tree = ast.parse(open(os.path.join(root, fn), encoding="utf-8").read())
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom):
                    assert not (n.module or "").startswith("pinpoint"), fn
                elif isinstance(n, ast.Import):
                    assert not any(a.name.startswith("pinpoint") for a in n.names), fn


def test_windows_backend_refuses_import_elsewhere():
    import sys
    if sys.platform == "win32":
        pytest.skip("on Windows the backend is importable")
    with pytest.raises(ImportError):
        import sentinel_win.winapi  # noqa: F401


def test_runner_refuses_on_non_windows():
    import sys
    if sys.platform == "win32":
        pytest.skip()
    from sentinel_win.run_faults import main
    assert main(["--account", "x"]) == 2
