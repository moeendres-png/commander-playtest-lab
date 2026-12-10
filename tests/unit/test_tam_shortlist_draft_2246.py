"""One exact shortlisted Oracle card into a local TAM working draft, never a revision."""

import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore
from commander_lab.studio.web import create_app
from tests.unit.test_studio_tam_finder_evidence import (
    DFC,
    DFC_NAME,
    MAIN,
    SHARED,
    SHARED_NAME,
    TAM,
    UNOWNED,
    _facts,
)

SHORTLIST = "/api/tam/shortlist"
ADD = SHORTLIST + "/draft"
DRAFT = "/api/decks/tam/branches/main/draft"
HEADERS = {"X-Studio": "1"}
STAMP = "2026-12-10T00:00:00Z"
VIEW = {**MAIN, "draft_stamp": STAMP}
CARD = {**VIEW, "oracle_id": DFC}
CARDS = [
    {"card_id": "tam-c", "zone": "commander", "quantity": 1},
    {"card_id": "lookalike", "zone": "main", "quantity": 1},
]


def prepare(folder):
    """Native HTTP fixture with only synthetic local inventory and incomplete drafts."""
    path = _facts(folder)
    with closing(StudioStore.open(folder)) as store, store.connection as db:
        db.execute(
            "INSERT INTO inventory SELECT card_id,1,1,0,1,1,NULL,NULL,source_id "
            "FROM card WHERE card_id IN ('tam-c', 'other-c')"
        )
        db.execute(
            "UPDATE inventory SET reserved=1,available_lower_bound=1 WHERE card_id='reserved-dfc'"
        )
        db.execute("INSERT INTO deck_branch VALUES ('tam','sibling','tam-r1')")
        db.executemany(
            "INSERT INTO deck_draft VALUES ('tam',?,?,'tam-r1',?)",
            [(branch, json.dumps(CARDS), STAMP) for branch in ("main", "sibling")],
        )
    return path


@pytest.fixture
def local(tmp_path):
    folder = tmp_path / "synthetic"
    path = prepare(folder)
    with TestClient(create_app(folder)) as client:
        yield client, path


def _mark(client, **fields):
    response = client.put(
        SHORTLIST,
        json={**CARD, "marker": "test", "enabled": True, "expected_generation": 0, **fields},
        headers=HEADERS,
    )
    assert response.status_code == 200
    return response.json()


def _add(client, **fields):
    return client.post(ADD, json={**CARD, **fields}, headers=HEADERS)


def _protected(path):
    with closing(sqlite3.connect(path)) as db:
        return {
            table: db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
            for table in (
                "deck",
                "deck_branch",
                "deck_revision",
                "deck_revision_card",
                "inventory",
                "tam_shortlist_marker_event",
                "card_mark",
                "tam_cardmarket_guide",
                "tam_cardmarket_guide_snapshot",
            )
        } | {
            "sibling_drafts": db.execute(
                "SELECT * FROM deck_draft WHERE branch != 'main'"
            ).fetchall()
        }


def test_only_explicit_add_writes_and_keeps_draft_edits_mark_and_revision(local):
    client, path = local
    before = client.get(DRAFT).json()["draft"]
    opened = client.get(SHORTLIST, params={**CARD, "selection": "detail"}, headers=HEADERS).json()
    assert opened["card"]["oracle_id"] == DFC
    assert _add(client).json() == {"detail": "card_not_shortlisted"}
    marked = _mark(client)
    assert marked["generation"] == 1
    assert client.get(DRAFT).json()["draft"] == before
    untouched = _protected(path)
    assert client.post(ADD, json=CARD).status_code == 403
    assert (
        client.post(ADD, json=CARD, headers={**HEADERS, "Host": "invalid.example"}).status_code
        == 403
    )

    done = _add(client)
    assert done.status_code == 200, done.text
    result = done.json()
    assert {k: result[k] for k in MAIN} == MAIN
    assert (result["oracle_id"], result["card_id"], result["quantity"], result["deck_cards"]) == (
        DFC,
        "reserved-dfc",
        1,
        3,
    )
    after = client.get(DRAFT).json()["draft"]
    assert result["draft_stamp"] == after["updated_at"] != STAMP
    assert after["base_revision_id"] == before["base_revision_id"]
    assert after["cards"] == [*CARDS, {"card_id": "reserved-dfc", "zone": "main", "quantity": 1}]
    assert _protected(path) == untouched
    deck = next(row for row in client.get("/api/decks").json() if row["deck_id"] == "tam")
    assert next(row for row in deck["branches"] if row["branch"] == "main")["has_draft"]

    assert _add(client).json() == {"detail": "stale_variant"}
    duplicate = _add(client, draft_stamp=result["draft_stamp"])
    assert (duplicate.status_code, duplicate.json()) == (409, {"detail": "already_in_draft"})
    assert client.get(DRAFT).json()["draft"] == after


