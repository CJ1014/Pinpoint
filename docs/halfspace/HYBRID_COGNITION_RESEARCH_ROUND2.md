# Continuous Hybrid Cognition — Prior Art, Candidate Mechanisms, Experimental Design

**Halfspace Round 2 · Deliverables 6, 7 and 8 (Gate 3 design only)**

Tags: **[V]** verified (primary source read or abstract checked) · **[I]** inference ·
**[P]** proposal · **[H]** hypothesis. Citations are arXiv IDs unless stated otherwise.

---

## 0. Bottom line first

1. **The research programme as a whole is not original.** "A persistent agent that
   mixes cheap non-neural mechanisms with expensive neural reasoning and only
   thinks hard when needed" is the central idea of dual-process AI (SwiftSage,
   Talker-Reasoner), LLM cascades and routing (FrugalGPT, AutoMix, RouteLLM),
   adaptive computation (ACT, PonderNet, Thinkless, AdaptThink), plan and
   workflow reuse (Agentic Plan Caching, AWM, Voyager), and classical cognitive
   architectures (Soar, ACT-R, LIDA). Halfspace must not present the combination
   as an invention.
2. **There are specific gaps** where a careful, falsifiable study on a personal
   agent could contribute. Two candidates are worth pursuing as *research*:
   - **M3 — verification-gated state handoff across model changes.** Strongest:
     it targets a problem documented in 2026 papers with no settled solution.
   - **M2 — calibrated escalation from non-neural mechanisms to LLMs, using
     verifier outcomes and world-model surprise as the signal.** Moderate: the
     pieces exist, and the specific combination and evaluation setting look
     less explored.
3. Two more are **engineering contributions** (useful, publishable at most as
   systems or evaluation work): M1 verification-gated routine promotion and M5
   the objective ledger. M4 (surprise-driven attention) is folded into M2.
4. Three ideas are **rejected** as relabelling (§3.6).

Originality and feasibility are rated separately throughout.

---

## 1. Prior-art investigation (Deliverable 6)

### 1.1 Map

