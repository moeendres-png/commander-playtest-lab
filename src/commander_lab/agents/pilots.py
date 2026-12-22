from __future__ import annotations

import math
import random
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from commander_lab.agents.card_knowledge import card_facts
from commander_lab.models import (
    CardRole,
    PilotActionView,
    PilotConfig,
    PilotDecision,
    PilotDecisionMode,
    PilotStateView,
    PilotStrength,
    PilotUtilityBreakdown,
    PilotUtilityWeights,
)
from commander_lab.models.roles import StructuralMechanic


@dataclass(frozen=True, slots=True)
class _StrengthPolicy:
    temperature: float
    mistake_rate: float
    reserve_mana_target: float
    shortlist: int
    precision: int


_STRENGTH_POLICIES: dict[PilotStrength, _StrengthPolicy] = {
    PilotStrength.WEAK: _StrengthPolicy(
        temperature=1.35, mistake_rate=0.18, reserve_mana_target=0.5, shortlist=8, precision=0
    ),
    PilotStrength.AVERAGE: _StrengthPolicy(
        temperature=0.75, mistake_rate=0.08, reserve_mana_target=1.0, shortlist=6, precision=1
    ),
    PilotStrength.STRONG: _StrengthPolicy(
        temperature=0.32, mistake_rate=0.02, reserve_mana_target=1.5, shortlist=4, precision=3
    ),
    PilotStrength.NEAR_OPTIMAL_HEURISTIC: _StrengthPolicy(
        temperature=0.12,
        mistake_rate=0.0,
        reserve_mana_target=2.0,
        shortlist=3,
        precision=6,
    ),
}


_GENERIC_WEIGHTS: dict[PilotStrength, PilotUtilityWeights] = {
    PilotStrength.WEAK: PilotUtilityWeights(
        survival=0.65,
        mana_efficiency=1.25,
        card_advantage=0.55,
        tempo=1.15,
        engine_development=0.75,
        interaction_reserve=0.25,
        commander_value=1.15,
        threat_reduction=0.65,
        win_progress=1.0,
        political_visibility=-0.15,
        rebuild_capacity=0.25,
    ),
    PilotStrength.AVERAGE: PilotUtilityWeights(
        survival=1.0,
        mana_efficiency=1.05,
        card_advantage=1.0,
        tempo=0.95,
        engine_development=1.0,
        interaction_reserve=0.85,
        commander_value=1.0,
        threat_reduction=1.0,
        win_progress=1.1,
        political_visibility=-0.5,
        rebuild_capacity=0.75,
    ),
    PilotStrength.STRONG: PilotUtilityWeights(
        survival=1.2,
        mana_efficiency=0.95,
        card_advantage=1.15,
        tempo=1.0,
        engine_development=1.1,
        interaction_reserve=1.15,
        commander_value=1.1,
        threat_reduction=1.2,
        win_progress=1.25,
        political_visibility=-0.7,
        rebuild_capacity=1.0,
    ),
    PilotStrength.NEAR_OPTIMAL_HEURISTIC: PilotUtilityWeights(
        survival=1.35,
        mana_efficiency=1.0,
        card_advantage=1.25,
        tempo=1.05,
        engine_development=1.2,
        interaction_reserve=1.35,
        commander_value=1.15,
        threat_reduction=1.3,
        win_progress=1.4,
        political_visibility=-0.85,
        rebuild_capacity=1.2,
    ),
}


def _package_ids(action: PilotActionView) -> frozenset[str]:
    raw = action.metadata.get("package_ids", "")
    return frozenset(part for part in str(raw).split("|") if part)


# --- WS229 range-native numeric strategy (WS228 Design B) ----------------------
#
# The Rules Core alone defines legal numeric domains. The Lab projects the
# Core-supplied bounds verbatim into a descriptor; the pilot chooses a
# strategy WITHIN that domain; Lab-side membership validation plus native
# submission remain the legality authority. These helpers implement pilot
# strategy only: they never decide legality, never clamp foreign values,
# and never fall back. Out-of-domain results fail closed in the Lab.
#
# Scalar descriptor shape (provider-neutral, ints only):
#   {"kind": "contiguous_inclusive_int", "min": int, "max": int,
#    "outcome": str, "prompt": str,
#    "affordable_max": int}          # optional strategy hint, see _strategy_band
# Joint vector descriptor shape:
#   {"kind": "joint_bounded_int_vector",
#    "legs": [{"min": int, "max": int, "prompt": str}, ...],
#    "total_min": int, "total_max": int, "outcome": str}


def _numeric_bias(outcome: object) -> int:
    text = str(outcome or "neutral").casefold()
    if text in {"benefit", "benefit_to_controller"}:
        return 1
    if text in {"detriment", "detriment_to_controller"}:
        return -1
    return 0


def _strategy_band(domain: Mapping[str, Any]) -> tuple[int, int]:
    """The band a scalar strategy picks inside: [min, min(max, affordable)].

    The Rules Core's [min, max] is the whole domain and the Lab still
    validates membership against it; ``affordable_max`` is a strategy hint the
    Lab adds from the actor's own visible mana, so an outcome-biased X stops
    asking for mana it cannot see itself producing (#700). The hint only ever
    lowers the ceiling and never below ``min``; an absent or malformed hint
    leaves the authoritative domain as the band.
    """
    minimum = int(domain["min"])
    maximum = int(domain["max"])
    hint = domain.get("affordable_max")
    if isinstance(hint, bool) or not isinstance(hint, int):
        return minimum, maximum
    return minimum, max(minimum, min(maximum, hint))


def deterministic_number(domain: Mapping[str, Any]) -> int:
    """Outcome-aligned scalar strategy: extreme toward benefit, midpoint when neutral."""
    minimum, maximum = _strategy_band(domain)
    bias = _numeric_bias(domain.get("outcome", "neutral"))
    if bias > 0:
        return maximum
    if bias < 0:
        return minimum
    return minimum + (maximum - minimum) // 2


def stochastic_number(domain: Mapping[str, Any], rng: random.Random) -> int:
    """Seeded scalar strategy: uniform draw inside the authoritative domain."""
    minimum, maximum = _strategy_band(domain)
    return rng.randint(minimum, maximum)


def _repair_vector_to_band(
    values: list[int],
    legs: list[Mapping[str, Any]],
    total_min: int,
    total_max: int,
) -> list[int]:
    """Deterministic greedy repair of a strategy vector toward the total band.

    Strategy-side shaping only: the Lab still validates length, per-leg
    membership, and the total band, and fails closed on any violation.
    An empty domain (no feasible vector) is returned unrepaired so the
    Lab fails closed instead of masking it.
    """
    repaired = list(values)
    try:
        spans = [int(leg["max"]) - int(leg["min"]) for leg in legs]
    except (KeyError, TypeError, ValueError):
        return repaired
    # Every iteration moves one leg one step toward the band; the span sum
    # plus one bounds every repairable case, so the loop always terminates.
    for _ in range(sum(span for span in spans if span > 0) + len(repaired) + 1):
        total = sum(repaired)
        if total_min <= total <= total_max:
            return repaired
        if total > total_max:
            moved = False
            for index in range(len(repaired) - 1, -1, -1):
                if repaired[index] > int(legs[index]["min"]):
                    repaired[index] -= 1
                    moved = True
                    break
            if not moved:
                return repaired
        else:
            moved = False
            for index, leg in enumerate(legs):
                if repaired[index] < int(leg["max"]):
                    repaired[index] += 1
                    moved = True
                    break
            if not moved:
                return repaired
    return repaired


