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


def _walker(text: str) -> dict[str, Any]:
    return {**_ability(""), "label": f"Test Walker — {text}"}


def test_a_loyalty_ability_is_left_to_the_loyalty_rules() -> None:
    boost = _walker("-4: Creatures you control get +3/+3 and gain trample until end of turn.")
    assert ability_withhold_reason(boost, _state("precombat_main")) is None


@pytest.mark.parametrize(
    ("step", "own_turn", "withheld"),
    [
        ("precombat_main", True, False),
        ("postcombat_main", True, True),
        ("declare_blockers", True, True),
        ("precombat_main", False, True),
    ],
)
def test_a_sorcery_speed_bonus_is_bought_before_the_own_attack(
    step: str, own_turn: bool, withheld: bool
) -> None:
    gate = _ability(
        "{2}, {T}: Target creature gets +2/+2 until end of turn. Activate only as a sorcery."
    )
    state = _state(step, own_turn=own_turn)
    assert (ability_withhold_reason(gate, state) is not None) is withheld


FETCH = (
    "{T}, Pay 1 life, Sacrifice {this}: Search your library for a Mountain or Plains card, "
    "put it onto the battlefield, then shuffle."
)
BLAST = "Pay 50 life: {this} deals 50 damage to any target."


@pytest.mark.parametrize(("life", "withheld"), [(11, False), (5, False), (2, False), (1, True)])
def test_a_fetch_land_works_at_low_life(life: int, withheld: bool) -> None:
    state = _state("precombat_main", life=life)
    assert (ability_withhold_reason(_ability(FETCH), state) is not None) is withheld


def test_life_is_paid_for_a_kill_and_for_an_answer_but_never_all_of_it() -> None:
    assert ability_withhold_reason(_ability(BLAST), _state("precombat_main", life=55)) is None
    assert ability_withhold_reason(_ability(BLAST), _state("precombat_main", life=50))
    healthy = _state("precombat_main", life=55, opponent_life=51)
    assert ability_withhold_reason(_ability(BLAST), healthy) == "pays_life_it_needs"
    answer = _state("precombat_main", own_turn=False, life=6, stack=("op-1",))
    assert ability_withhold_reason(_ability(SHIELD), answer) is None


@pytest.mark.parametrize(
    "text",
    [
        "Power-up &mdash; {4}{U}: Put a +1/+1 counter on {this}. Draw two cards. <i>(Activate each "
        "power-up ability only once. Reduce the cost by its mana cost if it entered this turn.)</i>",
        "{T}: Draw a card. Activate only if an artifact entered the battlefield under your control "
        "this turn.",
        "Crew 3 <i>(Tap any number of creatures you control with total power 3 or more: This "
        "Vehicle becomes an artifact creature until end of turn.)</i>",
    ],
)
def test_reminder_text_and_checked_restrictions_do_not_withhold(text: str) -> None:
    for own_turn in (True, False):
        state = _state("begin_combat", own_turn=own_turn)
        assert ability_withhold_reason(_ability(text), state) is None


def test_a_flash_permission_waits_for_another_players_turn() -> None:
    """It is no cast permission for the own main phase: it is bought on another turn (#2487)."""
    refuge = _ability("{2}, {T}: You may cast spells this turn as though they had flash.")
    lands = [{"object_id": f"forest-{i}", "name": "Forest", "tapped": False} for i in range(3)]
    elsewhere = _state("begin_combat", own_turn=False, board=lands, hand=("Sol Ring",))
    assert ability_withhold_reason(refuge, elsewhere) is None
    own = _state("precombat_main", board=lands, hand=("Sol Ring",))
    assert ability_withhold_reason(refuge, own) == "flash_permission_on_the_own_turn"


def test_untaps_for_new_creatures_wait_for_one() -> None:
    haste = _ability("{1}: Each creature that entered this turn gains haste until end of turn.")
    fresh = _state("precombat_main", board=[_creature("source", summoning_sick=True)])
    assert ability_withhold_reason(haste, fresh) is None
    assert ability_withhold_reason(haste, _state("precombat_main")) == "nothing_entered_this_turn"


