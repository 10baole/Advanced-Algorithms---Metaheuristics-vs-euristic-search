"""Three-dimensional voxel grids and the MovingAI ``.3dmap`` format.

Blocked voxels are closed unit cubes centered on integer coordinates. A
26-neighbor move is legal only when every voxel of the move's bounding box is
free: an edge-diagonal move touches the shared edge of the two side voxels and
a body-diagonal move passes through the shared corner of all eight voxels of
its 2x2x2 block. This is the same no-corner-cutting rule as the 2D grid and it
reproduces the optimal lengths stored in the Warframe scenario files.
"""

import math
import random
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path

from benchmarks.movingai import Scenario

type Point3 = tuple[int, int, int]


def _moves() -> tuple[tuple[Point3, tuple[Point3, ...]], ...]:
    """Pair each of the 26 offsets with the other voxels it must clear."""
    moves = []
    for offset in product((-1, 0, 1), repeat=3):
        if offset == (0, 0, 0):
            continue
        axes = [i for i in range(3) if offset[i]]
        sides = []
        for mask in product((0, 1), repeat=len(axes)):
            if not any(mask) or all(mask):
                continue
            side = [0, 0, 0]
            for axis, used in zip(axes, mask, strict=True):
                if used:
                    side[axis] = offset[axis]
            sides.append(tuple(side))
        moves.append((offset, tuple(sides)))
    return tuple(moves)


MOVES = _moves()


@dataclass(frozen=True)
class VoxelGrid:
    """Represent a sparse box of blocked voxels with x, y, z extents.

    Coordinates outside ``[0, width) x [0, height) x [0, depth)`` count as
    blocked. Blocked voxels are stored as flat integer keys so that maps with
    hundreds of millions of cells but only a few million obstacles fit in
    memory.
    """

    width: int
    height: int
    depth: int
    blocked: frozenset[int] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if min(self.width, self.height, self.depth) <= 0:
            raise ValueError("Expected positive voxel extents")

    @classmethod
    def from_points(
        cls,
        size: Point3,
        points: Iterable[Point3],
    ) -> "VoxelGrid":
        """Build a grid from blocked voxel coordinates."""
        width, height, _ = size
        keys = set()
        for x, y, z in points:
            if not (
                0 <= x < size[0] and 0 <= y < size[1] and 0 <= z < size[2]
            ):
                raise ValueError(f"Voxel {(x, y, z)} outside {size}")
            keys.add(x + width * (y + height * z))
        return cls(*size, frozenset(keys))

    @property
    def shape(self) -> Point3:
        """Extents along x, y and z."""
        return self.width, self.height, self.depth

    def free(self, x: int, y: int, z: int) -> bool:
        """Return whether a coordinate lies on a traversable voxel."""
        return (
            0 <= x < self.width
            and 0 <= y < self.height
            and 0 <= z < self.depth
            and x + self.width * (y + self.height * z) not in self.blocked
        )

    def neighbors(self, point: Point3) -> Iterator[Point3]:
        """Yield neighbors reachable without cutting edges or corners."""
        x, y, z = point
        free = self.free
        for (dx, dy, dz), sides in MOVES:
            if not free(x + dx, y + dy, z + dz):
                continue
            if all(free(x + sx, y + sy, z + sz) for sx, sy, sz in sides):
                yield x + dx, y + dy, z + dz

    def cells(self) -> Iterator[Point3]:
        """Yield every free voxel; intended for small grids only."""
        for z in range(self.depth):
            for y in range(self.height):
                for x in range(self.width):
                    if self.free(x, y, z):
                        yield x, y, z


def parse_voxel_map(text: str) -> VoxelGrid:
    """Parse a MovingAI ``.3dmap`` file: a size header then filled voxels."""
    kind, *values = text.split()
    if kind != "voxel" or len(values) < 3 or len(values) % 3:
        raise ValueError("Invalid voxel map header")
    numbers = list(map(int, values))
    size = (numbers[0], numbers[1], numbers[2])
    points = zip(
        numbers[3::3],
        numbers[4::3],
        numbers[5::3],
        strict=True,
    )
    return VoxelGrid.from_points(size, points)


def voxel_scenarios(text: str, name: str, grid: VoxelGrid) -> list[Scenario]:
    """Read ``.3dscen`` rows: start, goal, optimal length, heuristic ratio.

    The bucket of each row is the integer part of its optimal length divided
    by ten, which mirrors the 2D convention of four-unit distance buckets
    closely enough for stratified sampling.
    """
    header, map_name, *rows = text.splitlines()
    if header.strip() not in ("version 1", "version 1.0"):
        raise ValueError("Unknown 3D scenario version")
    if Path(map_name.strip()).name != name:
        raise ValueError(f"Scenario file is for {map_name}, not {name}")
    result = []
    for i, row in enumerate(rows):
        if not row.strip():
            continue
        sx, sy, sz, gx, gy, gz, length, _ = row.split()
        start = (int(sx), int(sy), int(sz))
        goal = (int(gx), int(gy), int(gz))
        if not (grid.free(*start) and grid.free(*goal)):
            raise ValueError(f"Blocked endpoint in 3D scenario {i}")
        reference = float(length)
        if not math.isfinite(reference) or reference < 0:
            raise ValueError("Invalid reference cost")
        result.append(
            Scenario(i, int(reference // 10), name, start, goal, reference),
        )
    if not result:
        raise ValueError(f"No scenarios for {name}")
    return result


def random_voxel_grid(
    size: int,
    density: float,
    rng: random.Random,
) -> VoxelGrid:
    """Block each voxel of a cube independently with the given probability."""
    return VoxelGrid.from_points(
        (size, size, size),
        (p for p in product(range(size), repeat=3) if rng.random() < density),
    )
