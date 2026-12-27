"""Fact-based deck profiles for decks without a curated Structural profile (#733).

``fact_deck_profile`` keeps a card's curated Structural profile when the project has one;
every other card is inferred from the pinned XMage card facts instead of being an inert
filler. ``legacy`` profiles can be passed in.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from commander_lab.models import (
    RulesDeckInput,
    StructuralCardProfile,
    StructuralDeckProfile,
)
from commander_lab.storage import sha256_value

from .card_facts import CardFactsCatalog, apply_card_facts, commander_stats, profile_from_facts
from .fact_fidelity import simple_color_requirements

_PLACEHOLDER_MARK = " role card "


@dataclass
class DeckProfileReport:
    deck_id: str
    curated: int = 0
    inferred_from_facts: int = 0
    without_facts: list[str] = field(default_factory=list)


def known_card_profiles(decks: Iterable[StructuralDeckProfile]) -> dict[str, StructuralCardProfile]:
    """Curated card profiles found in project decks (placeholder role cards excluded)."""
    known: dict[str, StructuralCardProfile] = {}
    for deck in decks:
        for card in deck.cards:
            if _PLACEHOLDER_MARK not in card.oracle_name:
                known.setdefault(card.oracle_name, card)
    return known


def fact_deck_profile(
    deck: RulesDeckInput,
    *,
    known: Mapping[str, StructuralCardProfile],
    facts: CardFactsCatalog,
    snapshot_hash: str,
) -> tuple[StructuralDeckProfile, DeckProfileReport]:
    """A Structural profile for any deck: curated profiles first, XMage facts for the rest."""
    report = DeckProfileReport(deck_id=deck.deck_id)
    cards: list[StructuralCardProfile] = []
    for name in (*deck.mainboard, *deck.commander_names):
        card_facts = facts.get(name)
        card_profile = known.get(name)
        if card_profile is not None:
            report.curated += 1
        elif card_facts is not None:
            card_profile = profile_from_facts(name, card_facts)
            report.inferred_from_facts += 1
        else:
            report.without_facts.append(name)
            card_profile = StructuralCardProfile(oracle_name=name, roles=frozenset())
        if card_facts is not None:
            card_profile = apply_card_facts(card_profile, card_facts)
            if name in deck.commander_names and not card_profile.color_requirements:
                # A curated profile taken from a deck where the card was not the commander can
                # carry no colour cost; the castability of a commander needs its coloured pips.
                pips = simple_color_requirements(card_facts.mana_cost)
                if pips:
                    card_profile = card_profile.model_copy(update={"color_requirements": pips})
        if card_profile.oracle_name != name:
            card_profile = card_profile.model_copy(update={"oracle_name": name})
        cards.append(card_profile)
    costs: dict[str, float] = {}
    powers: dict[str, float] = {}
    for name in deck.commander_names:
        stats = commander_stats(name, facts)
        costs[name] = stats[0] if stats is not None else 4.0
        powers[name] = stats[1] if stats is not None else 2.0
    deck_profile = StructuralDeckProfile(
        deck_id=deck.deck_id,
        deck_hash=deck.deck_hash or sha256_value([*deck.commander_names, *deck.mainboard]),
        commander_names=tuple(deck.commander_names),
        cards=tuple(cards),
        commander_base_costs=costs,
        commander_base_power=powers,
        commander_strategy="generic",
        data_snapshot_hash=snapshot_hash,
    )
    return deck_profile, report


__all__ = [
    "DeckProfileReport",
    "fact_deck_profile",
    "known_card_profiles",
]
