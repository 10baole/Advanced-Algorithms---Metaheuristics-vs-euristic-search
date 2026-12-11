"""Evaluate Theta* on MovingAI DAO and SC1 (2D) and Warframe (3D) maps.

Writes raw repetitions, per-query records, family summaries, the
small-instance optimality-gap study, figures and run metadata into a fresh
UTC-stamped folder under ``results/``. Run ``download_benchmarks.py`` first.
The study notebook runs the same ``evaluation.run_benchmark``.
"""

import argparse
import json
import os
import platform
import sys
from dataclasses import fields
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pandas as pd
import psutil

from benchmarks import evaluation as ev
from visualization.path_planning import benchmark_figures

ROOT = Path(__file__).resolve().parents[1]


def arguments() -> ev.Settings:
    """Parse command line options; defaults are the reported full run."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quick", action="store_true", help="smoke run")
    for item in fields(ev.Settings):
        if item.name == "gap_densities":
            continue
        parser.add_argument(
            "--" + item.name.replace("_", "-"),
            type=type(item.default),
        )
    args = vars(parser.parse_args())
    quick = args.pop("quick")
    changes = {k: v for k, v in args.items() if v is not None}
    return ev.Settings.quick(**changes) if quick else ev.Settings(**changes)


def main() -> None:
    """Run the benchmark and write all artefacts."""
    settings = arguments()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / "results" / f"benchmarks-{stamp}"
    out.mkdir(parents=True)
    print(out, flush=True)
    result = ev.run_benchmark(
        ROOT / "data",
        settings,
        lambda line: print(" ", line, flush=True),
    )
    result.save(out)
    for name, fig in benchmark_figures(result.queries, result.gaps).items():
        fig.savefig(out / f"{name}.png", dpi=150)
    (out / "metadata.json").write_text(
        json.dumps(
            {
                "arguments": settings.as_dict(),
                "python": sys.version,
                "platform": platform.platform(),
                "processor": platform.processor(),
                "cpus": os.cpu_count(),
                "memory_gib": round(
                    psutil.virtual_memory().total / 2**30,
                    1,
                ),
                "packages": {
                    p: version(p) for p in ("numpy", "pandas", "scipy")
                },
            },
            indent=2,
        ),
    )
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(result.summary.T.to_string())
        print(result.gap_summary.to_string(index=False))


if __name__ == "__main__":
    main()
