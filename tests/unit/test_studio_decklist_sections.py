"""Deck-list import: side sections never land in the main deck (Refs #2548)."""

from __future__ import annotations

from pathlib import Path

import pytest

from commander_lab.studio import StudioStore, decks
from tests.unit.test_studio_db_a_1404 import _seed_store

CMD = ["Chulane, Teller of Tales"]


@pytest.fixture()
def store(tmp_path: Path) -> StudioStore:
    return _seed_store(tmp_path)


def _read(store: StudioStore, text: str) -> tuple[list[str], int, object]:
    parsed = decks.parse_decklist_text(store, CMD, text)
    matched = parsed["in_collection"]
    summary = parsed["summary"]
    assert isinstance(matched, list)
    assert isinstance(summary, dict)
    return (
        sorted(str(c["name"]) for c in matched),
        int(summary["sideboard_lines_skipped"]),
        parsed["not_in_collection"],
    )


@pytest.mark.parametrize(
    "text",
    [
        "//Main\n1 Forest\n//Sideboard\n1 Counterspell\n//Maybeboard\n1 Sol Ring\n",
        "// Main\n1 Forest\n// Sideboard\n1 Counterspell\n// Maybeboard\n1 Sol Ring\n",
        "[Main]\n1 Forest\n[Sideboard]\n1 Counterspell\n[Maybeboard]\n1 Sol Ring\n",
        "Deck (1)\n1 Forest\nSideboard (1)\n1 Counterspell\nMaybeboard (1)\n1 Sol Ring\n",
        "Deck:\n1 Forest\nSideboard:\n1 Counterspell\nMaybeboard:\n1 Sol Ring\n",
        "Deck\n1 Forest\nCompanion\n1 Counterspell\nSideboard\n1 Sol Ring\n",
    ],
    ids=["comment", "comment-spaced", "bracket", "counted", "colon", "companion"],
)
def test_section_header_spellings(store: StudioStore, text: str) -> None:
    assert _read(store, text) == (["Forest"], 2, [])


@pytest.mark.parametrize(
    "text",
    [
        "1x Forest (cmm) 1 [Land]\n"
        "1x Counterspell (cmm) 1 [Maybeboard{noDeck}{noPrice},Removal]\n"
        "1x Sol Ring (cmm) 3 [Sideboard]\n",
        "Quantity,Name,Categories\n1,Forest,Land\n"
        '1,Counterspell,"Maybeboard{noDeck},Removal"\n1,Sol Ring,"Ramp, Sideboard"\n',
    ],
    ids=["text", "csv"],
)
def test_category_tags_of_side_sections(store: StudioStore, text: str) -> None:
    assert _read(store, text) == (["Forest"], 2, [])


def test_type_headers_are_not_cards(store: StudioStore) -> None:
    text = "Creatures (25)\n1 Forest\nLands (3)\n1 Sol Ring\n"
    assert _read(store, text) == (["Forest", "Sol Ring"], 0, [])


def test_exported_primer_comments_are_not_section_headers(store: StudioStore) -> None:
    primer = decks.format_primer_comments("Plan\n\nSideboard:\n[Maybeboard]\n//Cuts")
    text = "\n".join([*primer, "1 Forest", "1 Sol Ring"])
    assert _read(store, text) == (["Forest", "Sol Ring"], 0, [])


@pytest.mark.parametrize(
    "line",
    [
        "1 Sol Ring (SLD) 1011★ *F*",
        "1 Sol Ring (CMM) 1 #Card Draw",
        "1 Sol Ring (CMM) 1 #Card Draw #Big Mana *F*",
        "1 Sol Ring #Card Draw",
        "1 Sol Ring (PLST) CMM-12† #Ramp",
    ],
)
def test_collector_number_marks_and_tags_with_spaces(store: StudioStore, line: str) -> None:
    assert _read(store, line) == (["Sol Ring"], 0, [])


def test_missing_and_unknown_cards_have_their_own_status(store: StudioStore) -> None:
    missing = _read(store, "1 Rhystic Study\n2 Lightning Bolt/Foo\n")[2]
    assert missing == [
        {"name": "Rhystic Study", "quantity": 1, "status": "nicht in deiner Sammlung"},
        {"name": "Lightning Bolt/Foo", "quantity": 2, "status": "Karte unbekannt"},
    ]


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\x0b", "\x0c", "\x85", "\r"])
def test_primer_export_splits_lines_like_the_parser(store: StudioStore, separator: str) -> None:
    primer = decks.format_primer_comments(f"Plan{separator}1 Counterspell")
    assert primer == ["// Primer:", "// Plan", "// 1 Counterspell", ""]
    assert _read(store, "\n".join([*primer, "1 Forest"])) == (["Forest"], 0, [])
