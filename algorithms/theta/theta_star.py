from algorithms.theta.implementation import plan as theta_plan_impl
from common.grid import Grid2D, Grid3D
from common.search import Config as ThetaConfig
from common.types import Config, SearchResult


def plan(grid, start, goal, config: Config = Config()) -> SearchResult:
    """Adapter exposing Theta* through the repository-wide planner interface."""
    if hasattr(grid, "rows"):
        native = Grid2D(tuple(grid.rows))
    elif hasattr(grid, "size"):
        native = Grid3D(grid.size, frozenset(grid.blocked))
    else:
        raise TypeError("Unsupported grid type")

    native_result = theta_plan_impl(native, start, goal, ThetaConfig(config.weight, config.timeout, True, config.seed))
    return SearchResult(native_result.status, native_result.path, native_result.length,
                        native_result.expanded, native_result.generated, native_result.checks)
