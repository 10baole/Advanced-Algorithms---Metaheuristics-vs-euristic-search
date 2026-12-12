"""Jump Point Search on 3D voxel grids (26 neighbours, no edge or corner cutting).

A move is legal only if every voxel of its bounding box is free, the rule of
``common.voxel`` and of the MovingAI Warframe ``.3dscen`` optimal lengths.

The 2D paper gives hand-derived forced-neighbour tables; 3D has 26 arrival
directions, so the tables are derived mechanically from the definition of
Harabor & Grastien (2011, Section 3): when x is reached from its parent p by
direction d, a neighbour n of x is *pruned* if some path p -> n inside the
3x3x3 block around x, avoiding x, is no longer than p -> x -> n (strictly
shorter when d is not axis-aligned). Surviving neighbours outside the natural
set of d (the non-zero sub-vectors of d) are *forced*. The result depends only
on the 26 occupancy bits around x and on d, so it is computed once per pattern
and cached.

Jumping follows the 2D scheme: a straight jump stops at the goal or at a cell
with a forced neighbour; a diagonal jump (2 or 3 non-zero components) also
stops where a jump along one of its lower-dimensional sub-directions succeeds.
Optimality is checked against ``benchmarks.exact.grid_optimum`` in
``tests/test_jps.py``.
"""

import heapq
import math
from functools import cache
from itertools import pairwise, product
from time import perf_counter

from common.types import Config, SearchResult

Point3 = tuple[int, int, int]
Direction3 = tuple[int, int, int]

DIRS3: tuple[Direction3, ...] = tuple(d for d in product((-1, 0, 1), repeat=3) if d != (0, 0, 0))
# Offset of every neighbour in the 26-bit occupancy mask.
BIT = {d: i for i, d in enumerate(DIRS3)}
SQRT2, SQRT3 = math.sqrt(2), math.sqrt(3)
# Default bound on the length of one jump (see ``_jump``); math.inf disables it.
JUMP_LIMIT = 2
STEP = {1: 1.0, 2: SQRT2, 3: SQRT3}


def _sides(d: Direction3) -> tuple[Direction3, ...]:
    """Voxels of the move's bounding box other than the origin and the target."""
    axes = [i for i in range(3) if d[i]]
    out = []
    for mask in product((0, 1), repeat=len(axes)):
        if any(mask) and not all(mask):
            side = [0, 0, 0]
            for axis, used in zip(axes, mask, strict=True):
                if used:
                    side[axis] = d[axis]
            out.append(tuple(side))
    return tuple(out)


SIDES = {d: _sides(d) for d in DIRS3}
# Non-zero sub-vectors of d, lowest dimension first (d itself last).
SUBDIRS = {
    d: tuple(sorted(
        {tuple(d[i] if m[i] else 0 for i in range(3))
         for m in product((0, 1), repeat=3)} - {(0, 0, 0)},
        key=lambda s: sum(map(abs, s)),
    ))
    for d in DIRS3
}
LOWER = {d: SUBDIRS[d][:-1] for d in DIRS3}
NATURAL = {d: frozenset(SUBDIRS[d]) for d in DIRS3}


def octile3(a: Point3, b: Point3) -> float:
    """Shortest 26-connected distance on an empty grid (consistent heuristic)."""
    d3, d2, d1 = sorted((abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2])))
    return SQRT3 * d3 + SQRT2 * (d2 - d3) + (d1 - d2)


LEGAL_BITS = {d: (1 << BIT[d]) | sum(1 << BIT[s] for s in SIDES[d]) for d in DIRS3}


def legal(grid, x: int, y: int, z: int, d: Direction3) -> bool:
    """Return whether the move d from (x, y, z) clears its whole bounding box."""
    free = grid.free
    if not free(x + d[0], y + d[1], z + d[2]):
        return False
    return all(free(x + s[0], y + s[1], z + s[2]) for s in SIDES[d])


def occupancy(grid, x: int, y: int, z: int) -> int:
    """26-bit mask of the free neighbours of (x, y, z)."""
    free = grid.free
    mask = 0
    for i, (dx, dy, dz) in enumerate(DIRS3):
        if free(x + dx, y + dy, z + dz):
            mask |= 1 << i
    return mask


def _mask_function(grid):
    """Memoised occupancy lookup; a fast path for ``common.voxel.VoxelGrid``."""
    memo: dict[Point3, int] = {}
    shape = getattr(grid, "shape", None)
    blocked = getattr(grid, "blocked", None)
    if shape is not None and isinstance(blocked, frozenset) and all(isinstance(k, int) for k in list(blocked)[:1]):
        w, h, dp = shape
        offsets = [(dx + w * (dy + h * dz), 1 << i) for i, (dx, dy, dz) in enumerate(DIRS3)]

        def mask_of(x: int, y: int, z: int) -> int:
            key = (x, y, z)
            m = memo.get(key)
            if m is None:
                if 0 < x < w - 1 and 0 < y < h - 1 and 0 < z < dp - 1:
                    k = x + w * (y + h * z)
                    m = 0
                    for off, bit in offsets:
                        if k + off not in blocked:
                            m |= bit
                else:
                    m = occupancy(grid, x, y, z)
                memo[key] = m
            return m
    else:
        def mask_of(x: int, y: int, z: int) -> int:
            key = (x, y, z)
            m = memo.get(key)
            if m is None:
                m = memo[key] = occupancy(grid, x, y, z)
            return m
    return mask_of


