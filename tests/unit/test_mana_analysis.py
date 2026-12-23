from __future__ import annotations

import math
from pathlib import Path

import pytest

from commander_lab import mana_analysis
from commander_lab.engine.structural import load_project_structural_decks
from commander_lab.mana_analysis import (
    CastabilityLibraryCard,
    CommanderCastCost,
    ManaAnalyzer,
    simulate_commander_cast_probability,
)
from commander_lab.models import (
    CardRole,
    Color,
    StructuralCardProfile,
    StructuralDeckProfile,
)
from commander_lab.repositories.candidates import load_candidate_profiles

ROOT = Path(__file__).resolve().parents[2]


def _candidate_by_name(name: str):
    for candidate in load_candidate_profiles(ROOT).values():
        if candidate.card.oracle_name == name:
            return candidate.card
    raise AssertionError(f"missing candidate fixture: {name}")


def _rogshai_deck() -> StructuralDeckProfile:
    return load_project_structural_decks(
        ROOT,
        include_synthetic_fixtures=True,
        include_current_opponents=True,
    )["rogshai/current"]


def test_tapped_land_classifier_distinguishes_definite_and_conditional() -> None:
    analyzer = ManaAnalyzer(ROOT)
    temple = analyzer.classify_source(_candidate_by_name("Temple of Epiphany"))
    fortress = analyzer.classify_source(_candidate_by_name("Glacial Fortress"))
    assert temple.definitely_enters_tapped is True
    assert temple.conditionally_enters_tapped is False
    assert fortress.definitely_enters_tapped is False
    assert fortress.conditionally_enters_tapped is True


def test_source_counts_of_a_real_deck() -> None:
    counts = ManaAnalyzer(ROOT).count_sources(_rogshai_deck())
    assert set(counts.colored_sources) >= {"W", "U", "R"}
    assert all(count > 0 for count in counts.colored_sources.values())
    for color, untapped in counts.t1_untapped_land_sources.items():
        assert 0 < untapped <= counts.colored_sources[color]


