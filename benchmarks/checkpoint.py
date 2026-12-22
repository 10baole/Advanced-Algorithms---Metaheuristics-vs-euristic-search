"""Append-only benchmark checkpoints that let an interrupted run continue.

A run streams the rows of each finished query to CSV files in its output
folder, then records the query key ``(family, map, scenario)`` in
``done.csv``. Only rows whose key is in ``done.csv`` count: on restart, rows
of a query that was being written when the run stopped are dropped and the
query runs again. On restart every committed query is also checked for
completeness (rows in every stream, every run or seed present); a query that
fails is uncommitted and runs again. ``checkpoint.json`` stores the run's selection and
settings; a restart with different ones is refused instead of mixing two
studies in one folder.

Whole-run tables such as parameter sweeps are checkpointed as phases: a
phase whose CSV exists is read back instead of being computed again.
"""

import json
import os
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

import pandas as pd

KEY = ("family", "map", "scenario")
STATE = "checkpoint.json"
DONE = "done.csv"

type Key = tuple[str, str, int]


def _normal(value: object) -> object:
    """The JSON form of a value, so stored and current settings compare equal."""
    return json.loads(json.dumps(value, default=str))


def _complete_lines(path: Path) -> None:
    """Drop a final line left without its newline by an interrupted write."""
    with path.open("rb+") as file:
        end = file.seek(0, os.SEEK_END)
        while end:
            start = max(0, end - 8192)
            file.seek(start)
            last = file.read(end - start).rfind(b"\n")
            if last >= 0:
                file.truncate(start + last + 1)
                return
            end = start
        file.truncate(0)


