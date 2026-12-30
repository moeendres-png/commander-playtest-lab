"""A card repository counts as ready only when an engine verified it (Refs #2568).

The engine is a small fake bridge process; no real XMage runs here.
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
    FULL_GAME_LANE,
    FULL_GAME_SHUTDOWN_GRACEFUL,
    FullGameProtocolError,
    _RawFullGameClient,
    ensure_shared_card_repository,
)
from commander_lab.models import RulesDeckInput
from tests.unit.card_repository_fixture import (
    DATABASE,
    H2_HEADER,
    MARKER,
    write_card_repository,
)

_BUILT = H2_HEADER + b"built-by-engine"


def _deck() -> RulesDeckInput:
    from commander_lab.studio.play import _with_hash

    return _with_hash(
        RulesDeckInput(
            deck_id="ready-deck",
            name="Ready Deck",
            commander_names=("Chulane, Teller of Tales",),
            mainboard=("Forest",) * 99,
            sideboard=(),
        )
    )


def _bridge(tmp_path: Path, *, on_import: str = "ok", name: str = "bridge") -> tuple[str, ...]:
    """A fake bridge. On import it notes what its ``db`` held and then writes its own.

    ``on_import``: ``ok``, ``refuse`` (error answer, clean shutdown) or ``crash``.
    """
    seen = tmp_path / f"{name}.seen"
    script = f"""
import json, os, pathlib, sys
for line in sys.stdin:
    req = json.loads(line)
    mt = req["message_type"]
    ok, errors, payload = True, [], {{}}
    if mt == "start_engine":
        payload = {{"lane": "{FULL_GAME_LANE}"}}
    elif mt == "import_deck":
        db = pathlib.Path("db") / "{DATABASE}"
        with open({str(seen)!r}, "a") as log:
            log.write((db.read_bytes().hex() if db.is_file() else "none") + "\\n")
        db.parent.mkdir(exist_ok=True)
        db.write_bytes({_BUILT!r})
        if {on_import!r} == "crash":
            os._exit(2)
        if {on_import!r} == "refuse":
            ok, errors = False, [{{"code": "deck_import_failed", "message": "no"}}]
    resp = {{"protocol_version": req["protocol_version"], "request_id": req["request_id"],
            "success": ok, "status": "ok" if ok else "error", "payload": payload,
            "errors": errors}}
    sys.stdout.write(json.dumps(resp) + "\\n")
    sys.stdout.flush()
    if mt == "shutdown_engine":
        break
