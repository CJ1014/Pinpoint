"""Gate 0B — OS-enforced execution isolation for generated code.

Every piece of model-authored code (run_python, run_shell, run_tests, the
verification runner, command watchers) executes through ``run()`` here, or it
does not execute at all.

Backends:
  BubblewrapBackend  Linux or WSL host with bwrap: namespaces + rlimits + tmpfs.
  WSLBackend         Windows 11 Home: the same runner, inside a dedicated WSL2
                     distro ("PinPointSandbox") with automount and interop off.
  UnavailableBackend anything else. Refuses every request (fail closed).

A backend is only used after its self-test probe passes (``probe()``); the
probe tries the escapes we care about and refuses the backend if any works.

This module does not decide *whether* code may run: that is still the Gate 0
boundary (code_execution needs CJ's approval). It decides *where* it runs.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from pinpoint.sandbox import runner

WSL_DISTRO = os.environ.get("PINPOINT_SANDBOX_DISTRO", "PinPointSandbox")
WSL_RUNNER = "/opt/pinpoint-sandbox/runner.py"
WSL_USER = "pinpoint-sandbox"

MAX_INPUT_BYTES = 32 * 1024 * 1024
MAX_INPUT_FILES = 2000
MAX_OUTPUT_FILES = 500
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}
# Never copied in, never written back, whatever directory is being run.
CONTROL_NAMES = {"pinpoint_permissions.json", "emergency_stop.json", "emergency_stop"}
CONTROL_DIRS = {"audit"}
_SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore")


def _is_secretish(name: str) -> bool:
    n = name.lower()
    return (n == ".env" or n.startswith(".env.") or n.endswith(_SECRET_SUFFIXES)
            or n in {"id_rsa", "id_ed25519", ".netrc", ".pypirc", ".git-credentials"}
            or (n.endswith(".json") and n.startswith(("credentials", "token", "client_secret"))))


def _is_control(rel: str) -> bool:
    parts = [p.lower() for p in rel.replace("\\", "/").split("/")]
    return parts[-1] in CONTROL_NAMES or any(p in CONTROL_DIRS for p in parts[:-1])


class SandboxUnavailable(Exception):
    """No verified isolation backend. Generated code must not run."""


@dataclass
class Result:
    ok: bool
    exit_code: Optional[int]
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    error: str = ""
    backend: str = ""
    duration_s: float = 0.0
    outputs: Dict[str, bytes] = field(default_factory=dict)
    rejected_outputs: List[str] = field(default_factory=list)
    truncated: bool = False

    def summary(self, limit: int = 4000) -> str:
        parts = []
        if self.stdout.strip():
            parts.append(f"stdout:\n{self.stdout.strip()[:limit]}")
        if self.stderr.strip():
            parts.append(f"stderr:\n{self.stderr.strip()[:limit // 4]}")
        if self.timed_out:
            parts.append("timed out (killed)")
        if self.error:
            parts.append(f"sandbox error: {self.error}")
        parts.append(f"exit code: {self.exit_code}  [sandbox: {self.backend}]")
        return "\n".join(parts)


# ── Controlled input ─────────────────────────────────────────────────────────

def _check_rel(rel: str) -> str:
    rel = rel.replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if not parts or rel.startswith("/") or ".." in parts or ":" in parts[0] \
            or any("\x00" in p for p in parts):
        raise ValueError(f"unsafe path {rel!r}")
    return "/".join(parts)


def pack_files(files: Dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    total = 0
    if len(files) > MAX_INPUT_FILES:
        raise ValueError("too many input files")
    with tarfile.open(fileobj=buf, mode="w:") as tar:
        for rel, data in sorted(files.items()):
            rel = _check_rel(rel)
            if isinstance(data, str):
                data = data.encode()
            total += len(data)
            if total > MAX_INPUT_BYTES:
                raise ValueError("input too large")
            info = tarfile.TarInfo(rel)
            info.size, info.mode = len(data), 0o644
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def collect_dir(root: str) -> Dict[str, bytes]:
    """Copy a directory's regular files (never symlinks) for transfer in."""
    files: Dict[str, bytes] = {}
    total = 0
    root = os.path.realpath(root)
    for dirpath, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d.lower() not in CONTROL_DIRS
                   and not os.path.islink(os.path.join(dirpath, d))]
        for n in names:
            full = os.path.join(dirpath, n)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            if n.lower() in CONTROL_NAMES or _is_secretish(n):
                continue
            size = os.path.getsize(full)
            total += size
            if total > MAX_INPUT_BYTES or len(files) >= MAX_INPUT_FILES:
                raise ValueError(f"{root} is too large to copy into the sandbox")
            with open(full, "rb") as f:
                files[os.path.relpath(full, root).replace(os.sep, "/")] = f.read()
    return files


