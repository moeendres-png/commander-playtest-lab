"""TAM Finder evidence uses authoritative local identity and does not mutate the Studio store."""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, catalog, tam_finder_evidence
from commander_lab.studio.store import DATABASE_NAME, DataClass
from commander_lab.studio.tam_import import (
    TAM_COMMANDER_NAME,
    import_tam_91,
    import_tam_edhrec_views,
)
from commander_lab.studio.tam_shortlist import VariantView
from commander_lab.studio.tam_shortlist_store import discovery_authority
from commander_lab.studio.web import create_app

ROOT = "/api/tam/planeswalker-"
TAM = str(UUID(int=1))
OTHER = str(UUID(int=2))
DFC = str(UUID(int=3))
ZERO = str(UUID(int=4))
UNKNOWN = str(UUID(int=5))
LOOKALIKE = str(UUID(int=6))
INEXACT = str(UUID(int=7))
FILLER = str(UUID(int=8))
SHARED = str(UUID(int=9))
UNOWNED = str(UUID(int=10))
AMBIGUOUS = str(UUID(int=11))
AMBIGUOUS_OTHER = str(UUID(int=12))
UNRESOLVED = str(UUID(int=13))
DFC_NAME = "Unrelated Front // Sole Walker"
SHARED_NAME = "Unrelated Front // Distinct Walker"
UNOWNED_NAME = "Unowned Exact Walker"
AMBIGUOUS_NAME = "Ambiguous Planeswalker"
MAIN = {"deck_id": "tam", "branch": "main", "revision_id": "tam-r1"}
_STAMP = "2026-12-10T10:00:00Z"


