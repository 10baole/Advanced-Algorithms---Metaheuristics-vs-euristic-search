"""Exact reference solvers used only to measure optimality gaps."""

import heapq
import math

from common.geometry import visible
from common.grid import Grid, Point
from common.voxel import Point3, VoxelGrid

type AnyGrid = Grid | VoxelGrid
type AnyPoint = Point | Point3


def octile(a: AnyPoint, b: AnyPoint) -> float:
    """Return the 8- or 26-neighbor distance on an obstacle-free grid.

    With sorted axis gaps d1 >= d2 >= d3 the cheapest move sequence uses d3
    body diagonals, d2 - d3 face diagonals and d1 - d2 straight moves. In 2D
    d3 is zero and this is the usual octile distance.
    """
    gaps = sorted(
        (abs(i - j) for i, j in zip(a, b, strict=True)),
        reverse=True,
    )
    d1, d2, d3 = (*gaps, 0)[:3]
    return d1 + (math.sqrt(2) - 1) * d2 + (math.sqrt(3) - math.sqrt(2)) * d3


def any_angle_optimum(
    grid: AnyGrid,
    start: AnyPoint,
    goal: AnyPoint,
) -> tuple[float, tuple[AnyPoint, ...]]:
    """Return the shortest path whose waypoints are free cell centers.

    A* runs on the visibility graph joining every pair of mutually visible
    free centers. The Euclidean heuristic is consistent on this graph, so the
    first expansion of the goal is optimal. Each expansion may test LOS to
    every free center: use it on small grids only.
    """
    free = list(grid.cells())
    costs = {start: 0.0}
    parents = {start: start}
    queue = [(math.dist(start, goal), start)]
    closed = set()
    while queue:
        _, current = heapq.heappop(queue)
        if current in closed:
            continue
        if current == goal:
            path = [goal]
            while path[-1] != start:
                path.append(parents[path[-1]])
            return costs[goal], tuple(reversed(path))
        closed.add(current)
        for other in free:
            if other in closed:
                continue
            cost = costs[current] + math.dist(current, other)
            if cost < costs.get(other, math.inf) and visible(
                grid,
                current,
                other,
            ):
                costs[other] = cost
                parents[other] = current
                heapq.heappush(queue, (cost + math.dist(other, goal), other))
    return math.inf, ()


def grid_path(
    grid: AnyGrid,
    start: AnyPoint,
    goal: AnyPoint,
) -> tuple[float, tuple[AnyPoint, ...]]:
    """Return a shortest 8- or 26-connected path without corner cuts.

    A* with the consistent octile heuristic; ``(inf, ())`` if unreachable.
    """
    costs = {start: 0.0}
    parents = {start: start}
    queue = [(octile(start, goal), 0.0, start)]
    while queue:
        _, cost, current = heapq.heappop(queue)
        if current == goal:
            path = [goal]
            while path[-1] != start:
                path.append(parents[path[-1]])
            return cost, tuple(reversed(path))
        if cost > costs[current]:
            continue
        for neighbor in grid.neighbors(current):
            step = cost + math.dist(current, neighbor)
            if step < costs.get(neighbor, math.inf):
                costs[neighbor] = step
                parents[neighbor] = current
                heapq.heappush(
                    queue,
                    (step + octile(neighbor, goal), step, neighbor),
                )
    return math.inf, ()


def grid_optimum(grid: AnyGrid, start: AnyPoint, goal: AnyPoint) -> float:
    """Return the shortest 8- or 26-connected length without corner cuts.

    This is the quantity MovingAI scenario files store as the reference
    length.
    """
    return grid_path(grid, start, goal)[0]
