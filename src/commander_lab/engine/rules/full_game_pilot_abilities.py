"""When an activated ability is worth its cost: judged from the text the engine shows (#2487).

The priority evaluator prices an ability by its mana cost. An ability without one looked free, and
in recorded real games it was used whenever it was on offer: a seat returned one of its two lands
to its hand in every upkeep and never got past two lands, creatures were sacrificed for +1/+0 in
the main phase, three life was paid for "indestructible until end of turn" during other players'
upkeeps, and firebreathing was paid for in the upkeep, where the bonus ends before combat.

The rules here go by the class of the effect and of the cost, never by card name. They say what a
player would not do now. They never say what is legal, and passing is always possible.
"""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence

from commander_lab.agents.card_knowledge import card_facts

from .full_game_pilot_entries import dict_entries
from .full_game_pilot_views import (
    _alive,
    creature_power,
    is_creature_entry,
    is_land_entry,
    is_own_stack_item,
    mana_symbols,
    permanent_owner,
    players,
    untapped_mana_estimate,
)
from .full_game_pilot_walkers import parse_loyalty_label

_TAG = re.compile(r"<[^>]+>")
_REMINDER = re.compile(r"\([^()]*\)")
# The engine has already checked these clauses when it offers the ability.
_RESTRICTION = re.compile(r"\bactivate (?:this ability )?only [^.]*(?:\.|$)")
_MAIN_PHASE_ONLY = re.compile(r"\bactivate [^.]*(?:as a sorcery|before attackers)")
_THIS_TURN = re.compile(r"until end of turn|this turn")
_BOOST = re.compile(
    r"\bgets? \+|\bgains? (?:your choice of )?(?:first strike|double strike|deathtouch|lifelink|"
    r"vigilance|haste|flying|menace|trample|reach|fear|intimidate|shadow|skulk|"
    r"indestructible|hexproof|shroud|protection)|can't be blocked"
)
_PROTECTS = re.compile(r"\bgains? (?:indestructible|hexproof|shroud|protection)")
# Bonuses that change which attacks are possible, so they must be there before attackers are.
_HELPS_TO_ATTACK = re.compile(
    r"\bhaste\b|\bflying\b|\bmenace\b|\bfear\b|\bintimidate\b|\bshadow\b|\bskulk\b|can't be blocked"
)
# An effect that does something lasting as well is not judged as a mere bonus.
_LASTS = re.compile(
    r"\bcounters?\b|\bdraws?\b|\bdestroy|\bexile|\bcreates?\b|\bdeals?\b|\bgets? -|\bgoad|"
    r"\bsearch|\breturn|\btap target|\bfights?\b|\bscry|\bsurveil|\badd \{|\bmill|\buntap"
)
# Counters the sacrificed creature takes with it (Zack Fair): moved along, not gained.
_MOVED_COUNTERS = re.compile(r"(?:\{this\}'s|its) counters")
# "Target creature gets +X/-X" kills; "{this} gets +1/-1" stays a bonus.
_SHRINKS_FOR_POWER = re.compile(r"\btarget [^.]*\bgets? \+\w+/-\w+")
_ANIMATES = re.compile(r"\bbecomes? (?:a|an) [^.]*\bcreature\b")
_CAST_PERMISSION = re.compile(r"you may (?:cast|play) [^.]*this turn")
_FLASH = re.compile(r"as though (?:it|they) had flash")
# The whole effect is the permission: nothing else is bought with the activation.
_ONLY_FLASH = re.compile(
    r"(?:until end of turn, )?you may cast [^.]*\bas though (?:it|they) had flash"
    r"(?: this turn| until end of turn)?\.?"
)
_ENTERED = re.compile(r"\bentered (?:the battlefield )?(?:under your control )?this turn")
_COMBAT_DAMAGE_DONE = re.compile(r"was dealt combat damage[^.]*this turn")
_LAND_RETURN = re.compile(r"return (?:a|an|two) (?:untapped |basic )?lands? you control")
_UPKEEP_ONLY = re.compile(r"\bactivate only during your upkeep")
_ONCE_A_TURN = re.compile(r"\bonly once each turn")
_SACRIFICE = re.compile(r"\bsacrifice (?:a|an|another|two|x|one or more) ([a-z ]*)")
_SACRIFICES_ITSELF = re.compile(r"\bsacrifice \{this\}")
_FILLER = frozenset(
    [
        "a",
        "an",
        "another",
        "creature",
        "creatures",
        "chosen",
        "defender",
        "of",
        "or",
        "permanent",
        "permanents",
        "the",
        "token",
        "tokens",
        "type",
        "untapped",
        "with",
        "you",
        "control",
    ]
)
_POWER_BONUS = re.compile(r"\bgets? \+(\d+)/")
_PAY_LIFE = re.compile(r"\bpay (\d+) life")
_ONLY_LIFE = re.compile(r"^(?:you )?gain \d+ life\.?$")
_LAND_SEARCH = re.compile(
    r"\bsearch your library for [^.]*\b(?:land|plains|island|swamp|mountain|forest)\b"
)
_DAMAGE = re.compile(
    r"\bdeals? (\d+) damage to (?:any target|target (?:player|opponent)|each opponent)"
)
_DEATH_PAYOFF = re.compile(r"whenever [^.]*\b(?:dies|die|you sacrifice)\b")
# A coin flip that sacrifices the permanent when lost: worth it only to get away from a threat.
_COIN_FLIP = re.compile(r"\bflip a coin\b")
_LOST_FLIP_SACRIFICES = re.compile(r"\blose the flip\b[^.]*\bsacrifice\b")
_HOST_DIES = re.compile(r"whenever (?:equipped|enchanted) creature dies")
# Effects that still do something with X = 0; they stay with the general judgment.
_USEFUL_AT_X_ZERO = re.compile(
    r"\bx plus\b|\bplus x\b|\bx ?\+ ?\d|\bx or less\b"
    r"|\bdestroy [^.]*\bmana value x\b"
)
_SETS_OWN_BASE_SIZE = re.compile(
    r"\bcreatures you control (?:have|gain) base power and toughness x/x\b"
)
_SIZE_COUNTER = re.compile(r"^([+-]\d+)/([+-]\d+)$")
_HELPFUL = re.compile(
    r"\bgets? \+|\bgains? (?!control|[^.]*\blife\b)|\b(?:un)?tap (?:\w+ )*?target"
    r"|\bprevent\b|\+1/\+1 counter"
)

