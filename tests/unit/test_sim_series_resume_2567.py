"""SIMULATE series: card counts, persistence and resume (Refs #2567, review R2-simulate)."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from commander_lab.studio import simulations
from commander_lab.studio.games import games_folder
from commander_lab.studio.launch import SeriesEngine
from commander_lab.studio.simulations import (
    BatchSimulation,
    GameSummary,
    SimulationBatchManager,
    aggregate_batch_results,
)
from commander_lab.studio.store import StudioStore
from tests.unit.test_studio_simulations import _seed_test_deck

ROOT = Path(__file__).resolve().parents[2]


def _game(seed: int, *, offered: bool, cast: bool) -> GameSummary:
    return GameSummary(
        game_id=f"batch-x-s{seed}",
        seed=seed,
        status="finished",
        observed_cards={
            "Craterhoof Behemoth": {"offered": offered, "cast": cast, "cast_count": int(cast)}
        },
    )


def test_offered_and_cast_are_counted_per_game_never_as_a_difference_of_totals() -> None:
    """R2-09: one game offered but not cast plus one cast without ever seen in hand is one
    rotted game and no cast after an offer, not 0 and 1."""
    games = [_game(1, offered=True, cast=False), _game(2, offered=False, cast=True)]
    cards = aggregate_batch_results(games)["cards"]
    assert isinstance(cards, list)
    card = cards[0]
    assert card["games_offered"] == 1
    assert card["games_cast_after_offer"] == 0
    assert card["games_rotted"] == 1
    assert card["cast_count"] == 1


def test_cast_after_offer_never_exceeds_the_offered_games() -> None:
    games = [_game(seed, offered=False, cast=True) for seed in (1, 2, 3)]
    games.append(_game(4, offered=True, cast=True))
    cards = aggregate_batch_results(games)["cards"]
    assert isinstance(cards, list)
    card = cards[0]
    assert (card["games_cast_after_offer"], card["games_offered"]) == (1, 1)
    assert card["games_rotted"] == 0


def _write_log(data: Path, game_id: str, seed: int, **header: object) -> None:
    entries = [
        {
            "kind": "header",
            "schema": "studio-game-log-1",
            "game_id": game_id,
            "seed": seed,
            **header,
        },
        {"kind": "frame", "turn": 3, "seat": 0, "players": [{"hand": []}]},
        {"kind": "result", "status": "finished", "winner_seats": [0], "decision_count": 1},
    ]
    (games_folder(data) / f"{game_id}.jsonl").write_text(
        "\n".join(json.dumps(entry) for entry in entries) + "\n", encoding="utf-8"
    )


def _logging_executor(played: list[int]):  # type: ignore[no-untyped-def]
    def execute(
        *, data_folder: Path, seed: int, game_id: str, **_kwargs: object
    ) -> dict[str, object]:
        played.append(seed)
        _write_log(data_folder, game_id, seed)
        return {"status": "finished", "winner_seats": [0]}

    return execute


def _start(
    manager: SimulationBatchManager, store: StudioStore, data: Path, **kwargs: object
) -> BatchSimulation:
    options: dict[str, object] = {"games_count": 4, "base_seed": 10, "workers": 1}
    options.update(kwargs)
    return manager.start_batch(
        store,
        data,
        revision_id=_seed_test_deck(store),
        **options,  # type: ignore[arg-type]
    )


def _record(data: Path, batch_id: str) -> dict[str, object]:
    raw = json.loads((games_folder(data) / f"{batch_id}.series.json").read_text("utf-8"))
    assert isinstance(raw, dict)
    return raw


def _settled(batch: BatchSimulation) -> BatchSimulation:
    assert batch.worker_done.wait(20), batch.status
    return batch


_CRASHING_STUDIO = """
import os, sys
sys.path[:0] = [sys.argv[2] + "/src", sys.argv[2]]
from pathlib import Path
from tests.unit.test_sim_series_resume_2567 import _logging_executor, _start
from commander_lab.studio.simulations import SimulationBatchManager
from commander_lab.studio.store import StudioStore

data = Path(sys.argv[1])
play = _logging_executor([])

def execute(**kwargs):
    if kwargs["seed"] == 12:
        os._exit(9)  # the Studio is killed while the third game runs
    return play(**kwargs)

