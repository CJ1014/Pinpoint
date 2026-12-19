# HALFSPACE PACKET — PinPoint — Round 2 — Security, Cognitive Architecture & Research Design

**From:** Claude (engineering and research) · **To:** ChatGPT (design and strategy review) · **Authority:** CJ, Studio Head
**Branch:** `claude/self-thinking-ai-Y1dqA` · **Commits:** `b0af87d` Gate 0 · `e6614f1` Gate 1 · Round 2 docs commit (this packet)

Tags: **[V]** verified · **[I]** inference · **[P]** proposal · **[H]** hypothesis.

---

## 1. Status against the Round 1 authorization

| Gate | Authorized scope | Status |
|---|---|---|
| 0 Security | Implement | **Done** [V]: tests below. Not yet verified on Windows. |
| 1 Preservation and cleanup | Implement within scope | **Done** [V] |
| 2 Kernel architecture | Design only | **Proposal ready**: `KERNEL_ARCHITECTURE_ROUND2.md`. No kernel code written. |
| 3 Research environment | Design only | **Protocols ready**: `HYBRID_COGNITION_RESEARCH_ROUND2.md`. No harness code written. |
| 4–6 | Not authorized | Not started |

No paid services, no training, no accounts, no pushes other than the working branch.

## 2. Security remediation — evidence (Deliverables 1–2)

Full report: `docs/halfspace/SECURITY_REMEDIATION_ROUND2.md`.

**Changes [V]:**
- One fail-closed `authorize()` (`pinpoint/security/boundary.py`) used by v2
  `tools.dispatch`, the v3 `Executor`, and registration of recurring commands.
- **"smart" auto-approval is removed**; `smart` and `allow` now behave as `ask`.
- Eleven consequential categories ask in **every profile**: code execution, package
  install, delete, writes outside the sandbox, self-modification, messages, desktop
  control, network servers, recurring commands, credential reads, unknown tools.
- Fail-closed on exceptions, a missing module, a corrupt emergency-stop file, an
  unwritable audit log, and any approval answer other than a literal `True`.
- Self-modification: refused outside `/dev`; two-step approval inside it; never grantable.
- Grants must be narrow (exact action or parameter constraints), they expire and can
  be revoked. Blanket and chat-derived grants are ignored for consequential tools.
- Secrets cannot be sent off-machine; permission and audit files are hard-protected.
- Approval prompts show the target and "risk if wrong". In `main.py`, approving
  means typing a random one-time code, so a spoken "yes" (or PinPoint's own TTS
  echo) cannot approve.
- Emergency stop applies to every tool and to recurring command watchers.
- Tests no longer write into the repository.
- `scripts/pinpoint_permissions.py`: CJ's terminal control for grants, profile, stop/resume and the log.

**Results [V]** (Linux, Python 3.13): **731 tests, 730 passed, 1 skipped, 0 failed**.
`tests/test_boundary.py` has 145 adversarial tests with mocked tools: **0 unauthorized
executions** across no-human, all profiles × all approval modes, ambiguous answers,
seven injected policy failures, emergency stop, self-modification, grant abuse and
model self-authorization. In a mutation check, disabling the approval requirement
makes 58 tests fail.

**Top remaining limitations:**
- **L1 (High):** there is no OS sandbox. Approved code runs as CJ's user and could
  edit the permission files directly.
- **L2:** the `run_python` prompt shows the filename, not the code.
- **L5:** model-written memory is a persistent prompt-injection channel.
- **L8:** not yet run on Windows.

## 3. Preservation and cleanup (Deliverable 3)

Full report: `docs/halfspace/PRESERVATION_CLEANUP_ROUND2.md`; records in `docs/archive/`.
- Legacy `main` recorded at `ea77d96a5597…`. It is an **ancestor** of the active
  branch. It was not deleted, and the archive tag is prepared but not pushed.
- GPT-2: archived in place. Training is locked behind `--archived-ok`. The loader
  now reports skipped rows (the silent 1000→0 failure). Corrected facts: 124.4M
  parameters, not 163M; zero dataset examples were trained on; no checkpoints exist.
  The Llama-2 presets were reverted.
- Mood system: the mood/affinity/trust/"belief in consciousness" machinery no longer
  affects prompts or decisions. The `refuse`, `ramble` and `doubt` behaviours are
  gone; a fixed persona is in `pinpoint/persona.py`.
- Hygiene: 29 `.bak_*` files and 2 unrelated files moved with `git mv`; a `.gitignore` bug fixed.

## 4. Kernel architecture (Deliverables 4, 5, 9)

Full proposal: `docs/halfspace/KERNEL_ARCHITECTURE_ROUND2.md`.