# Life a seat keeps when it pays life for something that does not win the game.
_LIFE_FLOOR = 10


def _plain(label: str) -> str:
    """The ability text of a label in lower case, without markup and reminder text."""
    text = html.unescape(_TAG.sub("", label.split(" — ", 1)[-1])).casefold()
    return _REMINDER.sub("", text)


def split_ability(label: str) -> tuple[str, str] | None:
    """(cost, effect) of an activated ability's label in lower case, ``None`` for a keyword.

    Reminder text is left out: "Crew 3 (Tap …: this Vehicle becomes …)" is a keyword.
    """
    text = _plain(label)
    cost, colon, effect = text.partition(": ")
    if not colon:
        return None
    return cost.rsplit("—", 1)[-1].strip(), effect.strip()


def mana_x_cost(label: str) -> tuple[int, int] | None:
    """(other mana, number of {X}) of an ability whose mana cost has {X} and nothing at X = 0."""
    parts = split_ability(label)
    if parts is None:
        return None
    cost, effect = parts
    symbols = cost.count("{x}")
    if not symbols or _USEFUL_AT_X_ZERO.search(effect):
        return None
    return mana_symbols(cost), symbols


def base_size_would_cost_the_board(label: str, x: int, state: Mapping[str, object]) -> bool:
    """Whether setting the own creatures' base size to X/X loses size or a creature.

    Only counters are known to apply on top of the new base size, so other bonuses are left
    out: the estimate errs towards keeping the creatures as they are.
    """
    parts = split_ability(label)
    if parts is None or not _SETS_OWN_BASE_SIZE.search(parts[1]):
        return False
    actor_id = str(state.get("actor_id") or "")
    actor = next((p for p in players(state) if str(p.get("player_id")) == actor_id), None)
    if actor is None:
        return False
    before = after = 0
    for item in dict_entries(actor.get("battlefield")):
        if not is_creature_entry(item):
            continue
        power, toughness = item.get("power"), item.get("toughness")
        if not isinstance(power, int) or not isinstance(toughness, int):
            continue
        new_power = new_toughness = x
        for counter in dict_entries(item.get("counters")):
            found, count = _SIZE_COUNTER.match(str(counter.get("type"))), counter.get("count")
            if found and isinstance(count, int):
                new_power += int(found.group(1)) * count
                new_toughness += int(found.group(2)) * count
        damage = item.get("damage")
        if new_toughness <= (damage if isinstance(damage, int) else 0):
            return True
        before += power + toughness
        after += new_power + new_toughness
    return after < before


