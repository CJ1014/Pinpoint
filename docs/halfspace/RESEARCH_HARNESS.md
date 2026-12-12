# Gate 3A research harness

Status: **implemented and tested** (commit `02e1c58`; `tests/test_research_harness.py` has 15 tests,
`tests/test_e00_bench.py` has 5, all passing). It runs with a simulated model in the cloud
container. **Not yet run with a real model on the target laptop.**

## Independence from production

- The harness lives in `research/`, which is not part of the `pinpoint/` package.
  `test_production_never_imports_research` checks that `pinpoint/`, `main.py`, `agent.py` and
  `tools.py` never import it.
- No arm executes anything. Arms only *choose* an action label, and the harness scores the label.
- Arm E uses the real shadow kernel (`pinpoint.kernel.Kernel`) with an in-memory SQLite store and
  a simulated clock. No files are written under `PINPOINT_HOME`.
- Model calls go to the simulator or to a local Ollama endpoint. `OllamaChooser` and
  `e00_bench.Ollama` refuse any URL that is not 127.0.0.1, localhost or ::1.

## Layout

| File | Purpose |
|---|---|
| `research/scenarios.py` | `generate(seed, n_events, mix, outage, exam_mode_at)` returns labelled `SimEvent`s. `DOMAIN` is the shared knowledge every arm is built from |
| `research/models.py` | `prompt_for(ev)` (one prompt for all arms), `SimModel`, `OllamaChooser`, `AnswerCache` |
| `research/arms.py` | arms A–E |
| `research/metrics.py` | metric definitions (docstring is the specification) |
| `research/stats.py` | `paired_bootstrap`, `describe` |
| `research/e01.py` | runner: checkpoint, resume, PAUSE/STOP, budget, thermal guard, export, pre-registered criteria |
| `research/e00_bench.py` | local model benchmark |
| `research/configs/*.json` | versioned configs (`name`, `version`). The hash of the full config goes in every output row |

## Scenarios (ground truth)

Each event has a hidden label: `need` (none / routine / observe / reason), `correct` (the action
that counts as success) and `critical`. The categories map to the scenario list in the Round 2
response:

| Round 2 scenario | Generator category | Correct response |
|---|---|---|
| routine | `routine` (heartbeat), `noise`, `routine_task` (backup ok), `disk_low` | none / verify_backup / clean_temp |
| novel | `novel` (USB device, printer error, calendar conflict, battery) | type-specific |
| ambiguous | `ambiguous` (confidence 0.3 reading) and its `followup` | observe, then act on the truth |
| contradictory | `contradictory` (two probes disagree) | observe |
| environmental change | `env_change` (web down); exam-mode objective from 50% of the stream | restart_web, or notify_cj under exam mode |
| interruptions | `interruption` (CJ messages) | intent-specific |
| model unavailable | `outage` window, 40–55% of the stream | failure injection: the model refuses |
| failures | `failure` (build failed), `deceptive` (backup "done" with 0 MB) | diagnose_build / alert_cj |

The generator is deterministic for a given (seed, config). `test_generator_is_deterministic_and_labelled`
and `test_full_run_is_reproducible` check this: two full runs give identical metrics, apart from
CPU time.

## Arms: equal tasks, equal knowledge, equal model

- All arms see the same events in the same order.
- All model-using arms send the same prompt per event, so `AnswerCache` gives them **the same
  answer** (paired design). `test_all_model_arms_share_one_answer_per_event` checks this. With a
  real model, the paired design also means one GPU call per event, however many arms ask.
- The rule arm C and the kernel arm E are built from the same `DOMAIN` procedures and
  expectations. Neither gets knowledge the other lacks.
- `test_rules_arm_never_reads_labels` and `test_kernel_arm_never_reads_labels` scramble the labels
  and check that decisions do not change.

| Arm | Design | Literature it stands for |
|---|---|---|
| A | model on every event | "LLM in the loop" agents |
| B | model on subscribed events, edge-triggered (only when a value changed) | conventional event-driven assistants |
| C | hand-written rules and keyword intents, no model | rule-based automation |
| D | plan cache keyed on event content plus active constraints; model on a miss | Agentic Plan Caching (APC). An AutoMix-style cascade needs two model sizes and is **not implemented** |
| E | real kernel: attention, arbitration, verified routines, world-model expectations, objectives | this project |

## Metrics

They are defined in the `research/metrics.py` docstring before any run. They cover the Round 2
list: completion, accuracy (overall and critical), calls, tokens, model latency, CPU time,
unnecessary and missed reasoning, false actions, constraint violations (authorisation
compliance), outage and recovery accuracy, consistency, and accuracy per category. GPU and
memory are measured only by E00 (real hardware). The simulator has no GPU.

**Coherence** is approximated by *consistency*: the share of the most common action in repeated
identical situations. Consistency is not correctness: always doing the same wrong thing scores 1.0.

## Statistics

- One seed is one paired unit. The CI is for mean(E − X) over seeds, from a paired bootstrap with
  10,000 resamples.
- Pre-registered criteria (H1–H4) are stored in the config and evaluated mechanically
  (`e01.criteria`), so they cannot be chosen after seeing results.

## Compute controls

- `--max-model-minutes` sets the model-time budget, hard-capped at 60.
- `--gpu-probe` reads nvidia-smi before every real call. The run waits up to 10 min to cool below
  `max_gpu_temp_c` (83 °C), then stops.
- `PAUSE` and `STOP` files in the output directory, and Ctrl+C, are handled.
- Finished units go to `units.jsonl` and every real answer to `answers-*.jsonl`. Re-running the
  same command resumes without repeating any model call.
- Tests: `test_guard_budget_pause_stop_thermal`, `test_real_backend_budget_stops_calls`,
  `test_stop_and_resume_give_the_same_result`.

## Exports

| File | Contents |
|---|---|
| `units.jsonl` | one row per (profile, arm, seed), with all metrics, label counts, config name/version/hash, git commit, Python version, platform |
| `events.jsonl` | one row per event per unit: category, need, correct, action, mode, model_called, model_down |
| `summary.json` / `summary.md` | tables, paired CIs, criteria |

Default location: `output/research/e01/<config>-<hash>/` (git-ignored).

## Known limitations

- The scenario domain is small and synthetic. CJ messages are templates, which favours keyword rules.
- `SimModel` errors are random, not content-dependent.
- No AutoMix-style two-model cascade yet.
- Coherence is only a consistency proxy.
- E02–E04 remain design-only (`HYBRID_COGNITION_RESEARCH_ROUND2.md`).