def deterministic_numbers(domain: Mapping[str, Any]) -> list[int]:
    """Outcome-aligned joint strategy: per-leg extremes, then band repair."""
    raw_legs = domain["legs"]
    legs = list(raw_legs) if isinstance(raw_legs, list) else list(tuple(raw_legs))
    bias = _numeric_bias(domain.get("outcome", "neutral"))
    values = []
    for leg in legs:
        leg_min = int(leg["min"])
        leg_max = int(leg["max"])
        if bias > 0:
            values.append(leg_max)
        elif bias < 0:
            values.append(leg_min)
        else:
            values.append(leg_min + (leg_max - leg_min) // 2)
    return _repair_vector_to_band(values, legs, int(domain["total_min"]), int(domain["total_max"]))


def stochastic_numbers(domain: Mapping[str, Any], rng: random.Random) -> list[int]:
    """Seeded joint strategy: per-leg uniform draws, then band repair."""
    raw_legs = domain["legs"]
    legs = list(raw_legs) if isinstance(raw_legs, list) else list(tuple(raw_legs))
    values = [rng.randint(int(leg["min"]), int(leg["max"])) for leg in legs]
    return _repair_vector_to_band(values, legs, int(domain["total_min"]), int(domain["total_max"]))


class _NumericStrategyMixin:
    """Concrete-pilot numeric strategy (WS229 Design B).

    Mixed into every direct BasePilot subclass so each concrete pilot
    chooses strategy inside the authoritative domain. BasePilot itself
    keeps fail-closed raising defaults and never reaches this code.
    """

    config: PilotConfig  # provided by the concrete BasePilot subclass

    def choose_number(
        self,
        state: PilotStateView,
        domain: Mapping[str, Any],
        rng: random.Random,
    ) -> int:
        del state
        if self.config.mode == PilotDecisionMode.DETERMINISTIC:
            return deterministic_number(domain)
        return stochastic_number(domain, rng)

    def choose_numbers(
        self,
        state: PilotStateView,
        domain: Mapping[str, Any],
        rng: random.Random,
    ) -> list[int]:
        del state
        if self.config.mode == PilotDecisionMode.DETERMINISTIC:
            return deterministic_numbers(domain)
        return stochastic_numbers(domain, rng)


# A standalone mana activation in a priority window only floats mana. The Rules
# Core already offers every spell and ability payable from untapped sources and
# asks for payment through its own mana-payment decisions, so floated mana buys
# nothing the window does not already offer, and it empties at the end of the
# step (CR 106.4). It scores below passing (pass is never negative), so the
# pilot keeps its sources untapped for those payments instead of wasting them.
STANDALONE_MANA_ABILITY_UTILITY = -1.0


def _game_round(state: PilotStateView) -> int:
    """Round of the game the actor is in (1 for the first turn of every player).

    The engine's turn counter advances with every player's turn, so in a four-player pod
    ``state.turn`` is about four times the number of turns the actor has taken. The ramp terms
    below were written for a decay over the actor's own turns; with the raw counter they were
    spent by the actor's third turn, so a castable ramp spell lost to any dearer spell from then
    on (Chulane baseline 2026-11-09: 21 % of early castable ramp never cast).
    """
    return (max(1, state.turn) - 1) // max(1, state.pod_size) + 1


_SHORT_ID_SUFFIX_RE = re.compile(r"\s+\[[0-9a-fA-F]{3,8}\]\Z")


def _norm_plan_name(name: str) -> str:
    stripped = _SHORT_ID_SUFFIX_RE.sub("", name.strip())
    return stripped.split(" // ", 1)[0].strip().casefold()


def _plan_name_set(plan: Mapping[str, object], key: str) -> frozenset[str]:
    raw = plan.get(key)
    if not isinstance(raw, (list, tuple, set, frozenset)):
        return frozenset()
    return frozenset(_norm_plan_name(str(item)) for item in raw if isinstance(item, str) and item)


def _is_land_view(card: PilotActionView) -> bool:
    return bool(card.metadata.get("is_land", False))


class BasePilot:
    """Pure structural action evaluator.

    The pilot only ranks validated action descriptions. It never mutates game state.
    """

    pilot_name = "GenericCommanderPilot"

    def __init__(self, config: PilotConfig | None = None) -> None:
        self.config = config or PilotConfig(pilot_name=self.pilot_name)
        self.policy = _STRENGTH_POLICIES[self.config.strength]
        self.style = self.config.style
        self.deck_plan = self.config.deck_plan
        self._init_deck_plan_index(self.deck_plan)
        if self.config.weights is not None:
            self.weights = self.config.weights
        elif self.config.style is not None:
            from commander_lab.agents.style import style_weights

            self.weights = style_weights(self.config.style, self.config.strength)
        else:
            self.weights = self.default_weights(self.config.strength)
        self.temperature = self.config.temperature or self.policy.temperature
        self.mistake_rate = (
            self.policy.mistake_rate
            if self.config.mistake_rate is None
            else self.config.mistake_rate
        )
        if self.config.reserve_mana_target is not None:
            self.reserve_mana_target = self.config.reserve_mana_target
        elif self.config.style is not None:
            from commander_lab.agents.style import style_reserve_mana

            self.reserve_mana_target = style_reserve_mana(self.config.style)
        else:
            self.reserve_mana_target = self.policy.reserve_mana_target

    def _init_deck_plan_index(self, plan: Mapping[str, object] | None) -> None:
        self._plan_engines: frozenset[str] = frozenset()
        self._plan_answers: frozenset[str] = frozenset()
        self._plan_key_cards: frozenset[str] = frozenset()
        self._plan_combo_cards: frozenset[str] = frozenset()
        self._plan_protection_targets: frozenset[str] = frozenset()
        self._plan_tutor_rank: dict[str, int] = {}
        self._plan_combo_partners: dict[str, frozenset[str]] = {}
        self._plan_combos: tuple[frozenset[str], ...] = ()
        self._plan_combos_by_card: dict[str, tuple[frozenset[str], ...]] = {}
        self._plan_active = False
        if not isinstance(plan, Mapping):
            return

        self._plan_engines = _plan_name_set(plan, "engines")
        self._plan_answers = _plan_name_set(plan, "answers")
        self._plan_key_cards = _plan_name_set(plan, "key_cards")
        self._plan_protection_targets = _plan_name_set(plan, "protection_targets")

        combo_sets: list[frozenset[str]] = []
        raw_combos = plan.get("combos")
        if isinstance(raw_combos, (list, tuple)):
            for entry in raw_combos:
                if not isinstance(entry, Mapping):
                    continue
                cards = entry.get("cards")
                if not isinstance(cards, (list, tuple)):
                    continue
                folded = frozenset(
                    _norm_plan_name(str(c)) for c in cards if isinstance(c, str) and c.strip()
                )
                if len(folded) >= 2:
                    combo_sets.append(folded)
        self._plan_combos = tuple(combo_sets)

        combo_cards_folded = set(_plan_name_set(plan, "combo_cards"))
        partners_acc: dict[str, set[str]] = {}
        raw_partners = plan.get("combo_partners")
        if isinstance(raw_partners, Mapping):
            for card, partners in raw_partners.items():
                if not isinstance(card, str) or not isinstance(partners, (list, tuple)):
                    continue
                ckey = _norm_plan_name(card)
                pset = {
                    _norm_plan_name(str(p)) for p in partners if isinstance(p, str) and p.strip()
                }
                if ckey and pset:
                    partners_acc.setdefault(ckey, set()).update(pset)
                    combo_cards_folded.add(ckey)

        by_card_acc: dict[str, list[frozenset[str]]] = {}
        for cset in self._plan_combos:
            for ckey in cset:
                combo_cards_folded.add(ckey)
                by_card_acc.setdefault(ckey, []).append(cset)
                partners_acc.setdefault(ckey, set()).update(cset - {ckey})

        self._plan_combo_cards = frozenset(combo_cards_folded)
        self._plan_combo_partners = {k: frozenset(v) for k, v in partners_acc.items()}
        self._plan_combos_by_card = {k: tuple(v) for k, v in by_card_acc.items()}

        tutor_rank: dict[str, int] = {}
        raw_tutors = plan.get("tutor_priorities")
        if isinstance(raw_tutors, (list, tuple)) and raw_tutors:
            for item in raw_tutors:
                if isinstance(item, str) and item.strip():
                    norm = _norm_plan_name(item)
                    if norm and norm not in tutor_rank:
                        tutor_rank[norm] = len(tutor_rank)
        else:
            for card_name in (
                *sorted(self._plan_combo_cards),
                *sorted(self._plan_key_cards),
                *sorted(self._plan_engines),
                *sorted(self._plan_answers),
            ):
                if card_name not in tutor_rank:
                    tutor_rank[card_name] = len(tutor_rank)
        self._plan_tutor_rank = tutor_rank

        if not self._plan_protection_targets:
            self._plan_protection_targets = self._plan_combo_cards | self._plan_key_cards

        self._plan_active = bool(
            self._plan_engines
            or self._plan_answers
            or self._plan_key_cards
            or self._plan_combo_cards
            or self._plan_protection_targets
            or self._plan_tutor_rank
            or self._plan_combos
        )

    def plan_library_search_rank(
        self, card_name: str, visible_folded: frozenset[str]
    ) -> tuple[int, int]:
        """O(1) ranking key for an engine-offered library card during a tutor/search."""
        if not self._plan_active:
            return (0, 0)
        folded = _norm_plan_name(card_name)
        if not folded:
            return (0, 0)
        rank = self._plan_tutor_rank.get(folded, 999)
        if folded not in visible_folded:
            combos = self._plan_combos_by_card.get(folded, ())
            if any((combo - {folded}) <= visible_folded for combo in combos):
                return (4, -rank)
            partners = self._plan_combo_partners.get(folded, frozenset())
            if partners & visible_folded:
                return (3, -rank)
            if folded in self._plan_combo_cards:
                return (2, -rank)
        if folded in self._plan_tutor_rank:
            return (1, -rank)
        return (0, 0)

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        return _GENERIC_WEIGHTS[strength]

    # The opening hand is judged by what it is expected to do in the first six turns, against
    # what a fresh seven would do (the first Commander mulligan is free). The model is a least
    # squares fit of the mana a greedy six-turn play spends (scripts/mulligan_policy_eval.py) on
    # 58,500 seeded hands of the 195 precon decks; a quarter of the decks were held out and fit as
    # well as the rest (R2 0.33 on both). The score is in mana: expected mana minus that of a
    # fresh seven. What the hand can do matters more than how many lands it holds: the cells
    # below are the mean mana by lands (0-6) and by cheap spells (mana value 1-3) the hand's
    # lands can pay for (0-3); colours the lands cannot make, a commander whose colours they
    # cannot make, cheap ramp and card flow are added on top.
    # Refit on the 173-deck pool (#1038, 2026-10-26: 51,900 hands, 164 real + 9 SYNTHETIC decks,
    # 25% deck holdout): R2 0.3314 train / 0.3385 holdout vs 0.3298 / 0.3409 for these coefficients;
    # the holdout fit did not improve, so the coefficients stay (the linear model is at its limit; see scripts/mulligan_policy_eval.py fit_opening_hand_model).
    _OPENING_CELLS = (
        # castable cheap spells:  0      1      2      3
        (8.60, 9.49, 10.03, 9.74),  # 0 lands
        (10.15, 11.49, 11.20, 11.86),  # 1 land
        (11.77, 13.36, 14.38, 14.99),  # 2 lands
        (13.57, 15.65, 16.53, 16.68),  # 3 lands
        (15.27, 16.63, 17.15, 17.04),  # 4 lands
        (15.84, 16.78, 16.58, 16.58),  # 5 lands (3 cheap castable cannot occur)
        (15.31, 15.85, 15.85, 15.85),  # 6 lands (2 or more cannot occur)
    )
    _OPENING_COLOUR_GAP = -0.66  # share of the coloured spells up to value 4 the lands cannot pay
    _OPENING_COMMANDER_GAP = -3.85  # share of the commander's colours the lands cannot make
    _OPENING_FIRST_RAMP = 2.93  # one ramp card of value 2 or less
    _OPENING_SECOND_RAMP = 1.71  # a second one
    _OPENING_EARLY_VELOCITY = 0.09  # per draw or selection card of value 2 or less (max 2)
    _OPENING_EXPENSIVE = -0.03  # per card of value 5 or more
    # Six or seven lands leave one spell at most; the fit rates such a hand near a fresh seven
    # because it draws into spells, but a player with a free mulligan sends it back.
    _OPENING_FLOOD = -3.0
    # One land or none: cheap ramp needs lands to cast, so it cannot make up for them.
    _OPENING_LAND_LIGHT = -3.0
    _OPENING_FRESH_SEVEN = 15.18  # expected mana of a fresh seven under the same model
    # Mana a kept hand may fall short of a fresh seven (near-optimal pilot).
    _OPENING_KEEP_MARGIN = 1.0
    # Mana lost per card bottomed after the free mulligan (measured 1.6 to 2.0); the keep
    # rate and the mana spent are flat between 0.5 and 1.2, so the bar falls by 1.2.
    _OPENING_MULLIGAN_STEP = 1.2
    _OPENING_STRENGTH_STEP = 0.4  # selectivity offset between pilot strengths

    def opening_hand_score(
        self,
        cards: Iterable[PilotActionView],
        *,
        commander_names: tuple[str, ...] = (),
    ) -> float:
        card_list = list(cards)
        made: set[str] = set()
        lands = 0
        for card in card_list:
            if bool(card.metadata.get("is_land", False)):
                lands += 1
                facts = card_facts(card.card_name)
                if facts is not None:
                    made |= facts.colours_made
        coloured = blocked = castable = 0
        early_ramp = early_velocity = expensive = 0
        for card in card_list:
            if bool(card.metadata.get("is_land", False)):
                continue
            if card.mana_cost >= 5:
                expensive += 1
            if card.mana_cost <= 2:
                early_ramp += card.strength(CardRole.RAMP) > 0
                early_velocity += (
                    card.strength(CardRole.DRAW) + card.strength(CardRole.SELECTION)
                ) > 0
            facts = card_facts(card.card_name)
            # A card the catalog does not know has no colours here: its cost is the view's.
            pips = (
                {colour for colour in facts.pips() if colour in "WUBRG"}
                if facts is not None
                else set()
            )
            if pips and card.mana_cost <= 4:
                coloured += 1
                blocked += not pips <= made
            if 0 < card.mana_cost <= 3 and pips <= made:
                castable += 1
        commander_gap = 0.0
        commander = card_facts(commander_names[0]) if commander_names else None
        if commander is not None:
            needed = {colour for colour in commander.pips() if colour in "WUBRG"}
            if needed:
                commander_gap = len(needed - made) / len(needed)
        expected = (
            self._OPENING_CELLS[min(lands, 6)][min(castable, 3)]
            + self._OPENING_COLOUR_GAP * (blocked / coloured if coloured else 0.0)
            + self._OPENING_COMMANDER_GAP * commander_gap
            + self._OPENING_FIRST_RAMP * (early_ramp >= 1)
            + self._OPENING_SECOND_RAMP * (early_ramp >= 2)
            + self._OPENING_EARLY_VELOCITY * min(early_velocity, 2)
            + self._OPENING_EXPENSIVE * expensive
            + self._OPENING_FLOOD * (lands >= 6)
            + self._OPENING_LAND_LIGHT * (lands <= 1)
        )
        score = expected - self._OPENING_FRESH_SEVEN
        score += self.opening_hand_specialist_bonus(card_list, commander_names)
        return score

    def opening_hand_specialist_bonus(
        self,
        cards: list[PilotActionView],
        commander_names: tuple[str, ...],
    ) -> float:
        if not self._plan_active:
            return 0.0
        lands = 0
        non_land_folded: set[str] = set()
        key_hits = 0
        combo_hits = 0
        for card in cards:
            if bool(card.metadata.get("is_land", False)):
                lands += 1
                continue
            folded = _norm_plan_name(card.card_name)
            if not folded:
                continue
            non_land_folded.add(folded)
            if folded in self._plan_combo_cards:
                combo_hits += 1
            elif folded in self._plan_key_cards or folded in self._plan_engines:
                key_hits += 1
        bonus = min(0.90, combo_hits * 0.30 + key_hits * 0.25)
        if lands >= 2 and self._plan_combos:
            accessible = non_land_folded | {_norm_plan_name(c) for c in commander_names}
            if any(combo <= accessible for combo in self._plan_combos):
                bonus += 0.75
        return bonus

    def should_keep_opening_hand(
        self,
        cards: Iterable[PilotActionView],
        *,
        mulligans: int,
        free_first: bool,
        commander_names: tuple[str, ...],
        rng: random.Random,
    ) -> tuple[bool, float]:
        score = self.opening_hand_score(cards, commander_names=commander_names)
        # The margin is the measured optimum, which the strongest pilot plays; weaker pilots keep
        # more marginal hands (WEAK the most). Offsets are in the score's own unit (mana over the
        # first turns, see opening_hand_score).
        offsets = {
            PilotStrength.WEAK: -3 * self._OPENING_STRENGTH_STEP,
            PilotStrength.AVERAGE: -2 * self._OPENING_STRENGTH_STEP,
            PilotStrength.STRONG: -self._OPENING_STRENGTH_STEP,
            PilotStrength.NEAR_OPTIMAL_HEURISTIC: 0.0,
        }
        threshold = -self._OPENING_KEEP_MARGIN + offsets[self.config.strength]
        # A mulligan that costs a card makes a fresh seven worth less: the bar falls by the
        # cost of the extra bottomed card. The first Commander mulligan is free, so a hand seen
        # before any mulligan is compared with a full fresh seven.
        if mulligans >= 1 or not free_first:
            threshold -= self._OPENING_MULLIGAN_STEP
        if self.config.mode == PilotDecisionMode.DETERMINISTIC:
            return score >= threshold, score
        probability = self._logistic((score - threshold) / max(0.1, self.temperature))
        if self.mistake_rate and rng.random() < self.mistake_rate:
            probability = 1.0 - probability
        return rng.random() < probability, score

    def choose_bottom_cards(
        self,
        cards: Iterable[PilotActionView],
        count: int,
        *,
        commander_names: tuple[str, ...],
    ) -> tuple[str, ...]:
        """The ``count`` least valuable cards of an opening hand, worst first."""
        if count <= 0:
            return ()
        # #851: remove one card at a time against the shrinking hand, so
        # the land-count-dependent valuation in opening_card_value sees
        # the hand as it actually shrinks (two bottoms from 6 lands + 1
        # spell take two lands, not a land and then a spell).
        remaining = list(cards)
        bottomed: list[str] = []
        for _ in range(min(count, len(remaining))):
            land_count = sum(1 for card in remaining if _is_land_view(card))
            scored = sorted(
                remaining,
                # Twin-stable tiebreak: Rules-visible card name, never engine
                # identity (per-process UUIDs would make same-seed twins
                # bottom different cards). Residual same-name ties are
                # interchangeable.
                key=lambda card: (
                    self.opening_card_value(card, commander_names, land_count=land_count),
                    -card.mana_cost,
                    card.card_name,
                ),
            )
            chosen = scored[0]
            bottomed.append(chosen.action_id)
            remaining.remove(chosen)
        return tuple(bottomed)

    def opening_card_value(
        self,
        card: PilotActionView,
        commander_names: tuple[str, ...],
        *,
        land_count: int | None = None,
    ) -> float:
        del commander_names
        if bool(card.metadata.get("is_land", False)):
            # #851: a land's bottoming value depends on how many lands the
            # hand holds. The 1st-3rd land are worth more than any spell
            # (never bottom a land from a mana-normal hand); the 4th land
            # is worth an average spell (marginal); the 5th land and beyond
            # are worth less than an average spell (bottom the excess land,
            # not the action). Average spell here is floor_value +
            # immediate_impact (~0.8) plus small role bonuses.
            count = 3 if land_count is None else land_count
            if count <= 3:
                return 6.0
            if count == 4:
                return 1.5
            return 0.4
        value = card.floor_value + card.immediate_impact
        if card.mana_cost <= 2:
            value += card.strength(CardRole.RAMP) * 1.4
            value += card.strength(CardRole.DRAW) * 0.8
            value += card.strength(CardRole.SELECTION) * 0.7
            value += card.strength(CardRole.REMOVAL) * 0.45
            value += card.strength(CardRole.COUNTER) * 0.35
            value += card.strength(CardRole.PROTECTION) * 0.35
        value -= max(0.0, card.mana_cost - 4.0) * 0.45
        value -= card.turn_cycle_risk * 0.25
        return value + self._plan_card_bonus(card)

    def _plan_card_bonus(self, card: PilotActionView) -> float:
        if not self._plan_active:
            return 0.0
        folded = _norm_plan_name(card.card_name)
        if folded in self._plan_combo_cards:
            return 0.85
        if folded in self._plan_key_cards:
            return 0.55
        if folded in self._plan_engines:
            return 0.35
        return 0.0

    def choose_discards(
        self,
        cards: Iterable[PilotActionView],
        *,
        lands_in_play: int,
        lands_kept: int = 0,
    ) -> tuple[str, ...]:
        """All ``cards`` of a hand in a running game, the one to discard first in front.

        An opening hand is judged by how early its cards come down, so a dear card is a
        liability there. A running game is the opposite: the lands are on the table and the dear
        cards are the ones that win. ``lands_in_play`` are the actor's lands on the battlefield,
        ``lands_kept`` the lands in hand that the choice does not offer.
        """
        remaining = list(cards)
        ordered: list[str] = []
        while remaining:
            hand_lands = lands_kept + sum(1 for card in remaining if _is_land_view(card))
            dearest = max(
                (card.mana_cost for card in remaining if not _is_land_view(card)), default=0.0
            )
            chosen = min(
                remaining,
                # Twin-stable tiebreak by the visible name, never by engine identity.
                key=lambda card: (
                    self._running_game_card_value(card, lands_in_play, hand_lands, dearest),
                    card.card_name,
                ),
            )
            ordered.append(chosen.action_id)
            remaining.remove(chosen)
        return tuple(ordered)

    def _running_game_card_value(
        self, card: PilotActionView, lands_in_play: int, hand_lands: int, dearest: float
    ) -> float:
        lands = lands_in_play + hand_lands
        if _is_land_view(card):
            if lands <= 3:
                return 6.0
            if lands == 4:
                return 2.0
            # The next land drop is worth a cheap spell while the hand holds a card that needs
            # it; every land behind that one is surplus.
            return 1.4 if hand_lands == 1 and dearest > lands_in_play else 0.4
        # A card is worth its size once the lands pay for it, and less for each turn it waits.
        value = card.floor_value + card.immediate_impact + 0.25 * min(card.mana_cost, 7.0)
        payable_next_turn = lands_in_play + min(1, hand_lands)
        value -= 0.6 * max(0.0, card.mana_cost - payable_next_turn)
        early = lands_in_play < 5
        value += card.strength(CardRole.RAMP) * (1.4 if early and card.mana_cost <= 2 else 0.0)
        if card.strength(CardRole.RAMP) > 0 and not early:
            value -= 0.6
        value += card.strength(CardRole.DRAW) * 0.6
        value += card.strength(CardRole.REMOVAL) * 0.45
        value -= card.turn_cycle_risk * 0.25
        return value + self._plan_card_bonus(card)

    def evaluate_action(
        self, state: PilotStateView, action: PilotActionView
    ) -> PilotUtilityBreakdown:
        if action.metadata.get("floats_mana_only") is True:
            return PilotUtilityBreakdown(total_utility=STANDALONE_MANA_ABILITY_UTILITY)
        components = self._base_components(state, action)
        specialist_bonus = self.specialist_bonus(state, action, components)
        weighted = sum(components[name] * weight for name, weight in self.weights.as_dict().items())
        total = weighted + specialist_bonus
        return PilotUtilityBreakdown(
            **components,
            specialist_bonus=specialist_bonus,
            total_utility=total,
        )

    def choose_action(
        self,
        state: PilotStateView,
        actions: Iterable[PilotActionView],
        rng: random.Random,
    ) -> PilotDecision:
        candidates = list(actions)
        if not candidates:
            return PilotDecision(
                pilot_name=self.pilot_name,
                strength=self.config.strength,
                mode=self.config.mode,
            )
        # Invariant (Vorrangregel): game-winning actions and combos strictly precede other play
        winning = [
            a
            for a in candidates
            if a.metadata.get("combo_win") is True or a.metadata.get("game_winning") is True
        ]
        if winning:
            candidates = winning
        scored = [(action, self.evaluate_action(state, action)) for action in candidates]
        scored.sort(key=lambda item: (item[1].total_utility, item[0].action_id), reverse=True)
        scored = scored[: self.policy.shortlist]
        selected_action, selected_breakdown = self._select(scored, rng)
        return PilotDecision(
            pilot_name=self.pilot_name,
            strength=self.config.strength,
            mode=self.config.mode,
            selected_action_id=selected_action.action_id,
            selected_utility=selected_breakdown.total_utility,
            candidates=tuple(
                (action.action_id, breakdown.total_utility) for action, breakdown in scored
            ),
            selected_breakdown=selected_breakdown,
        )

    def should_take_reaction(
        self,
        state: PilotStateView,
        action: PilotActionView,
        rng: random.Random,
        *,
        threshold: float = 0.5,
    ) -> tuple[bool, PilotUtilityBreakdown]:
        breakdown = self.evaluate_action(state, action)
        if self.config.mode == PilotDecisionMode.DETERMINISTIC:
            return breakdown.total_utility >= threshold, breakdown
        probability = self._logistic(
            (breakdown.total_utility - threshold) / max(0.05, self.temperature)
        )
        if rng.random() < self.mistake_rate:
            probability = 1.0 - probability
        return rng.random() < probability, breakdown

    def choose_combat_target(
        self,
        state: PilotStateView,
        actions: Iterable[PilotActionView],
        rng: random.Random,
    ) -> PilotDecision:
        candidate_list = list(actions)
        # Invariant (Vorrangregel): an open lethal finish strictly overrides holding back
        lethal = [
            a
            for a in candidate_list
            if a.action_kind == "combat_target" and a.metadata.get("lethal_window") is True
        ]
        if lethal:
            active = [a for a in candidate_list if a.action_kind != "pass"]
            if active:
                candidate_list = active
        return self.choose_action(state, candidate_list, rng)

    def choose_target(
        self,
        state: PilotStateView,
        actions: Iterable[PilotActionView],
        rng: random.Random,
    ) -> PilotDecision:
        return self.choose_action(state, actions, rng)

    def choose_number(
        self,
        state: PilotStateView,
        domain: Mapping[str, Any],
        rng: random.Random,
    ) -> int:
        """Return one integer inside the authoritative scalar domain.

        BasePilot carries no numeric strategy: fail closed so an
        unconfigured pilot can never silently default a Rules decision.
        Concrete pilots implement strategy via _NumericStrategyMixin.
        """
        del state, domain, rng
        raise NotImplementedError("BasePilot has no numeric strategy; use a concrete pilot")

    def choose_numbers(
        self,
        state: PilotStateView,
        domain: Mapping[str, Any],
        rng: random.Random,
    ) -> list[int]:
        """Return one joint integer vector inside the authoritative legs/totals.

        BasePilot carries no numeric strategy: fail closed. Concrete
        pilots implement strategy via _NumericStrategyMixin.
        """
        del state, domain, rng
        raise NotImplementedError("BasePilot has no joint numeric strategy; use a concrete pilot")

    def specialist_bonus(
        self,
        state: PilotStateView,
        action: PilotActionView,
        components: dict[str, float],
    ) -> float:
        del state, action, components
        return 0.0

    def _select(
        self,
        scored: list[tuple[PilotActionView, PilotUtilityBreakdown]],
        rng: random.Random,
    ) -> tuple[PilotActionView, PilotUtilityBreakdown]:
        if self.config.mode == PilotDecisionMode.DETERMINISTIC:
            precision = self.policy.precision
            return max(
                scored,
                key=lambda item: (
                    round(item[1].total_utility, precision),
                    -item[0].mana_cost,
                    item[0].action_id,
                ),
            )
        if self.mistake_rate and rng.random() < self.mistake_rate:
            return scored[rng.randrange(len(scored))]
        best = max(item[1].total_utility for item in scored)
        logits = [
            math.exp(max(-40.0, (item[1].total_utility - best) / self.temperature))
            for item in scored
        ]
        total = sum(logits)
        roll = rng.random() * total
        cumulative = 0.0
        for item, weight in zip(scored, logits, strict=True):
            cumulative += weight
            if roll <= cumulative:
                return item
        return scored[-1]

    def _base_components(self, state: PilotStateView, action: PilotActionView) -> dict[str, float]:
        roles = action.roles
        mechanics = action.mechanic_tags
        opponent_count = max(0, state.pod_size - 1)
        life_pressure = max(0.0, (22.0 - state.life) / 10.0)
        enemy_pressure = max(0.0, state.enemy_board_total - state.board_power - state.engine_value)
        max_threat = max(action.target_threat, state.max_opponent_threat)
        remaining_mana = max(0.0, action.remaining_mana)
        interaction_roles = {CardRole.COUNTER, CardRole.PROTECTION, CardRole.REMOVAL}
        interaction_in_hand = sum(state.role_counts.get(role, 0) for role in interaction_roles)
        exposure_ratio = (
            state.exposure_before_next_turn / max(1, opponent_count) if opponent_count else 0.0
        )
        uncertainty = state.uncertainty_pressure
        all_in_exposure = float(action.metadata.get("all_in_exposure", 0.0))
        board_exposure = float(action.metadata.get("increases_board_exposure", 0.0))
        protected_finish = bool(action.metadata.get("protected_finish_window", False))
        expected_lethals = int(action.metadata.get("expected_lethal_opponents", 0))

        survival = 0.0
        survival += action.strength(CardRole.PROTECTION) * (1.5 + life_pressure)
        survival += action.strength(CardRole.WIPE) * min(3.0, enemy_pressure * 0.18)
        survival += action.strength(CardRole.REMOVAL) * min(2.5, max_threat * 0.12)
        survival += action.strength(CardRole.COUNTER) * min(2.5, action.threat_score * 0.3)
        graveyard_pressure = (
            action.threat_score
            if action.action_kind == "graveyard_target"
            else state.max_graveyard_pressure
        )
        survival += action.strength(CardRole.GRAVEYARD_HATE) * min(2.0, graveyard_pressure * 0.12)
        if action.action_kind == "commander" and life_pressure > 0.6:
            survival -= 0.5
        if action.action_kind == "commander":
            survival -= state.commander_denial_risk * (0.45 + 0.85 * exposure_ratio)
            survival -= state.boardwipe_risk * board_exposure * 0.8
            survival -= all_in_exposure * (0.25 + uncertainty * 0.65)
        elif board_exposure > 0.0:
            survival -= state.boardwipe_risk * board_exposure * 0.55

        raw_value = (
            action.floor_value
            + action.immediate_impact
            + sum(action.role_strengths.values()) * 0.35
            + action.base_power * 0.08
        )
        target_only = action.action_kind in {
            "combat_target",
            "removal_target",
            "graveyard_target",
        }
        mana_efficiency = (
            0.0
            if action.action_kind == "pass" or target_only
            else raw_value / max(0.75, action.mana_cost)
        )
        if CardRole.RAMP in roles:
            mana_efficiency += action.strength(CardRole.RAMP) * max(
                0.2, 1.7 - _game_round(state) * 0.14
            )
        if action.mana_cost == 0 and action.action_kind != "pass":
            mana_efficiency += 1.0

        card_advantage = (
            action.strength(CardRole.DRAW) * (1.5 if state.hand_size <= 4 else 0.9)
            + action.strength(CardRole.SELECTION) * 0.8
            + action.strength(CardRole.RECURSION) * min(2.0, state.graveyard_size * 0.15)
            + action.strength(CardRole.ENGINE) * 0.45
        )

        tempo = (
            action.immediate_impact * 0.35
            if action.action_kind == "pass"
            else action.immediate_impact * 1.15 + max(0.0, 2.5 - action.mana_cost) * 0.18
        )
        tempo += action.strength(CardRole.REMOVAL) * min(2.0, action.target_threat * 0.15)
        tempo += action.strength(CardRole.COUNTER) * min(2.0, action.threat_score * 0.25)
        tempo += action.strength(CardRole.RAMP) * max(0.0, 1.4 - _game_round(state) * 0.12)
        tempo -= action.turn_cycle_risk * 0.7

        package_density = (
            state.role_counts.get(CardRole.ENABLER, 0)
            + state.role_counts.get(CardRole.TOKEN_SOURCE, 0)
            + state.role_counts.get(CardRole.LAND_SYNERGY, 0)
            + state.role_counts.get(CardRole.SACRIFICE_OUTLET, 0)
        )
        engine_development = (
            action.strength(CardRole.ENGINE) * (1.45 if state.turn <= 7 else 0.9)
            + action.strength(CardRole.ENABLER) * 0.7
            + action.strength(CardRole.TOKEN_SOURCE) * 0.8
            + action.strength(CardRole.PAYOFF) * min(2.2, package_density * 0.18)
        )
        if StructuralMechanic.TOKEN_ENGINE in mechanics:
            engine_development += 0.45 + min(0.8, state.tokens * 0.08)
        if StructuralMechanic.ARTIFACT_ENGINE in mechanics:
            engine_development += 0.45
        if StructuralMechanic.GO_WIDE in mechanics:
            engine_development += 0.25 + min(0.8, state.tokens * 0.06)

        if self.reserve_mana_target > 0 and interaction_in_hand:
            reserve_ratio = min(1.5, remaining_mana / self.reserve_mana_target)
            interaction_reserve = max(-0.8, reserve_ratio * 0.8 - 0.4)
        else:
            interaction_reserve = 0.0
        if action.action_kind == "pass" and interaction_in_hand:
            preserve_bonus = {
                PilotStrength.WEAK: 0.0,
                PilotStrength.AVERAGE: 0.3,
                PilotStrength.STRONG: 0.55,
                PilotStrength.NEAR_OPTIMAL_HEURISTIC: 1.2,
            }[self.config.strength]
            threat_context = min(1.35, 0.35 + state.max_opponent_threat * 0.08 + state.turn * 0.025)
            interaction_reserve += preserve_bonus * threat_context
            if bool(action.metadata.get("flexible_interaction", False)):
                interaction_reserve += uncertainty * (0.9 + exposure_ratio * 0.65)
                interaction_reserve += state.stack_pressure * 0.35
        if roles.intersection(interaction_roles) and action.action_kind in {"card", "commander"}:
            interaction_reserve -= 0.7
        if action.action_kind in {"counter", "protection"}:
            interaction_reserve += min(2.5, action.threat_score * 0.22)
            urgency = min(1.0, action.threat_score / 8.0)
            if not bool(action.metadata.get("known_win_attempt", False)):
                interaction_reserve -= (1.0 - urgency) * uncertainty * (1.2 + 0.7 * exposure_ratio)
        if interaction_in_hand == 0:
            interaction_reserve *= 0.35

        commander_value = action.commander_synergy * (1.3 if state.commander_online else 0.75)
        if action.action_kind == "commander":
            commander_value += 1.2 + action.base_power * 0.15
        if CardRole.COMBAT_PAYOFF in roles and state.commander_online:
            commander_value += action.strength(CardRole.COMBAT_PAYOFF) * 1.15
        if StructuralMechanic.COMMANDER_DAMAGE_SUPPORT in mechanics:
            commander_value += 1.0 if state.commander_online else -0.45
        if (
            StructuralMechanic.COMMANDER_DEPENDENT in mechanics
            and not state.commander_online
            and action.action_kind != "commander"
        ):
            commander_value -= 0.6
        if StructuralMechanic.COMMANDER_INDEPENDENT in mechanics and not state.commander_online:
            commander_value += 0.35
        if CardRole.PROTECTION in roles and state.commander_online:
            max_commander_power = max(
                (commander.power for commander in state.commanders if commander.on_battlefield),
                default=0.0,
            )
            commander_value += action.strength(CardRole.PROTECTION) * (
                0.6 + max_commander_power * 0.08
            )

        threat_reduction = (
            action.strength(CardRole.REMOVAL) * min(3.0, action.target_threat * 0.2)
            + action.strength(CardRole.WIPE) * min(4.0, enemy_pressure * 0.16)
            + action.strength(CardRole.COUNTER) * min(3.0, action.threat_score * 0.3)
            + action.strength(CardRole.GRAVEYARD_HATE) * min(2.5, graveyard_pressure * 0.13)
        )
        if state.archenemy_player_id and action.target_player_id == state.archenemy_player_id:
            threat_reduction += 0.45 + min(0.55, action.target_threat * 0.05)

        lethal_pressure = max(0.0, (22.0 - state.lowest_opponent_life) / 7.0)
        win_progress = (
            action.strength(CardRole.FINISHER) * (1.3 + lethal_pressure)
            + action.strength(CardRole.COMBAT_PAYOFF)
            * (0.6 + (0.8 if state.commander_online else 0.0))
            + action.strength(CardRole.PAYOFF) * 0.45
            + action.base_power * 0.12
            + action.multiplayer_scaling * opponent_count * 0.25
        )
        if action.action_kind == "combat_target":
            win_progress += max(0.0, 18.0 - float(action.metadata.get("target_life", 40.0))) * 0.12
            win_progress += float(action.metadata.get("commander_damage_pressure", 0.0)) * 0.18
            # This is the attack evaluator's estimate of an open finishing window,
            # not a prediction that combat damage or elimination will occur.
            if action.metadata.get("lethal_window") is True:
                win_progress += 8.0
        if StructuralMechanic.TABLE_DAMAGE in mechanics:
            win_progress += max(0, opponent_count - 1) * (
                0.35 + max(0.0, action.multiplayer_scaling) * 0.18
            )
        if StructuralMechanic.FINISHER_COMPRESSION in mechanics:
            win_progress += 0.65 + max(0, opponent_count - 1) * 0.22
        if StructuralMechanic.COMMANDER_DAMAGE_SUPPORT in mechanics and state.commander_online:
            win_progress += 0.55
        if StructuralMechanic.COMMANDER_DEPENDENT in mechanics and not state.commander_online:
            # Commander-dependent payoffs should not retain their full finishing
            # value after the commander has been removed.  This keeps collateral
            # table-damage/combat payoffs distinct from independent finish axes.
            win_progress *= 0.35
        if expected_lethals > 0:
            win_progress += min(4.5, expected_lethals * 1.35)
            if protected_finish:
                win_progress += 0.9
        finish_probability = float(action.metadata.get("finish_probability", 1.0))
        if CardRole.FINISHER in roles and expected_lethals == 0 and finish_probability < 0.2:
            win_progress -= 1.8

        political_visibility = (
            action.strength(CardRole.ENGINE) * (1.0 - action.immediate_impact * 0.35)
            + action.strength(CardRole.PAYOFF) * 0.75
            + action.strength(CardRole.FINISHER) * 0.8
            + max(0.0, action.base_power - 4.0) * 0.13
            + action.multiplayer_scaling * opponent_count * 0.18
        )
        if action.action_kind in {"counter", "protection"}:
            political_visibility *= 0.4
        if CardRole.WIPE in roles:
            political_visibility += 0.55
        political_visibility += board_exposure * (0.45 + state.boardwipe_risk * 0.35)
        if state.actor_is_archenemy:
            political_visibility += max(0.0, board_exposure) * 0.75

        rebuild_capacity = (
            action.strength(CardRole.RECURSION) * 1.4
            + action.strength(CardRole.DRAW) * 0.75
            + action.strength(CardRole.LAND_SYNERGY) * 0.65
            + action.strength(CardRole.ENGINE) * max(0.0, 0.8 - action.turn_cycle_risk * 0.5)
            + action.strength(CardRole.PROTECTION) * 0.6
        )
        if StructuralMechanic.REBUILD in mechanics:
            rebuild_capacity += 1.2
        if StructuralMechanic.LAND_RECURSION in mechanics:
            rebuild_capacity += 0.9 + min(0.8, state.graveyard_size * 0.04)
        if StructuralMechanic.GRAVEYARD_RECURSION in mechanics:
            rebuild_capacity += 0.75 + min(0.8, state.graveyard_size * 0.035)
        if StructuralMechanic.COMMANDER_INDEPENDENT in mechanics and not state.commander_online:
            rebuild_capacity += 0.35
        if bool(action.metadata.get("preserves_rebuild", False)):
            rebuild_capacity += 0.8 + state.boardwipe_risk * 0.9
        if StructuralMechanic.REBUILD in mechanics:
            rebuild_capacity += state.boardwipe_risk * 0.65
        if StructuralMechanic.COMMANDER_INDEPENDENT in mechanics:
            rebuild_capacity += state.commander_denial_risk * 0.35

        components = {
            "survival": survival,
            "mana_efficiency": mana_efficiency,
            "card_advantage": card_advantage,
            "tempo": tempo,
            "engine_development": engine_development,
            "interaction_reserve": interaction_reserve,
            "commander_value": commander_value,
            "threat_reduction": threat_reduction,
            "win_progress": win_progress,
            "political_visibility": political_visibility,
            "rebuild_capacity": rebuild_capacity,
        }
        if self._plan_active:
            self._apply_deck_plan_components(
                state, action, components, interaction_in_hand=interaction_in_hand
            )
        return components

    def _apply_deck_plan_components(
        self,
        state: PilotStateView,
        action: PilotActionView,
        components: dict[str, float],
        *,
        interaction_in_hand: int,
    ) -> None:
        if action.action_kind == "pass":
            if interaction_in_hand and self._plan_protection_targets:
                on_board = {_norm_plan_name(n) for n in state.battlefield_names} | {
                    _norm_plan_name(c.name) for c in state.commanders if c.on_battlefield
                }
                if on_board & self._plan_protection_targets:
                    components["interaction_reserve"] += 0.25
            return

        name = _norm_plan_name(action.card_name)
        if not name:
            return

        if action.action_kind == "protection":
            if (
                bool(action.metadata.get("target_is_actor_controlled", False))
                and name in self._plan_protection_targets
            ):
                components["survival"] += 0.90
            return

        if action.action_kind not in {"card", "commander"}:
            return

        combos = self._plan_combos_by_card.get(name, ())
        if combos:
            board_cmd = {_norm_plan_name(n) for n in state.battlefield_names} | {
                _norm_plan_name(c.name) for c in state.commanders if c.on_battlefield
            }
            all_known = (
                board_cmd
                | {_norm_plan_name(n) for n in state.hand_names}
                | {_norm_plan_name(c.name) for c in state.commanders}
            )
            if any((combo - {name}) <= board_cmd for combo in combos):
                components["win_progress"] += 3.2
            elif any((combo - {name}) <= all_known for combo in combos):
                components["win_progress"] += 1.6
                components["engine_development"] += 0.60
            elif self._plan_combo_partners.get(name, frozenset()) & all_known:
                components["engine_development"] += 0.75
            else:
                components["engine_development"] += 0.30

        if name in self._plan_key_cards:
            components["engine_development"] += 0.45
        if name in self._plan_engines:
            components["engine_development"] += 0.35
        if name in self._plan_answers and (
            state.max_opponent_threat >= 6.0 or state.stack_pressure > 0.0
        ):
            components["threat_reduction"] += 0.30

    @staticmethod
    def _logistic(value: float) -> float:
        if value >= 0:
            exp = math.exp(-min(40.0, value))
            return 1.0 / (1.0 + exp)
        exp = math.exp(min(40.0, value))
        return exp / (1.0 + exp)


class KorvoldPilot(_NumericStrategyMixin, BasePilot):
    """Retired former-own-deck pilot; rejected by live routing (`live_routing.build_pilot`) and retained only for legacy/ensemble paths."""

    pilot_name = "KorvoldPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = _GENERIC_WEIGHTS[strength].model_dump()
        base.update(
            engine_development=base["engine_development"] + 0.2,
            commander_value=base["commander_value"] + 0.25,
            rebuild_capacity=base["rebuild_capacity"] + 0.25,
            win_progress=base["win_progress"] + 0.15,
        )
        return PilotUtilityWeights(**base)

    def opening_hand_specialist_bonus(
        self,
        cards: list[PilotActionView],
        commander_names: tuple[str, ...],
    ) -> float:
        del commander_names
        land_synergy = sum(card.strength(CardRole.LAND_SYNERGY) for card in cards)
        token_sources = sum(card.strength(CardRole.TOKEN_SOURCE) for card in cards)
        outlets = sum(card.strength(CardRole.SACRIFICE_OUTLET) for card in cards)
        ramp = sum(card.strength(CardRole.RAMP) for card in cards if card.mana_cost <= 2)
        protection = sum(card.strength(CardRole.PROTECTION) for card in cards)
        bonus = min(1.2, land_synergy * 0.25) + min(1.0, ramp * 0.35)
        if token_sources and outlets:
            bonus += 0.9
        if protection:
            bonus += 0.25
        return bonus

    def opening_card_value(
        self,
        card: PilotActionView,
        commander_names: tuple[str, ...],
        *,
        land_count: int | None = None,
    ) -> float:
        value = super().opening_card_value(card, commander_names, land_count=land_count)
        value += card.strength(CardRole.RAMP) * 0.45
        value += card.strength(CardRole.LAND_SYNERGY) * 0.35
        value += card.strength(CardRole.TOKEN_SOURCE) * 0.25
        value += card.strength(CardRole.SACRIFICE_OUTLET) * 0.3
        value += card.strength(CardRole.PROTECTION) * 0.2
        return value

    def specialist_bonus(
        self,
        state: PilotStateView,
        action: PilotActionView,
        components: dict[str, float],
    ) -> float:
        del components
        names = set(state.battlefield_names)
        commander = next(
            (item for item in state.commanders if item.name == "Korvold, Fae-Cursed King"), None
        )
        korvold_online = bool(commander and commander.on_battlefield)
        sacrifice_material = state.tokens + state.resources * 0.55
        sacrifice_material += state.role_counts.get(CardRole.TOKEN_SOURCE, 0) * 0.45
        outlets = state.role_counts.get(CardRole.SACRIFICE_OUTLET, 0)
        land_package = state.role_counts.get(CardRole.LAND_SYNERGY, 0)
        bonus = 0.0
        exposure_ratio = state.exposure_before_next_turn / max(1, state.pod_size - 1)

        if action.action_kind == "commander" and action.card_name == "Korvold, Fae-Cursed King":
            immediate_value = sacrifice_material + outlets * 0.8 + land_package * 0.35
            bonus += min(4.5, immediate_value * 0.42)
            if (
                state.mana_available - action.mana_cost >= 1.0
                or "Lightning Greaves" in names
                or "Swiftfoot Boots" in names
            ):
                bonus += 0.8
            if immediate_value < 1.0:
                bonus -= 4.85
                if state.mana_available - action.mana_cost < 1.0 and not (
                    {"Lightning Greaves", "Swiftfoot Boots"} & names
                ):
                    bonus -= 1.0
            protected_window = bool(action.metadata.get("protected_window", False)) or bool(
                {"Lightning Greaves", "Swiftfoot Boots"} & names
            )
            denial_penalty = state.commander_denial_risk * (1.4 + 1.5 * exposure_ratio)
            if protected_window:
                denial_penalty *= 0.35
            bonus -= denial_penalty
            bonus -= (
                state.boardwipe_risk
                * float(action.metadata.get("increases_board_exposure", 0.45))
                * 1.1
            )
        if CardRole.SACRIFICE_OUTLET in action.roles:
            bonus += 0.7 + min(2.0, sacrifice_material * 0.3)
            if korvold_online:
                bonus += 1.0
        if CardRole.TOKEN_SOURCE in action.roles:
            bonus += 0.45 + outlets * 0.25 + (0.6 if korvold_online else 0.0)
        if CardRole.LAND_SYNERGY in action.roles:
            bonus += 0.35 + min(1.4, land_package * 0.18)
            if action.card_name in {"Splendid Reclamation", "Aftermath Analyst"}:
                bonus += min(2.2, state.graveyard_size * 0.11)
        if CardRole.PROTECTION in action.roles and korvold_online:
            bonus += 1.1 + max(0.0, (commander.power - 4.0) * 0.12 if commander else 0.0)
        if action.action_kind == "protection":
            protected_value = float(action.metadata.get("protected_permanent_value", 4.0))
            protecting_commander = bool(action.metadata.get("protecting_commander", False))
            if protecting_commander:
                bonus += 1.0 + min(1.5, protected_value * 0.08)
            elif protected_value <= 2.0:
                bonus -= 6.2 + state.uncertainty_pressure * 1.2
            elif protected_value < 4.0:
                bonus -= 1.6
        if CardRole.GRAVEYARD_HATE in action.roles:
            bonus += min(1.8, state.max_graveyard_pressure * 0.12)
        if CardRole.ENGINE in action.roles and not korvold_online:
            bonus += action.floor_value * 0.45
        if CardRole.RECURSION in action.roles:
            bonus += min(1.6, state.graveyard_size * 0.09)
        if StructuralMechanic.SACRIFICE_PAYOFF in action.mechanic_tags:
            bonus += min(1.3, sacrifice_material * 0.16 + outlets * 0.18)
        if "sacrifice_material_quality" in action.metadata:
            bonus += float(action.metadata["sacrifice_material_quality"]) * 0.65
        if StructuralMechanic.REBUILD in action.mechanic_tags and state.board_power <= 4.0:
            bonus += 0.75 + min(1.0, state.graveyard_size * 0.05)
        if StructuralMechanic.COMMANDER_INDEPENDENT in action.mechanic_tags and not korvold_online:
            bonus += 0.45
        if StructuralMechanic.TABLE_DAMAGE in action.mechanic_tags:
            bonus += max(0, state.pod_size - 3) * 0.32
        if action.card_name in {
            "Mirkwood Bats",
            "Exsanguinate",
            "Massacre Wurm",
            "Hearthhull, the Worldseed",
        }:
            bonus += 0.9 + max(0, state.pod_size - 3) * 0.35
        expected_lethals = int(action.metadata.get("expected_lethal_opponents", 0))
        if expected_lethals:
            bonus += min(3.0, expected_lethals * 0.85)
        if (
            CardRole.FINISHER in action.roles
            and expected_lethals == 0
            and float(action.metadata.get("finish_probability", 1.0)) < 0.2
        ):
            bonus -= 2.0
        if (CardRole.COMBAT_PAYOFF in action.roles or action.base_power >= 5) and korvold_online:
            bonus += 0.4
        all_in_exposure = float(action.metadata.get("all_in_exposure", 0.0))
        if all_in_exposure >= 0.65 and state.uncertainty_pressure >= 0.6 and exposure_ratio >= 0.75:
            bonus -= all_in_exposure * (3.3 + state.uncertainty_pressure * 1.2)
        if (
            action.action_kind == "commander"
            and all_in_exposure >= 0.75
            and state.commander_denial_risk >= 0.6
        ):
            bonus -= 1.8 + state.commander_denial_risk * exposure_ratio * 1.8
        if action.action_kind == "combat_target":
            pressure = float(action.metadata.get("commander_damage_pressure", 0.0))
            bonus += pressure * 0.28
        return bonus


class RogShaiPilot(_NumericStrategyMixin, BasePilot):
    pilot_name = "RogShaiPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = _GENERIC_WEIGHTS[strength].model_dump()
        base.update(
            interaction_reserve=base["interaction_reserve"] + 0.35,
            commander_value=base["commander_value"] + 0.3,
            win_progress=base["win_progress"] + 0.25,
            tempo=base["tempo"] + 0.1,
        )
        return PilotUtilityWeights(**base)

    def opening_hand_specialist_bonus(
        self,
        cards: list[PilotActionView],
        commander_names: tuple[str, ...],
    ) -> float:
        del commander_names
        cheap_noncreature = sum(
            card.mana_cost <= 2
            and not bool(card.metadata.get("is_creature", False))
            and not bool(card.metadata.get("is_land", False))
            for card in cards
        )
        protection = sum(card.strength(CardRole.PROTECTION) for card in cards)
        counters = sum(card.strength(CardRole.COUNTER) for card in cards)
        combat_draw = sum(
            card.card_name in {"Combat Research", "Curiosity", "Staggering Insight"}
            for card in cards
        )
        bonus = min(1.3, cheap_noncreature * 0.22)
        bonus += min(0.9, (protection + counters) * 0.3)
        if combat_draw and not (protection or counters):
            bonus -= 0.35
        return bonus

    def opening_card_value(
        self,
        card: PilotActionView,
        commander_names: tuple[str, ...],
        *,
        land_count: int | None = None,
    ) -> float:
        value = super().opening_card_value(card, commander_names, land_count=land_count)
        if card.mana_cost <= 2 and not bool(card.metadata.get("is_land", False)):
            value += 0.3
        value += card.strength(CardRole.COUNTER) * 0.3
        value += card.strength(CardRole.PROTECTION) * 0.35
        value += card.strength(CardRole.SELECTION) * 0.25
        if card.card_name in {"Combat Research", "Curiosity", "Staggering Insight"}:
            value -= 0.2
        return value

    def specialist_bonus(
        self,
        state: PilotStateView,
        action: PilotActionView,
        components: dict[str, float],
    ) -> float:
        del components
        names = set(state.battlefield_names)
        ishai = next(
            (item for item in state.commanders if item.name == "Ishai, Ojutai Dragonspeaker"), None
        )
        rograkh = next(
            (item for item in state.commanders if item.name == "Rograkh, Son of Rohgahh"), None
        )
        ishai_online = bool(ishai and ishai.on_battlefield)
        rograkh_online = bool(rograkh and rograkh.on_battlefield)
        reserve_after = action.remaining_mana
        has_protection = state.role_counts.get(CardRole.PROTECTION, 0) > 0
        has_counter = state.role_counts.get(CardRole.COUNTER, 0) > 0
        spellslinger_online = bool(
            {"Kykar, Wind's Fury", "Whirlwind of Thought", "Storm-Kiln Artist", "Guttersnipe"}
            & names
        )
        bonus = 0.0
        exposure_ratio = state.exposure_before_next_turn / max(1, state.pod_size - 1)

        if action.action_kind == "commander" and action.card_name == "Rograkh, Son of Rohgahh":
            bonus += 1.8
            if state.turn <= 2:
                bonus += 1.0
            if "Springleaf Drum" in state.hand_names or "Relic of Legends" in state.hand_names:
                bonus += 0.8
        if action.action_kind == "commander" and action.card_name == "Ishai, Ojutai Dragonspeaker":
            bonus += 0.55 * max(1, state.pod_size - 1)
            protected_window = reserve_after >= 1.0 and (has_protection or has_counter)
            if protected_window:
                bonus += 1.4
            elif state.max_opponent_threat >= 7.0:
                bonus -= 0.9
            denial_penalty = state.commander_denial_risk * (2.0 + 2.0 * exposure_ratio)
            if protected_window:
                denial_penalty *= 0.35
            bonus -= denial_penalty
            if reserve_after < 1.0 and (has_protection or has_counter):
                bonus -= 1.4 + exposure_ratio * 1.2
            bonus -= (
                state.boardwipe_risk
                * float(action.metadata.get("increases_board_exposure", 0.45))
                * 1.2
            )
            if ishai and ishai.next_cost >= 7.0 and not protected_window:
                bonus -= min(2.5, (ishai.next_cost - 4.0) * 0.45)
        if action.card_name in {"Combat Research", "Curiosity", "Staggering Insight"}:
            if ishai_online:
                bonus += 1.4 + (ishai.power if ishai else 1.0) * 0.08
                if reserve_after >= 1.0 or has_protection:
                    bonus += 0.8
                # Do not expose a combat-draw aura into a developed hostile
                # engine/interaction window when doing so consumes the reserve.
                if state.max_opponent_threat >= 9.0 and reserve_after < 1.0:
                    bonus -= 10.0
                elif state.max_opponent_threat >= 9.0:
                    bonus -= 7.5
                elif state.max_opponent_threat >= 8.0 and reserve_after < 1.0:
                    bonus -= 9.0
                elif (
                    state.max_opponent_threat >= 7.0 and reserve_after < 1.0 and not has_protection
                ):
                    bonus -= 5.0
            else:
                bonus -= 2.0 if rograkh_online else 6.0
        if action.card_name == "Jeska, Thrice Reborn":
            if ishai_online:
                bonus += 1.0 + max(0.0, (ishai.power - 5.0) * 0.22 if ishai else 0.0)
            else:
                bonus -= 1.0
            expected_lethals = int(action.metadata.get("expected_lethal_opponents", 0))
            protected_finish = bool(action.metadata.get("protected_finish_window", False))
            if expected_lethals > 0:
                bonus += 1.6 + min(1.8, expected_lethals * 0.7)
                if protected_finish:
                    bonus += 0.8
            elif (
                "expected_lethal_opponents" in action.metadata
                or "protected_finish_window" in action.metadata
            ) and not protected_finish:
                bonus -= 4.8 + state.uncertainty_pressure * 1.2
        if action.card_name == "Kediss, Emberclaw Familiar":
            if ishai_online:
                bonus += 0.9 + max(0, state.pod_size - 2) * 0.35
            else:
                # Kediss needs a commander that actually connects; Rograkh is
                # not a meaningful substitute for an offline Ishai damage axis.
                bonus -= 2.2
        if StructuralMechanic.COMMANDER_DAMAGE_SUPPORT in action.mechanic_tags:
            bonus += 0.65 + (0.35 if ishai_online else -0.9)
        if StructuralMechanic.TABLE_DAMAGE in action.mechanic_tags and ishai_online:
            bonus += max(0, state.pod_size - 3) * 0.4
        if StructuralMechanic.COMMANDER_INDEPENDENT in action.mechanic_tags and not ishai_online:
            bonus += 0.5
        if action.card_name in {
            "Duelist's Heritage",
            "Psychotic Fury",
            "Boros Charm",
            "Sunhome, Fortress of the Legion",
        }:
            if ishai_online:
                bonus += 0.8 + max(0.0, (ishai.power - 4.0) * 0.12 if ishai else 0.0)
            else:
                bonus -= 0.35
        if CardRole.PROTECTION in action.roles:
            if ishai_online:
                bonus += 1.0 + max(0.0, (ishai.power - 4.0) * 0.1 if ishai else 0.0)
            if action.action_kind == "protection":
                bonus += min(2.0, action.threat_score * 0.2)
                protected_value = float(action.metadata.get("protected_permanent_value", 4.0))
                if bool(action.metadata.get("protecting_commander", False)):
                    bonus += 1.0 + min(1.8, protected_value * 0.1)
                elif protected_value <= 2.0:
                    bonus -= 4.0
                else:
                    bonus -= max(0.0, 4.0 - protected_value) * 0.5
        if CardRole.COUNTER in action.roles:
            if reserve_after < 1.0 and action.action_kind == "card":
                bonus -= 1.0
            if action.action_kind == "counter":
                bonus += min(2.4, action.threat_score * 0.25)
                if bool(action.metadata.get("known_win_attempt", False)):
                    bonus += 1.3
                elif action.threat_score <= 3.0:
                    bonus -= 2.6 + state.uncertainty_pressure * 1.6 + exposure_ratio * 0.55
        if action.action_kind == "pass" and (has_counter or has_protection):
            # In uncertain/high-threat pods, holding flexible interaction is a
            # positive action rather than a zero-value non-action.
            bonus += max(0.0, state.max_opponent_threat - 6.0) * 0.55
        if action.card_name in {
            "Kykar, Wind's Fury",
            "Veyran, Voice of Duality",
            "Whirlwind of Thought",
            "Storm-Kiln Artist",
            "Guttersnipe",
        }:
            bonus += 0.45
            if not ishai_online or spellslinger_online:
                bonus += 0.55
            bonus += state.commander_denial_risk * 1.1
            bonus += state.boardwipe_risk * (
                0.45 if StructuralMechanic.COMMANDER_INDEPENDENT in action.mechanic_tags else 0.0
            )
        if (
            not ishai_online
            and action.roles.intersection({CardRole.ENGINE, CardRole.DRAW})
            and action.floor_value >= 0.7
        ):
            bonus += 0.35
        if rograkh_online and action.card_name in {"Springleaf Drum", "Relic of Legends"}:
            bonus += 0.7
        if action.action_kind == "combat_target":
            pressure = float(action.metadata.get("commander_damage_pressure", 0.0))
            bonus += pressure * 0.42
            if float(action.metadata.get("target_life", 40.0)) <= 12.0:
                bonus += 0.8
            if state.archenemy_player_id and action.target_player_id == state.archenemy_player_id:
                bonus += 0.65
        return bonus


class KorvoldValuePilot(KorvoldPilot):
    """Retired former-own-deck pilot; rejected by live routing (`live_routing.build_pilot`) and retained only for legacy/ensemble paths."""

    pilot_name = "KorvoldValuePilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            card_advantage=base["card_advantage"] + 0.35,
            engine_development=base["engine_development"] + 0.30,
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if CardRole.DRAW in action.roles or CardRole.ENGINE in action.roles:
            bonus += 0.55 + action.floor_value * 0.25
        if action.action_kind == "commander" and action.immediate_impact < 0.8:
            bonus -= 0.8
        return bonus


class KorvoldSacrificePilot(KorvoldPilot):
    """Retired former-own-deck pilot; rejected by live routing (`live_routing.build_pilot`) and retained only for legacy/ensemble paths."""

    pilot_name = "KorvoldSacrificePilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            engine_development=base["engine_development"] + 0.25,
            win_progress=base["win_progress"] + 0.15,
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {
            "korvold-token-sacrifice-material",
            "korvold-free-sacrifice-outlets",
        }:
            bonus += 0.35

        material = state.tokens + state.resources
        if CardRole.SACRIFICE_OUTLET in action.roles:
            bonus += 1.6 + min(1.6, material * 0.22)
        if CardRole.TOKEN_SOURCE in action.roles:
            bonus += 0.55
        if action.metadata.get("sacrifice_value", 0):
            bonus += float(action.metadata["sacrifice_value"]) * 0.35
        return bonus


class KorvoldLandRebuildPilot(KorvoldPilot):
    """Retired former-own-deck pilot; rejected by live routing (`live_routing.build_pilot`) and retained only for legacy/ensemble paths."""

    pilot_name = "KorvoldLandRebuildPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            rebuild_capacity=base["rebuild_capacity"] + 0.55, survival=base["survival"] + 0.15
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {"korvold-land-sacrifice-recursion", "korvold-wipe-rebuild"}:
            bonus += 0.40

        if CardRole.LAND_SYNERGY in action.roles or CardRole.RECURSION in action.roles:
            bonus += 0.65 + min(1.4, state.graveyard_size * 0.08)
        if bool(action.metadata.get("rebuild_line", False)):
            bonus += 1.2
        if bool(action.metadata.get("graveyard_hate_exposed", False)):
            bonus -= 7.0
        return bonus


class KorvoldAggressivePilot(KorvoldPilot):
    """Retired former-own-deck pilot; rejected by live routing (`live_routing.build_pilot`) and retained only for legacy/ensemble paths."""

    pilot_name = "KorvoldAggressivePilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            tempo=base["tempo"] + 0.45,
            win_progress=base["win_progress"] + 0.55,
            political_visibility=-0.15,
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {
            "korvold-independent-finishers",
            "korvold-mirkwood-table-damage",
        }:
            bonus += 0.40

        if action.action_kind == "combat_target":
            bonus += 0.75 + float(action.metadata.get("commander_damage_pressure", 0.0)) * 0.20
        if action.card_name in {"Mirkwood Bats", "Exsanguinate", "Massacre Wurm", "Mayhem Devil"}:
            bonus += 0.75
        if action.action_kind == "commander" and action.immediate_impact >= 0.7:
            bonus += 0.45
        return bonus


class KorvoldConservativePilot(KorvoldPilot):
    """Retired former-own-deck pilot; rejected by live routing (`live_routing.build_pilot`) and retained only for legacy/ensemble paths."""

    pilot_name = "KorvoldConservativePilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            survival=base["survival"] + 0.45,
            interaction_reserve=base["interaction_reserve"] + 0.35,
            political_visibility=-1.15,
            rebuild_capacity=base["rebuild_capacity"] + 0.30,
        )
        return PilotUtilityWeights(**base)

    def opening_hand_specialist_bonus(
        self, cards: list[PilotActionView], commander_names: tuple[str, ...]
    ) -> float:
        bonus = super().opening_hand_specialist_bonus(cards, commander_names)
        protection = sum(card.strength(CardRole.PROTECTION) for card in cards)
        interaction = sum(card.strength(CardRole.REMOVAL) for card in cards)
        return bonus + min(1.0, (protection + interaction) * 0.25)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {"korvold-graveyard-protection", "korvold-wipe-rebuild"}:
            bonus += 0.40

        if CardRole.PROTECTION in action.roles or CardRole.REMOVAL in action.roles:
            bonus += 0.55
        if action.action_kind == "commander" and action.remaining_mana < 1.0:
            bonus -= 1.2
        if action.turn_cycle_risk > 0.65:
            bonus -= 0.45
        return bonus


