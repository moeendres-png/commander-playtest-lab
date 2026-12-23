from __future__ import annotations

from commander_lab.engine.structural.card_facts import CardFacts, CardFactsCatalog
from commander_lab.engine.structural.fact_fidelity import (
    simple_color_requirements,
)
from commander_lab.models import Color


def test_simple_mana_pips_preserve_multiplicity() -> None:
    assert simple_color_requirements("{1}{U}{U}{R}") == {
        Color.BLUE: 2,
        Color.RED: 1,
    }
    assert simple_color_requirements("{W/U}{2}{R/P}") == {}


def test_card_facts_catalog_resolves_front_face_of_split_entry() -> None:
    split_name = "Inspired Skypainter // Maestro's Gift"
    fact = CardFacts(
        name=split_name,
        mana_value=3.0,
        types=("CREATURE",),
        subtypes=(),
        supertypes=(),
        power=2.0,
        toughness=2.0,
        rules=(),
    )
    catalog = CardFactsCatalog({split_name: fact})
    assert len(catalog) == 1
    assert catalog.get(split_name) is fact
    assert catalog.get("Inspired Skypainter") is fact
