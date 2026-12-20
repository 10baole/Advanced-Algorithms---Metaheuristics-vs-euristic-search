import sys

import pandas as pd

from benchmarks import a_star_study
from benchmarks.jps_study import Task
from benchmarks.movingai import Scenario
from common import data_paths
from common.grid import Grid
from scripts import run_a_star_benchmark


def test_benchmark_cli_defaults_to_all_families(monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", ["run_a_star_benchmark.py"])

    assert tuple(run_a_star_benchmark.arguments().families) == a_star_study.FAMILIES


def test_dataset_tasks_loads_all_maps_and_scenarios(monkeypatch, tmp_path) -> None:
    (tmp_path / "zeta.map").touch()
    (tmp_path / "arena.map").touch()
    grid = Grid(("..",))

    def fake_load(family, name, data):
        cases = [
            Scenario(index, 0, name, (0, 0), (1, 0), 1.0)
            for index in range(2)
        ]
        return tmp_path / name, grid, cases

    monkeypatch.setattr(a_star_study, "movingai_family", lambda _: tmp_path)
    monkeypatch.setattr(a_star_study, "load", fake_load)

    tasks = a_star_study.dataset_tasks(("dao",))

    assert [task.map for task in tasks] == ["arena.map", "zeta.map"]
    assert [len(task.cases) for task in tasks] == [2, 2]


def test_dataset_tasks_applies_quick_run_limits(monkeypatch, tmp_path) -> None:
    (tmp_path / "arena.map").touch()
    (tmp_path / "zeta.map").touch()
    grid = Grid(("..",))
    cases = [
        Scenario(index, 0, "arena.map", (0, 0), (1, 0), 1.0)
        for index in range(2)
    ]

    monkeypatch.setattr(a_star_study, "movingai_family", lambda _: tmp_path)
    monkeypatch.setattr(
        a_star_study,
        "load",
        lambda family, name, data: (tmp_path / name, grid, cases),
    )

    tasks = a_star_study.dataset_tasks(("dao",), n_maps=1, per_map=1)

    assert len(tasks) == 1
    assert tasks[0].map == "arena.map"
    assert len(tasks[0].cases) == 1


def test_dataset_tasks_loads_nested_warframe_map_and_scenario(
    monkeypatch,
    tmp_path,
) -> None:
    family = tmp_path / "voxels" / "warframe"
    family.mkdir(parents=True)
    map_path = family / "A1.3dmap"
    map_path.write_text("voxel 2 1 1", encoding="utf-8")
    (family / "A1.3dmap.3dscen").write_text(
        "version 1\nA1.3dmap\n0 0 0 1 0 0 1.0 1.0\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(data_paths, "DATA_ROOT", tmp_path)

    (task,) = a_star_study.dataset_tasks(("warframe",))
    (case,) = task.cases
    result = a_star_study.a_star.plan(task.grid, case.start, case.goal)

    assert task.map == "A1.3dmap"
    assert case.start == (0, 0, 0)
    assert case.goal == (1, 0, 0)
    assert result.status == "success"
    assert result.length == 1.0


def test_zero_length_scenario_has_zero_gap() -> None:
    queries = pd.DataFrame({"length": [0.0], "reference": [0.0]})

    assert a_star_study.query_gap_pct(queries).iloc[0] == 0.0


def test_run_checkpoints_each_completed_scenario() -> None:
    grid = Grid(("..",))
    case = Scenario(0, 0, "arena.map", (0, 0), (1, 0), 1.0)
    tasks = [Task("dao", "arena.map", grid, (case,))]
    checkpoints = []

    raw = a_star_study.run(
        tasks,
        repeats=1,
        timeout=5.0,
        on_query=checkpoints.append,
    )

    assert len(raw) == 1
    assert len(checkpoints) == 1
    assert checkpoints[0][0]["scenario"] == 0
