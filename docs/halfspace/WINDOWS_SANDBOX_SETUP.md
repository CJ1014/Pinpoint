# Windows sandbox setup (Gate 0B on Windows 11 Home)

Status: **script written, never run on the target machine.** Until it has been run and the
self-test passes, PinPoint on Windows **refuses to execute generated code at all**. This is by
design: there is no host fallback.

## What it does

`scripts/setup_wsl_sandbox.ps1` asks before each change. It:

1. Checks that WSL2 works. This needs virtualisation enabled in BIOS/UEFI.
2. Creates a **new** distro, `PinPointSandbox`, from Microsoft's catalogue (Ubuntu 24.04, about
   600 MB download). Your other WSL distros are not touched.
3. Inside it: installs `bubblewrap` and `python3`, creates the unprivileged user
   `pinpoint-sandbox`, and copies `runner.py` and `bootstrap.py` to `/opt/pinpoint-sandbox`.
   These files are owned by root and read-only to the sandbox user.
4. Writes `/etc/wsl.conf` with automount off, interop off, `appendWindowsPath=false`, systemd
   off, and `pinpoint-sandbox` as the default user.
5. Restarts the distro and runs PinPoint's escape self-test.

## Run it (CJ, in PowerShell, from the PinPoint folder)

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
git pull
powershell -ExecutionPolicy Bypass -File scripts\setup_wsl_sandbox.ps1
```

After pulling new PinPoint code, refresh the runner:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_wsl_sandbox.ps1 -UpdateRunner
```

Undo everything (this deletes only this distro):

```powershell
wsl --unregister PinPointSandbox
```

## Check it

```powershell
python -c "from pinpoint import sandbox; import json; print(json.dumps(sandbox.status(), indent=1))"
python scripts\validate_windows.py
```

`status()` must report backend `wsl-bubblewrap` with every probe check `true`. Any `false`
means execution stays disabled. That is the correct, safe outcome. Paste the output back.

## If it fails

- **`wsl --install ... --name` is not supported** on your WSL version. Run `wsl --update` first,
  or follow the manual-import instructions the script prints.
- **bubblewrap fails inside WSL** with a "user namespaces" error. Paste the error. Do *not*
  loosen anything to make it pass.
- **Virtualisation is disabled.** It is enabled in the BIOS. This is your and your guardian's
  decision. PinPoint keeps working without code execution.
