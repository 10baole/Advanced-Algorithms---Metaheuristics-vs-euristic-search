import heapq
import math
from time import perf_counter

from common.geometry import Profile, visible
from common.grid import Grid, Grid3D, Point
from common.search import Config, SearchResult
from common.voxel import Point3, VoxelGrid

type AnyGrid = Grid | VoxelGrid
type AnyPoint = Point | Point3

DEFAULT_CONFIG = Config()

# One-entry cache: converting a Warframe Grid3D (up to 2.4 M voxels) on every
# call would dominate the runtime of repeated queries on the same map.
_converted: dict[int, tuple[Grid3D, VoxelGrid]] = {}


def plan(
    grid: AnyGrid | Grid3D,
    start: AnyPoint,
    goal: AnyPoint,
    config: Config = DEFAULT_CONFIG,
) -> SearchResult:
    """Expand local neighbors, relaxing through visible parents.

    The same code runs on 8-neighbor square grids and 26-neighbor voxel
    grids: only ``grid.neighbors`` and the line-of-sight test depend on the
    dimension, and both cost and heuristic are Euclidean distances.

    ``config`` may be ``common.search.Config`` or the repository-wide
    ``common.types.Config``; LOS profiling runs only when ``config.profile``
    is set.
    """
    grid = native_grid(grid)
    start, goal = tuple(start), tuple(goal)
    _validate_inputs(grid, start, goal, config)
    deadline = perf_counter() + config.timeout
    profile = Profile() if getattr(config, "profile", False) else None
    queue = [(config.weight * math.dist(start, goal), 0, start)]
    costs = {start: 0.0}
    parents = {start: start}
    closed = set()
    generated, checks = 1, 0
    status = "unreachable"
    while queue:
        if perf_counter() >= deadline:
            status = "timeout"
            break
        _, negative_cost, current = heapq.heappop(queue)
        if current in closed or -negative_cost != costs[current]:
            continue
        if current == goal:
            return SearchResult(
                "success",
                _reconstruct(parents, start, goal),
                costs[goal],
                len(closed),
                generated,
                checks,
                profile,
            )
        closed.add(current)
        for neighbor in grid.neighbors(current):
            if neighbor in closed:
                continue
            parent = current
            checks += 1
            if visible(grid, parents[current], neighbor, profile):
                parent = parents[current]
            cost = costs[parent] + math.dist(parent, neighbor)
            if cost < costs.get(neighbor, math.inf):
                costs[neighbor] = cost
                parents[neighbor] = parent
                priority = cost + config.weight * math.dist(neighbor, goal)
                heapq.heappush(queue, (priority, -cost, neighbor))
                generated += 1
    return SearchResult(
        status,
        (),
        math.inf,
        len(closed),
        generated,
        checks,
        profile,
    )


def native_grid(grid: AnyGrid | Grid3D) -> AnyGrid:
    """Return a grid the search and its line-of-sight test understand.

    ``Grid`` and ``VoxelGrid`` pass through. ``Grid3D`` (tuple points, used by
    ``scripts/run_algorithm.py``) is converted once to a ``VoxelGrid`` so that
    ``visible`` takes the 3D branch.
    """
    if isinstance(grid, Grid | VoxelGrid):
        return grid
    if isinstance(grid, Grid3D):
        cached = _converted.get(id(grid))
        if cached is None or cached[0] is not grid:
            _converted.clear()
            cached = (grid, VoxelGrid.from_points(grid.size, grid.blocked))
            _converted[id(grid)] = cached
        return cached[1]
    raise TypeError(f"Unsupported grid type {type(grid).__name__}")


def _validate_inputs(
    grid: AnyGrid,
    start: AnyPoint,
    goal: AnyPoint,
    config: Config,
) -> None:
    if not grid.free(*start) or not grid.free(*goal):
        raise ValueError("Invalid endpoint")
    if not math.isfinite(config.weight) or config.weight < 0:
        raise ValueError("Expected finite nonnegative weight")


def _reconstruct(
    parents: dict[AnyPoint, AnyPoint],
    start: AnyPoint,
    goal: AnyPoint,
) -> tuple[AnyPoint, ...]:
    path = [goal]
    while path[-1] != start:
        path.append(parents[path[-1]])
    return tuple(reversed(path))