def _rules_text(item: Mapping[str, object]) -> list[str]:
    abilities = item.get("abilities")
    return [str(text).casefold() for text in abilities] if isinstance(abilities, list) else []


def _answers_somebody(state: Mapping[str, object], own_stack_names: frozenset[str]) -> bool:
    """Whether the stack holds something this seat did not put there."""
    return any(
        not is_own_stack_item(item, state, own_stack_names)
        for item in dict_entries(state.get("stack"))
    )


def _removes(text: str, kinds: str) -> bool:
    """Whether a rules text can take a permanent of one of these kinds away or make it useless."""
    what = rf"\b(?:{kinds})s?\b(?! (?:cards?|spells?)\b)"
    patterns = [
        rf"\b(?:destroy|exile|return|put) (?:all|each) [^.]*?{what}",
        rf"\b(?:each|target) (?:player|opponent) sacrifices [^.]*?{what}",
    ]
    if "creature" in kinds:
        patterns += [
            r"\bdeals? [^.]*\bdamage\b[^.]*each [^.]*creature",
            r"\bcreatures? [^.]*\bgets? -",
            r"\bfights?\b",
        ]
    if any(re.search(pattern, text) for pattern in patterns):
        return True
    if re.search(rf"^enchant [^.\n]*?{what}", text, re.MULTILINE) and not _HELPFUL.search(text):
        return True
    aimed = rf"\btargets?\b[^.]*?{what}(?! you control\b)"
    if "creature" in kinds:
        aimed += r"|\bany target\b|\bany number of targets\b"
    # Everything aimed at such a permanent counts, except what plainly helps it or only taps it.
    return any(
        re.search(aimed, sentence) and not _HELPFUL.search(sentence)
        for sentence in re.split(r"[.\n]", text)
    )


def _threatened(
    source: Mapping[str, object] | None,
    state: Mapping[str, object],
    own_stack_names: frozenset[str],
) -> bool:
    """Whether an opposing stack object could remove the source.

    The view names no targets of a stack object, so its text decides: the ability text the
    stack shows, or the printed text of the spell.
    """
    creature = source is None or is_creature_entry(source)
    kinds = "creature|permanent" if creature else "artifact|enchantment|permanent"
    for item in dict_entries(state.get("stack")):
        if is_own_stack_item(item, state, own_stack_names):
            continue
        name = str(item.get("name") or "")
        facts = card_facts(name)
        if _removes((facts.oracle_text if facts else name).casefold(), kinds):
            return True
    return False


def _has_a_card_for_flash(
    cost: str, source: Mapping[str, object] | None, state: Mapping[str, object], actor_id: str
) -> bool:
    """Whether flash would let the seat cast something now that it could not cast anyway.

    A card the catalog does not know counts, so only known cards speak against the activation.
    """
    actor = next((p for p in players(state) if str(p.get("player_id")) == actor_id), None)
    if actor is None:
        return True
    mana = untapped_mana_estimate(state) + sum(
        not is_land_entry(item)
        and item.get("tapped") is not True
        and any(": add " in text for text in _rules_text(item))
        for item in dict_entries(actor.get("battlefield"))
    )
    if "{t}" in cost and source is not None and source.get("tapped") is not True:
        mana -= 1
    mana -= mana_symbols(cost)
    for card in [*dict_entries(actor.get("hand")), *dict_entries(actor.get("command"))]:
        facts = card_facts(str(card.get("name") or ""))
        if facts is None or (
            not facts.is_land
            and "instant" not in facts.type_line.casefold()
            and not facts.has_keyword("Flash")
            and facts.mana_value <= mana
        ):
            return True
    return False


