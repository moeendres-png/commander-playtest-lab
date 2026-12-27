"""Review 2026-12-24 (#2568): smaller faults of the Studio build side."""

from __future__ import annotations

import contextlib
import json
import threading
from pathlib import Path

import pytest

from commander_lab.studio import (
    StudioStore,
    __main__,
    builder,
    chulane_textfit,
    corpus_audit,
    decklist_import,
    evidence,
    importers,
    instance_lock,
    roles,
)
from tests.unit.test_studio_builder import _fill
from tests.unit.test_studio_roles_import import _file

COMMANDER = "Test Commander"


def test_a_skipped_atlas_row_is_counted_and_a_broken_list_keeps_the_old_rows(
    tmp_path: Path,
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    card = {"oracle_id": "00000000-0000-0000-0000-000000000009", "card_name": "Fixture Bear"}
    good = {**card, "top_commanders": [{"rank": 1, "commander_name": "Chief", "decks_count": 2}]}
    path = tmp_path / "atlas.jsonl"
    path.write_text(json.dumps(good) + "\n", encoding="utf-8")
    importers.import_playgroup_atlas(store, path)
    broken = {**card, "top_commanders": "[broken", "final_zones": "[broken"}
    path.write_text(json.dumps(broken) + "\n" + json.dumps({"oracle_id": 5}) + "\n", "utf-8")
    result = importers.import_playgroup_atlas(store, path)
    assert (result["rows_skipped"], result["broken_lists"]) == (1, 2)
    assert store.count("playgroup_top_commander") == 1


def test_decks_of_another_commander_join_that_commanders_cohort(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    folder = tmp_path / "decks"
    folder.mkdir()
    deck = {
        "urlhash": "x",
        "commanders": ["Test Chief, the Second"],
        "bracket": 3,
        "cards": [{"name": "Test Chief, the Second", "quantity": 1}],
    }
    (folder / "x.json").write_text(json.dumps(deck), encoding="utf-8")
    decklist_import.import_decklists(
        store, folder, format="edhrec", commander="Test Chief, the Second"
    )
    db = store.connection
    cohorts = {row[0] for row in db.execute("SELECT cohort FROM corpus_cohort")}
    assert "commander:test chief" in cohorts and "commander:chulane" not in cohorts
    assert db.execute("SELECT cohort FROM corpus_deck").fetchone()[0] == "test chief"


def test_a_seat_style_without_a_colon_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--data", str(tmp_path), "play", "--deck", "x", "--seed", "1", "--seat-style", "1=0.5"]
    with pytest.raises(SystemExit) as stop:
        __main__.main(args)
    assert stop.value.code == 2
    assert "--seat-style" in capsys.readouterr().err


def test_a_stored_signal_figure_carries_its_snapshot_date(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    with store.connection as db:
        db.execute(
            "INSERT INTO source(source_id, data_class, title, sha256, snapshot_date, imported_at) "
            "VALUES ('sig', 'NORMALIZED_SOURCE', 's', 's', '2026-11-01', 'x')"
        )
        db.execute("DELETE FROM observation")
        db.execute(
            "INSERT INTO card_signal (commander_name, card_name, signal, value, numerator, "
            "denominator, source_id) "
            "VALUES (?, 'Filler 01', 'edhrec_commander_inclusion', 0.5, 5, 10, 'sig')",
            (COMMANDER,),
        )
    cards = builder.pool_cards(store, [COMMANDER])["cards"]
    figure = next(c["edhrec"] for c in cards if c["name"] == "Filler 01")  # type: ignore[attr-defined]
    row = evidence._figure_row(figure)
    assert (row["snapshot"], row["snapshot_known"]) == ("2026-11-01", True)


def test_an_unknown_mana_value_gives_no_difference(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    ids = [str(store.card_id_by_name(name)) for name in ("Filler 01", "Filler 02")]
    both = {"ramp": ["oracle-filler-01", "oracle-filler-02"], "removal": []}
    roles.import_roles(store, _file(tmp_path, "ramp.json", both))
    with store.connection as db:
        db.execute("UPDATE card SET mana_value = NULL WHERE card_id = ?", (ids[1],))
        db.execute("UPDATE scryfall_card SET mana_value = NULL WHERE name = 'Filler 02'")
    result = evidence.role_alternatives(store, ids[0], [COMMANDER])
    assert [item["mana_value_delta"] for item in result["alternatives"]] == [None]  # type: ignore[attr-defined]


def test_the_corpus_audit_reads_the_same_sections_as_the_builder() -> None:
    assert "mainboard" in corpus_audit.DECK_SECTIONS  # the builder counts it too


def test_a_plural_entry_trigger_is_read() -> None:
    text = "Whenever one or more creatures you control enter, draw a card."
    match = chulane_textfit._ANY_ETB.search(text)
    assert match and chulane_textfit._FOREIGN_ETB.search(match.group(0))


def test_two_starters_cannot_both_take_over_a_stale_lock(tmp_path: Path) -> None:
    (tmp_path / instance_lock.LOCK_NAME).write_text('{"heartbeat_epoch": 0}', encoding="utf-8")
    first, second = instance_lock.InstanceLock(tmp_path), instance_lock.InstanceLock(tmp_path)
    judged, go = threading.Event(), threading.Event()
    real = first._holder_is_live

    def slow(info: dict[str, object] | None) -> tuple[bool, str]:
        verdict = real(info)
        judged.set()
        go.wait(2)
        return verdict

    first._holder_is_live = slow  # type: ignore[method-assign]

    def take(lock: instance_lock.InstanceLock) -> None:
        with contextlib.suppress(instance_lock.InstanceAlreadyRunning):
            lock.acquire()

    threads = [threading.Thread(target=take, args=(lock,)) for lock in (first, second)]
    threads[0].start()
    assert judged.wait(2)
    threads[1].start()
    threads[1].join(0.5)
    go.set()
    for thread in threads:
        thread.join(5)
    held = first.held + second.held
    first.release()
    second.release()
    assert held == 1
