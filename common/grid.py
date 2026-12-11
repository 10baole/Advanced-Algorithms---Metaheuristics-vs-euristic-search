from pathlib import Path
from dataclasses import dataclass
from typing import Iterator, Iterable
from itertools import product

Point = tuple[int, int]
Point3 = tuple[int, int, int]


@dataclass(frozen=True)
class Grid2D:
    rows: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.rows or not self.rows[0]:
            raise ValueError("Grid is empty")
        if any(len(row) != self.width for row in self.rows):
            raise ValueError("Grid rows have different widths")

    @classmethod
    def from_file(cls, path: str | Path) -> "Grid2D":
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        marker = next(i for i, line in enumerate(lines) if line.strip() == "map")
        header = {key.lower(): value for key, value in (line.split(maxsplit=1) for line in lines[:marker])}
        height = int(header["height"])
        width = int(header["width"])
        rows = lines[marker + 1:marker + 1 + height]
        if len(rows) != height or any(len(row) != width for row in rows):
            raise ValueError("Invalid MovingAI map dimensions")
        return cls(tuple(row.translate(str.maketrans("GOT", "@@@")).replace(".", ".") for row in rows))

    @classmethod
    def from_rows(cls, rows: Iterable[str]) -> "Grid2D":
        return cls(tuple(rows))

    @property
    def width(self) -> int:
        return len(self.rows[0])

    @property
    def height(self) -> int:
        return len(self.rows)

    def free(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height and self.rows[y][x] not in "@OT"

    def neighbors(self, point: Point) -> Iterator[Point]:
        x, y = point
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == dy == 0 or not self.free(x + dx, y + dy):
                    continue
                if dx and dy and not (self.free(x + dx, y) and self.free(x, y + dy)):
                    continue
                yield x + dx, y + dy

    def cells(self) -> Iterator[Point]:
        for y in range(self.height):
            for x in range(self.width):
                if self.free(x, y):
                    yield x, y


Grid = Grid2D


@dataclass(frozen=True)
class Grid3D:
    size: Point3
    blocked: frozenset[Point3]

    @classmethod
    def from_file(cls, path: str | Path) -> "Grid3D":
        parts = Path(path).read_text(encoding="utf-8").split()
        if len(parts) < 4 or parts[0] != "voxel":
            raise ValueError("Invalid .3dmap file")
        values = list(map(int, parts[1:]))
        size = (values[0], values[1], values[2])
        blocked = frozenset(zip(values[3::3], values[4::3], values[5::3], strict=True))
        return cls(size, blocked)

    def free(self, x: int, y: int, z: int) -> bool:
        return 0 <= x < self.size[0] and 0 <= y < self.size[1] and 0 <= z < self.size[2] and (x, y, z) not in self.blocked

    def neighbors(self, point: Point3) -> Iterator[Point3]:
        x, y, z = point
        for dx, dy, dz in product((-1, 0, 1), repeat=3):
            if dx == dy == dz == 0:
                continue
            target = (x + dx, y + dy, z + dz)
            if not self.free(*target):
                continue
            axes = [i for i, value in enumerate((dx, dy, dz)) if value]
            clear = True
            for mask in product((0, 1), repeat=len(axes)):
                if not any(mask) or all(mask):
                    continue
                side = [0, 0, 0]
                for axis, used in zip(axes, mask, strict=True):
                    if used:
                        side[axis] = (dx, dy, dz)[axis]
                if not self.free(x + side[0], y + side[1], z + side[2]):
                    clear = False
                    break
            if clear:
                yield target
