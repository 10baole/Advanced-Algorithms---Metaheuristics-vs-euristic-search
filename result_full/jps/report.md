# JPS vs A* run report

Python 3.13.17 on Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.43, 20 CPUs, 31.0 GiB RAM; 1 timed repetitions per query.

## Summary: median [Q1, Q3] per family and algorithm

| family | algorithm | queries | success | valid | length | gap_mean_pct | gap_max_pct | runtime_ms | expanded | generated | checks | peak_kib | peak_kib_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | JPS | 100 | 100 | 100 | 100.1 [27.51, 285] | 1.134e-08 | 1.24e-07 | 1.513 [0.3859, 8.018] | 27.5 [7, 269.2] | 39 [13.5, 300.2] | 2808 [626.8, 1.427e+04] | 24.57 [7.646, 141.9] | 936.2 |
| dao | A* | 100 | 100 | 100 | 100.1 [27.51, 285] | 1.134e-08 | 1.24e-07 | 3.89 [0.2454, 39.93] | 902 [49.5, 8145] | 1788 [154.5, 1.518e+04] | 7216 [396, 6.516e+04] | 389.7 [41.24, 2280] | 2.135e+04 |
| sc1 | JPS | 100 | 100 | 100 | 549.8 [274.9, 768.1] | 1.331e-08 | 3.192e-08 | 41.12 [12.37, 83.61] | 335.5 [69.75, 914.5] | 376.5 [100.5, 1002] | 8.506e+04 [2.505e+04, 1.671e+05] | 202.5 [58.66, 386.3] | 2037 |
| sc1 | A* | 100 | 100 | 100 | 549.8 [274.9, 768.1] | 1.331e-08 | 3.192e-08 | 177.6 [34.89, 326] | 3.312e+04 [6719, 5.849e+04] | 7.269e+04 [1.61e+04, 1.236e+05] | 2.65e+05 [5.375e+04, 4.679e+05] | 1.285e+04 [2974, 2.028e+04] | 1.258e+05 |
| warframe | JPS | 100 | 100 | 100 | 154.2 [102.2, 208.6] | 3.585e-09 | 2.581e-08 | 95.24 [28.56, 353.3] | 6480 [1287, 3.793e+04] | 9318 [1874, 5.375e+04] | 2.11e+04 [3911, 1.248e+05] | 5273 [2822, 2.732e+04] | 1.773e+05 |
| warframe | A* | 100 | 100 | 100 | 154.2 [102.2, 208.6] | 3.585e-09 | 2.581e-08 | 412.1 [39.16, 2543] | 8120 [797.5, 4.813e+04] | 4.057e+04 [5633, 2.074e+05] | 2.002e+05 [1.886e+04, 1.146e+06] | 1.087e+04 [1623, 4.306e+04] | 2.281e+05 |

## Per-query JPS / A* ratios (median; < 1 means JPS uses less)

| family | expanded | generated | runtime | checks | memory | length_abs_diff_max |
|---|---|---|---|---|---|---|
| dao | 0.04151 | 0.02828 | 0.3608 | 0.3666 | 0.07613 | 2.387e-12 |
| sc1 | 0.01361 | 0.007164 | 0.2852 | 0.3696 | 0.0188 | 5.23e-12 |
| warframe | 0.8676 | 0.2527 | 0.2093 | 0.1247 | 0.7137 | 3.695e-13 |

## Paired one-sided Wilcoxon signed-rank tests (H1: JPS < A*)

| family | metric | n | jps_lower | statistic | p_one_sided |
|---|---|---|---|---|---|
| dao | ms | 100 | 71 | 595 | 1.612e-11 |
| dao | expanded | 100 | 99 | 0 | 2.847e-18 |
| dao | peak_kib | 100 | 99 | 1 | 2.008e-18 |
| sc1 | ms | 100 | 88 | 99 | 3.672e-17 |
| sc1 | expanded | 100 | 100 | 0 | 1.948e-18 |
| sc1 | peak_kib | 100 | 100 | 0 | 1.948e-18 |
| warframe | ms | 100 | 82 | 277 | 5.405e-15 |
| warframe | expanded | 100 | 82 | 593 | 1.538e-11 |
| warframe | peak_kib | 100 | 63 | 975 | 4.927e-08 |

## Log-log slopes against optimal length