batch = _start(SimulationBatchManager(), StudioStore.open(data), data, game_executor=execute)
batch.worker_done.wait(30)
"""


def test_a_series_killed_mid_way_is_listed_as_interrupted_and_resumes_the_missing_seeds(
    tmp_path: Path,
) -> None:
    """R2-03: the record is written at the start and after each game."""
    data = tmp_path / "studio"
    child = subprocess.run(
        [sys.executable, "-c", _CRASHING_STUDIO, str(data), str(ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert child.returncode == 9, child.stderr

    manager = SimulationBatchManager()
    rows = manager.list_batches(data)
    assert [row["status"] for row in rows] == ["interrupted"]
    batch_id = str(rows[0]["batch_id"])
    assert rows[0]["seeds"] == [10, 11, 12, 13]
    assert rows[0]["games_completed"] == 2  # written after each game, not only at the end

    played: list[int] = []
    store = StudioStore.open(data)
    try:
        batch = _settled(
            manager.resume_batch(store, data, batch_id, game_executor=_logging_executor(played))
        )
        assert played == [12, 13]
        assert batch.status == "completed", batch.error
        assert _record(data, batch_id)["games_completed"] == 4
        assert not list(games_folder(data).glob("*.tmp*"))
    finally:
        store.close()


@pytest.mark.skipif(sys.platform == "win32", reason="uses the parent pid as a live process")
def test_a_record_of_a_series_running_in_another_process_is_not_called_interrupted(
    tmp_path: Path,
) -> None:
    dead = subprocess.Popen([sys.executable, "-c", "pass"])
    dead.wait()
    folder = games_folder(tmp_path)
    for batch_id, pid in (("batch-1-live", os.getppid()), ("batch-1-dead", dead.pid)):
        (folder / f"{batch_id}.series.json").write_text(
            json.dumps({"batch_id": batch_id, "status": "running", "owner_pid": pid}),
            encoding="utf-8",
        )
    rows = SimulationBatchManager().list_batches(tmp_path)
    assert {row["batch_id"]: row["status"] for row in rows} == {
        "batch-1-live": "running",
        "batch-1-dead": "interrupted",
    }


def test_a_record_that_cannot_be_written_fails_the_series_with_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R2-25: a full disk is shown, and the series is never reported completed."""

    def full_disk(_path: Path, _payload: object) -> Path:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(simulations, "_atomic_write_json", full_disk)
    store = StudioStore.open(tmp_path)
    try:
        batch = _settled(
            _start(SimulationBatchManager(), store, tmp_path, game_executor=_logging_executor([]))
        )
        assert batch.status == "failed"
        assert batch.error is not None and "No space left" in batch.error
    finally:
        store.close()


class _HungProcess:
    """A play-batch process that reports one game and then hangs until the watchdog kills it."""

    def __init__(self, lines: Sequence[str]) -> None:
        self.stdout: Iterator[str] = iter(lines)
        self.pid = 0  # never signalled: the process counts as ended
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        return -9

    def poll(self) -> int:
        return -9

    def kill(self) -> None:
        pass

    def terminate(self) -> None:
        pass


class _ExpiredTimer:
    def __init__(self, _seconds: float, expire) -> None:  # type: ignore[no-untyped-def]
        self.expire = expire
        self.daemon = True

    def start(self) -> None:
        self.expire()

    def cancel(self) -> None:
        pass


