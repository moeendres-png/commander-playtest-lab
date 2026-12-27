from __future__ import annotations

import json
import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from commander_lab.models import Color, StructuralCardProfile, StructuralDeckProfile
from commander_lab.owner_data import owner_data_path

_CASTABILITY_TURNS: tuple[int, ...] = tuple(range(2, 11))
_CASTABILITY_MODES: tuple[str, str] = ("play", "draw")
DEFAULT_CASTABILITY_TRIALS = 20_000
DEFAULT_CASTABILITY_SEED = 20261016
_COMMANDER_LIBRARY_SIZES = (98, 99)  # 100-card deck minus one or two commanders
_OPENING_HAND_SIZE = 7


@dataclass(frozen=True)
class ManaSourceClassification:
    oracle_name: str
    colors: tuple[str, ...]
    is_land: bool
    definitely_enters_tapped: bool
    conditionally_enters_tapped: bool


@dataclass(frozen=True)
class ManaSourceCounts:
    colored_sources: dict[str, int]
    flexible_source_count: int
    definitely_tapped_land_count: int
    conditionally_tapped_land_count: int
    t1_untapped_land_sources: dict[str, int]


@dataclass(frozen=True)
class ManaDeltaAnalysis:
    colored_source_delta: dict[str, int]
    flexible_source_delta: int
    definitely_tapped_land_delta: int
    conditionally_tapped_land_delta: int
    t1_untapped_source_delta: dict[str, int]
    evidence_class: str = "derived_structural_mana_analysis"


@dataclass(frozen=True)
class CastabilityLibraryCard:
    """One library card for the commander-cast Monte Carlo.

    ``is_mana_accelerant`` marks nonland cards with mana value <= 2 that produce mana
    (mana rocks and mana dorks). The simulation counts them as mana sources from the
    turn after they could first be cast; the mana spent casting them is not modeled.
    """

    oracle_name: str
    produces_colors: frozenset[str]
    is_land: bool
    definitely_tapped: bool
    mana_value: float
    is_mana_accelerant: bool


@dataclass(frozen=True)
class CommanderCastCost:
    name: str
    mana_value: float
    color_pips: dict[str, int]


@dataclass(frozen=True)
class CommanderCastability:
    """Seeded Monte Carlo result: is the commander castable by turn N?

    ``probability[commander]["play"|"draw"][turn]`` is the share of trials where the
    commander was castable on or before ``turn`` (turns 2..10, 3 decimals).
    ``expected_turn[commander]["play"|"draw"]`` is the mean earliest castable turn
    across trials that cast the commander by turn 10 (2 decimals), or None when no
    trial did.
    """

    probability: dict[str, dict[str, dict[int, float]]]
    expected_turn: dict[str, dict[str, float | None]]


