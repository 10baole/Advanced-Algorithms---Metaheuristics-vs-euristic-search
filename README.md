# Advanced Algorithms: Metaheuristics vs Heuristic Search

## Python-first repository layout

```text
algorithms/
  a_star/a_star.py      # A* implementation
  acо/aco.py       # ACO implementation
  jps/jps.py       # JPS implementation (study: algorithms/jps/README.md)
  theta/theta_star.py # Theta* implementation
  registry.py      # Shared algorithm registry
common/              # 2D/3D parsers and shared types
tests/               # Python unit tests
scripts/             # Python commands and shell entry points
benchmarks/          # Shared benchmark protocol and metrics
benchmarks/manifests/ # Shared scenario manifest (committed)
visualization/       # Shared comparison plots
data/                # Downloaded or supplied MovingAI/voxel datasets
results/             # Generated comparison results and plots
```

## Common API

Every algorithm implements:

```python
plan(grid, start, goal, config) -> SearchResult
```

`Config` contains timeout, seed, heuristic weight, and ACO parameters. `SearchResult` contains status, path, length, expanded/generated nodes, and evaluation checks.

## Run one algorithm

```sh
bash scripts/run_algorithm.sh a_star --output results/individual
bash scripts/run_algorithm.sh aco --output results/individual
bash scripts/run_algorithm.sh jps --output results/individual
bash scripts/run_algorithm.sh theta --output results/individual
```

Each run writes a CSV file under `results/<algorithm>/` or the selected output directory.

A 2D map and scenario may be supplied:

```sh
bash scripts/run_algorithm.sh a_star \
  --map data/fixture.map \
  --scenario data/fixture.map.scen \
  --scenario-index 0
```

Run an algorithm on every scenario for every map in one MovingAI dataset:

```sh
bash scripts/run_algorithm.sh a_star --family dao --output results/dao
bash scripts/run_algorithm.sh a_star --family sc1 --output results/sc1
```

Use `--map-limit X` to run only the first X maps (sorted by filename), for example:

```sh
bash scripts/run_algorithm.sh a_star --family dao --map-limit 5 --output results/dao-sample
```

These commands write one combined CSV per dataset, with one result row per
scenario. Each row is saved as soon as its scenario finishes, so completed
results remain available if the run is interrupted. Ensure the corresponding
maps and scenario files are present under
`data/dao-map` and `data/dao-scen`, or `data/sc1-map` and `data/sc1-scen`.

## Run and compare all algorithms

```sh
bash scripts/run_all.sh
bash scripts/compare.sh
bash scripts/visualize.sh
```

Or execute the complete pipeline:

```sh
bash scripts/demo.sh
```

CSV output is written to `results/comparison/`; figures go to `results/comparison/plots/`.

## 2D/3D support

`common/grid.py` contains `Grid2D` and `Grid3D` parsers and neighbor generators. `common/scenario.py` parses MovingAI 2D `.scen` and 3D `.3dscen` records. A*, ACO, Theta* and JPS support both grid types (JPS-3D: `algorithms/jps/jps3d.py`).

## Team workflow

1. Add or modify an algorithm in `algorithms/<name>/<name>.py`.
2. Export `plan(grid, start, goal, config)` and register it in `algorithms/registry.py`.
3. Use `benchmarks/metrics.py` for all shared metrics.
4. Store machine-readable CSV data under `results/<run>/`.
5. Use `visualization/plots.py` for consistent plots.

## JPS study

Jump Point Search (no corner cutting; 2D, and 3D through `algorithms/jps/jps3d.py`) is compared with the team A* on the 300 DAO, SC1 and Warframe queries of the shared manifest `benchmarks/manifests/scenario-manifest.csv`:

```sh
bash scripts/run_jps_benchmark.sh --quick   # smoke run, about 2 min
bash scripts/run_jps_benchmark.sh           # full run (about 3-4 h), writes results/jps/full/
bash scripts/test.sh tests/test_jps.py
```

The full run also writes `results/jps/full/common/*_results.csv` in the shared `benchmarks.metrics` schema, so `python scripts/compare_results.py --input results/jps/full/common --output results/jps/full/common` summarises it with the other algorithms. Method, results and discussion: [algorithms/jps/README.md](algorithms/jps/README.md).

