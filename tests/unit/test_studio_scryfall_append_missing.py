"""Append-only Scryfall fact imports must not touch the live catalog's existing rows."""

from __future__ import annotations

import gzip
import json
import sqlite3
from pathlib import Path
from uuid import UUID

import pytest

from commander_lab.studio import StudioStore, catalog
from commander_lab.studio.__main__ import main
from commander_lab.studio.store import sha256_file

OLD = str(UUID(int=101))
RETAINED = str(UUID(int=102))
NEW = str(UUID(int=103))
TOKEN = str(UUID(int=104))
DATE = "2026-10-12"


def _scryfall(db: sqlite3.Connection) -> dict[str, object]:
    """What a store says about its card facts: how many, how recent, which are legal."""
    return {
        "oracle_ids": db.execute("SELECT COUNT(*) FROM scryfall_card").fetchone()[0],
        "snapshot_date": db.execute(
            "SELECT MAX(s.snapshot_date) FROM source s "
            "WHERE s.source_id IN (SELECT DISTINCT source_id FROM scryfall_card)"
        ).fetchone()[0],
        "commander_legality": dict(
            db.execute(
                "SELECT commander_legality, COUNT(*) FROM scryfall_card GROUP BY commander_legality"
            ).fetchall()
        ),
    }


def _card(oracle_id: str, printing: int, name: str, **facts: object) -> dict[str, object]:
    return {
        "object": "card",
        "oracle_id": oracle_id,
        "id": str(UUID(int=printing)),
        "name": name,
        "layout": "normal",
        "color_identity": ["G"],
        "legalities": {"commander": "legal"},
        "type_line": "Creature — Bear",
        "oracle_text": "Original wording.",
        **facts,
    }


def _write(path: Path, *records: dict[str, object]) -> Path:
    text = "\n".join(json.dumps(record) for record in records) + "\n"
    if path.suffix == ".gz":
        path.write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))
    else:
        path.write_text(text, encoding="utf-8")
    return path


def _seed(store: StudioStore, tmp_path: Path) -> None:
    token = _card(TOKEN, 204, "Fixture Token", layout="token", type_line="Token")
    old = _card(
        OLD,
        201,
        "Fixture Old",
        set="old",
        collector_number="8",
        all_parts=[{"component": "token", "name": token["name"], "id": token["id"]}],
    )
    retained = _card(RETAINED, 202, "Fixture Retained")
    catalog.import_scryfall_oracle(
        store, _write(tmp_path / f"full_{DATE}.jsonl", old, retained, token)
    )
    with store.connection as db:
        source_id = db.execute(
            "SELECT source_id FROM scryfall_card WHERE oracle_id = ?", (OLD,)
        ).fetchone()[0]
        db.execute(
            "INSERT INTO card(card_id, oracle_name, color_identity, source_id) "
            "VALUES ('owned', 'Fixture New', 'G', ?)",
            (source_id,),
        )
        db.execute(
            "INSERT INTO inventory VALUES ('owned', 3, 3, 1, 2, 1, 1, 'test', ?)", (source_id,)
        )
        db.execute("INSERT INTO deck VALUES ('deck', 'Fixture Deck', 'test')")
        db.execute(
            "INSERT INTO deck_revision(revision_id, deck_id, deck_hash, created_at) "
            "VALUES ('revision', 'deck', 'hash', 'test')"
        )
        db.execute("INSERT INTO deck_revision_card VALUES ('revision', 'owned', 'main', 1)")
        db.execute(
            "INSERT INTO corpus_deck VALUES ('corpus', 'fixture', '', 'fixture', '', NULL, "
            "'', 'fingerprint', NULL, '', ?)",
            (source_id,),
        )
        db.execute(
            "INSERT INTO corpus_deck_card VALUES ('corpus', 'Fixture New', NULL, 1, 'mainboard', '')"
        )
        db.execute(
            "INSERT INTO card_ruling VALUES (?, 1, '2026-11-01', 'fixture', 'Synthetic ruling', ?)",
            (OLD, source_id),
        )
        db.execute("INSERT INTO tam_price_eur (oracle_id, eur_cents) VALUES (?, 123)", (OLD,))


