"""Figures for the Theta* evaluation: example paths, optimality gap and scaling."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure

from algorithms.theta import theta_star as theta
from benchmarks.exact import grid_optimum
from common.grid import Grid, Point

# Two offset walls: an any-angle path cuts straight past the wall ends.
ILLUSTRATION = (
    ("..............", "..............", "....@.........", "....@.....@...",
     "....@.....@...", "....@.....@...", "..........@...", ".............."),
    (1, 6),
    (12, 1),
)
COLOR = "#1f6f8b"
FAMILY_COLORS = {"dao": "#1f6f8b", "sc1": "#c0392b", "warframe": "#27ae60"}


def draw_path(ax: plt.Axes, grid: Grid, start: Point, goal: Point, title: str, pad: int | None = None) -> None:
    """Draw the Theta* path; with ``pad``, crop the view to the path plus ``pad`` cells."""
    result = theta.plan(grid, start, goal)
    reference = grid_optimum(grid, start, goal)
    blocked = [[0 if grid.free(x, y) else 1 for x in range(grid.width)] for y in range(grid.height)]
    ax.imshow(blocked, cmap=ListedColormap(["#f4f6f7", "#2e3a40"]), interpolation="nearest")
    xs, ys = zip(*result.path, strict=True)
    ax.plot(xs, ys, color=COLOR, linewidth=2.2, label=f"Theta*: length {result.length:.2f}, {len(xs)} waypoints")
    ax.scatter(xs, ys, s=28, color=COLOR, zorder=3)
    ax.scatter(*start, s=80, marker="o", color="black", zorder=4)
    ax.scatter(*goal, s=110, marker="*", color="black", zorder=4)
    if pad is not None:
        side = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 + pad
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        ax.set_xlim(cx - side, cx + side)
        ax.set_ylim(cy + side, cy - side)
    ax.set_title(f"{title}\nOptimality gap {100 * (result.length / reference - 1):+.1f}% "
                 f"vs the optimal grid length {reference:.2f}")
    ax.legend(fontsize=7, loc="best", framealpha=0.9)
    ax.set_xticks([])
    ax.set_yticks([])


def paths(example: tuple[Grid, Point, Point, str] | None = None) -> Figure:
    """Illustration grid, plus an optional benchmark query (grid, start, goal, title)."""
    panels = 2 if example else 1
    fig, axes = plt.subplots(1, panels, figsize=(6.5 * panels, 5), layout="constrained", squeeze=False)
    rows, start, goal = ILLUSTRATION
    draw_path(axes[0][0], Grid(rows), start, goal, "Illustration grid")
    if example:
        grid, s, g, title = example
        draw_path(axes[0][1], grid, s, g, title, pad=4)
    return fig


def gap(queries: pd.DataFrame) -> Figure:
    """Optimality gap against the scenario reference length, per family."""
    fig, ax = plt.subplots(figsize=(7, 4.5), layout="constrained")
    solved = queries[queries["status"] == "success"]
    for family, g in solved.groupby("family", sort=False):
        ax.scatter(g["reference"], g["gap_pct"], s=14, alpha=0.7, color=FAMILY_COLORS.get(family),
                   label=f"{family.upper()} (mean {g['gap_pct'].mean():.2f}%)")
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xscale("log")
    ax.set_xlabel("Reference length (optimal grid path, .scen)")
    ax.set_ylabel("Optimality gap (%)")
    ax.set_title("Theta* gap to the reference length (negative = shorter than any grid path)")
    ax.legend(fontsize=8)
    return fig


def loglog(queries: pd.DataFrame) -> Figure:
    """Runtime, expansions and peak memory against reference length, one row per family."""
    families = list(dict.fromkeys(queries["family"]))
    metrics = [("ms", "Runtime (ms)"), ("expanded", "Expanded nodes"), ("peak_kib", "Peak search memory (KiB)")]
    fig, axes = plt.subplots(len(families), len(metrics), figsize=(18, 4.2 * len(families)),
                             layout="constrained", squeeze=False)
    solved = queries[queries["status"] == "success"]
    for row, family in zip(axes, families, strict=True):
        part = solved[solved["family"] == family]
        for ax, (metric, label) in zip(row, metrics, strict=True):
            d = part[(part["reference"] > 0) & (part[metric] > 0)]
            if len(d) >= 2:
                slope, icpt = np.polyfit(np.log(d["reference"]), np.log(d[metric]), 1)
                ax.scatter(d["reference"], d[metric], s=14, alpha=0.7, color=COLOR, label=f"slope {slope:.2f}")
                xs = np.linspace(d["reference"].min(), d["reference"].max(), 50)
                ax.plot(xs, np.exp(icpt) * xs ** slope, color=COLOR, linewidth=1)
                ax.legend()
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.set_xlabel("Reference length (.scen)")
            ax.set_ylabel(label)
            ax.set_title(family.upper())
    return fig