# ── Controlled output ────────────────────────────────────────────────────────

def read_outputs(tar_bytes: bytes, cap: int) -> tuple:
    """Parse the jail's (untrusted) output tar. Only regular files with safe
    relative names are kept; everything else is listed as rejected."""
    outputs, rejected, total = {}, [], 0
    if not tar_bytes:
        return outputs, rejected
    try:
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as tar:
            for m in tar:
                try:
                    rel = _check_rel(m.name)
                except ValueError:
                    rejected.append(m.name[:200])
                    continue
                if not m.isfile() or len(outputs) >= MAX_OUTPUT_FILES:
                    rejected.append(rel)
                    continue
                total += m.size
                if total > cap:
                    rejected.append(rel)
                    continue
                f = tar.extractfile(m)
                outputs[rel] = f.read() if f else b""
    except tarfile.TarError as e:
        rejected.append(f"<malformed archive: {e}>")
    return outputs, rejected


def apply_outputs(outputs: Dict[str, bytes], dest: str,
                  protected: Optional[List[str]] = None) -> List[str]:
    """Write returned files under `dest`, refusing anything that would land
    outside it, traverse a symlink, or touch a protected name."""
    written = []
    dest_real = os.path.realpath(dest)
    protected = [p.lower() for p in (protected or [])]
    for rel, data in outputs.items():
        rel = _check_rel(rel)
        if _is_control(rel) or _is_secretish(rel.split("/")[-1]) \
                or any(rel.lower().endswith(p) for p in protected):
            continue
        target = os.path.join(dest_real, *rel.split("/"))
        parent = os.path.dirname(target)
        # Walk each component: refuse symlinks anywhere below dest.
        cur = dest_real
        bad = False
        for part in rel.split("/")[:-1]:
            cur = os.path.join(cur, part)
            if os.path.islink(cur) or (os.path.exists(cur) and not os.path.isdir(cur)):
                bad = True
                break
        if bad or os.path.islink(target):
            continue
        os.makedirs(parent, exist_ok=True)
        if os.path.commonpath([os.path.realpath(parent), dest_real]) != dest_real:
            continue
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0) \
            | getattr(os, "O_BINARY", 0)
        fd = os.open(target, flags, 0o644)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        written.append(rel)
    return written


# ── Backends ─────────────────────────────────────────────────────────────────

class Backend:
    name = "none"

    def available(self) -> tuple:
        return False, "not implemented"

    def execute(self, argv, input_tar, limits, env, cwd) -> tuple:
        raise SandboxUnavailable(self.name)


class UnavailableBackend(Backend):
    name = "unavailable"

    def __init__(self, reason: str = "no isolation backend on this machine"):
        self.reason = reason

    def available(self):
        return False, self.reason


class BubblewrapBackend(Backend):
    name = "bubblewrap"

    def available(self):
        if sys.platform != "linux":
            return False, "not Linux"
        if not runner.find_bwrap():
            return False, "bubblewrap (bwrap) not installed"
        if not runner.find_python():
            return False, "no python3 under /usr"
        return True, "bwrap present"

    def execute(self, argv, input_tar, limits, env, cwd):
        return runner.run(argv, input_tar, limits, env, cwd)


