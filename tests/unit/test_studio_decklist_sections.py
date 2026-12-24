"""Deck-list import: side sections never land in the main deck (Refs #2548)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.unit.test_studio_db_a_1404 import _seed_store

from commander_lab.studio import StudioStore, decks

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
    ],
    ids=["comment", "comment-spaced", "bracket", "counted", "colon"],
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