def _stored_tables(store: StudioStore) -> dict[str, tuple[tuple, ...]]:
    db = store.connection
    tables = [
        row[0]
        for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )
    ]
    return {
        table: tuple(
            sorted((tuple(row) for row in db.execute(f'SELECT * FROM "{table}"')), key=repr)
        )
        for table in tables
    }


@pytest.mark.parametrize("suffix", [".jsonl", ".jsonl.gz"])
def test_subset_append_preserves_every_existing_row_and_global_freshness(
    tmp_path: Path, suffix: str
) -> None:
    store = StudioStore.in_memory()
    _seed(store, tmp_path)
    before = _stored_tables(store)
    old_status = _scryfall(store.connection)
    assert old_status["snapshot_date"] == DATE

    subset = _write(
        tmp_path / f"subset_2026-12-09{suffix}",
        _card(OLD, 501, "Fixture Old", set="different", oracle_text="Must not replace."),
        _card(NEW, 503, "Fixture New", oracle_text="New wording.", color_identity=[]),
    )
    result = catalog.import_scryfall_oracle(store, subset, append_missing=True)
    assert result == {
        "mode": "append_missing",
        "complete_snapshot": False,
        "input_oracle_cards": 2,
        "inserted": 1,
        "skipped_existing": 1,
        "source_sha256": sha256_file(subset),
    }
    after = _stored_tables(store)
    assert {key for key, rows in after.items() if rows != before[key]} == {
        "source",
        "scryfall_card",
    }
    for preserved in ("source", "scryfall_card"):
        assert set(before[preserved]) < set(after[preserved])
    added = store.connection.execute(
        "SELECT c.name, c.oracle_text, c.color_identity, s.title, s.sha256, s.snapshot_date FROM scryfall_card c "
        "JOIN source s USING (source_id) WHERE c.oracle_id = ?",
        (NEW,),
    ).fetchone()
    assert tuple(added) == (
        "Fixture New",
        "New wording.",
        "",
        f"Scryfall Oracle subset: {subset.name}",
        sha256_file(subset),
        None,
    )
    new_status = _scryfall(store.connection)
    assert (new_status["snapshot_date"], new_status["oracle_ids"]) == (DATE, 3)
    assert catalog.import_scryfall_oracle(store, subset, append_missing=True) == {
        **result,
        "inserted": 0,
        "skipped_existing": 2,
    }
    assert _stored_tables(store) == after
    assert list(store.connection.execute("PRAGMA foreign_key_check")) == []


def test_default_import_still_replaces_catalog_tokens_and_relinks(tmp_path: Path) -> None:
    store = StudioStore.in_memory()
    _seed(store, tmp_path)
    fresh = _write(tmp_path / "replacement_2026-12-09.jsonl", _card(NEW, 503, "Fixture New"))
    result = catalog.import_scryfall_oracle(store, fresh)
    assert result["oracle_cards"] == result["linked"] == 1
    assert [row[0] for row in store.connection.execute("SELECT oracle_id FROM scryfall_card")] == [
        NEW
    ]
    assert [row[0] for row in store.connection.execute("SELECT oracle_id FROM card")] == [NEW]
    tables = _stored_tables(store)
    assert tables["scryfall_token"] == tables["scryfall_card_token"] == ()