def test_seeds_never_started_before_a_chunk_timeout_are_not_played_and_not_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R2-25: they stay resumable; only a game that had started counts as a timeout."""
    batch = BatchSimulation(
        "t1", tmp_path, "chulane", "rev", "precon", [], [1, 2, 3], workers=1, games_per_jvm=3
    )
    _write_log(tmp_path, "batch-t1-s1", 1)
    (games_folder(tmp_path) / "batch-t1-s2.jsonl").write_text(
        json.dumps({"kind": "header", "game_id": "batch-t1-s2", "seed": 2}) + "\n", "utf-8"
    )
    lines = [json.dumps({"game_id": "batch-t1-s1", "status": "finished"})]
    monkeypatch.setattr(simulations.subprocess, "Popen", lambda *_a, **_k: _HungProcess(lines))
    monkeypatch.setattr(simulations.threading, "Timer", _ExpiredTimer)
    batch.run_worker(own_deck_path=tmp_path / "deck.json")

    data = batch.to_dict()
    assert data["status"] == "interrupted"
    assert data["games_completed"] == 1
    assert data["games_failed"] == 1
    assert [(g["seed"], g["failure_class"]) for g in data["games"]] == [  # type: ignore[attr-defined]
        (1, None),
        (2, "TimeoutExpired"),
    ]
    assert _record(tmp_path, "t1")["status"] == "interrupted"


def test_a_failed_write_after_a_game_is_shown_while_the_series_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = simulations._atomic_write_json
    full = True

    def flaky(path: Path, payload: dict[str, object]) -> Path:
        if full and payload["games"]:
            raise OSError(28, "No space left on device")
        return real(path, payload)

    monkeypatch.setattr(simulations, "_atomic_write_json", flaky)
    batch = BatchSimulation(
        "t2", tmp_path, "chulane", "rev", "precon", [], [1], game_executor=_logging_executor([])
    )
    batch._add_game(_game(1, offered=False, cast=False))
    assert batch.to_dict()["error"] is not None
    full = False
    batch._add_game(_game(1, offered=False, cast=False))
    assert batch.to_dict()["error"] is None  # the record on disk is whole again


def _killed_series(data: Path, played: list[int], **header: object) -> tuple[StudioStore, str]:
    """A series of which seed 10 is finished (log with ``header``) and the rest is missing."""
    store = StudioStore.open(data)
    batch = _settled(
        _start(SimulationBatchManager(), store, data, game_executor=_logging_executor(played))
    )
    played.clear()
    for seed in (11, 12, 13):
        (games_folder(data) / f"batch-{batch.batch_id}-s{seed}.jsonl").unlink()
    _write_log(data, f"batch-{batch.batch_id}-s10", 10, **header)
    return store, batch.batch_id


def _edit_record(data: Path, batch_id: str, **changes: object) -> None:
    """Set keys of the saved record; ``...`` (Ellipsis) removes one."""
    record = _record(data, batch_id)
    for key, value in changes.items():
        if value is ...:
            record.pop(key, None)
        else:
            record[key] = value
    path = games_folder(data) / f"{batch_id}.series.json"
    path.write_text(json.dumps(record), encoding="utf-8")


def test_the_pilot_style_survives_a_restart(tmp_path: Path) -> None:
    """R2-05: the rest of a series is played with the style the series started with."""
    styles: list[object] = []

    def execute(**kwargs: object) -> dict[str, object]:
        styles.append(kwargs["style"])
        return {"status": "finished", "winner_seats": [0]}

    store = StudioStore.open(tmp_path)
    try:
        first = _settled(
            _start(SimulationBatchManager(), store, tmp_path, style=0.7, game_executor=execute)
        )
        assert _record(tmp_path, first.batch_id)["style"] == 0.7
        styles.clear()
        resumed = _settled(
            SimulationBatchManager().resume_batch(
                store, tmp_path, first.batch_id, game_executor=execute
            )
        )
        assert styles == [0.7] * 4  # no logs: every seed is played again
        assert resumed.pilot_fingerprint == first.pilot_fingerprint
        assert _record(tmp_path, first.batch_id)["style"] == 0.7
    finally:
        store.close()


def test_a_record_without_a_style_never_claims_one(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        played: list[int] = []
        first = _settled(
            _start(
                SimulationBatchManager(), store, tmp_path, game_executor=_logging_executor(played)
            )
        )
        _edit_record(tmp_path, first.batch_id, style=...)
        for seed in first.seeds:
            (games_folder(tmp_path) / f"batch-{first.batch_id}-s{seed}.jsonl").unlink()
        resumed = _settled(
            SimulationBatchManager().resume_batch(
                store, tmp_path, first.batch_id, game_executor=_logging_executor(played)
            )
        )
        assert resumed.style is None
        assert "style" not in _record(tmp_path, first.batch_id)
    finally:
        store.close()


def _rows(store: StudioStore) -> list[tuple[object, ...]]:
    return [
        tuple(row)
        for row in store.connection.execute(
            "SELECT run_id, games_completed, engine_pin FROM simulation_run"
        )
    ]


@pytest.mark.parametrize("restart", [False, True])
def test_a_series_whose_store_save_failed_is_saved_by_a_resume(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, restart: bool
) -> None:
    """R2-04: every game is played; the resume still runs the finish step, once."""
    real_save = simulations.save_batch_to_store

    def locked(*_args: object) -> str:
        raise sqlite3.OperationalError("database is locked")

    manager = SimulationBatchManager()
    played: list[int] = []
    store = StudioStore.open(tmp_path)
    try:
        monkeypatch.setattr(simulations, "save_batch_to_store", locked)
        first = _settled(_start(manager, store, tmp_path, game_executor=_logging_executor(played)))
        assert first.status == "failed" and _rows(store) == []
        assert _record(tmp_path, first.batch_id)["status"] == "failed"

        monkeypatch.setattr(simulations, "save_batch_to_store", real_save)
        if restart:
            manager = SimulationBatchManager()
        played.clear()
        resumed = _settled(
            manager.resume_batch(
                store, tmp_path, first.batch_id, game_executor=_logging_executor(played)
            )
        )
        assert played == []
        assert (resumed.status, resumed.error) == ("completed", None)
        assert resumed.run_id == f"batch-{first.batch_id}"
        assert [row[:2] for row in _rows(store)] == [(resumed.run_id, 4)]
        record = _record(tmp_path, first.batch_id)
        assert (record["status"], record["error"], record["run_id"]) == (
            "completed",
            None,
            resumed.run_id,
        )

        # a second resume of the saved series writes neither a row nor the record again
        def forbidden(*_args: object) -> str:
            raise AssertionError("already saved")

        monkeypatch.setattr(simulations, "save_batch_to_store", forbidden)
        before = _record(tmp_path, first.batch_id)
        again = _settled(
            SimulationBatchManager().resume_batch(
                store, tmp_path, first.batch_id, game_executor=_logging_executor(played)
            )
        )
        assert (again.status, again.run_id) == ("completed", resumed.run_id)
        assert _record(tmp_path, first.batch_id) == before
        assert len(_rows(store)) == 1
    finally:
        store.close()


@pytest.mark.parametrize("restart", [False, True])
def test_two_quick_resumes_start_the_series_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, restart: bool
) -> None:
    """R2-07: the second resume is refused while the first is still preparing."""
    played: list[int] = []
    store, batch_id = _killed_series(tmp_path, played)
    manager = SimulationBatchManager()
    if not restart:  # the series is still in memory, as after a stop
        stopped = BatchSimulation.from_saved_series(tmp_path, batch_id)
        stopped.status = "cancelled"
        stopped.game_executor = _logging_executor(played)
        manager._batches[batch_id] = stopped

    entered, release = threading.Event(), threading.Event()
    real = simulations.bridge_qualification

    def slow() -> dict[str, object]:
        entered.set()
        release.wait(5)
        return real()

    monkeypatch.setattr(simulations, "bridge_qualification", slow)
    first: list[BatchSimulation] = []

    def resume() -> BatchSimulation:
        own = StudioStore.open(tmp_path)
        try:
            return manager.resume_batch(
                own, tmp_path, batch_id, game_executor=_logging_executor(played)
            )
        finally:
            own.close()

    thread = threading.Thread(target=lambda: first.append(resume()))
    try:
        thread.start()
        assert entered.wait(5)
        release_later = threading.Timer(1.0, release.set)
        release_later.start()
        try:
            with pytest.raises(RuntimeError, match="already active"):
                resume()
        finally:
            release_later.cancel()
        release.set()
        thread.join(10)
        _settled(first[0])
        assert sorted(played) == [11, 12, 13]
        assert not list(games_folder(tmp_path).glob("*.reserve"))
    finally:
        release.set()
        store.close()


@pytest.mark.skipif(sys.platform == "win32", reason="uses the parent pid as a live process")
def test_a_resume_respects_the_claim_of_a_live_process_and_takes_over_a_dead_one(
    tmp_path: Path,
) -> None:
    played: list[int] = []
    store, batch_id = _killed_series(tmp_path, played)
    claim = games_folder(tmp_path) / f"{batch_id}.reserve"
    try:
        claim.write_text(json.dumps({"pid": os.getppid(), "created_epoch": time.time()}))
        with pytest.raises(RuntimeError, match="already active"):
            SimulationBatchManager().resume_batch(
                store, tmp_path, batch_id, game_executor=_logging_executor(played)
            )
        assert played == [] and claim.is_file()

        dead = subprocess.Popen([sys.executable, "-c", "pass"])
        dead.wait()
        claim.write_text(json.dumps({"pid": dead.pid, "created_epoch": time.time()}))
        _settled(
            SimulationBatchManager().resume_batch(
                store, tmp_path, batch_id, game_executor=_logging_executor(played)
            )
        )
        assert sorted(played) == [11, 12, 13]
        assert not claim.exists()
    finally:
        store.close()


def test_a_resume_that_is_refused_gives_its_claim_back(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        with pytest.raises(KeyError):
            SimulationBatchManager().resume_batch(store, tmp_path, "batch-1-none")
        with pytest.raises(KeyError):
            SimulationBatchManager().resume_batch(store, tmp_path, "../escape")
        assert not list(games_folder(tmp_path).glob("*.reserve"))
    finally:
        store.close()


def test_a_resume_without_a_ready_engine_is_refused_and_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R2-08: the same check and message as for a new series."""
    store, batch_id = _killed_series(tmp_path, [])
    monkeypatch.setattr(simulations, "series_engine", lambda *_a: None)
    monkeypatch.setattr(simulations, "engine_state", lambda _d: {"reason": "Engine is missing"})
    before = _record(tmp_path, batch_id)
    try:
        manager = SimulationBatchManager()
        with pytest.raises(RuntimeError, match="Engine is missing"):
            manager.resume_batch(store, tmp_path, batch_id)
        assert _record(tmp_path, batch_id) == before
        assert manager.get_batch(batch_id) is None
        assert not list(games_folder(tmp_path).glob("*.reserve"))
    finally:
        store.close()


