"""Play errors seen in recorded four-player games (#2487).

Each test pins one recorded mistake as a small synthetic frame and keeps a control beside it in
which the same action is the sensible one. The pilot only chooses among offered options.
"""

from __future__ import annotations

from typing import Any

import pytest

from commander_lab.agents.card_knowledge import card_facts
from commander_lab.engine.rules.full_game_pilot_abilities import _removes, mana_x_cost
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
        _card("ooze", "Ooze Token", 5, 5, counters=[{"type": "+1/+1", "count": 4}]),
        *[_card(f"soldier-{i}", "Soldier Token", 1, 1) for i in range(3)],
    ]
    use = _ability("mirror", "Mirror Entity", _MIRROR)
    assert _priority(_frame(actor_board=board), use) == "use-mirror"


_TAP_UNTAP = "stack ability (+1: Tap target permanent, then untap another target permanent.)"


def _pick(
    state: dict[str, Any],
    ids: list[str],
    *,
    outcome: str,
    description: str,
    minimum: int = 1,
    source: str = "Ral Zarek",
) -> list[str]:
    """Answer a target ask over the permanents ``ids``; returns the chosen ids."""
    permanents = {item["object_id"]: item for p in state["players"] for item in p["battlefield"]}
    options = [
        {
            "option_id": object_id,
            "label": permanents[object_id]["name"],
            "option_type": "target",
            "metadata": {
                "object_id": object_id,
                "name": permanents[object_id]["name"],
                "zone": "battlefield",
                "zone_index": index,
            },
        }
        for index, object_id in enumerate(ids)
    ]
    request = _request(
        "target",
        options,
        state,
        minimum=minimum,
        context={"outcome": outcome, "targeted": True, "target_description": description},
    )
    request["source_object"] = {
        "source_object_id": "source",
        "source_name": source,
        "ability_type": "activated_nonmana",
    }
    return list(_policy().decide(request)["selected_option_ids"])


def _on_stack(name: str) -> list[dict[str, Any]]:
    return [{"object_id": "on-stack", "name": name, "controller_id": "actor"}]


def _tap_untap_state(text: str = _TAP_UNTAP) -> dict[str, Any]:
    return _frame(
        actor_board=[
            _card("own-land", "Island", tapped=True, abilities=["{T}: Add {U}."]),
            _card("own-bear", "Bear Token", 2, 2, tapped=True),
        ],
        opponent_board=[
            _card("avatar", "Avatar of Woe", 6, 5, tapped=True),
            _card("myr", "Iron Myr", 1, 1),
        ],
        stack=_on_stack(text),
    )


def test_tap_then_untap_taps_an_untapped_opposing_permanent() -> None:
    state = _tap_untap_state()
    chosen = _pick(
        state, ["avatar", "myr", "own-bear"], outcome="tap", description="target permanent"
    )
    assert chosen == ["myr"]


def test_tap_then_untap_untaps_an_own_tapped_mana_source() -> None:
    ids = ["avatar", "own-bear", "own-land", "myr"]
    second = "another target permanent"
    assert _pick(_tap_untap_state(), ids, outcome="tap", description=second) == ["own-land"]
    without_land = ["avatar", "own-bear", "myr"]
    assert _pick(_tap_untap_state(), without_land, outcome="tap", description=second) == [
        "own-bear"
    ]


def test_a_plain_tap_effect_still_goes_to_the_opponent() -> None:
    state = _tap_untap_state("stack ability ({T}: Tap target permanent.)")
    chosen = _pick(
        state, ["avatar", "own-bear", "own-land"], outcome="tap", description="target permanent"
    )
    assert chosen == ["avatar"]


_FLIP = (
    "{0}: If this permanent is on the battlefield, flip a coin. If you win the flip, exile this "
    "permanent and return it to the battlefield under its owner's control at the beginning of "
    "the next end step. If you lose the flip, sacrifice it."
)


def _flip_priority(*stack: tuple[str, str]) -> str:
    state = _frame(
        actor_board=[_card("sliver", "Frenetic Sliver", 2, 2)],
        stack=[
            {"object_id": f"stack-{i}", "name": name, "controller_id": controller}
            for i, (name, controller) in enumerate(stack)
        ],
    )
    return _priority(state, _ability("sliver", "Frenetic Sliver", _FLIP))


