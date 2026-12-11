"""Sandbox runner: builds the bubblewrap jail and runs one request in it.

Standard library only, so the same file runs in two places:

* on a Linux host (or inside WSL), imported by ``pinpoint.sandbox``;
* inside the dedicated ``PinPointSandbox`` WSL distro on Windows, where it is
  invoked as ``python3 runner.py --stdio`` and speaks a framed protocol over
  stdin/stdout (see ``serve_stdio``).

The jail (every flag is load-bearing; tests in tests/test_sandbox.py cover them):

  --unshare-all --unshare-user    new user, pid, net, ipc, uts, cgroup namespaces
  --disable-userns                the jailed code cannot create nested user namespaces
  --cap-drop ALL                  no capabilities inside
  --die-with-parent               jail dies if the runner dies
  --new-session                   no TIOCSTI into the controlling terminal
  --clearenv                      no inherited secrets in the environment
  --ro-bind /usr                  interpreter and system libraries, read-only
  tmpfs /work, /tmp (sized)       the only writable places; vanish afterwards
  --remount-ro /                  the rest of the root is read-only
  --seccomp FD                    syscall filter (see build_seccomp; Round 4, D13)
  no /home, /root, /mnt, /etc/... host files, the repo and credentials are absent

If the runner is started as root it drops to an unprivileged host uid before
exec'ing bwrap, because RLIMIT_NPROC is not enforced for root.
"""

import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time

PROTOCOL = 1
UNPRIVILEGED_UID = 65534     # "nobody", used only when the runner itself is root
INNER_UID = 1000

DEFAULT_LIMITS = {
    "timeout_s": 30,         # wall clock for the user program
    "cpu_s": 30,             # RLIMIT_CPU
    "memory_mb": 512,        # RLIMIT_AS
    "max_procs": 32,         # RLIMIT_NPROC
    "max_file_mb": 16,       # RLIMIT_FSIZE
    "max_open_files": 64,    # RLIMIT_NOFILE
    "work_mb": 64,           # tmpfs size of /work
    "tmp_mb": 16,            # tmpfs size of /tmp
    "max_stdout": 64 * 1024,
    "max_output_mb": 16,     # changed files returned to the host
}
HARD_CAPS = {"timeout_s": 600, "cpu_s": 600, "memory_mb": 4096, "max_procs": 256,
             "max_file_mb": 256, "max_open_files": 1024, "work_mb": 1024,
             "tmp_mb": 512, "max_stdout": 1024 * 1024, "max_output_mb": 256}

_HERE = os.path.dirname(os.path.abspath(__file__))


class RunnerError(Exception):
    pass


def merge_limits(limits=None) -> dict:
    out = dict(DEFAULT_LIMITS)
    for k, v in (limits or {}).items():
        if k not in DEFAULT_LIMITS:
            raise RunnerError(f"unknown limit {k!r}")
        if not isinstance(v, int) or isinstance(v, bool) or v <= 0:
            raise RunnerError(f"limit {k} must be a positive int")
        out[k] = min(v, HARD_CAPS[k])
    return out


def find_bwrap():
    path = shutil.which("bwrap")
    return os.path.realpath(path) if path else None


def find_python():
    """The interpreter used inside the jail. It must live under /usr, because
    /usr is the only system tree mounted. Symlinks are resolved first, because
    /etc/alternatives is not mounted."""
    for cand in ("/usr/bin/python3", shutil.which("python3") or ""):
        if cand and os.path.exists(cand):
            real = os.path.realpath(cand)
            if real.startswith("/usr/"):
                return real
    return None


def _root_links() -> list:
    """Merged-/usr systems have /bin -> usr/bin etc.; older ones have real dirs."""
    args = []
    for name in ("bin", "sbin", "lib", "lib32", "lib64", "libx32"):
        host = "/" + name
        if os.path.islink(host):
            args += ["--symlink", os.readlink(host), host]
        elif os.path.isdir(host):
            args += ["--ro-bind", host, host]
    return args


def _etc_args() -> list:
    """Only what the dynamic loader and Python need. No passwd/shadow/hosts."""
    args = []
    for p in ("/etc/ld.so.cache", "/etc/ld.so.conf", "/etc/ld.so.conf.d",
              "/etc/alternatives", "/etc/localtime"):
        if os.path.exists(p):
            args += ["--ro-bind", p, p]
    return args


