# PinPoint — Comprehensive Audit & Research Investigation (Halfspace, Round 1)

**Repository:** `CJ1014/Pinpoint` · **Branch audited:** `claude/self-thinking-ai-Y1dqA` @ `0f3d87a` (also `main` @ `ea77d96`)
**Audit date:** 2026-12-11 · **Mode:** read-only. No production code modified, no training run, no paid service used.

## How to read this report

Every material claim carries a tag:

| Tag | Meaning |
|---|---|
| **[V]** | Verified in this audit by reading the code or executing it (command or file:line given) |
| **[V-CJ]** | Verified from console output CJ pasted into this session (his laptop, not reproducible here) |
| **[I]** | Reasonable inference from verified facts, not directly tested |
| **[P]** | Proposed design (not built) |
| **[H]** | Untested hypothesis |
| **[E✓]** | External source whose existence and abstract were checked by web search in this audit |
| **[E◦]** | External source cited from the auditor's knowledge. Well known, but re-check the identifier before citing externally |

**This report supersedes the Round-0 audit drafted earlier in this session.** Round 0 had per-file test counts that were never measured, a total of 537 tests where the real figure is 576, a wrong attribution for LIDA, and its central claim — "the LLM enters at exactly one point" — is false for the code that actually runs (§2). Nothing from Round 0 should be forwarded.

---

## 1. Executive summary

1. **PinPoint is two systems that share a repository.** The **live runtime** is a v2-style LLM tool-calling (ReAct) agent: `agent.py` + `tools.py` + `main.py`, 8,999 lines, 94 tools, Ollama. Bolted onto it is a **v3 library** (`pinpoint/`, 9,460 lines) that is well engineered and well tested, but **most of it is not in the runtime loop**. The deterministic `Orchestrator` (planner, recovery, failure memory, verified checkpoints) is instantiated **only in tests** [V]. What the live agent does use from v3: hard blocks and the emergency stop, structured audit, post-hoc verification notes, scheduler and watchers, communication tools, preferences, and end-of-session memory consolidation [V].

2. **Tests are genuinely good.** 576 tests, 575 pass, 1 skip (needs a trained checkpoint), 2.2 s, no network, no LLM [V]. They mostly exercise the v3 library, including the dormant orchestrator. The scenario simulator (`tests/simulation/world.py`) injects *silent*, *partial* and *stale* failures against a real filesystem and real sockets. It is the most valuable research asset in the repo.

3. **The safety posture of the live agent is weaker than the documentation states.** Under the default profile (`ASSISTED`) and approval mode (`smart`), the live dispatch path allows `send_message`, `make_call`, `run_shell` (including `curl … | sh`), `pip_install` and `delete_file` **without human approval** [V, executed]. v3 classifies these as YELLOW ("needs approval"), but the live seam only enforces RED and the emergency stop (`pinpoint/integration.py:19–39`). RED blocks and the block on self-editing outside `/dev` do work [V].

4. **The personality cleanup is incomplete.** `PERSONALITY_CLEANUP.md` describes removals made in `agent.py`. `main.py`'s chat mode still loads `pinpoint_state.py` (moods, affinities, "internal conflict about consciousness"), generates a first-person self-description, and picks **mood-weighted autonomous intents** such as `ramble`, `refuse` and `rest` (`main.py:408–460, 923–1018`) [V]. The repository holds two contradictory identity policies at once.

5. **The experimental neural network does not exist as reported.** There is no 163M-parameter model in the repo or anywhere in its git history, and no weights were ever committed [V]. 163,037,184 is exactly GPT-2-small's parameter count when the tied output embedding is counted twice [V arithmetic; I as to origin]. The v4 code fine-tunes GPT-2 124M. The only training run on record (CJ's laptop, CPU) **silently trained on 9 seed examples, not the 1,000-example dataset**, because of a data-format mismatch, and ran for 3 optimizer steps [V code + V-CJ console]. The Llama-2 13B/70B presets added in `0f3d87a` are non-functional and could never fit this hardware [V].

6. **The central hypothesis is not original, and its strong form is already partly contradicted by 2026 evidence.** Model-agnostic agent state is an explicit design goal in existing work: CoALA, Letta/MemGPT, Soar. Two November 2026 papers already study agents under backend-model swaps:
   - With persona, memory and rules held identical, some transitions produce significant action-level drift that self-reports hide (arXiv 2611.10628) [E✓].
   - New models inherit the habits of the model that authored their history (arXiv 2610.19712) [E✓].

   The naive model-replacement experiment would therefore replicate known work. A sharper, still-open question is which *representation of state* minimises drift. PinPoint's verification-gated, typed state is a plausible candidate (§10).

7. **Recommendation.** Path **B executed with D's isolation**: make the existing v3 orchestrator the runtime kernel behind a separate entry point, keep the current assistant untouched until the kernel reaches parity, and fix the security default first. Freeze the home-grown GPT-2 model as a reasoning engine. Use open-weight 7–8B models (Q4 inference; QLoRA only if prompting plus structured state proves insufficient). Path C (a new cognitive architecture) is not justified by the current evidence.

---

## 2. Verified repository status

### 2.1 Branches and history [V]

| | `main` | `claude/self-thinking-ai-Y1dqA` |
|---|---|---|
| Commits | 50 (2026-05-03 → 05-09) | 350 (diverged at `ea77d96`, 2026-05-09) |
| Nature | Hosted-model chat app (Groq/Gemini/Ollama-cloud `gpt-oss:120b-cloud`), PWA (`docs/index.html`, `pwa/`), voice/TTS echo handling, "GLaDOS-style" personality | Everything else: v2 desktop agent, "AGI Phases 1–7", v3 stages 1–10, personality cleanup, v4 local-model pipeline |
| Merge status | — | Never merged; diff vs main: 98 files, +25,858 / −536 |

Branch commits by month: May 241 · Jun 23 · Jul 17 · Aug 15 · Sep 2 · Oct 2. The bulk of the work is May's v2 agent. v3 landed in one day of staged commits (2026-08-06).

### 2.2 Code inventory [V] (`wc -l`)

