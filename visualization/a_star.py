"""Plot full 2D and 3D maps with an optional A* route."""

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.figure import Figure

from common.grid import Grid
from common.types import SearchResult
from common.voxel import VoxelGrid


def plot_2d(
    ax: plt.Axes,
    grid: Grid,
    result: SearchResult | None = None,
    title: str = "",
) -> None:
    """Draw the entire 2D occupancy grid and optional A* route."""
    blocked = np.asarray(
        [
            [not grid.free(x, y) for x in range(grid.width)]
            for y in range(grid.height)
        ],
        dtype=np.uint8,
    )
    ax.imshow(
        blocked,
        cmap=ListedColormap(["#f4f6f7", "#2e3a40"]),
        interpolation="nearest",
        origin="upper",
    )
    if result and result.path:
        xs, ys = zip(*result.path)
        ax.plot(
            xs,
            ys,
            color="#e67e22",
            linewidth=2,
            label=f"A* path ({result.length:.2f})",
        )
        ax.scatter(
            *result.path[0],
            s=70,
            marker="o",
            color="black",
            zorder=3,
            label="Start",
        )
        ax.scatter(
            *result.path[-1],
            s=90,
            marker="*",
            color="black",
            zorder=3,
            label="Goal",
        )
        ax.legend(loc="best")
    ax.set_xlim(-0.5, grid.width - 0.5)
    ax.set_ylim(grid.height - 0.5, -0.5)
    ax.set_aspect("equal")
    ax.set_title(title)
    ax.set_xlabel("x")
    ax.set_ylabel("y")


def plot_3d(
    ax,
    grid: VoxelGrid,
    result: SearchResult | None = None,
    title: str = "",
) -> None:
    """Draw all blocked voxels and the full 3D extent with an optional route."""
    if grid.blocked:
        keys = np.fromiter(grid.blocked, dtype=np.int64, count=len(grid.blocked))
        z, remainder = np.divmod(keys, grid.width * grid.height)
        y, x = np.divmod(remainder, grid.width)
        ax.scatter(
            x,
            y,
            z,
            marker="s",
            s=3,
            color="#2e3a40",
            alpha=0.55,
            depthshade=False,
            label="Blocked voxels",
        )
    if result and result.path:
        xs, ys, zs = zip(*result.path)
        ax.plot(
            xs,
            ys,
            zs,
            color="#e67e22",
            linewidth=2,
            label=f"A* path ({result.length:.2f})",
        )
        ax.scatter(*result.path[0], s=55, marker="o", color="black", label="Start")
        ax.scatter(*result.path[-1], s=75, marker="*", color="#c0392b", label="Goal")
    ax.set_xlim(-0.5, grid.width - 0.5)
    ax.set_ylim(-0.5, grid.height - 0.5)
    ax.set_zlim(-0.5, grid.depth - 0.5)
    ax.set_box_aspect((grid.width, grid.height, grid.depth))
    ax.set_title(title)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_zlabel("z")
    if (result and result.path) or grid.blocked:
        ax.legend(loc="best")


def map_figure(
    grid: Grid | VoxelGrid,
    result: SearchResult | None = None,
    title: str = "",
) -> Figure:
    """Create a full-extent 2D or 3D map figure."""
    if isinstance(grid, VoxelGrid):
        figure = plt.figure(figsize=(10, 8), layout="constrained")
        axes = figure.add_subplot(111, projection="3d")
        plot_3d(axes, grid, result, title)
    else:
        figure, axes = plt.subplots(figsize=(12, 9), layout="constrained")
        plot_2d(axes, grid, result, title)
    return figure
