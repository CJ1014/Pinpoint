# PinPoint Intelligence Kernel — Architecture Proposal (Gate 2, design only)

**Halfspace Round 2 · Deliverables 4, 5 and 9**
Status: **proposal.** No kernel code has been written. Implementation needs CJ's approval.

Tags: **[V]** verified in repo · **[I]** inference · **[P]** proposal · **[H]** hypothesis to test.

---

## 1. Purpose and non-goals

The kernel is a **persistent process that owns PinPoint's state** and decides,
event by event, which mechanism handles each thing that happens. The options
are: do nothing, apply a rule, run a verified routine, or call a model.
Language models are replaceable components the kernel calls with a stated
purpose and budget. They do not own the state.

Non-goals for the first version: replacing the v2 assistant, vision or voice
redesign, multi-machine operation, training models, VR, robotics.

The governing requirements (Round 1 response §4) map to design elements below:

| Req | Requirement | Where it is met |
|---|---|---|
| A1 | State is available with models offline | §4 State Store (SQLite, no model dependency) |
| A2 | Routines run without inference | §5.4 Routine Engine |
| A3 | Reasoning requests have a purpose and budget | §5.6 Reasoning Service: `ReasoningRequest` |
| A4 | Model conclusions are distinguishable from facts | §4.2 provenance on every fact |
| A5 | Independent authorization for consequential actions | §5.8 Executor + Gate 0 boundary (already built) |
| A6 | Components testable and replaceable | §6 ports; every component has an in-memory fake |
| A7 | Experimental mechanisms isolated | §8 `pinpoint/kernel/experimental/` + feature flags off by default |
| A8 | v2 not retired before parity | §9 migration gates |

## 2. Shape

```
                ┌──────────────── pinpoint-kernel (one process) ─────────────────┐
 sources        │                                                                │
 ─────────      │  ┌──────────┐   ┌────────────┐   ┌───────────────┐             │
 CJ (CLI/voice)─┼─▶│ Event    │──▶│ Attention  │──▶│ Arbitration   │             │
 watchers ──────┼─▶│ Bus      │   │ (relevance,│   │ (which        │             │
 scheduler ─────┼─▶│ (append- │   │ surprise,  │   │  mechanism?)  │             │
 tool results ──┼─▶│  only)   │   │ objectives)│   └──────┬────────┘             │
                │  └────┬─────┘   └────────────┘          │                      │
                │       │ every event logged             ▼                       │
                │       ▼              ┌──────────┬──────────────┬────────────┐  │
                │  ┌──────────────┐    │ ignore / │ Routine      │ Reasoning  │  │
                │  │ State Store  │◀──▶│ rule     │ Engine       │ Service    │  │
                │  │ (SQLite):    │    │          │ (no model)   │ (models,   │  │
                │  │ events, facts│    └────┬─────┴──────┬───────┴─────┬──────┘  │
                │  │ +provenance, │         └────────────┼─────────────┘         │
                │  │ objectives,  │                      ▼ proposal              │
                │  │ routines,    │              ┌────────────────┐              │
                │  │ budgets      │◀─────────────│ Verifier       │              │
                │  └──────────────┘   outcomes   └───────┬────────┘              │
                │         ▲                              ▼                       │
                │         │                  ┌───────────────────────┐           │
                │         └──────────────────│ Executor + Boundary   │──▶ tools  │
                │                            │ (Gate 0, fail-closed) │           │
                │                            └───────────────────────┘           │
                │  Resource Manager (token/time/VRAM/thermal budgets) — consulted│
                │  by Arbitration and Reasoning Service                          │
                └────────────────────────────────────────────────────────────────┘
```

The cognitive cycle from the Round 1 response, mapped to the components:

| Step | Component |
|---|---|
| 1 Observe an authorized event | Event Bus |
| 2 Update state | State Store (event log + derived facts) |
| 3 Needs attention? | Attention |
| 4 Existing knowledge, objectives, routines | Arbitration queries State Store + Routine Engine |
| 5 Further reasoning needed? | Arbitration (escalation policy, research track R1) |
| 6 Select mechanism or model | Arbitration → Reasoning Service model selection |
| 7 Propose | Routine Engine or Reasoning Service |
| 8 Verify + authorize | Verifier (pre-checks), Boundary |
| 9 Execute | Executor |
| 10 Observe outcome, update | Verifier (post-checks) → State Store; routine statistics |