# ── seccomp filter (D13) ─────────────────────────────────────────────────────
#
# A classic-BPF program, built here with the standard library only, handed to
# bwrap with --seccomp. Policy: allow by default, deny the kernel attack
# surface an untrusted program has no business touching. Namespaces, the
# missing capabilities and the read-only mounts already block most of these
# calls; the filter makes the denial independent of those layers and shrinks
# the reachable kernel code (io_uring, bpf, userfaultfd, keyrings, ...).
#
#   wrong architecture / x32 ABI      -> kill the process
#   clone3                            -> ENOSYS (glibc falls back to clone)
#   clone with namespace flags        -> EPERM
#   ioctl TIOCSTI / TIOCLINUX         -> EPERM (terminal injection)
#   socket family not unix/inet/inet6/netlink -> EAFNOSUPPORT
#                                        (blocks AF_VSOCK: in WSL2 vsock reaches
#                                        the Windows host and is not network-namespaced)
#   personality other than query/0    -> EPERM
#   DENY list below                   -> EPERM

AUDIT_ARCH = {"x86_64": 0xC000003E, "aarch64": 0xC00000B7}
_DENY_NAMES = (
    "ptrace", "process_vm_readv", "process_vm_writev", "kcmp", "pidfd_getfd", "process_madvise",
    "bpf", "perf_event_open", "userfaultfd", "io_uring_setup", "io_uring_enter",
    "io_uring_register", "add_key", "request_key", "keyctl", "unshare", "setns",
    "mount", "umount2", "pivot_root", "chroot", "open_tree", "move_mount", "fsopen",
    "fsconfig", "fsmount", "fspick", "mount_setattr", "name_to_handle_at",
    "open_by_handle_at", "init_module", "finit_module", "delete_module", "kexec_load",
    "kexec_file_load", "reboot", "swapon", "swapoff", "acct", "quotactl", "quotactl_fd",
    "syslog", "settimeofday", "clock_settime", "adjtimex", "clock_adjtime",
    "lookup_dcookie", "fanotify_init", "vhangup", "sethostname", "setdomainname",
    "nfsservctl", "iopl", "ioperm", "uselib", "_sysctl")
# Verified against asm/unistd_64.h and asm-generic/unistd.h (tests check a subset live).
SYSCALLS = {
    "x86_64": {"ptrace": 101, "process_vm_readv": 310, "process_vm_writev": 311, "kcmp": 312,
               "pidfd_getfd": 438, "process_madvise": 440, "bpf": 321, "perf_event_open": 298,
               "userfaultfd": 323, "io_uring_setup": 425, "io_uring_enter": 426,
               "io_uring_register": 427, "add_key": 248, "request_key": 249, "keyctl": 250,
               "unshare": 272, "setns": 308, "mount": 165, "umount2": 166, "pivot_root": 155,
               "chroot": 161, "open_tree": 428, "move_mount": 429, "fsopen": 430, "fsconfig": 431,
               "fsmount": 432, "fspick": 433, "mount_setattr": 442, "name_to_handle_at": 303,
               "open_by_handle_at": 304, "init_module": 175, "finit_module": 313,
               "delete_module": 176, "kexec_load": 246, "kexec_file_load": 320, "reboot": 169,
               "swapon": 167, "swapoff": 168, "acct": 163, "quotactl": 179, "quotactl_fd": 443,
               "syslog": 103, "settimeofday": 164, "clock_settime": 227, "adjtimex": 159,
               "clock_adjtime": 305, "lookup_dcookie": 212, "fanotify_init": 300, "vhangup": 153,
               "sethostname": 170, "setdomainname": 171, "nfsservctl": 180, "iopl": 172,
               "ioperm": 173, "uselib": 134, "_sysctl": 156,
               "clone": 56, "clone3": 435, "ioctl": 16, "socket": 41, "personality": 135},
    "aarch64": {"ptrace": 117, "process_vm_readv": 270, "process_vm_writev": 271, "kcmp": 272,
                "pidfd_getfd": 438, "process_madvise": 440, "bpf": 280, "perf_event_open": 241,
                "userfaultfd": 282, "io_uring_setup": 425, "io_uring_enter": 426,
                "io_uring_register": 427, "add_key": 217, "request_key": 218, "keyctl": 219,
                "unshare": 97, "setns": 268, "mount": 40, "umount2": 39, "pivot_root": 41,
                "chroot": 51, "open_tree": 428, "move_mount": 429, "fsopen": 430, "fsconfig": 431,
                "fsmount": 432, "fspick": 433, "mount_setattr": 442, "name_to_handle_at": 264,
                "open_by_handle_at": 265, "init_module": 105, "finit_module": 273,
                "delete_module": 106, "kexec_load": 104, "kexec_file_load": 294, "reboot": 142,
                "swapon": 224, "swapoff": 225, "acct": 89, "quotactl": 60, "quotactl_fd": 443,
                "syslog": 116, "settimeofday": 170, "clock_settime": 112, "adjtimex": 171,
                "clock_adjtime": 266, "lookup_dcookie": 18, "fanotify_init": 262, "vhangup": 58,
                "sethostname": 161, "setdomainname": 162, "nfsservctl": 42,
                "clone": 220, "clone3": 435, "ioctl": 29, "socket": 198, "personality": 92},
}
CLONE_NS_FLAGS = 0x7E020000          # NEWNS|NEWCGROUP|NEWUTS|NEWIPC|NEWUSER|NEWPID|NEWNET
TIOCSTI, TIOCLINUX = 0x5412, 0x541C
ALLOWED_SOCKET_FAMILIES = (1, 2, 10, 16)   # AF_UNIX, AF_INET, AF_INET6, AF_NETLINK
EPERM, ENOSYS, EAFNOSUPPORT = 1, 38, 97
RET_ALLOW, RET_KILL_PROCESS, RET_ERRNO = 0x7FFF0000, 0x80000000, 0x00050000
_LD_ABS, _JEQ, _JGE, _JSET, _RET = 0x20, 0x15, 0x35, 0x45, 0x06


