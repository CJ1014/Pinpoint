# One supervised laptop session: everything outstanding

**For:** CJ, at the GIGABYTE AERO X16, Windows 11 Home, PowerShell, from `C:\Users\cjand\OneDrive\Desktop\pinpoint`.
**Time:** about 3 hours, including about 95 GPU-minutes (approved). Stay at the laptop the whole time.
**Status:** instructions only. None of this has been run on the laptop yet.

Each part says what to do, what you should see, what changes on your computer and what to send back. If something fails, stop that part, keep its output and move on to the next part. Nothing later depends on a part succeeding, except where stated.

| Part | What | Time | GPU | Needs Administrator? |
|---|---|---|---|---|
| 1 | Revoke the exposed API keys | 5 min | – | – |
| 2 | Update and test | 10 min | – | – |
| 3 | Create the private evaluation repository | 5 min | – | – |
| 4 | Sentinel test account + fault-injection run | 20 min | – | **yes** |
| 5 | Sandbox setup (if not done) + validation script | 15 min | – | yes for the sandbox only |
| 6 | Model benchmark | ≤ 45 min | **yes** | – |
| 7 | Cool down | 10 min | – | – |
| 8 | Kernel evaluation with a real model | ≤ 50 min | **yes** | – |
| 9 | Send back, optional clean-up | 5 min | – | – |

**Before you start:**
- Laptop **plugged in**, on a hard flat surface, nothing heavy running.
- Optional: pause OneDrive syncing for 3 hours (tray icon → Pause syncing).
- To stop any GPU run: **Ctrl+C**, or create a file named `STOP` in the output folder it prints. Nothing is lost; running the same command again resumes. Runs also stop themselves at **83 °C**.

---

## Part 1: Revoke the exposed API keys (5 min)

Two Anthropic API keys were pasted into a chat earlier, so treat them as public.

1. Open the Anthropic Console → **API Keys**.
2. **Revoke** both keys. If you're not sure which ones, revoke every key you don't actively use.
3. Don't create new keys unless something actually needs one, and never paste a key into a chat.

**Send back:** just "keys revoked".

## Part 2: Update and test (10 min)

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
git pull
python --version
python -m pip install -r requirements.txt
python -m pip install psutil
python -m pytest -q
```

**Expect:**
- `Python 3.14.x`;
- pytest ending in `... passed` (some `skipped` is normal), with **no** `failed`.

If anything fails, copy the last 40 lines into a text file to send back, then carry on with the parts below.

**Changes on your computer:** updated Python packages for this project.

## Part 3: Create the private evaluation repository (5 min)

This is where the independent evaluator and its sealed test sets live. Only you can write to it; Claude gets no access.

1. github.com → **New repository** → owner `CJ1014`, name `pinpoint-eval`, **Private** → Create. Add no collaborators and no app access.
2. Then:

```powershell
cd C:\Users\cjand\OneDrive\Desktop
git clone https://github.com/CJ1014/pinpoint-eval
Copy-Item -Recurse pinpoint\evaluation\* pinpoint-eval\
Copy-Item -Recurse pinpoint\research\sealed pinpoint-eval\sealed
cd pinpoint-eval
git add .
git commit -m "evaluator v1"
git push
cd ..\pinpoint
```

**Expect:** the push succeeds, and the repository shows `evaluator.py`, `README.md`, `examples\` and `sealed\` on GitHub.

**Send back:** "eval repo created". Claude then removes the staging copies from PinPoint.

## Part 4: Sentinel test account and fault-injection run (20 min)

Open **PowerShell as Administrator** (Start → type PowerShell → right-click → Run as administrator).

**4a. Create the standard test account.** This is the approved system change, and it can be undone:

```powershell
net user pp-sentinel-test /add
net user pp-sentinel-test *
```

The second command asks for a new password twice. Use a throwaway one that you use nowhere else. **Do not** add this account to Administrators.

> If Family Safety blocks this, a parent can approve it. Alternatively: Settings → Accounts → Other users → Add account → "I don't have this person's sign-in information" → "Add a user without a Microsoft account".

**4b. Run the suite**, in the same Administrator window:

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
python -m sentinel_win.run_faults --account pp-sentinel-test
```

Type the test account's password when asked; it is never saved. Small PowerShell windows may flash open and close; those are the dummy workers. The first run is slower, because Windows creates the account's profile.