def test_a_coin_flip_for_the_permanent_is_not_taken_without_a_threat() -> None:
    assert _flip_priority() == "pass"
    assert _flip_priority(("stack ability (Equip {0})", "opponent-1")) == "pass"
    assert _flip_priority(("Lightning Greaves", "opponent-1")) == "pass"


def test_a_coin_flip_escapes_removal_on_the_stack() -> None:
    assert _flip_priority(("Swords to Plowshares", "opponent-1")) == "use-sliver"
    assert _flip_priority(("Wrath of God", "opponent-1")) == "use-sliver"
    trigger = "stack ability (When {this} enters, destroy target nonland permanent.)"
    assert _flip_priority((trigger, "opponent-1")) == "use-sliver"


def test_a_coin_flip_is_not_repeated_while_one_is_waiting() -> None:
    stack = [(f"stack ability ({_FLIP})", "actor"), ("Swords to Plowshares", "opponent-1")]
    assert _flip_priority(*stack) == "pass"


_FLASH = "{G}{U}, {T}: You may cast spells this turn as though they had flash."


def _timed(state: dict[str, Any], step: str, *, own: bool) -> dict[str, Any]:
    state["step"] = state["phase"] = step
    state["active_player_id"] = "actor" if own else "opponent-1"
    return state


def _refuge_priority(step: str, *, own: bool, hand: list[str]) -> str:
    refuge = _card("refuge", "Alchemist's Refuge", abilities=["{T}: Add {C}."])
    state = _timed(_frame(actor_board=[refuge], hand=hand), step, own=own)
    return _priority(state, _ability("refuge", "Alchemist's Refuge", _FLASH))


def test_a_flash_permission_is_not_bought_on_the_own_turn() -> None:
    for step in ("upkeep", "precombat_main", "end_turn"):
        assert _refuge_priority(step, own=True, hand=["Claim Jumper"]) == "pass"


def test_a_flash_permission_needs_a_card_that_could_use_it() -> None:
    assert _refuge_priority("end_turn", own=False, hand=[]) == "pass"
    assert _refuge_priority("end_turn", own=False, hand=["Counterspell", "Island"]) == "pass"
    # Two mana go into the permission: nothing is left for a six-drop.
    assert _refuge_priority("end_turn", own=False, hand=["Niv-Mizzet, Parun"]) == "pass"
    assert _refuge_priority("end_turn", own=False, hand=["Sol Ring"]) == "use-refuge"


_TIERED = (
    "Tiered <i>(Choose one additional cost.)</i><br>&bull <i>Cross-Slash</i> &mdash; {0} &mdash; "
    "Destroy target tapped creature.<br>&bull <i>Omnislash</i> &mdash; {3}{W} &mdash; "
    "Destroy all tapped creatures.<br>"
)


def _tiered_modes(lands: int) -> set[str]:
    """The modes chosen over twenty decisions: modes that score alike are drawn by the rng."""
    state = _frame(
        opponent_board=[
            _card("avatar", "Avatar of Woe", 6, 5, tapped=True),
            _card("myr", "Iron Myr", 1, 1, tapped=True),
        ]
    )
    state["players"][0]["battlefield"] = [
        _card(f"plains-{i}", "Plains", abilities=["{T}: Add {W}."]) for i in range(lands)
    ]
    modes = {
        "cross": "destroy target tapped creature.",
        "omni": "destroy all tapped creatures.",
    }
    options = [
        {
            "option_id": key,
            "label": text,
            "option_type": "mode",
            "metadata": {"mode_targets_available": True},
        }
        for key, text in modes.items()
    ]
    chosen: set[str] = set()
    for offset in range(1, 21):
        request = _request("mode", options, state, prompt=_TIERED, offset=offset)
        request["source_object"] = {
            "source_object_id": "limit-break",
            "source_name": "Cloud's Limit Break",
            "ability_type": "spell",
        }
        chosen.add(str(_policy().decide(request)["selected_option_ids"][0]))
    return chosen


def test_a_tiered_mode_that_cannot_be_paid_is_not_chosen() -> None:
    # {1}{W} plus {3}{W} is six mana.
    assert _tiered_modes(5) == {"cross"}
    assert "omni" in _tiered_modes(6)


