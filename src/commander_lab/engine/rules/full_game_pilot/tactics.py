"""Combat look-ahead: try a few whole declarations on a copy of the game, keep the best (#2680).

The Rules Core plays every tried declaration to the end of combat and shows the asking seat its
own view of the board that results (``start_tactical_probe`` of the bridge); unseen hands and
libraries are blank there. This module only decides which declarations to try and which result it
likes best. It knows no rule: a declaration the engine does not take is dropped, and whenever a
probe is refused or fails, the usual attack and block rules decide as before.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from itertools import accumulate
from operator import itemgetter
from typing import Protocol

from commander_lab.agents.card_knowledge import card_facts, evasion

from ..full_game_pilot_views import (
    _items,
    creature_power,
    creature_toughness_left,
    entry_value,
    is_creature_entry,
    is_land_entry,
    players,
    resolve_player,
)
from .common import CROWDED_BOARD, FullGameProtocolError, offers_mana_ability

Declaration = dict[str, tuple[str, ...]]
"""Creature id to the ids it attacks or blocks; a creature that is not named stays out."""


class CombatProbe(Protocol):
    """The bridge's look-ahead messages."""

    def start(self, decision_id: str, declaration: Declaration | None) -> dict[str, object]: ...

    def step(self, probe_id: str, response: dict[str, object]) -> dict[str, object]: ...


# --- how good a board is ----------------------------------------------------------------------

FEATURES = (
    "life_log",
    "life",
    "creature_value",
    "leak_mean",
    "leak_max",
    "commander_tax",
    "mana_log",
    "graveyard",
)
# Conditional-logit weights of FEATURES: who won 155 self-played four-player precon games, 7,215
# boards at the start of a turn, L2 0.01. Log-loss in 6-fold cross-validation by game: 1.126,
# against 1.146 for the features used before. The worth of artifacts and enchantments was tried in
# several forms and did not help beyond the mana they make.
WEIGHTS: tuple[float, ...] = (1.015, 0.64, 0.202, -0.471, -0.554, -0.494, 0.679, -0.633)


def _texts(value: object) -> tuple[str, ...]:
    return tuple(str(text) for text in value) if isinstance(value, list) else ()


def _keywords(item: Mapping[str, object]) -> frozenset[str]:
    return frozenset(
        evasion(card_facts(str(item.get("name") or "")), _texts(item.get("abilities")))
    )


@dataclass
class _Side:
    player_id: str
    life: float
    graveyard: float
    tax: float = 0.0
    mana: int = 0
    value: float = 0.0
    creatures: list[tuple[int, int, frozenset[str], bool]] = field(default_factory=list)


def _number(value: object, default: float) -> float:
    return float(value) if isinstance(value, int | float) else default


def _side(player: Mapping[str, object], state: Mapping[str, object]) -> _Side:
    player_id = str(player.get("player_id") or "")
    side = _Side(
        player_id,
        _number(player.get("life"), 40.0),
        _number(player.get("graveyard_count"), 0.0),
        # The engine leaves the tax open for a few commanders (Liesa): then it counts for nothing.
        sum(
            _number(commander.get("commander_tax"), 0.0)
            for commander in _items(state.get("commander_status"))
            if commander.get("owner_id") == player_id
        ),
    )
    for item in _items(player.get("battlefield")):
        side.mana += is_land_entry(item) or any(
            map(offers_mana_ability, _texts(item.get("abilities")))
        )
        if is_creature_entry(item):
            side.value += entry_value(item, state)
            side.creatures.append(
                (
                    creature_power(item),
                    creature_toughness_left(item),
                    _keywords(item),
                    item.get("tapped") is True,
                )
            )
    return side


