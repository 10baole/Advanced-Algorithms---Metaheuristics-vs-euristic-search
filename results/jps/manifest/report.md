# JPS vs A* run report

Python 3.13.11 on Linux-7.0.0-44-generic-x86_64-with-glibc2.39, 32 CPUs, 31.1 GiB RAM; 1 timed repetitions per query.

## Summary: median [Q1, Q3] per family and algorithm

| family | algorithm | queries | success | valid | length | gap_mean_pct | gap_max_pct | runtime_ms | expanded | generated | checks | peak_kib | peak_kib_max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| dao | JPS | 100 | 100 | 100 | 47.06 [23.81, 106] | 1.51e-08 | 1.24e-07 | 0.6203 [0.3296, 2.026] | 12.5 [5, 33.5] | 23.5 [10, 45.5] | 1002 [456.8, 3346] | 11.57 [5.65, 22.97] | 233.5 |
| dao | A* | 100 | 100 | 100 | 47.06 [23.81, 106] | 1.51e-08 | 1.24e-07 | 1.148 [0.2503, 4.157] | 182 [32.75, 744.8] | 458.5 [98, 1714] | 1456 [262, 5958] | 97.44 [29.43, 288.4] | 1.405e+04 |
| sc1 | JPS | 100 | 100 | 100 | 506.1 [253.4, 772.5] | 1.353e-08 | 4.042e-08 | 38.92 [13.59, 92.81] | 302 [85.25, 795.8] | 376.5 [121, 857.8] | 6.549e+04 [2.265e+04, 1.521e+05] | 187 [74.45, 366.9] | 1357 |
| sc1 | A* | 100 | 100 | 100 | 506.1 [253.4, 772.5] | 1.353e-08 | 4.042e-08 | 151.5 [36.67, 372.8] | 2.39e+04 [6046, 5.656e+04] | 5.209e+04 [1.398e+04, 1.239e+05] | 1.912e+05 [4.836e+04, 4.525e+05] | 1.008e+04 [3137, 1.951e+04] | 7.117e+04 |
| warframe | JPS | 100 | 100 | 100 | 110.8 [60.82, 167.8] | 3.173e-10 | 2.604e-08 | 77.53 [26.81, 372.3] | 2623 [408.5, 2.503e+04] | 4416 [970.2, 3.827e+04] | 1.09e+04 [1973, 8.621e+04] | 2822 [1312, 1.699e+04] | 1.505e+05 |
| warframe | A* | 100 | 100 | 100 | 110.8 [60.82, 167.8] | 3.173e-10 | 2.604e-08 | 212.7 [17.53, 1979] | 3282 [294.5, 2.986e+04] | 1.79e+04 [2153, 1.499e+05] | 8.216e+04 [6536, 7.621e+05] | 4889 [748.8, 3.621e+04] | 1.866e+05 |

## Per-query JPS / A* ratios (median; < 1 means JPS uses less)

| family | expanded | generated | runtime | checks | memory | length_abs_diff_max |
|---|---|---|---|---|---|---|
| dao | 0.06942 | 0.05124 | 0.5672 | 0.6638 | 0.1193 | 1.08e-12 |
| sc1 | 0.01496 | 0.008415 | 0.2835 | 0.3753 | 0.02317 | 3.865e-12 |
| warframe | 0.8498 | 0.2812 | 0.2865 | 0.1328 | 0.6775 | 5.4e-13 |

## Paired one-sided Wilcoxon signed-rank tests (H1: JPS < A*)

| family | metric | n | jps_lower | statistic | p_one_sided |
|---|---|---|---|---|---|
| dao | ms | 100 | 67 | 815 | 2.057e-09 |
| dao | expanded | 100 | 97 | 0 | 6.085e-18 |
| dao | peak_kib | 100 | 99 | 1 | 2.008e-18 |
| sc1 | ms | 100 | 84 | 155 | 1.837e-16 |
| sc1 | expanded | 100 | 100 | 0 | 1.948e-18 |
| sc1 | peak_kib | 100 | 100 | 0 | 1.948e-18 |
| warframe | ms | 100 | 76 | 565 | 7.968e-12 |
| warframe | expanded | 100 | 86 | 549.5 | 5.513e-12 |
| warframe | peak_kib | 100 | 68 | 959 | 3.634e-08 |

## Log-log slopes against optimal length

| family | algorithm | metric | slope |
|---|---|---|---|
| dao | JPS | ms | 1.083 |
| dao | JPS | expanded | 1.019 |
| dao | A* | ms | 1.603 |
| dao | A* | expanded | 1.786 |
| sc1 | JPS | ms | 1.109 |
| sc1 | JPS | expanded | 1.53 |
| sc1 | A* | ms | 2.175 |
| sc1 | A* | expanded | 2.238 |
| warframe | JPS | ms | 1.894 |
| warframe | JPS | expanded | 2.745 |
| warframe | A* | ms | 2.611 |
| warframe | A* | expanded | 2.543 |

## Ablation 1: pruning benefit by optimal-length quartile

