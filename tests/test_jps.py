"""Tests for algorithms.jps (2D) and algorithms.jps.jps3d: exact optima and the shared API."""

import math
import random
from itertools import pairwise
from pathlib import Path

import pandas as pd
import pytest

from algorithms.a_star import a_star
from algorithms.jps import jps, jps3d
from algorithms.registry import get_algorithm
from benchmarks.benchmark import validate
from benchmarks.exact import grid_optimum
from benchmarks.jps_study import MANIFEST, Task, holdout_tasks, load_3d
from benchmarks.movingai import parse_map, scenarios
from common.grid import Grid, Grid3D
from common.types import Config
from common.voxel import VoxelGrid

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "data" / "fixtures" / "demo.map"

CORNER_CASES = [
    # Illustration grid of the report: needs the perpendicular forced neighbour
    # on straight jumps, otherwise the length is 13.49 instead of 12.07.
    ("illustration", ["............", ".....@......", ".....@......", ".....@..@...",
                      ".....@..@...", ".....@......", ".....@......", "............"], (1, 4), (10, 2)),
    # Two blocked cells touching at a corner: the diagonal gap is forbidden.
    ("diagonal_gap", ["@.", ".@"], (1, 0), (0, 1)),
    # Must go around because corner cutting is forbidden.
    ("around_corner", ["@..", ".@.", "..."], (1, 0), (0, 1)),
    # Narrow corridor with turns.
    ("corridor", ["@@@@@@", "....@.", "@@@.@.", "@@@...", "@@@@@@"], (0, 1), (5, 1)),
    # Start equals goal.
    ("same_cell", ["...", "...", "..."], (1, 1), (1, 1)),
]


def adjacent_without_corner_cutting(grid: Grid, path: tuple) -> bool:
    """Every step is one of the 8 moves and diagonal steps do not cut corners."""
    for (x0, y0), (x1, y1) in pairwise(path):
        dx, dy = x1 - x0, y1 - y0
        if max(abs(dx), abs(dy)) != 1 or not jps.can_step(grid, x0, y0, dx, dy):
            return False
    return True


def check_against_optimum(grid: Grid, start, goal) -> str:
    result = jps.plan(grid, start, goal)
    reference = grid_optimum(grid, start, goal)
    if math.isinf(reference):
        assert result.status == "unreachable"
        return "unreachable"
    assert result.status == "success"
    assert validate(grid, start, goal, result)
    assert adjacent_without_corner_cutting(grid, result.path)
    assert result.length == pytest.approx(reference, rel=1e-9)
    assert result.length == pytest.approx(sum(math.dist(a, b) for a, b in pairwise(result.path)))
    return "solved"


@pytest.mark.parametrize(("name", "rows", "start", "goal"), CORNER_CASES, ids=[c[0] for c in CORNER_CASES])
def test_corner_cases(name, rows, start, goal) -> None:
    check_against_optimum(Grid(tuple(rows)), start, goal)


def test_illustration_length() -> None:
    rows, start, goal = CORNER_CASES[0][1:]
    assert jps.plan(Grid(tuple(rows)), start, goal).length == pytest.approx(12.0711, abs=1e-4)


def test_random_grids_match_exact_optimum() -> None:
    """500 random 16x12 grids at 10-40 % blocking, including unreachable pairs."""
    rng = random.Random(2026)
    outcomes = {"solved": 0, "unreachable": 0}
    for i in range(500):
        density = (0.1, 0.2, 0.3, 0.4)[i % 4]
        grid = Grid(tuple("".join("@" if rng.random() < density else "." for _ in range(16))
                          for _ in range(12)))
        free = list(grid.cells())
        if len(free) < 2:
            continue
        start, goal = rng.sample(free, 2)
        outcomes[check_against_optimum(grid, start, goal)] += 1
    assert outcomes["solved"] > 300 and outcomes["unreachable"] > 0


def test_same_length_as_team_astar() -> None:
    rng = random.Random(7)
    for _ in range(100):
        grid = Grid(tuple("".join("@" if rng.random() < 0.25 else "." for _ in range(20))
                          for _ in range(20)))
        start, goal = rng.sample(list(grid.cells()), 2)
        a, j = a_star.plan(grid, start, goal), jps.plan(grid, start, goal)
        assert a.status == j.status
        if a.status == "success":
            assert j.length == pytest.approx(a.length, rel=1e-9)
            assert j.expanded <= a.expanded


def test_long_open_rays() -> None:
    for grid, goal in [(Grid(("." * 301,)), (300, 0)), (Grid(("." * 121,) * 121), (120, 120))]:
        result = jps.plan(grid, (0, 0), goal)
        assert result.length == pytest.approx(jps.octile((0, 0), goal))
        assert result.expanded <= 2


