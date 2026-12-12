"""Jump Point Search (JPS) on 2D 8-connected grids without corner cutting.

``plan`` also accepts 3D voxel grids (three-coordinate endpoints) and then
delegates to ``algorithms.jps.jps3d``.

Follows Harabor & Grastien, *Online Graph Pruning for Pathfinding on Grid
Maps* (AAAI 2011), with the no-corner-cutting pruning rules of *Improving
Jump Point Search* (ICAPS 2014). Straight moves cost 1 and diagonal moves
cost sqrt(2); a diagonal move is legal only if both orthogonal neighbours
are free, the rule used by the MovingAI ``.scen`` optimal lengths.

Counters reported in ``SearchResult``:

* ``expanded``: jump points popped from OPEN and closed;
* ``generated``: pushes onto OPEN (start included);
* ``checks``: cells scanned while jumping, the hidden per-node cost of JPS.
"""

import heapq
import math
from itertools import pairwise
from time import perf_counter

from common.grid import Grid, Point
from common.types import Config, SearchResult

Direction = tuple[int, int]

DIRS: tuple[Direction, ...] = (
    (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1),
)


def octile(a: Point, b: Point) -> float:
    """Shortest 8-connected distance on an obstacle-free grid (consistent)."""
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)


def can_step(grid: Grid, x: int, y: int, dx: int, dy: int) -> bool:
    """Return whether one move (dx, dy) is legal: free target, no corner cut."""
    if not grid.free(x + dx, y + dy):
        return False
    return not (dx and dy) or (grid.free(x + dx, y) and grid.free(x, y + dy))


def forced_dirs(grid: Grid, x: int, y: int, dx: int, dy: int) -> list[Direction]:
    """Forced-neighbour directions at (x, y) when arriving by a straight move.

    If the cell behind-and-beside is blocked while the side cell is free,
    the side cell is forced, and so is the forward diagonal on that side when
    it can be reached without cutting a corner. Diagonal arrivals have no
    forced neighbours once corner cutting is forbidden (ICAPS 2014).
    """
    out = []
    for s in (1, -1):
        if dy == 0:  # horizontal
            if not grid.free(x - dx, y + s) and grid.free(x, y + s):
                out.append((0, s))
                if grid.free(x + dx, y + s) and grid.free(x + dx, y):
                    out.append((dx, s))
        else:  # vertical
            if not grid.free(x + s, y - dy) and grid.free(x + s, y):
                out.append((s, 0))
                if grid.free(x + s, y + dy) and grid.free(x, y + dy):
                    out.append((s, dy))
    return out


def has_forced(grid: Grid, x: int, y: int, dx: int, dy: int) -> bool:
    """Return whether a straight move into (x, y) has a forced neighbour."""
    for s in (1, -1):
        if dy == 0:
            if not grid.free(x - dx, y + s) and grid.free(x, y + s):
                return True
        elif not grid.free(x + s, y - dy) and grid.free(x + s, y):
            return True
    return False


def jump_straight(grid: Grid, x: int, y: int, dx: int, dy: int,
                  goal: Point, scanned: list) -> Point | None:
    """Run straight (iteratively) to the first jump point, or None."""
    while True:
        if not grid.free(x + dx, y + dy):
            return None
        x, y = x + dx, y + dy
        scanned[0] += 1
        if len(scanned) > 1:
            scanned[1].add((x, y))
        if (x, y) == goal or has_forced(grid, x, y, dx, dy):
            return x, y


def jump_diagonal(grid: Grid, x: int, y: int, dx: int, dy: int,
                  goal: Point, scanned: list) -> Point | None:
    """Run diagonally; a cell is a jump point if a straight jump from it succeeds."""
    while True:
        if not can_step(grid, x, y, dx, dy):
            return None
        x, y = x + dx, y + dy
        scanned[0] += 1
        if len(scanned) > 1:
            scanned[1].add((x, y))
        if (x, y) == goal:
            return x, y
        if (jump_straight(grid, x, y, dx, 0, goal, scanned) is not None
                or jump_straight(grid, x, y, 0, dy, goal, scanned) is not None):
            return x, y