def _bonus_reason(
    cost: str,
    effect: str,
    source: Mapping[str, object] | None,
    state: Mapping[str, object],
    actor: Mapping[str, object],
    *,
    answers: bool,
) -> str | None:
    """A bonus that ends this turn is bought where it decides a fight or answers a spell."""
    step = str(state.get("step") or "").casefold()
    own_turn = str(state.get("active_player_id")) == str(state.get("actor_id"))
    if _MAIN_PHASE_ONLY.search(effect):
        # It cannot wait for blocks, so the main phase before the own attack is its moment.
        if not own_turn or step not in {"precombat_main", "begin_combat"}:
            return "attack_bonus_outside_the_own_attack"
        # A land or a token of no other use may pay for the attack, a creature may not.
        sacrificed = _SACRIFICE.search(cost)
        eats_creature = sacrificed is not None and "creature" in sacrificed.group(1)
        return "sacrifice_for_a_bonus" if eats_creature else None
    if _UPKEEP_ONLY.search(effect):
        # The bonus lasts until the own attack, for a creature other than the one sacrificed.
        attackers = any(
            is_creature_entry(item) and item.get("tapped") is not True and item is not source
            for item in dict_entries(actor.get("battlefield"))
        )
        return None if own_turn and attackers else "attack_bonus_outside_the_own_attack"
    costs_a_body = "sacrifice" in cost and not _spends_only_itself(cost, source)
    if _PROTECTS.search(effect):
        if answers:
            return None
        if step != "declare_blockers":
            return "protection_with_nothing_to_answer"
    elif _HELPS_TO_ATTACK.search(effect):
        if own_turn and step in {"precombat_main", "begin_combat"}:
            return "sacrifice_for_a_bonus" if costs_a_body else None
        return "attack_bonus_outside_the_own_attack"
    elif step != "declare_blockers":
        return "combat_bonus_before_blocks"
    # Blocks are declared: the bonus counts for a creature that is in the fight.
    if source is not None and "{this}" in effect and is_creature_entry(source):
        tapped = source.get("tapped") is True
        if own_turn != tapped and "vigilance" not in " ".join(_rules_text(source)):
            return "combat_bonus_for_a_creature_outside_the_fight"
    if costs_a_body and not _pump_can_finish(cost, effect, source, state, actor):
        return "sacrifice_for_a_bonus"
    return None


def _spends_only_itself(cost: str, source: Mapping[str, object] | None) -> bool:
    """Whether the sacrifice is the source and no creature: an aura or a spellbomb is made for it."""
    return (
        source is not None
        and _SACRIFICES_ITSELF.search(cost) is not None
        and _SACRIFICE.search(cost) is None
        and not is_creature_entry(source)
    )


def _is_fodder(item: Mapping[str, object], noun: str) -> bool:
    """Whether a permanent can pay for "sacrifice a <noun>", by its printed or shown type."""
    if "creature" in noun and is_creature_entry(item):
        return True
    if "token" in noun and str(item.get("name") or "").casefold().endswith(" token"):
        return True
    facts = card_facts(str(item.get("name") or ""))
    kind = f"{facts.type_line if facts else ''} {item.get('name') or ''}".casefold()
    return any(re.search(rf"\b{re.escape(word)}\b", kind) for word in _nouns(noun))


def _nouns(noun: str) -> set[str]:
    words = set(noun.split()) - _FILLER
    return words | {word.removesuffix("s") for word in words}


