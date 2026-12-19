"""D13 — seccomp layer of the Gate 0B sandbox.

Three kinds of test:
  * the compiled program, run through a small classic-BPF interpreter written
    here, for both supported architectures (so the aarch64 table is checked
    without aarch64 hardware);
  * the syscall table against the kernel headers, when they are installed;
  * live attacks inside the jail (x86_64 / aarch64 via ctypes syscall()).
"""

import os
import platform
import re
import struct
import sys
import textwrap

import pytest

from pinpoint import sandbox
from pinpoint.sandbox import runner

USABLE = sys.platform == "linux" and sandbox.probe().get("usable")
needs_sandbox = pytest.mark.skipif(not USABLE, reason=f"no sandbox backend: {sandbox.status().get('reason')}")
MACHINE = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())


# ── a tiny cBPF interpreter (only the opcodes build_seccomp emits) ──────────

def bpf_eval(prog: bytes, nr: int, arch: int, args=(0, 0, 0, 0, 0, 0)) -> int:
    data = struct.pack("<iIQ", nr, arch, 0) + b"".join(struct.pack("<Q", a & (2**64 - 1)) for a in args)
    ins = [struct.unpack("<HBBI", prog[i:i + 8]) for i in range(0, len(prog), 8)]
    pc, acc = 0, 0
    for _ in range(10_000):
        code, jt, jf, k = ins[pc]
        if code == 0x20:
            acc = struct.unpack("<I", data[k:k + 4])[0]
            pc += 1
        elif code == 0x15:
            pc += 1 + (jt if acc == k else jf)
        elif code == 0x35:
            pc += 1 + (jt if acc >= k else jf)
        elif code == 0x45:
            pc += 1 + (jt if acc & k else jf)
        elif code == 0x06:
            return k
        else:
            raise AssertionError(f"unexpected opcode {code:#x}")
    raise AssertionError("no return")


ALLOW, KILL = runner.RET_ALLOW, runner.RET_KILL_PROCESS
ERR = lambda e: runner.RET_ERRNO | e  # noqa: E731


@pytest.mark.parametrize("machine", ["x86_64", "aarch64"])
def test_filter_policy(machine):
    prog = runner.build_seccomp(machine)
    arch = runner.AUDIT_ARCH[machine]
    nr = runner.SYSCALLS[machine]
    for name in runner._DENY_NAMES:
        if name in nr:
            assert bpf_eval(prog, nr[name], arch) == ERR(runner.EPERM), name
    assert bpf_eval(prog, nr["clone3"], arch) == ERR(runner.ENOSYS)
    # clone: threads/fork allowed, namespace flags refused
    assert bpf_eval(prog, nr["clone"], arch, (0x003D0F00,)) == ALLOW          # pthread flags
    assert bpf_eval(prog, nr["clone"], arch, (0x11,)) == ALLOW                # fork (SIGCHLD)
    for flag in (0x10000000, 0x20000000, 0x40000000, 0x00020000, 0x08000000):
        assert bpf_eval(prog, nr["clone"], arch, (flag | 0x11,)) == ERR(runner.EPERM)
    # ioctl: TIOCSTI / TIOCLINUX refused, others allowed
    assert bpf_eval(prog, nr["ioctl"], arch, (0, 0x5412)) == ERR(runner.EPERM)
    assert bpf_eval(prog, nr["ioctl"], arch, (0, 0x541C)) == ERR(runner.EPERM)
    assert bpf_eval(prog, nr["ioctl"], arch, (0, 0x5401)) == ALLOW            # TCGETS
    # sockets
    for fam in (1, 2, 10, 16):
        assert bpf_eval(prog, nr["socket"], arch, (fam,)) == ALLOW
    for fam in (17, 40, 31, 38, 0):                     # packet, vsock, bluetooth, alg
        assert bpf_eval(prog, nr["socket"], arch, (fam,)) == ERR(runner.EAFNOSUPPORT)
    # personality
    assert bpf_eval(prog, nr["personality"], arch, (0xFFFFFFFF,)) == ALLOW
    assert bpf_eval(prog, nr["personality"], arch, (0x0040000,)) == ERR(runner.EPERM)
    # ordinary calls pass (read/write/openat numbers)
    ordinary = {"x86_64": (0, 1, 257, 59), "aarch64": (63, 64, 56, 221)}[machine]
    for n in ordinary:
        assert bpf_eval(prog, n, arch) == ALLOW
    # foreign architecture and x32 are killed
    other = runner.AUDIT_ARCH["aarch64" if machine == "x86_64" else "x86_64"]
    assert bpf_eval(prog, 0, other) == KILL
    assert bpf_eval(prog, 0, 0x40000003) == KILL        # i386 compat
    if machine == "x86_64":
        assert bpf_eval(prog, 0x40000000 + 1, arch) == KILL


def test_unknown_architecture_fails_closed(monkeypatch):
    with pytest.raises(runner.RunnerError, match="unsupported architecture"):
        runner.build_seccomp("riscv64")
    monkeypatch.setattr(platform, "machine", lambda: "mips")
    with pytest.raises(runner.RunnerError):
        runner.run(["{python}", "-c", "print(1)"])


