#!/usr/bin/env python3
"""Combine algorithm CSVs and create summary."""

import argparse
from pathlib import Path

import pandas as pd


def main():
    parser = argparse.ArgumentParser(description="Combine algorithm CSVs and create summary")
    parser.add_argument("--input", default="results/comparison")
    parser.add_argument("--output", default="results/comparison")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    input_dir = root / args.input
    output_dir = root / args.output
    output_dir.mkdir(parents=True, exist_ok=True)

    frames = [pd.read_csv(path) for path in sorted(input_dir.rglob("*.csv")) if path.name != "all_algorithms.csv" and path.name != "summary.csv"]
    if not frames:
        print("No result CSV files found")
        return

    combined = pd.concat(frames, ignore_index=True)
    combined_path = output_dir / "all_algorithms.csv"
    combined.to_csv(combined_path, index=False)

    summary = combined.groupby("algorithm").agg(
        queries=("algorithm", "size"),
        success=("status", lambda values: int((values == "success").sum())),
        mean_length=("length", "mean"),
        mean_gap_percent=("optimality_gap_percent", "mean"),
        median_runtime_ms=("runtime_ms", "median"),
        mean_expanded=("expanded", "mean"),
        mean_evaluations=("evaluations", "mean"),
        mean_peak_memory_bytes=("peak_memory_bytes", "mean"),
    ).reset_index()
    summary_path = output_dir / "summary.csv"
    summary.to_csv(summary_path, index=False)
    print(combined_path)
    print(summary_path)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
