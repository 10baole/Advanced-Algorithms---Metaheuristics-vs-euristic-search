from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def plot_algorithm_comparison(csv_path: str | Path, output_dir: str | Path) -> list[Path]:
    frame = pd.read_csv(csv_path)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    produced = []

    metrics = [
        ("length", "Path length"),
        ("optimality_gap_percent", "Optimality gap (%)"),
        ("runtime_ms", "Runtime (ms)"),
        ("expanded", "Expanded nodes"),
        ("evaluations", "Evaluation count"),
        ("peak_memory_bytes", "Peak memory (bytes)"),
    ]
    for column, label in metrics:
        valid = frame[pd.to_numeric(frame[column], errors="coerce").notna()].copy()
        if valid.empty:
            continue
        fig, ax = plt.subplots(figsize=(8,5))
        valid.boxplot(column=column, by="algorithm", ax=ax)
        ax.set_title(label)
        ax.get_figure().suptitle("")
        ax.set_xlabel("Algorithm")
        ax.set_ylabel(label)
        fig.tight_layout()
        path = output / f"{column}_comparison.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        produced.append(path)

    if "algorithm" in frame and "status" in frame:
        counts = frame.groupby(["algorithm","status"]).size().unstack(fill_value=0)
        fig, ax = plt.subplots(figsize=(8,5))
        counts.plot(kind="bar", stacked=True, ax=ax)
        ax.set_title("Success / timeout / unreachable")
        ax.set_xlabel("Algorithm")
        ax.set_ylabel("Queries")
        fig.tight_layout()
        path = output / "success_status_comparison.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        produced.append(path)
    return produced
