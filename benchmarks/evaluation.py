"""Benchmark Theta* on MovingAI DAO, SC1 and Warframe voxel scenarios.

The functions here select queries reproducibly, run timed and memory-traced
searches per map in worker processes and summarise the records.
``run_benchmark`` is the single entry point shared by
``scripts/run_benchmarks.py`` and the study notebook.
"""

import hashlib
import math
import random
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from algorithms.theta import implementation as theta_star
from common.grid import Grid
from common.search import Config
from common.voxel import VoxelGrid, parse_voxel_map, random_voxel_grid, voxel_scenarios
from benchmarks.benchmark import measure, peak_memory
from benchmarks.exact import any_angle_optimum, grid_optimum
from benchmarks.movingai import Scenario, parse_map, sample, scenarios

FAMILIES = {
    "dao": ("2D", "dao-map", "dao-scen", ".map", ".map.scen"),
    "sc1": ("2D", "sc1-map", "sc1-scen", ".map", ".map.scen"),
    "warframe": ("3D", "voxels/warframe", "voxels/warframe", ".3dmap", ".3dmap.3dscen"),
}


@dataclass(frozen=True)
class Task:
    """One map and the scenario rows to run on it."""

    family: str
    path: Path
    rows: tuple[Scenario, ...]


def load(family: str, path: Path) -> tuple[Grid | VoxelGrid, list[Scenario]]:
    dimension, _, scenario_folder, map_suffix, scen_suffix = FAMILIES[family]
    if family in {"dao", "sc1"}:
        scen = Path(__file__).resolve().parents[1] / "data" / scenario_folder / (path.name + scen_suffix)
    else:
        scen = path.with_name(path.name.removesuffix(map_suffix) + scen_suffix)
    if dimension == "3D":
        grid = parse_voxel_map(path.read_text())
        return grid, voxel_scenarios(scen.read_text(), path.name, grid)
    grid = parse_map(path.read_text())
    return grid, scenarios(scen.read_text(), path.name, grid)


def maps(root: Path, family: str) -> list[Path]:
    """List the family's maps that have a matching scenario file."""
    _, map_folder, scenario_folder, map_suffix, scen_suffix = FAMILIES[family]
    if family in {"dao", "sc1"}:
        map_dir = root / map_folder
        scen_dir = root / scenario_folder
        return sorted(
            p for p in map_dir.glob("*" + map_suffix)
            if (scen_dir / (p.name + scen_suffix)).exists()
        )
    map_dir = root / map_folder
    return sorted(
        p for p in map_dir.glob("*" + map_suffix)
        if p.with_name(p.name.removesuffix(map_suffix) + scen_suffix).exists()
    )


def select(
    root: Path,
    family: str,
    map_count: int,
    per_map: int,
    seed: int,
    max_reference: float = math.inf,
) -> Iterator[Task]:
    """Draw maps uniformly, then one query per equal-count length stratum.

    Rows whose optimal grid length exceeds ``max_reference`` are dropped
    before stratification, so the strata span the retained range.
    """
    rng = random.Random(f"{seed}-{family}")  # noqa: S311 - reproducible
    paths = maps(root, family)
    chosen = sorted(rng.sample(paths, min(map_count, len(paths))))
    for index, path in enumerate(chosen):
        _, rows = load(family, path)
        rows = [r for r in rows if 0 < r.reference <= max_reference]
        picked = sample(rows, min(per_map, len(rows)), seed + index)
        yield Task(family, path, tuple(picked))


def run_task(
    task: Task,
    config: Config,
    repeats: int,
) -> list[dict[str, object]]:
    """Run timed repetitions and one traced search for each query of a map.

    Parsing happens once per map, outside every timed region.
    """
    grid, _ = load(task.family, task.path)
    dimension = FAMILIES[task.family][0]
    shape = (
        grid.shape
        if isinstance(grid, VoxelGrid)
        else (grid.width, grid.height)
    )
    records = []
    for case in task.rows:
        runs = list(
            measure("Theta*", theta_star.plan, grid, case, config, repeats),
        )
        peak = peak_memory(
            theta_star.plan,
            grid,
            case,
            replace(config, timeout=config.timeout * 4),
        )
        euclid = math.dist(case.start, case.goal)
        for row in runs:
            row.update(
                family=task.family,
                dimension=dimension,
                map_shape="x".join(map(str, shape)),
                euclid=euclid,
                peak_kib=peak / 1024,
            )
            records.append(row)
    return records


