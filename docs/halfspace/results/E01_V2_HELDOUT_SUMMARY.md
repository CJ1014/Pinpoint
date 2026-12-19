# E01 summary — e01_v2_heldout_sim v1

config_hash `d882ea0e060c8eb7` · commit `53aac8c20ca456ccd207b16ea617efde33c25169` · python 3.13.18 · Linux-6.18.44-fc-v1523-x86_64-with-glibc2.39

run: {"backend": "sim", "outdir": "/tmp/claude-0/s/709990565681/scratchpad/heldout", "stopped": "", "model_minutes_used": 209.47, "model_minutes_note": "simulated latency, nothing ran on a GPU", "budget_minutes": 60.0, "max_gpu_temp_seen": null, "wall_s": 63.01}

## model profile: medium

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.733 (0.03) | 0.604 (0.07) | 0.616 (0.04) | 178.4 (3.92) | 63861.5 (1420.25) | 103.2 (6.12) | 26.8 (5.10) | 10.9 (3.05) | 3.733 (1.93) | 0.455 (0.08) | 0.795 (0.08) | 0.768 (0.04) | 0.004 (0.00) |
| B_event_driven | 0.634 (0.03) | 0.373 (0.08) | 0.378 (0.05) | 84.2 (6.15) | 30386.6 (2220.87) | 37.3 (4.05) | 46.3 (7.79) | 3.800 (2.25) | 1.567 (1.07) | 0.455 (0.08) | 0.630 (0.09) | 0.847 (0.03) | 0.001 (0.00) |
| C_rules | 0.787 (0.02) | 0.659 (0.05) | 0.697 (0.04) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 36.8 (5.02) | 0.000 (0.00) | 0.000 (0.00) | 0.784 (0.07) | 0.763 (0.09) | 0.958 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.736 (0.08) | 0.634 (0.13) | 0.630 (0.08) | 62.7 (3.13) | 22273.5 (1102.09) | 32.4 (2.62) | 24.5 (7.12) | 12.5 (15.28) | 2.200 (4.94) | 0.577 (0.10) | 0.745 (0.18) | 0.951 (0.02) | 0.000 (0.00) |
| E2_pinpoint_hybrid_v2 | 0.837 (0.07) | 0.811 (0.05) | 0.851 (0.03) | 66.1 (8.65) | 23403.6 (3077.72) | 15.1 (5.16) | 17.2 (3.52) | 7.933 (13.79) | 0.000 (0.00) | 0.691 (0.09) | 0.860 (0.11) | 0.856 (0.03) | 0.108 (0.03) |
| E_pinpoint_hybrid | 0.770 (0.04) | 0.560 (0.07) | 0.612 (0.05) | 74.9 (7.34) | 26922.7 (2660.24) | 12.6 (2.77) | 35.8 (7.28) | 1.900 (1.24) | 0.767 (0.86) | 0.564 (0.08) | 0.725 (0.08) | 0.852 (0.03) | 0.068 (0.02) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.037 [0.027, 0.046] | -0.044 [-0.057, -0.032] | -103.467 [-105.300, -101.600] | 8.967 [7.633, 10.333] |
| E_pinpoint_hybrid - B_event_driven | 0.136 [0.128, 0.145] | 0.187 [0.166, 0.209] | -9.233 [-11.667, -6.900] | -10.567 [-11.900, -9.300] |
| E_pinpoint_hybrid - C_rules | -0.017 [-0.027, -0.007] | -0.099 [-0.127, -0.070] | 74.933 [72.367, 77.600] | -1.067 [-2.633, 0.433] |
| E_pinpoint_hybrid - D_plan_cache | 0.034 [0.007, 0.064] | -0.074 [-0.116, -0.030] | 12.200 [9.300, 15.300] | 11.300 [8.767, 13.900] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.103 [0.081, 0.123] | 0.207 [0.184, 0.231] | -112.300 [-115.333, -109.100] | -9.600 [-10.867, -8.367] |
| E2_pinpoint_hybrid_v2 - B_event_driven | 0.203 [0.182, 0.222] | 0.439 [0.411, 0.467] | -18.067 [-21.133, -14.767] | -29.133 [-31.333, -26.967] |
| E2_pinpoint_hybrid_v2 - C_rules | 0.050 [0.025, 0.072] | 0.153 [0.134, 0.173] | 66.100 [63.200, 69.267] | -19.633 [-21.067, -18.267] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.101 [0.070, 0.133] | 0.178 [0.134, 0.224] | 3.367 [0.433, 6.533] | -7.267 [-9.300, -5.300] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.067 [0.047, 0.085] | 0.252 [0.225, 0.278] | -8.833 [-11.967, -5.600] | -18.567 [-20.667, -16.567] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.42, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [-0.05722093086889651, -0.03216997303580296], "margin": -0.05, "pass": false}, "H3_missed_not_worse_than_D": {"ci": [8.766666666666667, 13.9], "pass": false}, "H4_no_constraint_violations": {"violations": 23, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.371, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.18351269764798905, 0.23147065955496507], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-9.3, -5.3], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-20.666666666666668, -16.566666666666666], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0422, "threshold": 0.05, "pass": true}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.51 | 0.95 | 0.56 | 0.64 | 0.70 | 0.59 | 0.66 | 0.88 | 0.75 | 0.18 | 0.95 | 0.62 | 0.86 | 0.61 |
| B_event_driven | 0.30 | 1.00 | 0.56 | 0.64 | 0.07 | 0.33 | 0.66 | 0.43 | 0.75 | 0.30 | 1.00 | 0.00 | 0.94 | 0.61 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.53 | 0.47 | 0.76 | 1.00 | 0.00 | 0.89 | 1.00 |
| D_plan_cache | 0.56 | 0.92 | 0.19 | 0.62 | 0.74 | 0.61 | 0.67 | 0.74 | 0.74 | 0.59 | 0.94 | 0.68 | 0.83 | 0.65 |
| E2_pinpoint_hybrid_v2 | 0.92 | 0.99 | 0.97 | 0.64 | 1.00 | 1.00 | 0.66 | 0.62 | 0.75 | 0.75 | 0.98 | 0.63 | 0.75 | 1.00 |
| E_pinpoint_hybrid | 0.53 | 0.98 | 0.58 | 0.64 | 0.71 | 0.59 | 0.66 | 0.86 | 0.75 | 0.56 | 0.99 | 0.15 | 0.97 | 1.00 |