| family | algorithm | metric | slope |
|---|---|---|---|
| dao | JPS | ms | 1.15 |
| dao | JPS | expanded | 1.322 |
| dao | A* | ms | 1.727 |
| dao | A* | expanded | 1.824 |
| sc1 | JPS | ms | 1.443 |
| sc1 | JPS | expanded | 1.917 |
| sc1 | A* | ms | 2.405 |
| sc1 | A* | expanded | 2.38 |
| warframe | JPS | ms | 1.643 |
| warframe | JPS | expanded | 2.633 |
| warframe | A* | ms | 2.541 |
| warframe | A* | expanded | 2.435 |

## Ablation 1: pruning benefit by optimal-length quartile

| family | quartile | queries | reference_median | expanded_jps_over_astar | runtime_jps_over_astar |
|---|---|---|---|---|---|
| dao | Q3 | 25 | 186.6 | 0.03352 | 0.2474 |
| dao | Q4 long | 25 | 542.4 | 0.03635 | 0.2693 |
| dao | Q1 short | 25 | 11.07 | 0.25 | 2.552 |
| dao | Q2 | 25 | 57.38 | 0.05533 | 0.7354 |
| sc1 | Q1 short | 25 | 137.6 | 0.02265 | 0.9303 |
| sc1 | Q2 | 25 | 458.9 | 0.01163 | 0.2663 |
| sc1 | Q3 | 25 | 674.1 | 0.01154 | 0.2422 |
| sc1 | Q4 long | 25 | 928.9 | 0.01393 | 0.1961 |
| warframe | Q3 | 25 | 184.7 | 0.8924 | 0.1512 |
| warframe | Q4 long | 25 | 227.2 | 0.9129 | 0.1537 |
| warframe | Q2 | 25 | 120.5 | 0.9128 | 0.3126 |
| warframe | Q1 short | 25 | 67.93 | 0.7229 | 0.4719 |

## Ablation 2: hidden cost of jumping

| family | scanned_per_jump_point | us_per_astar_node | us_per_jump_point | node_speedup | runtime_speedup |
|---|---|---|---|---|---|
| dao | 71.7 | 4.76 | 43.84 | 24.09 | 2.771 |
| sc1 | 253.4 | 5.405 | 131.9 | 73.46 | 3.508 |
| warframe | 3.477 | 53.17 | 13.87 | 1.153 | 4.779 |

## Ablation 3: weighted heuristic f = g + w*h (gap bound (w - 1) * 100 %)

| family | weight | gap_mean_pct | gap_max_pct | suboptimal_queries | expanded_median | checks_median | gap_bound_pct |
|---|---|---|---|---|---|---|---|
| dao | 1 | 1.134e-08 | 1.24e-07 | 0 | 27.5 | 2808 | 0 |
| dao | 1.05 | 0.009848 | 0.4003 | 5 | 27 | 2640 | 5 |
| dao | 1.1 | 0.02783 | 1.034 | 7 | 27 | 2626 | 10 |
| dao | 1.2 | 0.3985 | 8.254 | 16 | 26 | 2626 | 20 |
| dao | 1.5 | 0.9865 | 11.06 | 24 | 24.5 | 2200 | 50 |
| dao | 2 | 1.767 | 28.54 | 30 | 24.5 | 2256 | 100 |
| sc1 | 1 | 1.331e-08 | 3.192e-08 | 0 | 335.5 | 8.506e+04 | 0 |
| sc1 | 1.05 | 0.04235 | 1.568 | 10 | 299.5 | 6.74e+04 | 5 |
| sc1 | 1.1 | 0.1702 | 3.069 | 19 | 249.5 | 6.258e+04 | 10 |
| sc1 | 1.2 | 0.4557 | 6.172 | 25 | 229.5 | 5.085e+04 | 20 |
| sc1 | 1.5 | 1.591 | 15.25 | 42 | 182.5 | 4.351e+04 | 50 |
| sc1 | 2 | 3.845 | 25.62 | 56 | 174.5 | 4.313e+04 | 100 |
| warframe | 1 | 3.585e-09 | 2.581e-08 | 0 | 6480 | 2.11e+04 | 0 |
| warframe | 1.05 | 0.5164 | 3.252 | 50 | 1318 | 3858 | 5 |
| warframe | 1.1 | 1.021 | 4.795 | 74 | 1036 | 3550 | 10 |
| warframe | 1.2 | 1.791 | 7.966 | 81 | 984 | 3064 | 20 |
| warframe | 1.5 | 4.29 | 15.29 | 92 | 581.5 | 2006 | 50 |
| warframe | 2 | 7.703 | 36.69 | 94 | 674 | 1895 | 100 |

