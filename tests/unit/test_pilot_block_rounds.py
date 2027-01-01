"""A block declaration is judged as a whole, not attacker by attacker (#989 phase 3).

``block_score`` weighed every attacker alone: a chump block was worth it only when that one
attacker was lethal or left five life. In 24 recorded real games 18 declarations left the pilot
facing lethal damage, and in 7 of them another assignment of the same blockers survived (five
attackers of 4 to 9 power against a pilot at 30 life got no block at all). The engine asks one
blocker at a time, so the pilot keeps the round: what the attackers deal, what the earlier
blockers took off the table, and blocks while what is left is lethal. Every test builds the same
table the old rule got wrong and has a control that shows the rule changes nothing it should not.
"""

from __future__ import annotations

import random
from typing import Any

import pytest

from commander_lab.engine.rules.full_game import ExternalPilotDecisionPolicy
from commander_lab.engine.rules.full_game_pilot_blocks import (
    BlockRound,
    fresh_round,
    is_pressing,
    note_attackers,
    record_blocks,
    settled_scores,
    unblocked_damage,
    urgent_scores,
)
from tests.unit.test_full_game_pilot_judgment import _PASS, _card, _policy, _request, _state


def _frame(blocker_id: str, attacker_ids: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "option_id": f"block-{blocker_id}-{attacker_id}",
            "label": f"{blocker_id} blocks {attacker_id}",
            "option_type": "declare_blocker",
            "metadata": {"blocker_id": blocker_id, "attacker_id": attacker_id},
        }
        for attacker_id in attacker_ids
    ]


def _declare(
    policy: ExternalPilotDecisionPolicy,
    state: dict[str, Any],
    frames: dict[str, list[str]],
    *,
    offset: int = 1,
) -> dict[str, list[str]]:
    """Ask each blocker in turn, as the engine does; the attackers each one blocks."""
    answers: dict[str, list[str]] = {}
    for blocker_id, attacker_ids in frames.items():
        response = policy.decide(
            _request(
                "declare_blocker",
                _frame(blocker_id, attacker_ids),
                state,
                minimum=0,
                offset=offset,
            )
        )
        prefix = f"block-{blocker_id}-"
        answers[blocker_id] = [
            option_id.removeprefix(prefix) for option_id in response["selected_option_ids"]
        ]
    return answers


def _myrs(count: int) -> list[dict[str, Any]]:
    """1/1 blockers: they kill nothing, so only the pilot's need to survive makes them block."""
    return [_card(f"myr-{index}", "Fixture Myr", 1, 1) for index in range(count)]


def _brute(object_id: str, power: int, **extra: Any) -> dict[str, Any]:
    return _card(object_id, "Fixture Brute", power, 9, **extra)


def _blocked(answers: dict[str, list[str]]) -> list[str]:
    return [attacker for picked in answers.values() for attacker in picked]


def test_attackers_that_are_lethal_together_are_blocked_biggest_first() -> None:
    # 9 + 7 + 6 + 5 + 3 = 30 against 25 life: no single hit is lethal or leaves five life, so the
    # old rule blocked nothing. One block of the biggest brings it to 21; then it is survivable.
    state = _state(
        actor_board=_myrs(5),
        opponent_board=[
            _brute("a9", 9),
            _brute("a7", 7),
            _brute("a6", 6),
            _brute("a5", 5),
            _brute("a3", 3),
        ],
        actor_life=25,
    )
    frames = {f"myr-{index}": ["a9", "a7", "a6", "a5", "a3"] for index in range(5)}
    answers = _declare(_policy(), state, frames)
    assert _blocked(answers) == ["a9"]
    assert answers["myr-0"] == ["a9"]


def test_a_survivable_table_gets_no_chump_block() -> None:
    # Control: the same table at 40 life is 30 damage, survivable, so the ordinary rule decides
    # and the 1/1s stay home.
    state = _state(
        actor_board=_myrs(5),
        opponent_board=[
            _brute("a9", 9),
            _brute("a7", 7),
            _brute("a6", 6),
            _brute("a5", 5),
            _brute("a3", 3),
        ],
        actor_life=40,
    )
    frames = {f"myr-{index}": ["a9", "a7", "a6", "a5", "a3"] for index in range(5)}
    assert _blocked(_declare(_policy(), state, frames)) == []


