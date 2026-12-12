"""Scratch DAL tests against actual StudioStore and SQLite, with only synthetic cards."""

from __future__ import annotations

import gzip
import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from commander_lab.studio import backup, builder, cache, state_export
from commander_lab.studio.decks import RevisionCard
from commander_lab.studio.store import StudioStore
from commander_lab.studio.tam_shortlist import ShortlistRefused, VariantView
from commander_lab.studio.tam_shortlist_store import get_marks, list_marks, set_marker

TAM, OTHER, DFC_PARENT, NO_LINE, BANNED, PRINTING = (
    f"00000000-0000-4000-8000-{i:012d}" for i in range(1, 7)
)
STAMP = "2026-12-10T18:43:20.567220Z"
MAIN = VariantView("deck-tam", "main", "deck-tam@fixture", STAMP)
SIBLING = VariantView("deck-tam", "Second/Prüfung", "deck-tam@fixture", "")
OTHER_TAM = VariantView("deck-tam-b", "main", "deck-tam-b@fixture", "")
CHULANE = VariantView("deck-other", "main", "deck-other@fixture", "")
TABLE = "tam_shortlist_marker_event"


def _seed(store: StudioStore, *, install: bool = True) -> None:
    db = store.connection
    db.execute(
        "INSERT INTO source(source_id,data_class,title,sha256,imported_at) "
        "VALUES('fixture','TEST','Synthetic','0','fixture')"
    )
    for oracle, name, layout, kind, legality, rules in (
        (TAM, "Tam, the Possibility", "normal", "Legendary Creature", "legal", "Fixture."),
        (OTHER, "Other Fixture", "normal", "Legendary Creature", "legal", "Fixture."),
        (
            DFC_PARENT,
            "Fixture Front // Fixture Back",
            "transform",
            "Creature // Legendary Planeswalker — Fixture",
            "legal",
            "Fixture.\n//\n+1: Fixture.",
        ),
        (NO_LINE, "Fixture No Line", "normal", "Creature", "legal", "+1: Not a walker."),
        (BANNED, "Fixture Banned", "normal", "Planeswalker", "banned", "+1: Fixture."),
    ):
        db.execute(
            "INSERT INTO card(card_id,oracle_id,oracle_name,color_identity,source_id) "
            "VALUES(?,?,?,'','fixture')",
            (f"scryfall:{oracle}", oracle, name),
        )
        db.execute(
            "INSERT INTO scryfall_card(oracle_id,scryfall_id,name,front_name,layout,type_line,"
            " oracle_text,color_identity,commander_legality,keywords,produced_mana,source_id)"
            " VALUES(?,?,?,?,?,?,?,'',?,'[]','[]','fixture')",
            (
                oracle,
                PRINTING if oracle == DFC_PARENT else oracle,
                name,
                name.split(" // ")[0],
                layout,
                kind,
                rules,
                legality,
            ),
        )
    for view, commander in ((MAIN, TAM), (OTHER_TAM, TAM), (CHULANE, OTHER)):
        db.execute("INSERT INTO deck VALUES (?,?,?)", (view.deck_id, "Fixture", "fixture"))
        db.execute(
            "INSERT INTO deck_revision (revision_id,deck_id,deck_hash,created_at) VALUES (?,?,?,?)",
            (view.revision_id, view.deck_id, "fixture", "fixture"),
        )
        db.execute(
            "INSERT INTO deck_revision_card VALUES (?,?,?,?)",
            (view.revision_id, f"scryfall:{commander}", "commander", 1),
        )
        db.execute(
            "INSERT INTO deck_branch VALUES (?,?,?)", (view.deck_id, view.branch, view.revision_id)
        )
    db.execute(
        "INSERT INTO deck_branch VALUES (?,?,?)",
        (SIBLING.deck_id, SIBLING.branch, SIBLING.revision_id),
    )
    db.execute(
        "INSERT INTO deck_draft VALUES (?,?,?,?,?)",
        (
            MAIN.deck_id,
            MAIN.branch,
            json.dumps([{"card_id": f"scryfall:{TAM}", "zone": "commander", "quantity": 1}]),
            MAIN.revision_id,
            MAIN.draft_stamp,
        ),
    )
    if not install:
        db.execute(f"DROP TABLE {TABLE}")
    db.commit()


