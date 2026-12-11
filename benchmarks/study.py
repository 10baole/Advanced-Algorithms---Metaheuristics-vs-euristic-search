import math
import random
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

import pandas as pd

from algorithms.theta import implementation as theta_star
from benchmarks.benchmark import measure
from benchmarks.exact import grid_optimum
from benchmarks.movingai import ASSETS, Scenario, parse_map, sample, scenarios
from common.data_paths import fixture_map, movingai_family, movingai_scenarios
from common.grid import Grid
from common.search import Config

type Case = tuple[str, Grid, Scenario]


def instances(root: Path, full: bool, count: int, seed: int) -> Iterator[Case]:
    """Yield sampled evaluation queries or the complete offline fixture."""
    paths = (
        [
            movingai_family(family) / (name + ".map")
            for family, names in ASSETS.items()
            for name in names
        ]
        if full
        else [fixture_map("demo.map")]
    )
    for index, path in enumerate(paths):
        family_name = path.parent.name.removesuffix("-map")
        grid = parse_map(path.read_text())
        rows = scenarios(
            (movingai_scenarios(family_name) / (path.name + ".scen")).read_text(),
            path.name,
            grid,
        )
        if full:
            rows = sample(
                [s for s in rows if s.id % 5 and s.reference <= 100],
                count,
                seed + index,
            )
        for row in rows:
            yield path.parent.name, grid, row


def experiment(
    cases: Iterable[Case],
    weights: list[float],
    repeats: int,
    seed: int,
    timeout: float,
    profile: bool = False,
) -> pd.DataFrame:
    """Benchmark each Theta* weight on each case in rotating order."""
    records = []
    for i, (family, grid, case) in enumerate(cases):
        for weight in (
            weights[i % len(weights) :] + weights[: i % len(weights)]
        ):
            config = Config(weight, timeout, profile, seed)
            runs = measure(
                "Theta*",
                theta_star.plan,
                grid,
                case,
                config,
                repeats,
            )
            records.extend(dict(family=family, **row) for row in runs)
    return pd.DataFrame(records)


def scaling_cases(
    sizes: Sequence[int],
    seed: int,
    maps: int = 1,
) -> Iterator[Case]:
    """Generate connected corner-to-corner queries at each side length.

    Each size gets several independently seeded layouts. The scenario id is
    the side length, so repetitions and layouts aggregate per size.
    """
    for n in sizes:
        for layout in range(maps):
            rng = random.Random(seed + n + 7919 * layout)  # noqa: S311
            rows = tuple(
                "".join(
                    "."
                    if rng.random() >= 0.15 or y == 0 or x == n - 1
                    else "@"
                    for x in range(n)
                )
                for y in range(n)
            )
            yield (
                "synthetic",
                Grid(rows),
                Scenario(
                    n,
                    0,
                    f"{n}-{layout}",
                    (0, 0),
                    (n - 1, n - 1),
                    float("nan"),
                ),
            )


def gap_cases(
    count: int,
    size: int,
    densities: Sequence[float],
    seed: int,
) -> Iterator[Case]:
    """Draw connected random endpoint pairs on small random square grids.

    Every cell, border included, is blocked independently. The grid
    reference of each scenario is its eight-connected optimum.
    """
    for density in densities:
        rng = random.Random(f"{seed}-{density}")  # noqa: S311
        index = 0
        while index < count:
            grid = Grid(
                tuple(
                    "".join(
                        "@" if rng.random() < density else "."
                        for _ in range(size)
                    )
                    for _ in range(size)
                ),
            )
            free = [
                (x, y)
                for y in range(size)
                for x in range(size)
                if grid.free(x, y)
            ]
            if len(free) < 2:
                continue
            start, goal = rng.sample(free, 2)
            reference = grid_optimum(grid, start, goal)
            if math.isinf(reference):
                continue
            label = f"random-{round(100 * density)}pct"
            yield (
                label,
                grid,
                Scenario(index, 0, label, start, goal, reference),
            )
            index += 1


def paper_cases(count: int, seed: int) -> Iterator[Case]:
    """Pair open and random 100-cell grids with a common east-column goal."""
    size = 100
    for index in range(count):
        rng = random.Random(seed + index)  # noqa: S311 - simulation seed
        start = (0, size - 1)
        goal = (size - 1, rng.randrange(size))
        open_row = "." * size
        interior = [
            "."
            + "".join(
                "@" if rng.random() < 0.10 else "." for _ in range(size - 2)
            )
            + "."
            for _ in range(size - 2)
        ]
        for label, rows in [
            ("open", (open_row,) * size),
            ("random-10pct", (open_row, *interior, open_row)),
        ]:
            case = Scenario(index, 0, label, start, goal, float("nan"))
            yield label, Grid(rows), case
