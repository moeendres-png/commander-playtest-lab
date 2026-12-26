"""Review 2026-12-24 (#2568): imports that lost or invented user data."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

import pytest

from commander_lab.studio import __main__ as cli
from commander_lab.studio import catalog, importers
from commander_lab.studio import oneclick as oc
from commander_lab.studio.store import DataClass, StudioStore
from tests.unit.test_studio_oneclick import _fill_store, has, world  # noqa: F401


def _store(tmp_path: Path) -> StudioStore:
    return StudioStore.open(tmp_path / "studio")


def test_an_oracle_file_without_cards_keeps_the_catalogue(tmp_path: Path) -> None:
    store = _store(tmp_path)
    card = {
        "object": "card",
        "oracle_id": "00000000-0000-0000-0000-000000000001",
        "id": "00000000-0000-0000-0000-000000000002",
        "name": "Fixture Bear",
        "layout": "normal",
        "type_line": "Creature",
        "legalities": {"commander": "legal"},
    }
    good = tmp_path / "good.jsonl"
    good.write_text(json.dumps(card) + "\n", encoding="utf-8")
    catalog.import_scryfall_oracle(store, good)
    array = tmp_path / "array.json"
    array.write_text(json.dumps([card]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no card"):
        catalog.import_scryfall_oracle(store, array)
    assert store.count("scryfall_card") == 1


def test_a_cohort_file_without_deck_ids_keeps_the_cohort(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with store.connection as db:
        db.execute(
            "INSERT INTO source(source_id, data_class, title, sha256, imported_at) "
            "VALUES ('s', 'x', 'x', 'x', 'x')"
        )
        db.execute(
            "INSERT INTO corpus_deck(deck_id, cohort, url, platform, play_group, tags, "
            "fingerprint, legality_audit, source_id) "
            "VALUES ('d1', 'c', 'u', 'p', 'g', '', 'f', 'legal', 's')"
        )
        db.execute("INSERT INTO corpus_cohort(cohort, deck_id) VALUES ('mine', 'd1')")
    path = tmp_path / "cohort.csv"
    path.write_text("deck\nd1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="deck_id"):
        catalog.import_cohort(store, path, cohort="mine")
    assert store.count("corpus_cohort") == 1


def _csv(path: Path, row: dict[str, str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)


def test_a_hub_import_keeps_the_cards_of_other_decks(tmp_path: Path) -> None:
    store = _store(tmp_path)
    source_id = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="other", sha256="0" * 64
    )
    with store.connection as db:
        db.execute(
            "INSERT INTO corpus_deck(deck_id, cohort, url, platform, play_group, tags, "
            "fingerprint, legality_audit, source_id) "
            "VALUES ('other', 'c', 'u', 'p', 'g', '', 'f', 'legal', ?)",
            (source_id,),
        )
        db.execute(
            "INSERT INTO corpus_deck_card(deck_id, card_name, section, quantity, "
            "normalization_status) VALUES ('other', 'Forest', 'main', 1, 'OK')"
        )
    hub = tmp_path / "hub"
    hub.mkdir()
    _csv(
        hub / "01_DECK_CATALOG_994_SOURCES.csv",
        {
            "deck_id": "h1",
            "content_fingerprint_sha256": "f1",
            "unique_deck_representative": "true",
            "cohort": "c",
            "original_url": "u",
            "platform": "p",
        },
    )
    _csv(
        hub / "02_CARD_DICTIONARY_1.csv",
        {
            "card_code": "a",
            "canonical_name": "Island",
            "oracle_id": "",
            "source_normalization_status": "OK",
        },
    )
    (hub / "03_MAINBOARD_99_COMPACT_1.jsonl").write_text(
        json.dumps({"deck_id": "h1", "cards": [["a", 1]]}) + "\n", encoding="utf-8"
    )
    importers.import_hub_corpus(store, hub)
    rows = store.connection.execute("SELECT deck_id FROM corpus_deck_card ORDER BY deck_id")
    assert [row[0] for row in rows] == ["h1", "other"]


def _marked(store: StudioStore) -> None:
    source_id = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="cards", sha256="1" * 64
    )
    with store.connection as db:
        db.execute(
            "INSERT INTO card(card_id, oracle_name, color_identity, source_id) "
            "VALUES ('c1', 'Fixture Bear', 'G', ?)",
            (source_id,),
        )
        db.execute("INSERT INTO card_mark VALUES ('c1', 0, 1, 'my note', 'then')")


def test_a_marks_file_changes_only_the_columns_it_has(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _marked(store)
    path = tmp_path / "marks.csv"
    _csv(path, {"card_name": "Fixture Bear", "favorite": "1"})
    importers.import_card_marks(store, path)
    row = store.connection.execute("SELECT favorite, excluded, note FROM card_mark").fetchone()
    assert tuple(row) == (1, 1, "my note")
    _csv(path, {"card_id": "nope", "favorite": "1"})
    with pytest.raises(ValueError, match="nope"):
        importers.import_card_marks(store, path)


def test_a_failed_first_import_is_tried_again(world) -> None:  # noqa: F811
    u, run, _out = world
    scry = u.data / oc.SCRYFALL_FOLDER / "oracle-cards-1.jsonl.gz"
    scry.parent.mkdir(parents=True)
    scry.write_bytes(b"x")
    run.on(has("import-all"), oc.Lauf(1))
    oc.erstimport(u, oc.Bericht(), None, nur_pruefen=False)
    _fill_store(u)  # the first step of import-all had already written cards
    run.calls.clear()
    run.on(has("import-all"), oc.Lauf(0))
    oc.erstimport(u, oc.Bericht(), None, nur_pruefen=False)
    assert run.ran("import-all")
    run.calls.clear()
    bericht = oc.Bericht()
    oc.erstimport(u, bericht, None, nur_pruefen=False)
    assert not run.ran("import-all")
    assert bericht.befunde[-1].farbe == oc.GRUEN


def test_a_report_without_engine_pin_is_not_given_one(tmp_path: Path) -> None:
    args = cli._parser().parse_args(["import-simulation", "report.json"])
    assert args.engine_pin is None
    store = _store(tmp_path)
    report = tmp_path / "report.json"
    report.write_text(json.dumps(_report()), encoding="utf-8")
    importers.import_simulation_report(store, report)
    pin = store.connection.execute("SELECT engine_pin FROM simulation_run").fetchone()[0]
    assert pin == "UNKNOWN"


def _report() -> dict[str, object]:
    return {
        "plan": {"deck": "d", "pod": "p", "games_planned": 1, "seeds": [1]},
        "summary": {"games_completed": 1, "games_failed": 0, "wins_fractional": 0.0},
    }


@pytest.mark.parametrize(
    ("part", "key"),
    [
        ("plan", "games_planned"),
        ("summary", "games_completed"),
        ("summary", "games_failed"),
        ("summary", "wins_fractional"),
    ],
)
def test_a_report_with_a_missing_count_is_refused_not_stored_as_zero(
    tmp_path: Path, part: str, key: str
) -> None:
    store = _store(tmp_path)
    data = _report()
    block = data[part]
    if isinstance(block, dict):
        del block[key]
    report = tmp_path / "report.json"
    report.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match=key):
        importers.import_simulation_report(store, report)
    assert store.count("simulation_run") == 0


def test_an_unknown_flag_stays_unknown() -> None:
    assert importers._flag("UNKNOWN") is None
    assert importers._flag("unbekannt") is None
    assert importers._flag("nein") == 0
