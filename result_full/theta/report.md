# Theta* run report

Python 3.13.17 on Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43, 20 CPUs, 31.0 GiB RAM; 1 timed repetitions per query, 4 worker processes.

## Summary: median [Q1, Q3] per family

Gap is relative to the scenario's optimal grid length; negative means shorter than any grid path. `evaluations` are line-of-sight checks.

| family | algorithm | queries | success | timeout | valid | length | gap_mean_pct | gap_min_pct | gap_max_pct | runtime_ms | expanded | generated | evaluations | peak_kib | peak_kib_max | waypoints |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | Theta* | 100 | 100 | 0 | 100 | 98.31 [26.34, 271.7] | -4.497 | -7.609 | 4.995e-08 | 21.51 [0.6451, 219] | 1018 [34.75, 8194] | 1208 [102.5, 1.08e+04] | 3978 [188.5, 3.052e+04] | 275.9 [29.34, 1994] | 1.778e+04 | 7 [3, 14] |
| sc1 | Theta* | 100 | 100 | 0 | 100 | 521.7 [261.5, 728.6] | -4.934 | -7.609 | 0 | 1945 [310.9, 4618] | 3.229e+04 [6491, 5.798e+04] | 3.664e+04 [7482, 6.794e+04] | 1.263e+05 [2.584e+04, 2.268e+05] | 8797 [1862, 1.563e+04] | 5.949e+04 | 12 [6, 19] |
| warframe | Theta* | 100 | 97 | 3 | 97 | 136.1 [91.26, 189.2] | -6.718 | -11.12 | -0.7819 | 2139 [394.1, 9047] | 9030 [1636, 2.656e+04] | 1.972e+04 [4886, 5.007e+04] | 1.241e+05 [2.574e+04, 3.699e+05] | 4559 [1327, 9588] | 2.164e+04 | 4 [4, 5] |

## Unsolved queries

| family | map | scenario | reference | status | expanded |
|---|---|---|---|---|---|
| warframe | BC2.3dmap | 6271 | 248.4 | timeout | 233780 |
| warframe | FA1.3dmap | 7516 | 218.4 | timeout | 272227 |
| warframe | Full3.3dmap | 5627 | 249.5 | timeout | 196684 |
