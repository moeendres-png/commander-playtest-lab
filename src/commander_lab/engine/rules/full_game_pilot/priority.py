"""Priority windows: what to cast, activate or play."""

from __future__ import annotations

import random
import re
from collections.abc import Mapping, Sequence
from typing import Any

from commander_lab.agents.card_knowledge import card_facts, card_roles
from commander_lab.models import (
    CardRole,
    PilotActionView,
    PilotStateView,
)

from ..full_game_pilot_abilities import ability_withhold_reason
from ..full_game_pilot_lands import choose_land_to_play, returns_a_land
from ..full_game_pilot_views import (
    _items,
    is_creature_entry,
    priority_view_fields,
)
from ..full_game_pilot_walkers import LOYALTY_FLOOR, choose_loyalty_ability, loyalty_option_value
from .combat import _CombatDecisions
from .common import (
    _LOG,
    CROWDED_BOARD,
    FullGameProtocolError,
    _RuntimePilot,
)


def _metadata(option: Mapping[str, object]) -> Mapping[str, object]:
    meta = option.get("metadata")
    return meta if isinstance(meta, dict) else {}


def _is_land_play(option: Mapping[str, object]) -> bool:
    return (
        option.get("option_type") == "play_land"
        or _metadata(option).get("ability_type") == "play_land"
    )


_FETCHES_LAND = re.compile(
    r"search your library[^.]*\b(land|plains|island|swamp|mountain|forest)\b[^.]*battlefield", re.I
)


def _adds_to_the_board(option: Mapping[str, object]) -> bool:
    """A land, or a card that brings lands or makes tokens (so also Chulane)."""
    facts = card_facts(str(_metadata(option).get("source_name") or ""))
    return _is_land_play(option) or (
        facts is not None
        and option.get("option_type") not in {"pass_priority", "mana_ability"}
        and (
            bool(
                card_roles(facts).keys()
                & {CardRole.RAMP, CardRole.TOKEN_SOURCE, CardRole.LAND_SYNERGY}
            )
            or _FETCHES_LAND.search(facts.oracle_text) is not None
        )
    )


