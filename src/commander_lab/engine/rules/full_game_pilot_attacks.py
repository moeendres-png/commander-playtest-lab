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
# The life one opponent's next attack must leave the seat, and the most creatures kept for that.
_SAFE_LIFE = 5.0
_MAX_GUARDS = 12
# Worth of attack damage in permanent value: per point, plus more the less life is left.
_DAMAGE_WORTH = 0.15
_LIFE_WORTH = 4.0
_THEIR_LOSS = 0.5
_PRESSURE_MARGIN = 1.0
_CANNOT_BLOCK = re.compile(r"(this creature|\{this\}|^) ?(can't|cannot) (attack or )?block\b")
_MULTI_BLOCK = re.compile(r"block (an additional|any number of|up to \w+ additional)")


@dataclass(frozen=True)
class Fighter:
    """What one creature brings to a combat, as far as the table shows it."""

    object_id: str
    damage: float
    strike: float  # damage of one hit; ``damage`` counts double strike twice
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
    """What the seat's creatures do in one attack declaration, by engine object id."""

    turn: object
    # attackers that kill somebody together -> player id of the defender
    targets: dict[str, str] = field(default_factory=dict)
    # creatures that stay home, because one opponent could kill the seat without them
    guards: set[str] = field(default_factory=set)
    # attackers a single blocker could stop, sent together because it can stop only one of them
    pressing: dict[str, str] = field(default_factory=dict)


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
        strike=power,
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
        swing = _swing(player, state)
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


def _swing(player: Mapping[str, Any], state: Mapping[str, Any]) -> list[Fighter]:
    """The creatures a player can attack with on its next turn (tapped ones untap first)."""
    fighters = [
        _fighter(item, state)
        for item in player.get("battlefield") or ()
        if isinstance(item, dict) and is_creature_entry(item) and item.get("phased_out") is not True
    ]
    return [f for f in fighters if f.damage > 0.0 and "defender" not in f.keywords]


def plan_guards(state: Mapping[str, Any]) -> set[str]:
    """The fewest creatures that must stay home so that no single opponent can kill the seat.

    A creature that attacks is tapped on the opponents' turns. The seat keeps blockers back until
    the hardest single swing leaves it more than ``_SAFE_LIFE``, or until another blocker takes
    nothing more off that swing: a creature that saves nothing at home attacks.
    """
    actor_id = str(state.get("actor_id") or "")
    actor = next((p for p in players(state) if str(p.get("player_id")) == actor_id), None)
    life = actor.get("life") if actor is not None else None
    if actor is None or not isinstance(life, int | float) or isinstance(life, bool):
        return set()
    swings = [
        _swing(player, state) for player in players(state) if player is not actor and _alive(player)
    ]
    threshold = float(life) - _SAFE_LIFE
    swings = [swing for swing in swings if sum(f.damage for f in swing) >= threshold]
    if not swings:
        return set()
    home: list[Fighter] = []
    candidates: list[Fighter] = []
    for item in _creatures(actor):
        fighter = _fighter(item, state)
        leaves = _can_attack_now(item, fighter) and "vigilance" not in fighter.keywords
        (candidates if leaves else home).append(fighter)

    def danger(blockers: Sequence[Fighter]) -> float:
        return max(damage_through(swing, blockers) for swing in swings)

    guards: set[str] = set()
    now = danger(home)
    # The least damage given up first: among equal blockers the weakest attacker stays home.
    candidates.sort(key=lambda f: (f.damage, -f.toughness, f.object_id))
    while candidates and now >= threshold and len(guards) < _MAX_GUARDS:
        options = [(danger([*home, fighter]), index) for index, fighter in enumerate(candidates)]
        least, index = min(options)
        if least >= now:
            break
        fighter = candidates.pop(index)
        home.append(fighter)
        guards.add(fighter.object_id)
        now = least
    return guards


