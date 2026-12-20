#!/usr/bin/env python3
"""Benchmark A* on complete selected dataset families; defaults to all datasets."""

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
from visualization.scaling import loglog


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="smoke run: 3 maps x 5 queries per family, 1 repetition",
    )
    parser.add_argument("--repeats", type=int, default=None)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument(
        "--families",
        nargs="+",
        choices=study.FAMILIES,
        default=list(study.FAMILIES),
        help="dataset families to include (default: DAO, SC1, and Warframe)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="output folder (default results/a_star/full or quick)",
    )
    return parser.parse_args()


def main() -> None:
    args = arguments()
    n_maps, per_map, repeats = (
        (3, 5, 1) if args.quick else (None, None, 3)
    )
    repeats = args.repeats or repeats
    out = args.output or ROOT / "results" / "a_star" / (
        "quick" if args.quick else "full"
    )
    (out / "common").mkdir(parents=True, exist_ok=True)
    print(out, flush=True)

    tasks = study.dataset_tasks(
        families=tuple(args.families),
        n_maps=n_maps,
        per_map=per_map,
    )
    query_count = sum(len(task.cases) for task in tasks)
    print(
        f"{query_count} scenarios on {len(tasks)} maps "
        f"({', '.join(args.families)})",
        flush=True,
    )
    started = datetime.now(UTC)
    raw_path = out / "raw.csv"
    queries_path = out / "queries.csv"
    common_path = out / "common" / "a_star_results.csv"
    written = False

    with (
        raw_path.open("w", newline="", encoding="utf-8") as raw_file,
        queries_path.open("w", newline="", encoding="utf-8") as queries_file,
        common_path.open("w", newline="", encoding="utf-8") as common_file,
        tqdm(total=query_count, desc="A* scenarios", unit="scenario") as bar,
    ):
        def checkpoint(rows: list[dict[str, object]]) -> None:
            nonlocal written
            if not rows:
                return
            raw_batch = pd.DataFrame(rows)
            query_batch = study.per_query(raw_batch)
            common_batch = study.common_rows(query_batch)
            raw_batch.to_csv(raw_file, index=False, header=not written)
            query_batch.to_csv(queries_file, index=False, header=not written)
            common_batch.to_csv(common_file, index=False, header=not written)
            raw_file.flush()
            queries_file.flush()
            common_file.flush()
            written = True
            bar.update(len(query_batch))

        raw = study.run(
            tasks,
            repeats,
            args.timeout,
            args.seed,
            tqdm.write,
            on_query=checkpoint,
        )
    queries = study.per_query(raw)

    tables = {
        "raw": raw,
        "queries": queries,
        "summary": study.summary(queries),
        "scaling": study.scaling(queries),
    }
    for name, frame in tables.items():
        frame.to_csv(out / f"{name}.csv", index=False)
    figure = loglog(queries, algorithms=("A*",))
    figure.savefig(out / "loglog.png", dpi=150)
    plt.close(figure)
    study.common_rows(queries).to_csv(
        out / "common" / "a_star_results.csv",
        index=False,
    )

    metadata = {
        "arguments": {
            key: str(value) if isinstance(value, Path) else value
            for key, value in vars(args).items()
        },
        "repeats": repeats,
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