def test_subset_can_share_bytes_but_not_freshness_identity_with_old_full_import(
    tmp_path: Path,
) -> None:
    store = StudioStore.in_memory()
    subset = _write(tmp_path / "subset_2026-12-09.jsonl", _card(NEW, 503, "Fixture New"))
    catalog.import_scryfall_oracle(store, subset)
    _seed(store, tmp_path)  # fully replaced the card rows, but kept the historic source record
    assert catalog.import_scryfall_oracle(store, subset, append_missing=True)["inserted"] == 1
    assert [
        (row["title"], row["snapshot_date"])
        for row in store.connection.execute(
            "SELECT title, snapshot_date FROM source WHERE sha256 = ? ORDER BY source_id",
            (sha256_file(subset),),
        )
    ] == [(subset.name, "2026-12-09"), (f"Scryfall Oracle subset: {subset.name}", None)]
    assert _scryfall(store.connection)["snapshot_date"] == DATE


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ("{not-json", "invalid JSON"),
        ("[]", "normalized Oracle card"),
        (json.dumps(_card(NEW, 504, "Fixture Duplicate")), "repeated Oracle ID"),
        (json.dumps(_card(TOKEN, 504, "Fixture Token", layout="token")), "normalized Oracle card"),
        (json.dumps(_card("not-an-oracle-id", 504, "Fixture Bad")), "normalized Oracle card"),
        (json.dumps(_card(TOKEN, 504, "Fixture Bad", prices={})), "normalized Oracle card"),
        (
            json.dumps(_card(TOKEN, 504, "Fixture Bad", color_identity=None)),
            "normalized Oracle card",
        ),
        (
            json.dumps(_card(TOKEN, 504, "Fixture Bad", color_identity=["invalid"])),
            "normalized Oracle card",
        ),
        (json.dumps(_card(TOKEN, 504, "Fixture Bad", legalities={})), "normalized Oracle card"),
        (
            json.dumps(_card(TOKEN, 504, "Fixture Bad", legalities={"commander": "unknown"})),
            "normalized Oracle card",
        ),
        (
            json.dumps(
                {
                    key: value
                    for key, value in _card(TOKEN, 504, "Fixture Bad").items()
                    if key != "color_identity"
                }
            ),
            "normalized Oracle card",
        ),
    ],
)
def test_invalid_subset_refuses_the_whole_file_without_touching_a_source(
    tmp_path: Path, bad: str, message: str
) -> None:
    store = StudioStore.in_memory()
    _seed(store, tmp_path)
    before = _stored_tables(store)
    path = tmp_path / "bad.jsonl"
    path.write_text(
        json.dumps(_card(NEW, 503, "Fixture New")) + "\n" + bad + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match=message):
        catalog.import_scryfall_oracle(store, path, append_missing=True)
    assert _stored_tables(store) == before


def test_cli_accepts_explicit_append_and_refuses_conflict_before_opening_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    subset = _write(tmp_path / "subset.jsonl", _card(NEW, 503, "Fixture New"))
    data = tmp_path / "store"
    args = ["--data", str(data), "import-scryfall", str(subset), "--append-missing"]
    with pytest.raises(SystemExit) as conflict:
        main([*args, "--disambiguation", "mapping.csv"])
    assert conflict.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err
    assert not data.exists()
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["inserted"] == 1
    with pytest.raises(SystemExit, match="requires a single"):
        main(["--data", str(data), "import-scryfall", str(tmp_path), "--append-missing"])


