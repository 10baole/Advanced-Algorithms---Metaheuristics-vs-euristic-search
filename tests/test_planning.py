import math
from itertools import pairwise, product
from pathlib import Path

import pytest

from algorithms.theta import theta_star
from benchmarks.benchmark import measure, validate
from benchmarks.exact import any_angle_optimum, grid_optimum
from benchmarks.movingai import parse_map, scenarios
from benchmarks.study import gap_cases, scaling_cases
from common.geometry import clearance, visible
from common.grid import Grid
from common.search import Config


DATA = Path(__file__).resolve().parents[1] / "data"


def official_maps() -> list[Path]:
    """Return up to three locally available maps from each 2D family."""
    return [
        path
        for folder in (DATA / "dao-map", DATA / "sc1-map")
        for path in sorted(folder.glob("*.map"))[:3]
    ]


def scenario_file(path: Path) -> Path:
    """Return ``data/<family>-scen/<map>.scen`` for ``data/<family>-map/<map>``."""
    return path.parent.with_name(path.parent.name.replace("-map", "-scen")) / (path.name + ".scen")


def test_visibility_against_closed_square_intersection() -> None:
    """Compare all ordered rays with an independent closed-square oracle."""
    # Independent slab intersection oracle on all ordered endpoint pairs.
    grid = Grid((".....", ".....", "..@..", ".....", "....."))
    points = list(product(range(5), repeat=2))
    for a, b in product(points, repeat=2):
        lo, hi = 0.0, 1.0
        for x, y in zip(a, b, strict=True):
            if x == y:
                if not 1.5 <= x <= 2.5:
                    lo, hi = 1.0, 0.0
                    break
            else:
                first, last = sorted(
                    ((1.5 - x) / (y - x), (2.5 - x) / (y - x)),
                )
                lo, hi = max(lo, first), min(hi, last)
        assert visible(grid, a, b) == (lo > hi)


def test_corridor() -> None:
    """Check traversal along a narrow corridor and across its end."""
    grid = Grid(("@@@@@", ".....", "@@@@@"))
    assert visible(grid, (0, 1), (4, 1))
    assert not visible(grid, (0, 1), (5, 1))


def test_analytical() -> None:
    """Compare planner costs with exact empty-grid distances."""
    grid = Grid(("." * 11,) * 8)
    path = theta_star.plan(grid, (0, 0), (10, 7))
    assert path.path == ((0, 0), (10, 7))
    assert path.length == pytest.approx(math.sqrt(149))


def test_disconnected_and_stationary() -> None:
    """Check unreachable, stationary and blocked endpoint behavior."""
    grid = Grid((".@", "@."))
    assert theta_star.plan(grid, (0, 0), (1, 1)).status == "unreachable"
    assert theta_star.plan(grid, (0, 0), (0, 0)).path == ((0, 0),)
    with pytest.raises(ValueError, match="Invalid endpoint"):
        theta_star.plan(grid, (1, 0), (0, 0))


def test_fixture_benchmark() -> None:
    """Verify fixture routes and deterministic planner results."""
    path = DATA / "fixtures" / "demo.map"
    grid = parse_map(path.read_text())
    rows = scenarios(Path(str(path) + ".scen").read_text(), path.name, grid)
    for case in rows:
        assert next(
            measure("Theta*", theta_star.plan, grid, case, Config(), 1),
        )["valid"]
        answer = theta_star.plan(grid, case.start, case.goal)
        assert validate(grid, case.start, case.goal, answer)
        assert theta_star.plan(grid, case.start, case.goal) == answer


def test_official_path_validity() -> None:
    """Validate a Theta* path on each locally available official map."""
    for path in official_maps():
        grid = parse_map(path.read_text())
        case = scenarios(
            scenario_file(path).read_text(),
            path.name,
            grid,
        )[10]
        assert next(
            measure("Theta*", theta_star.plan, grid, case, Config(), 1),
        )["valid"]


def test_long_open_rays() -> None:
    """Validate long axial and diagonal shortcuts."""
    for grid, goal in [
        (Grid(("." * 301,)), (300, 0)),
        (Grid(("." * 121,) * 121), (120, 120)),
    ]:
        path = theta_star.plan(grid, (0, 0), goal)
        assert validate(grid, (0, 0), goal, path)
        assert path.length == pytest.approx(math.dist((0, 0), goal))