def per_query(raw: pd.DataFrame) -> pd.DataFrame:
    """Collapse repetitions into one row per query with timing medians."""
    keys = ["dimension", "family", "map", "scenario"]
    first = raw.groupby(keys, sort=False).first().reset_index()
    grouped = raw.assign(ok=raw["status"] == "success").groupby(
        keys,
        sort=False,
    )
    timing = grouped.agg(
        ms=("ms", "median"),
        ms_iqr=("ms", lambda s: s.quantile(0.75) - s.quantile(0.25)),
        success=("ok", "all"),
    )
    first = first.drop(columns=["ms", "run", "seed", "ok"], errors="ignore")
    first = first.merge(timing.reset_index(), on=keys)
    first["ratio_astar"] = first["length"] / first["reference"]
    first["gap_astar_pct"] = 100 * (first["ratio_astar"] - 1)
    first["ratio_euclid"] = first["length"] / first["euclid"]
    return first


def _iqr(series: pd.Series) -> str:
    q1, q2, q3 = series.quantile([0.25, 0.5, 0.75])
    return f"{q2:.4g} [{q1:.4g}, {q3:.4g}]"


def summary(queries: pd.DataFrame) -> pd.DataFrame:
    """Report success rate and median [IQR] of every metric per family."""
    rows = []
    for (dimension, family), group in queries.groupby(
        ["dimension", "family"],
        sort=False,
    ):
        ok = group[group["success"]]
        paired = ok["reference"] - ok["length"]
        test = (
            stats.wilcoxon(paired, alternative="greater")
            if len(ok) and paired.any()
            else None
        )
        rows.append(
            {
                "dimension": dimension,
                "family": family,
                "maps": group["map"].nunique(),
                "queries": len(group),
                "success_rate": group["success"].mean(),
                "A* length": _iqr(ok["reference"]),
                "Theta* length": _iqr(ok["length"]),
                "Theta*/A* length": _iqr(ok["ratio_astar"]),
                "gap vs A* (%) mean": ok["gap_astar_pct"].mean(),
                "Theta*/Euclid": _iqr(ok["ratio_euclid"]),
                "runtime ms": _iqr(ok["ms"]),
                "expanded": _iqr(ok["expanded"]),
                "generated": _iqr(ok["generated"]),
                "LOS checks": _iqr(ok["checks"]),
                "peak KiB": _iqr(ok["peak_kib"]),
                "peak KiB max": ok["peak_kib"].max(),
                "Wilcoxon p (Theta* < A*)": (
                    test.pvalue if test is not None else math.nan
                ),
            },
        )
    return pd.DataFrame(rows)


def small_gap_cases(
    dimension: str,
    count: int,
    size: int,
    densities: Sequence[float],
    seed: int,
) -> Iterator[tuple[str, Grid | VoxelGrid, Scenario]]:
    """Draw connected endpoint pairs on small random 2D or 3D grids."""
    for density in densities:
        rng = random.Random(f"{seed}-{dimension}-{density}")  # noqa: S311
        index = 0
        while index < count:
            if dimension == "3D":
                grid = random_voxel_grid(size, density, rng)
            else:
                grid = Grid(
                    tuple(
                        "".join(
                            "@" if rng.random() < density else "."
                            for _ in range(size)
                        )
                        for _ in range(size)
                    ),
                )
            free = list(grid.cells())
            if len(free) < 2:
                continue
            start, goal = rng.sample(free, 2)
            reference = grid_optimum(grid, start, goal)
            if math.isinf(reference):
                continue
            label = f"{dimension}-{round(100 * density)}pct"
            yield (
                label,
                grid,
                Scenario(index, 0, label, start, goal, reference),
            )
            index += 1


