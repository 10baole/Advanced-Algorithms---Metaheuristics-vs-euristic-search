import heapq
import math
from time import perf_counter

from common.geometry import Profile, visible
from common.grid import Grid, Point
from common.search import Config, SearchResult
from common.voxel import Point3, VoxelGrid

type AnyGrid = Grid | VoxelGrid
type AnyPoint = Point | Point3

DEFAULT_CONFIG = Config()


def plan(
    grid: AnyGrid,
    start: AnyPoint,
    goal: AnyPoint,
    config: Config = DEFAULT_CONFIG,
) -> SearchResult:
    """Expand local neighbors, relaxing through visible parents.

    The same code runs on 8-neighbor square grids and 26-neighbor voxel
    grids: only ``grid.neighbors`` and the line-of-sight test depend on the
    dimension, and both cost and heuristic are Euclidean distances.
    """
    _validate_inputs(grid, start, goal, config)
    deadline = perf_counter() + config.timeout
    profile = Profile() if config.profile else None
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
