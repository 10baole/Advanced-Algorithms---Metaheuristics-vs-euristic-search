"""Figures for the JPS study: search footprint and log-log scaling."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure

from algorithms.jps import jps
from common.grid import Grid, Point

# Illustration grid from the team report: a straight jump needs the
# perpendicular forced neighbour, otherwise JPS returns 13.49 instead of 12.07.
ILLUSTRATION = (
    ("............", ".....@......", ".....@......", ".....@..@...",
     ".....@..@...", ".....@......", ".....@......", "............"),
    (1, 4),
    (10, 2),
)
ALGO_COLORS = {"A*": "#e67e22", "JPS": "#1f6f8b"}


def _astar_closed(grid: Grid, start: Point, goal: Point) -> tuple[set[Point], int]:
    """Closed set of an A* with the same moves, heuristic and tie-breaking as JPS."""
    import heapq
    import math

    costs, closed = {start: 0.0}, set()
    queue = [(jps.octile(start, goal), jps.octile(start, goal), start)]
    while queue:
        _, _, current = heapq.heappop(queue)
        if current in closed:
            continue
        if current == goal:
            break
        closed.add(current)
        for nb in grid.neighbors(current):
            cost = costs[current] + math.dist(current, nb)
            if nb not in closed and cost < costs.get(nb, math.inf):
                costs[nb] = cost
                h = jps.octile(nb, goal)
                heapq.heappush(queue, (cost + h, h, nb))
    return closed, len(closed)


def footprint(ax: plt.Axes, grid: Grid, start: Point, goal: Point, title: str,
              window: tuple[tuple[int, int], tuple[int, int]] | None = None) -> None:
    """Draw A* expansions, JPS scanned cells, jump points and the JPS path."""
    trace: dict = {}
    result = jps.plan(grid, start, goal, trace=trace)
    closed, expanded = _astar_closed(grid, start, goal)
    blocked = [[0 if grid.free(x, y) else 1 for x in range(grid.width)] for y in range(grid.height)]
    ax.imshow(blocked, cmap=ListedColormap(["#f4f6f7", "#2e3a40"]), interpolation="nearest")
    if closed:
        xs, ys = zip(*closed)
        ax.scatter(xs, ys, s=10, marker="s", color="#f2b880", alpha=0.6, label=f"A* expanded ({expanded})")
    if trace.get("scanned"):
        xs, ys = zip(*trace["scanned"])
        ax.scatter(xs, ys, s=4, color="#6b7a80", alpha=0.6, label=f"JPS scanned ({result.checks})")
    if result.path:
        xs, ys = zip(*result.path)
        ax.plot(xs, ys, color=ALGO_COLORS["JPS"], linewidth=2, label=f"JPS path = {result.length:.2f}")
        jx, jy = zip(*trace["jump_points"])
        ax.scatter(jx, jy, s=40, color="#c0392b", zorder=3, label=f"Jump points on path ({len(jx)})")
    ax.scatter(*start, s=80, marker="o", color="black", zorder=4)
    ax.scatter(*goal, s=100, marker="*", color="black", zorder=4)
    if window:
        (x0, x1), (y0, y1) = window
        ax.set_xlim(x0, x1)
        ax.set_ylim(y1, y0)
    ax.set_title(f"{title}\nJPS expands {result.expanded} jump points, A* expands {expanded} cells")
    ax.legend(fontsize=7, loc="lower right")
    ax.set_xticks([])
    ax.set_yticks([])


def illustration(example: tuple[Grid, Point, Point, str] | None = None) -> Figure:
    """Illustration grid, plus an optional benchmark query (grid, start, goal, title)."""
    panels = 2 if example else 1
    fig, axes = plt.subplots(1, panels, figsize=(6.5 * panels, 5), layout="constrained", squeeze=False)
    rows, start, goal = ILLUSTRATION
    footprint(axes[0][0], Grid(rows), start, goal, "Illustration grid")
    if example:
        grid, s, g, title = example
        xs, ys = (s[0], g[0]), (s[1], g[1])
        pad = 12
        window = ((max(min(xs) - pad, 0), min(max(xs) + pad, grid.width)),
                  (max(min(ys) - pad, 0), min(max(ys) + pad, grid.height)))
        footprint(axes[0][1], grid, s, g, title, window)
    return fig


def loglog(queries: pd.DataFrame) -> Figure:
    """Runtime and expansions against optimal length, one row per family, with log-log fits."""
    families = list(dict.fromkeys(queries["family"]))
    fig, axes = plt.subplots(len(families), 2, figsize=(13, 4.2 * len(families)),
                             layout="constrained", squeeze=False)
    for row, family in zip(axes, families):
        part = queries[queries["family"] == family]
        for ax, metric, label in [(row[0], "ms", "Runtime (ms)"), (row[1], "expanded", "Expanded nodes")]:
            for algorithm, color in ALGO_COLORS.items():
                d = part[(part["algorithm"] == algorithm) & (part["reference"] > 0) & (part[metric] > 0)]
                if len(d) < 2:
                    continue
                slope, icpt = np.polyfit(np.log(d["reference"]), np.log(d[metric]), 1)
                ax.scatter(d["reference"], d[metric], s=14, alpha=0.7, color=color,
                           label=f"{algorithm} (slope {slope:.2f})")
                xs = np.linspace(d["reference"].min(), d["reference"].max(), 50)
                ax.plot(xs, np.exp(icpt) * xs ** slope, color=color, linewidth=1)
            ax.set_xscale("log")
            ax.set_yscale("log")
            ax.set_xlabel("Optimal length (.scen)")
            ax.set_ylabel(label)
            ax.set_title(family.upper())
            ax.legend()
    return fig
