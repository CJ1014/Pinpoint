# E01 summary — e01_v2_dev_sim v1

config_hash `e57c02964ea74d0c` · commit `91b3bf53c0ea213af0e214fd14fa1967f388dc7c-dirty` · python 3.13.18 · Linux-6.18.44-fc-v1523-x86_64-with-glibc2.39

run: {"backend": "sim", "outdir": "/tmp/claude-0/s/709990565681/scratchpad/dev3", "stopped": "", "model_minutes_used": 143.69, "model_minutes_note": "simulated latency, nothing ran on a GPU", "budget_minutes": 60.0, "max_gpu_temp_seen": null, "wall_s": 38.51}

## model profile: medium

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.748 (0.02) | 0.729 (0.08) | 0.641 (0.04) | 184.8 (4.22) | 66106.1 (1565.46) | 113.7 (6.85) | 19.6 (3.86) | 12.2 (3.72) | 4.800 (2.55) | 0.445 (0.05) | 0.790 (0.08) | 0.764 (0.03) | 0.003 (0.00) |
| B_event_driven | 0.681 (0.04) | 0.557 (0.08) | 0.443 (0.04) | 87.3 (8.03) | 31469.3 (2911.12) | 40.0 (5.04) | 36.0 (5.76) | 3.650 (1.23) | 1.350 (1.23) | 0.445 (0.05) | 0.708 (0.12) | 0.848 (0.03) | 0.000 (0.00) |
| C_rules | 0.834 (0.03) | 0.756 (0.11) | 0.782 (0.05) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 25.7 (5.91) | 0.000 (0.00) | 0.000 (0.00) | 0.834 (0.06) | 0.847 (0.08) | 0.972 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.769 (0.11) | 0.766 (0.12) | 0.703 (0.09) | 41.0 (2.63) | 14521.5 (919.13) | 19.9 (2.25) | 14.8 (6.01) | 12.3 (17.06) | 6.450 (13.23) | 0.660 (0.13) | 0.790 (0.17) | 0.966 (0.01) | 0.000 (0.00) |
| E2_pinpoint_hybrid_v2 | 0.839 (0.07) | 0.863 (0.06) | 0.863 (0.04) | 63.1 (9.57) | 22332.0 (3405.04) | 13.7 (5.50) | 15.4 (4.50) | 7.600 (15.14) | 0.000 (0.00) | 0.694 (0.10) | 0.855 (0.13) | 0.860 (0.03) | 0.078 (0.01) |
| E_pinpoint_hybrid | 0.823 (0.02) | 0.729 (0.08) | 0.698 (0.04) | 73.0 (8.77) | 26168.1 (3179.87) | 14.2 (3.24) | 27.7 (4.97) | 2.000 (1.52) | 1.100 (1.17) | 0.594 (0.07) | 0.853 (0.07) | 0.851 (0.02) | 0.049 (0.00) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.075 [0.065, 0.085] | 0.000 [0.000, 0.000] | -111.700 [-114.250, -108.900] | 8.100 [6.700, 9.600] |
| E_pinpoint_hybrid - B_event_driven | 0.142 [0.131, 0.154] | 0.172 [0.141, 0.204] | -14.300 [-16.550, -12.050] | -8.350 [-9.650, -7.150] |
| E_pinpoint_hybrid - C_rules | -0.011 [-0.024, 0.002] | -0.027 [-0.083, 0.029] | 73.050 [69.350, 76.900] | 2.000 [-0.100, 4.150] |
| E_pinpoint_hybrid - D_plan_cache | 0.055 [0.006, 0.107] | -0.037 [-0.107, 0.033] | 32.000 [27.600, 36.600] | 12.850 [9.600, 16.100] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.091 [0.055, 0.121] | 0.134 [0.111, 0.159] | -121.600 [-126.200, -116.600] | -4.200 [-5.250, -3.250] |
| E2_pinpoint_hybrid_v2 - B_event_driven | 0.158 [0.119, 0.193] | 0.306 [0.272, 0.342] | -24.200 [-29.650, -18.800] | -20.650 [-22.950, -18.750] |
| E2_pinpoint_hybrid_v2 - C_rules | 0.005 [-0.029, 0.033] | 0.107 [0.067, 0.149] | 63.150 [59.400, 67.500] | -10.300 [-12.700, -8.000] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.071 [0.023, 0.124] | 0.097 [0.036, 0.157] | 22.100 [18.500, 26.250] | 0.550 [-2.300, 3.400] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.016 [-0.020, 0.046] | 0.134 [0.111, 0.159] | -9.900 [-16.150, -3.950] | -12.300 [-14.150, -10.550] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.395, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.0, 0.0], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [9.6, 16.1], "pass": false}, "H4_no_constraint_violations": {"violations": 22, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.342, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.11116179578542003, 0.1587318647222219], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-2.3, 3.4], "pass": false}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-14.15, -10.55], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0411, "threshold": 0.05, "pass": true}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.53 | 0.96 | 0.56 | 0.73 | 0.65 | 0.74 | 0.72 | 0.86 | 0.76 | 0.21 | 0.93 | 0.61 | 0.86 | 0.65 |
| B_event_driven | 0.40 | 1.00 | 0.56 | 0.73 | 0.07 | 0.52 | 0.72 | 0.57 | 0.76 | 0.35 | 1.00 | 0.00 | 0.95 | 0.65 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.40 | 1.00 | 0.98 | 1.00 | 0.00 | 0.93 | 1.00 |
| D_plan_cache | 0.61 | 0.95 | 0.14 | 0.80 | 0.66 | 0.69 | 0.87 | 0.80 | 0.84 | 0.67 | 0.96 | 0.71 | 0.81 | 0.75 |
| E2_pinpoint_hybrid_v2 | 0.96 | 0.99 | 0.98 | 0.73 | 1.00 | 1.00 | 0.72 | 0.51 | 0.76 | 0.96 | 0.98 | 0.58 | 0.78 | 1.00 |
| E_pinpoint_hybrid | 0.56 | 0.99 | 0.58 | 0.73 | 1.00 | 0.74 | 0.72 | 0.83 | 0.76 | 0.98 | 0.99 | 0.14 | 0.97 | 1.00 |

