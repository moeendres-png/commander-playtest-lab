"""Mana payments that stay completable: a colour-aware look at the payment still ahead (#989 phase 5).

The pilot pays one engine prompt at a time. Its source order knows colours (scarcest first), but
the check that feeds pooled mana into a costed ability (a filter land, a signet) only counts
mana, not colours. A Mountain tapped for {R} and spent on the {1} of a {1}{W} cost leaves the
Rugged Prairie unable to pay its own {R/W}, and the payment is cancelled: in 24 recorded real
games 136 of 2,948 payments ended in "Cancel mana payment".

This module answers one question about an offer: after which of the offered options can the
rest of the cost still be paid? It reads only what the engine shows (the unpaid cost, the pool
and the text of each mana ability) and makes no legality claim; the engine still accepts or
refuses whatever is chosen. Anything it cannot read (a cost it does not know, a count that
depends on counters) makes it answer None, and the caller keeps its existing choice. Where it
cannot be sure it is optimistic, so a dead end it reports is a dead end.

#2053 widened two readings, both measured on the #1524 audit games (29,315 payment offers, of
which the model could not judge 8,149): a cost that taps another creature (1,736 offers) is
read with that creature as an untracked resource -- the affordability guard, which counts the
creatures actually standing, still refuses the pick when there is none to tap -- and "any
color that a land an opponent controls could produce" (6,468 offers) is read as any colour,
the same optimism as the commander's-colour-identity wording. Both readings can only widen
the completing set, so a reported dead end stays a dead end.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

_TYPES = "wubrgc"
_TYPE_INDEX = {kind: idx for idx, kind in enumerate(_TYPES)}
_SYMBOL = re.compile(r"\{([^}]*)\}")
_POOL_TYPES = {
    "white": "w",
    "blue": "u",
    "black": "b",
    "red": "r",
    "green": "g",
    "colorless": "c",
}
_COUNT_WORDS = {"one": 1, "two": 2, "three": 3}
_NODE_CAP = 20000

_FIXED_MANA = re.compile(r"add ((?:\{[wubrgc]\})+)", re.IGNORECASE)
_ANY_COLOR = re.compile(
    r"add (one|two|three) mana of any (?:one )?colou?r"
    r"(?: in your commander's colou?r identity"
    r"| that a land an opponent controls could produce)?",
    re.IGNORECASE,
)
_COMBINATION = re.compile(
    r"add (one|two|three) mana in any combination of (?P<kinds>(?:\{[wubrgc]\}[, ]*(?:and/or )?)+)",
    re.IGNORECASE,
)
_SACRIFICE_COST = re.compile(r"sacrifice this \w+", re.IGNORECASE)
_LIFE_COST = re.compile(r"pay \d+ life", re.IGNORECASE)
# "Tap an untapped creature you control" beside the source's own {T} (Jaspera Sentinel,
# Springleaf Drum): the tapped creature is a resource this model does not track (#2053).
_TAP_CREATURE_COST = re.compile(
    r"tap (?:an?|one|two|three|\d+) untapped creatures? you control", re.IGNORECASE
)

Pip = frozenset[str]
# generic mana still owed, the coloured and hybrid pips still owed, mana in the pool by type
# (indexed like _TYPES), and the sources already used
_State = tuple[int, tuple[Pip, ...], tuple[int, ...], frozenset[str]]


@dataclass(frozen=True)
class Ability:
    """One offered mana ability: what activating it costs and what it adds to the pool."""

    source: str
    generic: int
    pips: tuple[Pip, ...]
    slots: tuple[Pip, ...]


class _Capped(Exception):
    """The search outgrew its budget; the offer cannot be judged."""


def _cost_symbol(symbol: str) -> tuple[int, Pip | None] | None:
    """(generic mana, pip) a cost symbol stands for; (0, None) for a free one; None if unknown."""
    text = symbol.casefold()
    if text.isdigit():
        return int(text), None
    parts = text.split("/")
    if "p" in parts:
        return 0, None
    if all(len(part) == 1 and part in _TYPES for part in parts):
        return 0, frozenset(parts)
    return None


def colour_letter(label: str) -> str | None:
    """The mana letter ("wubrgc") a colour name or symbol stands for: "Red", "{R}" or "R"."""
    text = label.strip().strip("{}").casefold()
    if text in _TYPES and len(text) == 1:
        return text
    return _POOL_TYPES.get(text)


def parse_unpaid(unpaid_mana: str) -> tuple[int, tuple[Pip, ...]] | None:
    """The generic amount and pips of an unpaid cost, or None for X, snow, energy and the like."""
    generic = 0
    pips: list[Pip] = []
    for symbol in _SYMBOL.findall(unpaid_mana):
        read = _cost_symbol(symbol)
        if read is None:
            return None
        generic += read[0]
        if read[1] is not None:
            pips.append(read[1])
    return generic, tuple(sorted(pips, key=sorted))


def _slots_of(effect: str) -> tuple[Pip, ...] | None:
    sentence = re.split(r"\.\s|\.$", effect, maxsplit=1)[0].strip()
    fixed = _FIXED_MANA.fullmatch(sentence)
    if fixed is not None:
        return tuple(frozenset(symbol.casefold()) for symbol in _SYMBOL.findall(fixed.group(1)))
    anycolor = _ANY_COLOR.fullmatch(sentence)
    if anycolor is not None:
        return (frozenset("wubrg"),) * _COUNT_WORDS[anycolor.group(1).casefold()]
    combination = _COMBINATION.fullmatch(sentence)
    if combination is not None:
        kinds = frozenset(symbol.casefold() for symbol in _SYMBOL.findall(combination["kinds"]))
        return (kinds,) * _COUNT_WORDS[combination.group(1).casefold()]
    return None


def native_mana_slots(option: Mapping[str, object]) -> tuple[Pip, ...] | None:
    """Validate the engine's atomic unrestricted board-colour production hint."""
    metadata = option.get("metadata")
    if not isinstance(metadata, dict):
        return None
    hint = metadata.get("mana_production")
    if not isinstance(hint, dict) or hint.get("scope") != "unrestricted_board_colors":
        return None
    amount = hint.get("amount")
    colors = hint.get("colors")
    if type(amount) is not int or amount != 1 or not isinstance(colors, list) or not colors:
        return None
    if any(
        not isinstance(color, str) or color not in {"W", "U", "B", "R", "G"} for color in colors
    ):
        return None
    if len(set(colors)) != len(colors):
        return None
    return (frozenset(color.casefold() for color in colors),)


