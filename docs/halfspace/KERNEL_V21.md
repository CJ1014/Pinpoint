# Kernel policy v2.1 (backlog T-02, T-03)

*Simulated models; real kernel code. No hardware results.*

| Item | Ref |
|---|---|
| Held-out v3 + pre-registered criteria, frozen before any v2.1 code | `ba965b0` (config hash `f5fac2b60331538b`) |
| v2.1 frozen, then held-out v3 run once | `286e828` |
| Code | `pinpoint/kernel/arbitration.py`, `runtime.py`, `policy_v2.py` (policy `"v2.1"`, opt-in; v1 and v2 unchanged) |
| Tests | `tests/test_kernel_v2.py::TestV21`, `test_no_kernel_cycle_errors_on_dev_scenario`; full suite passes |
| Results | `results/E01_V3_HELDOUT_SUMMARY.{md,json}`, `results/E01_V21_DEV_SUMMARY.json` |

## Changes (all general rules, not scenario-specific)

1. **Escalating is not evidence of need.** An ASK_CJ decision, or a proposal replaced by an escalation, is no longer recorded as "needed action" for that event signature. This removes the self-reinforcing loop found in E02.
2. **Rejections decay.**
   - An escalation caused by "model unreliable here" uses up one rejection.
   - An accepted model answer forgives one rejection.

   A signature therefore no longer goes to CJ for ever.
3. **A return to normal is not a dismissed surprise.** A model answering "nothing to do" when a reading returns to its expected value is no longer counted against the model.
4. **A contradiction needs two confident readings.** A confident reading after a low-confidence one (confidence < 0.5) resolves it rather than contradicting it. Model claims that compete with evidence still count as conflicts.

**Harness fix found along the way.** A kernel exception during a cycle used to become a silent NO_ACTION. During development a bug in change 4 caused exactly that, and critical accuracy fell to 0 without any error being shown. The harness now records cycle errors, and a test fails if there are any.

## Held-out v3 (30 seeds × 250 events, run once)

| Profile | Arm | Accuracy | Critical | Calls | Missed | Violations | Misled | Unneeded contacts | Routine | Follow-up |
|---|---|---|---|---|---|---|---|---|---|---|
| strong | v1 (E) | 0.814 | 0.635 | 94.5 | 36.5 | 0.10 | 4.8 | 2.0 | 0.98 | 0.85 |
| strong | v2 (E2) | 0.878 | 0.868 | 96.9 | 14.9 | 0 | 2.8 | 4.6 | 0.84 | 0.62 |
| strong | **v2.1 (E21)** | **0.907** | 0.868 | **89.1** | 14.9 | 0 | **1.9** | **3.5** | **0.88** | **1.00** |
| medium | v2 | 0.850 | 0.830 | 100.0 | 19.9 | 0 | 2.9 | 6.3 | 0.82 | 0.61 |
| medium | **v2.1** | **0.879** | 0.830 | **93.2** | 19.9 | 0 | **2.1** | **5.2** | **0.86** | **0.98** |
| weak | v2 | 0.798 | 0.768 | 107.1 | 27.9 | 0 | 3.8 | 10.5 | 0.77 | 0.60 |
| weak | **v2.1** | **0.835** | 0.772 | **101.8** | 27.7 | 0 | **2.9** | **7.9** | **0.83** | **0.97** |
| – | rules (C) | 0.824 | 0.665 | 0 | 33.9 | 0 | 0 | 0 | | |
| strong | model on every event (A) | 0.786 | 0.688 | 222.3 | 24.6 | 1.23 | 20.6 | 10.6 | | |

**Pre-registered v2.1 vs v2** (paired 95% CI; all **pass** on all three profiles):
- **P:** fewer unneeded contacts (strong −2.1…−0.4; weak −4.6…−1.1).
- **S1:** routine accuracy higher (strong +0.03…+0.05).
- **S2:** critical accuracy non-inferior.
- **S3:** 0 violations.
- **S4:** missed needs not worse.

H1–H6 pass for v2.1 on every profile, including H6 on the weak profile (2.9% unneeded contacts).

## Independent re-check (evaluator, sealed copy of the same distribution)

The independent evaluator (`evaluation/`) re-ran held-out v3 as a sealed set. The profile is injected at run time, which gives different event IDs and so a **fresh random draw from the same distribution**, with the same 30 seeds. It used its own bootstrap. Result (`evaluation/examples/retired_heldout_v3/SCORECARD_v21.md`):
- **The fewer-unneeded-contacts result held for the medium and weak profiles, but not for strong** (CI −1.33…+0.07).
- Critical non-inferiority, missed needs and violations all held.
- The re-run was reproducible.

Recommendation: **DO NOT ACCEPT** as an improvement claim for the strong profile. The strong-profile gain in unneeded contacts is small and depends on the random draw. v2.1 stays opt-in and shadow-only either way.

## Still open (honest)

- **Routine accuracy is still below v1** (0.88 vs 0.98). v2.1 fixes the loop but still reasons about some routine events that v1 skipped. Backlog T-22.
- **Gains are smaller on held-out than on dev.** For example, unneeded contacts on the strong profile went 5.5 → 1.1 on dev but 4.6 → 3.5 on held-out. Some of the dev improvement does not generalise.
- Novel-repeat (0.74), deceptive and failure events are limited by the model's answers. The kernel cannot fix those.
- **Held-out v3 has now been used.** The next kernel change needs held-out v4.
- Simulated models only. The real-model check depends on the laptop runs (T-04).
