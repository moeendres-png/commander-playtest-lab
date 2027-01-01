"""Mulligans, targets, modes, may-prompts, piles and named choices."""

from __future__ import annotations

import hashlib
import html
import itertools
import json
import math
import random
import re
from collections import Counter
from collections.abc import Mapping
from typing import Any

from commander_lab.agents.card_knowledge import card_facts
from commander_lab.agents.pilots import _norm_plan_name
from commander_lab.models import (
    PilotActionView,
    PilotDecision,
    PilotDecisionMode,
)

from ..full_game_pilot_lands import (
    choose_lands_to_fetch,
    land_sacrifice_context,
    land_sacrifice_key,
    lands_on_board,
)
from ..full_game_pilot_targets import (
    commander_clock_bonus,
    harms_an_own_target,
    tap_then_untap_order,
    taps_then_untaps,
    target_side,
)
from ..full_game_pilot_views import (
    _items,
    color_choice_rank,
    commander_creature_ids,
    counter_cost_kinds,
    creature_power,
    entry_value,
    is_creature_entry,
    is_land_entry,
    is_unsuspendable_target,
    mana_symbols,
    mode_board_value,
    named_choice_rank,
    named_counter_piles,
    needed_colors,
    needs_commander_target,
    own_counter_stacks,
    own_counters_by_kind,
    permanent_owner,
    sweep_mode_net,
    target_object_bonus,
)
from .common import (
    _LOG,
    DECLINE_ALIGNED_BOOLEAN_OUTCOMES,
    FullGameProtocolError,
    _multikicker_offer,
    _MultikickerOffer,
    _optional_mana_cost,
    _RuntimePilot,
    offers_mana_ability,
)
from .counter_growth import saturated_self_counter, self_counter_progress
from .payment import _PaymentDecisions

# The engine's own tag for "choose a card to cast or play without paying for it". Picking one is
# a benefit to the chooser. Scored like a neutral target, every card of a free-cast choice such as
# Izzet Chemister's "Select up to one card to cast" came out negative, the pilot picked none, and
# then answered Yes to "Continue casting?" for ever (precon pod, 50000 decisions, no cast).
_FREE_PLAY_OUTCOMES = frozenset({"playforfree"})
_FREE_CAST_PROMPT = re.compile(r"Cast spell without paying its mana cost")
_EXILED_PLAY_PROMPT = re.compile(r"\APlay .+\?\Z")
_EXILED_PLAY_CONTINUE = "Continue playing the exiled cards?"
_PHYREXIAN_LIFE_PROMPT = re.compile(r"Pay (\d+) life instead of ")
_FREE_CAST_CONTINUE_PROMPT = re.compile(
    r"You can cast \d+ more spells? for free\. Continue casting"
)
_COPY_CAST_CONTINUE_PROMPT = re.compile(r"Continue to choose copies and cast\?")
_INFINITE_LOOP_PROMPT = re.compile(r"Draw game because of infinite looping\?")
# Lim-Dul's Vault: "As many times as you choose, you may pay 1 life, put those cards on the bottom
# of your library, then look at the top five cards." The pilot cannot judge the five cards it
# digs past, so it answered Yes every time (precon pod, plan seed 5: thousands of times, one game
# of nearly an hour). A seat stops after a few digs, like a player who does not find what it wants.
_LIFE_DIG_PROMPT = re.compile(r"Pay 1 life and look at the next 5 cards\?")
_LIFE_DIG_CAP = 3
# Wild Ricochet ("copy target instant or sorcery spell, you may choose new targets for the copy"):
# the engine asks "Change this 1 of 1 target: <spell>?" for every copy. The pilot said Yes and
# aimed the copy at another Wild Ricochet each time, so every copy made another copy and the
# stack grew without end (precon pod 031, plan seed 1, game seed 1: 6000 decisions at turn 21,
# 4363 spells alive, each priority window slower than the last). A seat re-aims a few copies a
# turn, like a player who has a reason to; the rest keep the targets they were copied with.
_RETARGET_PROMPT = re.compile(r"\AChange this \d+ of \d+ targets?: ")
_RETARGET_TURN_CAP = 4
# Two Enduring Scalelords ("whenever counters are put on another creature you control, you may put
# a +1/+1 counter on" it) trigger each other for as long as their seat says Yes, and the damage of
# Shalai and Hallar waits below them on the stack: the game never went on (duel seed 97962477). A
# player who may repeat a loop names a number (CR 732.2); a seat stops after this many per turn.
_MAY_TRIGGER_TURN_CAP = 50
_CONTINUE_SELECTION_LABEL = "continue the selection"

# A commander returned to hand costs no tax; the command zone is for the other destinations.
_COMMAND_INSTEAD_OF_HAND = re.compile(r"to (?:the )?command zone instead of your hand\?")
_LAST_IS_TOPMOST = re.compile(r"\b(?:your|of) library \(last (?:one )?chosen will be topmost\)")
_SHUFFLE_PROMPT = re.compile(r"\AShuffle your library\?\Z")
# A modal spell that prints a cost per mode (Tiered): "• Name — {3}{W} — effect".
# "Escalate {1}{W} (Pay this cost for each mode chosen beyond the first.)", "Escalate\u2014Tap ...".
_ESCALATE = re.compile(r"\bEscalate[ \u2014]+([^(\n.]+)")
_MODE_COST_LINE = re.compile(r"[\u2014\u2013-]\s*((?:\{[^{}]*\})+)\s*[\u2014\u2013-]\s*(.+)")
# "Choose a counter to remove from <name>": the pick among the counter types of a permanent that
# pays a "remove N counters" cost.
_COUNTER_KIND_PROMPT = re.compile(r"Remove an? .+ counter from an? permanent you control or ")
_COUNTER_CHOICE_PROMPT = re.compile(
    r"Choose a counter to remove from (?:<[^>]*>)?(?P<name>[^<\[]+)"
)
# The engine's convoke cost prompt: the "target" it asks for is a creature the actor pays
# with, not a permanent the effect acts on (#2053).
_CONVOKE_TAP_PROMPT = re.compile(r"to tap for convoke")


def _targets_own_spell(option: Mapping[str, object], own_ids: set[str]) -> bool:
    """Whether a stack-zone target option is the spell that is choosing its targets."""
    metadata = option.get("metadata")
    meta = metadata if isinstance(metadata, Mapping) else {}
    if meta.get("zone") != "stack":
        return False
    return bool({str(meta.get("object_id") or ""), str(meta.get("source_card_id") or "")} & own_ids)


# The outcomes XMage calls good, neutral aside: such a may-question is taken.
_GOOD_BOOLEAN_OUTCOMES = frozenset(
    {
        "addability",
        "becomecreature",
        "benefit",
        "benefit_to_controller",
        "boostcreature",
        "copy",
        "drawcard",
        "extraturn",
        "gainlife",
        "playforfree",
        "preventdamage",
        "protect",
        "putcardinplay",
        "putcreatureinplay",
        "putlandinplay",
        "putmanainpool",
        "redirectdamage",
        "regenerate",
        "transform",
        "untap",
        "vote",
        "win",
    }
)
# Outcomes that cost the seat something when the question offers nothing in return.
_COST_BOOLEAN_OUTCOMES = frozenset({"damage", "discard", "loselife", "losslife", "sacrifice"})
# Kicker, buyback, squad and replicate: XMage tags these offers "aidontuseit" too.
_OPTIONAL_COST_OFFER = re.compile(r"\A(?:pay (?!(?:\d+ )?life\b)(?!.* and )|kicker\b)")
_TWO_COSTS_PROMPT = re.compile(
    r"\botherwise\b|\bif you don't\b|\bor (?:lose|discard|sacrifice|pay)\b|\(no ="
)
# Something comes back for the cost, or the harm lands on somebody else.
_BENEFIT_CUE = re.compile(
    r"\A(?:pay (?!(?:\d+ )?life\b)|kicker\b)|\btarget\b|\bif you do\b|\bmill\b"
    r"|\b(?:that|defending|each) (?:player|opponent)\b"
    r"|\bwhen you do\b|\bthen draw\b|\band\b|\binstead\b|\bprevent\b|\bto (?:do|delay)\b"
    r"|\bdamage to (?!you\b)|\bassign\b|\bdeal combat damage\b"
)
# A neutral question that gets the seat a card, a permanent or a better aim.
_NEUTRAL_GAIN = re.compile(
    r"\bsearch (?:your|their) (?:library|graveyard|hand)\b|\b(?:on)?to the battlefield\b"
    r"|\bin(?:to)? play\b|\bcast\b|\bnew targets?\b|\battach\b|\byou may\b"
)


# Do it or lose the permanent: Mox Diamond's land, or Glint Hawk's returned artifact.
_KEEP_OR_LOSE = re.compile(r"\botherwise\b.*\bgoes to (?:\w+ ){0,2}graveyard\b")
_RETURN_TO_KEEP = re.compile(r"\Areturn (?:an?|another) .* to (?:its|their) owner's hand\?")
_SELF_MILL = re.compile(r"(?:\A|\byou may )mill\b")
_NEARLY_EMPTY_LIBRARY = 10
# Optional casting costs that take nothing the seat still needs: cards already in the
# graveyard, a reveal, or tapping for mana (the engine asks for waterbend before it knows that
# the seat can pay; a cast it cannot pay is taken back).
_SPARE_COST = re.compile(r"\A(?:collect evidence \d|behold an? |waterbend \{)")
# Optional casting costs that take a permanent: only a token counts as a spare one.
_TOKEN_COST = re.compile(
    r"\A(?:bargain\?|blight \d+\?|sacrifice a creature with power (?P<power>\d+) or greater\?)"
)