## 3. Lifecycle

| Phase | What happens |
|---|---|
| Boot | Open the State Store (WAL), replay unfinished objectives from checkpoints, read the emergency stop **before anything else**, start the Event Bus and watchers, probe models (the kernel runs with **zero** models available). |
| Run | Single-threaded cognitive loop over a priority queue of events; I/O (tools, models) runs in worker threads with deadlines. At most one model call in flight by default (VRAM). |
| Idle | Lower polling rates, consolidate memory with no model calls by default, flush checkpoints. |
| Interrupt | A CJ message pre-empts at the next step boundary. Emergency stop pre-empts **immediately**: the queue drains to "blocked" and in-flight tools are left honestly `UNVERIFIED`. |
| Shutdown | Checkpoint every active objective with its verified effects; close the store. |
| Crash recovery | On boot, any action logged as started but not finished is marked `UNVERIFIED` and **re-verified before the objective resumes** (existing `memory/checkpoint.py` behaviour [V]). |

## 4. State model

### 4.1 Store

One SQLite database (`<PINPOINT_HOME>/kernel/state.db`, WAL mode). Reasons: it is
in the standard library, transactional, survives crashes, is easy to inspect, and
is fast enough for one user. JSON files remain only for the security state
(permissions, emergency stop) so that the boundary has no dependency on the kernel.

| Table | Contents | Written by |
|---|---|---|
| `events` | append-only: id, time, source, type, payload, severity, causal parent | Event Bus |
| `facts` | subject, predicate, value, **provenance**, confidence, valid_from/valid_to, superseded_by, evidence_ref | Verifier, Reasoning Service (as `MODEL_GENERATED`), CJ |
| `objectives` | id, statement, origin (CJ / self / schedule), status, success test, priority, parent, deadline, last checkpoint | CJ, Objective Manager |
| `routines` | id, trigger pattern, steps (tool, params template), preconditions, success test, n_success, n_fail, status (candidate/active/suspended), provenance | Routine Engine |
| `reasoning_calls` | request id, purpose, model, tokens in/out, latency, outcome, budget | Reasoning Service |
| `actions` | mirror of `ActionResult` (tri-state) + authorization record id | Executor |

### 4.2 Provenance (requirement A4)

Every fact carries one of these labels:

| Label | Meaning | Can it trigger consequential action without re-check? |
|---|---|---|
| `OBSERVED` | read directly from a tool or sensor output | yes, within its validity window |
| `VERIFIED` | an independent check confirmed it (`action/verify.py` methods) | yes |
| `STATED_BY_CJ` | CJ said it | yes for preferences; facts about the world are re-checked if cheap |
| `INFERRED` | derived by a rule from OBSERVED/VERIFIED facts | yes if the rule is deterministic |
| `MODEL_GENERATED(model_id)` | a model asserted it | **no**: it must be verified or confirmed first |
| `UNKNOWN` | — | no |

This extends the existing `pinpoint/epistemics.py` labels (OBSERVED, INFERRED,
ASSUMED, UNKNOWN, FAILED) [V] rather than replacing them.

## 5. Components

Each component lists **reuse** from the existing code [V = file exists and is tested].

### 5.1 Event Bus
Normalizes inputs into `Event` records and appends them to `events`.
**Reuse:** `monitoring/events.py` (`Event`, `EventPipeline`, dedupe, severity) [V],
`monitoring/watchers.py` (port, process, file, http, command; command now
e-stop-aware) [V], `monitoring/scheduler.py` [V]. **New:** persistence to
SQLite, causal parent ids, and a CJ-message source.

### 5.2 Attention
Scores events on relevance to active objectives and on **surprise** (did the
world model predict this?). Low-score events are logged and absorbed with no
further work.
**Reuse:** `EventPipeline.decide()` relevance and subscription logic [V].
**New:** expectation table, e.g. "port 8080 should be up while objective X is
active". Surprise = an event that violates an expectation (R2, M4 in the research doc).

