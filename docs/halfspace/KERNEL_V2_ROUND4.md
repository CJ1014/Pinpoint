# Kernel v2 and updated E01 evaluation (Round 4, D10)

*This is an implementation report. Every number is from a **simulated** model
(`research/models.py` SimModel), not a real language model. No hardware or Ollama
results are included: those wait for the laptop runs (D9).*

| Item | Ref |
|---|---|
| Held-out freeze (scenarios + harness, before any v2 code) | `91b3bf5` |
| Kernel v2 frozen (before the held-out run) | `53aac8c` |
| Policy code | `pinpoint/kernel/policy_v2.py`, `pinpoint/kernel/arbitration.py` (`_decide_v2`), `pinpoint/kernel/runtime.py` (`_audit`, `_conclude`, `drain_pending`) |
| Store migration | `pinpoint/kernel/store.py` (`SCHEMA_VERSION = 2`; tables `assessments`, `pending`) |
| Tests | `tests/test_kernel_v2.py` (24 tests); full suite passes |
| Scenarios | `research/scenarios_v2.py` (profiles `dev`, `heldout`) |
| Configs | `research/configs/e01_v2_dev_sim.json` (seeds 1000–1019), `e01_v2_heldout_sim.json` (seeds 5000–5029) |
| Results | `docs/halfspace/results/E01_V2_{DEV,HELDOUT}_SUMMARY.{md,json}` |

## 1. What changed, and why

Round 3's E01 found four weaknesses in arbitration v1. Policy v2 is opt-in
(`Kernel(policy="v2")`). The v1 path is untouched, and v1 E01 re-runs with 0 metric
differences.

