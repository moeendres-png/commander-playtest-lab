"""Read-only admission of the first frozen TAM BUILD reference, not a ranking.

A caller must supply independently selected pins, not hashes copied from the
untrusted input. The public evidence archive is not the local catalog. No
reference is returned if its identity, catalog provenance, or deck facts cannot
be bound. This does not claim that the engine implements any of these cards.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
import uuid
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path
from typing import Literal, TypedDict

from . import tam_discovery, tam_draft_roles, tam_finder_evidence
from .catalog import SCRYFALL_ORACLE_SOURCE_URL
from .store import DataClass, StudioStore, _repository_root, studio_data_dir
from .tam_shortlist import VariantView

_REFERENCE_ID = "proxyscriptorium-b3"
_REFERENCE_URL = (
    "https://proxyscriptorium.com/blogs/deck-guides/how-to-play-tam-the-possibility-in-commander"
)
_TAM_NAME = "Tam, the Possibility"
_TAM_ID = "c92c7744-0c92-4a36-9ada-4ffca812009e"
_COLORS = frozenset("WUBRG")
_MIN_FULL_CATALOG_ROWS = 1000
_LIMIT_WORDS = ("two", "three", "four", "five", "six", "seven", "eight", "nine")
_ZONE = Literal["commander", "main"]


class ReferenceRefused(ValueError):
    """No admission receipt is available; messages are stable reason codes."""


@dataclass(frozen=True)
class ReferencePins:
    """Facts from an externally checked reference and full-catalog pin manifest."""

    capture_revision: str
    capture_sha256: str
    list_sha256: str
    catalog_sha256: str
    catalog_date: str
    catalog_projection_sha256: str
    catalog_row_count: int
    reviewed_on: str


@dataclass(frozen=True, order=True)
class ReferenceSlot:
    zone: _ZONE
    oracle_id: str
    quantity: int


@dataclass(frozen=True)
class ReferenceReceipt:
    reference_id: str
    source_url: str
    captured_on: str
    published_on: str
    updated_on: str | None
    source_reported_bracket: int | None
    pins: ReferencePins
    pin_manifest_sha256: str
    canonical_sha256: str
    catalog_rows_sha256: str
    slots: tuple[ReferenceSlot, ...]


# Independently calculated from the frozen Git blob and the original local
# Oracle gzip, with the public bulk metadata date. Never derive these pins
# from the database admitted by the explorer. Refs #2277.
_RELEASE = ReferencePins(
    capture_revision="325e243519644a20e90b967095f4dc690dc1b7b2",
    capture_sha256="24014e1ecd666f2d088ea7c5acdb2cee8a106391673d8b365271ac3b5b09d152",
    list_sha256="d2c17fa55a39f249dcac4a080053d4c6c338b7dcbb943af3ee28479c8c907991",
    catalog_sha256="f2177fb9c6a4266842f4badca1c1e1809a959dd685d74299d359133cb20d10ec",
    catalog_date="2026-12-07",
    catalog_projection_sha256="63a08c0c114d5a1864685c1dad7acbdd24eb29f6b734f3962a66daf9c3ecd2f4",
    catalog_row_count=35420,
    reviewed_on="2026-12-12",
)
_RELEASE_MANIFEST = "51249545d34e8ddbbcf5a350ea5d2649bd7bf8cce97303ebd4390a40e795012f"
# Refs #2277: separately reviewed public metadata redaction. The original
# packaged file stays valid; both use the same list, catalog and slot receipt.
_PUBLIC_RELEASE = replace(
    _RELEASE,
    capture_revision="09c60e4d02f9885d77d6db8382ef5a24e38b0a3b",
    capture_sha256="406f61d09bcb27e8a097727681704c1c5e27fd9c396566c29e7225f234827b95",
    reviewed_on="2026-12-13",
)
_PUBLIC_MANIFEST = "bd819f9dd1cc86e29fed53935cfe40dde8b67334bfd89a55b035478945dc579a"
_RELEASE_RECEIPT = "76bfb61cc47a706208461a8b45dd9442258e93af9fa47210a6985694e1361964"
_CAPTURE_NAME = "tam_other_sources.json"
_CAPTURE_LIMIT = 512 * 1024


class ReferenceRow(TypedDict):
    zone: _ZONE
    oracle_id: str
    name: str
    quantity: int
    current_quantity: int | None


class ReferenceView(TypedDict):
    scope: VariantView
    source_url: str
    source_reported_bracket: int | None
    catalog_date: str
    captured_on: str
    canonical_sha256: str
    current_complete: bool
    rows: list[ReferenceRow]


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _canonical_hash(value: object) -> str:
    return _hash(_canonical_json(value))


def _name(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def _date(value: object) -> str:
    if isinstance(value, str):
        try:
            if date.fromisoformat(value).isoformat() == value:
                return value
        except ValueError:
            pass
    raise ReferenceRefused("invalid_date")


def _oracle(value: object) -> str:
    if isinstance(value, str):
        try:
            return str(uuid.UUID(value))
        except ValueError:
            pass
    raise ReferenceRefused("invalid_oracle_id")


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ReferenceRefused("invalid_capture")
    return value


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ReferenceRefused("duplicate_capture_field")
    return obj


def _reject_json_constant(_: str) -> object:
    raise ReferenceRefused("invalid_capture")


def _rows(obj: dict[str, object], key: str) -> list[dict[str, object]]:
    entries = obj.get(key)
    if not isinstance(entries, list) or not 1 <= len(entries) <= 100:
        raise ReferenceRefused("invalid_rows")
    return [_object(row) for row in entries]


@dataclass(frozen=True)
class _Claim:
    name: str
    canonical: str
    oracle_id: str
    quantity: int
    declared_zone: object


def _read_capture(
    content: bytes, pins: ReferencePins
) -> tuple[dict[str, object], tuple[_Claim, ...], str]:
    if not (
        re.fullmatch(r"[a-f0-9]{40}", pins.capture_revision)
        and all(
            re.fullmatch(r"[a-f0-9]{64}", digest)
            for digest in (
                pins.capture_sha256,
                pins.list_sha256,
                pins.catalog_sha256,
                pins.catalog_projection_sha256,
            )
        )
    ):
        raise ReferenceRefused("invalid_pins")
    reviewed = _date(pins.reviewed_on)
    if _date(pins.catalog_date) > reviewed:
        raise ReferenceRefused("invalid_date")
    if type(pins.catalog_row_count) is not int or pins.catalog_row_count < _MIN_FULL_CATALOG_ROWS:
        raise ReferenceRefused("catalog_snapshot_incomplete")
    if not 0 < len(content) <= _CAPTURE_LIMIT or _hash(content) != pins.capture_sha256:
        raise ReferenceRefused("capture_hash_mismatch")
    try:
        payload = _object(
            json.loads(
                content.decode("utf-8"),
                object_pairs_hook=_unique_pairs,
                parse_constant=_reject_json_constant,
            )
        )
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ReferenceRefused("invalid_capture") from error
    collected = _date(payload.get("collected_on"))
    if collected > reviewed:
        raise ReferenceRefused("invalid_date")
    cohort = _object(payload.get("other_sources"))
    entries = [row for row in _rows(cohort, "captured_decks") if row.get("id") == _REFERENCE_ID]
    if len(entries) != 1:
        raise ReferenceRefused("reference_not_unique")
    deck = entries[0]
    if deck.get("source_url") != _REFERENCE_URL or deck.get("commander") != _TAM_NAME:
        raise ReferenceRefused("reference_source_mismatch")
    cards = _rows(deck, "cards")
    # Reproduce the frozen capture's Python json.dumps Name/Quantity digest.
    # This is deliberately separate from both the full source and the zone/ID multiset.
    if _hash(json.dumps(cards).encode()) != pins.list_sha256:
        raise ReferenceRefused("list_hash_mismatch")
    crosswalk = _rows(_object(deck.get("validation")), "cards_validated")
    if len(cards) != len(crosswalk):
        raise ReferenceRefused("crosswalk_mismatch")
    claims: list[_Claim] = []
    for row, mapped in zip(cards, crosswalk, strict=True):
        name, qty = row.get("name"), row.get("quantity")
        canonical = mapped.get("canonical")
        if (
            row.keys() - {"name", "quantity", "zone"}
            or not isinstance(name, str)
            or not _name(name)
            or type(qty) is not int
            or not 1 <= qty <= 100
            or not isinstance(canonical, str)
            or not _name(canonical)
            or mapped.get("name_raw") != name
            or type(mapped.get("qty")) is not int
            or mapped.get("qty") != qty
            or ("zone" in row and row["zone"] not in ("main", "commander"))
        ):
            raise ReferenceRefused("invalid_card_row")
        claims.append(
            _Claim(name, canonical, _oracle(mapped.get("oracle_id")), qty, row.get("zone"))
        )
    return deck, tuple(claims), collected


@dataclass(frozen=True)
class _CatalogCard:
    oracle_id: str
    printing_id: str
    name: str
    front: str
    layout: str
    type_line: str | None
    oracle_text: str | None
    identity: str
    legality: str
    source_id: str | None
    data_class: str | None
    source_sha256: str | None
    source_date: str | None
    source_url: str | None

    @property
    def limit(self) -> int:
        type_line = re.split(r"[\u2014\u2013]| - ", self.type_line or "", maxsplit=1)[0].split()
        if "Basic" in type_line and "Land" in type_line:
            return 100
        lines = (self.oracle_text or "").splitlines()
        if f"A deck can have any number of cards named {self.name}." in lines:
            return 100
        for limit, word in enumerate(_LIMIT_WORDS, start=2):
            if f"A deck can have up to {word} cards named {self.name}." in lines:
                return limit
        return 1


def _from_pinned_snapshot(card: _CatalogCard, pins: ReferencePins) -> bool:
    return (
        card.source_id == f"src:{pins.catalog_sha256[:16]}"
        and card.data_class == DataClass.ORIGINAL_SOURCE.value
        and card.source_sha256 == pins.catalog_sha256
        and card.source_date == pins.catalog_date
        and card.source_url == SCRYFALL_ORACLE_SOURCE_URL
    )


def _facts(card: _CatalogCard) -> tuple[object, ...]:
    return (
        card.oracle_id,
        card.name,
        card.front,
        card.layout,
        card.type_line,
        card.oracle_text,
        card.identity,
        card.legality,
    )


def _catalog(
    db: sqlite3.Connection, claims: tuple[_Claim, ...], pins: ReferencePins
) -> list[_CatalogCard]:
    """Compare the complete projection, not mutable per-row source labels.

    The expected SHA-256 must come from an independent projection of the
    trusted full catalog: UTF-8 compact JSON fact arrays (_facts order), one
    LF per row, in Oracle-ID order. It must not be synthesized from the
    active database being admitted. Append-only sources never contribute.
    Chosen artwork/printing IDs are not Oracle facts: Studio may select
    a different valid printing for the same Oracle card on another device.
    """
    rows = db.execute(
        """SELECT c.oracle_id, c.scryfall_id, c.name, c.front_name, c.layout, c.type_line,
                  c.oracle_text, c.color_identity, c.commander_legality,
                  s.source_id, s.data_class, s.sha256, s.snapshot_date, s.url,
                  c.source_id
           FROM scryfall_card AS c LEFT JOIN source AS s ON s.source_id = c.source_id
           ORDER BY c.oracle_id"""
    )
    source_id = f"src:{pins.catalog_sha256[:16]}"
    digest = hashlib.sha256()
    count = 0
    seen_printings: set[str] = set()
    relevant: list[_CatalogCard] = []
    names = {_name(claim.name) for claim in claims}
    for row in rows:
        card = _CatalogCard(*row[:-1])
        try:
            printing_id = str(uuid.UUID(card.printing_id))
        except (ValueError, AttributeError, TypeError) as error:
            raise ReferenceRefused("invalid_catalog_printing_id") from error
        if printing_id != card.printing_id:
            raise ReferenceRefused("invalid_catalog_printing_id")
        if printing_id in seen_printings:
            raise ReferenceRefused("catalog_printing_conflict")
        seen_printings.add(printing_id)
        if row[-1] == source_id:
            if not _from_pinned_snapshot(card, pins):
                raise ReferenceRefused("catalog_snapshot_mismatch")
            digest.update(_canonical_json(_facts(card)))
            digest.update(b"\n")
            count += 1
        # Supplementary rows cannot attest facts, but a conflicting local
        # identity still makes this spelling ambiguous and is not hidden.
        display_only = card.legality == "not_legal" and card.layout in {
            "front_card",
            "reversible_card",
        }
        if not display_only and (_name(card.name) in names or _name(card.front) in names):
            relevant.append(card)
    if count != pins.catalog_row_count:
        raise ReferenceRefused("catalog_snapshot_incomplete")
    if digest.hexdigest() != pins.catalog_projection_sha256:
        raise ReferenceRefused("catalog_projection_mismatch")
    return relevant


def _bind_slots(
    catalog: list[_CatalogCard], claims: tuple[_Claim, ...], pins: ReferencePins
) -> tuple[tuple[ReferenceSlot, ...], str]:
    full: dict[str, list[_CatalogCard]] = defaultdict(list)
    faces: dict[str, list[_CatalogCard]] = defaultdict(list)
    for card in catalog:
        full[_name(card.name)].append(card)
        faces[_name(card.front)].append(card)
    counts: Counter[tuple[_ZONE, str]] = Counter()
    facts: dict[str, _CatalogCard] = {}
    for claim in claims:
        key = _name(claim.name)
        matches = full.get(key) or faces.get(key) or ()
        if len(matches) != 1:
            raise ReferenceRefused("unresolved_or_ambiguous_name")
        card = matches[0]
        if _oracle(card.oracle_id) != claim.oracle_id or _name(card.name) != _name(claim.canonical):
            raise ReferenceRefused("catalog_identity_mismatch")
        if not _from_pinned_snapshot(card, pins):
            raise ReferenceRefused("catalog_snapshot_mismatch")
        if (
            card.legality != "legal"
            or card.layout
            in {"front_card", "reversible_card", "token", "double_faced_token", "art_series"}
            or tam_discovery._combined_meld(card.oracle_id, card.name, card.layout, None)
            or not card.layout
            or not card.type_line
            or not set(card.identity).issubset(_COLORS)
        ):
            raise ReferenceRefused("illegal_or_unproven_card")
        zone: _ZONE = "commander" if claim.oracle_id == _TAM_ID else "main"
        if claim.declared_zone is not None and claim.declared_zone != zone:
            raise ReferenceRefused("invalid_card_zone")
        counts[zone, claim.oracle_id] += claim.quantity
        facts[claim.oracle_id] = card
    if sum(counts.values()) != 100 or counts["commander", _TAM_ID] != 1:
        raise ReferenceRefused("invalid_tam_totals")
    if _name(facts[_TAM_ID].name) != _name(_TAM_NAME) or set(facts[_TAM_ID].identity) != _COLORS:
        raise ReferenceRefused("catalog_identity_mismatch")
    if any(quantity > facts[oracle_id].limit for (_, oracle_id), quantity in counts.items()):
        raise ReferenceRefused("copy_limit_exceeded")
    slots = tuple(
        ReferenceSlot(zone, oracle_id, qty) for (zone, oracle_id), qty in sorted(counts.items())
    )
    catalog_rows = [_facts(card) for _, card in sorted(facts.items())]
    return slots, _canonical_hash(catalog_rows)


def admit_tam_reference(
    store: StudioStore, capture: bytes, *, pins: ReferencePins, pin_manifest_sha256: str
) -> ReferenceReceipt:
    """Return one deterministic local receipt or refuse; no files, network, or DB writes.

    A separate trusted channel must supply the SHA-256 of the compact sorted-key
    UTF-8 JSON object containing all ``ReferencePins`` fields. The reviewer
    attests the capture-to-revision association and catalog pins out of band;
    this helper does not query Git or grant authority to a self-sealed input.
    """
    return _admit(store.connection, capture, pins, pin_manifest_sha256)


def _admit(
    db: sqlite3.Connection, capture: bytes, pins: ReferencePins, pin_manifest_sha256: str
) -> ReferenceReceipt:
    sealed_pins = json.dumps(
        asdict(pins), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    if _hash(sealed_pins.encode("utf-8")) != pin_manifest_sha256:
        raise ReferenceRefused("pin_manifest_mismatch")
    deck, claims, collected = _read_capture(capture, pins)
    published = _date(deck.get("published_on"))
    updated = deck.get("updated_on")
    updated_on = _date(updated) if updated is not None else None
    if published > collected or (
        updated_on is not None and not published <= updated_on <= collected
    ):
        raise ReferenceRefused("invalid_date")
    bracket = deck.get("source_reported_bracket")
    if bracket is not None and (type(bracket) is not int or not 1 <= bracket <= 5):
        raise ReferenceRefused("invalid_reported_bracket")
    slots, catalog_rows_sha256 = _bind_slots(_catalog(db, claims, pins), claims, pins)
    return ReferenceReceipt(
        _REFERENCE_ID,
        _REFERENCE_URL,
        collected,
        published,
        updated_on,
        bracket,
        pins,
        pin_manifest_sha256,
        _canonical_hash([(slot.zone, slot.oracle_id, slot.quantity) for slot in slots]),
        catalog_rows_sha256,
        slots,
    )


def _admit_release(db: sqlite3.Connection, capture: bytes) -> ReferenceReceipt:
    digest = _hash(capture)
    if digest == _PUBLIC_RELEASE.capture_sha256:
        pins, manifest = _PUBLIC_RELEASE, _PUBLIC_MANIFEST
    elif digest == _RELEASE.capture_sha256:
        pins, manifest = _RELEASE, _RELEASE_MANIFEST
    else:
        raise ReferenceRefused("capture_hash_mismatch")
    receipt = _admit(db, capture, pins, manifest)
    if receipt.canonical_sha256 != _RELEASE_RECEIPT:
        raise ReferenceRefused("reference_slots_mismatch")
    return receipt


def read_local(directory: str | Path | None, expected: VariantView) -> ReferenceView:
    """Read the admitted reference against the exact saved or draft TAM list."""
    folder = Path(directory).resolve() if directory is not None else studio_data_dir()
    path = folder / "tam-reference" / _CAPTURE_NAME
    try:
        with tam_finder_evidence.read_snapshot(folder) as db:
            list_slots = tam_draft_roles._scoped_slots(db, expected)
            try:
                capture_file = path.open("rb")
            except FileNotFoundError:
                capture_file = (
                    _repository_root() / "data/research/tam_evidence_20261211" / _CAPTURE_NAME
                ).open("rb")
            with capture_file:
                receipt = _admit_release(db, capture_file.read(_CAPTURE_LIMIT + 1))
            counts: Counter[str] = Counter()
            for entry in list_slots:
                if entry.card is not None:
                    counts[entry.card.oracle_id] += entry.quantity
            complete = sum(counts.values()) == sum(entry.quantity for entry in list_slots) == 99
            rows: list[ReferenceRow] = []
            for slot in receipt.slots:
                (name,) = db.execute(
                    "SELECT name FROM scryfall_card WHERE oracle_id = ?", (slot.oracle_id,)
                ).fetchone()
                current = counts[slot.oracle_id]
                rows.append(
                    {
                        "zone": slot.zone,
                        "oracle_id": slot.oracle_id,
                        "name": name,
                        "quantity": slot.quantity,
                        "current_quantity": 1
                        if slot.zone == "commander"
                        else current
                        if complete or current
                        else None,
                    }
                )
            return {
                "scope": expected,
                "source_url": receipt.source_url,
                "source_reported_bracket": receipt.source_reported_bracket,
                "catalog_date": receipt.pins.catalog_date,
                "captured_on": receipt.captured_on,
                "canonical_sha256": receipt.canonical_sha256,
                "current_complete": complete,
                "rows": sorted(
                    rows, key=lambda row: (row["zone"], row["name"].casefold(), row["oracle_id"])
                ),
            }
    except (sqlite3.Error, OSError, RuntimeError) as error:
        raise ReferenceRefused("reference_unavailable") from error
