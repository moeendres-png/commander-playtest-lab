"""A worker slot is freed by a failed start and lock errors fail closed (Refs #2568).

The engine is a small fake process or none at all; no real XMage runs here.
"""

from __future__ import annotations

import errno
import os
import sys
from pathlib import Path
from typing import Any

import pytest

from commander_lab.engine.rules import full_game
from commander_lab.engine.rules.full_game import (
    _CARD_REPO_WARMUP_LOCK_FILE,
    FULL_GAME_SHUTDOWN_GRACEFUL,
    PRIVATE_ENGINE_DIRECTORY,
    FullGameProtocolError,
    _lock_slot,
    _RawFullGameClient,
    _unlock_slot,
    ensure_shared_card_repository,
)
from commander_lab.models import RulesDeckInput
from tests.unit.card_repository_fixture import write_card_repository


def _client(shared: Path, command: tuple[str, ...] = ("java", "full-game")) -> _RawFullGameClient:
    return _RawFullGameClient(command, cwd=shared, private_card_repository=True)


def _deck() -> RulesDeckInput:
    from commander_lab.studio.play import _with_hash

    return _with_hash(
        RulesDeckInput(
            deck_id="slot-deck",
            name="Slot Deck",
            commander_names=("Chulane, Teller of Tales",),
            mainboard=("Forest",) * 99,
            sideboard=(),
        )
    )


def _free_slots(shared: Path) -> str:
    client = _client(shared)
    name = Path(str(client._prepare_private_directory())).name
    client._release_private_directory(FULL_GAME_SHUTDOWN_GRACEFUL)
    return name


def test_a_start_that_cannot_launch_frees_its_slot(tmp_path: Path) -> None:
    shared = tmp_path / "engine"
    write_card_repository(shared / "db")
    command = (str(tmp_path / "no-such-java"), "full-game")

    for _ in range(3):
        client = _client(shared, command)  # kept alive: nothing closes a failed start
        with pytest.raises(FullGameProtocolError) as error:
            client.start()
        assert error.value.code == "BRIDGE_START_FAILED"
        assert _free_slots(shared) == "slot-0"

    root = shared / PRIVATE_ENGINE_DIRECTORY
    assert sorted(path.name for path in root.iterdir() if path.is_dir()) == ["slot-0"]


def test_a_start_that_fails_after_the_launch_stops_the_process_and_frees_the_slot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = tmp_path / "engine"
    write_card_repository(shared / "db")
    client = _client(shared, (sys.executable, "-c", "import time; time.sleep(60)", "full-game"))
    started: list[Any] = []
    real_popen = full_game.subprocess.Popen

    def popen(*args: Any, **kwargs: Any) -> Any:
        process = real_popen(*args, **kwargs)
        started.append(process)
        return process

    class NoThread:
        def __init__(self, **_kwargs: Any) -> None:
            pass

        def start(self) -> None:
            raise RuntimeError("can't start new thread")

    monkeypatch.setattr(full_game.subprocess, "Popen", popen)
    monkeypatch.setattr(full_game.threading, "Thread", NoThread)

    with pytest.raises(RuntimeError):
        client.start()
    monkeypatch.undo()

    assert started[0].poll() is not None
    assert _free_slots(shared) == "slot-0"


def _no_locks_after(calls: list[int], limit: int = 5) -> Any:
    def lock(descriptor: int) -> None:
        calls.append(descriptor)
        if len(calls) <= limit:
            raise OSError(errno.ENOLCK, "no locks available")

    return lock


def test_a_file_system_without_locks_fails_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(full_game, "_lock_slot", _no_locks_after(calls))
    client = _client(tmp_path / "engine")

    with pytest.raises(OSError, match="no locks available"):
        client._prepare_private_directory()

    assert len(calls) == 1

    calls.clear()
    with pytest.raises(full_game.FullGameProtocolError) as exc_info:
        client.start()
    assert exc_info.value.code == "BRIDGE_START_FAILED"
    assert len(calls) == 1
    assert full_game._is_lock_taken(BlockingIOError()) is True


def test_a_file_system_without_locks_fails_the_warm_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(full_game, "_lock_slot", _no_locks_after(calls))

    with pytest.raises(OSError, match="no locks available"):
        ensure_shared_card_repository(
            ("java", "full-game"), deck=_deck(), cwd=tmp_path / "engine", timeout_seconds=1.0
        )

    assert len(calls) == 1


def test_a_held_slot_still_moves_on_to_the_next(tmp_path: Path) -> None:
    shared = tmp_path / "engine"
    root = shared / PRIVATE_ENGINE_DIRECTORY
    root.mkdir(parents=True)
    descriptor = os.open(root / "slot-0.lock", os.O_RDWR | os.O_CREAT, 0o600)
    _lock_slot(descriptor)
    try:
        assert _free_slots(shared) == "slot-1"
    finally:
        _unlock_slot(descriptor)
        os.close(descriptor)
    assert not (shared / _CARD_REPO_WARMUP_LOCK_FILE).exists()
