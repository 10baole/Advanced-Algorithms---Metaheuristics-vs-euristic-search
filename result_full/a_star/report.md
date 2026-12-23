# A* study run report

Python 3.13.17 on Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43, 20 CPUs, 31.0 GiB RAM; 1 timed repetitions per query.

## Summary

| family | algorithm | queries | success | valid | length | gap_mean_pct | gap_max_pct | runtime_ms | expanded | generated | checks | peak_kib |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | A* | 100 | 100 | 100 | 100.1 [27.51, 285] | 1.134e-08 | 1.24e-07 | 4.28 [0.2763, 41.93] | 902 [49.5, 8145] | 1788 [154.5, 1.518e+04] | 7216 [396, 6.516e+04] | 389.8 [41.24, 2280] |
| sc1 | A* | 100 | 100 | 100 | 549.8 [274.9, 768.1] | 1.331e-08 | 3.192e-08 | 182.9 [41.47, 343.1] | 3.312e+04 [6719, 5.849e+04] | 7.269e+04 [1.61e+04, 1.236e+05] | 2.65e+05 [5.375e+04, 4.679e+05] | 1.285e+04 [2974, 2.028e+04] |
| warframe | A* | 100 | 100 | 100 | 154.2 [102.2, 208.6] | 3.585e-09 | 2.581e-08 | 417.8 [40.28, 2558] | 8120 [797.5, 4.813e+04] | 4.057e+04 [5633, 2.074e+05] | 2.002e+05 [1.886e+04, 1.146e+06] | 1.087e+04 [1623, 4.306e+04] |

## Log-log scaling

| family | algorithm | metric | slope |
|---|---|---|---|
| dao | A* | ms | 1.672 |
| dao | A* | expanded | 1.824 |
| sc1 | A* | ms | 2.386 |
| sc1 | A* | expanded | 2.38 |
| warframe | A* | ms | 2.515 |
| warframe | A* | expanded | 2.435 |