## Theta* study

Basic Theta* (any-angle; 2D, and 3D through the same code in `algorithms/theta/theta_star.py`) is evaluated on its own on the 300 DAO, SC1 and Warframe queries of the shared manifest `benchmarks/manifests/scenario-manifest.csv`:

```sh
bash scripts/run_theta_benchmark.sh --quick   # smoke run, about 1 min
bash scripts/run_theta_benchmark.sh           # full run (about 30 min), writes results/theta/full/
bash scripts/test.sh tests/test_theta.py
```

The full run writes `results/theta/full/common/theta_results.csv` in the shared `benchmarks.metrics` schema, so `python scripts/compare_results.py` summarises it with the other algorithms' `*_results.csv`. Its optimality gap is measured against the scenario's optimal grid length, so a negative gap means Theta* is shorter than any grid path. Results are written locally to `results/theta/full/` (not committed, since runtimes depend on the machine). Papers: [AAAI 2007](docs/AAAI07-187.pdf) (Basic Theta*), [JAIR 2010](docs/1401.3843v1.pdf) (line of sight, non-optimality), [AAAI 2010](docs/1930-8081-1-PB.pdf) (3D extension).

---

# Previous contribution documentation

# Advanced Algorithms: Metaheuristics vs Heuristic Search

Monorepo for comparing **A*, Ant Colony Optimization (ACO), Jump Point Search (JPS), and Theta***. The repository keeps each algorithm runnable on its own and provides shared benchmark data and result locations for team-wide comparison.

## Repository structure

```text
.
├── common/              # 2D/3D parsers and shared types
├── algorithms/
│   ├── a_star/a_star.py
│   ├── aco/aco.py
│   ├── jps/jps.py
│   ├── theta/theta_star.py
│   └── registry.py
├── benchmarks/          # Shared metrics and protocol
├── visualization/       # Shared comparison plots
├── scripts/             # Python commands and shell entry points
├── data/                # Benchmark datasets
├── results/             # Generated CSV files and plots
├── docs/                # Papers and assignment documents
├── tests/               # Python unit tests
```

## Setup

Requires Python 3.12 or newer.

```sh
bash scripts/setup.sh
```

## Run one algorithm

```sh
bash scripts/run_algorithm.sh a_star --output results/individual
bash scripts/run_algorithm.sh aco --output results/individual
bash scripts/run_algorithm.sh jps --output results/individual
bash scripts/run_algorithm.sh theta --output results/individual
```

Each run writes a CSV file under `results/<algorithm>/` or the selected output directory. The individual folders under `algorithms/` contain algorithm-specific instructions and retained assets.

## Compare algorithms

Use the same family, map, scenario, seed, timeout, and metric definitions across algorithms.

```sh
bash scripts/compare.sh
```

The inventory command currently scans all CSV files under `results/` and `algorithms/`. Detailed cross-algorithm joins can be performed by benchmark family, map, and scenario once each result table has a matching scenario manifest.

## Suggested comparison metrics

1. Path length
2. Optimality gap against the scenario/grid optimum
3. Runtime median and IQR
4. Expanded/generated nodes or equivalent search operations
5. Peak search memory
6. Success rate and timeout count

## Team workflow

1. Put each contribution under `algorithms/<name>/`.
2. Use shared inputs under `data/` and shared scenario manifests under `benchmarks/` or `data/`.
3. Write machine-readable CSVs and metadata under `results/<name>/`.
4. Record coordinates in the map's native convention and include map/scenario hashes.
5. Run each shell entry point individually, then run `bash scripts/compare.sh` for the result summary.

---

## Theta* implementation details

# Basic Theta* on 2D occupancy grids and 3D voxel grids

