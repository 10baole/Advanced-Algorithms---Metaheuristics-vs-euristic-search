"""Regression tests for the notebook kernel and shared planner contract."""

import math
import random
from dataclasses import fields
from itertools import pairwise, product

import pandas as pd
import pytest

from algorithms.aco import aco2d, aco3d
from algorithms.aco.aco import VARIANTS, Trace, plan
from algorithms.registry import get_algorithm
from benchmarks.aco_study import common_rows, per_query
from benchmarks.exact import grid_optimum
from benchmarks.metrics import BenchmarkResult
from common.grid import Grid, Grid3D
from common.types import Config
from common.voxel import VoxelGrid

SMALL = Config(ants=4, rounds=5)


@pytest.mark.parametrize(
    "grid,start,goal",
    [(Grid(("..",)), (0, 0), (1, 0)), (VoxelGrid(1, 1, 2), (0, 0, 0), (0, 0, 1))],
)
def test_contract(grid, start, goal):
    assert get_algorithm("aco") is plan
    assert plan(grid, start, start).path == (start,)
    assert plan(grid, start, goal, SMALL).length == 1
    for timeout in [0, 1e-12]:
        r = plan(grid, start, goal, Config(timeout=timeout))
        assert (r.status, r.path, r.length) == ("timeout", (), math.inf)
    with pytest.raises(ValueError):
        plan(grid, (-1,) * len(start), goal)


@pytest.mark.parametrize(
    "grid,goal",
    [
        (Grid((".@", "@.")), (1, 1)),
        (
            VoxelGrid.from_points((2, 2, 2), [(1, 0, 0), (0, 1, 0), (0, 0, 1)]),
            (1, 1, 1),
        ),
    ],
)
def test_blocked(grid, goal):
    start = (0,) * len(goal)
    assert plan(grid, start, goal).status == "unreachable"
    with pytest.raises(ValueError):
        plan(grid, start, (1, *start[1:]))


@pytest.mark.parametrize("variant", VARIANTS)
def test_backtracking_and_reproducibility(variant):
    # Exiting the cul-de-sac requires moving away from the goal.
    blocked = {(x, y, 0) for x in (1, 2, 3) for y in (1, 3)} | {(3, 2, 0)}
    grid = Grid3D((5, 5, 1), frozenset(blocked))
    vox = VoxelGrid.from_points(grid.size, blocked)
    start, goal = (2, 2, 0), (4, 2, 0)
    config = Config(ants=5, rounds=8, aco_variant=variant)
    t = Trace()
    a = plan(grid, start, goal, config, trace=t)
    assert a == plan(vox, start, goal, config)
    assert a.status == "success" and a.path[1] == (1, 2, 0)
    assert all(q in vox.neighbors(p) for p, q in pairwise(a.path))
    assert a.checks == 1 + t.completed and t.attempted == 40
    assert len(t.history) == 9 and all(x[1] >= y[1] for x, y in pairwise(t.history))


@pytest.mark.parametrize(
    "config",
    [
        Config(rounds=0),
        Config(ants=0),
        Config(rounds=4097),
        Config(aco_variant="other"),
    ],
)
def test_invalid(config):
    with pytest.raises(ValueError):
        plan(Grid(("..",)), (0, 0), (1, 0), config)


def test_missing_compiler(monkeypatch):
    monkeypatch.setenv("CXX", "missing-aco-compiler")
    with pytest.raises(RuntimeError, match="C\\+\\+17"):
        aco2d.load_kernel.__wrapped__()


@pytest.mark.parametrize("dim", [2, 3])
@pytest.mark.parametrize("variant", ["aco", "repair"])
def test_random_grids(dim, variant):
    rng = random.Random(72)
    start, goal = (0,) * dim, (4,) * dim
    for _ in range(20):
        walls = {
            p
            for p in product(range(5), repeat=dim)
            if p not in (start, goal) and rng.random() < 0.25
        }
        grid = (
            VoxelGrid.from_points((5, 5, 5), walls)
            if dim == 3
            else Grid(
                tuple(
                    "".join("@" if (x, y) in walls else "." for x in range(5))
                    for y in range(5)
                )
            )
        )
        optimum = grid_optimum(grid, start, goal)
        r = plan(grid, start, goal, Config(ants=4, rounds=5, aco_variant=variant))
        if math.isinf(optimum):
            assert r.status == "unreachable"
        else:
            assert r.status == "success" and r.length >= optimum - 1e-9
            assert r.length == pytest.approx(
                sum(math.dist(a, b) for a, b in pairwise(r.path))
            )
            assert all(b in grid.neighbors(a) for a, b in pairwise(r.path))