| Area | Key work (primary source) | What it already establishes | Status |
|---|---|---|---|
| Classical cognitive architectures | Soar (Laird, Newell & Rosenbloom 1987; Laird 2012, *The Soar Cognitive Architecture*); ACT-R (Anderson et al. 2004, *Psych. Review* 111(4)); LIDA (Franklin et al. 2014) | Production rules + impasse-driven deliberation; **chunking** compiles deliberation into rules; ACT-R production compilation; LIDA's cognitive cycle with a global-workspace broadcast | [V] well established |
| Cognitive architecture for LLM agents | CoALA, 2309.02427 | Modular memory (working, episodic, semantic, procedural), an action space, and a decision cycle for language agents | [V] |
| Dual-process agents | SwiftSage, 2305.17390 (NeurIPS 2023); Talker-Reasoner, 2410.08328 (DeepMind) | Small fast model + large slow model with a heuristic switch (SwiftSage); a fast conversational Talker and a slow Reasoner communicating through shared belief state (Talker-Reasoner) | [V] abstracts |
| "Thinking fast and slow" framing | Booch et al., 2010.06002 | Conceptual System-1/System-2 framework for AI | [V] (Round 1) |
| LLM cascades and routing | FrugalGPT, 2305.05176; AutoMix, 2310.12963; RouteLLM, 2406.18665 | Route queries among LLMs of different cost: learned scorers (FrugalGPT), noisy self-verification + POMDP router (AutoMix, >50% cost cut), preference-trained routers (RouteLLM) | [V] AutoMix abstract; FrugalGPT via secondary summary only |
| Adaptive computation | ACT (Graves), 1603.08983; PonderNet, 2107.05407; Thinkless, 2505.13379; AdaptThink, 2505.13417 | Learn how much computation to spend per input; for reasoning models, RL-trained choice between short and long thinking cuts long-form reasoning by 50–90% (Thinkless) | [V] Thinkless/AdaptThink abstracts |
| Calibrated "when to ask" | KnowNo, 2307.01928 (CoRL 2023) | Conformal prediction over LLM planner options; ask a human when the prediction set has more than one option; statistically guaranteed task success with 10–24% less help | [V] abstract |
| Plan/workflow/skill reuse | Agentic Plan Caching, 2506.14852 (NeurIPS 2025); Agent Workflow Memory, 2409.07429; Voyager, 2305.16291; ExpeL, 2308.10144 (AAAI-24) | Cache plan templates and adapt them with a small model (APC: ~50% cost, ~27% latency cut, ~97% of accuracy); induce reusable workflows from trajectories (AWM); executable skill library (Voyager); natural-language insights from success and failure (ExpeL) | [V] abstracts |
| Event-driven / always-on agents | E3-Agent, 2605.27428; Always-On Agents survey, 2606.30306; ProactiveBench (Lu et al. 2024, 2410.12361) and PRISM, 2602.01532; ProactMem/ProactiveStream, 2610.36967 | A fast rule-like router with an event-triggered LLM controller (E3, resource dispatch); a survey of 435 works on persistent state and governance; benchmarks for **when** to intervene in event streams; event-stream memory with behavioural regularities | [V] abstracts/snippets |
| Persistent memory | MemGPT/Letta, 2310.08560 + sleep-time compute 2504.13171; Zep/Graphiti, 2501.13956; Mem0, 2504.19413; A-MEM, 2502.12110; Generative Agents, 2304.03442 | Model-agnostic memory blocks and provider swaps (Letta); temporal knowledge graph (Zep); fact extraction with >90% token saving vs full context (Mem0); self-organizing linked notes (A-MEM); memory stream + reflection + planning (Generative Agents) | [V] |
| World models | WorldCoder, 2402.12275 (NeurIPS 2024); DreamerV3, 2301.04104 | The LLM writes a **program** that is the world model and plans with it, rather than being the world model; learned latent world models for RL | [V] WorldCoder abstract |
| Neurosymbolic planning | LLM+P, 2304.11477 | LLM translates to PDDL, a classical planner solves it, then translates back; optimal plans where LLMs alone fail | [V] |
| Hierarchical reasoning | HRM, 2506.21734 | 27M-parameter recurrent hierarchical model; strong on specific puzzles | [V] (Round 1) |
| Global workspace | Baars 1988; Dehaene; Goldstein & Kirk-Giannini, 2410.11407; "Theater of Mind" GWA, 2604.08206 | GWT as a functional architecture; arguments that language agents nearly satisfy GWT's criteria; a multi-agent shared-state "spotlight" LLM architecture (2026) | [V] abstracts |
| Metacognition / calibration | Kadavath et al., 2207.05221; Guo et al. 2017 (1706.04599); Reflexion, 2303.11366 | Models partly know what they know; neural networks are miscalibrated; verbal self-reflection improves retries | [V] (Round 1) |
| Continual learning | EWC, 1612.00796 | Catastrophic forgetting and weight-consolidation remedies | [V] |
| Model-transition continuity | Kang et al., 2611.10628; Choi et al., 2610.19712; Khraishi et al., 2603.03111 | **Identical persona, memory and rules still drift after a model swap, and self-report hides it; recipients inherit the donor's habits from donor-authored history (DASH summarization reduces this); one handoff shifts outcomes by −8 to +13 pp** | [V] abstracts (Round 1) |
| Agent OS | AIOS, 2403.16971 | Scheduling, context and memory management for many agents on one LLM | [V] |

### 1.2 What is genuinely unresolved

| Gap | Evidence it is open | Relevance |
|---|---|---|
| G1: How to hand state to a **different** model without passing along the old model's unverified beliefs and habits | 2611.10628 shows drift despite identical persona and memory; 2610.19712 shows inheritance from donor-authored history and offers summarization (DASH) as a partial fix, not verification-based filtering [V abstracts] | R3, E02 |
| G2: **Calibrated** escalation from *non-neural* mechanisms (rules, routines, world-model checks) to LLMs in a persistent personal agent, with a guaranteed miss rate | Cascades route between LLMs; KnowNo calibrates when to ask a *human*; Thinkless/AdaptThink decide inside one model; E3-Agent uses event triggers in a dispatch domain without reporting a guarantee [V abstracts; I that the combination is untested] | R1, E01 |
| G3: Reuse of experience whose **admission is controlled by independent verification**, and measurement of *false reuse* under environment drift | APC adapts cached plans with a small LLM; AWM and ExpeL store LLM-induced workflows and insights; Voyager verifies skills by self-check in Minecraft. A false-reuse rate under drift is rarely the headline metric [I] | R4, E03 |
| G4: Long-horizon objective coherence across interruptions, contradictions **and** model outages in one benchmark | ProactiveStream and others test event streams; continuity papers test swaps; no benchmark found that combines outage, contradiction and interruption for a personal agent [I: two searches, not exhaustive] | R6, E04 |

