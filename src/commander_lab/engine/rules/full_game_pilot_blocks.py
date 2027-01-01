"""Blocks that keep the pilot alive: the damage of the whole declaration (#989 phase 3).

``block_score`` judges one blocker against one attacker. A chump block is worth it there only
when that single attacker is lethal or leaves five life, so a table where five attackers of 4 to
9 power face a pilot at 30 life gets no block at all, and the pilot is dead after combat. In 24
recorded real games 18 declarations left the pilot facing lethal damage; in 7 of them another
assignment of the same blockers would have survived.

The engine asks one blocker at a time, so the declaration is only known as it is asked: the
attackers each blocker may block, and what the earlier blockers of the same round took. This
module keeps that round and says, for a blocker asked while the damage still unblocked is lethal,
how much each of its options takes off the table.

Two judgments bound that urgency (#2052, counted on the 48 finished #1524 audit games: 874
declarations, 1,949 chosen blocks, 163 of them chump blocks the decision report calls needless).
A chump block is not spent in a declaration no assignment of the seat's blockers can save - an
upper bound on the damage still removable says the seat dies either way, so only blocks that
survive or kill keep their ordinary score. And a chump block is not spent by a blocker that a
cheaper creature the engine has not asked yet can replace on the same attacker for the same
damage taken off the table: 60 of the 163 chump blockers were worth 5 or more, 8 of them the
seat's own commander, while a token that would have taken the same hit sat untapped. Such a
decline is allowed only while the blockers asked later can still cover the declaration
without this one - a greedy assignment of them must leave the seat alive - so saving value
never spends coverage the seat needs to survive.

Pure functions of the rules-visible request and state; nothing here decides legality.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from commander_lab.agents.card_knowledge import card_facts, evasion

from .full_game_pilot_entries import dict_entries
from .full_game_pilot_views import (
    _combat_deaths,
    block_score,
    creature_power,
    creature_toughness_left,
    entry_value,
    is_creature_entry,
    permanent_owner,
)

# Commander damage that ends the game for the player that took it.
_COMMANDER_LETHAL = 21.0

# What one unit of damage taken off the table adds to a block's score, and the base that puts an
# urgent block above every judgment of the ordinary rule (whose best, a free kill, is 2.0 + 0.1
# per value point).
_URGENT_BASE = 1.0
_URGENT_PER_DAMAGE = 0.1
_COMMANDER_URGENCY = 5.0
# The ordinary score only breaks ties between blocks that take the same damage off the table.
_TIE_BREAK = 0.01


@dataclass
class BlockRound:
    """What is known of one block declaration while its blockers are asked one by one."""

    turn: object
    damage: dict[str, float] = field(default_factory=dict)
    toughness: dict[str, float] = field(default_factory=dict)
    trample: set[str] = field(default_factory=set)
    indestructible: set[str] = field(default_factory=set)
    unblockable_alone: set[str] = field(default_factory=set)
    commander_lethal: set[str] = field(default_factory=set)
    # blocker id -> {attacker id: damage that block takes off the table}
    prevented: dict[str, dict[str, float]] = field(default_factory=dict)
    # blocker id -> {attacker id: combat damage this blocker deals to that attacker}
    assigned_power: dict[str, dict[str, float]] = field(default_factory=dict)
    # blocker id -> attackers this blocker touches with deathtouch damage
    assigned_deathtouch: dict[str, set[str]] = field(default_factory=dict)
    # blocker id -> attackers this blocker already kills cleanly while surviving
    cleanly_killed: dict[str, set[str]] = field(default_factory=dict)
    # blocker id -> attackers it was offered. Both in the engine's stable asking order: the ids
    # themselves are random per game and must not order anything.
    offers: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # How often the engine has asked for the declaration again, and whose turn it was last.
    reasks: int = 0
    last_place: int = -1
    # The re-ask at which the first blocker ran out of answers of its own.
    joint_from: int | None = None
    # blocker id -> attackers its latest answer blocks, and the single blocks its ladder named.
    answered: dict[str, frozenset[str]] = field(default_factory=dict)
    climbed: dict[str, list[str]] = field(default_factory=dict)
    # blocker id -> the re-ask at which the engine last asked it.
    asked_at: dict[str, int] = field(default_factory=dict)

    def next_single(self, blocker_id: str, attacker_ids: Sequence[str]) -> str | None:
        """The next attacker this blocker tries alone, ``None`` once none is left to try.

        ``attacker_ids`` come best first. Only one that no other blocker holds counts: blockers
        that climb in step would meet on the same attacker each time, and an engine that wants
        exactly one creature there rejects that every time.
        """
        climbed = self.climbed.setdefault(blocker_id, [])
        left = [attacker for attacker in attacker_ids if attacker not in climbed]
        if not left:
            return None
        held = {a for other, on in self.answered.items() if other != blocker_id for a in on}
        chosen = next((attacker for attacker in left if attacker not in held), None)
        if chosen is None:
            # Joining a block that stands would only take it down; the joint list gangs up.
            return None
        climbed.append(chosen)
        return chosen

    def note_ask(self, blocker_id: str, attacker_ids: Sequence[str]) -> None:
        """Count this ask. The engine keeps one order, so going back in it is a new round."""
        self.offers[blocker_id] = tuple(attacker_ids)
        place = list(self.offers).index(blocker_id)
        if place <= self.last_place:
            self.reasks += 1
        self.last_place = place
        self.asked_at[blocker_id] = self.reasks

    def _taken_now(self, blocker_id: str) -> set[str]:
        """Attackers another blocker probably holds: a preference, no statement about the board.

        It answered earlier in this round, or it was left out of the last one because its block
        stands: since #2691 only a block with a cost does, all others are taken back and asked
        again. A block that was just taken off still counts until its creature is asked again.
        """
        return {
            attacker
            for other, on in self.answered.items()
            if other != blocker_id
            and (self.asked_at[other] == self.reasks or self.asked_at[other] < self.reasks - 1)
            for attacker in on
        }

    def joint_block(self, blocker_id: str) -> tuple[bool, str | None]:
        """This blocker's part of a declaration in which the blockers act together.

        Used once the engine has rejected everything a blocker can answer on its own. All
        blockers read the same list, one entry per re-ask: they spread over the attackers, then
        gang up on one attacker, then one creature blocks alone, then each attacker gets one
        creature. Only offered blocks are named and the engine still accepts or rejects each
        declaration. The first value is ``False`` when the list is used up, the second is the
        attacker to block, if any.
        """
        if self.joint_from is None:
            self.joint_from = self.reasks
        step = self.reasks - self.joint_from
        own = self.offers[blocker_id]
        widest = max(len(offer) for offer in self.offers.values())
        if step < widest:
            start = (list(self.offers).index(blocker_id) + step) % len(own)
            taken = self._taken_now(blocker_id)
            turned = own[start:] + own[:start]
            return True, next((a for a in turned if a not in taken), turned[0])
        step -= widest
        attackers = list(dict.fromkeys(a for offer in self.offers.values() for a in offer))
        if step < len(attackers):
            return True, attackers[step] if attackers[step] in own else None
        step -= len(attackers)
        alone = [(blocker, a) for blocker, offer in self.offers.items() for a in offer]
        if step < len(alone):
            return True, alone[step][1] if alone[step][0] == blocker_id else None
        step -= len(alone)
        # Last, one fixed plan with one creature per attacker, held for several re-asks: a block
        # with a cost stands until the engine takes it down (#2691), and only then does its
        # creature follow the plan too.
        if step < len(self.offers) + 1:
            return True, self._one_blocker_each().get(blocker_id)
        return False, None

    def _one_blocker_each(self) -> dict[str, str]:
        """blocker id -> attacker id, for as many different attackers as the offers allow."""
        blocker_of: dict[str, str] = {}

        def place(blocker: str, tried: set[str]) -> bool:
            for attacker in self.offers[blocker]:
                if attacker in tried:
                    continue
                tried.add(attacker)
                if attacker not in blocker_of or place(blocker_of[attacker], tried):
                    blocker_of[attacker] = blocker
                    return True
            return False

        for blocker in self.offers:
            place(blocker, set())
        return {blocker: attacker for attacker, blocker in blocker_of.items()}


def fresh_round(stored: BlockRound | None, turn: object) -> BlockRound:
    """The round of this turn: the stored one, or a new one when the turn moved on."""
    if stored is not None and stored.turn == turn:
        return stored
    return BlockRound(turn=turn)


def _life(state: Mapping[str, object], player_id: str) -> float | None:
    for player in dict_entries(state.get("players")):
        if str(player.get("player_id")) == player_id:
            life = player.get("life")
            if isinstance(life, int | float) and not isinstance(life, bool):
                return float(life)
    return None


def _commander_damage_taken_from(
    state: Mapping[str, object], actor_id: str, name: str, owner_id: str
) -> float:
    """Damage the named commander of ``owner_id`` has dealt to the actor, 0 for anything else."""
    taken = 0.0
    for entry in dict_entries(state.get("commander_status")):
        if str(entry.get("owner_id")) != owner_id or str(entry.get("name") or "") != name:
            continue
        for row in dict_entries(entry.get("commander_damage_to_player")):
            total = row.get("total")
            if (
                str(row.get("player_id")) == actor_id
                and isinstance(total, int | float)
                and not isinstance(total, bool)
            ):
                taken = max(taken, float(total))
    return taken


def note_attackers(
    round_: BlockRound,
    options: Sequence[Mapping[str, object]],
    state: Mapping[str, object],
) -> None:
    """Add the attackers these options name to the round, with the damage each deals."""
    actor_id = str(state.get("actor_id") or "")
    for option in options:
        metadata = option.get("metadata")
        meta = metadata if isinstance(metadata, dict) else {}
        attacker_id = str(meta.get("attacker_id") or "")
        found = permanent_owner(attacker_id, state)
        if not attacker_id or found is None:
            continue
        controller_id, attacker = found
        name = str(attacker.get("name") or "")
        keywords = evasion(card_facts(name), tuple(attacker.get("abilities") or ()))
        power = float(creature_power(attacker))
        damage = power * (2.0 if "double strike" in keywords else 1.0)
        round_.damage[attacker_id] = damage
        round_.toughness[attacker_id] = float(creature_toughness_left(attacker))
        if "trample" in keywords:
            round_.trample.add(attacker_id)
        if "indestructible" in keywords:
            round_.indestructible.add(attacker_id)
        if "menace" in keywords:
            round_.unblockable_alone.add(attacker_id)
        if controller_id != actor_id:
            taken = _commander_damage_taken_from(state, actor_id, name, controller_id)
            if taken > 0.0 and taken + damage >= _COMMANDER_LETHAL:
                round_.commander_lethal.add(attacker_id)


def _remaining(round_: BlockRound, attacker_id: str, *, excluding: str) -> float:
    taken = sum(
        blocks.get(attacker_id, 0.0)
        for blocker_id, blocks in round_.prevented.items()
        if blocker_id != excluding
    )
    return max(0.0, round_.damage.get(attacker_id, 0.0) - taken)


def unblocked_damage(round_: BlockRound, *, excluding: str = "") -> float:
    """The damage still coming if no blocker but the earlier ones of the round blocks."""
    return sum(
        _remaining(round_, attacker_id, excluding=excluding) for attacker_id in round_.damage
    )


def is_pressing(round_: BlockRound, life: float, *, excluding: str = "") -> bool:
    """Whether the damage still unblocked kills the pilot (or a commander hit does)."""
    if unblocked_damage(round_, excluding=excluding) >= life:
        return True
    return any(
        _remaining(round_, attacker_id, excluding=excluding) > 0.0
        for attacker_id in round_.commander_lethal
    )


# A permanent whose text lets one creature block more than a single attacker breaks the
# removable-damage bound below (it could take several hits off the table at once), so its
# presence on the seat's battlefield holds the hopeless judgment back.
_MULTI_BLOCK = re.compile(r"block an additional creature|block any number of creatures")


def _is_chump(option: Mapping[str, object], state: Mapping[str, object]) -> bool:
    _score, facts = block_score(option, state)
    return not facts.get("block_survives") and not facts.get("block_kills")


def _actor(state: Mapping[str, object]) -> Mapping[str, object] | None:
    actor_id = str(state.get("actor_id") or "")
    return next(
        (p for p in dict_entries(state.get("players")) if str(p.get("player_id")) == actor_id),
        None,
    )


def _taken_off(round_: BlockRound, attacker_id: str, remaining: float, toughness: float) -> float:
    """The damage a blocker of this toughness takes off this attacker."""
    return min(remaining, toughness) if attacker_id in round_.trample else remaining


def _max_removable(
    round_: BlockRound,
    blocker_id: str,
    options: Sequence[Mapping[str, object]],
    remaining: Mapping[str, float],
    state: Mapping[str, object],
) -> float | None:
    """An upper bound on the damage this declaration can still take off the table.

    The current blocker's best option, plus for every own creature the engine has not
    asked yet the best single hit it could take - judged generously (each creature
    counted as if it alone faced the table), so the bound never underrates what
    blocking could do.
    None when a permanent on the seat's battlefield lets one creature block several
    attackers: such a creature reaches past the bound, so the bound would not be one.
    """
    actor = _actor(state)
    if actor is None:
        return 0.0
    for item in dict_entries(actor.get("battlefield")):
        facts = card_facts(str(item.get("name") or ""))
        if facts is not None and _MULTI_BLOCK.search((facts.oracle_text or "").casefold()):
            return None
    blocker = permanent_owner(blocker_id, state)
    toughness = float(creature_toughness_left(blocker[1])) if blocker is not None else 0.0
    total = 0.0
    for option in options:
        metadata = option.get("metadata")
        meta = metadata if isinstance(metadata, dict) else {}
        attacker_id = str(meta.get("attacker_id") or "")
        left = remaining.get(attacker_id, 0.0)
        if attacker_id in round_.unblockable_alone or left <= 0.0:
            continue
        total = max(total, _taken_off(round_, attacker_id, left, toughness))
    asked = set(round_.prevented) | {blocker_id}
    for item in dict_entries(actor.get("battlefield")):
        if not is_creature_entry(item) or item.get("tapped") is True:
            continue
        object_id = str(item.get("object_id") or "")
        if not object_id or object_id in asked:
            continue
        own_toughness = float(creature_toughness_left(item))
        total += max(
            (
                _taken_off(round_, attacker_id, left, own_toughness)
                for attacker_id, left in remaining.items()
                if left > 0.0
            ),
            default=0.0,
        )
    return total


def _can_block(item: Mapping[str, object], attacker_card: Mapping[str, object]) -> bool:
    """Whether this creature can block that attacker, by the pilot's own keyword model.

    The model ``attack_score`` uses: a flyer needs flying or reach. A creature whose
    known text says it cannot block never can; an unknown card is judged by its body,
    as everywhere else in the pilot.
    """
    facts = card_facts(str(item.get("name") or ""))
    if facts is not None:
        text = (facts.oracle_text or "").casefold()
        if "can't block" in text or "cannot block" in text:
            return False
    raw_abilities = item.get("abilities")
    abilities = (
        tuple(str(ability) for ability in raw_abilities)
        if isinstance(raw_abilities, (list, tuple))
        else ()
    )
    keywords = evasion(facts, abilities)
    raw_attacker_abilities = attacker_card.get("abilities")
    attacker_abilities = (
        tuple(str(ability) for ability in raw_attacker_abilities)
        if isinstance(raw_attacker_abilities, (list, tuple))
        else ()
    )
    attacker_keywords = evasion(
        card_facts(str(attacker_card.get("name") or "")),
        attacker_abilities,
    )
    return "flying" not in attacker_keywords or bool(keywords & {"flying", "reach"})


def _unasked_creatures(
    round_: BlockRound, blocker_id: str, state: Mapping[str, object]
) -> list[Mapping[str, object]]:
    """Own untapped creatures the engine has not asked yet this round."""
    actor = _actor(state)
    if actor is None:
        return []
    asked = set(round_.prevented) | {blocker_id}
    return [
        item
        for item in dict_entries(actor.get("battlefield"))
        if is_creature_entry(item)
        and item.get("tapped") is not True
        and str(item.get("object_id") or "") not in asked
        and str(item.get("object_id") or "")
    ]


def _future_coverage(
    round_: BlockRound,
    blocker_id: str,
    remaining: Mapping[str, float],
    state: Mapping[str, object],
) -> float:
    """The damage the blockers asked after this one can take off the table without it.

    A greedy assignment: repeatedly spend the creature that takes the most off the
    attacker it can block best. The assignment it builds is one the later blockers
    can actually make, so the total never overstates what is still coverable - the
    decline gate below may trust it.
    """
    left = {attacker_id: damage for attacker_id, damage in remaining.items() if damage > 0.0}
    creatures = _unasked_creatures(round_, blocker_id, state)
    total = 0.0
    while creatures and left:
        best: tuple[float, int, str] | None = None
        for index, item in enumerate(creatures):
            toughness = float(creature_toughness_left(item))
            for attacker_id, damage in left.items():
                if attacker_id in round_.unblockable_alone:
                    continue
                attacker = permanent_owner(attacker_id, state)
                if attacker is None or not _can_block(item, attacker[1]):
                    continue
                removal = _taken_off(round_, attacker_id, damage, toughness)
                if removal > 0.0 and (best is None or removal > best[0]):
                    best = (removal, index, attacker_id)
        if best is None:
            break
        removal, index, attacker_id = best
        total += removal
        left[attacker_id] -= removal
        if left[attacker_id] <= 0.0:
            del left[attacker_id]
        creatures.pop(index)
    return total


def _cheaper_substitute(
    round_: BlockRound,
    blocker_id: str,
    blocker_card: Mapping[str, object] | None,
    attacker_id: str,
    taken: float,
    state: Mapping[str, object],
) -> bool:
    """Whether an unasked cheaper creature can take this blocker's chump block instead.

    The substitute is an own untapped creature the engine has not asked yet this round,
    worth less than this blocker, that can block the same attacker and takes at least
    as much damage off it.
    """
    if blocker_card is None:
        return False
    attacker = permanent_owner(attacker_id, state)
    if attacker is None:
        return False
    blocker_value = entry_value(blocker_card, state)
    remaining = _remaining(round_, attacker_id, excluding=blocker_id)
    for item in _unasked_creatures(round_, blocker_id, state):
        if entry_value(item, state) >= blocker_value:
            continue
        if not _can_block(item, attacker[1]):
            continue
        removal = _taken_off(round_, attacker_id, remaining, float(creature_toughness_left(item)))
        if removal >= taken:
            return True
    return False


def urgent_scores(
    round_: BlockRound,
    blocker_id: str,
    options: Sequence[Mapping[str, object]],
    ordinary: Sequence[float],
    state: Mapping[str, object],
    chump: Sequence[bool] | None = None,
) -> list[float] | None:
    """Scores for this blocker's options when the declaration must take damage off the table.

    None while the damage still unblocked is survivable (the ordinary rule decides). Otherwise
    one score per option: the damage the block takes off the table (a trampler only loses the
    blocker's toughness), best first, with the ordinary score as the tie-break. An option on an
    attacker that is already blocked enough, or that cannot be blocked by one creature (menace),
    takes nothing off the table and is capped at the ordinary "do not block".

    Two bounds on that urgency (#2052). When even the most generous count of the damage this
    declaration can still take off the table leaves the pilot dead, no chump block is spent:
    the scores fall back to the ordinary ones with every chump capped at "do not block", so a
    block that survives or kills is still made. And a chump block that a cheaper unasked
    creature can take over on the same attacker is capped the same way - the hit lands on the
    creature it costs least to lose. A decline is allowed only while the blockers asked
    later can still take enough off the table without this one: survival is judged
    first, value second, at every blocker of the round.
    """
    actor_id = str(state.get("actor_id") or "")
    life = _life(state, actor_id)
    if life is None or not is_pressing(round_, life, excluding=blocker_id):
        return None
    blocker = permanent_owner(blocker_id, state)
    toughness = float(creature_toughness_left(blocker[1])) if blocker is not None else 0.0
    if chump is None:
        chump = [_is_chump(option, state) for option in options]
    remaining = {
        attacker_id: _remaining(round_, attacker_id, excluding=blocker_id)
        for attacker_id in round_.damage
    }
    if sum(remaining.values()) >= life:
        removable = _max_removable(round_, blocker_id, options, remaining, state)
        if removable is not None and sum(remaining.values()) - removable >= life:
            return [
                min(base, 0.0) if is_chump else base
                for base, is_chump in zip(ordinary, chump, strict=True)
            ]
    # A chump block may be declined onto a cheaper substitute only while the seat
    # survives without this blocker: the blockers asked later must still be able to
    # take enough off the table on their own. The gate is re-judged at every blocker,
    # so a decline can never spend coverage the declaration still needs.
    declines_allowed = (
        sum(remaining.values()) - _future_coverage(round_, blocker_id, remaining, state) < life
    )
    scores: list[float] = []
    for option, base, is_chump in zip(options, ordinary, chump, strict=True):
        metadata = option.get("metadata")
        meta = metadata if isinstance(metadata, dict) else {}
        attacker_id = str(meta.get("attacker_id") or "")
        left = remaining.get(attacker_id, 0.0)
        if attacker_id in round_.unblockable_alone or left <= 0.0:
            scores.append(min(base, 0.0))
            continue
        taken = _taken_off(round_, attacker_id, left, toughness)
        if taken <= 0.0:
            scores.append(min(base, 0.0))
            continue
        if (
            is_chump
            and declines_allowed
            and _cheaper_substitute(
                round_,
                blocker_id,
                blocker[1] if blocker is not None else None,
                attacker_id,
                taken,
                state,
            )
        ):
            scores.append(min(base, 0.0))
            continue
        score = _URGENT_BASE + taken * _URGENT_PER_DAMAGE
        if attacker_id in round_.commander_lethal:
            score += _COMMANDER_URGENCY
        scores.append(score + _TIE_BREAK * max(-1.0, min(3.0, base)))
    return scores


def _already_killed(round_: BlockRound, attacker_id: str, *, excluding: str) -> tuple[bool, bool]:
    """(killed, cleanly_killed) by blockers recorded earlier in this round, excluding ``excluding``."""
    if attacker_id in round_.indestructible or attacker_id not in round_.toughness:
        return False, False
    toughness = round_.toughness[attacker_id]
    if toughness <= 0.0:
        return False, False
    cleanly = any(
        attacker_id in killed
        for other, killed in round_.cleanly_killed.items()
        if other != excluding
    )
    if cleanly:
        return True, True
    if any(
        attacker_id in touched
        for other, touched in round_.assigned_deathtouch.items()
        if other != excluding
    ):
        return True, False
    assigned = sum(
        powers.get(attacker_id, 0.0)
        for other, powers in round_.assigned_power.items()
        if other != excluding
    )
    return assigned >= toughness, False


def settled_scores(
    round_: BlockRound,
    blocker_id: str,
    options: Sequence[Mapping[str, object]],
    ordinary: Sequence[float],
    chump: Sequence[bool],
    survives: Sequence[bool] | None = None,
) -> list[float]:
    """Ordinary scores, capping redundant blocks onto an attacker already covered or killed.

    Each blocker is judged alone, so two creatures sent to chump the same lethal-looking attacker
    both die for one attacker's damage, and multiple blockers piled onto a small attacker already
    cleanly killed by an earlier blocker waste blockers for zero extra gain. When an earlier
    blocker dies trading with the attacker, a surviving blocker is still allowed to join if its
    ordinary score calls for it, while another dying blocker is capped.
    """
    scores: list[float] = []
    for index, (option, base, is_chump) in enumerate(zip(options, ordinary, chump, strict=True)):
        metadata = option.get("metadata")
        meta = metadata if isinstance(metadata, dict) else {}
        attacker_id = str(meta.get("attacker_id") or "")
        covered = (
            attacker_id in round_.damage
            and _remaining(round_, attacker_id, excluding=blocker_id) <= 0.0
        )
        settled = covered and is_chump
        if covered and not settled and attacker_id not in round_.unblockable_alone:
            killed, cleanly_killed = _already_killed(round_, attacker_id, excluding=blocker_id)
            if cleanly_killed or (killed and survives is not None and not survives[index]):
                settled = True
        scores.append(min(base, 0.0) if settled else base)
    return scores


def record_blocks(
    round_: BlockRound,
    blocker_id: str,
    picked: Sequence[Mapping[str, object]],
    state: Mapping[str, object],
) -> None:
    """Remember what this blocker's answer takes off the table, replacing an earlier answer."""
    blocker = permanent_owner(blocker_id, state)
    blocker_item = blocker[1] if blocker is not None else None
    toughness = float(creature_toughness_left(blocker_item)) if blocker_item is not None else 0.0
    blocker_power = float(creature_power(blocker_item)) if blocker_item is not None else 0.0
    blocker_keywords = (
        evasion(
            card_facts(str(blocker_item.get("name") or "")),
            tuple(blocker_item.get("abilities") or ()),
        )
        if blocker_item is not None
        else set()
    )
    blocker_damage = blocker_power * (2.0 if "double strike" in blocker_keywords else 1.0)
    taken: dict[str, float] = {}
    power_by_attacker: dict[str, float] = {}
    deathtouch_on: set[str] = set()
    clean_kills: set[str] = set()
    blocked: set[str] = set()
    for option in picked:
        metadata = option.get("metadata")
        meta = metadata if isinstance(metadata, dict) else {}
        attacker_id = str(meta.get("attacker_id") or "")
        blocked.add(attacker_id)
        damage = round_.damage.get(attacker_id)
        if damage is None:
            continue
        taken[attacker_id] = min(damage, toughness) if attacker_id in round_.trample else damage
        attacker_found = permanent_owner(attacker_id, state)
        if blocker_item is not None and attacker_found is not None:
            attacker_item = attacker_found[1]
            attacker_keywords = evasion(
                card_facts(str(attacker_item.get("name") or "")),
                tuple(attacker_item.get("abilities") or ()),
            )
            attacker_dies, blocker_dies = _combat_deaths(
                attacker_item, attacker_keywords, blocker_item, blocker_keywords
            )
            if attacker_dies and not blocker_dies:
                clean_kills.add(attacker_id)
            attacker_first = bool(attacker_keywords & {"first strike", "double strike"})
            blocker_first = bool(blocker_keywords & {"first strike", "double strike"})
            killed_before_striking = (
                attacker_first
                and not blocker_first
                and blocker_dies
                and "indestructible" not in blocker_keywords
            )
            if blocker_damage > 0.0 and not killed_before_striking:
                power_by_attacker[attacker_id] = blocker_damage
                if "deathtouch" in blocker_keywords:
                    deathtouch_on.add(attacker_id)
    round_.prevented[blocker_id] = taken
    round_.assigned_power[blocker_id] = power_by_attacker
    round_.assigned_deathtouch[blocker_id] = deathtouch_on
    round_.cleanly_killed[blocker_id] = clean_kills
    round_.answered[blocker_id] = frozenset(blocked)