def test_mixed_map_identifiers() -> None:
    """Select the requested map while preserving original scenario IDs."""
    grid = Grid(("...",))
    text = "version 1\n0 other.map 1 1 0 0 0 0 0\n1 maps/x.map 3 1 0 0 2 0 2"
    (row,) = scenarios(text, "x.map", grid)
    assert (row.id, row.start, row.goal) == (1, (0, 0), (2, 0))


def test_invalid_scenario_dimensions() -> None:
    """Reject scenario metadata with mismatched map dimensions."""
    with pytest.raises(ValueError, match="dimensions"):
        scenarios("version 1\n0 x.map 2 1 0 0 0 0 0", "x.map", Grid((".",)))


def test_timeout() -> None:
    """Report timeout when the wall-clock budget is exhausted."""
    assert (
        theta_star.plan(
            Grid(("..",)),
            (0, 0),
            (1, 0),
            Config(timeout=0),
        ).status
        == "timeout"
    )


def test_nonoptimal_path_witness() -> None:
    """A shorter collision-free route certifies suboptimality on this grid."""
    grid = Grid((".......", ".......", "...@...", ".......", "......."))
    start, bend, goal = (0, 0), (1, 2), (3, 3)
    result = theta_star.plan(grid, start, goal)

    assert validate(grid, start, goal, result)
    assert visible(grid, start, bend)
    assert visible(grid, bend, goal)
    assert math.dist(start, bend) + math.dist(bend, goal) < result.length


def test_exact_optimum_beats_witness() -> None:
    """The visibility-graph oracle finds the route Theta* misses."""
    grid = Grid((".......", ".......", "...@...", ".......", "......."))
    length, path = any_angle_optimum(grid, (0, 0), (3, 3))
    assert length == pytest.approx(2 * math.sqrt(5))
    assert all(visible(grid, a, b) for a, b in pairwise(path))
    assert grid_optimum(grid, (0, 0), (3, 3)) == pytest.approx(
        2 + 2 * math.sqrt(2),
    )


def test_exact_unreachable() -> None:
    """Both oracles report infinite cost between disconnected cells."""
    grid = Grid((".@", "@."))
    assert any_angle_optimum(grid, (0, 0), (1, 1)) == (math.inf, ())
    assert grid_optimum(grid, (0, 0), (1, 1)) == math.inf


def test_bounds_order_on_small_grids() -> None:
    """Euclid <= any-angle optimum <= Theta* <= grid optimum."""
    for _, grid, case in gap_cases(15, 12, [0.1, 0.3], 3):
        optimum, _ = any_angle_optimum(grid, case.start, case.goal)
        theta = theta_star.plan(grid, case.start, case.goal)
        assert validate(grid, case.start, case.goal, theta)
        assert math.dist(case.start, case.goal) <= optimum + 1e-9
        assert optimum <= theta.length + 1e-9
        assert theta.length <= case.reference + 1e-9


def test_grid_optimum_matches_movingai_reference() -> None:
    """Scenario references use eight moves without corner cutting."""
    for path in official_maps():
        grid = parse_map(path.read_text())
        rows = scenarios(
            scenario_file(path).read_text(),
            path.name,
            grid,
        )
        for case in rows[::400][:5]:
            assert grid_optimum(
                grid,
                case.start,
                case.goal,
            ) == pytest.approx(case.reference, abs=1e-6)


def test_clearance() -> None:
    """Corridor walls and the map border sit half a cell from centers."""
    corridor = Grid(("@@@@@", ".....", "@@@@@"))
    assert clearance(corridor, ((0, 1), (4, 1))) == pytest.approx(0.5)
    open_grid = Grid(("." * 9,) * 9)
    assert clearance(open_grid, ((4, 4),)) == pytest.approx(3.0)
    assert clearance(open_grid, ((4, 4),), cap=10) == pytest.approx(4.5)
    blocker = Grid(("....", "..@.", "...."))
    assert clearance(blocker, ((0, 0), (3, 0)), cap=10) == pytest.approx(0.5)
    assert clearance(blocker, ((0, 2), (1, 1)), cap=0.6) == pytest.approx(
        0.5,
    )


def test_scaling_layouts_are_distinct() -> None:
    """Each size yields independent layouts that share the size label."""
    cases = list(scaling_cases([16], 5, maps=3))
    assert {case.id for _, _, case in cases} == {16}
    assert len({grid.rows for _, grid, _ in cases}) == 3