def test_comparing_sources_runs_no_simulation(monkeypatch: pytest.MonkeyPatch) -> None:
    """The deck prefilter compares sources first and simulates with its own trial count; a
    second simulation hidden in the comparison only costs time."""

    def unexpected(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("compare_decks must not simulate")

    monkeypatch.setattr(mana_analysis, "simulate_commander_cast_probability", unexpected)
    deck = _rogshai_deck()
    ManaAnalyzer(ROOT).compare_decks(deck, deck)


def test_mana_delta_is_deterministic_and_zero_for_same_deck() -> None:
    deck = _rogshai_deck()
    delta = ManaAnalyzer(ROOT).compare_decks(deck, deck)
    assert delta.colored_source_delta == {}
    assert delta.flexible_source_delta == 0
    assert delta.definitely_tapped_land_delta == 0
    assert delta.conditionally_tapped_land_delta == 0
    assert delta.t1_untapped_source_delta == {}


def _castability_card(
    name: str,
    *,
    land: bool = False,
    colors: tuple[str, ...] = (),
    tapped: bool = False,
    mana_value: float = 3.0,
    accelerant: bool = False,
) -> CastabilityLibraryCard:
    return CastabilityLibraryCard(
        oracle_name=name,
        produces_colors=frozenset(colors),
        is_land=land,
        definitely_tapped=tapped,
        mana_value=mana_value,
        is_mana_accelerant=accelerant,
    )


def _synthetic_library(
    land_count: int,
    *,
    land_colors: tuple[str, ...] = ("W",),
    accelerant_count: int = 0,
) -> tuple[CastabilityLibraryCard, ...]:
    cards = [
        _castability_card(f"Test Land {index}", land=True, colors=land_colors)
        for index in range(land_count)
    ]
    cards.extend(
        _castability_card(f"Test Rock {index}", mana_value=2.0, accelerant=True, colors=("C",))
        for index in range(accelerant_count)
    )
    cards.extend(
        _castability_card(f"Test Filler {index}")
        for index in range(99 - land_count - accelerant_count)
    )
    return tuple(cards)


def _two_drop() -> tuple[CommanderCastCost, ...]:
    return (CommanderCastCost(name="Test Commander", mana_value=2.0, color_pips={}),)


def test_two_drop_commander_draw_probability_matches_hypergeometric() -> None:
    library = _synthetic_library(40)
    result = simulate_commander_cast_probability(library, _two_drop())
    observed = result.probability["Test Commander"]["draw"][2]

    def hypergeometric(k: int) -> float:
        return math.comb(40, k) * math.comb(59, 8 - k) / math.comb(99, 8)

    # Two lands must be in play by the turn-2 check: at least 2 lands among the 8
    # cards seen on turn 1, or exactly 1 with the turn-2 draw a land (39/91).
    exact = 1.0 - hypergeometric(0) - hypergeometric(1) * (52 / 91)
    assert abs(observed - exact) < 0.02


def test_adding_lands_raises_every_turn_probability() -> None:
    commanders = _two_drop()
    fewer = simulate_commander_cast_probability(_synthetic_library(20), commanders)
    more = simulate_commander_cast_probability(_synthetic_library(23), commanders)
    for mode in ("play", "draw"):
        for turn in range(2, 11):
            assert (
                more.probability["Test Commander"][mode][turn]
                > fewer.probability["Test Commander"][mode][turn]
            ), f"{mode} turn {turn}"
    # Removing the same 3 lands lowers every turn's probability again.
    for mode in ("play", "draw"):
        for turn in range(2, 11):
            assert (
                fewer.probability["Test Commander"][mode][turn]
                < more.probability["Test Commander"][mode][turn]
            ), f"{mode} turn {turn}"


def test_same_seed_gives_identical_castability_numbers() -> None:
    library = _synthetic_library(36, accelerant_count=4)
    commanders = (CommanderCastCost(name="Test Commander", mana_value=4.0, color_pips={"W": 1}),)
    first = simulate_commander_cast_probability(library, commanders)
    second = simulate_commander_cast_probability(library, commanders)
    assert first == second


def test_commander_needing_white_with_no_white_sources_stays_zero() -> None:
    library = _synthetic_library(40, land_colors=())
    commanders = (CommanderCastCost(name="Test Commander", mana_value=4.0, color_pips={"W": 2}),)
    result = simulate_commander_cast_probability(library, commanders)
    for mode in ("play", "draw"):
        assert all(
            probability == 0.0
            for probability in result.probability["Test Commander"][mode].values()
        )
        assert result.expected_turn["Test Commander"][mode] is None


def _synthetic_structural_profile(land_count: int) -> StructuralDeckProfile:
    lands = [
        StructuralCardProfile(
            oracle_name=f"Test Land {index}",
            mana_value=0.0,
            roles=frozenset({CardRole.MANA_SOURCE}),
            produces_colors=frozenset({Color.WHITE}),
            is_land=True,
        )
        for index in range(land_count)
    ]
    filler = [
        StructuralCardProfile(
            oracle_name=f"Test Filler {index}",
            mana_value=3.0,
            roles=frozenset(),
        )
        for index in range(99 - land_count)
    ]
    commander = StructuralCardProfile(
        oracle_name="Test Commander",
        mana_value=2.0,
        roles=frozenset(),
        is_permanent=False,
    )
    return StructuralDeckProfile(
        deck_id="test/synthetic",
        deck_hash="synthetic",
        commander_names=("Test Commander",),
        cards=tuple([*lands, *filler, commander]),
        commander_base_costs={"Test Commander": 2.0},
        data_snapshot_hash="test",
    )


def test_commander_castability_of_a_structural_deck() -> None:
    analyzer = ManaAnalyzer(ROOT)
    report = analyzer.commander_castability(_synthetic_structural_profile(40))
    probabilities = report.probability["Test Commander"]
    assert set(probabilities) == {"play", "draw"}
    for mode in ("play", "draw"):
        assert list(probabilities[mode]) == list(range(2, 11))
        turns = [probabilities[mode][turn] for turn in range(2, 11)]
        assert all(0.0 <= probability <= 1.0 for probability in turns)
        assert turns == sorted(turns)
        assert all(probability == round(probability, 3) for probability in turns)
    expected = report.expected_turn["Test Commander"]
    assert expected["play"] is not None and 2.0 <= expected["play"] <= 10.0
    assert expected["draw"] is not None and 2.0 <= expected["draw"] <= 10.0


def test_castability_numbers_of_a_mixed_library_are_pinned() -> None:
    """Numbers of the version before the speed-up; the random stream must not move."""
    library = [
        *(
            _castability_card(f"Tapped {i}", land=True, colors=("W", "U"), tapped=True)
            for i in range(9)
        ),
        *(_castability_card(f"Plains {i}", land=True, colors=("W",)) for i in range(14)),
        *(_castability_card(f"Island {i}", land=True, colors=("U",)) for i in range(12)),
        *(
            _castability_card(f"Rock {i}", colors=("U",), mana_value=2.0, accelerant=True)
            for i in range(6)
        ),
        *(
            _castability_card(f"Dork {i}", colors=("W",), mana_value=1.0, accelerant=True)
            for i in range(4)
        ),
        *(_castability_card(f"Spell {i}") for i in range(54)),
    ]
    commander = CommanderCastCost(name="C", mana_value=4.0, color_pips={"W": 1, "U": 2})
    result = simulate_commander_cast_probability(library, [commander], trials=400, seed=11)
    assert result.expected_turn == {"C": {"play": 4.84, "draw": 4.49}}
    assert result.probability == {
        "C": {
            "play": {
                2: 0.003,
                3: 0.228,
                4: 0.52,
                5: 0.688,
                6: 0.795,
                7: 0.868,
                8: 0.91,
                9: 0.935,
                10: 0.958,
            },
            "draw": {
                2: 0.007,
                3: 0.32,
                4: 0.58,
                5: 0.767,
                6: 0.853,
                7: 0.91,
                8: 0.935,
                9: 0.958,
                10: 0.968,
            },
        }
    }


def test_castability_rejects_card_marked_land_and_accelerant() -> None:
    library = [
        _castability_card("Invalid Dual", land=True, colors=("W",), accelerant=True),
        *(_castability_card(f"Spell {i}") for i in range(98)),
    ]
    commander = CommanderCastCost(name="C", mana_value=2.0, color_pips={"W": 1})
    with pytest.raises(ValueError, match="Invalid Dual"):
        simulate_commander_cast_probability(library, [commander], trials=10, seed=1)