def build_seccomp(machine: str = "") -> bytes:
    """Return the compiled filter for this machine; raise RunnerError if the
    architecture is unknown (fail closed: no filter, no execution)."""
    import platform
    machine = machine or platform.machine()
    machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(machine.lower(), machine.lower())
    if machine not in SYSCALLS:
        raise RunnerError(f"seccomp: unsupported architecture {machine!r}")
    nr = SYSCALLS[machine]
    prog = []        # entries: (code, jt, jf, k) with jt/jf as int offsets or label strings
    labels = {}

    def emit(code, k=0, jt=0, jf=0):
        prog.append([code, jt, jf, k])

    def label(name):
        labels[name] = len(prog)

    errno = lambda e: RET_ERRNO | e  # noqa: E731
    emit(_LD_ABS, 4)                                   # seccomp_data.arch
    emit(_JEQ, AUDIT_ARCH[machine], 1, 0)
    emit(_RET, RET_KILL_PROCESS)
    emit(_LD_ABS, 0)                                   # seccomp_data.nr
    if machine == "x86_64":
        emit(_JGE, 0x40000000, 0, 1)                   # x32 ABI
        emit(_RET, RET_KILL_PROCESS)
    for name in _DENY_NAMES:
        if name in nr:
            emit(_JEQ, nr[name], 0, 1)
            emit(_RET, errno(EPERM))
    emit(_JEQ, nr["clone3"], 0, 1)
    emit(_RET, errno(ENOSYS))
    for name in ("clone", "ioctl", "socket", "personality"):
        emit(_JEQ, nr[name], "L_" + name, 0)
    emit(_RET, RET_ALLOW)
    label("L_clone")
    emit(_LD_ABS, 16)                                  # args[0], low 32 bits
    emit(_JSET, CLONE_NS_FLAGS, 0, 1)
    emit(_RET, errno(EPERM))
    emit(_RET, RET_ALLOW)
    label("L_ioctl")
    emit(_LD_ABS, 24)                                  # args[1], low 32 bits
    emit(_JEQ, TIOCSTI, 1, 0)
    emit(_JEQ, TIOCLINUX, 0, 1)
    emit(_RET, errno(EPERM))
    emit(_RET, RET_ALLOW)
    label("L_socket")
    emit(_LD_ABS, 16)
    for i, fam in enumerate(ALLOWED_SOCKET_FAMILIES):
        emit(_JEQ, fam, len(ALLOWED_SOCKET_FAMILIES) - i, 0)
    emit(_RET, errno(EAFNOSUPPORT))
    emit(_RET, RET_ALLOW)
    label("L_personality")
    emit(_LD_ABS, 16)
    emit(_JEQ, 0, 2, 0)
    emit(_JEQ, 0xFFFFFFFF, 1, 0)
    emit(_RET, errno(EPERM))
    emit(_RET, RET_ALLOW)
    out = bytearray()
    for i, (code, jt, jf, k) in enumerate(prog):
        if isinstance(jt, str):
            jt = labels[jt] - i - 1
        if isinstance(jf, str):
            jf = labels[jf] - i - 1
        if not (0 <= jt <= 255 and 0 <= jf <= 255):
            raise RunnerError("seccomp: jump out of range")
        out += struct.pack("<HBBI", code, jt, jf, k)
    if len(prog) > 4096:
        raise RunnerError("seccomp: program too long")
    return bytes(out)


