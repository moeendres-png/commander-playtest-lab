"""Pilot findings R6-01..10 of the code review, through the production policy and scores."""

from __future__ import annotations

from typing import Any

from commander_lab.engine.rules.full_game_pilot_views import block_score
from tests.unit.test_full_game_pilot_judgment import (
    _attack_options,
    _block_option,
    _card,
    _policy,
    _request,
    _state,
)


def _attacks(mine: dict[str, Any], theirs: dict[str, Any]) -> list[str]:
    state = _state(actor_board=[mine], opponent_board=[theirs])
    request = _request("declare_attacker", _attack_options(mine["object_id"], mine["name"]), state)
    return _policy().decide(request)["selected_option_ids"]


def _fighter(object_id: str, power: int, toughness: int, *keywords: str) -> dict[str, Any]:
    return _card(object_id, f"Test {object_id}", power, toughness, abilities=list(keywords))


def test_first_strike_that_does_not_kill_the_blocker_is_no_shield() -> None:
    assert _attacks(_fighter("a", 1, 1, "First strike"), _fighter("b", 5, 5)) == ["hold"]


def test_an_attack_into_a_first_striker_that_kills_first_is_held() -> None:
    assert _attacks(_fighter("a", 3, 3), _fighter("b", 3, 3, "First strike")) == ["hold"]


def test_first_strike_that_kills_the_blocker_first_still_attacks() -> None:
    assert _attacks(_fighter("a", 3, 3, "First strike"), _fighter("b", 3, 3)) == ["attack-1"]


def _block(blocker: dict[str, Any], attacker: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    state = _state(actor_board=[blocker], opponent_board=[attacker])
    return block_score(_block_option(blocker["object_id"], attacker["object_id"]), state)


def test_a_double_striker_kills_the_blocker_before_the_second_step() -> None:
    score, facts = _block(_fighter("mine", 3, 3), _fighter("theirs", 3, 3, "Double strike"))
    assert facts == {"block_survives": False, "block_kills": False}
    assert score < 0.0


def test_a_first_strike_blocker_takes_a_free_kill() -> None:
    score, facts = _block(_fighter("mine", 7, 2, "First strike"), _fighter("theirs", 3, 3))
    assert facts == {"block_survives": True, "block_kills": True}
    assert score >= 2.0


def test_two_first_strikers_trade() -> None:
    _score, facts = _block(
        _fighter("mine", 3, 3, "First strike"), _fighter("theirs", 3, 3, "First strike")
    )
    assert facts == {"block_survives": False, "block_kills": True}


def test_indestructible_blocker_survives_deathtouch() -> None:
    _score, facts = _block(
        _fighter("mine", 2, 2, "Indestructible"), _fighter("theirs", 1, 1, "Deathtouch")
    )
    assert facts == {"block_survives": True, "block_kills": True}