def _local_free(mask: int, c: Direction3) -> bool:
    return c == (0, 0, 0) or bool(mask >> BIT[c] & 1)


def _local_legal(mask: int, a: Direction3, d: Direction3) -> bool:
    """Legality of move d from block cell a, using only the mask (block-relative)."""
    b = (a[0] + d[0], a[1] + d[1], a[2] + d[2])
    if max(map(abs, b)) > 1 or not _local_free(mask, b):
        return False
    return all(_local_free(mask, (a[0] + s[0], a[1] + s[1], a[2] + s[2])) for s in SIDES[d])


@cache
def successors(mask: int, arrival: Direction3) -> tuple[tuple[Direction3, ...], bool]:
    """Unpruned directions from x reached by ``arrival`` and whether any is forced."""
    parent = (-arrival[0], -arrival[1], -arrival[2])
    cost_in = STEP[sum(map(abs, arrival))]
    # Dijkstra from the parent over the block, never entering x (the origin).
    dist = {parent: 0.0}
    queue = [(0.0, parent)]
    while queue:
        g, a = heapq.heappop(queue)
        if g > dist[a]:
            continue
        for d in DIRS3:
            b = (a[0] + d[0], a[1] + d[1], a[2] + d[2])
            if b == (0, 0, 0) or not _local_legal(mask, a, d):
                continue
            nd = g + STEP[sum(map(abs, d))]
            if nd < dist.get(b, math.inf) - 1e-12:
                dist[b] = nd
                heapq.heappush(queue, (nd, b))
    straight = sum(map(abs, arrival)) == 1
    keep = []
    for n in DIRS3:
        if not _local_legal(mask, (0, 0, 0), n):
            continue
        via = cost_in + STEP[sum(map(abs, n))]
        alt = dist.get(n, math.inf)
        pruned = alt <= via + 1e-12 if straight else alt < via - 1e-12
        if not pruned:
            keep.append(n)
    forced = any(n not in NATURAL[arrival] for n in keep)
    return tuple(keep), forced


def _jump(mask_of, x: int, y: int, z: int, d: Direction3, goal: Point3,
          scanned: list, limit: int) -> Point3 | None:
    """Run along d to the first jump point, or None.

    After ``limit`` steps the current voxel is returned as a jump point. This
    only adds nodes (its successors with arrival d are exactly the
    directions the jump would still explore), so optimality is kept while
    the cost of probing long open diagonals stays bounded.
    """
    dx, dy, dz = d
    need = LEGAL_BITS[d]
    lower = LOWER[d]
    steps = 0
    while True:
        if mask_of(x, y, z) & need != need:
            return None
        x, y, z = x + dx, y + dy, z + dz
        scanned[0] += 1
        if len(scanned) > 1:
            scanned[1].add((x, y, z))
        if (x, y, z) == goal:
            return x, y, z
        mask = mask_of(x, y, z)
        if successors(mask, d)[1]:
            return x, y, z
        for s in lower:
            if _jump(mask_of, x, y, z, s, goal, scanned, limit) is not None:
                return x, y, z
        steps += 1
        if steps >= limit:
            return x, y, z


def interpolate(points: list[Point3]) -> tuple[Point3, ...]:
    """Expand jump points (each segment along one of the 26 directions) into adjacent voxels."""
    path = [points[0]]
    for a, b in pairwise(points):
        step = tuple((q > p) - (q < p) for p, q in zip(a, b, strict=True))
        c = a
        while c != b:
            c = (c[0] + step[0], c[1] + step[1], c[2] + step[2])
            path.append(c)
    return tuple(path)


def plan(grid, start: Point3, goal: Point3, config: Config = Config(),
         trace: dict | None = None, limit: int | None = None) -> SearchResult:
    """3D Jump Point Search with the shared planner interface.

    Counters follow the 2D version: ``expanded`` jump points, ``generated``
    OPEN pushes, ``checks`` voxels scanned while jumping. ``trace`` has the
    same keys as in ``algorithms.jps.jps.plan``.
    """
    if not grid.free(*start) or not grid.free(*goal):
        raise ValueError("Invalid endpoint")
    limit = JUMP_LIMIT if limit is None else limit
    mask_of = _mask_function(grid)
    deadline = perf_counter() + config.timeout
    scanned: list = [0] if trace is None else [0, set()]
    costs: dict[Point3, float] = {start: 0.0}
    parents: dict[Point3, Point3] = {}
    arrival: dict[Point3, Direction3 | None] = {start: None}
    h0 = octile3(start, goal)
    queue = [(config.weight * h0, h0, start)]
    closed: set[Point3] = set()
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
        x, y, z = current
        d0 = arrival[current]
        dirs = DIRS3 if d0 is None else successors(mask_of(x, y, z), d0)[0]
        for d in dirs:
            point = _jump(mask_of, x, y, z, d, goal, scanned, limit)
            if point is None or point in closed:
                continue
            cost = costs[current] + octile3(current, point)
            if cost < costs.get(point, math.inf) - 1e-12:
                costs[point] = cost
                parents[point] = current
                arrival[point] = d
                h = octile3(point, goal)
                heapq.heappush(queue, (cost + config.weight * h, h, point))
                generated += 1
    if trace is not None:
        trace.update(expanded=set(closed), scanned=scanned[1], jump_points=[])
    return SearchResult(status, (), math.inf, len(closed), generated, scanned[0])
