"""The frozen TAM BUILD reference list against the current list, not a ranking.

Only the two reviewed captures (exact bytes) are read. Each referenced Oracle card is
checked against the local catalog by name, type line, color identity and Commander
legality; a card that no longer matches is reported on its row, so a catalog refresh
keeps the page working. This does not claim that the engine implements any of these cards.

ponytail: rules text is not compared because the capture carries none; pin it per card
when the page starts to show or rely on rules text.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Literal, TypedDict

from . import tam_draft_roles, tam_finder_evidence
from .store import _repository_root, studio_data_dir
from .tam_shortlist import VariantView

_REFERENCE_ID = "proxyscriptorium-b3"
_TAM_ID = "c92c7744-0c92-4a36-9ada-4ffca812009e"
_CAPTURE_NAME = "tam_other_sources.json"
_CAPTURE_LIMIT = 512 * 1024
# The reviewed bytes of the public capture and its separately reviewed public metadata
# redaction (Refs #2277). Both carry the same list and card facts.
_CAPTURE_SHA256 = frozenset(
    {
        "24014e1ecd666f2d088ea7c5acdb2cee8a106391673d8b365271ac3b5b09d152",
        "406f61d09bcb27e8a097727681704c1c5e27fd9c396566c29e7225f234827b95",
    }
)
_CardState = Literal["ok", "changed", "missing", "not_legal"]


class ReferenceRefused(ValueError):
    """The reference cannot be shown; messages are stable reason codes."""


class _Card(TypedDict):
    oracle_id: str
    canonical: str
    qty: int
    type_line: str
    color_identity: list[str]


class _Validation(TypedDict):
    cards_validated: list[_Card]


class _Deck(TypedDict):
    id: str
    source_url: str
    source_reported_bracket: int | None
    validation: _Validation


class _Cohort(TypedDict):
    captured_decks: list[_Deck]


class _Capture(TypedDict):
    collected_on: str
    other_sources: _Cohort


class ReferenceRow(TypedDict):
    zone: Literal["commander", "main"]
    oracle_id: str
    name: str
    quantity: int
    current_quantity: int | None
    catalog: _CardState


class ReferenceView(TypedDict):
    scope: VariantView
    source_url: str
    source_reported_bracket: int | None
    captured_on: str
    canonical_sha256: str
    current_complete: bool
    rows: list[ReferenceRow]


def _capture(folder: Path) -> _Capture:
    """A local copy wins over the checkout file; either must be a reviewed capture."""
    try:
        capture_file = (folder / "tam-reference" / _CAPTURE_NAME).open("rb")
    except FileNotFoundError:
        capture_file = (
            _repository_root() / "data/research/tam_evidence_20261211" / _CAPTURE_NAME
        ).open("rb")
    with capture_file:
        content = capture_file.read(_CAPTURE_LIMIT + 1)
    if hashlib.sha256(content).hexdigest() not in _CAPTURE_SHA256:
        raise ReferenceRefused("capture_hash_mismatch")
    payload: _Capture = json.loads(content)
    return payload


def _state(db: sqlite3.Connection, card: _Card) -> _CardState:
    row = db.execute(
        "SELECT name, type_line, color_identity, commander_legality FROM scryfall_card "
        "WHERE oracle_id = ?",
        (card["oracle_id"],),
    ).fetchone()
    if row is None:
        return "missing"
    name, type_line, identity, legality = row
    if legality != "legal":
        return "not_legal"
    if (name, type_line, set(identity)) != (
        card["canonical"],
        card["type_line"],
        set(card["color_identity"]),
    ):
        return "changed"
    return "ok"


def read_local(directory: str | Path | None, expected: VariantView) -> ReferenceView:
    """Read the reference against the exact saved or draft TAM list."""
    folder = Path(directory).resolve() if directory is not None else studio_data_dir()
    try:
        with tam_finder_evidence.read_snapshot(folder) as db:
            list_slots = tam_draft_roles._scoped_slots(db, expected)
            capture = _capture(folder)
            (deck,) = [
                entry
                for entry in capture["other_sources"]["captured_decks"]
                if entry["id"] == _REFERENCE_ID
            ]
            counts: Counter[str] = Counter()
            for entry in list_slots:
                if entry.card is not None:
                    counts[entry.card.oracle_id] += entry.quantity
            complete = sum(counts.values()) == sum(entry.quantity for entry in list_slots) == 99
            rows: list[ReferenceRow] = []
            for card in deck["validation"]["cards_validated"]:
                oracle_id = card["oracle_id"]
                commander = oracle_id == _TAM_ID
                current = counts[oracle_id]
                rows.append(
                    {
                        "zone": "commander" if commander else "main",
                        "oracle_id": oracle_id,
                        "name": card["canonical"],
                        "quantity": card["qty"],
                        "current_quantity": 1
                        if commander
                        else current
                        if complete or current
                        else None,
                        "catalog": _state(db, card),
                    }
                )
            slots = sorted((row["zone"], row["oracle_id"], row["quantity"]) for row in rows)
            return {
                "scope": expected,
                "source_url": deck["source_url"],
                "source_reported_bracket": deck["source_reported_bracket"],
                "captured_on": capture["collected_on"],
                "canonical_sha256": hashlib.sha256(
                    json.dumps(slots, separators=(",", ":")).encode()
                ).hexdigest(),
                "current_complete": complete,
                "rows": sorted(
                    rows, key=lambda row: (row["zone"], row["name"].casefold(), row["oracle_id"])
                ),
            }
    except (sqlite3.Error, OSError, RuntimeError) as error:
        raise ReferenceRefused("reference_unavailable") from error
