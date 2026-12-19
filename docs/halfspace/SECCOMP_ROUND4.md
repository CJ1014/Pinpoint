# Seccomp syscall filtering for the Gate 0B sandbox (Round 4, D13)

*Implementation report.* Commit `9524fc5`. Code: `pinpoint/sandbox/runner.py` (`build_seccomp`, `SYSCALLS`, `_DENY_NAMES`), the probe in `pinpoint/sandbox/__init__.py`, tests in `tests/test_sandbox_seccomp.py` (10 tests), benchmark in `scripts/bench_sandbox.py`.

## 1. Threat model

| | |
|---|---|
| **Protected** | The host (Linux, or Windows through the WSL2 "PinPointSandbox" distro), CJ's files and accounts, and the sandbox boundary itself. |
| **Adversary** | Code running inside the sandbox: model-generated code, a malicious dependency, or a deliberately hostile test program. It has full control of its own process and can make any syscall. |
| **Already in place (Round 3)** | bubblewrap with every namespace unshared, a user namespace with nested user namespaces disabled, all capabilities dropped, a read-only `/usr`, tmpfs workspaces, clearenv, `--die-with-parent`, `--new-session`, rlimits, memfd inputs, no-dump, and a probe-based fail-closed check before every run. |
| **What seccomp adds** | Kernel attack-surface reduction. Namespaces limit what a process can *see*, but every syscall still reaches kernel code, and most container escapes use a kernel bug reachable through an uncommon syscall. The filter removes those entry points. |
| **Not in scope** | Hardware side channels; bugs in syscalls that stay allowed (read, write, mmap and so on); the WSL2 VM boundary itself; hostile code outside the sandbox. |

## 2. Policy (default allow, explicit deny)

Classic BPF, generated with the Python standard library (no libseccomp dependency) and passed to bubblewrap via `--seccomp FD` from a memfd. The program is 146 instructions.

| Category | Syscalls | Result |
|---|---|---|
| Wrong architecture / x32 ABI | arch ≠ native AUDIT_ARCH; nr ≥ 0x40000000 on x86_64 | **kill process** |
| Process inspection | ptrace, process_vm_readv/writev, kcmp, pidfd_getfd, process_madvise | EPERM |
| High-risk kernel subsystems | bpf, perf_event_open, userfaultfd, io_uring_setup/enter/register | EPERM |
| Keyrings | add_key, request_key, keyctl | EPERM |
| Namespaces / mounts | unshare, setns, mount, umount2, pivot_root, chroot, open_tree, move_mount, fsopen, fsconfig, fsmount, fspick, mount_setattr, name_to_handle_at, open_by_handle_at | EPERM |
| clone with namespace flags | clone & 0x7E020000 | EPERM |
| clone3 | (its flags are in memory, which BPF cannot inspect) | **ENOSYS**, so libc falls back to clone, which is checked |
| System state | init/finit/delete_module, kexec_load/file_load, reboot, swapon/off, acct, quotactl(_fd), syslog, settimeofday, clock_settime, adjtimex, clock_adjtime, sethostname, setdomainname, vhangup, iopl, ioperm, uselib, nfsservctl, _sysctl, lookup_dcookie, fanotify_init | EPERM |
| Terminal injection | ioctl TIOCSTI (0x5412), TIOCLINUX (0x541C) | EPERM |
| Socket families | anything except AF_UNIX (1), AF_INET (2), AF_INET6 (10), AF_NETLINK (16) | EAFNOSUPPORT. **Blocks AF_VSOCK (40)**, which in WSL2 reaches the Windows host. |
| personality | anything except 0 / 0xFFFFFFFF (query) | EPERM (blocks READ_IMPLIES_EXEC, ADDR_NO_RANDOMIZE and similar) |
| Everything else | | allow |

Tables exist for x86_64 and aarch64 and are checked against kernel headers.

**Why default-allow instead of an allowlist.** Python, compilers and test runners use a wide and changing set of syscalls. An allowlist would break legitimate workloads unpredictably, and getting it wrong is worse than the residual risk, given the namespace and capability layers underneath. This is a deliberate trade-off. An allowlist is listed as future hardening.

