"""Discriminating tests for SIMULATE cold-start warm-up and chunk-start retry (Refs #2100)."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any, ClassVar

import pytest

from commander_lab.engine.rules import full_game
from commander_lab.engine.rules.full_game import (
    _CARD_REPO_WARMUP_LOCK_FILE,
    COLD_START_RETRY_ATTEMPTS,
    FULL_GAME_LANE,
    FULL_GAME_SHUTDOWN_GRACEFUL,
    XMAGE_CARD_REPOSITORY_FILE,
    FullGameProtocolError,
    XmageFullGameRunner,
    _lock_slot,
    _unlock_slot,
    ensure_shared_card_repository,
    is_cold_start_timeout,
)
from commander_lab.models import RulesDeckInput
from commander_lab.studio.simulations import BatchSimulation, SeriesEngine


class _FakeClient:
    instances: ClassVar[list[_FakeClient]] = []

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs
        self.requests: list[tuple[str, dict[str, Any] | None]] = []
        self.shutdown_disposition: str | None = None
        _FakeClient.instances.append(self)

    def __enter__(self) -> _FakeClient:
        return self

    def __exit__(self, *_args: object) -> None:
        self.shutdown_disposition = FULL_GAME_SHUTDOWN_GRACEFUL

    def request(self, message_type: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self.requests.append((message_type, payload))
        if message_type == "start_engine":
            return {"lane": FULL_GAME_LANE}
        return {}


def _valid_deck() -> RulesDeckInput:
    from commander_lab.studio.play import _with_hash

    return _with_hash(
        RulesDeckInput(
            deck_id="warmup-deck",
            name="Warmup Deck",
            commander_names=("Chulane, Teller of Tales",),
            mainboard=("Forest",) * 99,
            sideboard=(),
        )
    )


def test_is_cold_start_timeout_predicate() -> None:
    assert is_cold_start_timeout(FullGameProtocolError("timeout", code="BRIDGE_TIMEOUT")) is True
    assert is_cold_start_timeout(FullGameProtocolError("closed", code="BRIDGE_CLOSED")) is False
    assert is_cold_start_timeout(RuntimeError("BRIDGE_TIMEOUT")) is False


def test_chunk_first_game_cold_start_timeout_is_retried_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _FakeClient.instances = []
    monkeypatch.setattr(full_game, "_RawFullGameClient", _FakeClient)
    monkeypatch.setattr(full_game, "COLD_START_RETRY_BACKOFF_SECONDS", 0.0)

    runner = XmageFullGameRunner(("java", "-jar", "x.jar", "full-game"))
    monkeypatch.setattr(runner, "decision_policy", lambda scenario, *_: scenario)
    monkeypatch.setattr(
        XmageFullGameRunner,
        "_build_result",
        classmethod(lambda _cls, scenario, *_args, **_kw: ("ok", scenario)),
    )

    open_calls: list[str] = []

    def open_game(_client: Any, scenario: str, _decks: Any) -> dict[str, Any]:
        open_calls.append(scenario)
        if scenario == "s1000" and len(open_calls) == 1:
            raise FullGameProtocolError("cold import timeout", code="BRIDGE_TIMEOUT")
        return {}

    monkeypatch.setattr(runner, "_open_game", open_game)
    monkeypatch.setattr(runner, "_drive", lambda *_args, **_kw: (10, [], True))

    games: Any = [("s1000", (), ()), ("s1001", (), ())]
    outcomes = runner.run_batch(games)

    assert outcomes == [("ok", "s1000"), ("ok", "s1001")]
    assert open_calls == ["s1000", "s1000", "s1001"]
    assert len(_FakeClient.instances) == 2


def test_chunk_first_game_cold_start_timeout_fails_closed_after_retry_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _FakeClient.instances = []
    monkeypatch.setattr(full_game, "_RawFullGameClient", _FakeClient)
    monkeypatch.setattr(full_game, "COLD_START_RETRY_BACKOFF_SECONDS", 0.0)

    runner = XmageFullGameRunner(("java", "-jar", "x.jar", "full-game"))
    monkeypatch.setattr(runner, "decision_policy", lambda scenario, *_: scenario)
    monkeypatch.setattr(
        XmageFullGameRunner,
        "_build_result",
        classmethod(lambda _cls, scenario, *_args, **_kw: ("ok", scenario)),
    )

    attempts = 0

    def open_game(_client: Any, scenario: str, _decks: Any) -> dict[str, Any]:
        nonlocal attempts
        if scenario == "s1000":
            attempts += 1
            raise FullGameProtocolError("always cold timeout", code="BRIDGE_TIMEOUT")
        return {}

    monkeypatch.setattr(runner, "_open_game", open_game)
    monkeypatch.setattr(runner, "_drive", lambda *_args, **_kw: (10, [], True))

    games: Any = [("s1000", (), ()), ("s1001", (), ())]
    outcomes = runner.run_batch(games)

    assert attempts == COLD_START_RETRY_ATTEMPTS
    assert isinstance(outcomes[0], FullGameProtocolError)
    assert outcomes[0].code == "BRIDGE_TIMEOUT"
    assert outcomes[1] == ("ok", "s1001")


def test_midgame_drive_bridge_timeout_is_never_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: a BRIDGE_TIMEOUT during _drive() after _open_game succeeded is a real
    mid-game hang and must never be retried as a cold start."""
    _FakeClient.instances = []
    monkeypatch.setattr(full_game, "_RawFullGameClient", _FakeClient)
    monkeypatch.setattr(full_game, "COLD_START_RETRY_BACKOFF_SECONDS", 0.0)

    runner = XmageFullGameRunner(("java", "-jar", "x.jar", "full-game"))
    monkeypatch.setattr(runner, "decision_policy", lambda scenario, *_: scenario)
    monkeypatch.setattr(runner, "_open_game", lambda *_args: {})
    monkeypatch.setattr(
        XmageFullGameRunner,
        "_build_result",
        classmethod(lambda _cls, scenario, *_args, **_kw: ("ok", scenario)),
    )

    drive_calls: list[str] = []

    def drive(_client: Any, policy: str, **_kw: Any) -> tuple[int, list[str], bool]:
        drive_calls.append(policy)
        if policy == "s1000":
            raise FullGameProtocolError("midgame hang", code="BRIDGE_TIMEOUT")
        return 5, [], True

    monkeypatch.setattr(runner, "_drive", drive)

    games: Any = [("s1000", (), ()), ("s1001", (), ())]
    outcomes = runner.run_batch(games)

    assert drive_calls == ["s1000", "s1001"]
    assert isinstance(outcomes[0], FullGameProtocolError)
    assert outcomes[0].code == "BRIDGE_TIMEOUT"
    assert outcomes[1] == ("ok", "s1001")


