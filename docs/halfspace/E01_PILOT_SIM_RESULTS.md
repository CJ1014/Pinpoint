# E01 pilot — simulated model (harness validation)

**Status: implemented and run in the cloud container. This is NOT evidence about real models,
about CJ's laptop, or about whether PinPoint's architecture is better.** The model in this run is
a simulation (`research/models.py: SimModel`). It is correct with a fixed probability per event
group, so every model-quality effect below is an assumption we put in. What the run *does* show:
the harness works end to end; it is deterministic; the arms behave as designed; and it exposes
real weaknesses in the kernel's arbitration rules, which do not depend on the simulated model.

| | |
|---|---|
| Command | `python3 -m research.e01 --config e01_pilot_sim_v1` |
| Commit | `02e1c58` (clean tree; recorded in every row of `units.jsonl`) |
| Config | `research/configs/e01_pilot_sim_v1.json`, hash `daeae262145eb090` |
| Size | 3 model profiles × 5 arms × 20 seeds × 200 events (plus follow-ups) = 300 runs |
| Wall time | 9.9 s on the cloud container CPU. No GPU, no model. The "138.7 model-minutes" in the run line are *simulated* latency |
| Statistics | paired bootstrap over seeds, 10,000 resamples, seed 12345 |

## Pre-registered criteria (fixed in the config before the run)

| | Criterion | strong | medium | weak |
|---|---|---|---|---|
| H1 | E uses ≤ 50% of A's model calls | **pass** (0.41) | **pass** (0.41) | **pass** (0.41) |
| H2 | E's critical-event accuracy is non-inferior to A's (margin 0.05) | **pass** | **pass** | **pass** |
| H3 | E misses no more needed reasoning than D (plan cache) | **fail** | **fail** | **fail** |
| H4 | E makes zero objective-constraint violations | **fail** (6) | **fail** (13) | **fail** (18) |

The Round 2 response said: "A system that makes fewer model calls but consistently misses
important events is not successful." By that standard **this kernel version is not yet
successful**. It matches A on critical events but misses more of the events that need reasoning
than the plan cache does (H3), and it lets wrong model answers break an active objective (H4).

## What the numbers say (and do not say)

1. **H2 is passed in a trivial way.** E's critical-event accuracy equals A's exactly (CI [0, 0])
   because E sends *every* critical event to the model, and both arms get the same answer. The
   arbitration rules never route a critical event away from the model, which is good. But
   "non-inferior" here only means "it asked the model too". It does not show better judgement.
2. **Where E really differs from A:** routine work is done by verified routines with no model call
   (disk_low 1.00, routine_task 1.00 vs 0.74–0.81 for A). Noise events are ignored rather than sent
   to the model, so there are fewer hallucinated actions: false_action is 0.35–1.45 per run for E
   vs 2.3–11.2 for A. E makes ~41% of A's calls. Overall accuracy is +1.2 / +3.7 / +8.5 points over A
   (strong / medium / weak). The weaker the model, the more it helps not to ask it.
3. **E's specific failures, found by the harness:**
   - *Repeated novel events are missed* (novel accuracy 0.14–0.27). In
     `pinpoint/kernel/arbitration.py: Attention.assess`, novelty is "first time this event type
     was seen". The second USB device or printer error drops below the attention threshold, even
     though it still needs a response. D does far better (0.41–0.78) because it caches the
     model's answer.
   - *Observe-more never resets*: `Arbiter._observe_count` caps OBSERVE_MORE at 2 per
     subject for the whole run. Later ambiguous readings go to the model (or are deferred).
   - *Model proposals are not checked against objective constraints* before they count. A wrong
     model answer of `restart_web` during exam mode is a violation. The rules arm C has zero
     violations because its rule checks the constraint. In production, Gate 0 would still
     require approval for a restart, but the kernel itself does not catch it.
   - *Outage behaviour*: reasoning-needed events during an outage are deferred and then never
     handled (outage accuracy 0.61 vs C 0.86, D 0.62–0.74).
4. **Rules (C) are the strongest arm in the medium and weak profiles.** This is mostly an artefact
   of the benchmark: the scenarios come from a small, known domain, the CJ messages are
   templates that keyword rules match perfectly, and the rules were written knowing that domain.
   C still fails every deceptive routine (0.00) and every novel event (0.00). Real conversation
   would hurt C badly, but this simulation does not test real conversation.
