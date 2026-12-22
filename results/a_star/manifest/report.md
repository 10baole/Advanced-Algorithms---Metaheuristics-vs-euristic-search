# A* study run report

Python 3.13.11 on Linux-7.0.0-44-generic-x86_64-with-glibc2.39, 32 CPUs, 31.1 GiB RAM; 1 timed repetitions per query.

## Summary

| family | algorithm | queries | success | valid | length | gap_mean_pct | gap_max_pct | runtime_ms | expanded | generated | checks | peak_kib |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | A* | 100 | 100 | 100 | 47.06 [23.81, 106] | 1.51e-08 | 1.24e-07 | 1.012 [0.2157, 3.993] | 182 [32.75, 744.8] | 458.5 [98, 1714] | 1456 [262, 5958] | 97.44 [29.43, 288.4] |
| sc1 | A* | 100 | 100 | 100 | 506.1 [253.4, 772.5] | 1.353e-08 | 4.042e-08 | 150.5 [36.7, 375.9] | 2.39e+04 [6046, 5.656e+04] | 5.209e+04 [1.398e+04, 1.239e+05] | 1.912e+05 [4.836e+04, 4.525e+05] | 1.008e+04 [3137, 1.951e+04] |
| warframe | A* | 100 | 100 | 100 | 110.8 [60.82, 167.8] | 3.173e-10 | 2.604e-08 | 223.6 [23.67, 1994] | 3282 [294.5, 2.986e+04] | 1.79e+04 [2153, 1.499e+05] | 8.216e+04 [6536, 7.621e+05] | 4889 [748.8, 3.621e+04] |

## Log-log scaling

| family | algorithm | metric | slope |
|---|---|---|---|
| dao | A* | ms | 1.639 |
| dao | A* | expanded | 1.786 |
| sc1 | A* | ms | 2.06 |
| sc1 | A* | expanded | 2.238 |
| warframe | A* | ms | 2.545 |
| warframe | A* | expanded | 2.543 |
