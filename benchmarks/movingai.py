import math
import random
from dataclasses import dataclass
from pathlib import Path

from common.grid import Grid, Point

ASSETS = {
    "random": ["random512-10-0", "random512-10-1"],
    "room": ["16room_000", "16room_001"],
}


def parse_map(text: str) -> Grid:
    """Parse a uniform-cost MovingAI map into occupancy rows."""
    kind, height, width, marker, *rows = text.splitlines()
    if (
        kind != "type octile"
        or marker != "map"
        or height != f"height {len(rows)}"
    ):
        raise ValueError("Invalid map header")
    if not rows or width != f"width {len(rows[0])}":
        raise ValueError("Invalid width")
    return Grid(
        tuple(row.translate(str.maketrans("GOT", ".@@")) for row in rows),
    )


@dataclass(frozen=True)
class Scenario:
    """Store the endpoints and reference grid cost of a benchmark query."""

    id: int
    bucket: int
    map: str
    start: Point
    goal: Point
    reference: float


def scenarios(text: str, name: str, grid: Grid) -> list[Scenario]:
    """Read and validate scenarios belonging to the requested map."""
    header, *rows = text.splitlines()
    if header not in ("version 1", "version 1.0"):
        raise ValueError("Unknown scenario version")
    result = []
    for i, row in enumerate(rows):
        bucket, identifier, w, h, sx, sy, gx, gy, length = row.split()
        if Path(identifier).name != name:
            continue
        start, goal = (int(sx), int(sy)), (int(gx), int(gy))
        if (int(w), int(h)) != (grid.width, grid.height) or not all(
            grid.free(*p) for p in (start, goal)
        ):
            raise ValueError(
                f"Invalid dimensions or endpoints in scenario {i}",
            )
        reference = float(length)
        if not math.isfinite(reference) or reference < 0:
            raise ValueError("Invalid reference cost")
        result.append(Scenario(i, int(bucket), name, start, goal, reference))
    if not result:
        raise ValueError(f"No scenarios for {name}")
    return result


def sample(rows: list[Scenario], count: int, seed: int) -> list[Scenario]:
    """One uniform draw from each equal-count distance stratum."""
    ordered = sorted(rows, key=lambda s: s.reference)
    if not 0 < count <= len(rows):
        raise ValueError("Invalid sample size")
    rng = random.Random(seed)  # noqa: S311 - reproducible sampling
    return [
        rng.choice(
            ordered[i * len(rows) // count : (i + 1) * len(rows) // count],
        )
        for i in range(count)
    ]
