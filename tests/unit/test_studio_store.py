"""Studio data contract: store location, deck revisions, checks, schema upgrades.

All data here is synthetic. Real collection and deck data never enter the repository.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from commander_lab.engine.rules.project import load_rules_deck_snapshot
from commander_lab.studio import (
    DataClass,
    RevisionCard,
    StudioStore,
    create_revision,
    importers,
    lab_snapshot,
    studio_data_dir,
    validate_revision,
)
from commander_lab.studio.decks import deck_hash
from commander_lab.studio.store import SCHEMA_VERSION, STUDIO_DATA_ENV
from tests.unit.studio_decks import add_collection


@pytest.fixture
def store() -> StudioStore:
    opened = StudioStore.in_memory()
    add_collection(opened)
    return opened


def _legal_deck(store: StudioStore) -> list[RevisionCard]:
    cards = [RevisionCard("card:project:0001", 1, "commander")]
    cards += [RevisionCard(f"card:project:{100 + i:04d}") for i in range(70)]
    cards.append(RevisionCard("card:project:0002", 29))
    return cards


def _codes(store: StudioStore, revision_id: str, **options: bool) -> set[str]:
    return {issue.code for issue in validate_revision(store, revision_id, **options)}


def test_store_has_no_default_location_and_refuses_the_repository(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv(STUDIO_DATA_ENV, raising=False)
    monkeypatch.delenv("COMMANDER_LAB_OWNER_DATA", raising=False)
    with pytest.raises(RuntimeError, match="no default location"):
        studio_data_dir()
    repository = Path(__file__).resolve().parents[2]
    monkeypatch.setenv(STUDIO_DATA_ENV, str(repository / "data" / "studio"))
    with pytest.raises(RuntimeError, match="outside the repository"):
        studio_data_dir()
    with pytest.raises(RuntimeError, match="outside the repository"):
        StudioStore.open(repository / "data" / "studio")
    monkeypatch.setenv(STUDIO_DATA_ENV, str(tmp_path / "studio"))
    assert studio_data_dir() == (tmp_path / "studio").resolve()
    monkeypatch.delenv(STUDIO_DATA_ENV)
    monkeypatch.setenv("COMMANDER_LAB_OWNER_DATA", str(tmp_path / "owner"))
    assert studio_data_dir() == (tmp_path / "owner" / "studio").resolve()


def test_store_persists_and_rejects_a_foreign_schema(tmp_path: Path) -> None:
    first = StudioStore.open(tmp_path)
    first.register_source(data_class=DataClass.ORIGINAL_SOURCE, title="a", sha256="ab" * 32)
    first.connection.commit()
    first.close()
    second = StudioStore.open(tmp_path)
    assert second.count("source") == 1
    second.connection.execute("UPDATE meta SET value = '999' WHERE key = 'schema_version'")
    second.connection.commit()
    second.close()
    with pytest.raises(RuntimeError, match="schema 999"):
        StudioStore.open(tmp_path)
    with pytest.raises(ValueError):
        StudioStore.in_memory().count("sqlite_master")


def test_revision_is_content_addressed_and_idempotent(store: StudioStore) -> None:
    cards = _legal_deck(store)
    first = create_revision(store, deck_id="test", name="Test deck", cards=cards)
    again = create_revision(store, deck_id="test", name="Test deck", cards=list(reversed(cards)))
    assert first == again == f"test@{deck_hash(cards)[:16]}"
    assert store.count("deck_revision") == 1
    changed = [
        *cards[:-1],
        RevisionCard("card:project:0002", 28),
        RevisionCard("card:project:0007"),
    ]
    second = create_revision(
        store, deck_id="test", name="Test deck", cards=changed, parent_revision_id=first,
        branch="rats",
    )  # fmt: skip
    assert second != first
    branches = dict(
        store.connection.execute(
            "SELECT branch, revision_id FROM deck_branch WHERE deck_id = 'test'"
        )
    )
    assert branches == {"main": first, "rats": second}
    with pytest.raises(ValueError):
        create_revision(
            store, deck_id="test", name="Test deck", cards=[RevisionCard("card:project:9999")]
        )


def test_a_legal_revision_has_no_findings(store: StudioStore) -> None:
    revision = create_revision(store, deck_id="test", name="Test deck", cards=_legal_deck(store))
    assert validate_revision(store, revision) == []


@pytest.mark.parametrize(
    ("replacement", "expected"),
    [
        (RevisionCard("card:project:0003"), {"color_identity"}),
        (RevisionCard("card:project:0004"), {"not_legal"}),
        (RevisionCard("card:project:0005"), {"legality_unknown"}),
        (RevisionCard("card:project:0006"), {"not_available"}),
        (RevisionCard("card:project:0100"), {"singleton", "not_available"}),
        (RevisionCard("card:project:0007", 2), {"deck_size"}),
        (None, {"deck_size"}),
    ],
)
def test_validation_codes(
    store: StudioStore, replacement: RevisionCard | None, expected: set[str]
) -> None:
    cards = _legal_deck(store)
    cards[-1] = RevisionCard("card:project:0002", 28)
    if replacement is not None:
        cards.append(replacement)
    revision = create_revision(store, deck_id="test", name="Test deck", cards=cards)
    assert _codes(store, revision) == expected


def test_validation_of_commanders_and_ownership(store: StudioStore) -> None:
    cards = _legal_deck(store)
    no_commander = create_revision(
        store, deck_id="a", name="a", cards=[*cards[1:], RevisionCard("card:project:0007")]
    )
    assert "commander_count" in _codes(store, no_commander)
    plain = [RevisionCard("card:project:0100", 1, "commander"), *cards[2:], cards[1]]
    plain[-1] = RevisionCard("card:project:0001")
    odd_commander = create_revision(store, deck_id="b", name="b", cards=plain)
    assert "commander_type" in _codes(store, odd_commander)
    store.connection.execute("DELETE FROM inventory WHERE card_id = 'card:project:0101'")
    revision = create_revision(store, deck_id="c", name="c", cards=cards)
    assert _codes(store, revision) == {"not_owned"}
    assert _codes(store, revision, owned_only=False) == set()


def test_snapshot_of_an_unknown_or_orphan_revision_is_a_key_error(store: StudioStore) -> None:
    """Audit 2026-12-04: card rows whose revision row is gone raised a TypeError (a 500 on the
    export route); like an unknown id it is a KeyError (404)."""
    with pytest.raises(KeyError):
        lab_snapshot(store, "rev-unknown")
    revision = create_revision(store, deck_id="orph", name="Orphan", cards=_legal_deck(store))
    store.connection.execute("PRAGMA foreign_keys=OFF")
    store.connection.execute("DELETE FROM deck_revision WHERE revision_id = ?", (revision,))
    store.connection.commit()
    with pytest.raises(KeyError):
        lab_snapshot(store, revision)


def test_snapshot_is_readable_by_the_lab_loader(store: StudioStore, tmp_path: Path) -> None:
    revision = create_revision(store, deck_id="test", name="Test deck", cards=_legal_deck(store))
    snapshot = lab_snapshot(store, revision)
    assert snapshot["studio_revision_id"] == revision
    assert snapshot["commander"]["commanders"] == ["Test Commander"]
    assert sum(card["quantity"] for card in snapshot["cards"]) == 100
    path = tmp_path / "deck.json"
    path.write_text(json.dumps(snapshot), encoding="utf-8")
    loaded = load_rules_deck_snapshot(path)
    assert loaded.deck_id == "test"


_IMPORT_INDEX_QUERIES = {
    "corpus_cohort_deck": "DELETE FROM corpus_cohort WHERE deck_id = ?",
    "observation_source": "DELETE FROM observation WHERE source_id = ?",
}


def _plan(connection: sqlite3.Connection, sql: str) -> str:
    return " | ".join(
        str(row[3]) for row in connection.execute(f"EXPLAIN QUERY PLAN {sql}", ("x",))
    )


def _import_index_names(connection: sqlite3.Connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'index' AND name IN (?, ?)",
            tuple(_IMPORT_INDEX_QUERIES),
        )
    }


def test_import_delete_queries_search_by_index_on_every_open(tmp_path: Path) -> None:
    folder = tmp_path / "studio"
    first = StudioStore.open(folder)
    for index, sql in _IMPORT_INDEX_QUERIES.items():
        plan = _plan(first.connection, sql)
        assert f"SEARCH {sql.split()[2]} USING" in plan and f"INDEX {index}" in plan
    # an existing store without the indexes (as every store of schema 21 before this change)
    first.connection.execute("DROP INDEX corpus_cohort_deck")
    first.connection.execute("DROP INDEX observation_source")
    first.connection.commit()
    first.close()
    bare = sqlite3.connect(folder / "studio.sqlite3")  # a fresh connection: no cached plans
    assert _import_index_names(bare) == set()
    for sql in _IMPORT_INDEX_QUERIES.values():
        assert f"SCAN {sql.split()[2]}" in _plan(bare, sql)
    bare.close()
    reopened = StudioStore.open(folder)  # opening alone runs the schema text again
    assert _import_index_names(reopened.connection) == set(_IMPORT_INDEX_QUERIES)
    for index, sql in _IMPORT_INDEX_QUERIES.items():
        assert f"SEARCH {sql.split()[2]} USING" in (plan := _plan(reopened.connection, sql))
        assert f"INDEX {index}" in plan
    version = reopened.connection.execute(
        "SELECT value FROM meta WHERE key = 'schema_version'"
    ).fetchone()[0]
    # Schema 22a: the version moves 21 -> 22 (Owner decision 2026-11-28, #1703/#1856)
    assert version == str(SCHEMA_VERSION) == "22"
    reopened.close()


def test_schema_17_rebuild_of_corpus_cohort_keeps_the_deck_index(tmp_path: Path) -> None:
    folder = tmp_path / "studio"
    folder.mkdir()
    raw = sqlite3.connect(folder / "studio.sqlite3")
    raw.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    raw.execute("INSERT INTO meta(key, value) VALUES ('schema_version', '16')")
    raw.execute(
        "CREATE TABLE corpus_cohort (cohort TEXT NOT NULL, deck_id TEXT NOT NULL, "
        "PRIMARY KEY (cohort, deck_id))"
    )
    raw.execute("INSERT INTO corpus_cohort VALUES ('commander:x', 'deck:1')")
    raw.commit()
    raw.close()
    store = StudioStore.open(folder)
    ddl = store.connection.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'corpus_cohort'"
    ).fetchone()[0]
    assert "WITHOUT ROWID" in ddl  # the rebuild ran
    assert _import_index_names(store.connection) == set(_IMPORT_INDEX_QUERIES)
    assert store.count("corpus_cohort") == 1
    store.close()


def test_lab_deck_and_simulation_report_import(store: StudioStore, tmp_path: Path) -> None:
    revision = create_revision(store, deck_id="test", name="Test deck", cards=_legal_deck(store))
    snap_path = tmp_path / "chulane_current.json"
    snap_path.write_text(json.dumps(lab_snapshot(store, revision)), encoding="utf-8")
    imported = importers.import_lab_deck_snapshot(
        store, snap_path, deck_id="test", name="Test deck", branch="lab_current"
    )
    assert imported["revision_id"] == revision
    sim_path = tmp_path / "chulane_mixed_seeds1-12.json"
    sim_path.write_text(
        json.dumps(
            {
                "plan": {
                    "deck_id": "custom/chulane",
                    "pod": "mixed",
                    "games_planned": 12,
                    "seeds": [1, 2],
                },
                "summary": {
                    "games_completed": 12,
                    "games_failed": 0,
                    "wins_fractional": 2.0,
                    "win_rate_completed_games": 0.1667,
                    "mean_rounds": 11.75,
                    "hand_residence_turns": {
                        "status": "NOT_MEASURED",
                        "castable_but_uncast": [{"card": "Swarm Rat", "games_rotted": 2}],
                        "per_card_cast_opportunities": [
                            {
                                "card": "Swarm Rat",
                                "games_offered": 6,
                                "games_cast_after_offer": 4,
                                "offered_castable": 10,
                                "cast": 5,
                                "mean_first_cast_round": 4.5,
                            }
                        ],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    sim_res = importers.import_simulation_report(store, sim_path, engine_pin="dd51327e3c")
    assert sim_res["games_completed"] == 12
    assert store.count("simulation_run") == 1
    assert store.count("simulation_card") == 1


def test_fresh_store_transactional_schema_keeps_foreign_keys_and_tables(tmp_path: Path) -> None:
    from commander_lab.studio.store import SCHEMA_VERSION

    for opened in (StudioStore.open(tmp_path / "disk"), StudioStore.in_memory()):
        try:
            fk = opened.connection.execute("PRAGMA foreign_keys").fetchone()[0]
            assert fk == 1
            assert not opened.connection.in_transaction
            row = opened.connection.execute(
                "SELECT value FROM meta WHERE key='schema_version'"
            ).fetchone()
            assert int(row["value"]) == SCHEMA_VERSION
            tables = {
                str(r[0])
                for r in opened.connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            assert {
                "meta",
                "source",
                "card",
                "inventory",
                "deck",
                "deck_revision",
                "simulation_run",
                "tam_shortlist_marker_event",
            } <= tables
        finally:
            opened.close()


def test_schema_ddl_failure_rolls_back_and_reopen_needs_no_write_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from commander_lab.studio import store as store_module

    # 1. Reopening an initialized store succeeds even while another connection holds RESERVED.
    db_dir = tmp_path / "concurrent"
    first = StudioStore.open(db_dir)
    writer = sqlite3.connect(db_dir / "studio.sqlite3", timeout=0.05)
    try:
        writer.execute("BEGIN IMMEDIATE")
        reopened = StudioStore.open(db_dir)
        try:
            assert not reopened.connection.in_transaction
        finally:
            reopened.close()
    finally:
        writer.rollback()
        writer.close()
        first.close()

    # 2. A failure mid-way through _SCHEMA rolls back the partial DDL cleanly.
    monkeypatch.setattr(store_module, "_SCHEMA", "CREATE TABLE t_partial (id INT); INVALID SQL;")
    conn = sqlite3.connect(":memory:")
    try:
        with pytest.raises(sqlite3.OperationalError):
            StudioStore._prepare(conn)
        assert not conn.in_transaction
        assert (
            conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='t_partial'"
            ).fetchall()
            == []
        )
    finally:
        conn.close()


def test_schema_12_adds_profile_columns_and_keeps_the_rows_of_an_older_store(
    tmp_path: Path,
) -> None:
    """The Studio no longer reads profiles, but a store that holds some keeps them."""
    folder = tmp_path / "studio"
    folder.mkdir()
    raw = sqlite3.connect(folder / "studio.sqlite3")
    raw.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    raw.execute("INSERT INTO meta(key, value) VALUES ('schema_version', '11')")
    raw.execute(
        "CREATE TABLE universe_profile (profile_id TEXT PRIMARY KEY, "
        "name TEXT NOT NULL UNIQUE, spec TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    raw.execute("INSERT INTO universe_profile VALUES ('universe:alt', 'alt', '{}', 'then')")
    raw.commit()
    raw.close()
    store = StudioStore.open(folder)
    version = store.connection.execute(
        "SELECT value FROM meta WHERE key = 'schema_version'"
    ).fetchone()[0]
    assert version == str(SCHEMA_VERSION)
    row = store.connection.execute(
        "SELECT profile_id, name, created_at, version, updated_at FROM universe_profile"
    ).fetchone()
    assert tuple(row) == ("universe:alt", "alt", "then", 1, None)
    store.close()
