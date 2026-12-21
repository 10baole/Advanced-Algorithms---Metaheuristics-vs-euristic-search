#!/usr/bin/env python3
"""Benchmark A* on the selected maps and scenarios of the dataset families.

Use --maps and --scenarios to sample the datasets (see benchmarks.selection).
Every finished scenario is checkpointed; rerunning the same command continues
where it stopped, and --fresh starts again.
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

from benchmarks import a_star_study as study
from benchmarks import selection
from benchmarks.checkpoint import KEY, Checkpoint, has_runs, write_csv_atomic
from visualization.scaling import loglog

STREAMS = {
    "raw.csv": KEY,
    "queries.csv": KEY,
    "common/a_star_results.csv": ("family", "map_name", "scenario"),
}


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    selection.add_selection_arguments(parser)
    parser.add_argument("--repeats", type=int, choices=(1,), default=1)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    selection.check_selection(parser, args)
    return args


def main() -> None:
    args = arguments()
    repeats = args.repeats
    out = args.output or selection.default_output("a_star", args)
    (out / "common").mkdir(parents=True, exist_ok=True)
    print(out, flush=True)

    tasks = selection.selected_tasks(args)
    settings = selection.fingerprint(
        args,
        algorithm="a_star",
        repeats=repeats,
        timeout=args.timeout,
        seed=args.seed,
    )
    checkpoint = Checkpoint(
        out,
        settings,
        STREAMS,
        fresh=args.fresh,
        complete=lambda parts: (
            has_runs(parts["raw.csv"], repeats, ("A*",))
            and len(parts["queries.csv"]) == 1
            and len(parts["common/a_star_results.csv"]) == 1
        ),
    )
    if checkpoint.invalidated:
        print(f"{checkpoint.invalidated} incomplete scenarios will run again", flush=True)
    done = checkpoint.done()
    query_count = selection.query_count(tasks)
    finished = selection.done_count(tasks, done)
    print(
        f"{query_count} scenarios on {len(tasks)} maps "
        f"({', '.join(args.families)}), {finished} already done",
        flush=True,
    )
    started = datetime.now(UTC)

    with tqdm(
        total=query_count,
        initial=finished,
        desc="A* scenarios",
        unit="scenario",
    ) as bar:
        def on_query(rows: list[dict[str, object]]) -> None:
            raw_batch = pd.DataFrame(rows)
            query_batch = study.per_query(raw_batch)
            checkpoint.save({
                "raw.csv": raw_batch,
                "queries.csv": query_batch,
                "common/a_star_results.csv": study.common_rows(query_batch),
            })
            bar.update(len(query_batch))

        study.run(
            tasks,
            repeats,
            args.timeout,
            args.seed,
            tqdm.write,
            on_query=on_query,
            skip=done,
        )
    selection.require_complete(tasks, checkpoint.done())
    raw = selection.sort_like(checkpoint.read("raw.csv"), tasks)
    queries = study.per_query(raw)

    tables = {
        "raw": raw,
        "queries": queries,
        "summary": study.summary(queries),
        "scaling": study.scaling(queries),
    }
    for name, frame in tables.items():
        write_csv_atomic(out / f"{name}.csv", frame)
    figure = loglog(queries, algorithms=("A*",))
    figure.savefig(out / "loglog.png", dpi=150)
    plt.close(figure)
    write_csv_atomic(
        out / "common" / "a_star_results.csv",
        study.common_rows(queries),
    )

    metadata = {
        "arguments": {
            key: str(value) if isinstance(value, Path) else value
            for key, value in vars(args).items()
        },
        "repeats": repeats,
        "selection": settings,
        "resumed_runs": checkpoint.resumed,
        "started_utc": started.isoformat(),
        "finished_utc": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpus": os.cpu_count(),
        "memory_gib": round(psutil.virtual_memory().total / 2**30, 1),
        "packages": {
            package: version(package)
            for package in ("numpy", "pandas", "scipy")
        },
    }
    (out / "metadata.json").write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )
    (out / "report.md").write_text(
        study.report(tables, metadata),
        encoding="utf-8",
    )

    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(f"\n== summary\n{tables['summary'].to_string(index=False)}")


if __name__ == "__main__":
    main()