def test_second_game_open_timeout_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Negative control: once the JVM has already played a game (warm), an open timeout on a
    later game is not treated as a cold start."""
    _FakeClient.instances = []
    monkeypatch.setattr(full_game, "_RawFullGameClient", _FakeClient)
    monkeypatch.setattr(full_game, "COLD_START_RETRY_BACKOFF_SECONDS", 0.0)

    runner = XmageFullGameRunner(("java", "-jar", "x.jar", "full-game"))
    monkeypatch.setattr(runner, "decision_policy", lambda scenario, *_: scenario)
    monkeypatch.setattr(
        XmageFullGameRunner,
        "_build_result",
        classmethod(lambda _cls, scenario, *_args, **_kw: ("ok", scenario)),
    )

    open_calls: list[str] = []

    def open_game(_client: Any, scenario: str, _decks: Any) -> dict[str, Any]:
        open_calls.append(scenario)
        if scenario == "s1001":
            raise FullGameProtocolError("unexpected warm timeout", code="BRIDGE_TIMEOUT")
        return {}

    monkeypatch.setattr(runner, "_open_game", open_game)
    monkeypatch.setattr(runner, "_drive", lambda *_args, **_kw: (5, [], True))

    games: Any = [("s1000", (), ()), ("s1001", (), ()), ("s1002", (), ())]
    outcomes = runner.run_batch(games)

    assert open_calls == ["s1000", "s1001", "s1002"]
    assert outcomes[0] == ("ok", "s1000")
    assert isinstance(outcomes[1], FullGameProtocolError)
    assert outcomes[2] == ("ok", "s1002")


def test_ensure_shared_card_repository_skips_when_db_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _FakeClient.instances = []
    monkeypatch.setattr(full_game, "_RawFullGameClient", _FakeClient)
    db_file = tmp_path / "db" / XMAGE_CARD_REPOSITORY_FILE
    db_file.parent.mkdir(parents=True)
    db_file.write_bytes(b"h2")

    built = ensure_shared_card_repository(
        ("java", "-jar", "x.jar", "full-game"), deck=_valid_deck(), cwd=tmp_path
    )

    assert built is False
    assert _FakeClient.instances == []


def test_ensure_shared_card_repository_runs_once_when_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _CreatingClient(_FakeClient):
        def __exit__(self, *_args: object) -> None:
            super().__exit__(*_args)
            if any(m == "import_deck" for m, _ in self.requests):
                db_file = Path(self.kwargs["cwd"]) / "db" / XMAGE_CARD_REPOSITORY_FILE
                db_file.parent.mkdir(parents=True, exist_ok=True)
                db_file.write_bytes(b"h2")

    _FakeClient.instances = []
    monkeypatch.setattr(full_game, "_RawFullGameClient", _CreatingClient)

    first = ensure_shared_card_repository(
        ("java", "-jar", "x.jar", "full-game"),
        deck=_valid_deck(),
        cwd=tmp_path,
        timeout_seconds=180.0,
    )
    second = ensure_shared_card_repository(
        ("java", "-jar", "x.jar", "full-game"),
        deck=_valid_deck(),
        cwd=tmp_path,
        timeout_seconds=180.0,
    )

    assert first is True
    assert second is False
    assert len(_FakeClient.instances) == 1
    assert _FakeClient.instances[0].kwargs["private_card_repository"] is True
    assert _FakeClient.instances[0].kwargs["request_timeout_seconds"] == 180.0
    assert [m for m, _ in _FakeClient.instances[0].requests] == ["start_engine", "import_deck"]


def _write_fake_bridge(path: Path, *, crash_on_import: bool) -> Path:
    script = f"""
