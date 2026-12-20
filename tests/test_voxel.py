import math
from itertools import pairwise, product
from pathlib import Path

import pytest

from algorithms.a_star import a_star
from algorithms.theta import theta_star
from benchmarks.benchmark import validate
from benchmarks.evaluation import small_gap_cases
from benchmarks.exact import any_angle_optimum, grid_optimum, octile
from common import data_paths
from common.geometry import visible
from common.voxel import VoxelGrid, parse_voxel_map, voxel_scenarios

WARFRAME = Path(__file__).resolve().parents[1] / "data" / "voxels" / "warframe"


def slab_visible(a: tuple, b: tuple, cube: tuple) -> bool:
    """Return whether segment ab misses the closed unit cube at ``cube``."""
    lo, hi = 0.0, 1.0
    for x, y, c in zip(a, b, cube, strict=True):
        if x == y:
            if not c - 0.5 <= x <= c + 0.5:
                return True
        else:
            first, last = sorted(
                ((c - 0.5 - x) / (y - x), (c + 0.5 - x) / (y - x)),
            )
            lo, hi = max(lo, first), min(hi, last)
    return lo > hi


def test_visibility_against_closed_cube_intersection() -> None:
    """Compare every ordered ray in a 5x5x5 box with a slab oracle."""
    cube = (2, 2, 2)
    grid = VoxelGrid.from_points((5, 5, 5), [cube])
    points = [p for p in product(range(5), repeat=3) if p != cube]
    for a, b in product(points, repeat=2):
        assert visible(grid, a, b) == slab_visible(a, b, cube), (a, b)


def test_edge_and_corner_contacts_block() -> None:
    """Rays through a blocked voxel's edge or corner are not visible."""
    edge = VoxelGrid.from_points((3, 3, 1), [(1, 0, 0)])
    assert not visible(edge, (0, 0, 0), (2, 2, 0))
    corner = VoxelGrid.from_points((2, 2, 2), [(1, 1, 0)])
    assert not visible(corner, (0, 0, 0), (1, 1, 1))
    assert visible(VoxelGrid(2, 2, 2), (0, 0, 0), (1, 1, 1))


def test_neighbors_forbid_corner_cutting() -> None:
    """All 26 moves in open space; a blocker removes every move it touches."""
    open_grid = VoxelGrid(3, 3, 3)
    assert len(list(open_grid.neighbors((1, 1, 1)))) == 26
    blocked = VoxelGrid.from_points((3, 3, 3), [(2, 1, 1)])
    moves = set(blocked.neighbors((1, 1, 1)))
    # Every move with dx = +1 has (2, 1, 1) in its bounding box.
    assert all(x < 2 for x, _, _ in moves)
    assert len(moves) == 17


def test_octile_distances() -> None:
    """2D octile and 3D 26-neighbor free-space distances."""
    assert octile((0, 0), (3, 1)) == pytest.approx(2 + math.sqrt(2))
    assert octile((0, 0, 0), (3, 2, 1)) == pytest.approx(
        1 + math.sqrt(2) + math.sqrt(3),
    )


def test_a_star_3d_voxel_grid_matches_exact_optimum() -> None:
    """A* uses legal 26-neighbor voxel moves and finds the optimal route."""
    grid = VoxelGrid.from_points((2, 2, 2), [(1, 0, 0)])
    start, goal = (0, 0, 0), (1, 1, 1)

    result = a_star.plan(grid, start, goal)

    assert result.status == "success"
    assert result.length == pytest.approx(grid_optimum(grid, start, goal))
    for point in result.path:
        assert grid.free(*point)
    for first, second in pairwise(result.path):
        assert second in set(grid.neighbors(first))


def test_open_space_straight_line() -> None:
    """Theta* returns the straight segment in an empty voxel box."""
    grid = VoxelGrid(12, 9, 7)
    result = theta_star.plan(grid, (0, 0, 0), (11, 8, 6))
    assert result.path == ((0, 0, 0), (11, 8, 6))
    assert result.length == pytest.approx(math.sqrt(121 + 64 + 36))