def test_weighted_search_is_bounded() -> None:
    rng = random.Random(11)
    for _ in range(100):
        grid = Grid(tuple("".join("@" if rng.random() < 0.3 else "." for _ in range(20))
                          for _ in range(15)))
        start, goal = rng.sample(list(grid.cells()), 2)
        reference = grid_optimum(grid, start, goal)
        result = jps.plan(grid, start, goal, Config(weight=1.5))
        if math.isfinite(reference):
            assert reference - 1e-9 <= result.length <= 1.5 * reference + 1e-9


def test_status_and_errors() -> None:
    grid = Grid((".@", "@."))
    assert jps.plan(grid, (0, 0), (1, 1)).status == "unreachable"
    assert jps.plan(Grid(("..",)), (0, 0), (1, 0), Config(timeout=0)).status == "timeout"
    with pytest.raises(ValueError, match="Invalid endpoint"):
        jps.plan(grid, (1, 0), (0, 0))
    with pytest.raises(TypeError, match="2D or 3D"):
        jps.plan(grid, (0,), (1,))


def test_trace_records_jump_points() -> None:
    rows, start, goal = CORNER_CASES[0][1:]
    trace: dict = {}
    result = jps.plan(Grid(tuple(rows)), start, goal, trace=trace)
    assert trace["jump_points"][0] == start and trace["jump_points"][-1] == goal
    assert set(trace["jump_points"]) <= set(result.path)
    assert len(trace["expanded"]) == result.expanded
    assert jps.plan(Grid(tuple(rows)), start, goal) == result


def test_registry_exposes_jps() -> None:
    assert get_algorithm("jps") is jps.plan


def test_fixture_benchmark() -> None:
    if not FIXTURE.exists():
        pytest.skip("data/fixtures/demo.map is not available")
    grid = parse_map(FIXTURE.read_text())
    for case in scenarios(Path(str(FIXTURE) + ".scen").read_text(), FIXTURE.name, grid):
        result = jps.plan(grid, case.start, case.goal)
        assert validate(grid, case.start, case.goal, result)
        assert result.length == pytest.approx(case.reference, rel=1e-6)


def test_shared_manifest() -> None:
    table = pd.read_csv(MANIFEST)
    two_d = table[table["family"].isin(["dao", "sc1"])]
    assert len(two_d) == 200
    assert two_d.groupby("family")["map"].nunique().to_dict() == {"dao": 10, "sc1": 10}
    assert len(table[table["family"] == "warframe"]) == 100
    assert not table.duplicated(["family", "map", "scenario"]).any()


# ---------------------------------------------------------------- 3D


def random_voxels(rng: random.Random, size: tuple[int, int, int], density: float) -> VoxelGrid:
    cells = ((x, y, z) for x in range(size[0]) for y in range(size[1]) for z in range(size[2]))
    return VoxelGrid.from_points(size, [p for p in cells if rng.random() < density])


def check_3d(grid, start, goal, limit=None) -> str:
    result = jps3d.plan(grid, start, goal, limit=limit)
    reference = grid_optimum(grid, start, goal)
    if math.isinf(reference):
        assert result.status == "unreachable"
        return "unreachable"
    assert result.status == "success"
    assert result.length == pytest.approx(reference, rel=1e-9)
    for a, b in pairwise(result.path):
        step = tuple(q - p for p, q in zip(a, b, strict=True))
        assert max(map(abs, step)) == 1 and jps3d.legal(grid, *a, step)
    assert validate(grid, start, goal, result)
    return "solved"


@pytest.mark.parametrize("limit", [1, 3, 8, math.inf])
def test_3d_random_grids_match_exact_optimum(limit) -> None:
    """Random voxel boxes at 5-45 % blocking; the jump bound never changes the optimum."""
    rng = random.Random(2026)
    outcomes = {"solved": 0, "unreachable": 0}
    for _ in range(300):
        size = (rng.randint(2, 9), rng.randint(2, 9), rng.randint(2, 9))
        grid = random_voxels(rng, size, rng.choice((0.05, 0.15, 0.25, 0.35, 0.45)))
        free = list(grid.cells())
        if len(free) < 2:
            continue
        start, goal = rng.sample(free, 2)
        outcomes[check_3d(grid, start, goal, limit)] += 1
    assert outcomes["solved"] > 200 and outcomes["unreachable"] > 0