def _destroy(ids: list[str], minimum: int = 0) -> list[str]:
    state = _frame(
        actor_board=[_card("elena", "Elena, Turk Recruit", 3, 4, tapped=True)],
        opponent_board=[_card("myr", "Iron Myr", 1, 1, tapped=True)],
    )
    return _pick(
        state,
        ids,
        outcome="destroypermanent",
        description="any number of target tapped creatures with different controllers",
        minimum=minimum,
        source="Cloud's Limit Break",
    )


def test_an_optional_harmful_target_is_not_spent_on_an_own_permanent() -> None:
    assert _destroy(["elena"]) == []
    assert _destroy(["elena", "myr"]) == ["myr"]
    # A target the engine requires is still named.
    assert _destroy(["elena"], minimum=1) == ["elena"]


_YES_NO = [
    {"option_id": "yes", "label": "Yes", "option_type": "boolean", "metadata": {"value": True}},
    {"option_id": "no", "label": "No", "option_type": "boolean", "metadata": {"value": False}},
]
_PONDER = {"source_object_id": "ponder", "source_name": "Ponder", "ability_type": "spell"}


def _yes_no(prompt: str) -> str:
    request = _request(
        "choose_use", _YES_NO, _frame(), context={"outcome": "benefit"}, prompt=prompt
    )
    return str(_policy().decide(request)["selected_option_ids"][0])


def test_a_commander_is_not_moved_to_the_command_zone_instead_of_the_hand() -> None:
    name = "<font color='#DAA520' object_id='x'>Rin and Seri, Inseparable</font> [426]"
    assert _yes_no(f"Move {name} to command zone instead of your hand?") == "no"
    for zone in ("graveyard", "exile", "library"):
        assert _yes_no(f"Move {name} to command zone instead of {zone}?") == "yes"


def _shuffle_after(cards: list[str], *, lands: int = 1, interrupted: bool = False) -> str:
    """Order the looked-at cards, then answer "Shuffle your library?" with the same policy."""
    state = _frame()
    state["players"][0]["battlefield"] = [
        _card(f"island-{i}", "Island", abilities=["{T}: Add {U}."]) for i in range(lands)
    ]
    policy = _policy()
    ordering = _request(
        "choose_object",
        [
            {
                "option_id": f"card-{i}",
                "label": name,
                "option_type": "target",
                "metadata": {"object_id": f"card-{i}", "name": name},
            }
            for i, name in enumerate(cards)
        ],
        state,
        context={"outcome": "neutral", "targeted": False},
        prompt="Select a card ORDER to put on the TOP of your library (last one chosen will be "
        "topmost)",
    )
    ordering["source_object"] = _PONDER
    policy.decide(ordering)
    if interrupted:
        policy.decide(_request("priority", [_PASS], state, offset=2))
    shuffle = _request(
        "choose_use",
        _YES_NO,
        state,
        context={"outcome": "benefit"},
        prompt="Shuffle your library?",
        offset=3,
    )
    shuffle["source_object"] = _PONDER
    return str(policy.decide(shuffle)["selected_option_ids"][0])


def test_the_library_is_not_shuffled_after_ordering_useful_cards() -> None:
    assert _shuffle_after(["Niv-Mizzet, Parun", "Inventors' Fair", "Chaos Warp"]) == "no"
    assert _shuffle_after(["Some Unknown Card", "Niv-Mizzet, Parun"]) == "no"
    # Six lands out already: two more lands and a six-drop are not worth keeping.
    assert _shuffle_after(["Island", "Island", "Niv-Mizzet, Parun"], lands=6) == "yes"
    # Without the ordering right before it, the question is answered as before.
    assert _yes_no("Shuffle your library?") == "yes"
    assert _shuffle_after(["Chaos Warp"], interrupted=True) == "yes"


_ZACK = (
    "{1}, Sacrifice {this}: Target creature you control gains indestructible until end of turn. "
    "Put {this}'s counters on that creature and attach an Equipment that was attached to {this} "
    "to that creature."
)


def _zack_priority(
    *opposing: str, step: str = "precombat_main", text: str = _ZACK, equipped: bool = False
) -> str:
    clamp = _card("clamp", "Skullclamp", abilities=["Whenever equipped creature dies, draw two."])
    zack = _card("zack", "Zack Fair", 1, 2, attachments=["clamp"] if equipped else [])
    state = _frame(
        actor_board=[zack, clamp, _card("bear", "Bear Token", 2, 2)],
        stack=[
            {"object_id": f"stack-{i}", "name": name, "controller_id": "opponent-1"}
            for i, name in enumerate(opposing)
        ],
    )
    state["step"] = step
    return _priority(state, _ability("zack", "Zack Fair", text, mana_cost_generic=1))