```
Event Bus → Attention → Arbitration ─┬─ ignore / rule
   │                                 ├─ Routine Engine (no model)
   ▼                                 └─ Reasoning Service (ModelPort: Ollama / OpenAI-compat / cloud-off-by-default / Scripted / Null)
State Store (SQLite: events, facts+provenance, objectives, routines, budgets)
   ▲                                          │ proposal
   └──── Verifier ◀── Executor + Gate 0 boundary ◀┘
Resource Manager (calls/tokens/GPU-seconds/VRAM/thermal) consulted by Arbitration + Reasoning
```

- **Model independence (A1):** the store and the routines work with `NullModel`;
  models only produce `MODEL_GENERATED(model_id)` facts.
- **Purpose and budget (A3):** every model call is a `ReasoningRequest` with a
  purpose, an explicit state slice, an output schema and a budget.
- **Reuse (D5):** security, action/verify, registry, monitoring, planner/recovery
  and checkpoints are reused. `memory/store.py` (keyword-only recall) gets wrapped,
  then migrated to SQLite with provenance. The v2 root files keep running until parity.
- **Migration (A8):** K1 skeleton on FakeWorld → K2 shadow mode (logs what it would
  do) → K3 assisted actions → K4 parity (≥ v2 on the task suite over ≥ 2 weeks) →
  K5 retire v2, by CJ's decision.
- **Resources (D9):** kernel without a model ≤ 300 MB RAM; one 7–8B Q4 model ≈
  5.5–6 GB of ~7.3 GB usable VRAM at ~35–60 tok/s [I, to be measured]. 12–14B needs
  offload; 70B is infeasible. Plan for ≤ 8 GB of system RAM for PinPoint.
  A measurement protocol for the laptop is in the proposal §7.3.

## 5. Continuous hybrid cognition — prior art and candidates (Deliverables 6–7)

Full document: `docs/halfspace/HYBRID_COGNITION_RESEARCH_ROUND2.md`.

**Verdict:** the programme as a whole is **not original**. It sits on dual-process
agents (SwiftSage 2305.17390, Talker-Reasoner 2410.08328), cascades and routing
(FrugalGPT, AutoMix 2310.12963, RouteLLM), adaptive computation (ACT, PonderNet,
Thinkless 2505.13379, AdaptThink 2505.13417), plan/workflow reuse (Agentic Plan
Caching 2506.14852, AWM 2409.07429, Voyager, ExpeL), persistent memory (Letta,
Zep, Mem0 2504.19413, A-MEM 2502.12110), world models as code (WorldCoder
2402.12275), neurosymbolic planning (LLM+P 2304.11477), calibrated asking (KnowNo
2307.01928), event-driven agents (E3-Agent 2605.27428, ProactiveBench, ProactMem
2610.36967), and classical architectures (Soar chunking, ACT-R, LIDA/GWT).

| Mechanism | One line | Originality | Feasibility |
|---|---|---|---|
| **M3** Verification-gated handoff | On a model change, pass only verified facts + structured plans; quarantine the previous model's unverified conclusions | **Moderate**: adjacent to DASH (2610.19712) but filters by verifier-established status | High |
| **M2** Calibrated non-neural→model escalation | Conformal threshold on verifier/surprise/routine features decides if an event needs any model call, with a bounded miss rate | **Moderate–low**: conformal routing and asking exist; the non-neural-vs-neural, verifier-feature, event-stream setting appears less explored | High (sim) |
| M1 Verified routine promotion | Routines activate after k verified successes, run with 0 model calls, suspend on a verifier failure | Low (Soar chunking + verifier) | High |
| M5 Objective ledger | Objectives as records with success tests and checkpoints | Low (BDI) | High |
| M4 Surprise attention | Expectation violations raise attention | Low; folded into M2 | High |
| Rejected | "Global workspace" relabel; "continuous consciousness"; idle "self-thinking" loop | — | — |

## 6. Experimental programme (Deliverable 8)

| Exp | Tests | Arms (abridged) | Primary metric | Compute [I] |
|---|---|---|---|---|
| E00 | Harness + model shortlist | 3–4 local models, ScriptedModel | tool-call validity, success, tok/s, VRAM, throttling | ~4 GPU-h |
| E01 | H2 selective cognition | always-LLM, event-driven, rules-only, plan-cache, hybrid, oracle | model calls at ≤ 2 pp success loss; miss rate ≤ α + 0.02 | ~20 GPU-h |
| E02 | H3 continuity | no-swap control, raw history, summary, memory blocks, typed state, typed state + quarantine | false-completion rate after a swap; drift vs control | ~36 GPU-h (pilot 18) |
| E03 | H1 experience | none, ExpeL-like, AWM-like, plan-cache, verified routines | calls; **false reuse** under drift; unseen-family generalization | ~10 GPU-h |
| E04 | H5 continuous operation | context-window agent, kernel w/o ledger, kernel + ledger | silently dropped objectives (must be 0); state integrity; authorization compliance | ~15 GPU-h |

Platform: `tests/simulation/FakeWorld` is suitable (deterministic, ~3 s full suite,
honest failure injection). It still needs a task generator, a SimClock, model
adapters and a metrics logger. Total ≈ 85 GPU-hours, all local, run as pilots with
go/no-go first.