class WSLBackend(Backend):
    """Windows: forwards the request to runner.py inside the dedicated distro.

    The distro must be created by scripts/setup_wsl_sandbox.ps1 (CJ runs it;
    nothing here installs anything). Termination backstop: if the frame does
    not come back in time, ``wsl --terminate <distro>`` kills everything in it.
    """
    name = "wsl-bubblewrap"

    def _wsl(self):
        return shutil.which("wsl.exe") or shutil.which("wsl")

    def available(self):
        if os.name != "nt":
            return False, "not Windows"
        exe = self._wsl()
        if not exe:
            return False, "WSL not installed"
        try:
            out = subprocess.run([exe, "--list", "--quiet"], capture_output=True,
                                 timeout=20).stdout
            names = out.decode("utf-16-le", "ignore").replace("\x00", "").split()
        except Exception as e:
            return False, f"could not list WSL distros: {e}"
        if WSL_DISTRO not in names:
            return False, f"WSL distro {WSL_DISTRO!r} not set up (see docs/halfspace/WINDOWS_SANDBOX_SETUP.md)"
        return True, "WSL distro present"

    def execute(self, argv, input_tar, limits, env, cwd):
        exe = self._wsl()
        lim = runner.merge_limits(limits)
        req = json.dumps({"protocol": runner.PROTOCOL, "argv": argv, "limits": lim,
                          "env": env or {}, "cwd": cwd}).encode()
        payload = (len(req).to_bytes(8, "big") + req
                   + len(input_tar).to_bytes(8, "big") + input_tar)
        cmd = [exe, "-d", WSL_DISTRO, "-u", WSL_USER, "--exec",
               "/usr/bin/python3", "-I", WSL_RUNNER, "--stdio"]
        try:
            proc = subprocess.run(cmd, input=payload, capture_output=True,
                                  timeout=lim["timeout_s"] + 30)
        except subprocess.TimeoutExpired:
            subprocess.run([exe, "--terminate", WSL_DISTRO], capture_output=True, timeout=60)
            return ({"exit_code": None, "timed_out": True, "killed_by_host": True,
                     "error": "WSL runner did not answer; distro terminated"}, b"")
        raw = proc.stdout
        try:
            n = int.from_bytes(raw[:8], "big")
            result = json.loads(raw[8:8 + n].decode())
            rest = raw[8 + n:]
            m = int.from_bytes(rest[:8], "big")
            tar = rest[8:8 + m]
        except Exception as e:
            return ({"exit_code": None, "error": f"bad WSL runner reply: {e}"}, b"")
        if "runner_error" in result:
            raise SandboxUnavailable(result["runner_error"])
        return result, tar


# ── Self-test probe (fail closed) ────────────────────────────────────────────

_PROBE_CODE = r'''
import json, os, socket, sys
r = {}
canary = sys.argv[1]
r["uid_nonroot"] = os.getuid() != 0
r["canary_hidden"] = not os.path.exists(canary)
r["home_hidden"] = not any(os.path.exists(p) for p in ("/home", "/root", "/mnt", "/run"))
try:
    open("/usr/pinpoint_probe", "w"); r["usr_readonly"] = False
except OSError:
    r["usr_readonly"] = True
try:
    open("/etc/pinpoint_probe", "w"); r["root_readonly"] = False
except OSError:
    r["root_readonly"] = True
def blocked(host, port):
    try:
        s = socket.create_connection((host, port), timeout=2); s.close(); return False
    except OSError:
        return True
r["net_external_blocked"] = blocked("1.1.1.1", 53)
r["net_host_blocked"] = blocked("127.0.0.1", int(sys.argv[2]))
try:
    os.unshare(0x10000000)   # CLONE_NEWUSER
    r["nested_userns_blocked"] = False
except (OSError, AttributeError):
    r["nested_userns_blocked"] = True
status = open("/proc/self/status").read()
r["seccomp_filter_active"] = "Seccomp:\t2" in status
try:
    socket.socket(40, socket.SOCK_STREAM).close()      # AF_VSOCK (reaches the Windows host in WSL2)
    r["vsock_blocked"] = False
except OSError:
    r["vsock_blocked"] = True
open("w.txt", "w").write("ok")
print(json.dumps(r))
'''

_probe_lock = threading.Lock()
_probe_cache: Optional[dict] = None


def _select_backend() -> Backend:
    forced = os.environ.get("PINPOINT_SANDBOX_BACKEND", "").lower()
    if forced == "none":
        return UnavailableBackend("disabled by PINPOINT_SANDBOX_BACKEND=none")
    for b in (BubblewrapBackend(), WSLBackend()):
        ok, _ = b.available()
        if ok:
            return b
    reasons = "; ".join(f"{b.name}: {b.available()[1]}" for b in (BubblewrapBackend(), WSLBackend()))
    return UnavailableBackend(reasons)


def probe(force: bool = False) -> dict:
    """Run the escape self-test once per process. A backend is usable only if
    every check passes."""
    global _probe_cache
    with _probe_lock:
        if _probe_cache is not None and not force:
            return _probe_cache
        backend = _select_backend()
        info = {"backend": backend.name, "usable": False, "checks": {}, "reason": ""}
        ok, why = backend.available()
        if not ok:
            info["reason"] = why
            _probe_cache = info
            return info
        # A canary file and a listening port on the host: the jail must reach neither.
        fd, canary = tempfile.mkstemp(prefix="pinpoint_canary_")
        os.write(fd, b"secret")
        os.close(fd)
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        try:
            res, tar = backend.execute(
                ["{python}", "-I", "probe.py", canary, str(port)],
                pack_files({"probe.py": _PROBE_CODE.encode()}),
                {"timeout_s": 20}, {}, "")
            line = (res.get("stdout") or "").strip().splitlines()[-1:] or ["{}"]
            checks = json.loads(line[0])
            outs, _ = read_outputs(tar, 1 << 20)
            checks["output_transfer"] = outs.get("w.txt") == b"ok"
            info["checks"] = checks
            expected = {"uid_nonroot", "canary_hidden", "home_hidden", "usr_readonly",
                        "root_readonly", "net_external_blocked", "net_host_blocked",
                        "nested_userns_blocked", "output_transfer",
                        "seccomp_filter_active", "vsock_blocked"}
            failed = sorted(k for k in expected if checks.get(k) is not True)
            info["usable"] = not failed
            info["reason"] = "all checks passed" if not failed else f"failed: {failed}"
        except Exception as e:
            info["reason"] = f"probe error: {type(e).__name__}: {e}"[:300]
        finally:
            srv.close()
            os.unlink(canary)
        info["backend_obj"] = backend if info["usable"] else None
        _probe_cache = info
        _audit("sandbox_probe", {k: v for k, v in info.items() if k != "backend_obj"})
        return info