class RogShaiTempoPilot(RogShaiPilot):
    pilot_name = "RogShaiTempoPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            tempo=base["tempo"] + 0.55, interaction_reserve=base["interaction_reserve"] + 0.25
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {"rogshai-protection-counter", "rogshai-rograkh-resource"}:
            bonus += 0.35

        if action.mana_cost <= 2 and action.roles.intersection(
            {CardRole.COUNTER, CardRole.REMOVAL, CardRole.SELECTION}
        ):
            bonus += 0.55
        if (
            action.action_kind == "commander"
            and action.card_name == "Ishai, Ojutai Dragonspeaker"
            and action.remaining_mana >= 1
        ):
            bonus += 0.45
        return bonus


class RogShaiVoltronPilot(RogShaiPilot):
    pilot_name = "RogShaiVoltronPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            commander_value=base["commander_value"] + 0.50,
            win_progress=base["win_progress"] + 0.55,
            political_visibility=-0.20,
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {
            "rogshai-combat-draw",
            "rogshai-commander-damage",
            "rogshai-double-strike",
            "rogshai-jeska-finish",
            "rogshai-kediss-table-damage",
        }:
            bonus += 0.40

        if action.card_name in {
            "Combat Research",
            "Curiosity",
            "Staggering Insight",
            "Duelist's Heritage",
            "Psychotic Fury",
            "Boros Charm",
            "Sunhome, Fortress of the Legion",
        }:
            bonus += 0.75
        if action.action_kind == "combat_target":
            bonus += float(action.metadata.get("commander_damage_pressure", 0.0)) * 0.35
        return bonus