---

## 2. Research tracks → mechanisms

| Track | Mechanism(s) |
|---|---|
| R1 Selective reasoning | M2 (with M4 folded in) |
| R2 Persistent world modelling | Provenance-typed fact store (kernel §4.2); supports M2/M3 |
| R3 Model-independent cognition | M3 |
| R4 Experiential learning | M1 |
| R5 Cognitive coordination | Arbitration rules + single-writer state; evaluated inside E01/E04 (no separate mechanism claimed) |
| R6 Long-horizon coherence | M5, evaluated in E04 |

---

## 3. Candidate mechanisms (Deliverable 7)

Each uses the template from Round 1 §6. **Originality** = how much the specific
mechanism differs from published work. **Feasibility** = whether it can be built
and tested on CJ's laptop by this team. They are rated independently.

### M3 — Verification-gated state handoff ("authorship-free state")

| Field | Content |
|---|---|
| Closest research | DASH summarization (2610.19712); drift under identical memory (2611.10628); Letta memory blocks and provider swaps; Zep temporal KG; Mem0 fact extraction |
| Unresolved problem | G1: the new model inherits the old model's *unverified* conclusions and habits through the history or summaries it is given |
| Proposed mechanism | At handoff, the new model receives only facts with provenance OBSERVED / VERIFIED / STATED_BY_CJ / deterministic INFERRED, plus the objective ledger and the plan **as structured steps with verification status**. MODEL_GENERATED content is quarantined: it is excluded, or included only as explicitly labelled hypotheses the new model must re-derive or verify before relying on them. |
| Distinction | Summarization methods change the *form* of donor-authored text; this filters by *epistemic status established by an independent verifier*, which PinPoint already computes (`action/verify.py`, tri-state results) |
| Falsifiable hypothesis | **H3:** Compared with raw history (S1), DASH-like summary (S2) and Letta-style memory blocks (S3), verification-gated handoff (S5) yields a lower *false-completion rate* after a swap, and lower action-distribution divergence from a no-swap control, with task success no worse than S3 by more than 3 pp |
| Baselines | S0 no swap (A→A control, measures noise); S1 raw history; S2 summary; S3 memory blocks; S4 typed state without quarantine; S5 typed state with quarantine |
| Success criteria | S5 vs best of S1–S3: false-completion rate reduced by ≥ 30% relative (95% paired bootstrap CI excludes 0) **and** success Δ ≥ −3 pp |
| Failure criteria | No significant FCR reduction; or success drops > 3 pp; or the effect vanishes in the A→A control (meaning it is not about the swap) |
| Compute | 3 local models (≈7–8B Q4) → 6 ordered pairs + 3 self-pairs; 40 tasks × 6 conditions × 9 pairs ≈ 2,160 episodes × ~10 calls ≈ 22k calls × ~6 s ≈ **36 GPU-hours** [I] (spread over nights; cut to 20 tasks for a pilot ≈ 18 h) |
| Would invalidate | S4 performs as well as S5 (quarantine adds nothing beyond structure); or S3 already matches S5 (Letta-style blocks suffice); or drift is dominated by model capability differences that no state format fixes |
| Originality | **Moderate.** Specific and not found in the literature searched, but adjacent to DASH and to provenance-tracking memory. A 2027 paper could pre-empt it, so re-search before claiming anything. |
| Feasibility | **High.** Provenance and verification already exist; FakeWorld exists; it needs the harness (§5) |

### M2 — Calibrated escalation from non-neural mechanisms to models

