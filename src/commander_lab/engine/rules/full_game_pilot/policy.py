"""The full-game decision policy: one entry point over the decision layers."""

from __future__ import annotations

import re
from typing import Any

from .common import (
    FullGameProtocolError,
    public_full_game_errors,
)
from .priority import _PriorityDecisions
from .spell_tactics import SpellPlan, SpellPlanner, is_interaction
from .tactics import CombatPlanner, CombatProbe, frame_targets, planned_answer

# Ponder and the like: the looked-at cards are put back one at a time.
_TOP_ORDER_PROMPT = re.compile(r"put on the TOP of your library")
# Mizzix's Mastery (overload) asks for one copied card at a time and removes it
# only when one was chosen; see ``_decide_boolean`` for the matching guard.
_COPY_CAST_PROMPT = re.compile(r"Select up to one copied card to cast")
# Slaughter the Strong ("chooses any number of creatures ... with total power 4 or less") asks for
# one creature at a time and reports the running total; choosing a creature again takes it back out.
_RUNNING_SELECTION_PROMPT = re.compile(r"\(already selected\b")


class ExternalPilotDecisionPolicy(_PriorityDecisions):
    """Decision-complete adapter from XMage typed choices to Commander Lab pilots.

    This is the primary policy, not a fallback. Every supported decision class
    has an explicit deterministic/stochastic rule. Unknown classes fail closed.
    """

    _SUPPORTED_CLASSES = frozenset(
        {
            "priority",
            "target",
            "choose_object",
            "target_amount",
            "mulligan",
            "choose_use",
            "choice",
            "pile",
            "mana_payment",
            "announce_x",
            "amount",
            "multi_amount",
            "replacement_effect",
            "trigger_order",
            "mode",
            "declare_attacker",
            "declare_blocker",
        }
    )

    def look_ahead(self, probe: CombatProbe) -> None:
        """Try combat declarations, removal and counterspells on ``probe`` before making them
        (off without this call)."""
        # A policy of its own answers inside the copies, so nothing it remembers there reaches
        # the decisions of the real game.
        inner = ExternalPilotDecisionPolicy(tuple(self._pilots.values()), self.scenario_seed)
        self._planner = CombatPlanner(probe, inner.decide, inner.forget_combat)
        self._spell_planner = SpellPlanner(probe, inner)

    def decide_taking(self, request: dict[str, object], option_id: str) -> dict[str, object]:
        """Answer a priority frame with ``option_id`` and remember it like a choice of its own."""
        self._taken_option = option_id
        try:
            return self.decide(request)
        finally:
            self._taken_option = None

    def _planned_priority(
        self, seat: int, request: dict[str, object], options: list[dict[str, Any]], usual: str
    ) -> str:
        """The look-ahead's say on a removal spell or counterspell; else the usual choice."""
        if self._spell_planner is None or request.get("acting_for_seat") is not None:
            return usual
        state = self._required_object(request, "pilot_state")
        pass_id = str(self._option_by_type(options, "pass_priority")["option_id"])
        latched = seat in self._priority_latched or self._priority_repeat_count.get(seat, 0) > 1
        if latched and usual == pass_id:
            return usual
        tried = self._turn_actions.get(seat)
        counts = tried[1] if tried is not None and tried[0] == state.get("turn_number") else {}
        mana = [o for o in options if o.get("option_type") == "mana_ability"]
        spells = [
            option
            for option in options
            if is_interaction(option)
            and (
                str(option["option_id"]) == usual
                or (
                    counts.get(str(option.get("label", "")), 0)
                    < self._turn_action_cap(option, state)
                    and self._priority_action_affordable(option, state)
                    and not self._x_spell_without_x(option, state)
                    and not self._discount_cast_without_target(option, state)
                    and not self._extra_cost_cast_unpayable(option, state)
                    and not self._spell_mana_unpayable(option, state, mana)
                )
            )
        ]
        planned = self._spell_planner.plan(seat, request, usual, pass_id, spells)
        if isinstance(planned, SpellPlan):
            self._spell_targets[seat] = list(planned.targets)
            return planned.option_id
        return usual if planned is None else planned

    def forget_combat(self) -> None:
        self._block_frame_asks.clear()
        self._block_round.clear()

    def _planned_declaration(self, seat: int, request: dict[str, object]) -> list[str] | None:
        """The answer the look-ahead settled on for this frame, or None to decide as usual."""
        if self._planner is None:
            return None
        decision_class = str(request["decision_class"])
        creature, _targets, _hold = frame_targets(request)
        known = self._combat_plan.get(seat)
        if known is None or known[0] != decision_class:
            known = (decision_class, self._planner.plan(request), set())
            self._combat_plan[seat] = known
        _class, plan, asked = known
        if plan is None:
            return None
        answer = None if creature in asked else planned_answer(request, plan)
        if answer is None:
            # The engine asked again or offers something else: the usual rules take over.
            self._combat_plan[seat] = (decision_class, None, set())
            return None
        asked.add(creature)
        return answer

    @public_full_game_errors
    def decide(self, request: dict[str, Any]) -> dict[str, Any]:
        decision_id = self._required_text(request, "decision_id")
        actor_id = self._required_text(request, "actor_id")
        decision_class = self._required_text(request, "decision_class")
        if decision_class not in self._SUPPORTED_CLASSES:
            raise FullGameProtocolError(
                f"unsupported discretionary decision class: {decision_class}"
            )
        pilot_state = self._required_object(request, "pilot_state")
        seat = int(pilot_state.get("seat", -1)) + 1
        runtime = self._pilots.get(seat)
        if runtime is None:
            raise FullGameProtocolError(f"decision actor has unmapped seat: {seat}")
        step_key = (
            pilot_state.get("turn_number"),
            pilot_state.get("phase"),
            pilot_state.get("step"),
        )
        if step_key[0] is not None:
            previous_step = self._last_seat_step.get(seat)
            if previous_step is not None and previous_step != step_key:
                if decision_class != "mana_payment":
                    self._clear_priority_action_state(seat)
                self._block_frame_asks.pop(seat, None)
                self._block_round.pop(seat, None)
                self._combat_plan.pop(seat, None)
                self._spell_targets.pop(seat, None)
            self._last_seat_step[seat] = step_key
        if decision_class == "declare_attacker":
            # Extra combat after a skipped intervening priority window must never inherit an
            # earlier combat's block declaration for any defender (#1299 Condition 3).
            self._block_frame_asks.clear()
            self._block_round.clear()
            self._combat_plan = {
                key: plan for key, plan in self._combat_plan.items() if plan[0] == decision_class
            }
        if decision_class in {"mana_payment", "announce_x", "mode", "target", "choose_object"}:
            req_source = request.get("source_object")
            req_source_id = (
                str(req_source.get("source_object_id") or "")
                if isinstance(req_source, dict)
                else ""
            )
            req_ability_type = (
                str(req_source.get("ability_type") or "") if isinstance(req_source, dict) else ""
            )
            last_source = self._last_priority_source.get(seat, "")
            keep_inner = req_ability_type == "activated_mana" or (
                decision_class == "choose_object"
                and (
                    bool(self._special_mana_pending.get(seat))
                    or bool(self._payment_source.get(seat))
                )
            )
            if not keep_inner and req_source_id and last_source and req_source_id != last_source:
                self._clear_priority_action_state(seat)
        if decision_class not in {"mana_payment", "choose_object"}:
            self._special_mana_pending.pop(seat, None)
            self._payment_source.pop(seat, None)
        if decision_class not in {
            "mana_payment",
            "choice",
            "multi_amount",
            "choose_use",
            "announce_x",
            "amount",
        }:
            self._last_payment_offer.pop(seat, None)
            self._outer_unpaid_mana.pop(seat, None)
        # #802 review P1: a decision of any other class for this seat ends the
        # current block-declaration round. After a declaration the engine
        # accepts, the seat's next decision is a priority window in the
        # declare-blockers step, so an extra combat phase later in the same
        # turn (Aggravated Assault, Moraug, Aurelia) must start the ladder
        # over instead of counting as engine rejections. A rejected
        # declaration is re-asked with no other decision in between, so
        # genuine re-asks still reach the ladder in ``_decide_blocks``.
        if decision_class not in {"declare_attacker", "declare_blocker"}:
            self._combat_plan.pop(seat, None)
        if decision_class != "declare_blocker":
            self._block_frame_asks.pop(seat, None)
            self._block_round.pop(seat, None)
        # #920: the asks of one Phyrexian payment are back to back, so a
        # decision of any other class ends the life they promised.
        if decision_class != "choose_use":
            self._phyrexian_life_promised.pop(seat, None)
            self._selection_ended.discard(seat)
            self._selection_reopened.discard(seat)
        options = self._legal_options(request)
        if decision_class == "choose_object" and _TOP_ORDER_PROMPT.search(
            str(request.get("prompt", ""))
        ):
            # The first ask of one ordering offers every card of it.
            source_id = self._source_id(request.get("source_object"))
            if self._ordered_top.get(seat, ("", ()))[0] != source_id:
                self._ordered_top[seat] = (
                    source_id,
                    tuple(str(option.get("label", "")) for option in options),
                )
        elif decision_class != "choose_use":
            self._ordered_top.pop(seat, None)
        context = dict(request.get("context") or {})
        min_selections = int(request.get("minimum_selections", request.get("min_selections", 0)))
        max_selections = int(request.get("maximum_selections", request.get("max_selections", 0)))
        decision_offset = int(request.get("decision_offset", -1))
        if decision_offset < 1:
            raise FullGameProtocolError("decision_offset must be a positive integer")
        rng = self._rng(decision_offset, decision_class, seat)

        selected: list[str] = []
        numeric_choice: int | None = None
        numeric_choices: list[int] | None = None
        prompt = str(request.get("prompt", ""))
        running_selection = (
            decision_class == "target"
            and min_selections == 0
            and _RUNNING_SELECTION_PROMPT.search(prompt) is not None
        )

        planned = (
            self._planned_declaration(seat, request)
            if decision_class in {"declare_attacker", "declare_blocker"}
            else None
        )
        if planned is None and decision_class == "target" and self._spell_targets.get(seat):
            named = self._spell_targets[seat].pop(0)
            if set(named) <= {str(option["option_id"]) for option in options}:
                planned = list(named)
            else:  # the engine offers something else: the usual rules take over
                self._spell_targets.pop(seat)
        if planned is not None:
            selected = planned
        elif decision_class == "mulligan":
            selected = [self._decide_mulligan(runtime, pilot_state, options, rng)]
        elif decision_class in {"announce_x", "amount"}:
            numeric_choice = self._decide_numeric(
                runtime,
                pilot_state,
                context,
                rng,
                decision_class=decision_class,
                prompt=prompt,
                source_object=request.get("source_object"),
            )
        elif decision_class == "multi_amount":
            numeric_choices = self._decide_multi_amount(
                runtime, pilot_state, context, rng, prompt=prompt
            )
        elif decision_class == "mana_payment":
            self._last_unpaid_mana[seat] = str(context.get("unpaid_mana") or "")
            payer = request.get("source_object")
            if isinstance(payer, dict) and payer.get("source_object_id"):
                self._payment_source[seat] = str(payer["source_object_id"])
            if not (isinstance(payer, dict) and payer.get("ability_type") == "activated_mana"):
                self._outer_unpaid_mana[seat] = str(context.get("unpaid_mana") or "")
            selected = [self._decide_mana(runtime, pilot_state, options, context, rng)]
            self._last_payment_offer[seat] = (
                options,
                str(context.get("unpaid_mana") or ""),
                selected[0],
            )
            chosen_type = next(
                (
                    str(option.get("option_type", ""))
                    for option in options
                    if option.get("option_id") == selected[0]
                ),
                "",
            )
            self._special_mana_pending[seat] = chosen_type == "special_mana_action"
            if chosen_type == "cancel_mana_payment":
                self._remember_failed_payment(seat, pilot_state, source_object=payer)
        elif decision_class == "choose_use":
            selected = [
                self._decide_boolean(
                    runtime,
                    pilot_state,
                    options,
                    context,
                    rng,
                    prompt=prompt,
                    source_object=request.get("source_object"),
                )
            ]
            self._remember_extra_cost(seat, prompt, options, selected[0], request)
        elif decision_class == "pile":
            selected = [self._decide_pile(runtime, pilot_state, options, context, rng)]
        elif decision_class == "choice":
            selected = [
                self._decide_choice(runtime, pilot_state, options, context, rng, prompt=prompt)
            ]
        elif decision_class in {"replacement_effect", "trigger_order"}:
            selected = [self._decide_semantic_option(runtime, pilot_state, options, rng)]
        elif decision_class == "mode":
            mode = self._decide_mode(
                runtime,
                pilot_state,
                options,
                rng,
                min_selections,
                prompt=prompt,
                source_object=request.get("source_object"),
            )
            selected = [] if mode is None else [mode]
        elif decision_class == "priority":
            # #700: this seat's remembered cost describes the action it chose
            # last time, and the next priority decision of this seat is a
            # different action, so it is dropped before a new one is picked.
            # #815: same for failed X announcements — a new priority action
            # starts with a clean retry slate.
            self._clear_priority_action_state(seat)
            self._spell_targets.pop(seat, None)
            selected = [
                self._taken_option
                or self._planned_priority(
                    seat,
                    request,
                    options,
                    self._decide_priority(runtime, pilot_state, options, rng),
                )
            ]
            self._remember_priority_cost_facts(seat, options, selected, pilot_state)
            self._remember_own_cast(seat, options, selected, turn=pilot_state.get("turn_number"))
            # Measured where the cast was chosen: a cancelled payment leaves
            # its sources tapped in the cancel's own state view.
            if seat in self._last_priority_label:
                self._last_priority_visible_mana[seat] = self._available_mana(
                    self._actor(pilot_state), state=pilot_state
                )
        elif (
            decision_class == "choose_object"
            and self._special_mana_pending.pop(seat, False)
            and max_selections >= 1
            and options
        ):
            # #732: a Delve-style payment ("exile a card from your graveyard")
            # asks which card pays. Choosing none leaves the cost unpaid and
            # the engine offers the same payment again, forever. Pay with
            # the cheapest card, which is the least likely to matter later.
            selected = [self._cheapest_object(options)]
        elif decision_class in {"target", "choose_object", "target_amount"}:
            # A running selection offers the creatures already picked again (picking one
            # takes it back out), so the pilot is shown only the ones it has not picked.
            picked = self._running_selection.get(seat, set()) if running_selection else set()
            asking_source = request.get("source_object")
            paying_counters = (
                self._decide_counter_cost_objects(seat, pilot_state, options, min_selections)
                if decision_class == "choose_object"
                else None
            )
            crew_options = (
                self._crew_selection(
                    pilot_state, context, prompt, list(options), minimum=min_selections
                )
                if decision_class == "choose_object"
                else None
            )
            selected = (
                paying_counters
                if paying_counters is not None
                else []  # the crew's power is reached: choose no further creature
                if crew_options == []
                else self._decide_targets(
                    runtime,
                    pilot_state,
                    request,
                    self._without_tapped_objects(
                        pilot_state,
                        context,
                        self._without_payment_source(
                            seat,
                            decision_class,
                            context,
                            [
                                option
                                for option in (options if crew_options is None else crew_options)
                                if option.get("option_id") not in picked
                            ],
                            asking=str(asking_source.get("source_object_id", ""))
                            if isinstance(asking_source, dict)
                            else "",
                            minimum=min_selections,
                        ),
                        minimum=min_selections,
                    ),
                    # A Crew or Saddle that stops short of its power fails the activation.
                    min_selections if crew_options is None else max(1, min_selections),
                    max_selections,
                    rng,
                )
            )
            equipment_id = (
                str(asking_source.get("source_object_id") or "")
                if isinstance(asking_source, dict)
                else ""
            )
            last_priority_source = self._last_priority_source.get(seat)
            if (
                decision_class == "target"
                and equipment_id
                and selected
                and "equip" in self._last_priority_label.get(seat, "").casefold()
                and last_priority_source in (None, equipment_id)
            ):
                # Remembered so the equipment is not moved again this turn while that creature
                # still stands (Swiftfoot Boots hopped between tokens eight times a turn).
                self._equipped_to[(seat, equipment_id)] = (
                    pilot_state.get("turn_number"),
                    selected[0],
                )
            if decision_class == "target_amount":
                numeric_choice = self._decide_numeric(
                    runtime,
                    pilot_state,
                    context,
                    rng,
                    decision_class=decision_class,
                    prompt=prompt,
                    source_object=request.get("source_object"),
                )
        elif decision_class == "declare_attacker":
            selected = [self._decide_attack(runtime, pilot_state, options, rng)]
        elif decision_class == "declare_blocker":
            selected = self._decide_blocks(
                runtime,
                pilot_state,
                options,
                min_selections,
                max_selections,
                rng,
            )
        else:  # pragma: no cover - guarded by exhaustive supported class set
            raise FullGameProtocolError(f"unhandled decision class: {decision_class}")

        if decision_class in {"target", "choose_object"} and _COPY_CAST_PROMPT.match(prompt):
            if selected:
                self._copy_cast_declined.discard(seat)
            else:
                self._copy_cast_declined.add(seat)

        if running_selection and selected:
            self._running_selection.setdefault(seat, set()).update(selected)
        else:
            self._running_selection.pop(seat, None)
            if running_selection:
                self._selection_ended.add(seat)

        if len(selected) < min_selections or len(selected) > max_selections:
            raise FullGameProtocolError(
                f"policy produced {len(selected)} selections outside "
                f"{min_selections}..{max_selections} for {decision_class}"
            )

        response: dict[str, Any] = {
            "decision_id": decision_id,
            "actor_id": actor_id,
            "selected_option_ids": selected,
            "ordering": [],
        }
        if numeric_choice is not None:
            response["numeric_choice"] = numeric_choice
        if numeric_choices is not None:
            response["numeric_choices"] = list(numeric_choices)
        return response
