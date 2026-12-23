"""Rows run side by side without sharing a runtime directory, and report in declared order."""

from __future__ import annotations

import threading
from pathlib import Path

import pytest

from commander_lab.qualification.current_boundary import bridge_launcher, row_pool

ROWS = tuple(f"ROW-{number}" for number in range(7))


@pytest.fixture(autouse=True)
def runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(bridge_launcher, "resolve_engine_working_directory", lambda _cwd: tmp_path)
    monkeypatch.delenv(row_pool.WORKERS_VARIABLE, raising=False)
    return tmp_path / "current-boundary"


def test_results_keep_the_declared_order_when_later_rows_finish_first() -> None:
    last_done = threading.Event()

    def run_row(fixture_id: str) -> str:
        if fixture_id == ROWS[1]:
            assert last_done.wait(20), "the rows did not run side by side"
        if fixture_id == ROWS[-1]:
            last_done.set()
        return fixture_id.lower()

    results = row_pool.run_rows(ROWS, run_row, workers=3)
    assert list(results.items()) == [(row, row.lower()) for row in ROWS]


def test_two_rows_never_share_a_runtime_directory_and_all_have_the_card_database(
    runtime: Path,
) -> None:
    guard = threading.Lock()
    busy: set[Path] = set()
    seen: dict[str, Path] = {}
    together = threading.Barrier(3, timeout=20)

    def run_row(fixture_id: str) -> None:
        directory = bridge_launcher.candidate_runtime_cwd("xmage")
        with guard:
            assert directory not in busy
            busy.add(directory)
        if fixture_id == ROWS[0]:
            (directory / "db").mkdir()
            (directory / "db" / "cards").write_text("built by the first row", encoding="utf-8")
        else:
            together.wait()
        assert (directory / "db" / "cards").read_text(encoding="utf-8") == "built by the first row"
        seen[fixture_id] = directory
        with guard:
            busy.remove(directory)

    row_pool.run_rows(ROWS, run_row, workers=3)
    assert seen[ROWS[0]] == runtime / "xmage"
    assert {seen[row] for row in ROWS[1:]} == {runtime / f"xmage-{slot}" for slot in (1, 2, 3)}
    assert bridge_launcher.candidate_runtime_cwd("xmage") == runtime / "xmage"


def test_an_outdated_database_of_an_earlier_run_is_replaced(runtime: Path) -> None:
    for name, text in (("xmage", "new"), ("xmage-1", "old"), ("xmage-2", "old")):
        (runtime / name / "db").mkdir(parents=True)
        (runtime / name / "db" / "cards").write_text(text, encoding="utf-8")

    def run_row(_fixture_id: str) -> str:
        directory = bridge_launcher.candidate_runtime_cwd("xmage")
        return (directory / "db" / "cards").read_text(encoding="utf-8")

    assert set(row_pool.run_rows(ROWS, run_row, workers=2).values()) == {"new"}


def test_the_first_declared_failure_is_raised() -> None:
    def run_row(fixture_id: str) -> None:
        if fixture_id in ROWS[2:]:
            raise RuntimeError(fixture_id)

    with pytest.raises(RuntimeError, match=ROWS[2]):
        row_pool.run_rows(ROWS, run_row, workers=3)


def test_one_worker_stays_on_the_calling_thread() -> None:
    threads = row_pool.run_rows(ROWS, lambda _row: threading.current_thread(), workers=1)
    assert set(threads.values()) == {threading.current_thread()}


def test_the_worker_count_is_bounded_and_can_be_set(monkeypatch: pytest.MonkeyPatch) -> None:
    for processors, expected in ((None, 1), (1, 1), (4, 3), (64, 4)):
        monkeypatch.setattr(row_pool.os, "cpu_count", lambda value=processors: value)
        assert row_pool.worker_count() == expected
    monkeypatch.setenv(row_pool.WORKERS_VARIABLE, "2")
    assert row_pool.worker_count() == 2
    monkeypatch.setenv(row_pool.WORKERS_VARIABLE, "0")
    with pytest.raises(ValueError, match="at least 1"):
        row_pool.worker_count()