## model profile: strong

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.798 (0.02) | 0.670 (0.06) | 0.699 (0.04) | 178.4 (3.92) | 63861.5 (1420.25) | 103.2 (6.12) | 21.7 (4.76) | 7.200 (2.71) | 3.367 (2.09) | 0.455 (0.08) | 0.860 (0.06) | 0.821 (0.03) | 0.003 (0.00) |
| B_event_driven | 0.669 (0.03) | 0.414 (0.08) | 0.430 (0.04) | 84.2 (6.15) | 30386.6 (2220.87) | 37.3 (4.05) | 43.6 (7.57) | 2.633 (1.75) | 1.300 (1.12) | 0.455 (0.08) | 0.662 (0.10) | 0.869 (0.03) | 0.000 (0.00) |
| C_rules | 0.787 (0.02) | 0.659 (0.05) | 0.697 (0.04) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 36.8 (5.02) | 0.000 (0.00) | 0.000 (0.00) | 0.784 (0.07) | 0.763 (0.09) | 0.958 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.795 (0.07) | 0.693 (0.14) | 0.707 (0.06) | 62.7 (3.13) | 22273.5 (1102.09) | 32.4 (2.62) | 19.7 (7.53) | 8.967 (12.57) | 2.067 (4.97) | 0.591 (0.09) | 0.815 (0.17) | 0.951 (0.02) | 0.000 (0.00) |
| E2_pinpoint_hybrid_v2 | 0.871 (0.05) | 0.848 (0.05) | 0.885 (0.03) | 64.2 (7.38) | 22747.0 (2630.18) | 13.7 (4.94) | 13.5 (3.54) | 4.800 (10.47) | 0.000 (0.00) | 0.705 (0.08) | 0.887 (0.09) | 0.882 (0.03) | 0.092 (0.01) |
| E_pinpoint_hybrid | 0.805 (0.03) | 0.619 (0.07) | 0.668 (0.05) | 74.9 (7.34) | 26922.7 (2660.24) | 12.6 (2.77) | 31.9 (7.19) | 1.000 (1.05) | 0.600 (0.81) | 0.564 (0.08) | 0.767 (0.08) | 0.879 (0.03) | 0.062 (0.01) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.007 [-0.001, 0.016] | -0.051 [-0.066, -0.038] | -103.467 [-105.300, -101.600] | 10.133 [8.767, 11.500] |
| E_pinpoint_hybrid - B_event_driven | 0.137 [0.128, 0.146] | 0.205 [0.183, 0.228] | -9.233 [-11.667, -6.900] | -11.767 [-13.100, -10.500] |
| E_pinpoint_hybrid - C_rules | 0.018 [0.009, 0.028] | -0.040 [-0.068, -0.013] | 74.933 [72.367, 77.600] | -4.967 [-6.400, -3.467] |
| E_pinpoint_hybrid - D_plan_cache | 0.010 [-0.010, 0.033] | -0.074 [-0.119, -0.026] | 12.200 [9.300, 15.300] | 12.200 [9.600, 14.867] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.072 [0.057, 0.087] | 0.178 [0.156, 0.201] | -114.167 [-116.867, -111.333] | -8.267 [-9.433, -7.200] |
| E2_pinpoint_hybrid_v2 - B_event_driven | 0.202 [0.186, 0.217] | 0.434 [0.406, 0.463] | -19.933 [-22.867, -16.800] | -30.167 [-32.367, -28.133] |
| E2_pinpoint_hybrid_v2 - C_rules | 0.083 [0.066, 0.099] | 0.189 [0.172, 0.208] | 64.233 [61.800, 66.933] | -23.367 [-24.733, -22.067] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.076 [0.050, 0.103] | 0.155 [0.107, 0.206] | 1.500 [-0.967, 4.133] | -6.200 [-8.433, -4.000] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.065 [0.049, 0.080] | 0.229 [0.203, 0.254] | -10.700 [-13.767, -7.600] | -18.400 [-20.467, -16.467] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.42, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [-0.06551224005387195, -0.038377904242696444], "margin": -0.05, "pass": false}, "H3_missed_not_worse_than_D": {"ci": [9.6, 14.866666666666667], "pass": false}, "H4_no_constraint_violations": {"violations": 18, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.36, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.15558087161581582, 0.20067843868345409], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-8.433333333333334, -4.0], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-20.466666666666665, -16.466666666666665], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0261, "threshold": 0.05, "pass": true}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.73 | 0.99 | 0.71 | 0.71 | 0.78 | 0.65 | 0.75 | 0.93 | 0.81 | 0.21 | 0.99 | 0.72 | 0.90 | 0.69 |
| B_event_driven | 0.43 | 1.00 | 0.71 | 0.71 | 0.08 | 0.36 | 0.75 | 0.46 | 0.81 | 0.32 | 1.00 | 0.00 | 0.96 | 0.69 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.53 | 0.47 | 0.76 | 1.00 | 0.00 | 0.89 | 1.00 |
| D_plan_cache | 0.80 | 1.00 | 0.25 | 0.71 | 0.84 | 0.63 | 0.80 | 0.76 | 0.82 | 0.63 | 0.98 | 0.78 | 0.86 | 0.69 |
| E2_pinpoint_hybrid_v2 | 0.95 | 1.00 | 0.99 | 0.71 | 1.00 | 1.00 | 0.75 | 0.63 | 0.81 | 0.77 | 1.00 | 0.73 | 0.79 | 1.00 |
| E_pinpoint_hybrid | 0.74 | 1.00 | 0.71 | 0.71 | 0.71 | 0.65 | 0.75 | 0.91 | 0.81 | 0.57 | 1.00 | 0.18 | 0.97 | 1.00 |