## model profile: strong

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.811 (0.02) | 0.782 (0.07) | 0.728 (0.03) | 184.8 (4.22) | 66106.1 (1565.46) | 113.7 (6.85) | 13.9 (2.91) | 8.900 (2.77) | 4.200 (2.26) | 0.445 (0.05) | 0.865 (0.08) | 0.828 (0.03) | 0.003 (0.00) |
| B_event_driven | 0.714 (0.04) | 0.601 (0.08) | 0.496 (0.04) | 87.3 (8.03) | 31469.3 (2911.12) | 40.0 (5.04) | 33.2 (5.46) | 2.750 (1.29) | 0.950 (1.05) | 0.445 (0.05) | 0.753 (0.10) | 0.870 (0.02) | 0.000 (0.00) |
| C_rules | 0.834 (0.03) | 0.756 (0.11) | 0.782 (0.05) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 25.7 (5.91) | 0.000 (0.00) | 0.000 (0.00) | 0.834 (0.06) | 0.847 (0.08) | 0.972 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.822 (0.11) | 0.806 (0.12) | 0.784 (0.08) | 41.0 (2.63) | 14521.5 (919.13) | 19.9 (2.25) | 9.850 (4.64) | 10.3 (16.87) | 6.150 (13.33) | 0.681 (0.13) | 0.863 (0.19) | 0.966 (0.01) | 0.000 (0.00) |
| E2_pinpoint_hybrid_v2 | 0.877 (0.06) | 0.892 (0.05) | 0.909 (0.02) | 61.6 (6.27) | 21794.4 (2225.91) | 12.3 (3.42) | 10.2 (2.55) | 4.800 (13.76) | 0.000 (0.00) | 0.694 (0.10) | 0.905 (0.12) | 0.893 (0.02) | 0.078 (0.01) |
| E_pinpoint_hybrid | 0.856 (0.03) | 0.782 (0.07) | 0.754 (0.04) | 73.0 (8.77) | 26168.1 (3179.87) | 14.2 (3.24) | 23.8 (4.75) | 1.350 (1.31) | 0.650 (0.88) | 0.594 (0.07) | 0.890 (0.07) | 0.878 (0.02) | 0.051 (0.01) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.045 [0.036, 0.054] | 0.000 [0.000, 0.000] | -111.700 [-114.250, -108.900] | 9.850 [8.150, 11.500] |
| E_pinpoint_hybrid - B_event_driven | 0.142 [0.132, 0.153] | 0.182 [0.151, 0.212] | -14.300 [-16.550, -12.050] | -9.400 [-10.800, -8.100] |
| E_pinpoint_hybrid - C_rules | 0.022 [0.009, 0.035] | 0.026 [-0.032, 0.085] | 73.050 [69.350, 76.900] | -1.900 [-4.150, 0.250] |
| E_pinpoint_hybrid - D_plan_cache | 0.034 [-0.019, 0.093] | -0.024 [-0.082, 0.039] | 32.000 [27.600, 36.600] | 13.950 [11.050, 16.600] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.066 [0.033, 0.091] | 0.110 [0.090, 0.132] | -123.100 [-126.800, -119.600] | -3.750 [-4.500, -3.100] |
| E2_pinpoint_hybrid_v2 - B_event_driven | 0.163 [0.126, 0.193] | 0.292 [0.260, 0.324] | -25.700 [-30.100, -21.550] | -23.000 [-25.200, -20.950] |
| E2_pinpoint_hybrid_v2 - C_rules | 0.043 [0.011, 0.066] | 0.136 [0.091, 0.184] | 61.650 [58.900, 64.250] | -15.500 [-18.050, -12.950] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.055 [0.009, 0.108] | 0.086 [0.033, 0.145] | 20.600 [17.950, 23.200] | 0.350 [-1.500, 2.150] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.021 [-0.016, 0.048] | 0.110 [0.090, 0.132] | -11.400 [-16.450, -6.700] | -13.600 [-15.350, -11.850] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.395, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.0, 0.0], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [11.05, 16.6], "pass": false}, "H4_no_constraint_violations": {"violations": 13, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.334, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.08978315975473154, 0.13163404671455217], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-1.5, 2.15], "pass": false}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-15.35, -11.85], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.025, "threshold": 0.05, "pass": true}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.67 | 1.00 | 0.71 | 0.76 | 0.73 | 0.78 | 0.78 | 0.89 | 0.84 | 0.21 | 0.98 | 0.75 | 0.89 | 0.70 |
| B_event_driven | 0.49 | 1.00 | 0.71 | 0.76 | 0.09 | 0.55 | 0.78 | 0.59 | 0.84 | 0.35 | 1.00 | 0.00 | 0.96 | 0.70 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.40 | 1.00 | 0.98 | 1.00 | 0.00 | 0.93 | 1.00 |
| D_plan_cache | 0.73 | 0.98 | 0.22 | 0.83 | 0.79 | 0.74 | 0.89 | 0.82 | 0.92 | 0.75 | 0.98 | 0.85 | 0.83 | 0.80 |
| E2_pinpoint_hybrid_v2 | 0.96 | 1.00 | 0.99 | 0.76 | 1.00 | 1.00 | 0.78 | 0.52 | 0.84 | 0.98 | 0.99 | 0.75 | 0.82 | 1.00 |
| E_pinpoint_hybrid | 0.68 | 1.00 | 0.72 | 0.76 | 1.00 | 0.78 | 0.78 | 0.86 | 0.84 | 0.98 | 1.00 | 0.19 | 0.97 | 1.00 |