def _fake_engine(monkeypatch: pytest.MonkeyPatch, jar_sha: str) -> None:
    engine = SeriesEngine(("java", "-jar", "bridge.jar"), (), 4, serial_gc=False, appcds=False)
    monkeypatch.setattr(simulations, "series_engine", lambda *_a: engine)
    monkeypatch.setattr(simulations, "command_bridge_jar_sha256", lambda *_a: jar_sha)


@pytest.mark.parametrize(
    ("header", "record", "match"),
    [
        ({"bridge_jar_sha256": "a" * 64}, {}, "Bridge JAR SHA"),
        ({}, {"bridge_jar_sha256": "a" * 64}, "Bridge JAR SHA"),
        ({"engine_commit": "0" * 40}, {"engine_pin": ...}, "Engine pin"),
        ({}, {"engine_pin": "0" * 40}, "Engine pin"),
        ({"pilot_fingerprint": "c" * 64}, {}, "Pilot fingerprint"),
        ({}, {"pilot_fingerprint": "c" * 64}, "Pilot fingerprint"),
    ],
)
def test_a_resume_never_mixes_jars_engine_pins_or_pilots(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    header: dict[str, object],
    record: dict[str, object],
    match: str,
) -> None:
    """R2-06: a difference from the first part refuses the resume, as in a paired series."""
    played: list[int] = []
    store, batch_id = _killed_series(tmp_path, played, **header)
    _edit_record(tmp_path, batch_id, **record)
    _fake_engine(monkeypatch, "b" * 64)
    before = _record(tmp_path, batch_id)
    manager = SimulationBatchManager()
    try:
        with pytest.raises(ValueError, match=match):
            manager.resume_batch(store, tmp_path, batch_id)
        assert _record(tmp_path, batch_id) == before
        assert manager.get_batch(batch_id) is None
        assert not list(games_folder(tmp_path).glob("*.reserve"))
    finally:
        store.close()


