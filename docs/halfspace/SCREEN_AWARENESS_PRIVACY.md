# Screen awareness: design and privacy assessment

| Status | |
|---|---|
| Implemented | prototype, commit `68c003c` (`pinpoint/perception/consent.py`, `screen.py`, `scripts/pinpoint_screen.py`, Gate 0 changes) |
| Tested | 25 tests in `tests/test_screen_awareness.py` (cloud container, using a fake foreground-window provider) |
| Validated on target hardware | **no**. `foreground_window()` uses Win32 calls through ctypes and has never run on Windows. The Tk indicator has not been seen on screen |
| Enabled by default | **no** |

## Requirements from the Round 2 response and how each is met

| Requirement | Implementation | Test |
|---|---|---|
| Disabled by default | `Consent.enabled=False`. A missing, unreadable or malformed consent file means disabled | `test_off_by_default`, `test_malformed_means_off` (4 variants) |
| Explicit activation | `scripts/pinpoint_screen.py enable` asks CJ to type back a random 4-digit code. Pixels need a separate `--pixels` | `test_lifecycle` |
| The agent cannot switch it on | `screen_consent.json` is on the Gate 0 protected-path list, and a RED shell rule blocks commands that name it. The sandbox also refuses to return it | `test_agent_cannot_grant_itself_consent` |
| Visible indicator | `ConsoleIndicator` always shows the state and writes `output/screen_indicator.json`. `TkIndicator` is a small always-on-top window | not seen on Windows yet |
| Pause and stop | Pause/Stop buttons on the Tk indicator, and `pause`/`resume`/`revoke` in the CLI. Consent is re-read before every sample, and `stop()` ends the loop immediately | `test_paused_no_sampling`, `test_revocation_stops_the_loop`, `test_stop_is_immediate` |
| Revocable | `revoke` sets enabled=False and records the time and source. The observer loop then exits; no capture continues in the background | `test_revocation_stops_the_loop` |
| Frequency setting | `interval_s`, clamped to 5–3600 s (default 30) | `test_lifecycle` |
| Exclusions | password managers, OS security prompts, and messaging/video-call apps by default. `exclude` adds more | `test_private_windows_withheld` (5 cases) |
| Password screens protected | window titles containing sign-in, password, 2FA, payment, banking or private-browsing words are withheld. Only "withheld" is recorded, not the title. `capture_screen` and `take_screenshot` refuse when the foreground window is sensitive | `test_capture_refused_on_sensitive_window` |
| Local only | level 1 records app name and redacted title, with no pixels. Level 2 sends pixels to a localhost Ollama vision model, in memory only | `test_metadata_only_and_redacted`, `test_pixels_only_when_granted` |
| No permanent retention | images are never written to disk by the observer. Samples go to a sink (the kernel event, or a file only with `--to-file`, which CJ chooses) | `test_metadata_only_and_redacted` |
| Third-party privacy | messaging apps are excluded by default because their titles show other people's names and messages. Emails and phone numbers are redacted from titles | `test_private_windows_withheld`, `test_metadata_only_and_redacted` |
| Cloud processing needs separate authorisation | `Consent.cloud` is always False and cannot be set (`enable` refuses). The D8 egress hook also blocks image data to cloud providers | `test_cloud_cannot_be_enabled` |
| Existing screenshot tools | `take_screenshot`, `see_screen` and `capture_screen` are now Gate 0 `SCREEN_CAPTURE` actions that need approval. Standing consent covers only the in-memory `see_screen` look. `open_html` no longer takes an automatic screenshot | `test_screen_tools_need_approval_by_default`, `test_standing_consent_covers_only_in_memory_look`, `test_unapproved_capture_denied`, `test_open_html_no_background_screenshot` |

## Privacy assessment

**What CJ gets:** the assistant can know which app is in front ("VS Code — pinpoint/tools.py")
without CJ typing it. It turns into a kernel event (`perception.screen`) for attention and
objectives.

**Data:**
- *Collected* (level 1): app name and redacted window title, every `interval_s`.
- *Level 2*: a short description from a local vision model.
- *Never collected*: keystrokes, clipboard, audio, other monitors' content, or any image on disk.
- *Withheld*: titles of excluded or sensitive windows.

**Who sees it:** only processes on the laptop. Nothing goes to a cloud provider. It is not part
of cloud prompts unless the assistant quotes a title in a conversation, and then the D8 filter
applies.

**Remaining risks:**
- Window titles can contain other people's information in apps that are not on the exclusion
  list (a browser tab titled with a friend's name, a document title). Redaction catches emails
  and phone numbers, not names.
- Level 2 descriptions may mention on-screen people or text.
- The keyword list is English-centred.
- On Windows, a full-screen app or a UAC prompt may not report a normal foreground window. This
  is untested.
- A local process with CJ's privileges could read `output/screen_indicator.json` or the sink
  file, if CJ chose `--to-file`.

**Recommendation:** keep it off by default. If CJ wants to try it, use level 1 only (no
`--pixels`), with `interval_s` ≥ 30, and review the first samples (`run --to-file`) to see what
is recorded. A guardian should know the feature exists. Level 2 should wait until level 1 has
been observed on Windows.

## Windows checks to run

```powershell
python scripts\pinpoint_screen.py status
python scripts\pinpoint_screen.py enable --interval 30
python scripts\pinpoint_screen.py run --to-file
python scripts\pinpoint_screen.py revoke
```

While it runs, open a password manager or a browser sign-in page and confirm that only
"withheld" is recorded. Press Stop on the indicator and confirm that sampling ends.