class RogShaiSpellslingerPilot(RogShaiPilot):
    pilot_name = "RogShaiSpellslingerPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            card_advantage=base["card_advantage"] + 0.35,
            engine_development=base["engine_development"] + 0.50,
            commander_value=base["commander_value"] - 0.20,
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {"rogshai-independent-spellslinger", "rogshai-independent-draw"}:
            bonus += 0.45

        if action.card_name in {
            "Kykar, Wind's Fury",
            "Veyran, Voice of Duality",
            "Storm-Kiln Artist",
            "Guttersnipe",
            "Whirlwind of Thought",
            "Archmage Emeritus",
        }:
            bonus += 1.0
        if CardRole.ENGINE in action.roles or CardRole.DRAW in action.roles:
            bonus += 0.35
        return bonus


class RogShaiControlPilot(RogShaiPilot):
    pilot_name = "RogShaiControlPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            survival=base["survival"] + 0.35,
            interaction_reserve=base["interaction_reserve"] + 0.65,
            threat_reduction=base["threat_reduction"] + 0.45,
            win_progress=base["win_progress"] - 0.15,
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {"rogshai-protection-counter", "rogshai-wipe-protection"}:
            bonus += 0.40

        if action.action_kind == "counter":
            bonus += max(0.0, action.threat_score - 4.0) * 0.20
            if action.threat_score < 4.0:
                bonus -= 1.1
        if (
            action.action_kind == "card"
            and CardRole.COUNTER in action.roles
            and action.remaining_mana < 1.0
        ):
            bonus -= 0.9
        return bonus


