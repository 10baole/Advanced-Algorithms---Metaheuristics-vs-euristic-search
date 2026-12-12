# JPS vs A* run report

Python 3.13.18 on Linux-6.18.44-fc-v1607-x86_64-with-glibc2.39, 4 CPUs, 15.7 GiB RAM; 3 (DAO, SC1), 1 (Warframe) timed repetitions per query.

## Summary: median [Q1, Q3] per family and algorithm

| family | algorithm | queries | success | valid | length | gap_mean_pct | gap_max_pct | runtime_ms | expanded | generated | checks | peak_kib | peak_kib_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | JPS | 100 | 100 | 100 | 47.06 [23.81, 106] | 1.51e-08 | 1.24e-07 | 0.8086 [0.3747, 2.56] | 12.5 [5, 33.5] | 23.5 [10, 45.5] | 1002 [456.8, 3346] | 11.57 [5.65, 22.97] | 233.5 |
| dao | A* | 100 | 100 | 100 | 47.06 [23.81, 106] | 1.51e-08 | 1.24e-07 | 1.296 [0.2367, 4.896] | 182 [32.75, 744.8] | 458.5 [98, 1714] | 1456 [262, 5958] | 97.44 [29.43, 288.4] | 1.405e+04 |
| sc1 | JPS | 100 | 100 | 100 | 506.1 [253.4, 772.5] | 1.353e-08 | 4.042e-08 | 54.03 [17.62, 121.6] | 302 [85.25, 795.8] | 376.5 [121, 857.8] | 6.549e+04 [2.265e+04, 1.521e+05] | 187 [74.45, 366.9] | 1357 |
| sc1 | A* | 100 | 100 | 100 | 506.1 [253.4, 772.5] | 1.353e-08 | 4.042e-08 | 198.1 [46.87, 499.4] | 2.39e+04 [6046, 5.656e+04] | 5.209e+04 [1.398e+04, 1.239e+05] | 1.912e+05 [4.836e+04, 4.525e+05] | 1.008e+04 [3137, 1.951e+04] | 7.117e+04 |
| warframe | JPS | 100 | 100 | 100 | 110.8 [60.82, 167.8] | 3.173e-10 | 2.604e-08 | 93.84 [31.41, 490] | 2623 [408.5, 2.503e+04] | 4416 [970.2, 3.827e+04] | 1.09e+04 [1973, 8.621e+04] | 2822 [1312, 1.699e+04] | 1.505e+05 |
| warframe | A* | 100 | 100 | 100 | 110.8 [60.82, 167.8] | 3.173e-10 | 2.604e-08 | 2102 [312.3, 8351] | 4.229e+04 [6625, 1.683e+05] | 1.293e+05 [2.211e+04, 4.295e+05] | 1.071e+06 [1.642e+05, 4.261e+06] | 2.31e+04 [5022, 7.307e+04] | 1.462e+05 |

## Per-query JPS / A* ratios (median; < 1 means JPS uses less)

| family | expanded | generated | runtime | checks | memory | length_abs_diff_max |
|---|---|---|---|---|---|---|
| dao | 0.06942 | 0.05124 | 0.6413 | 0.6638 | 0.1193 | 1.08e-12 |
| sc1 | 0.01496 | 0.008415 | 0.2936 | 0.3753 | 0.02317 | 3.865e-12 |
| warframe | 0.1839 | 0.1072 | 0.0917 | 0.02728 | 0.3192 | 5.969e-13 |

## Paired one-sided Wilcoxon signed-rank tests (H1: JPS < A*)

| family | metric | n | jps_lower | statistic | p_one_sided |
|---|---|---|---|---|---|
| dao | ms | 100 | 62 | 1026 | 1.275e-07 |
| dao | expanded | 100 | 97 | 0 | 6.085e-18 |
| dao | peak_kib | 100 | 99 | 1 | 2.008e-18 |
| sc1 | ms | 100 | 84 | 155 | 1.837e-16 |
| sc1 | expanded | 100 | 100 | 0 | 1.948e-18 |
| sc1 | peak_kib | 100 | 100 | 0 | 1.948e-18 |
| warframe | ms | 100 | 95 | 44 | 7.287e-18 |
| warframe | expanded | 100 | 100 | 0 | 1.948e-18 |
| warframe | peak_kib | 100 | 94 | 155 | 1.837e-16 |

