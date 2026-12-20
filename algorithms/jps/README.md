# Jump Point Search (JPS) on 2D grids and 3D voxel grids

Contribution to Advanced Algorithms Topic 4 (*Metaheuristics (ACO/GA/PSO) vs heuristic search*). JPS (Harabor & Grastien, AAAI 2011) with the no-corner-cutting rules of the ICAPS 2014 paper is implemented in pure Python in `algorithms/jps/jps.py`, and extended to 26-connected voxel grids in `algorithms/jps/jps3d.py`. It is compared with the team A* (`algorithms/a_star/a_star.py`) on all 300 queries of the shared scenario manifest: Dragon Age: Origins (DAO) and StarCraft (SC1) in 2D, Warframe voxels in 3D, 10 maps × 10 queries each.

**Scope.** Uniform-cost grids without corner cutting: 8-connected in 2D, 26-connected in 3D (a move must clear every voxel of its bounding box).

## Files

| Path | Content |
|---|---|
| `algorithms/jps/jps.py` | `plan(grid, start, goal, config, trace=None) -> SearchResult`; 3D endpoints are delegated to `jps3d` |
| `algorithms/jps/jps3d.py` | 3D JPS: generated forced-neighbour tables, bounded jumps |
| `benchmarks/jps_study.py` | manifest loading and checks, timed runs, summaries, Wilcoxon tests, ablations, weight sweep, profiling |
| `benchmarks/manifests/scenario-manifest.csv` | shared queries exported by the Theta* benchmark (seed 2026) |
| `scripts/run_jps_benchmark.py` | command-line entry point |
| `visualization/jps.py` | search-footprint illustration |
| `visualization/scaling.py` | shared log–log benchmark plots |
| `tests/test_jps.py` | pytest suite |
| `results/jps/full/` | committed tables, figures and metadata of the reported run |

## Usage

```sh
bash scripts/setup.sh
python scripts/download_benchmarks.py        # or unpack into data/<family>-map, data/<family>-scen, data/voxels/warframe
python -m pytest tests/test_jps.py
python scripts/run_jps_benchmark.py --quick    # 3 maps x 5 queries per family, 1 repetition
python scripts/run_jps_benchmark.py            # all 300 queries, 3 repetitions (about 3-4 h, mostly A* on Warframe)
python scripts/run_jps_benchmark.py --families warframe --repeats 1 --output results/jps/3d   # 3D only, about 1.5 h
python scripts/run_jps_benchmark.py --families dao sc1 --output results/jps/2d   # 2D only, about 15 min
python scripts/run_algorithm.py jps --family warframe --map Simple --scenario-index 3
```

Without `--output`, a run writes to `results/jps/full/` (or `results/jps/quick/`), the committed folder; give partial runs their own `--output`.

```python
from algorithms.registry import get_algorithm
from common.grid import Grid2D
from common.types import Config

result = get_algorithm("jps")(Grid2D.from_file("data/dao-map/arena.map"), (1, 13), (6, 9), Config(timeout=30))

from common.voxel import parse_voxel_map
voxels = parse_voxel_map(open("data/voxels/warframe/Simple.3dmap").read())
result3d = get_algorithm("jps")(voxels, start_xyz, goal_xyz, Config(timeout=30))   # same call in 3D
```

Output of a run (`results/jps/<full|quick>/`):

- `raw.csv`: every timed repetition, with the columns of `benchmarks.benchmark.measure` plus `family`, `dimension`, `peak_kib`;
- `queries.csv`: one row per algorithm and query, median runtime and IQR, `gap_pct`;
- `summary.csv`, `ratios.csv`, `wilcoxon.csv`, `scaling.csv`;
- `ablation-length.csv`, `ablation-jump-cost.csv`, `weight-sweep.csv`, `weight-summary.csv`, `jump-limit-holdout.csv`, `jump-limit-holdout-summary.csv` (3D tuning set), `jump-limit-sweep.csv`, `jump-limit-summary.csv` (3D reported set), `profile.txt`;
- `common/jps_results.csv`, `common/a_star_results.csv`: shared `benchmarks.metrics.BenchmarkResult` schema (plus `family`) for downstream analysis;
- `illustration.png`, `loglog.png`, `metadata.json` (arguments, hardware, library versions) and `report.md` (all tables of the run).

