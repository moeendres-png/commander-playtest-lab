"""The look-ahead for removal and counterspells: cast, other target, or hold (#2680).

The probe is a stand-in with prepared boards; what XMage makes of a spell on the copy is tested
in ``XmageTacticalProbeTest``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from commander_lab.engine.rules.full_game_pilot import spell_tactics, tactics
from tests.unit.test_full_game_pilot_judgment import (
    _PASS,
    _card,
    _cast,
    _policy,
    _request,
    _state,
)

MURDER = _cast("murder", "Murder", black=2, generic=1)
TARGETS = ("big", "small")

Board = Callable[[str | None, str | None], float]


def _table(life: float = 40, phase: str = "precombat_main", **extra: Any) -> dict[str, Any]:
    state = _state(
        opponent_board=[_card("big", "Fixture Brute", 9, 9), _card("small", "Fixture Imp", 2, 2)],
        hand=["Murder"],
        **extra,
    )
    state["phase"] = state["step"] = phase
    for index in range(3):
        state["players"][0]["battlefield"].append(_card(f"swamp-{index}", "Swamp"))
    state["players"][0]["life"] = life
    return state


def _targets(names: tuple[str, ...] = TARGETS) -> list[dict[str, Any]]:
    return [
        {"option_id": name, "label": name, "option_type": "target", "metadata": {}}
        for name in names
    ]


class _Engine:
    """Plays one window out: the seat's priority, its target, its next priority, the board."""

    def __init__(self, life: Board) -> None:
        self._life = life
        self.tried: list[tuple[str | None, str | None]] = []

    def start(self, decision_id: str, declaration: object) -> dict[str, Any]:
        assert declaration is None
        self._spell: str | None = None
        self._target: str | None = None
        self._asks = "cast"
        return self._ask("priority", [_PASS, MURDER])

    def step(self, probe_id: str, response: dict[str, Any]) -> dict[str, Any]:
        chosen = response["selected_option_ids"][0]
        if self._asks == "cast" and chosen != "pass":
            self._spell, self._asks = chosen, "target"
            return self._ask("target", _targets())
        if self._asks == "target":
            self._target, self._asks = chosen, "again"
            return self._ask("priority", [_PASS])
        assert chosen == "pass"
        self.tried.append((self._spell, self._target))
        return {
            "probe_id": "p",
            "probe_status": "OK",
            "decision": None,
            "actor_view": _table(self._life(self._spell, self._target)),
        }

    def _ask(self, kind: str, options: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "probe_id": "p",
            "probe_status": "RUNNING",
            "decision": _request(kind, options, _table()),
            "actor_view": None,
        }


def _window(policy: Any, state: dict[str, Any], offset: int = 1) -> str:
    return str(
        policy.decide(_request("priority", [_PASS, MURDER], state, offset=offset))[
            "selected_option_ids"
        ][0]
    )


def _target(policy: Any, names: tuple[str, ...] = TARGETS) -> str:
    return str(
        policy.decide(_request("target", _targets(names), _table(), offset=2))[
            "selected_option_ids"
        ][0]
    )


def _ahead(engine: Any) -> Any:
    policy = _policy()
    policy.look_ahead(engine)
    return policy


def _small_is_better(spell: str | None, target: str | None) -> float:
    if spell is None:
        return 12
    return 40 if target == "small" else 10


def test_the_usual_rules_kill_the_big_creature() -> None:
    policy = _policy()
    assert _window(policy, _table()) == "murder"
    assert _target(policy) == "big"


def test_a_better_target_replaces_the_usual_one() -> None:
    policy = _ahead(_Engine(_small_is_better))
    assert _window(policy, _table()) == "murder"
    assert _target(policy) == "small"


def test_equal_boards_keep_the_usual_choice() -> None:
    policy = _ahead(_Engine(lambda spell, target: 30 if spell is None else 30.01))
    assert _window(policy, _table()) == "murder"
    assert _target(policy) == "big"


def test_a_spell_that_harms_its_caster_is_held_and_not_tried_again() -> None:
    engine = _Engine(lambda spell, target: 40 if spell is None else 2)
    policy = _ahead(engine)
    assert _window(policy, _table()) == "pass"
    looked = len(engine.tried)
    assert _window(policy, _table(), offset=3) == "pass"
    assert len(engine.tried) == looked


def test_a_spell_the_usual_rules_keep_is_cast_for_a_clear_gain_only() -> None:
    stack = [{"object_id": "s", "name": "Savannah Lions"}]

    def kept(life: Board) -> tuple[str, _Engine]:
        engine = _Engine(life)
        policy = _ahead(engine)
        policy._decide_priority = lambda *_args: "pass"
        return _window(policy, _table(stack=stack)), engine

    assert kept(lambda spell, target: 10 if spell is None else 40)[0] == "murder"
    assert kept(lambda spell, target: 40 if spell is None else 41)[0] == "pass"


def test_nothing_is_cast_early_in_a_turn_without_need() -> None:
    engine = _Engine(lambda spell, target: 10 if spell is None else 40)
    policy = _ahead(engine)
    policy._decide_priority = lambda *_args: "pass"
    assert _window(policy, _table(phase="beginning")) == "pass"
    assert engine.tried == []


def test_a_planned_target_that_is_not_offered_leaves_the_usual_rules() -> None:
    policy = _ahead(_Engine(_small_is_better))
    _window(policy, _table())
    assert _target(policy, ("big",)) == "big"


@pytest.mark.parametrize("skipped", [True, False])
def test_a_plan_ends_with_its_window(skipped: bool) -> None:
    """Also when the engine skips forced passes, so that no window lies in between."""
    policy = _ahead(_Engine(_small_is_better))
    _window(policy, _table())
    if not skipped:
        policy.decide(_request("priority", [_PASS], _table(), offset=5))
    later = _table()
    later["turn_number"] = int(later["turn_number"]) + 1
    answer = policy.decide(_request("target", _targets(), later, offset=6))
    assert answer["selected_option_ids"] == ["big"]


@pytest.mark.parametrize("error", [tactics.ProbeRefused, tactics.ProbeBroken])
def test_a_refused_or_broken_copy_keeps_the_usual_choice(error: type[Exception]) -> None:
    class Failing:
        calls = 0

        def start(self, *_args: object) -> dict[str, Any]:
            self.calls += 1
            raise error("no")

        step = start

    engine = Failing()
    policy = _ahead(engine)
    assert _window(policy, _table()) == "murder"
    assert _target(policy) == "big"
    assert engine.calls == 1


def test_the_probes_of_a_window_are_bounded() -> None:
    engine = _Engine(lambda spell, target: 30)
    policy = _ahead(engine)
    _window(policy, _table())
    assert 0 < len(engine.tried) <= spell_tactics.SpellPlanner.MAX_PROBES


def test_only_instants_and_sorceries_with_such_a_role_are_looked_at() -> None:
    def looked_at(name: str) -> bool:
        return spell_tactics.is_interaction(_cast("x", name, blue=1))

    assert looked_at("Murder") and looked_at("Counterspell") and looked_at("Wrath of God")
    assert not looked_at("Divination") and not looked_at("Steel Hellkite")
