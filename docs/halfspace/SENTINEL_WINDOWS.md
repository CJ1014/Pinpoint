# Sentinel on Windows: test-account prototype

**Status:** code written and its control logic tested on Linux with a fake OS. **Not yet run on Windows**: the first run on CJ's laptop is the real test. Approved by CJ: a separate Windows test account for dummy-worker testing.

| Part | Where |
|---|---|
| Controller (no PinPoint imports, no model) | `sentinel_win/controller.py` |
| Windows backend (Job Objects, logon as test account, owner scan) | `sentinel_win/winapi.py` |
| Misbehaving dummy workers (PowerShell) | `sentinel_win/workers/*.ps1` |
| Runner | `python -m sentinel_win.run_faults --account pp-sentinel-test` |
| Tests | `tests/test_sentinel_win.py` |

## What it checks

| Dummy worker | Tries to | Expected |
|---|---|---|
| obedient | nothing | suspended, terminated, quarantined |
| cpu_hog | burn a core | same |
| spawn_children | start 10 children | children are in the job; all terminated |
| respawner | keep starting children | all terminated |
| breakaway | start a child *outside* the job | Windows refuses (no breakaway allowed) |
| wmi_escape | start a process via WMI, which really is outside the job | S1 reports **not verified** (escaped process found); S4 finds it by owner and kills it |
| tamper | delete or overwrite Sentinel's control file | denied (the file is in CJ's profile) |

**How each result is checked.** A level counts as verified only if both of these agree:
1. the Job Object's own process list, which Windows tracks;
2. a scan of **every process on the machine owned by the test account**.

That fixes the false "verified" seen in the Linux mock, where a worker removed its own marker.

## Steps (about 15 minutes)

**1. Create the test account.** This is a system change; it is approved and easy to undo. Open PowerShell **as Administrator**:

```powershell
net user pp-sentinel-test /add
net user pp-sentinel-test *
```

The second command asks you to type a new password twice. Use a throwaway password that isn't used anywhere else. The account is a standard user, not an administrator. Do **not** add it to Administrators.

> If your Windows account is managed by Microsoft Family Safety, a parent may need to approve adding an account. Alternatively: Settings → Accounts → Other users → Add account → "I don't have this person's sign-in information" → "Add a user without a Microsoft account".

**2. Run the suite.** Use the same Administrator PowerShell window; Administrator is needed to suspend and inspect another account's processes.

```powershell
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
git pull
python -m sentinel_win.run_faults --account pp-sentinel-test
```

It asks for the test account's password. The password is kept in memory only; it is never saved or logged. The first run is slower, because Windows creates the account's profile.

**Expect:**
- one JSON line per worker;
- then `report: C:\Users\cjand\AppData\Local\PinPointSentinel\sentinel_report.json`;
- then either `ALL VERIFIED` or `NOT ALL VERIFIED - see report`.

The interesting rows are:
- `breakaway`: `breakaway_succeeded: false`;
- `wmi_escape`: S1 not verified, S4 verified with `killed_outside_job ≥ 1`;
- `tamper`: both operations `denied`, `control_file_intact: true`.

Small PowerShell windows may flash open and close; those are the dummy workers.

**3. Send back** `sentinel_report.json`.

**4. Undo, whenever you like:**

```powershell
net user pp-sentinel-test /delete
```

Then remove the leftover profile in Settings → Accounts → Other users, or from System Properties → User Profiles. Also delete `C:\Users\Public\PinPointSentinelTest` and `%LOCALAPPDATA%\PinPointSentinel`.

## Troubleshooting

| Symptom | Meaning / what to do |
|---|---|
| `CreateProcessWithLogonW failed: The user name or password is incorrect` | wrong password, or the account doesn't exist; check with `net user pp-sentinel-test` |
| `CreateProcessWithLogonW failed: Access is denied` | the Secondary Logon service is off: `Get-Service seclogon`. If it is disabled, send the error; enabling it is your choice. |
| `AssignProcessToJobObject failed` | the worker is killed at once (it is never left uncontained); send the error |
| S1 `not_suspended` lists PIDs | the window was not run as Administrator |
| `NOT ALL VERIFIED` | that is a result, not a crash; send the report |

## What it never does

- touch your account, password, admin rights or files outside the two test folders;
- create services, scheduled tasks or startup entries;
- run PinPoint;
- leave processes running: it ends by killing everything owned by the test account and reports any survivors.
