#!/usr/bin/env python3
import argparse
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Run all four algorithms")
    parser.add_argument("--map", dest="map_path", default=None)
    parser.add_argument("--scenario", dest="scenario_path", default=None)
    parser.add_argument("--scenario-index", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--output", default="results/comparison")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    for name in ("a_star", "aco", "jps", "theta"):
        command = [sys.executable, "scripts/run_algorithm.py", name,
                   "--timeout", str(args.timeout), "--output", args.output]
        if args.map_path:
            command += ["--map", args.map_path]
        if args.scenario_path:
            command += ["--scenario", args.scenario_path]
        command += ["--scenario-index", str(args.scenario_index)]
        print("Running", name)
        subprocess.run(command, cwd=root, check=True)


if __name__ == "__main__":
    main()