def successor_dirs(grid: Grid, x: int, y: int,
                   parent_dir: Direction | None) -> tuple[Direction, ...]:
    """Natural plus forced directions to search from (x, y)."""
    if parent_dir is None:  # start cell: all 8 directions
        return DIRS
    dx, dy = parent_dir
    if dx and dy:  # diagonal arrival: two straight components and the diagonal
        return ((dx, 0), (0, dy), (dx, dy))
    return ((dx, dy), *forced_dirs(grid, x, y, dx, dy))


def interpolate(points: list[Point]) -> tuple[Point, ...]:
    """Expand jump points (always straight or 45 degrees apart) into adjacent cells."""
    path = [points[0]]
    for (x0, y0), (x1, y1) in pairwise(points):
        sx, sy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
        x, y = x0, y0
        while (x, y) != (x1, y1):
            x, y = x + sx, y + sy
            path.append((x, y))
    return tuple(path)


def plan(grid: Grid, start: Point, goal: Point, config: Config = Config(),
         trace: dict | None = None) -> SearchResult:
    """Uniform Jump Point Search interface (2D here, 3D via ``jps3d``).

    ``config.weight`` gives f = g + w*h (w > 1 is bounded-suboptimal) and
    ``config.timeout`` is a cooperative wall-clock budget in seconds.
    Ties on f are broken by smaller h, as in ``algorithms.a_star``.

    ``trace`` is only for figures: when a dict is given it receives
    ``expanded`` (closed jump points), ``scanned`` (cells touched by jumps)
    and ``jump_points`` (jump points on the returned path).
    """
    if len(start) == 3 and len(goal) == 3:
        from algorithms.jps import jps3d

        return jps3d.plan(grid, start, goal, config, trace)
    if len(start) != 2 or len(goal) != 2:
        raise TypeError("JPS expects 2D or 3D endpoints")
    if not grid.free(*start) or not grid.free(*goal):
        raise ValueError("Invalid endpoint")
    deadline = perf_counter() + config.timeout
    scanned: list = [0] if trace is None else [0, set()]
    costs: dict[Point, float] = {start: 0.0}
    parents: dict[Point, Point] = {}
    parent_dir: dict[Point, Direction | None] = {start: None}
    h0 = octile(start, goal)
    queue = [(config.weight * h0, h0, start)]
    closed: set[Point] = set()
    generated, status = 1, "unreachable"
    while queue:
        if perf_counter() >= deadline:
            status = "timeout"
            break
        _, _, current = heapq.heappop(queue)
        if current in closed:
            continue
        if current == goal:
            points = [goal]
            while points[-1] != start:
                points.append(parents[points[-1]])
            points.reverse()
            if trace is not None:
                trace.update(expanded=set(closed), scanned=scanned[1], jump_points=points)
            return SearchResult("success", interpolate(points), costs[goal],
                                len(closed), generated, scanned[0])
        closed.add(current)
        x, y = current
        for dx, dy in successor_dirs(grid, x, y, parent_dir[current]):
            jump = jump_diagonal if dx and dy else jump_straight
            point = jump(grid, x, y, dx, dy, goal, scanned)
            if point is None or point in closed:
                continue
            cost = costs[current] + octile(current, point)
            if cost < costs.get(point, math.inf) - 1e-12:
                costs[point] = cost
                parents[point] = current
                parent_dir[point] = (dx, dy)
                h = octile(point, goal)
                heapq.heappush(queue, (cost + config.weight * h, h, point))
                generated += 1
    if trace is not None:
        trace.update(expanded=set(closed), scanned=scanned[1], jump_points=[])
    return SearchResult(status, (), math.inf, len(closed), generated, scanned[0])