def simulate_commander_cast_probability(
    library: Sequence[CastabilityLibraryCard],
    commanders: Sequence[CommanderCastCost],
    *,
    trials: int = DEFAULT_CASTABILITY_TRIALS,
    seed: int = DEFAULT_CASTABILITY_SEED,
) -> CommanderCastability:
    """Seeded Monte Carlo over the library: P(commander castable by turn N).

    Pure and deterministic: the same ``(library, commanders, trials, seed)`` always
    yields identical numbers. Each trial shuffles the library with ``random.Random``,
    draws a 7-card hand, then simulates turns 1..10 on the play and on the draw from
    the same shuffle (on the play there is no turn-1 draw). Each turn draws one card
    (except turn 1 on the play), plays one land from hand when possible, and counts a
    mana rock/dork as a source from the turn after it could first be cast. A land
    that definitely enters tapped gives mana from the turn after it entered. The
    commander is castable on turn N when available mana covers its mana value and
    every colored pip is covered by a mana-active colored source in play. There are
    no mulligans.
    """
    if len(library) not in _COMMANDER_LIBRARY_SIZES:
        raise ValueError(
            "castability library must hold 98 or 99 cards "
            f"(100-card deck minus commanders); got {len(library)}"
        )
    if not commanders:
        raise ValueError("at least one commander is required")
    if trials < 1:
        raise ValueError("trials must be positive")
    names = [commander.name for commander in commanders]
    if len(set(names)) != len(names):
        raise ValueError("commander names must be unique")
    for card in library:
        if card.is_land and card.is_mana_accelerant:
            raise ValueError(
                f"card cannot be both a land and a mana accelerant: {card.oracle_name}"
            )
    mana_thresholds = {commander.name: math.ceil(commander.mana_value) for commander in commanders}
    pips: Mapping[str, Mapping[str, int]] = {
        commander.name: dict(commander.color_pips) for commander in commanders
    }
    wanted: Mapping[str, frozenset[str]] = {
        commander.name: frozenset(commander.color_pips) for commander in commanders
    }

    all_wanted = frozenset().union(*wanted.values())
    # Land choice: untapped first, then most wanted colors, then name; a tie keeps hand order.
    land_keys = {
        index: (card.definitely_tapped, -len(card.produces_colors & all_wanted), card.oracle_name)
        for index, card in enumerate(library)
        if card.is_land
    }
    accelerant_keys = {
        index: (card.mana_value, card.oracle_name)
        for index, card in enumerate(library)
        if card.is_mana_accelerant
    }
    needs = [(name, mana_thresholds[name], tuple(pips[name].items())) for name in names]

    earliest: dict[str, dict[str, list[int | None]]] = {
        name: {mode: [] for mode in _CASTABILITY_MODES} for name in names
    }
    rng = random.Random(seed)
    for _ in range(trials):
        order = list(range(len(library)))
        rng.shuffle(order)
        for mode in _CASTABILITY_MODES:
            hand_lands = [index for index in order[:_OPENING_HAND_SIZE] if index in land_keys]
            hand_accelerants = [
                index for index in order[:_OPENING_HAND_SIZE] if index in accelerant_keys
            ]
            next_draw = _OPENING_HAND_SIZE
            available_mana = 0
            active_colors: dict[str, int] = {}
            waiting: list[int] = []  # gives mana from the next turn on
            first_castable: dict[str, int | None] = dict.fromkeys(names)
            open_needs = needs
            for turn in range(1, _CASTABILITY_TURNS[-1] + 1):
                if turn > 1 or mode == "draw":
                    drawn = order[next_draw]
                    next_draw += 1
                    if drawn in land_keys:
                        hand_lands.append(drawn)
                    if drawn in accelerant_keys:
                        hand_accelerants.append(drawn)
                active_now, waiting = waiting, []
                if hand_lands:
                    land = min(hand_lands, key=land_keys.__getitem__)
                    hand_lands.remove(land)
                    (waiting if library[land].definitely_tapped else active_now).append(land)
                for index in active_now:
                    available_mana += 1
                    for color in library[index].produces_colors:
                        active_colors[color] = active_colors.get(color, 0) + 1
                for index in sorted(hand_accelerants, key=accelerant_keys.__getitem__):
                    if library[index].mana_value <= available_mana:
                        hand_accelerants.remove(index)
                        waiting.append(index)
                still_open = []
                for need in open_needs:
                    name, threshold, colored_pips = need
                    if available_mana >= threshold and all(
                        active_colors.get(color, 0) >= count for color, count in colored_pips
                    ):
                        first_castable[name] = turn
                    else:
                        still_open.append(need)
                open_needs = still_open
                if not open_needs:
                    break
            for name in names:
                earliest[name][mode].append(first_castable[name])

    probability: dict[str, dict[str, dict[int, float]]] = {}
    expected_turn: dict[str, dict[str, float | None]] = {}
    for name in names:
        probability[name] = {}
        expected_turn[name] = {}
        for mode in _CASTABILITY_MODES:
            turns = earliest[name][mode]
            probability[name][mode] = {
                turn: round(
                    sum(1 for first in turns if first is not None and first <= turn) / trials,
                    3,
                )
                for turn in _CASTABILITY_TURNS
            }
            cast_turns = [first for first in turns if first is not None]
            expected_turn[name][mode] = (
                round(sum(cast_turns) / len(cast_turns), 2) if cast_turns else None
            )
    return CommanderCastability(probability=probability, expected_turn=expected_turn)


_BASIC_LANDS = frozenset({"Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"})


