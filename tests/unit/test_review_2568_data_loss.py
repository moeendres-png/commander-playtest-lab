"""Review 2026-12-24 (#2568): imports that lost or invented user data."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from commander_lab.studio import __main__ as cli
from commander_lab.studio import catalog, importers
from commander_lab.studio import oneclick as oc
from commander_lab.studio.store import StudioStore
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


def test_a_failed_first_import_is_tried_again(world) -> None:  # noqa: F811
    u, run, _out = world
    scry = u.data / oc.SCRYFALL_FOLDER / "oracle-cards-1.jsonl.gz"
    scry.parent.mkdir(parents=True)
    scry.write_bytes(b"x")
    run.on(has("import-scryfall"), oc.Lauf(1))
    oc.erstimport(u, oc.Bericht(), None, nur_pruefen=False)
    _fill_store(u)  # the first step of import-scryfall had already written cards
    run.calls.clear()
    run.on(has("import-scryfall"), oc.Lauf(0))
    oc.erstimport(u, oc.Bericht(), None, nur_pruefen=False)
    assert run.ran("import-scryfall")
    run.calls.clear()
    bericht = oc.Bericht()
    oc.erstimport(u, bericht, None, nur_pruefen=False)
    assert not run.ran("import-scryfall")
    assert bericht.befunde[-1].farbe == oc.GRUEN


def test_a_report_without_engine_pin_is_not_given_one(tmp_path: Path) -> None:
    args = cli._parser().parse_args(["import-simulation", "--commander", "X", "report.json"])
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
