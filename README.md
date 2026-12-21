# Advanced Algorithms: Metaheuristics vs. Heuristic Search

This repository contains A*, Ant Colony Optimization (ACO), Jump Point Search
(JPS), and Theta* implementations for 2D grids and 3D Warframe voxel maps.

The steps below assume commands are run from the repository root.

## 1. Install Python and create a virtual environment

Use Python 3.12 or newer.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope Process
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If you do not activate the environment, use its Python executable in place of
`python` in the commands below:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Git Bash, Linux, or macOS

The setup script creates `.venv` and installs the requirements:

```bash
bash scripts/setup.sh
source .venv/bin/activate
```

In Git Bash on Windows, activate with:

```bash
source .venv/Scripts/activate
```

## 2. Download the benchmark datasets

With the virtual environment active, run:

```bash
python scripts/download_benchmarks.py
```

This downloads all DAO, SC1, and Warframe maps and scenarios, verifies the
archives, and extracts the data into:

```text
data/
├── dao-map/             # *.map
├── dao-scen/            # *.map.scen
├── sc1-map/             # *.map
├── sc1-scen/            # *.map.scen
└── voxels/
    └── warframe/        # *.3dmap and *.3dscen
```

The downloaded ZIP archives are retained in `data/`. The downloader does not
fetch the separate random/room notebook datasets.

## 3. Run an algorithm

### Run a quick demo

`run_algorithm.py` accepts `a_star`, `aco`, `jps`, or `theta`. Without map
arguments, it runs the algorithm on a small built-in demo grid:

```bash
python scripts/run_algorithm.py a_star
python scripts/run_algorithm.py aco
python scripts/run_algorithm.py jps
python scripts/run_algorithm.py theta
```

Each command writes a result row to `results/individual/`.
The 2D ACO implementation compiles a C++17 kernel on first use.
Install Clang++ or G++ on macOS, Linux or WSL2. Set `CXX` to select the compiler.

### Run a selected dataset scenario

For example, run A* on scenario index 0 from `arena.map`:

```bash
python scripts/run_algorithm.py a_star --family dao --map arena.map --scenario-index 0
```

Use `--family dao`, `sc1`, or `warframe`. The map must exist in the downloaded
dataset. For Warframe, use a `.3dmap` filename or its name without the suffix.

### Run once on every scenario in a dataset

```bash
python scripts/run_algorithm.py a_star --family dao --output results/individual/dao
python scripts/run_algorithm.py aco --family dao --output results/individual/aco-dao
python scripts/run_algorithm.py jps --family dao --output results/individual/jps-dao
python scripts/run_algorithm.py theta --family dao --output results/individual/theta-dao
```

The general runner records one result per scenario; it does not perform the
repeated timing and analysis of the formal benchmark studies below. Add
`--map-limit 5` to limit a dataset run to its first five maps, sorted by
filename. For 3D runs, set `--family warframe`.

## 4. Benchmark algorithms

Run from the repository root after setup and dataset download. A scenario
is a start–goal pair on one map. Join results by `family`, `map` and
`scenario`. For ACO comparisons also match the seed.

### Run the four studies

```bash
# Smoke test, up to 3 maps × 5 scenarios per family, one seed for ACO
bash scripts/run_all.sh --quick

# 2D only, up to 200 queries, 100 seeds per query for ACO
bash scripts/run_all.sh --families dao sc1 --maps 10 --scenarios 10 --repeats 100

# The team's fixed set of 300 queries across DAO, SC1 and Warframe
bash scripts/run_all.sh --manifest benchmarks/manifests/scenario-manifest.csv --repeats 100
```

The script runs the studies sequentially in separate output folders. It
forwards `--repeats` only to ACO. Run an individual script for `--output`,
`--workers` or other runner-specific options.

