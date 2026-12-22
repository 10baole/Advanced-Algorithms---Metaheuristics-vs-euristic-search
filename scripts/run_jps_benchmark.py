#!/usr/bin/env python3
"""Run the JPS study: JPS vs the team A* on the selected maps and scenarios (DAO, SC1, Warframe).

Maps and scenarios are chosen with ``--maps`` and ``--scenarios`` (see
``benchmarks.selection``); ``--manifest`` reads the queries of a manifest
instead. Every finished query and every sweep is checkpointed: rerunning the
same command continues where it stopped, and ``--fresh`` starts again.

Writes every table, figure and run metadata to ``results/jps/<selection>/``:

* ``raw.csv``: every timed repetition (``benchmarks.benchmark.measure`` columns
  plus ``family``, ``dimension``, ``peak_kib``);
* ``queries.csv``: one row per algorithm and query (median runtime);
* ``summary.csv``, ``ratios.csv``, ``wilcoxon.csv``;
* ``ablation-length.csv``, ``ablation-jump-cost.csv``, ``weight-sweep.csv``,
  ``weight-summary.csv``, ``jump-limit-holdout(-summary).csv``, ``jump-limit-sweep.csv``, ``jump-limit-summary.csv`` (3D),
  ``scaling.csv``, ``profile.txt``;
* ``common/jps_results.csv`` and ``common/a_star_results.csv`` in the shared
  ``benchmarks.metrics`` schema;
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
from tqdm import tqdm

from benchmarks import jps_study as study
from benchmarks import selection
from benchmarks.checkpoint import KEY, Checkpoint, has_runs, write_csv_atomic
from visualization.jps import illustration, loglog

STREAMS = {
    "raw.csv": KEY,
    "queries.csv": KEY,
    **{
        f"common/{key}_results.csv": ("family", "map_name", "scenario")
        for key in study.PLANNERS
    },
}
PHASES = ("weight-sweep.csv", "jump-limit-holdout.csv", "jump-limit-sweep.csv", "profile.txt")


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    selection.add_selection_arguments(parser)
    parser.add_argument("--repeats", type=int, choices=(1,), default=1)
    parser.add_argument("--timeout", type=float, default=120.0, help="cooperative budget per search, seconds")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--weights", type=float, nargs="+", default=[1.0, 1.05, 1.1, 1.2, 1.5, 2.0])
    parser.add_argument("--limits", type=int, nargs="+", default=[1, 2, 3, 4, 8, 16],
                        help="jump-length bounds for the 3D ablation")
    args = parser.parse_args()
    selection.check_selection(parser, args)
    return args


def main() -> None:
    args = arguments()
    repeats = args.repeats
    out = args.output or selection.default_output("jps", args)
    (out / "common").mkdir(parents=True, exist_ok=True)
    print(out, flush=True)

    tasks = selection.selected_tasks(args)
    settings = selection.fingerprint(
        args,
        algorithm="jps",
        repeats=repeats,
        timeout=args.timeout,
        seed=args.seed,
        weights=args.weights,
        limits=args.limits,
    )
    checkpoint = Checkpoint(
        out,
        settings,
        STREAMS,
        PHASES,
        fresh=args.fresh,
        complete=lambda parts: (
            has_runs(parts["raw.csv"], repeats, study.PLANNERS.values())
            and len(parts["queries.csv"]) == len(study.PLANNERS)
            and all(len(parts[f"common/{key}_results.csv"]) == 1 for key in study.PLANNERS)
        ),
    )
    if checkpoint.invalidated:
        print(f"{checkpoint.invalidated} incomplete queries will run again", flush=True)
    done = checkpoint.done()
    query_count = selection.query_count(tasks)
    finished = selection.done_count(tasks, done)
    print(f"{query_count} queries on {len(tasks)} maps, {finished} already done", flush=True)
    started = datetime.now(UTC)

    with tqdm(
        total=query_count,
        initial=finished,
        desc="JPS + A* queries",
        unit="query",
    ) as bar:
        def on_query(rows: list[dict[str, object]]) -> None:
            raw_batch = pd.DataFrame(rows)
            query_batch = study.per_query(raw_batch)
            checkpoint.save({
                "raw.csv": raw_batch,
                "queries.csv": query_batch,
                **{
                    f"common/{key}_results.csv": frame
                    for key, frame in study.common_rows(query_batch).items()
                },
            })
            bar.update(1)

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
    if (queries["status"].eq("success") & ~queries["valid"]).any():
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
    sweep = checkpoint.phase(
        "weight-sweep.csv",
        lambda: study.weight_sweep(tasks, tuple(args.weights), args.timeout),
    )
    tables["weight-sweep"] = sweep
    tables["weight-summary"] = study.weight_summary(sweep)
    if any(task.family == "warframe" for task in tasks):
        print("jump-limit sweep (3D, held-out tuning queries) ...", flush=True)
        held = study.holdout_tasks(tasks, per_map=args.scenarios or 10, seed=args.seed + 1)
        tuning = checkpoint.phase(
            "jump-limit-holdout.csv",
            lambda: study.jump_limit_sweep(held, tuple(args.limits), args.timeout),
        )
        tables["jump-limit-holdout"] = tuning
        tables["jump-limit-holdout-summary"] = study.jump_limit_summary(tuning)
        print("jump-limit sweep (3D, reported queries) ...", flush=True)
        limits = checkpoint.phase(
            "jump-limit-sweep.csv",
            lambda: study.jump_limit_sweep(tasks, tuple(args.limits), args.timeout),
        )
        tables["jump-limit-sweep"] = limits
        tables["jump-limit-summary"] = study.jump_limit_summary(limits)
    for name, frame in tables.items():
        write_csv_atomic(out / f"{name}.csv", frame)
    for key, frame in study.common_rows(queries).items():
        write_csv_atomic(out / "common" / f"{key}_results.csv", frame)
    profile = checkpoint.text_phase(
        "profile.txt",
        lambda: "\n".join(
            study.profile_longest(tasks, family)
            for family in ("sc1", "warframe")
            if any(task.family == family for task in tasks)
        ),
    )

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
        "selection": settings,
        "resumed_runs": checkpoint.resumed,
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