def _leak(attacker: _Side, defender: _Side) -> float:
    """Rough damage ``attacker`` gets through if it untaps and swings with everything.

    An estimate for comparing boards, not a combat: each untapped creature of the defender
    stops the biggest attacker it may block.
    """
    blockers = [(tough, words) for _p, tough, words, tapped in defender.creatures if not tapped]
    blockers.sort(key=lambda item: bool(item[1] & {"flying", "reach"}))
    through = 0.0
    for power, _tough, words, _tapped in sorted(
        attacker.creatures, key=lambda item: item[0], reverse=True
    ):
        if power <= 0:
            break
        damage = power * (2 if "double strike" in words else 1)
        stop = None
        if "unblockable" not in words:
            for index, (_t, other) in enumerate(blockers):
                if "flying" not in words or other & {"flying", "reach"}:
                    stop = index
                    break
        if stop is None or ("menace" in words and len(blockers) < 2):
            through += damage
            continue
        toughness, _words = blockers.pop(stop)
        if "trample" in words:
            through += max(0, damage - toughness)
    return through


def features(side: _Side, others: list[_Side]) -> tuple[float, ...]:
    life = max(side.life, 0.0)
    leaks = [min(1.0, _leak(other, side) / max(life, 1.0)) for other in others]
    return (
        math.log1p(life),
        life / 40.0,
        side.value / 10.0,
        sum(leaks) / len(leaks) if leaks else 0.0,
        max(leaks, default=0.0),
        side.tax / 4.0,
        math.log1p(side.mana),
        side.graveyard / 20.0,
    )


def living_sides(state: Mapping[str, object]) -> list[_Side]:
    return [
        _side(player, state)
        for player in players(state)
        if player.get("has_lost") is not True
        and player.get("in_game") is not False
        and not (isinstance(player.get("life"), int | float) and player["life"] <= 0)
    ]


def win_chance(state: Mapping[str, object], actor_id: str) -> float:
    """The actor's share of a win, read from life, boards, mana, graveyards and commander tax."""
    sides = living_sides(state)
    scores: dict[str, float] = {}
    for side in sides:
        row = features(side, [other for other in sides if other is not side])
        scores[side.player_id] = sum(w * x for w, x in zip(WEIGHTS, row, strict=True))
    if actor_id not in scores:
        return 0.0
    top = max(scores.values())
    return math.exp(scores[actor_id] - top) / sum(math.exp(v - top) for v in scores.values())


# --- which declaration to make ------------------------------------------------------------------


class ProbeRefused(Exception):
    """The engine did not play this declaration to its end."""


class ProbeBroken(ProbeRefused):
    """The copy itself failed or hung: trying more on this board would only cost time."""


@dataclass
class _Offer:
    """What the engine offered one creature: target id to option, in the engine's order."""

    targets: list[str] = field(default_factory=list)