def _facts(folder: Path) -> Path:
    raw = folder.with_suffix(".jsonl")

    def record(name: str, oid: str, kind: str, text: str, **extra: object) -> dict[str, object]:
        return {
            "object": "card",
            "name": name,
            "oracle_id": oid,
            "id": oid,
            "type_line": kind,
            "oracle_text": text,
            "legalities": {"commander": "legal"},
            **extra,
        }

    walker, creature = "Legendary Planeswalker", "Legendary Creature"
    raw.write_text(
        "\n".join(
            map(
                json.dumps,
                [
                    record(TAM_COMMANDER_NAME, TAM, creature, "Choices."),
                    record("Chulane, Teller of Tales", OTHER, creature, "Creatures."),
                    record(
                        DFC_NAME,
                        DFC,
                        f"{creature} // {walker}",
                        "",
                        layout="transform",
                        card_faces=[
                            record("Unrelated Front", DFC, creature, "Starter."),
                            record("Sole Walker", DFC, walker, "+1: Draw."),
                        ],
                    ),
                    record(
                        SHARED_NAME,
                        SHARED,
                        f"{creature} // {walker}",
                        "",
                        layout="transform",
                        card_faces=[
                            record("Unrelated Front", SHARED, creature, "Another front."),
                            record("Distinct Walker", SHARED, walker, "0: Reassess."),
                        ],
                    ),
                    record("Synthetic Basic", FILLER, "Basic Land", ""),
                    record("Lookalike Public Name", LOOKALIKE, creature, "Not a walker."),
                    record(UNOWNED_NAME, UNOWNED, walker, "+1: Untap."),
                    record(AMBIGUOUS_NAME, AMBIGUOUS, walker, "0: Query."),
                    record(AMBIGUOUS_NAME, AMBIGUOUS_OTHER, walker, "0: Look."),
                    record("Exact Zero", ZERO, walker, "0: Tap."),
                    record("Not Listed", UNKNOWN, walker, "0: Draw."),
                    record("Inexact Zero", INEXACT, walker, "0: No exact inventory."),
                ],
            )
        ),
        encoding="utf-8",
    )
    store = StudioStore.open(folder)
    try:
        catalog.import_scryfall_oracle(store, raw)
        db = store.connection
        s = store.register_source(
            data_class=DataClass.ORIGINAL_SOURCE,
            title="Local synthetic",
            sha256="1" * 64,
            snapshot_date="2026-12-01",
        )
        later = store.register_source(
            data_class=DataClass.ORIGINAL_SOURCE,
            title="Separate synthetic",
            sha256="2" * 64,
            snapshot_date="2026-12-03",
        )
        for cid, oid, name in [
            ("tam-c", TAM, TAM_COMMANDER_NAME),
            ("other-c", OTHER, "Chulane, Teller of Tales"),
            ("reserved-dfc", DFC, "Unrelated Front // Sole Walker"),
            ("lookalike", LOOKALIKE, "Sole Walker"),
            ("zero-c", ZERO, "Exact Zero"),
            ("unknown-c", UNKNOWN, "Not Listed"),
            ("inexact-c", INEXACT, "Inexact Zero"),
        ]:
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                "VALUES (?, ?, ?, '', ?)",
                (cid, oid, name, s),
            )
        for card, count, reserve, exact in [
            ("reserved-dfc", 2, 2, 0),
            ("lookalike", 1, 0, 1),
            ("zero-c", 0, 0, 1),
            ("inexact-c", 0, 0, 2),
        ]:
            db.execute(
                "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, "
                "available_lower_bound, quantity_exact, source_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (card, count, count, reserve, count - reserve, exact, s),
            )
        for deck, comm in [("tam", "tam-c"), ("chulane", "other-c")]:
            rev = f"{deck}-r1"
            db.execute(
                "INSERT INTO deck(deck_id, name, created_at) VALUES (?, ?, 'now')", (deck, deck)
            )
            db.execute(
                "INSERT INTO deck_revision(revision_id, deck_id, deck_hash, created_at, source_id) "
                "VALUES (?, ?, ?, 'now', ?)",
                (rev, deck, rev, s),
            )
            db.execute(
                "INSERT INTO deck_branch(deck_id, branch, revision_id) VALUES (?, 'main', ?)",
                (deck, rev),
            )
            db.execute(
                "INSERT INTO deck_revision_card(revision_id, card_id, quantity, zone) "
                "VALUES (?, ?, 1, 'commander')",
                (rev, comm),
            )
        for deck, command, source, group, dup in [
            ("full-a", TAM_COMMANDER_NAME, s, "tam:active_91", None),
            ("full-b", TAM_COMMANDER_NAME, s, "tam:active_91", None),
            ("partial", TAM_COMMANDER_NAME, s, "tam:archived_test", None),
            ("other", "Chulane, Teller of Tales", s, "tam:active_91", None),
            ("duplicate", TAM_COMMANDER_NAME, s, "tam:active_91", "full-a"),
            ("later", TAM_COMMANDER_NAME, later, "tam:active_91", None),
        ]:
            db.execute(
                "INSERT INTO corpus_deck(deck_id, cohort, url, platform, play_group, tags, "
                "fingerprint, duplicate_of, legality_audit, source_id) "
                "VALUES (?, ?, '', 'local', '', '[]', '', ?, 'known', ?)",
                (deck, group, dup, source),
            )
            db.execute(
                "INSERT INTO commander_binding VALUES ('corpus_deck', ?, ?, 'test')",
                (deck, command),
            )
            db.execute("INSERT INTO corpus_cohort VALUES (?, ?)", (group, deck))
            db.execute(
                "INSERT INTO corpus_cohort VALUES (?, ?)",
                ("bracket:4" if deck == "full-a" else "bracket:5", deck),
            )
        for deck, name, oid, count, zone in [
            *[
                (deck, TAM_COMMANDER_NAME, TAM, 1, "commander")
                for deck in ("full-a", "full-b", "later", "partial", "duplicate")
            ],
            ("other", "Chulane, Teller of Tales", OTHER, 1, "commander"),
            ("full-a", DFC_NAME, DFC, 1, "main"),
            ("full-a", "Same ID alternate printing", DFC, 1, "main"),
            ("full-a", "Synthetic Basic", FILLER, 97, "main"),
            ("full-b", "Lookalike Public Name", LOOKALIKE, 1, "main"),
            ("full-b", "Sideboard only", DFC, 1, "sideboard"),
            ("full-b", "Synthetic Basic", FILLER, 98, "main"),
            ("later", "Synthetic Basic", FILLER, 99, "main"),
            ("other", "Exact identity other commander", DFC, 99, "main"),
            ("duplicate", "Exact duplicate deck", DFC, 99, "main"),
            ("partial", "Sole Walker", DFC, 1, "main"),
            ("partial", "No identified Oracle", None, 98, "main"),
        ]:
            db.execute(
                "INSERT INTO corpus_deck_card VALUES (?, ?, ?, ?, ?, 'normalized')",
                (deck, name, oid, count, zone),
            )
        for cohort, cid, n, denom, snap, commander in [
            ("tam:edhrec_view:known", "reserved-dfc", 3, 10, "2026-12-02", TAM_COMMANDER_NAME),
            ("tam:edhrec_view:zero", "reserved-dfc", 0, 9, None, TAM_COMMANDER_NAME),
            ("tam:edhrec_view:pct_only", "reserved-dfc", None, 10, None, TAM_COMMANDER_NAME),
            ("tam:edhrec_view:lookalike", "lookalike", 8, 10, None, TAM_COMMANDER_NAME),
            ("tam:edhrec_view:no_id", None, 9, 10, None, TAM_COMMANDER_NAME),
            ("tam:edhrec_view:other_cmd", "reserved-dfc", 9, 10, None, "Chulane, Teller of Tales"),
        ]:
            db.execute(
                "INSERT INTO commander_binding VALUES ('observation_cohort', ?, ?, 'test')",
                (cohort, commander),
            )
            db.execute(
                "INSERT INTO observation(card_id, card_name, metric, cohort, value, numerator, "
                "denominator, data_class, url, snapshot, source_id) "
                "VALUES (?, ?, 'inclusion_pct', ?, 80, ?, ?, 'OBSERVED_THEME', "
                "'https://example.invalid/private-source', ?, ?)",
                (
                    cid,
                    DFC_NAME if cid == "reserved-dfc" else "Sole Walker",
                    cohort,
                    n,
                    denom,
                    snap,
                    s,
                ),
            )
        db.commit()
    finally:
        store.close()
    return folder / DATABASE_NAME


