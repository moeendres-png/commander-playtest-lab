"""Attacks judged together: which attackers kill a player although each alone would stay home.

``attack_score`` judges one attacker against all untapped creatures of a defender. That is right
for a lone attacker, but a blocker blocks once: in recorded real games a seat held twelve
attackers back from a player at 2 life because one of three untapped creatures was bigger than
each of them (#2487). The engine asks for one attacker at a time, so the plan for the whole
declaration is made at the first ask and followed at the later ones.

Everything here is judgment from the seat's own view of the table (power, toughness, life, tapped
state). It never says what is legal: the engine offers the attacks, and a planned attack that is
not on offer is simply not made.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import permutations
from typing import Any

from commander_lab.agents.card_knowledge import card_facts, evasion

from .full_game_pilot_views import (
    _alive,
    creature_power,
    creature_toughness_left,
    entry_value,
    is_creature_entry,
    player_threat,
    players,
)

# More defenders than this in reach of one attack are not told apart by trying every order.
_MAX_ORDERED_KILLS = 4
# Up to this many attackers each one is also checked on its own for staying home.
_MAX_SINGLE_CHECKS = 16
_CANNOT_BLOCK = re.compile(r"(this creature|\{this\}|^) ?(can't|cannot) (attack or )?block\b")
_MULTI_BLOCK = re.compile(r"block (an additional|any number of|up to \w+ additional)")


@dataclass(frozen=True)
class Fighter:
    """What one creature brings to a combat, as far as the table shows it."""

    object_id: str
    damage: float
    toughness: float
    value: float
    keywords: frozenset[str]
    blocks: int  # attackers it can block in one combat

    def blocked_by(self, blocker: Fighter) -> bool:
        if "unblockable" in self.keywords or blocker.blocks == 0:
            return False
        return "flying" not in self.keywords or bool(blocker.keywords & {"flying", "reach"})


@dataclass
class AttackPlan:
    """The attackers that kill somebody together: object id -> player id of the defender."""

    turn: object
    targets: dict[str, str] = field(default_factory=dict)


def _fighter(item: Mapping[str, Any], state: Mapping[str, Any]) -> Fighter:
    facts = card_facts(str(item.get("name") or ""))
    abilities = tuple(str(text) for text in item.get("abilities") or ())
    keywords = frozenset(evasion(facts, abilities))
    text = " ".join((facts.oracle_text if facts else "", *abilities)).casefold()
    multi = _MULTI_BLOCK.search(text)
    blocks = 0 if _CANNOT_BLOCK.search(text) else 1
    if multi is not None:
        blocks = 99 if multi.group(1) == "any number of" else 2
    power = float(creature_power(item))
    return Fighter(
        object_id=str(item.get("object_id") or ""),
        damage=power * (2.0 if "double strike" in keywords else 1.0),
        toughness=float(creature_toughness_left(item)),
        value=entry_value(item, state),
        keywords=keywords,
        blocks=blocks,
    )


def _creatures(player: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [
        item
        for item in player.get("battlefield") or ()
        if isinstance(item, dict)
        and is_creature_entry(item)
        and item.get("tapped") is not True
        and item.get("phased_out") is not True
    ]


def _can_attack_now(item: Mapping[str, Any], fighter: Fighter) -> bool:
    if fighter.damage <= 0.0 or "defender" in fighter.keywords:
        return False
    if item.get("summoning_sick") is not True:
        return True
    facts = card_facts(str(item.get("name") or ""))
    words = {word.casefold() for word in (facts.keywords if facts else ())}
    return "haste" in words or any(
        str(text).casefold().startswith("haste") for text in item.get("abilities") or ()
    )


def damage_through(attackers: Sequence[Fighter], blockers: Sequence[Fighter]) -> float:
    """The damage left after the defender's best blocks against exactly these attackers.

    Every blocker takes the hits that hurt most: the attackers are matched to blockers from the
    largest hit down, moving earlier matches where that frees a blocker (the set of attackers that
    can be blocked together is a matroid, so this order prevents the most damage). A trampler
    that is blocked still deals what exceeds the largest toughness among its possible blockers. A
    creature with menace counts as blockable by one creature, which only overrates the defence,
    unless there is no second creature at all.
    """
    slots = [blocker for blocker in blockers for _ in range(min(blocker.blocks, len(attackers)))]
    owner: dict[int, int] = {}

    def prevented(attacker: Fighter) -> float:
        able = [blocker for blocker in blockers if attacker.blocked_by(blocker)]
        if not able or ("menace" in attacker.keywords and len(able) < 2):
            return 0.0
        if "trample" in attacker.keywords:
            return min(attacker.damage, max(blocker.toughness for blocker in able))
        return attacker.damage

    order = sorted(range(len(attackers)), key=lambda i: (-prevented(attackers[i]), i))

    def match(index: int, seen: set[int]) -> bool:
        for slot, blocker in enumerate(slots):
            if slot in seen or not attackers[index].blocked_by(blocker):
                continue
            seen.add(slot)
            if slot not in owner or match(owner[slot], seen):
                owner[slot] = index
                return True
        return False

    total = sum(attacker.damage for attacker in attackers)
    for index in order:
        amount = prevented(attackers[index])
        if amount > 0.0 and match(index, set()):
            total -= amount
    return total


def _smallest_kill(
    attackers: Sequence[Fighter], blockers: Sequence[Fighter], life: float
) -> list[Fighter] | None:
    """The attackers needed to kill through the best blocks, the most valuable left out first."""
    # Lifelink on a blocker gains its life in the same damage step.
    needed = life + sum(b.damage for b in blockers if "lifelink" in b.keywords)
    if sum(attacker.damage for attacker in attackers) < needed:
        return None
    if damage_through(attackers, blockers) < needed:
        return None
    ranked = sorted(attackers, key=lambda f: (-f.value, f.object_id))
    # Fewer attackers never deal more, so how many of the most valuable can stay home is found by
    # halving; a token board of a hundred creatures costs a handful of matchings.
    low, high = 0, len(ranked)
    while low < high:
        middle = (low + high + 1) // 2
        if damage_through(ranked[middle:], blockers) >= needed:
            low = middle
        else:
            high = middle - 1
    chosen = ranked[low:]
    if len(chosen) <= _MAX_SINGLE_CHECKS:
        for fighter in list(chosen):
            rest = [other for other in chosen if other is not fighter]
            if damage_through(rest, blockers) >= needed:
                chosen = rest
    return chosen


def _survives_the_swing_back(
    state: Mapping[str, Any],
    actor: Mapping[str, Any],
    dead: Sequence[str],
    committed: Sequence[Fighter],
) -> bool:
    """Whether no single remaining opponent can kill the seat after this attack.

    True as well when the seat could be killed even with everybody at home: then the attack costs
    nothing that was safe.
    """
    life = actor.get("life")
    if not isinstance(life, int | float) or isinstance(life, bool):
        return True
    home = [_fighter(item, state) for item in _creatures(actor)]
    gone = {fighter.object_id for fighter in committed if "vigilance" not in fighter.keywords}
    left = [fighter for fighter in home if fighter.object_id not in gone]
    for player in players(state):
        player_id = str(player.get("player_id") or "")
        if player is actor or player_id in dead or not _alive(player):
            continue
        swing = [
            _fighter(item, state)
            for item in player.get("battlefield") or ()
            if isinstance(item, dict) and is_creature_entry(item)
        ]
        swing = [f for f in swing if f.damage > 0.0 and "defender" not in f.keywords]
        if damage_through(swing, left) >= life > damage_through(swing, home):
            return False
    return True


def plan_kills(state: Mapping[str, Any]) -> AttackPlan:
    """Which of the seat's creatures attack whom so that a player dies through the best blocks.

    With several players in reach the order that kills the most wins, then the larger threat.
    An attack that would leave the seat dead to one remaining opponent is not planned.
    """
    plan = AttackPlan(turn=state.get("turn_number"))
    actor_id = str(state.get("actor_id") or "")
    actor = next((p for p in players(state) if str(p.get("player_id")) == actor_id), None)
    if actor is None:
        return plan
    army = [
        fighter
        for item in _creatures(actor)
        if _can_attack_now(item, fighter := _fighter(item, state))
    ]
    reachable: list[tuple[str, float, list[Fighter], float]] = []
    opponents = 0
    for player in players(state):
        life = player.get("life")
        if player is actor or not _alive(player):
            continue
        opponents += 1
        if not isinstance(life, int | float) or isinstance(life, bool):
            continue
        blockers = [_fighter(item, state) for item in _creatures(player)]
        if _smallest_kill(army, blockers, float(life)) is not None:
            reachable.append(
                (
                    str(player.get("player_id") or ""),
                    float(life),
                    blockers,
                    player_threat(player, state),
                )
            )
    reachable.sort(key=lambda row: (-row[3], row[0]))
    best: tuple[tuple[int, float], dict[str, str]] | None = None
    for order in permutations(reachable[:_MAX_ORDERED_KILLS]):
        free = list(army)
        targets: dict[str, str] = {}
        committed: list[Fighter] = []
        dead: list[str] = []
        threat = 0.0
        for player_id, life, blockers, danger in order:
            chosen = _smallest_kill(free, blockers, life)
            if chosen is None:
                continue
            if len(dead) + 1 < opponents and not _survives_the_swing_back(
                state, actor, [*dead, player_id], [*committed, *chosen]
            ):
                continue
            dead.append(player_id)
            committed += chosen
            threat += danger
            targets.update({fighter.object_id: player_id for fighter in chosen})
            free = [fighter for fighter in free if fighter not in chosen]
        if dead and len(dead) == opponents:
            # The attack that ends the game holds nothing back for a surprise blocker.
            targets.update({fighter.object_id: dead[-1] for fighter in free})
        key = (len(dead), threat)
        if dead and (best is None or key > best[0]):
            best = (key, targets)
    if best is not None:
        plan.targets = best[1]
    return plan