class CombatPlanner:
    """Compare the usual declaration with a few others; answer only when one is clearly better."""

    # A win-chance gain below this is noise of the estimate.
    MARGIN = 0.01
    MAX_PROBES = 14
    MAX_STEPS = 60

    def __init__(
        self,
        probe: CombatProbe,
        usual: Callable[[dict[str, object]], dict[str, object]],
        fresh: Callable[[], None],
    ) -> None:
        self._probe = probe
        self._usual = usual
        self._fresh = fresh  # makes ``usual`` forget the combat it answered last
        self.stats = {"plans": 0, "probes": 0, "changed": 0, "refused": 0}
        self.stats |= {"crowded": 0, "overrun": 0}

    def plan(self, request: Mapping[str, object]) -> Declaration | None:
        """The declaration to make instead of the usual one, or ``None`` to keep that.

        It names every creature the engine offered, those that stay out with no target."""
        state = request["pilot_state"]
        attack = request["decision_class"] == "declare_attacker"
        if isinstance(state, dict):
            creatures = (
                is_creature_entry(item)
                for player in players(state)
                for item in _items(player.get("battlefield"))
            )
            if sum(creatures) >= CROWDED_BOARD:
                # Every tried declaration would ask for each of them again.
                plan = overrun(request, state) if attack else None
                self.stats["crowded" if plan is None else "overrun"] += 1
                return plan
        self.stats["plans"] += 1
        decision_id = str(request["decision_id"])
        actor_id = str(request["actor_id"])
        offers: dict[str, _Offer] = {}
        usual: Declaration = {}
        spent = 0

        def value(declaration: Declaration | None) -> float:
            nonlocal spent
            spent += 1
            self.stats["probes"] += 1
            view = self._play(decision_id, actor_id, declaration, offers, usual)
            return win_chance(view, actor_id)

        try:
            best_value = value(None)
        except ProbeRefused:
            self.stats["refused"] += 1
            return None
        baseline = best_value
        best = dict(usual)
        tried = {_key(best)}
        improved = True
        starts = self._starts(attack, offers, request)
        while improved and spent < self.MAX_PROBES:
            improved = False
            for candidate in (*starts, *_neighbours(best, offers)):
                if spent >= self.MAX_PROBES:
                    break
                if _key(candidate) in tried:
                    continue
                tried.add(_key(candidate))
                try:
                    candidate_value = value(candidate)
                except ProbeBroken:
                    self.stats["refused"] += 1
                    return None
                except ProbeRefused:
                    self.stats["refused"] += 1
                    continue
                if candidate_value > best_value + 1e-6:
                    best, best_value, improved = candidate, candidate_value, True
                    if not starts:
                        break
            starts = []
        if best_value < baseline + self.MARGIN or _key(best) == _key(usual):
            return None
        self.stats["changed"] += 1
        return {creature: best.get(creature, ()) for creature in offers}

    @staticmethod
    def _starts(
        attack: bool, offers: Mapping[str, _Offer], request: Mapping[str, object]
    ) -> list[Declaration]:
        """Nobody, and for attacks everybody at one player."""
        starts: list[Declaration] = [{}]
        state = request["pilot_state"]
        if attack and isinstance(state, dict):
            # Players go by the engine's own ids here and by seat tokens in the state; what is
            # no permanent is a player.
            permanents = {
                str(item.get("object_id"))
                for player in players(state)
                for item in _items(player.get("battlefield"))
            }
            # In the engine's order: its ids are random, sorting by them would not repeat.
            defenders = dict.fromkeys(
                t for offer in offers.values() for t in offer.targets if t not in permanents
            )
            starts += [
                {
                    creature: (defender,)
                    for creature, offer in offers.items()
                    if defender in offer.targets
                }
                for defender in defenders
            ]
        return starts

    def _play(
        self,
        decision_id: str,
        actor_id: str,
        declaration: Declaration | None,
        offers: dict[str, _Offer],
        usual: Declaration,
    ) -> dict[str, object]:
        self._fresh()
        payload = self._probe.start(decision_id, declaration)
        for _ in range(self.MAX_STEPS):
            asked = payload.get("decision")
            if not isinstance(asked, dict):
                break
            try:
                response = self._usual(asked)
            except FullGameProtocolError as exc:
                raise ProbeRefused(str(exc)) from None
            if declaration is None and str(asked["actor_id"]) == actor_id:
                note_answer(asked, response, offers, usual)
            payload = self._probe.step(str(payload["probe_id"]), response)
        view = payload.get("actor_view")
        if payload.get("probe_status") == "ENGINE_ERROR":
            raise ProbeBroken
        if payload.get("probe_status") != "OK" or not isinstance(view, dict):
            raise ProbeRefused
        return view


