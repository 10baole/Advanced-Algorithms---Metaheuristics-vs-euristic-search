"""Shared log-log scaling plots for algorithm benchmark queries."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

ALGORITHM_COLORS = {"A*": "#e67e22", "JPS": "#1f6f8b"}


def loglog(
    queries: pd.DataFrame,
    algorithms: tuple[str, ...] = ("A*", "JPS"),
) -> Figure:
    """Plot runtime and expansions against reference path length by family."""
    families = list(dict.fromkeys(queries["family"]))
    if not families:
        raise ValueError("Cannot plot log-log scaling without query results")

    fig, axes = plt.subplots(
        len(families),
        2,
        figsize=(13, 4.2 * len(families)),
        layout="constrained",
        squeeze=False,
    )
    palette = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    for row, family in zip(axes, families):
        part = queries[queries["family"] == family]
        for ax, metric, label in (
            (row[0], "ms", "Runtime (ms)"),
            (row[1], "expanded", "Expanded nodes"),
        ):
            for index, algorithm in enumerate(algorithms):
                data = part[
                    (part["algorithm"] == algorithm)
                    & (part["reference"] > 0)
                    & (part[metric] > 0)
                ]
                if len(data) < 2:
                    continue
                slope, intercept = np.polyfit(
                    np.log(data["reference"]),
                    np.log(data[metric]),
                    1,
                )
                color = ALGORITHM_COLORS.get(
                    algorithm,
                    palette[index % len(palette)],
                )
                ax.scatter(
                    data["reference"],
                    data[metric],
                    s=14,
                    alpha=0.7,
                    color=color,
                    label=f"{algorithm} (slope {slope:.2f})",
                )
                xs = np.linspace(data["reference"].min(), data["reference"].max(), 50)
                ax.plot(xs, np.exp(intercept) * xs**slope, color=color, linewidth=1)
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.set_xlabel("Optimal path length")
            ax.set_ylabel(label)
            ax.set_title(family.upper())
            if ax.get_legend_handles_labels()[0]:
                ax.legend()
    return fig
