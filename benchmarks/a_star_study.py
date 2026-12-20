"""A* benchmark study over selected complete MovingAI/Warframe datasets."""

import math
from collections.abc import Callable
from time import perf_counter

import numpy as np
import pandas as pd

from algorithms.a_star import a_star
from benchmarks.benchmark import measure, peak_memory
from benchmarks.jps_study import DATA, DIMENSION, FAMILIES, Task, load
from common.data_paths import movingai_family, voxel_family
from common.search import Config, SearchResult as NativeResult


def dataset_tasks(
    families: tuple[str, ...] = FAMILIES,
    n_maps: int | None = None,
    per_map: int | None = None,
) -> list[Task]:
    """Load every scenario from sorted maps in each selected dataset family."""
    tasks = []
    for family in families:
        if family == "warframe":
            folder, pattern = voxel_family(family), "*.3dmap"
        else:
            folder, pattern = movingai_family(family), "*.map"
        maps = sorted(folder.glob(pattern))
        if not maps:
            raise FileNotFoundError(
                f"No {pattern} maps found for {family} in {folder}",
            )
        if n_maps is not None:
            maps = maps[:n_maps]
        for map_path in maps:
            _, grid, scenarios = load(family, map_path.name, DATA)
            selected = scenarios if per_map is None else scenarios[:per_map]
            tasks.append(Task(family, map_path.name, grid, tuple(selected)))
    return tasks


def query_gap_pct(queries: pd.DataFrame) -> pd.Series:
    """Calculate percentage gaps, defining a zero-length query's gap as zero."""
    gap = 100 * (queries["length"] / queries["reference"] - 1)
    return gap.mask(queries["reference"] == 0, 0.0)


def native(planner: Callable) -> Callable[..., NativeResult]:
    """Adapt A*'s native result type to the benchmark result interface."""
    def run(grid, start, goal, config):
        result = planner(grid, start, goal, config)
        return NativeResult(
            result.status,
            result.path,
            result.length,
            result.expanded,
            result.generated,
            result.checks,
            None,
        )
    return run


def run(
    tasks: list[Task],
    repeats: int = 3,
    timeout: float = 120.0,
    seed: int = 2026,
    progress: Callable[[str], None] = lambda _: None,
    on_query: Callable[[list[dict[str, object]]], None] | None = None,
) -> pd.DataFrame:
    """Run each scenario and optionally checkpoint its repetitions."""
    records: list[dict[str, object]] = []
    config = Config(timeout=timeout, seed=seed)
    begin = perf_counter()
    planner = native(a_star.plan)
    for task in tasks:
        for case in task.cases:
            runs = list(measure("A*", planner, task.grid, case, config, repeats))
            peak = peak_memory(planner, task.grid, case, config)
            query_rows: list[dict[str, object]] = []
            for row in runs:
                record: dict[str, object] = {
                    "family": task.family,
                    "dimension": DIMENSION[task.family],
                    "peak_kib": peak / 1024,
                    **row,
                }
                records.append(record)
                query_rows.append(record)
            if on_query is not None:
                on_query(query_rows)
        progress(f"{task.family}/{task.map}: done after {perf_counter() - begin:.1f} s")
    return pd.DataFrame(records)


def per_query(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per query with median runtime and deterministic counters."""
    keys = ["family", "algorithm", "map", "scenario"]
    out = (
        raw.groupby(keys, as_index=False, sort=False)
        .agg(
            reference=("reference", "first"),
            length=("length", "first"),
            valid=("valid", "all"),
            status=("status", "first"),
            ms=("ms", "median"),
            ms_q1=("ms", lambda s: s.quantile(0.25)),
            ms_q3=("ms", lambda s: s.quantile(0.75)),
            expanded=("expanded", "first"),
            generated=("generated", "first"),
            checks=("checks", "first"),
            waypoints=("waypoints", "first"),
            peak_kib=("peak_kib", "first"),
        )
    )
    out["gap_pct"] = query_gap_pct(out)
    return out


def common_rows(queries: pd.DataFrame) -> pd.DataFrame:
    """Return benchmark metrics rows in the shared repository schema."""
    return pd.DataFrame({
        "algorithm": "a_star",
        "map_name": queries["map"],
        "scenario": queries["scenario"],
        "dimension": queries["family"].map(DIMENSION),
        "status": queries["status"],
        "valid": queries["valid"],
        "length": queries["length"].where(queries["valid"], math.inf),
        "optimality_gap_percent": queries["gap_pct"].where(queries["valid"], math.inf),
        "runtime_ms": queries["ms"],
        "expanded": queries["expanded"],
        "generated": queries["generated"],
        "evaluations": queries["checks"],
        "peak_memory_bytes": (queries["peak_kib"] * 1024).round().astype(int),
        "waypoints": queries["waypoints"],
        "family": queries["family"],
    })


def _iqr(series: pd.Series) -> str:
    q1, q2, q3 = series.quantile([0.25, 0.5, 0.75])
    return f"{q2:.4g} [{q1:.4g}, {q3:.4g}]"


def summary(queries: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (family, algorithm), group in queries.groupby(
        ["family", "algorithm"], sort=False
    ):
        successful = group[group["status"] == "success"]
        rows.append({
            "family": family,
            "algorithm": algorithm,
            "queries": len(group),
            "success": len(successful),
            "valid": int(group["valid"].sum()),
            "length": _iqr(successful["length"]),
            "gap_mean_pct": successful["gap_pct"].mean(),
            "gap_max_pct": successful["gap_pct"].abs().max(),
            "runtime_ms": _iqr(successful["ms"]),
            "expanded": _iqr(successful["expanded"]),
            "generated": _iqr(successful["generated"]),
            "checks": _iqr(successful["checks"]),
            "peak_kib": _iqr(successful["peak_kib"]),
        })
    return pd.DataFrame(rows)


def scaling(queries: pd.DataFrame) -> pd.DataFrame:
    """Log-log slope of runtime and expansions against optimal length."""
    rows = []
    for (family, algorithm), group in queries.groupby(
        ["family", "algorithm"], sort=False
    ):
        for metric in ("ms", "expanded"):
            data = group[
                (group["reference"] > 0)
                & (group[metric] > 0)
            ]
            if len(data) < 2:
                continue
            slope, _ = np.polyfit(
                np.log(data["reference"]),
                np.log(data[metric]),
                1,
            )
            rows.append({
                "family": family,
                "algorithm": algorithm,
                "metric": metric,
                "slope": slope,
            })
    return pd.DataFrame(rows)


def report(tables: dict[str, pd.DataFrame], metadata: dict) -> str:
    def markdown(frame: pd.DataFrame) -> str:
        header = "| " + " | ".join(map(str, frame.columns)) + " |"
        rule = "|" + "---|" * len(frame.columns)
        rows = [
            "| " + " | ".join(
                f"{value:.4g}" if isinstance(value, float) else str(value)
                for value in row
            ) + " |"
            for row in frame.itertuples(index=False)
        ]
        return "\n".join([header, rule, *rows])

    lines = [
        "# A* study run report",
        "",
        (
            f"Python {metadata['python'].split()[0]} on {metadata['platform']}, "
            f"{metadata['cpus']} CPUs, {metadata['memory_gib']} GiB RAM; "
            f"{metadata['repeats']} timed repetitions per query."
        ),
        "",
    ]
    for title, name in (
        ("Summary", "summary"),
        ("Log-log scaling", "scaling"),
    ):
        if name in tables and not tables[name].empty:
            lines += [f"## {title}", "", markdown(tables[name]), ""]
    return "\n".join(lines)