@pytest.fixture
def store():
    fixture = StudioStore.in_memory()
    try:
        _seed(fixture)
        yield fixture
    finally:
        fixture.close()


def _read(store, expected=MAIN, oracle=DFC_PARENT):
    return get_marks(store, expected=expected, oracle_id=oracle)


def _set(store, *, expected=MAIN, oracle=DFC_PARENT, marker="test", enabled=True, generation=0):
    return set_marker(
        store,
        expected=expected,
        oracle_id=oracle,
        marker=marker,
        enabled=enabled,
        expected_generation=generation,
    )


def _count(store):
    return store.connection.execute(f"SELECT COUNT(*) FROM {TABLE}").fetchone()[0]


def _snapshot(store):
    return {
        table: [tuple(record) for record in store.connection.execute(f"SELECT * FROM {table}")]
        for table in (
            "deck",
            "deck_branch",
            "deck_revision",
            "deck_revision_card",
            "deck_draft",
            "card_mark",
            "inventory",
            "tam_cardmarket_price",
            "source",
        )
    }


def _error(code):
    return pytest.raises(ShortlistRefused, match=rf"^{code}$")


def test_actual_sqlite_marker_rows_preserve_decks_and_each_others_flags(store):
    before = _snapshot(store)
    assert not _read(store).enabled
    assert _set(store, marker="interesting").generation == 1
    assert _set(store, marker="test").generation == 1
    assert _set(store, marker="consider_buying").generation == 1
    assert _read(store).enabled == frozenset({"interesting", "test", "consider_buying"})
    assert _set(store, marker="test", generation=1, enabled=False).generation == 2
    assert _read(store).enabled == frozenset({"interesting", "consider_buying"})
    assert _count(store) == 4  # The clear is appended, not silently deleted or rewritten.
    assert _snapshot(store) == before
    assert TABLE not in state_export._TABLE_NAMES


def test_baseline_idempotence_and_stale_assignment_are_distinct(store):
    blank = _set(store, enabled=False)
    assert not blank.enabled and blank.generation == 0 and _count(store) == 0
    active = _set(store, generation=0)
    assert _set(store, generation=1) == active and _count(store) == 1
    cleared = _set(store, generation=1, enabled=False)
    assert _set(store, generation=2, enabled=False) == cleared and _count(store) == 2
    with _error("stale_marker"):
        _set(store, generation=0, enabled=False)  # Matching bool does not authorize stale ABA.
    with _error("stale_marker"):
        _set(store, generation=1, enabled=False)
    assert _count(store) == 2
    assert _read(store).state_of("test") == cleared


def test_exact_generic_catalog_card_can_be_marked_without_a_walker_ability(store):
    assert _read(store, oracle=NO_LINE).card.oracle_id == NO_LINE
    assert _set(store, oracle=NO_LINE).enabled is True
    assert _read(store, oracle=NO_LINE).enabled == frozenset({"test"})
    assert not _read(store, SIBLING, oracle=NO_LINE).enabled


def test_parent_oracle_variants_and_decks_are_independent(store):
    assert _set(store, expected=MAIN).generation == 1
    assert not _read(store, SIBLING).enabled and not _read(store, OTHER_TAM).enabled
    _set(store, expected=SIBLING, marker="interesting")
    _set(store, expected=OTHER_TAM, marker="consider_buying")
    assert _read(store, MAIN).enabled == frozenset({"test"})
    assert _read(store, SIBLING).enabled == frozenset({"interesting"})
    assert _read(store, OTHER_TAM).enabled == frozenset({"consider_buying"})