def test_a_payoff_for_combat_damage_waits_for_the_damage() -> None:
    drain = _ability("{B}: Each player who was dealt combat damage this turn loses 1 life.")
    waiting = ability_withhold_reason(drain, _state("precombat_main"))
    assert waiting == "no_combat_damage_yet"
    assert ability_withhold_reason(drain, _state("postcombat_main")) is None


def test_evasion_is_bought_before_attackers_are_declared() -> None:
    wings = _ability("{1}: Target creature gains flying until end of turn.")
    assert ability_withhold_reason(wings, _state("begin_combat")) is None
    for state in (_state("declare_blockers"), _state("precombat_main", own_turn=False)):
        reason = ability_withhold_reason(wings, state)
        assert reason == "attack_bonus_outside_the_own_attack"


@pytest.mark.parametrize(("life", "withheld"), [(3, False), (2, True)])
def test_a_keyword_paid_with_life_never_kills_the_seat(life: int, withheld: bool) -> None:
    cycling = _ability(
        "Cycling&mdash;Pay 2 life. <i>(Pay 2 life, Discard this card: Draw a card.)</i>"
    )
    state = _state("precombat_main", life=life)
    assert (ability_withhold_reason(cycling, state) is not None) is withheld


@pytest.mark.parametrize(("fodder", "withheld"), [("a Desert", False), ("a creature", True)])
def test_a_sorcery_speed_bonus_may_cost_a_land_but_no_creature(fodder: str, withheld: bool) -> None:
    pump = _ability(
        f"{{2}}, {{T}}, Sacrifice {fodder}: Creatures you control get +1/+1 until end of turn. "
        "Activate only as a sorcery."
    )
    state = _state("precombat_main")
    assert (ability_withhold_reason(pump, state) is not None) is withheld


def test_life_for_a_creature_stays_a_bad_trade_with_a_restriction_behind_it() -> None:
    altar = _ability("{T}, Sacrifice a creature: You gain 1 life. Activate only once each turn.")
    reason = ability_withhold_reason(altar, _state("precombat_main"))
    assert reason == "sacrifices_a_creature_for_life"


SHRINKS = [
    "{B}, Sacrifice X Squirrels: Target creature gets +X/-X until end of turn.",
    "{R}{R}: Target creature gets +1/-1 until end of turn.",
]


@pytest.mark.parametrize("text", SHRINKS)
def test_a_removal_with_a_power_bonus_needs_an_opposing_creature(text: str) -> None:
    for step in ("precombat_main", "end_turn"):
        state = _state(step)
        reason = ability_withhold_reason(_ability(text), state)
        assert reason == "no_opposing_creature_to_shrink"
        state["players"][1]["battlefield"] = [_creature("theirs")]
        assert ability_withhold_reason(_ability(text), state) is None


def test_the_own_creature_with_less_toughness_is_still_a_combat_bonus() -> None:
    fire = _ability("{R}: {this} gets +1/-1 until end of turn.")
    assert ability_withhold_reason(fire, _state("precombat_main")) == "combat_bonus_before_blocks"


def _permanent(object_id: str, name: str = "Sol Ring", **extra: Any) -> dict[str, Any]:
    return {"object_id": object_id, "name": name, "tapped": False, "abilities": [], **extra}


def test_an_artifact_made_to_be_sacrificed_is_used_and_a_creature_is_not() -> None:
    wings = _ability("{W}, Sacrifice {this}: Target creature gains flying until end of turn.")
    spellbomb = _state("precombat_main", board=[_permanent("source"), _creature("a")])
    assert ability_withhold_reason(wings, spellbomb) is None
    assert ability_withhold_reason(wings, _state("precombat_main")) == "sacrifice_for_a_bonus"