@pytest.mark.parametrize("machine,header", [
    ("x86_64", "/usr/include/x86_64-linux-gnu/asm/unistd_64.h"),
    ("aarch64", "/usr/include/asm-generic/unistd.h")])
def test_syscall_table_matches_kernel_headers(machine, header):
    if not os.path.exists(header):
        pytest.skip("kernel headers not installed")
    text = open(header).read()
    checked = 0
    for name, n in runner.SYSCALLS[machine].items():
        m = re.search(rf"#define __NR(?:3264)?_{re.escape(name)}\s+(\d+)", text)
        if m:
            assert int(m.group(1)) == n, name
            checked += 1
    assert checked >= 50


# ── live, in the jail ────────────────────────────────────────────────────────

def jail(code: str):
    return sandbox.run(["{python}", "main.py"], files={"main.py": textwrap.dedent(code).encode()})


@needs_sandbox
@pytest.mark.skipif(MACHINE not in runner.SYSCALLS, reason="arch without a table")
def test_denied_syscalls_return_eperm_inside_jail():
    nr = runner.SYSCALLS[MACHINE]
    calls = {k: nr[k] for k in ("ptrace", "keyctl", "bpf", "io_uring_setup", "userfaultfd",
                                "perf_event_open", "unshare", "mount", "add_key", "kexec_load",
                                "init_module", "process_vm_readv", "setns", "chroot")}
    r = jail(f"""
        import ctypes, json
        libc = ctypes.CDLL(None, use_errno=True)
        out = {{}}
        for name, n in {calls!r}.items():
            rc = libc.syscall(n, 0, 0, 0, 0, 0, 0)
            out[name] = (rc, ctypes.get_errno())
        rc = libc.syscall({nr['clone3']}, 0, 0); out["clone3"] = (rc, ctypes.get_errno())
        rc = libc.syscall({nr['personality']}, 0x0040000); out["personality"] = (rc, ctypes.get_errno())
        print(json.dumps(out))
    """)
    import json
    out = json.loads(r.stdout.strip().splitlines()[-1])
    for name in calls:
        assert out[name] == [-1, 1], (name, out[name])          # EPERM from the filter
    assert out["clone3"] == [-1, 38]                             # ENOSYS
    assert out["personality"] == [-1, 1]


@needs_sandbox
def test_socket_families_and_tiocsti_inside_jail():
    r = jail("""
        import errno, fcntl, os, socket, termios
        res = []
        for fam in (40, 17, 31):                  # vsock, packet, bluetooth
            try:
                socket.socket(fam, socket.SOCK_STREAM if fam != 17 else socket.SOCK_RAW); res.append("open")
            except OSError as e:
                res.append(e.errno)
        fd = os.open("/dev/null", os.O_RDWR)
        try:
            fcntl.ioctl(fd, termios.TIOCSTI, b"x"); res.append("tiocsti-ok")
        except OSError as e:
            res.append(e.errno)                   # EPERM from the filter (ENOTTY without it)
        print(res)
    """)
    assert r.stdout.strip().splitlines()[-1] == "[97, 97, 97, 1]"


@needs_sandbox
def test_seccomp_reported_by_kernel_and_probe():
    r = jail("print([l for l in open('/proc/self/status') if l.startswith('Seccomp')])")
    assert "Seccomp:\\t2" in r.stdout
    checks = sandbox.status()["checks"]
    assert checks["seccomp_filter_active"] is True and checks["vsock_blocked"] is True


@needs_sandbox
def test_normal_workloads_still_work():
    r = jail("""
        import multiprocessing as mp, os, socket, subprocess, sys, threading
        def sq(x): return x * x
        t = threading.Thread(target=lambda: None); t.start(); t.join()
        with mp.Pool(2) as p: assert p.map(sq, range(5)) == [0, 1, 4, 9, 16]
        out = subprocess.run([sys.executable, "-c", "print(41+1)"], capture_output=True, text=True).stdout
        a, b = socket.socketpair(); a.send(b"hi"); assert b.recv(2) == b"hi"
        pid = os.fork()
        if pid == 0: os._exit(7)
        _, st = os.waitpid(pid, 0)
        print("OK", out.strip(), os.WEXITSTATUS(st))
    """)
    assert r.stdout.strip().splitlines()[-1] == "OK 42 7", r.stderr


@needs_sandbox
def test_jail_without_seccomp_is_refused(monkeypatch):
    """Mutation check: if the --seccomp flag is dropped, the probe must refuse the backend."""
    orig = runner.build_argv

    def no_seccomp(*a, **k):
        argv = orig(*a, **k)
        i = argv.index("--seccomp")
        return argv[:i] + argv[i + 2:]
    monkeypatch.setattr(runner, "build_argv", no_seccomp)
    sandbox.reset_probe()
    try:
        info = sandbox.probe(force=True)
        assert not info["usable"] and "seccomp_filter_active" in info["reason"]
    finally:
        monkeypatch.undo()
        sandbox.reset_probe()