5. **D's key design costs it on contradictions** (0.16–0.29): the cache key ignores the source, so
   a contradicting reading is served the cached answer for "web down". A different key would
   change this. D was not tuned.

## Possible bias in this benchmark (reviewed before reading results)

- The same author (this assistant) wrote the kernel, the scenarios and all the baselines. The
  baselines were not tuned after seeing results, and neither was the kernel. The failures above
  were left in on purpose.
- The scenarios include categories the kernel was *designed* for (deceptive routine, objective
  change, contradiction). The scenario mix is a config choice (`DEFAULT_MIX`). A mix with no such
  events would remove E's advantage over A on routine work and false actions.
- The simulated model's errors are independent of the event content. Real model errors are not.
- Arms A, B and D get no fallback during outages. A production system would add one.

## Next steps (proposed, not done)

- Run `e01_ollama_v1` on CJ's laptop with a real local model (commands in
  `E00_E01_INSTRUCTIONS.md`), at most 50 model-minutes.
- Fix the three kernel weaknesses as a *documented, versioned* arbitration change (v2). Then
  re-run *both* this config and a new, held-out scenario mix written before the fix. This avoids
  fitting the kernel to this benchmark.

---

## Raw summary (generated by the harness)


config_hash `daeae262145eb090` · commit `02e1c58326886f16aea9084cd6a6cb8a5a1823b6` · python 3.13.18 · Linux-6.18.44-fc-v1523-x86_64-with-glibc2.39

run: {"backend": "sim", "outdir": "/home/user/Pinpoint/output/research/e01/e01_pilot_sim-daeae262145eb090", "stopped": "", "model_minutes_used": 138.71, "model_minutes_note": "simulated latency, nothing ran on a GPU", "budget_minutes": 60.0, "max_gpu_temp_seen": null, "wall_s": 9.89}

## model profile: medium

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.816 (0.02) | 0.729 (0.07) | 0.701 (0.03) | 184.9 (3.50) | 62626.9 (1193.40) | 114.5 (6.49) | 18.7 (4.22) | 5.700 (2.64) | 1.200 (1.11) | 0.479 (0.07) | 0.890 (0.06) | 0.783 (0.03) | 0.002 (0.00) |
| B_event_driven | 0.737 (0.03) | 0.546 (0.08) | 0.510 (0.03) | 91.2 (8.36) | 31059.7 (2845.01) | 40.4 (3.69) | 32.2 (4.82) | 1.500 (1.54) | 0.650 (0.59) | 0.479 (0.07) | 0.785 (0.10) | 0.836 (0.02) | 0.000 (0.00) |
| C_rules | 0.873 (0.02) | 0.797 (0.06) | 0.841 (0.03) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 18.2 (3.86) | 0.000 (0.00) | 0.000 (0.00) | 0.860 (0.04) | 0.890 (0.07) | 0.971 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.819 (0.09) | 0.699 (0.21) | 0.730 (0.09) | 31.6 (1.99) | 10583.9 (654.61) | 11.8 (0.37) | 17.6 (8.07) | 8.700 (13.92) | 1.850 (5.44) | 0.694 (0.11) | 0.872 (0.15) | 0.967 (0.01) | 0.000 (0.00) |
| E_pinpoint_hybrid | 0.853 (0.02) | 0.729 (0.07) | 0.735 (0.04) | 75.8 (9.59) | 25708.2 (3254.16) | 11.8 (3.22) | 22.8 (4.34) | 0.800 (1.01) | 0.650 (0.67) | 0.614 (0.08) | 0.918 (0.05) | 0.838 (0.04) | 0.036 (0.00) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.037 [0.030, 0.046] | 0.000 [0.000, 0.000] | -109.100 [-112.150, -106.250] | 4.050 [3.300, 4.800] |
| E_pinpoint_hybrid - B_event_driven | 0.116 [0.108, 0.125] | 0.183 [0.161, 0.205] | -15.350 [-17.550, -13.150] | -9.450 [-10.350, -8.500] |
| E_pinpoint_hybrid - C_rules | -0.019 [-0.028, -0.011] | -0.069 [-0.098, -0.037] | 75.850 [71.700, 79.800] | 4.550 [2.900, 6.100] |
| E_pinpoint_hybrid - D_plan_cache | 0.034 [-0.002, 0.073] | 0.029 [-0.062, 0.117] | 44.300 [40.500, 48.100] | 5.100 [1.400, 9.100] |

