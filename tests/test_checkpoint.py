import pandas as pd
import pytest

from benchmarks.checkpoint import KEY, Checkpoint, has_runs

STREAMS = {
    "raw.csv": KEY,
    "common/rows.csv": ("family", "map_name", "scenario"),
}
SETTINGS = {"maps": 2, "scenarios": 3}


def rows(scenario: int, count: int = 2) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "family": "dao",
            "map": "arena.map",
            "scenario": scenario,
            "run": range(count),
            "start": "(1, 2)",
        }
    )


def save(checkpoint: Checkpoint, scenario: int) -> None:
    raw = rows(scenario)
    checkpoint.save(
        {
            "raw.csv": raw,
            "common/rows.csv": raw.rename(columns={"map": "map_name"}).head(1),
        }
    )


def test_resume_reads_back_finished_queries(tmp_path) -> None:
    first = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(first, 0)
    save(first, 1)

    first.close()
    again = Checkpoint(tmp_path, SETTINGS, STREAMS)

    assert again.done() == {("dao", "arena.map", 0), ("dao", "arena.map", 1)}
    assert again.resumed == 1
    assert len(again.read("raw.csv")) == 4
    assert len(again.read("common/rows.csv")) == 2


def test_uncommitted_and_torn_rows_are_dropped(tmp_path) -> None:
    first = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(first, 0)
    # A query whose rows were written but whose key was never committed,
    # followed by a line cut off in the middle of a write.
    rows(1).to_csv(tmp_path / "raw.csv", mode="a", header=False, index=False)
    with (tmp_path / "raw.csv").open("a", encoding="utf-8") as file:
        file.write('dao,arena.map,2,0,"(1, ')

    first.close()
    again = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(again, 1)

    raw = again.read("raw.csv")
    assert raw["scenario"].tolist() == [0, 0, 1, 1]
    assert pd.read_csv(tmp_path / "raw.csv")["scenario"].tolist() == [0, 0, 1, 1]


def test_different_settings_are_refused(tmp_path) -> None:
    save(Checkpoint(tmp_path, SETTINGS, STREAMS), 0)

    with pytest.raises(SystemExit, match="scenarios"):
        Checkpoint(tmp_path, {**SETTINGS, "scenarios": 4}, STREAMS)


def test_fresh_discards_the_checkpoint(tmp_path) -> None:
    save(Checkpoint(tmp_path, SETTINGS, STREAMS), 0)

    fresh = Checkpoint(tmp_path, {**SETTINGS, "scenarios": 4}, STREAMS, fresh=True)

    assert fresh.done() == set()
    assert fresh.read("raw.csv").empty
    assert fresh.resumed == 0


def test_results_without_a_checkpoint_are_not_overwritten(tmp_path) -> None:
    rows(0).to_csv(tmp_path / "raw.csv", index=False)

    with pytest.raises(SystemExit, match="without a checkpoint"):
        Checkpoint(tmp_path, SETTINGS, STREAMS)


def test_phase_is_computed_once(tmp_path) -> None:
    checkpoint = Checkpoint(tmp_path, SETTINGS, STREAMS, phases=("sweep.csv",))
    calls = []

    def compute() -> pd.DataFrame:
        calls.append(1)
        return pd.DataFrame({"weight": [1.0, 1.5]})

    first = checkpoint.phase("sweep.csv", compute)
    checkpoint.close()
    second = Checkpoint(tmp_path, SETTINGS, STREAMS, phases=("sweep.csv",)).phase(
        "sweep.csv",
        compute,
    )

    assert len(calls) == 1
    assert first.equals(second)


@pytest.mark.parametrize(
    "partial", [b"", b"family,ma", b"family,map,scenario\ndao,arena.map,"]
)
def test_torn_first_commit_can_be_retried(tmp_path, partial) -> None:
    first = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(first, 0)
    first.close()
    (tmp_path / "done.csv").write_bytes(partial)
    again = Checkpoint(tmp_path, SETTINGS, STREAMS)
    assert not again.done()
    save(again, 0)
    assert len(again.read("raw.csv")) == 2


def test_active_writer_blocks_fresh(tmp_path) -> None:
    first = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(first, 0)
    with pytest.raises(SystemExit, match="Cannot lock"):
        Checkpoint(tmp_path, SETTINGS, STREAMS, fresh=True)
    assert len(first.read("raw.csv")) == 2


def test_missing_stream_cannot_be_committed(tmp_path) -> None:
    checkpoint = Checkpoint(tmp_path, SETTINGS, STREAMS)
    with pytest.raises(ValueError, match="every checkpoint stream"):
        checkpoint.save({"raw.csv": rows(0)})
    assert not checkpoint.done()


def test_interrupted_publication_preserves_committed_file(
    tmp_path, monkeypatch
) -> None:
    from benchmarks.checkpoint import write_csv_atomic

    first = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(first, 1)
    first.close()

    def interrupt(*args, **kwargs):
        raise InterruptedError

    with monkeypatch.context() as patch:
        patch.setattr(pd.DataFrame, "to_csv", interrupt)
        with pytest.raises(InterruptedError):
            write_csv_atomic(tmp_path / "raw.csv", rows(1))
    again = Checkpoint(tmp_path, SETTINGS, STREAMS)
    assert len(again.read("raw.csv")) == 2


def test_incomplete_query_is_uncommitted_and_runs_again(tmp_path) -> None:
    first = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(first, 0)
    save(first, 1)
    first.close()
    # Lose one repetition of scenario 1, as a damaged copy would.
    raw = pd.read_csv(tmp_path / "raw.csv")
    raw.drop(index=raw.index[-1]).to_csv(tmp_path / "raw.csv", index=False)

    again = Checkpoint(
        tmp_path,
        SETTINGS,
        STREAMS,
        complete=lambda parts: sorted(parts["raw.csv"]["run"]) == [0, 1],
    )

    assert again.invalidated == 1
    assert again.done() == {("dao", "arena.map", 0)}
    assert again.read("raw.csv")["scenario"].tolist() == [0, 0]
    assert pd.read_csv(tmp_path / "done.csv")["scenario"].tolist() == [0]
    save(again, 1)
    assert again.read("raw.csv")["scenario"].tolist() == [0, 0, 1, 1]


def test_query_missing_from_a_stream_runs_again(tmp_path) -> None:
    first = Checkpoint(tmp_path, SETTINGS, STREAMS)
    save(first, 0)
    save(first, 1)
    first.close()
    common = pd.read_csv(tmp_path / "common" / "rows.csv")
    common.head(1).to_csv(tmp_path / "common" / "rows.csv", index=False)

    again = Checkpoint(tmp_path, SETTINGS, STREAMS)

    assert again.invalidated == 1
    assert again.done() == {("dao", "arena.map", 0)}


def test_has_runs_needs_every_run_of_every_algorithm() -> None:
    raw = pd.DataFrame({"algorithm": ["JPS", "JPS", "A*", "A*"], "run": [0, 1, 0, 1]})

    assert has_runs(raw, 2, ("JPS", "A*"))
    assert not has_runs(raw.iloc[:3], 2, ("JPS", "A*"))
    assert not has_runs(raw, 2, ("JPS",))
    assert not has_runs(pd.concat([raw, raw.iloc[:1]]), 2, ("JPS", "A*"))