def small_gap(case: tuple[str, Grid | VoxelGrid, Scenario]) -> dict:
    """Compare Theta* with the exact cell-center any-angle optimum."""
    label, grid, row = case
    optimum, _ = any_angle_optimum(grid, row.start, row.goal)
    result = theta_star.plan(grid, row.start, row.goal)
    return {
        "set": label,
        "dimension": label.split("-")[0],
        "density": label.split("-")[1],
        "instance": row.id,
        "euclid": math.dist(row.start, row.goal),
        "exact": optimum,
        "theta": result.length,
        "astar": row.reference,
        "expanded": result.expanded,
        "gap_exact_pct": 100 * (result.length / optimum - 1),
        "gap_astar_pct": 100 * (result.length / row.reference - 1),
        "astar_over_exact_pct": 100 * (row.reference / optimum - 1),
    }


def gap_summary(frame: pd.DataFrame) -> pd.DataFrame:
    """Mean, 95% t interval, share optimal and worst gap per set."""
    rows = []
    for name, group in frame.groupby("set", sort=False):
        gap = group["gap_exact_pct"]
        half = stats.t.ppf(0.975, len(gap) - 1) * gap.std() / np.sqrt(len(gap))
        rows.append(
            {
                "set": name,
                "n": len(gap),
                "Theta* gap to exact (%) mean": gap.mean(),
                "95% CI half-width": half,
                "Theta* optimal share": (gap < 1e-9).mean(),
                "Theta* gap max (%)": gap.max(),
                "A* gap to exact (%) mean": group[
                    "astar_over_exact_pct"
                ].mean(),
                "Theta* vs A* (%) mean": group["gap_astar_pct"].mean(),
            },
        )
    return pd.DataFrame(rows)