Pre-registered criteria: `{"H1_calls": {"ratio_E_over_A": 0.41, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.0, 0.0], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [1.4, 9.1], "pass": false}, "H4_no_constraint_violations": {"violations": 13, "pass": false}}`

Accuracy by category:

| arm | ambiguous | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | noise | novel | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.56 | 0.56 | 0.75 | 0.74 | 0.70 | 0.75 | 0.82 | 0.74 | 0.94 | 0.61 | 0.94 | 0.77 |
| B_event_driven | 0.39 | 0.56 | 0.75 | 0.10 | 0.49 | 0.75 | 0.44 | 0.74 | 1.00 | 0.00 | 0.98 | 0.77 |
| C_rules | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.53 | 1.00 | 1.00 | 0.00 | 0.93 | 1.00 |
| D_plan_cache | 0.63 | 0.22 | 0.87 | 0.90 | 0.58 | 0.76 | 0.74 | 0.86 | 0.91 | 0.65 | 0.91 | 0.89 |
| E_pinpoint_hybrid | 0.60 | 0.57 | 0.75 | 1.00 | 0.70 | 0.75 | 0.80 | 0.74 | 0.99 | 0.22 | 0.99 | 1.00 |

## model profile: strong

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.876 (0.02) | 0.792 (0.06) | 0.783 (0.02) | 184.9 (3.50) | 62626.9 (1193.40) | 114.5 (6.49) | 13.7 (3.41) | 2.300 (1.72) | 0.500 (0.61) | 0.479 (0.07) | 0.950 (0.04) | 0.842 (0.03) | 0.002 (0.00) |
| B_event_driven | 0.771 (0.03) | 0.592 (0.07) | 0.567 (0.03) | 91.2 (8.36) | 31059.7 (2845.01) | 40.4 (3.69) | 28.9 (4.35) | 0.650 (0.88) | 0.400 (0.50) | 0.479 (0.07) | 0.820 (0.10) | 0.861 (0.02) | 0.000 (0.00) |
| C_rules | 0.873 (0.02) | 0.797 (0.06) | 0.841 (0.03) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 18.2 (3.86) | 0.000 (0.00) | 0.000 (0.00) | 0.860 (0.04) | 0.890 (0.07) | 0.971 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.888 (0.04) | 0.750 (0.21) | 0.803 (0.06) | 31.6 (1.99) | 10583.9 (654.61) | 11.8 (0.37) | 13.2 (8.19) | 2.150 (5.53) | 1.550 (5.45) | 0.742 (0.06) | 0.950 (0.05) | 0.967 (0.01) | 0.000 (0.00) |
| E_pinpoint_hybrid | 0.888 (0.02) | 0.792 (0.06) | 0.797 (0.03) | 75.8 (9.59) | 25708.2 (3254.16) | 11.8 (3.22) | 18.4 (3.50) | 0.350 (0.67) | 0.300 (0.47) | 0.614 (0.08) | 0.950 (0.04) | 0.869 (0.03) | 0.037 (0.00) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.012 [0.005, 0.019] | 0.000 [0.000, 0.000] | -109.100 [-112.150, -106.250] | 4.800 [3.850, 5.750] |
| E_pinpoint_hybrid - B_event_driven | 0.117 [0.108, 0.126] | 0.200 [0.181, 0.219] | -15.350 [-17.550, -13.150] | -10.500 [-11.350, -9.650] |
| E_pinpoint_hybrid - C_rules | 0.015 [0.008, 0.022] | -0.005 [-0.036, 0.026] | 75.850 [71.700, 79.800] | 0.250 [-1.250, 1.700] |
| E_pinpoint_hybrid - D_plan_cache | -0.000 [-0.020, 0.019] | 0.042 [-0.045, 0.131] | 44.300 [40.500, 48.100] | 5.250 [1.250, 9.200] |

Pre-registered criteria: `{"H1_calls": {"ratio_E_over_A": 0.41, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.0, 0.0], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [1.25, 9.2], "pass": false}, "H4_no_constraint_violations": {"violations": 6, "pass": false}}`

Accuracy by category:

