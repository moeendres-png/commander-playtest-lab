"""Discriminating tests for SIMULATE cold-start warm-up and chunk-start retry (Refs #2100)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, ClassVar

import pytest

from commander_lab.engine.rules import full_game
from commander_lab.engine.rules.full_game import (
    COLD_START_RETRY_ATTEMPTS,
    FULL_GAME_LANE,
    FULL_GAME_SHUTDOWN_GRACEFUL,
    XMAGE_CARD_REPOSITORY_FILE,
    FullGameProtocolError,
    XmageFullGameRunner,
    ensure_shared_card_repository,
    is_cold_start_timeout,
)
from commander_lab.models import RulesDeckInput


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
        def request(
            self, message_type: str, payload: dict[str, Any] | None = None
        ) -> dict[str, Any]:
            res = super().request(message_type, payload)
            if message_type == "import_deck":
                db_file = Path(self.kwargs["cwd"]) / "db" / XMAGE_CARD_REPOSITORY_FILE
                db_file.parent.mkdir(parents=True, exist_ok=True)
                db_file.write_bytes(b"h2")
            return res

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
    assert _FakeClient.instances[0].kwargs["private_card_repository"] is False
    assert _FakeClient.instances[0].kwargs["request_timeout_seconds"] == 180.0
    assert [m for m, _ in _FakeClient.instances[0].requests] == ["start_engine", "import_deck"]
