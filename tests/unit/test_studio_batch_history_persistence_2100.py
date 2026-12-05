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