import json, os, pathlib, sys
for line in sys.stdin:
    req = json.loads(line)
    mt = req["message_type"]
    if mt == "start_engine":
        payload = {{"lane": "{FULL_GAME_LANE}"}}
    elif mt == "import_deck":
        db = pathlib.Path.cwd() / "db" / "{XMAGE_CARD_REPOSITORY_FILE}"
        db.parent.mkdir(parents=True, exist_ok=True)
        db.write_bytes(b"h2-from-slot")
        if {crash_on_import!r}:
            os._exit(2)
        payload = {{"deck_handle": "d1"}}
    elif mt == "shutdown_engine":
        payload = {{"shutdown": True}}
    else:
        payload = {{}}
    resp = {{
        "protocol_version": req["protocol_version"],
        "request_id": req["request_id"],
        "success": True,
        "status": "ok",
        "payload": payload,
        "errors": [],
    }}
    sys.stdout.write(json.dumps(resp) + "\\n")
    sys.stdout.flush()
    if mt == "shutdown_engine":
        break
"""
    path.write_text(script, encoding="utf-8")
    return path


def test_ensure_shared_card_repository_promotes_only_on_graceful_shutdown(tmp_path: Path) -> None:
    good_dir = tmp_path / "good"
    good_bridge = _write_fake_bridge(tmp_path / "good_bridge.py", crash_on_import=False)

    built = ensure_shared_card_repository(
        (sys.executable, str(good_bridge), "full-game"),
        deck=_valid_deck(),
        cwd=good_dir,
        timeout_seconds=15.0,
    )
    assert built is True
    assert (good_dir / "db" / XMAGE_CARD_REPOSITORY_FILE).read_bytes() == b"h2-from-slot"

    # Negative control: a warm-up bridge that writes a partial DB and dies mid-import
    # must NEVER publish shared/db/cards.h2.mv.db and must clean up its private slot DB.
    bad_dir = tmp_path / "bad"
    bad_bridge = _write_fake_bridge(tmp_path / "bad_bridge.py", crash_on_import=True)
    with pytest.raises(FullGameProtocolError):
        ensure_shared_card_repository(
            (sys.executable, str(bad_bridge), "full-game"),
            deck=_valid_deck(),
            cwd=bad_dir,
            timeout_seconds=15.0,
        )
    assert not (bad_dir / "db" / XMAGE_CARD_REPOSITORY_FILE).exists()
    assert not list((bad_dir / "private").rglob(XMAGE_CARD_REPOSITORY_FILE))


def test_ensure_shared_card_repository_lock_contention_waits_for_promotion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _FakeClient.instances = []
    monkeypatch.setattr(full_game, "_RawFullGameClient", _FakeClient)

    lock_path = tmp_path / _CARD_REPO_WARMUP_LOCK_FILE
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
    _lock_slot(fd)
    results: list[bool] = []
    errors: list[Exception] = []

    def waiter() -> None:
        try:
            results.append(
                ensure_shared_card_repository(
                    ("java", "-jar", "x.jar", "full-game"),
                    deck=_valid_deck(),
                    cwd=tmp_path,
                    timeout_seconds=5.0,
                )
            )
        except Exception as exc:  # pragma: no cover - defensive capture
            errors.append(exc)

    thread = threading.Thread(target=waiter)
    thread.start()
    try:
        time.sleep(0.35)
        assert thread.is_alive(), "waiter must stay blocked while warm-up lock is held"
        assert _FakeClient.instances == []
        db_file = tmp_path / "db" / XMAGE_CARD_REPOSITORY_FILE
        db_file.parent.mkdir(parents=True, exist_ok=True)
        db_file.write_bytes(b"h2-promoted")
    finally:
        _unlock_slot(fd)
        os.close(fd)
    thread.join(timeout=5.0)

    assert not thread.is_alive()
    assert errors == []
    assert results == [False]
    assert _FakeClient.instances == []


def _write_snapshot_deck(path: Path) -> Path:
    payload = {
        "deck_id": "deck-warm",
        "name": "Warmup Deck",
        "commander": "Chulane, Teller of Tales",
        "cards": [
            {"oracle_name": "Chulane, Teller of Tales", "quantity": 1, "zone": "commander"},
            {"oracle_name": "Forest", "quantity": 99, "zone": "main"},
        ],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_batch_simulation_warm_uses_only_own_deck_and_catches_malformed_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[tuple[tuple[str, ...], str]] = []

    def fake_ensure(command: tuple[str, ...], *, deck: RulesDeckInput, **_kw: Any) -> bool:
        calls.append((tuple(command), deck.deck_id))
        return True

    monkeypatch.setattr(full_game, "ensure_shared_card_repository", fake_ensure)

    own_path = _write_snapshot_deck(tmp_path / "own.json")
    engine = SeriesEngine(
        command=("java", "-jar", "x.jar", "full-game"),
        games_per_jvm=4,
        jvm_flags=(),
        serial_gc=False,
        appcds=False,
    )
    batch = BatchSimulation(
        batch_id="b-warm-1",
        data_folder=tmp_path,
        deck_id="deck-warm",
        revision_id="rev-1",
        pod_name="precon",
        opponent_paths=[],  # must work even with empty opponent_paths
        seeds=[1000, 1001],
        workers=2,
        engine=engine,
    )
    batch._warm_shared_card_repository(own_path)
    assert calls == [(("java", "-jar", "x.jar", "full-game"), "deck-warm")]

    # Malformed snapshot (missing required keys -> KeyError/TypeError) must be non-fatal
    bad_path = tmp_path / "bad.json"
    bad_path.write_text("{}", encoding="utf-8")
    batch._warm_shared_card_repository(bad_path)
    err = capsys.readouterr().err
    assert "shared card repository warm-up skipped:" in err

    # Protocol error during warm-up must also be non-fatal
    def boom(*_args: Any, **_kwargs: Any) -> bool:
        raise FullGameProtocolError("timeout", code="BRIDGE_TIMEOUT")

    monkeypatch.setattr(full_game, "ensure_shared_card_repository", boom)
    batch._warm_shared_card_repository(own_path)
    err2 = capsys.readouterr().err
    assert "FullGameProtocolError" in err2


def test_batch_simulation_run_worker_gates_warmup_on_multi_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    warm_calls: list[Path] = []
    own_path = _write_snapshot_deck(tmp_path / "own.json")
    engine = SeriesEngine(
        command=("java", "-jar", "x.jar", "full-game"),
        games_per_jvm=4,
        jvm_flags=(),
        serial_gc=False,
        appcds=False,
    )

    def make_batch(*, workers: int) -> BatchSimulation:
        b = BatchSimulation(
            batch_id=f"b-gate-{workers}",
            data_folder=tmp_path,
            deck_id="deck-warm",
            revision_id="rev-1",
            pod_name="precon",
            opponent_paths=[],
            seeds=[1000, 1001],
            workers=workers,
            engine=engine,
        )
        monkeypatch.setattr(b, "_warm_shared_card_repository", lambda p: warm_calls.append(p))
        monkeypatch.setattr(b, "_run_chunk", lambda _seeds, _own: None)
        return b

    single = make_batch(workers=1)
    single.run_worker(own_deck_path=own_path)
    assert warm_calls == []

    multi = make_batch(workers=2)
    multi.run_worker(own_deck_path=own_path)
    assert warm_calls == [own_path]
