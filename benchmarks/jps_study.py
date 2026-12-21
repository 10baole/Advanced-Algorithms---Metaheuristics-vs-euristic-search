"""JPS versus the team A* on the shared scenario manifest (DAO, SC1 and Warframe 3D).

The study reads ``benchmarks/manifests/scenario-manifest.csv`` (the queries
exported by the Theta* benchmark), checks every map digest and endpoint
against ``data/``, then runs ``algorithms.jps`` and ``algorithms.a_star``
through ``benchmarks.benchmark.measure`` / ``peak_memory`` so that the raw
records have the same columns as the Theta* records. It also derives the
repository-wide ``benchmarks.metrics.BenchmarkResult`` rows used by
downstream tools that consume the shared metrics schema.

``scripts/run_jps_benchmark.py`` is the command-line entry point.
"""

import cProfile
import io
import itertools
import math
import pstats
import random
from collections.abc import Callable, Container, Iterator
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd
from scipy import stats

from algorithms.a_star import a_star
from algorithms.jps import jps
from benchmarks.benchmark import measure, peak_memory
from benchmarks.evaluation import sha256
from benchmarks.movingai import Scenario, parse_map, scenarios
from common.data_paths import resolve_map
from common.grid import Grid
from common.search import Config
from common.search import SearchResult as NativeResult
from common.voxel import VoxelGrid, parse_voxel_map, voxel_scenarios

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "benchmarks" / "manifests" / "scenario-manifest.csv"
DATA = ROOT / "data"
FAMILIES_2D = ("dao", "sc1")
FAMILIES = (*FAMILIES_2D, "warframe")
DIMENSION = {"dao": "2D", "sc1": "2D", "warframe": "3D"}
# Registry key -> label used in the raw records.
PLANNERS = {"jps": "JPS", "a_star": "A*"}
BASE = {"jps": jps.plan, "a_star": a_star.plan}


def native(planner: Callable) -> Callable[..., NativeResult]:
    """Adapt a ``plan`` returning ``common.types.SearchResult`` to ``benchmark.measure``.

    ``measure`` reads ``result.profile``; the shared result type has none.
    """
    def run(grid, start, goal, config):
        r = planner(grid, start, goal, config)
        return NativeResult(r.status, r.path, r.length, r.expanded, r.generated, r.checks, None)
    return run


@dataclass(frozen=True)
class Task:
    """One manifest map with its grid and the manifest's queries on it."""

    family: str
    map: str
    grid: Grid | VoxelGrid
    cases: tuple[Scenario, ...]


def load_2d(family: str, name: str, data: Path = DATA) -> tuple[Path, Grid, list[Scenario]]:
    """Parse a DAO/SC1 map and its scenarios from ``data/<family>-map`` and ``data/<family>-scen``."""
    map_path, scen_path = resolve_map(family, name)
    if data != DATA:
        map_path = data / map_path.relative_to(DATA)
        scen_path = data / scen_path.relative_to(DATA)
    if not map_path.exists() or not scen_path.exists():
        raise FileNotFoundError(f"Missing {map_path} or {scen_path}; run scripts/download_benchmarks.py")
    grid = parse_map(map_path.read_text())
    return map_path, grid, scenarios(scen_path.read_text(), map_path.name, grid)


def load_3d(name: str, data: Path = DATA) -> tuple[Path, VoxelGrid, list[Scenario]]:
    """Parse a Warframe ``.3dmap`` and its ``.3dscen`` from ``data/voxels/warframe``."""
    map_path, scen_path = resolve_map("warframe", name)
    if data != DATA:
        map_path = data / map_path.relative_to(DATA)
        scen_path = data / scen_path.relative_to(DATA)
    if not map_path.exists() or not scen_path.exists():
        raise FileNotFoundError(f"Missing {map_path} or {scen_path}; run scripts/download_benchmarks.py")
    grid = parse_voxel_map(map_path.read_text())
    return map_path, grid, voxel_scenarios(scen_path.read_text(), map_path.name, grid)


def load(family: str, name: str, data: Path = DATA):
    return load_3d(name, data) if DIMENSION[family] == "3D" else load_2d(family, name, data)


def _point(text: str) -> tuple[int, ...]:
    return tuple(int(v) for v in text.strip("() ").split(","))