def parse_ability(option: Mapping[str, object]) -> Ability | None:
    """Read a mana ability from the engine's own text; None when any part is not understood."""
    label = str(option.get("label") or "")
    text = label.partition(" — ")[2] or label
    cost_text, colon, effect = text.partition(": ")
    if not colon:
        return None
    generic = 0
    pips: list[Pip] = []
    consumes_source = False
    for token in (part.strip() for part in cost_text.split(", ")):
        if token.casefold() == "{t}" or _SACRIFICE_COST.fullmatch(token):
            consumes_source = True
        elif _LIFE_COST.fullmatch(token):
            continue
        elif _TAP_CREATURE_COST.fullmatch(token):
            # Read optimistically: the model does not track the other creature, so the
            # ability counts like any other source-consuming one. An ability whose ONLY
            # cost is tapping creatures still falls to the consumes_source gate below --
            # nothing would bound how often it could be used.
            continue
        elif token.startswith("{") and token.endswith("}") and _SYMBOL.fullmatch(token):
            read = _cost_symbol(token[1:-1])
            if read is None:
                return None
            generic += read[0]
            if read[1] is not None:
                pips.append(read[1])
        else:
            return None
    slots = native_mana_slots(option) or _slots_of(effect)
    if not consumes_source or slots is None:
        return None
    metadata = option.get("metadata")
    meta = metadata if isinstance(metadata, dict) else {}
    # Without the engine's source id every offer counts as its own source: that errs towards
    # more mana, never towards a false dead end.
    source = str(meta.get("source_object_id") or option.get("option_id") or label)
    return Ability(source, generic, tuple(pips), slots)


def _remove_one(pips: tuple[Pip, ...], pip: Pip) -> tuple[Pip, ...]:
    items = list(pips)
    items.remove(pip)
    return tuple(items)


def _spend(generic: int, pips: tuple[Pip, ...], kind: str) -> tuple[int, tuple[Pip, ...]] | None:
    """What one mana of ``kind`` pays: a pip it fits (the least flexible), else generic."""
    fits = [pip for pip in set(pips) if kind in pip]
    if fits:
        best = min(fits, key=lambda pip: (len(pip), sorted(pip)))
        return generic, _remove_one(pips, best)
    if generic > 0:
        return generic - 1, pips
    return None


