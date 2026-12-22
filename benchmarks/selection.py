"""Shared map and scenario selection for every benchmark runner.

Each family lists its maps sorted by filename and keeps ``--maps`` of them,
spread evenly over that list. On each kept map ``--scenarios`` scenarios are
drawn at random without replacement, so a sample follows the map's own spread
of path lengths instead of the trivial short queries at the top of a
``.scen`` file. The draw is seeded by ``--selection-seed``, the family and the
map name: it is the same for every runner and does not depend on which other
maps are selected. A larger ``--scenarios`` extends a smaller sample of the
same seed instead of replacing it. Warframe scenarios longer than
``--max-length-3d`` are dropped before drawing, because 3D A* in Python
becomes impractically slow on long voxel paths.

The same rules apply to queries read from a manifest with ``--manifest``.
"""

import argparse
import hashlib
import math
import random
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from benchmarks.evaluation import sha256
from benchmarks.jps_study import DATA, DIMENSION, FAMILIES, Task, load, manifest_tasks
from benchmarks.movingai import Scenario
from common.data_paths import movingai_family, voxel_family

ROOT = Path(__file__).resolve().parents[1]
QUICK_MAPS = 3
QUICK_SCENARIOS = 5
MAX_LENGTH_3D = 250.0
SELECTION_SEED = 2026