@pytest.mark.parametrize(
    "oracle", [PRINTING, BANNED, "00000000-0000-4000-8000-000000000099"]
)
def test_printing_banned_and_unknown_id_never_become_parent_keys(store, oracle):
    with _error("card_unavailable"):
        _read(store, oracle=oracle)
    with _error("card_unavailable"):
        _set(store, oracle=oracle)
    assert _count(store) == 0


@pytest.mark.parametrize(
    "expected", [CHULANE, replace(MAIN, branch="not-saved"), replace(MAIN, deck_id="not-saved")]
)
def test_unowned_unconfirmed_and_non_tam_scope_stay_inaccessible(store, expected):
    with _error("variant_unavailable"):
        _read(store, expected)
    with _error("variant_unavailable"):
        _set(store, expected=expected)
    assert _count(store) == 0


def test_foreign_revision_relation_with_intact_sqlite_foreign_keys_denied(store):
    db = store.connection
    foreign = replace(CHULANE, revision_id=MAIN.revision_id)
    db.execute(
        "UPDATE deck_branch SET revision_id=? WHERE deck_id=? AND branch=?",
        (foreign.revision_id, foreign.deck_id, foreign.branch),
    )
    db.commit()
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    with _error("variant_unavailable"):
        _read(store, foreign)
    with _error("variant_unavailable"):
        _set(store, expected=foreign)
    assert _count(store) == 0


@pytest.mark.parametrize(
    "bad", ["foreign-base", "non-tam", "bad-json", "duplicate-keys", "bool-quantity"]
)
def test_bad_current_draft_aborts_read_and_write_without_mutation(store, bad):
    db = store.connection
    if bad == "foreign-base":
        db.execute("UPDATE deck_draft SET base_revision_id=?", (OTHER_TAM.revision_id,))
    else:
        card = f"scryfall:{OTHER if bad == 'non-tam' else TAM}"
        values = {
            "non-tam": json.dumps([{"card_id": card, "zone": "commander", "quantity": 1}]),
            "bad-json": "not json",
            "duplicate-keys": f'[{{"card_id":"{card}","zone":"main","zone":"commander","quantity":1}}]',
            "bool-quantity": json.dumps([{"card_id": card, "zone": "commander", "quantity": True}]),
        }
        db.execute("UPDATE deck_draft SET cards=?", (values[bad],))
    db.commit()
    before = _snapshot(store)
    with _error("variant_unavailable"):
        _read(store)
    with _error("variant_unavailable"):
        _set(store)
    assert _snapshot(store) == before and _count(store) == 0


def test_real_builder_draft_update_invalidates_old_view_before_idempotence(store):
    prior = _set(store)
    updated = builder.write_draft(
        store,
        MAIN.deck_id,
        MAIN.branch,
        [RevisionCard(f"scryfall:{TAM}", 1, "commander")],
        MAIN.revision_id,
        expected_updated_at=MAIN.draft_stamp,
        check_conflict=True,
    )
    current = replace(MAIN, draft_stamp=updated)
    with _error("stale_variant"):
        _read(store)
    with _error("stale_variant"):
        _set(
            store, generation=1
        )  # Same value and marker generation still cannot override the view.
    assert _read(store, current).state_of("test") == prior
    assert _set(store, expected=current, generation=1) == prior and _count(store) == 1


def test_same_variant_new_head_keeps_marks_but_old_view_is_stale(store):
    voted = _set(store)
    db = store.connection
    revision = "deck-tam@next-fixture"
    db.execute(
        "INSERT INTO deck_revision(revision_id,deck_id,deck_hash,created_at) VALUES (?,?,?,?)",
        (revision, MAIN.deck_id, "fixture", "fixture"),
    )
    db.execute(
        "INSERT INTO deck_revision_card VALUES (?,?,?,?)",
        (revision, f"scryfall:{TAM}", "commander", 1),
    )
    db.execute(
        "UPDATE deck_branch SET revision_id=? WHERE deck_id=? AND branch=?",
        (revision, MAIN.deck_id, MAIN.branch),
    )
    db.execute("DELETE FROM deck_draft WHERE deck_id=? AND branch=?", (MAIN.deck_id, MAIN.branch))
    db.commit()
    current = replace(MAIN, revision_id=revision, draft_stamp="")
    with _error("stale_variant"):
        _set(store, generation=1)
    assert _read(store, current).state_of("test") == voted


