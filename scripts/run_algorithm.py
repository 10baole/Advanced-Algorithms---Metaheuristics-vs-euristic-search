#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

import pandas as pd

from algorithms.registry import get_algorithm
from benchmarks.metrics import benchmark_row, measure
from common.data_paths import resolve_map
from common.grid import Grid2D, Grid3D
from common.scenario import parse_scenarios_2d, parse_scenarios_3d
from common.types import Config


def demo_grid():
    return Grid2D.from_rows([
        "................",
        "....@.@.........",
        "....@.@.........",
        "....@.@.........",
        "................",
    ])


def main():
    parser = argparse.ArgumentParser(description="Run one pathfinding algorithm")
    parser.add_argument("algorithm", choices=["a_star", "aco", "jps", "theta"])
    parser.add_argument("--map", dest="map_path", default=None)
    parser.add_argument("--scenario", dest="scenario_path", default=None)
    parser.add_argument("--scenario-index", type=int, default=0)
    parser.add_argument("--start", nargs="+", type=int, default=None)
    parser.add_argument("--goal", nargs="+", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--ants", type=int, default=20)
    parser.add_argument("--rounds", type=int, default=50)
    parser.add_argument("--output", default="results/individual")
    parser.add_argument("--family", choices=["dao", "sc1", "warframe"], default=None)
    args = parser.parse_args()

    if args.family:
        if not args.map_path:
            raise ValueError("--map is required with --family")
        map_path, scenario_path = resolve_map(args.family, args.map_path)
        if not map_path.exists():
            raise FileNotFoundError(f"Missing benchmark map: {map_path}")
        if args.family == "warframe":
            grid = Grid3D.from_file(map_path)
            rows = parse_scenarios_3d(scenario_path, map_path.name)
            dimension = "3D"
        else:
            grid = Grid2D.from_file(map_path)
            rows = parse_scenarios_2d(scenario_path, map_path.name)
            dimension = "2D"
        if not rows:
            raise ValueError("No matching scenario")
        case = rows[min(args.scenario_index, len(rows)-1)]
        start, goal, reference = case.start, case.goal, case.reference
        map_name = map_path.name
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
    else:
        grid = demo_grid()
        start = tuple(args.start or [0, 0])
        goal = tuple(args.goal or [15, 4])
        reference = 1.0
        map_name = "demo"
        dimension = "2D"

    config = Config(timeout=args.timeout, seed=args.seed, ants=args.ants, rounds=args.rounds)
    result = measure(get_algorithm(args.algorithm), args.algorithm, grid, start, goal,
                     reference, map_name if args.map_path else "demo", args.scenario_index,
                     dimension, config)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / f"{args.algorithm}_results.csv"
    pd.DataFrame([benchmark_row(result)]).to_csv(csv_path, index=False)
    print(csv_path)


if __name__ == "__main__":
    main()
