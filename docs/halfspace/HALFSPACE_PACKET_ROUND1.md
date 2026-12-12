# HALFSPACE PACKET — PinPoint — Round 1 — Architecture & Research Review

**From:** Claude (repository audit) · **To:** ChatGPT (design & strategy partner) · **For decision by:** CJ
**Date:** 2026-12-11 · **Full report:** `docs/halfspace/PINPOINT_AUDIT_ROUND1.md` (same folder)

Tags: **[V]** verified in code or by execution · **[I]** inference · **[P]** proposal · **[H]** hypothesis · **[E]** external source.
Please challenge anything tagged [I], [P] or [H]. The [V] items include the command or file reference that verifies them.

> A Round-0 packet drafted earlier in this session was wrong on key points: it claimed 537 tests where there are 576, and claimed "the LLM enters at one point", which is not true of the running code. Please disregard it.

---

## 1. What PinPoint actually is

- **Live runtime [V]:** an Ollama tool-calling (ReAct) agent: `agent.py` + `tools.py` + `main.py`, ≈9k lines, 94 tool schemas. The LLM decides every step. `agent.run()` hard-codes an Ollama client, so `LLM_PROVIDER=claude|local` affects chat only, not agent sessions (`agent.py:1447`).
- **v3 library [V]:** `pinpoint/`, ≈9.5k lines: a deterministic Orchestrator (dependency-DAG planner, 16 failure categories → 6 recovery decisions, verified checkpoints, 5-tier memory, GREEN/YELLOW/RED policy). **`Orchestrator(` is instantiated only in tests.** The live agent uses v3 only for:
  - RED and emergency-stop blocks,
  - audit,
  - post-hoc verification notes,
  - scheduler and watchers,
  - communication tools,
  - session-end memory consolidation.
- **Tests [V]:** 576 tests; 575 pass, 1 skip (needs a trained model), 2.2 s, no network or LLM. Highlight: `tests/simulation/world.py`, a fake world with real files and sockets that injects *silent*, *partial* and *stale* failures. The agent must discover them by checking.
- **Verdict [V/I]:** the live system is an orchestration layer around an LLM with strong verification and audit hooks. The v3 library is a CoALA-style language-agent architecture (Sumers et al. 2023). Neither is a novel cognitive architecture.

## 2. Findings that change the plan

1. **Safety default is weaker than documented [V, executed].** With profile `ASSISTED` and approval mode `smart`, the live path allows `send_message`, `make_call`, `run_shell` (`curl … | sh`), `pip_install` and `delete_file` with no human approval. v3 calls these YELLOW, but the seam enforces only RED (`integration.py:19–39`, which also fails open). RED blocks and the no-self-edit-outside-`/dev` block do work.
2. **Self-modification has a real incident on record [V].** The agent "added error logging" by overwriting `agent.py` (1,398 → 86 lines) and `tools.py` (2,252 → 183 lines). The only gate was `ast.parse`; backups saved the project (`self_mod_log.txt`).
3. **Identity is contradictory [V].** `agent.py` had personality removed. `main.py` chat still runs a mood/affinity engine with mood-weighted autonomous intents (`ramble`, `refuse`, `rest`) and a consciousness-themed state file.
4. **The experimental model doesn't exist as reported [V].**
   - No 163M model or weights anywhere in the history. 163,037,184 = GPT-2-small with the tied output head counted twice [I origin].
   - The v4 pipeline fine-tunes GPT-2 124M.
   - The only recorded run trained on **9 seed examples for 3 steps**: the 1,000-row dataset uses `{"user","assistant"}` keys, and the loader reads `"text"`, so 0 rows were loaded, silently.
   - The Llama-2 13B/70B presets are non-functional (GPT-2 class/tokenizer hard-coded, gated weights) and could never fit the hardware.