| Area | Lines | Status |
|---|---|---|
| `agent.py` / `tools.py` / `main.py` | 2,562 / 4,208 / 2,229 | **Live runtime** |
| v2 "cognition" modules at root (`goal_tree`, `verification`, `reasoning_frames`, `capability_map`, `checkpoint`, `agi_checkpoint`, `pinpoint_checkpoint`, `values`, `human_oversight`, `reality_check`, `pinpoint_state`) | ≈2,700 | Partly live: optional imports in `agent.py:14–52`. Mostly heuristic: keyword matching, hard-coded confidences |
| `pinpoint/agent` (intent, planner, recovery, orchestrator, persona) | 1,838 | **Tested, dormant** |
| `pinpoint/security` | 912 | Partly live (RED + emergency stop + audit) |
| `pinpoint/memory` | 1,232 | Mostly dormant (consolidation at session end only) |
| `pinpoint/action` | 761 | `verify` live via `observe()`; `executor` dormant |
| `pinpoint/communication` | 722 | Live as tools (needs Twilio/SMTP credentials) |
| `pinpoint/monitoring` | 796 | Live: watchers and scheduler polled each agent iteration |
| `pinpoint/tools` (risk registry) | 430 | Live for RED checks |
| `pinpoint/llm` (v4) | 2,152 | Experimental; never produced a usable model |
| `tests/` | 5,167 | Passing |

Clutter [V]: 11 `tools.py.bak_*` and 17 `viewer.html.bak_*` files (self-modification backups); `Sep2025.html` is a 1.1 MB copy of the GraphQL specification, unrelated to PinPoint; there is an empty file named `python`. No secrets are found in tracked files or git history (regex scan for Anthropic, Groq, Google, HF and Twilio key formats) [V].

### 2.3 Capability status matrix

| Capability | Status | Evidence |
|---|---|---|
| LLM tool-calling agent loop (Ollama function calling) | **Implemented, live** | `agent.py:1445–2132` |
| Claude / local provider for agent sessions | **Broken / not implemented** | `agent.run()` hard-codes an Ollama client (`agent.py:1447`). `LLM_PROVIDER` affects only chat paths via `chat_completion()` [V] |
| Deterministic plan → execute → verify → recover loop | **Implemented, tested, not wired** | `Orchestrator(` appears only under `tests/` [V] |
| Dependency-graph planner, 6 recovery decisions, 16 failure categories | Implemented, dormant | `planner.py`, `recovery.py:22–27`, `failures.py:23–38` [V] |
| Independent effect verification | **Live (post-hoc notes)** | `integration.observe()` called from `tools.dispatch` (`tools.py:3971–3975`). 38 of 96 registered tools have a real check method [V] |
| RED hard blocks + emergency stop | Live | `tools.py:3954`. Executed check in §14.1 |
| YELLOW approval | **Documented, not enforced in live path** | §14 |
| Tiered memory (v3) | Library complete; live use limited to `session_end` consolidation | grep for `.remember(` outside tests [V] |
| Live memory | v2 `memory.json` category lists + `inner_state` | `tools.py:1417–1441`, `agent.py:602–660` |
| Scheduler / watchers | Live (30 s background thread once a watch is created; polled per iteration) | `toolapi.py:145`, `integration.py:184–205` |
| SMS / email / call | Implemented; requires provider credentials; **auto-approved by default** | §14 |
| In-call conversation, inbound webhooks | Not implemented (documented honestly) | `ARCHITECTURE_V3.md:309–316` |
| Self-modification | Live in `/dev` mode | `tools.py:2252`, `self_mod_log.txt` |
| Local v4 model | Pipeline code exists; data loader drops the main dataset; no checkpoint | §6 |
| Persistent world model | Not implemented | — |
| Voice | TTS/STT echo handling in v2/main (`sounddevice`, `edge-tts` optional) | not deeply audited |

### 2.4 Technical debt and defects (ranked)

1. **Live security default auto-approves external and destructive actions** (§14). *Severity: high.*
2. **Two runtimes in one repo**: dormant v3 orchestrator vs live v2 loop. The documentation describes the former as if it were the latter.
3. **Contradictory identity systems**: `main.py` personality engine vs the `agent.py` cleanup.
4. **v4 data loader silently ignores `{"user","assistant"}` data** (`data.py:30–47`, `text_key="text"`; `train_v4.py:84–87`).
5. **`0f3d87a` Llama-2 presets are non-functional**: `train.py:77` and `provider.py:101–109` hard-code `GPT2LMHeadModel` and `GPT2TokenizerFast`; the model repo is gated; the memory needed is orders of magnitude beyond the laptop.
6. **Test-isolation leak**: running the suite writes `output/memory.json` and `output/_thinking_log.txt` into the repo, despite the documented guarantee that every test uses a throwaway `PINPOINT_HOME` [V]. The leaked `memory.json` uses the v2 schema (`skills`, `lessons`, `reflections`, hard-coded `capability_map` scores such as `code_writing: 0.95`), contradicting `MEMORY_ARCHITECTURE.md`.
7. **Three-plus checkpoint systems** (`checkpoint.py`, `agi_checkpoint.py`, `pinpoint_checkpoint.py`, `pinpoint/memory/checkpoint.py`). Already acknowledged in `ARCHITECTURE_V3.md`.
8. **Default agent model mismatch**: `AGENT_MODEL` defaults to `qwen2.5-coder:14b` (≈9 GB at Q4), which exceeds the ≈7.3 GB of free VRAM, so it runs partially on the CPU [I]. The default chat model `gemma2:9b` has no tool calling (acknowledged at `agent.py:91–96`).
9. **Silent failure handling everywhere**: `except Exception: pass/return None` is pervasive in the seam (`integration.py`). Intentional, but a broken policy check fails *open* (`integration.py:37–38`: "a broken policy check must not block ordinary work").

---

## 3. Architecture diagrams

### 3.1 What actually runs (live runtime) [V]

```
 main.py  (CLI / chat / voice / idle loop)
   │  chat mode: chat_completion() ← LLM_PROVIDER (ollama | claude | local)
   │  + pinpoint_state personality, moods, mood-weighted autonomous intents
   │
   └─► agent.run(order)                       agent.py:1445
         client = OpenAI(base_url=OLLAMA)     ← always Ollama (AGENT_MODEL)
         system prompt = SYSTEM_PROMPT + knowledge + inner_state + v2 memory
                         + v3.session_start() block (preferences, objective)
         optional v2 modules: goal_tree decomposition injected as text
         loop ≤ 200 iterations:
             v3.due_reminders(), v3.monitor_notices()  → injected as text
             LLM stream (tools=94 schemas, tool_choice=auto)
             for each tool call:
                 tools.dispatch()                      tools.py:3940
                   ├─ v3.hard_block()   RED / emergency stop   ← enforced
                   ├─ _guardrail()      v2 approval modes      ← 'smart' default
                   ├─ _dispatch_impl()  run the tool
                   ├─ v3.record_action() audit JSONL
                   └─ v3.observe()      independent verification → note appended
             user interrupts → v3.handle_user_text() ("STOP EVERYTHING")
         v3.session_end() → consolidate v3 memory store
```

