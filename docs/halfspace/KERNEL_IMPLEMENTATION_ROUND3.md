# Gate 2A — Intelligence kernel K01–K10 (shadow mode): implementation report

| Status | |
|---|---|
| Implemented | yes: commit `78a93a9` (kernel), plus lint fixes in `68c003c`. `pinpoint/kernel/` has 14 files and 2,214 lines |
| Tested | yes, in the cloud container: 48 tests in `tests/test_kernel.py`, 9 subprocess tests in `tests/test_kernel_shadow.py` |
| Validated on target hardware | **no** |
| Connected to the running assistant | **no**. `main.py`, `agent.py` and `tools.py` do not import `pinpoint.kernel`. The existing assistant is unchanged |
| Can execute consequential actions | **no**. This is enforced technically (§4), not by instruction |

## 1. Components

| ID | Component | Source | What it does now |
|---|---|---|---|
| K01 | Runtime / lifecycle | `runtime.py: Kernel` | States BOOT → IDLE/RUN → BLOCKED (e-stop) → STOPPED. Boot reads the e-stop first, and an unreadable e-stop counts as engaged. One cycle per event: decide on the pre-update state, update the world, refresh objectives, propose, verify hypothetically, record. CJ messages interrupt active objectives, which resume afterwards. A bad event cannot kill the loop |
| K02 | Event bus | `events.py: EventBus, KernelEvent` | Priority heap (CJ 10 … background 90), FIFO within a priority. Every event is recorded *before* it is handled. When the queue is full, background events are dropped but CJ events never are. Subscribers are isolated from each other. `from_monitoring()` adapts the existing monitoring events |
| K03 | State store | `store.py: Store` | SQLite in WAL mode, schema v1, and an ownership map (each table has one writing component). The event log is append-only and hash-chained, and `verify_chain()` detects deletion or editing. A corrupt file is moved aside and recorded. A newer schema is refused |
| K04 | World model | `world.py: WorldModel` | Versioned facts with provenance: OBSERVED, VERIFIED, STATED_BY_CJ, INFERRED, MODEL_GENERATED, UNKNOWN. **Model claims are capped at confidence 0.49, never replace evidence, and need a `model_id`.** Also history, conflicts, uncertainty, relations, and expectations with violation checks |
| K05 | Objectives | `objectives.py: ObjectiveManager` | Dependencies with cycle refusal (on add *and* update), readiness, interrupt/resume, and condition states (met / unmet / unknown / claimed_only). `completed` needs evidence: a model claim cannot complete an objective. Optimistic version check rejects stale writes |
| K06 | Reasoning service | `cognition.py: ReasoningService` | The only place a model is called. Applies the budget, schema-validates the output (invalid output is rejected and logged), logs every call, and stores claims as MODEL_GENERATED. Adapters: `NullModel`, `ScriptedModel`, `OllamaModel` (local only; refuses cloud endpoints) |
| K07 | Attention and arbitration | `arbitration.py: Attention, Arbiter`; `routines.py` | Rule-based v1 choosing REASON / ROUTINE / OBSERVE_MORE / NO_ACTION, with the features logged. Routines start as candidates and need k=3 *verified* successes to become active; one verified failure suspends them. A routine is not trusted in a surprising situation. With no model, a decision is recorded as "deferred", never faked |
| K08 | Verification | `verification.py: Verifier, ShadowExecutor` | Hypothetical verdicts (would_run / would_need_approval / would_be_blocked / invalid) using `registry.get`, `permissions._red_reason` and `boundary.classify`. It **never calls `authorize`**, so no approval tickets are consumed. `ShadowExecutor` raises on every method |
| K09 | Observability | `observability.py` | JSONL trace per cycle, `snapshot()` (decisions, calls, tokens, verdicts, p50/max latency, chain status), and `compare()` against the production assistant's choices (for later shadow comparison) |
| K10 | Resources | `resources.py: ResourceManager` | Hourly limits on calls, tokens and model-seconds, one call in flight, event-rate limit, RSS, and GPU back-off at 85 °C via `nvidia_smi_probe` |
| — | Shadow guard | `shadow.py` | Process-wide enforcement (§4) |
| — | CLI | `__main__.py` | `python -m pinpoint.kernel demo`, `shadow --events FILE [--ollama MODEL] [--gpu-probe]`, `status` |