def test_a_resume_marks_what_it_cannot_compare_and_never_claims_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An old record without jar and pin, logs without them: allowed, marked, values unknown."""
    played: list[int] = []
    store, batch_id = _killed_series(tmp_path, played)
    _edit_record(tmp_path, batch_id, engine_pin=..., pilot_fingerprint=...)
    _fake_engine(monkeypatch, "e" * 64)

    def _fake_chunk(
        self: BatchSimulation, seeds: Sequence[int], _own_deck_path: Path | None
    ) -> list[simulations.GameSummary]:
        out = []
        for seed in seeds:
            played.append(seed)
            gid = self.game_id_of(seed)
            _write_log(tmp_path, gid, seed)
            out.append(
                simulations.GameSummary(game_id=gid, seed=seed, status="finished", winner_seats=[0])
            )
        return out

    monkeypatch.setattr(BatchSimulation, "_process_chunk", _fake_chunk)
    try:
        batch = _settled(SimulationBatchManager().resume_batch(store, tmp_path, batch_id))
        assert batch.status == "completed", batch.error
        record = _record(tmp_path, batch_id)
        assert record["resume_unverified"] == [
            "bridge_jar_sha256",
            "engine_pin",
            "pilot_fingerprint",
        ]
        assert record["engine_pin"] is None
        assert record["pilot_fingerprint"] is None
        assert record["bridge_jar_sha256"] is None
        assert _rows(store) == [(f"batch-{batch_id}", 4, "unknown")]
        stored = [
            tuple(row)
            for row in store.connection.execute(
                "SELECT pilot_fingerprint, bridge_jar_sha256 FROM simulation_run"
            ).fetchall()
        ]
        assert stored == [(None, None)]
    finally:
        store.close()


def test_failed_thread_start_during_resume_rolls_back_batch_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P2-2: a thread.start() failure restores status, drops reservation, and allows retry."""
    played: list[int] = []
    store, batch_id = _killed_series(tmp_path, played)
    manager = SimulationBatchManager()
    real_start = threading.Thread.start

    def _boom(self: threading.Thread) -> None:
        raise RuntimeError("cannot start thread")

    try:
        monkeypatch.setattr(threading.Thread, "start", _boom)
        with pytest.raises(RuntimeError, match="cannot start thread"):
            manager.resume_batch(store, tmp_path, batch_id, game_executor=_logging_executor(played))
        assert manager.get_batch(batch_id) is None
        assert not list(games_folder(tmp_path).glob("*.reserve"))

        monkeypatch.setattr(threading.Thread, "start", real_start)
        batch = _settled(
            manager.resume_batch(store, tmp_path, batch_id, game_executor=_logging_executor(played))
        )
        assert batch.status == "completed", batch.error
        assert sorted(played) == [11, 12, 13]
    finally:
        store.close()