## Ablation 4 (3D): jump-length bound of jps3d, held-out tuning queries

| family | limit | queries | solved | gap_max_pct | ms_median | expanded_median | checks_median |
|---|---|---|---|---|---|---|---|
| warframe | 1 | 100 | 100 | 2.224e-08 | 51.78 | 5326 | 8867 |
| warframe | 2 | 100 | 100 | 2.224e-08 | 46.28 | 3814 | 1.492e+04 |
| warframe | 3 | 100 | 100 | 2.224e-08 | 48.18 | 3026 | 2.006e+04 |
| warframe | 4 | 100 | 100 | 2.224e-08 | 46.55 | 2557 | 2.476e+04 |
| warframe | 8 | 100 | 100 | 2.224e-08 | 57.69 | 1742 | 3.723e+04 |
| warframe | 16 | 100 | 100 | 2.224e-08 | 73.12 | 1566 | 5.95e+04 |

## Ablation 4 (3D): jump-length bound of jps3d, reported queries

| family | limit | queries | solved | gap_max_pct | ms_median | expanded_median | checks_median |
|---|---|---|---|---|---|---|---|
| warframe | 1 | 100 | 100 | 2.581e-08 | 52.37 | 9742 | 1.311e+04 |
| warframe | 2 | 100 | 100 | 2.581e-08 | 53.15 | 6480 | 2.11e+04 |
| warframe | 3 | 100 | 100 | 2.581e-08 | 58.49 | 4774 | 2.528e+04 |
| warframe | 4 | 100 | 100 | 2.581e-08 | 60.97 | 4146 | 3.544e+04 |
| warframe | 8 | 100 | 100 | 2.581e-08 | 75.05 | 2816 | 5.478e+04 |
| warframe | 16 | 100 | 100 | 2.581e-08 | 89.96 | 1866 | 8.443e+04 |

## Profiling (longest query per family)

```
[sc1] Query ArcticStation.map #4102, optimal length 1641.9: 461 ms
Time inside jump_straight, jump_diagonal: 96.5%

         15129337 function calls in 2.282 seconds

   Ordered by: internal time
   List reduced from 26 to 8 due to restriction <8>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
  2655845    0.709    0.000    1.595    0.000 common/grid.py:44(free)
    29795    0.316    0.000    2.194    0.000 algorithms/jps/jps.py:81(jump_straight)
  2653076    0.315    0.000    0.450    0.000 common/grid.py:36(width)
  6163341    0.311    0.000    0.311    0.000 {built-in method builtins.len}
  2645791    0.303    0.000    0.436    0.000 common/grid.py:40(height)
   853749    0.271    0.000    1.298    0.000 algorithms/jps/jps.py:70(has_forced)
        1    0.018    0.018    2.282    2.282 algorithms/jps/jps.py:135(plan)
    11386    0.009    0.000    0.014    0.000 algorithms/jps/jps.py:34(octile)



[warframe] Query Full3.3dmap #5627, optimal length 249.5: 2877 ms
Time inside _jump: 51.5%

         11045945 function calls (10934660 primitive calls) in 4.349 seconds

   Ordered by: internal time
   List reduced from 28 to 8 due to restriction <8>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.938    0.938    4.245    4.245 algorithms/jps/jps3d.py:222(plan)
  2168895    0.781    0.000    1.302    0.000 algorithms/jps/jps3d.py:107(mask_of)
579913/468628    0.690    0.000    1.935    0.000 algorithms/jps/jps3d.py:177(_jump)
  2560221    0.656    0.000    0.656    0.000 {method 'get' of 'dict' objects}
   725760    0.408    0.000    0.612    0.000 algorithms/jps/jps3d.py:71(octile3)
   289751    0.382    0.000    0.382    0.000 {built-in method _heapq.heappop}
  2177280    0.119    0.000    0.119    0.000 {built-in method builtins.abs}
        1    0.104    0.104    4.349    4.349 algorithms/jps/jps.py:135(plan)
```
