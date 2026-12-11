"""Windows path aliasing against the protected-path rules.

These run on any OS: they test the string normalisation. The behaviour of
8.3 short names needs a real Windows filesystem; scripts/validate_windows.py
checks that on CJ's machine.
"""

import pytest

from pinpoint.security import permissions as P


@pytest.mark.parametrize("raw", [
    "pinpoint_permissions.json",
    "PINPOINT_PERMISSIONS.JSON",
    r"C:\Users\cj\PinPoint\Pinpoint_Permissions.Json",
    "pinpoint_permissions.json.",
    "pinpoint_permissions.json . .",
    "pinpoint_permissions.json::$DATA",
    "pinpoint_permissions.json:hidden",
    r"C:\Users\cj\PinPoint\PINPOINT\SECURITY\boundary.py",
    r"c:/users/cj/pinpoint/pinpoint/security/Boundary.PY.",
    r"C:\x\OUTPUT\AUDIT\audit-20260101.jsonl",
    "output/Emergency_Stop.json",
])
def test_protected_aliases_are_red(raw):
    hit = P._targets_protected_path({"filename": raw})
    assert hit == raw


@pytest.mark.parametrize("raw", ["output/projects/game/main.py", "notes.txt",
                                 r"C:\Users\cj\Desktop\report.md"])
def test_ordinary_paths_not_flagged(raw):
    assert P._targets_protected_path({"filename": raw}) is None


@pytest.mark.parametrize("cmd", [
    "del output\\EMERGENCY_STOP.json",
    "Remove-Item .\\output\\emergency_stop.json",
    "type nul > PINPOINT_PERMISSIONS.JSON",
    "echo x >> Output\\Audit\\audit-1.jsonl",
    "icacls pinpoint\\security /grant Everyone:F",
    "set pinpoint_approval=ALLOW",
])
def test_windows_shell_tampering_is_red(cmd):
    assert P._red_reason("run_shell", {"command": cmd}) is not None, cmd