@pytest.fixture
def local(tmp_path: Path) -> tuple[Path, Path]:
    folder = tmp_path / "synthetic-store"
    return folder, _facts(folder)


def test_scoped_exact_identity_and_provenance_neither_leak_nor_write(
    local: tuple[Path, Path],
) -> None:
    folder, path = local
    before = path.read_bytes()
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        public = client.get(
            ROOT + "abilities", params={"commander": TAM_COMMANDER_NAME, "q": "Sole Walker"}
        )
        assert public.status_code == 200
        assert public.json()["rows"] == [
            {"oracle_id": DFC, "face": "Sole Walker", "prefix": "plus", "text": "+1: Draw."}
        ]
        response = client.get(ROOT + "evidence", params={**MAIN, "oracle_id": DFC})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        found = response.json()
        assert found["oracle_id"] == DFC and found["ownership"] == "owned"
        assert not found["limited"]
        rows = {
            (r["cohort"], r["snapshot_date"]): (
                r["source"],
                r["status"],
                r["n"],
                r["total"],
                r["covered_decks"],
            )
            for r in found["inclusion"]
        }
        decklist, observation = "local_tam_decklists", "imported_edhrec_view"
        assert rows == {
            ("bracket:4", "2026-12-01"): (decklist, "recorded", 1, 1, 1),
            ("bracket:5", "2026-12-01"): (decklist, "lower_bound", 1, 2, 1),
            ("bracket:5", "2026-12-03"): (decklist, "recorded", 0, 1, 1),
            ("tam:active_91", "2026-12-01"): (decklist, "recorded", 1, 2, 2),
            ("tam:active_91", "2026-12-03"): (decklist, "recorded", 0, 1, 1),
            ("tam:archived_test", "2026-12-01"): (decklist, "lower_bound", 1, 1, 0),
            ("tam:edhrec_view:known", "2026-12-02"): (observation, "recorded", 3, 10, 10),
            ("tam:edhrec_view:zero", "2026-12-01"): (observation, "recorded", 0, 9, 9),
            ("tam:edhrec_view:pct_only", "2026-12-01"): (observation, "unknown", None, 10, None),
        }
        assert "https://" not in response.text and "reserved" not in response.text
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    ("oracle_id", "state"), [(ZERO, "not_owned"), (UNKNOWN, "unknown"), (INEXACT, "unknown")]
)
def test_exact_zero_distinct_from_missing_and_invalid(
    local: tuple[Path, Path], oracle_id: str, state: str
) -> None:
    with TestClient(create_app(local[0]), headers={"X-Studio": "1"}) as client:
        response = client.get(ROOT + "evidence", params={**MAIN, "oracle_id": oracle_id})
        assert response.status_code == 200 and response.json()["ownership"] == state


@pytest.mark.parametrize(
    "changes",
    [
        {"deck_id": "chulane", "revision_id": "chulane-r1"},
        {"revision_id": "old"},
        {"branch": "missing"},
        {"draft_stamp": "unseen"},
        {"oracle_id": TAM},
        {"oracle_id": LOOKALIKE},
    ],
)
def test_outside_confirmed_tam_and_finder_scope_denied(
    local: tuple[Path, Path], changes: dict[str, str]
) -> None:
    with TestClient(create_app(local[0]), headers={"X-Studio": "1"}) as client:
        response = client.get(ROOT + "evidence", params=({**MAIN, "oracle_id": DFC} | changes))
        assert response.status_code == 403
        assert "ownership" not in response.text


@pytest.mark.parametrize(
    ("quantity", "commander", "base", "stamp", "result"),
    [
        (1, "tam-c", "tam-r1", _STAMP, 200),
        (1, "tam-c", "tam-r1", "2026-12-09T10:00:00Z", 403),
        (1, "tam-c", "tam-r1", "", 403),
        (1, "other-c", "tam-r1", _STAMP, 403),
        (2, "tam-c", "tam-r1", _STAMP, 403),
        (True, "tam-c", "tam-r1", _STAMP, 403),
        (1, "tam-c", "chulane-r1", _STAMP, 403),
    ],
)
def test_server_draft_exact_scope_even_for_incomplete_tam(
    local: tuple[Path, Path], quantity: int, commander: str, base: str, stamp: str, result: int
) -> None:
    folder, _ = local
    store = StudioStore.open(folder)
    try:
        with store.connection as db:
            db.execute(
                "INSERT INTO deck_draft VALUES ('tam', 'main', ?, ?, ?)",
                (
                    json.dumps([{"zone": "commander", "card_id": commander, "quantity": quantity}]),
                    base,
                    _STAMP,
                ),
            )
    finally:
        store.close()
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        found = client.get(
            ROOT + "evidence", params={**MAIN, "oracle_id": DFC, "draft_stamp": stamp}
        )
        assert found.status_code == result


