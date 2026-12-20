"""Theta* on the shared scenario manifest (DAO, SC1 and Warframe 3D).

The study reads ``benchmarks/manifests/scenario-manifest.csv`` through
``benchmarks.jps_study.manifest_tasks`` (map digest, endpoints and reference
lengths are checked against ``data/``) and runs Theta*
(``algorithms.theta.theta_star``) through ``benchmarks.benchmark.measure``
and ``peak_memory``. Maps are distributed over worker processes; each worker
loads its own map.

Only Theta* is run. Its rows are written in the shared
``benchmarks.metrics.BenchmarkResult`` schema, so ``scripts/compare_results.py``
can put every algorithm of the repository into one report. The optimality gap
is measured against the scenario's reference length (the optimal 8/26-neighbour
grid length), so a negative gap means Theta* is shorter than any grid path.

``scripts/run_theta_benchmark.py`` is the command-line entry point.
"""

import math
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from time import perf_counter

import pandas as pd

from algorithms.theta import theta_star as theta
from benchmarks.benchmark import measure, peak_memory
from benchmarks.jps_study import DIMENSION, FAMILIES, MANIFEST, Task, _iqr, _markdown, load, manifest_tasks
from common.search import Config

__all__ = ["FAMILIES", "MANIFEST", "manifest_tasks"]

KEY = "theta"  # registry key, used in the shared schema
LABEL = "Theta*"  # label in raw.csv and queries.csv


def default_workers() -> int:
    return max(1, min(8, os.cpu_count() or 1))


def run_map(job: tuple) -> list[dict]:
    """Worker: timed repetitions plus one untimed memory run per query of one map."""
    family, name, ids, repeats, timeout, seed = job
    _, grid, rows = load(family, name)
    by_id = {c.id: c for c in rows}
    config = Config(timeout=timeout, seed=seed)
    records = []
    for case in (by_id[i] for i in ids):
        runs = list(measure(LABEL, theta.plan, grid, case, config, repeats))
        peak = peak_memory(theta.plan, grid, case, config)
        records.extend({"family": family, "dimension": DIMENSION[family], "peak_kib": peak / 1024, **row}
                       for row in runs)
    return records


def run(
    tasks: list[Task],
    repeats: int = 3,
    timeout: float = 120.0,
    seed: int = 2026,
    workers: int = 1,
    progress: Callable[[str], None] = lambda _: None,
) -> pd.DataFrame:
    """Raw records of every timed repetition, one job per manifest map."""
    # Largest maps first so that the slowest jobs do not start last.
    order = sorted(tasks, key=lambda t: -max(c.reference for c in t.cases))
    jobs = [(t.family, t.map, tuple(c.id for c in t.cases), repeats, timeout, seed) for t in order]
    records, begin = [], perf_counter()
    if workers > 1:
        with ProcessPoolExecutor(workers) as pool:
            futures = {pool.submit(run_map, job): job for job in jobs}
            for future in as_completed(futures):
                records.extend(future.result())
                job = futures[future]
                progress(f"{job[0]}/{job[1]}: done after {perf_counter() - begin:.1f} s")
    else:
        for job in jobs:
            records.extend(run_map(job))
            progress(f"{job[0]}/{job[1]}: done after {perf_counter() - begin:.1f} s")
    raw = pd.DataFrame(records)
    rank = {(t.family, t.map): i for i, t in enumerate(tasks)}
    raw["_rank"] = [rank[k] for k in zip(raw["family"], raw["map"], strict=True)]
    return raw.sort_values(["_rank", "scenario", "run"], kind="stable").drop(columns="_rank").reset_index(drop=True)


def per_query(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per query: median runtime and IQR; counters and paths are deterministic."""
    out = (raw.groupby(["family", "algorithm", "map", "scenario"], as_index=False, sort=False)
              .agg(reference=("reference", "first"), length=("length", "first"), valid=("valid", "all"),
                   status=("status", "first"), ms=("ms", "median"),
                   ms_q1=("ms", lambda s: s.quantile(0.25)), ms_q3=("ms", lambda s: s.quantile(0.75)),
                   expanded=("expanded", "first"), generated=("generated", "first"),
                   checks=("checks", "first"), waypoints=("waypoints", "first"), turns=("turns", "first"),
                   peak_kib=("peak_kib", "first")))
    solved = out["status"] == "success"
    out["valid"] = out["valid"] | ~solved  # unsolved queries have no path to validate
    out["gap_pct"] = (100 * (out["length"] / out["reference"] - 1)).where(solved)
    return out


def common_rows(queries: pd.DataFrame) -> pd.DataFrame:
    """Rows in the ``benchmarks.metrics.BenchmarkResult`` schema (plus ``family``)."""
    ok = queries["status"] == "success"
    return pd.DataFrame({
        "algorithm": KEY,
        "map_name": queries["map"],
        "scenario": queries["scenario"],
        "dimension": queries["family"].map(DIMENSION),
        "status": queries["status"],
        "valid": queries["valid"] & ok,
        "length": queries["length"].where(ok, math.inf),
        "optimality_gap_percent": queries["gap_pct"].where(ok, math.inf),
        "runtime_ms": queries["ms"],
        "expanded": queries["expanded"],
        "generated": queries["generated"],
        "evaluations": queries["checks"],
        "peak_memory_bytes": (queries["peak_kib"] * 1024).round().astype(int),
        "waypoints": queries["waypoints"],
        "family": queries["family"],
    })


def summary(queries: pd.DataFrame) -> pd.DataFrame:
    """Success, timeouts and median [Q1, Q3] of the shared metrics per family."""
    rows = []
    for family, g in queries.groupby("family", sort=False):
        ok = g[g["status"] == "success"]
        rows.append({
            "family": family, "algorithm": LABEL, "queries": len(g), "success": len(ok),
            "timeout": int((g["status"] == "timeout").sum()), "valid": int(ok["valid"].sum()),
            "length": _iqr(ok["length"]), "gap_mean_pct": ok["gap_pct"].mean(),
            "gap_min_pct": ok["gap_pct"].min(), "gap_max_pct": ok["gap_pct"].max(),
            "runtime_ms": _iqr(ok["ms"]), "expanded": _iqr(ok["expanded"]),
            "generated": _iqr(ok["generated"]), "evaluations": _iqr(ok["checks"]),
            "peak_kib": _iqr(ok["peak_kib"]), "peak_kib_max": ok["peak_kib"].max(),
            "waypoints": _iqr(ok["waypoints"]),
        })
    return pd.DataFrame(rows)


def report(tables: dict[str, pd.DataFrame], metadata: dict) -> str:
    """Markdown report of one run, written next to its CSV files."""
    lines = ["# Theta* run report", "",
             (f"Python {metadata['python'].split()[0]} on {metadata['platform']}, "
              f"{metadata['cpus']} CPUs, {metadata['memory_gib']} GiB RAM; "
              f"{metadata['repeats']} timed repetitions per query, {metadata['workers']} worker processes."), "",
             "## Summary: median [Q1, Q3] per family", "",
             "Gap is relative to the scenario's optimal grid length; negative means shorter than any grid path. "
             "`evaluations` are line-of-sight checks.", "",
             _markdown(tables["summary"]), ""]
    unsolved = tables["queries"][tables["queries"]["status"] != "success"]
    if not unsolved.empty:
        lines += ["## Unsolved queries", "",
                  _markdown(unsolved[["family", "map", "scenario", "reference", "status", "expanded"]]), ""]
    return "\n".join(lines)
