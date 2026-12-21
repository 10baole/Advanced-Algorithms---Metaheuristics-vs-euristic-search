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

Dedicated benchmark runners are being added per algorithm. The intended
full-dataset convention is to use the same datasets, quick/full modes, and
result layout across algorithms:

- **Full:** every map and scenario in DAO, SC1, and Warframe, with three timed
  repetitions by default.
- **Quick:** the first three sorted maps and first five scenarios per family,
  with one timed repetition.
- **Options:** select families with `--families` and choose an output directory
  with `--output`.
- **Results:** save each study under `results/<algorithm>/{quick|full}/`.

### Available benchmark runners

| Algorithm | Status | Current full-run inputs |
|---|---|---|
| A* | Available | Every map and scenario in DAO, SC1, and Warframe |
| JPS | Available | Shared manifest: 300 scenarios across 30 maps |
| ACO | Available | Shared manifest, 300 scenarios × 30 seeds |
| Theta* | Planned | Intended to follow the full-dataset convention above |

#### A*

```bash
python scripts/run_a_star_benchmark.py --quick
python scripts/run_a_star_benchmark.py
python scripts/run_a_star_benchmark.py --families dao sc1
```

The plain command runs all three dataset families. It shows a progress bar and
checkpoints its raw, per-query, and shared CSV files after each completed
scenario. It also writes `loglog.png`, plotting runtime and expanded nodes
against reference path length. Restarting begins a fresh run rather than
resuming.

#### JPS

```bash
python scripts/run_jps_benchmark.py --quick
python scripts/run_jps_benchmark.py
python scripts/run_jps_benchmark.py --families dao sc1
```

The existing JPS study uses its shared scenario manifest rather than every
scenario in the datasets. It can be run separately from A*.

#### ACO

```bash
python scripts/run_aco_benchmark.py --quick
python scripts/run_aco_benchmark.py
python -m pytest tests/test_aco.py
```

Quick runs 45 manifest queries with one seed. Full uses 30 seeds per query.
Add `--variant repair` for ACO Improvement and `--repeats 100` for 100 seeds.
The default remains the original ACO.
See the [ACO guide](algorithms/aco/README.md) for variants and metrics.

#### Run all available benchmark runners

```bash
bash scripts/run_all.sh --quick
bash scripts/run_all.sh
```

The combined script runs A*, JPS and ACO. Use WSL2 on Windows for the
native ACO kernel.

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
- `results/<algorithm>/`: intended location for future algorithm benchmarks.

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