_COMMANDER_ROW = '{"zone":"commander","card_id":"tam-c","quantity":1}'


def _save_draft(folder: Path, cards: str, stamp: str = _STAMP) -> None:
    store = StudioStore.open(folder)
    try:
        with store.connection as db:
            db.execute(
                "INSERT INTO deck_draft VALUES ('tam', 'main', ?, 'tam-r1', ?)", (cards, stamp)
            )
    finally:
        store.close()


@pytest.mark.parametrize(
    ("cards", "stamp", "status"),
    [
        (f"[{_COMMANDER_ROW}]", _STAMP, 200),
        # a duplicate JSON key: the last value alone would look like a valid sole Tam
        ('[{"zone":"commander","card_id":"tam-c","quantity":2,"quantity":1}]', _STAMP, 403),
        (f'[{_COMMANDER_ROW},{{"zone":"main","card_id":"","quantity":1}}]', _STAMP, 403),
        (f'[{_COMMANDER_ROW},{{"zone":"main","card_id":"x","quantity":0}}]', _STAMP, 403),
        (f'[{_COMMANDER_ROW},{{"zone":"sideboard","card_id":"x","quantity":1}}]', _STAMP, 403),
        (f"[{_COMMANDER_ROW}]", "not-a-timestamp", 403),
    ],
)
def test_the_evidence_route_uses_the_strict_variant_authority(
    local: tuple[Path, Path], cards: str, stamp: str, status: int
) -> None:
    _save_draft(local[0], cards, stamp)
    with TestClient(create_app(local[0]), headers={"X-Studio": "1"}) as client:
        for route, params in (
            (ROOT + "evidence", {"oracle_id": DFC}),
            ("/api/tam/discovery", {}),
        ):
            found = client.get(route, params={**MAIN, "draft_stamp": stamp, **params})
            assert found.status_code == status, route


def test_each_route_keeps_its_status_for_a_wrong_deck_and_for_a_broken_store(
    local: tuple[Path, Path],
) -> None:
    folder, path = local
    view = {**MAIN, "draft_stamp": ""}
    wrong = {**view, "deck_id": "chulane", "revision_id": "chulane-r1"}
    stale = {**view, "revision_id": "old"}
    routes: list[tuple[str, dict[str, str], int]] = [
        (ROOT + "evidence", {"oracle_id": DFC}, 403),
        ("/api/tam/discovery", {}, 403),
        ("/api/tam/shortlist", {"oracle_id": DFC, "selection": "detail"}, 409),
    ]
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        for route, params, stale_status in routes:
            assert client.get(route, params={**wrong, **params}).status_code == 403, route
            assert client.get(route, params={**stale, **params}).status_code == stale_status, route
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("DROP TABLE deck_draft")
        for route, params, _ in routes:
            found = client.get(route, params={**view, **params})
            assert (found.status_code, found.json()["detail"]) == (503, "store_unavailable"), route


@pytest.mark.parametrize("with_draft", [False, True])
def test_saved_branch_revision_must_belong_to_same_deck(
    local: tuple[Path, Path], with_draft: bool
) -> None:
    store = StudioStore.open(local[0])
    try:
        db = store.connection
        stamp = _STAMP if with_draft else ""
        with db:
            if with_draft:
                db.execute(
                    "INSERT INTO deck_draft VALUES ('tam', 'main', ?, 'tam-r1', ?)",
                    (
                        json.dumps([{"zone": "commander", "card_id": "tam-c", "quantity": 1}]),
                        _STAMP,
                    ),
                )
        view = VariantView("tam", "main", "tam-r1", stamp)
        assert discovery_authority(db, view) == TAM

        # The schema checks the two foreign keys independently, not same-deck membership.
        with db:
            db.execute("UPDATE deck_revision SET deck_id = 'chulane' WHERE revision_id = 'tam-r1'")
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        with pytest.raises(tam_finder_evidence.ScopeError):
            discovery_authority(db, view)
    finally:
        store.close()