## Log-log slopes against optimal length

| family | algorithm | metric | slope |
|---|---|---|---|
| dao | JPS | ms | 1.135 |
| dao | JPS | expanded | 1.019 |
| dao | A* | ms | 1.727 |
| dao | A* | expanded | 1.786 |
| sc1 | JPS | ms | 1.189 |
| sc1 | JPS | expanded | 1.53 |
| sc1 | A* | ms | 2.223 |
| sc1 | A* | expanded | 2.238 |
| warframe | JPS | ms | 1.942 |
| warframe | JPS | expanded | 2.745 |
| warframe | A* | ms | 3.256 |
| warframe | A* | expanded | 3.068 |

## Ablation 1: pruning benefit by optimal-length quartile

| family | quartile | queries | reference_median | expanded_jps_over_astar | runtime_jps_over_astar |
|---|---|---|---|---|---|
| dao | Q1 short | 25 | 11.83 | 0.3636 | 2.43 |
| dao | Q2 | 25 | 34.14 | 0.07071 | 0.7974 |
| dao | Q3 | 25 | 66.25 | 0.06906 | 0.4992 |
| dao | Q4 long | 25 | 303.2 | 0.021 | 0.2718 |
| sc1 | Q1 short | 25 | 135.3 | 0.05943 | 4.02 |
| sc1 | Q2 | 25 | 404.3 | 0.01265 | 0.2735 |
| sc1 | Q3 | 25 | 633.2 | 0.01263 | 0.2496 |
| sc1 | Q4 long | 25 | 959.2 | 0.01438 | 0.1962 |
| warframe | Q2 | 25 | 83.03 | 0.1287 | 0.1511 |
| warframe | Q3 | 25 | 136.5 | 0.2065 | 0.07926 |
| warframe | Q4 long | 25 | 199.7 | 0.1853 | 0.04906 |
| warframe | Q1 short | 25 | 33.92 | 0.25 | 0.3524 |

## Ablation 2: hidden cost of jumping

| family | scanned_per_jump_point | us_per_astar_node | us_per_jump_point | node_speedup | runtime_speedup |
|---|---|---|---|---|---|
| dao | 87.12 | 6.98 | 72.45 | 14.41 | 1.564 |
| sc1 | 239.8 | 8.39 | 196.9 | 66.84 | 3.406 |
| warframe | 3.703 | 47.79 | 26.25 | 5.438 | 10.91 |

## Ablation 3: weighted heuristic f = g + w*h (gap bound (w - 1) * 100 %)

| family | weight | gap_mean_pct | gap_max_pct | suboptimal_queries | expanded_median | checks_median | gap_bound_pct |
|---|---|---|---|---|---|---|---|
| dao | 1 | 1.51e-08 | 1.24e-07 | 0 | 12.5 | 1002 | 0 |
| dao | 1.05 | 0.02866 | 1.266 | 3 | 12.5 | 1002 | 5 |
| dao | 1.1 | 0.0697 | 4.104 | 4 | 12.5 | 1002 | 10 |
| dao | 1.2 | 0.1885 | 9.508 | 8 | 13 | 1002 | 20 |
| dao | 1.5 | 0.647 | 13.98 | 17 | 13 | 973 | 50 |
| dao | 2 | 2.261 | 24.99 | 28 | 13 | 973 | 100 |
| sc1 | 1 | 1.353e-08 | 4.042e-08 | 0 | 302 | 6.549e+04 | 0 |
| sc1 | 1.05 | 0.05108 | 1.623 | 10 | 228.5 | 6.003e+04 | 5 |
| sc1 | 1.1 | 0.1276 | 3.933 | 18 | 181 | 5.761e+04 | 10 |
| sc1 | 1.2 | 0.4088 | 4.977 | 29 | 170 | 5.104e+04 | 20 |
| sc1 | 1.5 | 2.048 | 26.57 | 45 | 152.5 | 4.198e+04 | 50 |
| sc1 | 2 | 4.622 | 26.57 | 56 | 174.5 | 3.948e+04 | 100 |
| warframe | 1 | 3.173e-10 | 2.555e-08 | 0 | 2623 | 1.09e+04 | 0 |
| warframe | 1.05 | 0.44 | 2.701 | 52 | 735.5 | 2816 | 5 |
| warframe | 1.1 | 0.9782 | 4.23 | 68 | 620.5 | 2184 | 10 |
| warframe | 1.2 | 1.673 | 11.99 | 74 | 501 | 1696 | 20 |
| warframe | 1.5 | 3.883 | 22.1 | 84 | 380.5 | 1405 | 50 |
| warframe | 2 | 9.661 | 52.85 | 87 | 291.5 | 1148 | 100 |

