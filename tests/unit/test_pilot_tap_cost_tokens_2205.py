"""A "tap two untapped artifacts you control" cost gives up idle tokens before mana (#2205).

Measured on the pinned engine: of 142 Shimmer Dragon costs that offered two Clue or Food tokens
and a mana source, the pilot tapped a mana source in 100. The frames below carry the fields of
those native requests. Every control names what must stay as it was.
"""

from __future__ import annotations

import itertools
from typing import Any

import pytest

from commander_lab.engine.rules.full_game_pilot.choices import _ChoiceDecisions
from tests.unit.test_full_game_pilot_mana_and_may import _option, _policy, _request, _state

RULES = {
    "Clue Token": ["{2}, Sacrifice this artifact: Draw a card."],
    "Food Token": ["{2}, {T}, Sacrifice {this}: You gain 3 life."],
    "Treasure Token": ["{T}, Sacrifice this artifact: Add one mana of any color."],
    "Sol Ring": ["", "{T}: Add {C}{C}."],
    "Academy Manufactor": ["", "If you would create a Clue, Food, or Treasure token, ..."],
}


def _artifact(object_id: str, name: str, /, **changes: Any) -> dict[str, Any]:
    rules = RULES[name]
    creature = name == "Academy Manufactor"
    return {
        "object_id": object_id,
        "name": name,
        "power": 1 if creature else 0,
        "toughness": 3 if creature else 0,
        "tapped": False,
        "face_down": False,
        "is_token": name.endswith(" Token"),
        "producible_mana_colors": [],
        "abilities": list(rules),
        "ability_count": len(rules),
    } | changes


CLUE_A, CLUE_B = _artifact("clue-a", "Clue Token"), _artifact("clue-b", "Clue Token")
FOOD_A, FOOD_B = _artifact("food-a", "Food Token"), _artifact("food-b", "Food Token")
TREASURE, RING = _artifact("treasure", "Treasure Token"), _artifact("ring", "Sol Ring")
MANUFACTOR = _artifact("manufactor", "Academy Manufactor")


def _cost(*offered: dict[str, Any], offset: int = 1, seat: int = 0, **source: Any) -> dict:
    state = _state(step="precombat_main")
    owner = state["players"][seat]
    owner["battlefield"].extend({**item, "controller_id": owner["player_id"]} for item in offered)
    options = [
        _option(
            item["object_id"],
            "choice",
            item["name"],
            object_id=item["object_id"],
            name=item["name"],
            zone="battlefield",
            zone_index=index,
        )
        for index, item in enumerate(offered)
    ]
    request = _request(
        "choose_object",
        options,
        context={"targeted": False, "outcome": "tap", "required": False},
        state=state,
        prompt="Select untapped artifacts you control (selected 0 of 2, min 2)",
    )
    request |= {"minimum_selections": 2, "maximum_selections": 2, "decision_offset": offset}
    request["source_object"] = {
        "source_object_id": "dragon",
        "ability_original_id": "dragon-draw",
        "ability_type": "activated_nonmana",
        "source_name": "Shimmer Dragon",
    } | source
    return request


def _picks(request: dict[str, Any]) -> list[str]:
    return _policy().decide(request)["selected_option_ids"]


def _old_picks(request: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> list[str]:
    with monkeypatch.context() as patch:
        patch.setattr(
            _ChoiceDecisions, "_idle_tokens_for_tap_cost", staticmethod(lambda *_args: {})
        )
        return _picks(request)


def test_two_clues_pay_in_every_offer_order_and_the_mana_stays() -> None:
    orders = list(itertools.permutations((CLUE_A, CLUE_B, TREASURE, RING, FOOD_A)))
    assert len(orders) == 120
    for offset, offered in enumerate(orders, start=1):
        assert set(_picks(_cost(*offered, offset=offset))) == {"clue-a", "clue-b"}


def test_food_pays_before_mana_but_after_a_clue() -> None:
    for offset in range(1, 21):
        assert set(_picks(_cost(TREASURE, FOOD_A, FOOD_B, offset=offset))) == {"food-a", "food-b"}
        assert set(_picks(_cost(TREASURE, FOOD_A, CLUE_A, FOOD_B, offset=offset))) >= {"clue-a"}


def test_the_only_clue_pays_and_the_second_pick_keeps_its_old_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for offset in range(1, 21):
        request = _cost(TREASURE, CLUE_A, MANUFACTOR, RING, offset=offset)
        first, second = _picks(request)
        rest = _cost(TREASURE, MANUFACTOR, RING, offset=offset)
        assert first == "clue-a"
        assert second == _old_picks(rest, monkeypatch)[0]


def test_a_forced_minimum_still_pays_with_mana() -> None:
    assert set(_picks(_cost(TREASURE, RING))) == {"treasure", "ring"}
    assert set(_picks(_cost(TREASURE, CLUE_A))) == {"treasure", "clue-a"}


@pytest.mark.parametrize(
    "changes",
    [
        {"tapped": True},
        {"tapped": None},
        {"face_down": True},
        {"is_token": False},
        {"power": 3, "toughness": 3},
        {"name": "Howling Mine"},
        {"name": "Trinisphere"},
        {"name": "Dryad Arbor", "abilities": [], "ability_count": 0},
        {"abilities": None},
        {"ability_count": 2},
        {"producible_mana_colors": ["U"]},
        {"abilities": ["{T}: Add {U}.", RULES["Clue Token"][0]], "ability_count": 2},
    ],
    ids=str,
)
def test_a_token_that_is_not_plainly_idle_keeps_the_old_pick(
    changes: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    clues = [_artifact(f"clue-{n}", "Clue Token", **changes) for n in range(2)]
    for offset in range(1, 11):
        request = _cost(TREASURE, *clues, RING, offset=offset)
        assert _picks(request) == _old_picks(request, monkeypatch)


@pytest.mark.parametrize(
    "change",
    [
        lambda request: request.update(source_object=None),
        lambda request: request["source_object"].update(ability_type="spell"),
        lambda request: request["source_object"].update(ability_type="activated_mana"),
        lambda request: request["context"].update(targeted=True),
        lambda request: request["context"].pop("targeted"),
        lambda request: request["context"].update(outcome="sacrifice"),
        lambda request: request.update(decision_class="target"),
        lambda request: [
            option["metadata"].pop("object_id") for option in request["legal_options"]
        ],
    ],
    ids=["no-source", "spell", "mana", "targeted", "untold", "sacrifice", "target", "no-ids"],
)
def test_every_other_choice_keeps_the_old_pick(
    change: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    for offset in range(1, 11):
        request = _cost(TREASURE, CLUE_A, CLUE_B, RING, offset=offset)
        change(request)
        assert _picks(request) == _old_picks(request, monkeypatch)


def test_tokens_an_opponent_controls_keep_the_old_pick(monkeypatch: pytest.MonkeyPatch) -> None:
    for offset in range(1, 11):
        request = _cost(TREASURE, CLUE_A, CLUE_B, RING, offset=offset, seat=1)
        assert _picks(request) == _old_picks(request, monkeypatch)
