"""Global-best ant colony optimization on grids and voxels."""

import math
from dataclasses import dataclass, field
from time import perf_counter

from common.grid import Grid2D, Grid3D
from common.types import Config, SearchResult
from common.voxel import VoxelGrid

from . import aco2d, aco3d, repair

DEFAULT_CONFIG = Config()
VARIANTS = ("aco", "mmas", "mmas_heuristic", "repair")


@dataclass
class Trace:
    """Per-call counters and (elapsed seconds, incumbent cost) at DFS and round ends."""

    init_steps: int = 0
    ant_steps: int = 0
    attempted: int = 0
    completed: int = 0
    expanded: int = 0
    generated: int = 0
    checks: int = 0
    native_bytes: int = 0
    history: list[tuple[float, float]] = field(default_factory=list)

    def failure(self, status):
        return SearchResult(
            status, (), math.inf, self.expanded, self.generated, self.checks
        )


def backend(dim, variant):
    if variant == "repair":
        return repair
    return aco2d if dim == 2 else aco3d


def warm_up(family, variant):
    """Build the native library outside the benchmark clock when needed."""
    if backend(3 if family == "warframe" else 2, variant) is aco2d:
        aco2d.load_kernel()


def plan(
    grid, start, goal, config: Config = DEFAULT_CONFIG, *, trace: Trace | None = None
) -> SearchResult:
    """Pass a fresh Trace for optional per-run benchmark diagnostics."""
    if isinstance(grid, Grid2D):
        dim = 2
    elif isinstance(grid, (Grid3D, VoxelGrid)):
        dim = 3
    else:
        raise TypeError("Expected Grid2D, Grid3D or VoxelGrid")
    start, goal = tuple(start), tuple(goal)
    if any(len(p) != dim or not grid.free(*p) for p in (start, goal)):
        raise ValueError("Invalid endpoint")
    if not isinstance(config, Config):
        config = Config(timeout=config.timeout, seed=config.seed, weight=config.weight)
    if (
        config.aco_variant not in VARIANTS
        or type(config.ants) != int
        or type(config.rounds) != int
        or not 1 <= config.rounds <= 4096
        or config.ants < 1
        or config.ants * config.rounds > 2147483647
        or math.isnan(config.timeout)
    ):
        raise ValueError("Invalid ACO configuration")
    trace = trace or Trace()
    if config.timeout <= 0:
        return trace.failure("timeout")
    if start == goal:
        trace.history = [(0.0, 0.0)]
        trace.generated = 1
        return SearchResult("success", (start,), 0.0, 0, 1, 0)
    solver = backend(dim, config.aco_variant)
    if solver is aco2d:
        aco2d.load_kernel()
    begin = perf_counter()
    deadline = begin + config.timeout
    try:
        result = solver.solve(grid, start, goal, config, trace, begin, deadline)
        if perf_counter() >= deadline:
            raise TimeoutError
        return result
    except TimeoutError:
        return trace.failure("timeout")