## Ablation 4 (3D): jump-length bound of jps3d, held-out tuning queries

| family | limit | queries | solved | gap_max_pct | ms_median | expanded_median | checks_median |
|---|---|---|---|---|---|---|---|
| warframe | 1 | 100 | 100 | 2.49e-08 | 65.49 | 4103 | 6745 |
| warframe | 2 | 100 | 100 | 2.49e-08 | 40.98 | 2638 | 1.286e+04 |
| warframe | 3 | 100 | 100 | 2.49e-08 | 39.04 | 2128 | 1.694e+04 |
| warframe | 4 | 100 | 100 | 2.49e-08 | 39.17 | 1842 | 2.046e+04 |
| warframe | 8 | 100 | 100 | 2.49e-08 | 49.29 | 1370 | 2.927e+04 |
| warframe | 16 | 100 | 100 | 2.49e-08 | 60.82 | 1143 | 3.946e+04 |

## Ablation 4 (3D): jump-length bound of jps3d, reported queries

| family | limit | queries | solved | gap_max_pct | ms_median | expanded_median | checks_median |
|---|---|---|---|---|---|---|---|
| warframe | 1 | 100 | 100 | 2.555e-08 | 78.99 | 3450 | 6004 |
| warframe | 2 | 100 | 100 | 2.555e-08 | 43.17 | 2623 | 1.09e+04 |
| warframe | 3 | 100 | 100 | 2.555e-08 | 39 | 2069 | 1.319e+04 |
| warframe | 4 | 100 | 100 | 2.555e-08 | 36.21 | 1792 | 1.565e+04 |
| warframe | 8 | 100 | 100 | 2.555e-08 | 50.13 | 1208 | 2.451e+04 |
| warframe | 16 | 100 | 100 | 2.555e-08 | 73.45 | 1002 | 3.676e+04 |

## Profiling (longest query per family)

```
[sc1] Query BlackLotus.map #3721, optimal length 1489.7: 372 ms
Time inside jump_straight, jump_diagonal: 95.0%

         7211860 function calls in 1.988 seconds

   Ordered by: internal time
   List reduced from 26 to 8 due to restriction <8>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
  1260736    0.596    0.000    1.374    0.000 common/grid.py:44(free)
  2927145    0.286    0.000    0.286    0.000 {built-in method builtins.len}
    18602    0.281    0.000    1.891    0.000 algorithms/jps/jps.py:81(jump_straight)
  1260613    0.270    0.000    0.396    0.000 common/grid.py:36(width)
  1259470    0.261    0.000    0.382    0.000 common/grid.py:40(height)
   400709    0.231    0.000    1.116    0.000 algorithms/jps/jps.py:70(has_forced)
        1    0.019    0.019    1.988    1.988 algorithms/jps/jps.py:135(plan)
     7490    0.010    0.000    0.016    0.000 algorithms/jps/jps.py:34(octile)



[warframe] Query DB1.3dmap #5219, optimal length 248.7: 1992 ms
Time inside _jump: 53.8%

         7950086 function calls (7905632 primitive calls) in 4.210 seconds

   Ordered by: internal time
   List reduced from 28 to 8 due to restriction <8>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
  1507477    0.885    0.000    1.260    0.000 algorithms/jps/jps3d.py:107(mask_of)
        1    0.876    0.876    4.154    4.154 algorithms/jps/jps3d.py:222(plan)
362967/318513    0.737    0.000    1.967    0.000 algorithms/jps/jps3d.py:177(_jump)
   537478    0.491    0.000    0.765    0.000 algorithms/jps/jps3d.py:71(octile3)
  1780305    0.464    0.000    0.464    0.000 {method 'get' of 'dict' objects}
  1612434    0.163    0.000    0.163    0.000 {built-in method builtins.abs}
   243351    0.150    0.000    0.150    0.000 {built-in method _heapq.heappop}
   537478    0.111    0.000    0.111    0.000 {built-in method builtins.sorted}
```