def _destroys_own(prompt: str, source_name: str) -> bool:
    facts = card_facts(source_name)
    text = f"{prompt}\n{facts.oracle_text if facts else ''}".casefold()
    own = r"\bdestroy (?:[\w-]+ ){0,4}?(?:creature|permanent|artifact|land|enchantment)s? you control\b"
    return re.search(rf"{own}|\bdestroy (?:this\b|\{{this\}})", text) is not None


def _has_spare_token(text: str, needed: str | None, actor: Mapping[str, object]) -> bool:
    board = actor.get("battlefield")
    tokens = [
        item
        for item in (board if isinstance(board, list) else [])
        if isinstance(item, dict) and item.get("is_token") is True
    ]
    if text.startswith("bargain"):
        return bool(tokens)
    return any(
        is_creature_entry(token) and creature_power(token) >= int(needed or 0) for token in tokens
    )


def _may_answer(
    outcome: str, prompt: str, actor: Mapping[str, object], source_name: str
) -> bool | None:
    """Yes, no, or None where neither the outcome nor the prompt settles a may-question.

    None is a real tie: the decision's seeded rng then chooses among the answers the engine
    offered, never any other.
    """
    text = re.sub(r"<[^>]*>", "", prompt).strip().casefold()
    if outcome in DECLINE_ALIGNED_BOOLEAN_OUTCOMES:
        return False
    library = actor.get("library_count")
    if _SELF_MILL.search(text) and isinstance(library, int) and library < _NEARLY_EMPTY_LIBRARY:
        return False
    if outcome in _GOOD_BOOLEAN_OUTCOMES:
        return True
    if outcome == "aidontuseit":
        # XMage's own "an automatic player must not take this".
        return _OPTIONAL_COST_OFFER.match(text) is not None
    if _KEEP_OR_LOSE.search(text) or (
        outcome in {"sacrifice", "returntohand"} and _RETURN_TO_KEEP.match(text)
    ):
        return True
    if outcome == "destroypermanent":
        return not _destroys_own(text, source_name)
    if _SPARE_COST.match(text):
        return True
    token_cost = _TOKEN_COST.match(text)
    if token_cost is not None:
        return _has_spare_token(text, token_cost["power"], actor)
    if _TWO_COSTS_PROMPT.search(text):
        return None
    if _BENEFIT_CUE.search(text):
        return True
    if outcome in _COST_BOOLEAN_OUTCOMES:
        return False
    return True if _NEUTRAL_GAIN.search(text) else None