| family | quartile | queries | reference_median | expanded_jps_over_astar | runtime_jps_over_astar |
|---|---|---|---|---|---|
| dao | Q1 short | 25 | 11.83 | 0.3636 | 1.853 |
| dao | Q2 | 25 | 34.14 | 0.07071 | 0.6217 |
| dao | Q3 | 25 | 66.25 | 0.06906 | 0.546 |
| dao | Q4 long | 25 | 303.2 | 0.021 | 0.2531 |
| sc1 | Q1 short | 25 | 135.3 | 0.05943 | 3.705 |
| sc1 | Q2 | 25 | 404.3 | 0.01265 | 0.2591 |
| sc1 | Q3 | 25 | 633.2 | 0.01263 | 0.2526 |
| sc1 | Q4 long | 25 | 959.2 | 0.01438 | 0.2069 |
| warframe | Q2 | 25 | 83.03 | 0.7696 | 0.5238 |
| warframe | Q3 | 25 | 136.5 | 0.8662 | 0.1949 |
| warframe | Q4 long | 25 | 199.7 | 0.9219 | 0.1475 |
| warframe | Q1 short | 25 | 33.92 | 0.6844 | 0.8987 |

## Ablation 2: hidden cost of jumping

| family | scanned_per_jump_point | us_per_astar_node | us_per_jump_point | node_speedup | runtime_speedup |
|---|---|---|---|---|---|
| dao | 87.12 | 6.235 | 59.27 | 14.41 | 1.763 |
| sc1 | 239.8 | 6.238 | 146.7 | 66.84 | 3.528 |
| warframe | 3.703 | 66 | 20.76 | 1.177 | 3.491 |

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
| warframe | 1 | 100 | 100 | 2.49e-08 | 47.9 | 4103 | 6745 |
| warframe | 2 | 100 | 100 | 2.49e-08 | 32.34 | 2638 | 1.286e+04 |
| warframe | 3 | 100 | 100 | 2.49e-08 | 33.76 | 2128 | 1.694e+04 |
| warframe | 4 | 100 | 100 | 2.49e-08 | 35.14 | 1842 | 2.046e+04 |
| warframe | 8 | 100 | 100 | 2.49e-08 | 42.65 | 1370 | 2.927e+04 |
| warframe | 16 | 100 | 100 | 2.49e-08 | 55.24 | 1143 | 3.946e+04 |

## Ablation 4 (3D): jump-length bound of jps3d, reported queries

| family | limit | queries | solved | gap_max_pct | ms_median | expanded_median | checks_median |
|---|---|---|---|---|---|---|---|
| warframe | 1 | 100 | 100 | 2.555e-08 | 22.65 | 3450 | 6004 |
| warframe | 2 | 100 | 100 | 2.555e-08 | 23.73 | 2623 | 1.09e+04 |
| warframe | 3 | 100 | 100 | 2.555e-08 | 30.11 | 2069 | 1.319e+04 |
| warframe | 4 | 100 | 100 | 2.555e-08 | 29.97 | 1792 | 1.565e+04 |
| warframe | 8 | 100 | 100 | 2.555e-08 | 39.6 | 1208 | 2.451e+04 |
| warframe | 16 | 100 | 100 | 2.555e-08 | 53.49 | 1002 | 3.676e+04 |

## Profiling (longest query per family)

```
[sc1] Query BlackLotus.map #3721, optimal length 1489.7: 242 ms
Time inside jump_straight, jump_diagonal: 95.8%

         7211860 function calls in 1.360 seconds

   Ordered by: internal time
   List reduced from 26 to 8 due to restriction <8>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
  1260736    0.406    0.000    0.927    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/common/grid.py:44(free)
    18602    0.203    0.000    1.294    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps.py:81(jump_straight)
  2927145    0.188    0.000    0.188    0.000 {built-in method builtins.len}
  1260613    0.182    0.000    0.265    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/common/grid.py:36(width)
  1259470    0.176    0.000    0.256    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/common/grid.py:40(height)
   400709    0.163    0.000    0.761    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps.py:70(has_forced)
        1    0.012    0.012    1.360    1.360 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps.py:135(plan)
     7490    0.007    0.000    0.011    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps.py:34(octile)



[warframe] Query DB1.3dmap #5219, optimal length 248.7: 1486 ms
Time inside _jump: 54.0%

         7950086 function calls (7905632 primitive calls) in 3.184 seconds

   Ordered by: internal time
   List reduced from 28 to 8 due to restriction <8>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
  1507477    0.716    0.000    0.961    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps3d.py:107(mask_of)
        1    0.651    0.651    3.139    3.139 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps3d.py:222(plan)
362967/318513    0.582    0.000    1.514    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps3d.py:177(_jump)
   537478    0.364    0.000    0.559    0.000 /home/olwenyu/HCMUT/hk261/gtnc/Advanced-Algorithms---Metaheuristics-vs-euristic-search/algorithms/jps/jps3d.py:71(octile3)
  1780305    0.302    0.000    0.302    0.000 {method 'get' of 'dict' objects}
   243351    0.118    0.000    0.118    0.000 {built-in method _heapq.heappop}
  1612434    0.108    0.000    0.108    0.000 {built-in method builtins.abs}
   264649    0.088    0.000    0.088    0.000 {built-in method _heapq.heappush}
```