### 5.3 Arbitration (the selective-reasoning decision)
For each attended event it picks one of: `IGNORE`, `RULE`, `ROUTINE`, `REASON`,
`ASK_CJ`. Version 1 is **rule-based and fully logged**. Learned or conformal
policies are experimental (research track R1).
Inputs: routine coverage and track record, attention score, the authorization
category of the likely response, budget headroom, and model availability.
**New component.** This is the main research surface.

### 5.4 Routine Engine
Stores parameterized action sequences with preconditions and a success test.
A candidate routine is **promoted** only after k verified successes (default 3);
it is **suspended** on a verification failure. Execution makes **zero** model
calls. Every consequential step still passes through the boundary.
**Reuse:** procedure learning in `agent/orchestrator.py` ("successful run learns
a procedure") [V], `memory/store.py` procedural tier [V],
`memory/failures.py` post-mortems [V]. Prior art: Soar chunking, Voyager skill
library, Agent Workflow Memory, Agentic Plan Caching (see the research doc).

### 5.5 Objective Manager
Objectives are explicit records with success tests, not prose in a context window.
It handles decomposition, supersession, interruption and resumption.
**Reuse:** `agent/planner.py` (plans, typed tasks, done-criteria) [V],
`agent/intent.py` [V], `agent/recovery.py` (16 failure categories, 6 recovery
decisions) [V], `memory/checkpoint.py` [V].

### 5.6 Reasoning Service (model orchestration)
The only place models are called. Interface:

```python
@dataclass
class ReasoningRequest:
    purpose: str            # e.g. "plan objective 42", "diagnose failure 17"
    objective_id: str | None
    inputs: list[FactRef]   # explicit state slice, not the raw history
    output_schema: dict     # JSON schema the answer must satisfy
    budget: Budget          # max_tokens, max_seconds, max_calls, allow_cloud=False
    min_capability: str     # "small" | "medium" | "large"

class ModelPort(Protocol):
    def available(self) -> bool: ...
    def complete(self, req: ReasoningRequest) -> ModelAnswer: ...   # schema-validated
```

Adapters: Ollama (local, default), any OpenAI-compatible endpoint, Anthropic/other
cloud (**off by default**; enabling one is a CJ decision and costs money),
`ScriptedModel` (deterministic, for tests), `NullModel` (always unavailable).
Every answer is stored as `MODEL_GENERATED(model_id)`.
**Reuse:** the v3 Orchestrator's `step_fn` seam is exactly a `ModelPort` client
[V: `agent/orchestrator.py:78`]. `agent.chat_completion` routing (local / claude /
ollama) [V] informs the adapters. **New:** schema validation, budgets, logging.

### 5.7 Verifier
Pre-checks (preconditions, schema, sanity) and post-checks (effect verification).
**Reuse:** `action/verify.py` (7 checking methods plus `none` and `unverifiable`) [V], `tools/registry.py` (96 tools, 38
with real verification methods) [V], `action/result.py` tri-state [V].

### 5.8 Executor + Authorization Boundary
**Reuse unchanged:** `action/executor.py` + `security/boundary.py` (Gate 0) [V].
The kernel cannot bypass it, because the boundary lives in `pinpoint/security/`,
which the kernel may import but not write (RED-protected path).

### 5.9 Identity and behavioural continuity
**Reuse:** `pinpoint/persona.py` (fixed persona) [V], `agent/persona.py`
(user-facing text cleaning) [V]. Identity = persona + objective ledger + verified
facts + routines. It is explicitly **not** a claim of a model-independent "self"
(see research doc, R3).

### 5.10 Resource Manager
Budgets per hour and day for model calls, tokens and GPU-seconds; one model call
in flight; it refuses to load a model that does not fit free VRAM; it backs off
when the GPU is hot (from `nvidia-smi` temperature and power, if available).
**New**, small.

## 6. Ports, testability and replaceability (A6)

| Port | Production | Test double |
|---|---|---|
| `ModelPort` | Ollama / OpenAI-compatible / cloud | `ScriptedModel`, `NullModel` |
| `ToolPort` | `tools.dispatch` via Executor | `FakeWorld.dispatch` (`tests/simulation/world.py`) [V] |
| `Clock` | wall clock | `SimClock` (needed for long-horizon tests) |
| `StateStore` | SQLite file | SQLite `:memory:` |
| `ApprovalPort` | `main.py` code prompt / future UI | scripted approve or deny |

Every component is constructed with its ports injected. There are no module-level
singletons in new code, unlike `monitoring.monitor()` and `memory.store()` today.

## 7. Resource budget (Deliverable 9)

### 7.1 Hardware facts

| Item | Value | Status |
|---|---|---|
| GPU | RTX 5060 Laptop, 8151 MiB VRAM, 774 MiB in use at idle, 84 W power cap, driver 616.56 | [V-CJ] nvidia-smi pasted by CJ |
| Usable VRAM | ≈ 7.3 GB | [I] 8151 − idle − headroom |
| GPU arch | Blackwell sm_120 → PyTorch needs a CUDA ≥ 12.8 build; Ollama/llama.cpp ship their own CUDA | [V] PyTorch notes |
| CPU | Ryzen AI 7 350, 8C/16T; 50 TOPS NPU (not used: no mature runtime support for these models in Ollama) | [V] AMD spec |
| RAM | 32 GB DDR5-5600 (reviews), shared with Windows and CJ's apps | [V] reviews, [I] availability |
| GPU memory bandwidth | ≈ 384 GB/s (128-bit GDDR7) | [I] from the SKU; **measure** |

### 7.2 Budget (estimates; every [I] needs measurement on the laptop)

| Resource | Kernel without models | With one local 7–8B Q4 model |
|---|---|---|
| System RAM | ≤ 300 MB (Python + SQLite + watchers) [I] | + ≈ 1–2 GB host-side buffers [I] |
| VRAM | 0 | weights ≈ 4.5–5.0 GB (Q4_K_M) + KV cache ≈ 0.5–1.0 GB at 8k context (GQA models) [I] → ≈ 5.5–6 GB, fits in 7.3 GB with room for the desktop |
| Generation speed | — | ≈ 35–60 tokens/s for 7–8B Q4 [I]. Bandwidth bound: 384 GB/s ÷ ~4.8 GB ≈ 80 tok/s theoretical ceiling |
| Prompt processing | — | hundreds to thousands of tokens/s on GPU [I] |
| Typical reasoning call (1.5k in / 300 out) | — | ≈ 6–10 s [I] |
| 12–14B Q4 | — | ≈ 7.5–9 GB weights → partial CPU offload, likely 8–20 tok/s [I] |
| 70B | — | infeasible (≈ 39 GB Q4) [V arithmetic] |
| Disk | < 1 GB/year of state [I] | 5–10 GB per model file |
| Thermal | negligible | sustained generation at an 84 W cap will heat-soak a thin laptop; **selective inference directly reduces GPU duty cycle** — a practical reason for research track R1 [I] |

**PinPoint's RAM allowance:** assume **≤ 8 GB** of the 32 GB is available to
PinPoint plus the model's host side. Do not plan around all 32 GB.

### 7.3 Measurement protocol for CJ's laptop (no installs beyond Ollama models)

```powershell
# 1. Idle baseline
nvidia-smi --query-gpu=memory.used,memory.total,temperature.gpu,power.draw --format=csv
# 2. For each candidate model (examples; measured choice comes from Gate 3 E00):
ollama pull qwen2.5:7b-instruct-q4_K_M
ollama run qwen2.5:7b-instruct-q4_K_M --verbose "Write a 200-word plan to organise a desk."
#    → record "eval rate" (tokens/s) and "prompt eval rate"
nvidia-smi --query-gpu=memory.used,temperature.gpu,power.draw --format=csv -l 2   # in a second window
# 3. Sustained: run the same prompt 20 times back-to-back; record tokens/s of the first vs last run (throttling)
```

Candidate models to benchmark (open weights, ~7–8B, tool-calling capable): Qwen2.5-7B-Instruct,
Llama-3.1-8B-Instruct, Mistral-7B-Instruct v0.3, plus a ~3B model as the small tier.
Selection is by **measured** reasoning, tool-call validity, JSON-schema adherence,
latency and memory. Parameter count is not a selection criterion.

## 8. Isolation of experimental mechanisms (A7)

```
pinpoint/kernel/            stable: bus, store, arbitration v1 (rules), routines, reasoning service
pinpoint/kernel/experimental/   research mechanisms (conformal escalation, provenance-quarantine handoff, …)
```

- Experimental mechanisms load only behind explicit flags in `kernel.toml`,
  **off by default**, and never in the v2 assistant path.
- They cannot import `tools` directly. Actions go through the Executor.
- Generated code and generated routines live under `<PINPOINT_HOME>/output/`
  (the sandbox), never in the repository.

## 9. Component reuse and migration analysis (Deliverable 5)

### 9.1 Reuse table

| Existing module | Lines | Tests | Decision | Notes |
|---|---|---|---|---|
| `security/*` (boundary, permissions, approval, audit, e-stop) | 1,640 | 145 + existing | **Reuse as-is** | Already shared by v2 and the Executor |
| `action/executor.py`, `verify.py`, `result.py`, `capabilities.py` | 751 | yes | **Reuse** | Core of the "do" path |
| `tools/registry.py` | 425 | yes | **Reuse**, extend | Add schema for tool outputs; mark categories |
| `monitoring/events.py`, `watchers.py`, `scheduler.py` | 797 | yes | **Reuse**, add persistence | Remove module singletons in kernel use |
| `agent/planner.py`, `recovery.py`, `intent.py` | 1,284 | yes | **Reuse** | Planner becomes an Objective Manager helper |
| `agent/orchestrator.py` | 416 | yes | **Reuse as reference**, partly superseded | Its `step_fn` loop becomes Arbitration → Reasoning Service |
| `memory/store.py` (5-tier, keyword recall) | 344 | yes | **Wrap, then migrate** | Keyword overlap only, no embeddings [V]; facts move to SQLite with provenance |
| `memory/checkpoint.py`, `failures.py` | 627 | yes | **Reuse** | |
| `memory/preferences.py` | 260 | yes | **Reuse with change** | Stop creating blanket grants from chat (L10) |
| `communication/*` | 384 | yes | **Reuse** | Behind the boundary already |
| `epistemics.py` | — | yes | **Extend** | Add `VERIFIED`, `STATED_BY_CJ`, `MODEL_GENERATED(model)` |
| `agent/persona.py`, `pinpoint/persona.py` | — | yes | **Reuse** | |
| `pinpoint/llm/*` | 2,152 | yes | **Archived** | Not part of the kernel |
| Root `agent.py`, `tools.py`, `main.py` (v2) | ~9,000 | partial | **Keep running unchanged** until parity | Tools are reused through `tools.dispatch` |
| `goal_tree.py`, `reasoning_frames.py`, `verification.py`, `values.py`, `capability_map.py`, `agi_checkpoint.py`, `human_oversight.py`, `reality_check.py` (root) | — | none | **Evaluate later** | v2-era helpers; not needed for kernel v1 |

### 9.2 Migration gates (A8)

| Stage | Entry criterion | What runs |
|---|---|---|
| K0 | CJ approves this design | nothing new |
| K1 Kernel skeleton | K0 | `pinpoint-kernel` entry point: store, bus, rules-only arbitration, `NullModel`. Runs on FakeWorld only. |
| K2 Shadow mode | K1 tests green | Kernel observes real events alongside v2 and logs what it **would** do; takes no actions |
| K3 Assisted actions | Shadow log reviewed by CJ; agreement ≥ 90% on a labelled sample [P threshold] | Kernel acts on a whitelisted set of routines (all consequential steps still ask) |
| K4 Parity | Kernel ≥ v2 on the Gate 3 task suite (success, false-completion rate, approvals per task) over ≥ 2 weeks of use | CJ chooses the default entry point |
| K5 Retire v2 paths | CJ decision | v2 archived the same way as the GPT-2 work |

## 10. Open design questions for review

1. SQLite vs. a graph store (Zep/Graphiti-style) for facts. The proposal is SQLite
   with subject–predicate–value rows first; revisit if multi-hop queries dominate.
2. Should Arbitration v1 escalate to a model whenever no routine matches (simple,
   expensive) or only when the attention score crosses a threshold (cheaper,
   risks misses)? E01 is designed to answer this.
3. Embeddings for recall. They would add a model dependency to memory and break A1
   unless a tiny CPU embedder is used. The proposal is to defer this, keep keyword +
   structured queries, and measure the recall gap in E04.
