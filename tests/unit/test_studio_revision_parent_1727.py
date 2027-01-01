"""#1727: optimistic concurrency for storing a deck revision (``expected_parent``).

A writer that names the head it last saw (``None`` for a new branch) gets ``StaleParent`` when the
head moved, and nothing is written: no revision, no branch pointer, no deck row. All data here is
synthetic.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from commander_lab.studio import (
    RevisionCard,
    StudioStore,
    create_revision,
    decks,
    importers,
)
from commander_lab.studio.decks import (
    STALE_PARENT_MESSAGE,
    StaleParent,
    deck_hash,
    lab_snapshot,
)
from tests.unit.studio_decks import _deck, _fill


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        create_revision(store, deck_id="mein-deck", name="Mein Deck", cards=_deck()[:1])
    finally:
        store.close()
    return tmp_path / "studio"


def _rev_id(deck_id: str, cards: list[RevisionCard]) -> str:
    return f"{deck_id}@{deck_hash(decks._merge(cards))[:16]}"


def _state(folder: Path, deck_id: str = "mein-deck") -> dict[str, object]:
    """Everything a refused save must leave as it was."""
    store = StudioStore.open(folder)
    try:
        db = store.connection
        return {
            "branches": sorted(
                tuple(row)
                for row in db.execute(
                    "SELECT branch, revision_id FROM deck_branch WHERE deck_id = ?", (deck_id,)
                )
            ),
            "revisions": sorted(
                str(row[0])
                for row in db.execute(
                    "SELECT revision_id FROM deck_revision WHERE deck_id = ?", (deck_id,)
                )
            ),
            "revision_cards": db.execute("SELECT COUNT(*) FROM deck_revision_card").fetchone()[0],
            "drafts": sorted(
                tuple(row)
                for row in db.execute(
                    "SELECT branch, cards, base_revision_id, updated_at FROM deck_draft "
                    "WHERE deck_id = ?",
                    (deck_id,),
                )
            ),
            "decks": sorted(tuple(row) for row in db.execute("SELECT deck_id, name FROM deck")),
        }
    finally:
        store.close()


def _head(folder: Path, branch: str = "main", deck_id: str = "mein-deck") -> str | None:
    store = StudioStore.open(folder)
    try:
        return decks.branch_head(store.connection, deck_id, branch)
    finally:
        store.close()


def test_check_and_write_share_one_write_lock(
    folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Right after the head is read, a second connection tries to move the branch. It must be
    blocked; otherwise the save would overwrite that move unseen (lost update)."""
    store = StudioStore.open(folder)
    head0 = decks.branch_head(store.connection, "mein-deck", "main")
    other = create_revision(store, deck_id="mein-deck", name="x", cards=_deck()[:3], branch="x")
    store.close()
    store = StudioStore.open(folder)
    real_head = decks.branch_head
    intruder: dict[str, object] = {}

    def head_then_intrude(db: sqlite3.Connection, deck_id: str, branch: str) -> str | None:
        head = real_head(db, deck_id, branch)
        conn = sqlite3.connect(str(store.path), timeout=0)
        try:
            conn.execute(
                "UPDATE deck_branch SET revision_id = ? WHERE deck_id = ? AND branch = 'main'",
                (other, deck_id),
            )
            conn.commit()
            intruder["moved"] = True
        except sqlite3.OperationalError as error:
            conn.rollback()
            intruder["blocked"] = str(error)
        finally:
            conn.close()
        return head

    monkeypatch.setattr(decks, "branch_head", head_then_intrude)
    try:
        revision = create_revision(
            store, deck_id="mein-deck", name="x", cards=_deck(), expected_parent=head0
        )
    finally:
        store.close()
    monkeypatch.setattr(decks, "branch_head", real_head)
    assert "moved" not in intruder
    assert "locked" in str(intruder.get("blocked"))
    assert _head(folder) == revision


def test_must_be_new_refuses_an_existing_deck_and_writes_nothing(folder: Path) -> None:
    before = _state(folder)
    store = StudioStore.open(folder)
    try:
        with pytest.raises(StaleParent):
            create_revision(
                store, deck_id="mein-deck", name="Anderer Name", cards=_deck(), expected_parent=None
            )
        with pytest.raises(StaleParent):
            create_revision(
                store,
                deck_id="neues-deck",
                name="Neu",
                cards=_deck(),
                expected_parent="neues-deck@ffffffffffffffff",
            )
        # the write lock is given back at once, not only when the connection closes
        assert not store.connection.in_transaction
    finally:
        store.close()
    assert _state(folder) == before  # no deck row for "neues-deck", the name unchanged


def test_cli_import_into_an_existing_branch_still_moves_it(folder: Path, tmp_path: Path) -> None:
    """The importers are Owner CLI commands that set a branch on purpose; they keep moving it
    unchecked (decision #1727; the missing parent link is a follow-up)."""
    store = StudioStore.open(folder)
    try:
        revision = create_revision(store, deck_id="mein-deck", name="Mein Deck", cards=_deck())
        snapshot = tmp_path / "snap.json"
        snapshot.write_text(json.dumps(lab_snapshot(store, revision)), encoding="utf-8")
        create_revision(store, deck_id="mein-deck", name="Mein Deck", cards=_deck()[:4])
        imported = importers.import_lab_deck_snapshot(
            store, snapshot, deck_id="mein-deck", name="Mein Deck", branch="main"
        )
    finally:
        store.close()
    assert imported["revision_id"] == revision
    assert _head(folder) == revision