def test_identical_retries_cannot_both_pass_the_draft_stamp_compare(local):
    client, path = local
    _mark(client)
    untouched = _protected(path)
    with ThreadPoolExecutor(max_workers=2) as pool:
        answers = list(pool.map(lambda _: _add(client), (1, 2)))
    assert sorted(response.status_code for response in answers) == [200, 409]
    assert next(response for response in answers if response.status_code == 409).json() == {
        "detail": "stale_variant"
    }
    assert len(client.get(DRAFT).json()["draft"]["cards"]) == 3
    assert _protected(path) == untouched


def test_sibling_stale_revision_and_changed_draft_all_fail_closed(local):
    client, path = local
    _mark(client)
    for fields, code in [
        ({"branch": "sibling"}, "card_not_shortlisted"),
        (
            {"deck_id": "chulane", "revision_id": "chulane-r1", "draft_stamp": ""},
            "variant_unavailable",
        ),
        ({"revision_id": "tam-old"}, "stale_variant"),
        ({"draft_stamp": ""}, "stale_variant"),
        ({"oracle_id": f"scryfall:{DFC}"}, None),
        ({"card_id": "lookalike", "delta": 1}, None),
        ({"oracle_id": [DFC, SHARED]}, None),
    ]:
        saved = path.read_bytes()
        reply = _add(client, **fields)
        if code:
            assert reply.status_code in {403, 409}
            assert reply.json() == {"detail": code}
        else:
            assert reply.status_code == 422
        assert path.read_bytes() == saved

    local_edit = client.put(
        DRAFT,
        json={
            "cards": CARDS[:1],
            "base_revision_id": MAIN["revision_id"],
            "expected_updated_at": STAMP,
            "expected_base_revision_id": MAIN["revision_id"],
            "check_conflict": True,
        },
        headers=HEADERS,
    )
    assert local_edit.status_code == 200
    saved = path.read_bytes()
    assert _add(client).json() == {"detail": "stale_variant"}
    assert path.read_bytes() == saved


def test_same_oracle_in_draft_is_duplicate_even_under_another_local_id(local):
    client, path = local
    _mark(client)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "UPDATE deck_draft SET cards=? WHERE deck_id='tam' AND branch='main'",
            (json.dumps([*CARDS, {"card_id": f"scryfall:{DFC}", "zone": "main", "quantity": 1}]),),
        )
    saved = path.read_bytes()
    response = _add(client)
    assert (response.status_code, response.json()) == (409, {"detail": "already_in_draft"})
    assert path.read_bytes() == saved


def test_unshortlisted_or_no_longer_marked_unknown_and_validation_errors_write_nothing(local):
    client, path = local
    _mark(client)
    _mark(client, oracle_id=UNOWNED)
    _mark(client, oracle_id=SHARED)
    _mark(client, oracle_id=SHARED, enabled=False, expected_generation=1)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE inventory SET available_lower_bound=0 WHERE card_id='reserved-dfc'")
    saved = path.read_bytes()
    assert _add(client, oracle_id=SHARED).json() == {"detail": "card_not_shortlisted"}
    assert _add(client, oracle_id=UNOWNED).json() == {"detail": "draft_card_not_collected"}
    reserved = _add(client)
    assert reserved.status_code == 409
    assert "keine freie Kopie" in reserved.json()["detail"]
    assert path.read_bytes() == saved

    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE scryfall_card SET color_identity='R' WHERE oracle_id=?", (DFC,))
        db.execute("UPDATE scryfall_card SET color_identity='U' WHERE oracle_id=?", (TAM,))
    saved = path.read_bytes()
    wrong_color = _add(client)
    assert wrong_color.status_code == 409
    assert "Farbidentität" in wrong_color.json()["detail"]
    assert path.read_bytes() == saved


