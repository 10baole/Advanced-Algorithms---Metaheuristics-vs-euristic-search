"""Headless figures for the shared ACO study."""

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plots(out, queries, history, examples):
    fig = plt.figure(figsize=(5 * max(1, len(examples)), 4))
    if not examples:
        fig.text(0.5, 0.5, "No successful paths", ha="center")
    for i, (family, name, index, path) in enumerate(examples.values(), 1):
        ax = fig.add_subplot(
            1, len(examples), i, projection="3d" if len(path[0]) == 3 else None
        )
        ax.plot(*zip(*path), marker=".", markersize=3)
        ax.set_title(f"{family} {name} #{index}")
        if len(path[0]) == 2:
            ax.set_aspect("equal")
            ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(out / "paths.png", dpi=150)
    plt.close(fig)

    for name, xlabel, ylabel in [
        ("gap", "Grid optimum", "Median gap (%)"),
        ("loglog", "Grid optimum", "Median runtime (ms)"),
        ("convergence", "Round (0 = initial path)", "Median incumbent / initial cost"),
    ]:
        fig, ax = plt.subplots(figsize=(7, 4))
        for family, g in queries.groupby("family"):
            if name == "gap":
                ok = g[g.status == "success"]
                ax.scatter(ok.reference, ok.gap_pct, label=family)
            elif name == "loglog":
                positive = g[(g.reference > 0) & (g.ms > 0)]
                if len(positive):
                    ax.loglog(positive.reference, positive.ms, ".", label=family)
            else:
                h = history[history.family == family]
                if len(h):
                    initial = h.groupby(["map", "scenario", "seed"]).length.transform(
                        "first"
                    )
                    # Carry a certified optimum through the remaining rounds.
                    normalized = h.assign(ratio=h.length / initial.where(initial > 0))
                    curve = (
                        normalized.pivot(
                            index="round",
                            columns=["map", "scenario", "seed"],
                            values="ratio",
                        )
                        .ffill()
                        .median(axis=1)
                    )
                    ax.plot(curve.index, curve.values, label=family)
        ax.set(xlabel=xlabel, ylabel=ylabel)
        if ax.has_data():
            ax.legend()
        ax.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(out / (name + ".png"), dpi=150)
        plt.close(fig)
