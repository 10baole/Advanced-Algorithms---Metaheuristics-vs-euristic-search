#!/usr/bin/env python3
"""Evaluate Theta* on the shared scenario manifest (DAO, SC1, Warframe).

Writes every table, figure and run metadata to ``results/theta/<full|quick>/``:

* ``raw.csv``: every timed repetition (``benchmarks.benchmark.measure`` columns
  plus ``family``, ``dimension``, ``peak_kib``);
* ``queries.csv``: one row per query (median runtime and IQR, ``gap_pct``
  against the scenario reference length);
* ``summary.csv``: success, timeouts and median [Q1, Q3] of the shared metrics
  per family;
* ``common/theta_results.csv`` in the shared ``benchmarks.metrics`` schema, for
  ``scripts/compare_results.py`` and the team report;
* ``paths.png``, ``gap.png``, ``loglog.png``, ``metadata.json`` and ``report.md``.

Run ``scripts/download_benchmarks.py`` (or unpack the DAO/SC1 archives into
``data/<family>-map`` and ``data/<family>-scen`` and Warframe into
``data/voxels/warframe``) first. ``--families dao sc1`` skips the 3D part.
"""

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

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import psutil

from benchmarks import theta_study as study
from visualization.theta import gap, loglog, paths


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="smoke run: 3 maps x 5 queries per family, 1 repetition")
    parser.add_argument("--repeats", type=int, default=None, help="timed repetitions per query (default 3)")
    parser.add_argument("--timeout", type=float, default=120.0, help="cooperative budget per search, seconds")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--workers", type=int, default=study.default_workers(),
                        help="worker processes, one map per job (default: CPUs, at most 8)")
    parser.add_argument("--families", nargs="+", choices=study.FAMILIES, default=list(study.FAMILIES))
    parser.add_argument("--manifest", type=Path, default=study.MANIFEST)
    parser.add_argument("--output", type=Path, default=None,
                        help="output folder (default results/theta/full or results/theta/quick)")
    return parser.parse_args()


def main() -> None:
    args = arguments()
    n_maps, per_map, repeats = (3, 5, 1) if args.quick else (None, None, 3)
    repeats = args.repeats or repeats
    out = args.output or ROOT / "results" / "theta" / ("quick" if args.quick else "full")
    (out / "common").mkdir(parents=True, exist_ok=True)
    print(out, flush=True)

    tasks = study.manifest_tasks(args.manifest, families=tuple(args.families), n_maps=n_maps, per_map=per_map)
    print(f"{sum(len(t.cases) for t in tasks)} queries on {len(tasks)} maps, {args.workers} workers", flush=True)
    started = datetime.now(UTC)
    raw = study.run(tasks, repeats, args.timeout, args.seed, args.workers, lambda line: print(" ", line, flush=True))
    queries = study.per_query(raw)
    if not queries["valid"].all():
        raise SystemExit("Invalid path found; see queries.csv")

    tables = {"raw": raw, "queries": queries, "summary": study.summary(queries)}
    for name, frame in tables.items():
        frame.to_csv(out / f"{name}.csv", index=False)
    study.common_rows(queries).to_csv(out / "common" / f"{study.KEY}_results.csv", index=False)

    example = None
    try:
        _, grid, rows = study.load("dao", "arena2.map")
    except FileNotFoundError:
        rows = []
    if rows:
        case = rows[len(rows) // 3]
        example = (grid, case.start, case.goal, f"DAO arena2.map, scenario {case.id}")
    for name, fig in {"paths": paths(example), "gap": gap(queries), "loglog": loglog(queries)}.items():
        fig.savefig(out / f"{name}.png", dpi=150)
        plt.close(fig)

    metadata = {
        "arguments": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "repeats": repeats,
        "workers": args.workers,
        "started_utc": started.isoformat(),
        "finished_utc": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpus": os.cpu_count(),
        "memory_gib": round(psutil.virtual_memory().total / 2**30, 1),
        "packages": {p: version(p) for p in ("numpy", "pandas", "scipy", "matplotlib")},
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (out / "report.md").write_text(study.report(tables, metadata), encoding="utf-8")

    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(f"\n== summary\n{tables['summary'].to_string(index=False)}")


if __name__ == "__main__":
    main()