"""
    path = tmp_path / f"{name}.py"
    path.write_text(script, encoding="utf-8")
    return (sys.executable, str(path), "full-game")


def _seen(tmp_path: Path, name: str = "bridge") -> list[str]:
    log = tmp_path / f"{name}.seen"
    return log.read_text().split() if log.is_file() else []


def _warm(command: tuple[str, ...], shared: Path) -> bool:
    return ensure_shared_card_repository(command, deck=_deck(), cwd=shared, timeout_seconds=30.0)


def _client(shared: Path, command: tuple[str, ...] = ("java", "full-game")) -> _RawFullGameClient:
    return _RawFullGameClient(command, cwd=shared, private_card_repository=True)


def _play(client: _RawFullGameClient) -> None:
    with client:
        client.request("start_engine")
        client.request("import_deck", {})


def _empty(db: Path) -> None:
    db.mkdir(parents=True)
    (db / DATABASE).write_bytes(b"")


def _empty_with_marker(db: Path) -> None:
    _empty(db)
    stat = (db / DATABASE).stat()
    (db / MARKER).write_text(f"{stat.st_size}:{stat.st_mtime_ns}", encoding="utf-8")


def _not_h2(db: Path) -> None:
    write_card_repository(db).write_bytes(b"garbage")


def _truncated(db: Path) -> None:
    write_card_repository(db, b"x" * 100).write_bytes(H2_HEADER)


def _no_marker(db: Path) -> None:
    write_card_repository(db, ready=False)


@pytest.mark.parametrize("state", [_empty, _empty_with_marker, _not_h2, _truncated, _no_marker])
def test_an_unverified_shared_repository_is_rebuilt_once(tmp_path: Path, state: Any) -> None:
    shared = tmp_path / "engine"
    state(shared / "db")
    command = _bridge(tmp_path)

    assert _warm(command, shared) is True
    assert (shared / "db" / DATABASE).read_bytes() == _BUILT
    assert _seen(tmp_path) == ["none"], "the warm-up builds from nothing, never from a suspect file"
    assert _warm(command, shared) is False, "one extra warm-up, not an endless one"
    assert len(_seen(tmp_path)) == 1


@pytest.mark.parametrize("on_import", ["refuse", "crash"])
def test_a_failed_warm_up_keeps_the_old_repository(tmp_path: Path, on_import: str) -> None:
    shared = tmp_path / "engine"
    old = write_card_repository(shared / "db", b"old-good", ready=False).read_bytes()

    with pytest.raises(FullGameProtocolError):
        _warm(_bridge(tmp_path, on_import=on_import), shared)

    assert (shared / "db" / DATABASE).read_bytes() == old
    assert not (shared / "db" / MARKER).exists()


def test_a_slot_never_copies_an_empty_repository(tmp_path: Path) -> None:
    shared = tmp_path / "engine"
    _empty(shared / "db")

    _play(_client(shared, _bridge(tmp_path)))

    assert _seen(tmp_path) == ["none"]
    assert (shared / "db" / DATABASE).read_bytes() == _BUILT, "the built one replaces the empty"
    _play(_client(shared, _bridge(tmp_path)))
    assert _seen(tmp_path)[-1] == _BUILT.hex()


def test_an_unverified_repository_is_copied_but_not_taken_as_current(tmp_path: Path) -> None:
    """Parallel paths without a warm-up must not all scan from nothing on an existing install."""
    shared = tmp_path / "engine"
    old = write_card_repository(shared / "db", b"old-good", ready=False).read_bytes()
    client = _client(shared)

    slot = Path(str(client._prepare_private_directory()))

    assert (slot / "db" / DATABASE).read_bytes() == old
    assert not (slot / "db.source").exists()
    client._release_private_directory(FULL_GAME_SHUTDOWN_GRACEFUL)
    assert (shared / "db" / DATABASE).read_bytes() == old, "nothing was verified, nothing moves"


def test_a_game_in_the_shared_directory_keeps_the_repository_ready(tmp_path: Path) -> None:
    """H2 rewrites its file when a game closes it; the marker follows a verified run."""
    shared = tmp_path / "engine"
    write_card_repository(shared / "db", b"before-the-game")
    command = _bridge(tmp_path)

    _play(_RawFullGameClient(command, cwd=shared))

    assert _warm(command, shared) is False
    assert len(_seen(tmp_path)) == 1


def test_a_refused_import_does_not_publish_the_slot_repository(tmp_path: Path) -> None:
    shared = tmp_path / "engine"
    with pytest.raises(FullGameProtocolError):
        _play(_client(shared, _bridge(tmp_path, on_import="refuse")))

    assert not (shared / "db" / DATABASE).exists()


def test_a_repository_held_open_on_windows_is_replaced_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = tmp_path / "engine"
    old = write_card_repository(shared / "db", b"old-good", ready=False).read_bytes()
    command = _bridge(tmp_path)
    real_replace = os.replace
    target = (shared / "db" / DATABASE).resolve()

    def held(source: Any, destination: Any) -> None:
        if Path(destination).resolve() == target:
            raise PermissionError(errno.EACCES, "file is in use")
        real_replace(source, destination)

    monkeypatch.setattr(os, "replace", held)
    assert _warm(command, shared) is False
    assert (shared / "db" / DATABASE).read_bytes() == old

    monkeypatch.setattr(os, "replace", real_replace)
    assert _warm(command, shared) is True
    assert (shared / "db" / DATABASE).read_bytes() == _BUILT
    assert _seen(tmp_path) == ["none", _BUILT.hex()], "the slot kept what it had built"


def test_a_verified_repository_locked_by_a_running_engine_stays_ready(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = tmp_path / "engine"
    write_card_repository(shared / "db")
    write_card_repository(shared / "private" / "seed" / "db")  # slots have a source
    (shared / "private" / "seed" / "seed.source").write_text(
        full_game._seed_version(shared / "db"), encoding="utf-8"
    )
    real_open = Path.open

    def locked(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.name == DATABASE:
            exc = PermissionError(errno.EACCES, "locked")
            exc.winerror = 32  # type: ignore[attr-defined]
            raise exc
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(full_game.sys, "platform", "win32")
    monkeypatch.setattr(Path, "open", locked)

    assert full_game.card_repository_ready(shared / "db") is True
    assert _warm(("java", "full-game"), shared) is False


def test_unreadable_repository_is_not_ready_on_posix_or_windows_access_denied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # POSIX EACCES on reading DB must never count as ready
    shared_posix = tmp_path / "posix_engine"
    write_card_repository(shared_posix / "db")
    real_open = Path.open

    def posix_denied(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.name == DATABASE and self.parent == shared_posix / "db":
            raise PermissionError(errno.EACCES, "permission denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(full_game.sys, "platform", "linux")
    monkeypatch.setattr(Path, "open", posix_denied)
    assert full_game.card_repository_ready(shared_posix / "db") is False

    # Windows ERROR_ACCESS_DENIED (winerror=5) must also return False
    shared_win = tmp_path / "win_engine"
    write_card_repository(shared_win / "db")

    def win_denied(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.name == DATABASE and self.parent == shared_win / "db":
            exc = PermissionError(errno.EACCES, "access denied")
            exc.winerror = 5  # type: ignore[attr-defined]
            raise exc
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(full_game.sys, "platform", "win32")
    monkeypatch.setattr(Path, "open", win_denied)
    assert full_game.card_repository_ready(shared_win / "db") is False

    # Restore real open for short-header and oversized-marker checks
    monkeypatch.setattr(Path, "open", real_open)
    short_db = tmp_path / "short_engine" / "db"
    short_db.mkdir(parents=True, exist_ok=True)
    short_file = short_db / DATABASE
    short_file.write_bytes(b"H:2")
    st = short_file.stat()
    (short_db / MARKER).write_text(f"{st.st_size}:{st.st_mtime_ns}", encoding="utf-8")
    assert full_game.card_repository_ready(short_db) is False

    big_marker_db = tmp_path / "big_marker_engine" / "db"
    write_card_repository(big_marker_db)
    (big_marker_db / MARKER).write_bytes(b"0" * 200)
    assert full_game.card_repository_ready(big_marker_db) is False


def test_an_unreadable_marker_is_not_taken_for_a_locked_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = tmp_path / "engine"
    write_card_repository(shared / "db", ready=False)
    real_open = Path.open

    def refused(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == shared.resolve() / "db" / MARKER:
            raise PermissionError(errno.EACCES, "denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", refused)

    _warm(_bridge(tmp_path), shared)

    assert _seen(tmp_path) == ["none"], "an unreadable marker vouches for nothing"
    assert (shared / "db" / DATABASE).read_bytes() == _BUILT


class _LockedRead:
    """A Windows byte-range lock: open() succeeds, read() fails with ``winerror`` None."""

    def __enter__(self) -> _LockedRead:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, size: int = -1) -> bytes:
        raise PermissionError(errno.EACCES, "Permission denied")


def test_a_read_locked_repository_on_windows_keeps_its_marker_and_is_not_copied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = (tmp_path / "engine").resolve()
    database = write_card_repository(shared / "db")
    built = write_card_repository(tmp_path / "built" / "db", _BUILT).parent
    real_open = Path.open

    def locked(self: Path, *args: Any, **kwargs: Any) -> Any:
        return _LockedRead() if self == database else real_open(self, *args, **kwargs)

    monkeypatch.setattr(full_game.sys, "platform", "win32")
    monkeypatch.setattr(Path, "open", locked)

    assert full_game.card_repository_ready(shared / "db") is True
    full_game._promote_card_repository(built, shared / "db")
    assert (shared / "db" / MARKER).is_file()
    client = _client(shared)
    slot = Path(str(client._prepare_private_directory()))
    assert not (slot / "db").exists(), "a locked repository cannot be copied"
    client._release_private_directory(FULL_GAME_SHUTDOWN_GRACEFUL)

    # a denial of open() is no lock; a failing replace then leaves the matching marker alone
    def denied(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == database:
            raise PermissionError(errno.EACCES, "denied")
        return real_open(self, *args, **kwargs)

    def held(source: Any, destination: Any) -> None:
        raise PermissionError(errno.EACCES, "file is in use")

    monkeypatch.setattr(Path, "open", denied)
    monkeypatch.setattr(os, "replace", held)
    assert full_game.card_repository_ready(shared / "db") is False
    full_game._promote_card_repository(built, shared / "db")
    assert (shared / "db" / MARKER).is_file()


def _engine_holds(monkeypatch: pytest.MonkeyPatch, database: Path) -> None:
    """A running engine locks ``database`` (Windows): its header cannot be read."""
    real_state = full_game._h2_header_state
    monkeypatch.setattr(
        full_game,
        "_h2_header_state",
        lambda path: None if path == database else real_state(path),
    )


def test_a_locked_repository_is_warmed_up_and_the_other_slots_start_from_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = (tmp_path / "engine").resolve()
    _engine_holds(monkeypatch, write_card_repository(shared / "db"))
    command = _bridge(tmp_path)

    assert _warm(command, shared) is True
    assert _seen(tmp_path) == ["none"]
    assert _warm(command, shared) is False, "one warm-up while the lock lasts"

    first, second = _client(shared), _client(shared)
    slots = [Path(str(c._prepare_private_directory())) for c in (first, second)]
    assert [(slot / "db" / DATABASE).read_bytes() for slot in slots] == [_BUILT, _BUILT]
    for client in (first, second):
        client._release_private_directory(FULL_GAME_SHUTDOWN_GRACEFUL)


def test_a_cut_off_slot_copy_is_removed_while_the_repository_is_locked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = (tmp_path / "engine").resolve()
    _engine_holds(monkeypatch, write_card_repository(shared / "db"))
    partial = write_card_repository(shared / "private" / "slot-0" / "db", ready=False)
    partial.write_bytes(H2_HEADER)
    client = _client(shared)

    slot = Path(str(client._prepare_private_directory()))

    assert not (slot / "db").exists()
    client._release_private_directory(FULL_GAME_SHUTDOWN_GRACEFUL)


def test_a_locked_unverified_repository_builds_a_versioned_seed_and_slots_copy_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = (tmp_path / "engine").resolve()
    _engine_holds(monkeypatch, write_card_repository(shared / "db", ready=False))
    command = _bridge(tmp_path)

    assert _warm(command, shared) is True
    assert _seen(tmp_path) == ["none"]
    assert (shared / "private" / "seed" / "seed.source").read_text(
        encoding="utf-8"
    ) == full_game._seed_version(shared / "db")
    assert _warm(command, shared) is False, "seed exists for locked unverified repo"

    slot_client = _client(shared)
    slot = Path(str(slot_client._prepare_private_directory()))
    assert (slot / "db" / DATABASE).read_bytes() == _BUILT
    slot_client._release_private_directory(FULL_GAME_SHUTDOWN_GRACEFUL)


def test_stale_seed_is_ignored_and_removed_once_shared_repository_is_ready_and_unlocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = (tmp_path / "engine").resolve()
    database = write_card_repository(shared / "db", b"v1")
    seed_dir = shared / "private" / "seed"
    write_card_repository(seed_dir / "db", b"old-seed")
    (seed_dir / "seed.source").write_text("ready:wrong-version", encoding="utf-8")

    # Locked shared DB must NOT copy a seed whose seed.source does not match.
    _engine_holds(monkeypatch, database)
    client = _client(shared)
    slot = Path(str(client._prepare_private_directory()))
    assert not (slot / "db").exists()
    client._release_private_directory(FULL_GAME_SHUTDOWN_GRACEFUL)

    # Once unlocked and ready, ensure_shared_card_repository removes the obsolete seed under lock.
    monkeypatch.setattr(full_game, "_h2_header_state", lambda path: True)
    assert _warm(("java", "full-game"), shared) is False
    assert not seed_dir.exists()


def test_posix_eacces_is_not_treated_as_locked_and_mid_copy_seed_removal_fails_soft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = (tmp_path / "engine").resolve()
    db_dir = shared / "db"
    write_card_repository(db_dir)
    real_open = Path.open

    def posix_denied(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == db_dir / DATABASE:
            raise PermissionError(errno.EACCES, "denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(full_game.sys, "platform", "linux")
    monkeypatch.setattr(Path, "open", posix_denied)
    assert full_game._shared_db_locked(db_dir) is False
    monkeypatch.setattr(Path, "open", real_open)

    # Unverified seed version is bound to the configured engine pin, not a static literal.
    unverified_dir = tmp_path / "unverified" / "db"
    write_card_repository(unverified_dir, ready=False)
    assert full_game._seed_version(unverified_dir).startswith("unverified:")

    # Concurrent removal between _seed_ready and copytree cleans up partial dir and returns False.
    seed_root = shared / "private" / "seed"
    write_card_repository(seed_root / "db", b"seed")
    expected = full_game._seed_version(db_dir)
    (seed_root / "seed.source").write_text(expected, encoding="utf-8")

    def vanish(source: Path, destination: Path) -> None:
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "partial").write_bytes(b"half")
        raise FileNotFoundError("seed removed mid-copy")

    monkeypatch.setattr(full_game, "_copy_card_repository", vanish)
    dest = tmp_path / "slot" / "db"
    assert full_game._try_copy_seed(seed_root, expected, dest) is False
    assert not dest.exists()


def test_paired_comparison_warms_up_shared_repository_for_parallel_workers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import paired_comparison

    calls: list[tuple[tuple[str, ...], str]] = []

    def fake_ensure(
        command: Any, *, deck: Any, cwd: Any = None, timeout_seconds: float = 0.0
    ) -> bool:
        calls.append((tuple(command), deck.deck_id))
        return False

    monkeypatch.setattr(full_game, "ensure_shared_card_repository", fake_ensure)
    base = _deck()
    paired_comparison._warm_shared_card_repository(tmp_path, ("java", "full-game"), base)
    assert calls == [(("java", "full-game"), "ready-deck")]


def test_play_recorded_games_and_game_pool_warm_up_shared_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from types import SimpleNamespace

    from commander_lab.studio import game_pool, play_batch

    warmed: list[tuple[tuple[str, ...] | None, str | None, Path | None]] = []

    def fake_warm(
        data_folder: Path,
        command: Any = None,
        *,
        deck: Any = None,
        deck_path: Path | None = None,
    ) -> bool:
        warmed.append(
            (
                tuple(command) if command is not None else None,
                getattr(deck, "deck_id", None),
                deck_path,
            )
        )
        return False

    # 1. play_recorded_games with private_card_repository=True warms once before BatchRecordingRunner
    class _FakeBatchRunner:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.command = kwargs["command"]

        def run_batch(self, scenarios: Any, **kwargs: Any) -> list[Any]:
            return ["ok" for _ in scenarios]

        def recorder_of(self, scenario_id: str) -> Any:
            return scenario_id

    monkeypatch.setattr(play_batch, "warm_shared_card_repository", fake_warm)
    monkeypatch.setattr(play_batch, "BatchRecordingRunner", _FakeBatchRunner)
    monkeypatch.setattr(play_batch, "load_decks", lambda _paths: [_deck()])
    monkeypatch.setattr(
        play_batch, "close_recorded_game", lambda _rec, _out: {"game_id": "g1", "status": "ok"}
    )
    monkeypatch.setattr(
        play_batch,
        "prepare_game",
        lambda *a, **kw: SimpleNamespace(
            scenario=SimpleNamespace(scenario_id="s1"),
            decks=(),
            pilots=None,
            game_id="g1",
            header={"game_id": "g1"},
            pilot_binding=None,
            policy=None,
        ),
    )
    play_batch.play_recorded_games(
        tmp_path,
        [tmp_path / "d.json"],
        [play_batch.SeriesGame(1, "g1")],
        private_card_repository=True,
        command=("java", "full-game"),
    )
    assert warmed == [(("java", "full-game"), "ready-deck", None)]

    # warm_shared_repository=False suppresses redundant chunk warm-ups.
    warmed.clear()
    play_batch.play_recorded_games(
        tmp_path,
        [tmp_path / "d.json"],
        [play_batch.SeriesGame(1, "g1")],
        private_card_repository=True,
        command=("java", "full-game"),
        warm_shared_repository=False,
    )
    assert warmed == []

    # 2. GamePool skips setting _warmed on empty deck_paths and warms on first real task.
    warmed.clear()
    pool = game_pool.GamePool(
        data_folder=tmp_path,
        workers=2,
        command=("java", "full-game"),
        private_card_repository=True,
    )
    empty_task = SimpleNamespace(task_id="t0", game_id="g0", deck_paths=(), to_wire=lambda: {})
    real_task = SimpleNamespace(
        task_id="t1", game_id="g1", deck_paths=(str(tmp_path / "d.json"),), to_wire=lambda: {}
    )
    monkeypatch.setattr(pool, "_idle_worker", lambda _limit: None)
    monkeypatch.setattr(pool, "_drain_events", lambda **_kw: None)
    monkeypatch.setattr(
        pool,
        "_events",
        SimpleNamespace(get=lambda timeout=0: (_ for _ in ()).throw(AssertionError("stop"))),
    )
    with pytest.raises(AssertionError, match="stop"):
        pool.run([empty_task])  # type: ignore[list-item]
    assert warmed == [] and pool._warmed is False
    with pytest.raises(AssertionError, match="stop"):
        pool.run([real_task])  # type: ignore[list-item]
    assert warmed == [(("java", "full-game"), None, tmp_path / "d.json")]
    assert pool._warmed is True


def test_warm_shared_card_repository_handles_deck_path_and_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from commander_lab.studio import play_batch

    seen: list[str] = []
    bad_path = tmp_path / "bad.json"
    bad_path.write_text("{}", encoding="utf-8")

    # Invalid deck_path fails soft and logs class name without aborting workers.
    assert (
        play_batch.warm_shared_card_repository(tmp_path, ("java", "full-game"), deck_path=bad_path)
        is False
    )
    assert "shared card repository warm-up skipped:" in capsys.readouterr().err

    # Empty command returns False without invoking ensure_shared_card_repository.
    monkeypatch.setattr(play_batch, "engine_command", lambda _folder: None)
    monkeypatch.setattr(
        full_game,
        "ensure_shared_card_repository",
        lambda *_a, **kw: seen.append(kw["deck"].deck_id) or True,
    )
    assert play_batch.warm_shared_card_repository(tmp_path, None, deck=_deck()) is False
    assert seen == []

    # Valid deck_path loads snapshot and invokes ensure_shared_card_repository.
    monkeypatch.setattr(
        "commander_lab.engine.rules.project.load_rules_deck_snapshot",
        lambda _path: _deck(),
    )
    assert (
        play_batch.warm_shared_card_repository(tmp_path, ("java", "full-game"), deck_path=bad_path)
        is True
    )
    assert seen == ["ready-deck"]


@pytest.mark.parametrize("content", ["[]", '"text"', "null", '{"primary_engine": []}'])
def test_seed_version_names_a_wrong_json_type_in_the_engine_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    """Refs #2590: the readers catch ValueError, never AttributeError."""
    fake_root = tmp_path / "repo"
    (fake_root / "config").mkdir(parents=True)
    (fake_root / "config" / "rules_engines.json").write_text(content, encoding="utf-8")
    monkeypatch.setattr(
        full_game,
        "__file__",
        str(fake_root / "src" / "commander_lab" / "engine" / "rules" / "full_game.py"),
    )
    with pytest.raises(ValueError, match="engine pin"):
        full_game._seed_version(tmp_path / "no-repository")