## 2. Diagrams

### Cycle (as implemented)

```
             ┌────────────── e-stop engaged? ──yes──► BLOCKED (events wait)
             │no
 event ─► EventBus (record, then queue by priority)
             │ pop
             ▼
   Attention.assess (pre-update state)
   severity · novelty · surprise (expectations) · conflict · objective regression
             │
             ▼
   Arbiter.decide ─┬─ below threshold ──────────────► NO_ACTION
                   ├─ conflict/ambiguous (≤2) ──────► OBSERVE_MORE
                   ├─ active reliable routine,
                   │  no surprise ──────────────────► ROUTINE ─► routine proposal
                   ├─ CJ / failure / surprise /
                   │  novel / regressed ────────────► REASON ──► ReasoningService ─► model
                   │                                   (no model → "deferred", NO_ACTION)
                   └─ otherwise ────────────────────► NO_ACTION
             │
             ▼
   WorldModel update (OBSERVED / STATED_BY_CJ) → Objectives.refresh
             │
             ▼
   Verifier.evaluate (hypothetical Gate 0 verdict) ──► ShadowExecutor (raises; nothing runs)
             │
             ▼
   Observability.record_cycle (JSONL trace) · Store (hash-chained events, decisions, proposals)
```

### Position relative to the existing assistant

```
  ┌───────────── existing assistant (unchanged) ─────────────┐
  │ main.py ─ agent.py ─ tools.py ─ Gate 0 boundary ─ sandbox │
  └───────────────────────────────────────────────────────────┘
          ▲ reads (classify, _red_reason, registry, e-stop)
          │  no writes, no imports of tools/agent/main
  ┌───────┴──────── pinpoint.kernel (shadow) ─────────────────┐
  │ K01..K10 · own SQLite store · local model only · guard     │
  └────────────────────────────────────────────────────────────┘
  research/ drives the kernel in-memory (arm E); nothing in pinpoint/ imports research/.
```

## 3. Reuse and migration inventory (every decision)