def _take(pool: tuple[int, ...], kind: str) -> tuple[int, ...]:
    index = _TYPES.index(kind)
    return (*pool[:index], pool[index] - 1, *pool[index + 1 :])


def _give(pool: tuple[int, ...], kinds: Sequence[str]) -> tuple[int, ...]:
    counts = list(pool)
    for kind in kinds:
        counts[_TYPES.index(kind)] += 1
    return tuple(counts)


def _pay_cost(
    ability: Ability, pool: tuple[int, ...], wanted: frozenset[str]
) -> list[tuple[int, ...]]:
    """Pools left after paying an ability's cost from the pool (several when a pip has a choice)."""
    pools = [pool]
    for pip in ability.pips:
        pools = [
            _take(current, kind)
            for current in pools
            for kind in sorted(pip)
            if current[_TYPES.index(kind)] > 0
        ]
        if not pools:
            return []
    result: list[tuple[int, ...]] = []
    for current in pools:
        left = current
        for _ in range(ability.generic):
            owned = [kind for kind in _TYPES if left[_TYPES.index(kind)] > 0]
            if not owned:
                break
            # generic mana is paid with whatever the rest of the cost needs least
            kind = min(owned, key=lambda item: (item in wanted, -left[_TYPES.index(item)], item))
            left = _take(left, kind)
        else:
            result.append(left)
    return result


def _produced(ability: Ability, useful: frozenset[str]) -> list[tuple[str, ...]]:
    """What an ability can add, one tuple per distinct outcome that could matter."""
    outcomes: set[tuple[str, ...]] = {()}
    for slot in ability.slots:
        kinds = sorted(slot & useful) or [min(slot)]
        outcomes = {tuple(sorted((*done, kind))) for done in outcomes for kind in kinds}
    return sorted(outcomes)


def _activate(state: _State, ability: Ability, useful: frozenset[str]) -> list[_State]:
    generic, pips, pool, used = state
    if ability.source in used:
        return []
    wanted = frozenset().union(*pips) if pips else frozenset()
    states: list[_State] = []
    for paid in _pay_cost(ability, pool, wanted):
        for produced in _produced(ability, useful):
            states.append((generic, pips, _give(paid, produced), used | {ability.source}))
    return states


def _pip_sort_key(pip: Pip) -> tuple[int, list[str]]:
    return len(pip), sorted(pip)


def _pay_cost_compiled(
    ab_generic: int,
    ab_pips: tuple[tuple[int, ...], ...],
    pool: tuple[int, ...],
    wanted_mask: int,
) -> list[tuple[int, ...]]:
    pools = [pool]
    for pip_idxs in ab_pips:
        next_pools: list[tuple[int, ...]] = []
        for current in pools:
            for idx in pip_idxs:
                if current[idx] > 0:
                    next_pools.append((*current[:idx], current[idx] - 1, *current[idx + 1 :]))
        if not next_pools:
            return []
        pools = next_pools
    if ab_generic == 0:
        return pools
    result: list[tuple[int, ...]] = []
    for current in pools:
        left = current
        for _ in range(ab_generic):
            best_idx = -1
            best_key: tuple[int, int, str] | None = None
            for idx in range(6):
                avail = left[idx]
                if avail > 0:
                    cand = ((wanted_mask >> idx) & 1, -avail, _TYPES[idx])
                    if best_key is None or cand < best_key:
                        best_key = cand
                        best_idx = idx
            if best_idx < 0:
                break
            left = (*left[:best_idx], left[best_idx] - 1, *left[best_idx + 1 :])
        else:
            result.append(left)
    return result