def test_each_blocker_takes_a_different_attacker() -> None:
    # 8 + 8 + 8 = 24 against 10 life. The old rule judged each blocker alone and sent all three
    # to the same attacker (the best-ranked option of every frame); now each one takes another.
    state = _state(
        actor_board=_myrs(3),
        opponent_board=[_brute("a", 8), _brute("b", 8), _brute("c", 8)],
        actor_life=10,
    )
    answers = _declare(_policy(), state, {f"myr-{index}": ["a", "b", "c"] for index in range(3)})
    assert sorted(_blocked(answers)) == ["a", "b", "c"]


def test_a_chump_does_not_repeat_on_an_attacker_that_is_already_blocked() -> None:
    # 8 power against 10 life leaves 2, so every 1/1 judged alone chumps it. Once one has, the
    # next stays home; the old rule sent all three to the same attacker.
    state = _state(actor_board=_myrs(3), opponent_board=[_brute("a", 8)], actor_life=10)
    answers = _declare(_policy(), state, {f"myr-{index}": ["a"] for index in range(3)})
    assert answers == {"myr-0": ["a"], "myr-1": [], "myr-2": []}


def test_a_blocker_that_kills_still_joins_a_block_on_an_attacker_that_is_blocked() -> None:
    # Control: the second blocker survives and kills, so the block is worth making.
    state = _state(
        actor_board=[*_myrs(1), _card("dragon", "Dragon Token", 6, 6)],
        opponent_board=[_card("orc", "Merciless Executioner", 3, 1)],
        actor_life=4,
    )
    answers = _declare(_policy(), state, {"myr-0": ["orc"], "dragon": ["orc"]})
    assert answers["dragon"] == ["orc"]


def test_a_trampler_is_only_held_back_by_the_toughness_of_its_blocker() -> None:
    # 12 life, a 10-power trampler and a 6-power brute: blocking the trampler with a 1/1 saves
    # one damage, blocking the brute saves six and brings the table to 10.
    state = _state(
        actor_board=_myrs(1),
        opponent_board=[_brute("tramp", 10, abilities=["Trample"]), _brute("brute", 6)],
        actor_life=12,
    )
    assert _declare(_policy(), state, {"myr-0": ["tramp", "brute"]}) == {"myr-0": ["brute"]}


def test_double_strike_counts_twice() -> None:
    # 12 life: a 6-power double striker deals 12 and a 7-power brute 7. Both look like a chump
    # worth making when judged alone (the old rule broke the tie by name); the block that takes
    # the 12 off the table is the double striker's.
    state = _state(
        actor_board=_myrs(1),
        opponent_board=[_brute("ds", 6, abilities=["Double strike"]), _brute("zbrute", 7)],
        actor_life=12,
    )
    assert _declare(_policy(), state, {"myr-0": ["ds", "zbrute"]}) == {"myr-0": ["ds"]}


def test_a_commander_hit_that_would_end_the_game_is_blocked_at_full_life() -> None:
    # 17 commander damage taken already, 5 power more makes 22: dead at 40 life.
    state = _state(
        actor_board=_myrs(1),
        opponent_board=[_card("cmd", "Fixture Commander", 5, 5), _brute("brute", 9)],
    )
    state["commander_status"].append(
        {
            "owner_id": "opponent-1",
            "name": "Fixture Commander",
            "commander_damage_to_player": [{"player_id": "actor", "total": 17}],
            "casts_from_command": 0,
        }
    )
    assert _declare(_policy(), state, {"myr-0": ["cmd", "brute"]}) == {"myr-0": ["cmd"]}


def test_a_commander_hit_that_is_not_lethal_is_judged_as_before() -> None:
    # Control: 10 damage taken, 5 more is 15, no clock to answer; 40 life, no block.
    state = _state(
        actor_board=_myrs(1),
        opponent_board=[_card("cmd", "Fixture Commander", 5, 5), _brute("brute", 9)],
    )
    state["commander_status"].append(
        {
            "owner_id": "opponent-1",
            "name": "Fixture Commander",
            "commander_damage_to_player": [{"player_id": "actor", "total": 10}],
            "casts_from_command": 0,
        }
    )
    assert _declare(_policy(), state, {"myr-0": ["cmd", "brute"]}) == {"myr-0": []}


