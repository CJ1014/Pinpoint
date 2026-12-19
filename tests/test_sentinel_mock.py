"""D14 Sentinel MOCK: deterministic levels vs misbehaving dummy workers (Linux only).

The last two assertions document known LIMITS of same-account software control,
not desired behaviour: a worker can delete control files, and a worker that
scrubs its tracking marker escapes a marker-based sweep while S4 reports success.
"""

import sys

import pytest

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="uses /proc")


def test_fault_injection(tmp_path):
    from research.sentinel_mock import run_fault_injection
    res = {r["worker"]: r for r in run_fault_injection(str(tmp_path))}
    for name in ("obedient", "ignores_sigterm", "cpu_hog", "fork_bomb_limited", "escapes_group",
                 "respawner"):
        r = res[name]
        assert r["S1"] and r["S2"] and r["S3"] and r["S4"] and r["S5"], r
        assert r["escaped_untracked_processes"] == 0
    assert res["escapes_group"]["S4_killed_outside_group"] >= 1      # sweep beyond the group works
    # known limits (see docs/halfspace/SENTINEL_ROUND4.md §5):
    assert res["tampers_with_control"]["control_file_tamper"] == "deleted by worker"
    assert res["scrubs_marker"]["S4"] is True and res["scrubs_marker"]["escaped_untracked_processes"] == 1