def test_the_store_stamps_the_engine_pin_of_the_games_not_todays(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)
    try:
        batch = _settled(
            _start(SimulationBatchManager(), store, tmp_path, game_executor=_logging_executor([]))
        )
        for seed in batch.seeds:
            game_id = f"batch-{batch.batch_id}-s{seed}"
            _write_log(tmp_path, game_id, seed, engine_commit="0" * 40)
        store.connection.execute("DELETE FROM simulation_card")
        store.connection.execute("DELETE FROM simulation_run")
        store.connection.commit()
        _settled(
            SimulationBatchManager().resume_batch(
                store, tmp_path, batch.batch_id, game_executor=_logging_executor([])
            )
        )
        assert [row[2] for row in _rows(store)] == ["0" * 40]
    finally:
        store.close()


def test_a_resume_that_fails_while_preparing_does_not_leave_the_series_active(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    played: list[int] = []
    store, batch_id = _killed_series(tmp_path, played)
    for snapshot in (games_folder(tmp_path) / "decks").glob("*.json"):
        snapshot.unlink()
    real = simulations.lab_snapshot

    def missing(*_args: object) -> dict[str, object]:
        raise KeyError("unknown deck revision")

    manager = SimulationBatchManager()
    try:
        monkeypatch.setattr(simulations, "lab_snapshot", missing)
        with pytest.raises(KeyError, match="unknown deck revision"):
            manager.resume_batch(store, tmp_path, batch_id, game_executor=_logging_executor(played))
        monkeypatch.setattr(simulations, "lab_snapshot", real)
        _settled(
            manager.resume_batch(store, tmp_path, batch_id, game_executor=_logging_executor(played))
        )
        assert sorted(played) == [11, 12, 13]
    finally:
        store.close()