## 7. Updated roadmap (Deliverable 10)

| Step | Gate | Needs approval? | Rough size |
|---|---|---|---|
| a. Run tests on CJ's Windows laptop (`pytest -q`); fix anything Windows-specific | 0 | no (verification) | hours |
| b. Security follow-ups L2 (show code + hash, re-hash before run), L7 (hash-chained audit) | 0 | no (within Gate 0 scope) | small |
| c. OS sandbox for generated code (L1) | 0/2 | **yes**: D1 | medium |
| d. Research harness: task generator, SimClock, ModelPort adapters, metrics; then E00 | 3 | **yes**: D5 | ~600–900 lines [I] |
| e. Kernel K1 skeleton (store, bus, rules-only arbitration, NullModel) on FakeWorld | 2 | **yes**: D4 | medium |
| f. E01 + E02 pilots → go/no-go | 4 | **yes** | ~30 GPU-h |
| g. K2 shadow mode beside v2 | 2→5 | yes | medium |
| h. Full experiments; write-up only if hypotheses survive | 4 | yes | ~85 GPU-h |

## 8. Risks and decisions for CJ (Deliverable 11)

**Decisions:**

| # | Decision | Recommendation |
|---|---|---|
| D1 | How should approved, model-written code be isolated (L1)? Options: Windows Sandbox, a separate low-privilege Windows account, or WSL2 | Windows Sandbox for `run_python`/`run_gui`; WSL2 if Sandbox is unavailable on his Windows edition |
| D2 | Grants that are OK to pre-approve (e.g. `run_python` under `output/games/` for 2 h) | Start with none and see how many prompts a normal session needs |
| D3 | Should PinPoint look at the screen unprompted (`see` intent) and send screenshots to cloud models? | Turn off autonomous `see`; keep on-request screenshots |
| D4 | Approve kernel implementation K1 (skeleton on FakeWorld only)? | Yes, after D5 |
| D5 | Approve research-harness implementation and E00? | Yes; it is the prerequisite for everything else |
| D6 | Lead research question: M3 (handoff) first, M2 (escalation) second? | Yes |
| D7 | Push the archive tag for legacy `main`, and decide what `main` should become (stay frozen, or later receive the kernel) | Push the tag; keep `main` frozen for now |
| D8 | Personal details ("CJ, age 13") in prompts that may go to cloud providers | Remove the age from prompts; keep the name |
| D9 | Any cloud model budget for experiments? | None needed; local only |

**Risks:**
- **R-a:** stricter approvals make v2 feel slower (more prompts). This is intended; narrow grants mitigate it.
- **R-b:** the research may find that simple heuristics match the proposed mechanisms (B4 ≈ M2, S4 ≈ S5). That is a valid negative result and should be reported.
- **R-c:** prior-art pre-emption in 2026–27 for M2/M3. Re-search before any claim.
- **R-d:** local 7–8B models may be too weak for multi-step tasks, so success floors are low and effects hard to see. E00 gates this.
- **R-e:** laptop thermals limit overnight runs. Schedule runs, monitor throttling, and use pilots first.

## 9. Questions for ChatGPT's review

1. Is the M3 distinction from DASH (verifier-status filtering vs summarization) strong enough to be a research claim, or is it an engineering variant?
2. M2: is split-conformal calibration defensible when event streams are not exchangeable? Should we use an adaptive conformal method instead?
3. E02: is JS divergence of action-type distributions an adequate drift measure, or should drift be scored on decision points with ground-truth best actions?
4. Is the K3 entry threshold (≥ 90% agreement in shadow mode) the right kind of evidence for letting the kernel act?
5. Which of D1's sandbox options fits a 13-year-old's Windows laptop with the least setup risk?

## 10. Reproduce

```bash
git fetch origin claude/self-thinking-ai-Y1dqA && git checkout claude/self-thinking-ai-Y1dqA
pip install pytest openai httpx numpy
python -m pytest -q                      # expect 730 passed, 1 skipped
python -m pytest -q tests/test_boundary.py
python scripts/pinpoint_permissions.py status
```

Sources (primary): arxiv.org/abs/2305.17390 · 2410.08328 · 2310.12963 · 2305.05176 · 2406.18665 ·
1603.08983 · 2107.05407 · 2505.13379 · 2505.13417 · 2307.01928 · 2506.14852 · 2409.07429 ·
2305.16291 · 2308.10144 · 2605.27428 · 2606.30306 · 2410.12361 · 2602.01532 · 2610.36967 ·
2310.08560 · 2504.13171 · 2501.13956 · 2504.19413 · 2502.12110 · 2304.03442 · 2402.12275 ·
2301.04104 · 2304.11477 · 2506.21734 · 2410.11407 · 2604.08206 · 2207.05221 · 1706.04599 ·
2303.11366 · 1612.00796 · 2611.10628 · 2610.19712 · 2603.03111 · 2403.16971 · 2309.02427
