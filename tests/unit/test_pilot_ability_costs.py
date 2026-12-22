"""Activated abilities are used where their effect counts and their cost is worth it (#2487)."""

from __future__ import annotations

from typing import Any

import pytest

from commander_lab.engine.rules.full_game_pilot_abilities import (
    ability_withhold_reason,
    split_ability,
)
from tests.unit.test_full_game_pilot_judgment import _PASS, _policy, _request


def _creature(object_id: str, power: int = 2, **extra: Any) -> dict[str, Any]:
    return {
        "object_id": object_id,
        "name": f"Test Creature {object_id}",
        "power": power,
        "toughness": 2,
        "tapped": False,
        "summoning_sick": False,
        "abilities": [],
        **extra,
    }


def _state(
    step: str,
    *,
    own_turn: bool = True,
    life: int = 40,
    board: list[dict[str, Any]] | None = None,
    hand: tuple[str, ...] = (),
    stack: tuple[str, ...] = (),
    opponent_life: int = 40,
    land_plays: int = 1,
) -> dict[str, Any]:
    return {
        "actor_id": "actor",
        "active_player_id": "actor" if own_turn else "op-1",
        "seat": 0,
        "turn_number": 9,
        "phase": step if step.endswith("main") else "combat",
        "step": step,
        "stack": [
            {"object_id": f"s{index}", "name": "Some Spell", "controller_id": owner}
            for index, owner in enumerate(stack)
        ],
        "players": [
            {
                "player_id": "actor",
                "seat": 0,
                "life": life,
                "battlefield": [_creature("source")] if board is None else board,
                "hand": [{"object_id": f"h{i}", "name": name} for i, name in enumerate(hand)],
                "hand_count": len(hand),
                "land_plays_remaining": land_plays,
                "mana_pool": {},
            },
            {"player_id": "op-1", "seat": 1, "life": opponent_life, "battlefield": []},
        ],
    }


def _ability(text: str) -> dict[str, Any]:
    return {
        "option_id": "ability",
        "option_type": "activated_ability",
        "label": f"Test Creature source — {text}",
        "metadata": {
            "ability_type": "activated_nonmana",
            "source_object_id": "source",
            "source_name": "Test Creature source",
        },
    }


FIRE = "{R}: {this} gets +1/+0 until end of turn."
SHIELD = "<i>Endurant</i> &mdash; Pay 3 life: {this} gains indestructible until end of turn."
FLING = "Sacrifice another creature: {this} gets +1/+0 until end of turn."
KEYRUNE = "{G}{U}: {this} becomes a 2/3 green and blue Crab artifact creature until end of turn."
BOUNCE = "{T}, Return a land you control to its owner's hand: Draw a card."
MARKET = "{T}, Sacrifice a creature: You gain 1 life."
CHAINER = "Discard a card: You may cast a creature spell from your graveyard this turn."


def test_the_label_splits_into_cost_and_effect() -> None:
    assert split_ability(f"Arco — {SHIELD}") == (
        "pay 3 life",
        "{this} gains indestructible until end of turn.",
    )
    assert split_ability("Boots — Equip {1}") is None


@pytest.mark.parametrize(
    ("step", "own_turn", "tapped", "withheld"),
    [
        ("upkeep", True, False, True),
        ("precombat_main", True, False, True),
        ("declare_attackers", True, True, True),
        ("declare_blockers", True, True, False),  # attacking, blocks are known
        ("declare_blockers", True, False, True),  # it stayed home
        ("declare_blockers", False, False, False),  # it may be blocking
        ("upkeep", False, False, True),
        ("end_turn", False, False, True),
    ],
)
def test_firebreathing_is_paid_once_blocks_are_known(
    step: str, own_turn: bool, tapped: bool, withheld: bool
) -> None:
    state = _state(step, own_turn=own_turn, board=[_creature("source", tapped=tapped)])
    assert (ability_withhold_reason(_ability(FIRE), state) is not None) is withheld


