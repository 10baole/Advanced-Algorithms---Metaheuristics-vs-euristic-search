#!/usr/bin/env python3
"""Evaluate Theta* on the selected maps and scenarios (DAO, SC1, Warframe).

Maps and scenarios are chosen with ``--maps`` and ``--scenarios`` (see
``benchmarks.selection``); ``--manifest`` reads the queries of a manifest
instead. Every finished scenario is checkpointed: rerunning the same command
continues where it stopped, and ``--fresh`` starts again.

Writes every table, figure and run metadata to ``results/theta/<selection>/``:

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
from tqdm import tqdm

from benchmarks import selection
from benchmarks import theta_study as study
from benchmarks.checkpoint import KEY, Checkpoint, has_runs, write_csv_atomic
from visualization.theta import gap, loglog, paths

STREAMS = {
    "raw.csv": KEY,
    "queries.csv": KEY,
    f"common/{study.KEY}_results.csv": ("family", "map_name", "scenario"),
}


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    selection.add_selection_arguments(parser)
    parser.add_argument("--repeats", type=int, choices=(1,), default=1)
    parser.add_argument("--timeout", type=float, default=120.0, help="cooperative budget per search, seconds")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--workers", type=int, default=study.default_workers(),
                        help="worker processes, one scenario per job (default: CPUs, at most 8)")
    args = parser.parse_args()
    selection.check_selection(parser, args)
    if args.workers < 1:
        parser.error("--workers must be positive")
    return args


def main() -> None:
    args = arguments()
    repeats = args.repeats
    out = args.output or selection.default_output("theta", args)
    (out / "common").mkdir(parents=True, exist_ok=True)
    print(out, flush=True)

    tasks = selection.selected_tasks(args)
    settings = selection.fingerprint(
        args,
        algorithm="theta",
        repeats=repeats,
        timeout=args.timeout,
        workers=args.workers,
        seed=args.seed,
    )
    checkpoint = Checkpoint(
        out,
        settings,
        STREAMS,
        fresh=args.fresh,
        complete=lambda parts: (
            has_runs(parts["raw.csv"], repeats, (study.LABEL,))
            and len(parts["queries.csv"]) == 1
            and len(parts[f"common/{study.KEY}_results.csv"]) == 1
        ),
    )
    if checkpoint.invalidated:
        print(f"{checkpoint.invalidated} incomplete queries will run again", flush=True)
    done = checkpoint.done()
    query_count = selection.query_count(tasks)
    finished = selection.done_count(tasks, done)
    print(
        f"{query_count} queries on {len(tasks)} maps, {args.workers} workers, "
        f"{finished} already done",
        flush=True,
    )
    started = datetime.now(UTC)

    with tqdm(
        total=query_count,
        initial=finished,
        desc="Theta* queries",
        unit="query",
    ) as bar:
        def on_query(rows: list[dict]) -> None:
            raw_batch = pd.DataFrame(rows)
            query_batch = study.per_query(raw_batch)
            checkpoint.save({
                "raw.csv": raw_batch,
                "queries.csv": query_batch,
                f"common/{study.KEY}_results.csv": study.common_rows(query_batch),
            })
            bar.update(len(query_batch))

        study.run(
            tasks,
            repeats,
            args.timeout,
            args.seed,
            args.workers,
            tqdm.write,
            on_query=on_query,
            skip=done,
        )
    selection.require_complete(tasks, checkpoint.done())
    raw = selection.sort_like(checkpoint.read("raw.csv"), tasks)
    queries = study.per_query(raw)
    if (queries["status"].eq("success") & ~queries["valid"]).any():
        raise SystemExit("Invalid path found; see queries.csv")

    tables = {"raw": raw, "queries": queries, "summary": study.summary(queries)}
    for name, frame in tables.items():
        write_csv_atomic(out / f"{name}.csv", frame)
    write_csv_atomic(out / "common" / f"{study.KEY}_results.csv", study.common_rows(queries))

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
        "selection": settings,
        "resumed_runs": checkpoint.resumed,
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
