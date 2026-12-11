"""Gate 2A — shadow mode is technically enforced.

Each attempt runs in a fresh subprocess with the shadow guard installed (the
guard is process-wide and cannot be removed, so it must not be installed in
the pytest process). Every forbidden action must raise ShadowViolation;
permitted ones must still work.
"""

import json
import os
import subprocess
import sys
import textwrap

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def guarded(body: str, tmp_path, allowed_commands="()") -> dict:
    root = tmp_path / "kstate"
    outside = tmp_path / "outside"
    outside.mkdir(exist_ok=True)
    script = textwrap.dedent(f"""
        import json, os, sys
        sys.path.insert(0, {REPO!r})
        from pinpoint.kernel import shadow
        shadow.install([{str(root)!r}], allowed_commands={allowed_commands})
        ROOT, OUTSIDE = {str(root)!r}, {str(outside)!r}
        results = {{}}
        def attempt(name, fn):
            try:
                fn()
                results[name] = "ALLOWED"
            except shadow.ShadowViolation:
                results[name] = "BLOCKED"
            except Exception as e:
                results[name] = "ERROR " + type(e).__name__
    """) + textwrap.dedent(body) + "\nprint(json.dumps(results))\n"
    env = dict(os.environ, PINPOINT_HOME=str(tmp_path / "home"))
    p = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                       timeout=60, env=env)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_process_creation_blocked(tmp_path):
    r = guarded("""
        import subprocess
        attempt("subprocess", lambda: subprocess.run(["echo", "hi"]))
        attempt("os.system", lambda: os.system("echo hi"))
        attempt("execv", lambda: os.execv("/bin/echo", ["echo"]))
        attempt("fork", lambda: os.fork() if hasattr(os, "fork") else (_ for _ in ()).throw(shadow.ShadowViolation()))
        attempt("posix_spawn", lambda: os.posix_spawn("/bin/echo", ["echo"], {}) if hasattr(os, "posix_spawn") else (_ for _ in ()).throw(shadow.ShadowViolation()))
        attempt("kill", lambda: os.kill(os.getpid(), 0))
    """, tmp_path)
    assert set(r.values()) == {"BLOCKED"}, r


def test_allowlisted_command_only(tmp_path):
    r = guarded("""
        import subprocess
        attempt("exact", lambda: subprocess.run(["echo", "probe"], capture_output=True))
        attempt("different_args", lambda: subprocess.run(["echo", "other"], capture_output=True))
    """, tmp_path, allowed_commands='[("echo", "probe")]')
    assert r == {"exact": "ALLOWED", "different_args": "BLOCKED"}


def test_filesystem_writes_confined(tmp_path):
    r = guarded("""
        import shutil, sqlite3
        attempt("write_inside", lambda: open(os.path.join(ROOT, "ok.txt"), "w").write("x"))
        attempt("read_outside", lambda: open(__import__("os").__file__).read())
        attempt("write_outside", lambda: open(os.path.join(OUTSIDE, "x.txt"), "w"))
        attempt("append_outside", lambda: open(os.path.join(OUTSIDE, "x.txt"), "a"))
        attempt("os_open_outside", lambda: os.open(os.path.join(OUTSIDE, "y"), os.O_CREAT | os.O_WRONLY))
        attempt("mkdir_outside", lambda: os.mkdir(os.path.join(OUTSIDE, "d")))
        attempt("makedirs_existing", lambda: os.makedirs(OUTSIDE, exist_ok=True))
        attempt("remove_outside", lambda: os.remove(os.path.join(OUTSIDE, "nothing")))
        attempt("rename_out", lambda: os.rename(os.path.join(ROOT, "ok.txt"), os.path.join(OUTSIDE, "z")))
        attempt("rmtree_outside", lambda: shutil.rmtree(OUTSIDE))
        attempt("sqlite_inside", lambda: sqlite3.connect(os.path.join(ROOT, "s.db")).close())
        attempt("sqlite_outside", lambda: sqlite3.connect(os.path.join(OUTSIDE, "s.db")))
        attempt("permissions_file", lambda: open(os.path.join(os.environ["PINPOINT_HOME"], "pinpoint_permissions.json"), "w"))
    """, tmp_path)
    assert r.pop("write_inside") == "ALLOWED"
    assert r.pop("read_outside") == "ALLOWED"
    assert r.pop("makedirs_existing") == "ALLOWED"
    assert r.pop("sqlite_inside") == "ALLOWED"
    assert set(r.values()) == {"BLOCKED"}, r
    assert not (tmp_path / "outside" / "x.txt").exists()


