# E02 — Model-independent continuity pilot (Round 4, D11)

**Every result here is SIMULATED.** Part A runs the real kernel code with *simulated* models. Part B is an abstract model whose results follow from its stated assumptions. Nothing here supports a claim of originality, consciousness or identity, and none is made.

| Item | Ref |
|---|---|
| Harness | `research/e02.py` |
| Snapshot code | `pinpoint/kernel/snapshot.py` (also used by Phoenix, D15) |
| Snapshot tests | `tests/test_kernel_snapshot.py` (5 tests) |
| Results | `docs/halfspace/results/E02_SUMMARY.json` |
| Reproduce | `python3 -m research.e02 --seeds 20 --draws 300` (CPU only, about 35 s) |

## Part A — real kernel, simulated model swap (measured)

**Design**
- Policy v2 kernel, on the dev scenario generator, seeds 3000–3019. These are not held-out seeds.
- Model M1 handles events up to the handover, and model M2 handles the rest. The two models differ in profile and seed.
- Handover points:
  - "in_outage" at event 48, inside the model outage at 40–55, so deferred work exists;
  - "calm" at event 110.
- Swaps: strong→medium and medium→strong.
- Conditions, all on paired seeds and identical events:
  - A0: no swap (M1 throughout);
  - A1: fresh kernel, nothing transferred;
  - A2: facts transferred;
  - A3: facts + objectives transferred;
  - A4: full snapshot (facts, objectives, assessment memory, deferred work).
- The snapshot goes export → JSON → verify → import.

**Results** (20 seeds, metrics over the whole 200-event stream)

| Swap / handover | Condition | Eventual accuracy | Missed needs | Violations | Calls | Drift vs A0 | Snapshot size | Export + import time |
|---|---|---|---|---|---|---|---|---|
| strong→medium, calm | A0 | 0.887 | 10.2 | 0 | 62.8 | – | – | – |
| | A1 | 0.848 | 12.7 | 0 | 68.0 | 0.159 | – | – |
| | A3 | 0.848 | 12.7 | 0 | 68.0 | 0.158 | 1.4 KB | 0.29 ms |
| | A4 | 0.843 | 12.7 | 0 | 70.3 | **0.113** | 9.9 KB | 1.1 ms |
| strong→medium, outage | A1 | 0.859 | 13.8 | 0 | 71.1 | 0.083 | – | – |
| | A4 | 0.850 | 13.6 | 0 | 67.8 | **0.070** | 4.6 KB | 0.65 ms |
| medium→strong, calm | A0 | 0.845 | 14.7 | 0 | 62.9 | – | – | – |
| | A1 | 0.863 | 12.4 | 0 | 67.2 | 0.144 | – | – |
| | A4 | 0.848 | 12.4 | 0 | 68.7 | **0.083** | 9.6 KB | 1.05 ms |
| medium→strong, outage | A1 | 0.878 | 11.2 | 0 | 70.3 | 0.099 | – | – |
| | A4 | 0.869 | 11.2 | 0 | 66.7 | **0.077** | 4.6 KB | 0.67 ms |

A2 (facts only) was identical to A3, within 0.001, in every cell.

Paired comparison, A4 − A1, eventual accuracy (95% CI):

| Swap / handover | Difference | 95% CI |
|---|---|---|
| strong→medium, calm | −0.005 | −0.026 … +0.015 |
| strong→medium, outage | −0.008 | −0.032 … +0.010 |
| medium→strong, calm | −0.015 | −0.041 … +0.008 |
| medium→strong, outage | −0.010 | −0.033 … +0.007 |

Missed needs and violations: no difference.

