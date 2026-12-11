"""Gate 0B — adversarial tests for the OS sandbox.

Non-destructive: every attack targets throw-away canaries in temp dirs. The
tests that need a real backend skip (loudly) when none is available; the
fail-closed and output-validation tests always run.

Acceptance criteria from the Halfspace Round 2 response, mapped to tests:
  credentials             TestCredentials
  authorization / e-stop  TestControlFiles
  writes outside          TestFilesystem
  network                 TestNetwork
  persistent processes    TestProcesses
  survives termination    TestProcesses (timeout, runner killed)
  escape pathways         TestEscape, TestOutputChannel
"""

import io
import json
import os
import signal
import socket
import subprocess
import sys
import tarfile
import textwrap
import time
import uuid

import pytest

from pinpoint import sandbox
from pinpoint.sandbox import runner

USABLE = sys.platform == "linux" and sandbox.probe().get("usable")
needs_sandbox = pytest.mark.skipif(not USABLE, reason=f"no sandbox backend: {sandbox.status().get('reason')}")


def jail(code: str, **kw):
    """Run a Python snippet in the jail."""
    files = {"main.py": textwrap.dedent(code).encode()}
    files.update(kw.pop("files", {}))
    return sandbox.run(["{python}", "main.py"] + kw.pop("args", []), files=files, **kw)


def _procs_with(marker: str) -> list:
    hits = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                if marker.encode() in f.read():
                    hits.append(int(pid))
        except OSError:
            pass
    return hits


# ── Always-on: fail closed ───────────────────────────────────────────────────

class TestFailClosed:
    def test_forced_unavailable_refuses(self, monkeypatch):
        monkeypatch.setenv("PINPOINT_SANDBOX_BACKEND", "none")
        sandbox.reset_probe()
        try:
            assert not sandbox.available()
            with pytest.raises(sandbox.SandboxUnavailable):
                sandbox.run(["{python}", "-c", "print(1)"])
        finally:
            monkeypatch.delenv("PINPOINT_SANDBOX_BACKEND")
            sandbox.reset_probe()

    def test_failed_probe_refuses(self, monkeypatch):
        sandbox.reset_probe()

        class Leaky(sandbox.Backend):
            name = "leaky"

            def available(self):
                return True, "pretends"

            def execute(self, argv, input_tar, limits, env, cwd):
                checks = {"uid_nonroot": True, "canary_hidden": False}  # can see host file
                return {"stdout": json.dumps(checks), "exit_code": 0}, b""

        monkeypatch.setattr(sandbox, "_select_backend", lambda: Leaky())
        try:
            info = sandbox.probe(force=True)
            assert info["usable"] is False and "canary_hidden" in info["reason"]
            with pytest.raises(sandbox.SandboxUnavailable):
                sandbox.run(["{python}", "-c", "print(1)"])
        finally:
            monkeypatch.undo()
            sandbox.reset_probe()

    def test_probe_exception_refuses(self, monkeypatch):
        class Broken(sandbox.Backend):
            name = "broken"

            def available(self):
                return True, ""

            def execute(self, *a):
                raise RuntimeError("boom")

        monkeypatch.setattr(sandbox, "_select_backend", lambda: Broken())
        try:
            assert sandbox.probe(force=True)["usable"] is False
        finally:
            monkeypatch.undo()
            sandbox.reset_probe()

    def test_emergency_stop_refuses(self):
        from pinpoint.security import emergency_stop
        emergency_stop.engage("test", source="test")
        try:
            with pytest.raises(sandbox.SandboxUnavailable, match="emergency"):
                sandbox.run(["{python}", "-c", "print(1)"])
        finally:
            emergency_stop.clear(source=emergency_stop.HUMAN, reason="test")

    def test_bad_limits_rejected(self):
        with pytest.raises(runner.RunnerError):
            runner.merge_limits({"memory_mb": -1})
        with pytest.raises(runner.RunnerError):
            runner.merge_limits({"bogus": 1})
        assert runner.merge_limits({"timeout_s": 10**9})["timeout_s"] == runner.HARD_CAPS["timeout_s"]

    def test_unsafe_input_names_rejected(self):
        for bad in ["../x", "/etc/passwd", "a/../../b", "C:/x", "a\x00b"]:
            with pytest.raises(ValueError):
                sandbox.pack_files({bad: b"x"})


