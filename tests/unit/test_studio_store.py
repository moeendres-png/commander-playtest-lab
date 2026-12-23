"""Studio data contract: store location, importers, deck revisions, checks, read models.

All data here is synthetic. Real collection and deck data never enter the repository.
"""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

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
from commander_lab.studio.__main__ import main as studio_main
from commander_lab.studio.decks import deck_hash
from commander_lab.studio.queries import corpus_inclusion, legal_pool
from commander_lab.studio.store import SCHEMA_VERSION, STUDIO_DATA_ENV

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import studio_import_guard as guard

IDENTITY_COLUMNS = [
    "card_id", "oracle_id", "oracle_name", "color_identity", "mana_cost", "mana_value",
    "type_line", "oracle_text", "is_basic_land", "commander_legal", "legality_verified_at",
    "identity_evidence_type",
]  # fmt: skip
INVENTORY_COLUMNS = [
    "card_id", "oracle_name", "observed_quantity", "physical_owned_quantity_lower_bound",
    "reserved_for_opponents_quantity", "available_for_own_decks_quantity_lower_bound",
    "quantity_exact", "number_of_lots", "last_verified_at",
]  # fmt: skip


def _card(
    number: int, name: str, colors: str, type_line: str, **extra: object
) -> dict[str, object]:
    row: dict[str, object] = {
        "card_id": f"card:project:{number:04d}",
        "oracle_id": None,
        "oracle_name": name,
        "color_identity": colors,
        "mana_cost": "{1}",
        "mana_value": 1,
        "type_line": type_line,
        "oracle_text": "",
        "is_basic_land": False,
        "commander_legal": True,
        "legality_verified_at": "2026-11-07",
        "identity_evidence_type": "synthetic",
    }
    row.update(extra)
    return row


def _synthetic_cards() -> list[dict[str, object]]:
    cards = [
        _card(1, "Test Commander", "GWU", "Legendary Creature — Human Druid"),
        _card(2, "Forest", "G", "Basic Land — Forest", is_basic_land=True),
        _card(3, "Red Outsider", "R", "Creature — Goblin"),
        _card(4, "Banned Relic", "", "Artifact", commander_legal=False),
        _card(5, "Unverified Charm", "U", "Instant", commander_legal=None),
        _card(6, "Reserved Bear", "G", "Creature — Bear"),
        _card(7, "Swarm Rat", "W", "Creature — Rat",
              oracle_text="A deck can have any number of cards named Swarm Rat."),
    ]  # fmt: skip
    cards += [_card(100 + i, f"Filler {i:02d}", "GWU"[i % 3], "Creature") for i in range(70)]
    return cards


def _workbook(path: Path, cards: list[dict[str, object]]) -> Path:
    workbook = Workbook()
    identity = workbook.active
    assert identity is not None
    identity.title = importers.IDENTITY_SHEET
    identity.append(IDENTITY_COLUMNS)
    for card in cards:
        identity.append([card[column] for column in IDENTITY_COLUMNS])
    inventory = workbook.create_sheet(importers.INVENTORY_SHEET)
    inventory.append(INVENTORY_COLUMNS)
    for card in cards:
        name = card["oracle_name"]
        owned = {"Forest": 40, "Swarm Rat": 30}.get(str(name), 1)
        reserved = 1 if name == "Reserved Bear" else 0
        inventory.append(
            [card["card_id"], name, owned, owned, reserved, owned - reserved, True, 1, "2026-11-07"]
        )
    workbook.save(path)
    return path


@pytest.fixture
def store(tmp_path: Path) -> StudioStore:
    opened = StudioStore.in_memory()
    importers.import_inventory_workbook(
        opened, _workbook(tmp_path / "cards.xlsx", _synthetic_cards())
    )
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


def test_inventory_import_keeps_unknown_legality_unknown(
    store: StudioStore, tmp_path: Path
) -> None:
    assert store.count("card") == 77
    assert store.count("inventory") == 77
    row = store.connection.execute(
        "SELECT commander_legal FROM card WHERE oracle_name = 'Unverified Charm'"
    ).fetchone()
    assert row["commander_legal"] is None
    reserved = store.connection.execute(
        "SELECT reserved, available_lower_bound FROM inventory WHERE card_id = 'card:project:0006'"
    ).fetchone()
    assert (reserved["reserved"], reserved["available_lower_bound"]) == (1, 0)
    # a second import of the same file replaces, it does not duplicate
    importers.import_inventory_workbook(store, tmp_path / "cards.xlsx")
    assert store.count("card") == 77
    assert store.count("source") == 1


def test_inventory_import_rejects_an_empty_quantity(tmp_path: Path) -> None:
    workbook = Workbook()
    identity = workbook.active
    assert identity is not None
    identity.title = importers.IDENTITY_SHEET
    identity.append(IDENTITY_COLUMNS)
    card = _card(1, "Lonely Card", "G", "Creature")
    identity.append([card[column] for column in IDENTITY_COLUMNS])
    inventory = workbook.create_sheet(importers.INVENTORY_SHEET)
    inventory.append(INVENTORY_COLUMNS)
    inventory.append([card["card_id"], "Lonely Card", None, 1, 0, 1, True, 1, None])
    path = tmp_path / "broken.xlsx"
    workbook.save(path)
    with pytest.raises(ValueError, match="observed_quantity is empty"):
        importers.import_inventory_workbook(StudioStore.in_memory(), path)


def test_legal_pool_follows_color_identity_and_legality(store: StudioStore) -> None:
    pool = legal_pool(store, ["Test Commander"])
    names = {row["oracle_name"] for row in pool}
    assert {"Forest", "Reserved Bear", "Swarm Rat", "Filler 00"} <= names
    assert names.isdisjoint({"Red Outsider", "Banned Relic", "Unverified Charm"})
    assert sum(1 for row in pool if row["available"] > 0) == len(pool) - 1
    with pytest.raises(KeyError):
        legal_pool(store, ["No Such Commander"])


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


def test_selection_import_creates_a_revision_and_reports_the_reserve(
    store: StudioStore, tmp_path: Path
) -> None:
    deck = {f"card:project:{100 + i:04d}": {"qty": 1, "status": "test"} for i in range(70)}
    deck["card:project:0002"] = {"qty": 29, "status": "test"}
    status = {card_id: {"status": "test"} for card_id in deck}
    status["card:project:0007"] = {"status": "reserve"}
    path = tmp_path / "selection.json"
    path.write_text(json.dumps({"state": {"deck": deck, "status": status}}), encoding="utf-8")
    result = importers.import_studio_selection(
        store, path, deck_id="test", name="Test deck", commander_names=["Test Commander"]
    )
    assert result["main_entries"] == 71
    assert result["reserve_card_ids"] == ["card:project:0007"]
    assert validate_revision(store, result["revision_id"]) == []
    with pytest.raises(ValueError, match="commander not found"):
        importers.import_studio_selection(
            store, path, deck_id="test", name="Test deck", commander_names=["Nobody"]
        )


