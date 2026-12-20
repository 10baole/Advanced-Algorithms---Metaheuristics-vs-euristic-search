import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from common.grid import Grid
from common.voxel import VoxelGrid
from visualization.a_star import map_figure
from visualization.scaling import loglog


def test_2d_visualization_uses_full_grid_extent() -> None:
    figure = map_figure(Grid(("...", ".@.", "...")))
    axes = figure.axes[0]

    assert axes.get_xlim() == (-0.5, 2.5)
    assert axes.get_ylim() == (2.5, -0.5)
    plt.close(figure)


def test_3d_visualization_uses_full_voxel_extent() -> None:
    grid = VoxelGrid.from_points((2, 3, 4), [(1, 2, 3)])
    figure = map_figure(grid)
    axes = figure.axes[0]

    assert axes.get_xlim() == (-0.5, 1.5)
    assert axes.get_ylim() == (-0.5, 2.5)
    assert axes.get_zlim() == (-0.5, 3.5)
    plt.close(figure)


def test_loglog_plot_has_runtime_and_expansion_axes(tmp_path) -> None:
    queries = pd.DataFrame({
        "family": ["dao", "dao"],
        "algorithm": ["A*", "A*"],
        "reference": [10.0, 20.0],
        "ms": [1.0, 2.0],
        "expanded": [5, 10],
    })

    figure = loglog(queries, algorithms=("A*",))
    output = tmp_path / "loglog.png"
    figure.savefig(output)

    assert len(figure.axes) == 2
    assert all(axis.get_xscale() == "log" for axis in figure.axes)
    assert all(axis.get_yscale() == "log" for axis in figure.axes)
    assert output.is_file()
    plt.close(figure)
