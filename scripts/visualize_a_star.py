#!/usr/bin/env python3
"""Visualize a selected full-extent DAO, SC1 or Warframe map with optional A* route."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from algorithms.a_star import a_star
from benchmarks.movingai import Scenario, parse_map, scenarios
from common.data_paths import (
    movingai_family,
    resolve_map,
    voxel_family,
)
from common.grid import Grid
from common.types import Config
from common.voxel import VoxelGrid, parse_voxel_map, voxel_scenarios
from visualization.a_star import map_figure

FAMILIES = ("dao", "sc1", "warframe")


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=FAMILIES, required=True)
    parser.add_argument("--map", help="map filename, for example arena2.map")
    parser.add_argument("--scenario", type=int, help="scenario ID to search and draw")
    parser.add_argument("--list-maps", action="store_true")
    parser.add_argument("--list-scenarios", action="store_true")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument(
        "--output",
        type=Path,
        help="PNG path (default under results/a_star/visualizations)",
    )
    args = parser.parse_args()
    if not args.list_maps and not args.map:
        parser.error("--map is required unless --list-maps is used")
    if args.list_maps and (
        args.map or args.scenario is not None or args.list_scenarios
    ):
        parser.error(
            "--list-maps cannot be combined with --map or scenario options",
        )
    if args.list_scenarios and args.scenario is not None:
        parser.error("--list-scenarios cannot be combined with --scenario")
    return args


def list_maps(family: str) -> None:
    folder = voxel_family(family) if family == "warframe" else movingai_family(family)
    suffix = "*.3dmap" if family == "warframe" else "*.map"
    maps = sorted(folder.glob(suffix))
    if not maps:
        raise FileNotFoundError(f"No {suffix} files found in {folder}")
    for path in maps:
        print(path.name)


def load_map(family: str, name: str) -> tuple[Path, Path, Grid | VoxelGrid]:
    map_path, scenario_path = resolve_map(family, name)
    if not map_path.is_file():
        raise FileNotFoundError(f"Map not found: {map_path}")
    if family == "warframe":
        grid = parse_voxel_map(map_path.read_text(encoding="utf-8"))
    else:
        grid = parse_map(map_path.read_text(encoding="utf-8"))
    return map_path, scenario_path, grid


def load_scenarios(
    family: str,
    name: str,
    scenario_path: Path,
    grid: Grid | VoxelGrid,
) -> list[Scenario]:
    if not scenario_path.is_file():
        raise FileNotFoundError(f"Scenario file not found: {scenario_path}")
    contents = scenario_path.read_text(encoding="utf-8")
    if family == "warframe":
        if not isinstance(grid, VoxelGrid):
            raise TypeError("Expected a voxel grid for the Warframe family")
        return voxel_scenarios(contents, name, grid)
    if not isinstance(grid, Grid):
        raise TypeError("Expected a 2D grid for DAO or SC1")
    return scenarios(contents, name, grid)


def main() -> None:
    args = arguments()
    if args.list_maps:
        list_maps(args.family)
        return

    if args.map is None:
        raise ValueError("A map name is required")
    map_path, scenario_path, grid = load_map(args.family, args.map)
    result = None
    title = f"{args.family.upper()} {map_path.name}"
    if args.list_scenarios or args.scenario is not None:
        rows = load_scenarios(args.family, map_path.name, scenario_path, grid)
        if args.list_scenarios:
            for case in rows:
                print(
                    f"{case.id}: start={case.start} goal={case.goal} "
                    f"reference={case.reference:g}"
                )
            return
        case = next((row for row in rows if row.id == args.scenario), None)
        if case is None:
            raise ValueError(f"Scenario {args.scenario} not found for {map_path.name}")
        result = a_star.plan(
            grid,
            case.start,
            case.goal,
            Config(timeout=args.timeout),
        )
        title += (
            f", scenario {case.id}: {result.status}, "
            f"path length {result.length:.2f}"
        )

    output = args.output
    if output is None:
        suffix = f"_scenario-{args.scenario}" if args.scenario is not None else ""
        output = ROOT / "results" / "a_star" / "visualizations" / (
            f"{args.family}_{map_path.stem}{suffix}.png"
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    figure = map_figure(grid, result, title)
    figure.savefig(output, dpi=150)
    plt.close(figure)
    print(output)


if __name__ == "__main__":
    main()