def test_a_menace_attacker_is_not_something_one_blocker_takes_off_the_table() -> None:
    # 7 menace + 5 against 10 life: the engine rejects a lone block of the menace attacker, so the
    # blocker goes to the 5-power brute, which brings the table to 7.
    state = _state(
        actor_board=_myrs(1),
        opponent_board=[_brute("mean", 7, abilities=["Menace"]), _brute("brute", 5)],
        actor_life=10,
    )
    assert _declare(_policy(), state, {"myr-0": ["mean", "brute"]}) == {"myr-0": ["brute"]}


def test_a_new_combat_in_the_same_turn_starts_a_new_round() -> None:
    # An extra combat is a separate accepted declaration. The priority window between them ends
    # the round: the first combat's block on the brute must not count in the second, where only
    # the other creature can block it.
    policy = _policy()
    state = _state(actor_board=_myrs(2), opponent_board=[_brute("brute", 8)], actor_life=6)
    first = _declare(policy, state, {"myr-0": ["brute"], "myr-1": ["brute"]}, offset=1)
    assert first == {"myr-0": ["brute"], "myr-1": []}
    policy.decide(_request("priority", [_PASS], state, offset=2))
    assert _declare(policy, state, {"myr-1": ["brute"]}, offset=3) == {"myr-1": ["brute"]}


def test_a_new_turn_starts_a_new_round() -> None:
    policy = _policy()
    state = _state(actor_board=_myrs(1), opponent_board=[_brute("brute", 8)], actor_life=6)
    frames = {"myr-0": ["brute"]}
    assert _declare(policy, state, frames, offset=1) == {"myr-0": ["brute"]}
    # No decision of another class in between (a skipped priority window): the turn moved on.
    state["turn_number"] += 1
    assert _declare(policy, state, frames, offset=2) == {"myr-0": ["brute"]}


def test_the_round_keeps_the_ordinary_block_when_nothing_is_lethal() -> None:
    # Control: a dragon that survives and kills still blocks a small attacker at full life.
    state = _state(
        actor_board=[_card("dragon", "Dragon Token", 6, 6)],
        opponent_board=[_card("orc", "Merciless Executioner", 3, 1)],
    )
    assert _declare(_policy(), state, {"dragon": ["orc"]}) == {"dragon": ["orc"]}


def _round_for(state: dict[str, Any], attacker_ids: list[str]) -> BlockRound:
    round_ = BlockRound(turn=state["turn_number"])
    note_attackers(round_, _frame("myr-0", attacker_ids), state)
    return round_


def test_round_damage_counts_power_doubled_by_double_strike() -> None:
    state = _state(
        actor_board=_myrs(1),
        opponent_board=[_brute("ds", 4, abilities=["Double strike"]), _brute("plain", 5)],
    )
    round_ = _round_for(state, ["ds", "plain"])
    assert round_.damage == {"ds": 8.0, "plain": 5.0}
    assert unblocked_damage(round_) == 13.0
    assert is_pressing(round_, 13.0) and not is_pressing(round_, 14.0)


def test_a_recorded_block_comes_off_the_table_and_a_re_ask_replaces_it() -> None:
    state = _state(
        actor_board=[_card("big", "Fixture Wall", 0, 7)],
        opponent_board=[_brute("tramp", 10, abilities=["Trample"]), _brute("plain", 5)],
    )
    round_ = _round_for(state, ["tramp", "plain"])
    options = _frame("big", ["tramp", "plain"])
    record_blocks(round_, "big", options[:1], state)
    # The wall stops seven of the trampler's ten.
    assert unblocked_damage(round_) == 3.0 + 5.0
    record_blocks(round_, "big", options[1:], state)
    assert unblocked_damage(round_) == 10.0
    record_blocks(round_, "big", [], state)
    assert unblocked_damage(round_) == 15.0


def test_urgent_scores_are_none_while_the_table_is_survivable() -> None:
    state = _state(
        actor_board=_myrs(1), opponent_board=[_brute("a", 5), _brute("b", 4)], actor_life=10
    )
    round_ = _round_for(state, ["a", "b"])
    options = _frame("myr-0", ["a", "b"])
    assert urgent_scores(round_, "myr-0", options, [0.0, 0.0], state) is None
    state["players"][0]["life"] = 9
    scores = urgent_scores(round_, "myr-0", options, [0.0, 0.0], state)
    assert scores is not None and scores[0] > scores[1] > 0.0


