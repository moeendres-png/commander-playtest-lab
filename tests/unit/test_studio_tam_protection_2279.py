"""TAM protection/recovery V1 (#2279): documented rows, unknown never zero."""

from __future__ import annotations

import json
from pathlib import Path

from commander_lab.studio import tam_protection as tp

SNAPSHOT = Path(__file__).parents[2] / "data/cards/pilot_card_knowledge.json"
_CARDS = json.loads(SNAPSHOT.read_text())["cards"]
TEXTS = {
    c["name"]: c["oracle_text"] for c in (_CARDS.values() if isinstance(_CARDS, dict) else _CARDS)
}


def slot(name: str, quantity: int = 1, text: str | None = None) -> tp.Slot:
    return {
        "name": name,
        "quantity": quantity,
        "oracle_text": TEXTS.get(name) if text is None else text,
    }


def rows(answer: tp.Answer) -> dict[str, tp.RowAnswer]:
    return {row["row"]: row for row in answer["rows"]}


def test_synthetic_draft_counts_and_union() -> None:
    answer = tp.assess(
        [
            slot(n)
            for n in (
                "Tomik, Orzhov Lawmage",
                "Crawlspace",
                "Heroic Intervention",
                "Teferi's Protection",
                "Primevals' Glorious Rebirth",
                "Onakke Oathkeeper",
                "Unknown Card X",
            )
        ]
    )
    by = rows(answer)
    assert answer["total_copies"] == 7
    assert by["attacks"]["positive_copies"] == 2  # Tomik + Onakke, not Crawlspace
    assert by["removal"]["positive_copies"] == 2
    assert by["recovery"]["positive_copies"] == 2
    assert answer["positive_union_copies"] == 5  # Onakke once, never 6
    # Assessed coverage is row-specific and separate from positives.
    assert by["attacks"]["assessed_copies"] == 3  # Tomik, Onakke, Crawlspace
    assert by["removal"]["assessed_copies"] == 2
    assert by["recovery"]["assessed_copies"] == 2
    assert all(not row["complete"] for row in by.values())
    assert by["attacks"]["unassessed_copies"] == 4


def test_crawlspace_is_player_only_negative() -> None:
    by = rows(tp.assess([slot("Crawlspace")]))
    card = by["attacks"]["cards"][0]
    assert card["status"] == "assessed_negative"
    assert "not your planeswalkers" in card["negative_en"]
    assert by["attacks"]["positive_copies"] == 0
    assert by["attacks"]["complete"] is True


def test_heroic_intervention_not_exile_or_zero_loyalty() -> None:
    by = rows(tp.assess([slot("Heroic Intervention")]))
    fact = by["removal"]["cards"][0]["facts"][0]
    assert "untargeted exile" in fact["limitation_en"]
    assert "0-loyalty" in fact["limitation_en"]
    assert "Exil" in fact["limitation_de"]


def test_unknown_never_zero_and_changed_text_invalidates() -> None:
    by = rows(tp.assess([slot("Unknown Card X"), slot("Tomik, Orzhov Lawmage", text="changed")]))
    assert by["attacks"]["positive_copies"] == 0
    assert by["attacks"]["assessed_copies"] == 0
    assert by["attacks"]["unassessed_copies"] == 2
    assert by["attacks"]["complete"] is False


def test_quantities_count_physical_copies_once_per_row() -> None:
    answer = tp.assess([slot("Onakke Oathkeeper", 2), slot("Forest", 3)])
    by = rows(answer)
    assert by["attacks"]["positive_copies"] == 2
    assert by["recovery"]["positive_copies"] == 2
    assert answer["positive_union_copies"] == 2
    assert answer["total_copies"] == 5


def test_empty_draft_and_commander_note() -> None:
    answer = tp.assess([])
    assert answer["status"] == "empty_draft"
    assert "not per removal" in answer["commander_note_en"]
    assert "nicht pro Removal" in answer["commander_note_de"]


def test_registry_digests_match_pinned_oracle_texts() -> None:
    assert len(tp.REGISTRY) == 15
    for name, profile in tp.REGISTRY.items():
        assert tp._digest(TEXTS[name]) == profile.digest, name
