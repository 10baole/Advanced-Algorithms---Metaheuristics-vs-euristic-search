#!/usr/bin/env python3
"""Run the JPS study: JPS vs the team A* on the shared scenario manifest (DAO, SC1, Warframe).

Writes every table, figure and run metadata to ``results/jps/<full|quick>/``:

* ``raw.csv``: every timed repetition (``benchmarks.benchmark.measure`` columns
  plus ``family``, ``dimension``, ``peak_kib``);
* ``queries.csv``: one row per algorithm and query (median runtime);
* ``summary.csv``, ``ratios.csv``, ``wilcoxon.csv``;
* ``ablation-length.csv``, ``ablation-jump-cost.csv``, ``weight-sweep.csv``,
  ``weight-summary.csv``, ``jump-limit-holdout(-summary).csv``, ``jump-limit-sweep.csv``, ``jump-limit-summary.csv`` (3D),
  ``scaling.csv``, ``profile.txt``;
* ``common/jps_results.csv`` and ``common/a_star_results.csv`` in the shared
  ``benchmarks.metrics`` schema, for ``scripts/compare_results.py``;
* ``illustration.png``, ``loglog.png``, ``metadata.json`` and ``report.md``.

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

from benchmarks import jps_study as study
from visualization.jps import illustration, loglog


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true",
                        help="smoke run: 3 maps x 5 queries per family, 1 repetition")
    parser.add_argument("--repeats", type=int, default=None, help="timed repetitions per query (default 3)")
    parser.add_argument("--timeout", type=float, default=120.0, help="cooperative budget per search, seconds")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--weights", type=float, nargs="+", default=[1.0, 1.05, 1.1, 1.2, 1.5, 2.0])
    parser.add_argument("--limits", type=int, nargs="+", default=[1, 2, 3, 4, 8, 16],
                        help="jump-length bounds for the 3D ablation")
    parser.add_argument("--families", nargs="+", choices=study.FAMILIES, default=list(study.FAMILIES))
    parser.add_argument("--manifest", type=Path, default=study.MANIFEST)
    parser.add_argument("--output", type=Path, default=None,
                        help="output folder (default results/jps/full or results/jps/quick)")
    return parser.parse_args()


def main() -> None:
    args = arguments()
    n_maps, per_map, repeats = (3, 5, 1) if args.quick else (None, None, 3)
    repeats = args.repeats or repeats
    out = args.output or ROOT / "results" / "jps" / ("quick" if args.quick else "full")
    (out / "common").mkdir(parents=True, exist_ok=True)
    print(out, flush=True)

    tasks = study.manifest_tasks(args.manifest, families=tuple(args.families), n_maps=n_maps, per_map=per_map)
    print(f"{sum(len(t.cases) for t in tasks)} queries on {len(tasks)} maps", flush=True)
    started = datetime.now(UTC)
    raw = study.run(tasks, repeats, args.timeout, args.seed, lambda line: print(" ", line, flush=True))
    queries = study.per_query(raw)
    if not queries["valid"].all():
        raise SystemExit("Invalid path found; see queries.csv")
    pairs = study.paired(queries)

    tables = {
        "raw": raw,
        "queries": queries,
        "summary": study.summary(queries),
        "ratios": study.ratios(pairs),
        "wilcoxon": study.wilcoxon(pairs),
        "ablation-length": study.ablation_length(pairs),
        "ablation-jump-cost": study.ablation_jump_cost(pairs),
        "scaling": study.scaling(queries),
    }
    print("weight sweep ...", flush=True)
    sweep = study.weight_sweep(tasks, tuple(args.weights), args.timeout)
    tables["weight-sweep"] = sweep
    tables["weight-summary"] = study.weight_summary(sweep)
    if "warframe" in args.families:
        print("jump-limit sweep (3D, held-out tuning queries) ...", flush=True)
        held = study.holdout_tasks(tasks, per_map=per_map or 10, seed=args.seed + 1)
        tuning = study.jump_limit_sweep(held, tuple(args.limits), args.timeout)
        tables["jump-limit-holdout"] = tuning
        tables["jump-limit-holdout-summary"] = study.jump_limit_summary(tuning)
        print("jump-limit sweep (3D, reported queries) ...", flush=True)
        limits = study.jump_limit_sweep(tasks, tuple(args.limits), args.timeout)
        tables["jump-limit-sweep"] = limits
        tables["jump-limit-summary"] = study.jump_limit_summary(limits)
    for name, frame in tables.items():
        frame.to_csv(out / f"{name}.csv", index=False)
    for key, frame in study.common_rows(queries).items():
        frame.to_csv(out / "common" / f"{key}_results.csv", index=False)
    profile = "\n".join(study.profile_longest(tasks, f) for f in ("sc1", "warframe") if f in args.families)
    (out / "profile.txt").write_text(profile, encoding="utf-8")

    example = None
    try:
        _, grid, rows = study.load_2d("dao", "arena2.map")
    except FileNotFoundError:
        rows = []
    if rows:
        case = max(rows, key=lambda s: s.reference)
        example = (grid, case.start, case.goal, f"DAO arena2.map, scenario {case.id} (optimal {case.reference:.1f})")
    for name, fig in {"illustration": illustration(example), "loglog": loglog(queries)}.items():
        fig.savefig(out / f"{name}.png", dpi=150)
        plt.close(fig)

    metadata = {
        "arguments": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "repeats": repeats,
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
    (out / "report.md").write_text(study.report(tables, profile, metadata), encoding="utf-8")

    with pd.option_context("display.width", 250, "display.max_columns", 30):
        for name in ("summary", "ratios", "wilcoxon", "weight-summary", "jump-limit-holdout-summary", "jump-limit-summary"):
            if name in tables:
                print(f"\n== {name}\n{tables[name].to_string(index=False)}")


if __name__ == "__main__":
    main()