def test_deadline_in_native_walk():
    r = plan(
        Grid(("..",)), (0, 0), (1, 0), Config(ants=100000000, rounds=1, timeout=0.01)
    )
    assert r.status == "timeout" and r.expanded > 0


@pytest.mark.parametrize("ticks", [1, 4])
def test_voxel_deadline(monkeypatch, ticks):
    calls = iter([0.0] * ticks)
    monkeypatch.setattr(aco3d, "perf_counter", lambda: next(calls, math.inf))
    r = plan(VoxelGrid(3, 1, 1), (0, 0, 0), (2, 0, 0), SMALL)
    assert r.status == "timeout" and r.expanded > 0


def test_rollup():
    base = {
        "map": "a.map",
        "family": "dao",
        "scenario": 0,
        "variant": "aco",
        "reference": 2,
        "initial_length": 4,
        "waypoints": 4,
        "expanded": 8,
        "generated": 9,
        "checks": 4,
        "peak_memory_bytes": 10,
    }
    raw = pd.DataFrame(
        [
            dict(
                **base, valid=ok, status="success" if ok else "timeout", length=l, ms=t
            )
            for ok, l, t in [(True, 2, 5), (True, 4, 4), (False, math.nan, 20)]
        ]
    )
    q = per_query(raw)
    repair = common_rows(
        per_query(raw.assign(variant="repair", peak_memory_bytes=math.nan))
    )
    assert repair.algorithm.iloc[0] == "aco_repair"
    assert pd.isna(repair.peak_memory_bytes.iloc[0])
    assert q.success_rate.iloc[0] == pytest.approx(2 / 3)
    common = common_rows(q)
    assert list(common) == [f.name for f in fields(BenchmarkResult)] + ["family"]
    assert (
        common.runtime_ms.iloc[0] == 5 and common.optimality_gap_percent.iloc[0] == 50
    )


@pytest.mark.parametrize("variant", ["ACO", "MMAS", "MMAS + octile"])
def test_dense_reference(variant):
    """Compare lazy trails against the paper's literal dense update on a known grid."""
    rows = (".....", ".....", "..@..", ".....", ".....")
    moves = ((1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1))
    cells = {
        (x, y)
        for y, row in enumerate(rows)
        for x, mark in enumerate(row)
        if mark == "."
    }
    neighbors = {
        (x, y): tuple(
            (x + dx, y + dy)
            for dx, dy in moves
            if (x + dx, y + dy) in cells
            and (x + dx, y) in cells
            and (x, y + dy) in cells
        )
        for x, y in cells
    }
    start, goal = (0, 2), (4, 2)
    best = [(0, 2), (1, 2), (1, 3), (2, 3), (3, 3), (4, 2)]
    ant_count, rounds = 12, 80
    completed = steps = state = 0

    def length(path):
        diagonal = sum(a[0] != b[0] and a[1] != b[1] for a, b in pairwise(path))
        return len(path) - 1 - diagonal + diagonal * math.sqrt(2)

    def uniform():
        nonlocal state
        mask = (1 << 64) - 1
        state = (state + 0x9E3779B97F4A7C15) & mask
        z = ((state ^ (state >> 30)) * 0xBF58476D1CE4E5B9) & mask
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & mask
        return ((z ^ (z >> 31)) >> 11) / (1 << 53)

    history = [length(best)]
    tau0 = 0.5 / history[0]
    tau_min = 0.1 * tau0
    tau_max = math.inf if variant == "ACO" else 5 / history[0]
    if variant != "ACO":
        tau0 = tau_max

    def h(u):
        a, b = sorted(abs(x - y) for x, y in zip(u, goal))
        return (b - a) + a * math.sqrt(2)

    factor = {
        (u, v): (1.5 + 0.5 * (h(u) - h(v)) / length([u, v])) ** 4
        if variant == "MMAS + octile"
        else 1.0
        for u in neighbors
        for v in neighbors[u]
    }
    tau = {(u, v): tau0 for u in neighbors for v in neighbors[u]}
    for _ in range(rounds):
        for _ in range(ant_count):
            path = [start]
            while path[-1] != goal:
                u = path[-1]
                options = [v for v in neighbors[u] if v not in path]
                if not options:
                    break
                if len(options) == 1:
                    v = options[0]
                else:
                    target = uniform() * sum(tau[u, v] * factor[u, v] for v in options)
                    for v in options:
                        target -= tau[u, v] * factor[u, v]
                        if target < 0:
                            break
                path.append(v)
                steps += 1
            if path[-1] == goal:
                completed += 1
                if length(path) < length(best):
                    best = path
        elite_edges = set(pairwise(best))
        tau = {
            edge: min(
                tau_max,
                max(
                    tau_min,
                    0.8 * value + (1 / length(best) if edge in elite_edges else 0),
                ),
            )
            for edge, value in tau.items()
        }
        history.append(length(best))

    t = Trace()
    config = Config(
        ants=ant_count,
        rounds=rounds,
        seed=0,
        aco_variant={"ACO": "aco", "MMAS": "mmas", "MMAS + octile": "mmas_heuristic"}[
            variant
        ],
    )
    r = plan(Grid(rows), start, goal, config, trace=t)
    assert [cost for _, cost in t.history] == history
    assert r.path == tuple(best)
    assert t.completed == completed and t.ant_steps == steps
    assert t.native_bytes > 0 and r.checks == 1 + completed
    assert r.expanded == t.init_steps + steps + t.attempted - completed