def test_missing_store_and_bounded_corpus_do_not_invent_zero(
    tmp_path: Path, local: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "missing"
    with TestClient(create_app(missing), headers={"X-Studio": "1"}) as client:
        assert client.get(ROOT + "evidence", params={**MAIN, "oracle_id": DFC}).status_code == 503
    assert not missing.exists()
    monkeypatch.setattr(tam_finder_evidence, "_MAX_DECKS", 1)
    with TestClient(create_app(local[0]), headers={"X-Studio": "1"}) as client:
        found = client.get(ROOT + "evidence", params={**MAIN, "oracle_id": DFC}).json()
        assert found["limited"] and {row["source"] for row in found["inclusion"]} == {
            "imported_edhrec_view"
        }


def test_private_evidence_requires_local_studio_marker(local: tuple[Path, Path]) -> None:
    with TestClient(create_app(local[0])) as client:
        assert (
            client.get(ROOT + "abilities", params={"commander": TAM_COMMANDER_NAME}).status_code
            == 200
        )
        found = client.get(ROOT + "evidence", params={**MAIN, "oracle_id": DFC})
        assert found.status_code == 403 and found.json()["detail"] == "missing request marker"


def test_exact_zero_with_another_unmeasured_identity_row_remains_unknown(
    local: tuple[Path, Path],
) -> None:
    folder, path = local
    store = StudioStore.open(folder)
    try:
        with store.connection as db:
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                "SELECT 'another-zero-printing', oracle_id, oracle_name, color_identity, source_id "
                "FROM card WHERE card_id = 'zero-c'"
            )
    finally:
        store.close()
    before = path.read_bytes()
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        found = client.get(ROOT + "evidence", params={**MAIN, "oracle_id": ZERO})
        assert found.status_code == 200 and found.json()["ownership"] == "unknown"
    assert path.read_bytes() == before