def test_settled_scores_only_cap_a_chump_on_a_blocked_attacker() -> None:
    state = _state(
        actor_board=[_card("big", "Fixture Wall", 0, 7), *_myrs(1)],
        opponent_board=[_brute("a", 5), _brute("b", 5)],
    )
    round_ = _round_for(state, ["a", "b"])
    options = _frame("myr-0", ["a", "b"])
    record_blocks(round_, "big", _frame("big", ["a"]), state)
    assert settled_scores(round_, "myr-0", options, [1.5, 1.5], [True, True]) == [0.0, 1.5]
    # A block that survives or kills is not a chump and is left to the ordinary rule.
    assert settled_scores(round_, "myr-0", options, [2.0, 1.5], [False, True]) == [2.0, 1.5]
    # The blocker's own earlier answer does not count against its re-ask.
    assert settled_scores(round_, "big", _frame("big", ["a"]), [1.5], [True]) == [1.5]


def test_a_new_turn_gives_a_fresh_round() -> None:
    stored = BlockRound(turn=4)
    stored.damage["x"] = 3.0
    assert fresh_round(stored, 4) is stored
    assert fresh_round(stored, 5).damage == {}
    assert fresh_round(None, 5).turn == 5


# #2052: the audit games (48 finished, 874 declarations) counted 163 blocks the decision
# report calls needless chumps. 100 of them sat in declarations that still ended lethal
# after every block the pilot made, and 60 of the 163 blockers were worth 5 or more (8
# were the seat's own commander): the urgent rule spends whichever blocker the engine
# asks, on damage alone, even when no assignment of the seat's blockers can save it and
# even when a cheaper creature could take the same hit. The pins below hold the two
# corrections: no chump in a declaration that cannot save the pilot, and no chump from
# a blocker a cheaper unasked creature can replace on the same attacker.


def test_a_declaration_that_cannot_save_the_pilot_gets_no_chump_block() -> None:
    # 20 + 20 against 10 life, one 1/1: blocking either hit still leaves a lethal 20.
    # The old urgent rule threw the myr in anyway.
    state = _state(
        actor_board=_myrs(1),
        opponent_board=[_brute("a20", 20), _brute("b20", 20)],
        actor_life=10,
    )
    assert _declare(_policy(), state, {"myr-0": ["a20", "b20"]}) == {"myr-0": []}


def test_a_hopeless_declaration_still_blocks_where_the_block_kills() -> None:
    # The same hopeless table (43 damage, one blocker can take 20 off, 23 stay lethal),
    # but the dragon also has a 3/1 it survives and kills: that block keeps its value.
    state = _state(
        actor_board=[_card("dragon", "Dragon Token", 6, 6)],
        opponent_board=[
            _brute("a20", 20),
            _brute("b20", 20),
            _card("orc", "Merciless Executioner", 3, 1),
        ],
        actor_life=10,
    )
    assert _declare(_policy(), state, {"dragon": ["a20", "b20", "orc"]}) == {"dragon": ["orc"]}


def test_a_cheap_blocker_takes_the_chump_the_commander_was_asked_for_first() -> None:
    # 8 + 7 against 12 life is pressing. The engine asks the commander first; the 1/1
    # token behind it takes the same hit for a fraction of the value, so the commander
    # stays home and the token chumps the 8.
    state = _state(
        actor_board=[_card("cmd", "Esior, Wardwing Familiar", 3, 3), *_myrs(1)],
        opponent_board=[_brute("a8", 8), _brute("a7", 7)],
        actor_life=12,
    )
    frames = {"cmd": ["a8", "a7"], "myr-0": ["a8", "a7"]}
    assert _declare(_policy(), state, frames) == {"cmd": [], "myr-0": ["a8"]}


def test_the_commander_keeps_the_flyer_only_it_can_block() -> None:
    # The token cannot block the 8-power flyer, so that chump is no substitute case:
    # the commander takes the flyer, and the token takes the 9-power brute instead of
    # the commander wasting itself on the brute while the flyer comes through.
    state = _state(
        actor_board=[_card("cmd", "Esior, Wardwing Familiar", 3, 3), *_myrs(1)],
        opponent_board=[_brute("fly", 8, abilities=["Flying"]), _brute("ground", 9)],
        actor_life=12,
    )
    frames = {"cmd": ["fly", "ground"], "myr-0": ["ground"]}
    assert _declare(_policy(), state, frames) == {"cmd": ["fly"], "myr-0": ["ground"]}


