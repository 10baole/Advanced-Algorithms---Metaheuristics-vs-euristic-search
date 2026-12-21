#!/usr/bin/env python3
"""Run one ACO variant on the shared DAO, SC1 and Warframe queries."""

import argparse
import json
import os
import platform
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from algorithms.aco.aco import VARIANTS
from benchmarks import aco_study as study
from benchmarks.evaluation import sha256
from benchmarks.jps_study import FAMILIES, MANIFEST, manifest_tasks
from common.types import Config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--families", nargs="+", choices=FAMILIES, default=FAMILIES)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--variant", choices=VARIANTS, default="aco")
    for flag, default in (
        ("ants", 20),
        ("rounds", 50),
        ("repeats", None),
        ("workers", 1),
        ("seed", 2026),
    ):
        parser.add_argument("--" + flag, type=int, default=default)
    args = parser.parse_args()
    if args.repeats is None:
        args.repeats = 1 if args.quick else 30
    if (
        min(args.workers, args.repeats, args.ants, args.rounds) < 1
        or args.rounds > 4096
    ):
        parser.error("Expected positive counts and at most 4096 rounds")
    if len(set(args.families)) != len(args.families):
        parser.error("Duplicate family")
    root = ROOT / "results" / "aco"
    if args.variant != "aco":
        root = root / args.variant
    out = args.output or root / ("quick" if args.quick else "full")
    tasks = manifest_tasks(
        args.manifest,
        families=tuple(args.families),
        n_maps=3 if args.quick else None,
        per_map=5 if args.quick else None,
    )
    if not tasks:
        parser.error("No queries selected")
    config = Config(
        timeout=args.timeout,
        seed=args.seed,
        ants=args.ants,
        rounds=args.rounds,
        aco_variant=args.variant,
    )
    started = datetime.now(UTC)
    raw, history, examples = study.run(tasks, config, args.repeats, args.workers)
    queries = study.per_query(raw)
    summary = study.summary(queries)
    (out / "common").mkdir(parents=True, exist_ok=True)
    for name, frame in (
        ("raw.csv", raw),
        ("queries.csv", queries),
        ("summary.csv", summary),
        ("cost_time.csv.gz", history),
        ("common/aco_results.csv", study.common_rows(queries)),
    ):
        frame.to_csv(out / name, index=False)
    meta = {
        "arguments": vars(args),
        "started_utc": started.isoformat(),
        "finished_utc": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpus": os.cpu_count(),
        "memory_bytes": psutil.virtual_memory().total,
        "manifest_sha256": sha256(args.manifest),
        "packages": {k: version(k) for k in ("pandas", "numpy", "scipy", "matplotlib")},
        "memory": "Separate base-seed Python peak plus requested native workspace bytes. Excludes compiler and input grid.",
    }
    (out / "metadata.json").write_text(json.dumps(meta, default=str, indent=2))
    from visualization.aco import plots

    # Only successful runs may carry their final incumbent into later rounds.
    keys = ["family", "map", "scenario", "seed"]
    completed = history.merge(raw.loc[raw.valid, keys], on=keys, validate="many_to_one")
    plots(out, queries, completed, examples)
    report = f"# ACO study ({args.variant})\n\n{args.repeats} runs per query starting at seed {args.seed}. Gap uses the grid optimum. Solved counts queries with at least one success. Success rate counts individual runs. See summary.csv for quartiles.\n\n"
    report += "|Family|Queries|Solved|Success rate|Median ms|Median gap %|\n|---|---:|---:|---:|---:|---:|\n"
    for r in summary.itertuples():
        report += f"|{r.family}|{r.queries}|{r.solved}|{r.success_rate:.2%}|{r.ms_median:.3f}|{r.gap_pct_median:.3f}|\n"
    (out / "report.md").write_text(report)
    print(report, out)


if __name__ == "__main__":
    main()
