import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise, product
from time import perf_counter_ns

from common.grid import Grid, Point
from common.voxel import Point3, VoxelGrid


@dataclass
class Profile:
    """Accumulate cell inspections and elapsed nanoseconds across LOS calls."""

    cells: int = 0
    ns: int = 0


def visible(
    grid: Grid | VoxelGrid,
    a: Point | Point3,
    b: Point | Point3,
    profile: Profile | None = None,
) -> bool:
    """Return whether segment ab avoids every blocked closed cell.

    Dispatches on the grid dimension: square cells in 2D, cubes in 3D.
    """
    if isinstance(grid, VoxelGrid):
        return _visible3d(grid, a, b, profile)
    return _visible2d(grid, a, b, profile)


def _visible2d(
    grid: Grid,
    a: Point,
    b: Point,
    profile: Profile | None = None,
) -> bool:
    """Compare half-cell crossing times by exact integer cross-products."""
    started = perf_counter_ns() if profile else 0
    x, y = a
    dx, dy = b[0] - x, b[1] - y
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    nx, ny = abs(dx), abs(dy)
    tx, ty = ny, nx

    def clear(i: int, j: int) -> bool:
        if profile:
            profile.cells += 1
        return grid.free(i, j)

    try:
        if not clear(x, y):
            return False
        while (x, y) != b:
            if tx == ty and not (clear(x + sx, y) and clear(x, y + sy)):
                return False
            advance_x, advance_y = tx <= ty, ty <= tx
            if advance_x:
                x += sx
                tx += 2 * ny
            if advance_y:
                y += sy
                ty += 2 * nx
            if not clear(x, y):
                return False
        return True
    finally:
        if profile:
            profile.ns += perf_counter_ns() - started


def _corner_offsets() -> dict[tuple[bool, bool, bool], tuple[Point3, ...]]:
    """Map simultaneous-crossing axes to the side voxels touched there."""
    table = {}
    for mask in product((False, True), repeat=3):
        offsets = {
            tuple(int(m and u) for m, u in zip(mask, used, strict=True))
            for used in product((0, 1), repeat=3)
        }
        offsets -= {(0, 0, 0), tuple(map(int, mask))}
        table[mask] = tuple(sorted(offsets))
    return table


_CORNERS = _corner_offsets()


def _visible3d(  # noqa: C901 - inlined for speed in the hot loop
    grid: VoxelGrid,
    a: Point3,
    b: Point3,
    profile: Profile | None = None,
) -> bool:
    """Walk the voxels a segment meets, comparing exact crossing times.

    Along an axis with extent n the segment crosses voxel faces at times
    (2k + 1) / (2n). Scaling every time by 2P, where P is the product of the
    nonzero extents, makes them the integers (2k + 1) P / n. When two or three
    axes cross at the same time the segment touches a voxel edge or corner,
    and every voxel sharing that edge or corner must be free because blocked
    voxels are closed cubes.
    """
    started = perf_counter_ns() if profile else 0
    width, height, depth = grid.width, grid.height, grid.depth
    blocked = grid.blocked
    inspected = 0

    def clear(x: int, y: int, z: int) -> bool:
        return (
            0 <= x < width
            and 0 <= y < height
            and 0 <= z < depth
            and x + width * (y + height * z) not in blocked
        )

    try:
        inspected += 1
        if not clear(*a):
            return False
        x, y, z = a
        dx, dy, dz = b[0] - x, b[1] - y, b[2] - z
        sx, sy, sz = (
            (1 if dx > 0 else -1),
            (1 if dy > 0 else -1),
            (1 if dz > 0 else -1),
        )
        nx, ny, nz = abs(dx), abs(dy), abs(dz)
        scale = (nx or 1) * (ny or 1) * (nz or 1)
        tx = scale // nx if nx else math.inf
        ty = scale // ny if ny else math.inf
        tz = scale // nz if nz else math.inf
        ix = 2 * scale // nx if nx else 0
        iy = 2 * scale // ny if ny else 0
        iz = 2 * scale // nz if nz else 0
        for _ in range(nx + ny + nz):
            now = min(tx, ty, tz)
            mx, my, mz = tx == now, ty == now, tz == now
            if mx + my + mz > 1:
                # Edge or corner contact: every voxel around it is touched.
                for cx, cy, cz in _CORNERS[mx, my, mz]:
                    inspected += 1
                    if not clear(x + cx * sx, y + cy * sy, z + cz * sz):
                        return False
            if mx:
                x += sx
                tx += ix
            if my:
                y += sy
                ty += iy
            if mz:
                z += sz
                tz += iz
            inspected += 1
            if not clear(x, y, z):
                return False
            if (x, y, z) == b:
                return True
        return True
    finally:
        if profile:
            profile.cells += inspected
            profile.ns += perf_counter_ns() - started


def _point_segment(p: tuple[float, float], a: Point, b: Point) -> float:
    """Return the distance from a point to a closed segment."""
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0
    if length:
        t = min(1.0, max(0.0, ((px - ax) * dx + (py - ay) * dy) / length))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def clearance(grid: Grid, path: Sequence[Point], cap: float = 3.0) -> float:
    """Return the smallest distance from a path to a blocked square.

    Cells outside the map count as blocked. Distances above cap are reported
    as cap, which bounds the cells inspected around each segment. The path
    must already be collision-free: for disjoint convex sets the minimum is
    attained at a segment endpoint or a square corner.
    """
    best = cap
    reach = math.ceil(cap)
    if len(path) == 1:
        path = (path[0], path[0])
    for a, b in pairwise(path):
        for x in range(min(a[0], b[0]) - reach, max(a[0], b[0]) + reach + 1):
            for y in range(
                min(a[1], b[1]) - reach,
                max(a[1], b[1]) + reach + 1,
            ):
                if grid.free(x, y):
                    continue
                gaps = [
                    math.hypot(
                        max(abs(p[0] - x) - 0.5, 0),
                        max(abs(p[1] - y) - 0.5, 0),
                    )
                    for p in (a, b)
                ]
                gaps.extend(
                    _point_segment((x + i / 2, y + j / 2), a, b)
                    for i in (-1, 1)
                    for j in (-1, 1)
                )
                best = min(best, *gaps)
    return best