class RogShaiProtectedFinishPilot(RogShaiPilot):
    pilot_name = "RogShaiProtectedFinishPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = super().default_weights(strength).model_dump()
        base.update(
            survival=base["survival"] + 0.25,
            interaction_reserve=base["interaction_reserve"] + 0.45,
            win_progress=base["win_progress"] + 0.35,
        )
        return PilotUtilityWeights(**base)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if _package_ids(action) & {
            "rogshai-jeska-finish",
            "rogshai-commander-damage",
            "rogshai-protection-counter",
        }:
            bonus += 0.45

        protected_window = (
            bool(action.metadata.get("protected_finish_window", False))
            or action.remaining_mana >= 1.0
        )
        if action.card_name in {
            "Jeska, Thrice Reborn",
            "Silence",
            "Psychotic Fury",
            "Duelist's Heritage",
        }:
            bonus += 1.2 if protected_window else -1.4
        if CardRole.PROTECTION in action.roles:
            bonus += 0.75
        return bonus


class AggroPilot(_NumericStrategyMixin, BasePilot):
    pilot_name = "AggroPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = _GENERIC_WEIGHTS[strength].model_dump()
        base.update(
            tempo=base["tempo"] + 0.35,
            win_progress=base["win_progress"] + 0.45,
            political_visibility=-0.2,
        )
        return PilotUtilityWeights(**base)