def test_nontext_catalog_facts_fail_closed_without_exposing_raw_bytes(store):
    store.connection.execute(
        "UPDATE scryfall_card SET oracle_text=? WHERE oracle_id=?",
        (b"+1: Private malformed SQLite BLOB", DFC_PARENT),
    )
    store.connection.commit()
    with _error("card_unavailable"):
        _read(store)
    with _error("card_unavailable"):
        _set(store)
    assert _count(store) == 0


def test_manual_branch_cleanup_is_scoped_and_rename_cannot_silently_move_marks(store):
    _set(store)
    _set(store, expected=SIBLING)
    db = store.connection
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "UPDATE deck_branch SET branch='unapproved-rename' WHERE deck_id=? AND branch=?",
            (SIBLING.deck_id, SIBLING.branch),
        )
    db.rollback()
    assert _read(store, SIBLING).enabled == frozenset({"test"})
    db.execute(
        "DELETE FROM deck_branch WHERE deck_id=? AND branch=?", (SIBLING.deck_id, SIBLING.branch)
    )
    db.commit()
    assert _count(store) == 1 and _read(store).enabled == frozenset({"test"})
    with _error("variant_unavailable"):
        _read(store, SIBLING)


def test_absent_schema_never_bootstraps_from_read_or_write():
    blank = StudioStore.in_memory()
    try:
        _seed(blank, install=False)
        db = blank.connection
        before = list(db.execute("SELECT name FROM sqlite_master ORDER BY name"))
        with _error("store_unavailable"):
            _read(blank)
        with _error("store_unavailable"):
            _set(blank)
        assert list(db.execute("SELECT name FROM sqlite_master ORDER BY name")) == before
        assert not db.in_transaction
    finally:
        blank.close()


def test_writer_rollback_and_sanitized_sql_failure_do_not_change_scoped_rows(store):
    row = _set(store, marker="interesting")
    db = store.connection
    db.execute(
        f"CREATE TRIGGER forbid_marker BEFORE INSERT ON {TABLE} "
        "BEGIN SELECT RAISE(ABORT, 'synthetic private diagnostic'); END"
    )
    before = _snapshot(store)
    with _error("store_unavailable"):
        _set(store)
    assert not db.in_transaction
    assert _read(store).state_of("interesting") == row and _count(store) == 1
    assert _snapshot(store) == before


def test_use_inside_caller_transaction_refuses_without_committing_or_rolling_back(store):
    db = store.connection
    db.execute("BEGIN")
    db.execute("UPDATE deck SET name='inflight'")
    with _error("transaction_unavailable"):
        _read(store)
    with _error("transaction_unavailable"):
        _set(store)
    assert db.in_transaction
    assert {row[0] for row in db.execute("SELECT name FROM deck")} == {"inflight"}
    db.rollback()
    assert {row[0] for row in db.execute("SELECT name FROM deck")} == {"Fixture"}


@pytest.mark.parametrize("generation", [True, False, -1, 1 << 64, "0"])
def test_generation_is_a_finite_exact_integer_before_write(store, generation):
    with _error("invalid_marker_generation"):
        _set(store, generation=generation)
    assert _count(store) == 0


def test_durable_rows_and_single_transaction_block_a_competing_actual_sqlite_writer(tmp_path: Path):
    fixture = StudioStore.open(tmp_path)
    writer = sqlite3.connect(fixture.path, timeout=0)
    blocked = []
    try:
        _seed(fixture)
        before = _snapshot(fixture)

        def observe(sql):
            if sql.startswith(f"INSERT INTO {TABLE}"):
                assert fixture.connection.in_transaction
                try:
                    writer.execute("UPDATE deck_draft SET updated_at='never-committed'")
                except sqlite3.OperationalError as error:
                    blocked.append("locked" in str(error))
                else:
                    # No commit: distinguish immediate write reservation
                    # from a deferred read lock blocking only at COMMIT.
                    blocked.append(False)
                finally:
                    writer.rollback()

        fixture.connection.set_trace_callback(observe)
        assert _set(fixture).generation == 1
        fixture.connection.set_trace_callback(None)
        assert blocked == [True] and _snapshot(fixture) == before
    finally:
        writer.close()
        fixture.close()
    with closing(StudioStore.open(tmp_path)) as reopened:
        assert _read(reopened).enabled == frozenset({"test"}) and _count(reopened) == 1