Individual Theta* contribution to Advanced Algorithms Topic 4 (*Metaheuristics (ACO/GA/PSO) vs heuristic search*). The planner runs unchanged on 8-neighbor square grids and on 26-neighbor voxel grids. It is evaluated on the MovingAI **Dragon Age: Origins** and **StarCraft** 2D benchmarks and the **Warframe** 3D voxel benchmark. The metrics are path length, optimality gap, runtime, nodes evaluated and peak memory. See [MovingAI benchmark evaluation](#movingai-benchmark-evaluation-2d-and-3d).

The Theta* implementation is available through `algorithms/theta/theta_star.py` and supports the common `plan(grid, start, goal, config)` interface.

It covers 2D occupancy grids and 3D voxel grids, with MovingAI DAO, SC1, and Warframe benchmark adapters in the shared source package.

## MovingAI benchmark evaluation (2D and 3D)

### Data

`scripts/download_benchmarks.py` fetches every map and scenario of three MovingAI sets, checks each archive's SHA-256 and unpacks the files flat:

| Set | Source | Maps | Local folder |
|---|---|---|---|
| Dragon Age: Origins (`dao`) | MovingAI | 156 | `data/dao-map` and `data/dao-scen` |
| StarCraft (`sc1`) | MovingAI | 75 | `data/sc1-map` and `data/sc1-scen` |
| Warframe voxels (`warframe`) | [voxels.html](https://movingai.com/benchmarks/voxels.html) | 40 with scenarios | `data/voxels/warframe` |

The 3D scenario archive also lists `Norm1`–`Norm4`, but the map archive has no `.3dmap` files for them, so they are skipped. `data/` is git-ignored. The archives are mirrored in the team Drive folder `Theta*/data`.

### 3D extension

- **Voxel model** (`common.voxel`). `VoxelGrid` stores blocked voxels and parses `.3dmap` and `.3dscen` data.
- **Moves.** There are 26 neighbors, with costs 1, √2 and √3. A move is legal only if every voxel in its bounding box is free, which forbids cutting edges and corners. This is the 3D analogue of the 2D no-corner-cutting rule. A* with the 3D octile heuristic (`exact.grid_optimum`) reproduces the optimal lengths stored in the Warframe scenario files, and a test checks this.
- **Line of sight** (`geometry.visible`, dispatching to `_visible3d`). Blocked voxels are closed cubes. The traversal compares exact integer crossing times. When two or three axes cross at once, the segment touches an edge or corner, so every voxel sharing that edge or corner must be free. Tests compare it with an independent slab-intersection oracle on all ordered pairs of a 5×5×5 box.
- **Theta\*** (`theta_star.plan`). No change to the algorithm. Cost and heuristic are Euclidean in any dimension; only `grid.neighbors` and the LOS test depend on the dimension. This is the extension described by Nash, Koenig and Tovey (2010).
- **Exact any-angle optimum** (`exact.any_angle_optimum`) also runs in 3D, on small cubes, for the optimality-gap study.

### Protocol

`scripts/run_benchmarks.py` (seed 2026) does the following:

- **Query selection.** It draws 10 maps per family uniformly at random. On each map it sorts the scenarios by optimal length, splits them into 10 equal-count strata and takes one per stratum, for 100 queries per family. In 3D only scenarios with optimal length ≤ 250 are eligible, because pure-Python Theta* exceeds a minute on longer voxel queries.
- **Timing.** Each query runs 3 timed searches with a 120 s cooperative budget, and the median is reported. Map parsing and path validation happen outside the timed region. Every returned path is validated: endpoints, LOS of each segment, and the reported length.
- **Memory.** One more untimed search per query runs under `tracemalloc` and records the peak Python allocation of the search: open list, g-values, parents and closed set. The grid itself is excluded.
- **Optimality gap on benchmarks.** The gap is measured against the scenario's optimal 8/26-neighbor A* length. A negative gap means Theta* is shorter. Theta*/Euclid is an upper bound on the gap to the true continuous optimum. A one-sided paired Wilcoxon test checks Theta* < A*.
- **Optimality gap to the exact any-angle optimum.** This uses 100 connected random endpoint pairs at each of 10%, 20% and 30% blocking, on 32×32 grids in 2D and 16×16×16 cubes in 3D. The reference is the visibility-graph optimum over free cell or voxel centers.
- **Parallelism.** Searches ran in 8 worker processes on a 20-thread WSL2 machine (31 GiB RAM, Python 3.12.15, numpy 2.5.5, pandas 3.1.2, scipy 1.18.1). Absolute runtimes include that contention. Expansions, LOS checks and memory are unaffected.

### Results (`results/benchmarks-20261205T033526Z`)

Median [IQR] over solved queries. *Gap vs A\** is the mean of (Theta* / A* − 1).

| | DAO (2D) | SC1 (2D) | Warframe (3D) |
|---|---|---|---|
| Queries solved | 100 / 100 | 100 / 100 | 99 / 100 |
| A* optimal length | 47.1 [23.8, 106] | 506 [253, 773] | 110 [60.7, 167] |
| Theta* length | 44.6 [23.0, 101] | 482 [239, 726] | 101.5 [56.4, 154] |
| Theta* / A* length | 0.955 [0.944, 0.968] | 0.949 [0.941, 0.956] | 0.928 [0.915, 0.946] |
| Gap vs A* (mean) | −4.4 % | −5.1 % | −6.9 % |
| Theta* / Euclid | 1.076 [1.002, 1.347] | 1.192 [1.05, 1.46] | 1.025 [1.014, 1.045] |
| Runtime (ms) | 3.1 [0.39, 15] | 1429 [222, 3460] | 684 [95, 7214] |
| Expanded nodes | 202 [31, 793] | 24 020 [5 484, 57 640] | 3 894 [787, 30 750] |
| Generated nodes | 292 [88, 1 066] | 30 350 [6 394, 68 730] | 9 567 [2 778, 54 130] |
| LOS checks | 810 [174, 3 259] | 93 170 [21 630, 227 100] | 54 180 [12 910, 423 900] |
| Peak search memory (KiB) | 61 [27, 216] | 8 200 [1 811, 15 420] | 2 442 [688, 12 420] |
| Wilcoxon p (Theta* < A*) | 4×10⁻¹⁸ | 2×10⁻¹⁸ | 3×10⁻¹⁸ |

Theta* gap to the exact cell-center any-angle optimum on small random grids (mean ± 95 % CI, n = 100 per row):

| Set | Theta* gap | Theta* optimal | Theta* worst | A* gap to exact |
|---|---|---|---|---|
| 2D, 10 % blocked | 1.36 ± 0.39 % | 22 % | 12.4 % | 6.61 % |
| 2D, 20 % blocked | 2.93 ± 0.65 % | 18 % | 17.3 % | 7.67 % |
| 2D, 30 % blocked | 4.34 ± 0.70 % | 17 % | 12.7 % | 7.89 % |
| 3D, 10 % blocked | 1.05 ± 0.26 % | 38 % | 5.5 % | 9.21 % |
| 3D, 20 % blocked | 2.31 ± 0.55 % | 23 % | 17.5 % | 9.65 % |
| 3D, 30 % blocked | 4.77 ± 0.85 % | 11 % | 23.6 % | 11.92 % |

Observations:

- **Path length.** Theta* is shorter than the optimal grid path on every family. The saving is larger in 3D (−6.9 %) than in 2D (−4.4 % to −5.1 %). This matches the worst-case grid-path excess proved by Nash et al. (2010): ≈ 8 % for 8-neighbor grids and ≈ 13 % for 26-neighbor grids.
- **Not optimal.** Theta* is not optimal any-angle: its gap to the exact optimum grows with obstacle density, up to 23.6 % on one dense 3D instance. It is still roughly half A*'s gap or less.
- **Cost of LOS in 3D.** On Warframe, Theta* runs about 14 LOS checks per expansion, against about 4 on DAO and SC1. Runtime grows much faster with path length than in 2D (see `runtime-scaling.png`). The single unsolved query (EC1, scenario 4580, optimal length 207) hit the 120 s budget after 231 k expansions and 3.1 M LOS checks. Lazy Theta\*, which does one LOS check per expansion, is the natural remedy.
- **Memory.** Peak search memory is linear in the number of generated nodes, at about 0.2–0.3 KiB per node, in both 2D and 3D (`memory.png`).
- **DAO sample.** The DAO sample is dominated by small maps, hence its short paths and runtimes. The SC1 maps are 512–768 cells wide, with optimal lengths up to about 1500.

### Output files

Each run writes these files to a fresh `results/benchmarks-<UTC stamp>/` folder:

- `scenario-manifest.csv`: queries with map SHA-256.
- `raw.csv`: every repetition.
- `queries.csv`: one row per query.
- `summary.csv`
- `gap-small.csv` and `gap-summary.csv`
- `metadata.json`: hardware and versions.
- Figures: `length-vs-astar.png`, `runtime-scaling.png`, `expansions.png`, `memory.png`, `gap-small.png`.

## Experiments and scope

- **Paper comparison.** Following the JAIR §7 random-grid protocol, full mode runs 500 endpoint draws on open 100×100 grids and another 500 with 10% interior blocking probability. Both conditions have a free border and identical paired goals on the eastern edge. Means use one observation per instance. The original study used corner vertices. Here the endpoints and waypoints are cell centers and obstacle corner contact is forbidden. Random layouts, machine and implementation also differ. The notebook reports numerical differences descriptively.
- **Shared team benchmark.** Full mode uses the existing 80 queries across two 10%-blocked random maps and two 16-room maps, all 512×512. Selection uses seed 417, reference length at most 100, and one draw per distance stratum, excluding every fifth row. Three timed searches per scenario yield within-scenario medians and IQRs. Loading, collision validation and plotting occur outside the timed region.
- **Optimality gap.** Full mode draws 100 connected endpoint pairs on 32×32 grids at each of 10%, 20% and 30% blocking. An exact solver (A* on the visibility graph of free centers, `benchmarks.exact`) gives the true optimum for the cell-center model, so each instance reports the Euclidean bound, the exact optimum, Theta* and the eight-connected grid optimum.
- **Statistics.** Paper comparisons carry 95% t intervals and a paired Wilcoxon test. Heuristic-weight effects use Wilcoxon signed-rank tests on per-scenario differences with Holm correction. Scaling fits log–log slopes over three layouts per size up to 1024×1024, and a cProfile table complements the instrumented LOS profile.
- **Paper-informed follow-ups.** The heuristic-weight study tests the direction of the quality/expansion trade-off in Daniel et al., Figure 20b. Separate instrumented runs measure the LOS mechanism discussed by Nash, Koenig and Tovey (2010) on these 2D queries.

## Team handoff

Use the [scenario manifest](results/theta-full-20261204T060553445079Z/scenario-manifest.csv) to run the exact same inputs. Each row gives family, map, zero-based scenario row, start and goal coordinates, supplied grid reference and SHA-256 of both input files. Coordinates are (x, y) from the top left. Join the [per-scenario Theta* records](results/theta-full-20261204T060553445079Z/scenario-medians.csv) by family, map and scenario. Individual repetitions, statuses, validated lengths and counters are in [main-raw.csv](results/theta-full-20261204T060553445079Z/main-raw.csv). The supplied grid reference is the eight-connected optimum without corner cutting (the notebook recomputes it for every sampled query), so it is the A* answer on the same moves; it is not an any-angle optimum. Per-run clearance is also recorded.

The team can pass a future planner to `benchmark.measure` with signature `(grid, start, goal, config) -> SearchResult`. For each invocation the runner supplies a seed and a cooperative wall-time budget. The planner checks the deadline on each search iteration. The individual study executes only Basic Theta*. Earlier comparison artifacts are retained under `results/archive/`.

## Environment and execution

Run the shell entry points from the repository root:

```sh
bash scripts/setup.sh
bash scripts/run_all.sh
bash scripts/compare.sh
bash scripts/visualize.sh
bash scripts/demo.sh
bash scripts/test.sh
```

## Data layout

```text
data/
├── dao-map/       # DAO *.map files
├── dao-scen/      # DAO *.map.scen files
├── sc1-map/       # SC1 *.map files
├── sc1-scen/      # SC1 *.map.scen files
├── dao-map.zip
├── dao-scen.zip
├── sc1-map.zip
└── sc1-scen.zip
```

Every algorithm runner resolves maps and scenarios through `common/data_paths.py`.