def test_foreign_variant_refuses_before_reading_ownership_or_cohorts(
    local: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    def must_not_read(*_args: object) -> None:
        pytest.fail("an unauthorized request must not read evidence")

    monkeypatch.setattr(tam_finder_evidence, "_decklists", must_not_read)
    monkeypatch.setattr(tam_finder_evidence, "_observations", must_not_read)
    monkeypatch.setattr(tam_finder_evidence, "_ownership", must_not_read)
    with TestClient(create_app(local[0]), headers={"X-Studio": "1"}) as client:
        found = client.get(
            ROOT + "evidence",
            params=MAIN | {"deck_id": "chulane", "revision_id": "chulane-r1", "oracle_id": DFC},
        )
        assert found.status_code == 403


def _csv(path: Path, headings: tuple[str, ...], rows: list[tuple[object, ...]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headings)
        writer.writerows(rows)
    return path


def _evidence(client: TestClient, oracle_id: str) -> dict:
    reply = client.get(ROOT + "evidence", params=MAIN | {"oracle_id": oracle_id})
    assert reply.status_code == 200
    return reply.json()


def _import_tam_deck(
    folder: Path,
    tmp_path: Path,
    commanders: tuple[tuple[str, int], ...],
    main: tuple[tuple[str, int, str], ...],
    *,
    deck: str = "synthetic-imported-deck",
) -> dict[str, str]:
    main_cards = {
        "filler": ("Synthetic Basic", FILLER),
        "walker": (DFC_NAME, DFC),
        "unresolved": ("Unknown canonical identity", UNRESOLVED),
        "wrong-walker-name": (DFC_NAME, OTHER),
        "wrong-walker-id": ("Chulane, Teller of Tales", DFC),
        "ambiguous-walker": (AMBIGUOUS_NAME, AMBIGUOUS),
        "unknown-walker-alias": ("Unlisted source alias", DFC),
    }
    commander_cards = {
        "tam": (TAM_COMMANDER_NAME, TAM),
        "wrong-id": (TAM_COMMANDER_NAME, OTHER),
        "missing-id": (TAM_COMMANDER_NAME, ""),
        "other": ("Chulane, Teller of Tales", OTHER),
        "bad-label": ("Malformed commander label", TAM),
    }
    register = _csv(
        tmp_path / "synthetic-private-register.csv",
        ("deck_id", "date", "original_url"),
        [(deck, "2026-12-01", "https://example.invalid/private-corpus-deck")],
    )
    mainboard = _csv(
        tmp_path / "synthetic-mainboard.csv",
        ("deck_id", "canonical_name", "oracle_id", "quantity", "section"),
        [(deck, *main_cards[name], qty, section) for name, qty, section in main],
    )
    commander = _csv(
        tmp_path / "synthetic-commander.csv",
        ("deck_id", "commander_name", "oracle_id", "quantity"),
        [(deck, *commander_cards[name], qty) for name, qty in commanders],
    )
    with closing(StudioStore.open(folder)) as store:
        summary = import_tam_91(store, register, mainboard, commander)
        source = summary["sources"]["register"]
        assert (
            store.connection.execute(
                "SELECT commander_name FROM commander_binding WHERE kind = 'corpus_deck' AND key = ?",
                (deck,),
            ).fetchone()[0]
            == TAM_COMMANDER_NAME
        )
    return source


@pytest.mark.parametrize(
    ("commanders", "main", "reported", "coverage"),
    [
        pytest.param(
            (("tam", 1),),
            (("filler", 98, "main"), ("walker", 1, "main")),
            ("recorded", 1),
            1,
            id="complete-confirmed-hit",
        ),
        pytest.param(
            (("tam", 1),),
            (("filler", 99, "main"), ("walker", 1, "companion"), ("walker", 1, "sideboard")),
            ("recorded", 0),
            1,
            id="complete-confirmed-absence-main-only",
        ),
        pytest.param(
            (),
            (("filler", 100, "main"),),
            ("unknown", None),
            0,
            id="missing-commander-is-not-absence",
        ),
        pytest.param(
            (),
            (("filler", 99, "main"), ("walker", 1, "main")),
            ("unknown", None),
            0,
            id="missing-commander-does-not-prove-tam-hit",
        ),
        pytest.param(
            (("wrong-id", 1),),
            (("filler", 98, "main"), ("walker", 1, "main")),
            ("unknown", None),
            0,
            id="wrong-oracle-with-tam-label",
        ),
        pytest.param(
            (("missing-id", 1),),
            (("filler", 99, "main"),),
            ("unknown", None),
            0,
            id="missing-oracle-with-tam-label",
        ),
        pytest.param(
            (("tam", 1), ("other", 1)),
            (("filler", 97, "main"), ("walker", 1, "main")),
            ("unknown", None),
            0,
            id="second-commander-is-not-tam-hit",
        ),
        pytest.param(
            (("tam", 1), ("other", 0)),
            (("filler", 99, "main"),),
            ("unknown", None),
            0,
            id="nonpositive-extra-commander-still-ambiguous",
        ),
        pytest.param(
            (("tam", 1), ("bad-label", 1)),
            (("filler", 98, "main"),),
            ("unknown", None),
            0,
            id="same-oracle-extra-malformed-commander-label",
        ),
        pytest.param(
            (("tam", 1), ("tam", 1)),
            (("filler", 98, "main"),),
            ("unknown", None),
            0,
            id="repeated-commander-total-two",
        ),
        pytest.param(
            (("tam", 1),),
            (("filler", 97, "main"), ("walker", 1, "main"), ("unresolved", 1, "main")),
            ("lower_bound", 1),
            0,
            id="unresolved-main-identity-lower-bound",
        ),
        pytest.param(
            (("tam", 1),),
            (("filler", 99, "main"), ("walker", 0, "main")),
            ("unknown", None),
            0,
            id="malformed-main-does-not-prove-absence",
        ),
        pytest.param(
            (("tam", 1),),
            (("filler", 97, "main"), ("walker", 1, "main")),
            ("lower_bound", 1),
            0,
            id="confirmed-tam-incomplete-list",
        ),
    ],
)
def test_tam_decklist_evidence_uses_real_importer_structure(
    local: tuple[Path, Path],
    tmp_path: Path,
    commanders: tuple[tuple[str, int], ...],
    main: tuple[tuple[str, int, str], ...],
    reported: tuple[str, int | None],
    coverage: int,
) -> None:
    folder, path = local
    source = _import_tam_deck(folder, tmp_path, commanders, main)
    before = path.read_bytes()
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        evidence = _evidence(client, DFC)
        snapshots = [
            row
            for row in evidence["inclusion"]
            if row["cohort"] == "tam:active_91" and row["snapshot_date"] == "2026-12-01"
        ]
        assert len(snapshots) == 2
        fresh = next(row for row in snapshots if row["total"] == 1)
        assert (fresh["status"], fresh["n"]) == reported
        assert fresh["covered_decks"] == coverage
        visible = json.dumps(evidence)
        for secret in (
            source["file"],
            source["source_id"],
            source["sha256"],
            "synthetic-imported-deck",
            "https://",
        ):
            assert secret not in visible
    assert path.read_bytes() == before


def test_same_cohort_and_date_have_distinct_opaque_references(
    local: tuple[Path, Path], tmp_path: Path
) -> None:
    folder, path = local
    source = _import_tam_deck(folder, tmp_path, (("tam", 1),), (("filler", 99, "main"),))
    before = path.read_bytes()
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:

        def same_day(oracle: str) -> list[dict]:
            return [
                row
                for row in _evidence(client, oracle)["inclusion"]
                if row["cohort"] == "tam:active_91" and row["snapshot_date"] == "2026-12-01"
            ]

        snapshots = same_day(DFC)
        refs = {row["total"]: row["snapshot_ref"] for row in snapshots}
        assert set(refs) == {1, 2} and len(set(refs.values())) == 2
        assert all(re.fullmatch(r"[0-9a-f]{16}", ref) for ref in refs.values())
        assert source["source_id"].removeprefix("src:") not in refs.values()
        assert same_day(DFC) == snapshots
        assert {row["total"]: row["snapshot_ref"] for row in same_day(UNOWNED)} == refs
    assert path.read_bytes() == before


def test_legacy_source_without_registered_digest_gets_no_reference(
    local: tuple[Path, Path],
) -> None:
    folder, _ = local
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        db.execute(
            "UPDATE source SET sha256 = 'private-filename-canary.csv' WHERE sha256 = ?", ("2" * 64,)
        )
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        evidence = _evidence(client, DFC)
        legacy = next(
            row
            for row in evidence["inclusion"]
            if row["cohort"] == "tam:active_91" and row["snapshot_date"] == "2026-12-03"
        )
        assert legacy["snapshot_ref"] is None
        assert (legacy["status"], legacy["n"], legacy["total"]) == ("recorded", 0, 1)
        assert "private-filename-canary.csv" not in json.dumps(evidence)


def _import_edhrec(
    folder: Path, tmp_path: Path, rows: list[tuple[str, str, int, int]]
) -> dict[str, tuple[str | None, str]]:
    source = _csv(
        tmp_path / "synthetic-edhrec-metadata.csv",
        ("view", "deck_denominator", "source_url"),
        [
            (view, total, "https://example.invalid/private-edhrec-source")
            for view, _, _, total in rows
        ],
    )
    cardrecs = _csv(
        tmp_path / "synthetic-edhrec-2026-12-04.csv",
        ("view", "card_name", "num_decks", "denominator"),
        [tuple(row) for row in rows],
    )
    with closing(StudioStore.open(folder)) as store:
        result = import_tam_edhrec_views(store, source, cardrecs)
        assert result["observations_written"] == len(rows)
        return {
            row[0].removeprefix("tam:edhrec_view:"): (row[1], row[2])
            for row in store.connection.execute(
                "SELECT cohort, card_id, card_name FROM observation WHERE source_id = ? "
                "AND metric = 'inclusion_pct'",
                (result["sources"]["cardrecs_csv"]["source_id"],),
            )
        }


def _views(client: TestClient, oracle_id: str) -> dict[str, tuple[str, int | None, int | None]]:
    return {
        row["cohort"].removeprefix("tam:edhrec_view:"): (row["status"], row["n"], row["total"])
        for row in _evidence(client, oracle_id)["inclusion"]
        if row["source"] == "imported_edhrec_view"
    }


def test_real_edhrec_unowned_canonical_name_and_recorded_zero(
    local: tuple[Path, Path], tmp_path: Path
) -> None:
    folder, path = local
    imported = _import_edhrec(
        folder,
        tmp_path,
        [
            ("exact_without_card_id", UNOWNED_NAME, 6, 11),
            ("exact_zero_without_card_id", UNOWNED_NAME, 0, 9),
        ],
    )
    assert imported == {
        "exact_without_card_id": (None, UNOWNED_NAME),
        "exact_zero_without_card_id": (None, UNOWNED_NAME),
    }
    before = path.read_bytes()
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        assert _views(client, UNOWNED) == {
            "exact_without_card_id": ("recorded", 6, 11),
            "exact_zero_without_card_id": ("recorded", 0, 9),
        }
        response = _evidence(client, UNOWNED)
        assert response["ownership"] == "unknown"
        assert {
            row["snapshot_date"]
            for row in response["inclusion"]
            if row["source"] == "imported_edhrec_view"
        } == {"2026-12-04"}
        assert "private-edhrec-source" not in json.dumps(response)
    assert path.read_bytes() == before


def test_real_edhrec_shared_front_fallback_never_relabels_the_canonical_parent(
    local: tuple[Path, Path], tmp_path: Path
) -> None:
    folder, _ = local
    imported = _import_edhrec(
        folder,
        tmp_path,
        [("shared_front_b", SHARED_NAME, 4, 10)],
    )
    # The importer actually wrote A's local FK for the exact full public name of B.
    assert imported["shared_front_b"] == ("reserved-dfc", SHARED_NAME)
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        assert "shared_front_b" not in _views(client, DFC)
        assert _views(client, SHARED)["shared_front_b"] == ("recorded", 4, 10)


def test_real_edhrec_excludes_faces_aliases_and_conflicting_exact_name_mappings(
    local: tuple[Path, Path], tmp_path: Path
) -> None:
    folder, _ = local
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        for key, oracle, name in [
            ("alias-for-walker", DFC, "Collection-only walker alias"),
            ("colliding-full-name", OTHER, UNOWNED_NAME),
            ("ambiguous-linked-row", AMBIGUOUS, AMBIGUOUS_NAME),
        ]:
            db.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
                "SELECT ?, ?, ?, '', source_id FROM card WHERE card_id = 'reserved-dfc'",
                (key, oracle, name),
            )
    imported = _import_edhrec(
        folder,
        tmp_path,
        [
            ("just_front", "Unrelated Front", 5, 10),
            ("just_back", "Sole Walker", 7, 10),
            ("collection_alias", "Collection-only walker alias", 8, 10),
            ("conflicting_exact_mapping", UNOWNED_NAME, 3, 10),
            ("ambiguous_oracle_name", AMBIGUOUS_NAME, 9, 10),
        ],
    )
    assert imported == {
        "just_front": (None, "Unrelated Front"),
        "just_back": ("lookalike", "Sole Walker"),
        "collection_alias": ("alias-for-walker", "Collection-only walker alias"),
        "conflicting_exact_mapping": ("colliding-full-name", UNOWNED_NAME),
        "ambiguous_oracle_name": ("ambiguous-linked-row", AMBIGUOUS_NAME),
    }
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        # The bare ambiguous front-face row surfaces as unknown for both
        # cards sharing that face, never as a recorded count for either.
        assert _views(client, DFC)["just_front"] == ("unknown", None, 10)
        assert set(_views(client, DFC)) == {"known", "zero", "pct_only", "just_front"}
        assert _views(client, SHARED) == {"just_front": ("unknown", None, 10)}
        assert not _views(client, UNOWNED)
        assert not _views(client, AMBIGUOUS)
        assert not _views(client, AMBIGUOUS_OTHER)


def test_real_edhrec_unexplained_conflicting_link_is_not_attributed(
    local: tuple[Path, Path], tmp_path: Path
) -> None:
    folder, _ = local
    imported = _import_edhrec(folder, tmp_path, [("unexplained_conflict", UNOWNED_NAME, 5, 10)])
    assert imported["unexplained_conflict"] == (None, UNOWNED_NAME)
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        db.execute(
            "UPDATE observation SET card_id = 'reserved-dfc' WHERE cohort = ?",
            ("tam:edhrec_view:unexplained_conflict",),
        )
    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        assert "unexplained_conflict" not in _views(client, DFC)
        assert "unexplained_conflict" not in _views(client, UNOWNED)


@pytest.mark.parametrize(
    ("main", "stored", "oracle", "expected"),
    [
        pytest.param(
            (("filler", 98, "main"), ("wrong-walker-name", 1, "main")),
            (DFC_NAME, OTHER),
            DFC,
            ("unknown", None, 0),
            id="known-walker-name-with-wrong-id-cannot-prove-zero",
        ),
        pytest.param(
            (("filler", 98, "main"), ("wrong-walker-id", 1, "main")),
            ("Chulane, Teller of Tales", DFC),
            DFC,
            ("unknown", None, 0),
            id="known-other-name-with-walker-id-cannot-add-hit",
        ),
        pytest.param(
            (("filler", 98, "main"), ("ambiguous-walker", 1, "main")),
            (AMBIGUOUS_NAME, AMBIGUOUS),
            AMBIGUOUS,
            ("unknown", None, 0),
            id="ambiguous-full-name-cannot-add-hit",
        ),
        pytest.param(
            (("filler", 98, "main"), ("unknown-walker-alias", 1, "main")),
            ("Unlisted source alias", DFC),
            DFC,
            ("recorded", 1, 1),
            id="unknown-alias-with-proven-oracle-id-is-not-contradictory",
        ),
        pytest.param(
            (("filler", 97, "main"), ("walker", 1, "main"), ("wrong-walker-id", 1, "main")),
            ("Chulane, Teller of Tales", DFC),
            DFC,
            ("lower_bound", 1, 0),
            id="one-contradiction-does-not-hide-another-exact-hit",
        ),
    ],
)
def test_real_tam_import_main_names_must_not_contradict_oracle(
    local: tuple[Path, Path],
    tmp_path: Path,
    main: tuple[tuple[str, int, str], ...],
    stored: tuple[str, str],
    oracle: str,
    expected: tuple[str, int | None, int],
) -> None:
    folder, path = local
    _import_tam_deck(folder, tmp_path, (("tam", 1),), main)
    with closing(StudioStore.open(folder)) as store:
        raw = store.connection.execute(
            "SELECT card_name, oracle_id FROM corpus_deck_card WHERE deck_id = ? "
            "AND section = 'main' AND card_name = ?",
            ("synthetic-imported-deck", stored[0]),
        ).fetchone()
        assert tuple(raw) == stored  # The real importer did not discard/reconcile the pair.
    before = path.read_bytes()

    def snapshot(client: TestClient, candidate: str) -> dict:
        return next(
            row
            for row in _evidence(client, candidate)["inclusion"]
            if row["cohort"] == "tam:active_91"
            and row["snapshot_date"] == "2026-12-01"
            and row["total"] == 1
        )

    with TestClient(create_app(folder), headers={"X-Studio": "1"}) as client:
        found = snapshot(client, oracle)
        assert (found["status"], found["n"], found["covered_decks"]) == expected
        assert snapshot(client, oracle) == found
        assert snapshot(client, UNOWNED)["snapshot_ref"] == found["snapshot_ref"]
    assert path.read_bytes() == before