def _write_csv(path: Path, rows: list[dict[str, object]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def _register_row(deck_id: str, group: str, duplicate_of: str = "") -> dict[str, object]:
    return {
        "deck_id": deck_id,
        "source_cohort": "SYNTHETIC",
        "original_url": f"https://example.invalid/{deck_id}",
        "source_platform": "example",
        "group": group,
        "date": "",
        "source_archetype_tags": "",
        "fingerprint_scryfall_oracle": f"fp-{duplicate_of or deck_id}",
        "exact_duplicate_of": duplicate_of,
        "current_legality_name_audit": "legal",
    }


def _card_row(deck_id: str, name: str, quantity: int = 1) -> dict[str, object]:
    return {
        "source": "SYNTHETIC",
        "deck_id": deck_id,
        "raw_card_name": name,
        "canonical_name": name,
        "oracle_id": "",
        "quantity": quantity,
        "section": "mainboard",
        "normalization_status": "exact",
    }


def test_corpus_inclusion_counts_distinct_decks_with_a_denominator(
    store: StudioStore, tmp_path: Path
) -> None:
    register = _write_csv(
        tmp_path / "register.csv",
        [
            _register_row("d1", "community"),
            _register_row("d2", "community"),
            _register_row("d3", "turnier_cedh"),
            _register_row("d4", "community", duplicate_of="d1"),
        ],
    )
    cards = _write_csv(
        tmp_path / "cards.csv",
        [
            _card_row("d1", "Forest", 3),
            _card_row("d1", "Forest", 2),
            _card_row("d1", "Swarm Rat"),
            _card_row("d3", "Swarm Rat"),
            _card_row("d4", "Swarm Rat"),
            _card_row("unregistered", "Swarm Rat"),
        ],
    )
    assert importers.import_corpus_register(store, register) == {"decks": 4}
    assert importers.import_corpus_cards(store, cards) == {
        "rows": 4,
        "rows_without_registered_deck": 1,
    }
    merged = store.connection.execute(
        "SELECT quantity FROM corpus_deck_card WHERE deck_id = 'd1' AND card_name = 'Forest'"
    ).fetchone()
    assert merged["quantity"] == 5
    named = ["Test Commander"]
    # without a binding no deck is counted: unknown, not zero percent
    unbound = corpus_inclusion(store, "Swarm Rat", named)
    assert (unbound["hits"], unbound["denominator"], unbound["share"]) == (0, 0, None)
    assert store.bind_unbound("Test Commander") == 4
    assert store.bind_unbound("Other Commander") == 0  # bound rows are never re-labelled
    assert corpus_inclusion(store, "Swarm Rat", ["Other Commander"])["denominator"] == 0
    everything = corpus_inclusion(store, "Swarm Rat", named)
    assert (everything["hits"], everything["denominator"]) == (2, 3)
    assert everything["share"] == pytest.approx(2 / 3)
    community = corpus_inclusion(store, "Swarm Rat", named, play_group="community")
    assert (community["hits"], community["denominator"]) == (1, 2)
    empty = corpus_inclusion(store, "Swarm Rat", named, play_group="no_such_group")
    assert empty["denominator"] == 0
    assert empty["share"] is None


def test_edhrec_import_keeps_denominators_and_marks_missing_lift_unknown(
    store: StudioStore, tmp_path: Path
) -> None:
    def row(theme: str, lift: str, numerator: int, denominator: int) -> dict[str, object]:
        return {
            "card_id": "card:project:0007",
            "oracle_id": "",
            "card_name": "Swarm Rat",
            "theme": theme,
            "inclusion_pct": round(100 * numerator / denominator, 2),
            "lift": lift,
            "num_decks": numerator,
            "potential_decks": denominator,
            "url": f"https://example.invalid/{theme}",
            "category": "creatures",
            "status": "ok",
            "snapshot_utc": "2026-11-09T00:00:00Z",
        }

    table = _write_csv(
        tmp_path / "edhrec.csv", [row("general", "1.5", 50, 1000), row("tiny", "", 3, 12)]
    )
    expected = {"rows": 2, "duplicate_observations_dropped": 0}
    assert importers.import_edhrec_table(store, table) == expected
    assert importers.import_edhrec_table(store, table) == expected
    assert store.count("observation") == 4
    unknown = store.connection.execute(
        "SELECT cohort, metric, value FROM observation WHERE data_class = 'UNKNOWN'"
    ).fetchall()
    assert [tuple(item) for item in unknown] == [("edhrec:tiny", "lift", None)]
    tiny = store.connection.execute(
        "SELECT numerator, denominator, data_class FROM observation "
        "WHERE cohort = 'edhrec:tiny' AND metric = 'inclusion_pct'"
    ).fetchone()
    assert tuple(tiny) == (3, 12, "ORIGINAL_SOURCE")


_EDHREC_ROW = {
    "card_id": "card:project:0007",
    "oracle_id": "",
    "card_name": "Swarm Rat",
    "theme": "general",
    "inclusion_pct": 5.0,
    "lift": "1.5",
    "num_decks": 50,
    "potential_decks": 1000,
    "url": "https://example.invalid/general",
    "category": "creatures",
    "status": "ok",
    "snapshot_utc": "2026-11-09T00:00:00Z",
}


def test_edhrec_import_drops_only_exact_duplicates_of_one_source(
    store: StudioStore, tmp_path: Path
) -> None:
    """Exact duplicate: the same values in every column but ``observation_id``, same source."""
    base = dict(_EDHREC_ROW)
    unknown_lift = {**base, "card_name": "Bird", "lift": ""}  # NULL equals NULL
    near = [  # each differs from ``base`` in exactly one stored column
        {**base, "card_name": "Other"},
        {**base, "theme": "other"},
        {**base, "lift": "1.6"},
        {**base, "num_decks": 51},
        {**base, "potential_decks": 1001},
        {**base, "url": "https://example.invalid/other"},
        {**base, "snapshot_utc": "2026-11-10T00:00:00Z"},
    ]
    rows = [base, dict(base), unknown_lift, dict(unknown_lift), *near]
    table = _write_csv(tmp_path / "edhrec.csv", rows)
    # The rule works on observation rows, not CSV rows: the 2 repeated CSV rows are 4 duplicates
    # (inclusion_pct and lift each); a changed lift, numerator or denominator leaves the other
    # metric's row identical to ``base``, which is 3 more.
    dropped = 7
    expected = {"rows": len(rows), "duplicate_observations_dropped": dropped}
    assert importers.import_edhrec_table(store, table) == expected
    assert store.count("observation") == 2 * len(rows) - dropped
    assert importers.import_edhrec_table(store, table) == expected  # replace, not append
    assert store.count("observation") == 2 * len(rows) - dropped
    groups = store.connection.execute(
        "SELECT COUNT(*) FROM (SELECT 1 FROM observation GROUP BY card_id, card_name, metric, "
        "cohort, value, numerator, denominator, data_class, url, snapshot, source_id "
        "HAVING COUNT(*) > 1)"
    ).fetchone()[0]
    assert groups == 0
    # the same row under another source (another file) is not a duplicate of the first one
    second = _write_csv(tmp_path / "edhrec_2.csv", [base])
    assert importers.import_edhrec_table(store, second) == {
        "rows": 1,
        "duplicate_observations_dropped": 0,
    }
    same = store.connection.execute(
        "SELECT COUNT(*) FROM observation WHERE card_name = 'Swarm Rat' "
        "AND cohort = 'edhrec:general' AND metric = 'inclusion_pct' AND value = 5.0 "
        "AND numerator = 50 AND denominator = 1000 AND snapshot = '2026-11-09T00:00:00Z' "
        "AND url = 'https://example.invalid/general'"
    ).fetchone()[0]
    assert same == 2


def test_duplicate_rule_treats_nan_as_null(store: StudioStore) -> None:
    source_id = store.register_source(
        data_class=DataClass.ORIGINAL_SOURCE, title="n", sha256="cd" * 32
    )

    def row(value: float | None) -> tuple[object, ...]:
        return (
            None,
            "Swarm Rat",
            "edhrec:x",
            "lift",
            value,
            None,
            None,
            "UNKNOWN",
            None,
            None,
            source_id,
        )

    seen: set[tuple[object, ...]] = set()
    with store.connection as db:
        assert importers._insert_observation_once(db, seen, row(float("nan")))
        assert not importers._insert_observation_once(db, seen, row(float("nan")))  # other object
        assert not importers._insert_observation_once(db, seen, row(None))
    assert store.count("observation") == 1
    stored = store.connection.execute("SELECT value FROM observation").fetchone()[0]
    assert stored is None  # SQLite keeps NaN as NULL


def test_edhrec_delta_import_drops_exact_duplicates(store: StudioStore, tmp_path: Path) -> None:
    line = json.dumps(
        {
            "data_kind": "EDHREC_CARDRECS_BRACKET2_CORE",
            "oracle_name": "Swarm Rat",
            "decks_with_card_reported": 187,
            "inclusion_pct_reported": 33.0,
            "lift_reported": 0.78,
            "eligible_decks_per_card": None,
            "original_url": "https://example.invalid/core",
            "source_index_crawled_date": "2026-11-09",
        }
    )
    changed = line.replace("0.78", "0.79")
    delta = tmp_path / "10_EDHREC_STATISTICS_DELTA_001.jsonl"
    delta.write_text("\n".join([line, line, changed]) + "\n", encoding="utf-8")
    result = importers.import_edhrec_delta_jsonl(store, delta)
    # per row: inclusion_pct and lift (no synergy). The second ``line`` repeats both; ``changed``
    # has another lift but the same inclusion_pct row.
    assert result == {"files": 1, "rows": 3, "duplicate_observations_dropped": 3}
    assert store.count("observation") == 3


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


def test_command_line_round_trip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    workbook = _workbook(tmp_path / "cards.xlsx", _synthetic_cards())
    data = str(tmp_path / "studio")
    assert studio_main(["--data", data, "import-inventory", str(workbook)]) == 0
    assert studio_main(["--data", data, "pool", "--commander", "Test Commander"]) == 0
    assert studio_main(["--data", data, "status"]) == 0
    output = capsys.readouterr().out
    assert '"cards": 77' in output
    assert '"legal": 74' in output
    assert '"inventory": 77' in output


def test_hub_corpus_import_excludes_bracket_one_and_isolates_neutral_boards(
    store: StudioStore, tmp_path: Path
) -> None:
    hub = tmp_path / "hub"
    hub.mkdir()
    _write_csv(
        hub / "01_DECK_CATALOG_994_SOURCES.csv",
        [
            {
                "deck_id": "d1",
                "cohort": "C087_BASELINE_2026_11_10",
                "source": "TEST",
                "platform": "archidekt",
                "title": "D1",
                "original_url": "https://example.invalid/d1",
                "mainboard_quantity": "99",
                "mainboard_name_rows": "2",
                "commander": "Test Commander",
                "content_fingerprint_sha256": "fp-1",
                "oracle_unresolved_count": "0",
                "is_new_vs_baseline": "false",
                "original_archetype_tag": "NOT_LISTED",
                "unique_deck_representative": "true",
                "identical_content_source_count": "2",
                "source_archetype_tag_status": "NOT_LISTED",
                "original_content_fingerprint_sha256": "fp-1",
                "source_revision_status": "FROZEN_BASELINE",
                "bracket_user_set": "",
                "bracket_import_policy": "",
                "source_key": "k1",
                "source_document_sha256": "s1",
            },
            {
                "deck_id": "d1_dup",
                "cohort": "2026_11_10_USER_BATCHES",
                "source": "TEST",
                "platform": "archidekt",
                "title": "D1 Dup",
                "original_url": "https://example.invalid/d1_dup",
                "mainboard_quantity": "99",
                "mainboard_name_rows": "2",
                "commander": "Test Commander",
                "content_fingerprint_sha256": "fp-1",
                "oracle_unresolved_count": "0",
                "is_new_vs_baseline": "true",
                "original_archetype_tag": "",
                "unique_deck_representative": "false",
                "identical_content_source_count": "2",
                "source_archetype_tag_status": "NOT_LISTED",
                "original_content_fingerprint_sha256": "fp-1",
                "source_revision_status": "NEW",
                "bracket_user_set": "UNKNOWN",
                "bracket_import_policy": "",
                "source_key": "k2",
                "source_document_sha256": "s2",
            },
            {
                "deck_id": "d_b1",
                "cohort": "NEW_RESEARCH_2026_11_10",
                "source": "TEST",
                "platform": "archidekt",
                "title": "Bracket 1 Excluded",
                "original_url": "https://example.invalid/db1",
                "mainboard_quantity": "99",
                "mainboard_name_rows": "1",
                "commander": "Test Commander",
                "content_fingerprint_sha256": "fp-b1",
                "oracle_unresolved_count": "0",
                "is_new_vs_baseline": "true",
                "original_archetype_tag": "",
                "unique_deck_representative": "true",
                "identical_content_source_count": "1",
                "source_archetype_tag_status": "NOT_LISTED",
                "original_content_fingerprint_sha256": "fp-b1",
                "source_revision_status": "NEW",
                "bracket_user_set": "1",
                "bracket_import_policy": "EXCLUDE",
                "source_key": "k3",
                "source_document_sha256": "s3",
            },
        ],
    )
    _write_csv(
        hub / "02_CARD_DICTIONARY_01.csv",
        [
            {
                "card_code": "C00001",
                "oracle_id": "oracle-forest",
                "canonical_name": "Forest",
                "snapshot_legality": "legal",
                "snapshot_color_identity": "G",
                "snapshot_type_line": "Basic Land — Forest",
                "oracle_id_status": "PROVIDED",
                "source_normalization_status": "RESOLVED_EXACT",
            },
            {
                "card_code": "C00002",
                "oracle_id": "oracle-koma",
                "canonical_name": "Koma, Cosmos Serpent",
                "snapshot_legality": "legal",
                "snapshot_color_identity": "GU",
                "snapshot_type_line": "Legendary Creature — Serpent",
                "oracle_id_status": "PROVIDED",
                "source_normalization_status": "RESOLVED_EXACT",
            },
        ],
    )
    (hub / "03_MAINBOARD_99_COMPACT_01.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "deck_id": "d1",
                        "fingerprint": "fp-1",
                        "cards": [["C00001", 98], ["C00002", 1]],
                    }
                ),
                json.dumps(
                    {
                        "deck_id": "d1_dup",
                        "fingerprint": "fp-1",
                        "cards": [["C00001", 98], ["C00002", 1]],
                    }
                ),
                json.dumps({"deck_id": "d_b1", "fingerprint": "fp-b1", "cards": [["C00001", 99]]}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    _write_csv(
        hub / "06_OTHER_BOARDS_NEUTRAL_01.csv",
        [
            {
                "batch": "B1",
                "source_key": "k1",
                "section": "MAYBEBOARD",
                "name": "Swarm Rat",
                "oracle_id": "oracle-swarm-rat",
                "quantity": "1",
                "status": "CONFIRMED",
            },
            {
                "batch": "B1",
                "source_key": "k1",
                "section": "CUTS",
                "name": "Filler 00",
                "oracle_id": "oracle-filler-00",
                "quantity": "1",
                "status": "CONFIRMED",
            },
        ],
    )
    res = importers.import_hub_corpus(store, hub)
    assert res == {
        "decks": 2,
        "unique_decks": 1,
        "mainboard_rows": 4,
        "koma_decks": 2,
        "neutral_board_rows": 2,
    }
    # Swarm Rat is only in MAYBEBOARD, so its mainboard corpus inclusion is 0
    store.bind_unbound("Test Commander")
    assert corpus_inclusion(store, "Swarm Rat", ["Test Commander"])["hits"] == 0


def test_edhrec_delta_and_cardrecs_preserve_null_denominators_and_synergy(
    store: StudioStore, tmp_path: Path
) -> None:
    cardrecs = _write_csv(
        tmp_path / "cardrecs_alle.csv",
        [
            {
                "karte": "Swarm Rat",
                "karte_norm": "swarm rat",
                "rubrik": "tokens",
                "sektion": "Creatures",
                "inclusion_pct": "25.0",
                "lift": "1.2",
                "synergy": "0.15",
                "decks_with_card": "10",
                "eligible_decks": "40",
                "overall_decks": "40",
                "source_url": "https://example.invalid/tokens",
                "retrieved_at": "2026-11-09T00:00:00Z",
                "snapshot_id": "s1",
                "data_quality": "LIVE_JSON",
                "quelle_datei": "test",
                "nenner_warnung": "",
            }
        ],
    )
    assert importers.import_edhrec_cardrecs_csv(store, cardrecs) == {"rows": 1}
    delta = tmp_path / "10_EDHREC_STATISTICS_DELTA_001.jsonl"
    delta.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "data_kind": "EDHREC_CARDRECS_BRACKET2_CORE",
                        "oracle_name": "Swarm Rat",
                        "decks_with_card_reported": 187,
                        "inclusion_pct_reported": 33.0,
                        "lift_reported": 0.78,
                        "cohort_decks_reported": 563,
                        "eligible_decks_per_card": None,
                        "eligible_decks_status": "NOT_LISTED_IN_WEB_INDEX_TEXT",
                        "original_url": "https://example.invalid/core",
                        "source_index_crawled_date": "2026-11-09",
                    }
                ),
                json.dumps(
                    {
                        "data_kind": "EDHREC_CARDRECS_BRACKET2_CORE_HISTORIC_NN",
                        "oracle_name": "Swarm Rat",
                        "decks_with_card_n_shown": 317,
                        "eligible_decks_N_shown": 634,
                        "inclusion_pct_shown": 50.0,
                        "lift_shown": None,
                        "synergy_pct_shown": 43,
                        "original_url": "https://example.invalid/core-hist",
                        "retrieval_utc": "2026-11-10T00:00:00Z",
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert importers.import_edhrec_delta_jsonl(store, delta) == {
        "files": 1,
        "rows": 2,
        "duplicate_observations_dropped": 0,
    }
    core_idx = store.connection.execute(
        "SELECT numerator, denominator, snapshot FROM observation "
        "WHERE cohort = 'edhrec:core_b2_563_index' AND metric = 'inclusion_pct'"
    ).fetchone()
    # eligible_decks_per_card is None, never coerced to 563
    assert core_idx["numerator"] == 187
    assert core_idx["denominator"] is None
    assert "cohort_decks=563" in str(core_idx["snapshot"])
    syn_row = store.connection.execute(
        "SELECT value FROM observation "
        "WHERE cohort = 'edhrec:core_b2_634_hist' AND metric = 'synergy_pct'"
    ).fetchone()
    assert syn_row["value"] == pytest.approx(43.0)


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
    sim_res = importers.import_simulation_report(store, sim_path, engine_pin="3010ad6d28")
    assert sim_res["games_completed"] == 12
    assert store.count("simulation_run") == 1
    assert store.count("simulation_card") == 1


def test_schema_12_adds_profile_lifecycle_columns_to_an_older_store(tmp_path: Path) -> None:
    import sqlite3

    from commander_lab.studio import universe

    folder = tmp_path / "studio"
    folder.mkdir()
    raw = sqlite3.connect(folder / "studio.sqlite3")
    raw.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    raw.execute("INSERT INTO meta(key, value) VALUES ('schema_version', '11')")
    raw.execute(
        "CREATE TABLE universe_profile (profile_id TEXT PRIMARY KEY, "
        "name TEXT NOT NULL UNIQUE, spec TEXT NOT NULL, created_at TEXT NOT NULL)"
    )
    raw.execute(
        "INSERT INTO universe_profile VALUES ('universe:alt', 'alt', '{}', '2026-01-01T00:00:00Z')"
    )
    raw.commit()
    raw.close()
    store = StudioStore.open(folder)
    version = store.connection.execute(
        "SELECT value FROM meta WHERE key = 'schema_version'"
    ).fetchone()[0]
    # Schema 22a: the version moves 21 -> 22 (Owner decision 2026-11-28, #1703/#1856)
    assert version == "22"  # pinned: a new schema step must change this on purpose
    assert SCHEMA_VERSION == 22
    profile = universe.get_profile(store, "alt")
    assert profile["version"] == 1 and profile["updated_at"] is None
    assert profile["created_at"] == "2026-01-01T00:00:00Z"
    saved = universe.save_profile(store, "alt", {})
    assert saved["version"] == 2 and saved["created_at"] == "2026-01-01T00:00:00Z"
    store.close()


def test_cli_universe_profile_lifecycle(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = tmp_path / "data"
    assert studio_main(["--data", str(data), "save-profile", "cli-profil"]) == 0
    saved = json.loads(capsys.readouterr().out)
    assert saved["version"] == 1
    assert studio_main(["--data", str(data), "delete-profile", "cli-profil"]) == 0
    assert json.loads(capsys.readouterr().out) == {"deleted": "cli-profil"}
    assert studio_main(["--data", str(data), "profiles"]) == 0
    assert json.loads(capsys.readouterr().out) == {"profiles": []}
    with pytest.raises(SystemExit, match="unknown universe profile"):
        studio_main(["--data", str(data), "delete-profile", "cli-profil"])


# ---------------------------------------------------------------------------------------------
# import guard (scripts/studio_import_guard.py), synthetic store in a temporary folder
# ---------------------------------------------------------------------------------------------


def _guard_store(tmp_path: Path) -> Path:
    store = StudioStore.open(tmp_path / "data")
    store.connection.execute(
        "INSERT INTO source VALUES ('s1', 'x', 't', 'h', NULL, NULL, '2026-01-01')"
    )
    for index in range(3):
        store.connection.execute(
            "INSERT INTO card_ruling VALUES ('o1', ?, '2020-01-01', 'w', ?, 's1')",
            (index, f"c{index}"),
        )
    store.connection.execute("INSERT INTO card_ruling_source VALUES ('o1','2020-01-01','c0','s1')")
    for _ in range(2):
        store.connection.execute(
            "INSERT INTO observation (card_name, metric, cohort, data_class, source_id)"
            " VALUES ('Karte', 'm', 'k', 'x', 's1')"
        )
    store.connection.commit()
    path = store.path
    store.close()
    assert path is not None
    return path


def _sql(db: Path, statement: str) -> None:
    connection = sqlite3.connect(db)
    connection.execute(statement)
    connection.commit()
    connection.close()


def test_import_guard_passes_unchanged_and_fails_naming_the_table_after_a_deleted_row(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _guard_store(tmp_path)
    snapshot = tmp_path / "before.json"
    assert guard.main(["before", "--db", str(db), "--out", str(snapshot)]) == 0
    text = snapshot.read_text(encoding="utf-8")
    saved = json.loads(text)
    assert saved["schema_version"] == str(SCHEMA_VERSION)
    assert saved["tables"]["card_ruling"]["rows"] == 3
    assert saved["consistency"]["card_ruling_in_card_ruling_source"] == {"n": 1, "N": 3}
    assert saved["consistency"]["observation_exact_duplicates"] == {"groups": 1, "rows": 2}
    assert saved["consistency"]["corpus_deck_with_stat_row"] == {"n": 0, "N": 0}
    assert "Karte" not in text
    content = db.read_bytes()
    capsys.readouterr()
    assert guard.main(["verify", "--db", str(db), "--before", str(snapshot)]) == 0
    assert "IMPORT GUARD: PASS" in capsys.readouterr().out
    assert db.read_bytes() == content  # the guard only reads
    _sql(db, "DELETE FROM card_ruling WHERE ordinal = 2")
    assert guard.main(["verify", "--db", str(db), "--before", str(snapshot)]) == 1
    out = capsys.readouterr().out
    assert "FAIL: table card_ruling changed but is not in --allow-changed" in out
    assert "IMPORT GUARD: FAIL" in out


def test_import_guard_checks_the_expected_row_delta_and_new_duplicates(tmp_path: Path) -> None:
    db = _guard_store(tmp_path)
    snapshot = tmp_path / "before.json"
    assert guard.main(["before", "--db", str(db), "--out", str(snapshot)]) == 0
    _sql(db, "INSERT INTO card_ruling VALUES ('o1', 9, '2020-01-01', 'w', 'c9', 's1')")
    run = ["verify", "--db", str(db), "--before", str(snapshot), "--expect"]
    assert guard.main([*run, "card_ruling=+1"]) == 0
    assert guard.main([*run, "card_ruling=any"]) == 0
    assert guard.main([*run, "card_ruling=+2"]) == 1
    assert guard.main([*run, "source=0"]) == 1  # card_ruling changed but is not listed
    assert guard.main([*run, "card_ruling=1x"]) == 2
    _sql(
        db,
        "INSERT INTO observation (card_name, metric, cohort, data_class, source_id)"
        " VALUES ('Karte', 'm', 'k', 'x', 's1')",
    )
    assert guard.main([*run, "card_ruling=+1", "observation=+1"]) == 1  # duplicate rows grew
    assert guard.main(["verify", "--db", str(tmp_path / "none"), "--before", str(snapshot)]) == 2


def test_import_guard_zero_delta_also_requires_equal_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db = _guard_store(tmp_path)
    snapshot = tmp_path / "before.json"
    assert guard.main(["before", "--db", str(db), "--out", str(snapshot)]) == 0
    _sql(db, "UPDATE card_ruling SET comment = 'geaendert' WHERE ordinal = 0")  # same row count
    run = ["verify", "--db", str(db), "--before", str(snapshot), "--expect"]
    capsys.readouterr()
    assert guard.main([*run, "card_ruling=0"]) == 1
    assert "content digest differs" in capsys.readouterr().out
    assert guard.main([*run, "card_ruling=any"]) == 0
    assert guard.main([*run, "card_ruling=+0"]) == 1


def test_import_guard_rejects_a_table_named_twice_in_expect(tmp_path: Path) -> None:
    db = _guard_store(tmp_path)
    snapshot = tmp_path / "before.json"
    assert guard.main(["before", "--db", str(db), "--out", str(snapshot)]) == 0
    run = ["verify", "--db", str(db), "--before", str(snapshot), "--expect"]
    assert guard.main([*run, "source=0", "source=any"]) == 2


def test_import_guard_reports_unknown_for_missing_tables_and_a_changed_schema_version(
    tmp_path: Path,
) -> None:
    bare = tmp_path / "bare.sqlite3"
    _sql(bare, "CREATE TABLE x (a INTEGER)")
    unknown = guard.consistency(bare)
    assert set(unknown.values()) == {"unbekannt"}
    db = _guard_store(tmp_path)
    snapshot = tmp_path / "before.json"
    assert guard.main(["before", "--db", str(db), "--out", str(snapshot)]) == 0
    _sql(db, "UPDATE meta SET value = '999' WHERE key = 'schema_version'")
    lines, failures = guard.verify(
        json.loads(snapshot.read_text(encoding="utf-8")), guard.measure(db), {"meta": "0"}
    )
    assert any(item.startswith("schema_version changed") for item in failures)
    assert lines


def test_import_guard_counts_the_prefixed_cohort_and_both_duplicate_definitions(
    tmp_path: Path,
) -> None:
    db = _guard_store(tmp_path)
    _sql(
        db,
        "INSERT INTO corpus_deck VALUES ('d1', 'chulane', 'u', 'p', 'g', NULL, '', 'f', NULL,"
        " '', 's1')",
    )
    _sql(db, "INSERT INTO corpus_cohort VALUES ('commander:chulane', 'd1')")
    _sql(
        db,
        "INSERT INTO observation (card_name, metric, cohort, data_class, source_id)"
        " VALUES ('Karte', 'm', 'k', 'x', 's2')",
    )
    _sql(db, "INSERT INTO source VALUES ('s2', 'x', 't', 'h', NULL, NULL, '2026-01-01')")
    result = guard.consistency(db)
    assert result["corpus_deck_cohort_in_corpus_cohort"] == {"n": 1, "N": 1}
    assert result["observation_exact_duplicates"] == {"groups": 1, "rows": 2}
    assert result["observation_duplicates_ignoring_source_id"] == {"groups": 1, "rows": 3}


# ---------------------------------------------------------------------------------------------
# TAM data import (Refs #1635, #1187): TAM_91, TAM_CHANDRA_381 separated cohorts, EDHREC-78
# ---------------------------------------------------------------------------------------------


def _write_bom_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _make_tam91_fixture(folder: Path) -> tuple[Path, Path, Path]:
    reg = _write_bom_csv(
        folder / "TAM_STUDIO_DECKREGISTER_91_20261110.csv",
        [
            "deck_id",
            "source_cohort",
            "original_url",
            "source_platform",
            "group",
            "date",
            "source_archetype_tags",
            "fingerprint_scryfall_oracle",
            "exact_duplicate_of",
            "current_legality_name_audit",
        ],
        [
            {
                "deck_id": "tam91_01",
                "source_cohort": "tam_91",
                "original_url": "https://example.invalid/tam91_01",
                "source_platform": "moxfield",
                "group": "community",
                "date": "2026-11-01",
                "source_archetype_tags": "superfriends",
                "fingerprint_scryfall_oracle": "fp_tam91_01",
                "exact_duplicate_of": "",
                "current_legality_name_audit": "legal",
            },
            {
                "deck_id": "tam91_02",
                "source_cohort": "tam_91",
                "original_url": "https://example.invalid/tam91_02",
                "source_platform": "archidekt",
                "group": "community",
                "date": "2026-11-02",
                "source_archetype_tags": "enchantress",
                "fingerprint_scryfall_oracle": "fp_tam91_02",
                "exact_duplicate_of": "",
                "current_legality_name_audit": "legal",
            },
        ],
    )
    main_csv = _write_bom_csv(
        folder / "TAM_STUDIO_MAINBOARD_91_20261110.csv",
        [
            "source",
            "deck_id",
            "raw_card_name",
            "canonical_name",
            "oracle_id",
            "quantity",
            "section",
            "normalization_status",
        ],
        [
            {
                "source": "moxfield",
                "deck_id": "tam91_01",
                "raw_card_name": "Sol Ring",
                "canonical_name": "Sol Ring",
                "oracle_id": "ora-sol-ring",
                "quantity": 1,
                "section": "mainboard",
                "normalization_status": "exact",
            },
            {
                "source": "archidekt",
                "deck_id": "tam91_02",
                "raw_card_name": "Arcane Signet",
                "canonical_name": "Arcane Signet",
                "oracle_id": "ora-arcane-signet",
                "quantity": 1,
                "section": "main",
                "normalization_status": "exact",
            },
        ],
    )
    cmd_csv = _write_bom_csv(
        folder / "TAM_STUDIO_COMMANDER_91_20261110.csv",
        [
            "deck_id",
            "commander_name",
            "oracle_id",
            "quantity",
            "source_level",
            "verification_status",
        ],
        [
            {
                "deck_id": "tam91_01",
                "commander_name": "Tam, the Possibility",
                "oracle_id": "ora-tam",
                "quantity": 1,
                "source_level": "register",
                "verification_status": "verified",
            },
            {
                "deck_id": "tam91_02",
                "commander_name": "Tam, the Possibility",
                "oracle_id": "ora-tam",
                "quantity": 1,
                "source_level": "register",
                "verification_status": "verified",
            },
        ],
    )
    return reg, main_csv, cmd_csv


def _make_tam381_fixture(folder: Path) -> tuple[Path, Path, Path, Path]:
    reg = _write_bom_csv(
        folder / "TAM_CHANDRA_381_STUDIO_REVIEW_REGISTER.csv",
        [
            "deck_id",
            "source_cohort",
            "original_url",
            "source_platform",
            "group",
            "date",
            "source_archetype_tags",
            "fingerprint_scryfall_oracle",
            "exact_duplicate_of",
            "current_legality_name_audit",
        ],
        [
            {
                "deck_id": "tam381_b24_new",
                "source_cohort": "tam_381",
                "original_url": "https://example.invalid/tam381_b24_new",
                "source_platform": "moxfield",
                "group": "curated",
                "date": "2026-11-05",
                "source_archetype_tags": "superfriends",
                "fingerprint_scryfall_oracle": "fp_381_1",
                "exact_duplicate_of": "",
                "current_legality_name_audit": "legal",
            },
            {
                "deck_id": "tam381_b24_overlap",
                "source_cohort": "tam_381",
                "original_url": "https://example.invalid/tam381_b24_overlap",
                "source_platform": "moxfield",
                "group": "curated",
                "date": "2026-11-05",
                "source_archetype_tags": "superfriends",
                "fingerprint_scryfall_oracle": "fp_tam91_01",
                "exact_duplicate_of": "",
                "current_legality_name_audit": "legal",
            },
            {
                "deck_id": "tam381_unknown_bracket",
                "source_cohort": "tam_381",
                "original_url": "https://example.invalid/tam381_unknown",
                "source_platform": "archidekt",
                "group": "curated",
                "date": "2026-11-06",
                "source_archetype_tags": "control",
                "fingerprint_scryfall_oracle": "fp_381_3",
                "exact_duplicate_of": "",
                "current_legality_name_audit": "legal",
            },
            {
                "deck_id": "tam381_illegal",
                "source_cohort": "tam_381",
                "original_url": "https://example.invalid/tam381_illegal",
                "source_platform": "moxfield",
                "group": "curated",
                "date": "2026-11-06",
                "source_archetype_tags": "illegal",
                "fingerprint_scryfall_oracle": "fp_381_4",
                "exact_duplicate_of": "",
                "current_legality_name_audit": "not_paper_legal",
            },
        ],
    )
    elig_cols = [
        "deck_id",
        "original_deck_id",
        "bracket_evidence_class",
        "bracket_decision_original",
        "paper_legal_snapshot_2026_11_09",
        "verified_bracket_2_4",
        "candidate_for_future_studio_import",
        "not_autoimport",
        "review_or_cohort",
        "snapshot_captured_utc",
        "source_platform_reported",
        "source_url",
        "source_html_sha256",
        "original_raw_archive_path",
        "legacy91_cardset_overlap",
        "legacy91_deck_id",
        "source_full100_fingerprint",
        "mainboard99_fingerprint_algorithm",
    ]

    def _elig_row(
        deck_id: str,
        *,
        paper_legal: str,
        b24: str,
        overlap: str = "FALSE",
        legacy_id: str = "",
    ) -> dict[str, object]:
        return {
            "deck_id": deck_id,
            "original_deck_id": deck_id,
            "bracket_evidence_class": "VERIFIED" if b24 == "TRUE" else "UNKNOWN",
            "bracket_decision_original": "B3" if b24 == "TRUE" else "UNKNOWN",
            "paper_legal_snapshot_2026_11_09": paper_legal,
            "verified_bracket_2_4": b24,
            "candidate_for_future_studio_import": "TRUE",
            "not_autoimport": "TRUE",
            "review_or_cohort": "review",
            "snapshot_captured_utc": "2026-11-09T12:00:00Z",
            "source_platform_reported": "moxfield",
            "source_url": f"https://example.invalid/{deck_id}",
            "source_html_sha256": "0" * 64,
            "original_raw_archive_path": f"raw/{deck_id}.html",
            "legacy91_cardset_overlap": overlap,
            "legacy91_deck_id": legacy_id,
            "source_full100_fingerprint": f"full_{deck_id}",
            "mainboard99_fingerprint_algorithm": "sha256_v1",
        }

    elig = _write_bom_csv(
        folder / "TAM_CHANDRA_381_STUDIO_REVIEW_ELIGIBILITY.csv",
        elig_cols,
        [
            _elig_row("tam381_b24_new", paper_legal="TRUE", b24="TRUE"),
            _elig_row(
                "tam381_b24_overlap",
                paper_legal="TRUE",
                b24="TRUE",
                overlap="TRUE",
                legacy_id="tam91_01",
            ),
            _elig_row("tam381_unknown_bracket", paper_legal="TRUE", b24="UNKNOWN"),
            _elig_row("tam381_illegal", paper_legal="FALSE", b24="TRUE"),
        ],
    )
    main_csv = _write_bom_csv(
        folder / "TAM_CHANDRA_381_STUDIO_REVIEW_MAINBOARD.csv",
        [
            "source",
            "deck_id",
            "raw_card_name",
            "canonical_name",
            "oracle_id",
            "quantity",
            "section",
            "normalization_status",
        ],
        [
            {
                "source": "moxfield",
                "deck_id": did,
                "raw_card_name": "Sol Ring",
                "canonical_name": "Sol Ring",
                "oracle_id": "ora-sol-ring",
                "quantity": 1,
                "section": "mainboard",
                "normalization_status": "exact",
            }
            for did in (
                "tam381_b24_new",
                "tam381_b24_overlap",
                "tam381_unknown_bracket",
                "tam381_illegal",
            )
        ],
    )
    cmd_csv = _write_bom_csv(
        folder / "TAM_CHANDRA_381_STUDIO_REVIEW_COMMANDERS.csv",
        [
            "deck_id",
            "commander_name",
            "oracle_id",
            "quantity",
            "source_level",
            "verification_status",
        ],
        [
            {
                "deck_id": did,
                "commander_name": "Tam, the Possibility",
                "oracle_id": "ora-tam",
                "quantity": 1,
                "source_level": "review",
                "verification_status": "verified",
            }
            for did in (
                "tam381_b24_new",
                "tam381_b24_overlap",
                "tam381_unknown_bracket",
                "tam381_illegal",
            )
        ],
    )
    return reg, elig, main_csv, cmd_csv


def _make_edhrec78_fixture(folder: Path) -> tuple[Path, Path]:
    sources = _write_bom_csv(
        folder / "EDHREC_78_THEMEN_QUELLEN_UND_NENNER.csv",
        ["view", "n_cardrecs", "deck_denominator", "source_url"],
        [
            {
                "view": "superfriends",
                "n_cardrecs": 2,
                "deck_denominator": 120,
                "source_url": "https://edhrec.com/commanders/tam-the-possibility/planeswalkers",
            },
            {
                "view": "enchantress",
                "n_cardrecs": 1,
                "deck_denominator": 45,
                "source_url": "https://edhrec.com/commanders/tam-the-possibility/enchantments",
            },
        ],
    )
    cardrecs = _write_bom_csv(
        folder / "EDHREC_78_THEMEN_16023_CARDRECS_20261110.csv",
        ["view", "name", "num_decks", "potential_decks", "synergy"],
        [
            {
                "view": "superfriends",
                "name": "Deepglow Skate",
                "num_decks": 90,
                "potential_decks": 120,
                "synergy": "0.42",
            },
            # Exact duplicate row in the same view must be dropped on import.
            {
                "view": "superfriends",
                "name": "Deepglow Skate",
                "num_decks": 90,
                "potential_decks": 120,
                "synergy": "0.42",
            },
            # Missing potential_decks falls back to sources_csv deck_denominator (45).
            {
                "view": "enchantress",
                "name": "Sythis, Harvest's Hand",
                "num_decks": 30,
                "potential_decks": "",
                "synergy": "",
            },
        ],
    )
    return sources, cardrecs


def test_tam_91_and_381_cohorts_strictly_separated_and_isolated_from_chulane(
    tmp_path: Path,
) -> None:
    from commander_lab.studio import tam_import
    from commander_lab.studio.store import sha256_file

    opened = StudioStore.in_memory()
    # Seed an existing Chulane deck to prove commander isolation.
    with opened.importing_for("Chulane, Teller of Tales"), opened.connection as db:
        ch_src = opened.register_source(
            data_class=DataClass.NORMALIZED_SOURCE,
            title="chulane_reg.csv",
            sha256="cc" * 32,
        )
        db.execute(
            "INSERT INTO corpus_deck VALUES "
            "('chulane_01', 'chulane_ref', 'https://example.invalid/c1', 'moxfield', "
            "'community', '2026-11-01', '', 'fp_ch_1', NULL, 'legal', ?)",
            (ch_src,),
        )

    reg91, main91, cmd91 = _make_tam91_fixture(tmp_path / "tam91")
    rep91 = tam_import.import_tam_91(opened, reg91, main91, cmd91)
    assert rep91["cohort"] == tam_import.COHORT_TAM_91
    assert rep91["decks_imported"] == 2
    assert rep91["decks_total"] == 2
    assert rep91["decks_ratio"] == "2/2"
    sources91 = rep91["sources"]
    assert isinstance(sources91, dict)
    assert sources91["register"]["sha256"] == sha256_file(reg91)

    # 'mainboard' section must be normalized to 'main'.
    sections = {
        str(row[0])
        for row in opened.connection.execute(
            "SELECT DISTINCT section FROM corpus_deck_card WHERE deck_id LIKE 'tam91_%'"
        )
    }
    assert sections == {"main", "commander"}

    reg381, elig381, main381, cmd381 = _make_tam381_fixture(tmp_path / "tam381")
    rep381 = tam_import.import_tam_381(opened, reg381, elig381, main381, cmd381)
    assert rep381["decks_total"] == 4
    assert rep381["decks_imported"] == 3
    assert rep381["decks_imported_ratio"] == "3/4"
    assert rep381["rejected_not_paper_legal"] == 1
    assert rep381["rejected_not_paper_legal_ratio"] == "1/4"
    assert rep381["overlaps_with_tam91"] == 1
    assert rep381["overlaps_with_tam91_ratio"] == "1/3"
    cohorts_rep = rep381["cohorts"]
    assert isinstance(cohorts_rep, dict)
    assert cohorts_rep[tam_import.COHORT_TAM_381_B2_4] == {
        "count": 2,
        "denominator": 4,
        "ratio": "2/4",
    }
    assert cohorts_rep[tam_import.COHORT_TAM_381_UNBRACKETED] == {
        "count": 1,
        "denominator": 4,
        "ratio": "1/4",
    }

    # Verify strict cohort separation and no illegal deck imported.
    by_cohort: dict[str, set[str]] = {}
    for cohort, deck_id in opened.connection.execute("SELECT cohort, deck_id FROM corpus_cohort"):
        by_cohort.setdefault(str(cohort), set()).add(str(deck_id))
    assert by_cohort == {
        "tam:active_91": {"tam91_01", "tam91_02"},
        "tam:curated_b2_4": {"tam381_b24_new", "tam381_b24_overlap"},
        "tam:curated_unbracketed": {"tam381_unknown_bracket"},
    }
    assert (
        opened.connection.execute(
            "SELECT COUNT(*) FROM corpus_deck WHERE deck_id = 'tam381_illegal'"
        ).fetchone()[0]
        == 0
    )
    overlap_row = opened.connection.execute(
        "SELECT duplicate_of, cohort FROM corpus_deck WHERE deck_id = 'tam381_b24_overlap'"
    ).fetchone()
    assert (overlap_row["duplicate_of"], overlap_row["cohort"]) == (
        "tam91_01",
        "tam:curated_b2_4",
    )

    # Commander bindings strictly isolated between Chulane and TAM.
    bindings = {
        str(row["key"]): str(row["commander_name"])
        for row in opened.connection.execute(
            "SELECT key, commander_name FROM commander_binding WHERE kind = 'corpus_deck'"
        )
    }
    assert bindings == {
        "chulane_01": "Chulane, Teller of Tales",
        "tam91_01": tam_import.TAM_COMMANDER_NAME,
        "tam91_02": tam_import.TAM_COMMANDER_NAME,
        "tam381_b24_new": tam_import.TAM_COMMANDER_NAME,
        "tam381_b24_overlap": tam_import.TAM_COMMANDER_NAME,
        "tam381_unknown_bracket": tam_import.TAM_COMMANDER_NAME,
    }

    # Idempotency: re-importing produces identical row counts.
    snapshot_counts = (
        opened.count("corpus_deck"),
        opened.count("corpus_deck_card"),
        opened.count("corpus_cohort"),
        opened.count("commander_binding"),
        opened.count("source"),
    )
    tam_import.import_tam_91(opened, reg91, main91, cmd91)
    tam_import.import_tam_381(opened, reg381, elig381, main381, cmd381)
    assert (
        opened.count("corpus_deck"),
        opened.count("corpus_deck_card"),
        opened.count("corpus_cohort"),
        opened.count("commander_binding"),
        opened.count("source"),
    ) == snapshot_counts

    # Negative control: attempting to overwrite a Chulane deck fails closed.
    collision_reg = _write_bom_csv(
        tmp_path / "collision" / "TAM_STUDIO_DECKREGISTER_91_20261110.csv",
        [
            "deck_id",
            "source_cohort",
            "original_url",
            "source_platform",
            "group",
            "date",
            "source_archetype_tags",
            "fingerprint_scryfall_oracle",
            "exact_duplicate_of",
            "current_legality_name_audit",
        ],
        [
            {
                "deck_id": "chulane_01",
                "source_cohort": "tam_91",
                "original_url": "https://example.invalid/collision",
                "source_platform": "moxfield",
                "group": "community",
                "date": "2026-11-01",
                "source_archetype_tags": "",
                "fingerprint_scryfall_oracle": "fp_collision",
                "exact_duplicate_of": "",
                "current_legality_name_audit": "legal",
            }
        ],
    )
    with pytest.raises(sqlite3.IntegrityError, match="bound to another commander"):
        tam_import.import_tam_91(opened, collision_reg, main91, cmd91)


def test_tam_edhrec_views_observed_theme_idempotent_and_bound(tmp_path: Path) -> None:
    from commander_lab.studio import tam_import
    from commander_lab.studio.store import sha256_file

    opened = StudioStore.in_memory()
    sources_csv, cardrecs_csv = _make_edhrec78_fixture(tmp_path / "edhrec78")
    report = tam_import.import_tam_edhrec_views(opened, sources_csv, cardrecs_csv)

    assert report["commander"] == tam_import.TAM_COMMANDER_NAME
    assert report["data_class"] == "OBSERVED_THEME"
    assert report["views_imported"] == 2
    assert report["views_in_sources"] == 2
    assert report["views_ratio"] == "2/2"
    assert report["duplicate_observations_dropped"] == 2  # inclusion_pct + synergy_pct dup
    assert report["observations_written"] == 3  # superfriends inc+syn, enchantress inc
    sources_rep = report["sources"]
    assert isinstance(sources_rep, dict)
    assert sources_rep["sources_csv"]["sha256"] == sha256_file(sources_csv)
    assert sources_rep["cardrecs_csv"]["sha256"] == sha256_file(cardrecs_csv)

    # EDHREC views are observations, never decklists.
    assert opened.count("corpus_deck") == 0

    rows = [
        dict(row)
        for row in opened.connection.execute(
            "SELECT card_name, cohort, metric, value, numerator, denominator, data_class "
            "FROM observation ORDER BY cohort, card_name, metric"
        )
    ]
    assert rows == [
        {
            "card_name": "Sythis, Harvest's Hand",
            "cohort": "tam:edhrec_view:enchantress",
            "metric": "inclusion_pct",
            "value": round(30 * 100.0 / 45, 4),
            "numerator": 30,
            "denominator": 45,
            "data_class": "OBSERVED_THEME",
        },
        {
            "card_name": "Deepglow Skate",
            "cohort": "tam:edhrec_view:superfriends",
            "metric": "inclusion_pct",
            "value": 75.0,
            "numerator": 90,
            "denominator": 120,
            "data_class": "OBSERVED_THEME",
        },
        {
            "card_name": "Deepglow Skate",
            "cohort": "tam:edhrec_view:superfriends",
            "metric": "synergy_pct",
            "value": 42.0,
            "numerator": None,
            "denominator": 120,
            "data_class": "OBSERVED_THEME",
        },
    ]

    bindings = {
        str(row["key"]): str(row["commander_name"])
        for row in opened.connection.execute(
            "SELECT key, commander_name FROM commander_binding WHERE kind = 'observation_cohort'"
        )
    }
    assert bindings == {
        "tam:edhrec_view:enchantress": tam_import.TAM_COMMANDER_NAME,
        "tam:edhrec_view:superfriends": tam_import.TAM_COMMANDER_NAME,
    }

    # Re-import is idempotent.
    tam_import.import_tam_edhrec_views(opened, sources_csv, cardrecs_csv)
    assert opened.count("observation") == 3


def test_import_tam_drive_cli_end_to_end(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import import_tam_drive as tam_cli

    tam91_dir = tmp_path / "tam91"
    tam381_dir = tmp_path / "tam381"
    edhrec_dir = tmp_path / "edhrec78"
    _make_tam91_fixture(tam91_dir)
    _make_tam381_fixture(tam381_dir)
    _make_edhrec78_fixture(edhrec_dir)

    db_dir = tmp_path / "studio_data"
    rc = tam_cli.main(
        [
            "--db",
            str(db_dir),
            "--tam91-dir",
            str(tam91_dir),
            "--tam381-dir",
            str(tam381_dir),
            "--edhrec78-dir",
            str(edhrec_dir),
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["tam_91"]["decks_ratio"] == "2/2"
    assert payload["tam_381"]["decks_imported_ratio"] == "3/4"
    assert payload["tam_381"]["rejected_not_paper_legal_ratio"] == "1/4"
    assert payload["edhrec_78"]["views_ratio"] == "2/2"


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
