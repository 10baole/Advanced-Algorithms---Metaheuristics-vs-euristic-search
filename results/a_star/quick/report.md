# A* study run report

Python 3.15.3 on Windows-11-10.0.26300-SP0, 24 CPUs, 15.5 GiB RAM; 1 timed repetitions per query.

## Summary

| family | algorithm | queries | success | valid | length | gap_mean_pct | gap_max_pct | runtime_ms | expanded | generated | checks | peak_kib |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | A* | 15 | 15 | 15 | 2.414 [2, 3.414] | 7.61e-08 | 1.678e-07 | 0.0267 [0.0246, 0.03305] | 2 [2, 3] | 14 [12, 17] | 16 [16, 24] | 5.227 [4.949, 5.879] |
| sc1 | A* | 15 | 15 | 15 | 2.828 [2.207, 3] | 6.783e-08 | 1.678e-07 | 0.0287 [0.02785, 0.02915] | 2 [2, 3] | 14 [13, 15] | 16 [16, 24] | 5.156 [5.023, 5.375] |
| warframe | A* | 15 | 15 | 15 | 135.8 [61.29, 346.2] | 2.651e-09 | 1.886e-08 | 330.2 [35.14, 6951] | 7989 [816.5, 1.412e+05] | 3.796e+04 [5447, 6.878e+05] | 1.994e+05 [2.063e+04, 3.648e+06] | 8978 [1573, 1.801e+05] |

## Log-log scaling

| family | algorithm | metric | slope |
|---|---|---|---|
| dao | A* | ms | 0.4304 |
| dao | A* | expanded | 0.8927 |
| sc1 | A* | ms | 0.3178 |
| sc1 | A* | expanded | 0.8072 |
| warframe | A* | ms | 2.849 |
| warframe | A* | expanded | 2.792 |