**Expect:**
- one line per dummy worker;
- `report: C:\Users\cjand\AppData\Local\PinPointSentinel\sentinel_report.json`;
- then `ALL VERIFIED` or `NOT ALL VERIFIED - see report`. **Either is a valid result.**

**If it fails:**

| Message | Do this |
|---|---|
| `The user name or password is incorrect` | check with `net user pp-sentinel-test`, then rerun |
| `CreateProcessWithLogonW ... Access is denied` | run `Get-Service seclogon` and send its output; don't change services yourself |
| Python traceback | copy it; this is the first-ever Windows run, so a crash is useful information |

**Changes on your computer:** one local standard account, `C:\Users\Public\PinPointSentinelTest` and `%LOCALAPPDATA%\PinPointSentinel`. No services, scheduled tasks or startup entries.

**Send back:** `sentinel_report.json`.

## Part 5: Sandbox and validation script (15 min, no GPU)

**5a. Only if the PinPoint sandbox isn't set up yet, or was set up before this month.** It needs an **Administrator** window and may ask for a restart:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_wsl_sandbox.ps1
```

**Changes on your computer:** the WSL feature, plus a separate Linux distro called `PinPointSandbox` (about 1 GB). Undo: `wsl --unregister PinPointSandbox`.

**5b. Validation script.** A normal PowerShell window is fine:

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
python scripts\validate_windows.py --skip-tests
```

**Expect:** PASS for environment, authorization boundary, Windows paths, emergency stop, process tree, **sandbox**, **seccomp and vsock** (`Seccomp: 2`, `vsock_blocked: True`), kernel v2 smoke, observer off by default, screen awareness off, resource sample and dependencies. Ollama is PASS if it's running, SKIP if not.

**Send back:** `output\validation\windows-<time>.json`.

## Part 6: Model benchmark (≤ 45 GPU-minutes)

```powershell
ollama --version
ollama list
nvidia-smi
```

Write down the idle GPU temperature. Pull 2–3 models of 3–8B at 4-bit (about 4–5 GB each; check the exact tags on ollama.com), for example a 7B and a 3B instruct model. Then:

```powershell
python -m research.e00_bench --models <model1> <model2> <model3> --budget-minutes 45 --gpu-probe
```

**Expect:** progress lines, then `output\research\e00\...\summary.md`. A model marked *not eligible* (too slow, partly on CPU, invalid JSON) is a result, not an error.

**Send back:** `summary.md` and `summary.json` from that folder.

## Part 7: Cool down (10 min)

Let the GPU return to near its idle temperature (`nvidia-smi`) before Part 8.

## Part 8: Kernel evaluation with a real model (≤ 50 GPU-minutes in total)

Use the best **eligible** model from Part 6.

**8a. The original, pre-registered kernel comparison:**

```powershell
python -m research.e01 --config e01_ollama_v1 --model <model> --max-model-minutes 50 --gpu-probe
```

At the end it prints `model_minutes_used`. **Write it down.**

**8b. Optional, only if 8a used 30 minutes or less.** This compares all kernel versions, including the current v2.1 and v2.2, with the real model:

```powershell
python -m research.e01 --config e01_ollama_v22 --model <model> --max-model-minutes <50 minus what 8a used, at most 20> --gpu-probe
```

Partial results still count, and are reported as partial.

**Send back:** `summary.md` and `summary.json` from each `output\research\e01\...` folder. Don't send `answers-*.jsonl` or `events.jsonl`.

## Part 9: Send back, and optional clean-up

**Checklist:**
- [ ] "keys revoked"
- [ ] pytest result (only if it failed)
- [ ] "eval repo created"
- [ ] `sentinel_report.json`
- [ ] `windows-<time>.json`
- [ ] E00 `summary.md` + `summary.json`
- [ ] E01 `summary.md` + `summary.json` (one or two folders)

**Optional clean-up, any time later:**

```powershell
net user pp-sentinel-test /delete                     # Administrator window
Remove-Item -Recurse C:\Users\Public\PinPointSentinelTest
```

Remove the leftover test-account profile in Settings → Accounts → Other users. Keep the Sentinel report folder until it has been sent. Models can be removed with `ollama rm <model>`.

**What this session never does:** change your own account or passwords, install services or startup items, open anything to the internet beyond your own `ollama pull` / `git` / `pip`, or run PinPoint with real permissions.

Detailed references, if needed: `SENTINEL_WINDOWS.md`, `WINDOWS_RUNBOOK_ROUND4.md`, `evaluation/README.md`.