def test_a_failing_commit_is_rolled_back_and_not_committed_later(folder: Path) -> None:
    """A reader holds SHARED (rollback journal) past the busy timeout: the COMMIT fails. The
    transaction must be rolled back, so a later ``with db`` on the same store writes nothing."""
    before = _state(folder)
    store = StudioStore.open(folder)
    reader = sqlite3.connect(str(store.path), isolation_level=None)
    try:
        store.connection.execute("PRAGMA busy_timeout = 100")
        reader.execute("BEGIN")
        reader.execute("SELECT * FROM deck_branch").fetchall()
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            create_revision(
                store, deck_id="mein-deck", name="x", cards=_deck(), expected_parent=_head(folder)
            )
        assert not store.connection.in_transaction
        reader.execute("ROLLBACK")
        with store.connection as db:  # a later write on this store commits only itself
            db.execute("DELETE FROM deck_draft")
    finally:
        reader.close()
        store.close()
    assert _state(folder) == before


def test_a_failure_in_the_middle_of_the_writes_leaves_nothing(folder: Path) -> None:
    before = _state(folder)
    store = StudioStore.open(folder)
    store.connection.execute(
        "CREATE TEMP TRIGGER fail_1727 BEFORE INSERT ON deck_branch "
        "BEGIN SELECT RAISE(ABORT, 'fail_1727'); END"
    )
    try:
        with pytest.raises(sqlite3.IntegrityError):
            create_revision(
                store, deck_id="mein-deck", name="x", cards=_deck(), expected_parent=_head(folder)
            )
        assert not store.connection.in_transaction
    finally:
        store.close()
    assert _state(folder) == before  # no revision, no cards, the branch unmoved


def _save(folder: Path, cards: list[RevisionCard], parent: str | None, branch: str = "main") -> str:
    store = StudioStore.open(folder)
    try:
        return create_revision(
            store,
            deck_id="mein-deck",
            name="Mein Deck",
            cards=cards,
            branch=branch,
            expected_parent=parent,
        )
    finally:
        store.close()


def test_of_two_writers_on_the_same_head_the_second_is_refused(folder: Path) -> None:
    head0 = _head(folder)
    first = _save(folder, _deck(), head0)
    before = _state(folder)
    with pytest.raises(StaleParent, match=STALE_PARENT_MESSAGE.split(".")[0]):
        _save(folder, _deck()[:9], head0)
    assert _state(folder) == before
    assert _head(folder) == first


def test_repeating_a_save_whose_state_the_branch_already_holds_succeeds(folder: Path) -> None:
    """Going back to an earlier list, or a new branch with a list stored before, and then
    repeating the request, is the same save."""
    rev_x = _save(folder, _deck(), _head(folder))
    rev_y = _save(folder, _deck()[:9], rev_x)
    for _ in range(2):
        assert _save(folder, _deck(), rev_y) == rev_x
        assert _save(folder, _deck()[:9], None, branch="v2") == rev_y
    assert (_head(folder), _head(folder, "v2")) == (rev_x, rev_y)


def test_an_unknown_parent_revision_is_an_error_and_writes_nothing(folder: Path) -> None:
    before = _state(folder)
    store = StudioStore.open(folder)
    try:
        with pytest.raises(ValueError, match="unknown parent revision"):
            create_revision(
                store,
                deck_id="mein-deck",
                name="x",
                cards=_deck(),
                expected_parent=_head(folder),
                parent_revision_id="mein-deck@9999999999999999",
            )
    finally:
        store.close()
    assert _state(folder) == before


def test_a_draft_of_an_older_studio_is_never_touched(folder: Path) -> None:
    store = StudioStore.open(folder)
    with store.connection as db:
        db.execute(
            "INSERT INTO deck_draft(deck_id, branch, cards, base_revision_id, updated_at) "
            "VALUES ('mein-deck', 'main', '[]', NULL, 'then')"
        )
    store.close()
    drafts = _state(folder)["drafts"]
    _save(folder, _deck(), _head(folder))
    assert _state(folder)["drafts"] == drafts != []


def test_a_writer_waiting_for_the_lock_reads_the_new_head_and_is_refused(folder: Path) -> None:
    head0 = _head(folder)
    assert head0 is not None
    other = _save(folder, _deck()[:3], None, branch="x")
    holder = sqlite3.connect(str(StudioStore.open(folder).path), isolation_level=None)
    answer: list[object] = []

    def write() -> None:
        try:
            answer.append(_save(folder, _deck(), head0))
        except StaleParent as error:
            answer.append(error)

    writer = threading.Thread(target=write)
    try:
        holder.execute("BEGIN IMMEDIATE")
        holder.execute(
            "UPDATE deck_branch SET revision_id = ? WHERE deck_id = 'mein-deck' AND branch = 'main'",
            (other,),
        )
        writer.start()
        time.sleep(0.3)
        assert not answer, "the writer waits for the lock"
        holder.execute("COMMIT")
        writer.join(10)
    finally:
        holder.close()
    assert len(answer) == 1 and isinstance(answer[0], StaleParent)
    assert _head(folder) == other