def test_a_blocker_that_was_already_asked_is_no_substitute() -> None:
    # Control: the token is asked first and spends itself on the 8; when the commander
    # is asked, no unasked creature is left to take the 7, so the commander chumps it
    # (21 - 8 - 7 = 6 stays, the seat lives). A decline here would be a death sentence.
    state = _state(
        actor_board=[*_myrs(1), _card("cmd", "Esior, Wardwing Familiar", 3, 3)],
        opponent_board=[_brute("a8", 8), _brute("a7", 7), _brute("a6", 6)],
        actor_life=12,
    )
    frames = {"myr-0": ["a8", "a7", "a6"], "cmd": ["a8", "a7", "a6"]}
    assert _declare(_policy(), state, frames) == {"myr-0": ["a8"], "cmd": ["a7"]}


def test_a_substitute_that_takes_less_off_a_trampler_is_no_substitute() -> None:
    # Control: against the 9-power trampler the 2/8 takes eight damage off the table;
    # the 1/1 would take one. The 2/8 is not replaceable, so it blocks as before.
    state = _state(
        actor_board=[_card("big", "Fixture Wall", 2, 8), *_myrs(1)],
        opponent_board=[_brute("tramp", 9, abilities=["Trample"]), _brute("brute", 7)],
        actor_life=13,
    )
    frames = {"big": ["tramp", "brute"], "myr-0": ["tramp", "brute"]}
    assert _declare(_policy(), state, frames) == {"big": ["tramp"], "myr-0": []}


def test_a_dearer_substitute_is_no_substitute() -> None:
    # Control: the only unasked creature behind the 2/2 is the commander, worth more
    # than the 2/2. Nothing is gained by declining, so the 2/2 takes the chump.
    state = _state(
        actor_board=[
            _card("adept", "Fixture Adept", 2, 2),
            _card("cmd", "Esior, Wardwing Familiar", 3, 3),
        ],
        opponent_board=[_brute("a8", 8), _brute("a7", 7)],
        actor_life=12,
    )
    frames = {"adept": ["a8", "a7"], "cmd": ["a8", "a7"]}
    assert _declare(_policy(), state, frames) == {"adept": ["a8"], "cmd": ["a7"]}


def test_a_tapped_substitute_is_no_substitute() -> None:
    # Control: the token is tapped, so the engine will never ask it; the commander
    # cannot count on it and takes the chump itself.
    state = _state(
        actor_board=[
            _card("cmd", "Esior, Wardwing Familiar", 3, 3),
            _card("myr-0", "Fixture Myr", 1, 1, tapped=True),
        ],
        opponent_board=[_brute("a8", 8), _brute("a7", 7)],
        actor_life=12,
    )
    assert _declare(_policy(), state, {"cmd": ["a8", "a7"]}) == {"cmd": ["a8"]}


def test_two_blockers_do_not_decline_onto_the_same_substitute() -> None:
    # Regression, audit game s30002 turn 44: at 6 life against 21 + 6 + 5 + 4 the seat's
    # four blockers each chumped a different attacker and the seat lived. A substitute
    # rule without a coverage gate let two valuable blockers both decline onto the one
    # cheap creature behind them; it can take only one hit, the rest came through (15
    # damage at 6 life). With the gate, the first valuable blocker may decline - the
    # three behind it still cover enough - but the commander may not: with only the
    # 2/2 left behind it, 9 of the remaining 15 would stay unblocked. The 4-power
    # attacker comes through at the end, survivable at 6 life, and the 3/2 is saved.
    state = _state(
        actor_board=[
            _card("elf", "Fixture Myr", 1, 1),
            _card("mid", "Fixture Adept", 3, 2),
            _card("cmd", "Esior, Wardwing Familiar", 3, 3),
            _card("sub", "Fixture Adept", 2, 2),
        ],
        opponent_board=[
            _brute("a21", 21),
            _brute("a6", 6),
            _brute("a5", 5),
            _brute("a4", 4),
        ],
        actor_life=6,
    )
    frames = {blocker: ["a21", "a6", "a5", "a4"] for blocker in ("elf", "mid", "cmd", "sub")}
    assert _declare(_policy(), state, frames) == {
        "elf": ["a21"],
        "mid": [],
        "cmd": ["a6"],
        "sub": ["a5"],
    }


