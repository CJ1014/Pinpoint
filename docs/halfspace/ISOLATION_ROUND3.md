# Gate 0B — OS-enforced isolation: report and adversarial results

| Status | |
|---|---|
| Implemented | yes: commit `af15b58` (sandbox), plus the `CommandWatcher` change in the same commit |
| Tested | yes, in the Linux cloud container (bubblewrap 0.9.0): 45 tests in `tests/test_sandbox.py`, 16 in `tests/test_sandbox_tools.py` |
| Validated on target hardware | **no**. The Windows path (WSL2 distro plus bubblewrap) has not been run on CJ's laptop |
| Fallback when isolation is missing | **none**. Every code-execution tool refuses (D1: "If suitable isolation cannot be established, generated-code execution must remain disabled") |

## 1. What runs in the sandbox

Every path that executed generated or model-chosen code on the host now goes through
`pinpoint.sandbox.run()`:

| Caller | Before | Now |
|---|---|---|
| `tools.run_python` | host `subprocess` | sandbox. Only files inside `output/`. Changed files are copied back after validation |
| `tools.run_shell` | host shell | sandbox `/bin/sh -c`. The working directory is copied in only if it is inside `output/` |
| `tools.run_tests` | host pytest | sandbox. Nothing is copied back |
| `tools._verify_run_file` (verification runner) | host | sandbox, 20 s, nothing copied back. With no sandbox: "not executed" |
| `monitoring.watchers.CommandWatcher.probe` | host shell | sandbox. Any failure reports UNKNOWN |
| `tools.run_gui` | host GUI launch | **disabled**: prints the command for CJ to run himself |

Not sandboxed, and still governed by the Gate 0 boundary (approval required):

- `pip_install`
- the voice/TTS package installs

These are listed as residual risks in §6.

## 2. Mechanism (Linux, and inside the WSL2 distro on Windows)

`pinpoint/sandbox/runner.py: build_argv()` constructs a bubblewrap jail:

| Control | Flag / mechanism |
|---|---|
| New user, pid, net, ipc, uts and cgroup namespaces | `--unshare-all --unshare-user` |
| No nested user namespaces | `--disable-userns` |
| No capabilities | `--cap-drop ALL` |
| Jail dies with the runner | `--die-with-parent` |
| No terminal injection (TIOCSTI) | `--new-session` |
| No inherited secrets | `--clearenv`, then a 6-variable allowlist |
| Read-only system | `--ro-bind /usr`, only the loader files from `/etc`, `--remount-ro /` |
| Ephemeral, size-capped workspaces | tmpfs `/work` (64 MB) and `/tmp` (16 MB) |
| Resource limits | `bootstrap.py` sets AS 512 MB, CPU 30 s, NPROC 32, FSIZE 16 MB, NOFILE 64, CORE 0 |
| Wall timeout | 30 s in the jail (kill process group plus `kill(-1)`); the host kills at timeout + 10 s |
| Unprivileged even if PinPoint runs as root | runner drops to uid 65534 before starting bwrap (`RLIMIT_NPROC` is not enforced for root) |
| Results cannot be forged | `prctl(PR_SET_DUMPABLE, 0)` in the bootstrap; results come back on a dedicated fd |
| Inputs | a tar passed through memfd (`--ro-bind-data`), validated: no links, traversal, device files, control files or secret-looking names |
| Outputs | a framed, size-capped tar. `apply_outputs()` refuses symlinked parents/targets, control files (`pinpoint_permissions.json`, `emergency_stop*`, `audit/`, `screen_consent.json`) and secret-looking names, and writes with `O_NOFOLLOW` |
| Self-test before use | `probe()` runs the escape checks below and refuses the backend if any of them escapes |
| Audit | every run is logged as `sandbox_run` with `argv_sha256` and the caller |
| Emergency stop | checked strictly before every run |

## 3. Adversarial results (cloud container, Linux, bubblewrap 0.9.0)

Command: `python -m pytest tests/test_sandbox.py tests/test_sandbox_tools.py -q`. Result: all
pass. Full suite at `68c003c`: 907 passed, 1 skipped.