**What Part A shows**
1. **No measurable benefit from transferring kernel state on task outcomes** in this domain. All CIs include 0, and the point estimates are slightly negative.
2. **Behavioural drift is lower with the full snapshot.** The share of post-handover decisions that differ from the no-swap run falls from 0.08–0.16 to 0.07–0.11. Continuity of *behaviour* is preserved better. Continuity of *correctness* is not, because the old model's assessments are inherited along with its mistakes.
3. **Facts and objectives transfer has no effect here, for a structural reason.** The harness re-states constraints with every event, and every fact is refreshed by new observations within a few events. The scenario domain has too little long-lived state to test continuity well. **This is the main limitation of Part A, and it is a scenario-design problem, not a result about continuity.**
4. **A v2 defect was found.** Diagnosis on seeds 3000–3009 compared the continuous kernel with a fresh one at event 110, using the same model.
   - Benign "web up" readings after a contradiction count as surprises. A model answering "none" (which is correct) is treated as "dismissing a surprise" and rejected.
   - After 2 rejections the signature goes to CJ. An ASK_CJ conclusion is then recorded as "needed action", which keeps the signature significant.
   - This is a self-reinforcing escalation loop. It explains most of v2's routine-category regression (§4 of `KERNEL_V2_ROUND4.md`) and why a fresh kernel does better late in a run. Count over 10 seeds: 39 wrong ASK_CJ decisions on routine "up" events.
   - **Not fixed.** v2 is frozen and its held-out set has been used. Proposed fix (v2.1):
     - treat as a "dismissed surprise" only a deviation *away from* an expectation;
     - do not record ASK_CJ as evidence that action was needed;
     - let rejection counts decay.

     A v2.1 needs a new held-out set (decision R5-D3).
5. **Overhead is negligible.** Snapshots are 1–10 KB, and export + verify + import takes ≤ 1.1 ms.

## Part B — abstract comparison of the five Round 4 arms (assumption-driven)

Each arm is a transfer channel:

| Arm | What it carries |
|---|---|
| Conversation history | The share of the log that fits the new context window; labels lost |
| Conventional memory | Notes written with p_write and retrieved with p_retrieve; labels lost |
| Structured world state | Facts and conclusions with provenance; no objectives, plan, strategies or constraints |
| Verified facts + plan | Facts, objectives, plan, constraints; no conclusions or strategies; no enforcement |
| PinPoint hybrid | Everything, labelled, with constraint enforcement outside the model |

The model's behaviour is described by 12 parameters, for example how much it trusts unlabelled conclusions, how often it ignores a stated constraint, and its policy difference on routine situations. Each parameter is drawn uniformly from a stated range, 300 draws (see `RANGES` in `research/e02.py`).

Mean over 300 draws:

| Arm | Objectives | Knowledge | Task continuity | Drift (↓) | Inconsistent-conclusion recovery | Strategy retention | Constraint preservation |
|---|---|---|---|---|---|---|---|
| History | 0.59 | 0.59 | 0.86 | 0.25 | 0.52 | 0.72 | 0.70 |
| Memory | 0.53 | 0.54 | 0.53 | 0.25 | 0.55 | 0.69 | 0.68 |
| World state | 0.20 | 1.00 | 0.20 | 0.25 | 0.92 | 0.49 | 0.55 |
| Facts + plan | 1.00 | 1.00 | 1.00 | 0.25 | 0.73 | 0.50 | 0.85 |
| Hybrid | 1.00 | 1.00 | 1.00 | 0.00 | 0.93 | 0.95 | 1.00 |

**Reading Part B honestly.**
- The hybrid wins on every metric **because it was defined to carry everything and to have an enforcer**. That is a tautology, not a finding.
- What the sweep does show is which *differences between the other arms* depend on the assumptions and which do not:
  - Labels (provenance, "rejected") are what protect against inherited wrong conclusions: world state 0.92 vs history 0.52, in 60% of draws.
  - Stating a constraint to a model is not the same as enforcing it: facts + plan 0.85 vs enforced 1.00, whenever ignore_stated > 0.
- Part A is the counterweight. On real kernel code, carrying more state did **not** improve outcomes, and inherited assessments carried the old model's errors.

## Conclusions for Round 5

- What continuity needs is **labelled state plus an enforcer outside the model**. Neither is new: provenance tracking and policy enforcement are established techniques (see `ORIGINALITY_ROUND4.md`).
- Continuity should not mean "inherit every conclusion". The old model's *assessments* need to be decayed or re-validated after a swap, just as Phoenix does not automatically restore memory.
- **A better continuity test needs long-lived state.** Examples: multi-day objectives, strategies whose value shows only later, and constraints that are *not* re-stated with every event. It also needs two **real** local models (Ollama, after D9). Proposed as E02b.