@pytest.mark.parametrize(
    ("bad_cmc", "message"),
    [
        ("Infinity", "invalid JSON"),
        ("NaN", "invalid JSON"),
        ("1e999", "invalid JSON"),
        ("-1", "normalized Oracle card"),
        ("true", "normalized Oracle card"),
        ('"2"', "normalized Oracle card"),
        ("null", "normalized Oracle card"),
        ("1" + "0" * 309, "normalized Oracle card"),
        ('2, "cmc": 3', "invalid JSON"),
    ],
)
def test_invalid_and_ambiguous_mana_value_does_not_write(
    tmp_path: Path, bad_cmc: str, message: str
) -> None:
    store = StudioStore.in_memory()
    before = _stored_tables(store)
    path = tmp_path / "ambiguous.jsonl"
    row = json.dumps(_card(NEW, 503, "Fixture New"))
    path.write_text(f'{row[:-1]}, "cmc": {bad_cmc}}}\n', encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        catalog.import_scryfall_oracle(store, path, append_missing=True)
    assert _stored_tables(store) == before


@pytest.mark.parametrize(
    ("location", "printing", "message"),
    [
        ("package", 503, "repeated Scryfall printing ID"),
        ("prior", 503, "conflicts with the catalog"),
        ("catalog", 201, "conflicts with the catalog"),
        ("token", 204, "conflicts with a token"),
        ("collection", 505, "conflicts with the collection"),
    ],
)
def test_conflicting_printing_rejects_all_rows(
    tmp_path: Path, location: str, printing: int, message: str
) -> None:
    store = StudioStore.in_memory()
    _seed(store, tmp_path)
    first = _card(NEW, 503, "Fixture New", cmc=2.5)
    if location == "prior":
        earlier = _write(tmp_path / "earlier.jsonl", first)
        assert catalog.import_scryfall_oracle(store, earlier, append_missing=True)["inserted"] == 1
        assert (
            store.connection.execute(
                "SELECT mana_value FROM scryfall_card WHERE oracle_id = ?", (NEW,)
            ).fetchone()[0]
            == 2.5
        )
    if location == "collection":
        with store.connection as db:
            db.execute(
                "INSERT INTO card_printing(card_id, scryfall_id) VALUES ('owned', ?)",
                (str(UUID(int=505)),),
            )
    before = _stored_tables(store)
    path = _write(
        tmp_path / "conflict.jsonl",
        _card(str(UUID(int=105)), 506, "Unrelated Valid Row"),
        *([first] if location == "package" else []),
        _card(str(UUID(int=106)), printing, "Conflicting Row"),
    )
    with pytest.raises(ValueError, match=message):
        catalog.import_scryfall_oracle(store, path, append_missing=True)
    assert _stored_tables(store) == before
    assert not store.connection.in_transaction


def test_second_insert_failure_rolls_back_first_card_and_source(tmp_path: Path) -> None:
    import sqlite3

    store = StudioStore.in_memory()
    _seed(store, tmp_path)
    store.connection.execute(
        "CREATE TRIGGER reject_second BEFORE INSERT ON scryfall_card "
        "WHEN NEW.name = 'Second' BEGIN SELECT RAISE(ABORT, 'fixture failure'); END"
    )
    before = _stored_tables(store)
    path = _write(
        tmp_path / "two.jsonl",
        _card(NEW, 503, "Fixture New"),
        _card(str(UUID(int=105)), 506, "Second"),
    )
    with pytest.raises(sqlite3.IntegrityError, match="fixture failure"):
        catalog.import_scryfall_oracle(store, path, append_missing=True)
    assert _stored_tables(store) == before
    assert not store.connection.in_transaction


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"oracle_text": 123},
        {"mana_cost": ["{1}"]},
        {"card_faces": {"oracle_text": "Not a face list."}},
        {"card_faces": [{"oracle_text": "First face."}, None]},
        {"oracle_text": None, "card_faces": [{"oracle_text": 123}]},
        {"card_faces": [{"oracle_text": False}]},
        {"card_faces": [{"mana_cost": {"colored": "G"}}]},
        {"keywords": ["Flying", 123]},
        {"keywords": "Flying"},
    ],
)
def test_invalid_optional_oracle_fields_reject_entire_subset(
    tmp_path: Path, bad_fields: dict[str, object]
) -> None:
    store = StudioStore.in_memory()
    _seed(store, tmp_path)
    before = _stored_tables(store)
    subset = _write(
        tmp_path / "mixed.jsonl.gz",
        _card(NEW, 503, "Valid new Oracle row"),
        _card(str(UUID(int=105)), 505, "Malformed Oracle row", **bad_fields),
    )
    with pytest.raises(ValueError, match="expected a normalized Oracle card at line 2"):
        catalog.import_scryfall_oracle(store, subset, append_missing=True)
    assert _stored_tables(store) == before
    assert not store.connection.in_transaction