def _build_reachability(
    pips: tuple[Pip, ...],
    abilities: Sequence[Ability],
    source_bits: Mapping[str, int],
) -> tuple[
    tuple[tuple[int, int], ...],
    dict[Pip, tuple[int, ...]],
    dict[Pip, tuple[tuple[int, int], ...]],
    Pip | None,
]:
    """Precompute sound per-source net-mana and per-pip color upper bounds."""
    by_source: dict[int, list[Ability]] = {}
    for ability in abilities:
        by_source.setdefault(source_bits[ability.source], []).append(ability)
    source_net = tuple(
        (
            src_bit,
            max(
                0,
                max(len(ab.slots) - (ab.generic + len(ab.pips)) for ab in group),
            ),
        )
        for src_bit, group in by_source.items()
    )
    distinct: list[Pip] = list(dict.fromkeys(pips))
    all_union: Pip | None = None
    if len(distinct) > 1:
        all_union = frozenset().union(*distinct)
        if all_union not in distinct:
            distinct.append(all_union)
    pip_indices: dict[Pip, tuple[int, ...]] = {
        pip: tuple(_TYPE_INDEX[ch] for ch in sorted(pip)) for pip in distinct
    }
    src_pip_caps: dict[Pip, tuple[tuple[int, int], ...]] = {}
    for pip in distinct:
        caps: list[tuple[int, int]] = []
        for src_bit, group in by_source.items():
            best = max(sum(1 for slot in ab.slots if slot & pip) for ab in group)
            if best > 0:
                caps.append((src_bit, best))
        src_pip_caps[pip] = tuple(caps)
    return source_net, pip_indices, src_pip_caps, all_union


def _reachable(
    generic: int,
    pips: tuple[Pip, ...],
    pool: tuple[int, ...],
    used_mask: int,
    source_net: tuple[tuple[int, int], ...],
    pip_indices: Mapping[Pip, tuple[int, ...]],
    src_pip_caps: Mapping[Pip, tuple[tuple[int, int], ...]],
    all_union: Pip | None,
) -> bool:
    """Sound upper-bound check: False only when no activation sequence can pay the remaining cost."""
    owed = generic + len(pips)
    supply = pool[0] + pool[1] + pool[2] + pool[3] + pool[4] + pool[5]
    for src_bit, max_net in source_net:
        if not (used_mask & src_bit):
            supply += max_net
    if supply < owed:
        return False
    if not pips:
        return True
    checked: set[Pip] = set()
    for pip in pips:
        if pip in checked:
            continue
        checked.add(pip)
        need = sum(1 for item in pips if item <= pip)
        avail = 0
        for idx in pip_indices[pip]:
            avail += pool[idx]
        for src_bit, cap in src_pip_caps[pip]:
            if not (used_mask & src_bit):
                avail += cap
        if avail < need:
            return False
    if len(checked) > 1 and all_union is not None:
        need = len(pips)
        avail = 0
        for idx in pip_indices[all_union]:
            avail += pool[idx]
        for src_bit, cap in src_pip_caps[all_union]:
            if not (used_mask & src_bit):
                avail += cap
        if avail < need:
            return False
    return True


