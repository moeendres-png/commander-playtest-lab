"""Deck builder defects found by the BUILD review (#2548)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import deck_diff, swap
from commander_lab.studio.decks import RevisionCard, copy_limit, list_rows, validate_rows
from commander_lab.studio.store import StudioStore
from commander_lab.studio.web import create_app
from tests.unit.test_studio_builder import _fill
from tests.unit.test_studio_draft_card import FILLER_OUT, _saved
from tests.unit.test_studio_swap import _seed_swap_store


@pytest.fixture
def studio(tmp_path: Path) -> StudioStore:
    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    return store


@pytest.mark.parametrize(
    ("basic", "text", "limit"),
    [
        (0, "Flying", 1),
        (1, "", None),
        (0, "A deck can have any number of cards named Rat Colony.", None),
        (0, "A deck can have up to nine cards named Nazgûl.", 9),
        (0, "A deck can have up to seven cards named Seven Dwarves.", 7),
    ],
)
def test_copy_limit_reads_the_card_text(basic: int, text: str, limit: int | None) -> None:
    assert copy_limit(basic, text) == limit


def _singleton(store: StudioStore, *cards: RevisionCard) -> list[str]:
    issues = validate_rows(list_rows(store, cards), owned_only=False)
    return [issue.message for issue in issues if issue.code == "singleton"]


def test_an_up_to_n_card_is_counted_against_its_own_number(studio: StudioStore) -> None:
    assert _singleton(studio, RevisionCard(FILLER_OUT, 2))
    text = "A deck can have up to nine cards named Filler 69."
    studio.connection.execute(
        "UPDATE card SET oracle_text = ? WHERE card_id = ?", (text, FILLER_OUT)
    )
    studio.connection.execute(
        "UPDATE scryfall_card SET oracle_text = ? WHERE name = 'Filler 69'", (text,)
    )
    studio.connection.commit()
    assert not _singleton(studio, RevisionCard(FILLER_OUT, 9))
    assert _singleton(studio, RevisionCard(FILLER_OUT, 10))


def test_one_card_under_its_purchase_id_and_its_collection_id_is_two_copies(
    studio: StudioStore,
) -> None:
    row = studio.connection.execute(
        "SELECT c.card_id, c.oracle_id FROM card c JOIN scryfall_card s "
        "ON s.oracle_id = c.oracle_id AND s.name = c.oracle_name WHERE c.is_basic_land = 0"
    ).fetchone()
    assert row is not None
    both = [RevisionCard(row["card_id"]), RevisionCard(f"scryfall:{row['oracle_id']}")]
    assert not _singleton(studio, both[0])
    assert len(_singleton(studio, *both)) == 1


def test_a_purchase_that_joined_the_collection_is_no_change(studio: StudioStore) -> None:
    row = studio.connection.execute(
        "SELECT c.card_id, c.oracle_id FROM card c JOIN inventory i USING (card_id) "
        "JOIN scryfall_card s ON s.oracle_id = c.oracle_id WHERE c.is_basic_land = 0"
    ).fetchone()
    result = deck_diff.diff_impact(
        studio, [RevisionCard(f"scryfall:{row['oracle_id']}")], [RevisionCard(row["card_id"])]
    )
    assert (result["added"], result["removed"], result["changed"]) == ([], [], [])


def test_a_card_outside_the_collection_is_a_cut_candidate(tmp_path: Path) -> None:
    store = _seed_swap_store(tmp_path)
    deck = ["rem-low", "rem-mid"]

    def candidates(mode: str) -> list[str]:
        found = swap.swap_candidates(
            store,
            commander="Test Commander",
            deck_card_ids=deck,
            card_id="rem-high",
            mode=mode,
            cohort="all",
        )["candidates"]
        return [str(row["card_id"]) for row in found]

    assert candidates("cut") == ["rem-low", "rem-mid"]
    with store.connection as db:
        db.execute("DELETE FROM inventory WHERE card_id IN ('rem-low', 'rem-unk')")
    assert candidates("cut") == ["rem-low", "rem-mid"]
    assert candidates("replace") == []  # a replacement still needs a free copy


def test_a_revision_answers_with_its_stored_note(studio: StudioStore, tmp_path: Path) -> None:
    revision = _saved(studio)
    studio.connection.execute("UPDATE deck_revision SET note = 'first'")
    studio.connection.commit()
    client = TestClient(create_app(tmp_path / "studio"), base_url="http://127.0.0.1")
    assert client.get(f"/api/revisions/{revision}").json()["note"] == "first"