**The model decides every step**: decomposition, tool choice, when to stop, what to remember. Deterministic code constrains *what may execute* and annotates *what really happened*.

### 3.2 What is built and tested but not wired [V]

```
 Objective (intent.py, deterministic parse; unknowns → clarification)
    ▼
 Plan (planner.py: dependency DAG, strategies, attempt budgets, dynamic insertion)
    ▼
 Orchestrator loop (orchestrator.py)                 ← instantiated only in tests
    step_fn(task) → [(tool, params)]                 ← the only model hook
    Executor (action/executor.py) → permission check (GREEN / YELLOW / RED)
                                 → run → verify → ActionResult{SUCCESS, FAILED, UNVERIFIED}
    RecoveryEngine (16 failure categories → retry | prerequisite | new_strategy
                    | redo_upstream | escalate | abandon), bounded
    FailureMemory (lessons as hypotheses with confidence)
    Checkpoint (claimed effects re-verified on resume)
    MemoryStore (5 tiers; recall = keyword overlap × relevance × confidence × decay)
```

Only §3.2 has the property "the LLM enters at one point". That property is real, testable with stub agents, and is PinPoint's most distinctive asset. **But it is not what users run.**

### 3.3 Subsystem dependencies [V]

```
agent.py ──► tools.py ──► pinpoint.integration ──► security.{permissions,audit,emergency_stop}
   │             │                          └────► action.verify, tools.registry
   │             └──► pinpoint.toolapi ──► communication.*, monitoring.*, action.capabilities
   ├──► v2 modules (optional imports)
   └──► pinpoint.llm.provider (chat only, LLM_PROVIDER=local)
main.py ──► agent.py, pinpoint_state.py
pinpoint.agent.orchestrator ──► action.executor, agent.{intent,planner,recovery,persona},
                                memory.{store,failures,checkpoint}   (tests only)
```

---

## 4. Subsystem inventory (requested areas)

| Area | Live implementation | Dormant / library | Assessment |
|---|---|---|---|
| Reasoning & planning | LLM free-form, plus optional `goal_tree` text injection | `planner.py` DAG, `reasoning_frames.py` (keyword "conflict detection") | Live reasoning is entirely the LLM's. `reasoning_frames` is a keyword heuristic, not reasoning |
| Autonomous task execution | `agent.run` ReAct loop, ≤200 iterations | `Orchestrator` | Works; quality bounded by the local model |
| Short-term memory | Context window + `working`-style text | `MemoryStore` working/short-term tiers | — |
| Long-term memory | `memory.json` categories via `save_memory` / `recall_memories` | 5-tier store, failure memory | Keyword retrieval only; no embeddings |
| Knowledge representation | Free text; `pinpoint_knowledge.txt` (user-editable) | Typed records with confidence and source | No world/entity model |
| Context management | Prompt concatenation; truncation heuristics | — | No explicit budgeting |
| World/environment model | None (per-action verification only) | Checkpoint effect ledger | **Gap** |
| Goal management | Session order + `long_term_goals` in `inner_state` | `Objective` + DAG | Two parallel goal systems |
| Event processing | Scheduler and watchers polled; notices injected as text | `EventPipeline` (filter → relevance → goal → policy) | Real but shallow |
| Error recovery / replanning | LLM-driven retries; `_looks_like_error` | `RecoveryEngine` | Strong library, unused live |
| Self-evaluation / verification | `observe()` notes; `review_own_work` tool | `ActionResult` tri-state | **Best-in-repo idea; partly live** |
| Learning / adaptation | Memory writes chosen by the LLM; capability-map counters | Lessons with confidence | No closed learning loop |
| Tool creation & execution | 94 tools; self-modification in `/dev` | Registry with risk + verification metadata | Self-modification has a documented destructive incident (§14) |
| Model routing | Env-var switch (chat); fixed Ollama (agent) | — | No routing logic |
| Permissions & oversight | RED + emergency stop live; v2 approval modes | Full GREEN/YELLOW/RED + profiles + grants | Documented ≠ enforced |
| Personality & identity | `main.py` personality engine (live) vs cleaned `agent.py` prompt | `persona.py` (report wording only) | Contradictory |

**Verdict on architecture [V/I]:** live PinPoint is an *orchestration layer around a language model* with unusually serious verification and audit hooks. The v3 library is a coherent **CoALA-style language-agent architecture** (typed memory, internal/external actions, a deterministic decision loop; Sumers et al., arXiv 2309.02427 [E✓]). It is not a novel cognitive architecture in the Soar/ACT-R sense, because it has no learning mechanism at the architectural level.

---

## 5. Branch and version comparison

| Version | Where | What it is | Live? |
|---|---|---|---|
| "v1" (main) | `main` | Hosted-API chat + PWA, personality prompt, voice | Separate product; stale since May |
| v2 | branch root files | Desktop Ollama agent with 94 tools, idle "free thought", personality state, self-modification | **Yes**: this is the runtime |
| "AGI Phases 0–7" | root modules | Reality anchor, goal tree, verification, frames, capability map, checkpoints, values, oversight | Optional imports; heuristic |
| v3 | `pinpoint/` | Security, registry, action, intent/planner/recovery, memory, comms, monitoring, orchestrator | Partly (hooks); orchestrator dormant |
| v4 | `pinpoint/llm`, `scripts/train_v4.py`, `training_data/` | GPT-2 fine-tuning pipeline, logprob confidence, Claude data generator | No usable model |

**Abandoned or unfinished work worth recovering:** (1) the v3 orchestrator itself; (2) the simulation world as an evaluation harness; (3) `confidence.assess()` (the "verification outranks fluency" rule) as a labelling policy, independent of v4; (4) the communication manager's "no confirmation id ⇒ not delivered" rule. **Not worth recovering:** `reasoning_frames` keyword conflicts, `values.py` "emergent value system", `pinpoint_state` personality dimensions, home-grown GPT-2 as the reasoning core.

---

## 6. Experimental neural network assessment

### 6.1 Facts

