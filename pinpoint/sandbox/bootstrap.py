"""In-sandbox bootstrap. Runs INSIDE the bubblewrap namespace, never on the host.

Standard library only: it is executed with the sandbox's own interpreter and
cannot import PinPoint.

    python3 -I /sandbox/bootstrap.py <out_fd>

1. Make itself non-dumpable, so the untrusted child (same uid) cannot open
   /proc/<bootstrap>/fd/<out_fd> and forge the result channel.
2. Extract /sandbox/input.tar into /work, refusing links and traversal.
3. Run the requested argv with rlimits, in its own process group, with stdin
   closed. stdout and stderr are inherited (the host captures them with caps).
4. On exit or timeout, SIGKILL every other process in the PID namespace
   (kill(-1) skips pid 1, which is bwrap's init). This stops daemons that
   double-forked or called setsid.
5. Write a framed result to <out_fd>: an 8-byte length, JSON meta, an 8-byte
   length, then a tar of the new or changed regular files under /work.

The host treats everything this writes as untrusted and validates it again.
"""

import ctypes
import hashlib
import io
import json
import os
import resource
import signal
import struct
import subprocess
import sys
import tarfile
import time

WORK = "/work"
REQUEST = "/sandbox/request.json"
INPUT = "/sandbox/input.tar"


def _no_dump() -> None:
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        PR_SET_DUMPABLE = 4
        libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)
    except Exception:
        pass


def _safe_member(m: tarfile.TarInfo) -> bool:
    name = m.name
    if not name or name.startswith("/") or "\x00" in name:
        return False
    if any(part in ("..", "") for part in name.split("/") if part != "."):
        return False
    return m.isfile() or m.isdir()


def _extract(path: str) -> None:
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return
    with tarfile.open(path, "r:") as tar:
        for m in tar.getmembers():
            if not _safe_member(m):
                continue
            dest = os.path.join(WORK, m.name)
            if m.isdir():
                os.makedirs(dest, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            src = tar.extractfile(m)
            with open(dest, "wb") as f:
                f.write(src.read() if src else b"")
            os.chmod(dest, 0o755 if m.mode & 0o111 else 0o644)


def _manifest() -> dict:
    out = {}
    for root, dirs, files in os.walk(WORK, followlinks=False):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
        for fn in files:
            full = os.path.join(root, fn)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            try:
                h = hashlib.sha256()
                with open(full, "rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        h.update(chunk)
                out[os.path.relpath(full, WORK)] = h.hexdigest()
            except OSError:
                pass
    return out


def _limits(lim: dict):
    def apply():
        os.setsid()
        mb = 1024 * 1024
        pairs = [
            (resource.RLIMIT_AS, lim["memory_mb"] * mb),
            (resource.RLIMIT_CPU, lim["cpu_s"]),
            (resource.RLIMIT_FSIZE, lim["max_file_mb"] * mb),
            (resource.RLIMIT_NOFILE, lim["max_open_files"]),
            (resource.RLIMIT_NPROC, lim["max_procs"]),
            (resource.RLIMIT_CORE, 0),
        ]
        for which, value in pairs:
            resource.setrlimit(which, (value, value))
    return apply


def _kill_everyone_else() -> None:
    try:
        os.kill(-1, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    # Reap whatever is left so nothing lingers as a zombie under us.
    while True:
        try:
            pid, _ = os.waitpid(-1, os.WNOHANG)
            if pid == 0:
                time.sleep(0.01)
                try:
                    os.kill(-1, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                continue
        except ChildProcessError:
            break


def _pack(changed: list, cap: int) -> tuple:
    buf = io.BytesIO()
    total, skipped = 0, []
    with tarfile.open(fileobj=buf, mode="w:") as tar:
        for rel in changed:
            full = os.path.join(WORK, rel)
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            if total + size > cap:
                skipped.append(rel)
                continue
            total += size
            info = tarfile.TarInfo(rel)
            info.size = size
            info.mode = 0o644
            with open(full, "rb") as f:
                tar.addfile(info, f)
    return buf.getvalue(), skipped


def main() -> int:
    _no_dump()
    out_fd = int(sys.argv[1])
    meta = {"exit_code": None, "timed_out": False, "signal": None,
            "error": "", "skipped_outputs": []}
    tar_bytes = b""
    try:
        with open(REQUEST, "r", encoding="utf-8") as f:
            req = json.load(f)
        lim = req["limits"]
        os.makedirs(WORK, exist_ok=True)
        _extract(INPUT)
        before = _manifest()
        env = {"PATH": "/usr/bin:/bin", "HOME": WORK, "LANG": "C.UTF-8",
               "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1",
               "TMPDIR": "/tmp"}
        env.update({k: v for k, v in (req.get("env") or {}).items()
                    if isinstance(k, str) and isinstance(v, str)})
        proc = subprocess.Popen(
            req["argv"], cwd=os.path.join(WORK, req.get("cwd") or ""),
            stdin=subprocess.DEVNULL, env=env, close_fds=True,
            preexec_fn=_limits(lim))
        try:
            rc = proc.wait(timeout=lim["timeout_s"])
        except subprocess.TimeoutExpired:
            meta["timed_out"] = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            rc = proc.wait()
        meta["exit_code"] = rc
        if rc is not None and rc < 0:
            meta["signal"] = -rc
        _kill_everyone_else()
        after = _manifest()
        changed = sorted(p for p, h in after.items() if before.get(p) != h)
        tar_bytes, meta["skipped_outputs"] = _pack(
            changed, lim["max_output_mb"] * 1024 * 1024)
    except Exception as e:  # report, never hang
        meta["error"] = f"{type(e).__name__}: {e}"[:400]
        _kill_everyone_else()
    head = json.dumps(meta).encode()
    with os.fdopen(out_fd, "wb") as out:
        out.write(struct.pack(">Q", len(head)) + head)
        out.write(struct.pack(">Q", len(tar_bytes)) + tar_bytes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
