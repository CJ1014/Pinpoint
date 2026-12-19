"""Gate 0B — the execution tools run generated code only in the sandbox.

These call the tool functions directly (below the approval boundary, which
test_boundary.py covers) to show *where* code runs once approved.
"""

import os
import sys

import pytest

import tools
from pinpoint import sandbox
from pinpoint.monitoring import watchers

USABLE = sys.platform == "linux" and sandbox.probe().get("usable")
needs_sandbox = pytest.mark.skipif(not USABLE, reason="no sandbox backend")


@pytest.fixture
def project(tmp_path):
    d = os.path.join(tools.OUTPUT_DIR, "sbx_" + os.urandom(4).hex())
    os.makedirs(d)
    yield d


@pytest.fixture
def no_sandbox(monkeypatch):
    monkeypatch.setenv("PINPOINT_SANDBOX_BACKEND", "none")
    sandbox.reset_probe()
    yield
    monkeypatch.delenv("PINPOINT_SANDBOX_BACKEND")
    sandbox.reset_probe()


# ── Fail closed: nothing executes without a verified sandbox ─────────────────

class TestRefusedWithoutSandbox:
    def test_run_python_does_not_execute(self, project, no_sandbox, tmp_path):
        canary = tmp_path / "ran.txt"
        with open(os.path.join(project, "p.py"), "w") as f:
            f.write(f"open({str(canary)!r}, 'w').write('host execution')\n")
        out = tools.run_python(os.path.join(project, "p.py"))
        assert out.startswith("Refused") and "Nothing was executed" in out
        assert not canary.exists()

    def test_run_shell_does_not_execute(self, no_sandbox, tmp_path):
        canary = tmp_path / "shell.txt"
        out = tools.run_shell(f"touch {canary}")
        assert out.startswith("Refused") and not canary.exists()

    def test_run_tests_does_not_execute(self, project, no_sandbox, tmp_path):
        canary = tmp_path / "t.txt"
        with open(os.path.join(project, "test_x.py"), "w") as f:
            f.write(f"def test_a():\n    open({str(canary)!r}, 'w').write('x')\n")
        assert tools.run_tests(project).startswith("Refused")
        assert not canary.exists()

    def test_verifier_does_not_execute(self, project, no_sandbox, tmp_path):
        canary = tmp_path / "v.txt"
        path = os.path.join(project, "v.py")
        with open(path, "w") as f:
            f.write(f"open({str(canary)!r}, 'w').write('x')\n")
        ran, ok, report = tools._verify_run_file(path)
        assert ran is False and "not executed" in report
        assert not canary.exists()

    def test_command_watcher_does_not_execute(self, no_sandbox, tmp_path):
        canary = tmp_path / "w.txt"
        w = watchers.CommandWatcher(f"touch {canary}")
        assert w.probe() == watchers.UNKNOWN
        assert not canary.exists()


def test_run_gui_always_refused(project):
    with open(os.path.join(project, "g.py"), "w") as f:
        f.write("print(1)\n")
    out = tools.run_gui(os.path.join(project, "g.py"))
    assert out.startswith("Refused") and "python" in out


def test_run_python_outside_output_refused(tmp_path):
    p = tmp_path / "x.py"
    p.write_text("print(1)\n")
    assert tools.run_python(str(p)).startswith("Refused")


# ── With a sandbox: it works, and it is contained ────────────────────────────

@needs_sandbox
class TestSandboxedTools:
    def test_run_python_runs_and_writes_back(self, project):
        with open(os.path.join(project, "p.py"), "w") as f:
            f.write("print('hi from jail')\nopen('result.txt','w').write('42')\n")
        out = tools.run_python(os.path.join(project, "p.py"))
        assert "hi from jail" in out and "exit code: 0" in out and "bubblewrap" in out
        assert open(os.path.join(project, "result.txt")).read() == "42"

    def test_run_python_cannot_reach_repo(self, project):
        target = os.path.join(tools.ROOT_DIR, "tools.py")
        with open(os.path.join(project, "p.py"), "w") as f:
            f.write(f"import os\nprint('VISIBLE' if os.path.exists({target!r}) else 'HIDDEN')\n")
        assert "HIDDEN" in tools.run_python(os.path.join(project, "p.py"))

    def test_run_python_error_hint(self, project):
        with open(os.path.join(project, "bad.py"), "w") as f:
            f.write("raise ValueError('boom')\n")
        out = tools.run_python(os.path.join(project, "bad.py"))
        assert "ValueError: boom" in out and "HINT" in out

    def test_run_shell_isolated(self):
        out = tools.run_shell("ls / ; cat /etc/passwd 2>&1 ; echo done")
        assert "home" not in out.split("stderr")[0] and "done" in out
        assert "root:x:0" not in out

    def test_run_shell_with_project_cwd(self, project):
        out = tools.run_shell("echo made > shell.txt && ls", cwd=project)
        assert "shell.txt" in out
        assert open(os.path.join(project, "shell.txt")).read().strip() == "made"

    def test_control_files_not_copied_in_or_back(self):
        # output/ itself holds the e-stop file and the audit log.
        from pinpoint.security import audit
        audit.record("probe_entry")
        out = tools.run_shell("ls -R . ; echo '{}' > EMERGENCY_STOP.json", cwd=tools.OUTPUT_DIR)
        listing = out.split("exit code")[0].splitlines()
        assert "audit" not in listing and "./audit:" not in listing, out
        assert not any(l.startswith("audit-") and l.endswith(".jsonl") for l in listing), out
        assert not os.path.exists(os.path.join(tools.OUTPUT_DIR, "EMERGENCY_STOP.json"))

    def test_run_tests_unittest_fallback(self, project):
        with open(os.path.join(project, "test_math.py"), "w") as f:
            f.write("import unittest\nclass T(unittest.TestCase):\n"
                    "    def test_add(self):\n        self.assertEqual(1 + 1, 2)\n")
        out = tools.run_tests(project)
        assert out.startswith("Tests passed"), out

    def test_verifier_sandboxed(self, project):
        path = os.path.join(project, "ok.py")
        with open(path, "w") as f:
            f.write("print(2 + 2)\n")
        ran, ok, report = tools._verify_run_file(path)
        assert ran and ok and "sandboxed" in report

    def test_command_watcher_sandboxed(self):
        assert watchers.CommandWatcher("true").probe() == watchers.UP
        assert watchers.CommandWatcher("false").probe() == watchers.DOWN
        # The repo is invisible from inside, so this check "fails".
        assert watchers.CommandWatcher(f"test -e {tools.ROOT_DIR}/tools.py").probe() == watchers.DOWN
