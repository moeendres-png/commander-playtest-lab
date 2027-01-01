"""Pilot findings R6-01..10 of the code review, through the production policy and scores."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from commander_lab.agents.card_knowledge import card_facts, evasion
from commander_lab.engine.rules.full_game import FullGameBridgeSession
from commander_lab.engine.rules.full_game_pilot_lands import enters_tapped
from commander_lab.engine.rules.full_game_pilot_views import block_score
from commander_lab.studio.games import RecordingPolicy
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


_EXPENSIVE_HAND = [
    "Forest",
    "Forest",
    "Craterhoof Behemoth",
    "Avenger of Zendikar",
    "Hornet Queen",
    "Llanowar Elves",
    "Cultivate",
]


def _mulligan(players: int, override: int | None = None) -> list[str]:
    policy = _policy(players)
    policy.free_mulligans = override
    options = [
        {"option_id": kind, "label": kind, "option_type": kind, "metadata": {}}
        for kind in ("keep", "mulligan")
    ]
    request = _request("mulligan", options, _state(hand=_EXPENSIVE_HAND))
    return policy.decide(request)["selected_option_ids"]


def test_a_two_seat_table_has_no_free_mulligan() -> None:
    assert _mulligan(2) == ["keep"]
    assert _mulligan(4) == ["mulligan"]


@pytest.mark.parametrize(("players", "override", "expected"), [(2, 1, "mulligan"), (4, 0, "keep")])
def test_the_free_mulligan_override_of_the_table_counts(
    players: int, override: int, expected: str
) -> None:
    assert _mulligan(players, override) == [expected]


def test_a_created_game_tells_the_wrapped_pilots_its_mulligan_override() -> None:
    policy = _policy(2)
    runner = SimpleNamespace(_open_game=lambda *_args, **_kwargs: {}, combat_look_ahead=False)
    session = SimpleNamespace(runner=runner, client=None)
    FullGameBridgeSession.create_game(
        session,  # type: ignore[arg-type]
        SimpleNamespace(seed=1, scenario_id="s", candidate_id="c"),  # type: ignore[arg-type]
        (),
        RecordingPolicy(policy, None),  # type: ignore[arg-type]
        free_mulligans=2,
    )
    assert policy.free_mulligans == 2


def test_a_counterspell_takes_the_worthier_of_two_opposing_spells() -> None:
    stack = [
        {"object_id": "wrath", "name": "Damnation", "controller_id": "opponent-1"},
        {"object_id": "cantrip", "name": "Ponder", "controller_id": "opponent-1"},
    ]
    options = [
        {
            "option_id": item["object_id"],
            "label": item["name"],
            "option_type": "target",
            "metadata": {"object_id": item["object_id"], "zone": "stack", "name": item["name"]},
        }
        for item in stack
    ]
    state = _state(stack=stack)
    for offset in range(1, 21):
        request = _request(
            "target", options, state, context={"outcome": "detriment"}, offset=offset
        )
        assert _policy().decide(request)["selected_option_ids"] == ["wrath"]


def _amount(prompt: str, *, life: int, source: str = "", maximum: int | None = None) -> int:
    request = _request(
        "amount",
        [],
        _state(actor_life=life),
        minimum=0,
        maximum=0,
        prompt=prompt,
        context={"numeric_min": 0, "numeric_max": life if maximum is None else maximum},
    )
    if source:
        request["source_object"] = {"source_name": source}
    return _policy().decide(request)["numeric_choice"]


@pytest.mark.parametrize(
    "prompt",
    [
        "Pay any amount of life",
        "Pay how many life?",
        "How much life do you pay?",
        "Choose amount of life to bid",
    ],
)
def test_paying_life_keeps_a_reserve(prompt: str) -> None:
    assert _amount(prompt, life=38) == 28
    assert _amount(prompt, life=7) == 0


def test_the_source_text_names_a_life_payment_the_prompt_does_not() -> None:
    assert _amount("amount", life=30, source="Necrodominance") == 20


def test_another_number_question_still_takes_the_maximum() -> None:
    assert _amount("How many counters?", life=38, maximum=5) == 5
    assert _amount("Pay any amount of {E}", life=38, maximum=30) == 30


def _may(
    outcome: str,
    prompt: str,
    offset: int = 1,
    *,
    source: str = "",
    board: list[dict[str, Any]] | None = None,
    library: int = 90,
) -> str:
    options = [
        {
            "option_id": word,
            "label": word,
            "option_type": "boolean",
            "metadata": {"value": word == "yes"},
        }
        for word in ("yes", "no")
    ]
    request = _request(
        "choose_use",
        options,
        _state(actor_board=board),
        prompt=prompt,
        context={"outcome": outcome},
        offset=offset,
    )
    request["pilot_state"]["players"][0]["library_count"] = library
    if source:
        request["source_object"] = {"source_name": source}
    return _policy().decide(request)["selected_option_ids"][0]


@pytest.mark.parametrize(
    ("outcome", "prompt"),
    [
        ("loselife", "Pay 5 life?"),
        ("sacrifice", "Sacrifice a creature?"),
        ("discard", "Discard a nonland card?"),
        ("damage", "Use the ability?"),
        ("loselife", "Make Test Demon deal 4 damage to you?"),
        ("aidontuseit", "Sacrifice a creature?"),
    ],
)
def test_a_bare_cost_is_declined(outcome: str, prompt: str) -> None:
    assert _may(outcome, prompt) == "no"


@pytest.mark.parametrize(
    ("outcome", "prompt"),
    [
        ("sacrifice", "Sacrifice a creature and draw two cards?"),
        ("damage", "You may have Test Imp deal 2 damage to any target"),
        ("damage", "Pay {2}{R} to do the damage?"),
        ("destroypermanent", "You may destroy target artifact"),
        ("neutral", "Search your library?"),
        ("drawcard", "Use the ability?"),
        ("aidontuseit", "Pay Kicker {2} ?"),
    ],
)
def test_a_cost_with_a_benefit_and_a_plain_benefit_are_still_taken(
    outcome: str, prompt: str
) -> None:
    assert _may(outcome, prompt) == "yes"


_TOKEN = _card("t", "Zombie Token", 2, 2, is_token=True)
_WEAK_TOKEN = _card("t", "Saproling Token", 1, 1, is_token=True)
_TREASURE = _card("t", "Treasure Token", is_token=True)
_BARGAIN = "Bargain? (To Bargain, sacrifice an artifact, enchantment, or token)"
_CASUALTY = "Sacrifice a creature with power 2 or greater?"
_SUTURE = "Whenever a creature an opponent controls enters, you may have that player lose 1 life."


@pytest.mark.parametrize(
    ("outcome", "prompt", "source", "board", "answer"),
    [
        # The pilot's own removal, asked again once its target is chosen.
        ("destroypermanent", "Destroy creature?", "Noxious Gearhulk", None, "yes"),
        ("destroypermanent", "Destroy creature?", "Desolation Giant", None, "no"),
        # Do it or lose the permanent.
        (
            "exile",
            "Discard land? (Otherwise Mox Diamond goes to graveyard)",
            "Mox Diamond",
            None,
            "yes",
        ),
        ("sacrifice", "Return an artifact you control to its owner's hand?", "", None, "yes"),
        ("sacrifice", "Return an enchantment to its owner's hand?", "", None, "yes"),
        (
            "returntohand",
            "Return another creature you control to its owner's hand?",
            "",
            None,
            "yes",
        ),
        ("aidontuseit", "Return a land you control to its owner's hand?", "", None, "no"),
        # Harm to somebody else.
        ("damage", _SUTURE, "Suture Priest", None, "yes"),
        ("discard", "You may have defending player discard a card.", "", None, "yes"),
        ("discard", "You may mill two cards.", "", None, "yes"),
        ("discard", "You may discard your hand, then draw three cards.", "", None, "yes"),
        ("damage", "Blight 1 and it deals 2 damage to any target?", "", None, "yes"),
        # Optional casting costs: paid with a spare object.
        ("sacrifice", _BARGAIN, "", [_TREASURE], "yes"),
        ("sacrifice", _BARGAIN, "", None, "no"),
        ("sacrifice", _CASUALTY, "", [_TOKEN], "yes"),
        ("sacrifice", _CASUALTY, "", [_WEAK_TOKEN], "no"),
        ("exile", "Blight 1?", "", [_TOKEN], "yes"),
        ("exile", "Blight 1?", "", [_TREASURE], "no"),
        ("exile", "Collect evidence 6?", "", None, "yes"),
        ("exile", "Behold a Dragon?", "", None, "yes"),
        ("exile", "Waterbend {4}?", "", None, "yes"),
    ],
)
def test_a_may_question_is_judged(
    outcome: str,
    prompt: str,
    source: str,
    board: list[dict[str, Any]] | None,
    answer: str,
) -> None:
    answers = {_may(outcome, prompt, offset, source=source, board=board) for offset in range(1, 9)}
    assert answers == {answer}


def test_self_mill_stops_when_the_library_runs_out() -> None:
    assert _may("discard", "You may mill two cards.", library=6) == "no"


def test_the_unblockable_pattern_is_built_once_per_card() -> None:
    from commander_lab.agents.card_knowledge import _unblockable_pattern

    assert _unblockable_pattern("slither blade") is _unblockable_pattern("slither blade")
    assert _unblockable_pattern.cache_info().maxsize is not None


@pytest.mark.parametrize(
    ("outcome", "prompt"),
    [
        ("neutral", "Use the ability?"),
        ("sacrifice", "Sacrifice a nontoken creature or lose 4 life?"),
    ],
)
def test_a_real_tie_goes_to_the_seeded_rng(
    outcome: str, prompt: str, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    answers = [_may(outcome, prompt, offset) for offset in range(1, 31)]
    assert set(answers) == {"yes", "no"}
    assert answers == [_may(outcome, prompt, offset) for offset in range(1, 31)]
    assert "UNDECIDED_OUTCOME" in caplog.text


@pytest.mark.parametrize(
    "name",
    ["Amphin Pathmage", "Aboshan, Cephalid Emperor"],
)
def test_an_attacker_that_only_mentions_evasion_is_held_like_any_other(name: str) -> None:
    facts = card_facts(name)
    assert facts is not None
    rules = facts.oracle_text.split("\n")
    attacker = _card("a", name, 2, 2, abilities=rules)
    assert _attacks(attacker, _fighter("b", 9, 9)) == ["hold"]


@pytest.mark.parametrize(
    ("abilities", "expected"),
    [
        (["Flying <i>(It can't be blocked except by creatures with flying.)</i>"], {"flying"}),
        (["flying, first strike"], {"flying", "first strike"}),
        (["{this} can't be blocked."], {"unblockable"}),
        (["Flying, protection from white and from black"], {"flying"}),
        (["{this} can't be blocked by creatures with power 2 or less."], set()),
        (["Creatures you control have flying and can't be blocked."], set()),
        (["{2}{U}: Target creature can't be blocked this turn."], set()),
        (["As long as you control an artifact, {this} has deathtouch."], set()),
    ],
)
def test_a_keyword_needs_a_keyword_line(abilities: list[str], expected: set[str]) -> None:
    assert evasion(None, abilities) == expected


def test_the_printed_own_name_is_read_for_unblockable() -> None:
    facts = card_facts("Tetsuko Umezawa, Fugitive")
    assert facts is not None
    assert "unblockable" not in evasion(facts, ())
    assert "unblockable" in evasion(card_facts("Slither Blade"), ())
    assert "unblockable" in evasion(facts, ["Tetsuko Umezawa, Fugitive can't be blocked."])


@pytest.mark.parametrize(("alive", "tapped"), [(0, True), (1, True), (2, False), (3, False)])
def test_a_two_opponent_land_counts_the_living_opponents(alive: int, tapped: bool) -> None:
    facts = card_facts("Sea of Clouds")
    assert facts is not None
    state = _state()
    for index, opponent in enumerate(state["players"][1:]):
        opponent["has_lost"] = index >= alive
    assert enters_tapped(facts, state) is tapped
