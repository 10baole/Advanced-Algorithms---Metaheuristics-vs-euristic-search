#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from visualization.plots import plot_algorithm_comparison


def main():
    parser = argparse.ArgumentParser(description="Generate comparison visualizations")
    parser.add_argument("--input", default="results/comparison/all_algorithms.csv")
    parser.add_argument("--output", default="results/comparison/plots")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    produced = plot_algorithm_comparison(root / args.input, root / args.output)
    for path in produced:
        print(path.relative_to(root))


if __name__ == "__main__":
    main()