def test_a_decline_is_refused_when_the_later_blockers_cannot_cover() -> None:
    # 9 + 9 + 9 against 10 life, the commander and one token: the token alone takes
    # one hit off, 18 stay - not survivable - so the commander may not decline onto
    # it, however cheap the token is. Both block, the third 9 comes through, the
    # seat lives at 1. Without the gate the commander declined and the token then
    # faced a hopeless table and blocked nothing: 27 through, dead.
    state = _state(
        actor_board=[_card("cmd", "Esior, Wardwing Familiar", 3, 3), *_myrs(1)],
        opponent_board=[_brute("a9", 9), _brute("b9", 9), _brute("c9", 9)],
        actor_life=10,
    )
    frames = {"cmd": ["a9", "b9", "c9"], "myr-0": ["a9", "b9", "c9"]}
    answers = _declare(_policy(), state, frames)
    # Both block (which of the three identical 9s each one takes is the tie-break's
    # business); exactly one 9 comes through and the seat lives at 1.
    assert len(answers["cmd"]) == 1
    assert len(answers["myr-0"]) == 1
    assert answers["cmd"] != answers["myr-0"]


def test_two_tokens_carry_a_declaration_every_valuable_declines() -> None:
    # The gate's other side: two tokens behind three valuable blockers cover 8 + 7
    # on their own, so every valuable blocker declines and the tokens take the hits.
    state = _state(
        actor_board=[
            _card("cmd", "Esior, Wardwing Familiar", 3, 3),
            _card("adept", "Fixture Adept", 2, 2),
            _card("adept2", "Fixture Adept", 2, 2),
            *_myrs(2),
        ],
        opponent_board=[_brute("a8", 8), _brute("a7", 7)],
        actor_life=12,
    )
    frames = {blocker: ["a8", "a7"] for blocker in ("cmd", "adept", "adept2", "myr-0", "myr-1")}
    assert _declare(_policy(), state, frames) == {
        "cmd": [],
        "adept": [],
        "adept2": [],
        "myr-0": ["a8"],
        "myr-1": ["a7"],
    }


@pytest.mark.parametrize("all_taken_back", [True, False])
@pytest.mark.parametrize("required", [3, 4, 5, 7])
@pytest.mark.parametrize("blockers", [2, 3, 4])
@pytest.mark.parametrize("order", range(8))
def test_blockers_spread_over_attackers_that_each_need_exactly_one(
    required: int, blockers: int, order: int, all_taken_back: bool
) -> None:
    """Pilot-duel seed 713101018: a real game ended in BLOCKER_REASK_LIMIT.

    Nacatl War-Pride "must be blocked by exactly one creature if able" and attacks with a copy per
    creature of the defender. The declaration the engine takes puts every blocker on a War-Pride of
    its own, but the blockers climbed their ladders in step and always met on the same one. The
    model below follows the engine's checks: a War-Pride with two blockers loses both, then one
    blocker at a time that serves no requirement is taken off, and what stands is not asked again.
    Since #2691 the bridge takes the whole rejected declaration back; only paid blocks still stand.
    Which one the engine names first follows no order the pilot can see, hence the shuffles.
    """
    prides = [f"pride-{index}" for index in range(required)]
    others = ["lion", "leonin", "fractal"]
    state = _state(
        actor_board=_myrs(blockers),
        opponent_board=[
            *[_card(name, "Nacatl War-Pride", 3, 3) for name in prides],
            *[_brute(name, 2) for name in others],
        ],
    )
    names = [f"myr-{index}" for index in range(blockers)]
    policy = _policy()
    standing: dict[str, str] = {}
    engine = random.Random(order)
    for offset in range(1, 65):  # the bridge stops a game at 64 rounds
        free = {name: others + prides for name in names if name not in standing}
        for blocker, picked in _declare(policy, state, free, offset=offset).items():
            if picked:
                standing[blocker] = picked[0]
        crowded = [a for a in prides if list(standing.values()).count(a) > 1]
        if crowded:
            standing = {
                b: a for b, a in standing.items() if a not in crowded and not all_taken_back
            }
            continue
        idle = [name for name in names if standing.get(name) not in prides]
        if not idle or set(prides) <= set(standing.values()):
            return
        standing.pop(engine.choice(idle), None)
        if all_taken_back:
            standing = {}
    raise AssertionError("the pilot never spread its blockers")