## Problem and complexity

- **Input:** an H × W grid (or W × H × D voxel box) with blocked cells, a start s and a goal t (both free).
- **Graph:** vertices are free cells; each cell links to up to 8 neighbours, cost 1 for straight and √2 for diagonal moves. A diagonal move (x, y) → (x+dx, y+dy) is legal only if (x+dx, y) and (x, y+dy) are both free (no corner cutting). This is the rule behind the MovingAI `.scen` optimal lengths and is shared by every planner in the repository. In 3D each voxel has up to 26 neighbours with costs 1, √2 and √3, and a move is legal only if every voxel of its bounding box is free (no edge or corner cutting), the rule of the Warframe `.3dscen` lengths.
- **Output:** a path ⟨s, …, t⟩ of legal moves minimising the sum of move costs, or "unreachable".
- **Hardness:** single-source shortest path with positive weights, in **P**. A* with a consistent heuristic solves it in O(|E| + |V| log |V|) with |E| ≤ 8|V| (26|V| in 3D).
- **Heuristic:** octile distance h = max(Δx, Δy) + (√2 − 1)·min(Δx, Δy) in 2D; in 3D, with sorted deltas d₁ ≥ d₂ ≥ d₃, h = √3·d₃ + √2·(d₂ − d₃) + (d₁ − d₂). Both are the exact cost on an empty grid, hence admissible and consistent.

## Algorithm and correctness

Uniform grids contain many symmetric optimal paths that differ only in the order of straight and diagonal moves. JPS keeps one canonical (diagonal-first) representative: it prunes neighbours to natural and forced ones and runs in one direction until a *jump point*. Only jump points enter OPEN.

| Arrival at x | Natural neighbours | Forced neighbours (no corner cutting) |
|---|---|---|
| Straight | the cell ahead | if the cell behind-beside is blocked and the side cell is free: the side cell, and the forward diagonal on that side |
| Diagonal | (dx, 0), (0, dy), (dx, dy) | none (the diagonal would be illegal) |

```
JPS(s, t):
  OPEN ← {s}; g(s) ← 0; dir(s) ← ∅; CLOSED ← ∅
  while OPEN ≠ ∅:
    x ← pop(OPEN)                         # smallest f = g + w·h, ties by smaller h
    if x ∈ CLOSED: continue               # lazy deletion
    if x = t: return interpolate(path(t))
    CLOSED ← CLOSED ∪ {x}
    for d in successor_dirs(x, dir(x)):   # all 8 at s, otherwise natural + forced
      y ← jump(x, d, t)                   # stops at t, at a cell with a forced neighbour,
      if y = ∅ or y ∈ CLOSED: continue    # or (diagonal) when a straight jump from it succeeds
      if g(x) + octile(x, y) < g(y):
        g(y) ← g(x) + octile(x, y); parent(y) ← x; dir(y) ← d
        push(OPEN, y, g(y) + w·h(y))
  return UNREACHABLE
```

- **Invariants.** (I1) Every y in OPEN has g(y) equal to the cost of a legal path s → y through jump points, each segment straight or at 45°. (I2) With a consistent h and w = 1, a cell's g is optimal on the jump-point graph when it is first popped, so each cell is expanded at most once.
- **Termination.** The loop stops when t is popped or OPEN is empty; each cell is expanded at most once and each jump walks a finite number of cells.
- **Optimality.** Following Harabor & Grastien (2011, Theorem 1), adapted to no corner cutting: every turning point of an optimal diagonal-first path is a jump point, so A* on the jump-point graph returns the optimal cost. `tests/test_jps.py` checks this against `benchmarks.exact.grid_optimum` on 500 random grids, 5 corner cases and the demo fixture, and the study checks it on all 200 manifest queries.
- **Guarantee.** Complete and optimal for w = 1; bounded-suboptimal (cost ≤ w × optimum) for w > 1.

### Extension to 3D (`jps3d.py`)