def test_a_creature_is_not_sacrificed_for_protection_without_a_threat() -> None:
    assert _zack_priority() == "pass"
    assert _zack_priority("stack ability (Equip {0})") == "pass"


def test_an_equipment_that_draws_on_death_still_counts_on_the_sacrificed_creature() -> None:
    assert _zack_priority(equipped=True) == "use-zack"


def test_a_creature_is_sacrificed_for_protection_against_a_threat_or_in_combat() -> None:
    assert _zack_priority("Wrath of God") == "use-zack"
    assert _zack_priority("Swords to Plowshares") == "use-zack"
    assert _zack_priority(step="declare_blockers") == "use-zack"


def test_protection_that_also_leaves_something_lasting_is_judged_as_before() -> None:
    lasting = (
        "Sacrifice a creature: {this} gains indestructible until end of turn. Put a +1/+1 "
        "counter on it."
    )
    assert _zack_priority(text=lasting) == "use-zack"


def _put_back(cards: list[str], prompt: str) -> list[str]:
    """The order in which the pilot picks ``cards``, asked one card at a time."""
    policy, left, order = _policy(), list(cards), []
    for offset in range(1, len(cards) + 1):
        options = [
            {
                "option_id": f"card-{name}",
                "label": name,
                "option_type": "target",
                "metadata": {"object_id": f"card-{name}", "name": name},
            }
            for name in left
        ]
        request = _request(
            "choose_object",
            options,
            _frame(),
            context={"outcome": "neutral", "targeted": False},
            prompt=prompt,
            offset=offset,
        )
        picked = str(policy.decide(request)["selected_option_ids"][0]).removeprefix("card-")
        order.append(picked)
        left.remove(picked)
    return order


def test_the_best_card_is_put_back_last_when_the_last_one_is_topmost() -> None:
    cards = ["Island", "Niv-Mizzet, Parun", "Chaos Warp"]
    plain = _put_back(cards, "Select a card")
    ordered = _put_back(
        cards,
        "Select a card ORDER to put on the TOP of your library (last one chosen will be topmost)",
    )
    assert len(set(plain)) == 3
    assert ordered == plain[::-1]
    theirs = _put_back(
        cards,
        "Select a card ORDER to put on the TOP of Alice's library (last one chosen will be "
        "topmost)",
    )
    assert theirs == plain


def test_a_creature_that_its_counters_would_kill_keeps_its_size() -> None:
    board = [
        _card("mirror", "Mirror Entity", 1, 1),
        _card("weak", "Bear Token", 2, 2, counters=[{"type": "-1/-1", "count": 9}]),
        *[_card(f"soldier-{i}", "Soldier Token", 1, 1) for i in range(5)],
    ]
    use = _ability("mirror", "Mirror Entity", _MIRROR)
    assert _priority(_frame(actor_board=board), use) == "pass"


def test_destroying_by_mana_value_is_useful_at_zero() -> None:
    label = "ability — {X}{X}{1}: Destroy target noncreature artifact with mana value X."
    assert mana_x_cost(label) is None


@pytest.mark.parametrize(
    ("name", "threat"),
    [
        ("Swords to Plowshares", True),
        ("Chaos Warp", True),
        ("Condemn", True),
        ("Unexpectedly Absent", True),
        ("Oblation", True),
        ("Terminus", True),
        ("Darksteel Mutation", True),
        ("Song of the Dryads", True),
        ("Control Magic", True),
        ("Hex", True),
        ("Ashes to Ashes", True),
        ("Curse of the Swine", True),
        ("Fireball", True),
        ("Comet Storm", True),
        ("Lightning Bolt", True),
        ("Lightning Helix", True),
        ("Mutant's Prey", True),
        ("Consume Spirit", True),
        ("Burst of Strength", False),
        ("Giant Growth", False),
        ("Rancor", False),
        ("Essence Scatter", False),
        ("Disentomb", False),
        ("Divination", False),
    ],
)
def test_which_opposing_spells_threaten_a_creature(name: str, threat: bool) -> None:
    facts = card_facts(name)
    if facts is None:
        pytest.skip(f"{name} is not in the card catalog")
    assert _removes(facts.oracle_text.casefold(), "creature|permanent") is threat