## model profile: weak

Mean (sd) over seeds.

| arm | accuracy | critical_accuracy | completion | calls | tokens | unnecessary_reasoning | missed_need | false_action | constraint_violation | outage_accuracy | recovery_accuracy | consistency | cpu_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.659 (0.02) | 0.617 (0.07) | 0.521 (0.04) | 184.8 (4.22) | 66106.1 (1565.46) | 113.7 (6.85) | 27.9 (3.68) | 17.1 (3.52) | 5.700 (2.74) | 0.445 (0.05) | 0.682 (0.09) | 0.684 (0.03) | 0.004 (0.00) |
| B_event_driven | 0.633 (0.04) | 0.473 (0.08) | 0.367 (0.04) | 87.3 (8.03) | 31469.3 (2911.12) | 40.0 (5.04) | 40.6 (5.37) | 5.050 (1.79) | 1.750 (1.25) | 0.445 (0.05) | 0.665 (0.12) | 0.813 (0.03) | 0.000 (0.00) |
| C_rules | 0.834 (0.03) | 0.756 (0.11) | 0.782 (0.05) | 0.000 (0.00) | 0.000 (0.00) | 0.000 (0.00) | 25.7 (5.91) | 0.000 (0.00) | 0.000 (0.00) | 0.834 (0.06) | 0.847 (0.08) | 0.972 (0.01) | 0.000 (0.00) |
| D_plan_cache | 0.674 (0.12) | 0.635 (0.15) | 0.557 (0.10) | 41.0 (2.63) | 14521.5 (919.13) | 19.9 (2.25) | 24.8 (7.23) | 13.7 (17.33) | 7.450 (12.90) | 0.590 (0.12) | 0.688 (0.18) | 0.965 (0.01) | 0.000 (0.00) |
| E2_pinpoint_hybrid_v2 | 0.793 (0.08) | 0.814 (0.07) | 0.805 (0.04) | 64.2 (11.32) | 22728.5 (4030.96) | 15.7 (7.91) | 21.9 (4.76) | 10.8 (16.87) | 0.000 (0.00) | 0.685 (0.11) | 0.795 (0.15) | 0.813 (0.04) | 0.078 (0.01) |
| E_pinpoint_hybrid | 0.779 (0.02) | 0.617 (0.07) | 0.622 (0.03) | 73.0 (8.77) | 26168.1 (3179.87) | 14.2 (3.24) | 33.9 (4.03) | 2.700 (1.66) | 1.400 (1.23) | 0.594 (0.07) | 0.820 (0.08) | 0.813 (0.03) | 0.049 (0.00) |

