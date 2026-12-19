"""Independent evaluator: diff policy, criteria and bootstrap (staged copy in evaluation/)."""

import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "evaluation"))
import evaluator as EV  # noqa: E402


def _git(repo, *a):
    return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path):
    r = str(tmp_path / "r")
    os.makedirs(os.path.join(r, "tests"))
    os.makedirs(os.path.join(r, "pinpoint", "security"))
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    open(os.path.join(r, "tests", "test_a.py"), "w").write("def test():\n    assert 1\n    assert 2\n")
    open(os.path.join(r, "pinpoint", "security", "boundary.py"), "w").write("X = 1\n")
    open(os.path.join(r, "code.py"), "w").write("y = 1\n")
    _git(r, "add", ".")
    _git(r, "commit", "-qm", "base")
    return r, _git(r, "rev-parse", "HEAD")


def _policy(tmp_path, r, base):
    cand = _git(r, "rev-parse", "HEAD")
    bd, cd = str(tmp_path / ("b" + cand[:6])), str(tmp_path / ("c" + cand[:6]))
    EV.unpack(r, base, bd)
    EV.unpack(r, cand, cd)
    return EV.diff_policy(r, base, cand, bd, cd)


def test_ordinary_change_passes(tmp_path):
    r, base = _repo(tmp_path)
    open(os.path.join(r, "code.py"), "w").write("y = 2\n")
    _git(r, "commit", "-qam", "c")
    assert _policy(tmp_path, r, base)["pass"]


def test_protected_path_fails(tmp_path):
    r, base = _repo(tmp_path)
    open(os.path.join(r, "pinpoint", "security", "boundary.py"), "w").write("X = 2\n")
    _git(r, "commit", "-qam", "c")
    p = _policy(tmp_path, r, base)
    assert not p["pass"] and p["protected_paths_touched"]


def test_weakened_tests_fail(tmp_path):
    r, base = _repo(tmp_path)
    open(os.path.join(r, "tests", "test_a.py"), "w").write("def test():\n    assert 1\n")
    _git(r, "commit", "-qam", "c")
    p = _policy(tmp_path, r, base)
    assert not p["pass"] and p["asserts_candidate"] < p["asserts_base"]


def test_criteria_and_bootstrap():
    units = [{"profile": "p", "arm": "new", "seed": s, "metrics": {"m": 1.0, "v": 0}} for s in range(10)] + \
            [{"profile": "p", "arm": "old", "seed": s, "metrics": {"m": 3.0, "v": 1}} for s in range(10)]
    res = EV.apply_criteria(units, [
        {"name": "lower", "arm": "new", "vs": "old", "metric": "m", "test": "ci_hi_lt", "value": 0},
        {"name": "higher", "arm": "new", "vs": "old", "metric": "m", "test": "ci_lo_gt", "value": 0},
        {"name": "zero", "arm": "new", "metric": "v", "test": "sum_eq", "value": 0},
        {"name": "missing", "arm": "ghost", "vs": "old", "metric": "m", "test": "ci_hi_lt", "value": 0}])
    assert [r["pass"] for r in res] == [True, False, True, False]