def _memfd(name: str, data: bytes) -> int:
    fd = os.memfd_create(name, 0)
    os.write(fd, data)
    os.lseek(fd, 0, os.SEEK_SET)
    return fd


def build_argv(bwrap: str, python: str, limits: dict, fds: dict) -> list:
    mb = 1024 * 1024
    argv = [bwrap,
            "--unshare-all", "--unshare-user", "--disable-userns",
            "--uid", str(INNER_UID), "--gid", str(INNER_UID),
            "--hostname", "sandbox",
            "--die-with-parent", "--new-session", "--clearenv",
            "--cap-drop", "ALL",
            "--ro-bind", "/usr", "/usr"]
    argv += _root_links()
    argv += _etc_args()
    argv += ["--proc", "/proc", "--dev", "/dev",
             "--size", str(limits["tmp_mb"] * mb), "--tmpfs", "/tmp",
             "--size", str(limits["work_mb"] * mb), "--tmpfs", "/work",
             "--dir", "/sandbox",
             "--ro-bind-data", str(fds["boot"]), "/sandbox/bootstrap.py",
             "--ro-bind-data", str(fds["req"]), "/sandbox/request.json",
             "--ro-bind-data", str(fds["input"]), "/sandbox/input.tar",
             "--remount-ro", "/",
             "--seccomp", str(fds["seccomp"]),
             "--chdir", "/work",
             "--setenv", "PATH", "/usr/bin:/bin",
             "--setenv", "HOME", "/work",
             "--", python, "-I", "-B", "/sandbox/bootstrap.py", str(fds["out"])]
    return argv


def _drop_privileges():
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(UNPRIVILEGED_UID)
        os.setuid(UNPRIVILEGED_UID)


class _CappedReader(threading.Thread):
    """Reads a pipe to EOF, keeping at most `cap` bytes, so a chatty or hostile
    program can neither block the jail nor exhaust host memory."""

    def __init__(self, fileobj, cap: int):
        super().__init__(daemon=True)
        self.f, self.cap = fileobj, cap
        self.buf, self.truncated = bytearray(), False

    def run(self):
        try:
            while True:
                chunk = self.f.read(65536) if hasattr(self.f, "read") else os.read(self.f, 65536)
                if not chunk:
                    break
                room = self.cap - len(self.buf)
                if room > 0:
                    self.buf += chunk[:room]
                if len(chunk) > max(room, 0):
                    self.truncated = True
        except (OSError, ValueError):
            pass


def _parse_out(raw: bytes) -> tuple:
    try:
        (n,) = struct.unpack(">Q", raw[:8])
        meta = json.loads(raw[8:8 + n].decode())
        rest = raw[8 + n:]
        (m,) = struct.unpack(">Q", rest[:8])
        tar = rest[8:8 + m]
        if len(tar) != m or not isinstance(meta, dict):
            raise ValueError("short result")
        return meta, tar
    except Exception as e:
        return {"error": f"malformed result channel: {e}"}, b""