| Runner | Timed searches per selected scenario | Additional work |
|---|---:|---|
| A* | 1 | Standalone baseline |
| JPS | 1 JPS and 1 A* | Independent paired study with its own A* run, weight sweep, 3D jump-limit sweeps and profiling |
| Theta* | 1 | Scenarios distributed across workers |
| ACO | 50 by default, 1 in quick mode | Consecutive seeds starting at 2026. Use `--repeats 100` for the team's extended experiment |

Both ACO variants use at least 50 seeds per scenario for regular studies.
Choose the count with `--repeats N` on either the ACO runner or `run_all.sh`.
For example, 50 seeds cover 2026–2075 and 100 cover 2026–2125 with the
default starting seed. Smaller counts require `--quick` for smoke tests.
Changing the count requires a separate output folder or a fresh checkpoint.

Each planner also gets a separate untimed memory run per scenario to keep
`tracemalloc` overhead out of runtime. The JPS study does not read the
standalone A* output. When running all four, A* therefore appears in two
independent reports. The JPS diagnostics can take longer than the primary
measurements.

### Choose the same scenarios

| Option | Default | Selection |
|---|---|---|
| `--families dao sc1 warframe` | all three | Supply one or more families |
| `--maps N` | all | Up to N maps per family, evenly spread by sorted filename |
| `--scenarios K` | all eligible | Up to K scenarios per map, drawn at random without replacement |
| `--selection-seed S` | 2026 | Seed of the scenario draw. The same for every runner |
| `--max-length-3d L` | 250 | Exclude Warframe reference lengths above L. Use 0 to disable this cap |
| `--manifest PATH` | downloaded datasets | Restrict selection to verified manifest rows |
| `--quick` | off | Fill in missing limits with 3 maps per family and 5 scenarios per map |

**Without limits, the runners process every eligible scenario.** This can
take days for ACO. Use explicit limits or a manifest for routine runs.
The selector drops zero-length cases and applies the 3D cap. It then draws
K scenarios per map at random, seeded by the selection seed, the family and
the map name. The sample therefore follows each map's own spread of path
lengths, short and long. Every runner draws the same scenarios, and the draw
does not depend on which other maps are selected. With one seed, a larger K
keeps every scenario of a smaller K and adds more. A different
`--selection-seed` is added to the folder name, for example `maps2-scen3-seed7`.
A manifest still goes through these filters.

### Individual runs and checkpoints

```bash
python scripts/run_a_star_benchmark.py --maps 2 --scenarios 3
python scripts/run_jps_benchmark.py --maps 2 --scenarios 3
python scripts/run_theta_benchmark.py --maps 2 --scenarios 3 --workers 4
python scripts/run_aco_benchmark.py --maps 2 --scenarios 3 --workers 4 --repeats 100
```

For this example, open `results/<algorithm>/maps2-scen3/report.md`. The
algorithm folders are `a_star`, `jps`, `theta` and `aco`. Other selection
names include `quick`, `full` and `manifest`. Inspect `raw.csv` for individual
runs, `queries.csv` for per-query metrics, `summary.csv` for aggregates and
`metadata.json` for settings and resume counts.

- **Resume** by repeating the same command. Every runner saves after each
  scenario. ACO saves a scenario only when all its seeds have finished, so
  an interruption loses at most one scenario per worker. JPS also saves
  each completed diagnostic phase. An interrupted phase restarts.
- **Completeness** is checked on resume. A saved scenario that lacks a run,
  a seed or another expected row, or an ACO seed without convergence data,
  is discarded and runs again. Reports are written only when every selected
  scenario is complete.
- **Progress** is recorded in `done.csv`, one committed scenario per row.
  ACO keeps temporary convergence data in `cost_time.partial.csv` and
  publishes `cost_time.csv.gz` at completion.
- **Change settings** with a different `--output` folder on the individual
  runner. The checkpoint checks the selected cases, algorithm and measurement
  settings, including worker count for parallel runs. Only one process can
  write a given folder. Older result folders may lack compatible checkpoints.