def write_csv_atomic(path: Path, frame: pd.DataFrame) -> None:
    """Publish a complete table without truncating a live checkpoint."""
    temporary = path.with_name(path.name + ".tmp")
    compression = "gzip" if path.suffix == ".gz" else None
    with temporary.open("wb") as file:
        frame.to_csv(file, index=False, compression=compression)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def _lock_output(out: Path):
    """Hold the OS lock until the runner closes the file or exits."""
    out.mkdir(parents=True, exist_ok=True)
    lock = (out / ".benchmark.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        lock.close()
        raise SystemExit(
            f"Cannot lock {out}. Another benchmark may be running."
        ) from exc
    return lock


def has_runs(raw: pd.DataFrame, repeats: int, algorithms: Iterable[str]) -> bool:
    """Every algorithm has exactly the runs 0 .. repeats - 1 of one query."""
    algorithms = set(algorithms)
    if set(raw["algorithm"]) != algorithms:
        return False
    return all(
        sorted(raw.loc[raw["algorithm"] == algorithm, "run"]) == list(range(repeats))
        for algorithm in algorithms
    )


def _read_csv(path: Path) -> pd.DataFrame:
    """A CSV file as a frame; a missing or empty file is an empty frame."""
    try:
        return pd.read_csv(path)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return pd.DataFrame()


def write_atomic(path: Path, text: str) -> None:
    """Replace ``path`` in one step, so a crash leaves the old or the new file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


class Checkpoint:
    """Per-query CSV streams and whole-run phases of one benchmark output folder.

    ``streams`` maps each per-query CSV file to its key columns (in the order
    family, map, scenario). ``phases`` and ``extras`` name other files that
    belong to the run; they are removed with ``fresh=True``.
    """

    def __init__(
        self,
        out: Path,
        fingerprint: Mapping[str, object],
        streams: Mapping[str, tuple[str, str, str]],
        phases: Iterable[str] = (),
        extras: Iterable[str] = (),
        fresh: bool = False,
        sparse: Iterable[str] = (),
        complete: Callable[[Mapping[str, pd.DataFrame]], bool] | None = None,
    ) -> None:
        self._lock = _lock_output(out)
        self.out = out
        self.streams = dict(streams)
        self.sparse = set(sparse)
        self.phases = tuple(phases)
        owned = [*self.streams, *self.phases, *extras, DONE, STATE]
        state_path = out / STATE
        fingerprint = _normal(dict(fingerprint))
        if fresh:
            for name in owned:
                (out / name).unlink(missing_ok=True)
        if state_path.exists():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if state["fingerprint"] != fingerprint:
                changed = sorted(
                    key
                    for key in {*state["fingerprint"], *fingerprint}
                    if state["fingerprint"].get(key) != fingerprint.get(key)
                )
                raise SystemExit(
                    f"{out} holds a checkpoint with different settings "
                    f"({', '.join(changed)}). Pass --fresh to discard it, "
                    "or choose another --output.",
                )
            self.resumed = state["runs"]
        else:
            leftover = [name for name in owned if (out / name).exists()]
            if leftover:
                raise SystemExit(
                    f"{out} holds results without a checkpoint "
                    f"({', '.join(leftover)}). Pass --fresh to overwrite them, "
                    "or choose another --output.",
                )
            self.resumed = 0
        write_atomic(
            state_path,
            json.dumps(
                {"fingerprint": fingerprint, "runs": self.resumed + 1}, indent=2
            ),
        )
        self._done = self._load_done()
        self.invalidated = self._validate(complete)

    def close(self) -> None:
        self._lock.close()

    def _load_done(self) -> set[Key]:
        path = self.out / DONE
        if not path.exists():
            return set()
        _complete_lines(path)
        if not path.stat().st_size:
            return set()
        frame = pd.read_csv(path, dtype={"family": str, "map": str, "scenario": int})
        return set(zip(frame["family"], frame["map"], frame["scenario"], strict=True))

    def _keys(self, frame: pd.DataFrame, name: str) -> list[Key]:
        family, name_column, scenario = self.streams[name]
        return list(
            zip(
                frame[family].astype(str),
                frame[name_column].astype(str),
                frame[scenario].astype(int),
                strict=True,
            ),
        )

    def _groups(self, frame: pd.DataFrame, name: str) -> dict[Key, pd.DataFrame]:
        """Rows of one stream per query key."""
        if frame.empty:
            return {}
        index: dict[Key, list[int]] = defaultdict(list)
        for row, key in enumerate(self._keys(frame, name)):
            index[key].append(row)
        return {key: frame.iloc[rows] for key, rows in index.items()}

    def _validate(
        self,
        complete: Callable[[Mapping[str, pd.DataFrame]], bool] | None,
    ) -> int:
        """Uncommit every query whose rows are missing or incomplete.

        Each committed query needs rows in every stream except the sparse
        ones, and must pass ``complete`` (for example: every seed present).
        A query that fails is removed from ``done.csv`` and from every
        stream, so the run computes it again. Returns how many failed.
        """
        frames: dict[str, pd.DataFrame] = {}
        for name in self.streams:
            path = self.out / name
            if path.exists():
                _complete_lines(path)
            frames[name] = self.read(name)
        groups = {name: self._groups(frame, name) for name, frame in frames.items()}
        empty = {name: frame.iloc[0:0] for name, frame in frames.items()}
        bad = set()
        for key in self._done:
            parts = {name: groups[name].get(key, empty[name]) for name in self.streams}
            if any(
                parts[name].empty for name in self.streams if name not in self.sparse
            ) or (complete is not None and not complete(parts)):
                bad.add(key)
        if bad:
            self._done -= bad
            done = pd.DataFrame(sorted(self._done), columns=list(KEY))
            write_csv_atomic(self.out / DONE, done)
        for name, frame in frames.items():
            path = self.out / name
            if frame.columns.empty:
                path.unlink(missing_ok=True)
                continue
            if bad:
                frame = frame[
                    [key in self._done for key in self._keys(frame, name)]
                ].reset_index(drop=True)
            write_csv_atomic(path, frame)
        return len(bad)

    def done(self) -> set[Key]:
        """Keys of the queries whose rows are complete on disk."""
        return set(self._done)

    def save(self, tables: Mapping[str, pd.DataFrame]) -> None:
        """Append the rows of finished queries to their streams, then commit their keys."""
        if tables.keys() != self.streams.keys():
            raise ValueError("Expected every checkpoint stream")
        first = next(iter(self.streams))
        keys = set(self._keys(tables[first], first))
        if keys & self._done:
            raise ValueError("Attempted to append an already committed query")
        for name, frame in tables.items():
            present = set(self._keys(frame, name))
            if present != keys and not (name in self.sparse and present <= keys):
                raise ValueError(f"Inconsistent query keys in {name}")
        for name, frame in tables.items():
            if frame.empty:
                continue
            path = self.out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", newline="", encoding="utf-8") as file:
                frame.to_csv(file, index=False, header=file.tell() == 0)
                file.flush()
                os.fsync(file.fileno())

        new = sorted(keys - self._done)
        if not new:
            return
        path = self.out / DONE
        with path.open("a", newline="", encoding="utf-8") as file:
            pd.DataFrame(new, columns=list(KEY)).to_csv(
                file,
                index=False,
                header=file.tell() == 0,
            )
            file.flush()
            os.fsync(file.fileno())
        self._done.update(new)

    def read(self, name: str) -> pd.DataFrame:
        """The committed rows of one stream, in the order they were written."""
        path = self.out / name
        frame = _read_csv(path)
        if frame.empty:
            return frame
        kept = [key in self._done for key in self._keys(frame, name)]
        return frame[kept].reset_index(drop=True)

    def phase(self, name: str, compute: Callable[[], pd.DataFrame]) -> pd.DataFrame:
        """Read a finished whole-run table, or compute and store it."""
        path = self.out / name
        if path.exists():
            return _read_csv(path)
        frame = compute()
        write_csv_atomic(path, frame)
        return frame

    def text_phase(self, name: str, compute: Callable[[], str]) -> str:
        """Read a finished whole-run text file, or compute and store it."""
        path = self.out / name
        if path.exists():
            return path.read_text(encoding="utf-8")
        text = compute()
        write_atomic(path, text)
        return text
