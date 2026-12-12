# Archive index

Halfspace Round 1 decided to preserve superseded work instead of deleting it. Each
item below says what it was, why it was retired, and how to get it back. Nothing
listed here was deleted from git history.

| Item | Where it is now | Why it was retired | Record |
|---|---|---|---|
| Legacy `main` branch (Groq/Gemini chat app + PWA) | branch `main` and `origin/main`, untouched, at `ea77d96a559762384a1a3aaea50470833f6634ee` | Development moved to the agent architecture on `claude/self-thinking-ai-Y1dqA` | [LEGACY_MAIN.md](LEGACY_MAIN.md) |
| GPT-2 "v4" local model experiment | `pinpoint/llm/`, `scripts/train_v4.py`, `training_data/` (in place, marked archived) | Not capable of the reasoning PinPoint needs; training never actually used the dataset | [GPT2_EXPERIMENT.md](GPT2_EXPERIMENT.md) |
| Llama 2 13B/70B presets | removed from `pinpoint/llm/config.py`; preserved in commit `0f3d87a` | They never worked (gated download, wrong tokenizer and model class, and 70B can't run on CJ's laptop) | [GPT2_EXPERIMENT.md](GPT2_EXPERIMENT.md#llama-2-presets) |
| Mood, affinity and "inner struggle" personality system | storage code still in `pinpoint_state.py`; live use removed from `main.py` / `agent.py` | Mood-based refusals, unsolicited rambling and drifting affection scores went against the "natural, consistent personality" decision | [LEGACY_PERSONALITY.md](LEGACY_PERSONALITY.md) |
| `*.bak_*` source backups (29 files) | `archive/legacy_backups/` | Clutter at the repo root; the April 2026 self-edit incident left them behind | [../../archive/legacy_backups/README.md](../../archive/legacy_backups/README.md) |
| `Sep2025.html`, empty `python` file | `archive/unrelated/` | Not part of PinPoint (`Sep2025.html` is a copy of the GraphQL specification) | this table |
| "smart" and "allow" approval modes | removed from `tools.py`; see commit `b0af87d` | "smart" auto-approved dangerous tools, which the Round 1 audit flagged | `docs/halfspace/SECURITY_REMEDIATION_ROUND2.md` |