class ControlPilot(_NumericStrategyMixin, BasePilot):
    pilot_name = "ControlPilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = _GENERIC_WEIGHTS[strength].model_dump()
        base.update(
            survival=base["survival"] + 0.3,
            interaction_reserve=base["interaction_reserve"] + 0.5,
            threat_reduction=base["threat_reduction"] + 0.35,
        )
        return PilotUtilityWeights(**base)


class EnginePilot(_NumericStrategyMixin, BasePilot):
    pilot_name = "EnginePilot"

    def default_weights(self, strength: PilotStrength) -> PilotUtilityWeights:
        base = _GENERIC_WEIGHTS[strength].model_dump()
        base.update(
            engine_development=base["engine_development"] + 0.45,
            card_advantage=base["card_advantage"] + 0.25,
            rebuild_capacity=base["rebuild_capacity"] + 0.2,
        )
        return PilotUtilityWeights(**base)


_SYMMETRIC_GRAVEYARD_WIPE = re.compile(
    r"exile (?:all cards from )?(?:all|each player's) graveyards?"
    r"|shuffle (?:all cards from )?(?:all|each player's) graveyards? into",
    re.IGNORECASE,
)


def _is_graveyard_action(action: PilotActionView) -> bool:
    if action.action_kind == "graveyard_target":
        return True
    facts = card_facts(action.card_name)
    if facts is not None and _SYMMETRIC_GRAVEYARD_WIPE.search(facts.oracle_text):
        return False
    if bool(
        action.roles
        & {
            CardRole.RECURSION,
            CardRole.GRAVEYARD_HATE,
            CardRole.SACRIFICE_OUTLET,
        }
    ):
        return True
    if bool(
        action.mechanic_tags
        & {
            StructuralMechanic.GRAVEYARD_RECURSION,
            StructuralMechanic.LAND_RECURSION,
            StructuralMechanic.REBUILD,
        }
    ):
        return True
    return facts is not None and "graveyard" in facts.oracle_text.casefold()