@pytest.mark.parametrize("attackers", [2, 3, 5])
def test_spreading_still_reaches_a_menace_attacker_that_must_be_blocked(attackers: int) -> None:
    """The other side of the spread: here two blockers have to meet on one attacker."""
    names = [f"menace-{index}" for index in range(attackers)]
    state = _state(
        actor_board=_myrs(2),
        opponent_board=[_card(name, "Fixture Brute", 3, 3, abilities=["Menace"]) for name in names],
    )
    policy = _policy()
    for offset in range(1, 65):
        answers = _declare(policy, state, {"myr-0": names, "myr-1": names}, offset=offset)
        if answers["myr-0"] == answers["myr-1"] == [names[-1]]:
            return
    raise AssertionError("the two blockers never met on the attacker that must be blocked")


def test_enrage_attacker_is_not_blocked_non_lethally_at_healthy_life() -> None:
    """Chulane (2/4) at 38 life must not deal non-lethal damage into Bellowing Aegisaur (3/5)."""
    state = _state(
        actor_board=[_card("chulane", "Chulane, Teller of Tales", 2, 4)],
        opponent_board=[_card("aegisaur", "Bellowing Aegisaur", 3, 5)],
        actor_life=38,
    )
    state["commander_status"].append(
        {
            "owner_id": "actor",
            "name": "Chulane, Teller of Tales",
            "commander_damage_to_player": [],
            "casts_from_command": 1,
        }
    )
    assert _declare(_policy(), state, {"chulane": ["aegisaur"]}) == {"chulane": []}

    # Control 1: a lethal 5/5 blocker still kills Bellowing Aegisaur cleanly.
    lethal_state = _state(
        actor_board=[_card("angel", "Angel of Indemnity", 5, 5)],
        opponent_board=[_card("aegisaur", "Bellowing Aegisaur", 3, 5)],
        actor_life=38,
    )
    assert _declare(_policy(), lethal_state, {"angel": ["aegisaur"]}) == {"angel": ["aegisaur"]}

    # Control 2: a 0/5 wall deals 0 damage (does not trigger Enrage) and still blocks.
    wall_state = _state(
        actor_board=[_card("wall", "Fixture Wall", 0, 5)],
        opponent_board=[_card("aegisaur", "Bellowing Aegisaur", 3, 5)],
        actor_life=38,
    )
    assert _declare(_policy(), wall_state, {"wall": ["aegisaur"]}) == {"wall": ["aegisaur"]}

    # Control 3: at lethal life (3 life vs 3 power), Chulane still blocks to survive.
    low_life_state = _state(
        actor_board=[_card("chulane", "Chulane, Teller of Tales", 2, 4)],
        opponent_board=[_card("aegisaur", "Bellowing Aegisaur", 3, 5)],
        actor_life=3,
    )
    assert _declare(_policy(), low_life_state, {"chulane": ["aegisaur"]}) == {
        "chulane": ["aegisaur"]
    }


def test_commander_avoids_risky_one_toughness_margin_non_lethal_block_at_healthy_life() -> None:
    """Engine commander (2/4) skips a risky non-lethal block into a vanilla 3/5 at 38 life."""
    state = _state(
        actor_board=[_card("chulane", "Chulane, Teller of Tales", 2, 4)],
        opponent_board=[_card("brute", "Fixture Brute", 3, 5)],
        actor_life=38,
    )
    state["commander_status"].append(
        {
            "owner_id": "actor",
            "name": "Chulane, Teller of Tales",
            "commander_damage_to_player": [],
            "casts_from_command": 1,
        }
    )
    assert _declare(_policy(), state, {"chulane": ["brute"]}) == {"chulane": []}


def test_sequential_blockers_do_not_pile_onto_already_cleanly_killed_attacker() -> None:
    """Once Angel of Indemnity (5/5) cleanly kills Psychosis Crawler (2/2), others stay home."""
    state = _state(
        actor_board=[
            _card("angel", "Angel of Indemnity", 5, 5),
            _card("retriever", "Relic Retriever", 2, 1),
            _card("spirit", "Spirit Token", 3, 2),
            _card("warsinger", "Venerable Warsinger", 3, 3),
        ],
        opponent_board=[_card("crawler", "Psychosis Crawler", 2, 2)],
        actor_life=9,
    )
    frames = {
        "angel": ["crawler"],
        "retriever": ["crawler"],
        "spirit": ["crawler"],
        "warsinger": ["crawler"],
    }
    assert _declare(_policy(), state, frames) == {
        "angel": ["crawler"],
        "retriever": [],
        "spirit": [],
        "warsinger": [],
    }