def _withheld_at_blocks(
    text: str, board: list[dict[str, Any]], opponent_life: int, *, own_turn: bool = True
) -> bool:
    state = _state("declare_blockers", board=board, opponent_life=opponent_life, own_turn=own_turn)
    return ability_withhold_reason(_ability(text), state) is not None


def test_a_lethal_pump_counts_the_right_fodder_and_the_printed_bonus() -> None:
    atog = "Sacrifice an artifact: {this} gets +2/+2 until end of turn."
    source = _creature("source", 1, tapped=True)
    board = [source, _permanent("r1"), _permanent("r2"), _creature("a")]
    assert not _withheld_at_blocks(atog, board, 5)
    assert _withheld_at_blocks(atog, board, 6)


def test_a_lethal_pump_pays_only_what_the_seat_can_pay() -> None:
    attacker = _creature("source", 1, tapped=True)
    tap_once = "{T}, Sacrifice a Swamp: Target creature gets +1/+1 until end of turn."
    swamps = [_permanent(f"s{index}", "Swamp") for index in range(7)]
    assert not _withheld_at_blocks(tap_once, [attacker, *swamps], 2)
    assert _withheld_at_blocks(tap_once, [attacker, *swamps], 3)
    paid = "{1}, Sacrifice an artifact: Target creature you control gets +2/+0 until end of turn."
    rings = [_permanent(f"r{index}", tapped=True) for index in range(6)]
    one_land = [attacker, *rings, _permanent("land", "Swamp")]
    assert not _withheld_at_blocks(paid, one_land, 3)
    assert _withheld_at_blocks(paid, one_land, 4)


def test_a_lethal_pump_needs_an_own_attack() -> None:
    pump = "Sacrifice an artifact: Target creature gets +2/+2 until end of turn."
    rings = [_permanent("r1"), _permanent("r2")]
    assert _withheld_at_blocks(pump, [_creature("source"), *rings], 3)
    attacking = [_creature("source", tapped=True), *rings]
    assert not _withheld_at_blocks(pump, attacking, 3)
    assert _withheld_at_blocks(pump, attacking, 3, own_turn=False)


def test_a_bonus_for_the_own_upkeep_needs_another_creature() -> None:
    augur = _ability(
        "Sacrifice {this}: Target creature gets +3/+3 and gains trample until end of turn. "
        "Activate only during your upkeep."
    )
    assert ability_withhold_reason(augur, _state("upkeep"))
    pair = _state("upkeep", board=[_creature("source"), _creature("a")])
    assert ability_withhold_reason(augur, pair) is None


def test_a_lethal_pump_goes_to_another_attacker_than_the_creature_sacrificed() -> None:
    grafter = "Sacrifice {this}: Target creature gets +2/+2 until end of turn."
    source = _creature("source", 2, tapped=True)
    assert _withheld_at_blocks(grafter, [source], 4)
    assert not _withheld_at_blocks(grafter, [source, _creature("a", 2, tapped=True)], 4)


def test_a_lethal_pump_is_payable_at_least_once_and_no_more_than_the_text_allows() -> None:
    attacker = _creature("source", 3, tapped=True)
    board = [attacker, _permanent("ring"), _creature("a"), _creature("b")]
    paid = "{1}, Sacrifice another creature: {this} gets +2/+2 until end of turn."
    assert not _withheld_at_blocks(paid, board, 5)
    once = "Sacrifice another creature: {this} gets +2/+2 until end of turn."
    assert not _withheld_at_blocks(once, board, 7)
    once += " Activate only once each turn."
    assert not _withheld_at_blocks(once, board, 5)
    assert _withheld_at_blocks(once, board, 6)


def test_a_token_can_pay_for_a_lethal_pump() -> None:
    bairn = "Sacrifice a token: {this} gets +2/+2 until end of turn."
    tokens = [_permanent(f"t{index}", "Spirit Token") for index in range(2)]
    attacker = _creature("source", 1, tapped=True)
    assert not _withheld_at_blocks(bairn, [attacker, *tokens], 5)
    assert _withheld_at_blocks(bairn, [attacker, *tokens], 6)
