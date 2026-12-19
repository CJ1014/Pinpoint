# Laptop runbook — Round 4 (D9): validation, E00, E01

**Status: instructions only. Nothing in this file has been run on CJ's laptop.** Per D9, no hardware result is reported until the files from these steps come back.

Machine: GIGABYTE AERO X16, Ryzen AI 7 350, RTX 5060 Laptop (8 GB), 32 GB RAM, Windows 11 Home, PowerShell, Python 3.14. Folder: `C:\Users\cjand\OneDrive\Desktop\pinpoint`.

**Budget (approved): about 95 GPU-minutes, in two supervised sessions.**
- Session 1: validation (no GPU) + E00 (45 GPU-min).
- Session 2: E01 (50 GPU-min, including the optional v2 run).

Rules:
- Stay at the laptop the whole time. Keep it plugged in, on a hard surface, with nothing else heavy running.
- Stop at once if anything looks wrong: Ctrl+C, or create a file called `STOP` in the output folder it prints.

> **OneDrive note.** The repo lives in a OneDrive-synced folder. OneDrive may try to sync `output\` while runs write to it. That is harmless but uses bandwidth. You can pause OneDrive syncing (tray icon → Pause syncing → 2 hours) during runs. This is optional.

---

## Session 1 (about 60–80 minutes total)

### 1.1 Update and run the tests (no GPU, about 5–10 min)

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
git pull
git log -1 --oneline
python --version
python -m pip install -r requirements.txt
python -m pytest -q
```

**Expect**
- `git log` shows the latest Round 4 commit.
- `Python 3.14.x`.
- pytest ends with a line like `NNNN passed` (and maybe some `skipped`) and no `failed`. Windows-only skips are normal.

**If a test fails:** copy the last 40 lines and send them. Do not try to fix it yourself, and do not continue to the GPU steps until we have looked at it.

### 1.2 WSL sandbox (only if not done in Round 3; changes your system, so read this first)

`scripts\setup_wsl_sandbox.ps1` creates a separate WSL2 Linux distro called **PinPointSandbox**, used only to run generated code in isolation.

**What it changes**
- It enables the WSL feature if it is off. That needs admin rights and possibly a restart.
- It downloads an Ubuntu base image from Microsoft/Canonical (about 1 GB of disk).
- It copies `runner.py` and `bootstrap.py` into that distro.

