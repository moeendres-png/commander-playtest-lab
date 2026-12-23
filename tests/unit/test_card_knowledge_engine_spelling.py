"""XMage writes card names in ASCII; the pilots' card facts must still be found."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from commander_lab.agents.card_knowledge import card_facts

CATALOG = Path(__file__).resolve().parents[2] / "data/cards/pilot_card_knowledge.json"


@pytest.mark.parametrize(
    ("engine_name", "printed_name"),
    [
        ("Grima, Saruman's Footman", "Gr\u00edma, Saruman's Footman"),
        ("Anduril, Flame of the West", "And\u00faril, Flame of the West"),
        ("Barad-dur", "Barad-d\u00fbr"),
        ("Ratonhnhaketon", "Ratonhnhak\u00e9\ua789ton"),
    ],
)
def test_the_ascii_name_finds_the_accented_card(engine_name: str, printed_name: str) -> None:
    facts = card_facts(engine_name)
    assert facts is not None
    assert facts.name == printed_name
    assert facts is card_facts(printed_name)


def test_every_accented_card_is_found_by_its_ascii_name() -> None:
    folding = str.maketrans(
        "\u00e0\u00e1\u00e2\u00e3\u00e4\u00e5\u00e7\u00e8\u00e9\u00ea\u00eb\u00ec\u00ed\u00ee\u00ef\u00f1"
        "\u00f2\u00f3\u00f4\u00f5\u00f6\u00f9\u00fa\u00fb\u00fc\u00fd\u014d",
        "aaaaaaceeeeiiiinooooouuuuyo",
    )
    names = json.loads(CATALOG.read_text(encoding="utf-8"))["cards"]
    accented = [name for name in names if not name.isascii()]
    assert accented
    folding[0xA789] = None  # a letter XMage leaves out
    ascii_names = [name.casefold().translate(folding) for name in accented]
    assert all(name.isascii() for name in ascii_names)
    missing = [name for name in ascii_names if card_facts(name) is None]
    assert missing == []


def test_an_unknown_name_stays_unknown() -> None:
    assert card_facts("No Such Card") is None


def test_accent_folding_collision_fails_closed(tmp_path: Path) -> None:
    from commander_lab.agents import card_knowledge as ck

    colliding = tmp_path / "colliding.json"
    colliding.write_text(
        json.dumps(
            {
                "cards": {
                    "caf\u00e9": {"name": "Caf\u00e9"},
                    "caf\u00e8": {"name": "Caf\u00e8"},
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    ck._catalog.cache_clear()
    ck._engine_spelling.cache_clear()
    try:
        with pytest.raises(ValueError, match="accent-folding collision"):
            ck._engine_spelling(str(colliding))
    finally:
        ck._catalog.cache_clear()
        ck._engine_spelling.cache_clear()
