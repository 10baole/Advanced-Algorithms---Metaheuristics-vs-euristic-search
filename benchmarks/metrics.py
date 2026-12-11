import gc
import math
import tracemalloc
from dataclasses import asdict, dataclass
from time import perf_counter_ns


@dataclass(frozen=True)
class BenchmarkResult:
    algorithm: str
    map_name: str
    scenario: int
    dimension: str
    status: str
    valid: bool
    length: float
    optimality_gap_percent: float
    runtime_ms: float
    expanded: int
    generated: int
    evaluations: int
    peak_memory_bytes: int
    waypoints: int


def validate_result(grid, start, goal, result) -> bool:
    path = result.path
    if not path or path[0] != start or path[-1] != goal:
        return False
    for point in path:
        if not grid.free(*point):
            return False
    return True


def measure(planner, algorithm, grid, start, goal, reference, map_name, scenario,
            dimension, config) -> BenchmarkResult:
    gc.collect()
    tracemalloc.start()
    tracemalloc.reset_peak()
    begin = perf_counter_ns()
    result = planner(grid, start, goal, config)
    runtime_ms = (perf_counter_ns()-begin)/1_000_000
    peak_memory = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()

    valid = validate_result(grid,start,goal,result)
    length = sum(math.dist(a,b) for a,b in zip(result.path,result.path[1:])) if result.path and valid else math.inf
    gap = (length/reference-1)*100 if math.isfinite(length) and reference > 0 else math.inf
    return BenchmarkResult(
        algorithm=algorithm,
        map_name=map_name,
        scenario=scenario,
        dimension=dimension,
        status=result.status,
        valid=valid,
        length=length,
        optimality_gap_percent=gap,
        runtime_ms=runtime_ms,
        expanded=result.expanded,
        generated=result.generated,
        evaluations=result.checks,
        peak_memory_bytes=peak_memory,
        waypoints=len(result.path),
    )


def benchmark_row(result: BenchmarkResult) -> dict:
    return asdict(result)
