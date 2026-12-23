"""Runs independent qualification rows side by side, each on its own engine process.

Every row already starts a fresh engine process, so a row cannot see another row's game. The
one thing the processes shared was the runtime directory with the card database: its first
process owns the file, and the others would lose their connection when that process ends.
Each worker therefore gets a runtime directory of its own with a copy of the database (about
260 MB). Its name carries the process id, so two runs never touch each other's copy, and it is
removed at the end. Only a killed run leaves its ``xmage-<pid>-<n>`` directories behind.

Results come back in the declared order, and an error is raised for the first declared row that
failed, so the documents do not depend on which row finished first.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import bridge_launcher

WORKERS_VARIABLE = "COMMANDER_LAB_QUALIFICATION_WORKERS"
_CARD_DATABASE = Path("db")


def worker_count() -> int:
    """Engine processes at a time: the override, else one less than the processors, at most 4."""
    configured = os.environ.get(WORKERS_VARIABLE)
    if configured is not None:
        workers = int(configured)
        if workers < 1:
            raise ValueError(f"{WORKERS_VARIABLE} must be at least 1, got {configured!r}")
        return workers
    return max(1, min(4, (os.cpu_count() or 1) - 1))


def _copy_database(slot: str) -> None:
    """Create one worker's runtime directory with a copy of the current card database."""
    shared = bridge_launcher.candidate_runtime_cwd("xmage")
    private = bridge_launcher.candidate_runtime_cwd("xmage", slot)
    shutil.rmtree(private / _CARD_DATABASE, ignore_errors=True)
    if (shared / _CARD_DATABASE).is_dir():
        shutil.copytree(shared / _CARD_DATABASE, private / _CARD_DATABASE)


def run_rows[T](
    fixture_ids: Sequence[str], run_row: Callable[[str], T], *, workers: int | None = None
) -> dict[str, T]:
    """``{fixture_id: run_row(fixture_id)}`` in the order of ``fixture_ids``; each id runs once.

    The first row runs alone: on a new machine it builds the card database the workers copy.
    """
    limit = worker_count() if workers is None else workers
    rows = tuple(dict.fromkeys(fixture_ids))
    if limit <= 1 or len(rows) <= 2:
        return {fixture_id: run_row(fixture_id) for fixture_id in rows}
    first, rest = rows[0], rows[1:]
    results = {first: run_row(first)}
    slots = [f"{os.getpid()}-{number}" for number in range(1, min(limit, len(rest)) + 1)]
    try:
        for slot in slots:
            _copy_database(slot)
        free = iter(slots)
        with ThreadPoolExecutor(
            max_workers=len(slots),
            thread_name_prefix="qualification-row",
            initializer=lambda: bridge_launcher.RUNTIME_SLOT.set(next(free)),
        ) as pool:
            futures = {fixture_id: pool.submit(run_row, fixture_id) for fixture_id in rest}
            try:
                for fixture_id, future in futures.items():
                    results[fixture_id] = future.result()
            except BaseException:
                pool.shutdown(wait=False, cancel_futures=True)
                raise
    finally:
        for slot in slots:
            shutil.rmtree(bridge_launcher.candidate_runtime_cwd("xmage", slot), ignore_errors=True)
    return results