def overrun(request: Mapping[str, object], state: Mapping[str, object]) -> Declaration | None:
    """An attack on one player who dies even if each untapped creature stops the biggest attacker.

    It takes no more creatures than that needs, the others stay home as blockers. Costs and limits
    of attacking (Propaganda, Crawlspace) are not in the state, so they are not counted.
    """
    actor_id = str(request["actor_id"])
    creatures = {
        str(player.get("player_id")): [
            item
            for item in _items(player.get("battlefield"))
            if is_creature_entry(item) and item.get("phased_out") is not True
        ]
        for player in players(state)
    }
    own = creatures.get(actor_id, [])
    army = sorted(
        (
            (creature_power(item), str(item.get("object_id")))
            for item in own
            if item.get("tapped") is not True
            and item.get("summoning_sick") is not True
            and "defender" not in _keywords(item)
        ),
        key=itemgetter(0),
        reverse=True,
    )
    plans: list[tuple[int, str]] = []
    for option in _items(request["legal_options"]):
        meta = option.get("metadata") or {}
        target = str(meta.get("defender_id") or "")
        foe = resolve_player(target, str(option.get("label") or ""), state) if target else None
        life = foe.get("life") if foe is not None else None
        if foe is None or not isinstance(life, int | float):
            continue
        blockers = [
            item for item in creatures[str(foe.get("player_id"))] if item.get("tapped") is not True
        ]
        through = accumulate(power for power, _creature in army[len(blockers) :])
        enough = next((n for n, damage in enumerate(through, 1) if damage >= life), None)
        if enough is not None:
            plans.append((len(blockers) + enough, target))
    if not plans:
        return None
    size, target = min(plans, key=itemgetter(0))  # the first one offered if several are equal
    going = {creature for _power, creature in army[:size]}
    # Every permanent gets an answer, because lands and Vehicles can be offered as attackers too.
    return {
        creature: (target,) if creature in going else ()
        for player in players(state)
        if str(player.get("player_id")) == actor_id
        for creature in (str(item.get("object_id")) for item in _items(player.get("battlefield")))
    }


def _key(declaration: Declaration) -> frozenset[tuple[str, tuple[str, ...]]]:
    return frozenset((creature, targets) for creature, targets in declaration.items() if targets)


def _neighbours(plan: Declaration, offers: Mapping[str, _Offer]) -> Iterator[Declaration]:
    """Every plan that differs in what one creature does."""
    for creature, offer in offers.items():
        current = plan.get(creature, ())
        for targets in ((), *((target,) for target in offer.targets)):
            if targets != current:
                changed = dict(plan)
                changed[creature] = targets
                yield changed


def frame_targets(request: Mapping[str, object]) -> tuple[str, dict[str, str], str | None]:
    """The creature a declaration frame asks about, target id to option id, and the hold option."""
    attack = request["decision_class"] == "declare_attacker"
    creature = ""
    hold: str | None = None
    by_target: dict[str, str] = {}
    for option in _items(request["legal_options"]):
        meta = option.get("metadata") or {}
        creature = str(meta.get("object_id" if attack else "blocker_id") or creature)
        target = meta.get("defender_id" if attack else "attacker_id")
        if target:
            by_target[str(target)] = str(option["option_id"])
        else:
            hold = str(option["option_id"])
    return creature, by_target, hold


def note_answer(
    asked: Mapping[str, object],
    response: Mapping[str, object],
    offers: dict[str, _Offer],
    usual: Declaration,
) -> None:
    if asked["decision_class"] not in {"declare_attacker", "declare_blocker"}:
        return
    creature, by_target, _hold = frame_targets(asked)
    if not creature:
        return
    offers.setdefault(creature, _Offer()).targets = list(by_target)
    chosen = set(_texts(response["selected_option_ids"]))
    usual[creature] = tuple(target for target, option in by_target.items() if option in chosen)


def planned_answer(request: Mapping[str, object], plan: Declaration) -> list[str] | None:
    """The planned options of this frame, or ``None`` when the engine offers something else."""
    creature, by_target, hold = frame_targets(request)
    targets = plan.get(creature)
    if targets is None:  # not part of the combat that was planned
        return None
    if any(target not in by_target for target in targets):
        # An attacker that may not go where the others go stays out of it; the plan stands.
        return [hold] if hold is not None else None
    if targets:
        return [by_target[target] for target in targets]
    if request["decision_class"] == "declare_attacker":
        return [hold] if hold is not None else None
    return []