class _ChoiceDecisions(_PaymentDecisions):
    def _decide_mulligan(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        options: list[dict[str, Any]],
        rng: random.Random,
    ) -> str:
        seat = runtime.binding.seat
        actor = self._actor(state)
        hand = actor.get("hand")
        if not isinstance(hand, list):
            raise FullGameProtocolError("mulligan requires actor hand visibility")
        cards = tuple(self._hand_action(card) for card in hand if isinstance(card, dict))
        # XMage gives one free mulligan above two seats unless the table overrides it.
        free = self.free_mulligans
        if free is None:
            free = 1 if self._player_count > 2 else 0
        keep, _score = runtime.pilot.should_keep_opening_hand(
            cards,
            mulligans=self._mulligan_count[seat],
            free_first=free > 0,
            commander_names=runtime.binding.commander_names,
            rng=rng,
        )
        if self._mulligan_count[seat] >= 3:
            # WS229 F-RULES-03 disposition: the cap overrides pilot discretion,
            # so the forced keep is a logged forced-move record, never silent.
            if not keep:
                _LOG.info(
                    "forced mulligan keep: seat=%s mulligans=%s pilot_wanted_mulligan=true",
                    seat,
                    self._mulligan_count[seat],
                )
            keep = True
        desired = "keep" if keep else "mulligan"
        chosen = self._option_by_type(options, desired)
        if desired == "mulligan":
            self._mulligan_count[seat] += 1
        return self._required_text(chosen, "option_id")

    def _decide_targets(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        request: dict[str, Any],
        options: list[dict[str, Any]],
        min_selections: int,
        max_selections: int,
        rng: random.Random,
    ) -> list[str]:
        context = request.get("context")
        structured_context = context if isinstance(context, dict) else {}
        # WS229 F-RULES-03 disposition: London-bottom routing is driven by
        # the bridge-supplied structured flag
        # (context.bottom_of_library_selection), never by prompt-text
        # heuristics. The flag is set only inside the native
        # putCardsOnBottomOfLibrary selection path.
        if structured_context.get("bottom_of_library_selection") is True:
            actor = self._actor(state)
            hand = actor.get("hand")
            if not isinstance(hand, list):
                raise FullGameProtocolError("London bottom decision requires actor hand visibility")
            legal_ids = {self._required_text(option, "option_id") for option in options}
            hand_ids = {
                self._required_text(card, "object_id") for card in hand if isinstance(card, dict)
            }
            # Two engine-native shapes share the bottom-selection path:
            # London mulligan bottoms cards FROM HAND (options are hand
            # cards), while library effects (e.g. Dig Through Time) order
            # looked-at LIBRARY cards (options are not hand cards). Only
            # the London shape uses opening-hand bottom valuation; library
            # bottom-ordering falls through to generic offered-option
            # ranking below (highest utility first: last chosen ends
            # bottommost, so the best card stays most accessible).
            if legal_ids and legal_ids <= hand_ids:
                count = min_selections
                card_actions = tuple(
                    self._hand_action(card) for card in hand if isinstance(card, dict)
                )
                selected = runtime.pilot.choose_bottom_cards(
                    card_actions,
                    count,
                    commander_names=runtime.binding.commander_names,
                )
                if not set(selected).issubset(legal_ids):
                    raise FullGameProtocolError("pilot bottom-card selection is not XMage-legal")
                return list(selected)

        if not options:
            return []
        source = request.get("source_object")
        if (
            isinstance(source, dict)
            and source.get("ability_type") == "spell"
            and needs_commander_target(
                str(source.get("source_name") or ""), state, spell_on_stack=True
            )
        ):
            # Cast outside a sorcery window, the spell only works against a commander.
            commanders = commander_creature_ids(state)
            options = [
                option
                for option in options
                if str((option.get("metadata") or {}).get("object_id", "")) in commanders
            ] or options
        if isinstance(source, dict):
            # A token aimed at an exile-and-suspend trigger kills the game; every other
            # creature, and passing on "up to one", stays open.
            source_name = str(source.get("source_name") or "")
            options = [
                option for option in options if not is_unsuspendable_target(source_name, option)
            ]
            # CR 115.5: a spell cannot target itself. XMage still lists the spell being cast among
            # "target instant or sorcery spell" (Wild Ricochet, Expansion), the pilot picked it,
            # and the copies of a Wild Ricochet aimed at itself copied one another for ever
            # (precon pod 031, plan seed 1, game seed 1: 6000 decisions at turn 21).
            if source.get("ability_type") == "spell":
                options = self._targets_the_discount_pays_for(state, source_name, options)
                own = {
                    str(source.get("source_object_id") or ""),
                    str(source.get("ability_original_id") or ""),
                } - {""}
                spared = [option for option in options if not _targets_own_spell(option, own)]
                if spared or min_selections == 0:
                    options = spared
            if not options and min_selections == 0:
                return []
        outcome = str((request.get("context") or {}).get("outcome", "neutral")).casefold()
        pilot_state = self._pilot_state(runtime, state)
        # Twin-stable target identities: (zone, zone_index) pins the same
        # physical card across fresh processes (identical zone-event
        # streams); occurrence fallback is content-keyed and order-free.
        # Raw engine ids never order or identify pilot inputs.
        raw_by_stable_id: dict[str, str] = {}
        occurrences: dict[str, int] = {}
        source_name = str(source.get("source_name") or "") if isinstance(source, dict) else ""
        actor_id = self._required_text(state, "actor_id")
        built: list[tuple[dict[str, object], PilotActionView]] = []
        for option in options:
            metadata = option.get("metadata")
            meta = metadata if isinstance(metadata, dict) else {}
            zone = meta.get("zone")
            zone_index = meta.get("zone_index")
            if (
                isinstance(zone, str)
                and zone
                and isinstance(zone_index, int)
                and not isinstance(zone_index, bool)
                and zone_index >= 0
            ):
                base = (
                    "target:"
                    f"{self._required_text(option, 'option_type')}:"
                    f"{str(option.get('label', 'target')).casefold()}:"
                    f"{zone}:{zone_index}"
                )
            else:
                base = (
                    "target:"
                    f"{self._required_text(option, 'option_type')}:"
                    f"{str(option.get('label', 'target')).casefold()}"
                )
            occurrence = occurrences.get(base, 0)
            occurrences[base] = occurrence + 1
            stable_id = f"{base}:{occurrence}"
            raw_by_stable_id[stable_id] = self._required_text(option, "option_id")
            built.append(
                (
                    option,
                    self._target_action(option, state, outcome).model_copy(
                        update={"action_id": stable_id}
                    ),
                )
            )
        # A gift ("target opponent draws a card", Humble Defector's "gains control of this
        # creature"): the opponent offered is the one that gets it, so it goes to the weakest,
        # not to the one a removal ranking would aim at. Gifts only ever offer opponents.
        gift = outcome == "drawcard" and all(
            action.metadata.get("target_is_player") is True and action.target_player_id != actor_id
            for _option, action in built
        )
        strongest = max((action.target_threat for _option, action in built), default=0.0)
        side = target_side(outcome, source_name)
        mixed = len({action.target_player_id == actor_id for _option, action in built}) > 1
        ranked: list[tuple[float, str, str]] = []
        for option, action in built:
            if gift:
                score = strongest - action.target_threat
            else:
                breakdown = runtime.pilot.evaluate_action(pilot_state, action)
                score = (
                    breakdown.total_utility
                    + self._target_alignment(action, state, outcome, source_name, mixed=mixed)
                    + target_object_bonus(
                        option,
                        state,
                        outcome,
                        own_stack_names=self._own_stack_names(runtime.binding.seat),
                        source_name=source_name,
                        prompt=str(request.get("prompt") or ""),
                    )
                )
                metadata = option.get("metadata")
                object_id = (metadata.get("object_id") if isinstance(metadata, dict) else None) or (
                    option.get("option_id")
                )
                found = permanent_owner(str(object_id), state)
                if side == "opponent" and found is not None:
                    score += commander_clock_bonus(found[1], found[0], state, actor_id, outcome)
            ranked.append((score, action.card_name, action.action_id))
        ranked.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
        by_score = ranked
        ranked = self._rank_convoke_cost(ranked, built, state, request)
        ranked = self._rank_own_land_sacrifice(ranked, built, state, outcome, request)
        idle_first = self._idle_tokens_for_tap_cost(built, state, request)
        ranked = self._rank_land_search(ranked, built, state, rng, max_selections)
        searched = ranked is not by_score
        if not searched:
            ranked = self._rank_plan_library_search(runtime, state, built, ranked)
            searched = ranked is not by_score
        ranked = self._rank_own_hand_discard(runtime, state, outcome, built, ranked)
        if not searched and ranked is by_score:
            ranked = self._equal_scores_by_rng(ranked, rng)
        if idle_first:
            # Stable: whatever is no idle token keeps the order it had.
            ranked = sorted(ranked, key=lambda item: idle_first.get(item[2], 2))
        if outcome == "tap" and taps_then_untaps(state):
            ranked = self._rank_tap_then_untap(ranked, built, state, request)

        if min_selections == max_selections == 1 and _LAST_IS_TOPMOST.search(
            str(request.get("prompt", ""))
        ):
            # Asked card by card, and each one goes on top of the last: the best card comes last.
            # On an opponent's library the plain order already buries it.
            ranked = ranked[::-1]

        if max_selections <= 0:
            return []
        if outcome in {"benefit", "benefit_to_controller"} | _FREE_PLAY_OUTCOMES:
            take = max_selections
        elif min_selections == 0:
            spare_own = self._only_own_targets_left_to_harm(built, state, request, outcome)
            take = 0 if spare_own or all(score < 0.0 for score, _label, _oid in ranked) else 1
        else:
            take = min_selections
        take = max(min_selections, min(max_selections, take))
        try:
            return [raw_by_stable_id[stable_id] for _score, _label, stable_id in ranked[:take]]
        except KeyError:
            raise FullGameProtocolError("pilot returned unknown stable target action") from None

    def _rank_convoke_cost(
        self,
        ranked: list[tuple[float, str, str]],
        built: list[tuple[dict[str, object], PilotActionView]],
        state: Mapping[str, object],
        request: Mapping[str, object],
    ) -> list[tuple[float, str, str]]:
        """A convoke tap is a cost, not a target: pay it with the least valuable creature.

        #2053, measured on the #1524 audit games: 54 of 104 convoke taps spent a strictly
        more valuable creature than the cheapest on offer (mean excess 5.1 entry-value
        units), up to the commander itself, because the target score rewards threat and
        the object bonus rewards value. Which creatures may pay is the engine's call;
        among the offered, the cheapest is the pick. An option whose object cannot be
        found keeps its place behind every priced one.
        """
        if _CONVOKE_TAP_PROMPT.search(str(request.get("prompt") or "")) is None:
            return ranked
        options_by_action = {action.action_id: option for option, action in built}

        def cost(entry: tuple[float, str, str]) -> float:
            option = options_by_action.get(entry[2])
            if option is None:
                return math.inf
            metadata = option.get("metadata")
            object_id = (metadata.get("object_id") if isinstance(metadata, dict) else None) or (
                option.get("option_id")
            )
            found = permanent_owner(str(object_id), state)
            return entry_value(found[1], state) if found is not None else math.inf

        return sorted(ranked, key=cost)

    @staticmethod
    def _rank_own_land_sacrifice(
        ranked: list[tuple[float, str, str]],
        built: list[tuple[dict[str, object], PilotActionView]],
        state: Mapping[str, object],
        outcome: str,
        request: Mapping[str, object],
    ) -> list[tuple[float, str, str]]:
        """When sacrificing an own land (e.g. Crop Rotation), sacrifice redundant colours first."""
        if len(built) < 2:
            return ranked
        prompt = str(request.get("prompt") or "").casefold()
        if outcome != "sacrifice" and "sacrifice a land" not in prompt:
            return ranked
        actor_id = str(state.get("actor_id") or "")
        lands: dict[str, dict[str, object]] = {}
        for option, action in built:
            meta = option.get("metadata")
            oid = (
                str(meta.get("object_id") or option.get("option_id") or "")
                if isinstance(meta, dict)
                else str(option.get("option_id") or "")
            )
            found = permanent_owner(oid, state)
            if found is None or found[0] != actor_id or not is_land_entry(found[1]):
                return ranked
            lands[action.action_id] = found[1]
        identity, have, demand = land_sacrifice_context(state)
        keys = {
            aid: land_sacrifice_key(item, state, have=have, demand=demand, identity=identity)
            for aid, item in lands.items()
        }
        if len(set(keys.values())) < 2:
            return ranked
        return sorted(
            ranked,
            key=lambda entry: (keys[entry[2]], entry[0], entry[1], entry[2]),
            reverse=True,
        )

    @staticmethod
    def _only_own_targets_left_to_harm(
        built: list[tuple[dict[str, object], PilotActionView]],
        state: Mapping[str, object],
        request: Mapping[str, object],
        outcome: str,
    ) -> bool:
        """Whether an optional harmful target could only go on the actor's own side (#2487).

        Only a true target ask: a cost or a choice among own objects is another matter.
        """
        context = request.get("context")
        source = request.get("source_object")
        if (
            request.get("decision_class") != "target"
            or not isinstance(context, dict)
            or context.get("targeted") is not True
            or not harms_an_own_target(
                outcome,
                str(source.get("source_name") or "") if isinstance(source, dict) else "",
                str(context.get("target_description") or ""),
            )
        ):
            return False
        actor_id = state.get("actor_id")
        for option, action in built:
            if action.metadata.get("target_is_player") is True:
                if action.target_player_id != actor_id:
                    return False
                continue
            metadata = option.get("metadata")
            object_id = metadata.get("object_id") if isinstance(metadata, dict) else None
            found = permanent_owner(str(object_id), state) if object_id else None
            if found is None or found[0] != actor_id:
                return False
        return True

    @staticmethod
    def _rank_tap_then_untap(
        ranked: list[tuple[float, str, str]],
        built: list[tuple[dict[str, object], PilotActionView]],
        state: Mapping[str, object],
        request: Mapping[str, object],
    ) -> list[tuple[float, str, str]]:
        """Tap an untapped opposing permanent, then untap an own tapped one (#2487).

        Stable within each group, so the ranking by value or threat still decides there.
        """
        context = request.get("context")
        description = context.get("target_description") if isinstance(context, dict) else None
        untap_target = str(description or "").casefold().startswith("another ")
        order: dict[str, int] = {}
        for option, action in built:
            metadata = option.get("metadata")
            object_id = metadata.get("object_id") if isinstance(metadata, dict) else None
            found = permanent_owner(str(object_id), state) if object_id else None
            if found is None:
                continue
            owner, item = found
            abilities = item.get("abilities")
            order[action.action_id] = tap_then_untap_order(
                own=owner == state.get("actor_id"),
                tapped=item.get("tapped") is True,
                land_or_mana_source=is_land_entry(item)
                or (
                    isinstance(abilities, list)
                    and any(offers_mana_ability(str(rule)) for rule in abilities)
                ),
                untap_target=untap_target,
            )
        return sorted(ranked, key=lambda item: order.get(item[2], 2))

    @staticmethod
    def _idle_tokens_for_tap_cost(
        built: list[tuple[dict[str, object], PilotActionView]],
        state: Mapping[str, object],
        request: Mapping[str, object],
    ) -> dict[str, int]:
        """The offered tokens a "tap N untapped ... you control" cost gives up for nothing.

        #2205, measured on the pinned engine: Shimmer Dragon's "Tap two untapped artifacts you
        control: Draw a card" tapped a mana source in 100 of 142 offers that also held two Clue
        or Food tokens. The three tokens have one entry value, so the tie-break decided, and Sol
        Ring is worth less than any of them. 0 is a token without a tap ability (Clue: tapped, it
        can still be cracked), 1 one whose own ability needs the tap (Food). Everything else is
        left out and keeps its rank: mana sources, creatures (an animated token too), token copies
        of a printed card, nontoken permanents, and any object whose facts the view does not
        state. Only the engine's offer is ordered; a targeting effect, a mana ability and a
        spell's cost are not touched.
        """
        source = request.get("source_object")
        context = request.get("context")
        if (
            request.get("decision_class") != "choose_object"
            or not isinstance(source, dict)
            or source.get("ability_type") != "activated_nonmana"
            or not isinstance(context, dict)
            or context.get("targeted") is not False
            or str(context.get("outcome", "")).casefold() != "tap"
        ):
            return {}
        idle: dict[str, int] = {}
        for option, action in built:
            metadata = option.get("metadata")
            object_id = metadata.get("object_id") if isinstance(metadata, dict) else None
            found = permanent_owner(str(object_id), state) if object_id else None
            if found is None or found[0] != state.get("actor_id"):
                continue
            item = found[1]
            abilities = item.get("abilities")
            if (
                item.get("is_token") is not True
                # A copy of a printed card (Howling Mine) can be worth more untapped.
                or card_facts(str(item.get("name") or "")) is not None
                or item.get("tapped") is not False
                or item.get("face_down") is not False
                or not isinstance(abilities, list)
                or item.get("ability_count") != len(abilities)
                or item.get("toughness") != 0  # an animated token is a creature
                or is_creature_entry(item)
                or is_land_entry(item)
                or item.get("producible_mana_colors")
                or any(offers_mana_ability(str(text)) for text in abilities)
            ):
                continue
            idle[action.action_id] = int(any("{t}" in str(text).casefold() for text in abilities))
        return idle

    @staticmethod
    def _equal_scores_by_rng(
        ranked: list[tuple[float, str, str]], rng: random.Random
    ) -> list[tuple[float, str, str]]:
        """Targets that score alike come in the seeded rng's order, not the name's.

        The ranking sorts by score, then card name, then id, so of two equal scores the name that
        sorts last went first: in 24 recorded games 191 of 772 target rankings had a tie between
        different cards, and the alphabet decided it (Quintorius over Plains, the same opponent
        permanent every time). A group is shuffled only when it holds different card names; the
        members are put in id order first, so the offer order does not matter, and the rng is the
        decision's own, so a twin run draws the same.
        """
        ordered: list[tuple[float, str, str]] = []
        for _score, tied in itertools.groupby(ranked, key=lambda item: round(item[0], 9)):
            group = list(tied)
            if len({item[1] for item in group}) > 1:
                group.sort(key=lambda item: item[2])
                rng.shuffle(group)
            ordered.extend(group)
        return ordered

    def _rank_own_hand_discard(
        self,
        runtime: _RuntimePilot,
        state: dict[str, object],
        outcome: str,
        built: list[tuple[dict[str, object], PilotActionView]],
        ranked: list[tuple[float, str, str]],
    ) -> list[tuple[float, str, str]]:
        """A discard from the actor's own hand gives up the card the hand values least.

        The generic ranking scores the offered cards as targets, and every card of a hand scored
        alike, so the one that sorted last by name went: in 24 recorded games Quintorius,
        History Chaser discarded the alphabetically last card 146 times of 146 (Inferno Titan
        among Field of Ruin and Fact or Fiction). The hand valuation of a London bottom (lands
        beyond the fourth are surplus, ramp and draw are cheap, dear cards are a liability) decides
        instead, with the lands on the battlefield counted into the land total.
        """
        if outcome != "discard":
            return ranked
        offered: dict[str, dict[str, object]] = {}
        for option, action in built:
            meta = option.get("metadata")
            if not isinstance(meta, dict) or meta.get("zone") != "hand":
                return ranked
            name, object_id = meta.get("name") or option.get("label"), meta.get("object_id")
            if not name or not object_id:
                return ranked
            offered[action.action_id] = {"name": str(name), "object_id": str(object_id)}
        if len(offered) < 2:
            return ranked
        actor = self._actor(state)
        hand = actor.get("hand")
        offered_objects = {card["object_id"] for card in offered.values()}
        held_back = [
            card
            for card in (hand if isinstance(hand, list) else [])
            if isinstance(card, dict) and str(card.get("object_id")) not in offered_objects
        ]
        views = [
            self._hand_action(card).model_copy(update={"action_id": stable_id})
            for stable_id, card in offered.items()
        ]
        extra_lands = lands_on_board(actor) + sum(
            1
            for card in held_back
            if (facts := card_facts(str(card.get("name") or ""))) is not None and facts.is_land
        )
        order = runtime.pilot.choose_bottom_cards(
            views,
            len(views),
            commander_names=runtime.binding.commander_names,
            extra_lands=extra_lands,
        )
        label = {stable_id: lab for _score, lab, stable_id in ranked}
        # Positive and falling, so an "up to" discard (take one unless every score is negative)
        # still discards.
        return [
            (float(len(order) - index), label[stable_id], stable_id)
            for index, stable_id in enumerate(order)
        ]

    @staticmethod
    def _rank_land_search(
        ranked: list[tuple[float, str, str]],
        built: list[tuple[dict[str, object], PilotActionView]],
        state: Mapping[str, object],
        rng: random.Random,
        max_selections: int,
    ) -> list[tuple[float, str, str]]:
        """A search of the library for lands is ranked by the colours the actor still needs.

        All the lands of one search scored alike, so the one that sorted last by name was taken:
        Swamp 79 times, Plains 64 and Island never in 24 recorded games (#989 phase 6).
        """
        names: dict[str, str] = {}
        for option, action in built:
            meta = option.get("metadata")
            if not isinstance(meta, dict) or meta.get("zone") != "library":
                return ranked
            name = str(meta.get("name") or option.get("label") or "")
            facts = card_facts(name)
            if facts is None or not facts.is_land:
                return ranked
            names[action.action_id] = name
        if len(set(names.values())) < 2:
            return ranked
        order = choose_lands_to_fetch(
            list(names.values()), state, rng, count=max(1, max_selections)
        )
        position = {name: index for index, name in enumerate(dict.fromkeys(order))}
        return sorted(ranked, key=lambda item: position.get(names.get(item[2], ""), len(position)))

    @staticmethod
    def _rank_plan_library_search(
        runtime: _RuntimePilot,
        state: Mapping[str, object],
        built: list[tuple[dict[str, object], PilotActionView]],
        ranked: list[tuple[float, str, str]],
    ) -> list[tuple[float, str, str]]:
        """Rank engine-offered library targets by the pilot's pre-indexed DeckPlan.

        Strictly reorders already-legal XMage options using only the acting seat's
        visible zones (hand, battlefield, command, graveyard) plus precomputed plan
        priorities (completing combos > combo pieces > tutor priorities > other).
        """
        if not getattr(runtime.pilot, "_plan_active", False) or len(built) < 2:
            return ranked
        names: dict[str, str] = {}
        for option, action in built:
            meta = option.get("metadata")
            if not isinstance(meta, dict) or meta.get("zone") != "library":
                return ranked
            name = str(meta.get("name") or option.get("label") or "")
            names[action.action_id] = name

        actor_id = str(state.get("actor_id") or "")
        actor_seat = state.get("seat")
        visible: set[str] = set()
        players = state.get("players")
        if isinstance(players, list):
            for player in players:
                if not isinstance(player, Mapping):
                    continue
                is_actor = (
                    str(player.get("player_id") or "") == actor_id
                    if actor_id
                    else (actor_seat is not None and player.get("seat") == actor_seat)
                )
                if not is_actor:
                    continue
                for zone in ("hand", "battlefield", "command", "graveyard"):
                    items = player.get(zone)
                    if not isinstance(items, list):
                        continue
                    for item in items:
                        if isinstance(item, Mapping):
                            raw_name = item.get("name")
                            if isinstance(raw_name, str) and raw_name:
                                norm = _norm_plan_name(raw_name)
                                if norm:
                                    visible.add(norm)
        visible_folded = frozenset(visible)
        ranks = {
            aid: runtime.pilot.plan_library_search_rank(card_name, visible_folded)
            for aid, card_name in names.items()
        }
        if not any(rank != (0, 0) for rank in ranks.values()):
            return ranked
        return sorted(
            ranked,
            key=lambda item: (*ranks.get(item[2], (0, 0)), item[0], item[1], item[2]),
            reverse=True,
        )

    def _decide_semantic_option(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        options: list[dict[str, Any]],
        rng: random.Random,
    ) -> str:
        if not options:
            raise FullGameProtocolError("semantic decision has no legal options")
        pilot_state = self._pilot_state(runtime, state)
        # Twin-stable identities (same pattern as priority/targets).
        raw_by_stable_id: dict[str, str] = {}
        occurrences: dict[str, int] = {}
        actions: list[PilotActionView] = []
        for option in options:
            base = f"semantic:{str(option.get('label', 'option')).casefold()}"
            occurrence = occurrences.get(base, 0)
            occurrences[base] = occurrence + 1
            stable_id = f"{base}:{occurrence}"
            raw_by_stable_id[stable_id] = self._required_text(option, "option_id")
            actions.append(
                self._semantic_action(option).model_copy(update={"action_id": stable_id})
            )
        decision = runtime.pilot.choose_action(pilot_state, actions, rng)
        if decision.selected_action_id is None:
            raise FullGameProtocolError("Commander Lab pilot returned no semantic option")
        selected_id = self._among_equal_scores(runtime, decision, actions, rng)
        try:
            raw_id = raw_by_stable_id[selected_id]
        except KeyError:
            raise FullGameProtocolError("pilot returned unknown stable semantic option") from None
        return self._require_offered(raw_id, options, "semantic option")

    @staticmethod
    def _among_equal_scores(
        runtime: _RuntimePilot,
        decision: PilotDecision,
        actions: list[PilotActionView],
        rng: random.Random,
    ) -> str:
        """The pilot's pick, or the rng's pick among the options that tie with it.

        A deterministic pilot breaks a tie of score and mana cost by the largest action id, which
        for a semantic option is its label: of two modes or two triggers that score alike the one
        that sorts last went first (24 recorded games: 48 of 207 trigger orders, 17 of 48 modes,
        32 of 626 colour picks, all 3 replacement effects). Only a tie between different labels is
        opened; a pilot that plays by a temperature already chooses at random.
        """
        chosen = str(decision.selected_action_id)
        pilot = runtime.pilot
        if (
            pilot.config.mode != PilotDecisionMode.DETERMINISTIC
            or decision.selected_utility is None
        ):
            return chosen
        precision = pilot.policy.precision
        cost = {action.action_id: action.mana_cost for action in actions}
        best = (round(decision.selected_utility, precision), cost.get(chosen))
        tied = sorted(
            action_id
            for action_id, utility in decision.candidates
            if (round(utility, precision), cost.get(action_id)) == best
        )
        if len({action_id.rpartition(":")[0] for action_id in tied}) < 2:
            return chosen
        return rng.choice(tied)

    def _decide_mode(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        options: list[dict[str, Any]],
        rng: random.Random,
        min_selections: int = 1,
        *,
        prompt: str = "",
        source_object: object = None,
    ) -> str | None:
        """Modal choice with native target-availability ranking.

        The bridge projects per-mode ``mode_targets_available`` from the
        engine's own ``Target.canChoose`` verdict and, per CR 700.2a, offers
        only choosable modes whenever at least one is (F-35). Modes explicitly
        lacking targets are still depreferred here, for older transcripts;
        unknown/absent flags mean no filtering and the engine stays the
        authority. When every mode lacks targets the bridge lists them all,
        the pilot still chooses (transcript agency), and the bridge maps the
        doomed cast to pass via its no-viable-mode flag.
        """
        if not options:
            raise FullGameProtocolError("mode decision has no legal options")
        viable = [
            option
            for option in options
            if not isinstance(option.get("metadata"), dict)
            or option["metadata"].get("mode_targets_available") is not False
        ]
        # A "choose one or more" sweep (Farewell) is chosen mode by mode, the
        # way a player reads it: take the sweeps that cost the table more than
        # the actor and stop (an empty answer, offered once the minimum is
        # met) when none is left. Any mode that is not such a sweep keeps the
        # pilot's own choice.
        candidates = self._payable_modes(runtime, state, viable or options, prompt, source_object)
        if min_selections == 0 and self._escalation_cannot_be_paid(state, options, source_object):
            return None
        actor_id = str(state.get("actor_id") or "")
        nets = [
            sweep_mode_net(str(option.get("label", "")), state, actor_id) for option in candidates
        ]
        if candidates and all(net is not None for net in nets):
            ranked = sorted(
                zip(nets, candidates, strict=True),
                key=lambda pair: (-float(pair[0] or 0.0), str(pair[1].get("label", "")).casefold()),
            )
            best_net, best = ranked[0]
            if min_selections == 0 and float(best_net or 0.0) <= 0.0:
                return None
            return self._required_text(best, "option_id")
        # #2053: when every mode's worth is a board sum the pilot can price (a token of a
        # printed size, a counter on each creature it controls), the priced mode wins --
        # the semantic ranking reads both shapes as the same flat role and took the token
        # on boards of 11-17 creatures (audit I022/I224). A mode it cannot price, or an
        # exact tie, keeps the semantic choice.
        values = [
            mode_board_value(str(option.get("label", "")), state, actor_id) for option in candidates
        ]
        if candidates and all(value is not None for value in values):
            priced = [float(value) for value in values if value is not None]
            best_value = max(priced)
            if priced.count(best_value) == 1:
                return self._required_text(candidates[priced.index(best_value)], "option_id")
        return self._decide_semantic_option(runtime, state, candidates, rng)

    @staticmethod
    def _source_id(source_object: object) -> str:
        if not isinstance(source_object, dict):
            return ""
        return str(source_object.get("source_object_id") or "")

    def _judged_boolean(
        self,
        runtime: _RuntimePilot,
        state: dict[str, object],
        prompt: str,
        source_object: object,
        ordered: tuple[str, tuple[str, ...]] | None,
    ) -> bool | None:
        """The answer to a may-question whose sense the prompt settles, else ``None`` (#2487).

        The engine tags both questions "benefit", so Yes was said to each: a commander went to
        the command zone instead of the hand, and the cards just put in order were shuffled away.
        """
        text = re.sub(r"<[^>]+>", "", prompt)
        if _COMMAND_INSTEAD_OF_HAND.search(text):
            return False
        if (
            _SHUFFLE_PROMPT.match(text)
            and ordered is not None
            and ordered[0] == self._source_id(source_object)
        ):
            return self._all_poor_cards(runtime, state, ordered[1])
        return None

    def _all_poor_cards(
        self, runtime: _RuntimePilot, state: dict[str, object], names: tuple[str, ...]
    ) -> bool:
        """Whether the pilot's hand valuation puts every card below a plain spell.

        A card the catalog does not know has no value and so is not called poor.
        """
        actor = self._actor(state)
        hand = actor.get("hand")
        lands = lands_on_board(actor) + sum(
            1
            for card in (hand if isinstance(hand, list) else [])
            if isinstance(card, dict)
            and (facts := card_facts(str(card.get("name") or ""))) is not None
            and facts.is_land
        )
        for name in names:
            if card_facts(name) is None:
                return False
            view = self._hand_action({"object_id": name, "name": name})
            value = runtime.pilot.opening_card_value(
                view, runtime.binding.commander_names, land_count=lands + 1
            )
            if value >= view.floor_value + view.immediate_impact:
                return False
        return bool(names)

    def _escalation_cannot_be_paid(
        self, state: dict[str, object], options: list[dict[str, object]], source_object: object
    ) -> bool:
        """Whether one more mode of an escalate spell asks for more than the seat has.

        The engine offers every mode and takes the cost afterwards; when it cannot be paid the
        whole spell fails (Collective Effort with all three modes and one untapped creature).
        """
        if not isinstance(source_object, dict):
            return False
        facts = card_facts(str(source_object.get("source_name") or ""))
        found = _ESCALATE.search(facts.oracle_text) if facts is not None else None
        if facts is None or found is None:
            return False
        # The modes that are not on offer any more: chosen already, or without a target.
        extra = facts.oracle_text.count("\u2022") - len(options)
        if extra < 1:
            return False
        actor = self._actor(state)
        cost = found[1].casefold()
        if cost.startswith("{"):
            return self._cost_cannot_be_paid(state, cost.upper() * extra, source_object)
        if "discard a card" in cost:
            # The spell is on the stack by now, every card left in hand can go.
            return len(_items(actor.get("hand"))) < extra
        if "tap an untapped creature" in cost:
            ready = [
                item
                for item in _items(actor.get("battlefield"))
                if item.get("tapped") is not True and is_creature_entry(item)
            ]
            return len(ready) < extra
        return False

    def _payable_modes[Option: Mapping[str, object]](
        self,
        runtime: _RuntimePilot,
        state: dict[str, object],
        options: list[Option],
        prompt: str,
        source_object: object,
    ) -> list[Option]:
        """The modes whose printed cost on top of the spell's own fits the visible mana (#2487).

        All modes stay when the prompt prints no costs or none would be left.
        """
        costs: dict[str, int] = {}
        for line in re.split(r"<br\s*/?>", prompt):
            found = _MODE_COST_LINE.search(html.unescape(re.sub(r"<[^>]+>", "", line)))
            if found:
                text = found.group(2).strip().casefold().rstrip(".")
                costs[text] = mana_symbols(found.group(1).casefold())
        if not costs or not isinstance(source_object, dict):
            return options
        # The engine's own cost of the cast (tax included) where the pilot still knows it.
        source = str(source_object.get("source_object_id") or "")
        reported = self._priority_cost_facts.get(runtime.binding.seat, {}).get(source)
        base = self._spell_base_cost(source_object) if reported is None else reported
        budget = self._mana_budget(state)
        kept = [
            option
            for option in options
            if (cost := costs.get(str(option.get("label", "")).strip().casefold().rstrip(".")))
            is None
            or base + cost <= budget
        ]
        return kept or options

    def _decide_boolean(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        options: list[dict[str, Any]],
        context: dict[str, Any],
        rng: random.Random,
        *,
        prompt: str = "",
        source_object: Any = None,
    ) -> str:
        if not options:
            raise FullGameProtocolError("boolean decision has no legal options")
        offered = list(options)
        outcome = str(context.get("outcome", "neutral")).casefold()
        values: dict[str, bool] = {}
        for option in options:
            metadata = option.get("metadata")
            value = metadata.get("value") if isinstance(metadata, dict) else None
            if not isinstance(value, bool):
                raise FullGameProtocolError("boolean option is missing explicit boolean value")
            values[self._required_text(option, "option_id")] = value
        ordered = self._ordered_top.pop(runtime.binding.seat, None)
        judged = self._judged_boolean(runtime, state, prompt, source_object, ordered)
        if judged is not None:
            self._selection_reopened.discard(runtime.binding.seat)
            self._boolean_repeat.pop(runtime.binding.seat, None)
            wanted = next((raw for raw, value in values.items() if value is judged), None)
            if wanted is not None:
                return self._require_offered(wanted, offered, "boolean decision")
        # Multikicker-chain guard (liveness only, no may-semantics). Only the
        # engine's multikicker offer repeats: its own affordability check
        # covers one payment, so KickerAbility re-asks "Pay N times ..." with
        # N = previous N + 1 for as long as the pilot says Yes. Counting is
        # therefore scoped to that chain -- same ability, same outcome, the
        # next ordinal -- and the affirmative option is withheld only once the
        # pilot's own visible mana cannot fund another payment. Every other
        # decision (a different ability, outcome, ordinal, a No, or a prompt
        # with no ordinal at all) resets the count, and a prompt the Lab cannot
        # parse is never capped: the Lab never decides a discretionary choice
        # for a player (F-RULES-03).
        seat = runtime.binding.seat
        # Phyrexian-life guard (legality, #920). ManaCostsImpl asks once per
        # Phyrexian symbol, "Pay 2 life instead of {B}?", and tests every ask
        # against the life total as it stands before any of them is paid, so
        # at 2 life both asks of {B/P}{B/P} (Lashwrithe's Equip) are offered
        # although CR 119.4 lets a player pay no more life than they have. A
        # second Yes then leaves an unpayable PayLifeCost and the engine
        # fails the whole activation. The life the earlier Yes answers of
        # this payment already promised is therefore taken off before the next
        # Yes is offered. The asks of one payment are consecutive, so any
        # other prompt (and, in ``decide``, any other decision class) starts
        # the count over.
        life_prompt = _PHYREXIAN_LIFE_PROMPT.match(prompt)
        life_promised = 0
        life_yes_blocked = False
        if life_prompt is None:
            self._phyrexian_life_promised.pop(seat, None)
        else:
            life_promised = self._phyrexian_life_promised.get(seat, 0)
            life = self._actor(state).get("life")
            life_yes_blocked = isinstance(life, int | float) and (
                life < life_promised + int(life_prompt.group(1))
            )
        offer = _multikicker_offer(prompt)
        optional_cost = _optional_mana_cost(prompt)
        native_cost = context.get("optional_mana_cost")
        native_resolution_cost = (
            native_cost
            if context.get("optional_mana_cost_scope") == "effect_resolution"
            and isinstance(native_cost, str)
            and re.fullmatch(r"(?:\{(?:\d+|[WUBRGC])\})+", native_cost)
            else None
        )
        known_mana_cost = bool(
            optional_cost and re.fullmatch(r"(?:\{(?:\d+|[WUBRGC])\})+", optional_cost)
        )
        chain_key = (self._boolean_source_key(source_object), outcome)
        prior = self._boolean_repeat.get(seat)
        answered_yes = 0
        cap: int | None = (
            self._boolean_yes_cap(
                offer, self._actor(state), source_object, seat=seat, known_mana_cost=known_mana_cost
            )
            if offer is not None
            else None
        )
        if (
            offer is not None
            and prior is not None
            and prior[0] == chain_key
            and prior[1] == offer.ordinal - 1
        ):
            answered_yes = prior[2]
        dig_key = self._boolean_source_key(source_object)
        dug = 0
        if _LIFE_DIG_PROMPT.match(prompt):
            prior_dig = self._life_dig_yes.get(seat)
            dug = prior_dig[1] if prior_dig is not None and prior_dig[0] == dig_key else 0
        dig_yes_blocked = dug >= _LIFE_DIG_CAP
        # Optional-cost guard (payment, #989 phase 5b). The engine asks "Pay Kicker {3}{B} ?" after
        # checking that one cost, not that cost on top of the spell, and a "you may pay" trigger
        # after the same single check. A Yes the seat's own mana provably cannot fund only cancels
        # the payment, and the spell is not cast either (the unkicked Nullpriest of Oblivion
        # stayed in hand). Cost text the model cannot read is never withheld.
        cost_yes_blocked = (
            native_resolution_cost is None
            and optional_cost is not None
            and (
                self._extra_cost_failed_before(seat, state, source_object)
                or self._cost_cannot_be_paid(
                    state,
                    optional_cost * (offer.ordinal if offer is not None else 1),
                    source_object,
                )
            )
        )
        trigger_key = None
        if (
            isinstance(source_object, dict)
            and source_object.get("ability_type") == "triggered_nonmana"
        ):
            trigger_key = (self._boolean_source_key(source_object), prompt)
        trigger_turn, trigger_yes = self._may_trigger_yes.get(seat, (None, Counter()))
        if trigger_turn != state.get("turn_number"):
            trigger_yes = Counter()
        loop_yes_blocked = (
            trigger_key is not None and trigger_yes[trigger_key] >= _MAY_TRIGGER_TURN_CAP
        )
        yes_withheld = (
            loop_yes_blocked
            or life_yes_blocked
            or dig_yes_blocked
            or cost_yes_blocked
            or (cap is not None and answered_yes >= cap)
        )
        selectable = [
            option
            for option in options
            if not (values[self._required_text(option, "option_id")] and yes_withheld)
        ]
        # Free-cast retry guard (liveness only, #816/#817). XMage's
        # castMultipleWithAttributeForFree keeps a card whose free cast was
        # reversed (no legal target) and, for a non-computer player, re-asks
        # "Continue casting?" forever. A cast prompt this seat already
        # answered Yes to, followed by "Continue casting?", failed to cast;
        # the identical cast prompt is not offered Yes again this turn.
        turn = state.get("turn_number")
        attempt = self._exiled_play_attempt.pop(seat, None)
        play_key = None
        if (
            outcome == "playforfree"
            and isinstance(source_object, dict)
            and isinstance(state.get("game_id"), str)
            and state.get("game_id")
            and isinstance(state.get("actor_id"), str)
            and state.get("actor_id")
            and type(turn) is int
        ):
            source_id = source_object.get("source_object_id")
            ability_id = source_object.get("ability_original_id")
            if (
                isinstance(source_id, str)
                and source_id
                and isinstance(ability_id, str)
                and ability_id
            ):
                try:
                    digest = hashlib.sha256(
                        json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
                    ).hexdigest()
                except (TypeError, ValueError):
                    pass
                else:
                    play_key = (
                        state["game_id"],
                        state["actor_id"],
                        source_id,
                        turn,
                        ability_id,
                        digest,
                    )
        exiled_play_stalled = (
            prompt == _EXILED_PLAY_CONTINUE
            and play_key is not None
            and attempt == play_key
            and False in values.values()
        )
        failed_turn, failed = self._free_cast_failed.get(seat, (None, set()))
        if failed_turn != turn:
            failed = set()
        if _FREE_CAST_PROMPT.match(prompt) and prompt in failed:
            kept = [o for o in selectable if not values[self._required_text(o, "option_id")]]
            if kept:
                selectable = kept
                self._free_cast_refused[seat] = turn
                _LOG.info("free-cast guard: %s already failed this turn; declining", prompt)
        elif (
            _FREE_CAST_CONTINUE_PROMPT.match(prompt)
            and seat in self._free_cast_refused
            and self._free_cast_refused[seat] == turn
        ):
            # The refused retry above would be re-offered by the engine for as
            # long as this seat keeps saying Yes to "Continue casting?".
            del self._free_cast_refused[seat]
            kept = [o for o in selectable if not values[self._required_text(o, "option_id")]]
            if kept:
                selectable = kept
        # Copy-cast retry guard (liveness only). Mizzix's Mastery's overload loop
        # removes a copied card only when one was chosen, then asks "Continue to
        # choose copies and cast?" for as long as cards remain. A seat that just
        # chose none would be asked the same question again with the same answer,
        # so a Yes only restarts the loop without end; the chain ends here.
        if _COPY_CAST_CONTINUE_PROMPT.match(prompt) and seat in self._copy_cast_declined:
            self._copy_cast_declined.discard(seat)
            kept = [o for o in selectable if not values[self._required_text(o, "option_id")]]
            if kept:
                selectable = kept
        # Running-selection guard (liveness only). Once a seat picks no further creature, Slaughter
        # the Strong asks "End the selection" or "Continue the selection"; Continue only reopens the
        # pick, which this seat has just declined, so the selection ends here.
        # The same ask straight after a "Continue" (no pick in between) means nothing is left to
        # pick: Slaughter the Strong with every creature within the power already chosen asked
        # "Continue the selection" 50000 times (plan seed 6, game seed 206, pod 039).
        if seat in self._selection_ended or seat in self._selection_reopened:
            self._selection_ended.discard(seat)
            self._selection_reopened.discard(seat)
            kept = [o for o in selectable if values[self._required_text(o, "option_id")]]
            if kept:
                selectable = kept
        # Infinite-loop guard (liveness only). After fifteen turns of the stack that never empties
        # XMage asks every player in range "Draw game because of infinite looping?" and re-asks every
        # fifteen rounds after a No. Flourishing Defenses ("may" create an Elf Warrior for each -1/-1
        # counter) against Blowfly Infestation (a -1/-1 counter on the new token) looped 50000
        # decisions with a stack of 199 abilities, answered No each time (plan seed 1, game seed
        # 401, pod 017). Keep that agreement unless a known self-counter decline has
        # reduced the queue or improved capped body utility. Later refusals need more progress.
        progress_draw = False
        draw_progress = (
            self_counter_progress(state) if _INFINITE_LOOP_PROMPT.match(prompt) else None
        )
        game_id = state.get("game_id")
        declined = self._counter_growth_declines.get(seat)
        refused = self._counter_draw_refusals.get(seat)
        if (
            False in values.values()
            and isinstance(game_id, str)
            and game_id.strip()
            and type(turn) is int
            and draw_progress is not None
            and declined is not None
            and declined[0] == game_id
            and declined[1] == turn
            and (draw_progress[0] < declined[2] or draw_progress[1] > declined[3])
            and (
                refused is None
                or refused[0] != game_id
                or refused[1] != turn
                or draw_progress[0] < refused[2]
                or draw_progress[1] > refused[3]
            )
        ):
            progress_draw = True
        if _INFINITE_LOOP_PROMPT.match(prompt) and not progress_draw:
            kept = [o for o in selectable if values[self._required_text(o, "option_id")]]
            if kept:
                selectable = kept
        # Counter-kind guard (legality). Ion Storm's "remove a +1/+1 counter or remove a charge
        # counter" asks which kind to pay with; the cost fails unless a permanent holds that kind,
        # so only the kind the seat can pay is offered (the permanent is picked to match).
        paying_kind = self._paying_counter_kind(seat, state)
        if paying_kind is not None and _COUNTER_KIND_PROMPT.match(prompt):
            kept = [
                o
                for o in selectable
                if counter_cost_kinds(str(o.get("label", ""))) == (paying_kind,)
            ]
            if kept:
                selectable = kept
        # Re-target guard (liveness only): after a few re-aimed copies this turn the seat keeps the
        # targets (CR 707.10c: a copy keeps its original targets unless its controller changes them).
        retarget = _RETARGET_PROMPT.match(prompt) is not None
        retargeted_turn, retargeted = self._retarget_yes.get(seat, (None, 0))
        if retargeted_turn != turn:
            retargeted = 0
        retarget_blocked = retarget and retargeted >= _RETARGET_TURN_CAP
        if retarget_blocked:
            kept = [o for o in selectable if not values[self._required_text(o, "option_id")]]
            if kept:
                selectable = kept
        if selectable and len(selectable) != len(options):
            if retarget_blocked:
                _LOG.info(
                    "re-target guard: %d copies re-aimed this turn; keeping the targets of %r",
                    retargeted,
                    prompt,
                )
            elif life_yes_blocked:
                _LOG.info(
                    "phyrexian life guard: %d life already promised in this payment; declining %r",
                    life_promised,
                    prompt,
                )
            elif loop_yes_blocked:
                _LOG.info(
                    "may-trigger guard: %d times this turn; declining %r",
                    _MAY_TRIGGER_TURN_CAP,
                    prompt,
                )
            elif dig_yes_blocked:
                _LOG.info(
                    "life-dig guard: %d consecutive digs for %s; declining %r",
                    dug,
                    dig_key or "<unidentified source>",
                    prompt,
                )
            elif cost_yes_blocked:
                _LOG.info(
                    "optional-cost guard: the seat's mana cannot pay %s on top of the cost it "
                    "already owes; declining %r",
                    optional_cost,
                    prompt,
                )
            elif cap is not None:
                _LOG.info(
                    "multikicker guard: %d consecutive yes payments for %s/%s reached the "
                    "cap %d funded by the pilot's visible mana; declining",
                    answered_yes,
                    chain_key[0] or "<unidentified source>",
                    outcome,
                    cap,
                )
            options = selectable
        actions: list[PilotActionView] = []
        raw_by_stable_id: dict[str, str] = {}
        paid_cast_shortfall = self._paid_cast_mana_shortfall(state, prompt)
        native_cost_shortfall = native_resolution_cost is not None and self._cost_cannot_be_paid(
            state, native_resolution_cost
        )
        saturated = False in values.values() and saturated_self_counter(
            state, source_object, prompt
        )
        wanted_answer = (
            False
            if paid_cast_shortfall
            or native_cost_shortfall
            or saturated
            or progress_draw
            or exiled_play_stalled
            else _may_answer(
                outcome,
                prompt,
                self._actor(state),
                str(source_object.get("source_name") or "")
                if isinstance(source_object, dict)
                else "",
            )
        )
        for option in options:
            value = values[self._required_text(option, "option_id")]
            aligned = value is wanted_answer
            # Twin-stable: boolean value words are Rules-visible content.
            stable_id = f"boolean:{value}"
            raw_by_stable_id[stable_id] = self._required_text(option, "option_id")
            actions.append(
                PilotActionView(
                    action_id=stable_id,
                    action_kind="card",
                    card_name=str(option.get("label", value)),
                    floor_value=0.8 if aligned else 0.35,
                    immediate_impact=0.45 if aligned else 0.15,
                    metadata={"boolean_value": value, "decision_outcome": outcome},
                )
            )
        if wanted_answer is None and len(actions) > 1:
            # A real tie: the decision's seeded rng answers, not the order of the action ids.
            selected_id: str | None = rng.choice(sorted(raw_by_stable_id))
            _LOG.info("UNDECIDED_OUTCOME: %s for %r; the seeded rng answers", outcome, prompt)
        else:
            selected_id = runtime.pilot.choose_action(
                self._pilot_state(runtime, state), actions, rng
            ).selected_action_id
        if selected_id is None:
            raise FullGameProtocolError("Commander Lab pilot returned no boolean decision")
        try:
            raw_id = raw_by_stable_id[selected_id]
        except KeyError:
            raise FullGameProtocolError("pilot returned unknown stable boolean option") from None
        if (
            not values[raw_id]
            and isinstance(game_id, str)
            and game_id.strip()
            and type(turn) is int
        ):
            if saturated:
                progress = self_counter_progress(state)
                if progress is not None:
                    self._counter_growth_declines[seat] = (game_id, turn, *progress)
            if progress_draw and draw_progress is not None:
                self._counter_draw_refusals[seat] = (game_id, turn, *draw_progress)
        if _FREE_CAST_PROMPT.match(prompt):
            self._free_cast_last_yes[seat] = prompt if values[raw_id] else None
        elif _FREE_CAST_CONTINUE_PROMPT.match(prompt):
            last_yes = self._free_cast_last_yes.pop(seat, None)
            if last_yes is not None:
                failed.add(last_yes)
        self._free_cast_failed[seat] = (turn, failed)
        if _EXILED_PLAY_PROMPT.fullmatch(prompt) and values[raw_id] and play_key is not None:
            self._exiled_play_attempt[seat] = play_key
        if trigger_key is not None and values[raw_id]:
            trigger_yes[trigger_key] += 1
            self._may_trigger_yes[seat] = (turn, trigger_yes)
        if retarget and values[raw_id]:
            self._retarget_yes[seat] = (turn, retargeted + 1)
        if _LIFE_DIG_PROMPT.match(prompt) and values[raw_id]:
            self._life_dig_yes[seat] = (dig_key, dug + 1)
        if life_prompt is not None and values[raw_id]:
            self._phyrexian_life_promised[seat] = life_promised + int(life_prompt.group(1))
        if offer is None:
            # Not a repeating offer: it is a single discretionary question, so
            # it clears any chain and is never capped.
            self._boolean_repeat.pop(seat, None)
        else:
            self._boolean_repeat[seat] = (
                chain_key,
                offer.ordinal,
                (answered_yes + 1) if values[raw_id] else 0,
            )
            if isinstance(source_object, dict) and offer.per_payment and known_mana_cost:
                source = str(source_object.get("source_object_id") or "")
                if source:
                    commitments = self._optional_mana_commitments.setdefault(seat, {})
                    if offer.ordinal == 1:
                        commitments.clear()
                        commitments[source] = (0, 0)
                    previous = commitments.get(source)
                    if values[raw_id] and previous is not None and previous[1] == offer.ordinal - 1:
                        commitments[source] = (previous[0] + offer.per_payment, offer.ordinal)
        chosen_label = next(
            (
                str(option.get("label", ""))
                for option in offered
                if option.get("option_id") == raw_id
            ),
            "",
        )
        if chosen_label.casefold() == _CONTINUE_SELECTION_LABEL:
            self._selection_reopened.add(seat)
        else:
            self._selection_reopened.discard(seat)
        return self._require_offered(raw_id, offered, "boolean decision")

    @staticmethod
    def _boolean_source_key(source_object: Any) -> str:
        """Identity of the ability a may-prompt came from.

        ``ability_original_id`` is the engine's original (card-definition)
        identity, identical in every process that casts the same card, so
        chain memory does not depend on a per-instance object id. A source
        reporting no original id falls back to its Rules-visible name, and
        only when neither is reported to the engine's per-instance
        ``source_object_id``; that last fallback only ever discriminates a
        chain against the immediately preceding decision in this same
        process, so it cannot desynchronize twins.
        """
        if not isinstance(source_object, dict):
            return ""
        original = str(source_object.get("ability_original_id") or "").strip()
        if original:
            return f"original:{original}"
        name = str(source_object.get("source_name") or "").strip()
        if name:
            return f"name:{name.casefold()}"
        instance = str(source_object.get("source_object_id") or "").strip()
        return f"instance:{instance}" if instance else ""

    def _boolean_yes_cap(
        self,
        offer: _MultikickerOffer,
        actor: dict[str, Any],
        source_object: object = None,
        *,
        seat: int | None = None,
        known_mana_cost: bool = True,
    ) -> int:
        """How many multikicker payments the pilot's mana can fund in all.

        The engine's affordability check covers a single payment, so the Lab
        reads the pilot-visible total instead: available mana less the cost of
        the spell itself, divided by what one payment of the cost the prompt
        prints is worth. The spell's own cost is paid out of the same mana, so
        leaving it out let a chain promise more payments than the mana could
        fund and the whole cast was reversed at the payment. A prompt that
        prints no mana symbol states no per-payment value to divide by, so one
        further payment is assumed -- the minimum a bound needs to hold.
        """
        base = self._spell_base_cost(source_object)
        reserve = 0
        if isinstance(source_object, dict) and source_object.get("ability_type") == "spell":
            facts = card_facts(str(source_object.get("source_name") or ""))
            symbols = facts.mana_cost.upper().count("{X}") if facts is not None else 0
            source = str(source_object.get("source_object_id") or "")
            if symbols and offer.per_payment and source and known_mana_cost:
                remembered = self._priority_cost_facts.get(seat, {}).get(source) if seat else None
                if remembered is not None:
                    base = remembered
                spare = max(0, self._available_mana(actor) - base)
                reserve = min(spare, max(symbols, (spare + 1) // 2))
        return max(
            0 if reserve else 1,
            (self._available_mana(actor) - base - reserve) // (offer.per_payment or 1),
        )

    @staticmethod
    def _spell_base_cost(source_object: object) -> int:
        """Mana value of the spell a cost prompt belongs to; 0 when it is not a known spell."""
        if not isinstance(source_object, dict) or source_object.get("ability_type") != "spell":
            return 0
        facts = card_facts(str(source_object.get("source_name") or ""))
        return int(facts.mana_value) if facts is not None else 0

    def _decide_pile(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        options: list[dict[str, Any]],
        context: dict[str, Any],
        rng: random.Random,
    ) -> str:
        if not options:
            raise FullGameProtocolError("pile decision has no legal options")
        outcome = str(context.get("outcome", "benefit")).casefold()
        benefit = outcome not in {"detriment", "detriment_to_controller"}
        actions: list[PilotActionView] = []
        raw_by_stable_id: dict[str, str] = {}
        occurrences: dict[str, int] = {}
        for option in options:
            metadata = option.get("metadata")
            cards = metadata.get("cards", []) if isinstance(metadata, dict) else []
            size = len(cards) if isinstance(cards, list) else 0
            scaled = min(2.0, size / 4.0)
            # Twin-stable: pile identity is its Rules-visible content
            # (sorted member names), never engine UUIDs.
            names: list[str] = []
            if isinstance(cards, list):
                for card in cards:
                    if isinstance(card, dict):
                        names.append(str(card.get("name", "")).casefold())
                    else:
                        names.append(str(card).casefold())
            base = f"pile:{size}:{'+'.join(sorted(names))}"
            occurrence = occurrences.get(base, 0)
            occurrences[base] = occurrence + 1
            stable_id = f"{base}:{occurrence}"
            raw_by_stable_id[stable_id] = self._required_text(option, "option_id")
            actions.append(
                PilotActionView(
                    action_id=stable_id,
                    action_kind="card",
                    card_name=str(option.get("label", "Pile")),
                    floor_value=(0.4 + scaled * 0.25) if benefit else max(0.0, 0.9 - scaled * 0.25),
                    immediate_impact=(0.3 + scaled * 0.2)
                    if benefit
                    else max(0.0, 0.7 - scaled * 0.2),
                    metadata={"pile_size": size, "decision_outcome": outcome},
                )
            )
        decision = runtime.pilot.choose_action(self._pilot_state(runtime, state), actions, rng)
        if decision.selected_action_id is None:
            raise FullGameProtocolError("Commander Lab pilot returned no pile decision")
        try:
            raw_id = raw_by_stable_id[decision.selected_action_id]
        except KeyError:
            raise FullGameProtocolError("pilot returned unknown stable pile option") from None
        return self._require_offered(raw_id, options, "pile decision")

    def _decide_counter_cost_objects(
        self,
        seat: int,
        state: dict[str, object],
        options: list[dict[str, object]],
        min_selections: int,
    ) -> list[str] | None:
        """Pick the permanents that pay a "remove N counters" cost: biggest pile first.

        XMage removes counters of one type from each chosen permanent and asks only how many when
        the pile holds several, so the cost is paid when the chosen piles add up to N. The seat
        takes the largest pile first and stops once N are covered (None: not such a payment).
        """
        wanted = self._paying_counters(seat)
        if wanted is None:
            return self._decide_kind_cost_object(seat, state, options, min_selections)
        stacks = own_counter_stacks(state, str(state.get("actor_id", "")))
        if any(str(option.get("option_id")) not in stacks for option in options):
            return None
        picked = self._counter_cost_progress.setdefault(seat, {})
        offered = [
            (stacks[str(option.get("option_id"))], index)
            for index, option in enumerate(options)
            if str(option.get("option_id")) not in picked
        ]
        if min_selections == 0 and (sum(picked.values()) >= wanted or not offered):
            return []
        if not offered:
            return None
        stack, index = max(offered, key=lambda entry: (entry[0], -entry[1]))
        if min_selections == 0 and stack == 0:
            return []
        option_id = self._required_text(options[index], "option_id")
        picked[option_id] = stack
        return [option_id]

    def _decide_kind_cost_object(
        self,
        seat: int,
        state: dict[str, object],
        options: list[dict[str, object]],
        min_selections: int,
    ) -> list[str] | None:
        """Pick the permanent that pays "remove a K counter from a permanent you control".

        XMage offers every permanent the player controls and fails the activation when the one
        picked holds no such counter, so the seat picks the permanent with the biggest pile of the
        kind it is paying with (None: not such a payment).
        """
        kind = self._paying_counter_kind(seat, state)
        if kind is None or min_selections < 1:
            return None
        held = own_counters_by_kind(state, str(state.get("actor_id", "")))
        ids = [str(option.get("option_id")) for option in options]
        if any(option_id not in held for option_id in ids):
            return None
        best = max(range(len(ids)), key=lambda index: (held[ids[index]].get(kind, 0), -index))
        return [ids[best]] if held[ids[best]].get(kind, 0) > 0 else None

    def _counter_type_for_cost(
        self,
        seat: int,
        state: dict[str, object],
        options: list[dict[str, object]],
        prompt: str,
    ) -> str | None:
        """The counter type to remove from a permanent that pays a cost: its biggest pile."""
        if self._paying_counters(seat) is None:
            return None
        found = _COUNTER_CHOICE_PROMPT.search(prompt)
        if found is None:
            return None
        piles = named_counter_piles(
            state, str(state.get("actor_id", "")), found.group("name").strip()
        )
        if not piles:
            return None
        best = max(
            range(len(options)),
            key=lambda index: (
                piles.get(str(options[index].get("label", "")).casefold(), 0),
                -index,
            ),
        )
        return self._require_offered(
            self._required_text(options[best], "option_id"), options, "counter option"
        )

    def _decide_choice(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        options: list[dict[str, Any]],
        context: dict[str, Any],
        rng: random.Random,
        *,
        prompt: str = "",
    ) -> str:
        """Named choice: mana colour, protection colour, creature type, ...

        A mana colour pick serves the cost still being paid, then the hand; a
        named choice follows the board. When nothing distinguishes the options
        the generic semantic ranking decides, as before.
        """
        if not options:
            raise FullGameProtocolError("choice decision has no legal options")
        seat = int(state.get("seat", -1)) + 1
        paying = self._counter_type_for_cost(seat, state, options, prompt)
        if paying is not None:
            return paying
        options = self._alternative_costs_that_pay(state, options, prompt)
        actor = self._actor(state)
        hand = actor.get("hand")
        battlefield = actor.get("battlefield")
        hand_names = [
            str(item.get("name", ""))
            for item in (hand if isinstance(hand, list) else [])
            if isinstance(item, dict) and item.get("name")
        ]
        text = f"{prompt} {context.get('outcome', '')}".casefold()
        if "mana" in text:
            options = self._colours_that_complete(seat, options)
            identity: set[str] = set()
            own_id = str(state.get("actor_id", ""))
            status = state.get("commander_status")
            for entry in status if isinstance(status, list) else ():
                if isinstance(entry, dict) and str(entry.get("owner_id")) == own_id:
                    facts = card_facts(str(entry.get("name") or ""))
                    if facts is not None:
                        identity |= facts.color_identity
            # A payment inside the payment (a mana ability with a cost of its own) leaves only
            # its generic cost behind; the colour it adds must serve the payment around it:
            # Hall of Oracles picked red for a Shriekmaw that needed {B}, and the cast was
            # cancelled (#989 phase 6).
            unpaid = self._last_unpaid_mana.get(seat, "")
            if not needed_colors(unpaid):
                unpaid = self._outer_unpaid_mana.get(seat) or unpaid
            ranked = color_choice_rank(
                options,
                unpaid_mana=unpaid,
                hand_names=hand_names,
                identity=identity,
            )
        else:
            ranked = named_choice_rank(
                options,
                prompt=prompt,
                state=state,
                own_names=[
                    str(item.get("name", ""))
                    for item in (battlefield if isinstance(battlefield, list) else [])
                    if isinstance(item, dict)
                ],
            )
        scores = [score for score, _label in ranked]
        if not scores or max(scores) <= 0.0 or len(set(scores)) == 1:
            return self._decide_semantic_option(runtime, state, options, rng)
        best = max(
            range(len(options)),
            key=lambda index: (ranked[index][0], -index),
        )
        return self._require_offered(
            self._required_text(options[best], "option_id"), options, "choice option"
        )