def _is_artifact_action(action: PilotActionView) -> bool:
    if StructuralMechanic.ARTIFACT_ENGINE in action.mechanic_tags:
        return True
    if bool(action.metadata.get("is_artifact", False)):
        return True
    facts = card_facts(action.card_name)
    if facts is None:
        return False
    # Only the card's own type line counts. Oracle-text mentions are not
    # artifact actions: Farewell ("exile all artifacts"), Shriekmaw
    # ("nonartifact creature") and Blacksmith's Skill ("artifact creature")
    # all matched the old substring check although none of them is an
    # artifact. Equipment is covered by its type line, no "equip" text
    # check is needed.
    return "artifact" in facts.types


class GraveyardPilot(EnginePilot):
    """Visible-state structural policy evaluating the graveyard as an active resource.

    Biases toward recursion, graveyard synergy, sacrifice outlets when the graveyard
    is small, and targeted graveyard hate against opponent graveyards. Non-graveyard
    actions receive an identical score to EnginePilot (wrong-reason invariant: no noise
    on decks without graveyard interaction).
    """

    pilot_name = "GraveyardPilot"

    def opening_hand_specialist_bonus(
        self,
        cards: Sequence[PilotActionView],
        commander_names: Sequence[str],
    ) -> float:
        bonus = super().opening_hand_specialist_bonus(list(cards), tuple(commander_names))
        early_fuel = sum(
            1
            for card in cards
            if card.mana_cost <= 3
            and bool(card.roles & {CardRole.ENABLER, CardRole.SACRIFICE_OUTLET})
        )
        recursion_pieces = 0
        has_sacrifice_outlet = False
        for card in cards:
            if CardRole.SACRIFICE_OUTLET in card.roles:
                has_sacrifice_outlet = True
            facts = card_facts(card.card_name)
            if facts is not None and _SYMMETRIC_GRAVEYARD_WIPE.search(facts.oracle_text):
                continue
            is_recursion = (
                CardRole.RECURSION in card.roles
                or bool(
                    card.mechanic_tags
                    & {
                        StructuralMechanic.GRAVEYARD_RECURSION,
                        StructuralMechanic.LAND_RECURSION,
                    }
                )
                or (facts is not None and "graveyard" in facts.oracle_text.casefold())
            )
            if is_recursion:
                recursion_pieces += 1

        if recursion_pieces == 0 and not has_sacrifice_outlet:
            return bonus

        return bonus + min(0.6, early_fuel * 0.25) + min(0.5, recursion_pieces * 0.25)

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if not _is_graveyard_action(action):
            return bonus

        matched = False
        if CardRole.RECURSION in action.roles or bool(
            action.mechanic_tags
            & {
                StructuralMechanic.GRAVEYARD_RECURSION,
                StructuralMechanic.LAND_RECURSION,
                StructuralMechanic.REBUILD,
            }
        ):
            bonus += 0.45 + min(1.5, state.graveyard_size * 0.12)
            matched = True

        if CardRole.SACRIFICE_OUTLET in action.roles:
            bonus += 0.35 if state.graveyard_size < 6 else 0.15
            matched = True

        if action.action_kind == "graveyard_target" or CardRole.GRAVEYARD_HATE in action.roles:
            bonus += 0.30 + min(
                0.8, max(action.threat_score, float(state.max_graveyard_pressure)) * 0.08
            )
            matched = True

        if not matched:
            bonus += 0.30 + min(0.9, state.graveyard_size * 0.08)

        return bonus


