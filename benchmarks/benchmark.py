import gc
import math
import tracemalloc
from collections.abc import Callable, Iterator
from dataclasses import replace
from functools import reduce
from itertools import pairwise
from time import perf_counter_ns

from common.geometry import clearance, visible
from common.grid import Grid, Point
from common.search import Config, SearchResult
from common.voxel import Point3, VoxelGrid
from benchmarks.movingai import Scenario

type AnyGrid = Grid | VoxelGrid
type AnyPoint = Point | Point3
type Planner = Callable[[AnyGrid, AnyPoint, AnyPoint, Config], SearchResult]


def peak_memory(
    planner: Planner,
    grid: AnyGrid,
    case: Scenario,
    config: Config,
) -> int:
    """Return peak bytes Python allocates during one untimed search.

    tracemalloc slows allocation, so this run is separate from the timed
    repetitions. The grid already exists, so the figure is the planner's own
    working memory: open list, g-values, parents and closed set.
    """
    gc.collect()
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        planner(grid, case.start, case.goal, config)
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def validate(
    grid: AnyGrid,
    start: AnyPoint,
    goal: AnyPoint,
    result: SearchResult,
) -> bool:
    """Verify endpoints, segment visibility and reported path length."""
    path = result.path
    return bool(
        path
        and path[0] == start
        and path[-1] == goal
        and grid.free(*start)
        and all(visible(grid, a, b) for a, b in pairwise(path))
        and math.isclose(
            result.length,
            sum(math.dist(a, b) for a, b in pairwise(path)),
        ),
    )


def measure(
    name: str,
    planner: Planner,
    grid: AnyGrid,
    case: Scenario,
    config: Config,
    repeats: int,
) -> Iterator[dict[str, str | int | float | AnyPoint | None]]:
    """Yield costs and timing for each run under a cooperative wall budget.

    Validation, heading changes and clearance are computed after the timer
    stops.
    """
    for run in range(repeats):
        settings = replace(config, seed=config.seed + run)
        begin = perf_counter_ns()
        result = planner(grid, case.start, case.goal, settings)
        ms = (perf_counter_ns() - begin) / 1e6
        valid = validate(grid, case.start, case.goal, result)
        if result.status == "success" and not valid:
            raise ValueError(f"Invalid path on {case}")
        directions = []
        for a, b in pairwise(result.path):
            delta = [j - i for i, j in zip(a, b, strict=True)]
            divisor = reduce(math.gcd, delta)
            directions.append(tuple(d // divisor for d in delta))
        yield {
            "algorithm": name,
            "map": case.map,
            "scenario": case.id,
            "bucket": case.bucket,
            "start": case.start,
            "goal": case.goal,
            "reference": case.reference,
            "seed": settings.seed,
            "weight": settings.weight,
            "timeout": settings.timeout,
            "run": run,
            "status": result.status,
            "valid": valid,
            "length": result.length if valid else math.nan,
            "ms": ms,
            "expanded": result.expanded,
            "generated": result.generated,
            "checks": result.checks,
            "waypoints": len(result.path),
            "turns": sum(a != b for a, b in pairwise(directions)),
            "clearance": (
                clearance(grid, result.path)
                if valid and isinstance(grid, Grid)
                else math.nan
            ),
            "cells": result.profile.cells if result.profile else None,
            "los_ms": result.profile.ns / 1e6 if result.profile else None,
        }