def test_saved_only_variant_creates_working_draft_and_invalidates_the_deck_index(local):
    client, path = local
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("DELETE FROM deck_draft WHERE deck_id='tam' AND branch='main'")

    def index_row():
        decks = client.get("/api/decks").json()
        return next(
            b
            for d in decks
            if d["deck_id"] == "tam"
            for b in d["branches"]
            if b["branch"] == "main"
        )

    assert not index_row()["has_draft"]
    _mark(client, draft_stamp="")
    assert client.get(DRAFT).json()["draft"] is None
    assert _add(client, draft_stamp="").status_code == 200
    assert index_row()["has_draft"]
    assert client.get(DRAFT).json()["draft"]["base_revision_id"] == MAIN["revision_id"]


def test_database_write_failure_rolls_back_without_claiming_success(local):
    client, path = local
    _mark(client)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TRIGGER test_fail_draft BEFORE UPDATE ON deck_draft "
            "BEGIN SELECT RAISE(ABORT, 'fixture write failure'); END"
        )
    saved = path.read_bytes()
    response = _add(client)
    assert (response.status_code, response.json()) == (503, {"detail": "store_unavailable"})
    assert path.read_bytes() == saved


def test_browser_request_adapter_never_applies_a_late_or_incomplete_acknowledgement():
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not available")
    static = (
        Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static/tam_shortlist.js"
    )
    script = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const add = vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8") + "\nStudioTamShortlist.addDraftCard");
const target = {deck_id:"tam", branch:"current", revision_id:"r1", draft_stamp:"", epoch:1};
const oracle = "00000000-0000-0000-0000-000000000003";
const response = {draft:true, deck_id:"tam", branch:"current", revision_id:"r1", oracle_id:oracle,
  draft_stamp:"2026-12-10T00:00:00.000001Z", deck_cards:3, quantity:1, card_id:"local"};
let scope, receive, sent, applied;
const options = {
  scope: () => scope, hasCard:(id, who) => id==="local" && who===oracle, count:() => 2,
  api: (url, method, data) => {
    sent.push([url, method, Object.fromEntries(Object.entries(data))]);
    return new Promise((resolve, reject)=> { receive = {resolve,reject}; });
  },
  apply:(...args)=>applied.push(args),
};
const begin = () => {
  scope = {...target}; applied = []; sent = [];
  return add(options, target, oracle);
};
(async () => {
  let promise = begin();
  assert.deepEqual(sent, [["/api/tam/shortlist/draft","POST",{
    deck_id:"tam",branch:"current",revision_id:"r1",draft_stamp:"",oracle_id:oracle
  }]]);
  receive.resolve(response);
  assert.equal(await promise, true);
  assert.deepEqual(applied, [["local", response.draft_stamp]]);
  for (const change of [{branch:"sibling"}, {deck_id:"other"}, {revision_id:"r2"},
    {draft_stamp:response.draft_stamp}, {epoch:2}, null]) {
    promise = begin();
    scope = change && {...target, ...change};
    receive.resolve(response);
    assert.equal(await promise, false);
    assert.deepEqual(applied, []);
  }
  for (const change of [{branch:"sibling"}, {oracle_id:"another"}, {draft_stamp:""},
    {quantity:2}, {deck_cards:4}, {card_id:"unknown"}, {draft:false}]) {
    promise = begin();
    receive.resolve({...response, ...change});
    await assert.rejects(promise);
    assert.deepEqual(applied, []);
  }
  promise = begin();
  receive.reject(new Error("network"));
  await assert.rejects(promise, /network/);
  assert.deepEqual(applied, []);
  scope = {...target, epoch:3};
  sent = [];
  assert.equal(await add(options, target, oracle), false);
  assert.deepEqual(sent, []);
  console.log("TAM draft adapter checks complete");
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    completed = subprocess.run(
        [node, "-e", script, str(static)], check=False, capture_output=True, text=True, timeout=15
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "TAM draft adapter checks complete"


@pytest.mark.parametrize(
    ("owned", "reserved", "free", "exact"),
    [(0, 0, 1, 1), (0, 0, 1, 0), (1, 1, 1, 1), (1, 0, 2, 1)],
    ids=("exact-zero", "inexact-zero", "all-reserved", "overreported-free"),
)
def test_inconsistent_or_unproven_collection_count_never_authorizes_an_add(
    local, owned, reserved, free, exact
):
    client, path = local
    _mark(client)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "UPDATE inventory SET owned_lower_bound=?, reserved=?, available_lower_bound=?, "
            "quantity_exact=? WHERE card_id='reserved-dfc'",
            (owned, reserved, free, exact),
        )
    before = path.read_bytes()
    response = _add(client)
    assert (response.status_code, response.json()) == (
        409,
        {"detail": "draft_collection_unconfirmed"},
    )
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    ("legacy_name", "blocked"),
    [(DFC_NAME, True), (SHARED_NAME, False), ("Unrelated Front", False)],
    ids=("exact-full-name", "distinct-full-name-same-front", "front-name-alone"),
)
def test_legacy_full_name_is_an_ambiguity_not_an_alias_or_a_front_name_match(
    local, legacy_name, blocked
):
    client, path = local
    _mark(client)
    legacy = {"card_id": "unlinked-legacy", "zone": "main", "quantity": 1}
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO card(card_id, oracle_name, color_identity, source_id) "
            "SELECT 'unlinked-legacy', ?, '', source_id FROM card WHERE card_id='reserved-dfc'",
            (legacy_name,),
        )
        db.execute(
            "UPDATE deck_draft SET cards=? WHERE deck_id='tam' AND branch='main'",
            (json.dumps([*CARDS, legacy]),),
        )
    before = path.read_bytes()
    untouched = _protected(path)
    response = _add(client)
    if blocked:
        assert (response.status_code, response.json()) == (
            409,
            {"detail": "draft_card_identity_unconfirmed"},
        )
        assert path.read_bytes() == before
    else:
        assert response.status_code == 200 and response.json()["oracle_id"] == DFC
        assert client.get(DRAFT).json()["draft"]["cards"] == [
            *CARDS,
            legacy,
            {"card_id": "reserved-dfc", "zone": "main", "quantity": 1},
        ]
        assert _protected(path) == untouched


