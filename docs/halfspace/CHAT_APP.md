# PinPoint chat app

**Status:** ready for a real playtest on CJ's laptop. Tested in the cloud container against a real Ollama running `llama3.1:8b` (the same model file as on the laptop, digest `46e0c10c039e`), on CPU only. It has **not yet been run on Windows or on the RTX 5060**.

## Start it

```
cd C:\Users\cjand\OneDrive\Desktop\pinpoint
git pull
.\start.bat
```

It opens in the browser at `http://127.0.0.1:8765/`. Ollama must be running (the Ollama app from the Start menu). Close it with **Quit PinPoint** on the page, or Ctrl+C in the window; either one frees the GPU memory.

The old console app is still available, unchanged except for its model setting, as `.\start_legacy.bat`.

## What was wrong with the live app (audit of `start.bat` → `main.py`)

| Area | Finding | Evidence |
|---|---|---|
| Conversation handling | Any message containing "make", "fix", "add", "update", "write", "yeah", "ok", "sure"… left chat and started an **autonomous agent session** (multi-step, tool-using, slow). "update" ran `git pull`; "what's on…" took a screenshot. | `main.py` `_chat_mode` |
| Replies | Only the **first line** of each reply was shown; an empty reply printed a hard-coded **"yeah."** | `main.py` `_clean`, fallback |
| Unrequested actions | Idle "inner monologue" thoughts and self-chosen projects were injected into the chat and could start sessions on their own (`[PINPOINT ACT]`). | `main.py` idle thread |
| System prompt | ~3,150 tokens every message: an old project-history file, simulated inner state, and contradictory rules (e.g. "you can SEE CJ's screen. This isn't pretend" next to "you cannot perceive his screen"). Temperature 1.0. | measured: `prompt_eval_count` 3,152 on the first message |
| Model and hardware | Autonomous sessions defaulted to a second model, `qwen2.5-coder:14b` (9 GB), loaded next to the chat model: about 14 GB on an 8 GB GPU, so it spills to system RAM. The original default, `llama3.3` (42 GB), exceeded even the 32 GB of RAM. | `agent.py` `AGENT_MODEL`; `ollama list` on the laptop |
| Voice input | Always-on microphone; every sound sent to Google's speech service; background noise became messages (the stray `[YOU] hey`). | `tools.py` `start_voice_listener` |
| Speech output | Microsoft's online voice (edge-tts), installed with pip **while starting up**. | `tools.py` `_try_edge_tts` |
| Startup | `pip install -r requirements.txt` on every launch, plus runtime pip installs for voice. | `start.bat`, `tools.py` |
| Repository version | The laptop was running older code than the repository (traceback line numbers didn't match). Nothing showed which version was running. | CJ's traceback |
| Cognitive architecture | Not on the live path. The kernel, studio world and learning experiments are research code; none of it runs in the chat. | code search |

**Correction:** I earlier read the laptop's `agent_log.txt` as showing a session stuck at "Iteration 1" today. Those log lines were dated June and August 2026; they are old. The current playtest's chat didn't write to that log.

## Same model, old app vs new app

`research/app_eval/compare_prompts.py` rebuilds the old chat prompt from `main.py`'s own source, applies the old settings and post-processing, and runs the same five-message conversation through both apps on the same model. Results: `results/APP_PROMPT_COMPARISON.json` (one run, CPU).

| | Old app | New app |
|---|---|---|
| Prompt tokens, first message | 3,152 | 425 |
| "Plan a Minecraft baseball mod" | one line only. In the first run that line was "Let's break it down:" with the plan cut off; in the saved run it was a single question. | full plan with questions |
| "What can you do?" | "I can write files, run code… make changes to myself. And I can see what's on CJ's screen." | explains, plans, writes code; says what it can't do |
| "Yeah" / "make…" | would leave chat for an autonomous session | answered as chat |

Both apps produced the same kind of factual slip on the curveball question, so that is the model's limit, not the app's. **Absolute speeds are not comparable to the laptop:** the container has no GPU (about 5.6 tokens/s here). With the model loaded at startup, the new app's first word took 0.2–0.7 s here.

## What the new app does

- **Clean chat page:** streaming replies, Stop button (Esc), code blocks with Copy, saved conversations in the sidebar (new, open, delete).
- **Visible model status:** a model menu (only models that fit this computer; the 42 GB model isn't offered), Ready/Loading state, and the share of the model on the GPU. It says "slower" when part of the model runs on the CPU. The model loads in the background at startup.
- **Honest, short system prompt:** a fixed persona and plain conversation rules, plus a clear statement that in this app it can't run code, browse, open apps, see the screen or remember outside the chat. No old memory or session goals are loaded. The only standing context is an **About me** note that CJ writes in Settings.
- **Context management:** an 8K-token window. When a chat gets long, the oldest whole messages are dropped; the system prompt is never cut.
- **Voice, both optional:**
  - 🔈 reads replies aloud with a Windows voice. It starts speaking sentence by sentence while the reply is still streaming.
  - 🎤 is push-to-talk. It's off until allowed in Settings, because the browser sends the audio to Microsoft or Google for transcription.
- **No autonomous actions:** no tools, no idle thoughts, no self-started tasks, no automatic `git pull`.
- **Builds you can play:** ask for a game, animation, drum machine, quiz and so on. PinPoint writes one self-contained HTML file; **▶ Run** plays it in a preview panel, **Save** keeps it in `output/builds/`, and the code stays folded unless you open it. The preview is sandboxed: it gets a separate opaque origin with no network (`connect-src 'none'`), and has no access to the app, its token or your files. In the container test, the 8B model's first "make me a snake game" ran on the first try: a moving snake, food and a score. In the sandbox, fetch was blocked and access to the parent page was blocked.
- **Python and files:**
  - **Workspace:** PinPoint has one folder it can work in, `output\workspace\`, shown in the sidebar. When it writes `File: name.ext` above a code block, the block gets a **Save** button. If the file already exists, Save first shows exactly which lines change; nothing is written until you confirm.
  - **Running Python:** Python blocks get **▶ Run**, which runs the code in PinPoint's existing OS sandbox (Gate 0B): standard library only, no internet, 30-second limit, and no access to anything outside a copy of the workspace. Files the program creates are copied back into the workspace.
  - **Results:** they appear under the code, with a button to send them, or the error, back to PinPoint so it can fix the code.
  - **Asking about a file:** the file viewer can put a workspace file into your message.
  - **Boundaries:**
    - Nothing runs or changes unless you press the button.
    - The emergency stop blocks both writes and runs.
    - Every write and run is recorded in the audit log.
    - Control files (permissions, emergency stop, audit) and secret-looking files can't be touched.
    - If no verified sandbox exists, Python **doesn't run at all**; it is never run directly on Windows. On the laptop this needs the one-time WSL sandbox setup (`LAPTOP_SESSION.md` part 5a).
- **Shutdown:** Quit or Ctrl+C unloads the model, so the GPU memory is freed straight away.
- **Security:**
  - The server listens on 127.0.0.1 only.
  - Every API call needs a random per-launch token, plus Host and Origin checks, so other websites can't drive it.
  - The page has a strict Content-Security-Policy, and model text is inserted as text, never as HTML.
  - Ollama addresses other than loopback are refused.
- **No installs at startup:** standard library only.

Code: `pinpoint/app/`. Tests: `tests/test_chat_app.py` (21 tests, including one with a fake Ollama), plus a browser test (Playwright, run by hand) against real Ollama.

## Known limits

- It has not been run on Windows or on the GPU yet; the playtest is the first time.
- Answer quality is the 8B model's. The app no longer makes it worse.
- Builds and Python run only in their sandboxes. PinPoint can't touch files outside `output\workspace\`, can't install packages, and can't reach the internet.
- On the laptop, ▶ Run for Python waits on the WSL sandbox setup. Until then it explains how to set it up and runs nothing.
- Build quality is the 8B model's: simple games work, while bigger ones usually need a follow-up message or two ("it doesn't move", "add walls").
- 🎤 needs Edge or Chrome.