def run(argv: list, input_tar: bytes = b"", limits=None, env=None, cwd: str = "") -> tuple:
    """Run `argv` inside the jail. Returns (result_dict, output_tar_bytes).

    Raises RunnerError if the jail cannot be built (fail closed: nothing runs)."""
    if sys.platform != "linux":
        raise RunnerError("bubblewrap runner requires Linux")
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise RunnerError("argv must be a non-empty list of strings")
    if cwd and (cwd.startswith("/") or ".." in cwd.split("/")):
        raise RunnerError("cwd must be relative to /work")
    lim = merge_limits(limits)
    bwrap, python = find_bwrap(), find_python()
    if not bwrap:
        raise RunnerError("bwrap not installed")
    if not python:
        raise RunnerError("no python3 under /usr")
    with open(os.path.join(_HERE, "bootstrap.py"), "rb") as f:
        boot_src = f.read()
    req = {"argv": [python if a == "{python}" else a for a in argv],
           "limits": lim, "env": env or {}, "cwd": cwd}
    fds = {"seccomp": _memfd("seccomp", build_seccomp()),     # raises: fail closed
           "boot": _memfd("boot", boot_src),
           "req": _memfd("req", json.dumps(req).encode()),
           "input": _memfd("input", input_tar)}
    out_r, out_w = os.pipe()
    fds["out"] = out_w
    cmd = build_argv(bwrap, python, lim, fds)
    started = time.monotonic()
    try:
        proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, pass_fds=tuple(fds.values()),
            start_new_session=True, cwd="/", env={"PATH": "/usr/bin:/bin"},
            preexec_fn=_drop_privileges)
    except OSError as e:
        for fd in list(fds.values()) + [out_r]:
            os.close(fd)
        raise RunnerError(f"could not start bwrap: {e}")
    for fd in fds.values():
        os.close(fd)                      # child has its copies
    readers = [_CappedReader(proc.stdout, lim["max_stdout"]),
               _CappedReader(proc.stderr, lim["max_stdout"]),
               _CappedReader(out_r, (lim["max_output_mb"] + 1) * 1024 * 1024)]
    for r in readers:
        r.start()
    killed = False
    try:
        rc = proc.wait(timeout=lim["timeout_s"] + 10)
    except subprocess.TimeoutExpired:
        killed = True
        _kill_group(proc.pid)
        rc = proc.wait()
    for r in readers:
        r.join(timeout=5)
    os.close(out_r)
    meta, tar = _parse_out(bytes(readers[2].buf))
    result = {
        "protocol": PROTOCOL,
        "exit_code": meta.get("exit_code"),
        "timed_out": bool(meta.get("timed_out")) or killed,
        "killed_by_host": killed,
        "signal": meta.get("signal"),
        "bwrap_exit": rc,
        "stdout": bytes(readers[0].buf).decode("utf-8", "replace"),
        "stderr": bytes(readers[1].buf).decode("utf-8", "replace"),
        "stdout_truncated": readers[0].truncated,
        "stderr_truncated": readers[1].truncated,
        "error": meta.get("error", ""),
        "skipped_outputs": meta.get("skipped_outputs", []),
        "duration_s": round(time.monotonic() - started, 3),
        "limits": lim,
    }
    if readers[2].truncated:
        result["error"] = "output channel exceeded cap"
        tar = b""
    return result, tar


def _kill_group(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


# ── Framed stdio mode (used by the WSL backend) ──────────────────────────────

def _read_frame(stream, cap: int) -> bytes:
    head = stream.read(8)
    if len(head) != 8:
        raise RunnerError("truncated frame header")
    (n,) = struct.unpack(">Q", head)
    if n > cap:
        raise RunnerError("frame too large")
    data = stream.read(n)
    if len(data) != n:
        raise RunnerError("truncated frame")
    return data


def _write_frame(stream, data: bytes) -> None:
    stream.write(struct.pack(">Q", len(data)) + data)


def serve_stdio(stdin=None, stdout=None) -> int:
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout.buffer
    try:
        req = json.loads(_read_frame(stdin, 1 << 20).decode())
        if req.get("protocol") != PROTOCOL:
            raise RunnerError("protocol mismatch")
        input_tar = _read_frame(stdin, 256 << 20)
        result, tar = run(req["argv"], input_tar, req.get("limits"),
                          req.get("env"), req.get("cwd", ""))
    except Exception as e:
        result, tar = {"protocol": PROTOCOL, "runner_error": str(e)[:400]}, b""
    _write_frame(stdout, json.dumps(result).encode())
    _write_frame(stdout, tar)
    stdout.flush()
    return 0


def describe() -> dict:
    return {"protocol": PROTOCOL, "bwrap": find_bwrap(), "python": find_python(),
            "euid": os.geteuid() if hasattr(os, "geteuid") else None,
            "platform": sys.platform}


if __name__ == "__main__":
    if "--stdio" in sys.argv:
        sys.exit(serve_stdio())
    print(json.dumps(describe()))
