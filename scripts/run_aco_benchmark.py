#!/usr/bin/env python3
"""Run one ACO variant on the selected DAO, SC1 and Warframe queries.

Maps and scenarios are chosen with --maps and --scenarios (see
benchmarks.selection); --manifest reads the queries of a manifest instead.
Every finished scenario is checkpointed with all its seeds: rerunning the same
command checks the saved scenarios, runs again any with a missing seed or
history, continues where it stopped, and --fresh starts again.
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

import pandas as pd
import psutil
from tqdm import tqdm

from algorithms.aco.aco import VARIANTS
from benchmarks import aco_study as study
from benchmarks import selection
from benchmarks.checkpoint import (
    KEY,
    Checkpoint,
    has_runs,
    write_atomic,
    write_csv_atomic,
)
from common.types import Config

MIN_STUDY_SEEDS = 50
HISTORY = "cost_time.partial.csv"
EXAMPLES = "examples.json"
STREAMS = {
    "raw.csv": KEY,
    "queries.csv": KEY,
    "common/aco_results.csv": ("family", "map_name", "scenario"),
    HISTORY: KEY,
}


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    selection.add_selection_arguments(parser)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--variant", choices=VARIANTS, default="aco")
    parser.add_argument(
        "--repeats",
        type=int,
        metavar="N",
        help=(
            f"seeds per scenario (default and minimum {MIN_STUDY_SEEDS}, "
            "use 100 for an extended study, --quick defaults to 1 for smoke tests)"
        ),
    )
    for flag, default in (
        ("ants", 20),
        ("rounds", 50),
        ("workers", 1),
        ("seed", 2026),
    ):
        parser.add_argument("--" + flag, type=int, default=default)
    args = parser.parse_args()
    selection.check_selection(parser, args)
    if args.repeats is None:
        args.repeats = 1 if args.quick else MIN_STUDY_SEEDS
    if not args.quick and args.repeats < MIN_STUDY_SEEDS:
        parser.error(f"--repeats must be at least {MIN_STUDY_SEEDS} outside --quick")
    if (
        min(args.workers, args.repeats, args.ants, args.rounds) < 1
        or args.rounds > 4096
    ):
        parser.error("Expected positive counts and at most 4096 rounds")
    return args


def complete(parts: dict[str, pd.DataFrame], repeats: int, seed: int) -> bool:
    """One scenario has every seed once, its summary rows and its histories."""
    raw = parts["raw.csv"]
    seeds = sorted(raw["seed"])
    valid = set(raw.loc[raw["valid"].astype(bool), "seed"])
    return (
        has_runs(raw, repeats, ("ACO",))
        and seeds == list(range(seed, seed + repeats))
        and len(parts["queries.csv"]) == 1
        and len(parts["common/aco_results.csv"]) == 1
        # A missing history file reads back as a frame without columns.
        and valid <= set(parts[HISTORY].get("seed", ()))
    )


def load_examples(out: Path) -> dict[str, list]:
    path = out / EXAMPLES
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> None:
    args = arguments()
    algorithm = "aco" if args.variant == "aco" else f"aco/{args.variant}"
    out = args.output or selection.default_output(algorithm, args)
    (out / "common").mkdir(parents=True, exist_ok=True)
    print(out, flush=True)

    tasks = selection.selected_tasks(args)
    settings = selection.fingerprint(
        args,
        algorithm="aco",
        repeats=args.repeats,
        timeout=args.timeout,
        workers=args.workers,
        seed=args.seed,
        variant=args.variant,
        ants=args.ants,
        rounds=args.rounds,
    )
    # A finished run keeps only the compressed history. Restore it before the
    # checkpoint checks that every valid seed still has its history.
    gzipped = out / "cost_time.csv.gz"
    if not args.fresh and not (out / HISTORY).exists() and gzipped.exists():
        write_csv_atomic(out / HISTORY, pd.read_csv(gzipped))
    checkpoint = Checkpoint(
        out,
        settings,
        STREAMS,
        sparse=(HISTORY,),
        extras=(EXAMPLES, "cost_time.csv.gz"),
        fresh=args.fresh,
        complete=lambda parts: complete(parts, args.repeats, args.seed),
    )
    if checkpoint.invalidated:
        print(f"{checkpoint.invalidated} incomplete scenarios will run again", flush=True)
    done = checkpoint.done()
    examples = load_examples(out)
    query_count = selection.query_count(tasks)
    finished = selection.done_count(tasks, done)
    print(
        f"{query_count} queries on {len(tasks)} maps, {args.repeats} seeds each, "
        f"{args.workers} workers, {finished} already done",
        flush=True,
    )
    config = Config(
        timeout=args.timeout,
        seed=args.seed,
        ants=args.ants,
        rounds=args.rounds,
        aco_variant=args.variant,
    )
    started = datetime.now(UTC)

    with tqdm(
        total=query_count,
        initial=finished,
        desc=f"ACO ({args.variant}) queries",
        unit="query",
    ) as bar:
        def on_query(rows: list[dict], points: list[tuple], example) -> None:
            raw_batch = pd.DataFrame(rows)
            query_batch = study.per_query(raw_batch)
            if example and example[0] not in examples:
                examples[example[0]] = example
                write_atomic(out / EXAMPLES, json.dumps(examples))
            checkpoint.save({
                "raw.csv": raw_batch,
                "queries.csv": query_batch,
                "common/aco_results.csv": study.common_rows(query_batch),
                HISTORY: pd.DataFrame(points, columns=study.HISTORY_COLUMNS),
            })
            bar.update(len(query_batch))

        study.run(
            tasks,
            config,
            args.repeats,
            args.workers,
            on_query=on_query,
            skip=done,
            progress=tqdm.write,
        )
    selection.require_complete(tasks, checkpoint.done())
    raw = selection.sort_like(checkpoint.read("raw.csv"), tasks)
    history = selection.sort_like(checkpoint.read(HISTORY), tasks)
    if history.empty:
        history = pd.DataFrame(columns=study.HISTORY_COLUMNS)
    queries = study.per_query(raw)
    summary = study.summary(queries)
    for name, frame in (
        ("raw.csv", raw),
        ("queries.csv", queries),
        ("summary.csv", summary),
        ("cost_time.csv.gz", history),
        ("common/aco_results.csv", study.common_rows(queries)),
    ):
        write_csv_atomic(out / name, frame)
    (out / HISTORY).unlink(missing_ok=True)
    meta = {
        "arguments": vars(args),
        "selection": settings,
        "resumed_runs": checkpoint.resumed,
        "started_utc": started.isoformat(),
        "finished_utc": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "cpus": os.cpu_count(),
        "memory_bytes": psutil.virtual_memory().total,
        "manifest_sha256": settings["manifest_sha256"],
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
