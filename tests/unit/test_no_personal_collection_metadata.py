"""Collection and deck data carry no purchase records.

Storage box labels are allowed: the Owner released them (E34). When a card was bought and from
whom is not project data.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

SCANNED = (
    "data/canonical_import",
    "data/collections",
    "data/deck_guides",
    "data/decks",
    "data/rules",
    "data/opponents",
    "data/provenance",
    "data/enrichment",
)
PURCHASE_KEYS = frozenset({"box_or_source", "source_category", "origin", "product"})
PURCHASE_TEXT = re.compile(r"Kartenkauf|Kaufdatum|Cardmarket|Einzelkauf")


def _keys(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from _keys(item)


def _json_files() -> Iterator[Path]:
    for relative in SCANNED:
        yield from sorted((ROOT / relative).rglob("*.json"))


def test_collection_and_deck_data_carry_no_purchase_keys() -> None:
    offenders = {
        str(path.relative_to(ROOT)): sorted(set(_keys(payload)) & PURCHASE_KEYS)
        for path in _json_files()
        for payload in [json.loads(path.read_text(encoding="utf-8"))]
        if set(_keys(payload)) & PURCHASE_KEYS
    }
    assert offenders == {}


def test_collection_and_deck_data_carry_no_purchase_records() -> None:
    offenders = [
        str(path.relative_to(ROOT))
        for path in _json_files()
        if PURCHASE_TEXT.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []
    assert PURCHASE_TEXT.search("Cardmarket")  # control: the pattern does match