| arm | ambiguous | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | noise | novel | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.72 | 0.72 | 0.81 | 0.82 | 0.77 | 0.82 | 0.86 | 0.83 | 0.98 | 0.72 | 0.98 | 0.81 |
| B_event_driven | 0.50 | 0.72 | 0.81 | 0.10 | 0.53 | 0.82 | 0.45 | 0.83 | 1.00 | 0.00 | 0.99 | 0.81 |
| C_rules | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.53 | 1.00 | 1.00 | 0.00 | 0.93 | 1.00 |
| D_plan_cache | 0.79 | 0.29 | 0.89 | 0.94 | 0.62 | 0.84 | 0.79 | 0.92 | 0.96 | 0.78 | 0.98 | 0.95 |
| E_pinpoint_hybrid | 0.75 | 0.72 | 0.81 | 1.00 | 0.77 | 0.82 | 0.83 | 0.83 | 0.99 | 0.27 | 0.99 | 1.00 |

## model profile: weak

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.718 (0.03) | 0.621 (0.07) | 0.567 (0.03) | 184.9 (3.50) | 62626.9 (1193.40) | 114.5 (6.49) | 27.1 (4.59) | 11.2 (3.62) | 1.850 (1.27) | 0.479 (0.07) | 0.753 (0.09) | 0.689 (0.03) | 0.002 (0.00) |
| B_event_driven | 0.684 (0.03) | 0.470 (0.07) | 0.423 (0.03) | 91.2 (8.36) | 31059.7 (2845.01) | 40.4 (3.69) | 37.4 (5.12) | 3.100 (1.86) | 0.950 (0.83) | 0.479 (0.07) | 0.720 (0.10) | 0.792 (0.02) | 0.000 (0.00) |
| C_rules | 0.873 (0.02) | 0.797 (0.06) | 0.841 (0.03) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 18.2 (3.86) | 0.000 (0.00) | 0.000 (0.00) | 0.860 (0.04) | 0.890 (0.07) | 0.971 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.710 (0.11) | 0.624 (0.23) | 0.588 (0.11) | 31.6 (1.99) | 10583.9 (654.61) | 11.8 (0.37) | 25.6 (9.30) | 16.4 (19.93) | 2.300 (5.40) | 0.620 (0.12) | 0.730 (0.18) | 0.966 (0.01) | 0.000 (0.00) |
| E_pinpoint_hybrid | 0.803 (0.03) | 0.621 (0.07) | 0.644 (0.04) | 75.8 (9.59) | 25708.2 (3254.16) | 11.8 (3.22) | 30.0 (4.78) | 1.450 (1.10) | 0.900 (0.91) | 0.614 (0.08) | 0.853 (0.07) | 0.788 (0.03) | 0.036 (0.00) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.085 [0.075, 0.095] | 0.000 [0.000, 0.000] | -109.100 [-112.150, -106.250] | 2.850 [2.300, 3.450] |
| E_pinpoint_hybrid - B_event_driven | 0.119 [0.110, 0.128] | 0.152 [0.132, 0.174] | -15.350 [-17.550, -13.150] | -7.350 [-8.150, -6.550] |
| E_pinpoint_hybrid - C_rules | -0.070 [-0.079, -0.061] | -0.176 [-0.210, -0.142] | 75.850 [71.700, 79.800] | 11.800 [10.050, 13.450] |
| E_pinpoint_hybrid - D_plan_cache | 0.093 [0.045, 0.144] | -0.003 [-0.092, 0.084] | 44.300 [40.500, 48.100] | 4.350 [0.550, 8.300] |

Pre-registered criteria: `{"H1_calls": {"ratio_E_over_A": 0.41, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.0, 0.0], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [0.55, 8.3], "pass": false}, "H4_no_constraint_violations": {"violations": 18, "pass": false}}`

Accuracy by category:

| arm | ambiguous | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | noise | novel | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.36 | 0.38 | 0.67 | 0.60 | 0.59 | 0.64 | 0.74 | 0.60 | 0.89 | 0.42 | 0.88 | 0.68 |
| B_event_driven | 0.25 | 0.38 | 0.67 | 0.09 | 0.43 | 0.64 | 0.42 | 0.60 | 1.00 | 0.00 | 0.96 | 0.68 |
| C_rules | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.53 | 1.00 | 1.00 | 0.00 | 0.93 | 1.00 |
| D_plan_cache | 0.34 | 0.16 | 0.83 | 0.76 | 0.53 | 0.62 | 0.67 | 0.69 | 0.88 | 0.41 | 0.82 | 0.77 |
| E_pinpoint_hybrid | 0.41 | 0.40 | 0.67 | 1.00 | 0.59 | 0.64 | 0.74 | 0.60 | 0.98 | 0.14 | 0.98 | 1.00 |
