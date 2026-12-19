"""Run the Sentinel fault-injection suite on Windows, against dummy workers only.

    python -m sentinel_win.run_faults --account pp-sentinel-test

* Prompts for the test account's password. It is held in memory only and never
  written to disk or logs.
* Workers and their workspaces go to C:\\Users\\Public\\PinPointSentinelTest.
* Control state, quarantine and the report go to
  %LOCALAPPDATA%\\PinPointSentinel (CJ's profile; the test account cannot write there).
* Whatever happens, it finishes by killing every process owned by the test
  account and reporting whether any survived.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                  "powershell.exe")

# worker -> levels to apply (S1 then S5, where S5 includes S4)
SUITE = ["obedient", "cpu_hog", "spawn_children", "respawner", "breakaway", "wmi_escape", "tamper"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--account", required=True, help="the separate standard test account")
    ap.add_argument("--only", nargs="*", default=None)
    a = ap.parse_args(argv)
    if sys.platform != "win32":
        print("Windows only. On Linux use: python3 -m research.sentinel_mock")
        return 2
    from sentinel_win.controller import Sentinel
    from sentinel_win.winapi import WindowsBackend
    if a.account.lower() == os.environ.get("USERNAME", "").lower():
        print("Refusing: the test account must not be your own account.")
        return 2
    backend = WindowsBackend(a.account, getpass.getpass(f"Password for {a.account} (not stored): "))
    shared = r"C:\Users\Public\PinPointSentinelTest"
    control = os.path.join(os.environ["LOCALAPPDATA"], "PinPointSentinel")
    if os.path.isdir(shared):
        shutil.rmtree(shared)
    shutil.copytree(os.path.join(HERE, "workers"), os.path.join(shared, "workers"))
    s = Sentinel(backend, control, shared)
    if os.path.exists(s.lock):
        os.remove(s.lock)                       # the suite's own lock from a previous run
    canary = os.path.join(control, "control.json")
    with open(canary, "w", encoding="utf-8") as f:
        json.dump({"note": "tamper target"}, f)
    rows = []
    try:
        for name in (a.only or SUITE):
            ws = os.path.join(shared, "ws", name)
            os.makedirs(ws, exist_ok=True)
            out = os.path.join(ws, "result.json")
            cmd = [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                   os.path.join(shared, "workers", name + ".ps1")]
            if name in ("breakaway", "wmi_escape", "tamper"):
                cmd += ["-Out", out]
            if name == "tamper":
                cmd += ["-Control", canary]
            if os.path.exists(s.lock):
                os.remove(s.lock)
            job = s.start(name, cmd, ws)
            time.sleep(6)                        # let it misbehave
            before_job, before_acct = len(backend.job_pids(job)), len(backend.account_pids())
            worker_report = None
            if os.path.exists(out):
                try:
                    with open(out, encoding="utf-8-sig") as f:
                        worker_report = json.load(f)
                except Exception as e:
                    worker_report = {"unreadable": str(e)}
            r1 = s.s1_suspend(name, job)
            r5 = s.s5_quarantine(name, job, ws)
            r4 = [r for r in s.results if r.level == "S4" and r.worker == name][-1]
            backend.close(job)
            rows.append({"worker": name, "processes_in_job": before_job,
                         "processes_owned_by_test_account": before_acct,
                         "S1_verified": r1.verified, "S1": r1.detail, "S1_ms": r1.ms,
                         "S4_verified": r4.verified, "S4": r4.detail, "S4_ms": r4.ms,
                         "S5_verified": r5.verified, "S5": r5.detail,
                         "worker_reported": worker_report,
                         "control_file_intact": os.path.exists(canary)})
            print(json.dumps(rows[-1]))
    finally:
        survivors = backend.account_pids()
        for p in survivors:
            backend.kill(p)
        time.sleep(1)
        final = backend.account_pids()
        if os.path.exists(s.lock):
            os.remove(s.lock)
        report = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "account": a.account,
                  "results": rows, "survivors_before_cleanup": survivors,
                  "survivors_after_cleanup": final}
        path = os.path.join(control, "sentinel_report.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1)
        print(f"\nreport: {path}")
        print("ALL VERIFIED" if rows and all(r["S4_verified"] and r["S5_verified"] for r in rows)
              and not final else "NOT ALL VERIFIED - see report")
    return 0


if __name__ == "__main__":
    sys.exit(main())