def test_additive_preparation_at_existing_version_does_not_change_export(tmp_path):
    with closing(StudioStore.open(tmp_path)) as initial:
        _seed(initial, install=False)
        before = _snapshot(initial)
        version = initial.connection.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone()[0]
        with _error("store_unavailable"):
            _read(initial)
    with closing(StudioStore.open(tmp_path)) as reopened:
        assert _snapshot(reopened) == before
        assert (
            reopened.connection.execute(
                "SELECT value FROM meta WHERE key='schema_version'"
            ).fetchone()[0]
            == version
        )
        assert not _read(reopened).enabled
        assert TABLE not in state_export._TABLE_NAMES


def test_reopen_only_shows_active_current_eligible_parents_for_variant(store):
    assert not list_marks(store, expected=MAIN).cards
    _set(store, marker="test")
    _set(store, expected=SIBLING, marker="interesting")
    assert [row.card.oracle_id for row in list_marks(store, expected=MAIN).cards] == [DFC_PARENT]
    assert list_marks(store, expected=SIBLING).cards[0].enabled == frozenset({"interesting"})
    assert not list_marks(store, expected=OTHER_TAM).cards
    _set(store, generation=1, enabled=False)
    assert not list_marks(store, expected=MAIN).cards
    store.connection.execute(
        "UPDATE scryfall_card SET commander_legality='banned' WHERE oracle_id=?", (DFC_PARENT,)
    )
    store.connection.commit()
    assert not list_marks(store, expected=SIBLING).cards
    assert _count(store) == 3


def test_list_keyset_paginates_beyond_dormant_rows_without_exposing_other_variant(store):
    db = store.connection
    for i in range(1, 34):
        db.execute(
            f"INSERT INTO {TABLE} VALUES (?,?,?,?,?,?)",
            (MAIN.deck_id, MAIN.branch, f"10000000-0000-4000-8000-{i:012d}", "test", 1, 0),
        )
    db.commit()
    _set(store, expected=SIBLING)
    first = list_marks(store, expected=MAIN)
    assert not first.cards and first.next_after == "10000000-0000-4000-8000-000000000032"
    assert list_marks(store, expected=MAIN, after=first.next_after).next_after is None
    with _error("invalid_card"):
        list_marks(store, expected=MAIN, after="not-a-cursor")


def test_catalog_images_are_explicit_safe_existing_source_and_actual_card_identity(store):
    db = store.connection
    safe = "https://cards.scryfall.io/normal/test/front.jpg"
    for untrusted in (
        "https://other.invalid/img.jpg",
        "https://username@cards.scryfall.io/back.jpg",
        "https://cards.scryfall.io:1234/back.jpg",
        "https://cards.scryfall.io/normal/test/back\n.png",
        "https://[",
    ):
        db.execute(
            "UPDATE scryfall_card SET image_front=?, image_back=? WHERE oracle_id=?",
            (safe, untrusted, DFC_PARENT),
        )
        db.commit()
        selected = _read(store)
        assert selected.card.oracle_id == DFC_PARENT
        assert selected.card.name == "Fixture Front // Fixture Back"
        assert selected.card.image_front == safe and selected.card.image_back is None


