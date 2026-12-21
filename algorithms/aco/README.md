# Ant Colony Optimization for 2D grids and 3D voxels

The planner minimizes Euclidean path length between free cell centers.
It uses the same graph as the team A* and JPS. DAO and SC1 have eight
neighbors per interior cell, Warframe has 26. A diagonal must clear all
cells of its bounding box. Vertical moves and detours in any direction
are allowed. The original UAV experiment had additional heading, climb and
altitude constraints and its results are excluded from this study.

## Reproduce a run

Run from the repository root on macOS, Linux or WSL2 with Python 3.12+.
Install Xcode Command Line Tools on macOS or g++ on Linux/WSL2 for 2D.
The first native 2D call builds a temporary shared library with C++17. Set
`CXX` to a compiler executable to override the search for c++, g++, clang++.
Repair and the Python voxel planner run without a compiler.

```sh
bash scripts/setup.sh
.venv/bin/python -m pytest tests/test_aco.py
.venv/bin/python scripts/run_algorithm.py aco
.venv/bin/python scripts/download_benchmarks.py --only archives
.venv/bin/python scripts/run_algorithm.py aco --family dao --map den009d --scenario-index 3
.venv/bin/python scripts/run_algorithm.py aco --family sc1 --map Aftershock --scenario-index 0 --aco-variant mmas
.venv/bin/python scripts/run_algorithm.py aco --family warframe --map Simple --scenario-index 3
bash scripts/run_aco_benchmark.sh --quick
bash scripts/run_aco_benchmark.sh --manifest benchmarks/manifests/scenario-manifest.csv --repeats 100
bash scripts/run_aco_benchmark.sh --variant mmas_heuristic --families dao sc1 --output results/aco/heuristic-2d
```

The individual runner writes separate files for each ACO variant, e.g.
`aco_results.csv` and `aco_repair_results.csv`. Repeating a variant replaces its file. Set `--output` for separate runs. The built-in demo uses a
placeholder reference of 1. Use scenario references for gap comparisons.

```python
from algorithms.registry import get_algorithm
from common.grid import Grid2D
from common.types import Config

grid = Grid2D.from_rows([".....", "..@..", "....."])
result = get_algorithm("aco")(grid, (0, 1), (4, 1),
                              Config(seed=2026, ants=20, rounds=50, timeout=30))
print(result.status, result.path, result.length)
```

## Algorithm and assumptions

The C++17 kernel ports the team's 2D notebook. The Python 3D implementation
adapts its global-best rule to sparse voxels. The dense-update test checks the
notebook's three variants across 80 rounds. No notebook or saved path is
needed at runtime.

1. Use depth-first search with geometric neighbor ordering to find a feasible
   path of cost L0. A search that exhausts the reachable component returns
   `unreachable`. Equal endpoints yield a single point of cost zero.
2. Each round starts independent self-avoiding walks from the source using
   the same directed trails. Sample legal unvisited neighbors proportionally
   to trail weight. Stop at the goal or a dead end. In 3D, stop early if the
   distance traveled plus the unobstructed voxel distance cannot beat the
   incumbent. Keep strict improvements from completed paths.
3. After the round, multiply pheromone by 0.8 and add 1/L on each directed
   edge of the best path so far, where L is its length. Clamp to the variant
   bounds. The 2D kernel defers evaporation of untouched edges. The 3D
   implementation stores only previously reinforced trails.
4. Return the best path after all rounds. A cooperative timeout returns an
   empty path with infinite length, even if DFS found a path earlier.

| Variant | Initial trail | Minimum | Maximum | Transition multiplier |
|---|---:|---:|---:|---|
| `aco` | 0.5/L0 | 0.05/L0 | unbounded | 1 |
| `mmas` | 5/L0 | 0.05/L0 | 5/L0 | 1 |
| `mmas_heuristic` | 5/L0 | 0.05/L0 | 5/L0 | (1.5 + 0.5 progress)^4 |

Progress is the decrease in unobstructed grid distance divided by step cost,
clamped to [-1, 1]. The distance uses octile in 2D and, for sorted coordinate
gaps a ≤ b ≤ c, a√3 + (b−a)√2 + c−b in 3D. The shared `weight` field does
not select the ACO variant.

DFS is complete on a finite grid with enough time. The incumbent always
remains feasible and its cost never increases. Positive trail floors maintain
exploration, but finite runs provide no guarantee of optimality. A successful
run may return the initial DFS path. In a one-seed Quick check the SC1 median
gap was about 92%, and none of the 15 Warframe queries improved on DFS.
Check completed ants and improvement before interpreting success as evidence
of optimization. These observations are specific to the smoke sample.

For V cells, E directed legal edges, A ants, R rounds and bounded degree,
setup and DFS take O(V + E) worst-case time. Each round takes O(A V + E)
worst-case time including trail updates. Working space is O(V + E + R)
including history. The 2D kernel allocates arrays for the full padded map.
Voxel storage scales with explored cells and cached transitions.

Background: Stützle and Dorigo (2002), *A Short Convergence Proof for a Class
of Ant Colony Optimization Algorithms*, IEEE Transactions on Evolutionary
Computation 6(4), 358–365. The grid encoding, initialization, heuristic,
stopping rule and variants here are implementation choices.

## Protocol and output

