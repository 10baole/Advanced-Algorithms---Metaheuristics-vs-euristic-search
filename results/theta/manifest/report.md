# Theta* run report

Python 3.13.11 on Linux-7.0.0-44-generic-x86_64-with-glibc2.39, 32 CPUs, 31.1 GiB RAM; 1 timed repetitions per query, 8 worker processes.

## Summary: median [Q1, Q3] per family

Gap is relative to the scenario's optimal grid length; negative means shorter than any grid path. `evaluations` are line-of-sight checks.

| family | algorithm | queries | success | timeout | valid | length | gap_mean_pct | gap_min_pct | gap_max_pct | runtime_ms | expanded | generated | evaluations | peak_kib | peak_kib_max | waypoints |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | Theta* | 100 | 100 | 0 | 100 | 44.56 [23, 100.9] | -4.422 | -7.605 | 1.628e-08 | 4.429 [0.5842, 20.85] | 202 [30.5, 792.5] | 292 [87.5, 1066] | 810 [173.8, 3259] | 61.16 [27.04, 216] | 9528 | 4 [2.75, 7] |
| sc1 | Theta* | 100 | 100 | 0 | 100 | 482.3 [238.7, 726.1] | -5.132 | -7.503 | -1.26 | 1901 [309.3, 4513] | 2.402e+04 [5484, 5.764e+04] | 3.035e+04 [6394, 6.873e+04] | 9.317e+04 [2.163e+04, 2.271e+05] | 8200 [1811, 1.542e+04] | 4.592e+04 | 12 [6, 17.25] |
| warframe | Theta* | 100 | 99 | 1 | 99 | 101.5 [56.38, 153.5] | -6.945 | -11.28 | -1.936 | 883.1 [125.9, 8344] | 3894 [787, 3.075e+04] | 9567 [2778, 5.413e+04] | 5.418e+04 [1.291e+04, 4.239e+05] | 2442 [688, 8144] | 1.884e+04 | 4 [3, 6] |

## Unsolved queries

| family | map | scenario | reference | status | expanded |
|---|---|---|---|---|---|
| warframe | EC1.3dmap | 4580 | 206.7 | timeout | 185722 |
