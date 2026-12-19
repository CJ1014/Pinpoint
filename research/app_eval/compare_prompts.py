"""Comparative test: the legacy console chat vs the new chat app, same model, same conversation.

Reconstructs the legacy chat system prompt exactly as main.py builds it (from the source,
not a copy), and applies the legacy generation settings and post-processing (temperature
1.0, 200-token cap, stop strings, first line only, "yeah." fallback). The new app uses
pinpoint.app.conversation. Both call the same local Ollama model.

    python3 -m research.app_eval.compare_prompts --model llama3.1:8b --out results.json
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import tempfile
import time

os.environ.setdefault("PINPOINT_HOME", tempfile.mkdtemp(prefix="pp-compare-"))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from pinpoint.app import conversation as conv          # noqa: E402
from pinpoint.app.ollama import ChatStream             # noqa: E402

SCRIPT = [
    "hey",
    "what can you do?",
    "can you help me plan a minecraft mod where you play baseball?",
    "explain how a curveball works in like 3 sentences",
    "what did I ask you about first?",
]
LEGACY_ACTION = re.compile(r"\b(make|build|create|write|generate|design|code|render|draw|give\s+me|show\s+me|"
                           r"simulate|animate|program|fix|update|change|modify|add|remove|get\s+rid\s+of|"
                           r"delete|replace|edit|improve|upgrade|refactor|rewrite|redo|do\s+it)\b")
LEGACY_CONFIRM = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "go ahead", "go for it", "just do it",
                  "do it", "do that", "sounds good", "let's do it", "lets do it", "just go", "go", "alright"}


def legacy_system_prompt() -> str:
    import agent
    import pinpoint_state as ps
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    expr = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "chat_system" for t in node.targets):
            expr = ast.get_source_segment(src, node.value)
            break
    state = ps.load_state()
    inner = agent._load_inner_state()
    from pinpoint.persona import persona_prompt
    inner["self_description"] = persona_prompt()
    ns = {"SYSTEM_PROMPT": agent.SYSTEM_PROMPT, "_knowledge": agent._load_knowledge(),
          "_build_inner_state_prompt": agent._build_inner_state_prompt, "inner_state": inner,
          "_ps": ps, "_state": state}
    return eval("(" + expr + ")", ns)


def legacy_clean(raw: str) -> str:
    t = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.DOTALL).strip()
    if t.startswith("{") or t.startswith("```json") or t.startswith("```{"):
        return ""
    for ln in t.split("\n"):
        if ln.strip():
            return ln.strip()
    return ""


def run(model: str, arm: str) -> list:
    if arm == "legacy":
        system = legacy_system_prompt()
        options = {"temperature": 1.0, "num_predict": 200, "stop": ["\nYou:", "\nCJ:", "\n\nYou:", "\n\nCJ:"]}
    else:
        system = conv.system_prompt()
        options = conv.model_options()
    history, rows = [], []
    for msg in SCRIPT:
        row = {"user": msg}
        if arm == "legacy" and (LEGACY_ACTION.search(msg.lower()) or msg.lower().strip() in LEGACY_CONFIRM):
            row["note"] = "legacy app would leave chat here and start an autonomous agent session"
        history.append({"role": "user", "content": msg})
        msgs = ([{"role": "system", "content": system}] + history) if arm == "legacy" \
            else conv.build_messages(system, history)
        t0 = time.monotonic()
        first = None
        text = ""
        s = ChatStream(model, msgs, options)
        for piece in s:
            if first is None:
                first = time.monotonic() - t0
            text += piece
        total = time.monotonic() - t0
        shown = (legacy_clean(text) or "yeah.") if arm == "legacy" else text.strip()
        st = s.stats
        row.update({"raw_reply": text, "shown_to_user": shown, "first_token_s": round(first or total, 2),
                    "total_s": round(total, 2), "prompt_tokens": st.get("prompt_eval_count"),
                    "reply_tokens": st.get("eval_count"), "done_reason": st.get("done_reason")})
        history.append({"role": "assistant", "content": shown})
        rows.append(row)
        print(f"[{arm}] {msg!r} -> first token {row['first_token_s']}s, prompt {row['prompt_tokens']} tok\n"
              f"    {shown[:300]!r}", flush=True)
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="llama3.1:8b")
    ap.add_argument("--out", default="")
    ap.add_argument("--arms", default="legacy,app")
    a = ap.parse_args(argv)
    res = {"model": a.model, "script": SCRIPT,
           "legacy_system_prompt_chars": len(legacy_system_prompt()),
           "app_system_prompt_chars": len(conv.system_prompt())}
    for arm in a.arms.split(","):
        res[arm] = run(a.model, arm)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    return res


if __name__ == "__main__":
    main()