## 3. Fail-closed behaviour

- **Unknown architecture:** `RunnerError` before any process starts.
- **Filter cannot be built or passed** (memfd failure): the run raises; nothing executes without a filter.
- **Probe:** `seccomp_filter_active` (`Seccomp: 2` in /proc/self/status) and `vsock_blocked` are required checks. A sandbox that reports either as false is refused.
- **Mutation test:** a jail started without `--seccomp` is refused by the probe (`test_jail_without_seccomp_is_refused`).
- **Wrong-architecture syscalls kill the process.** They are not merely refused, so a 32-bit ABI bypass cannot run.

## 4. Adversarial and compatibility results (container, Linux 6.18.44, x86_64)

| Test | Result |
|---|---|
| A cBPF interpreter runs the generated program on both architectures, for every deny entry, the argument filters and the allow path | pass |
| Inside the jail: ptrace, bpf, unshare, mount, keyctl, perf_event_open, userfaultfd, io_uring_setup return EPERM | pass |
| clone3 returns ENOSYS; threads still work through the clone fallback | pass |
| personality(READ_IMPLIES_EXEC) returns EPERM | pass |
| socket(AF_VSOCK / AF_PACKET / AF_BLUETOOTH) returns errno 97 | pass |
| ioctl(TIOCSTI) returns EPERM | pass |
| Threads, multiprocessing, subprocess, socketpair and fork work under the filter | pass |
| Whole repository test suite | pass |

## 5. Overhead (25 runs each, 4 vCPU container)

| Program | No seccomp (median) | Seccomp (median) |
|---|---|---|
| trivial | 0.0661 s | 0.0659 s |
| CPU-bound | 0.2168 s | 0.2170 s |
| syscall-heavy | 0.1164 s | 0.1161 s |

The difference is within noise. **Windows/WSL2 numbers are not measured yet.** That is part of the D9 laptop run: `scripts/validate_windows.py` checks that seccomp is active and vsock is blocked inside the WSL distro.

## 6. Remaining attack surface (honest)

1. Every allowed syscall is still kernel attack surface. That includes the network families, which are needed for localhost model access in some tools; the default sandbox has no network namespace route.
2. AF_NETLINK is allowed because some libc and Python paths use it. It is a historically buggy area, and restricting it to specific netlink protocols is future work.
3. Kernel bugs in the namespace/bubblewrap machinery, and in WSL2's own VM boundary.
4. Resource exhaustion inside rlimits, such as memory pressure on the host.
5. A future argument-inspection need (for example ioctl allowlists) needs more BPF. Landlock (filesystem) is a complementary layer not used yet.

## 7. Python audit hooks: a separate review (they are NOT OS isolation)

`pinpoint/kernel/shadow.py` installs a `sys.addaudithook` guard in the kernel process. It also enforces part of the assistant boundary.

| Property | Audit hook | Seccomp + namespaces |
|---|---|---|
| Enforced by | the same Python process | the OS kernel |
| Bypassable by native code (ctypes, C extensions, `os.write` to an already-open fd) | **yes** | no |
| Survives a hostile process | **no** | yes |
| Purpose | Stop *our own trusted code* from doing something it should not (mis-wiring, bugs, future changes) | Contain *untrusted* code |

What the hook does well:
- It cannot be removed once installed (PEP 578).
- It blocks spawn/exec/fork, kill, non-local network access, writes outside its roots, ctypes loading after installation, registry writes and browser launches.
- An import block stops the kernel from loading tool or executor modules.

Known gaps:
- Code that was already imported before installation, or native extensions, can act without raising audit events.
- File descriptors opened before installation can be written to.
- Not every stdlib path raises an event: `os.write` on an fd does not.
- PEP 578 itself states that hooks are not a sandbox.

**Conclusion.** This is acceptable for the kernel, which never runs model-generated code. All generated code runs only in the Gate 0B sandbox (namespaces + seccomp). The hook must never be described or used as isolation for untrusted code. A stronger option for the kernel (run it inside the Gate 0B sandbox with the inbox mounted read-only) is proposed in `INTEGRATION_ROUND4.md`.
