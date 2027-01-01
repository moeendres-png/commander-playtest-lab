"""Look-ahead for removal and counterspells: cast it, at what, or hold it (#2680, second part).

The Rules Core plays the asked priority window out on a copy of the game (``start_tactical_probe``),
once with a pass and once per spell and target, and shows the asking seat its own view of the
board that results. This module only compares those boards with ``win_chance``. It knows no rule:
whenever a probe is refused or fails, the usual priority and target rules decide as before.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from commander_lab.agents.card_knowledge import card_facts, card_roles
from commander_lab.models import CardRole

from ..full_game_pilot_views import _items, _metadata, entry_value, is_land_entry, players
from .common import FullGameProtocolError
from .tactics import CombatProbe, ProbeBroken, ProbeRefused, _texts, win_chance

_INTERACTION = frozenset({CardRole.REMOVAL, CardRole.COUNTER, CardRole.WIPE})


@dataclass(frozen=True)
class SpellPlan:
    """The priority option to take and what each of its target frames was answered with."""

    option_id: str
    targets: tuple[tuple[str, ...], ...] = ()


@dataclass
class _Line:
    """One way to play the window, as far as the copy went."""

    plan: SpellPlan | None  # None: pass
    value: float
    offered: list[tuple[list[str], tuple[str, ...]]] = field(default_factory=list)


class _Rollout(Protocol):
    """The pilots that answer inside the copies."""

    def decide(self, request: dict[str, object]) -> dict[str, object]: ...

    def decide_taking(self, request: dict[str, object], option_id: str) -> dict[str, object]: ...

    def forget_combat(self) -> None: ...


def is_interaction(option: Mapping[str, object]) -> bool:
    """An instant or sorcery that removes, counters or wipes."""
    meta = _metadata(option)
    if meta.get("ability_type") != "spell":
        return False
    facts = card_facts(str(meta.get("source_name") or ""))
    return (
        facts is not None
        and ("instant" in facts.types or "sorcery" in facts.types)
        and bool(card_roles(facts).keys() & _INTERACTION)
    )


class SpellPlanner:
    """Compare casting, casting at something else and passing."""

    # Casting although the usual rules pass: the spell is gone afterwards, so the gain must be real.
    CAST_GAIN = 0.03
    # Another spell or target than the usual one, or holding it: the estimate hardly sees what an
    # artifact or enchantment is worth, so a small difference says nothing.
    SWITCH_GAIN = 0.02
    HOLD_LOSS = 0.02
    MAX_PROBES = 12
    MAX_STEPS = 60

    def __init__(self, probe: CombatProbe, rollout: _Rollout) -> None:
        self._probe = probe
        self._rollout = rollout
        # The last look at a window that ended in a pass or in the usual choice, per seat.
        self._last: dict[int, tuple[object, bool]] = {}
        self.stats = {
            "windows": 0,
            "probes": 0,
            "refused": 0,
            "cast": 0,
            "switched": 0,
            "held": 0,
        }

    def plan(
        self,
        seat: int,
        request: Mapping[str, object],
        usual: str,
        pass_id: str,
        spells: Sequence[Mapping[str, object]],
    ) -> SpellPlan | str | None:
        """A spell and its targets, the pass option, or ``None`` to keep the usual choice."""
        ids = [str(option["option_id"]) for option in spells]
        if not ids or (usual != pass_id and usual not in ids):
            return None
        state = request["pilot_state"]
        if not isinstance(state, dict):
            return None
        if usual == pass_id and not _worth_a_look(state):
            return None
        situation = (usual, _situation(state, ids))
        last = self._last.pop(seat, None)
        if last is not None and last[0] == situation:  # nothing changed since the last look
            self._last[seat] = last
            return pass_id if last[1] else None
        self.stats["windows"] += 1
        actor_id = str(request["actor_id"])
        decision_id = str(request["decision_id"])
        spent = 0

        def play(plan: SpellPlan | None) -> _Line | None:
            nonlocal spent
            spent += 1
            self.stats["probes"] += 1
            try:
                return self._play(decision_id, actor_id, pass_id, plan)
            except ProbeBroken:
                raise
            except ProbeRefused:
                self.stats["refused"] += 1
                return None

        try:
            passed = play(None)
            if passed is None:
                return None
            first = None if usual == pass_id else play(SpellPlan(usual))
            if usual != pass_id and first is None:
                return None
            lines = [] if first is None else [first]
            for option_id in ids:
                if option_id != usual and spent < self.MAX_PROBES:
                    line = play(SpellPlan(option_id))
                    if line is not None:
                        lines.append(line)
            for line in list(lines):
                if line.value == passed.value:
                    continue  # the board is the same: the spell did not happen or did nothing
                for plan in _other_targets(line, state, actor_id):
                    if spent >= self.MAX_PROBES:
                        break
                    other = play(plan)
                    if other is not None:
                        lines.append(other)
        except ProbeBroken:
            self.stats["refused"] += 1
            return None
        best = max(lines, key=lambda line: line.value, default=None)
        if first is None:
            if best is None or best.value < passed.value + self.CAST_GAIN:
                self._last[seat] = (situation, False)
                return None
            self.stats["cast"] += 1
            return best.plan
        assert best is not None  # ``first`` is among the lines
        line = best if best is not first and best.value > first.value + self.SWITCH_GAIN else first
        if line.value < passed.value - self.HOLD_LOSS:
            self.stats["held"] += 1
            self._last[seat] = (situation, True)
            return pass_id
        if line is first:
            return None
        self.stats["switched"] += 1
        return line.plan

    def _play(self, decision_id: str, actor_id: str, pass_id: str, plan: SpellPlan | None) -> _Line:
        self._rollout.forget_combat()
        payload = self._probe.start(decision_id, None)
        offered: list[tuple[list[str], tuple[str, ...]]] = []
        announced = acting = plan is None
        for _ in range(self.MAX_STEPS):
            asked = payload.get("decision")
            if not isinstance(asked, dict):
                break
            mine = str(asked["actor_id"]) == actor_id
            kind = asked["decision_class"]
            try:
                if mine and kind == "priority":
                    if plan is None or announced:
                        acting = False
                        response = _answer(asked, (_pass_option(asked),))
                    else:
                        announced = acting = True
                        response = self._rollout.decide_taking(asked, plan.option_id)
                elif mine and kind == "target" and acting and plan is not None:
                    index = len(offered)
                    if index < len(plan.targets):
                        response = _answer(asked, plan.targets[index])
                    else:
                        response = self._rollout.decide(asked)
                    options = [str(item["option_id"]) for item in _items(asked["legal_options"])]
                    offered.append((options, _texts(response["selected_option_ids"])))
                else:
                    response = self._rollout.decide(asked)
            except FullGameProtocolError as exc:
                raise ProbeRefused(str(exc)) from None
            payload = self._probe.step(str(payload["probe_id"]), response)
        if payload.get("probe_status") == "ENGINE_ERROR":
            raise ProbeBroken
        view = payload.get("actor_view")
        if payload.get("probe_status") != "OK" or not isinstance(view, dict):
            raise ProbeRefused
        played = (
            None
            if plan is None
            else SpellPlan(plan.option_id, tuple(chosen for _, chosen in offered))
        )
        return _Line(played, win_chance(view, actor_id), offered)


def _answer(asked: Mapping[str, object], chosen: Sequence[str]) -> dict[str, object]:
    return {
        "decision_id": asked["decision_id"],
        "actor_id": asked["actor_id"],
        "selected_option_ids": list(chosen),
        "ordering": [],
    }


def _pass_option(asked: Mapping[str, object]) -> str:
    for option in _items(asked["legal_options"]):
        if option.get("option_type") == "pass_priority":
            return str(option["option_id"])
    raise ProbeRefused("the copy offers no pass")


def _other_targets(line: _Line, state: Mapping[str, object], actor_id: str) -> list[SpellPlan]:
    """The same spell at other things its first target frame offers, the likeliest first.

    Of several equal permanents (tokens, basic lands) one is enough, and the seat's own ones are
    only tried when the usual rule chose one of them.
    """
    if line.plan is None or not line.offered:
        return []
    options, chosen = line.offered[0]
    if len(chosen) != 1:
        return []
    looks: dict[str, tuple[bool, tuple[str, ...], float]] = {}
    for player in players(state):
        owner = str(player.get("player_id"))
        for item in _items(player.get("battlefield")):
            size = entry_value(item, state) - (100.0 if is_land_entry(item) else 0.0)
            look = (owner, *(str(item.get(key)) for key in ("name", "power", "toughness")))
            looks[str(item.get("object_id"))] = (owner == actor_id, look, size)
    usual = looks.get(chosen[0])
    seen = {usual[1]} if usual else set()
    ranked: list[tuple[float, str]] = []
    for option in options:
        mine, look, size = looks.get(option, (False, (option,), 0.0))
        if option in chosen or look in seen or (mine and not (usual and usual[0])):
            continue
        seen.add(look)
        ranked.append((-size, option))
    ranked.sort(key=lambda entry: entry[0])
    return [SpellPlan(line.plan.option_id, ((option,),)) for _size, option in ranked]


def _worth_a_look(state: Mapping[str, object]) -> bool:
    """Whether to think about a spell that the usual rules keep.

    With an empty stack there is time until the attackers are known, the end step or the main
    phases: a spell cast in an upkeep spends mana and a card before anything happened.
    """
    return bool(_items(state.get("stack"))) or str(state.get("phase")).casefold() != "beginning"


def _situation(state: Mapping[str, object], spells: Sequence[str]) -> object:
    """What a look at a window depends on, coarse enough to skip the windows in between."""
    return (
        tuple(sorted(spells)),
        tuple(str(item.get("object_id")) for item in _items(state.get("stack"))),
        str(state.get("phase")) if str(state.get("phase")).casefold() == "combat" else "",
        tuple(
            (
                str(player.get("player_id")),
                player.get("life"),
                *sorted(
                    (str(item.get("object_id")), str(item.get("power")), str(item.get("attacking")))
                    for item in _items(player.get("battlefield"))
                ),
            )
            for player in players(state)
        ),
    )