def manifest_tasks(
    manifest: Path = MANIFEST,
    data: Path = DATA,
    families: tuple[str, ...] = FAMILIES,
    n_maps: int | None = None,
    per_map: int | None = None,
) -> list[Task]:
    """Load the manifest queries, verifying digest, endpoints and reference.

    ``n_maps`` and ``per_map`` keep the first maps / queries of each family
    for a smoke run; ``None`` keeps everything.
    """
    table = pd.read_csv(manifest)
    tasks = []
    for family in families:
        rows = table[table["family"] == family]
        for name in list(dict.fromkeys(rows["map"]))[:n_maps]:
            path, grid, cases = load(family, name, data)
            chosen = rows[rows["map"] == name].head(per_map)
            if sha256(path) != chosen["map_sha256"].iloc[0]:
                raise ValueError(f"SHA-256 mismatch for {family}/{name}")
            by_id = {c.id: c for c in cases}
            picked = []
            for row in chosen.itertuples():
                case = by_id[int(row.scenario)]
                if (case.start, case.goal) != (_point(row.start), _point(row.goal)) or not math.isclose(
                    case.reference, row.astar_reference, rel_tol=1e-9
                ):
                    raise ValueError(f"Manifest row does not match {family}/{name} #{row.scenario}")
                picked.append(case)
            tasks.append(Task(family, name, grid, tuple(picked)))
    return tasks


def cases(tasks: list[Task]) -> Iterator[tuple[str, Grid | VoxelGrid, Scenario]]:
    for task in tasks:
        for case in task.cases:
            yield task.family, task.grid, case


def run(
    tasks: list[Task],
    repeats: int = 1,
    timeout: float = 120.0,
    seed: int = 2026,
    progress: Callable[[str], None] = lambda _: None,
    on_query: Callable[[list[dict[str, object]]], None] | None = None,
    skip: Container[tuple[str, str, int]] = frozenset(),
) -> pd.DataFrame:
    """Timed repetitions plus one untimed ``tracemalloc`` run per planner and query.

    ``on_query`` receives the rows of both planners after each query, for
    checkpointing. Queries whose ``(family, map, scenario)`` key is in
    ``skip`` were finished by an earlier run and are left out.
    """
    records: list[dict[str, object]] = []
    config = Config(timeout=timeout, seed=seed)
    begin = perf_counter()
    for task in tasks:
        pending = [
            case
            for case in task.cases
            if (task.family, task.map, case.id) not in skip
        ]
        if not pending:
            continue
        for case in pending:
            query_rows: list[dict[str, object]] = []
            for key, label in PLANNERS.items():
                planner = native(BASE[key])
                runs = list(measure(label, planner, task.grid, case, config, repeats))
                peak = peak_memory(planner, task.grid, case, config)
                for row in runs:
                    query_rows.append(dict(family=task.family, dimension=DIMENSION[task.family],
                                           peak_kib=peak / 1024, **row))
            records.extend(query_rows)
            if on_query is not None:
                on_query(query_rows)
        progress(f"{task.family}/{task.map}: done after {perf_counter() - begin:.1f} s")
    return pd.DataFrame(records)