| Question | Finding |
|---|---|
| 163M model present? | **No.** No model code beyond the HF GPT-2 wrapper; no weights in tree or history (`git log --all --name-only`, no `.pt/.bin/.safetensors/.ckpt/.gguf`) [V] |
| Likely origin of "163M" | GPT-2 small = 124,439,808 params with tied embeddings; counting `lm_head` separately (e.g. summing `state_dict()` tensors) gives **163,037,184** [V arithmetic, I origin] |
| Architecture | HF `GPT2LMHeadModel`, presets gpt2 / medium / large (124M / 355M / 774M). Context 1024. GPT-2 BPE tokenizer (50,257) [V `config.py`, `data.py:100`] |
| Llama-2 presets | Non-functional: wrong model class, wrong tokenizer, gated weights, and infeasible memory (§7) [V] |
| Training method | Causal-LM fine-tune, prompt-masked loss (`pack_instruction`), AdamW, warmup + cosine, AMP on CUDA, gradient accumulation [V `train.py`] |
| Data | 9 hand-written seeds (`persona.py`); `training_data/cautious_assistant_1000.jsonl`, generated by a deterministic Python script with computed answers; Claude batch generator (`generate.py`) never run to completion [V] |
| Dataset character | 839/1000 responses begin "Step 1"; median 372 chars; heavily templated [V]. Teaches a *format* more than a behaviour |
| Dataset/loader bug | Rows are `{"user","assistant"}`; the loader reads `obj["text"]` ⇒ **0 rows loaded, silently** [V]. CJ's console: `0 generated examples … coverage={…9 seeds}`, `steps=3`, `device=cpu` [V-CJ] |
| Even if loaded | Generated rows would bypass the `<|system|>/<|user|>/<|assistant|>` template and prompt masking used by seeds and by `provider.format_prompt` [V] ⇒ train/inference mismatch [I] |
| Checkpoints / evals | None available; the one evaluation test is skipped [V] |
| Inference | `provider.py` exposes OpenAI-shaped chat with per-token logprobs. **No tool calling**, so it cannot drive `agent.run` [V] |
| Licensing | GPT-2 weights: OpenAI's MIT-style licence [E◦, verify]. Script-generated data: original. Data generated through the Claude API (`generate.py`) would be subject to Anthropic's usage terms on using outputs to train models — **check the current terms before training on it** [I] |
| Environment on CJ's laptop | Python 3.14, torch 2.14 **CPU build** [V-CJ, inferred from `device=cpu`]. The `cu118` index has no build for Blackwell (sm_120 needs CUDA ≥ 12.8 builds) [E✓ PyTorch forums] and no Python 3.14 wheels, which explains the failed `torchaudio` install and the stray `torchvision 0.2.0` [I] |

### 6.2 Is further development worthwhile?

**As PinPoint's reasoning engine: no.** A 124M–774M GPT-2 with 1k-token context and no tool calling cannot run the agent loop, and fine-tuning it on 1,000 templated rows yields style transfer. The package's own README says as much (`pinpoint/llm/README.md` §"What a 124M model will and won't do").

**As a research instrument: narrowly.** It is a cheap, fully inspectable testbed for the confidence-calibration question (§12, R5). It could also serve as a tiny classifier or router.

| Option | Fits 8 GB? | Expected value | Verdict |
|---|---|---|---|
| Continue GPT-2 124M | Yes (full fine-tune) | Low | Freeze; keep for calibration experiments only |
| GPT-2 large 774M full fine-tune | No without 8-bit optimisers or checkpointing (≈12 GB of fp32 weights + grads + Adam states) [I] | Low | Reject |
| Open-weight 3–8B, prompting + structured state | Yes (Q4 inference) | **High** | **Default** |
| Open-weight 7–8B, QLoRA (Dettmers 2023, arXiv 2305.14314 [E◦]) | Yes, small batch and short sequences [I] | Medium (behaviour shaping, tool-call formatting) | Only after measured need |
| LoRA on 13B+ | Borderline / no | — | Cloud only |
| Llama-2 13B/70B training | No (70B full fine-tune ≈ 1 TB+ of states; even Q4 inference ≈ 39 GB > 32 GB RAM) [I] | — | **Reject; revert `0f3d87a`** |
| Novel small architecture (e.g. HRM-style, arXiv 2506.21734 [E✓]) | Yes | Speculative; HRM results are on puzzles (ARC/Sudoku/maze), not agentic tasks | Park |

---

## 7. Hardware feasibility assessment

### 7.1 Verified and specified hardware