def test_a_shield_is_bought_against_an_opponents_spell_and_not_against_the_own_one() -> None:
    assert ability_withhold_reason(_ability(SHIELD), _state("upkeep", own_turn=False))
    assert ability_withhold_reason(_ability(SHIELD), _state("upkeep", stack=("actor",)))
    answer = _state("precombat_main", own_turn=False, stack=("op-1",))
    assert ability_withhold_reason(_ability(SHIELD), answer) is None


def test_life_is_not_paid_below_the_floor() -> None:
    draw = _ability("{T}, Pay 4 life: Draw a card.")
    assert ability_withhold_reason(draw, _state("precombat_main", life=14)) is None
    assert ability_withhold_reason(draw, _state("precombat_main", life=13)) == "pays_life_it_needs"


def test_creatures_are_not_sacrificed_for_a_bonus_that_kills_nobody() -> None:
    board = [_creature("source", 5, tapped=True), _creature("a"), _creature("b")]
    healthy = _state("declare_blockers", board=board, opponent_life=8)
    assert ability_withhold_reason(_ability(FLING), healthy) == "sacrifice_for_a_bonus"
    finish = _state("declare_blockers", board=board, opponent_life=7)
    assert ability_withhold_reason(_ability(FLING), finish) is None


def test_a_death_payoff_keeps_the_sacrifice_outlet_open() -> None:
    payoff = _creature("payoff", abilities=["Whenever another creature dies, you gain 1 life."])
    for text in (FLING, MARKET):
        assert ability_withhold_reason(_ability(text), _state("precombat_main"))
        with_payoff = _state("precombat_main", board=[_creature("source"), payoff])
        assert ability_withhold_reason(_ability(text), with_payoff) is None


@pytest.mark.parametrize(
    ("step", "hand", "land_plays", "withheld"),
    [
        ("precombat_main", ("Lightning Bolt",), 1, False),  # the land is this turn's land drop
        ("precombat_main", ("Forest",), 1, True),
        ("precombat_main", ("Lightning Bolt",), 0, True),
        ("upkeep", ("Lightning Bolt",), 1, True),
    ],
)
def test_a_land_goes_back_to_hand_only_as_the_land_drop(
    step: str, hand: tuple[str, ...], land_plays: int, withheld: bool
) -> None:
    state = _state(step, hand=hand, land_plays=land_plays)
    assert (ability_withhold_reason(_ability(BOUNCE), state) is not None) is withheld


def test_an_animated_permanent_must_be_able_to_attack() -> None:
    assert ability_withhold_reason(_ability(KEYRUNE), _state("precombat_main")) is None
    assert ability_withhold_reason(_ability(KEYRUNE), _state("upkeep"))
    assert ability_withhold_reason(_ability(KEYRUNE), _state("precombat_main", own_turn=False))
    tapped = _state("precombat_main", board=[_creature("source", tapped=True)])
    assert ability_withhold_reason(_ability(KEYRUNE), tapped)


def test_a_cast_permission_is_bought_in_the_own_main_phase() -> None:
    assert ability_withhold_reason(_ability(CHAINER), _state("precombat_main")) is None
    assert ability_withhold_reason(_ability(CHAINER), _state("upkeep", own_turn=False))


@pytest.mark.parametrize(
    "text",
    [
        "{T}: Draw a card.",
        "{2}{B}: Target creature gets -1/-1 until end of turn.",
        "{1}, Sacrifice a creature: Draw a card.",
        "{3}: {this} deals 2 damage to any target.",
    ],
)
def test_other_abilities_stay_with_the_evaluator(text: str) -> None:
    for step in ("upkeep", "precombat_main", "end_turn"):
        assert ability_withhold_reason(_ability(text), _state(step)) is None


def test_the_policy_passes_instead_of_a_withheld_ability() -> None:
    options = [_PASS, _ability(FLING)]
    board = [_creature("source", 5), _creature("a"), _creature("b")]
    state = _state("precombat_main", board=board)
    answer = _policy().decide(_request("priority", options, state))
    assert answer["selected_option_ids"] == [_PASS["option_id"]]
