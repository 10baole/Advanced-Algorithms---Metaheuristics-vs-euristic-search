import argparse

import pytest

from benchmarks import selection
from benchmarks.jps_study import MANIFEST
from benchmarks.movingai import Scenario
from common.grid import Grid


def cases(lengths: list[float]) -> list[Scenario]:
    return [
        Scenario(index, 0, "arena.map", (0, 0), (1, 0), length)
        for index, length in enumerate(lengths)
    ]


def test_spread_takes_the_middle_of_equal_slices() -> None:
    items = list(range(10))

    assert selection.spread(items, 1) == [5]
    assert selection.spread(items, 2) == [2, 7]
    assert selection.spread(items, 5) == [1, 3, 5, 7, 9]
    assert len(set(selection.spread(items, 9))) == 9


def test_spread_keeps_everything_when_asked_for_more() -> None:
    assert selection.spread([1, 2, 3], None) == [1, 2, 3]
    assert selection.spread([1, 2, 3], 7) == [1, 2, 3]


def test_random_sample_is_reproducible_per_key() -> None:
    pool = cases([float(i + 1) for i in range(100)])

    first = selection.random_sample(pool, 10, key="2026/dao/arena.map")
    again = selection.random_sample(pool, 10, key="2026/dao/arena.map")
    other = selection.random_sample(pool, 10, key="2026/dao/other.map")

    assert first == again
    assert first != other
    assert [case.id for case in first] == sorted(case.id for case in first)


def test_random_sample_extends_a_smaller_sample() -> None:
    pool = cases([float(i + 1) for i in range(100)])

    small = selection.random_sample(pool, 5, key="k")
    large = selection.random_sample(pool, 20, key="k")

    assert set(small) <= set(large)


def test_random_sample_is_not_limited_to_the_middle_lengths() -> None:
    pool = cases([float(i + 1) for i in range(1000)])

    lengths = [case.reference for case in selection.random_sample(pool, 30, key="k")]

    assert min(lengths) < 250 and max(lengths) > 750


def test_random_sample_drops_zero_and_long_scenarios() -> None:
    chosen = selection.random_sample(cases([0, 10, 20, 300, 400]), None, 250)

    assert [case.reference for case in chosen] == [10, 20]
    assert selection.random_sample(cases([0, 5]), 4) == tuple(cases([0, 5])[1:])


def test_select_tasks_limits_only_warframe_lengths(monkeypatch, tmp_path) -> None:
    (tmp_path / "a.map").touch()
    (tmp_path / "a.3dmap").touch()
    grid = Grid(("..",))
    lengths = [100, 200, 300, 400, 500]
    monkeypatch.setattr(selection, "movingai_family", lambda _: tmp_path)
    monkeypatch.setattr(selection, "voxel_family", lambda _: tmp_path)
    monkeypatch.setattr(
        selection,
        "load",
        lambda family, name, data: (tmp_path / name, grid, cases(lengths)),
    )

    dao, warframe = selection.select_tasks(("dao", "warframe"), per_map=2)
    (unlimited,) = selection.select_tasks(("warframe",), per_map=5, max_length_3d=0)

    assert len(dao.cases) == 2
    # Only 100 and 200 are short enough for Warframe; 2D has no limit.
    assert [case.reference for case in warframe.cases] == [100, 200]
    assert len(unlimited.cases) == 5


def test_default_output_names_the_selection() -> None:
    def named(**values) -> str:
        args = argparse.Namespace(
            quick=False,
            maps=None,
            scenarios=None,
            selection_seed=selection.SELECTION_SEED,
            manifest=None,
        )
        vars(args).update(values)
        return selection.default_output("a_star", args).name

    assert named() == "full"
    assert named(quick=True, maps=3, scenarios=5) == "quick"
    assert named(scenarios=3) == "mapsall-scen3"
    assert named(maps=10, scenarios=2) == "maps10-scen2"
    assert named(scenarios=2, selection_seed=7) == "mapsall-scen2-seed7"
    assert named(manifest=MANIFEST) == "manifest"
    assert named(manifest=MANIFEST, maps=2, scenarios=2) == "manifest-maps2-scen2"


def test_quick_fills_in_the_limits() -> None:
    parser = argparse.ArgumentParser()
    selection.add_selection_arguments(parser)
    args = parser.parse_args(["--quick", "--scenarios", "2"])

    selection.check_selection(parser, args)

    assert (args.maps, args.scenarios) == (selection.QUICK_MAPS, 2)
    with pytest.raises(SystemExit):
        selection.check_selection(parser, parser.parse_args(["--maps", "0"]))


@pytest.mark.skipif(
    not (selection.DATA / "dao-map").is_dir(),
    reason="DAO data missing; run scripts/download_benchmarks.py",
)
def test_manifest_selection_keeps_manifest_queries() -> None:
    tasks = selection.select_tasks(("dao",), 2, 3, manifest=MANIFEST)

    assert len(tasks) == 2
    assert all(len(task.cases) == 3 for task in tasks)


@pytest.mark.parametrize("name", ["a_star", "theta", "jps", "aco"])
def test_cli_repetitions(monkeypatch, name) -> None:
    import importlib
    import sys

    runner = importlib.import_module(f"scripts.run_{name}_benchmark")
    monkeypatch.setattr(sys, "argv", [name])
    assert runner.arguments().repeats == (50 if name == "aco" else 1)
    monkeypatch.setattr(sys, "argv", [name, "--quick"])
    assert runner.arguments().repeats == 1
    monkeypatch.setattr(sys, "argv", [name, "--repeats", "100"])
    if name == "aco":
        assert runner.arguments().repeats == 100
    else:
        with pytest.raises(SystemExit):
            runner.arguments()


@pytest.mark.parametrize("variant", ["aco", "repair"])
def test_aco_study_seed_minimum(monkeypatch, variant) -> None:
    import sys

    from scripts.run_aco_benchmark import arguments

    argv = ["aco", "--variant", variant, "--repeats"]
    monkeypatch.setattr(sys, "argv", [*argv, "49"])
    with pytest.raises(SystemExit):
        arguments()
    for count in (50, 75, 100):
        monkeypatch.setattr(sys, "argv", [*argv, str(count)])
        assert arguments().repeats == count
    monkeypatch.setattr(sys, "argv", [*argv, "2", "--quick"])
    assert arguments().repeats == 2