class _PriorityDecisions(_CombatDecisions):
    def _decide_priority(
        self,
        runtime: _RuntimePilot,
        state: dict[str, Any],
        options: list[dict[str, Any]],
        rng: random.Random,
    ) -> str:
        pass_option = self._option_by_type(options, "pass_priority")
        pass_id = self._required_text(pass_option, "option_id")
        # Forced pass-only rounds carry no discretion: take them without
        # touching guard memory, so they can neither trip the guard nor
        # break a genuine no-progress chain interleaved around them.
        if len(options) == 1:
            return pass_id
        seat = runtime.binding.seat
        # Priority no-progress guard (liveness only, no MTG semantics):
        # identical window fingerprint on consecutive same-seat priority
        # decisions means prior selections changed nothing the offer
        # reflects (turn/phase/step/stack/pool/options all equal). Any real
        # progress (tapped land, spent pool, new trigger, advanced phase)
        # alters the fingerprint and resets the count.
        stack = state.get("stack")
        stack_names = (
            tuple(sorted(str(item.get("name", "")) for item in stack if isinstance(item, dict)))
            if isinstance(stack, list)
            else ()
        )
        # Board-size guard (liveness only). Scute Swarm copies itself for every land: with 251
        # creatures a seat still played its lands first, 1300 triggers went on the stack and the
        # game did not get past that turn (duel seed 740766297). With an army like that a player
        # needs no more lands and tokens.
        army = sum(map(is_creature_entry, _items(self._actor(state).get("battlefield"))))
        if army >= CROWDED_BOARD:
            kept_options = [option for option in options if not _adds_to_the_board(option)]
            if len(kept_options) != len(options):
                _LOG.info("board-size guard: %d creatures, no more lands or tokens", army)
                options = kept_options
                if len(options) == 1:
                    return pass_id
        pool = self._actor(state).get("mana_pool")
        pool_tuple = (
            tuple(sorted((str(key), str(value)) for key, value in pool.items()))
            if isinstance(pool, dict)
            else ()
        )
        fingerprint = (
            seat,
            state.get("turn_number"),
            state.get("phase"),
            state.get("step"),
            stack_names,
            pool_tuple,
            tuple(
                sorted(
                    (
                        self._required_text(option, "option_type"),
                        str(option.get("label", "")),
                    )
                    for option in options
                )
            ),
        )
        if self._priority_last_fingerprint.get(seat) == fingerprint:
            repeats = self._priority_repeat_count.get(seat, 1) + 1
        else:
            repeats = 1
        self._priority_last_fingerprint[seat] = fingerprint
        self._priority_repeat_count[seat] = repeats
        # #718: a window recurring inside one step is the same no-progress
        # shape as a consecutive repeat, so count occurrences of this exact
        # fingerprint within the current (turn_number, phase, step). The key
        # is the existing fingerprint plus nothing else, so no observation
        # the seat cannot already see enters it; a changed step, stack, pool
        # or offer is a different key and never inherits a count.
        step_key = (state.get("turn_number"), state.get("phase"), state.get("step"))
        if self._priority_step_key.get(seat) != step_key:
            self._priority_step_key[seat] = step_key
            self._priority_step_windows[seat] = []
        step_windows = self._priority_step_windows[seat]
        window_occurrences = 1
        for index, (known, _count) in enumerate(step_windows):
            if known == fingerprint:
                window_occurrences = _count + 1
                step_windows[index] = (known, window_occurrences)
                break
        else:
            step_windows.append((fingerprint, window_occurrences))
            if len(step_windows) > self._PRIORITY_STEP_WINDOW_LIMIT:
                # Bounded memory: a step that shows more distinct windows than
                # this is not the two-window ping-pong this counts, so drop the
                # oldest entry. The ping-pong keeps both windows and is
                # unaffected; this only prevents the guard itself growing
                # without limit in a long step.
                del step_windows[: len(step_windows) - self._PRIORITY_STEP_WINDOW_LIMIT]
        if self._priority_latched.get(seat) == fingerprint:
            # Latched: window never changed since the trip; keep passing.
            return pass_id
        if seat in self._priority_latched:
            # Window changed: unlatch and resume normal choice.
            del self._priority_latched[seat]
            self._priority_repeat_count[seat] = 1
        if repeats >= 4:
            self._priority_repeat_count[seat] = 0
            self._priority_latched[seat] = fingerprint
            _LOG.info(
                "priority no-progress guard: identical window %d times, passing priority",
                repeats,
            )
            return pass_id
        if window_occurrences >= 4:
            # #718: same threshold and the same latch as the consecutive
            # guard above -- a free action (Equip {0}) that alternates between
            # an empty stack and the ability on the stack never repeats
            # consecutively, so this is the bound that actually converges it.
            # Passing priority is always legal and never chooses on the
            # player's behalf: the seat is offered the same window again and
            # the pilot decides normally once that window changes.
            self._priority_latched[seat] = fingerprint
            _LOG.info(
                "priority no-progress guard: window recurred %d times in this step, "
                "passing priority",
                window_occurrences,
            )
            return pass_id
        non_mana = [
            option
            for option in options
            if self._required_text(option, "option_type") not in {"pass_priority", "mana_ability"}
        ]
        mana_options = [
            option
            for option in options
            if self._required_text(option, "option_type") == "mana_ability"
        ]
        affordable_mana = [
            option for option in mana_options if self._priority_action_affordable(option, state)
        ]
        # Affordability-aware pilot judgment: an activated ability whose
        # engine-reported costs provably exceed the actor's free resources
        # (pool mana plus, for tap costs, an untapped source) is not offered
        # for immediate selection. Withheld options stay engine-offered.
        # Unknown/absent cost facts mean no gating: the engine remains the
        # authority.
        #
        # An action withheld ONLY for a pool shortfall on an ability that
        # spends its own source (Hedron Archive's {2}, {T}, Sacrifice) is still
        # offered, marked needs_mana_first: the pilot chooses the intent and
        # the Lab answers with a mana ability from another source. Withholding
        # it outright, while every priority mana ability scores below passing
        # because activating one there only floats mana, made the pool
        # impossible to fill and left that activation unreachable
        # (F-RULES-03). An action withheld for any other reason (a tap cost on
        # an already tapped source) is impossible whatever mana exists and
        # stays withheld.
        affordable: list[dict[str, Any]] = []
        needs_mana_first: list[dict[str, Any]] = []
        unreachable = 0
        for option in non_mana:
            if self._priority_action_affordable(option, state):
                affordable.append(option)
            elif self._priority_awaits_mana(option):
                needs_mana_first.append(option)
            else:
                unreachable += 1
        if unreachable:
            _LOG.info(
                "withheld %d priority action(s) the actor cannot fund from free resources at all",
                unreachable,
            )
        # An X spell whose visible mana leaves nothing for X would be cast for X = 0 and lost.
        no_x = [
            option
            for option in affordable
            if self._x_spell_without_x(option, state) or self._x_ability_without_x(option, state)
        ]
        if no_x:
            _LOG.info("withheld %d X spell(s) or ability(ies) with no useful X", len(no_x))
            no_x_ids = {id(option) for option in no_x}
            affordable = [o for o in affordable if id(o) not in no_x_ids]
        # #989 phase 5c: a spell offered for its target discount (Bitter Downfall) is not cast
        # while no creature can give the discount and the full price is out of reach.
        no_target = [
            option for option in affordable if self._discount_cast_without_target(option, state)
        ]
        if no_target:
            _LOG.info("withheld %d discounted spell(s) with no damaged target", len(no_target))
            no_target_ids = {id(option) for option in no_target}
            affordable = [o for o in affordable if id(o) not in no_target_ids]
        # #1067: a spell with a mandatory extra mana cost (Louisoix's Sacrifice) is not cast
        # while the printed price plus the extra mana is out of reach.
        no_extra = [
            option for option in affordable if self._extra_cost_cast_unpayable(option, state)
        ]
        if no_extra:
            _LOG.info("withheld %d cast(s) whose extra mana cost cannot be paid", len(no_extra))
            no_extra_ids = {id(option) for option in no_extra}
            affordable = [o for o in affordable if id(o) not in no_extra_ids]
        # Conservative colour/total-mana reachability check against the live mana options:
        # avoids casting e.g. {3}{G}{G} with zero green sources and hitting cancel_mana_payment.
        unpayable_casts = [
            option
            for option in affordable
            if self._spell_mana_unpayable(option, state, mana_options)
        ]
        if unpayable_casts:
            _LOG.info(
                "withheld %d cast(s) provably unpayable from live mana options",
                len(unpayable_casts),
            )
            unpayable_ids = {id(option) for option in unpayable_casts}
            affordable = [o for o in affordable if id(o) not in unpayable_ids]
        # #989 phase 4a-2: an optional cast that would spend the mana kept for a counterspell or
        # removal in hand waits, so the instant can be cast on an opponent's turn.
        spends_hold = self._casts_that_break_the_mana_hold(affordable, state, seat)
        if spends_hold:
            _LOG.info(
                "withheld %d cast(s) that would spend the mana held for an instant",
                len(spends_hold),
            )
            spends_hold_ids = {id(option) for option in spends_hold}
            affordable = [o for o in affordable if id(o) not in spends_hold_ids]
            self._note_mana_hold(seat, state)
        # #732: pilot judgment, like affordability above: an action a player
        # would not take because it only hurts themselves (countering only
        # their own spells, removal with no opposing target, a wipe that
        # costs them the most) is not put up for selection. It stays
        # engine-offered and passing is always legal.
        own_stack = self._own_stack_names(seat)
        self_defeating = 0
        kept: list[dict[str, Any]] = []
        for option in affordable:
            if self._worth_doing_now(option, state, own_stack):
                kept.append(option)
            else:
                self_defeating += 1
        # #989 phase 6: a loyalty ability whose cost buys nothing the actor can use is not put up
        # (Quintorius for -4 with no Spirit to give double strike): the planeswalker keeps its
        # loyalty and the pilot picks another ability or passes.
        worthless = [
            option
            for option in kept
            if (value := loyalty_option_value(option, state)) is not None and value < LOYALTY_FLOOR
        ]
        if worthless:
            self_defeating += len(worthless)
            kept = [option for option in kept if all(option is not bad for bad in worthless)]
        affordable = kept
        kept = []
        for option in needs_mana_first:
            if self._worth_doing_now(option, state, own_stack):
                kept.append(option)
            else:
                self_defeating += 1
        needs_mana_first = kept
        # #732: an action chosen its cap of times this turn is not put up
        # again. Real games showed a cast that never reaches the stack (an
        # additional cost the seat cannot pay) or a no-gain loop (Basalt
        # Monolith untapping itself) selected over a thousand times in one
        # turn; a player stops trying after a few attempts.
        turn = state.get("turn_number")
        tried = self._turn_actions.get(seat)
        if tried is not None and tried[0] == turn:
            capped = [
                option
                for option in (*affordable, *needs_mana_first)
                if tried[1][str(option.get("label", ""))] >= self._turn_action_cap(option, state)
            ]
            if capped:
                capped_ids = {id(option) for option in capped}
                affordable = [o for o in affordable if id(o) not in capped_ids]
                needs_mana_first = [o for o in needs_mana_first if id(o) not in capped_ids]
                self_defeating += len(capped)
        # An equipment the seat already attached this turn to a creature that is still on the table
        # stays where it is: moving it again only spends mana and decisions (a Swiftfoot Boots
        # was re-equipped eight times a turn, 56 decisions, the whole per-turn cap).
        standing = {
            str(item.get("object_id"))
            for item in self._actor(state).get("battlefield") or []
            if isinstance(item, dict)
        }
        stays = [
            option
            for option in (*affordable, *needs_mana_first)
            if self._equipped_this_turn(seat, option, turn, standing)
        ]
        if stays:
            stays_ids = {id(option) for option in stays}
            affordable = [o for o in affordable if id(o) not in stays_ids]
            needs_mana_first = [o for o in needs_mana_first if id(o) not in stays_ids]
            self_defeating += len(stays)
        failed = self._failed_payments.get(seat)
        if failed is not None and failed[0] == turn and failed[1]:
            visible = self._available_mana(self._actor(state), state=state)
            unpaid = [
                option
                for option in (*affordable, *needs_mana_first)
                if visible <= failed[1].get(str(option.get("label", "")), -1)
            ]
            if unpaid:
                unpaid_ids = {id(option) for option in unpaid}
                affordable = [o for o in affordable if id(o) not in unpaid_ids]
                needs_mana_first = [o for o in needs_mana_first if id(o) not in unpaid_ids]
                self_defeating += len(unpaid)
        # A bounce land waits while a spell is on offer: it enters tapped and takes a land back,
        # so played first it can leave the spell uncastable. It is put up again once no spell is
        # left, and in place of a pass (below), so the land drop is never lost to this rule.
        held_lands = self._bounce_lands_that_wait_for_a_spell(affordable)
        if held_lands:
            _LOG.info("withheld %d bounce land(s) until the spells are cast", len(held_lands))
            held_ids = {id(option) for option in held_lands}
            affordable = [o for o in affordable if id(o) not in held_ids]
        if self_defeating:
            _LOG.info("withheld %d self-defeating or too early priority action(s)", self_defeating)
        if needs_mana_first:
            _LOG.info(
                "offered %d pool-shortfall priority action(s) as needing mana first",
                len(needs_mana_first),
            )
        # WS229 F-RULES-03 disposition: Core-authorized mana abilities were
        # withheld from the pilot. Mana abilities are discretionary actions,
        # so they are offered to the pilot with explicit mana metadata
        # instead of being hidden. Only a lone pass (no discretion) is
        # auto-submitted, with a forced-move record.
        #
        # Affordability applies to mana abilities with activation mana costs
        # too (e.g. signets): selecting one the pool cannot fund spends a
        # shared resource mid-payment and fails activation. Pure mana
        # abilities (no mana cost, untapped source) always pass the gate.
        if len(affordable_mana) != len(mana_options):
            _LOG.info(
                "withheld %d unaffordable mana abilit(ies) from pilot selection",
                len(mana_options) - len(affordable_mana),
            )
        pilot_state = self._pilot_state(runtime, state, priority_projection=True)
        # Twin-stable view identities (WS92-D5 pattern): raw engine option
        # ids embed per-process UUIDs, so pilot tiebreaks on them would make
        # same-seed fresh-process twins diverge. Views carry content-derived
        # stable ids (type + label + content occurrence, all Rules-visible);
        # the pilot's pick maps back to the raw engine id here. Occurrence
        # counting is keyed by content, never by bridge order, so input
        # permutation cannot change the outcome.
        raw_by_stable_id: dict[str, str] = {}
        deferred_by_stable_id: dict[str, dict[str, Any]] = {}
        occurrences: dict[str, int] = {}
        action_views: list[PilotActionView] = []
        for option in affordable:
            base = (
                "priority:"
                f"{self._required_text(option, 'option_type')}:"
                f"{str(option.get('label', 'action')).casefold()}"
            )
            occurrence = occurrences.get(base, 0)
            occurrences[base] = occurrence + 1
            stable_id = f"{base}:{occurrence}"
            action_views.append(
                self._priority_action(option, state).model_copy(update={"action_id": stable_id})
            )
            raw_by_stable_id[stable_id] = self._required_text(option, "option_id")
        for option in needs_mana_first:
            base = (
                "priority:"
                f"{self._required_text(option, 'option_type')}:"
                f"{str(option.get('label', 'action')).casefold()}"
            )
            occurrence = occurrences.get(base, 0)
            occurrences[base] = occurrence + 1
            stable_id = f"{base}:{occurrence}"
            view = self._priority_action(option, state)
            view = view.model_copy(
                update={
                    "action_id": stable_id,
                    "metadata": {
                        **view.metadata,
                        "xmage_option_type": self._required_text(option, "option_type"),
                        # The pilot is choosing the intent, not an immediate
                        # activation: selecting this answers with a mana
                        # ability from another source first.
                        "needs_mana_first": True,
                    },
                }
            )
            action_views.append(view)
            deferred_by_stable_id[stable_id] = option
        has_non_mana_action = bool(affordable or needs_mana_first)
        for option in affordable_mana:
            base = f"priority:mana:{str(option.get('label', 'mana')).casefold()}"
            occurrence = occurrences.get(base, 0)
            occurrences[base] = occurrence + 1
            stable_id = f"{base}:{occurrence}"
            mana_view = self._priority_mana_action(option, state)
            if self._dead_floating_mana_conversion(
                option, state, has_non_mana_action=has_non_mana_action
            ):
                mana_view = mana_view.model_copy(
                    update={"metadata": {**mana_view.metadata, "floats_mana_only": True}}
                )
            action_views.append(mana_view.model_copy(update={"action_id": stable_id}))
            raw_by_stable_id[stable_id] = self._required_text(option, "option_id")
        pass_view = PilotActionView(
            action_id=pass_id,
            action_kind="pass",
            card_name="Pass priority",
            floor_value=0.15,
            immediate_impact=0.0,
            metadata={"flexible_interaction": bool(state.get("stack"))},
        )
        action_views.append(pass_view)
        if len(action_views) == 1:
            _LOG.info("forced priority pass: no discretionary action offered")
            return pass_id
        decision = runtime.pilot.choose_action(pilot_state, action_views, rng)
        if decision.selected_action_id is None:
            raise FullGameProtocolError("Commander Lab pilot returned no priority action")
        if decision.selected_action_id == pass_id:
            if held_lands and self._land_beats_pass(
                runtime, state, pilot_state, held_lands[0], pass_view
            ):
                return self._refine_priority_choice(
                    self._required_text(held_lands[0], "option_id"), held_lands, state, rng
                )
            return pass_id
        deferred = deferred_by_stable_id.get(decision.selected_action_id)
        if deferred is not None:
            return self._priority_mana_for(deferred, affordable_mana, pass_id)
        try:
            chosen_id = raw_by_stable_id[decision.selected_action_id]
        except KeyError:
            raise FullGameProtocolError("pilot returned unknown stable priority action") from None
        return self._refine_priority_choice(chosen_id, affordable, state, rng)

    @staticmethod
    def _worth_doing_now(
        option: dict[str, object], state: dict[str, object], own_stack: frozenset[str]
    ) -> bool:
        if priority_view_fields(option, state, own_stack_names=own_stack)[1] is not None:
            return False
        # #2487: an activated ability also costs what is not mana (a land, a creature, life), and
        # a bonus until end of turn is only worth it where it decides something.
        return (
            option.get("option_type") != "activated_ability"
            or _metadata(option).get("ability_type") == "spell"
            or ability_withhold_reason(option, state, own_stack) is None
        )

    @staticmethod
    def _bounce_lands_that_wait_for_a_spell(
        options: Sequence[dict[str, object]],
    ) -> list[dict[str, object]]:
        """The bounce-land plays to hold back while a spell can be cast in this window."""
        if not any(_metadata(option).get("ability_type") == "spell" for option in options):
            return []
        held: list[dict[str, object]] = []
        for option in options:
            if not _is_land_play(option):
                continue
            facts = card_facts(str(_metadata(option).get("source_name") or ""))
            if facts is not None and returns_a_land(facts):
                held.append(option)
        return held

    def _land_beats_pass(
        self,
        runtime: _RuntimePilot,
        state: dict[str, object],
        pilot_state: PilotStateView,
        land: dict[str, object],
        pass_view: PilotActionView,
    ) -> bool:
        """Whether the pilot would have played the held land rather than pass, as it did before."""
        view = self._priority_action(land, state).model_copy(
            update={"action_id": f"priority:held-land:{land.get('option_id')}"}
        )
        land_utility = runtime.pilot.evaluate_action(pilot_state, view).total_utility
        return land_utility >= runtime.pilot.evaluate_action(pilot_state, pass_view).total_utility

    @staticmethod
    def _refine_priority_choice(
        chosen_id: str,
        affordable: Sequence[Mapping[str, object]],
        state: Mapping[str, object],
        rng: random.Random,
    ) -> str:
        """Which land or which loyalty ability, once the pilot has chosen to play or use one.

        The pilot scores every land and every ability of one planeswalker alike, so its pick
        among them was the last by name (#989 phase 6). The choice between them is made here
        from the actor's hand, board and commander colours; every other choice stays the pilot's.
        """
        chosen = next((o for o in affordable if o.get("option_id") == chosen_id), None)
        if chosen is None:
            return chosen_id
        meta = _metadata(chosen)
        if _is_land_play(chosen):
            lands = [option for option in affordable if _is_land_play(option)]
            names = [str(_metadata(option).get("source_name") or "") for option in lands]
            if len(set(names)) < 2:
                return chosen_id
            name = choose_land_to_play(names, state, rng)
            if name == str(meta.get("source_name") or ""):
                return chosen_id
            for option, option_name in zip(lands, names, strict=True):
                if option_name == name:
                    return str(option.get("option_id", chosen_id))
            return chosen_id
        source = str(meta.get("source_object_id") or "")
        if not source or loyalty_option_value(chosen, state) is None:
            return chosen_id
        siblings = [
            option
            for option in affordable
            if str(_metadata(option).get("source_object_id") or "") == source
        ]
        best = choose_loyalty_ability(siblings, state, rng)
        if best is None or all(best is not option for option in siblings):
            return chosen_id
        return str(best.get("option_id", chosen_id))