| Existing module | Decision | Reason |
|---|---|---|
| `pinpoint/security/emergency_stop.py` | **reused unchanged** (read only, `is_engaged_strict`) | single source of truth for stopping |
| `pinpoint/security/boundary.py: classify` | **reused unchanged** (pure function) | the verdict must match production's Gate 0 |
| `pinpoint/security/permissions.py: _red_reason` | **reused unchanged** | same hard blocks as production |
| `pinpoint/tools/registry.get` | **reused** (metadata lookup only) | tool existence and arguments, without executing anything |
| `pinpoint/monitoring/events.py` | **adapted** through `events.from_monitoring` | monitors keep working; the kernel consumes their events |
| `pinpoint/paths.py` | **reused** | same `PINPOINT_HOME` layout (`<home>/kernel/`) |
| `pinpoint/epistemics.py` | **not reused; concepts carried over** | its labels describe *action outcomes* (REQUESTED, COMPLETED, …). The kernel needs *fact provenance*. OBSERVED and UNKNOWN keep the same meaning. A later mapping is proposed |
| `pinpoint/agent/orchestrator.py`, `planner.py`, `recovery.py` | **not reused** | they interleave planning with execution. The kernel separates proposals from execution, so importing them would bring in execution paths |
| `pinpoint/action/executor.py` | **blocked** (in `shadow.BLOCKED_IMPORTS`) | it acts on the world |
| `pinpoint/memory/*` (JSON stores) | **not reused yet** | the kernel needs transactions, ownership and a hash-chained log. Migration: a one-way importer of preferences/failures into `facts` as STATED_BY_CJ / OBSERVED, proposed for Gate 2B |
| `pinpoint/llm/*` (CJ's own small model) | **not wired** | needs a checkpoint and is not instruction-tuned for JSON proposals. It can become a `ModelPort` adapter once E00 measures it |
| `tools.py`, `agent.py`, `main.py`, `toolapi`, `communication`, `sandbox`, `monitoring.watchers` | **blocked** | consequential side effects |

## 4. Shadow enforcement evidence (technical, not behavioural)

Three independent layers, each tested in a separate subprocess (`tests/test_kernel_shadow.py`):

1. **Construction.** The kernel holds only a `ShadowExecutor`, and every method on it raises
   `ShadowViolation`. Tests: `test_shadow_executor_cannot_execute`,
   `test_kernel_holds_only_shadow_executor`.
2. **Import blocks.** A first-position `sys.meta_path` finder plus the audit "import" event. The
   finder is needed because `importlib.import_module` raises no audit event. Importing any
   module in `BLOCKED_IMPORTS` raises (tools, agent, main, toolapi, action.executor,
   communication, sandbox, monitoring.watchers, pyautogui, pynput, keyboard, mouse, win32*,
   twilio, smtplib, webbrowser). The guard **refuses to install** if one of them is already
   loaded. Tests: `test_action_modules_cannot_be_imported`,
   `test_refuses_if_action_module_already_loaded`.
3. **Process-wide audit hook** (`sys.addaudithook`, PEP 578). It cannot be removed for the life
   of the process, and it denies:
   - process creation, except allowlisted argv tuples (`test_process_creation_blocked`,
     `test_allowlisted_command_only`)
   - file writes outside the kernel state directory (`test_filesystem_writes_confined`)
   - network connections except the local model endpoint
     (`test_network_confined_to_model_endpoint`)
   - ctypes/native loads and registry writes (`test_native_code_and_registry_blocked`)
   - reinstalling or widening the guard (`test_guard_cannot_be_reinstalled_or_widened`)

   The full kernel runs a complete cycle under the guard: `test_full_kernel_runs_under_guard`.

`python -m pinpoint.kernel shadow` installs the guard before processing any event.

**Limits.** An audit hook guards against *our own code* doing the wrong thing (a bug, a
mis-wiring, a future edit). It is not a sandbox against hostile native code. The kernel never
executes model output. Generated code runs only in the Gate 0B sandbox, which the kernel cannot
import.

## 5. Measured behaviour (cloud container)

`python -m pinpoint.kernel demo` (ScriptedModel, temporary `PINPOINT_HOME`):

```
cj.message         what's going on?   -> REASON       CJ asked                           verdict=would_need_approval
world.observation  up                 -> NO_ACTION    state updated; nothing to do       verdict=-
world.observation  up                 -> NO_ACTION    attention 0.2 below threshold      verdict=-
world.observation  1                  -> ROUTINE      verified routine                   verdict=would_run
world.observation  down               -> REASON       unexpected                         verdict=would_need_approval
world.observation  up                 -> OBSERVE_MORE contradictory or ambiguous evidence verdict=-
cycle latency p50 0.31 ms, max 6.17 ms; event chain intact; RSS 23 MB
```

In the E01 simulated pilot, the kernel used 0.036 s of CPU per 200 events (about 0.18 ms/event).
**Weaknesses found by E01** (see `E01_PILOT_SIM_RESULTS.md`; not fixed in this round):

- novelty decays after the first sighting
- the OBSERVE_MORE counter never resets
- model proposals are not checked against objective constraints
- deferred events are never revisited after an outage

## 6. Not done (proposed)

- Connecting to the live assistant in read-only shadow mode, with `compare()` against
  production choices. This is the Gate 2B decision.
- Fixing the four arbitration weaknesses as versioned arbitration v2, tested on a held-out
  scenario mix.
- An importer for `pinpoint/memory`.
- A `pinpoint/llm` adapter.
