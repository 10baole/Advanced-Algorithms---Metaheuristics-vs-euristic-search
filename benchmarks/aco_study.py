"""Replicated ACO runs over the selected MovingAI and Warframe queries."""

import itertools
import math
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict
from functools import lru_cache

import pandas as pd

from algorithms.aco.aco import Trace, plan, warm_up
from benchmarks.benchmark import measure, peak_memory
from benchmarks.jps_study import DIMENSION, load, native
from benchmarks.metrics import BenchmarkResult

HISTORY_COLUMNS = ["family", "map", "scenario", "seed", "round", "seconds", "length"]


@lru_cache(maxsize=2)
def cached_load(family, name):
    """Per-process map cache: consecutive scenario jobs usually share a map."""
    return load(family, name)


def run_map(job):
    family, name, ids, config, repeats = job
    _, grid, cases = cached_load(family, name)
    by_id = {c.id: c for c in cases}
    warm_up(family, config.aco_variant)
    records, history = [], []
    example = None

    def search(grid, start, goal, settings):
        nonlocal trace, path, status
        trace = Trace()
        result = plan(grid, start, goal, settings, trace=trace)
        path, status = result.path, result.status
        return result

    planner = native(search)
    for index in ids:
        case = by_id[index]
        trace = path = status = None
        runs = []
        for row in measure("ACO", planner, grid, case, config, repeats):
            if row["valid"]:
                if row["length"] < case.reference - 1e-6 or any(
                    max(abs(a - b) for a, b in zip(p, q)) != 1
                    for p, q in itertools.pairwise(path)
                ):
                    raise ValueError(f"Invalid grid path on {name} #{index}")
                if example is None:
                    example = (family, name, index, path)
            for epoch, (seconds, length) in enumerate(trace.history):
                history.append(
                    (family, name, index, row["seed"], epoch, seconds, length)
                )
            runs.append(
                dict(
                    **row,
                    family=family,
                    dimension=DIMENSION[family],
                    variant=config.aco_variant,
                    ants=config.ants,
                    rounds=config.rounds,
                    init_steps=trace.init_steps,
                    ant_steps=trace.ant_steps,
                    ants_attempted=trace.attempted,
                    ants_completed=trace.completed,
                    initial_length=trace.history[0][1] if trace.history else math.nan,
                    first_solution_ms=1000 * trace.history[0][0]
                    if trace.history
                    else math.nan,
                    improved_round=next(
                        (
                            i
                            for i, (_, c) in enumerate(trace.history)
                            if c < trace.history[0][1]
                        ),
                        None,
                    ),
                )
            )
        peak = peak_memory(planner, grid, case, config)
        for row in runs:
            records.append(
                dict(
                    **row,
                    memory_status=status,
                    python_peak_bytes=peak,
                    native_bytes=trace.native_bytes,
                    peak_memory_bytes=peak + trace.native_bytes
                    if status == "success"
                    else math.nan,
                )
            )
    return records, history, example


def run(tasks, config, repeats, workers, on_query=None, skip=frozenset(), progress=print):
    """Replicated runs of every selected query, one job per scenario.

    ``on_query(rows, history, example)`` receives each finished scenario with
    all its seeds, for checkpointing, so an interruption loses at most one
    scenario per worker. Queries whose ``(family, map, scenario)`` key is in
    ``skip`` were finished by an earlier run and are left out.
    """
    jobs = [
        (t.family, t.map, (c.id,), config, repeats)
        for t in tasks
        for c in t.cases
        if (t.family, t.map, c.id) not in skip
    ]
    records, history, examples = [], [], {}

    def collect(job, result):
        rows, points, example = result
        records.extend(rows)
        history.extend(points)
        if example:
            examples.setdefault(job[0], example)
        if on_query is not None:
            on_query(rows, points, example)
        progress(f"{job[0]} {job[1]} #{job[2][0]}: {len(rows)} runs")

    if workers == 1:
        for job in jobs:
            collect(job, run_map(job))
    else:
        with ProcessPoolExecutor(workers) as pool:
            futures = {pool.submit(run_map, job): job for job in jobs}
            for future in as_completed(futures):
                collect(futures[future], future.result())
    return (
        pd.DataFrame(records),
        pd.DataFrame(history, columns=HISTORY_COLUMNS),
        examples,
    )


def per_query(raw):
    rows = []
    for (family, name, index), g in raw.groupby(
        ["family", "map", "scenario"], sort=False
    ):
        ok = g[g.valid]
        timeouts = int((g.status == "timeout").sum())
        status = "success" if len(ok) else "timeout" if timeouts else "unreachable"
        ref = g.reference.iloc[0]
        length = ok.length.median() if len(ok) else math.inf
        gap = (100 * (length / ref - 1) if ref else 0.0) if len(ok) else math.inf
        rows.append(
            dict(
                family=family,
                map=name,
                scenario=index,
                variant=g.variant.iloc[0],
                reference=ref,
                runs=len(g),
                success=len(ok),
                timeout=timeouts,
                unreachable=len(g) - len(ok) - timeouts,
                success_rate=len(ok) / len(g),
                status=status,
                length=length,
                gap_pct=gap,
                length_q1=ok.length.quantile(0.25),
                length_q3=ok.length.quantile(0.75),
                improvement=(ok.initial_length - ok.length).median(),
                ms=g.ms.median(),
                ms_q1=g.ms.quantile(0.25),
                ms_q3=g.ms.quantile(0.75),
                peak_memory_bytes=g.peak_memory_bytes.iloc[0],
                **{
                    k: round(g[k].median()) for k in ("expanded", "generated", "checks")
                },
                waypoints=round(ok.waypoints.median()) if len(ok) else 0,
            )
        )
    return pd.DataFrame(rows)


def common_rows(queries):
    return pd.DataFrame(
        [
            dict(
                asdict(
                    BenchmarkResult(
                        "aco" if q.variant == "aco" else f"aco_{q.variant}",
                        q.map,
                        q.scenario,
                        DIMENSION[q.family],
                        q.status,
                        q.status == "success",
                        q.length,
                        q.gap_pct,
                        q.ms,
                        q.expanded,
                        q.generated,
                        q.checks,
                        q.peak_memory_bytes,
                        q.waypoints,
                    )
                ),
                family=q.family,
            )
            for q in queries.itertuples()
        ]
    )


def summary(queries):
    rows = []
    for family, g in queries.groupby("family", sort=False):
        ok = g[g.status == "success"]
        row = {
            "family": family,
            "variant": g.variant.iloc[0],
            "queries": len(g),
            "solved": len(ok),
            "runs": g.runs.sum(),
            "success_rate": g.success.sum() / g.runs.sum(),
            "timeouts": g.timeout.sum(),
            "unreachable": g.unreachable.sum(),
        }
        for key in (
            "length",
            "gap_pct",
            "ms",
            "expanded",
            "generated",
            "checks",
            "peak_memory_bytes",
        ):
            values = (ok if key in ("length", "gap_pct") else g)[key]
            for suffix, q in (("q1", 0.25), ("median", 0.5), ("q3", 0.75)):
                row[key + "_" + suffix] = values.quantile(q)
        rows.append(row)
    return pd.DataFrame(rows)
