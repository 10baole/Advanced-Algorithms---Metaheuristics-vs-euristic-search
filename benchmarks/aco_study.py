"""Replicated ACO runs over the shared MovingAI manifest."""

import itertools
import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict

import pandas as pd

from algorithms.aco.aco import Trace, plan, warm_up
from benchmarks.benchmark import measure, peak_memory
from benchmarks.jps_study import DIMENSION, load, native
from benchmarks.metrics import BenchmarkResult


def run_map(job):
    family, name, ids, config, repeats = job
    _, grid, cases = load(family, name)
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


def run(tasks, config, repeats, workers):
    jobs = [
        (t.family, t.map, tuple(c.id for c in t.cases), config, repeats) for t in tasks
    ]
    records, history, examples = [], [], {}

    def collect(results):
        for job, (rows, points, example) in zip(jobs, results, strict=True):
            records.extend(rows)
            history.extend(points)
            if example:
                examples.setdefault(job[0], example)
            print(job[0], job[1], len(rows), "runs", flush=True)

    if workers == 1:
        collect(map(run_map, jobs))
    else:
        with ProcessPoolExecutor(workers) as pool:
            collect(pool.map(run_map, jobs))
    return (
        pd.DataFrame(records),
        pd.DataFrame(
            history,
            columns=["family", "map", "scenario", "seed", "round", "seconds", "length"],
        ),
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
