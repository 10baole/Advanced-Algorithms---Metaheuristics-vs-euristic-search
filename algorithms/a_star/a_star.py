import heapq
import math
from time import perf_counter

from common.types import Config, SearchResult


def heuristic(a, b):
    if len(a) == 2:
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)
    return math.dist(a, b)


def plan(grid, start, goal, config: Config = Config()) -> SearchResult:
    """Uniform A* interface for 2D and 3D grids."""
    if not grid.free(*start) or not grid.free(*goal):
        raise ValueError("Invalid endpoint")
    deadline = perf_counter() + config.timeout
    open_heap = [(config.weight * heuristic(start, goal), heuristic(start, goal), 0, 0.0, start)]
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
            neighbors = grid.neighbors(current)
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
                heapq.heappush(open_heap, (cost + config.weight * h, h, counter, cost, neighbor))
                generated += 1
    return SearchResult("unreachable", (), math.inf, len(closed), generated, checks)