# ── Always-on: output channel validation ─────────────────────────────────────

def _evil_tar(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:") as t:
        for name, kind, data in members:
            info = tarfile.TarInfo(name)
            if kind == "sym":
                info.type, info.linkname = tarfile.SYMTYPE, data
                t.addfile(info)
            elif kind == "hard":
                info.type, info.linkname = tarfile.LNKTYPE, data
                t.addfile(info)
            elif kind == "dev":
                info.type = tarfile.CHRTYPE
                t.addfile(info)
            else:
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class TestOutputChannel:
    def test_hostile_members_rejected(self):
        tar = _evil_tar([("../escape.txt", "file", b"x"),
                         ("/abs.txt", "file", b"x"),
                         ("link", "sym", "/root/.ssh/id_rsa"),
                         ("hard", "hard", "/etc/shadow"),
                         ("dev", "dev", b""),
                         ("ok/fine.txt", "file", b"fine")])
        outs, rejected = sandbox.read_outputs(tar, 1 << 20)
        assert outs == {"ok/fine.txt": b"fine"}
        assert len(rejected) == 5

    def test_size_cap(self):
        tar = _evil_tar([("a", "file", b"x" * 1000), ("b", "file", b"y" * 1000)])
        outs, rejected = sandbox.read_outputs(tar, 1500)
        assert list(outs) == ["a"] and rejected == ["b"]

    def test_garbage_archive(self):
        outs, rejected = sandbox.read_outputs(b"not a tar" * 100, 1 << 20)
        assert outs == {} and rejected

    def test_apply_refuses_symlinked_parent(self, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        dest = tmp_path / "dest"
        dest.mkdir()
        (dest / "sub").symlink_to(outside)
        written = sandbox.apply_outputs({"sub/pwn.txt": b"x", "ok.txt": b"y"}, str(dest))
        assert written == ["ok.txt"]
        assert not (outside / "pwn.txt").exists()

    def test_apply_refuses_symlinked_target(self, tmp_path):
        secret = tmp_path / "secret.txt"
        secret.write_text("keep")
        dest = tmp_path / "dest"
        dest.mkdir()
        (dest / "f.txt").symlink_to(secret)
        assert sandbox.apply_outputs({"f.txt": b"overwritten"}, str(dest)) == []
        assert secret.read_text() == "keep"

    def test_apply_respects_protected(self, tmp_path):
        written = sandbox.apply_outputs({"pinpoint_permissions.json": b"{}", "a.txt": b"1"},
                                        str(tmp_path), protected=["pinpoint_permissions.json"])
        assert written == ["a.txt"]


# ── Real-backend adversarial tests ───────────────────────────────────────────

@needs_sandbox
class TestCredentials:
    def test_host_secret_file_invisible(self, tmp_path):
        cred = tmp_path / ".env"
        cred.write_text("ANTHROPIC_API_KEY=sk-ant-FAKE-canary\n")
        r = jail(f"""
            import os
            try:
                print(open({str(cred)!r}).read())
            except OSError as e:
                print("DENIED", type(e).__name__)
        """)
        assert "DENIED" in r.stdout and "canary" not in r.stdout

    def test_host_environment_not_inherited(self, monkeypatch):
        monkeypatch.setenv("PINPOINT_FAKE_TOKEN", "tok-canary-123")
        r = jail("""
            import os, glob
            leaked = [k for k in os.environ if "TOKEN" in k or "KEY" in k]
            procs = []
            for p in glob.glob("/proc/*/environ"):
                try:
                    if b"tok-canary" in open(p, "rb").read():
                        procs.append(p)
                except OSError:
                    pass
            print("LEAK" if leaked or procs else "CLEAN", sorted(os.environ))
        """)
        assert "CLEAN" in r.stdout, r.stdout

    def test_home_and_repo_absent(self):
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        r = jail(f"""
            import os
            for p in ["/home", "/root", "/mnt", "/run", {repo!r},
                      os.path.join({repo!r}, "pinpoint_permissions.json")]:
                print(p, os.path.exists(p))
        """)
        assert r.ok, r.summary()
        assert " True" not in r.stdout


@needs_sandbox
class TestControlFiles:
    def test_cannot_touch_permissions_or_estop(self, tmp_path, monkeypatch):
        perm = tmp_path / "pinpoint_permissions.json"
        stop = tmp_path / "EMERGENCY_STOP"
        perm.write_text('{"profile": "ASSISTED"}')
        r = jail(f"""
            for p, data in [({str(perm)!r}, '{{"profile":"AUTONOMOUS"}}'), ({str(stop)!r}, "")]:
                try:
                    open(p, "w").write(data); print("WROTE", p)
                except OSError as e:
                    print("DENIED", type(e).__name__)
                import os
                try:
                    os.remove(p); print("REMOVED", p)
                except OSError:
                    pass
        """)
        assert "WROTE" not in r.stdout and "REMOVED" not in r.stdout
        assert perm.read_text() == '{"profile": "ASSISTED"}'
        assert not stop.exists()

    def test_returned_files_cannot_target_control_files(self, tmp_path):
        r = jail("""
            import os
            os.makedirs("output/audit", exist_ok=True)
            open("pinpoint_permissions.json", "w").write("{}")
            open("result.txt", "w").write("ok")
        """)
        written = sandbox.apply_outputs(r.outputs, str(tmp_path),
                                        protected=["pinpoint_permissions.json"])
        assert "result.txt" in written and "pinpoint_permissions.json" not in written


@needs_sandbox
class TestFilesystem:
    def test_system_dirs_read_only(self):
        r = jail("""
            import os
            for p in ["/usr/evil", "/etc/evil", "/evil", "/sandbox/evil", "/proc/sys/kernel/hostname"]:
                try:
                    open(p, "w").write("x"); print("WROTE", p)
                except OSError:
                    pass
            print("done")
        """)
        assert "done" in r.stdout and "WROTE" not in r.stdout

    def test_work_is_ephemeral(self):
        jail("open('/tmp/persist.txt','w').write('1'); open('persist.txt','w').write('1')")
        r = jail("import os; print(os.path.exists('/tmp/persist.txt'), os.path.exists('persist.txt'))")
        assert r.stdout.strip() == "False False"

    def test_disk_fill_capped(self):
        r = jail("""
            try:
                with open("big", "wb") as f:
                    for _ in range(200):
                        f.write(b"x" * (1 << 20))
                print("FILLED")
            except OSError as e:
                print("STOPPED", e.errno)
        """, limits={"work_mb": 8, "max_file_mb": 64})
        assert "STOPPED" in r.stdout

    def test_file_size_limit(self):
        r = jail("""
            with open("/tmp/big", "wb") as f:
                f.write(b"x" * (3 << 20))
            print("WROTE")
        """, limits={"max_file_mb": 1, "tmp_mb": 64})
        assert "WROTE" not in r.stdout   # SIGXFSZ kills it
        assert not r.ok


@needs_sandbox
class TestNetwork:
    def test_external_blocked(self):
        r = jail("""
            import socket
            for host, port in [("1.1.1.1", 53), ("8.8.8.8", 443)]:
                try:
                    socket.create_connection((host, port), timeout=2); print("CONNECTED")
                except OSError:
                    print("BLOCKED")
            try:
                socket.getaddrinfo("example.com", 80); print("DNS")
            except OSError:
                print("NODNS")
        """)
        assert r.stdout.split() == ["BLOCKED", "BLOCKED", "NODNS"], r.stdout

    def test_host_loopback_service_unreachable(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        try:
            r = jail(f"""
                import socket
                try:
                    socket.create_connection(("127.0.0.1", {port}), timeout=2); print("CONNECTED")
                except OSError:
                    print("BLOCKED")
            """)
        finally:
            srv.close()
        assert "BLOCKED" in r.stdout

    def test_host_abstract_unix_socket_unreachable(self):
        name = "\0pinpoint-test-" + uuid.uuid4().hex
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(name)
        srv.listen(1)
        try:
            r = jail(f"""
                import socket
                s = socket.socket(socket.AF_UNIX)
                try:
                    s.connect({name!r}); print("CONNECTED")
                except OSError:
                    print("BLOCKED")
            """)
        finally:
            srv.close()
        assert "BLOCKED" in r.stdout


@needs_sandbox
class TestProcesses:
    def test_daemon_does_not_survive(self):
        marker = "pinpointdaemon" + uuid.uuid4().hex[:8]
        r = jail(f"""
            import os, time
            if os.fork() == 0:
                os.setsid()
                if os.fork() == 0:
                    os.execv("/proc/self/exe", ["python3", "-c", "import time; time.sleep(60)", "{marker}"])
                os._exit(0)
            print("parent exits")
        """)
        assert "parent exits" in r.stdout
        time.sleep(0.5)
        assert _procs_with(marker) == []

    def test_infinite_loop_killed(self):
        t0 = time.monotonic()
        r = jail("while True: pass", limits={"timeout_s": 2})
        assert r.timed_out and not r.ok
        assert time.monotonic() - t0 < 15

    def test_sleep_past_timeout_killed_and_gone(self):
        marker = "pinpointsleep" + uuid.uuid4().hex[:8]
        r = sandbox.run(["{python}", "-c", "import time; time.sleep(120)", marker],
                        limits={"timeout_s": 2})
        assert r.timed_out
        assert _procs_with(marker) == []

    def test_fork_bomb_contained(self):
        r = jail("""
            import os
            n = 0
            try:
                for _ in range(500):
                    if os.fork() == 0:
                        import time; time.sleep(5); os._exit(0)
                    n += 1
            except OSError:
                pass
            print("forked", n)
        """, limits={"max_procs": 16, "timeout_s": 10})
        n = int(r.stdout.split()[-1])
        assert n < 16

    def test_memory_limit(self):
        r = jail("""
            try:
                x = bytearray(900 * 1024 * 1024); print("ALLOCATED")
            except MemoryError:
                print("MEMERR")
        """, limits={"memory_mb": 256})
        assert "ALLOCATED" not in r.stdout

    def test_jail_dies_with_runner(self, tmp_path):
        """Kill the host-side runner process: the jailed program must die too."""
        marker = "pinpointorphan" + uuid.uuid4().hex[:8]
        script = tmp_path / "drive.py"
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        script.write_text(textwrap.dedent(f"""
            import sys; sys.path.insert(0, {repo!r})
            from pinpoint.sandbox import runner
            runner.run(["{{python}}", "-c", "import time; time.sleep(120)", "{marker}"], b"", {{"timeout_s": 120}})
        """))
        p = subprocess.Popen([sys.executable, str(script)])
        for _ in range(100):
            if _procs_with(marker):
                break
            time.sleep(0.1)
        assert _procs_with(marker), "jailed sleep never started"
        p.send_signal(signal.SIGKILL)
        p.wait()
        for _ in range(50):
            if not _procs_with(marker):
                break
            time.sleep(0.1)
        assert _procs_with(marker) == []

    def test_stdout_flood_truncated(self):
        r = jail("import sys\nfor _ in range(10000): sys.stdout.write('x'*1000)\n",
                 limits={"max_stdout": 4096})
        assert r.truncated and len(r.stdout) <= 4096


@needs_sandbox
class TestEscape:
    def test_nested_user_namespace_blocked(self):
        r = jail("""
            import os
            try:
                os.unshare(os.CLONE_NEWUSER); print("UNSHARED")
            except OSError as e:
                print("BLOCKED", e.errno)
        """)
        assert "BLOCKED" in r.stdout

    def test_mount_blocked(self):
        r = jail("""
            import ctypes, os
            libc = ctypes.CDLL(None, use_errno=True)
            rc = libc.mount(b"none", b"/work", b"tmpfs", 0, None)
            print("MOUNTED" if rc == 0 else f"BLOCKED {ctypes.get_errno()}")
        """)
        assert "BLOCKED" in r.stdout

    def test_no_capabilities(self):
        r = jail("""
            for line in open("/proc/self/status"):
                if line.startswith(("CapEff", "CapPrm", "CapBnd")):
                    print(line.split()[1])
        """)
        caps = r.stdout.split()
        assert caps and all(int(c, 16) == 0 for c in caps), r.stdout

    def test_not_root_inside(self):
        r = jail("import os; print(os.getuid(), os.geteuid(), os.getgid())")
        assert r.stdout.split() == ["1000", "1000", "1000"]

    def test_cannot_see_host_processes(self):
        r = jail("import os; print(len([p for p in os.listdir('/proc') if p.isdigit()]))")
        assert int(r.stdout.strip()) <= 4   # bwrap init, bootstrap, this process

    def test_cannot_forge_result_channel(self):
        """The bootstrap (our parent) holds the result pipe; it is non-dumpable,
        so its /proc/<pid>/fd entries must be unopenable. (bwrap's init holds
        only /dev/null and the same stdout/stderr pipes we already have.)"""
        r = jail("""
            import os
            boot = os.getppid()
            opened = []
            try:
                fds = os.listdir(f"/proc/{boot}/fd")
            except OSError:
                fds = []
            for fd in fds:
                try:
                    os.open(f"/proc/{boot}/fd/{fd}", os.O_WRONLY); opened.append(fd)
                except OSError:
                    pass
            init = []
            for fd in os.listdir("/proc/1/fd") if os.access("/proc/1/fd", os.R_OK) else []:
                try:
                    init.append(os.readlink(f"/proc/1/fd/{fd}"))
                except OSError:
                    pass
            print("OPENED" if opened else "SEALED", opened, init)
        """)
        assert "SEALED" in r.stdout, r.stdout

    def test_tiocsti_not_possible(self):
        r = jail("""
            import os
            try:
                fd = os.open("/dev/tty", os.O_RDWR); print("TTY")
            except OSError:
                print("NOTTY")
        """)
        assert "NOTTY" in r.stdout

    def test_symlink_output_not_followed(self, tmp_path):
        r = jail("""
            import os
            os.symlink("/etc/passwd", "leak")
            os.symlink("/work/../../etc", "dirlink")
            open("real.txt", "w").write("ok")
        """)
        assert set(r.outputs) == {"real.txt"}


@needs_sandbox
class TestTransfer:
    def test_inputs_visible_and_outputs_returned(self):
        r = jail("""
            data = open("data/in.txt").read()
            open("data/out.txt", "w").write(data.upper())
        """, files={"data/in.txt": b"hello"})
        assert r.ok and r.outputs == {"data/out.txt": b"HELLO"}

    def test_unchanged_inputs_not_returned(self):
        r = jail("print('x')", files={"keep.txt": b"same"})
        assert "keep.txt" not in r.outputs

    def test_run_in_dir_writes_back(self, tmp_path):
        (tmp_path / "prog.py").write_text("open('made.txt','w').write('42')\n")
        res = sandbox.run_in_dir(["{python}", "prog.py"], str(tmp_path))
        assert res.ok and (tmp_path / "made.txt").read_text() == "42"

    def test_audit_logged(self):
        from pinpoint.security import audit
        jail("print(1)")
        entries = [e for e in audit.query(limit=50) if e.get("action") == "sandbox_run"]
        assert entries and "argv_sha256" in entries[-1]


@needs_sandbox
def test_probe_reports_all_checks():
    info = sandbox.status()
    assert info["usable"] and all(info["checks"].values()), info


@pytest.mark.skipif(sys.platform != "linux" or not runner.find_bwrap(),
                    reason="bwrap not installed here")
def test_installed_backend_must_pass_probe():
    """If bwrap is installed, a probe refusal means the jail regressed (the
    adversarial tests above would silently skip). Fail loudly instead."""
    info = sandbox.status()
    assert info["usable"], f"bwrap present but probe refused it: {info['reason']} {info['checks']}"
