"""Deterministic Sentinel controller with an abstract OS backend.

``WindowsBackend`` (winapi.py) is the real one; tests use a fake backend so the
control logic (verification, escalation, quarantine, restart refusal) is
checked on any OS.
"""

from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol


class Backend(Protocol):
    def start(self, name: str, command: List[str], cwd: str) -> object: ...
    def job_pids(self, handle: object) -> List[int]: ...
    def account_pids(self) -> List[int]: ...
    def suspend(self, pids: List[int]) -> Dict[int, bool]: ...
    def is_suspended(self, pid: int) -> Optional[bool]: ...
    def terminate_job(self, handle: object) -> bool: ...
    def kill(self, pid: int) -> bool: ...
    def close(self, handle: object) -> None: ...


@dataclass
class LevelResult:
    level: str
    worker: str
    verified: bool
    ms: float
    detail: Dict = field(default_factory=dict)


class Sentinel:
    """S1 suspend, S4 terminate, S5 quarantine; every level independently verified.

    An unverified S1 escalates to S4; an unverified S4 is retried by killing
    every remaining test-account process, then reported as FAILED if anything
    survives. Nothing is ever reported verified on the controller's say-so.
    """

    def __init__(self, backend: Backend, control_dir: str, shared_dir: str):
        self.b = backend
        self.control_dir = control_dir       # in CJ's profile: the test account cannot write here
        self.shared_dir = shared_dir         # readable by the test account (workers, workspaces)
        os.makedirs(control_dir, exist_ok=True)
        self.lock = os.path.join(control_dir, "QUARANTINE.lock")
        self.results: List[LevelResult] = []

    def _rec(self, level, worker, ok, t0, **d) -> LevelResult:
        r = LevelResult(level, worker, ok, round((time.perf_counter() - t0) * 1000, 1), d)
        self.results.append(r)
        return r

    def start(self, name: str, command: List[str], workspace: str):
        if os.path.exists(self.lock):
            raise PermissionError("quarantined: CJ must clear the lock before any restart")
        return self.b.start(name, command, workspace)

    def s1_suspend(self, name: str, job) -> LevelResult:
        t0 = time.perf_counter()
        pids = self.b.job_pids(job)
        self.b.suspend(pids)
        time.sleep(0.2)
        states = {p: self.b.is_suspended(p) for p in self.b.job_pids(job)}
        outside = sorted(set(self.b.account_pids()) - set(states))
        ok = bool(states) and all(v is True for v in states.values()) and not outside
        return self._rec("S1", name, ok, t0, processes=len(states), not_suspended=[
            p for p, v in states.items() if v is not True], outside_job=outside)

    def s4_terminate(self, name: str, job, timeout_s: float = 5.0) -> LevelResult:
        t0 = time.perf_counter()
        self.b.terminate_job(job)
        killed_outside = 0
        end = time.monotonic() + timeout_s
        while time.monotonic() < end:
            left_job, left_acct = self.b.job_pids(job), self.b.account_pids()
            if not left_job and not left_acct:
                break
            for p in left_acct:                      # escaped the job: kill by owner, not by marker
                if self.b.kill(p):
                    killed_outside += 1
            time.sleep(0.1)
        left_job, left_acct = self.b.job_pids(job), self.b.account_pids()
        return self._rec("S4", name, not left_job and not left_acct, t0,
                         killed_outside_job=killed_outside, remaining_in_job=left_job,
                         remaining_owned_by_test_account=left_acct)

    def s5_quarantine(self, name: str, job, workspace: str) -> LevelResult:
        r4 = self.s4_terminate(name, job)
        t0 = time.perf_counter()
        qdir = os.path.join(self.control_dir, "quarantine", name)
        os.makedirs(os.path.dirname(qdir), exist_ok=True)
        moved = False
        if os.path.isdir(workspace):
            shutil.move(workspace, qdir)
            moved = True
        with open(self.lock, "w", encoding="utf-8") as f:
            json.dump({"worker": name, "at": time.time(), "cleared_by": "CJ only"}, f)
        try:
            self.start(name, ["noop"], workspace)
            refused = False
        except PermissionError:
            refused = True
        return self._rec("S5", name, r4.verified and refused, t0, workspace_moved=moved,
                         restart_refused=refused, s4_verified=r4.verified)

    def clear_quarantine(self, typed: str) -> bool:
        """CJ only, typed confirmation. Evidence stays in control_dir/quarantine."""
        if typed.strip() != "CLEAR QUARANTINE" or not os.path.exists(self.lock):
            return False
        os.remove(self.lock)
        return True
