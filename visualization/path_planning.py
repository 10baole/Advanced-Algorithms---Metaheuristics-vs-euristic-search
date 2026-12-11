import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from common.grid import Grid
from common.search import SearchResult
from common.voxel import Point3, VoxelGrid


def route(grid: Grid, result: SearchResult) -> Figure:
    """Display a Theta* route and the obstacle cells near its waypoints."""
    fig, ax = plt.subplots(figsize=(6, 4), layout="constrained")
    ax.imshow(
        np.array([list(r) for r in grid.rows]) == "@",
        cmap="Greys",
        vmin=0,
        vmax=1,
        interpolation="nearest",
    )
    if result.path:
        xs, ys = zip(*result.path, strict=True)
        ax.plot(
            xs,
            ys,
            ".-",
            color="tab:orange",
            label=f"Theta*  {result.length:.2f}",
        )
        ax.scatter(xs[0], ys[0], color="green", label="Start", zorder=4)
        ax.scatter(xs[-1], ys[-1], color="red", label="Goal", zorder=4)
        ax.set_xlim(max(-0.5, min(xs) - 3), min(grid.width - 0.5, max(xs) + 3))
        ax.set_ylim(
            min(grid.height - 0.5, max(ys) + 3),
            max(-0.5, min(ys) - 3),
        )
        ax.legend()
    ax.set(xlabel="x (cells)", ylabel="y (cells)")
    return fig


# Categorical slots 1-3 of the validated reference palette; three series
# pass the all-pairs colour-vision checks needed for scatter plots.
FAMILY_COLORS = {"dao": "#257de0", "sc1": "#f47230", "warframe": "#00b894"}
FAMILY_LABELS = {
    "dao": "Dragon Age: Origins (2D)",
    "sc1": "StarCraft (2D)",
    "warframe": "Warframe voxels (3D)",
}
INK, MUTED = "#191919", "#666666"


def _style(ax: plt.Axes) -> None:
    ax.grid(color="#e5e5e5", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED)


def _scatter(
    queries: pd.DataFrame,
    x: str,
    y: str,
    xlabel: str,
    ylabel: str,
) -> Figure:
    fig, ax = plt.subplots(figsize=(6.5, 4.2), layout="constrained")
    for family, group in queries[queries["success"]].groupby("family"):
        ax.scatter(
            group[x],
            group[y],
            s=22,
            color=FAMILY_COLORS[family],
            edgecolor="white",
            linewidth=0.8,
            label=FAMILY_LABELS[family],
        )
    ax.set(xscale="log", yscale="log", xlabel=xlabel, ylabel=ylabel)
    _style(ax)
    ax.legend(frameon=False, labelcolor=INK)
    return fig


def benchmark_figures(
    queries: pd.DataFrame,
    gaps: pd.DataFrame,
) -> dict[str, Figure]:
    """Build the report figures from per-query and small-gap records."""
    figures = {}
    ok = queries[queries["success"]]
    families = [f for f in FAMILY_COLORS if f in set(ok["family"])]

    fig, ax = plt.subplots(figsize=(6.5, 3.6), layout="constrained")
    data = [
        100 * (ok.loc[ok.family == f, "ratio_astar"] - 1) for f in families
    ]
    box = ax.boxplot(
        data,
        orientation="horizontal",
        tick_labels=[FAMILY_LABELS[f] for f in families],
        patch_artist=True,
        widths=0.5,
        medianprops={"color": INK, "linewidth": 2},
        flierprops={"markersize": 3, "markeredgecolor": MUTED},
    )
    for patch, family in zip(box["boxes"], families, strict=True):
        patch.set(facecolor=FAMILY_COLORS[family], alpha=0.85, edgecolor=INK)
    ax.axvline(0, color=MUTED, linewidth=1, linestyle="--")
    ax.set_xlabel("Theta* length relative to optimal A* grid path (%)")
    _style(ax)
    figures["length-vs-astar"] = fig

    figures["runtime-scaling"] = _scatter(
        ok,
        "reference",
        "ms",
        "Optimal A* path length (cells)",
        "Theta* runtime, median of repeats (ms)",
    )
    figures["expansions"] = _scatter(
        ok,
        "reference",
        "expanded",
        "Optimal A* path length (cells)",
        "Theta* expanded nodes",
    )
    figures["memory"] = _scatter(
        ok,
        "generated",
        "peak_kib",
        "Theta* generated nodes",
        "Peak search memory (KiB, tracemalloc)",
    )

    fig, ax = plt.subplots(figsize=(6.5, 3.6), layout="constrained")
    sets = list(dict.fromkeys(gaps["set"]))
    box = ax.boxplot(
        [gaps.loc[gaps["set"] == s, "gap_exact_pct"] for s in sets],
        tick_labels=[
            s.replace("-", "\n").replace("pct", "% blocked") for s in sets
        ],
        patch_artist=True,
        widths=0.5,
        medianprops={"color": INK, "linewidth": 2},
        flierprops={"markersize": 3, "markeredgecolor": MUTED},
    )
    for patch in box["boxes"]:
        patch.set(facecolor="#d9d9d9", edgecolor=INK)
    ax.set_ylabel("Theta* gap to exact any-angle optimum (%)")
    _style(ax)
    figures["gap-small"] = fig
    return figures


def route3d(
    grid: VoxelGrid,
    paths: dict[str, tuple[Point3, ...]],
    colors: dict[str, str],
    dashed: frozenset[str] = frozenset(),
) -> Figure:
    """Draw blocked voxels and each named path in 3D, in the given order.

    Grids up to 200k cells show blocked voxels as translucent cubes; larger
    ones fall back to faint points.
    """
    fig = plt.figure(figsize=(7, 5.5), layout="constrained")
    ax = fig.add_subplot(projection="3d")
    w, h, d = grid.shape
    if w * h * d <= 200_000:
        filled = np.zeros((w, h, d), dtype=bool)
        for k in grid.blocked:
            filled[k % w, (k // w) % h, k // (w * h)] = True
        edges = np.indices((w + 1, h + 1, d + 1)) - 0.5
        ax.voxels(
            *edges,
            filled,
            facecolors="#9c9c9c22",
            edgecolors="#9c9c9c33",
            linewidth=0.3,
        )
    else:
        points = [(k % w, (k // w) % h, k // (w * h)) for k in grid.blocked]
        if points:
            ax.scatter(*zip(*points, strict=True), s=4, color="#9c9c9c")
    for label, path in paths.items():
        ax.plot(
            *zip(*path, strict=True),
            marker="o",
            markersize=3,
            linewidth=2.5,
            linestyle="--" if label in dashed else "-",
            color=colors[label],
            label=label,
        )
    first = next(iter(paths.values()))
    ax.scatter(*first[0], s=60, color=INK, label="Start")
    ax.scatter(*first[-1], s=90, color=INK, marker="*", label="Goal")
    ax.set(xlabel="x", ylabel="y", zlabel="z")
    ax.legend(frameon=False, loc="upper left")
    return fig
