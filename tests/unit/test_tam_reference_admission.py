"""Synthetic and reviewed public captures with in-memory Studio schema; no private catalog or network."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace
from typing import Any
from uuid import UUID

import pytest

from commander_lab.studio.catalog import SCRYFALL_ORACLE_SOURCE_URL
from commander_lab.studio.store import DataClass, StudioStore
from commander_lab.studio.tam_reference_admission import (
    ReferencePins,
    ReferenceReceipt,
    ReferenceRefused,
    admit_tam_reference,
)

_TAM = "c92c7744-0c92-4a36-9ada-4ffca812009e"
_CATALOG_HASH = "b" * 64
_DATE = "2026-12-11"
_SOURCE_URL = (
    "https://proxyscriptorium.com/blogs/deck-guides/how-to-play-tam-the-possibility-in-commander"
)


def _uuid(i: int) -> str:
    return str(UUID(int=1000 + i))


def _add_card(
    store: StudioStore,
    *,
    oracle_id: str,
    name: str,
    source_id: str,
    type_line: str = "Creature",
    oracle_text: str = "",
    identity: str = "UG",
    legality: str = "legal",
) -> None:
    store.connection.execute(
        """INSERT INTO scryfall_card(
               oracle_id, scryfall_id, name, front_name, layout, type_line,
               oracle_text, color_identity, commander_legality,
               keywords, produced_mana, source_id
           ) VALUES (?, ?, ?, ?, 'normal', ?, ?, ?, ?, '[]', '', ?)""",
        (
            oracle_id,
            oracle_id,
            name,
            name.split(" // ")[0],
            type_line,
            oracle_text,
            identity,
            legality,
            source_id,
        ),
    )


@pytest.fixture
def candidate() -> tuple[StudioStore, dict[str, Any]]:
    store = StudioStore.in_memory()
    source = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE,
        title="synthetic-full-oracle-fixture",
        sha256=_CATALOG_HASH,
        snapshot_date=_DATE,
        url=SCRYFALL_ORACLE_SOURCE_URL,
    )
    _add_card(
        store, oracle_id=_TAM, name="Tam, the Possibility", source_id=source, identity="BGURW"
    )
    for i in range(1, 100):
        _add_card(store, oracle_id=_uuid(i), name=f"Fixture Card {i}", source_id=source)
    for i in range(100, 1100):
        _add_card(store, oracle_id=_uuid(i), name=f"Unused Catalog Card {i}", source_id=source)
    store.connection.commit()
    identities = [
        (_TAM, "Tam, the Possibility"),
        *((_uuid(i), f"Fixture Card {i}") for i in range(1, 100)),
    ]
    deck = {
        "id": "proxyscriptorium-b3",
        "source_url": _SOURCE_URL,
        "commander": "Tam, the Possibility",
        "published_on": "2026-10-12",
        "updated_on": "2026-10-12",
        "source_reported_bracket": 3,
        "cards": [{"name": name, "quantity": 1} for _, name in identities],
        "validation": {
            "all_commander_legal": True,
            "cards_validated": [
                {"oracle_id": oracle_id, "name_raw": name, "canonical": name, "qty": 1}
                for oracle_id, name in identities
            ],
        },
    }
    return store, deck


def _fixture_projection(store: StudioStore) -> tuple[str, int]:
    # The disposable selected catalog is fixture input, not a way to mint
    # trusted production pins from the candidate's active database.
    rows = store.connection.execute(
        "SELECT oracle_id, name, front_name, layout, type_line, oracle_text, "
        "color_identity, commander_legality FROM scryfall_card WHERE source_id=? ORDER BY oracle_id",
        (f"src:{_CATALOG_HASH[:16]}",),
    ).fetchall()
    content = "".join(
        json.dumps(list(row), ensure_ascii=False, separators=(",", ":")) + "\n" for row in rows
    ).encode()
    return hashlib.sha256(content).hexdigest(), len(rows)


def _fixture_seal(pins: ReferencePins) -> str:
    payload = json.dumps(asdict(pins), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def _submit(
    store: StudioStore, capture: bytes, *, pins: ReferencePins, seal: str | None = None
) -> ReferenceReceipt:
    return admit_tam_reference(
        store, capture, pins=pins, pin_manifest_sha256=seal or _fixture_seal(pins)
    )


def _capture(store: StudioStore, deck: dict[str, Any]) -> tuple[bytes, ReferencePins]:
    source = json.dumps(
        {
            "collected_on": _DATE,
            "other_sources": {"captured_decks": [deck]},
        }
    ).encode()
    projection, row_count = _fixture_projection(store)
    return source, ReferencePins(
        capture_revision="a" * 40,
        capture_sha256=hashlib.sha256(source).hexdigest(),
        list_sha256=hashlib.sha256(json.dumps(deck["cards"]).encode()).hexdigest(),
        catalog_sha256=_CATALOG_HASH,
        catalog_date=_DATE,
        catalog_projection_sha256=projection,
        catalog_row_count=row_count,
        reviewed_on=_DATE,
    )


def _admit(store: StudioStore, deck: dict[str, Any]) -> ReferenceReceipt:
    capture, pins = _capture(store, deck)
    return _submit(store, capture, pins=pins)


def test_one_exact_reference_is_read_only_and_replayable(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    changes = store.connection.total_changes
    store.connection.execute("PRAGMA query_only=ON")
    receipt = _submit(store, capture, pins=pins)
    assert receipt == _submit(store, capture, pins=pins)
    assert store.connection.total_changes == changes
    assert receipt.pins == pins
    assert receipt.pin_manifest_sha256 == _fixture_seal(pins)
    assert receipt.source_reported_bracket == 3
    assert receipt.slots[0].zone == "commander"
    assert receipt.slots[0].oracle_id == _TAM
    assert sum(slot.quantity for slot in receipt.slots) == 100
    assert len(receipt.slots) == 100
    deck["cards"].reverse()
    deck["validation"]["cards_validated"].reverse()
    reordered = _admit(store, deck)
    assert reordered.pins.list_sha256 != pins.list_sha256
    assert reordered.catalog_rows_sha256 == receipt.catalog_rows_sha256
    assert reordered.canonical_sha256 == receipt.canonical_sha256


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        ("catalog_date", "catalog_snapshot_mismatch"),
        ("catalog_hash", "catalog_snapshot_mismatch"),
        ("catalog_wrong_source", "catalog_snapshot_mismatch"),
        ("catalog_normalized_source", "catalog_snapshot_mismatch"),
        ("catalog_append_subset", "catalog_snapshot_mismatch"),
        ("banned", "illegal_or_unproven_card"),
        ("wrong_explicit_id", "catalog_identity_mismatch"),
        ("wrong_canonical", "catalog_identity_mismatch"),
        ("missing_id", "unresolved_or_ambiguous_name"),
        ("wrong_qty", "invalid_card_row"),
        ("bool_qty", "invalid_card_row"),
        ("missing_tam", "invalid_tam_totals"),
        ("duplicate_tam", "invalid_tam_totals"),
        ("99_slots", "invalid_tam_totals"),
        ("sideboard", "invalid_card_row"),
        ("bad_bracket", "invalid_reported_bracket"),
        ("wrong_commander_zone", "invalid_card_zone"),
        ("wrong_source", "reference_source_mismatch"),
        ("bad_date_order", "invalid_date"),
    ],
)
def test_admission_fails_closed(
    candidate: tuple[StudioStore, dict[str, Any]],
    mutation: str,
    reason: str,
) -> None:
    store, deck = candidate
    cards, claims = deck["cards"], deck["validation"]["cards_validated"]
    match mutation:
        case "catalog_date":
            store.connection.execute("UPDATE source SET snapshot_date='2026-12-10'")
        case "catalog_hash":
            store.connection.execute("UPDATE source SET sha256=?", ("c" * 64,))
        case "catalog_wrong_source":
            store.connection.execute("UPDATE source SET url='https://example.test/not-oracle'")
        case "catalog_normalized_source":
            store.connection.execute("UPDATE source SET data_class='NORMALIZED_SOURCE'")
        case "catalog_append_subset":
            subset = f"src:scryfall-oracle-subset:{_CATALOG_HASH}"
            store.connection.execute(
                "INSERT INTO source SELECT ?, data_class, title, sha256, NULL, url, imported_at "
                "FROM source WHERE source_id=?",
                (subset, f"src:{_CATALOG_HASH[:16]}"),
            )
            store.connection.execute(
                "UPDATE scryfall_card SET source_id=? WHERE oracle_id=?", (subset, _uuid(1))
            )
        case "banned":
            store.connection.execute(
                "UPDATE scryfall_card SET commander_legality='banned' WHERE oracle_id=?",
                (_uuid(1),),
            )
        case "wrong_explicit_id":
            claims[1]["oracle_id"] = _uuid(2)
        case "wrong_canonical":
            claims[1]["canonical"] = "Another card"
        case "missing_id":
            store.connection.execute("DELETE FROM scryfall_card WHERE oracle_id=?", (_uuid(1),))
        case "wrong_qty":
            claims[1]["qty"] = 2
        case "bool_qty":
            cards[1]["quantity"] = True
        case "sideboard":
            cards[1]["zone"] = "sideboard"
        case "bad_bracket":
            deck["source_reported_bracket"] = True
        case "wrong_commander_zone":
            cards[0]["zone"] = "main"
        case "wrong_source":
            deck["source_url"] = "https://example.test/unrelated"
        case "bad_date_order":
            deck["published_on"] = "2026-12-12"
        case "99_slots":
            cards.pop()
            claims.pop()
        case "missing_tam":
            cards[0] = cards[1]
            claims[0] = claims[1]
        case "duplicate_tam":
            cards[1] = cards[0]
            claims[1] = claims[0]
    with pytest.raises(ReferenceRefused, match=f"^{reason}$"):
        _admit(store, deck)


def test_pins_cannot_be_substituted_after_capture(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    with pytest.raises(ReferenceRefused, match=r"^capture_hash_mismatch$"):
        _submit(store, capture + b"\n", pins=pins)
    with pytest.raises(ReferenceRefused, match=r"^list_hash_mismatch$"):
        _submit(store, capture, pins=replace(pins, list_sha256="e" * 64))
    with pytest.raises(ReferenceRefused, match=r"^catalog_snapshot_mismatch$"):
        _submit(store, capture, pins=replace(pins, catalog_date="2026-12-10"))


def test_same_catalog_pins_refuse_mutated_oracle_facts_even_if_still_legal(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    first = _submit(store, capture, pins=pins)
    store.connection.execute(
        "UPDATE scryfall_card SET oracle_text='New Oracle text' WHERE oracle_id=?", (_uuid(1),)
    )
    with pytest.raises(ReferenceRefused, match=r"^catalog_projection_mismatch$"):
        _submit(store, capture, pins=pins)
    changed = _admit(store, deck)  # a separately selected hypothetical catalog
    assert changed.canonical_sha256 == first.canonical_sha256
    assert changed.catalog_rows_sha256 != first.catalog_rows_sha256
    assert changed.pins.catalog_projection_sha256 != first.pins.catalog_projection_sha256


def test_catalog_with_only_the_100_candidate_rows_is_not_a_complete_snapshot(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    store.connection.execute("DELETE FROM scryfall_card WHERE name LIKE 'Unused Catalog Card %'")
    assert store.connection.execute("SELECT COUNT(*) FROM scryfall_card").fetchone()[0] == 100
    with pytest.raises(ReferenceRefused, match=r"^catalog_snapshot_incomplete$"):
        _submit(store, capture, pins=pins)
    with pytest.raises(ReferenceRefused, match=r"^catalog_snapshot_incomplete$"):
        _admit(store, deck)  # even if metadata and the reduced projection look self-consistent


def test_unchanged_member_count_cannot_hide_a_changed_unrelated_alias(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    store.connection.execute(
        "UPDATE scryfall_card SET front_name='Fixture Card 1' WHERE oracle_id=?", (_uuid(100),)
    )
    with pytest.raises(ReferenceRefused, match=r"^catalog_projection_mismatch$"):
        _submit(store, capture, pins=pins)


def test_same_seal_cannot_be_replayed_with_a_different_claimed_capture_revision(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    with pytest.raises(ReferenceRefused, match=r"^pin_manifest_mismatch$"):
        _submit(
            store, capture, pins=replace(pins, capture_revision="c" * 40), seal=_fixture_seal(pins)
        )


def test_catalog_cannot_claim_a_snapshot_after_its_own_review(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    with pytest.raises(ReferenceRefused, match=r"^invalid_date$"):
        _submit(store, capture, pins=replace(pins, catalog_date="2026-12-12"))


def test_two_oracle_ids_do_not_share_a_catalog_printing_id(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    store.connection.execute(
        "UPDATE scryfall_card SET scryfall_id=? WHERE oracle_id=?", (_uuid(1), _uuid(100))
    )
    with pytest.raises(ReferenceRefused, match=r"^catalog_printing_conflict$"):
        _submit(store, capture, pins=pins)


@pytest.mark.parametrize("collision", [False, True])
def test_explicit_front_face_needs_an_unambiguous_catalog_match(
    candidate: tuple[StudioStore, dict[str, Any]],
    collision: bool,
) -> None:
    store, deck = candidate
    store.connection.execute(
        "UPDATE scryfall_card SET name='Fixture Card 1 // Back' WHERE oracle_id=?", (_uuid(1),)
    )
    deck["validation"]["cards_validated"][1]["canonical"] = "Fixture Card 1 // Back"
    if collision:
        store.connection.execute(
            "UPDATE scryfall_card SET name='Fixture Card 1 // Else', front_name='Fixture Card 1' "
            "WHERE oracle_id=?",
            (_uuid(2),),
        )
        with pytest.raises(ReferenceRefused, match=r"^unresolved_or_ambiguous_name$"):
            _admit(store, deck)
    else:
        assert isinstance(_admit(store, deck), ReferenceReceipt)


@pytest.mark.parametrize("exception", ["none", "basic", "unlimited", "named_limit"])
def test_quantity_aggregates_by_identity_before_applying_copy_limits(
    candidate: tuple[StudioStore, dict[str, Any]],
    exception: str,
) -> None:
    store, deck = candidate
    cards, claims = deck["cards"], deck["validation"]["cards_validated"]
    catalog = {
        "none": ("Creature", "", 3),
        "basic": ("Basic Land — Forest", "", 3),
        "unlimited": ("Creature", "A deck can have any number of cards named Fixture Card 1.", 3),
        "named_limit": ("Creature", "A deck can have up to seven cards named Fixture Card 1.", 7),
    }
    type_line, oracle_text, qty = catalog[exception]
    store.connection.execute(
        "UPDATE scryfall_card SET type_line=?, oracle_text=? WHERE oracle_id=?",
        (type_line, oracle_text, _uuid(1)),
    )
    # Two distinct capture spellings resolve to the one actual Oracle slot.
    cards[2] = {"name": "FIXTURE CARD 1", "quantity": qty - 1}
    claims[2] = claims[1] | {"name_raw": "FIXTURE CARD 1", "qty": qty - 1}
    del cards[3 : qty + 1]
    del claims[3 : qty + 1]
    if exception == "none":
        with pytest.raises(ReferenceRefused, match=r"^copy_limit_exceeded$"):
            _admit(store, deck)
        return
    receipt = _admit(store, deck)
    assert [(s.zone, s.quantity) for s in receipt.slots if s.oracle_id == _uuid(1)] == [
        ("main", qty)
    ]
    if exception == "named_limit":
        cards[2]["quantity"] += 1
        claims[2]["qty"] += 1
        cards.pop()
        claims.pop()
        with pytest.raises(ReferenceRefused, match=r"^copy_limit_exceeded$"):
            _admit(store, deck)


def test_unknown_source_bracket_stays_unknown(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    deck["source_reported_bracket"] = None
    assert _admit(store, deck).source_reported_bracket is None


def test_rehashed_duplicate_source_fields_do_not_bypass_strict_parsing(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    ambiguous = b'{"collected_on": "2000-01-01", ' + capture[1:]
    with pytest.raises(ReferenceRefused, match=r"^duplicate_capture_field$"):
        _submit(
            store,
            ambiguous,
            pins=replace(pins, capture_sha256=hashlib.sha256(ambiguous).hexdigest()),
        )


def test_changing_only_the_chosen_valid_printing_preserves_the_oracle_receipt(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    first = _submit(store, capture, pins=pins)
    store.connection.execute(
        "UPDATE scryfall_card SET scryfall_id=? WHERE oracle_id=?", (str(UUID(int=6591)), _uuid(1))
    )
    assert _submit(store, capture, pins=pins) == first


def test_invalid_catalog_printing_id_is_rejected_without_using_its_oracle_row(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    store, deck = candidate
    capture, pins = _capture(store, deck)
    store.connection.execute(
        "UPDATE scryfall_card SET scryfall_id='not-a-printing' WHERE oracle_id=?", (_uuid(100),)
    )
    with pytest.raises(ReferenceRefused, match=r"^invalid_catalog_printing_id$"):
        _submit(store, capture, pins=pins)


@pytest.mark.parametrize(
    ("name", "layout", "oracle_id", "refused"),
    [
        ("Urza, Planeswalker", "meld", "759406d7-44ae-4260-9ef5-3bb2c92f751a", True),
        ("Synthetic Meld Component", "meld", _uuid(1), False),
        ("Synthetic Front // Synthetic Back", "transform", _uuid(1), False),
    ],
)
def test_only_deck_eligible_meld_and_transform_cards_are_admitted(
    candidate: tuple[StudioStore, dict[str, Any]],
    name: str,
    layout: str,
    oracle_id: str,
    refused: bool,
) -> None:
    store, deck = candidate
    store.connection.execute(
        "UPDATE scryfall_card SET oracle_id=?, name=?, front_name=?, layout=?, "
        "commander_legality='legal' WHERE oracle_id=?",
        (oracle_id, name, name.split(" // ")[0], layout, _uuid(1)),
    )
    deck["cards"][1]["name"] = name
    deck["validation"]["cards_validated"][1].update(
        oracle_id=oracle_id, name_raw=name, canonical=name
    )
    capture, pins = _capture(store, deck)
    changes = store.connection.total_changes
    if refused:
        with pytest.raises(ReferenceRefused, match=r"^illegal_or_unproven_card$"):
            _submit(store, capture, pins=pins)
    else:
        receipt = _submit(store, capture, pins=pins)
        assert any(slot.oracle_id == oracle_id for slot in receipt.slots)
    assert store.connection.total_changes == changes


def test_published_capture_reaches_the_catalog_gate_but_edits_are_denied(
    candidate: tuple[StudioStore, dict[str, Any]],
) -> None:
    from pathlib import Path

    from commander_lab.studio import tam_reference_admission as admission

    store, _ = candidate
    capture = (
        Path(__file__).resolve().parents[2]
        / "data/research/tam_evidence_20261211/tam_other_sources.json"
    ).read_bytes()
    before = store.connection.total_changes
    with pytest.raises(ReferenceRefused, match=r"^catalog_snapshot_incomplete$"):
        admission._admit_release(store.connection, capture)
    with pytest.raises(ReferenceRefused, match=r"^capture_hash_mismatch$"):
        admission._admit_release(store.connection, capture + b" ")
    assert store.connection.total_changes == before
