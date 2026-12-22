"""Equivalence tests for _pilot_state archenemy and commander-damage indexing."""

from __future__ import annotations

from typing import Any

import pytest

from commander_lab.engine.rules.full_game_pilot_targets import commander_damage_dealt
from commander_lab.engine.rules.full_game_pilot_views import archenemy
from tests.unit.test_full_game_pilot_mana_and_may import _policy


def _player(
    pid: str,
    seat: int,
    *,
    life: int = 40,
    hand_count: int = 4,
    has_lost: bool = False,
    in_game: bool = True,
    battlefield: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "player_id": pid,
        "seat": seat,
        "life": life,
        "hand_count": hand_count,
        "graveyard_count": 0,
        "has_lost": has_lost,
        "in_game": in_game,
        "battlefield": battlefield if battlefield is not None else [],
        "hand": [],
        "command": [],
        "mana_pool": {},
    }


def _big_board(count: int) -> list[dict[str, Any]]:
    return [
        {
            "name": "Sol Ring" if i == 0 else "Serra Angel",
            "tapped": False,
            "power": 0 if i == 0 else 4,
            "toughness": 0 if i == 0 else 4,
            "damage": 0,
        }
        for i in range(count)
    ]


@pytest.mark.parametrize("priority_projection", [False, True])
def test_pilot_state_archenemy_and_commander_damage_match_reference(
    priority_projection: bool,
) -> None:
    policy = _policy()
    runtime = policy._pilots[1]

    scenarios = [
        # Clear leader is an opponent (p1).
        [
            _player("p0", 0, battlefield=_big_board(1)),
            _player("p1", 1, battlefield=_big_board(6)),
            _player("p2", 2, battlefield=_big_board(1)),
            _player("p3", 3, battlefield=_big_board(1)),
        ],
        # Clear leader is the actor itself (p0).
        [
            _player("p0", 0, battlefield=_big_board(7)),
            _player("p1", 1, battlefield=_big_board(1)),
            _player("p2", 2, battlefield=_big_board(1)),
            _player("p3", 3, battlefield=_big_board(1)),
        ],
        # Tied leaders -> no archenemy.
        [
            _player("p0", 0, battlefield=_big_board(4)),
            _player("p1", 1, battlefield=_big_board(4)),
            _player("p2", 2, battlefield=_big_board(4)),
            _player("p3", 3, battlefield=_big_board(4)),
        ],
        # Eliminated / zero-life (op-1 exercises _active_priority_threat) / out-of-game opponents.
        [
            _player("p0", 0, battlefield=_big_board(1)),
            _player("op-1", 1, life=0, has_lost=False, in_game=True, battlefield=_big_board(8)),
            _player("p2", 2, life=10, has_lost=True, in_game=True, battlefield=_big_board(8)),
            _player("p3", 3, life=40, has_lost=False, in_game=False, battlefield=_big_board(8)),
        ],
    ]
    commander_status = [
        {
            "owner_id": "p0",
            "name": "Chulane, Teller of Tales",
            "casts_from_command": 1,
            "commander_damage_to_player": [
                {"player_id": "p1", "total": 5},
                {"player_id": "p1", "total": 9},
                {"player_id": "op-1", "total": 4},
                {"player_id": "p2", "total": True},
                {"player_id": "p2", "total": None},
                {"player_id": "p3", "total": 2.5},
                {"total": 7},
            ],
        },
        {
            "owner_id": "p0",
            "casts_from_command": 0,
            "commander_damage_to_player": [
                {"player_id": "p1", "total": 3},
            ],
        },
        {
            "owner_id": "p1",
            "name": "Other Cmd",
            "casts_from_command": 2,
            "commander_damage_to_player": [
                {"player_id": "p0", "total": 12},
            ],
        },
    ]

    assert len(scenarios) == 4
    for players in scenarios:
        state: dict[str, Any] = {
            "actor_id": "p0",
            "seat": 0,
            "turn_number": 5,
            "players": players,
            "commander_status": commander_status,
            "stack": [],
        }
        view = policy._pilot_state(runtime, state, priority_projection=priority_projection)
        assert view.archenemy_player_id == archenemy(state, priority_projection=priority_projection)
        assert len(view.opponents) >= 2
        for opp in view.opponents:
            assert opp.commander_damage_from_actor == commander_damage_dealt(
                state, "p0", opp.player_id
            )
