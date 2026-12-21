"""Pair two ACO study folders by scenario and seed, then summarize across scenarios."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

KEY = ["family", "map", "scenario"]
EPS = 1e-6
SELECTION = ("families", "maps", "scenarios", "max_length_3d", "manifest_sha256")


def queries_of(metadata):
    """The settings that decide which queries a study ran.

    Studies written before query selection existed only record their manifest.
    """
    if "selection" not in metadata:
        return {"manifest_sha256": metadata["manifest_sha256"]}
    return {key: metadata["selection"][key] for key in SELECTION}


def read_runs(folder, metadata):
    runs = pd.read_csv(folder / "raw.csv")
    args = metadata["arguments"]
    expected = set(range(args["seed"], args["seed"] + args["repeats"]))
    if runs.empty or not runs.variant.eq(args["variant"]).all():
        raise ValueError(f"Missing runs or unexpected variant in {folder}")
    for query, group in runs.groupby(KEY):
        if set(group.seed) != expected or len(group) != len(expected):
            raise ValueError(f"Incomplete seed set for {query} in {folder}")
    return runs


def paired(base, repair):
    keys = [*KEY, "seed"]
    rows = base.merge(
        repair,
        on=keys,
        how="outer",
        validate="one_to_one",
        indicator=True,
        suffixes=("_base", "_repair"),
    )
    if not rows._merge.eq("both").all():
        raise ValueError("Unpaired scenarios or seeds")
    for col in ("start", "goal", "reference", "timeout", "ants", "rounds"):
        if not rows[col + "_base"].equals(rows[col + "_repair"]):
            raise ValueError(f"Mismatched {col}")
    rows["paired_success"] = rows.valid_base & rows.valid_repair
    for v in ("base", "repair"):
        length = rows["length_" + v].where(rows.paired_success)
        rows["gap_" + v] = 100 * (length / rows.reference_base.replace(0, np.nan) - 1)
        rows.loc[
            rows.paired_success & ((length - rows.reference_base).abs() <= EPS),
            "gap_" + v,
        ] = 0
        rows["gain_" + v] = rows["initial_length_" + v] - length
    rows["saved"] = rows.length_base.where(rows.paired_success) - rows.length_repair
    return rows.drop(columns="_merge")


def summarize(rows):
    columns = ["length", "gap", "ms", "initial_length", "gain", "peak_memory_bytes"]
    metrics = [c + "_" + v for c in columns for v in ("base", "repair")]
    rows = rows.copy()
    rows.loc[~rows.paired_success, ["length_base", "length_repair"]] = np.nan
    groups = rows.groupby(KEY, sort=False)
    q = groups[metrics].median()
    q["pairs"] = groups.paired_success.sum()
    q["runs"] = groups.size()
    q["saved"] = groups.saved.median()
    q["reduction_pct"] = 100 * q.saved / q.length_base.replace(0, np.nan)
    q["reference"] = groups.reference_base.first()
    summary = []
    for family, g in q.groupby(level=0, sort=False):
        d = g.saved.dropna().round(6)
        d[d.abs() <= EPS] = 0
        p_value = np.nan
        if len(d) and g.runs.min() >= 30:
            p_value = wilcoxon(d[d.ne(0)]).pvalue if d.ne(0).any() else 1.0
        entry = {
            "no_pairs": int(g.pairs.eq(0).sum()),
            "family": family,
            "shorter": int((d > 0).sum()),
            "tied": int((d == 0).sum()),
            "longer": int((d < 0).sum()),
            "wilcoxon_p": p_value,
        }
        for c in metrics + ["reduction_pct"]:
            entry[c] = g[c].median()
            entry[c + "_q1"] = g[c].quantile(0.25)
            entry[c + "_q3"] = g[c].quantile(0.75)
        summary.append(entry)
    table = pd.DataFrame(summary)
    ordered = table.wilcoxon_p.dropna().sort_values()
    table["holm_p"] = (ordered * np.arange(len(ordered), 0, -1)).cummax().clip(upper=1)
    return q, table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="Parent of base/ and repair/ study outputs"
    )
    out = parser.parse_args().folder
    dirs = [out / "base", out / "repair"]
    a, b = [json.loads((p / "metadata.json").read_text()) for p in dirs]
    if queries_of(a) != queries_of(b) or (
        a["arguments"]["variant"],
        b["arguments"]["variant"],
    ) != ("aco", "repair"):
        parser.error("Expected aco and repair on the same selected queries")
    rows = paired(read_runs(dirs[0], a), read_runs(dirs[1], b))
    q, table = summarize(rows)
    rows.to_csv(out / "paired.csv", index=False)
    q.to_csv(out / "queries.csv")
    table.to_csv(out / "summary.csv", index=False)
    lines = [
        "# ACO vs ACO Repair",
        "",
        f"{len(rows)} paired runs across {len(q)} queries. Valid runs: {rows.valid_base.sum()} baseline, {rows.valid_repair.sum()} repair. Lengths use jointly valid runs. Timings include failures.",
        "",
        "Medians across queries after aggregating seeds. W/T/L uses the median paired length difference per query. Two-sided Wilcoxon on those differences, Holm correction across families. No inference below 30 seeds per query or without jointly valid pairs.",
        "",
        "|Family|Gap % base → repair|Time ms base → repair|W/T/L|No valid pair|Adjusted p|",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in table.itertuples():
        adjusted = f"{r.holm_p:.4g}" if pd.notna(r.holm_p) else "N/A"
        lines.append(
            f"|{r.family}|{r.gap_base:.2f} → {r.gap_repair:.2f}|{r.ms_base:.2f} → {r.ms_repair:.2f}|{r.shorter}/{r.tied}/{r.longer}|{r.no_pairs}|{adjusted}|"
        )
    report = "\n".join(lines) + "\n"
    print(report)
    (out / "report.md").write_text(report, encoding="utf-8")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for ax, col, xlabel in zip(
        axes, ["gap", "ms"], ["Gap to grid optimum (%)", "Runtime (ms)"], strict=True
    ):
        for family, g in q.groupby(level=0):
            ax.scatter(g[col + "_base"], g[col + "_repair"], alpha=0.8, label=family)
        ax.set_xscale("symlog", linthresh=1)
        ax.set_yscale("symlog", linthresh=1)
        top = max(*ax.get_xlim(), *ax.get_ylim(), 1)
        ax.plot([0, top], [0, top], "--", color="grey")
        ax.set(
            xlim=(-0.05, top),
            ylim=(-0.05, top),
            xlabel="Baseline",
            ylabel="Repair",
            title=xlabel,
        )
        ax.legend()
    fig.suptitle("One point per query · below the diagonal favors Repair")
    fig.savefig(out / "comparison.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