- **Start over** with `--fresh` only when you intend to discard saved progress.
  With `run_all.sh` this applies to all four studies.

### ACO Improvement (ACO-Repair)

The objective and legal grid moves stay the same in 2D and 3D. The baseline
uses depth-first search for a feasible path. Each ant then tries to construct
a complete route from the start. The experimental `repair` variant changes
how the initial solution is built and how ants improve it.

1. Greedy best-first search prioritizes the frontier cell with the smallest
   obstacle-free grid distance to the goal.
2. Each ant selects a segment of 4, 8, 16, 32 or 64 edges, capped at the path
   length. It skips segments already at their geometric lower bound.
3. The ant samples legal moves with weights proportional to the square root
   of directed pheromone. Each step must reduce the remaining grid distance
   by its cost. A shorter replacement is available to the next ant immediately.
4. Both variants evaporate 20% of pheromone per round and reinforce the best
   route by 1/L per edge. Repair stops early if the complete path reaches
   the obstacle-free lower bound.

Repair can miss shortcuts requiring detours. A repair attempt and a full ant
walk can require very different amounts of work. Compare path length, success,
runtime and search counters together. The baseline 2D kernel uses C++17,
while Repair runs in Python. See the [ACO guide](algorithms/aco/README.md).

```bash
# Run from the same shell, with matching scenarios, budgets, workers and seeds
study=results/aco/paired-2d
python scripts/run_aco_benchmark.py --families dao sc1 --maps 2 --scenarios 3 --workers 4 --repeats 100 --output "$study/base"
python scripts/run_aco_benchmark.py --families dao sc1 --maps 2 --scenarios 3 --workers 4 --repeats 100 --variant repair --output "$study/repair"
python scripts/compare_aco.py "$study"
```

Open `results/aco/paired-2d/report.md` for the paired comparison.
The all-runner script benchmarks the baseline ACO variant only.

## 5. Visualization

### A* map and route visualization

List available maps, then list scenario IDs for a chosen map:

```bash
python scripts/visualize_a_star.py --family dao --list-maps
python scripts/visualize_a_star.py --family dao --map arena.map --list-scenarios
```

Render a map without a route, or render it with the A* route for a scenario ID:

```bash
python scripts/visualize_a_star.py --family dao --map arena.map
python scripts/visualize_a_star.py --family dao --map arena.map --scenario 0
python scripts/visualize_a_star.py --family warframe --map Simple.3dmap --scenario 0
```

The visualizer saves PNG files under
`results/a_star/visualizations/` by default. Use `--output path/to/file.png` to
choose another location. Map and route visualization is separate from
benchmarking; the A* benchmark's `loglog.png` is a scaling plot.

### Other algorithm visualizers

No separate map-and-route visualizers are currently documented for ACO, JPS, or
Theta*. The JPS benchmark produces its own study figures under `results/jps/`.

## 6. Run the tests

```bash
python -m pytest
```

## Output locations

- `results/individual/`: one-off algorithm runs.
- `results/a_star/`: A* benchmark results and visualizations.
- `results/aco/` holds local ACO tables, convergence plots and example paths.
- `results/jps/`: JPS benchmark results.
- `results/theta/`: Theta* benchmark results.

Downloaded datasets are git-ignored. Generated results are written under
`results/`; the JPS full-run reference output is tracked in the repository.

## Project structure

```text
algorithms/       # A*, ACO, JPS, Theta*
benchmarks/       # Benchmark protocols, dataset loading, and metrics
common/           # Grid types, parsers, and shared result/config types
scripts/          # Dataset downloader, runners, and visualizer
tests/            # Automated tests
visualization/    # Algorithm visualization helpers
data/             # Downloaded datasets (git-ignored)
results/          # Generated output and tracked JPS reference results
```

For JPS algorithm details and its benchmark methodology, see
[algorithms/jps/README.md](algorithms/jps/README.md).
