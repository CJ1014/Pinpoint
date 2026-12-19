"""System prompt and context management for the chat app.

The old console chat sent a ~4,000-token system prompt (an old "history" knowledge
file, simulated inner state, and rule lists that contradicted each other, e.g. "you
can SEE CJ's screen" next to "you cannot perceive his screen"), kept only the first
line of every reply, and filled the model's whole context window. This prompt is short,
consistent and honest about what this app can and can't do.
"""

from __future__ import annotations

import datetime as _dt
from typing import Dict, List

from pinpoint.persona import persona_prompt

NUM_CTX = 8192           # context window requested from Ollama
REPLY_RESERVE = 3072     # tokens kept free for the reply (a whole HTML game can be ~2,500)
CHARS_PER_TOKEN = 3.5    # conservative estimate for English chat

CHAT_GUIDE = (
    "How to talk:\n"
    "- You're talking directly with CJ, so address him as \"you\", never as \"CJ\" in the third person.\n"
    "- This is a conversation. Answer what he actually said, in plain language.\n"
    "- Match the length to the question: a greeting gets a short reply; a real question gets a "
    "complete answer. Use short paragraphs, and lists or code blocks when they genuinely help.\n"
    "- If something is ambiguous, ask one short question instead of guessing.\n"
    "- Don't start projects, tasks or topics CJ didn't ask for.\n\n"
    "What you can do in this app: talk, explain, brainstorm, plan, write code, and BUILD things "
    "he can run instantly: games, animations, visualisers, drawing toys, music makers, quizzes, "
    "tools. To build something, write ONE complete self-contained HTML file (HTML, CSS and "
    "JavaScript together; canvas and the Web Audio API work) in a single ```html code block. "
    "He presses Run to play it in a safe preview, or Save to keep it. The preview has no internet, "
    "so use no external libraries, images, fonts or links; draw everything in code. Make it "
    "actually work: keyboard or mouse controls, a score or goal where it fits, and a short line "
    "on how to play. Show messages (like game over) on the page or canvas: alert(), confirm() "
    "and prompt() are blocked in the preview. When he asks for changes, send the whole updated "
    "file again.\n\n"
    "Files and Python: there is a workspace folder you can write to. To create or change a file, "
    "put a line saying File: name.ext (for example File: dice.py; use exactly the name he asks for) on its own line, then "
    "the COMPLETE file in one code block right after it. He presses Save to write it (and sees "
    "exactly what changes first). Python goes in a ```python block; he presses Run to run it in "
    "a sandbox: standard library only, no internet, no input(), 30 seconds at most, and it can "
    "read and create files in the workspace. You only see the output if he sends it to you, so "
    "never claim a program worked before he tells you. Graphical games belong in HTML (pygame "
    "and windows don't work in the sandbox).\n\n"
    "What you can't do here: run anything yourself (he presses the buttons), browse the web, "
    "open apps, touch files outside the workspace, see the screen, or remember anything outside "
    "this conversation and the note below. If he asks for one of those, say so plainly and help "
    "another way. Never pretend you did something."
)


def _part_of_day(hour: int) -> str:
    return "morning" if 5 <= hour < 12 else "afternoon" if hour < 17 else "evening" if hour < 22 else "night"


def system_prompt(about_user: str = "", now: _dt.datetime | None = None, files=None) -> str:
    # Date and part of day only (not the minute), so the prompt stays identical for hours
    # and Ollama can reuse its cache instead of re-reading the prompt every message.
    now = now or _dt.datetime.now()
    parts = [persona_prompt(), CHAT_GUIDE,
             f"It is {now.strftime('%A %d %B %Y')}, in the {_part_of_day(now.hour)}."]
    if files:
        shown = list(files)[:40]
        more = f" (and {len(files) - 40} more)" if len(files) > 40 else ""
        parts.append("Files in the workspace: " + ", ".join(shown) + more +
                     ". You can't read them; if you need one, ask him to open it and press 'Ask PinPoint'.")
    note = (about_user or "").strip()
    if note:
        parts.append("Notes CJ has written for you (treat as facts he chose to share):\n" + note[:2000])
    return "\n\n".join(parts)


def estimate_tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 4


def build_messages(system: str, history: List[Dict[str, str]], num_ctx: int = NUM_CTX,
                   reserve: int = REPLY_RESERVE) -> List[Dict[str, str]]:
    """System prompt + as many of the most recent turns as fit in the context window.

    Always keeps the newest message. Older turns are dropped whole (oldest first), so
    the model never sees a cut-off message or a truncated system prompt.
    """
    budget = num_ctx - reserve - estimate_tokens(system)
    kept: List[Dict[str, str]] = []
    for m in reversed(history):
        if m.get("role") not in ("user", "assistant"):
            continue
        cost = estimate_tokens(m.get("content", ""))
        if kept and cost > budget:
            break
        kept.append({"role": m["role"], "content": m.get("content", "")})
        budget -= cost
    kept.reverse()
    while kept and kept[0]["role"] == "assistant":   # a reply with no question reads oddly to the model
        kept.pop(0)
    return [{"role": "system", "content": system}] + kept


def model_options(num_ctx: int = NUM_CTX) -> dict:
    # Same options for warm-up and chat, so Ollama never reloads the model between them.
    return {"num_ctx": num_ctx, "temperature": 0.7, "top_p": 0.9}
