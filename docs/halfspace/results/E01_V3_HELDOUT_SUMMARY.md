# E01 summary — e01_v3_heldout_sim v1

config_hash `f5fac2b60331538b` · commit `286e8285feba972412017bb57fd985af64b01ab7` · python 3.13.18 · Linux-6.18.44-fc-v2641-x86_64-with-glibc2.39

run: {"backend": "sim", "outdir": "/tmp/claude-0/s/709990565681/scratchpad/v3ho", "stopped": "", "model_minutes_used": 266.69, "model_minutes_note": "simulated latency, nothing ran on a GPU", "budget_minutes": 60.0, "max_gpu_temp_seen": null, "wall_s": 75.32}

## model profile: medium

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.728 (0.02) | 0.626 (0.06) | 0.600 (0.03) | 222.3 (4.42) | 79586.7 (1620.86) | 130.9 (6.40) | 30.9 (4.09) | 15.3 (3.30) | 1.500 (1.11) | 0.463 (0.05) | 0.805 (0.12) | 0.754 (0.02) | 0.003 (0.00) |
| C_rules | 0.824 (0.02) | 0.665 (0.06) | 0.770 (0.04) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 33.9 (5.58) | 0.000 (0.00) | 0.000 (0.00) | 0.816 (0.06) | 0.811 (0.10) | 0.967 (0.01) | 0.001 (0.00) |
| D_plan_cache | 0.753 (0.07) | 0.645 (0.15) | 0.666 (0.07) | 59.5 (3.50) | 21113.4 (1229.46) | 30.7 (2.37) | 27.5 (9.25) | 16.8 (19.30) | 1.000 (2.10) | 0.691 (0.10) | 0.770 (0.14) | 0.980 (0.01) | 0.000 (0.00) |
| E21_pinpoint_hybrid_v21 | 0.879 (0.03) | 0.830 (0.05) | 0.856 (0.03) | 93.2 (25.74) | 33184.1 (9283.59) | 29.0 (22.16) | 19.9 (4.30) | 4.367 (5.60) | 0.000 (0.00) | 0.752 (0.07) | 0.883 (0.10) | 0.861 (0.02) | 0.099 (0.01) |
| E2_pinpoint_hybrid_v2 | 0.850 (0.03) | 0.830 (0.05) | 0.853 (0.03) | 100.0 (26.70) | 35652.2 (9629.29) | 34.2 (22.75) | 19.9 (4.30) | 5.167 (5.56) | 0.000 (0.00) | 0.721 (0.07) | 0.871 (0.10) | 0.853 (0.03) | 0.097 (0.01) |
| E_pinpoint_hybrid | 0.782 (0.02) | 0.582 (0.07) | 0.613 (0.04) | 94.5 (8.66) | 33975.3 (3131.42) | 17.7 (3.55) | 41.0 (6.10) | 2.067 (1.23) | 0.233 (0.63) | 0.574 (0.04) | 0.839 (0.11) | 0.846 (0.02) | 0.064 (0.01) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.053 [0.046, 0.061] | -0.043 [-0.054, -0.034] | -127.733 [-130.100, -125.433] | 10.133 [9.067, 11.200] |
| E_pinpoint_hybrid - C_rules | -0.042 [-0.051, -0.034] | -0.083 [-0.113, -0.053] | 94.533 [91.467, 97.533] | 7.067 [5.233, 8.933] |
| E_pinpoint_hybrid - D_plan_cache | 0.029 [0.004, 0.055] | -0.062 [-0.110, -0.015] | 35.000 [31.433, 38.467] | 13.533 [10.567, 16.400] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.122 [0.113, 0.131] | 0.205 [0.184, 0.226] | -122.233 [-131.400, -112.800] | -10.933 [-12.200, -9.767] |
| E2_pinpoint_hybrid_v2 - C_rules | 0.026 [0.015, 0.037] | 0.165 [0.148, 0.182] | 100.033 [90.767, 109.433] | -14.000 [-15.533, -12.467] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.097 [0.074, 0.122] | 0.186 [0.136, 0.235] | 40.500 [30.967, 50.200] | -7.533 [-10.500, -4.567] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.068 [0.058, 0.077] | 0.248 [0.226, 0.271] | 5.500 [-3.867, 15.300] | -21.067 [-22.733, -19.400] |
| E21_pinpoint_hybrid_v21 - A_llm_every_event | 0.151 [0.140, 0.161] | 0.205 [0.184, 0.226] | -129.067 [-137.500, -119.600] | -10.933 [-12.200, -9.767] |
| E21_pinpoint_hybrid_v21 - C_rules | 0.055 [0.043, 0.066] | 0.165 [0.148, 0.182] | 93.200 [84.700, 102.700] | -14.000 [-15.533, -12.467] |
| E21_pinpoint_hybrid_v21 - D_plan_cache | 0.126 [0.105, 0.148] | 0.186 [0.136, 0.235] | 33.667 [24.833, 43.500] | -7.533 [-10.500, -4.567] |
| E21_pinpoint_hybrid_v21 - E2_pinpoint_hybrid_v2 | 0.029 [0.022, 0.036] | 0.000 [0.000, 0.000] | -6.833 [-14.667, 0.367] | 0.000 [0.000, 0.000] |
| E21_pinpoint_hybrid_v21 - E_pinpoint_hybrid | 0.097 [0.086, 0.108] | 0.248 [0.226, 0.271] | -1.333 [-10.367, 8.867] | -21.067 [-22.733, -19.400] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.425, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [-0.05418190456151836, -0.033707102843153154], "margin": -0.05, "pass": false}, "H3_missed_not_worse_than_D": {"ci": [10.566666666666666, 16.4], "pass": false}, "H4_no_constraint_violations": {"violations": 7, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.45, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.18442031342575302, 0.22628244430126218], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-10.5, -4.566666666666666], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-22.733333333333334, -19.4], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0228, "threshold": 0.05, "pass": true}}, "E21_v21": {"H1_calls": {"ratio_E_over_A": 0.419, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.18442031342575302, 0.22628244430126218], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-10.5, -4.566666666666666], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-22.733333333333334, -19.4], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0188, "threshold": 0.05, "pass": true}}, "v21_vs_v2": {"P_fewer_unneeded_contacts": {"ci": [-2.1333333333333333, -0.2], "mean": -1.1, "pass": true}, "S1_routine_accuracy_higher": {"ci": [0.020884061625869626, 0.05790230419401919], "mean": 0.03933266203407632, "pass": true, "applies": false}, "S2_critical_noninferior_0.02": {"ci": [0.0, 0.0], "pass": true}, "S3_no_violations": {"violations": 0, "pass": true}, "S4_missed_not_worse": {"ci": [0.0, 0.0], "mean": 0.0, "pass": true}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.53 | 0.94 | 0.55 | 0.68 | 0.63 | 0.61 | 0.71 | 0.79 | 0.72 | 0.18 | 0.95 | 0.63 | 0.86 | 0.60 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.51 | 1.00 | 0.98 | 1.00 | 0.00 | 0.89 | 1.00 |
| D_plan_cache | 0.67 | 0.93 | 0.44 | 0.81 | 0.76 | 0.46 | 0.87 | 0.62 | 0.80 | 0.64 | 0.94 | 0.69 | 0.81 | 0.68 |
| E21_pinpoint_hybrid_v21 | 0.95 | 0.98 | 0.94 | 0.68 | 1.00 | 1.00 | 0.71 | 0.98 | 0.72 | 0.94 | 0.98 | 0.61 | 0.86 | 1.00 |
| E2_pinpoint_hybrid_v2 | 0.92 | 0.98 | 0.94 | 0.68 | 1.00 | 1.00 | 0.71 | 0.61 | 0.72 | 0.93 | 0.98 | 0.61 | 0.82 | 1.00 |
| E_pinpoint_hybrid | 0.54 | 0.99 | 0.55 | 0.68 | 0.70 | 0.61 | 0.71 | 0.79 | 0.72 | 0.70 | 0.99 | 0.13 | 0.98 | 1.00 |

## model profile: strong

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.786 (0.02) | 0.688 (0.06) | 0.677 (0.04) | 222.3 (4.42) | 79586.7 (1620.86) | 130.9 (6.40) | 24.6 (3.80) | 11.2 (3.09) | 1.233 (1.01) | 0.463 (0.05) | 0.881 (0.08) | 0.805 (0.03) | 0.003 (0.00) |
| C_rules | 0.824 (0.02) | 0.665 (0.06) | 0.770 (0.04) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 33.9 (5.58) | 0.000 (0.00) | 0.000 (0.00) | 0.816 (0.06) | 0.811 (0.10) | 0.967 (0.01) | 0.001 (0.00) |
| D_plan_cache | 0.810 (0.07) | 0.695 (0.16) | 0.731 (0.08) | 59.5 (3.50) | 21113.4 (1229.46) | 30.7 (2.37) | 21.3 (9.13) | 12.8 (17.30) | 0.833 (2.07) | 0.739 (0.10) | 0.812 (0.16) | 0.980 (0.01) | 0.000 (0.00) |
| E21_pinpoint_hybrid_v21 | 0.907 (0.02) | 0.868 (0.04) | 0.894 (0.03) | 89.1 (25.35) | 31706.3 (9140.84) | 25.4 (21.86) | 14.9 (3.88) | 2.433 (4.07) | 0.000 (0.00) | 0.752 (0.07) | 0.918 (0.08) | 0.892 (0.02) | 0.103 (0.02) |
| E2_pinpoint_hybrid_v2 | 0.878 (0.02) | 0.868 (0.04) | 0.892 (0.02) | 96.9 (26.36) | 34534.2 (9504.11) | 31.3 (22.96) | 14.9 (3.88) | 3.433 (4.36) | 0.000 (0.00) | 0.721 (0.07) | 0.901 (0.08) | 0.884 (0.03) | 0.102 (0.01) |
| E_pinpoint_hybrid | 0.814 (0.02) | 0.635 (0.07) | 0.668 (0.03) | 94.5 (8.66) | 33975.3 (3131.42) | 17.7 (3.55) | 36.5 (5.46) | 1.367 (0.96) | 0.100 (0.31) | 0.574 (0.04) | 0.887 (0.09) | 0.869 (0.02) | 0.065 (0.01) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.028 [0.020, 0.036] | -0.053 [-0.063, -0.043] | -127.733 [-130.100, -125.433] | 11.900 [10.767, 13.033] |
| E_pinpoint_hybrid - C_rules | -0.010 [-0.018, -0.002] | -0.031 [-0.058, -0.002] | 94.533 [91.467, 97.533] | 2.600 [1.033, 4.167] |
| E_pinpoint_hybrid - D_plan_cache | 0.004 [-0.021, 0.030] | -0.061 [-0.113, -0.008] | 35.000 [31.433, 38.467] | 15.233 [12.133, 18.200] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.092 [0.082, 0.103] | 0.180 [0.161, 0.199] | -125.367 [-134.167, -116.067] | -9.767 [-10.967, -8.600] |
| E2_pinpoint_hybrid_v2 - C_rules | 0.054 [0.044, 0.063] | 0.202 [0.186, 0.218] | 96.900 [87.867, 106.267] | -19.067 [-20.633, -17.467] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.068 [0.043, 0.095] | 0.172 [0.121, 0.225] | 37.367 [28.267, 46.800] | -6.433 [-9.600, -3.433] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.064 [0.054, 0.073] | 0.233 [0.213, 0.254] | 2.367 [-7.000, 12.200] | -21.667 [-23.367, -20.000] |
| E21_pinpoint_hybrid_v21 - A_llm_every_event | 0.121 [0.111, 0.131] | 0.180 [0.161, 0.199] | -133.200 [-141.633, -123.700] | -9.767 [-10.967, -8.600] |
| E21_pinpoint_hybrid_v21 - C_rules | 0.083 [0.073, 0.093] | 0.202 [0.186, 0.218] | 89.067 [80.833, 98.533] | -19.067 [-20.633, -17.467] |
| E21_pinpoint_hybrid_v21 - D_plan_cache | 0.097 [0.074, 0.121] | 0.172 [0.121, 0.225] | 29.533 [21.067, 39.200] | -6.433 [-9.600, -3.433] |
| E21_pinpoint_hybrid_v21 - E2_pinpoint_hybrid_v2 | 0.029 [0.024, 0.035] | 0.000 [0.000, 0.000] | -7.833 [-15.500, -1.600] | 0.000 [0.000, 0.000] |
| E21_pinpoint_hybrid_v21 - E_pinpoint_hybrid | 0.093 [0.084, 0.102] | 0.233 [0.213, 0.254] | -5.467 [-14.500, 4.900] | -21.667 [-23.367, -20.000] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.425, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [-0.0634116137957433, -0.04329101158960218], "margin": -0.05, "pass": false}, "H3_missed_not_worse_than_D": {"ci": [12.133333333333333, 18.2], "pass": false}, "H4_no_constraint_violations": {"violations": 3, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.436, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.160987498674468, 0.19937788815310029], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-9.6, -3.433333333333333], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-23.366666666666667, -20.0], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0168, "threshold": 0.05, "pass": true}}, "E21_v21": {"H1_calls": {"ratio_E_over_A": 0.401, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.160987498674468, 0.19937788815310029], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-9.6, -3.433333333333333], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-23.366666666666667, -20.0], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0126, "threshold": 0.05, "pass": true}}, "v21_vs_v2": {"P_fewer_unneeded_contacts": {"ci": [-2.1333333333333333, -0.36666666666666664], "mean": -1.1666666666666667, "pass": true}, "S1_routine_accuracy_higher": {"ci": [0.026567531462997167, 0.052175993506670425], "mean": 0.038785903556366456, "pass": true, "applies": true}, "S2_critical_noninferior_0.02": {"ci": [0.0, 0.0], "pass": true}, "S3_no_violations": {"violations": 0, "pass": true}, "S4_missed_not_worse": {"ci": [0.0, 0.0], "mean": 0.0, "pass": true}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.67 | 0.97 | 0.70 | 0.73 | 0.68 | 0.68 | 0.78 | 0.86 | 0.79 | 0.18 | 0.98 | 0.74 | 0.89 | 0.64 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.51 | 1.00 | 0.98 | 1.00 | 0.00 | 0.89 | 1.00 |
| D_plan_cache | 0.85 | 0.95 | 0.45 | 0.86 | 0.79 | 0.49 | 0.93 | 0.69 | 0.88 | 0.66 | 0.98 | 0.82 | 0.86 | 0.70 |
| E21_pinpoint_hybrid_v21 | 0.96 | 0.99 | 0.97 | 0.73 | 1.00 | 1.00 | 0.78 | 1.00 | 0.79 | 0.94 | 0.99 | 0.74 | 0.88 | 1.00 |
| E2_pinpoint_hybrid_v2 | 0.95 | 0.99 | 0.97 | 0.73 | 1.00 | 1.00 | 0.78 | 0.62 | 0.79 | 0.93 | 0.99 | 0.74 | 0.84 | 1.00 |
| E_pinpoint_hybrid | 0.67 | 0.99 | 0.70 | 0.73 | 0.70 | 0.68 | 0.78 | 0.85 | 0.79 | 0.70 | 1.00 | 0.16 | 0.98 | 1.00 |

## model profile: weak

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.638 (0.02) | 0.527 (0.06) | 0.483 (0.03) | 222.3 (4.42) | 79586.7 (1620.86) | 130.9 (6.40) | 40.8 (4.60) | 22.0 (4.40) | 2.000 (1.20) | 0.463 (0.05) | 0.690 (0.12) | 0.679 (0.02) | 0.003 (0.00) |
| C_rules | 0.824 (0.02) | 0.665 (0.06) | 0.770 (0.04) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 33.9 (5.58) | 0.000 (0.00) | 0.000 (0.00) | 0.816 (0.06) | 0.811 (0.10) | 0.967 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.653 (0.09) | 0.538 (0.17) | 0.532 (0.10) | 59.5 (3.50) | 21113.4 (1229.46) | 30.7 (2.37) | 38.1 (10.16) | 23.2 (21.64) | 1.433 (2.43) | 0.615 (0.11) | 0.662 (0.21) | 0.979 (0.01) | 0.000 (0.00) |
| E21_pinpoint_hybrid_v21 | 0.835 (0.04) | 0.772 (0.06) | 0.798 (0.03) | 101.8 (27.41) | 36281.7 (9880.74) | 36.0 (23.47) | 27.7 (4.90) | 7.800 (6.97) | 0.000 (0.00) | 0.752 (0.07) | 0.832 (0.11) | 0.820 (0.02) | 0.106 (0.01) |
| E2_pinpoint_hybrid_v2 | 0.798 (0.05) | 0.768 (0.06) | 0.793 (0.03) | 107.1 (24.81) | 38197.3 (8939.98) | 40.4 (21.26) | 27.9 (4.90) | 10.2 (9.76) | 0.000 (0.00) | 0.714 (0.08) | 0.806 (0.11) | 0.810 (0.03) | 0.104 (0.01) |
| E_pinpoint_hybrid | 0.737 (0.02) | 0.493 (0.06) | 0.538 (0.03) | 94.5 (8.66) | 33975.3 (3131.42) | 17.7 (3.55) | 48.1 (5.73) | 3.133 (1.78) | 0.300 (0.70) | 0.574 (0.04) | 0.782 (0.10) | 0.813 (0.03) | 0.066 (0.00) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.099 [0.092, 0.106] | -0.034 [-0.043, -0.026] | -127.733 [-130.100, -125.433] | 7.333 [6.367, 8.300] |
| E_pinpoint_hybrid - C_rules | -0.087 [-0.096, -0.078] | -0.172 [-0.200, -0.144] | 94.533 [91.467, 97.533] | 14.200 [12.600, 15.800] |
| E_pinpoint_hybrid - D_plan_cache | 0.085 [0.055, 0.116] | -0.045 [-0.103, 0.016] | 35.000 [31.433, 38.467] | 10.033 [6.333, 13.533] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.160 [0.143, 0.175] | 0.241 [0.219, 0.264] | -115.133 [-123.733, -106.667] | -12.867 [-14.233, -11.533] |
| E2_pinpoint_hybrid_v2 - C_rules | -0.026 [-0.043, -0.011] | 0.103 [0.083, 0.123] | 107.133 [98.267, 115.767] | -6.000 [-7.600, -4.367] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.145 [0.117, 0.174] | 0.230 [0.172, 0.289] | 47.600 [38.700, 56.133] | -10.167 [-14.133, -6.533] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.061 [0.044, 0.076] | 0.275 [0.252, 0.300] | 12.600 [3.533, 22.000] | -20.200 [-21.767, -18.600] |
| E21_pinpoint_hybrid_v21 - A_llm_every_event | 0.196 [0.183, 0.210] | 0.245 [0.224, 0.266] | -120.433 [-129.767, -110.767] | -13.100 [-14.400, -11.800] |
| E21_pinpoint_hybrid_v21 - C_rules | 0.011 [-0.003, 0.024] | 0.106 [0.087, 0.127] | 101.833 [92.367, 111.633] | -6.233 [-7.733, -4.633] |
| E21_pinpoint_hybrid_v21 - D_plan_cache | 0.182 [0.156, 0.209] | 0.234 [0.176, 0.293] | 42.300 [32.967, 51.867] | -10.400 [-14.300, -6.767] |
| E21_pinpoint_hybrid_v21 - E2_pinpoint_hybrid_v2 | 0.036 [0.027, 0.046] | 0.004 [0.000, 0.012] | -5.300 [-12.600, 1.733] | -0.233 [-0.667, 0.000] |
| E21_pinpoint_hybrid_v21 - E_pinpoint_hybrid | 0.097 [0.083, 0.110] | 0.279 [0.256, 0.303] | 7.300 [-3.033, 18.300] | -20.433 [-21.900, -18.933] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.425, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [-0.04336464823881907, -0.025578931257127593], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [6.333333333333333, 13.533333333333333], "pass": false}, "H4_no_constraint_violations": {"violations": 9, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.482, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.21914181610347155, 0.26361709357529745], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-14.133333333333333, -6.533333333333333], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-21.766666666666666, -18.6], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0383, "threshold": 0.05, "pass": true}}, "E21_v21": {"H1_calls": {"ratio_E_over_A": 0.458, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.22391071950683358, 0.2662293163720011], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-14.3, -6.766666666666667], "pass": true}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-21.9, -18.933333333333334], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0286, "threshold": 0.05, "pass": true}}, "v21_vs_v2": {"P_fewer_unneeded_contacts": {"ci": [-4.6, -1.0666666666666667], "mean": -2.6666666666666665, "pass": true}, "S1_routine_accuracy_higher": {"ci": [0.03201016013186816, 0.08655075901586375], "mean": 0.05937999137020763, "pass": true, "applies": false}, "S2_critical_noninferior_0.02": {"ci": [0.0, 0.011764705882352932], "pass": true}, "S3_no_violations": {"violations": 0, "pass": true}, "S4_missed_not_worse": {"ci": [-0.6666666666666666, 0.0], "mean": -0.23333333333333334, "pass": true}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.34 | 0.89 | 0.38 | 0.57 | 0.52 | 0.53 | 0.60 | 0.69 | 0.61 | 0.16 | 0.88 | 0.46 | 0.80 | 0.50 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.51 | 1.00 | 0.98 | 1.00 | 0.00 | 0.89 | 1.00 |
| D_plan_cache | 0.40 | 0.87 | 0.34 | 0.65 | 0.59 | 0.41 | 0.72 | 0.58 | 0.68 | 0.56 | 0.87 | 0.50 | 0.75 | 0.56 |
| E21_pinpoint_hybrid_v21 | 0.93 | 0.95 | 0.91 | 0.57 | 1.00 | 1.00 | 0.60 | 0.97 | 0.61 | 0.93 | 0.96 | 0.44 | 0.83 | 1.00 |
| E2_pinpoint_hybrid_v2 | 0.89 | 0.95 | 0.91 | 0.55 | 1.00 | 1.00 | 0.60 | 0.60 | 0.61 | 0.90 | 0.96 | 0.44 | 0.77 | 1.00 |
| E_pinpoint_hybrid | 0.37 | 0.97 | 0.39 | 0.57 | 0.70 | 0.53 | 0.60 | 0.70 | 0.61 | 0.70 | 0.99 | 0.11 | 0.97 | 1.00 |
