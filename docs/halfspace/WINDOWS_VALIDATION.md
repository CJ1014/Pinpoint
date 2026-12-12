# Windows validation procedure

Status: **procedure and script written. No Windows results exist yet.** Per the Round 2 response:
"Do not claim Windows validation has occurred until actual results from the target machine are
available." Nothing in the Round 3 packet claims Windows validation.

## Steps (CJ, about 10 minutes, no GPU needed)

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
git pull
python --version
python -m pytest -q
python scripts\validate_windows.py
```

`scripts/validate_windows.py` is read-only. It works in a temporary `PINPOINT_HOME`, installs
nothing, and makes no internet connections. The only connection is to local Ollama, and
`--no-model` skips it. It writes `output\validation\windows-<timestamp>.json`.

| Check | What it proves |
|---|---|
| environment | OS build, Python version, repo commit |
| test suite | full pytest result on Windows (`--skip-tests` to skip) |
| authorisation | Gate 0 `authorize` refuses consequential actions without approval |
| case / alias handling | protected paths match under case changes, trailing dots and spaces, `::$DATA` streams, and 8.3 short names |
| path normalisation | `realpath` behaviour on OneDrive paths |
| emergency stop | an agent cannot clear it; only `HUMAN` can |
| process-tree kill | a child process tree is fully terminated on Windows |
| sandbox | backend status and probe result (expected to FAIL until the WSL setup is done, and execution stays disabled) |
| dependencies | importable packages |
| Ollama | local endpoint reachable, models listed |

## In the cloud container (Linux), for reference only

The script ran there with 5 PASS, 0 FAIL, 4 SKIP. The Windows-specific checks skip on Linux.
**This is not Windows validation.**

## Then

Paste the JSON file's contents into the Halfspace thread. Round 4 can only mark a Windows
item "validated on target hardware" if it is in that file.