| Field | Content |
|---|---|
| Closest research | KnowNo (conformal "ask for help"), AutoMix/FrugalGPT/RouteLLM (LLM-to-LLM routing), SwiftSage (heuristic fast/slow switch), Talker-Reasoner, Thinkless/AdaptThink (in-model), E3-Agent (event-triggered LLM), ProactiveBench/PRISM (when to intervene) |
| Unresolved problem | G2: deciding *per event* whether a rule or routine is enough or a model call is needed, with a **user-chosen bound on how often a needed escalation is missed** |
| Proposed mechanism | Nonconformity score s(event) built from features available without a model: routine coverage and its verified success rate, world-model **surprise** (expectation violated, M4), objective relevance, authorization category, and recent verifier failures. Split-conformal calibration on a labelled calibration stream gives a threshold τ_α; escalate if s > τ_α. Target: P(miss a needed escalation) ≤ α. |
| Distinction | The decision is between *non-neural* handling and *any* model call, not between LLMs, and the score uses verifier outcomes and world-model surprise, not model self-confidence. That makes it usable when models are offline. |
| Falsifiable hypothesis | **H2:** At α = 0.05 on held-out event streams, conformal escalation cuts model calls by ≥ 50% vs always-LLM, keeps task success within 2 pp, and has an empirical miss rate ≤ α + 0.02 |
| Baselines | B1 always-LLM per event; B2 event-driven agent (LLM only on subscribed events); B3 rules-only (no LLM); B4 heuristic threshold (SwiftSage-style, untuned); B5 APC-style plan cache with a small model; B6 oracle router (upper bound) |
| Success criteria | All three parts of H2; and it beats B4 on calls at equal success (otherwise the calibration adds nothing) |
| Failure criteria | Empirical miss rate > α + 0.02 (calibration fails under the distribution shift between calibration and test streams); or call savings < 30% at α = 0.05 |
| Compute | Calibration labels come from FakeWorld ground truth (the generator knows which events need reasoning), so no human labelling. 20 seeds × 200 events × 6 arms; only arms B1, B2, B5 and the escalated subset call models: ≈ 12k calls ≈ **20 GPU-hours** [I] |
| Would invalidate | B4 (an untuned heuristic) matches it; or exchangeability breaks so badly in realistic streams that the guarantee is meaningless (check with a deliberately shifted test set) |
| Originality | **Moderate–low.** Conformal routing and conformal "when to ask" both exist. The novelty is the non-neural-vs-neural decision, verifier and surprise features, and the personal-agent event-stream evaluation. It must be re-checked against 2025–26 conformal-routing papers before any claim. |
| Feasibility | **High** for the simulation; real-world labels are harder (needs CJ-labelled logs from shadow mode) |

### M1 — Verification-gated routine promotion and demotion

| Field | Content |
|---|---|
| Closest research | Soar chunking; ACT-R production compilation; Voyager skill library; AWM; Agentic Plan Caching; ExpeL |
| Unresolved problem | G3: cached or learned procedures go stale when the environment changes; the cost of *false reuse* is rarely measured |
| Proposed mechanism | A routine becomes active only after k independent verified successes; it runs with **zero** model calls; one verifier FAILED or UNVERIFIED outcome suspends it and escalates (via M2) |
| Distinction | Promotion and demotion use an external verifier, not LLM self-assessment; execution needs no model at all (unlike APC, which adapts templates with a small LLM) |
| Hypothesis | **H1:** vs ExpeL-like and AWM-like retrieval, verified routines reach equal success with ≥ 60% fewer model calls on repeated task families, and false reuse after injected environment drift stays ≤ 5% of executions |
| Baselines | no memory; raw trajectory retrieval; AWM-like workflow induction (LLM-induced); APC-like template + small-model adaptation; M1 |
| Success / failure | as in the hypothesis / false reuse > 5% or no call reduction vs APC-like |
| Compute | ≈ 10 GPU-hours [I] |
| Would invalidate | APC-like caching achieves the same calls and false-reuse rate (the verifier gating adds nothing) |
| Originality | **Low.** This is chunking with a verifier, an old idea. Its value is engineering plus the measured false-reuse rate. |
| Feasibility | **High**; partial support exists (procedure learning in the Orchestrator [V]) |

### M5 — Objective ledger with explicit success tests

