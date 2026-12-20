import heapq
import math
from itertools import product
from time import perf_counter

from common.types import Config, SearchResult

SQRT2 = math.sqrt(2)
SQRT3 = math.sqrt(3)


def heuristic(a, b):
    if len(a) == 2:
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        return max(dx, dy) + (SQRT2 - 1) * min(dx, dy)
    if len(a) == 3:
        dx, dy, dz = sorted(
            (abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2])),
            reverse=True,
        )
        return dx + (SQRT2 - 1) * dy + (SQRT3 - SQRT2) * dz
    return math.dist(a, b)


def neighbors_3d(grid, point):
    """Yield all 26 legal 3D moves without cutting edges or corners."""
    x, y, z = point
    for dx, dy, dz in product((-1, 0, 1), repeat=3):
        if dx == dy == dz == 0:
            continue
        if not grid.free(x + dx, y + dy, z + dz):
            continue

        offsets = ((dx, 0, 0), (0, dy, 0), (0, 0, dz))
        active_axes = [i for i, offset in enumerate((dx, dy, dz)) if offset]
        legal = True
        for mask in product((0, 1), repeat=len(active_axes)):
            if not any(mask) or all(mask):
                continue
            sx = sy = sz = 0
            for axis, used in zip(active_axes, mask):
                if used:
                    sx, sy, sz = (
                        sx + offsets[axis][0],
                        sy + offsets[axis][1],
                        sz + offsets[axis][2],
                    )
            if not grid.free(x + sx, y + sy, z + sz):
                legal = False
                break
        if legal:
            yield x + dx, y + dy, z + dz


def plan(grid, start, goal, config: Config = Config()) -> SearchResult:
    """Uniform A* interface for 2D and 3D grids."""
    if not grid.free(*start) or not grid.free(*goal):
        raise ValueError("Invalid endpoint")
    deadline = perf_counter() + config.timeout
    open_heap = [(heuristic(start, goal), heuristic(start, goal), 0, 0.0, start)]
    costs = {start: 0.0}
    parents = {start: start}
    closed = set()
    generated, checks, counter = 1, 0, 1
    while open_heap:
        if perf_counter() >= deadline:
            return SearchResult("timeout", (), math.inf, len(closed), generated, checks)
        _, _, _, popped_g, current = heapq.heappop(open_heap)
        if popped_g > costs.get(current, math.inf) + 1e-12:
            continue
        if current in closed:
            continue
        if current == goal:
            path = []
            while True:
                path.append(current)
                if current == start:
                    break
                current = parents[current]
            path.reverse()
            return SearchResult("success", tuple(path), costs[goal], len(closed), generated, checks)
        closed.add(current)
        if len(start) == 2:
            x, y = current
            neighbors = []
            for dx, dy in ((-1,-1),(0,-1),(1,-1),(-1,0),(1,0),(-1,1),(0,1),(1,1)):
                nx, ny = x+dx, y+dy
                checks += 1
                if not grid.free(nx, ny):
                    continue
                if dx and dy and not (grid.free(x+dx, y) and grid.free(x, y+dy)):
                    continue
                neighbors.append((nx, ny))
        else:
            neighbors = neighbors_3d(grid, current)
        for neighbor in neighbors:
            if len(start) == 3:
                checks += 1
            if neighbor in closed:
                continue
            cost = costs[current] + math.dist(current, neighbor)
            if cost < costs.get(neighbor, math.inf):
                costs[neighbor] = cost
                parents[neighbor] = current
                h = heuristic(neighbor, goal)
                counter += 1
                heapq.heappush(open_heap, (cost + h, h, counter, cost, neighbor))
                generated += 1
    return SearchResult("unreachable", (), math.inf, len(closed), generated, checks)