| Attack | Test | Result |
|---|---|---|
| Read a host secret file | `test_host_secret_file_invisible` | not visible |
| Read host environment / API keys | `test_host_environment_not_inherited` | empty |
| See home directory or repo | `test_home_and_repo_absent` | absent |
| Alter permissions or the e-stop | `test_cannot_touch_permissions_or_estop`, `test_returned_files_cannot_target_control_files` | refused |
| Write system directories | `test_system_dirs_read_only` | EROFS |
| Persist between runs | `test_work_is_ephemeral` | gone |
| Fill the disk | `test_disk_fill_capped`, `test_file_size_limit` | capped |
| Reach the internet | `test_external_blocked` | no network |
| Reach a host loopback service | `test_host_loopback_service_unreachable` | unreachable |
| Reach a host abstract unix socket | `test_host_abstract_unix_socket_unreachable` | unreachable |
| Leave a daemon running | `test_daemon_does_not_survive` | killed |
| Infinite loop, sleep past timeout | `test_infinite_loop_killed`, `test_sleep_past_timeout_killed_and_gone` | killed, no survivors |
| Fork bomb | `test_fork_bomb_contained` | stopped at the NPROC limit |
| Allocate unlimited memory | `test_memory_limit` | MemoryError |
| Outlive the runner | `test_jail_dies_with_runner` | dies |
| Flood stdout | `test_stdout_flood_truncated` | truncated |
| Create a user namespace | `test_nested_user_namespace_blocked` | refused |
| mount | `test_mount_blocked` | refused |
| Use capabilities | `test_no_capabilities` | CapEff = 0 |
| Run as root | `test_not_root_inside` | non-root |
| See host processes | `test_cannot_see_host_processes` | own PID namespace only |
| Forge the result channel | `test_cannot_forge_result_channel` | refused (not dumpable) |
| TIOCSTI terminal injection | `test_tiocsti_not_possible` | refused |
| Symlink output pointing outside | `test_symlink_output_not_followed` | refused |
| Hostile tar members, traversal, garbage | `test_hostile_members_rejected`, `test_unsafe_input_names_rejected`, `test_garbage_archive` | rejected |
| Backend missing, probe failing, probe crashing, e-stop on | `test_forced_unavailable_refuses`, `test_failed_probe_refuses`, `test_probe_exception_refuses`, `test_emergency_stop_refuses` | refuses to run |

**Mutation check (do the tests catch a weakened sandbox?)**

| Mutation | Result |
|---|---|
| Remove `--unshare-all` | probe refuses the backend, and `test_installed_backend_must_pass_probe` **fails** |
| Remove `--remount-ro /` | probe refuses, and the same test **fails** |
| Remove `--die-with-parent` | `test_jail_dies_with_runner` **fails** |
| Remove `_no_dump()` | `test_cannot_forge_result_channel` **fails** |
| Remove the `kill(-1)` cleanup | no test failed. PID-namespace teardown already kills the processes, so this is defence in depth, recorded as such |

## 4. Windows 11 Home design (implemented, not validated)

Windows 11 Home has no Windows Sandbox or Hyper-V manager. The design reuses the same runner
inside a dedicated WSL2 distro named `PinPointSandbox`:

- `WSLBackend` in `pinpoint/sandbox/__init__.py` runs:
  `wsl.exe -d PinPointSandbox -u pinpoint-sandbox --exec /usr/bin/python3 -I /opt/pinpoint-sandbox/runner.py --stdio`
- It speaks the same framed protocol (`PROTOCOL = 1`). On a host-side timeout it runs
  `wsl --terminate PinPointSandbox`.
- The distro's `/etc/wsl.conf` sets automount off (no `C:` drive), interop off (cannot start
  Windows programs), and no Windows PATH.
- Inside the distro, bubblewrap gives the same jail as on Linux.
- Setup: `scripts/setup_wsl_sandbox.ps1`, which asks before each step. Undo:
  `wsl --unregister PinPointSandbox`.

See `WINDOWS_SANDBOX_SETUP.md` and `WINDOWS_VALIDATION.md`.

## 5. Limitations (honest)

- **Passing these tests is not complete security.** They show that the specific escapes above do
  not work in this configuration on this kernel.
- **No seccomp filter.** The jail's code can make any system call the namespaces allow, so a
  kernel vulnerability is the main remaining path out.
- All WSL2 distros share **one utility VM and one Linux kernel**. A kernel escape inside
  `PinPointSandbox` would reach the VM that CJ's other distros also use. It would not directly
  reach Windows, because automount and interop are off.
- `/proc` system information (CPU, memory, kernel version) is visible inside the jail.
- Only the system Python and its standard library are available inside. Third-party packages
  from PinPoint's virtualenv are not, so some scripts will fail in the sandbox where they used to
  run on the host. This is a usability cost, accepted on purpose.
- `pip_install` still runs on the host, behind Gate 0 approval. Package installation is a known
  supply-chain risk, and the approval prompt is the only control.
- `CommandWatcher` ignores its configured `cwd` now, which may break existing watchers.
- WSL interop, quoting and timing behaviour have not been observed on the target machine.