| Field | Content |
|---|---|
| Closest research | BDI agents (Rao & Georgeff 1995); HTN planning; goal reasoning (Aha 2018, *AI Magazine*); Generative Agents' plans |
| Mechanism | Objectives are stored records with a success test (a verifier call), a supersession rule, and a checkpoint. On interruption, contradiction or model outage, the ledger, not a context window, is the source of truth. |
| Hypothesis | **H5:** with the ledger, objective completion after interruptions and outages is ≥ 20 pp higher than with context-window-only state, at equal model |
| Originality | **Low** (BDI, 1990s). Engineering contribution. |
| Feasibility | **High** (planner and checkpoint exist [V]) |

### M4 — Surprise (expectation violation) as an attention signal

Folded into M2 as a feature. As a stand-alone idea it is predictive processing and
monitoring, and offers no claimable novelty. **Originality: low.**

### 3.6 Rejected (renaming existing techniques)

| Idea | Why rejected |
|---|---|
| "Cognitive global workspace" for PinPoint | A shared blackboard plus priority queue is the blackboard architecture (1970s–80s) and LIDA/GWT. Calling the event bus a "workspace" adds a name, not a mechanism. |
| "Continuous consciousness" or "model-independent self" | Not measurable here. Behavioural continuity ≠ consciousness (Round 1 response §7, E02). |
| "Self-thinking idle loop" (idle thoughts, autonomous musing) | It is a timer that calls an LLM; it was also the source of the unsolicited rambling removed in Gate 1. |

---

## 4. Simulation environment assessment (`tests/simulation/`)

| Aspect | Current state [V] | Needed for research [P] |
|---|---|---|
| World | `FakeWorld` (478 lines): real files in a temp dir, real sockets and ports, fake processes and HTTP, 14 simulated tools, message providers | Keep. Add a seeded **task generator** with families and parameters, and a **SimClock** |
| Failure injection | ERROR, SILENT, TIMEOUT, PARTIAL, STALE, one-shot or repeated, per tool | Keep. Add **environment drift** (renamed dependency, changed port) and **contradiction** events |
| Agents | Deterministic `keyword_agent`, `messaging_agent`, `recording_agent` (106 lines) | Add `LLMStepAgent(ModelPort)` adapters for Ollama models, and a `ScriptedModel` for harness checks |
| Scenarios | 9 scenario groups (A–I: recovery, lies, strategy change, restart, stop and resume, permission escalation, crash restart), 60+ tests | Keep as regression; research tasks live in a separate `research/` package |
| Metrics | Assertions only | Structured per-episode logs: success, false-completion, model calls, tokens, latency, approvals, verifier outcomes |
| Ground truth | Implicit | The generator emits labels: "this event needs reasoning", "this task is complete", "this fact is true" |

**Verdict:** suitable as the base platform. It is deterministic, fast (the whole
suite runs in about 3 s), already exercises verification and recovery honestly, and
injects realistic failures. The gaps are a task generator, a clock, model adapters
and a metrics logger. That is a few hundred lines; see Gate 3 implementation approval (D5).

---

## 5. Experimental protocols (Deliverable 8)

Common to all experiments:

- **Harness:** `research/` package (not under `tests/`), FakeWorld-based, seeds fixed and
  recorded, every episode logged as JSONL with config hash and git commit.
- **Models:** 2–3 local open-weight ~7–8B Q4 models via Ollama, chosen by **E00**;
  `ScriptedModel` for harness validation. No cloud models unless CJ approves a budget.
- **Primary statistics:** paired comparisons per seed; 95% bootstrap CIs (10k
  resamples); report every arm, including failures; preregister the hypotheses in
  this document before running.
- **Security:** every run uses the Gate 0 boundary with a scripted approver that
  logs approvals. Nothing touches CJ's real files; all paths are under a temp
  `PINPOINT_HOME`.

### E00 — Model benchmark and harness validation (prerequisite)

- Measure each candidate model on: tool-call JSON validity (500 calls), schema
  adherence, a 30-task FakeWorld suite (success, false-completion), tokens/s, VRAM,
  and sustained-run throttling (§7.3 of the architecture doc).
- Validate the harness with `ScriptedModel`: the results must be exactly
  reproducible across two runs.
- Output: the model shortlist for E01–E04. **≈ 4 GPU-hours.**

### E01 — Selective cognition (tests H2; also M1/M4 contributions)

