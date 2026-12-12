"""Shared test fixtures.

Every test runs against a throwaway PINPOINT_HOME so no test can read or
clobber CJ's real memory.json, output/, or audit log.
"""

import os
import sys
import tempfile

import pytest

# Modules such as tools.py compute paths at import time. Point PINPOINT_HOME at
# a throwaway directory *before* anything is imported, so a test run can never
# write output/, memory.json or audit logs into the repository.
_SESSION_HOME = tempfile.mkdtemp(prefix="pinpoint-test-home-")
os.environ["PINPOINT_HOME"] = _SESSION_HOME
os.environ.setdefault("PINPOINT_APPROVAL", "ask")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Redirect all PinPoint state into a temp dir for the duration of a test."""
    monkeypatch.setenv("PINPOINT_HOME", str(tmp_path))
    os.makedirs(tmp_path / "output", exist_ok=True)
    try:
        from pinpoint.security import boundary, emergency_stop
        boundary.reset_for_tests()
        emergency_stop._flag.clear()
    except Exception:
        pass
    yield tmp_path


@pytest.fixture
def cj_approves():
    """CJ approves every approval request (for tests about something else).

    Policy itself is tested in tests/test_boundary.py, which never uses this.
    """
    from pinpoint.security import approval
    approval.set_hook(lambda req: True)
    yield
    approval.reset_for_tests()