def sha256(path: Path) -> str:
    """Hex digest of a file, recorded in the scenario manifest."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass(frozen=True)
class Settings:
    """Sample sizes and budgets of one benchmark run.

    The defaults are the reported full run; ``quick()`` is a smoke test that
    finishes in about a minute.
    """

    seed: int = 2026
    maps_2d: int = 10
    maps_3d: int = 10
    per_map: int = 10
    max_ref_3d: float = 250.0
    repeats: int = 3
    timeout: float = 120.0
    gap_count: int = 100
    gap_side_2d: int = 32
    gap_side_3d: int = 16
    gap_densities: tuple[float, ...] = (0.1, 0.2, 0.3)
    workers: int = 6

    @classmethod
    def quick(cls, **changes: object) -> "Settings":
        """Two maps per family, three queries each, one repetition."""
        values = dict(
            maps_2d=2,
            maps_3d=2,
            per_map=3,
            repeats=1,
            gap_count=5,
        )
        values.update(changes)
        return cls(**values)

    def as_dict(self) -> dict[str, object]:
        """Plain values for metadata files."""
        return asdict(self)


@dataclass
class BenchmarkResult:
    """Every table one benchmark run produces."""

    manifest: pd.DataFrame
    raw: pd.DataFrame
    queries: pd.DataFrame
    summary: pd.DataFrame
    gaps: pd.DataFrame
    gap_summary: pd.DataFrame
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.tables = {
            "scenario-manifest": self.manifest,
            "raw": self.raw,
            "queries": self.queries,
            "summary": self.summary,
            "gap-small": self.gaps,
            "gap-summary": self.gap_summary,
        }

    def save(self, out: Path) -> None:
        """Write every table as CSV into ``out``."""
        out.mkdir(parents=True, exist_ok=True)
        for name, frame in self.tables.items():
            frame.to_csv(out / f"{name}.csv", index=False)


def tasks_for(data: Path, settings: Settings) -> list[Task]:
    """Select the maps and queries of all three families."""
    return [
        *select(
            data,
            "dao",
            settings.maps_2d,
            settings.per_map,
            settings.seed,
        ),
        *select(
            data,
            "sc1",
            settings.maps_2d,
            settings.per_map,
            settings.seed,
        ),
        *select(
            data,
            "warframe",
            settings.maps_3d,
            settings.per_map,
            settings.seed,
            settings.max_ref_3d,
        ),
    ]


def manifest_of(tasks: Sequence[Task]) -> pd.DataFrame:
    """One row per query with endpoints, A* reference and map digest."""
    return pd.DataFrame(
        {
            "family": task.family,
            "map": task.path.name,
            "map_sha256": sha256(task.path),
            "scenario": row.id,
            "start": row.start,
            "goal": row.goal,
            "astar_reference": row.reference,
        }
        for task in tasks
        for row in task.rows
    )


def run_benchmark(
    data: Path,
    settings: Settings,
    progress: Callable[[str], None] = lambda _: None,
) -> BenchmarkResult:
    """Run the MovingAI benchmark and the small-instance gap study.

    Maps are processed in ``settings.workers`` processes, largest file first
    so that the slowest tasks do not start last. ``progress`` receives one
    line per finished map.
    """
    tasks = tasks_for(data, settings)
    manifest = manifest_of(tasks)
    progress(f"{len(manifest)} queries on {len(tasks)} maps")
    config = Config(timeout=settings.timeout, seed=settings.seed)
    records = []
    tasks.sort(key=lambda t: t.path.stat().st_size, reverse=True)
    run = partial(run_task, config=config, repeats=settings.repeats)
    with ProcessPoolExecutor(settings.workers) as pool:
        for task, rows in zip(tasks, pool.map(run, tasks), strict=True):
            records.extend(rows)
            progress(f"{task.family}/{task.path.name}: done")
    raw = pd.DataFrame(records)
    queries = per_query(raw)

    cases = [
        *small_gap_cases(
            "2D",
            settings.gap_count,
            settings.gap_side_2d,
            settings.gap_densities,
            settings.seed,
        ),
        *small_gap_cases(
            "3D",
            settings.gap_count,
            settings.gap_side_3d,
            settings.gap_densities,
            settings.seed,
        ),
    ]
    with ProcessPoolExecutor(settings.workers) as pool:
        gaps = pd.DataFrame(pool.map(small_gap, cases, chunksize=8))
    progress(f"{len(gaps)} small gap instances: done")
    return BenchmarkResult(
        manifest,
        raw,
        queries,
        summary(queries),
        gaps,
        gap_summary(gaps),
    )


def bucket_profile(queries: pd.DataFrame, bins: int = 4) -> pd.DataFrame:
    """Median metrics per family within equal-count optimal-length bins."""
    ok = queries[queries["success"]].copy()
    ok["length_bin"] = ok.groupby("family")["reference"].transform(
        lambda s: pd.qcut(s, bins, labels=False, duplicates="drop"),
    )
    return (
        ok.groupby(["family", "length_bin"])
        .agg(
            queries=("scenario", "size"),
            astar_length=("reference", "median"),
            gap_astar_pct=("gap_astar_pct", "median"),
            ms=("ms", "median"),
            expanded=("expanded", "median"),
            los_per_expansion=(
                "checks",
                lambda s: (s / ok.loc[s.index, "expanded"]).median(),
            ),
            peak_kib=("peak_kib", "median"),
        )
        .reset_index()
    )


def growth_exponents(queries: pd.DataFrame) -> pd.DataFrame:
    """Log-log slopes of runtime, expansions and memory against path length.

    Also reports the slope of peak memory against generated nodes, which is
    one when memory is linear in the search frontier plus closed set.
    """
    ok = queries[queries["success"] & (queries["reference"] > 1)]
    rows = []
    for family, group in ok.groupby("family", sort=False):
        log_length = np.log(group["reference"])

        def slope(x: pd.Series, y: pd.Series) -> float:
            return float(np.polyfit(np.log(x), np.log(y), 1)[0])

        rows.append(
            {
                "family": family,
                "runtime ~ length^k": slope(group["reference"], group["ms"]),
                "expanded ~ length^k": slope(
                    group["reference"],
                    group["expanded"],
                ),
                "memory ~ generated^k": slope(
                    group["generated"],
                    group["peak_kib"],
                ),
                "KiB per generated node": float(
                    (group["peak_kib"] / group["generated"]).median(),
                ),
                "Spearman(length, gap)": float(
                    stats.spearmanr(log_length, group["gap_astar_pct"])[0],
                ),
            },
        )
    return pd.DataFrame(rows)