The papers give hand-derived forced-neighbour rules for 2D only. With 26 arrival directions the 3D tables are generated from the definition of Harabor & Grastien (2011, §3) instead:

- **Pruning.** When x is reached from parent p by direction d, a neighbour n of x is pruned if some path p → n inside the 3 × 3 × 3 block around x, avoiding x, costs no more than p → x → n (strictly less when d is diagonal). The test is a small Dijkstra on the block; its result depends only on the 26 occupancy bits around x and on d, so it is cached per pattern (`successors`).
- **Natural and forced.** The natural successors of d are its non-zero sub-vectors (1, 3 or 7 directions). Any surviving neighbour outside that set is forced, and a cell with a forced neighbour is a jump point.
- **Jumping.** As in 2D, a jump along d stops at the goal or at a cell with a forced neighbour; a 2- or 3-component diagonal also stops where a jump along one of its lower-dimensional sub-directions succeeds.
- **Bounded jumps.** In open 3D space a body-diagonal jump launches 6 sub-jumps at every step, so the number of scanned voxels explodes (one Warframe query scanned 75 million voxels and timed out). Each jump therefore stops after at most `JUMP_LIMIT = 2` steps and returns the current voxel as a jump point. This only adds nodes: a voxel reached along d with no forced neighbour has exactly the natural successors the jump would still explore, so optimality is unchanged. Occupancy masks are also memoised per search. Ablation 4 measures the effect of the bound.
- **Checks.** `tests/test_jps.py` compares JPS-3D with `grid_optimum` on random voxel boxes for bounds 1, 3, 8 and ∞ (and 10 500 further random instances were checked during development), and the study checks the `.3dscen` length of all 100 Warframe queries.

## Time and memory complexity

|J| is the number of generated jump points and L = max(H, W) (max(W, H, D) in 3D).

| Component | Data structure | A* | JPS |
|---|---|---|---|
| OPEN | binary heap (`heapq`), lazy deletion | ≤ 8\|V\| entries, O(log \|V\|) per operation | ≤ 8\|J\| entries, O(log \|J\|) per operation |
| CLOSED, g, parent | hash set / dict | O(\|V\|) | O(\|J\|) |
| Successor generation | 8 (26) neighbour checks | O(1) per node | O(L) per straight jump, O(L²) per diagonal jump in 2D and O(L³) per body-diagonal jump in 3D (worst case); with the jump bound B, O(B), O(B²), O(B³) |

- **Worst-case time:** A* is O(|V| log |V|); JPS is O(|J| log |J| + S), where S is the number of scanned cells. S is only bounded by O(|J|·|V|) because a cell can be rescanned, so the worst case is no better than A*; the gain is empirical.
- **Memory:** the read-only grid O(|V|) is shared; the search state is O(|V|) for A* and O(|J|) for JPS, plus in 3D the memoised occupancy masks of the scanned voxels (counted in the measured peak).

## Experimental setup

| Item | Value |
|---|---|
| Queries | `benchmarks/manifests/scenario-manifest.csv`: 10 maps × 10 queries for DAO, SC1 and Warframe (300), stratified by optimal length (Warframe: optimal length ≤ 250), seed 2026. Map SHA-256, endpoints and reference lengths are checked against `data/` before running |
| Baseline | team A* (`algorithms/a_star`), same moves and octile heuristic, ties by smaller h |
| Runtime | 3 timed searches per query (seeds 2026–2028), median reported; map parsing and validation are outside the timed region |
| Memory | one extra untimed search under `tracemalloc` (`benchmark.peak_memory`): OPEN, CLOSED, g, parent; the grid is excluded |
| Timeout | 120 s cooperative budget per search |
| Tuning | JPS-3D jump bound only, on 100 held-out Warframe queries disjoint from the manifest (seed 2027); w is an ablation, not tuned |
| Validation | `benchmark.validate`: endpoints, every step collision-free without corner cutting, reported length |
| Counters | `expanded` = nodes popped and closed (jump points for JPS); `generated` = OPEN pushes; `checks` = cells scanned during jumps for JPS, neighbour checks for A* (8 per expansion in 2D, 26 in 3D) |
| Hardware and versions | recorded in `results/jps/full/metadata.json`; runs are sequential in one process |