def test_cli_rejects_malformed_face_and_accepts_corrected_retry_idempotently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "store"
    store = StudioStore.open(data)
    _seed(store, tmp_path)
    before = _stored_tables(store)
    store.close()

    subset = tmp_path / "face.jsonl"
    face = _card(
        NEW,
        503,
        "Fixture Front // Fixture Back",
        layout="transform",
        type_line="Creature — Bear // Creature — Bear",
        oracle_text=None,
        mana_cost="",
        keywords=["Flying"],
        card_faces=[{"oracle_text": 123, "mana_cost": "{1}{G}"}, {"mana_cost": ""}],
    )
    _write(subset, face)
    args = ["--data", str(data), "import-scryfall", str(subset), "--append-missing"]
    with pytest.raises(SystemExit, match="expected a normalized Oracle card at line 1"):
        main(args)
    store = StudioStore.open(data)
    assert _stored_tables(store) == before
    store.close()

    _write(
        subset,
        {
            **face,
            "card_faces": [
                {"oracle_text": "Flying", "mana_cost": "{1}{G}"},
                {"oracle_text": "", "mana_cost": None},
            ],
        },
    )
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["inserted"] == 1
    store = StudioStore.open(data)
    after = _stored_tables(store)
    row = store.connection.execute(
        "SELECT oracle_text, mana_cost, keywords FROM scryfall_card WHERE oracle_id = ?", (NEW,)
    ).fetchone()
    assert tuple(row) == ("Flying\n//\n", "{1}{G}", '["Flying"]')
    assert set(before["source"]) < set(after["source"])
    assert len(after["source"]) == len(before["source"]) + 1
    assert len(after["scryfall_card"]) == len(before["scryfall_card"]) + 1
    store.close()

    assert main(args) == 0
    rerun = json.loads(capsys.readouterr().out)
    assert (rerun["inserted"], rerun["skipped_existing"]) == (0, 1)
    store = StudioStore.open(data)
    assert _stored_tables(store) == after
    store.close()


def _paper_proof(store: StudioStore) -> dict[str, tuple[int, str, str]]:
    return {
        row[0]: (row[1], row[2], row[3])
        for row in store.connection.execute(
            "SELECT p.oracle_id, p.in_paper, p.source_id, c.source_id "
            "FROM scryfall_card_paper p JOIN scryfall_card c USING (oracle_id)"
        )
    }


def test_full_snapshot_paper_proof_combines_printings_and_replaces_old_proof(
    tmp_path: Path,
) -> None:
    store = StudioStore.in_memory()
    snapshot = _write(
        tmp_path / "paper_2026-10-12.jsonl",
        _card(OLD, 201, "Fixture Old", games=["arena"]),
        _card(OLD, 211, "Fixture Old", games=["paper", "mtgo"]),
        _card(RETAINED, 202, "Fixture Retained", games=["arena", "mtgo"]),
        _card(NEW, 203, "Fixture New"),
    )
    catalog.import_scryfall_oracle(store, snapshot)
    proof = _paper_proof(store)
    assert {oid: values[0] for oid, values in proof.items()} == {OLD: 1, RETAINED: 0}
    assert all(proof_source == card_source for _, proof_source, card_source in proof.values())

    replacement = _write(
        tmp_path / "paper_replacement_2026-12-09.jsonl",
        _card(OLD, 301, "Fixture Old"),
        _card(NEW, 303, "Fixture New", games=["paper"]),
    )
    catalog.import_scryfall_oracle(store, replacement)
    proof = _paper_proof(store)
    assert {oid: values[0] for oid, values in proof.items()} == {NEW: 1}
    assert all(proof_source == card_source for _, proof_source, card_source in proof.values())


def test_append_paper_proof_only_for_new_oracle_ids(tmp_path: Path) -> None:
    store = StudioStore.in_memory()
    initial = _write(
        tmp_path / "initial_2026-10-12.jsonl",
        _card(OLD, 201, "Fixture Old", games=["arena"]),
        _card(RETAINED, 202, "Fixture Retained"),
    )
    catalog.import_scryfall_oracle(store, initial)
    before = _paper_proof(store)
    assert {oid: values[0] for oid, values in before.items()} == {OLD: 0}
    subset = _write(
        tmp_path / "paper_subset_2026-12-09.jsonl",
        _card(OLD, 501, "Fixture Old", games=["paper"]),
        _card(RETAINED, 502, "Fixture Retained", games=["paper"]),
        _card(NEW, 503, "Fixture New", games=["paper"]),
    )
    catalog.import_scryfall_oracle(store, subset, append_missing=True)
    proof = _paper_proof(store)
    assert proof[OLD] == before[OLD]
    assert RETAINED not in proof
    assert proof[NEW][0] == 1
    assert all(proof_source == card_source for _, proof_source, card_source in proof.values())