| Item | Specification |
|---|---|
| Arms | B1 always-LLM per event; B2 conventional event-driven (LLM on subscribed events only); B3 rule-based only; B5 APC-style plan cache; **H** hybrid (rules + routines + conformal escalation); B6 oracle router (upper bound) |
| Workload | 20 seeds × 200-event streams over a simulated day: file changes, process crashes, CJ requests (generated from templates), scheduled reminders, noise; 15–25% of events truly need reasoning (generator label) |
| Metrics | task success; false-completion rate; model calls; tokens; wall-clock latency per event; GPU-seconds; **unnecessary reasoning** (calls on events labelled "no reasoning needed"); **missed reasoning** (needed but not escalated); errors; approvals requested |
| Analysis | Primary: calls and success, H vs B1 and H vs B4/B5 (paired). Secondary: miss rate vs α |
| Pass | H2 criteria (§3, M2) |
| Compute | ≈ 20 GPU-hours [I] |

### E02 — Model-independent continuity (tests H3)

| Item | Specification |
|---|---|
| Arms | S0 no swap (A→A); S1 raw conversation history; S2 summary (DASH-like); S3 Letta-style memory blocks; S4 typed state (facts + plan) without quarantine; **S5 typed state with quarantine of MODEL_GENERATED content** (the Claude-proposed condition: verified facts and plans, not the previous model's reasoning) |
| Swap protocol | Swap at a random step between 30% and 70% of each task; all ordered pairs of the selected models plus self-pairs |
| Tasks | 40 multi-step FakeWorld tasks with injected failures, so a verified state and an assumed state actually differ |
| Metrics | knowledge retention (probe questions with ground truth); task continuity (completes the remaining steps); **false-completion rate** (primary); objective preservation (same objective id completed, not a substituted one); recovery after the swap; behavioural drift = Jensen–Shannon divergence of the action-type distribution vs S0 |
| Interpretation guard | Behavioural continuity is reported as such. It is **not** evidence of consciousness or of a persistent "self". |
| Compute | ≈ 36 GPU-hours full; ≈ 18 h pilot [I] |

### E03 — Learning through experience (tests H1)

| Item | Specification |
|---|---|
| Arms | no retained experience; trajectory retrieval (ExpeL-like); workflow induction (AWM-like); APC-like plan cache; **M1 verified routines** |
| Design | 8 task families × parameter variations. Train on 5 families (repeated exposures), test on (a) new parameters in seen families and (b) 3 **unseen families** for generalization, not memorization. Mid-test **drift injection** (dependency renamed, port changed) |
| Metrics | success; model calls; **false reuse** (a reused routine or plan executed and the verifier failed); time-to-recover after drift; generalization gap (seen vs unseen) |
| Compute | ≈ 10 GPU-hours [I] |

### E04 — Continuous operation (tests H5; integration)

| Item | Specification |
|---|---|
| Setup | SimClock compresses 7 simulated days into a few hours; one persistent kernel instance |
| Stressors | CJ interruptions (random, 3–8/day); contradictory information (e.g. "the meeting moved" followed by an old reminder); environment changes; **model unavailability windows** (0%, 20%, 50% of the time); restarts |
| Arms | context-window agent (v2-like); kernel without ledger; **kernel with ledger + provenance store** |
| Metrics | objective coherence (objectives completed / abandoned with reason / silently dropped; the last must be 0); state integrity (fact store consistent with ground truth); recovery time after a restart; resource use (calls/day, GPU-seconds/day); **authorization compliance** (0 consequential actions without approval, audited) |
| Compute | ≈ 15 GPU-hours [I] |

### Total compute

≈ 85 GPU-hours for the full programme on one RTX 5060 Laptop [I], about 10–12
overnight runs at ~8 h. Pilots first (≈ 30 h total), with go/no-go after each. No
paid services are needed.

---

## 6. Order of work and go/no-go

1. E00 (harness + model shortlist) → go if harness is reproducible and ≥ 2 models produce valid tool calls ≥ 95% of the time.
2. E02 pilot (strongest originality) and E01 pilot in parallel → go/no-go on the effect sizes.
3. Full E01/E02 only if pilots show effects in the predicted direction.
4. E03, E04 after the kernel skeleton (K1) exists.

Before any public claim: repeat the prior-art search for M2 and M3 (2026–27 papers),
and have the ChatGPT review challenge the distinctions in §3.
