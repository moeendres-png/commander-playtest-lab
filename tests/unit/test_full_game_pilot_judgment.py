"""Full-game pilot judgment from public card knowledge (#732).

Real-deck 4P games showed pilots that knew cards only by name: every spell
looked the same, zero-power creatures attacked, creatures chump-blocked at 40
life, the first mana colour (White) was always picked, counterspells were cast
at the pilot's own spells, and lands, board power and an online commander were
miscounted. These tests pin the pilot's choice among engine-offered options;
the engine stays the only rules authority.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest

from commander_lab.agents import GenericCommanderPilot
from commander_lab.agents.card_knowledge import card_facts, card_roles
from commander_lab.engine.rules.full_game import (
    ExternalPilotDecisionPolicy,
    FullGameHiddenInformationAudit,
    FullGamePilotBinding,
    FullGameProtocolError,
    XmageFullGameRunner,
    _RuntimePilot,
)
from commander_lab.engine.rules.full_game_pilot_blocks import BlockRound
from commander_lab.models import CardRole, PilotActionView, PilotConfig, PilotStrength


def _policy(player_count: int = 4) -> ExternalPilotDecisionPolicy:
    runtimes: list[_RuntimePilot] = []
    for seat in range(1, player_count + 1):
        config = PilotConfig(pilot_name="auto", strength=PilotStrength.NEAR_OPTIMAL_HEURISTIC)
        binding = FullGamePilotBinding(
            seat=seat,
            deck_id=f"fixture-{seat}",
            strategy="generic",
            commander_names=("Esior, Wardwing Familiar",),
            config=config,
            pilot_identity="GenericCommanderPilot",
            pilot_version="1.0.0",
            decision_policy_version="xmage-full-game-policy-1.0.0",
        )
        runtimes.append(_RuntimePilot(binding=binding, pilot=GenericCommanderPilot(config)))
    return ExternalPilotDecisionPolicy(tuple(runtimes), 20261011)  # type: ignore[arg-type]


def _card(
    object_id: str, name: str, power: int = 0, toughness: int = 0, **extra: Any
) -> dict[str, Any]:
    return {
        "object_id": object_id,
        "name": name,
        "tapped": False,
        "power": power,
        "toughness": toughness,
        "damage": 0,
        **extra,
    }


def _state(
    *,
    actor_board: list[dict[str, Any]] | None = None,
    opponent_board: list[dict[str, Any]] | None = None,
    actor_life: int = 40,
    opponent_life: int = 40,
    hand: list[str] | None = None,
    stack: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    lands = [_card(f"island-{index}", "Island") for index in range(3)]
    actor = {
        "player_id": "actor",
        "seat": 0,
        "life": actor_life,
        "hand_count": len(hand or []),
        "library_count": 90,
        "graveyard_count": 0,
        "battlefield": [*lands, *(actor_board or [])],
        "graveyard": [],
        "command": [],
        "hand": [{"object_id": f"hand-{i}", "name": name} for i, name in enumerate(hand or [])],
        "mana_pool": {},
    }
    opponents = [
        {
            "player_id": f"opponent-{seat}",
            "seat": seat,
            "life": opponent_life if seat == 1 else 40,
            "hand_count": 7,
            "library_count": 92,
            "graveyard_count": 0,
            "battlefield": list(opponent_board or []) if seat == 1 else [],
            "graveyard": [],
            "command": [],
        }
        for seat in range(1, 4)
    ]
    return {
        "game_id": "engine-opaque",
        "actor_id": "actor",
        "seat": 0,
        "turn_number": 6,
        "active_player_id": "actor",
        "priority_player_id": "actor",
        "phase": "precombat_main",
        "step": "precombat_main",
        "players": [actor, *opponents],
        "stack": stack or [],
        "commander_status": [
            {
                "owner_id": "actor",
                "name": "Esior, Wardwing Familiar",
                "commander_damage_to_player": [],
                "casts_from_command": 1,
            }
        ],
    }


def _request(
    decision_class: str,
    options: list[dict[str, Any]],
    state: dict[str, Any],
    *,
    minimum: int = 1,
    maximum: int = 1,
    prompt: str = "",
    context: dict[str, Any] | None = None,
    offset: int = 1,
) -> dict[str, Any]:
    return {
        "decision_id": f"opaque-{decision_class}-{offset}",
        "decision_offset": offset,
        "actor_id": "actor",
        "decision_class": decision_class,
        "pilot_state": state,
        "context": context or {},
        "minimum_selections": minimum,
        "maximum_selections": maximum,
        "legal_options": options,
        "prompt": prompt or decision_class,
    }


def _attack_options(attacker_id: str, name: str) -> list[dict[str, Any]]:
    return [
        {
            "option_id": "hold",
            "label": f"Do not attack with {name}",
            "option_type": "hold_attacker",
            "metadata": {"object_id": attacker_id, "name": name},
        },
        {
            "option_id": "attack-1",
            "label": f"{name} attacks Seat 2",
            "option_type": "declare_attacker",
            "metadata": {"object_id": attacker_id, "name": name, "defender_id": "opponent-1"},
        },
    ]


def _block_option(blocker_id: str, attacker_id: str) -> dict[str, Any]:
    return {
        "option_id": f"block-{blocker_id}",
        "label": f"{blocker_id} blocks {attacker_id}",
        "option_type": "declare_blocker",
        "metadata": {"blocker_id": blocker_id, "attacker_id": attacker_id},
    }


def test_card_knowledge_reads_printed_roles() -> None:
    sol_ring = card_facts("Sol Ring")
    counterspell = card_facts("Counterspell")
    # The project's curated profile wins where it exists (Sol Ring: strong ramp);
    # printed text fills the gaps (Balefire Liege has no curated profile).
    assert sol_ring is not None and card_roles(sol_ring) == {CardRole.RAMP: 2.2}
    liege = card_facts("Balefire Liege")
    assert liege is not None and CardRole.ENGINE in card_roles(liege)
    assert counterspell is not None and CardRole.COUNTER in card_roles(counterspell)
    command_tower = card_facts("Command Tower")
    assert command_tower is not None and command_tower.is_land
    assert card_facts("Not A Real Card Name") is None


def test_zero_power_creature_does_not_attack() -> None:
    state = _state(actor_board=[_card("millikin", "Millikin", 0, 1)])
    response = _policy().decide(
        _request("declare_attacker", _attack_options("millikin", "Millikin"), state)
    )
    assert response["selected_option_ids"] == ["hold"]


def test_attacker_holds_back_from_a_blocker_that_eats_it() -> None:
    state = _state(
        actor_board=[_card("drake", "Loyal Drake", 2, 2)],
        opponent_board=[_card("wall", "Orcish Siegemaster", 0, 5, abilities=["Reach"])],
    )
    # Orcish Siegemaster has 0 power, so it cannot kill the Drake: safe attack.
    response = _policy().decide(
        _request("declare_attacker", _attack_options("drake", "Loyal Drake"), state)
    )
    assert response["selected_option_ids"] == ["attack-1"]
    state = _state(
        actor_board=[_card("myr", "Iron Myr", 1, 1)],
        opponent_board=[_card("avatar", "Avatar of Woe", 6, 5)],
    )
    response = _policy().decide(
        _request("declare_attacker", _attack_options("myr", "Iron Myr"), state)
    )
    assert response["selected_option_ids"] == ["hold"]


def test_open_board_attack_is_taken() -> None:
    state = _state(actor_board=[_card("claim", "Claim Jumper", 3, 3)])
    response = _policy().decide(
        _request("declare_attacker", _attack_options("claim", "Claim Jumper"), state)
    )
    assert response["selected_option_ids"] == ["attack-1"]


def test_blocker_that_survives_and_kills_blocks() -> None:
    state = _state(
        actor_board=[_card("dragon", "Dragon Token", 6, 6)],
        opponent_board=[_card("orc", "Merciless Executioner", 3, 1)],
    )
    response = _policy().decide(
        _request("declare_blocker", [_block_option("dragon", "orc")], state, minimum=0)
    )
    assert response["selected_option_ids"] == ["block-dragon"]


def test_no_chump_block_at_healthy_life() -> None:
    state = _state(
        actor_board=[_card("myr", "Iron Myr", 1, 1)],
        opponent_board=[_card("avatar", "Avatar of Woe", 6, 5)],
    )
    response = _policy().decide(
        _request("declare_blocker", [_block_option("myr", "avatar")], state, minimum=0)
    )
    assert response["selected_option_ids"] == []


def test_chump_block_when_the_hit_would_be_lethal() -> None:
    state = _state(
        actor_board=[_card("myr", "Iron Myr", 1, 1)],
        opponent_board=[_card("avatar", "Avatar of Woe", 6, 5)],
        actor_life=6,
    )
    response = _policy().decide(
        _request("declare_blocker", [_block_option("myr", "avatar")], state, minimum=0)
    )
    assert response["selected_option_ids"] == ["block-myr"]


def test_engine_minimum_block_count_is_still_met() -> None:
    state = _state(
        actor_board=[_card("myr", "Iron Myr", 1, 1)],
        opponent_board=[_card("avatar", "Avatar of Woe", 6, 5)],
    )
    response = _policy().decide(
        _request("declare_blocker", [_block_option("myr", "avatar")], state, minimum=1)
    )
    assert response["selected_option_ids"] == ["block-myr"]


def _colors() -> list[dict[str, Any]]:
    return [
        {"option_id": f"color-{name}", "label": name, "option_type": "choice", "metadata": {}}
        for name in ("Blue", "Red", "White")
    ]


def test_mana_color_pick_serves_the_cost_being_paid() -> None:
    policy = _policy()
    # The hand alone would ask for Red; the cost being paid needs Blue.
    state = _state(hand=["Guttersnipe"])
    payment = {
        "option_id": "tap-signet",
        "label": "Arcane Signet — {T}: Add one mana",
        "option_type": "mana_ability",
        "metadata": {"source_name": "Arcane Signet"},
    }
    policy.decide(
        _request("mana_payment", [payment], state, context={"unpaid_mana": "{U}{U}"}, offset=1)
    )
    response = policy.decide(
        _request(
            "choice",
            _colors(),
            state,
            prompt="Pick a mana color",
            context={"outcome": "putmanainpool"},
            offset=2,
        )
    )
    assert response["selected_option_ids"] == ["color-Blue"]


def test_mana_color_pick_without_a_pending_cost_follows_the_hand() -> None:
    state = _state(hand=["Guttersnipe"])
    response = _policy().decide(
        _request(
            "choice",
            _colors(),
            state,
            prompt="Pick a mana color",
            context={"outcome": "putmanainpool"},
        )
    )
    assert response["selected_option_ids"] == ["color-Red"]


def _cast(option_id: str, name: str, **costs: int) -> dict[str, Any]:
    return {
        "option_id": option_id,
        "label": f"{name} — Cast {name}",
        "option_type": "activated_ability",
        "metadata": {
            "source_name": name,
            "source_object_id": f"hand-{option_id}",
            "ability_type": "spell",
            **{f"mana_cost_{color}": value for color, value in costs.items()},
        },
    }


_PASS = {"option_id": "pass", "label": "Pass priority", "option_type": "pass_priority"}


def test_pilot_does_not_counter_its_own_spell() -> None:
    policy = _policy()
    state = _state(hand=["Claim Jumper", "Counterspell"])
    cast = _cast("claim", "Claim Jumper", white=1, generic=2)
    first = policy.decide(_request("priority", [_PASS, cast], state, offset=1))
    assert first["selected_option_ids"] == ["claim"]
    on_stack = _state(
        hand=["Counterspell"], stack=[{"object_id": "spell-1", "name": "Claim Jumper"}]
    )
    counter = _cast("counter", "Counterspell", blue=2)
    second = policy.decide(_request("priority", [_PASS, counter], on_stack, offset=2))
    assert second["selected_option_ids"] == ["pass"]


def test_pilot_does_not_aim_creature_removal_at_an_empty_board() -> None:
    state = _state(hand=["Infernal Grasp"])
    removal = _cast("grasp", "Infernal Grasp", black=1, generic=1)
    response = _policy().decide(_request("priority", [_PASS, removal], state))
    assert response["selected_option_ids"] == ["pass"]


def test_pilot_state_counts_lands_power_and_online_commander() -> None:
    policy = _policy()
    runtime = policy._pilots[1]
    state = _state(
        actor_board=[
            _card("tower", "Command Tower"),
            _card("signet", "Arcane Signet"),
            _card("esior", "Esior, Wardwing Familiar", 1, 3),
            _card("claim", "Claim Jumper", 3, 3),
        ],
        hand=["Counterspell", "Island"],
    )
    view = policy._pilot_state(runtime, state)
    assert view.lands == 4  # three Islands and Command Tower; the Signet is not a land
    assert view.board_power == 4.0
    assert view.commander_online
    commander = view.commanders[0]
    assert commander.casts == 1 and commander.next_cost == commander.base_cost + 2.0
    assert view.role_counts.get(CardRole.COUNTER) == 1


def test_a_cast_that_never_resolves_is_not_retried_forever() -> None:
    # Real games selected "Big Score — Cast Big Score" 838 times in one game:
    # the cast never reached the stack, so the window kept coming back.
    policy = _policy()
    state = _state(hand=["Claim Jumper"])
    cast = _cast("claim", "Claim Jumper", white=1, generic=2)
    picks = []
    for offset in range(1, 6):
        # The window changes each time (a land got tapped, mana floated), so
        # the identical-window guard never trips; only the per-turn cap does.
        varied = _state(hand=["Claim Jumper"])
        varied["players"][0]["mana_pool"] = {"white": offset}
        response = policy.decide(_request("priority", [_PASS, cast], varied, offset=offset))
        picks.append(response["selected_option_ids"])
    assert picks[:3] == [["claim"]] * 3
    assert picks[3:] == [["pass"]] * 2
    next_turn = {**state, "turn_number": state["turn_number"] + 1}
    again = policy.decide(_request("priority", [_PASS, cast], next_turn, offset=6))
    assert again["selected_option_ids"] == ["claim"]


def test_discard_cost_spell_is_not_cast_from_a_one_card_hand() -> None:
    # Big Score with nothing else to discard: the engine reversed the cast
    # after the mana was paid in a real game.
    big_score = _cast("score", "Big Score", red=1, generic=3)
    alone = _state(hand=["Big Score"])
    response = _policy().decide(_request("priority", [_PASS, big_score], alone))
    assert response["selected_option_ids"] == ["pass"]
    with_fodder = _state(hand=["Big Score", "Island"])
    response = _policy().decide(_request("priority", [_PASS, big_score], with_fodder))
    assert response["selected_option_ids"] == ["score"]


def test_lone_blocker_does_not_block_a_menace_attacker() -> None:
    state = _state(
        actor_board=[_card("dragon", "Dragon Token", 6, 6)],
        opponent_board=[_card("rograkh", "Rograkh, Son of Rohgahh", 3, 1, abilities=["Menace"])],
    )
    response = _policy().decide(
        _request("declare_blocker", [_block_option("dragon", "rograkh")], state, minimum=0)
    )
    assert response["selected_option_ids"] == []


def test_a_block_the_engine_keeps_rejecting_is_dropped() -> None:
    # The engine asks again when the declared block was illegal as a whole.
    # The pilot answers a re-ask with a different legal declaration (the frame
    # offers one blocker, so the first two asks are that block), takes the
    # empty declaration as its last legal answer, and fails closed after that
    # instead of repeating an answer the engine already rejected.
    policy = _policy()
    state = _state(
        actor_board=[_card("dragon", "Dragon Token", 6, 6)],
        opponent_board=[_card("orc", "Merciless Executioner", 3, 1)],
    )
    picks = [
        policy.decide(
            _request(
                "declare_blocker", [_block_option("dragon", "orc")], state, minimum=0, offset=n
            )
        )["selected_option_ids"]
        for n in range(1, 4)
    ]
    assert picks == [["block-dragon"], ["block-dragon"], []]
    with pytest.raises(FullGameProtocolError) as rejected:
        policy.decide(
            _request(
                "declare_blocker", [_block_option("dragon", "orc")], state, minimum=0, offset=9
            )
        )
    # The public label is the audited code, not a generic ENGINE_FAILURE.
    assert rejected.value.code == "BLOCK_DECLARATION_REJECTED"
    assert rejected.value.public_message.startswith(
        "engine rejected every block declaration: BLOCK_DECLARATION_REJECTED"
    )
    assert "diagnostics sha256:" in rejected.value.public_message


def test_engine_reask_reaches_the_attacker_a_requirement_names() -> None:
    """Seed 21 pod 010: "must be blocked if able" on the lower-ranked attacker.

    Predatory Impetus made Kaalia of the Vast "must be blocked if able", so
    the engine rejected the empty declaration and the block of the Reiver
    Demon, the only other block the frame offers. The ladder used to be
    judgment, maximal declaration (the best-ranked single block), empty
    declaration, fail: it never declared the block of Kaalia. After the empty
    declaration it now declares every single block the earlier asks left out.
    """
    policy = _policy()
    state = _state(
        actor_board=[_card("witch", "Scarlet Witch, Chaotic Avenger", 3, 3)],
        opponent_board=[
            _card("kaalia", "Kaalia of the Vast", 5, 5),
            _card("demon", "Reiver Demon", 6, 6),
        ],
    )
    frame = [
        {**_block_option("witch", "kaalia"), "option_id": "block-kaalia"},
        {**_block_option("witch", "demon"), "option_id": "block-demon"},
    ]
    picks: list[list[str]] = []
    for n in range(1, 10):
        try:
            picks.append(
                policy.decide(_request("declare_blocker", frame, state, minimum=0, offset=n))[
                    "selected_option_ids"
                ]
            )
        except FullGameProtocolError as rejected:
            assert rejected.code == "BLOCK_DECLARATION_REJECTED"
            break
    else:
        raise AssertionError("the ladder never ended")
    # Bounded, never repeats a declaration after the second ask, and the
    # engine's accepted declaration (block Kaalia) is among the answers.
    assert len(picks) <= 5
    assert picks[2:] == [list(item) for item in dict.fromkeys(map(tuple, picks[2:]))]
    assert ["block-kaalia"] in picks and ["block-demon"] in picks
    assert [] in picks


def test_engine_reask_declares_every_offered_block() -> None:
    """#802: an engine re-ask must not repeat the declaration it just rejected.

    A 6P coverage pod (seed 2: omnath, ramos, selvala, titania, veyran, zegana)
    ended in ``ENGINE_FAILURE`` because the pilot answered XMage's block
    declaration for seat titania with the same empty declaration every time the
    engine asked again. The engine re-asks the whole declaration whenever its
    own check rejects the configuration (here: a creature forced by Nacatl
    Hunt-Pride's "blocks this turn if able" was left unblocked), and it only
    leaves that retry loop for a computer-controlled player, so the game ran to
    the 50 000-decision cap. Six blockers, one attacker each: the pilot's
    judgment blocks only the deathtouch token, the second ask declares the
    block every frame offers, so the engine's own check can pass.
    """
    policy = _policy()
    state = _state(
        actor_board=[
            _card("token", "Shapeshifter Token", 1, 1, abilities=["deathtouch"]),
            *[_card(f"chump-{index}", "Environmental Scientist", 2, 2) for index in range(1, 6)],
        ],
        opponent_board=[_card("attacker", "Kindercatch", 6, 6)],
    )
    blocker_ids = ("token", "chump-1", "chump-2", "chump-3", "chump-4", "chump-5")
    frames = [_block_option(blocker_id, "attacker") for blocker_id in blocker_ids]
    rounds = [
        [
            policy.decide(_request("declare_blocker", [frame], state, minimum=0, offset=n))[
                "selected_option_ids"
            ]
            for frame in frames
        ]
        for n in range(1, 4)
    ]
    # Judgment, then every offered block, then the empty declaration.
    assert [sum(len(picked) for picked in answered) for answered in rounds] == [1, 6, 0]
    assert rounds[0][0] == ["block-token"]  # the deathtouch token trades up
    assert rounds[1] == [[f"block-{blocker_id}"] for blocker_id in blocker_ids]
    assert rounds[2] == [[] for _ in frames]
    # Then together (spread over the attackers and all on one: here the same), then each blocker
    # alone, in turn: "can't be blocked by more than one creature".
    joint = [
        [
            policy.decide(_request("declare_blocker", [frame], state, minimum=0, offset=n))[
                "selected_option_ids"
            ]
            for frame in frames
        ]
        for n in range(4, 6 + len(frames))
    ]
    assert joint[:2] == [rounds[1], rounds[1]]
    assert joint[2:] == [
        [
            [f"block-{blocker_id}"] if place == turn else []
            for place, blocker_id in enumerate(blocker_ids)
        ]
        for turn in range(len(frames))
    ]
    # Last one creature per attacker, held long enough for standing blocks to be taken down.
    for n in range(20, 21 + len(frames)):
        answered = [
            policy.decide(_request("declare_blocker", [frame], state, minimum=0, offset=n))[
                "selected_option_ids"
            ]
            for frame in frames
        ]
        assert answered == [["block-token"], *[[]] * 5]
    # A frame the engine still rejects has no legal declaration left.
    with pytest.raises(FullGameProtocolError) as rejected:
        policy.decide(_request("declare_blocker", [frames[0]], state, minimum=0, offset=40))
    assert rejected.value.code == "BLOCK_DECLARATION_REJECTED"
    assert rejected.value.public_message.startswith(
        "engine rejected every block declaration: BLOCK_DECLARATION_REJECTED"
    )


def _declare_until_accepted(
    policy: ExternalPilotDecisionPolicy,
    state: dict[str, Any],
    frames: list[list[dict[str, Any]]],
    accepts: Callable[[list[tuple[str, str]]], bool],
    *,
    blocks_persist: bool = False,
) -> list[tuple[str, str]]:
    """Ask for blocks until ``accepts`` takes the declaration.

    A rejection clears the declaration, or, with ``blocks_persist``, leaves the blocks standing and
    asks only the creatures that are still free. The engine does either, depending on which of its
    checks rejected; both are models of it, not the engine.
    """
    declared: list[tuple[str, str]] = []
    for offset in range(1, 64):  # the bridge stops a game at 64 rounds
        if not blocks_persist or len(declared) == len(frames):
            declared = []
        for frame in frames:
            if any(blocker == frame[0]["metadata"]["blocker_id"] for blocker, _ in declared):
                continue
            picked = policy.decide(
                _request("declare_blocker", frame, state, minimum=0, offset=offset)
            )["selected_option_ids"]
            declared += [
                (option["metadata"]["blocker_id"], option["metadata"]["attacker_id"])
                for option in frame
                if option["option_id"] in picked
            ]
        if accepts(declared):
            return declared
    raise AssertionError("the ladder never ended")


def _twin_frames(*attackers: str) -> list[list[dict[str, Any]]]:
    return [
        [
            {**_block_option(blocker, attacker), "option_id": f"{blocker}>{attacker}"}
            for attacker in attackers
        ]
        for blocker in ("construct-1", "construct-2")
    ]


@pytest.mark.parametrize("blocks_persist", [False, True])
def test_twin_blockers_reach_a_declaration_in_which_only_one_of_them_blocks(
    blocks_persist: bool,
) -> None:
    """Pilot-duel seed 2096078984: a real game ended in BLOCK_DECLARATION_REJECTED.

    The Foretold Soldier "must be blocked if able" and "can't be blocked by more than one
    creature"; Flaming Tyrannosaurus has menace. Two Construct tokens answered every ask alike, so
    both blocked the Soldier or neither did, and the one legal answer was never declared.
    """
    state = _state(
        actor_board=[
            _card("construct-1", "Construct Token", 3, 3),
            _card("construct-2", "Construct Token", 3, 3),
        ],
        opponent_board=[
            _card("tyrannosaurus", "Flaming Tyrannosaurus", 8, 8, abilities=["menace"]),
            _card("soldier", "The Foretold Soldier", 6, 6),
        ],
    )

    def engine_accepts(declared: list[tuple[str, str]]) -> bool:
        blocked = [attacker for _blocker, attacker in declared]
        return blocked.count("soldier") == 1 and blocked.count("tyrannosaurus") != 1

    declared = _declare_until_accepted(
        _policy(),
        state,
        _twin_frames("tyrannosaurus", "soldier"),
        engine_accepts,
        blocks_persist=blocks_persist,
    )
    assert [attacker for _blocker, attacker in declared] == ["soldier"]


def test_twin_blockers_spread_over_two_attackers_that_must_be_blocked() -> None:
    state = _state(
        actor_board=[
            _card("construct-1", "Construct Token", 3, 3),
            _card("construct-2", "Construct Token", 3, 3),
        ],
        opponent_board=[_card("one", "Hill Giant", 6, 6), _card("two", "Hill Giant", 6, 6)],
    )
    declared = _declare_until_accepted(
        _policy(),
        state,
        _twin_frames("one", "two"),
        lambda blocks: sorted(attacker for _blocker, attacker in blocks) == ["one", "two"],
    )
    assert len(declared) == 2


def test_six_blockers_reach_one_creature_on_each_of_three_attackers() -> None:
    """Pilot-duel seed 420879142: three Nacatl War-Prides, each "must be blocked by exactly one
    creature if able". The engine took down only the block with too many creatures and asked those
    creatures again; the pilot ran out of answers and the game ended in BLOCK_DECLARATION_REJECTED.
    """
    attackers = ("pride-1", "pride-2", "pride-3")
    blockers = [f"dino-{n}" for n in range(1, 7)]
    state = _state(
        actor_board=[_card(blocker, f"Dinosaur {blocker}", 5, 5) for blocker in blockers],
        opponent_board=[_card(attacker, "Nacatl War-Pride", 3, 3) for attacker in attackers],
    )
    policy = _policy()
    standing: dict[str, str] = {}
    for offset in range(1, 64):  # the bridge stops a game at 64 rounds
        for blocker in blockers:
            if blocker in standing:
                continue
            frame = [
                {**_block_option(blocker, attacker), "option_id": f"{blocker}>{attacker}"}
                for attacker in attackers
            ]
            picked = policy.decide(
                _request("declare_blocker", frame, state, minimum=0, offset=offset)
            )["selected_option_ids"]
            if picked:
                standing[blocker] = picked[0].partition(">")[2]
        held = list(standing.values())
        if sorted(held) == sorted(attackers):
            return
        standing = {b: a for b, a in standing.items() if held.count(a) == 1}
    raise AssertionError("the ladder never ended")


def test_blockers_with_unequal_offers_still_gang_up_on_one_attacker() -> None:
    """One creature may block only the menace attacker that must be blocked, the other also a
    second attacker: each ran out of answers of its own at a different ask."""
    state = _state(
        actor_board=[_card("small", "Runeclaw Bear", 2, 2), _card("tall", "Giant Spider", 2, 4)],
        opponent_board=[
            _card("brute", "Boggart Brute", 9, 9, abilities=["menace"]),
            _card("flyer", "Wind Drake", 2, 2, abilities=["flying"]),
        ],
    )
    frames = [
        [_block_option("small", "brute")],
        [
            {**_block_option("tall", attacker), "option_id": f"tall>{attacker}"}
            for attacker in ("flyer", "brute")
        ],
    ]
    declared = _declare_until_accepted(
        _policy(),
        state,
        frames,
        lambda blocks: [attacker for _blocker, attacker in blocks].count("brute") == 2,
    )
    assert len(declared) == 2


def test_all_blockers_of_a_round_read_the_same_joint_declaration() -> None:
    round_ = BlockRound(turn=4)
    round_.note_ask("a", ["x"])
    round_.note_ask("b", ["x", "y"])
    seen: list[list[str | None]] = []
    for asked in (["a", "b"], ["b"], *[["a", "b"]] * 5):  # "a" was still blocking once
        answers: list[str | None] = []
        for blocker in asked:
            round_.note_ask(blocker, ["x"] if blocker == "a" else ["x", "y"])
            going_on, attacker = round_.joint_block(blocker)
            assert going_on
            answers.append(attacker)
        seen.append(answers)
    assert seen == [
        ["x", "y"],  # spread
        ["x"],
        ["x", "x"],  # all on x
        [None, "y"],  # all on y
        ["x", None],  # one creature alone
        [None, "x"],
        [None, "y"],
    ]


def test_the_joint_blocks_do_not_depend_on_the_random_ids_of_the_engine() -> None:
    def labels(ids: dict[str, str]) -> list[list[str]]:
        policy = _policy()
        state = _state(
            actor_board=[_card(ids[f"c{n}"], "Construct Token", 3, 3) for n in (1, 2)],
            opponent_board=[
                _card(ids["alpha"], "Hill Giant", 6, 6),
                _card(ids["beta"], "Ogre", 6, 6),
            ],
        )
        frames = [
            [
                {
                    **_block_option(ids[f"c{n}"], ids[attacker]),
                    "option_id": f"{n}>{attacker}",
                    "label": f"Construct Token blocks {attacker}",
                }
                for attacker in ("alpha", "beta")
            ]
            for n in (1, 2)
        ]
        return [
            policy.decide(_request("declare_blocker", frame, state, minimum=0, offset=ask))[
                "selected_option_ids"
            ]
            for ask in range(1, 12)
            for frame in frames
        ]

    assert labels({"c1": "a", "c2": "b", "alpha": "c", "beta": "d"}) == labels(
        {"c1": "b", "c2": "a", "alpha": "d", "beta": "c"}
    )


@pytest.mark.parametrize("combats", [2, 4])
def test_extra_combat_phases_keep_the_block_judgment(combats: int) -> None:
    """#802 review P1: an accepted declaration must not seed the re-ask ladder.

    One 2/2 blocker against a 6/6 attacker: judgment declares no block (the
    bear would die for nothing). Extra combat phases in one turn (Aggravated
    Assault, Moraug, Aurelia) are separate *accepted* declarations, not
    rejections, so every combat's frame is a first ask and must get the same
    judgment. After an accepted declaration the seat gets a priority window in
    the declare-blockers step; that decision of another class ends the
    declaration round. Before the fix the counter survived it, so the second
    combat read as a re-ask and declared the block the judgment had rejected,
    the third as the last legal answer, and the fourth failed closed.
    """
    policy = _policy()
    state = _state(
        actor_board=[_card("bear", "Grizzly Bears", 2, 2)],
        opponent_board=[_card("brute", "Kindercatch", 6, 6)],
    )
    frame = [_block_option("bear", "brute")]
    picks: list[list[str]] = []
    for combat in range(1, combats + 1):
        picks.append(
            policy.decide(
                _request("declare_blocker", frame, state, minimum=0, offset=2 * combat - 1)
            )["selected_option_ids"]
        )
        # The seat's next decision after an accepted declaration: priority in
        # the declare-blockers step. Then the next combat begins.
        policy.decide(_request("priority", [_PASS], state, offset=2 * combat))
    assert picks == [[] for _ in range(combats)]


def test_block_controller_frames_for_two_defenders_each_start_at_the_judgment() -> None:
    """#1584: one block controller, two defenders, one turn.

    With a block controller other than the defender (Brutal Hordechief,
    Invasion Plans) XMage asks the same seat once per defender, back to back,
    each time about that defender's creatures. The re-ask counter is per seat
    and turn, keyed by the engine's blocker and attacker ids, so the second
    defender's frame is a first ask (the judgment), not a re-ask of the first
    defender's frame; a genuine re-ask of a frame still escalates the ladder.
    """
    policy = _policy()
    state = _state(
        actor_board=[
            _card("brute-a", "Kindercatch", 6, 6, tapped=True),
            _card("brute-b", "Kindercatch", 6, 6, tapped=True),
        ],
        opponent_board=[_card("bear-1", "Grizzly Bears", 2, 2)],
    )
    state["players"][2]["battlefield"] = [_card("bear-2", "Grizzly Bears", 2, 2)]
    first_defender = [_block_option("bear-1", "brute-a")]
    second_defender = [_block_option("bear-2", "brute-b")]
    picks = [
        policy.decide(_request("declare_blocker", frame, state, minimum=0, offset=n))[
            "selected_option_ids"
        ]
        for n, frame in enumerate([first_defender, second_defender, second_defender], start=1)
    ]
    # Judgment (a 2/2 does not chump a 6/6), judgment again for the other
    # defender's creature, then the maximal declaration on the engine's re-ask.
    assert picks == [[], [], ["block-bear-2"]]


def test_block_option_without_engine_ids_fails_closed() -> None:
    """#802 review P3: a frame the pilot cannot attribute must fail closed.

    The frame key is the engine's own blocker/attacker pair. An option missing
    either id cannot be attributed to any engine frame; keying it to an opaque
    "None>None" would merge unrelated engine asks (and silently hide a bridge
    that stopped emitting the ids), so it fails closed instead.
    """
    policy = _policy()
    state = _state(
        actor_board=[_card("dragon", "Dragon Token", 6, 6)],
        opponent_board=[_card("orc", "Merciless Executioner", 3, 1)],
    )
    for metadata in (
        {},
        {"blocker_id": "dragon"},
        {"attacker_id": "orc"},
        {"blocker_id": "   ", "attacker_id": "orc"},
    ):
        option = {
            "option_id": "block-x",
            "label": "Dragon Token blocks Merciless Executioner",
            "option_type": "declare_blocker",
            "metadata": metadata,
        }
        with pytest.raises(FullGameProtocolError):
            policy.decide(_request("declare_blocker", [option], state, minimum=0, offset=1))


def test_attacks_focus_the_weakest_opponent_that_is_still_in_the_game() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import focus_defender

    state = _state(actor_board=[_card("claim", "Claim Jumper", 3, 3)])
    opponents = state["players"][1:]
    opponents[0]["life"] = 30
    opponents[1]["life"] = 25
    opponents[2]["life"] = 0
    opponents[2]["has_lost"] = True
    assert focus_defender(state) == "opponent-2"
    options = [
        *_attack_options("claim", "Claim Jumper"),
        {
            "option_id": "attack-2",
            "label": "Claim Jumper attacks Seat 3",
            "option_type": "declare_attacker",
            "metadata": {"object_id": "claim", "name": "Claim Jumper", "defender_id": "opponent-2"},
        },
    ]
    response = _policy().decide(_request("declare_attacker", options, state))
    assert response["selected_option_ids"] == ["attack-2"]


def test_pilot_spends_its_mana_on_the_bigger_spell_in_its_main_phase() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import _curve_bonus

    state = _state(
        actor_board=[_card(f"plains-{i}", "Island") for i in range(3)],
        hand=["Grizzly Bears", "Tor Wauki the Younger"],
    )
    # A plain two-drop, not a mana creature: the ramp terms of the utility (which now favour a
    # castable ramp spell in the first rounds) are not what this test is about.
    bears = _cast("small", "Grizzly Bears", generic=2)
    tor = _cast("big", "Tor Wauki the Younger", generic=3, black=1, red=1)
    response = _policy().decide(_request("priority", [_PASS, bears, tor], state))
    assert response["selected_option_ids"] == ["big"]
    assert _curve_bonus(5.0, state) > _curve_bonus(2.0, state) > 0.0
    off_turn = {**state, "active_player_id": "opponent-1"}
    assert _curve_bonus(5.0, off_turn) == 0.0


def test_delve_payment_exiles_a_card_instead_of_looping() -> None:
    policy = _policy()
    state = _state(hand=["Dig Through Time"])
    delve = {
        "option_id": "delve-1",
        "label": "Dig Through Time — Exile a card from your graveyard: Delve",
        "option_type": "special_mana_action",
        "metadata": {},
    }
    cancel = {
        "option_id": "cancel",
        "label": "Cancel mana payment",
        "option_type": "cancel_mana_payment",
        "metadata": {},
    }
    paid = policy.decide(
        _request("mana_payment", [cancel, delve], state, context={"unpaid_mana": "{5}"})
    )
    assert paid["selected_option_ids"] == ["delve-1"]
    graveyard = [
        {"option_id": "g-1", "label": "Arcane Denial", "option_type": "choice"},
        {"option_id": "g-2", "label": "Silence", "option_type": "choice"},
    ]
    exiled = policy.decide(
        _request(
            "choose_object",
            graveyard,
            state,
            minimum=0,
            context={
                "outcome": "exile",
                "target_description": "up to one cards from your graveyard",
            },
            offset=2,
        )
    )
    assert exiled["selected_option_ids"] == ["g-2"]  # Silence costs 1, Arcane Denial 2


def _convoke_payment_options(*land_labels: str) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = [
        {
            "option_id": "cancel",
            "label": "Cancel mana payment",
            "option_type": "cancel_mana_payment",
            "metadata": {},
        }
    ]
    for index, label in enumerate(land_labels):
        options.append(
            {
                "option_id": f"land-{index}",
                "label": label,
                "option_type": "mana_ability",
                "metadata": {},
            }
        )
    options.append(
        {
            "option_id": "convoke",
            "label": "Bennie Bracks, Zoologist — Convoke (Your creatures can help cast this spell.)",
            "option_type": "special_mana_action",
            "metadata": {},
        }
    )
    return options


def test_convoke_waits_until_the_lands_have_paid() -> None:
    # The engine shuts every mana ability off after the first convoke tap, so a pilot that
    # convokes first strands the lands it still has (Bennie Bracks, four lands, cancelled).
    state = _state(hand=["Bennie Bracks, Zoologist"])
    options = _convoke_payment_options("Plains — {T}: Add {W}.", "Island — {T}: Add {U}.")
    response = _policy().decide(
        _request("mana_payment", options, state, context={"unpaid_mana": "{3}"})
    )
    assert response["selected_option_ids"][0].startswith("land-")


def test_convoke_pays_what_no_land_can() -> None:
    # Control: with only a Swamp left, the {W} owed is the creature's to pay.
    state = _state(hand=["Bennie Bracks, Zoologist"])
    options = _convoke_payment_options("Swamp — {T}: Add {B}.")
    response = _policy().decide(
        _request("mana_payment", options, state, context={"unpaid_mana": "{W}"})
    )
    assert response["selected_option_ids"] == ["convoke"]


def test_mana_repeat_guard_sees_through_re_minted_option_ids() -> None:
    policy = _policy()
    state = _state(hand=["Dig Through Time"])
    cancel = {
        "option_id": "cancel",
        "label": "Cancel mana payment",
        "option_type": "cancel_mana_payment",
        "metadata": {},
    }
    picks = []
    for offset in range(1, 4):
        delve = {
            "option_id": f"delve-{offset}",
            "label": "Dig Through Time — Exile a card from your graveyard: Delve",
            "option_type": "special_mana_action",
            "metadata": {},
        }
        response = policy.decide(
            _request(
                "mana_payment",
                [cancel, delve],
                state,
                context={"unpaid_mana": "{5}"},
                offset=offset,
            )
        )
        picks.append(response["selected_option_ids"][0])
    assert picks[-1] == "cancel"


# Commander judgment (pilot intelligence workstream): who the archenemy is, what
# spot removal, wipes and counterspells are worth spending on.


def _opponent_state(
    boards: dict[int, list[dict[str, Any]]],
    *,
    actor_board: list[dict[str, Any]] | None = None,
    hand: list[str] | None = None,
    stack: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    state = _state(actor_board=actor_board, hand=hand, stack=stack)
    for index, player in enumerate(state["players"][1:], start=1):
        player["battlefield"] = list(boards.get(index, []))
    return state


def test_archenemy_is_the_player_with_the_clearly_strongest_board() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import archenemy, table_threats

    even = _opponent_state({})
    assert archenemy(even) is None
    state = _opponent_state(
        {
            2: [
                _card("titan", "Grave Titan", 6, 6),
                _card("kaervek", "Kaervek the Merciless", 5, 4),
                _card("ring", "Sol Ring"),
            ]
        }
    )
    threats = table_threats(state)
    assert max(threats, key=threats.__getitem__) == "opponent-2"
    assert archenemy(state) == "opponent-2"
    view = _policy()._pilot_state(_policy()._pilots[1], state)
    assert view.archenemy_player_id == "opponent-2"
    assert max(view.opponents, key=lambda o: o.threat).player_id == "opponent-2"


def test_attacks_go_to_the_archenemy_over_an_empty_board() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import focus_defender

    state = _opponent_state(
        {
            2: [
                _card("titan", "Grave Titan", 6, 6, tapped=True),
                _card("kaervek", "Kaervek the Merciless", 5, 4, tapped=True),
            ]
        }
    )
    assert focus_defender(state) == "opponent-2"
    # An attack that removes a player still beats hitting the leader.
    state["players"][0]["battlefield"].append(_card("jumper", "Claim Jumper", 3, 3))
    state["players"][1]["life"] = 3
    options = [
        *_attack_options("jumper", "Claim Jumper"),
        {
            "option_id": "attack-2",
            "label": "Claim Jumper attacks Seat 3",
            "option_type": "declare_attacker",
            "metadata": {
                "object_id": "jumper",
                "name": "Claim Jumper",
                "defender_id": "opponent-2",
            },
        },
    ]
    response = _policy().decide(_request("declare_attacker", options, state))
    assert response["selected_option_ids"] == ["attack-1"]
    state["players"][1]["life"] = 40
    response = _policy().decide(_request("declare_attacker", options, state))
    assert response["selected_option_ids"] == ["attack-2"]


def test_spot_removal_is_kept_for_a_real_threat() -> None:
    swords = _cast("swords", "Swords to Plowshares", white=1)
    token_only = _opponent_state(
        {1: [_card("token", "Soldier Token", 1, 1)]}, hand=["Swords to Plowshares"]
    )
    response = _policy().decide(_request("priority", [_PASS, swords], token_only))
    assert response["selected_option_ids"] == ["pass"]
    threat = _opponent_state(
        {1: [_card("titan", "Grave Titan", 6, 6)]}, hand=["Swords to Plowshares"]
    )
    response = _policy().decide(_request("priority", [_PASS, swords], threat))
    assert response["selected_option_ids"] == ["swords"]


def test_wipe_waits_until_the_table_is_ahead() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import priority_view_fields

    deluge = _cast("deluge", "Toxic Deluge", black=1, generic=2)
    small = _opponent_state(
        {1: [_card("elf", "Llanowar Elves", 1, 1)]},
        actor_board=[_card("jumper", "Claim Jumper", 3, 3)],
    )
    assert priority_view_fields(deluge, small)[1] == "wipe_nothing_worth_wiping"
    behind = _opponent_state(
        {
            1: [_card("titan", "Grave Titan", 6, 6)],
            2: [_card("kaervek", "Kaervek the Merciless", 5, 4)],
        },
        actor_board=[_card("jumper", "Claim Jumper", 3, 3)],
    )
    assert priority_view_fields(deluge, behind)[1] is None
    ahead = _opponent_state(
        {1: [_card("jumper-2", "Claim Jumper", 3, 3), _card("elf", "Llanowar Elves", 1, 1)]},
        actor_board=[_card("titan", "Grave Titan", 6, 6)],
    )
    assert priority_view_fields(deluge, ahead)[1] == "wipe_hurts_own_board_most"


def test_counterspell_is_kept_for_a_spell_worth_countering() -> None:
    counter = _cast("counter", "Counterspell", blue=2)
    cheap = _state(hand=["Counterspell"], stack=[{"object_id": "s", "name": "Llanowar Elves"}])
    response = _policy().decide(_request("priority", [_PASS, counter], cheap))
    assert response["selected_option_ids"] == ["pass"]
    bomb = _state(hand=["Counterspell"], stack=[{"object_id": "s", "name": "Grave Titan"}])
    response = _policy().decide(_request("priority", [_PASS, counter], bomb))
    assert response["selected_option_ids"] == ["counter"]


def test_stack_controller_settles_whose_spell_it_is() -> None:
    # The bridge names the controller of every stack object. The pilot's memory
    # of its own cast names is only the fallback for a bridge without the field.
    counter = _cast("counter", "Counterspell", blue=2)
    titan = _cast("titan", "Grave Titan", black=2, generic=4)

    # Same name as the actor's own earlier cast, but an opponent controls this one:
    # the name memory alone would call it "own" and refuse to counter it.
    policy = _policy()
    first = policy.decide(
        _request("priority", [_PASS, titan], _state(hand=["Grave Titan"]), offset=1)
    )
    assert first["selected_option_ids"] == ["titan"]
    theirs = _state(
        hand=["Counterspell"],
        stack=[{"object_id": "s", "name": "Grave Titan", "controller_id": "op-1"}],
    )
    response = policy.decide(_request("priority", [_PASS, counter], theirs, offset=2))
    assert response["selected_option_ids"] == ["counter"]

    # The actor's own spell, never cast through a priority option (a free cast):
    # the controller says it is the actor's, so it is not countered.
    free_cast = _state(
        hand=["Counterspell"],
        stack=[{"object_id": "s", "name": "Grave Titan", "controller_id": "actor"}],
    )
    response = _policy().decide(_request("priority", [_PASS, counter], free_cast))
    assert response["selected_option_ids"] == ["pass"]

    # Without the field the old fallback still decides.
    unknown = _state(hand=["Counterspell"], stack=[{"object_id": "s", "name": "Grave Titan"}])
    response = _policy().decide(_request("priority", [_PASS, counter], unknown))
    assert response["selected_option_ids"] == ["counter"]


def test_card_knowledge_covers_every_owner_coverage_deck() -> None:
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    missing = sorted(
        str(card["oracle_name"])
        for path in sorted((root / "data/coverage_decks/collection").glob("*.json"))
        for card in json.loads(path.read_text(encoding="utf-8"))["cards"]
        if card_facts(str(card["oracle_name"])) is None
    )
    assert missing == []


def test_aura_and_edict_removal_are_recognised() -> None:
    for name in ("Arrest", "Dehydration", "Gatekeeper of Malakir", "Swords to Plowshares"):
        facts = card_facts(name)
        assert facts is not None and CardRole.REMOVAL in card_roles(facts), name


def test_a_blocker_stays_home_when_the_crack_back_is_dangerous() -> None:
    # Loyal Drake has no vigilance: attacking taps the only blocker.
    state = _opponent_state(
        {1: [_card("titan", "Grave Titan", 6, 6, tapped=True)]},
        actor_board=[_card("drake", "Loyal Drake", 2, 2)],
    )
    response = _policy().decide(
        _request("declare_attacker", _attack_options("drake", "Loyal Drake"), state)
    )
    assert response["selected_option_ids"] == ["attack-1"]
    state["players"][0]["life"] = 15
    response = _policy().decide(
        _request("declare_attacker", _attack_options("drake", "Loyal Drake"), state)
    )
    assert response["selected_option_ids"] == ["attack-1"]  # 15 - 6 leaves 9: keep attacking
    state["players"][0]["life"] = 10
    response = _policy().decide(
        _request("declare_attacker", _attack_options("drake", "Loyal Drake"), state)
    )
    assert response["selected_option_ids"] == ["hold"]


def test_instant_removal_waits_for_an_opponents_end_step() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import priority_view_fields

    swords = _cast("swords", "Swords to Plowshares", white=1)
    own_main = _opponent_state({1: [_card("titan", "Grave Titan", 6, 6)]})
    assert priority_view_fields(swords, own_main)[0]["metadata"]["instant_timing"] == -0.5
    their_end = _opponent_state({1: [_card("titan", "Grave Titan", 6, 6)]})
    their_end.update(active_player_id="opponent-1", phase="end", step="end_turn")
    assert priority_view_fields(swords, their_end)[0]["metadata"]["instant_timing"] == 0.6
    claim = _cast("claim", "Claim Jumper", white=1, generic=2)
    assert "instant_timing" not in priority_view_fields(claim, own_main)[0]["metadata"]


def test_engine_player_ids_resolve_to_the_seat_tokens_of_the_pilot_view() -> None:
    # Real games: the state names opponents "op-<seat>", while attack options
    # carry the engine's player id. The seat in the label joins them; before,
    # every real attack was scored as an unknown defender.
    from commander_lab.engine.rules.full_game_pilot_views import attack_score, resolve_player

    state = _opponent_state(
        {1: [_card("wall", "Orcish Siegemaster", 0, 5)], 2: [_card("titan", "Grave Titan", 6, 6)]},
        actor_board=[_card("myr", "Iron Myr", 1, 1)],
    )
    for index, player in enumerate(state["players"][1:], start=1):
        player["player_id"] = f"op-{index}"
    option = {
        "option_id": "attack-real",
        "label": "Iron Myr attacks Full Game Seat 3",
        "option_type": "declare_attacker",
        "metadata": {"object_id": "myr", "name": "Iron Myr", "defender_id": "9f1c-engine-uuid"},
    }
    found = resolve_player("9f1c-engine-uuid", option["label"], state)
    assert found is not None and found["player_id"] == "op-2"
    score, facts = attack_score(option, state)
    assert "combat_unknown" not in facts
    assert score < 0.0  # Grave Titan blocks and kills the Myr


def test_self_doubling_counter_ability_is_withheld_once_saturated() -> None:
    # #817: Heroes' Bane's "Put X +1/+1 counters on it, where X is its power"
    # doubles it per activation; the engine adds the counters one by one, so
    # activations past any lethal power exhausted the bridge heap.
    from commander_lab.engine.rules.full_game_pilot_views import priority_view_fields

    label = "{2}{G}{G}: Put X +1/+1 counters on Heroes' Bane, where X is its power"
    option = {
        "option_id": "double",
        "label": label,
        "option_type": "activated_ability",
        "metadata": {"source_name": "Heroes' Bane", "ability_type": "activated"},
    }
    small = _state(actor_board=[_card("hb", "Heroes' Bane", 8, 8)])
    assert priority_view_fields(option, small)[1] is None
    huge = _state(actor_board=[_card("hb", "Heroes' Bane", 4096, 4096)])
    assert priority_view_fields(option, huge)[1] == "self_doubling_counters_saturated"


def _commander_cast(object_id: str = "cmd-esior") -> dict[str, Any]:
    option = _cast("cmd", "Esior, Wardwing Familiar", blue=1, generic=2)
    option["metadata"]["source_object_id"] = object_id
    return option


def test_commander_cast_view_carries_the_tax_of_earlier_casts() -> None:
    """#1040: the engine's cost facts leave out the tax; the pilot's view adds 2 per earlier cast."""
    policy = _policy()
    state = _state()
    state["players"][0]["command"] = [
        {"object_id": "cmd-esior", "name": "Esior, Wardwing Familiar"}
    ]
    taxed = policy._priority_action(_commander_cast(), state)
    assert taxed.action_kind == "commander"
    assert taxed.mana_cost == 3.0 + 2.0  # one earlier cast from the command zone
    state["commander_status"][0]["casts_from_command"] = 3
    assert policy._priority_action(_commander_cast(), state).mana_cost == 3.0 + 6.0


def test_commander_cast_view_has_no_tax_before_the_first_cast_or_for_other_cards() -> None:
    policy = _policy()
    state = _state()
    state["players"][0]["command"] = [
        {"object_id": "cmd-esior", "name": "Esior, Wardwing Familiar"}
    ]
    state["commander_status"][0]["casts_from_command"] = 0
    assert policy._priority_action(_commander_cast(), state).mana_cost == 3.0
    state["commander_status"][0]["casts_from_command"] = 2
    other = _cast("claim", "Claim Jumper", white=1, generic=2)
    assert policy._priority_action(other, state).mana_cost == 3.0
    # a commander of another owner never taxes this actor's view
    state["commander_status"][0]["owner_id"] = "opponent-1"
    assert policy._priority_action(_commander_cast(), state).mana_cost == 3.0


def test_delve_spell_cost_view_discounts_generic_mana_by_graveyard_size() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import priority_view_fields

    cast_dig = _cast("dig", "Dig Through Time", blue=2, generic=6)

    state_0 = _state()
    state_0["players"][0]["graveyard_count"] = 0
    fields_0, _ = priority_view_fields(cast_dig, state_0)
    assert fields_0["mana_cost"] == 8.0

    state_4 = _state()
    state_4["players"][0]["graveyard_count"] = 4
    fields_4, _ = priority_view_fields(cast_dig, state_4)
    assert fields_4["mana_cost"] == 4.0

    state_8 = _state()
    state_8["players"][0]["graveyard_count"] = 8
    fields_8, _ = priority_view_fields(cast_dig, state_8)
    assert fields_8["mana_cost"] == 2.0

    dtt_facts = card_facts("Dig Through Time")
    assert dtt_facts is not None
    assert CardRole.DRAW in card_roles(dtt_facts)

    tree_facts = card_facts("Tree of Perdition")
    assert tree_facts is not None
    assert CardRole.PAYOFF in card_roles(tree_facts)


def test_wipe_role_recognized_for_counters_and_mass_bounce() -> None:
    bsz = card_facts("Black Sun's Zenith")
    assert bsz is not None
    assert CardRole.WIPE in card_roles(bsz)

    evacuation = card_facts("Evacuation")
    assert evacuation is not None
    assert CardRole.WIPE in card_roles(evacuation)


def test_convoke_spell_cost_view_discounts_generic_mana_by_untapped_creatures() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import priority_view_fields

    cast_lethal = _cast("lethal", "Lethal Scheme", black=2, generic=2)

    # 0 creatures: full printed mana cost
    state_0 = _state()
    fields_0, _ = priority_view_fields(cast_lethal, state_0)
    assert fields_0["mana_cost"] == 4.0

    # 1 untapped creature: discounts by 1
    state_1 = _state(actor_board=[_card("c1", "Grizzly Bears", power=2, toughness=2, tapped=False)])
    fields_1, _ = priority_view_fields(cast_lethal, state_1)
    assert fields_1["mana_cost"] == 3.0

    # 2 untapped creatures: discounts generic part completely (min(2, 2) = 2)
    state_2 = _state(
        actor_board=[
            _card("c1", "Grizzly Bears", power=2, toughness=2, tapped=False),
            _card("c2", "Grizzly Bears", power=2, toughness=2, tapped=False),
        ]
    )
    fields_2, _ = priority_view_fields(cast_lethal, state_2)
    assert fields_2["mana_cost"] == 2.0

    # Negative control: tapped creatures do not reduce convoke cost
    state_tapped = _state(
        actor_board=[
            _card("c1", "Grizzly Bears", power=2, toughness=2, tapped=True),
            _card("c2", "Grizzly Bears", power=2, toughness=2, tapped=True),
        ]
    )
    fields_tapped, _ = priority_view_fields(cast_lethal, state_tapped)
    assert fields_tapped["mana_cost"] == 4.0

    # Negative control: opponent creatures do not reduce convoke cost
    state_opponent = _state(
        opponent_board=[
            _card("c1", "Grizzly Bears", power=2, toughness=2, tapped=False),
            _card("c2", "Grizzly Bears", power=2, toughness=2, tapped=False),
        ]
    )
    fields_opponent, _ = priority_view_fields(cast_lethal, state_opponent)
    assert fields_opponent["mana_cost"] == 4.0


def test_x_spell_curve_and_impact_scaling_with_available_mana() -> None:
    from commander_lab.engine.rules.full_game_pilot_views import priority_view_fields

    # Stroke of Genius: {X}{2}{U}, base mana_value = 3.0
    cast_stroke = _cast("stroke", "Stroke of Genius", blue=1, generic=2)

    # 8 open lands -> payable_x = (8 - 3) = 5
    state_8 = _state()
    state_8["players"][0]["battlefield"] = [_card(f"island-{i}", "Island") for i in range(8)]
    fields_8, _ = priority_view_fields(cast_stroke, state_8)
    assert fields_8["metadata"].get("x_value_estimate") == 5
    assert fields_8["metadata"].get("curve_bonus") == pytest.approx(1.0)

    # 4 open lands -> payable_x = (4 - 3) = 1
    state_4 = _state()
    state_4["players"][0]["battlefield"] = [_card(f"island-{i}", "Island") for i in range(4)]
    fields_4, _ = priority_view_fields(cast_stroke, state_4)
    assert fields_4["metadata"].get("x_value_estimate") == 1
    assert fields_4["metadata"].get("curve_bonus") == pytest.approx(1.0)

    # Immediate impact must be higher for X=5 than X=1
    assert fields_8["immediate_impact"] > fields_4["immediate_impact"]

    # Black Sun's Zenith: {X}{B}{B}, base mana_value = 2.0
    cast_bsz = _cast("bsz", "Black Sun's Zenith", black=2)
    fields_bsz_8, _ = priority_view_fields(cast_bsz, state_8)
    assert fields_bsz_8["metadata"].get("x_value_estimate") == 6
    assert fields_bsz_8["metadata"].get("curve_bonus") == pytest.approx(1.0)

    fields_bsz_4, _ = priority_view_fields(cast_bsz, state_4)
    assert fields_bsz_4["metadata"].get("x_value_estimate") == 2
    assert fields_bsz_4["metadata"].get("curve_bonus") == pytest.approx(1.0)
    assert fields_bsz_8["immediate_impact"] > fields_bsz_4["immediate_impact"]


def _large_pod_state(player_count: int) -> dict[str, Any]:
    state = _state()
    template = state["players"][1]
    actor = {**state["players"][0], "seat": player_count - 1, "has_lost": False}
    state["seat"] = actor["seat"]
    state["players"] = [
        {
            **template,
            "player_id": f"opponent-{seat + 1}",
            "seat": seat,
            "has_lost": False,
        }
        for seat in range(player_count - 1)
    ] + [actor]
    return state


@pytest.mark.parametrize("player_count", [5, 6, 8])
def test_pilot_risk_tracks_eliminations_without_renumbering_seats(player_count: int) -> None:
    policy = _policy(player_count)
    runtime = policy._pilots[player_count]
    state = _large_pod_state(player_count)
    full_pod = policy._pilot_state(runtime, state)
    assert full_pod.exposure_before_next_turn == player_count - 1
    assert len(full_pod.opponents) == player_count - 1
    assert all(row.player_id != full_pod.player_id for row in full_pod.opponents)

    survivor = state["players"][0]
    survivor["life"] = 0  # Engine explicitly says this seat has not lost.
    for row in state["players"][1:-1]:
        row["has_lost"] = True  # A concession can have positive life.
        row["battlefield"] = [_card("leftover", "Grave Titan", 6, 6)]
        row["graveyard_count"] = 40
    view = policy._pilot_state(runtime, state)
    assert [(row.player_id, row.life) for row in view.opponents] == [("opponent-1", 0)]
    assert view.pod_size == view.seat_position == player_count
    assert view.exposure_before_next_turn == 1
    assert view.enemy_board_total == view.max_graveyard_pressure == 0

    wipe = PilotActionView(
        action_id="offered-wipe",
        action_kind="card",
        card_name="Wrath of God",
        roles=frozenset({CardRole.WIPE}),
    )
    # Connect the projection to an actual public-state utility input, not a win-rate claim.
    clean = _large_pod_state(player_count)
    clean["players"] = [survivor, clean["players"][-1]]
    assert runtime.pilot.evaluate_action(view, wipe).threat_reduction == pytest.approx(
        runtime.pilot.evaluate_action(policy._pilot_state(runtime, clean), wipe).threat_reduction
    )


def test_pilot_risk_retains_unconfirmed_opponents_without_using_hidden_cards() -> None:
    policy = _policy(6)
    runtime = policy._pilots[6]
    state = _large_pod_state(6)
    missing_flag, malformed_flag, lost, absent, last, actor = state["players"]
    missing_flag.pop("has_lost")
    malformed_flag["has_lost"] = "true"
    lost["has_lost"] = True
    state["players"].remove(absent)
    unknowns = policy._pilot_state(runtime, state)
    for row in (missing_flag, malformed_flag, lost, last):
        row["hand"] = [{"name": "opponent-private-hand-canary"}]
        row["library"] = [{"name": "opponent-private-library-canary"}]
    view = policy._pilot_state(runtime, state)
    assert view == unknowns
    assert view.player_id == actor["player_id"]
    assert {row.player_id for row in view.opponents} == {"opponent-1", "opponent-2", "opponent-5"}
    assert view.exposure_before_next_turn == 4  # One confirmed loss, one entirely absent.

    # A duplicate loss cannot remove a second seat. A conflicting row prevents a
    # loss from being counted rather than resolving the conflict from life totals.
    state["players"].insert(0, dict(lost))
    assert policy._pilot_state(runtime, state).exposure_before_next_turn == 4
    state["players"].insert(0, {**lost, "has_lost": False})
    conflict = policy._pilot_state(runtime, state)
    assert conflict.exposure_before_next_turn == 5
    assert any(row.player_id == lost["player_id"] for row in conflict.opponents)


def test_pilot_risk_can_report_no_remaining_opponents() -> None:
    policy = _policy(5)
    state = _large_pod_state(5)
    for row in state["players"][:-1]:
        row["has_lost"] = True
    view = policy._pilot_state(policy._pilots[5], state)
    assert view.exposure_before_next_turn == 0
    assert view.opponents == ()


def test_pilot_risk_does_not_discount_exposure_on_overfull_projection() -> None:
    policy = _policy(5)
    state = _large_pod_state(5)
    state["players"].append({**state["players"][0], "player_id": "unbound", "has_lost": True})
    view = policy._pilot_state(policy._pilots[5], state)
    assert view.exposure_before_next_turn == 4
    assert {row.player_id for row in view.opponents} == {f"opponent-{i}" for i in range(1, 5)}


def _nonpositive_priority_frame(
    player_count: int, life: int, status: str, *, offset: int = 1
) -> dict[str, Any]:
    """Synthetic JSON with the real actor/public-seat layout, no opponent private fields."""
    state = _large_pod_state(player_count)
    spell = "Swords to Plowshares"
    actor = state["players"][-1]
    actor.update(
        is_actor=True,
        battlefield=[_card("land", "Plains")],
        hand=[{"object_id": "hand-swords", "name": spell}],
        hand_count=1,
    )
    for row in state["players"][:-1]:
        row.update(player_id=f"op-{row['seat']}", has_lost=True, is_actor=False, hand_count=3)
    opponent = state["players"][0]
    opponent.update(
        life=life,
        has_lost=status == "lost",
        battlefield=[
            _card("visible-angel", "Platinum Angel", 4, 4),
            _card("visible-titan", "Grave Titan", 6, 6),
        ],
    )
    if status == "absent":
        opponent.pop("has_lost")
    elif status == "string-flag":
        opponent["has_lost"] = "false"
    elif status == "numeric-flag":
        opponent["has_lost"] = 0
    elif status == "departure-conflict":
        opponent["in_game"] = False
    elif status == "malformed-departure":
        opponent["in_game"] = "true"
    elif status == "duplicate-identity":
        state["players"][1] = {**opponent, "has_lost": True}
    elif status == "duplicate-seat":
        state["players"][1]["seat"] = opponent["seat"]
    state.update(active_player_id=opponent["player_id"], phase="end", step="end_turn")
    return {
        **_request("priority", [_PASS, _cast("swords", spell, white=1)], state, offset=offset),
        "seat": actor["seat"],
    }


@pytest.mark.parametrize("player_count", [6, 8])
@pytest.mark.parametrize(
    ("life", "status", "visible_threat"),
    [
        pytest.param(1, "not-lost", True, id="positive"),
        pytest.param(0, "not-lost", True, id="confirmed-zero"),
        pytest.param(-1, "not-lost", True, id="confirmed-negative"),
        pytest.param(37, "lost", False, id="conceded-positive"),
        pytest.param(0, "lost", False, id="gone-zero"),
        pytest.param(0, "absent", False, id="absent-flag"),
        pytest.param(0, "string-flag", False, id="malformed-string"),
        pytest.param(0, "numeric-flag", False, id="malformed-numeric"),
        pytest.param(False, "not-lost", False, id="malformed-life"),
        pytest.param(0, "departure-conflict", False, id="departure-conflict"),
        pytest.param(0, "malformed-departure", False, id="malformed-departure"),
        pytest.param(0, "duplicate-identity", False, id="duplicate-identity"),
        pytest.param(0, "duplicate-seat", False, id="duplicate-seat"),
    ],
)
def test_priority_threat_projection_at_nonpositive_life(
    player_count: int, life: int, status: str, visible_threat: bool
) -> None:
    from commander_lab.engine.rules.full_game_pilot_views import (
        best_removal_target_value,
        priority_view_fields,
        table_threats,
    )

    request = json.loads(json.dumps(_nonpositive_priority_frame(player_count, life, status)))
    state = request["pilot_state"]
    opponent_id = state["players"][0]["player_id"]
    facts = card_facts("Swords to Plowshares")
    assert facts is not None
    policy = _policy(player_count)
    response = policy.decide(request)
    assert response["selected_option_ids"] == ["swords" if visible_threat else "pass"]
    offer = next(opt for opt in request["legal_options"] if opt["option_id"] == "swords")
    fields, reason = priority_view_fields(offer, state)
    value = best_removal_target_value(facts, state, "actor")
    if visible_threat:
        assert reason is None and value is not None and value >= 3
        assert fields["metadata"]["best_target_value"] == pytest.approx(value)
    else:
        assert reason in {"no_worthy_removal_target", "no_opponent_creature_to_remove"}
        assert value == 0.0 and "best_target_value" not in fields["metadata"]
    projected = table_threats(state, priority_projection=True)
    assert (opponent_id in projected) is visible_threat
    priority_view = policy._pilot_state(
        policy._pilots[player_count], state, priority_projection=True
    )
    assert any(o.player_id == opponent_id and o.threat > 0 for o in priority_view.opponents) is (
        visible_threat
    )
    if life <= 0:
        # Target/attack and other non-priority callers retain the old estimator.
        assert opponent_id not in table_threats(state)
        assert policy._player_threat(opponent_id, state) == 0.0


class _SerializedPriorityFrames:
    """In-memory transport for real drive/decision code, not an engine/game result."""

    def __init__(self, frames: list[dict[str, Any]]) -> None:
        self._wire = iter(json.dumps({"decision": frame}, allow_nan=False) for frame in frames)
        self.submitted: list[list[str]] = []
        self._decision: dict[str, Any] | None = None

    def request(self, name: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if name == "start_full_game":
            assert self._decision is None and payload is None
        else:
            assert name == "submit_full_game_decision"
            assert payload is not None and self._decision is not None
            response = json.loads(json.dumps(payload["response"], allow_nan=False))
            selected = response["selected_option_ids"]
            assert response["decision_id"] == self._decision["decision_id"]
            assert len(selected) == 1 and set(selected) <= {
                option["option_id"] for option in self._decision["legal_options"]
            }
            self.submitted.append(selected)
        status = json.loads(next(self._wire, '{"terminal": true}'))
        self._decision = status.get("decision")
        return status


def test_driven_serialized_priority_respects_fresh_public_loss() -> None:
    alive = _nonpositive_priority_frame(6, 0, "not-lost")
    departed = _nonpositive_priority_frame(6, 0, "lost", offset=2)
    pass_only = _nonpositive_priority_frame(6, 0, "not-lost", offset=3)
    pass_only["legal_options"] = [_PASS]
    transport = _SerializedPriorityFrames([alive, departed, pass_only])
    runner = XmageFullGameRunner(command=("synthetic-transport-only",))
    runner._hidden_audit = FullGameHiddenInformationAudit()
    count, classes, terminal = runner._drive(
        transport,
        _policy(6),
        stop_after=None,  # type: ignore[arg-type]
    )
    assert (count, classes, terminal) == (3, ["priority"], True)
    assert transport.submitted == [["swords"], ["pass"], ["pass"]]
    assert runner._hidden_audit.frames_audited == 3
    assert runner._hidden_audit.non_actor_rows_audited == 15
    assert runner._hidden_audit.non_actor_rows_engine_visible == 0


def test_priority_nonpositive_roster_does_not_consult_private_hand_fallback() -> None:
    request = _nonpositive_priority_frame(6, 0, "not-lost")
    state = request["pilot_state"]
    opponent = state["players"][0]
    opponent.pop("hand_count")
    policy = _policy(6)
    runtime = policy._pilots[6]
    baseline = policy._pilot_state(runtime, state, priority_projection=True)
    assert any(o.player_id == opponent["player_id"] and o.threat > 0 for o in baseline.opponents)

    # Not a real native frame: a malformed caller supplied fields not public to the actor.
    # This cannot affect the newly admitted threat row even if it bypasses transport auditing.
    opponent["hand"] = [{"name": "untrusted-private-hand-canary"}] * 20
    opponent["library"] = [{"name": "untrusted-private-library-canary"}]
    assert policy._pilot_state(runtime, state, priority_projection=True) == baseline


def _drive_one_priority_frame(request: dict[str, Any], player_count: int) -> list[str]:
    transport = _SerializedPriorityFrames([request])
    runner = XmageFullGameRunner(command=("synthetic-transport-only",))
    runner._hidden_audit = FullGameHiddenInformationAudit()
    count, classes, terminal = runner._drive(
        transport,
        _policy(player_count),
        stop_after=None,  # type: ignore[arg-type]
    )
    assert (count, classes, terminal) == (1, ["priority"], True)
    assert runner._hidden_audit.frames_audited == 1
    assert runner._hidden_audit.non_actor_rows_engine_visible == 0
    return transport.submitted[0]


@pytest.mark.parametrize("player_count", [6, 8])
@pytest.mark.parametrize(
    "corruption",
    [
        "loss-reason",
        "recorded-placement",
        "null-loss-reason",
        "null-placement",
        "outside-table-seat",
        "mismatched-seat-alias",
        "noncanonical-seat-alias",
        "boolean-seat",
        "float-seat",
        "negative-seat",
        "oversized-roster",
    ],
)
def test_driven_serialized_priority_rejects_incoherent_active_opponent(
    player_count: int, corruption: str
) -> None:
    request = _nonpositive_priority_frame(player_count, 0, "not-lost")
    state = request["pilot_state"]
    row = state["players"][0]
    if corruption == "loss-reason":
        row["loss_reason"] = "conceded"
    elif corruption == "recorded-placement":
        row["placement"] = player_count
    elif corruption == "null-loss-reason":
        row["loss_reason"] = None
    elif corruption == "null-placement":
        row["placement"] = None
    elif corruption == "outside-table-seat":
        row.update(seat=player_count, player_id=f"op-{player_count}")
    elif corruption == "mismatched-seat-alias":
        # The actor has a distinct raw id, so this is not a duplicate alias.
        row["player_id"] = f"op-{player_count - 1}"
    elif corruption == "noncanonical-seat-alias":
        row["player_id"] = "op-00"
    elif corruption == "boolean-seat":
        row["seat"] = False
    elif corruption == "float-seat":
        row["seat"] = 0.0
    elif corruption == "negative-seat":
        row.update(seat=-1, player_id="op--1")
    elif corruption == "oversized-roster":
        state["players"].extend(
            {**state["players"][1], "seat": seat, "player_id": f"op-{seat}"}
            for seat in range(player_count, 9)
        )
    else:
        raise AssertionError("unrecognized negative control")
    state["active_player_id"] = row["player_id"]

    assert _drive_one_priority_frame(request, player_count) == ["pass"]


@pytest.mark.parametrize("player_count", [6, 8])
@pytest.mark.parametrize("life", [0, -3])
def test_driven_serialized_priority_keeps_native_upper_boundary_seat(
    player_count: int, life: int
) -> None:
    request = _nonpositive_priority_frame(player_count, life, "not-lost")
    state = request["pilot_state"]
    row, actor = state["players"][0], state["players"][-1]
    row.update(seat=player_count - 1, player_id=f"op-{player_count - 1}")
    actor["seat"] = state["seat"] = request["seat"] = 0
    state["active_player_id"] = row["player_id"]
    state["players"].sort(key=lambda player: player["seat"])

    assert _drive_one_priority_frame(request, player_count) == ["swords"]