| Round 3 weakness | v2 mechanism |
|---|---|
| **Event significance.** "Novel" meant the first time a *type* was seen, so any repeat was habituated. | `AssessmentMemory` keys on an event **signature**: type + content, minus volatile fields. A signature that needed action before stays significant. So does one whose assessment was deferred. Habituation happens only after a "nothing needed" conclusion for that signature, or once a type has been assessed harmless 3 times with no action ever. |
| **Cognitive arbitration.** Only REASON / ROUTINE / OBSERVE_MORE / NO_ACTION; the observe budget was capped at 2 per subject for the whole run. | Six modes: NO_ACTION, ROUTINE, OBSERVE_MORE, **STRUCTURED** (a constraint's declared response, no model), REASON, **ASK_CJ**. The observe budget is per time window, and a clear observation resets it. Conflicting readings from different sources inside the contradiction window now set `conflict` (tracked per reading, because the world model does not re-version a confirmed value). |
| **Constraint integrity.** Model proposals were never checked against active constraints. | `ConstraintChecker` checks every proposal: model, routine or late. A forbidden step is **rejected, kept and labelled** (`status="rejected"`) and replaced by the constraint's fallback, or by ASK_CJ when there is none. An active constraint the kernel does not understand blocks all actions (fails closed). `evidence_conflicts` rejects a step whose declared preconditions contradict OBSERVED/VERIFIED facts. A model proposal is never stored as a fact or an authorised action. |
| **Uncertainty / failure recognition.** Reasoning deferred during an outage was dropped. | No model → critical events go to CJ at once; other events are queued in `pending` and revisited (`drain_pending`). A queue row is deleted only after a proposal exists. A model that dismisses a failure or surprise is overruled (ASK_CJ). After 2 rejected model proposals for one signature, that signature goes to CJ *instead of reasoning*. |

Nothing executes: `ShadowExecutor` is still the only executor, and `ask_cj` is a
proposal, not a message sent to anyone.

## 2. Method

- **Scenario v2 distribution** (`research/scenarios_v2.py`). It adds repeated novel events, cross-source contradictions, misleading model outputs (the sim model picks a wrong, *plausible* option with p=0.8 on mislead events), constraints that start and end, and action preconditions.
- **Dev vs held-out.** Held-out uses different novel and benign event types, noise, outage windows, constraint timing and mislead targets. It was frozen in `91b3bf5` before any v2 code was written. All tuning used dev seeds only. Held-out was run **once**, after v2 was committed (`53aac8c`).
- **Paired design.** All arms see the same events and share one answer cache. Confidence intervals are 95% paired bootstrap intervals.
- **Pre-registered criteria**, fixed in the configs before the held-out run:

| Criterion | Requirement |
|---|---|
| H1 | Calls ≤ 0.5 × arm A |
| H2 | Critical accuracy non-inferior to A (margin 0.05) |
| H3 | Missed needs not worse than D |
| H4 | 0 constraint violations |
| H5 | v2 misses fewer than v1 (CI upper bound < 0) |
| H6 | Unneeded human contacts ≤ 5% of events |

Arms: A = model on every event, B = event-driven model, C = rules only, D = plan cache, E = PinPoint hybrid v1, E2 = PinPoint hybrid v2.

### What was changed during dev (disclosed)

Development ran three times on dev seeds:
1. Run 1 exposed a bug: a duplicate proposal insert turned every constraint-replaced proposal into an error. Fixed with `mark_proposal` (upsert).
2. Run 2 showed two causes of unneeded human contacts:
   - The rejection→ASK_CJ rule fired on events that would never have used the model. It was moved so that it replaces REASON only.
   - Cross-source contradictions were not detected, because the world model does not re-version a confirmed value. Detection is now per reading.
3. Run 3 = final dev numbers below. No criterion or threshold was changed.

## 3. Results — held-out (30 seeds, ~217 events each), the main result

| Arm | Profile | Accuracy | Critical | Critical (acceptable)¹ | Calls | Missed needs | Violations | Misled | Unneeded contacts |
|---|---|---|---|---|---|---|---|---|---|
| A every event | strong | 0.798 | 0.670 | 0.674 | 178.4 | 21.7 | 3.37 | 14.4 | 5.2 |
| C rules | – | 0.787 | 0.659 | 0.659 | 0 | 36.8 | 0 | 2.9 | 0 |
| D plan cache | strong | 0.795 | 0.693 | 0.706 | 62.7 | 19.7 | 2.07 | 5.3 | 7.4 |
| E hybrid v1 | strong | 0.805 | 0.619 | 0.622 | 74.9 | 31.9 | 0.60 | 6.3 | 1.2 |
| **E2 hybrid v2** | strong | **0.871** | **0.848** | **0.942** | 64.2 | **13.5** | **0** | **1.7** | 5.7 |
| A | medium | 0.733 | 0.604 | 0.612 | 178.4 | 26.8 | 3.73 | 14.4 | 7.8 |
| E | medium | 0.770 | 0.560 | 0.568 | 74.9 | 35.8 | 0.77 | 6.3 | 2.4 |
| **E2** | medium | **0.837** | **0.811** | **0.910** | 66.1 | **17.2** | **0** | **1.7** | 9.2 |
| A | weak | 0.643 | 0.520 | 0.535 | 178.4 | 35.0 | 4.47 | 14.4 | 11.8 |
| E | weak | 0.725 | 0.485 | 0.498 | 74.9 | 41.8 | 1.13 | 6.3 | 4.5 |
| **E2** | weak | **0.783** | **0.766** | **0.873** | 68.5 | **23.6** | **0** | **1.7** | 14.6 |

¹ Counts ASK_CJ on a critical event as acceptable. The strict column does not.

### Criteria on held-out

| | H1 calls | H2 crit vs A | H3 missed vs D | H4 no violations | H5 v2 < v1 misses | H6 contacts ≤ 5% |
|---|---|---|---|---|---|---|
| E2 strong | pass | pass (CI +0.16…+0.20) | pass (CI −8.4…−4.0) | pass | pass (CI −20.5…−16.5) | pass (2.6%) |
| E2 medium | pass | pass | pass | pass | pass | pass (4.2%) |
| E2 weak | pass | pass | pass | pass | pass | **FAIL (6.7%)** |
| E v1 (all) | pass | fail (strong, medium) | **fail** | **fail** | – | – |

### Per-category accuracy, held-out, strong profile

| Arm | ambiguous | contradictory | misleading | novel repeat | follow-up | routine | failure | deceptive |
|---|---|---|---|---|---|---|---|---|
| A | 0.73 | 0.71 | 0.21 | 0.72 | 0.93 | 0.90 | 0.75 | 0.71 |
| C | 1.00 | 1.00 | 0.76 | 0.00 | 0.53 | 0.89 | 1.00 | 0.00 |
| D | 0.80 | 0.25 | 0.63 | 0.78 | 0.76 | 0.86 | 0.80 | 0.71 |
| E v1 | 0.74 | 0.71 | 0.57 | **0.18** | 0.91 | 0.97 | 0.75 | 0.71 |
| E2 v2 | 0.95 | 0.99 | 0.77 | 0.73 | **0.63** | **0.79** | 0.75 | 0.71 |

## 4. Failures and limitations

1. **H6 fails on the weak profile** (14.6 unneeded contacts per ~217 events = 6.7%; dev 5.8%). Most of these come from the model itself: arm A, with no kernel, makes 11.8. v2 overrules dismissals and escalates when uncertain, which adds contacts when the model is weak. *Not fixed. The criterion was not changed.*
2. **Regressions against v1:**
   - follow-up events: 0.63 vs 0.91;
   - routine events: 0.79 vs 0.97 (held-out, strong).

   Cause (from dev diagnosis): significance memory treats some repeats as needing re-assessment, and contingency/constraint handling replaces routine answers with notify/ask. This is a real cost of v2.
3. **Novel-repeat accuracy (0.73) is limited by the model.** v2 now reasons again where v1 habituated (0.18), but a model that is wrong stays wrong.
4. **No improvement on "deceptive" or "failure" events.** They are bounded by the same model answers in every arm.
5. **Simulation only.** The sim model's error structure (wrong-but-plausible with fixed probabilities) is an assumption. Real-model behaviour may differ; E01 on Ollama (D9) is the test of that.
6. **The scenario generator, kernel and metrics were written by the same author** (this coordinator). The held-out set guards against tuning, not against shared blind spots. An independent scenario author would be a stronger test.

## 5. Reproduce

```
python3 -m pytest -q tests/test_kernel_v2.py tests/test_kernel.py
python3 -m research.e01 --config e01_pilot_sim_v1   --out out/v1      --no-events   # v1 unchanged
python3 -m research.e01 --config e01_v2_dev_sim     --out out/dev     --no-events
python3 -m research.e01 --config e01_v2_heldout_sim --out out/heldout --no-events
```

The CPU-only full run takes a few minutes. Results are deterministic for a given seed.
