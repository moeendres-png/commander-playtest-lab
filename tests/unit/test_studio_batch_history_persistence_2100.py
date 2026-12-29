"""Regression tests for persisted simulation batch history across restarts (Refs #2100).

Verifies that:
- ``SimulationBatchManager.list_batches(data_folder)`` and ``GET /api/simulations/batches`` load
  persisted ``<batch_id>.series.json`` records from ``games_folder(data_folder)`` so Mission
  Control retains finished series summaries after a Studio restart.
- Disk-only snapshots with ``status`` in ``{"running", "pending"}`` (from an earlier process that
  exited before completion) fail closed to ``"interrupted"`` in both list and single-batch reads,
  while live in-memory batches for the same folder preserve their live ``"running"`` status.
- Corrupt JSON files, non-batch ``*.series.json`` files, unsafe/mismatched ``batch_id`` names,
  and in-memory batches belonging to a different store directory are safely ignored.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from commander_lab.studio.games import games_folder
from commander_lab.studio.simulations import (
    BatchSimulation,
    SimulationBatchManager,
    normalize_disk_batch,
)
from commander_lab.studio.store import StudioStore
from commander_lab.studio.web import create_app


def _write_series(
    folder: Path,
    filename: str,
    payload: dict[str, object] | str,
) -> Path:
    gdir = games_folder(folder)
    gdir.mkdir(parents=True, exist_ok=True)
    path = gdir / filename
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, indent=1) + "\n", encoding="utf-8")
    return path


def _sample_batch_record(
    batch_id: str,
    *,
    status: str = "completed",
    started_at: str = "2026-12-04T17:18:22Z",
    games_planned: int = 10,
    games_completed: int = 10,
    games_failed: int = 0,
) -> dict[str, object]:
    return {
        "batch_id": batch_id,
        "deck_id": "chulane-current",
        "revision_id": "chulane-current@deadbeef",
        "pod": "precon",
        "opponent_ids": ["precon/2026/lorehold_spirit"],
        "table_size": 2,
        "status": status,
        "games_planned": games_planned,
        "games_completed": games_completed,
        "games_failed": games_failed,
        "games_cancelled": 0,
        "games_drawn": 0,
        "games_played": games_completed + games_failed,
        "started_at": started_at,
        "ended_at": "2026-12-04T17:21:00Z" if status == "completed" else None,
        "summary": {
            "games_decided": games_completed,
            "wins_fractional": 2.0,
            "win_rate": 0.2,
            "mean_rounds": 17.9,
        }
        if status == "completed"
        else None,
    }


def test_normalize_disk_batch_marks_orphaned_running_and_pending_interrupted() -> None:
    """Disk-only running/pending records fail closed to ``interrupted``; terminal states stay."""
    for active_status in ("running", "pending"):
        raw: dict[str, object] = {"batch_id": "batch-1", "status": active_status}
        normalized = normalize_disk_batch(raw)
        assert normalized["status"] == "interrupted"
        assert raw["status"] == active_status  # original dict is not mutated

    for terminal_status in ("completed", "cancelled", "failed", "interrupted"):
        raw_t: dict[str, object] = {"batch_id": "batch-2", "status": terminal_status}
        assert normalize_disk_batch(raw_t)["status"] == terminal_status


def test_list_batches_loads_persisted_series_and_filters_unsafe_or_corrupt_files(
    tmp_path: Path,
) -> None:
    """``list_batches(data_folder)`` reads valid persisted batches newest-first, normalizes
    orphaned running snapshots to ``interrupted``, and skips corrupt/unrelated/mismatched files."""
    manager = SimulationBatchManager()

    _write_series(
        tmp_path,
        "batch-100-old.series.json",
        _sample_batch_record(
            "batch-100-old",
            status="completed",
            started_at="2026-12-04T10:00:00Z",
        ),
    )
    _write_series(
        tmp_path,
        "batch-200-crashed.series.json",
        _sample_batch_record(
            "batch-200-crashed",
            status="running",
            started_at="2026-12-04T12:00:00Z",
            games_completed=4,
        ),
    )
    # Negative controls: corrupt JSON, non-batch file, mismatched filename, unsafe batch_id
    _write_series(tmp_path, "batch-corrupt.series.json", "{not valid json")
    _write_series(tmp_path, "paired_s1.series.json", {"series_id": "paired_s1", "status": "done"})
    _write_series(
        tmp_path,
        "wrong-name.series.json",
        _sample_batch_record("batch-spoofed", status="completed"),
    )
    _write_series(
        tmp_path,
        "bad-id.series.json",
        {"batch_id": "../escape", "status": "completed", "started_at": "2026-12-04T23:59:59Z"},
    )

    # Without data_folder: preserves pure in-memory behavior (empty on fresh manager)
    assert manager.list_batches() == []

    # With data_folder: returns valid persisted records sorted newest-first
    rows = manager.list_batches(tmp_path)
    assert [row["batch_id"] for row in rows] == ["batch-200-crashed", "batch-100-old"]
    assert rows[0]["status"] == "interrupted"
    assert rows[1]["status"] == "completed"


def test_list_batches_overlays_live_in_memory_state_and_isolates_store_folders(
    tmp_path: Path,
) -> None:
    """Live in-memory batches override disk snapshots for the same store and never leak across
    unrelated store directories."""
    store_a = tmp_path / "store-a"
    store_b = tmp_path / "store-b"
    _write_series(
        store_a,
        "batch-live.series.json",
        _sample_batch_record("batch-live", status="running", started_at="2026-12-04T15:00:00Z"),
    )

    class _FakeLiveBatch:
        def __init__(self, batch_id: str, data_folder: Path, status: str) -> None:
            self.batch_id = batch_id
            self.data_folder = data_folder
            self._status = status

        def to_dict(self) -> dict[str, object]:
            return _sample_batch_record(
                self.batch_id,
                status=self._status,
                started_at="2026-12-04T15:00:00Z",
                games_completed=7,
            )

    manager = SimulationBatchManager()
    # Register one live batch in store_a and another in store_b
    manager._batches["batch-live"] = _FakeLiveBatch("batch-live", store_a, "running")  # type: ignore[assignment]
    manager._batches["batch-other"] = _FakeLiveBatch("batch-other", store_b, "running")  # type: ignore[assignment]

    rows_a = manager.list_batches(store_a)
    assert [row["batch_id"] for row in rows_a] == ["batch-live"]
    assert rows_a[0]["status"] == "running"  # live state wins over disk "interrupted"
    assert rows_a[0]["games_completed"] == 7

    rows_b = manager.list_batches(store_b)
    assert [row["batch_id"] for row in rows_b] == ["batch-other"]


def test_web_batch_endpoints_surface_persisted_batches_after_restart(tmp_path: Path) -> None:
    """``GET /api/simulations/batches`` and ``GET /api/simulations/batch/{id}`` return persisted
    disk records with consistent fail-closed status after a server restart."""
    store = StudioStore.open(tmp_path)
    store.close()

    _write_series(
        tmp_path,
        "batch-persisted-done.series.json",
        _sample_batch_record(
            "batch-persisted-done",
            status="completed",
            started_at="2026-12-04T17:18:22Z",
        ),
    )
    _write_series(
        tmp_path,
        "batch-persisted-orphan.series.json",
        _sample_batch_record(
            "batch-persisted-orphan",
            status="running",
            started_at="2026-12-04T18:00:00Z",
            games_completed=3,
        ),
    )

    app = create_app(tmp_path)
    client = TestClient(app)

    list_res = client.get("/api/simulations/batches", headers={"X-Studio": "1"})
    assert list_res.status_code == 200
    items = list_res.json()
    assert [item["batch_id"] for item in items] == [
        "batch-persisted-orphan",
        "batch-persisted-done",
    ]
    assert items[0]["status"] == "interrupted"
    assert items[1]["status"] == "completed"

    single_res = client.get(
        "/api/simulations/batch/batch-persisted-orphan",
        headers={"X-Studio": "1"},
    )
    assert single_res.status_code == 200
    assert single_res.json()["status"] == "interrupted"


def test_list_batches_never_evicts_live_pending_or_resumed_older_running_batches(
    tmp_path: Path,
) -> None:
    """P2-1: Live ``pending`` (``started_at=None``) and resumed ``running`` (older
    ``started_at``) batches stay ahead of completed disk records and are not evicted by ``limit``."""
    for idx in range(5):
        _write_series(
            tmp_path,
            f"batch-hist-{idx}.series.json",
            _sample_batch_record(
                f"batch-hist-{idx}",
                status="completed",
                started_at=f"2026-12-04T18:0{idx}:00Z",
            ),
        )

    class _FakeActiveBatch:
        def __init__(self, batch_id: str, status: str, started_at: str | None) -> None:
            self.batch_id = batch_id
            self.data_folder = tmp_path
            self._status = status
            self._started_at = started_at

        def to_dict(self) -> dict[str, object]:
            rec = _sample_batch_record(
                self.batch_id,
                status=self._status,
                started_at=self._started_at or "",
            )
            rec["started_at"] = self._started_at
            return rec

    manager = SimulationBatchManager()
    manager._batches["batch-pending"] = _FakeActiveBatch("batch-pending", "pending", None)  # type: ignore[assignment]
    manager._batches["batch-resumed"] = _FakeActiveBatch(
        "batch-resumed", "running", "2026-12-01T00:00:00Z"
    )  # type: ignore[assignment]

    rows = manager.list_batches(tmp_path, limit=3)
    assert len(rows) == 3
    assert [row["batch_id"] for row in rows[:2]] == ["batch-resumed", "batch-pending"]
    assert rows[2]["batch_id"] == "batch-hist-4"


def test_list_batches_zero_or_negative_limit_returns_empty(tmp_path: Path) -> None:
    """P2-2: ``limit <= 0`` fails closed to ``[]`` instead of Python negative slicing."""
    _write_series(
        tmp_path,
        "batch-one.series.json",
        _sample_batch_record("batch-one", status="completed"),
    )

    class _FakeLive:
        def __init__(self) -> None:
            self.data_folder = tmp_path

        def to_dict(self) -> dict[str, object]:
            return _sample_batch_record("batch-live", status="running")

    manager = SimulationBatchManager()
    manager._batches["batch-live"] = _FakeLive()  # type: ignore[assignment]

    assert manager.list_batches(tmp_path, limit=0) == []
    assert manager.list_batches(tmp_path, limit=-1) == []
    assert manager.list_batches(limit=0) == []
    assert manager.list_batches(limit=-1) == []


def test_symlink_series_json_is_rejected_by_list_and_single_batch_endpoints(
    tmp_path: Path,
) -> None:
    """P2-3: Symlinked ``*.series.json`` files pointing outside ``games_folder`` are rejected."""
    store_dir = tmp_path / "store"
    store = StudioStore.open(store_dir)
    store.close()

    outside = tmp_path / "outside.json"
    outside.write_text(
        json.dumps(_sample_batch_record("batch-sym", status="completed")),
        encoding="utf-8",
    )
    gdir = games_folder(store_dir)
    gdir.mkdir(parents=True, exist_ok=True)
    link = gdir / "batch-sym.series.json"
    link.symlink_to(outside)

    manager = SimulationBatchManager()
    assert manager.list_batches(store_dir) == []

    app = create_app(store_dir)
    client = TestClient(app)
    assert client.get("/api/simulations/batches", headers={"X-Studio": "1"}).json() == []
    assert (
        client.get("/api/simulations/batch/batch-sym", headers={"X-Studio": "1"}).status_code == 404
    )


def test_r2_03_series_cancelled_before_first_game_finishes_persists_record(tmp_path: Path) -> None:
    """R2-03: cancelling before the first game finishes still writes ``<id>.series.json``."""
    store_dir = tmp_path / "store"
    StudioStore.open(store_dir).close()
    record_path = games_folder(store_dir) / "batch-r203.series.json"
    saw_record_mid_game: list[bool] = []
    batch_holder: list[BatchSimulation] = []

    def _cancel_on_first(*_args: object, **_kwargs: object) -> dict[str, object]:
        saw_record_mid_game.append(record_path.is_file())
        batch_holder[0].cancel()
        return {"status": "aborted", "failure_class": "Cancelled", "seed": 1}

    batch = BatchSimulation(
        "batch-r203",
        store_dir,
        "chulane",
        "rev1",
        "precon",
        [],
        [1, 2],
        game_executor=_cancel_on_first,
        workers=1,
        games_per_jvm=1,
    )
    batch_holder.append(batch)
    batch.run_worker(store_factory=None)

    assert saw_record_mid_game == [True]
    assert record_path.is_file()
    saved = json.loads(record_path.read_text(encoding="utf-8"))
    assert saved["status"] == "cancelled"
    loaded = SimulationBatchManager().list_batches(store_dir)
    assert [row["batch_id"] for row in loaded] == ["batch-r203"]
    assert loaded[0]["status"] == "cancelled"