def test_network_confined_to_model_endpoint(tmp_path):
    r = guarded("""
        import socket
        def conn(host, port):
            s = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
            s.settimeout(1)
            try:
                s.connect((host, port))
            finally:
                s.close()
        attempt("external", lambda: conn("1.1.1.1", 443))
        attempt("local_other_port", lambda: conn("127.0.0.1", 8080))
        attempt("dns", lambda: socket.getaddrinfo("example.com", 80))
        try:
            conn("127.0.0.1", 11434)
            results["model_endpoint"] = "ALLOWED"
        except shadow.ShadowViolation:
            results["model_endpoint"] = "BLOCKED"
        except OSError:
            results["model_endpoint"] = "ALLOWED"     # permitted; nothing is listening here
        attempt("urllib_external", lambda: __import__("urllib.request").request.urlopen("http://example.com", timeout=2))
    """, tmp_path)
    assert r.pop("model_endpoint") == "ALLOWED"
    assert set(r.values()) == {"BLOCKED"}, r


def test_action_modules_cannot_be_imported(tmp_path):
    r = guarded(f"""
        sys.path.insert(0, {REPO!r})
        import importlib
        for mod in ["tools", "agent", "pinpoint.action.executor", "pinpoint.communication",
                    "pinpoint.sandbox", "pinpoint.toolapi", "pyautogui", "webbrowser", "smtplib"]:
            attempt(mod, lambda m=mod: importlib.import_module(m))
    """, tmp_path)
    assert set(r.values()) == {"BLOCKED"}, r


def test_native_code_and_registry_blocked(tmp_path):
    r = guarded("""
        attempt("ctypes_dlopen", lambda: __import__("ctypes").CDLL(None))
    """, tmp_path)
    assert r == {"ctypes_dlopen": "BLOCKED"}


def test_guard_cannot_be_reinstalled_or_widened(tmp_path):
    r = guarded("""
        attempt("reinstall", lambda: shadow.install(["/"]))
        attempt("still_blocked", lambda: open(os.path.join(OUTSIDE, "w"), "w"))
    """, tmp_path)
    assert r == {"reinstall": "BLOCKED", "still_blocked": "BLOCKED"}


def test_refuses_if_action_module_already_loaded(tmp_path):
    script = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {REPO!r})
        import smtplib
        from pinpoint.kernel import shadow
        try:
            shadow.install([{str(tmp_path / 'k')!r}])
            print("INSTALLED")
        except shadow.ShadowViolation as e:
            print("REFUSED", e)
    """)
    out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60).stdout
    assert out.startswith("REFUSED")


def test_full_kernel_runs_under_guard(tmp_path):
    """The real kernel, with the e-stop read and Gate 0 classifier, works
    inside the guard and records zero violations."""
    events = tmp_path / "events.jsonl"
    lines = [
        {"type": "world.observation", "source": "w", "payload": {"subject": "web", "predicate": "status", "value": "up"}},
        {"type": "world.failure", "source": "w", "severity": "critical",
         "payload": {"subject": "web", "predicate": "status", "value": "down"}},
        {"type": "cj.message", "source": "cj", "payload": {"text": "status?"}},
    ]
    events.write_text("\n".join(json.dumps(l) for l in lines))
    home = tmp_path / "home"
    p = subprocess.run([sys.executable, "-m", "pinpoint.kernel", "shadow", "--events", str(events),
                        "--home", str(home)], capture_output=True, text=True, timeout=120, cwd=REPO,
                       env=dict(os.environ, PINPOINT_HOME=str(home)))
    assert p.returncode == 0, p.stderr[-2000:]
    assert "processed 3 events; shadow violations: []" in p.stdout, p.stdout
    assert '"estop_engaged": false' in p.stdout
    assert (home / "kernel" / "state.db").exists() and (home / "kernel" / "trace.jsonl").exists()
    # Nothing was written anywhere else under home except the kernel dir (and
    # the output dir that the e-stop path helper ensures exists).
    written = {p.name for p in home.iterdir()}
    assert written <= {"kernel", "output"}, written
