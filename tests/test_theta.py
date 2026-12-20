"""Theta* through the shared API, and the Theta* evaluation (benchmarks.theta_study)."""

import math
import random
from dataclasses import fields
from pathlib import Path

import pytest

from algorithms.registry import get_algorithm
from algorithms.theta import theta_star
from benchmarks import theta_study as study
from benchmarks.benchmark import validate
from benchmarks.exact import any_angle_optimum, grid_optimum
from benchmarks.metrics import BenchmarkResult
from common.grid import Grid, Grid3D
from common.search import Config as SearchConfig
from common.types import Config
from common.voxel import VoxelGrid, random_voxel_grid

DATA = Path(__file__).resolve().parents[1] / "data"
HAS_2D = (DATA / "dao-map" / "den009d.map").exists() and (DATA / "dao-scen").exists()


def random_grid(rng: random.Random, size: int, density: float) -> Grid:
    return Grid(tuple("".join("@" if rng.random() < density else "." for _ in range(size)) for _ in range(size)))


def test_registry_exposes_theta() -> None:
    assert get_algorithm("theta") is theta_star.plan
    grid = Grid(("....", ".@@.", "...."))
    result = get_algorithm("theta")(grid, (0, 0), (3, 2), Config())
    assert result.status == "success"
    assert validate(grid, (0, 0), (3, 2), result)
    assert result.profile is None


def test_both_config_types() -> None:
    """The shared Config has no profile flag; common.search.Config can enable it."""
    grid = Grid(("....", ".@@.", "...."))
    shared = theta_star.plan(grid, (0, 0), (3, 2), Config(timeout=5))
    profiled = theta_star.plan(grid, (0, 0), (3, 2), SearchConfig(timeout=5, profile=True))
    assert shared.path == profiled.path
    assert shared.profile is None
    assert profiled.profile.cells > 0


def test_plan_accepts_every_3d_grid_type() -> None:
    """Regression: VoxelGrid raised TypeError and Grid3D used the 2D LOS test."""
    blocked = [(1, 1, z) for z in range(3)]
    voxels = VoxelGrid.from_points((3, 3, 3), blocked)
    tuples = Grid3D((3, 3, 3), frozenset(blocked))
    a = theta_star.plan(voxels, (0, 0, 0), (2, 2, 2), Config())
    b = theta_star.plan(tuples, (0, 0, 0), (2, 2, 2), Config())
    assert a.status == b.status == "success"
    assert a.path == b.path
    assert validate(voxels, (0, 0, 0), (2, 2, 2), a)


def test_grid3d_conversion_is_cached() -> None:
    grid = Grid3D((4, 4, 4), frozenset({(1, 1, 1)}))
    assert theta_star.native_grid(grid) is theta_star.native_grid(grid)
    other = Grid3D((4, 4, 4), frozenset())
    assert theta_star.native_grid(other).blocked == frozenset()


def test_unsupported_grid_type() -> None:
    with pytest.raises(TypeError):
        theta_star.native_grid(object())


def test_bounds_on_random_2d_grids() -> None:
    """Euclid <= exact any-angle optimum <= Theta*, and every path is valid."""
    rng = random.Random(7)
    checked = 0
    while checked < 60:
        grid = random_grid(rng, 12, rng.choice((0.1, 0.2, 0.3)))
        free = list(grid.cells())
        start, goal = rng.sample(free, 2)
        if math.isinf(grid_optimum(grid, start, goal)):
            assert theta_star.plan(grid, start, goal, Config()).status == "unreachable"
            continue
        result = theta_star.plan(grid, start, goal, Config())
        exact, _ = any_angle_optimum(grid, start, goal)
        assert validate(grid, start, goal, result)
        assert math.dist(start, goal) - 1e-9 <= exact <= result.length + 1e-9
        checked += 1


def test_bounds_on_random_voxel_grids() -> None:
    rng = random.Random(11)
    checked = 0
    while checked < 15:
        grid = random_voxel_grid(6, 0.2, rng)
        free = list(grid.cells())
        start, goal = rng.sample(free, 2)
        if math.isinf(grid_optimum(grid, start, goal)):
            continue
        result = theta_star.plan(grid, start, goal, Config())
        exact, _ = any_angle_optimum(grid, start, goal)
        assert validate(grid, start, goal, result)
        assert math.dist(start, goal) - 1e-9 <= exact <= result.length + 1e-9
        checked += 1


def test_open_grid_is_straight_line() -> None:
    grid = Grid(("." * 20,) * 9)
    theta = theta_star.plan(grid, (0, 0), (19, 8), Config())
    assert theta.path == ((0, 0), (19, 8))
    assert theta.length == pytest.approx(math.hypot(19, 8))
    assert theta.length < grid_optimum(grid, (0, 0), (19, 8))


@pytest.mark.skipif(not HAS_2D, reason="DAO data missing; run scripts/download_benchmarks.py")
def test_study_tables_on_a_manifest_subset() -> None:
    tasks = study.manifest_tasks(families=("dao",), n_maps=1, per_map=3)
    raw = study.run(tasks, repeats=2, timeout=30, workers=1)
    assert len(raw) == 2 * 3
    assert set(raw["algorithm"]) == {study.LABEL}
    queries = study.per_query(raw)
    assert len(queries) == 3
    assert queries["valid"].all()
    assert (queries["gap_pct"] <= 1e-6).all()

    common = study.common_rows(queries)
    assert list(common.columns) == [f.name for f in fields(BenchmarkResult)] + ["family"]
    assert (common["algorithm"] == "theta").all()
    assert (common["evaluations"] == queries["checks"]).all()

    table = study.summary(queries)
    assert table.loc[0, "success"] == 3
    assert table.loc[0, "timeout"] == 0