def test_3d_corner_and_edge_cutting_forbidden() -> None:
    # Two voxels sharing only an edge with the other two cells of the 2x2 face blocked.
    grid = VoxelGrid.from_points((2, 2, 1), [(1, 0, 0), (0, 1, 0)])
    assert jps3d.plan(grid, (0, 0, 0), (1, 1, 0)).status == "unreachable"
    # Body diagonal blocked by one voxel of its 2x2x2 block.
    grid = VoxelGrid.from_points((2, 2, 2), [(1, 0, 0)])
    result = jps3d.plan(grid, (0, 0, 0), (1, 1, 1))
    assert result.status == "success" and result.length > math.sqrt(3)
    assert result.length == pytest.approx(grid_optimum(grid, (0, 0, 0), (1, 1, 1)))


def test_3d_open_box_and_shared_api() -> None:
    grid = VoxelGrid(30, 30, 30)
    result = jps.plan(grid, (0, 0, 0), (29, 20, 10))
    assert result.length == pytest.approx(jps3d.octile3((0, 0, 0), (29, 20, 10)))
    assert get_algorithm("jps")(grid, (0, 0, 0), (1, 2, 3), Config()).status == "success"
    assert jps3d.plan(grid, (0, 0, 0), (29, 0, 0), Config(timeout=0)).status == "timeout"
    with pytest.raises(ValueError, match="Invalid endpoint"):
        jps3d.plan(VoxelGrid.from_points((2, 1, 1), [(0, 0, 0)]), (0, 0, 0), (1, 0, 0))


def test_3d_common_grid3d_and_team_astar() -> None:
    """``common.grid.Grid3D`` (tuple obstacles) gives the same answer as the team A*."""
    rng = random.Random(5)
    for _ in range(40):
        blocked = frozenset((x, y, z) for x in range(8) for y in range(8) for z in range(8)
                            if rng.random() < 0.25)
        grid = Grid3D((8, 8, 8), blocked)
        free = [(x, y, z) for x in range(8) for y in range(8) for z in range(8) if grid.free(x, y, z)]
        start, goal = rng.sample(free, 2)
        a, j = a_star.plan(grid, start, goal), jps.plan(grid, start, goal)
        assert a.status == j.status
        if a.status == "success":
            assert j.length == pytest.approx(a.length, rel=1e-9)


def test_3d_weighted_search_is_bounded() -> None:
    rng = random.Random(13)
    for _ in range(60):
        grid = random_voxels(rng, (8, 8, 6), 0.3)
        start, goal = rng.sample(list(grid.cells()), 2)
        reference = grid_optimum(grid, start, goal)
        result = jps3d.plan(grid, start, goal, Config(weight=1.5))
        if math.isfinite(reference):
            assert reference - 1e-9 <= result.length <= 1.5 * reference + 1e-9


def test_3d_trace() -> None:
    grid = random_voxels(random.Random(3), (10, 10, 10), 0.2)
    trace: dict = {}
    start, goal = (0, 0, 0), (9, 9, 9)
    for p in (start, goal):
        assert grid.free(*p) or pytest.skip("endpoint blocked")
    result = jps3d.plan(grid, start, goal, trace=trace)
    if result.status == "success":
        assert trace["jump_points"][0] == start and trace["jump_points"][-1] == goal
        assert len(trace["expanded"]) == result.expanded


def test_warframe_scenarios() -> None:
    """Two manifest queries on the smallest Warframe map, if the data is present."""
    try:
        _, grid, rows = load_3d("Simple.3dmap")
    except FileNotFoundError:
        pytest.skip("Warframe data is not available")
    table = pd.read_csv(MANIFEST)
    ids = table[table["map"] == "Simple.3dmap"]["scenario"].head(2)
    by_id = {r.id: r for r in rows}
    for i in ids:
        case = by_id[int(i)]
        result = jps.plan(grid, case.start, case.goal)
        assert validate(grid, case.start, case.goal, result)
        assert result.length == pytest.approx(case.reference, rel=1e-6)


def test_holdout_queries_are_disjoint_from_manifest() -> None:
    """The 3D tuning queries never reuse a reported query."""
    try:
        _, grid, rows = load_3d("Simple.3dmap")
    except FileNotFoundError:
        pytest.skip("Warframe data is not available")
    table = pd.read_csv(MANIFEST)
    used = set(table[table["map"] == "Simple.3dmap"]["scenario"].astype(int))
    by_id = {r.id: r for r in rows}
    task = Task("warframe", "Simple.3dmap", grid, tuple(by_id[i] for i in sorted(used)))
    (held,) = holdout_tasks([task], per_map=10, seed=2027)
    picked = [c.id for c in held.cases]
    assert len(picked) == 10 and not used & set(picked)
    assert all(c.reference <= 250 for c in held.cases)
    assert picked == [c.id for c in holdout_tasks([task], per_map=10, seed=2027)[0].cases]
