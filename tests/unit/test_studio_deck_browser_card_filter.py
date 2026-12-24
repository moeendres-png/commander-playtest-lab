"""Deck browser card filter: names with a comma, and old comma lists in links (Refs #2548)."""

from __future__ import annotations

from pathlib import Path

import pytest

from commander_lab.studio import DataClass, StudioStore, decks, similar_decks


@pytest.fixture()
def store(tmp_path: Path) -> StudioStore:
    store = StudioStore.open(tmp_path / "studio")
    src = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE,
        title="coll.csv",
        sha256="a" * 64,
        snapshot_date="2026-11-10",
    )
    names = ["Teferi, Time Raveler", "Sol Ring", "Arcane Signet"]
    with store.connection as db:
        for number, name in enumerate(names):
            db.execute(
                "INSERT INTO card (card_id, oracle_id, oracle_name, color_identity, mana_cost, "
                "mana_value, type_line, oracle_text, is_basic_land, commander_legal, "
                "legality_verified_at, identity_evidence, source_id) "
                "VALUES (?, ?, ?, '', '{1}', 1, 'Card', '', 0, 1, '2026-11-10', 'scryfall', ?)",
                (f"c-{number}", f"oid-{number}", name, src),
            )
    for deck_id, cards in (("both", ["c-0", "c-1"]), ("ring", ["c-1", "c-2"])):
        decks.create_revision(
            store,
            deck_id=deck_id,
            name=deck_id,
            cards=[decks.RevisionCard(card) for card in cards],
        )
    return store


@pytest.mark.parametrize(
    ("wanted", "found"),
    [
        (["Teferi, Time Raveler"], ["both"]),
        (["Sol Ring,Arcane Signet"], ["ring"]),
        (["Sol Ring, Teferi, Time Raveler"], []),
        (["Sol Ring,No Such Card"], []),
    ],
    ids=["comma-name", "old-list", "ambiguous-list", "unknown-part"],
)
def test_card_filter_splits_only_an_unambiguous_old_list(
    store: StudioStore, wanted: list[str], found: list[str]
) -> None:
    answer = similar_decks.browse_decks(store, origin="saved", must_contain=wanted)
    shown = answer["decks"]
    assert isinstance(shown, list)
    assert [deck["name"] for deck in shown] == found


@pytest.mark.parametrize(
    ("excluded", "left"),
    [("Arcane Signet,Sol Ring", 0), ("Teferi, Time Raveler", 1)],
    ids=["old-list", "comma-name"],
)
def test_excluded_cards_read_an_old_list_too(store: StudioStore, excluded: str, left: int) -> None:
    answer = similar_decks.browse_decks(store, origin="saved", must_not_contain=[excluded])
    assert answer["total_decks"] == left


def test_a_filter_name_that_is_no_known_card_is_reported(store: StudioStore) -> None:
    answer = similar_decks.browse_decks(
        store, origin="saved", must_contain=["Sol Ring"], must_not_contain=["Sol Ring,No Such Card"]
    )
    filters = answer["filters"]
    assert isinstance(filters, dict)
    assert filters["unknown_cards"] == ["Sol Ring,No Such Card"]