def add_selection_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the map, scenario, output and resume options shared by all runners."""
    parser.add_argument(
        "--quick",
        action="store_true",
        help=(
            f"smoke run: {QUICK_MAPS} maps x {QUICK_SCENARIOS} scenarios "
            "per family, 1 repetition"
        ),
    )
    parser.add_argument(
        "--maps",
        type=int,
        default=None,
        help="maps per family, spread evenly over the sorted list (default: all)",
    )
    parser.add_argument(
        "--scenarios",
        type=int,
        default=None,
        help="scenarios per map, drawn at random (default: all)",
    )
    parser.add_argument(
        "--selection-seed",
        type=int,
        default=SELECTION_SEED,
        help=f"seed of the scenario draw, shared by every runner (default: {SELECTION_SEED})",
    )
    parser.add_argument(
        "--max-length-3d",
        type=float,
        default=MAX_LENGTH_3D,
        help=(
            "drop Warframe scenarios with a longer reference length; "
            f"0 disables the limit (default: {MAX_LENGTH_3D:g})"
        ),
    )
    parser.add_argument(
        "--families",
        nargs="+",
        choices=FAMILIES,
        default=list(FAMILIES),
        help="dataset families to include (default: DAO, SC1, and Warframe)",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="read queries from this manifest instead of the complete datasets",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="output folder (default results/<algorithm>/<selection>)",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="discard the checkpoint in the output folder and start again",
    )


def check_selection(
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
) -> None:
    """Validate the shared options and apply the quick-run defaults."""
    if args.quick:
        if args.maps is None:
            args.maps = QUICK_MAPS
        if args.scenarios is None:
            args.scenarios = QUICK_SCENARIOS
    for name in ("maps", "scenarios"):
        value = getattr(args, name)
        if value is not None and value < 1:
            parser.error(f"--{name} must be positive")
    if not math.isfinite(args.max_length_3d) or args.max_length_3d < 0:
        parser.error("--max-length-3d must be zero or positive")
    if len(set(args.families)) != len(args.families):
        parser.error("Duplicate family")
    if args.manifest is not None and not args.manifest.exists():
        parser.error(f"Missing manifest {args.manifest}")


def default_output(algorithm: str, args: argparse.Namespace) -> Path:
    """Name the output folder after the selection, so runs never share a checkpoint."""
    if args.quick:
        name = "quick"
    elif args.maps is None and args.scenarios is None:
        name = "full"
    else:
        name = f"maps{args.maps or 'all'}-scen{args.scenarios or 'all'}"
    if args.scenarios is not None and args.selection_seed != SELECTION_SEED:
        name += f"-seed{args.selection_seed}"
    if args.manifest is not None:
        name = "manifest" if name == "full" else f"manifest-{name}"
    return ROOT / "results" / algorithm / name


def spread[T](items: Sequence[T], count: int | None) -> list[T]:
    """Keep ``count`` items evenly spaced over ``items``: the middle of each equal slice."""
    if count is None or count >= len(items):
        return list(items)
    return [items[(2 * i + 1) * len(items) // (2 * count)] for i in range(count)]


def random_sample(
    cases: Sequence[Scenario],
    count: int | None,
    max_length: float | None = None,
    key: str = "",
) -> tuple[Scenario, ...]:
    """Draw ``count`` scenarios at random, without replacement.

    Zero-length scenarios and, when given, scenarios longer than
    ``max_length`` are dropped first. ``key`` seeds the draw. The pool is
    shuffled as a whole and its first ``count`` are kept, so for one key a
    larger count keeps every scenario of a smaller one. The result is in
    scenario-id order.
    """
    pool = sorted(
        (
            case
            for case in cases
            if case.reference > 0
            and (max_length is None or case.reference <= max_length)
        ),
        key=lambda case: case.id,
    )
    if count is not None and count < len(pool):
        pool = random.Random(key).sample(pool, len(pool))[:count]
    return tuple(sorted(pool, key=lambda case: case.id))


def map_names(family: str) -> list[str]:
    """Sorted map filenames of one downloaded dataset family."""
    if DIMENSION[family] == "3D":
        folder, pattern = voxel_family(family), "*.3dmap"
    else:
        folder, pattern = movingai_family(family), "*.map"
    names = sorted(path.name for path in folder.glob(pattern))
    if not names:
        raise FileNotFoundError(
            f"No {pattern} maps found for {family} in {folder}; "
            "run scripts/download_benchmarks.py",
        )
    return names


def select_tasks(
    families: Sequence[str] = FAMILIES,
    n_maps: int | None = None,
    per_map: int | None = None,
    max_length_3d: float = MAX_LENGTH_3D,
    manifest: Path | None = None,
    data: Path = DATA,
    seed: int = SELECTION_SEED,
) -> list[Task]:
    """Choose maps and scenarios from the datasets, or from a manifest."""
    limit = max_length_3d or None
    tasks: list[Task] = []
    for family in families:
        if manifest is None:
            loaded = [
                (name, load(family, name, data)[1:])
                for name in spread(map_names(family), n_maps)
            ]
        else:
            loaded = [
                (task.map, (task.grid, list(task.cases)))
                for task in spread(
                    sorted(
                        manifest_tasks(manifest, data, (family,)), key=lambda t: t.map
                    ),
                    n_maps,
                )
            ]
        for name, (grid, cases) in loaded:
            chosen = random_sample(
                cases,
                per_map,
                limit if DIMENSION[family] == "3D" else None,
                f"{seed}/{family}/{name}",
            )
            if chosen:
                tasks.append(Task(family, name, grid, chosen))
    return tasks


def selected_tasks(args: argparse.Namespace) -> list[Task]:
    tasks = select_tasks(
        args.families,
        args.maps,
        args.scenarios,
        args.max_length_3d,
        args.manifest,
        seed=args.selection_seed,
    )
    if not tasks:
        raise SystemExit("No queries selected")
    digest = hashlib.sha256()
    for task in tasks:
        for case in task.cases:
            digest.update(repr((task.family, task.map, case)).encode())
    args.query_sha256 = digest.hexdigest()
    return tasks


def fingerprint(args: argparse.Namespace, **settings: object) -> dict[str, object]:
    """Everything that changes the selected queries or their results.

    A resumed run must match the selected cases and measurement settings.
    """
    return {
        "families": list(args.families),
        "query_sha256": getattr(args, "query_sha256", None),
        "maps": args.maps,
        "scenarios": args.scenarios,
        "selection_seed": args.selection_seed,
        "max_length_3d": args.max_length_3d,
        "manifest_sha256": None if args.manifest is None else sha256(args.manifest),
        **settings,
    }


def query_count(tasks: Sequence[Task]) -> int:
    return sum(len(task.cases) for task in tasks)


def done_count(tasks: Sequence[Task], done: set[tuple[str, str, int]]) -> int:
    return sum(
        (task.family, task.map, case.id) in done
        for task in tasks
        for case in task.cases
    )


def require_complete(tasks: Sequence[Task], done: set[tuple[str, str, int]]) -> None:
    """Refuse to write tables and reports from an incomplete run."""
    missing = query_count(tasks) - done_count(tasks, done)
    if missing:
        raise SystemExit(
            f"{missing} selected queries are not complete; "
            "rerun the same command to finish them.",
        )


def sort_like(frame: pd.DataFrame, tasks: Sequence[Task]) -> pd.DataFrame:
    """Order rows read back from a checkpoint as the tasks were selected.

    The sort is stable, so the rows of one query keep the order in which
    they were written.
    """
    if frame.empty:
        return frame
    rank = {(task.family, task.map): i for i, task in enumerate(tasks)}
    keys = zip(frame["family"], frame["map"], strict=True)
    return (
        frame.assign(_rank=[rank.get(key, len(rank)) for key in keys])
        .sort_values(["_rank", "scenario"], kind="stable")
        .drop(columns="_rank")
        .reset_index(drop=True)
    )