def test_wall_detour_and_unreachable() -> None:
    """A wall with one hole forces a valid detour; a full wall disconnects."""
    hole = [(2, y, z) for y in range(5) for z in range(5) if (y, z) != (4, 4)]
    grid = VoxelGrid.from_points((5, 5, 5), hole)
    result = theta_star.plan(grid, (0, 0, 0), (4, 0, 0))
    assert validate(grid, (0, 0, 0), (4, 0, 0), result)
    # Any route through the single corner hole is far longer than 4.
    assert result.status == "success"
    assert result.length > 8
    wall = VoxelGrid.from_points(
        (5, 5, 5),
        [(2, y, z) for y in range(5) for z in range(5)],
    )
    assert theta_star.plan(wall, (0, 0, 0), (4, 0, 0)).status == "unreachable"


def test_bounds_order_on_small_voxel_grids() -> None:
    """Euclid <= any-angle optimum <= Theta* <= 26-neighbor optimum."""
    for _, grid, case in small_gap_cases("3D", 6, 7, [0.15, 0.3], 11):
        optimum, path = any_angle_optimum(grid, case.start, case.goal)
        theta = theta_star.plan(grid, case.start, case.goal)
        assert validate(grid, case.start, case.goal, theta)
        assert all(visible(grid, a, b) for a, b in pairwise(path))
        assert math.dist(case.start, case.goal) <= optimum + 1e-9
        assert optimum <= theta.length + 1e-9
        assert theta.length <= case.reference + 1e-9


def test_parse_voxel_files() -> None:
    """Parse the header, filled voxels and scenario rows."""
    grid = parse_voxel_map("voxel 3 2 2\n1 0 0\n2 1 1\n")
    assert grid.shape == (3, 2, 2)
    assert not grid.free(1, 0, 0)
    assert grid.free(0, 0, 0)
    assert not grid.free(3, 0, 0)
    text = "version 1\nx.3dmap\n0 0 0 2 0 0 2.0 1.0\n"
    (row,) = voxel_scenarios(text, "x.3dmap", grid)
    assert (row.start, row.goal, row.reference) == ((0, 0, 0), (2, 0, 0), 2)
    with pytest.raises(ValueError, match="Blocked"):
        voxel_scenarios("version 1\nx.3dmap\n1 0 0 0 0 0 1 1", "x.3dmap", grid)


def test_voxel_family_uses_flat_warframe_folder_when_populated(
    tmp_path: Path,
    monkeypatch,
) -> None:
    flat_folder = tmp_path / "warframe"
    flat_folder.mkdir()
    (flat_folder / "Simple.3dmap").touch()
    (tmp_path / "voxels" / "warframe").mkdir(parents=True)
    monkeypatch.setattr(data_paths, "DATA_ROOT", tmp_path)

    assert data_paths.voxel_family() == flat_folder


def test_resolve_warframe_scenarios_from_sibling_folder(
    tmp_path: Path,
    monkeypatch,
) -> None:
    map_folder = tmp_path / "warframe"
    scenario_folder = tmp_path / "warframe-3dscen"
    map_folder.mkdir()
    scenario_folder.mkdir()
    (map_folder / "Simple.3dmap").touch()
    scenario_path = scenario_folder / "Simple.3dmap.3dscen"
    scenario_path.touch()
    monkeypatch.setattr(data_paths, "DATA_ROOT", tmp_path)

    assert data_paths.resolve_map("warframe", "Simple") == (
        map_folder / "Simple.3dmap",
        scenario_path,
    )


@pytest.mark.skipif(not WARFRAME.exists(), reason="Warframe data missing")
def test_warframe_references_match_26_neighbor_astar() -> None:
    """Scenario lengths are the 26-neighbor no-corner-cutting optimum."""
    for name in ("Simple", "Complex"):
        path = WARFRAME / f"{name}.3dmap"
        grid = parse_voxel_map(path.read_text())
        rows = voxel_scenarios(
            Path(str(path) + ".3dscen").read_text(),
            path.name,
            grid,
        )
        for case in rows[::1000]:
            assert grid_optimum(grid, case.start, case.goal) == pytest.approx(
                case.reference,
                abs=1e-6,
            )
            theta = theta_star.plan(grid, case.start, case.goal)
            assert validate(grid, case.start, case.goal, theta)
            assert theta.length <= case.reference + 1e-9