def test_persisted_exact_full_name_cannot_contradict_its_recorded_oracle_id(local):
    client, path = local
    _mark(client)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
            "SELECT 'conflicting-legacy', ?, ?, '', source_id FROM card WHERE card_id='reserved-dfc'",
            (SHARED, DFC_NAME),
        )
        db.execute(
            "UPDATE deck_draft SET cards=? WHERE deck_id='tam' AND branch='main'",
            (
                json.dumps(
                    [*CARDS, {"card_id": "conflicting-legacy", "zone": "main", "quantity": 1}]
                ),
            ),
        )
    before = path.read_bytes()
    response = _add(client)
    assert (response.status_code, response.json()) == (
        409,
        {"detail": "draft_card_identity_unconfirmed"},
    )
    assert path.read_bytes() == before


def test_available_inventory_id_cannot_be_authorized_by_a_different_cards_name(local):
    client, path = local
    _mark(client)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE card SET oracle_name=? WHERE card_id='reserved-dfc'", (SHARED_NAME,))
    before = path.read_bytes()
    response = _add(client)
    assert (response.status_code, response.json()) == (
        409,
        {"detail": "draft_card_identity_conflict"},
    )
    assert path.read_bytes() == before


def test_unknown_local_alias_and_another_id_with_the_same_front_are_not_duplicates(local):
    client, path = local
    _mark(client)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE card SET oracle_name='Archive slot label' WHERE card_id='reserved-dfc'")
        db.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
            "SELECT 'same-front-different-id', ?, ?, '', source_id FROM card WHERE card_id='reserved-dfc'",
            (SHARED, SHARED_NAME),
        )
        db.execute(
            "UPDATE deck_draft SET cards=? WHERE deck_id='tam' AND branch='main'",
            (
                json.dumps(
                    [*CARDS, {"card_id": "same-front-different-id", "zone": "main", "quantity": 1}]
                ),
            ),
        )
    untouched = _protected(path)
    response = _add(client)
    assert response.status_code == 200 and response.json()["name"] == DFC_NAME
    assert response.json()["card_id"] == "reserved-dfc"
    assert [entry["card_id"] for entry in client.get(DRAFT).json()["draft"]["cards"]] == [
        "tam-c",
        "lookalike",
        "same-front-different-id",
        "reserved-dfc",
    ]
    assert _protected(path) == untouched