class ArtifactPilot(EnginePilot):
    """Visible-state structural policy evaluating artifact and equipment synergies.

    Biases toward artifact engines, mana rocks, payoffs, and equipment. Non-artifact
    actions receive an identical score to EnginePilot (wrong-reason invariant: no noise
    on decks without artifact interaction).
    """

    pilot_name = "ArtifactPilot"

    def opening_hand_specialist_bonus(
        self,
        cards: Sequence[PilotActionView],
        commander_names: Sequence[str],
    ) -> float:
        bonus = super().opening_hand_specialist_bonus(list(cards), tuple(commander_names))
        artifact_cards: list[PilotActionView] = []
        for card in cards:
            if _is_artifact_action(card):
                artifact_cards.append(card)

        if not artifact_cards:
            return bonus

        cheap_artifacts = sum(1 for card in artifact_cards if card.mana_cost <= 3)
        synergy = min(0.75, cheap_artifacts * 0.25)
        if len(artifact_cards) >= 2:
            synergy += 0.20
        return bonus + synergy

    def specialist_bonus(
        self, state: PilotStateView, action: PilotActionView, components: dict[str, float]
    ) -> float:
        bonus = super().specialist_bonus(state, action, components)
        if not _is_artifact_action(action):
            return bonus

        bonus += 0.45
        if (
            bool(action.roles & {CardRole.RAMP, CardRole.ENGINE, CardRole.PAYOFF})
            or StructuralMechanic.ARTIFACT_ENGINE in action.mechanic_tags
        ):
            bonus += 0.30

        return bonus


class GenericCommanderPilot(_NumericStrategyMixin, BasePilot):
    pilot_name = "GenericCommanderPilot"


class KaervekOpponentPilot(GenericCommanderPilot):
    """Visible-state structural policy for the verified Kaervek opponent snapshot.

    It biases toward mana development, board-control timing and independent value before
    exposing the seven-mana commander. It does not inspect hidden information.
    """

    pilot_name = "KaervekOpponentPilot"

    def opening_hand_specialist_bonus(self, cards, commander_names):  # type: ignore[no-untyped-def]
        del commander_names
        early_ramp = sum(card.strength(CardRole.RAMP) for card in cards if card.mana_cost <= 3)
        early_draw = sum(
            (card.strength(CardRole.DRAW) + card.strength(CardRole.SELECTION))
            for card in cards
            if card.mana_cost <= 3
        )
        early_removal = sum(
            card.strength(CardRole.REMOVAL) for card in cards if card.mana_cost <= 3
        )
        expensive = sum(card.mana_cost >= 6 for card in cards)
        return (
            min(1.2, early_ramp * 0.3)
            + min(0.6, early_draw * 0.2)
            + min(0.5, early_removal * 0.15)
            - max(0, expensive - 1) * 0.25
        )

    def specialist_bonus(self, state, action, components):  # type: ignore[no-untyped-def]
        del components
        name = action.card_name or ""
        bonus = 0.0
        if name == "Kaervek the Merciless":
            # Avoid blind early exposure; reward the commander once mana/turn development is mature.
            bonus += 1.0 if state.turn >= 6 else -1.0
            bonus += min(0.5, action.remaining_mana * 0.12)
        elif name == "Tor Wauki the Younger":
            bonus += 0.55
        elif name in {"Sorin Markov", "Chandra Nalaar"}:
            bonus += 0.25
        elif CardRole.WIPE in action.roles:
            bonus += min(0.8, max(0.0, state.enemy_board_total - state.board_power) * 0.08)
        elif CardRole.GRAVEYARD_HATE in action.roles:
            bonus += min(0.6, state.max_graveyard_pressure * 0.06)
        return bonus


_PILOT_TYPES: dict[str, type[BasePilot]] = {
    "korvoldpilot": KorvoldPilot,
    "rogshaipilot": RogShaiPilot,
    "aggropilot": AggroPilot,
    "controlpilot": ControlPilot,
    "enginepilot": EnginePilot,
    "graveyardpilot": GraveyardPilot,
    "artifactpilot": ArtifactPilot,
    "genericcommanderpilot": GenericCommanderPilot,
    "kaervekopponentpilot": KaervekOpponentPilot,
    "korvoldvaluepilot": KorvoldValuePilot,
    "korvoldsacrificepilot": KorvoldSacrificePilot,
    "korvoldlandrebuildpilot": KorvoldLandRebuildPilot,
    "korvoldaggressivepilot": KorvoldAggressivePilot,
    "korvoldconservativepilot": KorvoldConservativePilot,
    "rogshaitempopilot": RogShaiTempoPilot,
    "rogshaivoltronpilot": RogShaiVoltronPilot,
    "rogshaispellslingerpilot": RogShaiSpellslingerPilot,
    "rogshaicontrolpilot": RogShaiControlPilot,
    "rogshaiprotectedfinishpilot": RogShaiProtectedFinishPilot,
}


def generic_weights(strength: PilotStrength) -> PilotUtilityWeights:
    """The utility weights the generic pilot uses at this strength."""
    return _GENERIC_WEIGHTS[strength]


def auto_pilot_name(strategy: str) -> str:
    normalized = strategy.casefold()
    if normalized == "korvold":
        return "KorvoldPilot"
    if normalized in {"rogshai", "ishai_rograkh"}:
        return "RogShaiPilot"
    if normalized in {"kaervek", "punisher_control_reanimation"}:
        return "KaervekOpponentPilot"

    # Current opponent structural profiles carry explicit strategy labels rather than the
    # generic pilot names. Resolve those labels to the closest existing public-information
    # archetype pilot so opponent turns are not systematically evaluated by the weakest
    # catch-all policy. This is an archetype-routing boundary, not a hidden-information or
    # card-list inference.
    if normalized == "aggro" or "aggro" in normalized or "combat" in normalized:
        return "AggroPilot"
    if normalized == "control" or "control" in normalized:
        return "ControlPilot"
    if normalized == "artifact" or "artifact" in normalized or "equipment" in normalized:
        return "ArtifactPilot"
    if normalized == "graveyard" or "recursion" in normalized or "reanimation" in normalized:
        return "GraveyardPilot"
    if normalized == "engine" or "engine" in normalized or "etb" in normalized:
        return "EnginePilot"
    return "GenericCommanderPilot"


def build_pilot(config: PilotConfig, *, strategy: str) -> BasePilot:
    requested = (
        auto_pilot_name(strategy) if config.pilot_name.casefold() == "auto" else config.pilot_name
    )
    pilot_type = _PILOT_TYPES.get(requested.casefold())
    if pilot_type is None:
        raise ValueError(f"unknown pilot: {requested}")
    resolved = config.model_copy(update={"pilot_name": requested})
    return pilot_type(resolved)


__all__ = [
    "AggroPilot",
    "ArtifactPilot",
    "BasePilot",
    "ControlPilot",
    "EnginePilot",
    "GenericCommanderPilot",
    "GraveyardPilot",
    "KaervekOpponentPilot",
    "KorvoldAggressivePilot",
    "KorvoldConservativePilot",
    "KorvoldLandRebuildPilot",
    "KorvoldPilot",
    "KorvoldSacrificePilot",
    "KorvoldValuePilot",
    "RogShaiControlPilot",
    "RogShaiPilot",
    "RogShaiProtectedFinishPilot",
    "RogShaiSpellslingerPilot",
    "RogShaiTempoPilot",
    "RogShaiVoltronPilot",
    "auto_pilot_name",
    "build_pilot",
    "generic_weights",
]