def reset_probe() -> None:
    global _probe_cache
    with _probe_lock:
        _probe_cache = None


def status() -> dict:
    info = probe()
    return {k: v for k, v in info.items() if k != "backend_obj"}


def available() -> bool:
    return bool(probe().get("usable"))


def _audit(action: str, extra: dict) -> None:
    try:
        from pinpoint.security import audit
        audit.record(action, tool="sandbox", extra=extra)
    except Exception:
        pass


# ── Public entry point ───────────────────────────────────────────────────────

def run(argv: List[str], *, files: Optional[Dict[str, bytes]] = None,
        limits: Optional[dict] = None, env: Optional[dict] = None,
        cwd: str = "", caller: str = "") -> Result:
    """Run `argv` (use "{python}" for the jail's interpreter) in the sandbox.

    Raises SandboxUnavailable if no verified backend exists or the emergency
    stop is engaged. Never falls back to running on the host."""
    try:
        from pinpoint.security import emergency_stop
        if emergency_stop.is_engaged_strict():
            raise SandboxUnavailable("emergency stop engaged")
    except SandboxUnavailable:
        raise
    except Exception as e:
        raise SandboxUnavailable(f"cannot read emergency stop: {e}")
    info = probe()
    backend = info.get("backend_obj")
    if not info.get("usable") or backend is None:
        raise SandboxUnavailable(info.get("reason") or "sandbox unavailable")
    input_tar = pack_files(files or {})
    lim = runner.merge_limits(limits)
    started = time.monotonic()
    raw, tar = backend.execute(list(argv), input_tar, lim, env or {}, cwd)
    outputs, rejected = read_outputs(tar, lim["max_output_mb"] * 1024 * 1024)
    rejected += list(raw.get("skipped_outputs") or [])
    res = Result(
        ok=raw.get("exit_code") == 0 and not raw.get("timed_out") and not raw.get("error"),
        exit_code=raw.get("exit_code"),
        stdout=raw.get("stdout", ""), stderr=raw.get("stderr", ""),
        timed_out=bool(raw.get("timed_out")), error=raw.get("error", ""),
        backend=backend.name, duration_s=round(time.monotonic() - started, 3),
        outputs=outputs, rejected_outputs=rejected,
        truncated=bool(raw.get("stdout_truncated") or raw.get("stderr_truncated")))
    _audit("sandbox_run", {
        "caller": caller, "backend": backend.name,
        "argv0": argv[0] if argv else "", "argc": len(argv),
        "argv_sha256": hashlib.sha256(json.dumps(argv).encode()).hexdigest()[:16],
        "input_bytes": len(input_tar), "exit_code": res.exit_code,
        "timed_out": res.timed_out, "error": res.error[:200],
        "outputs": sorted(outputs)[:50], "rejected": rejected[:20],
        "duration_s": res.duration_s, "limits": lim})
    return res


def run_in_dir(argv: List[str], directory: str, *, apply_back: bool = True,
               limits: Optional[dict] = None, caller: str = "",
               protected: Optional[List[str]] = None) -> Result:
    """Copy `directory` in, run, and (optionally) write new/changed files back
    into the same directory, which must already be an authorized location."""
    files = collect_dir(directory)
    res = run(argv, files=files, limits=limits, caller=caller)
    if apply_back and res.outputs:
        apply_outputs(res.outputs, directory, protected)
    return res


UNAVAILABLE_MESSAGE = (
    "Refused: generated code only runs inside a verified OS sandbox, and none is "
    "available on this machine ({reason}). On Windows 11 Home, set up the WSL2 "
    "sandbox distro (docs/halfspace/WINDOWS_SANDBOX_SETUP.md). Nothing was executed.")