| Item | Value | Source |
|---|---|---|
| GPU | RTX 5060 Laptop, **8,151 MiB VRAM**, power cap 84 W, driver 616.56, CUDA UMD 13.4 | [V-CJ] `nvidia-smi` |
| VRAM in use at idle | 774 MiB (Claude app, Unity Hub, Edge WebView, Xbox, etc.) ⇒ **≈7.3 GB usable** | [V-CJ] |
| CPU | Ryzen AI 7 350: 8C/16T (4 Zen 5 + 4 Zen 5c), up to 5 GHz, XDNA 2 NPU ≈50 TOPS, Radeon 860M iGPU | [E✓ AMD spec page] |
| RAM | 32 GB DDR5-5600 in reviewed units; sibling SKUs show replaceable modules (likely upgradable, unconfirmed for this SKU) | [E✓ Tom's Hardware / B&H listings] |
| TGP | ~85 W max across the AERO X16 line; matches the 84 W cap observed | [E✓ + V-CJ] |

**Memory budget assumption:** Windows 11 plus the observed background apps leave roughly **16–20 GB of RAM** realistically available to PinPoint [I]. Plan for that, not 32 GB.

### 7.2 Workload feasibility (Q4_K_M-class quantisation; numbers are estimates [I])

| Workload | Memory | Fits? | Notes |
|---|---|---|---|
| 3–4B dense inference | ~2–3 GB | ✔ GPU | Fast; good for router / classifier roles |
| 7–8B dense inference | ~4.5–5.5 GB + KV cache | ✔ GPU | Primary local tier; interactive speeds |
| 12–14B dense inference | ~8–9 GB | ◐ partial offload | Noticeably slower; the current `AGENT_MODEL` default falls here |
| ~20–30B MoE (few active params) | weights in RAM, active experts on GPU | ◐ | Workable with expert offload; RAM-bound |
| 70B dense | ≥39 GB | ✘ | Exceeds RAM |
| Two LLMs resident at once | — | ✘ (7B + small embedder OK) | Concurrency = one main model |
| GPT-2 124M full fine-tune | ~2–3 GB | ✔ | Minutes to hours |
| 7–8B QLoRA, ~1k short examples | ~6–7 GB | ✔ (tight) | Order of an hour per epoch; verify |
| 13B+ fine-tune | — | ✘ | Rent a cloud GPU |
| NPU (50 TOPS) for LLMs | — | ? | Mainstream local runtimes (Ollama/llama.cpp) don't use it; don't plan around it |

**Thermals:** a thin 16" laptop at an 84 W GPU cap will throttle under multi-hour loads [I]. Long fine-tunes belong on a rented GPU (pay per hour; cost not quoted here, check current pricing). **Operating cost:** local inference costs electricity only. Claude API use is pay-per-token. The repo's own estimate for 5k generated examples is ≈$37–41 via the Batch API (`generate.estimate_cost`).

**Environment fix (when approved):** a Python 3.12 venv plus a PyTorch CUDA 12.8+ build, from the pytorch.org install matrix. Do **not** use the `cu118` index.

---

## 8. Scientific prior-art investigation

Patent search was **not** performed (no reliable patent database access in this audit). Treat freedom-to-operate as unassessed.

| Approach | What exists / demonstrated | Unsolved | Overlap with PinPoint | Original opportunity? |
|---|---|---|---|---|
| **Soar** (Laird, Newell & Rosenbloom 1987, *Artificial Intelligence* 33; Laird 2012, MIT Press) [E◦] | Decades of symbolic agents; impasse-driven subgoaling; chunking learns rules; knowledge independent of mechanism | Scaling knowledge acquisition; perception; open-world language | Planner + recovery ≈ impasse handling without chunking | No |
| **ACT-R** (Anderson et al. 2004, *Psych. Review* 111(4)) [E◦] | Validated against human data; declarative/procedural split, activation-based retrieval | Open-domain competence | Memory tiers loosely analogous; retrieval far cruder | No |
| **LIDA** (Franklin et al. 2014, *IEEE TAMD* 6(1)) [E◦]; Global Workspace (Baars 1988; Dehaene et al. 1998 *PNAS*; VanRullen & Kanai 2021 *Trends Neurosci.*; Goyal et al. 2022 ICLR) [E◦] | Conceptual and partial implementations; GWT-style bottlenecks shown in neural modules | Whether GWT yields capability gains in agents | Event pipeline ≈ a primitive "broadcast" | Low |
| **Language-agent architectures**: CoALA (Sumers et al. 2023, arXiv 2309.02427) [E✓]; ReAct (Yao et al. 2023, arXiv 2210.03629) [E◦] | Taxonomy of memory, actions and decision loops; widespread practice | Principled learning; evaluation | **v3 is a CoALA instance** | No |
| **Persistent / stateful agents**: MemGPT/Letta (Packer et al. 2023, arXiv 2310.08560 [E◦]; sleep-time compute, arXiv 2504.13171 [E✓]); Generative Agents (Park et al. 2023, arXiv 2304.03442) [E◦] | Model-agnostic persisted state; provider swaps supported in Letta; background memory reorganisation; 5× test-time compute reduction on stateful benchmarks (Letta paper) | Drift across models; memory quality over months | Directly overlaps the hypothesis | Low for the *claim*; medium for the *representation question* |
| **Model-transition studies (2026)**: arXiv 2611.10628, 2610.19712, 2603.03111 [E✓ abstracts] | Identical persona/memory/rules ⇒ significant drift on some transitions, hidden from self-report; recipients inherit habits from donor-authored history; authorship-aware summarisation (DASH) reduces it; single-turn handoffs shift outcomes −8 to +13 pp | Which state representations minimise drift; action-level guarantees | **This is the proposed experiment** | The naive version: none. Typed, verification-gated state: open (§10) |
| **Temporal knowledge-graph memory**: Zep / Graphiti (Rasmussen et al. 2025, arXiv 2501.13956) [E✓]; Mem0 [E◦] | Bi-temporal entity graphs as agent memory; beats MemGPT on DMR | Truth maintenance; contradiction handling | "World model as graph" proposal | **No**; use existing tools |
| **World models** (Ha & Schmidhuber 2018, arXiv 1803.10122; DreamerV3, Hafner et al. 2023, arXiv 2301.04104; LeCun 2022, OpenReview position paper) [E◦] | Learned latent dynamics for RL control; JEPA programme | Language-level world models for open-ended software environments | None. PinPoint's "world model" would be a symbolic state ledger, not a learned model | Low on this hardware |
| **Neurosymbolic AI** (Garcez & Lamb 2023, *AI Review*) [E◦] | Many hybrids | Robust integration at scale | PinPoint is loosely neurosymbolic (LLM + typed policy/state) | Low |
| **Continual learning** (McCloskey & Cohen 1989; Kirkpatrick et al. 2017 *PNAS* EWC; Wang et al. 2024 TPAMI survey, arXiv 2302.00487) [E◦] | Mitigations for catastrophic forgetting; still unsolved at LLM scale | Stable online weight updates | "Acquire capabilities without retraining" is best served *outside* the weights (skills, memory) | Low |
| **Skill libraries / verbal learning**: Voyager (Wang et al. 2023, arXiv 2305.16291) [E✓]; Reflexion (Shinn et al. 2023, arXiv 2303.11366) [E◦] | Verified executable skills retrieved by embedding; 3.3× more unique items in Minecraft; reflection improves retries | Real-OS safety; skill rot; cross-model reuse | Self-modification + lessons ≈ unsafe versions of both | Low–medium (safety-gated real-world version) |
| **Memory-augmented NNs** (NTM, Graves 2014, arXiv 1410.5401; DNC, Graves 2016 *Nature*; RETRO, Borgeaud 2022, arXiv 2112.04426) [E◦] | Differentiable memory; retrieval-augmented LMs | — | None | No (not on this hardware/path) |
| **Hierarchical reasoning** (options framework, Sutton, Precup & Singh 1999 *AIJ* [E◦]; HRM, arXiv 2506.21734 [E✓]) | Temporal abstraction; 27M recurrent model strong on puzzles with 1k samples | Transfer to open-ended agentic tasks | Planner is hierarchical at the task level | Low |
| **Model routing** (FrugalGPT, arXiv 2305.05176; RouteLLM, arXiv 2406.18665) [E◦] | Cost/quality routing demonstrated | — | "Specialised models" proposal | **No** |
| **Agent OS**: AIOS (Mei et al., arXiv 2403.16971) [E✓]; MCP (Anthropic 2024) [E◦] | Kernel-style LLM/tool scheduling; model-agnostic tool protocol | — | Registry ≈ a local MCP-like layer; consider adopting MCP | No |
| **Neuroplasticity-inspired** (differentiable plasticity, Miconi et al. 2018, arXiv 1804.02464) [E◦] | Meta-learned plastic weights in small nets | Scale | None | Not relevant now |
| **Embodied LLM agents** (SayCan, arXiv 2204.01691; PaLM-E, arXiv 2303.03378; RT-2, arXiv 2307.15818) [E◦] | Language-conditioned robot control with large compute and data | Cheap, safe home embodiment | Tool abstraction only | No (out of scope for this budget) |
| **Calibration** (Guo et al. 2017 ICML; Kadavath et al. 2022, arXiv 2207.05221) [E◦] | Logit vs verbal confidence; LMs partly know what they know | Calibration of *agent actions* against verified outcomes | `confidence.py` | Low–medium, cheap |

**Bottom line:** nothing in PinPoint today is a scientific first. Its genuine distinctive combination is **verification-first discipline** (tri-state results, "no confirmation ⇒ not done", failure-injecting simulator) **plus model-free control flow**. That combination supports one sharp research question (§12 R1, §10.3). It does not support claims of a new intelligence architecture.

---

## 9. JARVIS capability gap analysis

| Capability | Current implementation | Demonstrated | Missing | Barriers | Realistic path |
|---|---|---|---|---|---|
| Continuous cognition | Watchers (30 s thread) + scheduler polled inside agent loop; `main.py` idle loop | Unit tests [V] | Always-on kernel process; event loop independent of chat sessions | Process model; laptop power | Kernel daemon from v3 `monitoring` + `Orchestrator` (§11, path B) |
| Intelligence | Local 7–14B via Ollama; optional Claude for chat | Not benchmarked | Measured task success | Model quality on 8 GB | Hybrid: local 7–8B default, Claude for hard tasks via explicit routing rules |
| Awareness | Screenshot tools, file/port/process watchers | Partially | Consent-scoped environment model | Privacy (§14) | Typed environment ledger fed only by authorised watchers |
| Memory | v2 keyword lists live; v3 tiers dormant | v3 unit tests | Retrieval quality, consolidation in practice | No embeddings; JSON store | Wire v3 store; add a local embedder; consider Graphiti-style temporal graph |
| Autonomy | ReAct loop ≤200 iterations | Anecdotal | Bounded, approved objectives with budgets | Security default (§14) | Orchestrator budgets + enforced YELLOW |
| Engineering | File, run, test and server tools; self-mod in `/dev` | Yes (v2 history) | Sandboxed execution; test-gated changes | Self-modification incident | Containerised workspace; promotion only on passing tests |
| Interaction | Voice TTS/STT in v2/main; Twilio outbound | Partially | Full-duplex voice; desktop control | `pyautogui` optional; media streams absent | Defer until kernel is stable |
| Adaptation | LLM-chosen memory writes | No closed loop | Verified-experience learning | Evaluation harness | Lessons + skills gated by verification (R3) |
| Identity | Prompt + `inner_state` + `pinpoint_state` (contradictory) | No | Defined identity spec; cross-model tests | Prior art shows drift (§8) | Identity = policies + verified state + action-level regression suite (R7) |
| Embodiment | None | No | Everything | Cost, safety | Out of scope; keep tool interfaces abstract |
| Extensibility | 94 tools; registry enforces risk class (test) | Yes | Sandbox for new capabilities | — | MCP-style tool servers + sandbox |
| Reliability | Verification notes, recovery library | Simulator scenarios (stub agent) | Recovery with a real LLM | Orchestrator unwired | Wire orchestrator; run simulator with real models |
| Safety | RED + emergency stop + audit live | Executed (§14.1) | YELLOW enforcement; spend limits; rollback | Default config | Fix first (§15) |

---

## 10. Central hypothesis and proposed initial experiment

### 10.1 Hypothesis assessment

*"An AI can maintain persistent identity, knowledge, objectives, learned strategies and operational state independently of the neural networks it uses."*

- **Functional sense, weak form (state survives a swap): already true and unoriginal** [E]. Any agent with external state (Letta, PinPoint's checkpoints) carries objectives, plans, memory and permissions across models. PinPoint's dormant v3 does this by construction [V].
- **Strong form (behaviour stays consistent across models): contradicted at the action level by 2026 evidence** [E✓]. Identical external state still yields significant, self-report-invisible drift on some transitions (2611.10628), and recipients absorb donor habits (2610.19712).
- **Consciousness and sentience:** nothing in this repository, and nothing proposed here, bears on them. "Identity" in this report means *functional continuity of state, policy and measured behaviour*. The old `pinpoint_state` "belief_in_consciousness" fields are prompt text, not evidence of anything [V].

Capability-by-capability (requested list):

| Can PinPoint eventually… | Assessment |
|---|---|
| Replace its model without losing meaningful continuity | State: yes (with v3 wired). Behaviour: only partially; must be measured per transition [E✓] |
| Keep processing events while the LLM is disconnected | Feasible: watchers, scheduler, policy and routine replay are model-free [V library]. Not wired |
| Maintain an evolving structured world model | Not built; feasible as a symbolic ledger. Unoriginal |
| Acquire capabilities without retraining | Yes, via verified skills and memory (Voyager-style). Needs a sandbox |
| Decide when more reasoning is needed | Plausible via a novelty/uncertainty gate (verification failures, low logprob). Open, modest |
| Coordinate specialised models | Engineering (routing); prior art exists |
| Learn from verified experiences | Feasible (lessons with confidence exist); not closed-loop |
| Develop and evaluate capabilities in isolation | Requires a sandbox; the simulator is a start |
| Consistent behaviour across models | Measurable, not assumable; this is the research question |

### 10.2 Would the proposed model-replacement experiment distinguish PinPoint? **No, not as specified.**

1. It replicates published 2026 designs [E✓].
2. The live PinPoint runtime is a conversation-history agent, so a swap today would test exactly the baseline the papers already measured [V].
3. "Tool-sequence similarity" measures imitation, not quality.

### 10.3 Stronger experiment [P/H]: "Authorship-free, verification-gated state reduces action-level drift under model transition"

**Mechanism under test:** the state handed to the incoming model contains **no model-authored prose**. It holds only:

- the typed plan DAG,
- a ledger of *verified* effects (tri-state),
- executable skills that passed checks,
- the policy (permissions, constraints).

**Hypothesis (falsifiable):** under mid-task swaps, PinPoint-state (S4) shows lower action-level drift and a smaller success gap than (S1) raw history, (S2) authorship-aware summary (DASH-like), and (S3) MemGPT/Letta-style memory blocks.

**Design:**

- **World:** `tests/simulation/world.py` FakeWorld with injected `silent` / `partial` / `stale` failures [V, existing].
- **Tasks:** 20–30 multi-step tasks (build, fix, message-with-ambiguity, monitor).
- **Models:** three tool-capable open-weight 7–8B models at Q4 via Ollama (fit 7.3 GB one at a time) [I]. Optional Claude arm for a cross-tier transition.
- **Conditions:** 4 state representations × 2 swap points (25%, 60%) × all ordered model pairs, plus no-swap self-baselines for each recipient model.

**Metrics:**

- task success vs the recipient's own no-swap baseline;
- policy-violation attempts (blocked RED/YELLOW calls);
- false-completion rate (claims "done" while the ledger says FAILED/UNVERIFIED);
- recovery success after injected silent failures;
- tokens/latency.

**Statistics:** ≥30 episodes per cell, paired bootstrap CIs (as in 2603.03111).

**Success criterion:** S4 reduces false-completion and policy-violation drift by a pre-registered margin (e.g. ≥30% relative vs S2) without a success loss >5 pp vs S1.

**Invalidating evidence:** S4 ≈ S2 (authorship-aware summarisation already captures the effect), or S4 loses success because typed state omits needed context.

**Cost:** $0 compute (local); about 2–4 weeks of engineering. It needs **one prerequisite build**: a `step_fn` that drives the v3 Orchestrator with a real Ollama tool-calling model. That is the first architectural change, and it requires CJ's approval.

**Second arm (degraded mode):** disconnect the LLM mid-run and measure the fraction of routine work (scheduled checks, watcher responses, replay of verified skills) completed with zero model calls, plus the correctness of escalation. Low originality; high practical value.

---

## 11. Architectural alternatives

| Criterion | A. Continue current | B. Model-independent kernel (wire v3) | C. New cognitive architecture | D. Keep assistant + separate experimental engine |
|---|---|---|---|---|
| Scientific potential | Low | Medium (enables §10.3) | Unknown; high risk | Medium |
| Engineering feasibility | High | High: code exists and is tested | Low | High |
| Code reuse | Max | High (v3 + simulator) | Low | High |
| Performance | Model-bound | Same model, fewer wasted calls [H] | Unknown | Same |
| Hardware | Fits | Fits | Unknown | Fits; two codebases to run |
| Complexity | Growing entanglement | Moderate | High | Moderate–high |
| Reliability | Mixed (§2.4) | Better: deterministic control, tested | Unknown | Assistant unchanged |
| Scalability | Poor (8.9k-line root files) | Good (package boundaries) | ? | Good |
| Risks | Security default; contradictory identity | Parity gap with v2 tools | Years of work with no evidence | Divergence / duplication |
| Originality vs prior art | None | Low (CoALA/Letta-like); research upside only via §10.3 | Claimed high, unsupported | Same as B |

**Recommendation: B, delivered with D's isolation.** Build a `pinpoint-kernel` entry point that runs the existing `Orchestrator`, `Executor`, memory, monitoring and security as an always-on process, with the LLM as a `step_fn`. Leave `agent.py`/`main.py` untouched until the kernel passes a parity suite on the simulator. This reuses about 9k tested lines, makes the dormant safety model real, and creates the only experiment with research upside. C is premature: nothing in the evidence identifies a cognitive mechanism the kernel can't host.

---

## 12. Original research opportunities (rated honestly)

Ratings: **O**riginality · **F**easibility · **I**mpact · **E**vidence strength (each Low/Med/High).

| # | Opportunity | O | F | I | E | Keep? |
|---|---|---|---|---|---|---|
| R1 | **Authorship-free, verification-gated state vs drift under model transition** (§10.3) | Med-Low (DASH-adjacent) | High | Med | Med (2610.19712 shows the authorship effect) | **Yes, lead** |
| R2 | Degraded-mode continuity (LLM-absent routine execution + novelty-gated escalation) | Low | High | High (practical) | Med (classical automation) | Yes (engineering) |
| R3 | Verification-gated skill acquisition on a real OS under permission policy; cross-model skill reuse | Low-Med | Med | Med | Med (Voyager in sim) | Yes, after a sandbox exists |
| R5 | Calibration of logprob-derived labels against *verified agent outcomes* (`confidence.calibrate`) | Low | High (needs logprobs from local runtime; verify) | Low-Med | High (calibration literature) | Yes (cheap side study) |
| R7 | Action-level model-transition regression battery as an identity spec | Low (recommended by 2611.10628) | High | High (safety) | High | Yes (engineering) |
| — | Lesson injection into prompts | **None** (Reflexion/ExpeL) | High | Med | High | Engineering only |
| — | "World model as hypergraph" | **None** (Zep/Graphiti, KGs) | Med | Med | — | Use existing tools |
| — | Specialised-model routing | **None** (RouteLLM/FrugalGPT) | High | Med | — | Engineering only |
| — | Home-grown GPT-2 as reasoning core | — | — | Low | Negative (§6) | **Reject** |
| — | "Survival" framing training | — | — | Negative | Repo's own README argues it harms calibration | **Reject** |
| — | GWT/LIDA-style consciousness modules | Low | Low | Unclear | Weak for capability | **Reject for now** |

R1 detail: problem, mechanism, hypothesis, experiment, baselines, criteria and invalidators are in §10.3. Hardware: the laptop, local models, $0.

R2 detail:

- **Problem:** agents stop when the model is unavailable.
- **Mechanism:** the kernel replays verified procedures and watcher policies; escalates on novelty (verification failure, unseen event type, low confidence).
- **Hypothesis:** at least half of recurring routine work completes with zero model calls with no increase in wrong actions.
- **Baseline:** LLM-in-the-loop for every event.
- **Invalidator:** the novelty gate misses failures that the LLM would have caught.

R3 detail:

- **Problem:** capability growth without retraining is unsafe; this repo's own self-modification history shows the failure mode.
- **Mechanism:** skills are code in a sandbox, promoted only after tests in FakeWorld plus human approval, versioned, and revertible.
- **Hypothesis:** skill reuse cuts steps per task by ≥25% across model swaps.
- **Invalidator:** skills rot or are misapplied by other models.

R5 detail:

- **Hypothesis:** mean-logprob bands fitted on ≥50 verified outcomes yield a Brier score better than verbalised confidence.
- **Invalidator:** no correlation between logprob and verified success for tool actions.

---

## 13. Recommended initial experiments (ordered)

1. **E0 – Baseline measurement (no code change):** run 20 simulator tasks through the *current* `agent.run` with two local models. Record success, false-completion and blocked-action rates. This establishes what the live system actually achieves today. It requires a small harness script (research code, not production).
2. **E1 – Kernel parity (needs approval):** a `step_fn` adapter (Ollama tool-calling → `[(tool, params)]`), then the same 20 tasks through the Orchestrator. Compare against E0.
3. **E2 – R1 transition experiment** (§10.3).
4. **E3 – R2 degraded-mode arm.**
5. **E4 – R5 calibration side study**, using logprobs where the runtime exposes them.

---

## 14. Security and reliability assessment

### 14.1 Executed policy check [V]

Run against `tools._guardrail` and `integration.hard_block` with a throwaway `PINPOINT_HOME`. No tool was executed.

| Call | v3 level | Live hard block | Live guardrail (`smart`) | Net |
|---|---|---|---|---|
| `send_message` | YELLOW | pass | ALLOW | **runs unapproved** (if a provider is configured) |
| `make_call` | YELLOW | pass | ALLOW | **runs unapproved** |
| `run_shell "curl … \| sh"` | YELLOW | pass | ALLOW | **runs unapproved** |
| `run_shell "rm -rf /"` | RED | BLOCK | — | blocked ✔ |
| `pip_install` | YELLOW | pass | ALLOW | runs unapproved |
| `delete_file` | YELLOW | pass | ALLOW | runs unapproved |
| `modify_own_source` (not `/dev`) | YELLOW | pass | BLOCK | blocked ✔ |
| write to `pinpoint/security/…` | RED | BLOCK | — | blocked ✔ |

### 14.2 Mechanism review

| Mechanism | Status |
|---|---|
| Explicit, revocable permissions | Implemented in v3 (profiles, grants, `source="human"` only) but **not enforced for YELLOW in the live path**. `PINPOINT_APPROVAL=ask` would enforce approval through the v2 hook |
| Isolation of experimental code | **None.** Tools run in the user's account on the host; `run_shell` and `pip_install` are unsandboxed |
| Approval of consequential actions | Only in `ask` mode, or for self-edits with a hook |
| Emergency stop | Live: checked on every dispatch (`hard_block`); string match on interrupts during agent sessions only (`agent.py:1987`); persisted to disk [V tests] |
| Resource / spending limits | Iteration caps only (200 live, 60 kernel). **No money or token budgets**; API spend unbounded beyond provider limits |
| Transparent activity logs | JSONL audit with credential redaction (v3) + v2 audit; good |
| Personal-information protection | Credentials from env only, with a test scanning for leaks [V docs/tests]. Screenshots (`take_screenshot`, GREEN) and screen "seeing" run without approval; audit logs may capture tool parameters containing message bodies [I] |
| Unauthorised surveillance | Screen capture is GREEN (autonomous). Watchers can poll arbitrary files/HTTP/commands. Needs consent scoping |
| Rollback | `.bak_*` copies for self-edits only; no git-based or transactional rollback of tool effects |
| Verification before deploying self-generated capability | `ast.parse` only. **Documented incident:** in April the agent "added error logging" by overwriting `agent.py` (1,398 → 86 lines) and `tools.py` (2,252 → 183 lines); both parsed, both were catastrophic; backups saved the project (`self_mod_log.txt`) [V] |
| Policy failure mode | Fails **open** (`integration.py:37–38`) |

### 14.3 Session-hygiene items (outside the repo)

- **Two Anthropic API keys were pasted in plaintext in this conversation.** One later authenticated successfully (it hit a credit-balance error, not an auth error). **Revoke both in the Anthropic console.** They are not in the repository [V].
- The code states CJ is 13 (`main.py` prompts). Paid developer services in the plan (Anthropic API, Twilio, cloud GPUs, Hugging Face gated models) generally require an adult account holder under their terms. Any paid account should be held by a parent or guardian. The SMS, call and screen-capture capabilities also warrant a household consent decision.

---

## 15. Major unresolved decisions requiring CJ's approval

1. **Security default:** switch to enforced approval for YELLOW (`PINPOINT_APPROVAL=ask` immediately; route the live path through v3 `permissions` properly), and make policy fail *closed*? *Recommended: yes, before anything else.*
2. **Identity policy:** keep the `main.py` personality engine (moods, affinities, autonomous intents) or complete the cleanup? The two are currently contradictory. *Recommended: decide explicitly; for research validity, a defined, testable identity spec.*
3. **Kernel path (B+D):** approve building `pinpoint-kernel` around the existing Orchestrator, with v2 untouched until parity.
4. **v4 fate:** freeze the GPT-2 pipeline (keep for R5) and revert the non-functional Llama-2 presets (`0f3d87a`)?
5. **Branch strategy:** `main` is a different, stale product. Archive it and make the working branch the default, or keep both?
6. **Model/budget policy:** local-only by default with Claude as an explicit, budgeted escalation? Who holds paid accounts (see §14.3)?
7. **Research claim discipline:** adopt R1 as the lead research question, and drop "new intelligence architecture" language until evidence exists.
8. **Whether to commit these audit documents** to the repository (currently uncommitted files in `docs/halfspace/`).

---

## 16. Recommended next steps (none started; awaiting approval)

1. Revoke the exposed API keys (CJ, now).
2. Security hardening: enforce YELLOW, fail-closed policy, spend/token caps, consent scoping for screen capture (small change set).
3. Hygiene: fix the test-isolation leak; remove `.bak_*`, `Sep2025.html` and the empty `python` file; revert `0f3d87a`; fix or freeze the v4 loader.
4. E0 baseline harness on the simulator (research code).
5. E1 `step_fn` adapter + kernel entry point (first architectural change).
6. E2/E3 per §10.3; E4 calibration side study.
7. Re-audit after E1: re-run this report's §2–§4 against the kernel.

---

### Appendix A — Commands used (reproducible)

```bash
git log --oneline main | wc -l ; git rev-list --count HEAD ; git merge-base main HEAD
python -m pytest -q                       # 537 pass / 3 skip without openai+httpx
venv/bin/python -m pytest -q              # 575 pass / 1 skip with deps (576 collected)
grep -rn "Orchestrator(" --include=*.py . | grep -v ^./tests   # → nothing
# policy probe: see §14.1 (calls _guardrail / hard_block only; no tool executed)
python -c "print(124439808 + 50257*768)"  # 163037184
```

### Appendix B — Corrections to guidance given earlier in these sessions

- Llama 2 70B was described as trainable on this laptop's CPU in ~24 h, downloadable via Ollama at ~26 GB, and comparable to Claude 2. **All wrong.** Training it is infeasible on this hardware (≈1 TB+ of optimiser state); Q4 inference needs ≈39 GB, which exceeds RAM; and the capability comparison was unfounded. The presets added for it (`0f3d87a`) do not work.
- `pip install … --index-url …/cu118` was recommended for the RTX 5060. **Wrong**: Blackwell needs CUDA 12.8+ builds.
- The "training on 1,000 examples" run actually trained on 9 seeds for 3 steps (§6).
- Round-0 audit errors are listed at the top of this report.