def _beats(first: Fighter, second: Fighter) -> bool:
    """Whether the first creature kills the second in a fight of the two."""
    if first.damage <= 0.0 or "indestructible" in second.keywords:
        return False
    if (
        second.keywords & {"first strike", "double strike"}
        and not first.keywords & {"first strike", "double strike"}
        and (second.strike >= first.toughness or "deathtouch" in second.keywords)
        and "indestructible" not in first.keywords
    ):
        return False  # it is dead before it strikes
    return "deathtouch" in first.keywords or first.strike >= second.toughness


def attack_worth(attackers: Sequence[Fighter], blockers: Sequence[Fighter], life: float) -> float:
    """What this attack is worth when the defender makes the blocks that pay for it.

    Damage counts by how much of the remaining life it takes; the creatures that die count by
    their value, the defender's at half, because two other players gain from that loss as well.
    Each blocker takes one attacker, the exchange best for the defender first.
    """
    exchanges = []
    for a, attacker in enumerate(attackers):
        for b, blocker in enumerate(blockers):
            if attacker.blocked_by(blocker):
                gain = (attacker.value if _beats(blocker, attacker) else 0.0) - (
                    blocker.value if _beats(attacker, blocker) else 0.0
                )
                if gain > 0.0:
                    exchanges.append((-gain, a, b))
    blocked: dict[int, int] = {}
    busy: dict[int, int] = {}
    for _gain, a, b in sorted(exchanges):
        if a not in blocked and busy.get(b, 0) < blockers[b].blocks:
            blocked[a] = b
            busy[b] = busy.get(b, 0) + 1
    worth = 0.0
    per_damage = _DAMAGE_WORTH + _LIFE_WORTH / max(1.0, life)
    for a, attacker in enumerate(attackers):
        if a not in blocked:
            worth += attacker.damage * per_damage
            continue
        blocker = blockers[blocked[a]]
        if "trample" in attacker.keywords:
            worth += max(0.0, attacker.damage - blocker.toughness) * per_damage
        if _beats(blocker, attacker):
            worth -= attacker.value
        if _beats(attacker, blocker):
            worth += blocker.value * _THEIR_LOSS
    return worth


def plan_pressure(state: Mapping[str, Any], busy: set[str]) -> dict[str, str]:
    """The attackers that would each lose to a blocker, where sending them together pays.

    ``busy`` are the creatures the plan already uses or keeps home. The attackers no blocker
    stops attack anyway; they are part of the picture because a blocker that takes one of them
    is not there for the others.
    """
    actor_id = str(state.get("actor_id") or "")
    actor = next((p for p in players(state) if str(p.get("player_id")) == actor_id), None)
    if actor is None:
        return {}
    army = [
        fighter
        for item in _creatures(actor)
        if _can_attack_now(item, fighter := _fighter(item, state)) and fighter.object_id not in busy
    ]
    best: tuple[float, str, list[Fighter]] | None = None
    for player in players(state):
        life = player.get("life")
        if player is actor or not _alive(player) or not isinstance(life, int | float):
            continue
        blockers = [_fighter(item, state) for item in _creatures(player)]
        loses = [
            fighter
            for fighter in army
            if any(
                fighter.blocked_by(b) and _beats(b, fighter) and not _beats(fighter, b)
                for b in blockers
            )
        ]
        if not loses:
            continue
        ids = {fighter.object_id for fighter in loses}
        safe = [fighter for fighter in army if fighter.object_id not in ids]
        base = attack_worth(safe, blockers, float(life))
        # The least valuable first: the loss the defender picks is the largest one on offer.
        loses.sort(key=lambda f: (f.value, f.object_id))
        for count in range(1, len(loses) + 1):
            gain = attack_worth([*safe, *loses[:count]], blockers, float(life)) - base
            if gain > _PRESSURE_MARGIN and (best is None or gain > best[0]):
                best = (gain, str(player.get("player_id") or ""), loses[:count])
    if best is None:
        return {}
    return {fighter.object_id: best[1] for fighter in best[2]}


def plan_attack(state: Mapping[str, Any]) -> AttackPlan:
    """The kills of this declaration and the creatures that must not take part in anything else."""
    plan = plan_kills(state)
    plan.guards = plan_guards(state) - set(plan.targets)
    plan.pressing = plan_pressure(state, plan.guards | set(plan.targets))
    return plan
