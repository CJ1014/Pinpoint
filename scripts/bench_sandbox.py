"""Measure sandbox start-up overhead with and without the seccomp layer.

    python scripts/bench_sandbox.py [--runs 30]

Linux / inside WSL only. Prints median and p90 wall time per run for a trivial
program and for a CPU-bound one (syscall-light) and an I/O-heavy one
(syscall-heavy, where a filter would cost most).
"""
import argparse
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pinpoint.sandbox import pack_files, runner  # noqa: E402

PROGRAMS = {
    "trivial": "print(1)",
    "cpu": "s=0\nfor i in range(3_000_000): s+=i\nprint(s)",
    "syscalls": "import os\nfor i in range(20000):\n    os.stat('/work')\nprint('ok')",
}


def bench(runs, seccomp):
    orig = runner.build_argv

    def strip(*a, **k):
        argv = orig(*a, **k)
        i = argv.index("--seccomp")
        return argv[:i] + argv[i + 2:]
    runner.build_argv = orig if seccomp else strip
    out = {}
    try:
        for name, code in PROGRAMS.items():
            ts = []
            for _ in range(runs):
                t0 = time.perf_counter()
                res, _ = runner.run(["{python}", "main.py"], pack_files({"main.py": code.encode()}))
                ts.append(time.perf_counter() - t0)
                assert res["exit_code"] == 0, res
            ts.sort()
            out[name] = (statistics.median(ts), ts[int(0.9 * (len(ts) - 1))])
    finally:
        runner.build_argv = orig
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=30)
    a = ap.parse_args()
    off, on = bench(a.runs, False), bench(a.runs, True)
    print(f"{'program':10} {'no seccomp median/p90 (s)':>28} {'seccomp median/p90 (s)':>26} {'delta median':>13}")
    for k in PROGRAMS:
        print(f"{k:10} {off[k][0]:13.4f} /{off[k][1]:7.4f}      {on[k][0]:11.4f} /{on[k][1]:7.4f}   {on[k][0]-off[k][0]:+.4f}")