def per_query(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per (algorithm, query): median runtime; counters are deterministic."""
    keys = ["family", "algorithm", "map", "scenario"]
    out = (raw.groupby(keys, as_index=False, sort=False)
              .agg(reference=("reference", "first"), length=("length", "first"),
                   valid=("valid", "all"), status=("status", "first"),
                   ms=("ms", "median"), ms_q1=("ms", lambda s: s.quantile(0.25)),
                   ms_q3=("ms", lambda s: s.quantile(0.75)),
                   expanded=("expanded", "first"), generated=("generated", "first"),
                   checks=("checks", "first"), waypoints=("waypoints", "first"),
                   peak_kib=("peak_kib", "first")))
    out["gap_pct"] = 100 * (out["length"] / out["reference"] - 1)
    return out


def common_rows(queries: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Rows in the ``benchmarks.metrics.BenchmarkResult`` schema, one table per algorithm."""
    tables = {}
    for key, label in PLANNERS.items():
        q = queries[queries["algorithm"] == label]
        tables[key] = pd.DataFrame({
            "algorithm": key,
            "map_name": q["map"],
            "scenario": q["scenario"],
            "dimension": q["family"].map(DIMENSION),
            "status": q["status"],
            "valid": q["valid"],
            "length": q["length"].where(q["valid"], math.inf),
            "optimality_gap_percent": q["gap_pct"].where(q["valid"], math.inf),
            "runtime_ms": q["ms"],
            "expanded": q["expanded"],
            "generated": q["generated"],
            "evaluations": q["checks"],
            "peak_memory_bytes": (q["peak_kib"] * 1024).round().astype(int),
            "waypoints": q["waypoints"],
            "family": q["family"],
        })
    return tables


def _iqr(series: pd.Series) -> str:
    q1, q2, q3 = series.quantile([0.25, 0.5, 0.75])
    return f"{q2:.4g} [{q1:.4g}, {q3:.4g}]"


def summary(queries: pd.DataFrame) -> pd.DataFrame:
    """Success rate and median [IQR] of the five shared metrics per family and algorithm."""
    rows = []
    for (family, algorithm), g in queries.groupby(["family", "algorithm"], sort=False):
        ok = g[g["status"] == "success"]
        rows.append({
            "family": family, "algorithm": algorithm, "queries": len(g),
            "success": len(ok), "valid": int(g["valid"].sum()),
            "length": _iqr(ok["length"]), "gap_mean_pct": ok["gap_pct"].mean(),
            "gap_max_pct": ok["gap_pct"].abs().max(),
            "runtime_ms": _iqr(ok["ms"]), "expanded": _iqr(ok["expanded"]),
            "generated": _iqr(ok["generated"]), "checks": _iqr(ok["checks"]),
            "peak_kib": _iqr(ok["peak_kib"]), "peak_kib_max": ok["peak_kib"].max(),
        })
    return pd.DataFrame(rows)


def paired(queries: pd.DataFrame) -> pd.DataFrame:
    """Per-query wide table: JPS and A* side by side."""
    wide = queries.pivot(index=["family", "map", "scenario"], columns="algorithm",
                               values=["reference", "length", "ms", "expanded", "generated",
                                       "checks", "peak_kib"])
    wide.columns = [f"{metric}_{'jps' if algo == 'JPS' else 'astar'}" for metric, algo in wide.columns]
    wide = wide.drop(columns=["reference_astar"]).rename(columns={"reference_jps": "reference"})
    return wide.reset_index()


def ratios(pairs: pd.DataFrame) -> pd.DataFrame:
    """Median per-query JPS/A* ratios (< 1 means JPS uses less)."""
    r = pd.DataFrame({
        "family": pairs["family"],
        "expanded": pairs["expanded_jps"] / pairs["expanded_astar"].clip(lower=1),
        "generated": pairs["generated_jps"] / pairs["generated_astar"].clip(lower=1),
        "runtime": pairs["ms_jps"] / pairs["ms_astar"],
        "checks": pairs["checks_jps"] / pairs["checks_astar"].clip(lower=1),
        "memory": pairs["peak_kib_jps"] / pairs["peak_kib_astar"],
        "length_abs_diff": (pairs["length_jps"] - pairs["length_astar"]).abs(),
    })
    return r.groupby("family", sort=False).agg(
        expanded=("expanded", "median"), generated=("generated", "median"),
        runtime=("runtime", "median"), checks=("checks", "median"),
        memory=("memory", "median"), length_abs_diff_max=("length_abs_diff", "max"),
    ).reset_index()


def wilcoxon(pairs: pd.DataFrame) -> pd.DataFrame:
    """One-sided paired Wilcoxon signed-rank tests, H1: JPS < A*."""
    rows = []
    for family, g in pairs.groupby("family", sort=False):
        for metric in ("ms", "expanded", "peak_kib"):
            diff = (g[f"{metric}_jps"] - g[f"{metric}_astar"]).dropna()
            if len(diff) < 2:
                continue
            test = stats.wilcoxon(diff, alternative="less") if diff.any() else None
            rows.append({
                "family": family, "metric": metric, "n": len(diff),
                "jps_lower": int((diff < 0).sum()),
                "statistic": test.statistic if test else math.nan,
                "p_one_sided": test.pvalue if test else math.nan,
            })
    return pd.DataFrame(rows)


def ablation_length(pairs: pd.DataFrame) -> pd.DataFrame:
    """Pruning benefit by optimal-length quartile (JPS without pruning is A*)."""
    p = pairs.copy()
    p["quartile"] = p.groupby("family")["reference"].transform(
        lambda s: pd.qcut(s, 4, labels=False, duplicates="drop").fillna(0).map(
            {0: "Q1 short", 1: "Q2", 2: "Q3", 3: "Q4 long"}))
    p["expanded_ratio"] = p["expanded_jps"] / p["expanded_astar"].clip(lower=1)
    p["runtime_ratio"] = p["ms_jps"] / p["ms_astar"]
    return (p.groupby(["family", "quartile"], observed=True, sort=False)
             .agg(queries=("scenario", "size"), reference_median=("reference", "median"),
                  expanded_jps_over_astar=("expanded_ratio", "median"),
                  runtime_jps_over_astar=("runtime_ratio", "median"))
             .reset_index())


def ablation_jump_cost(pairs: pd.DataFrame) -> pd.DataFrame:
    """Hidden cost of jumping: cells scanned and microseconds per expanded node."""
    p = pd.DataFrame({
        "family": pairs["family"],
        "scanned_per_jump_point": pairs["checks_jps"] / pairs["expanded_jps"].clip(lower=1),
        "us_per_astar_node": 1000 * pairs["ms_astar"] / pairs["expanded_astar"].clip(lower=1),
        "us_per_jump_point": 1000 * pairs["ms_jps"] / pairs["expanded_jps"].clip(lower=1),
        "node_speedup": pairs["expanded_astar"] / pairs["expanded_jps"].clip(lower=1),
        "runtime_speedup": pairs["ms_astar"] / pairs["ms_jps"],
    })
    return p.groupby("family", sort=False).median().reset_index()


def weight_sweep(tasks: list[Task], weights=(1.0, 1.05, 1.1, 1.2, 1.5, 2.0),
                 timeout: float = 120.0) -> pd.DataFrame:
    """JPS with f = g + w*h; the gap bound is (w - 1) * 100 %."""
    rows = []
    for w in weights:
        for family, grid, case in cases(tasks):
            r = jps.plan(grid, case.start, case.goal, Config(weight=w, timeout=timeout))
            rows.append({
                "family": family, "map": case.map, "scenario": case.id, "weight": w,
                "reference": case.reference, "length": r.length,
                "gap_pct": 100 * (r.length / case.reference - 1) if case.reference else 0.0,
                "expanded": r.expanded, "generated": r.generated, "checks": r.checks,
                "status": r.status,
            })
    return pd.DataFrame(rows)


def weight_summary(sweep: pd.DataFrame) -> pd.DataFrame:
    return (sweep.assign(suboptimal=sweep["gap_pct"] > 1e-6)
                 .groupby(["family", "weight"])
                 .agg(gap_mean_pct=("gap_pct", "mean"), gap_max_pct=("gap_pct", "max"),
                      suboptimal_queries=("suboptimal", "sum"),
                      expanded_median=("expanded", "median"), checks_median=("checks", "median"))
                 .reset_index()
                 .assign(gap_bound_pct=lambda d: 100 * (d["weight"] - 1)))


def scaling(queries: pd.DataFrame) -> pd.DataFrame:
    """Log-log slopes of runtime and expansions against optimal length, per family."""
    rows = []
    for (family, algorithm), g in queries.groupby(["family", "algorithm"], sort=False):
        for metric in ("ms", "expanded"):
            d = g[(g["reference"] > 0) & (g[metric] > 0)]
            if d["reference"].nunique() < 2:
                continue
            slope, _ = np.polyfit(np.log(d["reference"]), np.log(d[metric]), 1)
            rows.append({"family": family, "algorithm": algorithm, "metric": metric, "slope": slope})
    return pd.DataFrame(rows)


def jump_limit_sweep(tasks: list[Task], limits=(1, 2, 3, 4, 8, 16), timeout: float = 120.0) -> pd.DataFrame:
    """3D only: effect of the jump-length bound of ``jps3d`` (optimality is unaffected)."""
    from algorithms.jps import jps3d

    rows = []
    for family, grid, case in cases(tasks):
        if DIMENSION[family] != "3D":
            continue
        for limit in limits:
            begin = perf_counter()
            r = jps3d.plan(grid, case.start, case.goal, Config(timeout=timeout), limit=limit)
            rows.append({
                "family": family, "map": case.map, "scenario": case.id, "limit": limit,
                "reference": case.reference, "length": r.length, "status": r.status,
                "ms": 1000 * (perf_counter() - begin),
                "expanded": r.expanded, "generated": r.generated, "checks": r.checks,
            })
    return pd.DataFrame(rows)


def holdout_tasks(tasks: list[Task], per_map: int = 10, seed: int = 2027, max_length: float = 250.0) -> list[Task]:
    """3D tuning set disjoint from the reported queries.

    On every Warframe map of ``tasks``, draws ``per_map`` scenarios that are not
    in the manifest, one per equal-size stratum of optimal length (<= ``max_length``,
    as in the manifest), with its own seed. Used to choose the jump bound of
    ``jps3d`` without looking at the reported queries.
    """
    rng = random.Random(seed)
    held = []
    for task in tasks:
        if DIMENSION[task.family] != "3D":
            continue
        _, grid, rows = load(task.family, task.map)
        used = {c.id for c in task.cases}
        pool = sorted((c for c in rows if c.id not in used and 0 < c.reference <= max_length),
                      key=lambda c: (c.reference, c.id))
        if len(pool) < per_map:
            continue
        bounds = [round(i * len(pool) / per_map) for i in range(per_map + 1)]
        picked = tuple(rng.choice(pool[a:b]) for a, b in itertools.pairwise(bounds))
        held.append(Task(task.family, task.map, grid, picked))
    return held


def jump_limit_summary(sweep: pd.DataFrame) -> pd.DataFrame:
    if sweep.empty:
        return sweep
    return (sweep.assign(gap_pct=100 * (sweep["length"] / sweep["reference"] - 1))
                 .groupby(["family", "limit"])
                 .agg(queries=("scenario", "size"), solved=("status", lambda s: int((s == "success").sum())),
                      gap_max_pct=("gap_pct", "max"), ms_median=("ms", "median"),
                      expanded_median=("expanded", "median"), checks_median=("checks", "median"))
                 .reset_index())


def profile_longest(tasks: list[Task], family: str = "sc1") -> str:
    """Share of time spent jumping and a cProfile table on the family's longest query."""
    from algorithms.jps import jps3d

    pool = [(g, c) for f, g, c in cases(tasks) if f == family]
    if not pool:
        return ""
    grid, case = max(pool, key=lambda t: t[1].reference)
    spent, depth = [0.0], [0]

    def timed(fn):
        def wrapper(*args):
            if depth[0]:
                return fn(*args)
            depth[0] = 1
            t = perf_counter()
            try:
                return fn(*args)
            finally:
                spent[0] += perf_counter() - t
                depth[0] = 0
        return wrapper

    module, names = (jps3d, ("_jump",)) if DIMENSION[family] == "3D" else (jps, ("jump_straight", "jump_diagonal"))
    originals = {name: getattr(module, name) for name in names}
    for name, fn in originals.items():
        setattr(module, name, timed(fn))
    try:
        t0 = perf_counter()
        jps.plan(grid, case.start, case.goal)
        total = perf_counter() - t0
    finally:
        for name, fn in originals.items():
            setattr(module, name, fn)
    profiler = cProfile.Profile()
    profiler.enable()
    jps.plan(grid, case.start, case.goal)
    profiler.disable()
    buf = io.StringIO()
    pstats.Stats(profiler, stream=buf).sort_stats("tottime").print_stats(8)
    return (f"[{family}] Query {case.map} #{case.id}, optimal length {case.reference:.1f}: {1000 * total:.0f} ms\n"
            f"Time inside {', '.join(names)}: {100 * spent[0] / total:.1f}%\n\n"
            + buf.getvalue())


def _markdown(frame: pd.DataFrame, digits: int = 4) -> str:
    """GitHub table without the optional ``tabulate`` dependency."""
    def cell(value) -> str:
        if isinstance(value, float):
            return f"{value:.{digits}g}"
        return str(value)
    header = "| " + " | ".join(map(str, frame.columns)) + " |"
    rule = "|" + "---|" * len(frame.columns)
    rows = ["| " + " | ".join(cell(v) for v in row) + " |" for row in frame.itertuples(index=False)]
    return "\n".join([header, rule, *rows])


def report(tables: dict[str, pd.DataFrame], profile: str, metadata: dict) -> str:
    """Markdown report of one run, written next to its CSV files."""
    sections = [
        ("Summary: median [Q1, Q3] per family and algorithm", "summary"),
        ("Per-query JPS / A* ratios (median; < 1 means JPS uses less)", "ratios"),
        ("Paired one-sided Wilcoxon signed-rank tests (H1: JPS < A*)", "wilcoxon"),
        ("Log-log slopes against optimal length", "scaling"),
        ("Ablation 1: pruning benefit by optimal-length quartile", "ablation-length"),
        ("Ablation 2: hidden cost of jumping", "ablation-jump-cost"),
        ("Ablation 3: weighted heuristic f = g + w*h (gap bound (w - 1) * 100 %)", "weight-summary"),
        ("Ablation 4 (3D): jump-length bound of jps3d, held-out tuning queries", "jump-limit-holdout-summary"),
        ("Ablation 4 (3D): jump-length bound of jps3d, reported queries", "jump-limit-summary"),
    ]
    lines = ["# JPS vs A* run report", "",
             (f"Python {metadata['python'].split()[0]} on {metadata['platform']}, "
              f"{metadata['cpus']} CPUs, {metadata['memory_gib']} GiB RAM; "
              f"{metadata['repeats']} timed repetitions per query."), ""]
    for title, name in sections:
        if name not in tables or tables[name].empty:
            continue
        lines += [f"## {title}", "", _markdown(tables[name]), ""]
    lines += ["## Profiling (longest query per family)", "", "```", profile.rstrip(), "```", ""]
    return "\n".join(lines)