def _payable_times(cost: str, effect: str, state: Mapping[str, object]) -> int:
    """How often the seat can pay a cost now, its sacrifices aside: {T} once, mana as it lasts.

    At least once, because the engine offers the ability: the estimate leaves mana rocks out.
    """
    if "{t}" in cost or _ONCE_A_TURN.search(effect):
        return 1
    mana = mana_symbols(cost)
    return max(1, int(untapped_mana_estimate(state) // mana)) if mana else 99


def _pump_can_finish(
    cost: str,
    effect: str,
    source: Mapping[str, object] | None,
    state: Mapping[str, object],
    actor: Mapping[str, object],
) -> bool:
    """Whether paying the cost as often as possible could kill an opponent in the own attack."""
    if source is None or str(state.get("active_player_id")) != str(state.get("actor_id")):
        return False
    battlefield = dict_entries(actor.get("battlefield"))
    attackers = [
        item
        for item in ([source] if "{this}" in effect else battlefield)
        if is_creature_entry(item)
        and not (item is source and _SACRIFICES_ITSELF.search(cost))
        and (item.get("tapped") is True or "vigilance" in " ".join(_rules_text(item)))
    ]
    if not attackers:
        return False
    sacrificed = _SACRIFICE.search(cost)
    bonus = _POWER_BONUS.search(effect)
    fodder = (
        sum(_is_fodder(item, sacrificed.group(1)) for item in battlefield if item is not source)
        if sacrificed is not None
        else 1
    )
    times = min(fodder, _payable_times(cost, effect, state))
    reach = max(map(creature_power, attackers)) + times * (int(bonus.group(1)) if bonus else 0)
    return times > 0 and any(
        isinstance(life := player.get("life"), int) and 0 < life <= reach
        for player in players(state)
        if player.get("player_id") != actor.get("player_id") and _alive(player)
    )


def _keeps_enough_life(
    paid: int,
    life: int,
    effect: str,
    state: Mapping[str, object],
    actor: Mapping[str, object],
    *,
    answers: bool,
) -> bool:
    left = life - paid
    if left >= _LIFE_FLOOR:
        return True
    if left < 1:
        return False
    if _LAND_SEARCH.search(effect) or (answers and _PROTECTS.search(effect)):
        return True
    damage = _DAMAGE.search(effect)
    return damage is not None and any(
        isinstance(other := player.get("life"), int) and other <= int(damage.group(1))
        for player in players(state)
        if player.get("player_id") != actor.get("player_id") and _alive(player)
    )


def _has_death_payoff(battlefield: Sequence[Mapping[str, object]]) -> bool:
    for item in battlefield:
        facts = card_facts(str(item.get("name") or ""))
        texts = [facts.oracle_text.casefold() if facts else "", *_rules_text(item)]
        if any(_DEATH_PAYOFF.search(text) for text in texts):
            return True
    return False


def _payoffs_for(
    source: Mapping[str, object] | None, battlefield: Sequence[Mapping[str, object]]
) -> list[Mapping[str, object]]:
    """The permanents whose death trigger this creature could set off: an equipment or aura that
    watches the creature it is on counts only while it is on this one."""
    attached = source.get("attachments") if source is not None else None
    ids = {str(value) for value in attached} if isinstance(attached, list) else set()
    kept: list[Mapping[str, object]] = []
    for item in battlefield:
        facts = card_facts(str(item.get("name") or ""))
        texts = [facts.oracle_text.casefold() if facts else "", *_rules_text(item)]
        watches_its_host = any(_HOST_DIES.search(text) for text in texts)
        if not watches_its_host or str(item.get("object_id")) in ids:
            kept.append(item)
    return kept


def ability_withhold_reason(
    option: Mapping[str, object],
    state: Mapping[str, object],
    own_stack_names: frozenset[str] = frozenset(),
) -> str | None:
    """Why a player would not activate this now, or ``None`` when nothing speaks against it."""
    label = str(option.get("label") or "")
    if parse_loyalty_label(label) is not None:
        return None  # loyalty_option_value judges these; they are never offered during combat
    parts = split_ability(label)
    actor_id = str(state.get("actor_id") or "")
    actor = next((p for p in players(state) if str(p.get("player_id")) == actor_id), None)
    if actor is None:
        return None
    if parts is None:
        # A keyword such as "Cycling—Pay 2 life": judged elsewhere, but it must not kill the seat.
        paid = _PAY_LIFE.search(_plain(label))
        life = actor.get("life")
        deadly = paid is not None and isinstance(life, int) and life <= int(paid.group(1))
        return "pays_life_it_needs" if deadly else None
    cost, effect = parts
    result = _RESTRICTION.sub("", effect)
    meta_raw = option.get("metadata")
    meta: Mapping[str, object] = meta_raw if isinstance(meta_raw, dict) else {}
    found = permanent_owner(str(meta.get("source_object_id") or ""), state)
    source = found[1] if found is not None else None
    battlefield = dict_entries(actor.get("battlefield"))
    step = str(state.get("step") or "").casefold()
    own_main = str(state.get("active_player_id")) == actor_id and step.endswith("main")
    answers = _answers_somebody(state, own_stack_names)

    if _COIN_FLIP.search(effect) and _LOST_FLIP_SACRIFICES.search(effect):
        if any(
            is_own_stack_item(item, state, own_stack_names)
            and _COIN_FLIP.search(str(item.get("name") or "").casefold())
            for item in dict_entries(state.get("stack"))
        ):
            return "coin_flip_already_waiting"
        return None if _threatened(source, state, own_stack_names) else "risks_it_for_nothing"
    if (
        dict_entries(state.get("stack"))
        and not answers
        and re.search(r"\breturn target creature you control to its owner'?s hand\b", result)
    ):
        # Let own spells/triggers resolve before bouncing an own creature on an empty stack.
        return "self_bounce_ability_on_own_stack"
    if _LAND_RETURN.search(cost):
        # The land comes back only as this turn's land drop, so there must be one to spare.
        lands_in_hand = any(is_land_entry(card) for card in dict_entries(actor.get("hand")))
        drops = actor.get("land_plays_remaining")
        if not own_main or lands_in_hand or not isinstance(drops, int) or drops < 1:
            return "returns_a_land_it_cannot_replay"
    paid = _PAY_LIFE.search(cost)
    life = actor.get("life")
    if (
        paid is not None
        and isinstance(life, int)
        and not _keeps_enough_life(int(paid.group(1)), life, effect, state, actor, answers=answers)
    ):
        return "pays_life_it_needs"
    sacrificed = _SACRIFICE.search(cost)
    if (
        sacrificed is not None
        and "creature" in sacrificed.group(1)
        and _ONLY_LIFE.match(result.strip())
        and not answers
        and not _has_death_payoff(battlefield)
    ):
        return "sacrifices_a_creature_for_life"
    if _CAST_PERMISSION.search(result) and not _FLASH.search(result) and not own_main:
        return "cast_permission_outside_the_own_main_phase"
    if _ONLY_FLASH.fullmatch(result.strip()):
        if str(state.get("active_player_id")) == actor_id:
            return "flash_permission_on_the_own_turn"
        if not _has_a_card_for_flash(cost, source, state, actor_id):
            return "flash_permission_with_nothing_to_cast"
    if _ENTERED.search(result) and not (
        own_main
        and any(is_creature_entry(i) and i.get("summoning_sick") is True for i in battlefield)
    ):
        return "nothing_entered_this_turn"
    if _COMBAT_DAMAGE_DONE.search(result) and step in {
        "upkeep",
        "draw",
        "precombat_main",
        "begin_combat",
        "declare_attackers",
        "declare_blockers",
    }:
        return "no_combat_damage_yet"
    if not _THIS_TURN.search(result):
        return None
    if _SHRINKS_FOR_POWER.search(result):
        opposing = any(
            is_creature_entry(item)
            for player in players(state)
            if player.get("player_id") != actor_id and _alive(player)
            for item in dict_entries(player.get("battlefield"))
        )
        return None if opposing else "no_opposing_creature_to_shrink"
    if _ANIMATES.search(result):
        own_window = str(state.get("active_player_id")) == actor_id and step in {
            "precombat_main",
            "begin_combat",
        }
        ready = source is None or (
            source.get("tapped") is not True and source.get("summoning_sick") is not True
        )
        return None if own_window and ready else "animates_outside_the_own_attack"
    sacrifices_a_creature = (sacrificed is not None and "creature" in sacrificed.group(1)) or (
        _SACRIFICES_ITSELF.search(cost) is not None
        and source is not None
        and is_creature_entry(source)
    )
    stays = _MOVED_COUNTERS.sub("", result)
    if sacrifices_a_creature and _PROTECTS.search(result) and not _LASTS.search(stays):
        if _has_death_payoff(_payoffs_for(source, battlefield)) or _threatened(
            None, state, own_stack_names
        ):
            return None
        if step != "declare_blockers":
            return "protection_with_nothing_to_answer"
        if stays != result:
            return None
        return _bonus_reason(cost, effect, source, state, actor, answers=False)
    if _BOOST.search(result) and not _LASTS.search(result):
        if "sacrifice" in cost and _has_death_payoff(battlefield):
            return None
        return _bonus_reason(cost, effect, source, state, actor, answers=answers)
    return None