The [shared selector](../../README.md#4-benchmark-algorithms) uses the
downloaded datasets by default. Use `--manifest benchmarks/manifests/scenario-manifest.csv`
to verify map hashes, endpoints and references for the team's fixed queries.
Scenario IDs are zero-based. Quick mode spreads three maps per family and
draws five random scenarios per map, with one seed. Normal runs
default to 50 seeds (2026–2075) and require at least 50. Use `--repeats 100`
for the extended study (2026–2125). Only `--quick` allows smaller samples.

Defaults are 20 ants, 50 rounds, 120 seconds per study invocation of the
planner (30 seconds in the individual CLI) and one worker. Options include
`--ants`, `--rounds` (1–4096), `--timeout`, `--repeats`, `--seed`,
`--workers`, `--families`, `--manifest`, `--variant` and `--output`.
Use the same seed range, maps and budgets for variant comparisons. Use a
separate output directory for partial runs. The default folders are
`results/aco/quick` and `results/aco/full`, with an intermediate variant
folder for non-default variants.

- `raw.csv` records each timed run. Timing includes planner workspace setup,
  DFS and all rounds. Parsing, compilation, shared path validation and plotting
  are outside the measured region. Native 2D timings include an additional
  internal path check before returning to Python. The separate memory run uses the first seed.
  Peak bytes are the Python tracemalloc peak plus requested native grid
  payload, an estimate excluding allocator overhead and the input grid.
  See `memory_status` for this separate run. A failed memory run leaves
  the combined peak empty.
- `cost_time.csv.gz` records elapsed seconds and incumbent length after
  initialization and each completed round. Round zero denotes DFS.
- `queries.csv` reports median and quartiles per scenario. Length, gap and
  improvement use successful runs. Runtime and search counters use all runs.
  Gap is 100 × (length / grid optimum − 1), zero for stationary paths.
- `summary.csv`, `report.md` and `metadata.json` describe family-level results,
  arguments, machine and versions. Success rate counts individual runs.
- `common/aco_results.csv` follows the team schema plus family. One success
  suffices to mark a query solved. The algorithm column distinguishes
  `aco`, `aco_mmas`, `aco_mmas_heuristic` and `aco_repair`. Otherwise timeout takes precedence over
  unreachable. Failed lengths and gaps are infinite. Compare only these
  common CSVs, joining by family, map name and scenario.
- `paths.png`, `gap.png`, `loglog.png` and `convergence.png` show example
  paths, gaps, runtime versus reference length and median normalized cost.

Expanded counts DFS and ant states processed for outgoing moves. Generated
counts initial states and forward moves, including repeated visits across
ants. Checks (evaluations in the shared CSV) count the initial nontrivial
solution and completed ant paths. These differ from JPS voxel scans and
Theta* visibility checks. Compare runtimes with the native 2D implementation
and Python 3D implementation clearly identified.

## Paired improvement study

Keep `aco` as the default control. Its lower trail bound, probabilistic
transition and global-best update follow Stützle & Dorigo (2002), Section II.
The paper studies convergence of a class of algorithms. The grid, DFS,
3D pruning, parameter values and finite budgets are our adaptations.

Select `--aco-variant repair` in the individual CLI or `--variant repair`
in the benchmark. This experimental hybrid runs in Python in both dimensions.

1. Greedy best-first search selects the closest frontier cell by unobstructed
   grid distance. Unlike DFS, it can switch branches before reaching a dead
   end. It does not use accumulated cost to prioritize cells. The first
   solution is feasible and can be suboptimal.
2. Each ant samples a span uniformly from 4, 8, 16, 32 and 64 edges, capped
   at the route length, then a valid start index uniformly. Skip segments
   already at their geometric lower bound.
3. Between the anchors, sample legal moves with weights proportional to the
   square root of directed pheromone. Each move must reduce remaining grid
   distance by exactly its cost and avoid the unchanged prefix and suffix.
   This prevents cycles. If the ant reaches the second anchor, the replacement
   attains the local lower bound and strictly shortens the incumbent. A dead
   end leaves it unchanged. This restriction misses repairs requiring detours.
4. Subsequent ants see the new path immediately. Trail updates still occur at
   round boundaries with the baseline evaporation, floor and global-best
   deposit. Stop early when the global obstacle-free lower bound is attained.

For bounded degree and V cells, greedy initialization costs O(V log V).
Each proposal examines at most 64 moves. Accepted repairs rebuild the path
index and cumulative costs in O(V). The round-end update visits O(E) trails.
The modified proposal distribution excludes some feasible walks, so the
paper's asymptotic argument cannot simply be applied to this variant.

```sh
bash scripts/run_aco_benchmark.sh --quick --repeats 50 --workers 3 --output results/aco/paired/base
bash scripts/run_aco_benchmark.sh --quick --repeats 50 --workers 3 --variant repair --output results/aco/paired/repair
.venv/bin/python scripts/compare_aco.py results/aco/paired
```

Use separate runs on an idle machine for timing. Both variants have at most
20 × 50 proposals per run and the same time limit. A repair attempt is a
segment proposal, whereas a baseline ant tries a whole path. Their completion
counts are not directly comparable. Compare initial and final lengths to
separate initialization from subsequent improvement. The comparison tests
the combined changes, not the causal effect of pheromone alone.

The comparison writes paired seed rows, per-query medians, summary with
quartiles, report and a scatter plot. Positive saved length favors repair.
The report omits p-values below 30 seeds per query or when no query has
a jointly valid pair. The signed-rank test uses query-level median paired savings rounded to six
decimals with a 1e-6 tie tolerance. Results on the Quick subset are exploratory,
especially because queries share maps. Reserve unseen maps for confirmation.
