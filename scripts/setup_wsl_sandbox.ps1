<#
.SYNOPSIS
  Creates the dedicated WSL2 distro that PinPoint uses as its code sandbox
  (Gate 0B). Windows 11 Home has no Windows Sandbox, so isolation is
  bubblewrap running inside this separate, locked-down Linux distro.

.DESCRIPTION
  CJ runs this himself, from the PinPoint folder, in PowerShell. It asks
  before each step that changes the machine. What it does:

    1. Checks that WSL2 works (needs virtualization enabled in BIOS/UEFI).
    2. Creates a NEW distro called PinPointSandbox (your other distros are
       untouched). Download: Ubuntu 24.04 from Microsoft's WSL catalog (~600 MB).
    3. Inside it: installs bubblewrap and python3, creates an unprivileged
       user 'pinpoint-sandbox', copies runner.py + bootstrap.py to
       /opt/pinpoint-sandbox (owned by root, read-only to the sandbox user).
    4. Writes /etc/wsl.conf so the distro has NO Windows drive mounts
       (automount off), NO ability to launch Windows programs (interop off),
       and no Windows PATH.
    5. Restarts the distro and runs PinPoint's escape self-test.

  Undo everything:  wsl --unregister PinPointSandbox
  (deletes only this distro).

.PARAMETER UpdateRunner
  Only re-copy runner.py and bootstrap.py (after pulling new PinPoint code).
#>
param([switch]$UpdateRunner)

$ErrorActionPreference = "Stop"
$Distro = "PinPointSandbox"
$Repo = Split-Path -Parent $PSScriptRoot
$Runner = Join-Path $Repo "pinpoint\sandbox\runner.py"
$Bootstrap = Join-Path $Repo "pinpoint\sandbox\bootstrap.py"

function Confirm-Step($msg) {
    $a = Read-Host "$msg  Type YES to continue"
    if ($a -ne "YES") { Write-Host "Stopped. Nothing further was changed."; exit 1 }
}

function Invoke-InDistro($cmd) {
    wsl.exe -d $Distro -u root --exec sh -c $cmd
    if ($LASTEXITCODE -ne 0) { throw "Command failed inside ${Distro}: $cmd" }
}

function Copy-IntoDistro($src, $dest) {
    # cmd.exe redirection passes the file bytes through unchanged (no BOM/CRLF
    # conversion), and works even after Windows drive mounts are disabled.
    cmd.exe /c "wsl.exe -d $Distro -u root --exec sh -c ""cat > $dest && chmod 644 $dest && chown root:root $dest"" < ""$src"""
    if ($LASTEXITCODE -ne 0) { throw "Copy failed: $src" }
}

function Test-Distro {
    $names = (wsl.exe --list --quiet) -replace "`0", "" | Where-Object { $_.Trim() -ne "" }
    return ($names | ForEach-Object { $_.Trim() }) -contains $Distro
}

if ($UpdateRunner) {
    if (-not (Test-Distro)) { throw "$Distro does not exist yet. Run without -UpdateRunner first." }
    Copy-IntoDistro $Runner "/opt/pinpoint-sandbox/runner.py"
    Copy-IntoDistro $Bootstrap "/opt/pinpoint-sandbox/bootstrap.py"
    Write-Host "Runner updated."
    exit 0
}

Write-Host "== Step 1: WSL status =="
wsl.exe --status
wsl.exe --version
if ($LASTEXITCODE -ne 0) {
    Write-Host "WSL is not installed or too old. Install it with:  wsl --install   (needs a reboot), then re-run."
    exit 1
}

if (Test-Distro) {
    Write-Host "== $Distro already exists; skipping creation =="
} else {
    Confirm-Step "== Step 2: create a NEW WSL distro '$Distro' from Ubuntu-24.04 (~600 MB download)."
    wsl.exe --install Ubuntu-24.04 --name $Distro --no-launch
    if ($LASTEXITCODE -ne 0) {
        Write-Host @"
Your WSL version does not support 'wsl --install --name'. Update WSL with
  wsl --update
and re-run. (Alternative, if you already have an Ubuntu-24.04 distro you do
not mind copying:  wsl --export Ubuntu-24.04 `$env:TEMP\u.tar ;
wsl --import $Distro `$env:LOCALAPPDATA\$Distro `$env:TEMP\u.tar )
"@
        exit 1
    }
}

Confirm-Step "== Step 3: inside $Distro, install bubblewrap + python3 and create the sandbox user."
Invoke-InDistro "export DEBIAN_FRONTEND=noninteractive; apt-get update -q && apt-get install -y -q bubblewrap python3"
Invoke-InDistro "id pinpoint-sandbox >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin pinpoint-sandbox"
Invoke-InDistro "mkdir -p /opt/pinpoint-sandbox && chown root:root /opt/pinpoint-sandbox && chmod 755 /opt/pinpoint-sandbox"
Copy-IntoDistro $Runner "/opt/pinpoint-sandbox/runner.py"
Copy-IntoDistro $Bootstrap "/opt/pinpoint-sandbox/bootstrap.py"

Confirm-Step "== Step 4: lock the distro down (no Windows drives, no Windows programs) and restart it."
$conf = @"
[automount]
enabled = false
mountFsTab = false

[interop]
enabled = false
appendWindowsPath = false

[user]
default = pinpoint-sandbox

[boot]
systemd = false
"@
$tmp = New-TemporaryFile
[IO.File]::WriteAllText($tmp, ($conf -replace "`r`n", "`n"))
Copy-IntoDistro $tmp "/etc/wsl.conf"
Remove-Item $tmp
wsl.exe --terminate $Distro

Write-Host "== Step 5: checks =="
Write-Host "-- Windows drives must be absent (expect: NO_MNT_C):"
wsl.exe -d $Distro -u pinpoint-sandbox --exec sh -c "test -e /mnt/c && echo MNT_C_PRESENT || echo NO_MNT_C"
Write-Host "-- Windows programs must not launch (expect: INTEROP_OFF):"
wsl.exe -d $Distro -u pinpoint-sandbox --exec sh -c "ls /proc/sys/fs/binfmt_misc/WSLInterop >/dev/null 2>&1 && echo INTEROP_ON || echo INTEROP_OFF"
Write-Host "-- PinPoint escape self-test (expect: usable: true, every check true):"
Push-Location $Repo
python -c "from pinpoint import sandbox; import json; print(json.dumps(sandbox.status(), indent=1))"
Pop-Location
Write-Host "Done. To remove everything:  wsl --unregister $Distro"