## Results

Every table is in `results/jps/full/report.md` and the CSV files next to it. The committed results come from a 4-CPU Linux container (Python 3.13, see `metadata.json`), merged from two runs of the script with the final code: DAO and SC1 with 3 timed repetitions, Warframe with 1 because the team A* needs about 1.5 h per repetition there. A default run of `python scripts/run_jps_benchmark.py` regenerates every table in one go with 3 repetitions (about 3–4 h on a similar machine); machine-independent columns are identical, runtimes differ with the hardware. The numbers below are medians over 100 queries per family; ratios are taken per query (same query, same machine), then the median.

**Machine-independent metrics** (deterministic for a given manifest):

| Family | Solved (JPS / A*) | Max gap vs `.scen` | Expanded JPS / A* | Generated JPS / A* | Peak memory JPS / A* |
|---|---|---|---|---|---|
| DAO (2D) | 100/100 / 100/100 | 1.2 × 10⁻⁷ % | 0.069 | 0.051 | 0.12 |
| SC1 (2D) | 100/100 / 100/100 | 4.0 × 10⁻⁸ % | 0.015 | 0.008 | 0.023 |
| Warframe (3D) | 100/100 / 100/100 | 2.6 × 10⁻⁸ % | 0.18 | 0.11 | 0.32 |

- **Correctness.** JPS and A* return the same length on all 300 queries (largest difference 3.9 × 10⁻¹², rounding); the non-zero gaps come from the 8-decimal rounding of `.scen`/`.3dscen` lengths.
- **Search effort.** JPS expands 14× (DAO), 67× (SC1) and 5× (Warframe) fewer nodes. In 2D it scans 87 (DAO) and 240 (SC1) cells per jump point, so it still touches 66 % and 38 % as many cells as A* checks neighbours; this hidden cost is why the 2D runtime speedup is much smaller than the node speedup. In 3D the bounded jumps (at most 2 steps) scan only 3.7 voxels per jump point and the 26-neighbour expansion of A* is expensive, so the runtime speedup (10.9×) is even larger than the node speedup (5.4×): pruning saves neighbour checks (JPS performs 3 % of the checks of A*), not only expansions.
- **Scaling.** Log–log slopes of expansions / runtime against optimal length: DAO A* 1.79 / 1.73, JPS 1.02 / 1.14; SC1 A* 2.24 / 2.22, JPS 1.53 / 1.19; Warframe A* 3.07 / 3.26, JPS 2.75 / 1.94.
- **Weighted heuristic.** On DAO, w = 1.05 does not reduce expansions and only loses optimality; on SC1 it cuts expansions by 24 % with a 0.05 % mean gap; on Warframe it cuts them by 72 % with a 0.44 % mean gap (2.7 % worst). All gaps stay within the (w − 1) × 100 % bound. The reported comparison uses w = 1.

**Runtime** (machine-dependent; re-check `report.md` of the committed run):

| Family | Runtime JPS / A* | Median runtime JPS vs A* (ms) | Wilcoxon p, runtime (JPS < A*) | Short queries (Q1) JPS / A* | Long queries (Q4) JPS / A* |
|---|---|---|---|---|---|
| DAO | 0.64 | 0.81 vs 1.30 | 1 × 10⁻⁷ | 2.4 | 0.27 |
| SC1 | 0.29 | 54 vs 198 | 2 × 10⁻¹⁶ | 4.0 | 0.20 |
| Warframe | 0.092 | 94 vs 2102 | 7 × 10⁻¹⁸ | 0.35 | 0.049 |

