"""Play errors seen in recorded four-player games (#2487).

Each test pins one recorded mistake as a small synthetic frame and keeps a control beside it in
which the same action is the sensible one. The pilot only chooses among offered options.
"""

from __future__ import annotations

from typing import Any

from tests.unit.test_full_game_pilot_judgment import _card, _policy, _request, _state

_PASS = {
    "option_id": "pass",
    "label": "Pass priority",
    "option_type": "pass_priority",
    "metadata": {},
}


def _ability(source_id: str, name: str, text: str, **metadata: Any) -> dict[str, Any]:
    return {
        "option_id": f"use-{source_id}",
        "label": f"{name} — {text}",
        "option_type": "activated_ability",
        "metadata": {
            "source_name": name,
            "source_object_id": source_id,
            "ability_type": "activated_nonmana",
            "mana_cost_generic": 0,
            **metadata,
        },
    }


def _priority(state: dict[str, Any], *options: dict[str, Any], offset: int = 1) -> str:
    response = _policy().decide(_request("priority", [_PASS, *options], state, offset=offset))
    return str(response["selected_option_ids"][0])


def _frame(**kwargs: Any) -> dict[str, Any]:
    """A state whose lands print their mana ability, as the bridge's frames do."""
    state = _state(**kwargs)
    for item in state["players"][0]["battlefield"]:
        if item["name"] == "Island":
            item["abilities"] = ["{T}: Add {U}."]
    return state


def _tap_lands(state: dict[str, Any]) -> dict[str, Any]:
    for item in state["players"][0]["battlefield"]:
        if item["name"] == "Island":
            item["tapped"] = True
    return state


_MIRROR = (
    "{X}: Until end of turn, creatures you control have base power and toughness X/X and gain "
    "all creature types."
)


def test_x_ability_with_no_mana_left_for_x_is_withheld() -> None:
    state = _tap_lands(_frame(actor_board=[_card("pinger", "Pinger Token", 1, 1)]))
    use = _ability("pinger", "Pinger Token", "{X}, {T}: {this} deals X damage to any target.")
    assert _priority(state, use) == "pass"
    untapped = _frame(actor_board=[_card("pinger", "Pinger Token", 1, 1)])
    assert _priority(untapped, use) == "use-pinger"


def test_base_size_x_ability_needs_mana_for_x() -> None:
    board = [_card("mirror", "Mirror Entity", 1, 1), _card("soldier", "Soldier Token", 1, 1)]
    use = _ability("mirror", "Mirror Entity", _MIRROR)
    assert _priority(_tap_lands(_frame(actor_board=board)), use) == "pass"
    assert _priority(_frame(actor_board=board), use) == "use-mirror"


def test_base_size_x_ability_that_would_shrink_the_board_is_withheld() -> None:
    # Three lands give X = 3: a 6/4 and a 4/3 would both become 3/3.
    board = [
        _card("mirror", "Mirror Entity", 1, 1),
        _card("jetmir", "Jetmir, Nexus of Revels", 6, 4),
        _card("lizard", "Frog Lizard Token", 4, 3),
    ]
    use = _ability("mirror", "Mirror Entity", _MIRROR)
    assert _priority(_frame(actor_board=board), use) == "pass"


def test_base_size_x_ability_that_would_kill_a_creature_is_withheld() -> None:
    # The board grows overall, but the damaged wall has 3 damage and would have toughness 3.
    board = [
        _card("mirror", "Mirror Entity", 1, 1),
        *[_card(f"soldier-{i}", "Soldier Token", 1, 1) for i in range(3)],
        _card("wall", "Wall Token", 1, 5, damage=3),
    ]
    use = _ability("mirror", "Mirror Entity", _MIRROR)
    assert _priority(_frame(actor_board=board), use) == "pass"


def test_base_size_x_ability_keeps_counters_on_top_of_x() -> None:
    board = [
        _card("mirror", "Mirror Entity", 1, 1),
        _card("ooze", "Ooze Token", 5, 5, counters=["+1/+1=4"]),
        *[_card(f"soldier-{i}", "Soldier Token", 1, 1) for i in range(3)],
    ]
    use = _ability("mirror", "Mirror Entity", _MIRROR)
    assert _priority(_frame(actor_board=board), use) == "use-mirror"