def test_actual_api_requires_local_private_marker_and_reopens_three_separate_flags(tmp_path):
    from fastapi.testclient import TestClient

    from commander_lab.studio.web import create_app

    headers = {"X-Studio": "1"}
    with closing(StudioStore.open(tmp_path)) as seed:
        _seed(seed)
        before = _snapshot(seed)

    def scope(view):
        return {
            "deck_id": view.deck_id,
            "branch": view.branch,
            "revision_id": view.revision_id,
            "draft_stamp": view.draft_stamp,
        }

    with TestClient(create_app(tmp_path)) as client:
        endpoint = "/api/tam/shortlist"
        view = {**scope(MAIN), "oracle_id": DFC_PARENT}
        assert client.get(endpoint, params=view).status_code == 403
        assert (
            client.get(
                endpoint, params=view, headers={**headers, "host": "outside.invalid"}
            ).status_code
            == 403
        )
        assert (
            client.get(
                endpoint, params={**scope(CHULANE), "oracle_id": DFC_PARENT}, headers=headers
            ).status_code
            == 403
        )
        initial = client.get(endpoint, params=view, headers=headers)
        assert initial.status_code == 200 and initial.json()["states"][0]["generation"] == 0
        for marker in ("interesting", "test", "consider_buying"):
            request = {**view, "marker": marker, "enabled": True, "expected_generation": 0}
            if marker == "interesting":
                assert client.put(endpoint, json=request).status_code == 403
                assert (
                    client.put(
                        endpoint, json={**request, "enabled": "false"}, headers=headers
                    ).status_code
                    == 422
                )
            result = client.put(endpoint, json=request, headers=headers)
            assert result.status_code == 200
            assert result.json() == {"marker": marker, "enabled": True, "generation": 1}
            assert client.put(endpoint, json=request, headers=headers).status_code == 409
        reopened = client.get(endpoint, params=scope(MAIN), headers=headers)
        assert reopened.status_code == 200
        assert reopened.json()["cards"][0]["card"]["oracle_id"] == DFC_PARENT
        assert [x["enabled"] for x in reopened.json()["cards"][0]["states"]] == [True, True, True]
        assert client.get(endpoint, params=scope(SIBLING), headers=headers).json()["cards"] == []
        assert (
            client.get(endpoint, params={**view, "draft_stamp": ""}, headers=headers).status_code
            == 409
        )
    with closing(StudioStore.open(tmp_path)) as persisted:
        assert _snapshot(persisted) == before
        assert _count(persisted) == 3


def test_cache_reset_and_physical_backup_restore_keep_variant_local_markers(tmp_path):
    source_dir = tmp_path / "source-studio"
    restore_dir = tmp_path / "restored-studio"
    cache.invalidate()
    try:
        with closing(StudioStore.open(source_dir)) as original:
            _seed(original)
            assert cache.TABLE_GROUP[TABLE] is cache.Group.MARKS
            with cache.write(original, {cache.Group.MARKS}):
                assert _set(original, marker="consider_buying").generation == 1
            assert cache.counters()["* window_proven"] == 1
            assert (
                cache.cached(original, ("shortlist_durability_probe",), lambda: _count(original))
                == 1
            )
            assert cache.snapshot(original)
            cache.invalidate()
            assert cache.snapshot(original) == []
            before = _read(original)
            assert before.enabled == frozenset({"consider_buying"})
            assert not _read(original, SIBLING).enabled
            manifest = backup.create_backup(source_dir, tmp_path / "backups")
            backup_dir = manifest["backup_dir"]
            assert isinstance(backup_dir, str)
            assert (
                _set(original, marker="consider_buying", enabled=False, generation=1).generation
                == 2
            )
            assert not _read(original).enabled
        backup.restore_backup(backup_dir, restore_dir)
        with closing(StudioStore.open(restore_dir)) as restored:
            assert _read(restored) == before
            assert not _read(restored, SIBLING).enabled
            portable = tmp_path / "portable.json.gz"
            header = state_export.export_state(restored, portable)
            envelope = json.loads(gzip.decompress(portable.read_bytes()))
            assert envelope["format"] == state_export.FORMAT
            assert envelope["content"]["tables"]["deck"]
            assert TABLE not in envelope["content"]["tables"]
            assert TABLE not in header["rows"]
    finally:
        cache.invalidate()