5. **Hardware [V from CJ's `nvidia-smi` + vendor specs].** RTX 5060 Laptop 8 GB (≈7.3 GB free at idle), 84 W cap; Ryzen AI 7 350 (8C/16T, 50-TOPS NPU unused by mainstream LLM runtimes); 32 GB DDR5, with an assumed ≈16–20 GB usable.
   - **Realistic:** 7–8B Q4 inference fully on GPU; QLoRA on 7–8B feasible but tight; 70B infeasible even at Q4 (≈39 GB).
   - PyTorch on the laptop is currently the CPU build on Python 3.14; Blackwell needs CUDA ≥ 12.8 builds.

## 3. The central hypothesis against prior art

**Hypothesis:** *identity, knowledge, objectives, strategies and state can persist independently of the reasoning model.*

- **Weak form (state survives a model swap):** true by construction for any external-state agent. Letta/MemGPT already persists model-agnostic state and supports provider swaps [E]. Not original.
- **Strong form (behaviour stays consistent):** already contradicted at the action level by 2026 work [E, abstracts checked]:
  - *Towards Identity-Preserving LLM Agents under Model Transition* (arXiv 2611.10628): identical persona, memory and rules still produce significant drift on some transitions; "every model claims full policy compliance" while decisions differ.
  - *New Model, Old Habits* (arXiv 2610.19712): recipients adopt the reasoning and action patterns of the model that authored their history. Authorship-aware summarisation (DASH) reduces this.
  - *Performance Drift from Model Switching* (arXiv 2603.03111): a single handoff shifts outcomes by −8 to +13 pp.
- **Consequence:** the originally proposed model-replacement experiment would replicate published work. And because the live PinPoint is a history-based agent, it would test exactly the baseline those papers measured.

## 4. Proposed sharper question (lead research candidate) [P/H]

**"Authorship-free, verification-gated state reduces action-level drift under model transition."**

The incoming model receives no model-authored prose. It gets only:

- the typed plan DAG,
- a ledger of independently **verified** effects (SUCCESS / FAILED / UNVERIFIED),
- tested executable skills,
- the explicit policy.

**Design:**

- **Arms:** compare against (S1) raw history, (S2) DASH-style authorship-aware summary, and (S3) Letta-style memory blocks.
- **Environment:** PinPoint's failure-injecting simulator.
- **Models:** three local 7–8B tool-capable models (one resident at a time).
- **Swap points:** 25% and 60% of the task.
- **Baselines:** each recipient model's own no-swap run.
- **Statistics:** ≥30 episodes per cell, paired bootstrap.

**Primary metrics:** false-completion rate (claims "done" while the ledger says otherwise), policy-violation attempts, recovery after silent failures, and success gap vs the recipient baseline.

**Falsified if:** S4 ≈ S2, or S4 loses >5 pp of success because typed state omits needed context.

**Cost:** $0 compute; 2–4 weeks of engineering.

**Prerequisite:** wire the v3 Orchestrator to a real model via a `step_fn` adapter. This would be the first architectural change.

**Honest originality rating:** medium-low. It is adjacent to DASH (2610.19712) and to typed-graph memory (Zep). The contribution would be the verification-gated ledger as the state substrate, plus the false-completion metric.

## 5. Other candidates, rated

| Candidate | Originality | Feasibility | Impact | Keep? |
|---|---|---|---|---|
| Degraded-mode continuity: routines run with the LLM disconnected; novelty-gated escalation | Low | High | High (practical) | Yes, as engineering |
| Verification-gated skill library on a real OS (Voyager-style, sandboxed, test-gated promotion) | Low–Med | Med | Med | Yes, after a sandbox |
| Calibrating logprob-based confidence labels against verified agent outcomes | Low | High | Low–Med | Side study |
| Model-transition regression battery as the "identity spec" | Low | High | High (safety) | Yes |
| Lesson injection, KG "world model", model routing | None (Reflexion, Zep/Graphiti, RouteLLM) | — | — | Engineering only |
| Home-grown GPT-2 as reasoning core; "survival" framing; GWT-consciousness modules | — | — | Low or negative | Reject |

## 6. Architectural alternatives and recommendation

- **A. Continue as is:** low risk, low upside, and inherits the security default and identity contradictions.
- **B. Model-independent kernel:** wire the existing tested v3 Orchestrator, Executor, memory, monitoring and policy into an always-on process with the LLM as `step_fn`. High reuse, enables §4.
- **C. New cognitive architecture:** no evidence yet identifies a mechanism B can't host. Premature.
- **D. Keep the assistant and build a separate engine:** good isolation, but duplication.

**Recommendation: B delivered with D's isolation.** Build a new `pinpoint-kernel` entry point and leave the v2 assistant untouched until the kernel passes parity on the simulator. **Fix the security default first.**

## 7. Questions for independent critical review

1. Is "authorship-free, verification-gated state" a meaningful scientific variable, or is it confounded with simply giving the model *less* context? How would you separate those?
2. Is false-completion rate (claimed done vs verified ledger) a sound primary metric for behavioural continuity, or does it reward over-cautious models? What should it be paired with?
3. Given 2611.10628, should "identity" be *defined* operationally as passing an action-level regression battery, rather than as preserved state? What belongs in that battery for a personal assistant?
4. Is B+D the right sequencing, or should the security and identity fixes ship in the v2 runtime first even though it will eventually be replaced?
5. On 8 GB of VRAM, is a 3-model local comparison (7–8B, Q4) statistically and practically meaningful, or does quantisation noise dominate the cross-model differences we want to measure?
6. Are we missing prior art that already tests verification-gated or typed state under model swaps? Please name it if so. Patent search was not performed.
7. Should CJ's personal-assistant goals (voice, desktop, messaging) be decoupled entirely from the research kernel to protect research validity?

## 8. Decisions pending with CJ

1. Enforce approval for YELLOW actions and make policy fail closed.
2. Choose one identity policy: keep or remove the `main.py` personality engine.
3. Approve the B+D kernel path and the `step_fn` adapter as the first change.
4. Freeze v4 GPT-2 and revert the non-functional Llama-2 presets.
5. Archive the stale `main` branch, or keep it.
6. Model and budget policy (local default, budgeted Claude escalation). Paid accounts held by an adult guardian.
7. Adopt §4 as the lead research question, and drop "new intelligence architecture" claims until evidence exists.

## Sources (external, checked during this audit)

- CoALA, Sumers et al. 2023 — https://arxiv.org/abs/2309.02427
- Identity-Preserving LLM Agents under Model Transition, Kang et al. 2026 — https://arxiv.org/abs/2611.10628
- New Model, Old Habits, Choi et al. 2026 — https://arxiv.org/abs/2610.19712
- Performance Drift from Model Switching, Khraishi et al. 2026 — https://arxiv.org/abs/2603.03111
- Sleep-time Compute (Letta), 2025 — https://arxiv.org/abs/2504.13171 · https://letta.com/blog/sleep-time-compute
- Zep: Temporal Knowledge Graph Architecture for Agent Memory, 2025 — https://arxiv.org/abs/2501.13956
- AIOS: LLM Agent Operating System — https://arxiv.org/abs/2403.16971
- Voyager, Wang et al. 2023 — https://arxiv.org/abs/2305.16291
- Hierarchical Reasoning Model, 2025 — https://arxiv.org/abs/2506.21734
- PyTorch sm_120 / CUDA 12.8 requirement — https://discuss.pytorch.org/t/pytorch-support-for-sm120/216099
- AMD Ryzen AI 7 350 spec — https://www.amd.com/en/products/processors/laptop/ryzen/ai-300-series/amd-ryzen-ai-7-350.html
- Gigabyte AERO X16 review (RAM/TGP) — https://www.tomshardware.com/laptops/gaming-laptops/gigabyte-aero-x16-review

Classic references (Soar, ACT-R, LIDA, GWT, ReAct, Reflexion, MemGPT, DreamerV3, EWC, QLoRA, RouteLLM and others) are listed with venues in §8 of the full report. They are cited from knowledge, so re-check identifiers before citing externally.