def test_repair_improves_greedy_seed():
    grid = Grid(
        (
            ".@...@@@",
            "..@@....",
            ".....@..",
            "........",
            "...@..@.",
            ".@...@@.",
            ".....@..",
            "@.......",
        )
    )
    trace = Trace()
    result = plan(
        grid,
        (0, 0),
        (7, 7),
        Config(aco_variant="repair", ants=10, rounds=10),
        trace=trace,
    )
    assert result.length < trace.history[0][1]
    assert trace.completed > 0
    assert len(set(result.path)) == len(result.path)
    assert all(y[1] <= x[1] for x, y in pairwise(trace.history))
    assert all(q in grid.neighbors(p) for p, q in pairwise(result.path))


@pytest.mark.parametrize("dim", [2, 3])
def test_repair_moves_match_obstacle_free_lower_bound(dim):
    from algorithms.aco.repair import distance, moves

    p = (0,) * dim
    for target in product(range(-2, 3), repeat=dim):
        expected = {
            q
            for q in product((-1, 0, 1), repeat=dim)
            if q != p
            and math.isclose(math.dist(p, q) + distance(q, target), distance(p, target))
        }
        assert set(moves(p, target)) == expected


def test_repair_stops_at_lower_bound(monkeypatch):
    monkeypatch.setenv("CXX", "missing-compiler")
    t = Trace()
    r = plan(Grid((".....",)), (0, 0), (4, 0), Config(aco_variant="repair"), trace=t)
    assert r.length == 4 and t.attempted == 0 and len(t.history) == 1


def test_pair_queries_by_seed_and_reject_budget_changes():
    from scripts.compare_aco import paired, summarize

    base = pd.DataFrame(
        {
            "family": "dao",
            "map": "tiny",
            "scenario": 1,
            "seed": [1, 2, 3],
            "start": "(0, 0)",
            "goal": "(2, 0)",
            "ants": 20,
            "rounds": 50,
            "reference": 2.0,
            "valid": True,
            "initial_length": 5.0,
            "timeout": 120.0,
            "length": [3.0, 4.0, 5.0],
            "ms": 1.0,
            "peak_memory_bytes": 10,
        }
    )
    improved = base.assign(length=[2.0, 2.0, 2.0]).iloc[::-1]
    q, summary = summarize(paired(base, improved))
    assert q.saved.iloc[0] == 2 and summary.shorter.iloc[0] == 1
    assert pd.isna(summary.holm_p.iloc[0])
    full = pd.concat([base.assign(seed=base.seed + 3 * i) for i in range(10)])
    _, ties = summarize(paired(full, full))
    assert ties.holm_p.iloc[0] == 1
    _, failed = summarize(paired(full, full.assign(valid=False)))
    assert pd.isna(failed.holm_p.iloc[0]) and failed.no_pairs.iloc[0] == 1
    with pytest.raises(ValueError, match="Unpaired"):
        paired(base, improved.iloc[:2])
    with pytest.raises(ValueError, match="rounds"):
        paired(base, improved.assign(rounds=20))


def test_compare_rejects_missing_seeds(tmp_path):
    from scripts.compare_aco import read_runs

    args = {"variant": "aco", "seed": 2026, "repeats": 3}
    pd.DataFrame(
        {
            "family": "dao",
            "map": "test",
            "scenario": 0,
            "seed": [2026, 2028],
            "variant": "aco",
        }
    ).to_csv(tmp_path / "raw.csv", index=False)
    with pytest.raises(ValueError, match="Incomplete seed"):
        read_runs(tmp_path, {"arguments": args})