Expansions and peak memory are also lower for JPS with p < 10⁻¹² in every family (one-sided paired Wilcoxon, n = 100 per family). On short 2D queries JPS is slower than A*: a few long scans cost more than the handful of expansions A* needs; in 3D JPS wins on every quartile. Profiling the longest SC1 query (`BlackLotus.map` #3721) puts 95 % of the time inside `jump_straight`/`jump_diagonal`, mostly in `Grid.free`, close to the 86–89 % successor-generation share reported by Harabor & Grastien (2014). For the longest Warframe query (`DB1.3dmap` #5219, 2.0 s) the share inside `_jump` is 54 %, the rest being the open list and the octile heuristic.

**Jump-length bound (Warframe, ablation 4).** The bound is the only tuned parameter of JPS-3D, so it is chosen on a separate tuning set: 10 further `.3dscen` queries on each manifest map, none of them reported, stratified by optimal length (≤ 250) with seed 2027 (`benchmarks.jps_study.holdout_tasks`). All bounds stay optimal; larger bounds expand fewer nodes but scan more voxels per jump.

| Bound | Tuning set: median / mean / max ms | Tuning set: median expanded | Reported set: median / mean / max ms |
|---|---|---|---|
| 1 | 65 / 271 / 3 347 | 4 104 | 79 / 300 / 3 219 |
| 2 (default) | 41 / 221 / 3 618 | 2 638 | 43 / 259 / 3 027 |
| 3 | 39 / 239 / 4 317 | 2 128 | 39 / 281 / 3 413 |
| 4 | 39 / 264 / 5 207 | 1 842 | 36 / 312 / 4 111 |
| 8 | 49 / 390 / 8 933 | 1 370 | 50 / 463 / 6 202 |
| 16 | 61 / 616 / 16 467 | 1 143 | 73 / 723 / 10 591 |

On the tuning set, bounds 2 to 4 are within 5 % on the median (paired Wilcoxon p > 0.15) and 2 has the lowest mean, so 2 is the default. The reported queries show the same picture: medians of bounds 2 to 4 differ by a few milliseconds, which is within the run-to-run noise of these short searches, and 2 again has the lowest mean and maximum. In this Python implementation a voxel scan costs about as much as an expansion, so long jumps do not pay off; a bound of 8 or more is only preferable when expansions, not runtime, are the metric of interest. (The full script runs bounds 1, 2, 3, 4, 8, 16 on both sets.)

**Comparison with the papers.** The node speedup on Dragon Age is of the same order as the 2011 paper (mean 35.95 there; median 14 here). The 2D time speedup (1.5–3.5× here vs 25–30× in C++) is far lower because each cell scan is a Python call rather than an array read.

![Search footprint of JPS and A*](../../results/jps/full/illustration.png)

![Runtime and expansions against optimal length](../../results/jps/full/loglog.png)

## Discussion and limitations

**When JPS helps:** open maps (SC1), 3D voxel maps (Warframe), long queries, or tight memory. **When it does not:** short queries, where the per-node cost of jumping dominates; non-uniform costs or multi-objective costs, where the symmetry argument fails; any-angle paths, where Theta* is shorter by about 4–5 %.

**Link to Topic 4.** On uniform-cost grid shortest path, JPS is provably optimal, deterministic and faster than A*. In the No Free Lunch sense it wins because it exploits the symmetry of the grid; a metaheuristic such as ACO is only worth its cost when that structure is gone (for example many-constraint 3D UAV planning).

**Limitations.**
- Pure Python: absolute runtimes are not comparable with the C++ numbers of the papers, so node and scan counts are reported too.
- JPS-3D has no published optimality proof for this exact rule set; its optimality is established empirically (random voxel boxes against an exact solver and all 100 Warframe queries).
- The weight sweep is an ablation only; w is not tuned on the reported queries.

**Extensions.** Block-based JPS (B) and JPS+ preprocessing (Harabor & Grastien 2014); a blocked border around the grid to drop bounds checks in `Grid.free`; numpy/Numba bit-level scanning; precomputed 3D jump distances (a JPS+ analogue) to remove the scanning cost in 3D.

## References

1. D. Harabor, A. Grastien. *Online Graph Pruning for Pathfinding on Grid Maps.* AAAI 2011.
2. D. Harabor, A. Grastien. *Improving Jump Point Search.* ICAPS 2014.
3. P. E. Hart, N. J. Nilsson, B. Raphael. *A Formal Basis for the Heuristic Determination of Minimum Cost Paths.* IEEE TSSC, 1968.
4. N. Sturtevant. *Benchmarks for Grid-Based Pathfinding.* IEEE TCIAIG, 2012 (MovingAI benchmarks).