def _completes(start: _State, abilities: Sequence[Ability], useful: frozenset[str]) -> bool:
    source_bits: dict[str, int] = {}
    for src in start[3]:
        if src not in source_bits:
            source_bits[src] = 1 << len(source_bits)
    for ability in abilities:
        if ability.source not in source_bits:
            source_bits[ability.source] = 1 << len(source_bits)
    start_used = 0
    for src in start[3]:
        start_used |= source_bits[src]
    compiled: list[
        tuple[
            int,
            int,
            int,
            tuple[tuple[int, ...], ...],
            tuple[tuple[int, int, int, int, int, int], ...],
        ]
    ] = []
    for ability in abilities:
        deltas = tuple(
            (
                outcome.count("w"),
                outcome.count("u"),
                outcome.count("b"),
                outcome.count("r"),
                outcome.count("g"),
                outcome.count("c"),
            )
            for outcome in _produced(ability, useful)
        )
        ab_pips = tuple(tuple(_TYPE_INDEX[k] for k in sorted(pip)) for pip in ability.pips)
        compiled.append(
            (source_bits[ability.source], len(ability.slots), ability.generic, ab_pips, deltas)
        )

    start_pips = tuple(sorted(start[1], key=_pip_sort_key))
    source_net, pip_indices, src_pip_caps, all_union = _build_reachability(
        start_pips, abilities, source_bits
    )
    if not _reachable(
        start[0], start_pips, start[2], start_used, source_net, pip_indices, src_pip_caps, all_union
    ):
        return False
    seen: dict[tuple[int, tuple[Pip, ...], tuple[int, ...], int], bool] = {}
    nodes = 0

    def solve(
        generic: int,
        pips: tuple[Pip, ...],
        pool: tuple[int, ...],
        used_mask: int,
    ) -> bool:
        nonlocal nodes
        if generic == 0 and not pips:
            return True
        state_key = (generic, pips, pool, used_mask)
        cached = seen.get(state_key)
        if cached is not None:
            return cached
        nodes += 1
        if nodes > _NODE_CAP:
            raise _Capped
        outcome = False
        if _reachable(
            generic, pips, pool, used_mask, source_net, pip_indices, src_pip_caps, all_union
        ):
            for idx in range(6):
                avail = pool[idx]
                if avail <= 0:
                    continue
                kind = _TYPES[idx]
                next_pips: tuple[Pip, ...] | None = None
                for pip_i, pip in enumerate(pips):
                    if kind in pip:
                        next_pips = pips[:pip_i] + pips[pip_i + 1 :]
                        break
                if next_pips is not None:
                    next_generic = generic
                elif generic > 0:
                    next_generic = generic - 1
                    next_pips = pips
                else:
                    continue
                next_pool = (*pool[:idx], avail - 1, *pool[idx + 1 :])
                if solve(next_generic, next_pips, next_pool, used_mask):
                    outcome = True
                    break
            if not outcome:
                wanted_mask = 0
                for pip in pips:
                    for ch in pip:
                        wanted_mask |= 1 << _TYPE_INDEX[ch]
                for src_bit, _slots, ab_gen, ab_pips, deltas in compiled:
                    if used_mask & src_bit:
                        continue
                    paid_pools = _pay_cost_compiled(ab_gen, ab_pips, pool, wanted_mask)
                    if not paid_pools:
                        continue
                    next_used = used_mask | src_bit
                    for paid in paid_pools:
                        p0, p1, p2, p3, p4, p5 = paid
                        for d0, d1, d2, d3, d4, d5 in deltas:
                            if solve(
                                generic,
                                pips,
                                (p0 + d0, p1 + d1, p2 + d2, p3 + d3, p4 + d4, p5 + d5),
                                next_used,
                            ):
                                outcome = True
                                break
                        if outcome:
                            break
                    if outcome:
                        break
        seen[state_key] = outcome
        return outcome

    return solve(start[0], start_pips, start[2], start_used)


@dataclass(frozen=True)
class _Offer:
    """A payment offer as the model reads it."""

    owed: tuple[int, tuple[Pip, ...]]
    pool: tuple[int, ...]
    pool_options: tuple[tuple[str, str], ...]
    abilities: dict[str, Ability]
    unfunded: frozenset[str]


def _read_offer(options: Sequence[Mapping[str, object]], unpaid_mana: str) -> _Offer | None:
    owed = parse_unpaid(unpaid_mana)
    if owed is None:
        return None
    pool = [0] * len(_TYPES)
    abilities: dict[str, Ability] = {}
    unfunded: set[str] = set()
    pool_options: list[tuple[str, str]] = []
    for option in options:
        option_type = str(option.get("option_type") or "")
        option_id = str(option.get("option_id") or "")
        if option_type == "cancel_mana_payment":
            continue
        metadata = option.get("metadata")
        meta = metadata if isinstance(metadata, dict) else {}
        if option_type == "mana_pool":
            kind = _POOL_TYPES.get(str(meta.get("mana_type") or "").casefold())
            amount = meta.get("mana_available")
            if kind is None:
                return None
            # The engine says this spend advances the payment and the model finds nothing it
            # can pay: the model misreads the cost or the mana, so it does not judge the offer.
            if meta.get("advances_payment") is True and _spend(owed[0], owed[1], kind) is None:
                return None
            pool[_TYPES.index(kind)] += amount if isinstance(amount, int) and amount > 0 else 1
            pool_options.append((option_id, kind))
        elif option_type == "mana_ability":
            ability = parse_ability(option)
            if ability is None:
                return None
            abilities[option_id] = ability
            # The flag counts a hybrid pip as both of its colours ({R/W} "needs" R and W), so a
            # pool holding one of them reads as short; the pool is read here instead.
            if meta.get("pool_covers_mana_cost") is False and all(
                len(pip) == 1 for pip in ability.pips
            ):
                unfunded.add(option_id)
        else:
            return None
    return _Offer(owed, tuple(pool), tuple(pool_options), abilities, frozenset(unfunded))