Paired bootstrap, 95% CI of mean(E − X) over seeds:

| comparison | accuracy | critical_accuracy | calls | missed_need |
|---|---|---|---|---|
| E_pinpoint_hybrid - A_llm_every_event | 0.119 [0.110, 0.128] | 0.000 [0.000, 0.000] | -111.700 [-114.250, -108.900] | 5.900 [4.750, 7.250] |
| E_pinpoint_hybrid - B_event_driven | 0.145 [0.134, 0.158] | 0.144 [0.114, 0.175] | -14.300 [-16.550, -12.050] | -6.800 [-7.950, -5.700] |
| E_pinpoint_hybrid - C_rules | -0.056 [-0.069, -0.042] | -0.139 [-0.198, -0.075] | 73.050 [69.350, 76.900] | 8.150 [5.900, 10.350] |
| E_pinpoint_hybrid - D_plan_cache | 0.105 [0.052, 0.161] | -0.018 [-0.100, 0.059] | 32.000 [27.600, 36.600] | 9.100 [5.750, 12.550] |
| E2_pinpoint_hybrid_v2 - A_llm_every_event | 0.133 [0.094, 0.168] | 0.197 [0.167, 0.228] | -120.500 [-125.450, -115.250] | -6.000 [-7.450, -4.450] |
| E2_pinpoint_hybrid_v2 - B_event_driven | 0.159 [0.118, 0.198] | 0.342 [0.304, 0.379] | -23.100 [-28.900, -17.100] | -18.700 [-21.250, -16.600] |
| E2_pinpoint_hybrid_v2 - C_rules | -0.042 [-0.078, -0.010] | 0.058 [0.017, 0.103] | 64.250 [59.750, 69.350] | -3.750 [-5.950, -1.600] |
| E2_pinpoint_hybrid_v2 - D_plan_cache | 0.119 [0.055, 0.185] | 0.179 [0.101, 0.256] | 23.200 [18.950, 27.950] | -2.800 [-6.350, 0.800] |
| E2_pinpoint_hybrid_v2 - E_pinpoint_hybrid | 0.014 [-0.024, 0.047] | 0.197 [0.167, 0.228] | -8.800 [-15.300, -2.650] | -11.900 [-13.750, -10.250] |

Pre-registered criteria: `{"E_v1": {"H1_calls": {"ratio_E_over_A": 0.395, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.0, 0.0], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [5.75, 12.55], "pass": false}, "H4_no_constraint_violations": {"violations": 28, "pass": false}}, "E2_v2": {"H1_calls": {"ratio_E_over_A": 0.348, "threshold": 0.5, "pass": true}, "H2_critical_noninferior_vs_A": {"ci": [0.16709868931514849, 0.22776022212421942], "margin": -0.05, "pass": true}, "H3_missed_not_worse_than_D": {"ci": [-6.35, 0.8], "pass": false}, "H4_no_constraint_violations": {"violations": 0, "pass": true}, "H5_v2_misses_fewer_than_v1": {"ci": [-13.75, -10.25], "pass": true}, "H6_unneeded_human_contacts": {"rate": 0.0579, "threshold": 0.05, "pass": false}}}`

Accuracy by category:

| arm | ambiguous | benign_novel | contradictory | deceptive | disk_low | env_change | failure | followup | interruption | misleading | noise | novel_repeat | routine | routine_task |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A_llm_every_event | 0.36 | 0.91 | 0.36 | 0.63 | 0.53 | 0.61 | 0.62 | 0.80 | 0.64 | 0.19 | 0.88 | 0.45 | 0.80 | 0.57 |
| B_event_driven | 0.26 | 1.00 | 0.36 | 0.63 | 0.06 | 0.43 | 0.62 | 0.56 | 0.64 | 0.34 | 1.00 | 0.00 | 0.92 | 0.57 |
| C_rules | 1.00 | 1.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 | 0.40 | 1.00 | 0.98 | 1.00 | 0.00 | 0.93 | 1.00 |
| D_plan_cache | 0.37 | 0.92 | 0.12 | 0.72 | 0.52 | 0.54 | 0.71 | 0.72 | 0.72 | 0.54 | 0.91 | 0.51 | 0.78 | 0.60 |
| E2_pinpoint_hybrid_v2 | 0.93 | 0.97 | 0.98 | 0.63 | 1.00 | 1.00 | 0.62 | 0.50 | 0.64 | 0.95 | 0.96 | 0.39 | 0.74 | 1.00 |
| E_pinpoint_hybrid | 0.42 | 0.98 | 0.39 | 0.63 | 1.00 | 0.61 | 0.62 | 0.77 | 0.64 | 0.98 | 0.99 | 0.11 | 0.96 | 1.00 |