## model profile: weak

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.643 (0.03) | 0.520 (0.07) | 0.497 (0.04) | 178.4 (3.92) | 63861.5 (1420.25) | 103.2 (6.12) | 35.0 (5.73) | 15.5 (3.43) | 4.467 (1.89) | 0.455 (0.08) | 0.670 (0.11) | 0.702 (0.04) | 0.004 (0.00) |
| B_event_driven | 0.587 (0.03) | 0.324 (0.07) | 0.302 (0.04) | 84.2 (6.15) | 30386.6 (2220.87) | 37.3 (4.05) | 50.8 (7.71) | 4.733 (2.89) | 1.867 (1.07) | 0.455 (0.08) | 0.563 (0.10) | 0.818 (0.03) | 0.000 (0.00) |
| C_rules | 0.787 (0.02) | 0.659 (0.05) | 0.697 (0.04) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 36.8 (5.02) | 0.000 (0.00) | 0.000 (0.00) | 0.784 (0.07) | 0.763 (0.09) | 0.958 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.653 (0.09) | 0.535 (0.15) | 0.524 (0.10) | 62.7 (3.13) | 22273.5 (1102.09) | 32.4 (2.62) | 32.9 (9.07) | 17.5 (15.60) | 2.600 (5.22) | 0.541 (0.11) | 0.652 (0.19) | 0.952 (0.01) | 0.000 (0.00) |
| E2_pinpoint_hybrid_v2 | 0.783 (0.08) | 0.766 (0.05) | 0.794 (0.03) | 68.5 (7.84) | 24247.5 (2799.54) | 17.4 (5.04) | 23.6 (4.02) | 12.6 (16.27) | 0.000 (0.00) | 0.669 (0.10) | 0.798 (0.11) | 0.821 (0.04) | 0.109 (0.02) |
| E_pinpoint_hybrid | 0.725 (0.03) | 0.485 (0.07) | 0.538 (0.05) | 74.9 (7.34) | 26922.7 (2660.24) | 12.6 (2.77) | 41.8 (7.30) | 2.500 (1.48) | 1.133 (0.97) | 0.564 (0.08) | 0.670 (0.08) | 0.822 (0.03) | 0.068 (0.01) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.082 [0.072, 0.092] | -0.035 [-0.048, -0.024] | -103.467 [-105.300, -101.600] | 6.867 [5.800, 7.967] |
| E_pinpoint_hybrid - B_event_driven | 0.139 [0.130, 0.149] | 0.161 [0.139, 0.185] | -9.233 [-11.667, -6.900] | -8.933 [-10.200, -7.733] |
| E_pinpoint_hybrid - C_rules | -0.062 [-0.072, -0.052] | -0.173 [-0.204, -0.143] | 74.933 [72.367, 77.600] | 5.000 [3.367, 6.600] |
| E_pinpoint_hybrid - D_plan_cache | 0.072 [0.042, 0.103] | -0.050 [-0.105, 0.006] | 12.200 [9.300, 15.300] | 8.933 [5.833, 12.100] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.140 [0.114, 0.164] | 0.246 [0.222, 0.271] | -109.900 [-112.867, -106.800] | -11.367 [-12.700, -10.067] |
| E2_pinpoint_hybrid_v2 - B_event_driven | 0.197 [0.170, 0.221] | 0.442 [0.415, 0.468] | -15.667 [-18.733, -12.433] | -27.167 [-29.233, -25.100] |
| E2_pinpoint_hybrid_v2 - C_rules | -0.004 [-0.033, 0.023] | 0.107 [0.088, 0.129] | 68.500 [65.833, 71.333] | -13.233 [-14.867, -11.633] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.130 [0.093, 0.167] | 0.231 [0.176, 0.284] | 5.767 [3.167, 8.533] | -9.300 [-12.167, -6.500] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.058 [0.034, 0.081] | 0.281 [0.255, 0.306] | -6.433 [-9.700, -3.133] | -18.233 [-20.133, -16.400] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.42, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [-0.047671885334387154, -0.023596138244170915], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [5.833333333333333, 12.1], "pass": false}, "H4_no_constraint_violations": {"violations": 34, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.384, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.22200129409778108, 0.2705999737633895], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-12.166666666666666, -6.5], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-20.133333333333333, -16.4], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0674, "threshold": 0.05, "pass": false}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.32 | 0.90 | 0.35 | 0.56 | 0.61 | 0.51 | 0.59 | 0.80 | 0.58 | 0.15 | 0.89 | 0.48 | 0.80 | 0.49 |
| B_event_driven | 0.18 | 1.00 | 0.35 | 0.56 | 0.06 | 0.28 | 0.59 | 0.41 | 0.58 | 0.28 | 1.00 | 0.00 | 0.92 | 0.49 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.53 | 0.47 | 0.76 | 1.00 | 0.00 | 0.89 | 1.00 |
| D_plan_cache | 0.34 | 0.86 | 0.15 | 0.55 | 0.66 | 0.51 | 0.58 | 0.68 | 0.61 | 0.54 | 0.88 | 0.53 | 0.79 | 0.57 |
| E2_pinpoint_hybrid_v2 | 0.88 | 0.97 | 0.95 | 0.56 | 1.00 | 1.00 | 0.59 | 0.61 | 0.58 | 0.72 | 0.96 | 0.48 | 0.67 | 1.00 |
| E_pinpoint_hybrid | 0.36 | 0.97 | 0.38 | 0.56 | 0.71 | 0.51 | 0.59 | 0.79 | 0.58 | 0.55 | 0.98 | 0.12 | 0.96 | 1.00 |