class ManaAnalyzer:
    """Deterministic mana-source analysis using current structural profiles + Oracle text.

    Conditional ETB clauses are intentionally not solved as game rules. They are separated from
    definitely-tapped sources so callers cannot silently treat an approximation as exact rules
    execution.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        path = owner_data_path(
            self.root, "data/canonical_import/2026-08-07/inventory_snapshot.json"
        )
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.inventory = {
            str(row["oracle_name"]): dict(row)
            for row in payload.get("cards", [])
            if row.get("oracle_name")
        }

    def classify_source(self, card: StructuralCardProfile) -> ManaSourceClassification:
        colors = tuple(sorted(color.value for color in card.produces_colors))
        row = self.inventory.get(card.oracle_name, {})
        text = str(row.get("oracle_text", "") or "").casefold()
        is_land = card.is_land
        tapped_phrase = "enters the battlefield tapped" in text or "enters tapped" in text
        conditional_markers = (
            "unless",
            "if you don't",
            "if you do not",
            "you may pay",
            "unless you control",
        )
        conditional = bool(tapped_phrase and any(marker in text for marker in conditional_markers))
        definite = bool(tapped_phrase and not conditional)
        return ManaSourceClassification(
            oracle_name=card.oracle_name,
            colors=colors,
            is_land=is_land,
            definitely_enters_tapped=definite,
            conditionally_enters_tapped=conditional,
        )

    def unknown_tapped_lands(self, deck: StructuralDeckProfile) -> tuple[str, ...]:
        """Nonbasic lands without card text: whether they enter tapped is unknown.

        The source counts and castability treat them as untapped, so callers must name them.
        """
        return tuple(
            sorted(
                {
                    card.oracle_name
                    for card in deck.cards
                    if card.is_land
                    and card.oracle_name.removeprefix("Snow-Covered ") not in _BASIC_LANDS
                    and not self.inventory.get(card.oracle_name, {}).get("oracle_text")
                }
            )
        )

    def commander_castability(
        self,
        deck: StructuralDeckProfile,
        *,
        trials: int = DEFAULT_CASTABILITY_TRIALS,
        seed: int = DEFAULT_CASTABILITY_SEED,
    ) -> CommanderCastability:
        commander_names = set(deck.commander_names)
        library: list[CastabilityLibraryCard] = []
        for card in deck.cards:
            if card.oracle_name in commander_names:
                continue
            classification = self.classify_source(card)
            library.append(
                CastabilityLibraryCard(
                    oracle_name=card.oracle_name,
                    produces_colors=frozenset(classification.colors),
                    is_land=card.is_land,
                    definitely_tapped=classification.definitely_enters_tapped,
                    mana_value=card.mana_value,
                    is_mana_accelerant=(
                        not card.is_land and card.mana_value <= 2.0 and bool(classification.colors)
                    ),
                )
            )
        costs = [
            CommanderCastCost(
                name=name,
                mana_value=next(card.mana_value for card in deck.cards if card.oracle_name == name),
                color_pips={
                    color.value: int(count)
                    for card in deck.cards
                    if card.oracle_name == name
                    for color, count in card.color_requirements.items()
                },
            )
            for name in deck.commander_names
        ]
        return simulate_commander_cast_probability(
            tuple(library), tuple(costs), trials=trials, seed=seed
        )

    def count_sources(self, deck: StructuralDeckProfile) -> ManaSourceCounts:
        colors = {color.value: 0 for color in Color}
        t1 = {color.value: 0 for color in Color}
        flexible = 0
        definite_tapped = 0
        conditional_tapped = 0
        for card in deck.cards:
            classification = self.classify_source(card)
            if len(classification.colors) >= 2:
                flexible += 1
            for color in classification.colors:
                colors[color] += 1
                if card.is_land and not classification.definitely_enters_tapped:
                    t1[color] += 1
            if card.is_land and classification.definitely_enters_tapped:
                definite_tapped += 1
            if card.is_land and classification.conditionally_enters_tapped:
                conditional_tapped += 1
        return ManaSourceCounts(
            colored_sources={key: value for key, value in colors.items() if value},
            flexible_source_count=flexible,
            definitely_tapped_land_count=definite_tapped,
            conditionally_tapped_land_count=conditional_tapped,
            t1_untapped_land_sources={key: value for key, value in t1.items() if value},
        )

    def compare_decks(
        self,
        before: StructuralDeckProfile,
        after: StructuralDeckProfile,
    ) -> ManaDeltaAnalysis:
        baseline = self.count_sources(before)
        variant = self.count_sources(after)
        colors = {color.value for color in Color}
        return ManaDeltaAnalysis(
            colored_source_delta={
                color: variant.colored_sources.get(color, 0)
                - baseline.colored_sources.get(color, 0)
                for color in sorted(colors)
                if variant.colored_sources.get(color, 0) != baseline.colored_sources.get(color, 0)
            },
            flexible_source_delta=variant.flexible_source_count - baseline.flexible_source_count,
            definitely_tapped_land_delta=(
                variant.definitely_tapped_land_count - baseline.definitely_tapped_land_count
            ),
            conditionally_tapped_land_delta=(
                variant.conditionally_tapped_land_count - baseline.conditionally_tapped_land_count
            ),
            t1_untapped_source_delta={
                color: variant.t1_untapped_land_sources.get(color, 0)
                - baseline.t1_untapped_land_sources.get(color, 0)
                for color in sorted(colors)
                if variant.t1_untapped_land_sources.get(color, 0)
                != baseline.t1_untapped_land_sources.get(color, 0)
            },
        )