It does not touch your existing WSL distros or your files. **Undo:** `wsl --unregister PinPointSandbox`.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_wsl_sandbox.ps1
```

Seccomp (D13) lives inside `runner.py`, so re-running the script after `git pull` updates it. If you set the sandbox up in Round 3, **re-run this once** so the distro gets the new runner.

### 1.3 Validation script (no GPU, about 3–6 min)

```powershell
python scripts\validate_windows.py --skip-tests
```

**Expect** (one line per check):

| Check | Expected |
|---|---|
| environment | PASS (shows Windows 11, Python 3.14, RTX 5060) |
| authorization boundary | PASS |
| case-insensitive paths / path normalization | PASS (these are the Windows-only checks) |
| emergency stop | PASS |
| background process tree | PASS (SKIP if psutil is missing: `python -m pip install psutil`) |
| sandbox (Gate 0B) | PASS if 1.2 is done; otherwise FAIL with "fail closed" (safe: generated code is refused) |
| **sandbox seccomp and vsock** | PASS: `Seccomp: 2`, `vsock_blocked: True`, `ptrace_eperm: True` |
| **kernel v2 smoke** | PASS |
| **read-only integration off by default** | PASS, `your_real_setting: OFF` (unless you turned it on) |
| **screen awareness off unless consented** | PASS |
| resource sample | PASS (CPU, RAM, disk, battery, GPU temperature) |
| dependencies | PASS |
| Ollama | PASS if Ollama is running with a model; otherwise SKIP |

The script writes `output\validation\windows-<time>.json`. **Send that file.**

### 1.4 Models (your choice; uses disk, no GPU)

```powershell
ollama --version
ollama list
nvidia-smi
```

Write down the idle GPU temperature. Pull the models you want to *measure*. Check the exact tags on ollama.com, because they change. Three 3–8B 4-bit models is plenty, at about 4–5 GB each.

### 1.5 E00 benchmark (budget 45 GPU-minutes)

```powershell
python -m research.e00_bench --models <model1> <model2> <model3> --budget-minutes 45 --gpu-probe
```

**Expect**
- A line per model and step, with the output folder printed at the start.
- It stops by itself at 45 minutes, or earlier when done.
- Then `output\research\e00\e00_bench-<hash>\summary.md`.

**Control**
- Pause: create `PAUSE` in the output folder; delete it to continue.
- Stop: `STOP` or Ctrl+C.
- Resume: run the same command again.
- **The run stops itself if the GPU reaches 83 °C.**

**Send:** `summary.md` and `summary.json` from that folder.

---

## Session 2 (about 60 minutes)

### 2.1 E01 v1 with a real model (pre-registered in Round 3; budget up to 50 min)

Pick the best *eligible* model from E00. Eligible means: JSON validity ≥ 98%, fully on GPU, ≥ 15 tokens/s, no errors.

```powershell
python -m research.e01 --config e01_ollama_v1 --model <model> --max-model-minutes 50 --gpu-probe
```

At the end it prints `model_minutes_used`. **Write that number down.**

### 2.2 OPTIONAL: kernel v2 with a real model (only if 2.1 used ≤ 30 minutes)

Set the budget to whatever is left so the total stays within 50 (for example, 2.1 used 22 → `--max-model-minutes 20`, the config's own cap):

```powershell
python -m research.e01 --config e01_ollama_v2 --model <same model> --max-model-minutes <50 minus used, max 20> --gpu-probe
```

This runs v1, v2 and the baselines on 5 held-out seeds × 200 events with the real model. If it stops on budget, the partial results still count and are reported as partial.

**Send:** `summary.md` and `summary.json` from each `output\research\e01\...` folder. Do not send `answers-*.jsonl` or `events.jsonl` unless asked.

---

## Troubleshooting

| Symptom | Likely cause | Do this |
|---|---|---|
| `ModuleNotFoundError: httpx` (or similar) | dependencies not installed for this Python | `python -m pip install -r requirements.txt` |
| `py` / `python` opens the Microsoft Store | the Store alias is in front of the real Python | Settings → Apps → Advanced app settings → App execution aliases → turn off the python.exe aliases |
| Ollama check SKIP "not reachable" | Ollama not running | start the Ollama app, then `ollama list` |
| E00 says a model is not eligible / partly on CPU | does not fit in 8 GB VRAM with its context | use a smaller or more quantised model; this is a result, not an error |
| GPU temperature stop at 83 °C | thermal limit (protective) | let it cool, check the vents and the surface, resume with the same command |
| sandbox FAIL after `git pull` | distro still has the old runner | re-run `scripts\setup_wsl_sandbox.ps1` |
| seccomp check FAIL with `Seccomp: 0` | the WSL kernel lacks seccomp or bubblewrap is too old | send the JSON; the sandbox will refuse to run code (fail closed) |
| `wsl` errors about virtualization | virtualization off in firmware | stop here and send the error; changing BIOS settings is your decision |
| Windows Defender asks about Python network access | local Ollama connection (127.0.0.1) | "Private networks" is enough; nothing needs public access |
| Laptop very hot or loud | normal under GPU load, but stay within limits | Ctrl+C; nothing is lost, and runs resume |

## What these steps change on your laptop

- New folders inside the repo: `output\validation`, `output\research\e00`, `output\research\e01`.
- Model files in Ollama's model folder, from your own `ollama pull`.
- With 1.2 only: the WSL feature and the PinPointSandbox distro (undo: `wsl --unregister PinPointSandbox`).
- No registry edits, no services, no startup entries, no accounts, nothing sent to the internet. Ollama runs locally; model pulls are your own downloads.
