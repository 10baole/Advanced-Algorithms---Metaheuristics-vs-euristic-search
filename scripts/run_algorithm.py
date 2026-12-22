#!/usr/bin/env python3
import argparse
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd

from algorithms.aco.aco import VARIANTS, Trace, warm_up
from algorithms.registry import get_algorithm
from benchmarks.metrics import benchmark_row, measure
from common.data_paths import movingai_family, resolve_map, voxel_family
from common.grid import Grid2D
from common.scenario import parse_scenarios_2d
from common.types import Config
from common.voxel import parse_voxel_map, voxel_scenarios


def demo_grid():
    return Grid2D.from_rows([
        "................",
        "....@.@.........",
        "....@.@.........",
        "....@.@.........",
        "................",
    ])


def main():
    parser = argparse.ArgumentParser(
        description="Run one pathfinding algorithm on a demo, map, or full DAO/SC1 dataset",
    )
    parser.add_argument("algorithm", choices=["a_star", "aco", "jps", "theta"])
    parser.add_argument("--map", dest="map_path", default=None)
    parser.add_argument("--scenario", dest="scenario_path", default=None)
    parser.add_argument("--scenario-index", type=int, default=0)
    parser.add_argument("--start", nargs="+", type=int, default=None)
    parser.add_argument("--goal", nargs="+", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--aco-variant", choices=VARIANTS, default="aco")
    parser.add_argument("--ants", type=int, default=20)
    parser.add_argument("--rounds", type=int, default=50)
    parser.add_argument("--output", default="results/individual")
    parser.add_argument("--family", choices=["dao", "sc1", "warframe"], default=None)
    parser.add_argument(
        "--map-limit",
        type=int,
        default=None,
        help="maximum number of sorted family maps to run when --map is omitted",
    )
    args = parser.parse_args()

    if args.map_limit is not None:
        if args.map_limit < 1:
            parser.error("--map-limit must be at least 1")
        if args.family not in {"dao", "sc1", "warframe"} or args.map_path:
            parser.error("--map-limit requires --family dao|sc1|warframe without --map")

    planner = get_algorithm(args.algorithm)
    if args.algorithm == "aco":
        warm_up(args.family, args.aco_variant)
    elif args.aco_variant != "aco":
        parser.error("--aco-variant requires the aco planner")
    config = Config(
        timeout=args.timeout, seed=args.seed, ants=args.ants, rounds=args.rounds,
        aco_variant=args.aco_variant,
    )
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    label = args.algorithm if args.aco_variant == "aco" else f"aco_{args.aco_variant}"
    csv_path = output / f"{label}_results.csv"
    saved_count = 0
    print(csv_path, flush=True)

    def run_case(grid, start, goal, reference, map_name, scenario, dimension):
        trace = Trace()

        def traced(grid, start, goal, config):
            return planner(grid, start, goal, config, trace=trace)

        result = measure(
            traced if args.algorithm == "aco" else planner, label, grid,
            start, goal, reference, map_name, scenario, dimension, config,
        )
        return replace(result, peak_memory_bytes=result.peak_memory_bytes + trace.native_bytes)

    def save_result(result):
        nonlocal saved_count
        pd.DataFrame([benchmark_row(result)]).to_csv(
            csv_path,
            mode="a" if saved_count else "w",
            header=saved_count == 0,
            index=False,
        )
        saved_count += 1
        print(
            f"Saved result row {saved_count}: "
            f"{result.map_name} scenario {result.scenario}",
            flush=True,
        )

    if args.family:
        all_maps = args.map_path is None
        if args.map_path:
            map_paths = [resolve_map(args.family, args.map_path)]
        elif all_maps:
            if args.family == "warframe":
                map_folder = voxel_family()
                map_pattern = "*.3dmap"
            else:
                map_folder = movingai_family(args.family)
                map_pattern = "*.map"
            maps = sorted(map_folder.glob(map_pattern))
            if not maps:
                raise FileNotFoundError(
                    f"No {map_pattern.removeprefix('*')} files found for "
                    f"{args.family.upper()} in {map_folder}",
                )
            if args.map_limit is not None:
                maps = maps[:args.map_limit]
            map_paths = [
                (map_path, resolve_map(args.family, map_path.name)[1])
                for map_path in maps
            ]
        else:
            raise ValueError("--map is required with --family warframe")

        for map_path, scenario_path in map_paths:
            if not map_path.exists():
                raise FileNotFoundError(f"Missing benchmark map: {map_path}")
            if not scenario_path.exists():
                raise FileNotFoundError(f"Missing benchmark scenarios: {scenario_path}")
            if args.family == "warframe":
                grid = parse_voxel_map(map_path.read_text(encoding="utf-8"))
                rows = voxel_scenarios(
                    scenario_path.read_text(encoding="utf-8"),
                    map_path.name,
                    grid,
                )
                dimension = "3D"
            else:
                grid = Grid2D.from_file(map_path)
                rows = parse_scenarios_2d(scenario_path, map_path.name)
                dimension = "2D"
            if not rows:
                raise ValueError(f"No matching scenarios for {map_path.name}")
            cases = rows if all_maps else [rows[min(args.scenario_index, len(rows) - 1)]]
            if all_maps:
                print(f"Running {map_path.name}: {len(cases)} scenarios", flush=True)
            for case in cases:
                save_result(
                    run_case(
                        grid,
                        case.start,
                        case.goal,
                        case.reference,
                        map_path.name,
                        case.id,
                        dimension,
                    ),
                )
    elif args.map_path:
        grid = Grid2D.from_file(args.map_path)
        map_name = Path(args.map_path).name
        if args.scenario_path:
            rows = parse_scenarios_2d(args.scenario_path, map_name)
            if not rows:
                raise ValueError("No matching scenario")
            case = rows[min(args.scenario_index, len(rows)-1)]
            start, goal, reference = case.start, case.goal, case.reference
        else:
            start = tuple(args.start or [0, 0])
            goal = tuple(args.goal or [15, 4])
            reference = 1.0
        dimension = "2D"
        save_result(
            run_case(
                grid,
                start,
                goal,
                reference,
                map_name,
                args.scenario_index,
                dimension,
            ),
        )
    else:
        grid = demo_grid()
        start = tuple(args.start or [0, 0])
        goal = tuple(args.goal or [15, 4])
        reference = 1.0
        map_name = "demo"
        dimension = "2D"
        save_result(
            run_case(
                grid,
                start,
                goal,
                reference,
                map_name,
                args.scenario_index,
                dimension,
            ),
        )


if __name__ == "__main__":
    main()