def _useful(offer: _Offer) -> frozenset[str]:
    useful = frozenset("c").union(*offer.owed[1]) if offer.owed[1] else frozenset("c")
    for ability in offer.abilities.values():
        for pip in ability.pips:
            useful |= pip
    return useful


def completing_options(
    options: Sequence[Mapping[str, object]], unpaid_mana: str
) -> frozenset[str] | None:
    """Ids of the offered options after which the rest of the cost can still be paid.

    None when the offer cannot be judged (an unreadable cost or ability, a special payment such
    as delve or convoke, an unknown pool type, or a search that grew too large). An empty set
    means no option leads to a full payment; the cancel option is never part of the answer.
    """
    offer = _read_offer(options, unpaid_mana)
    if offer is None:
        return None
    useful = _useful(offer)
    everything = list(offer.abilities.values())
    start: _State = (offer.owed[0], offer.owed[1], offer.pool, frozenset())
    # Fast sound upper bound: if even the starting state cannot reach the required net mana or
    # coloured pips, no single first step can complete the payment.
    source_bits: dict[str, int] = {}
    for ability in everything:
        if ability.source not in source_bits:
            source_bits[ability.source] = 1 << len(source_bits)
    source_net, pip_indices, src_pip_caps, all_union = _build_reachability(
        start[1], everything, source_bits
    )
    if not _reachable(
        start[0], start[1], start[2], 0, source_net, pip_indices, src_pip_caps, all_union
    ):
        return frozenset()
    completing: set[str] = set()
    try:
        for option_id, kind in offer.pool_options:
            paid = _spend(start[0], start[1], kind)
            if paid is not None and _completes(
                (paid[0], paid[1], _take(start[2], kind), start[3]), everything, useful
            ):
                completing.add(option_id)
        for option_id, ability in offer.abilities.items():
            # the engine's own verdict on the pool as it is now; later prompts see a fuller pool
            if option_id in offer.unfunded:
                continue
            if any(
                _completes(after, everything, useful) for after in _activate(start, ability, useful)
            ):
                completing.add(option_id)
    except _Capped:
        return None
    return frozenset(completing)


def can_pay(options: Sequence[Mapping[str, object]], unpaid_mana: str) -> bool | None:
    """Whether the whole cost can be paid from the offered sources, before any of it is.

    The offer is the player's own pool and untapped mana abilities, laid out like an engine
    payment prompt. None when it cannot be judged (see ``completing_options``); True is
    optimistic where the model is unsure, so a False is a proven shortfall.
    """
    offer = _read_offer(options, unpaid_mana)
    if offer is None:
        return None
    start: _State = (offer.owed[0], offer.owed[1], offer.pool, frozenset())
    try:
        return _completes(start, list(offer.abilities.values()), _useful(offer))
    except _Capped:
        return None


def completing_outcomes(
    options: Sequence[Mapping[str, object]],
    unpaid_mana: str,
    activated_id: str,
    outcomes: Sequence[tuple[str, ...]],
) -> frozenset[tuple[str, ...]] | None:
    """Which colour outcomes of an activated ability keep the payment completable.

    An ability that adds mana of a colour the player picks (any colour, any combination) asks
    for it in a prompt of its own, after the activation. Each outcome is the sorted letters of
    the mana it would add ("wubrgc"). None when the offer or the activated ability cannot be
    judged; otherwise the outcomes after which the rest of the cost can still be paid.
    """
    offer = _read_offer(options, unpaid_mana)
    ability = None if offer is None else offer.abilities.get(activated_id)
    if offer is None or ability is None:
        return None
    useful = _useful(offer).union(*(frozenset(outcome) for outcome in outcomes))
    everything = list(offer.abilities.values())
    wanted = frozenset().union(*offer.owed[1]) if offer.owed[1] else frozenset()
    completing: set[tuple[str, ...]] = set()
    try:
        for paid in _pay_cost(ability, offer.pool, wanted):
            after = (
                offer.owed[0],
                offer.owed[1],
                paid,
                frozenset({ability.source}),
            )
            for outcome in outcomes:
                state = (after[0], after[1], _give(after[2], outcome), after[3])
                if _completes(state, everything, useful):
                    completing.add(outcome)
    except _Capped:
        return None
    return frozenset(completing)
