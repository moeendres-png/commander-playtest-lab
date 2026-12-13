"""#2312: a same-branch revision save is bound to the exact draft stamp it observed.

Tab A holds draft X (stamp t1, base R0); tab B replaces it with draft Y (stamp t2, base R0).
A's save of X must not commit over Y and silently delete it: with the captured stamp t1 the
save is refused (409, nothing written), a legacy save without the field preserves the draft
and says so, and an idempotent retry never deletes a newer draft. The branch head, the draft
stamp and the draft deletion share one write transaction. All data here is synthetic.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import RevisionCard, StudioStore, builder, create_revision, decks
from commander_lab.studio.decks import STALE_DRAFT_MESSAGE, create_revision_with_draft
from commander_lab.studio.web import STATIC, create_app
from tests.unit.test_studio_builder import _deck, _fill

MARKER = {"X-Studio": "1"}
URL = "/api/decks/mein-deck/revisions"
DRAFT_URL = "/api/decks/mein-deck/branches/main/draft"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    store = StudioStore.open(tmp_path / "studio")
    try:
        _fill(store, tmp_path)
        create_revision(store, deck_id="mein-deck", name="Mein Deck", cards=_deck()[:1])
    finally:
        store.close()
    return tmp_path / "studio"


def _json(cards: list[RevisionCard]) -> list[dict[str, object]]:
    return [{"card_id": c.card_id, "quantity": c.quantity, "zone": c.zone} for c in cards]


def _state(folder: Path) -> dict[str, object]:
    """The complete deck state a refused or preserving save must account for."""
    store = StudioStore.open(folder)
    try:
        db = store.connection
        return {
            "branches": sorted(
                tuple(row)
                for row in db.execute(
                    "SELECT branch, revision_id FROM deck_branch WHERE deck_id = 'mein-deck'"
                )
            ),
            "revisions": sorted(
                tuple(row)
                for row in db.execute(
                    "SELECT revision_id, parent_revision_id FROM deck_revision "
                    "WHERE deck_id = 'mein-deck'"
                )
            ),
            "revision_cards": sorted(
                tuple(row)
                for row in db.execute(
                    "SELECT revision_id, card_id, zone, quantity FROM deck_revision_card"
                )
            ),
            "drafts": sorted(
                tuple(row)
                for row in db.execute(
                    "SELECT branch, cards, base_revision_id, updated_at FROM deck_draft "
                    "WHERE deck_id = 'mein-deck'"
                )
            ),
            "decks": sorted(tuple(row) for row in db.execute("SELECT deck_id, name FROM deck")),
        }
    finally:
        store.close()


def _head(folder: Path, branch: str = "main") -> str | None:
    store = StudioStore.open(folder)
    try:
        return decks.branch_head(store.connection, "mein-deck", branch)
    finally:
        store.close()


def _put_draft(
    client: TestClient,
    cards: list[RevisionCard],
    base: str | None,
    expected_stamp: str | None,
    branch: str = "main",
) -> str:
    answer = client.put(
        f"/api/decks/mein-deck/branches/{branch}/draft",
        json={
            "cards": _json(cards),
            "base_revision_id": base,
            "expected_updated_at": expected_stamp,
            "expected_base_revision_id": base,
            "check_conflict": True,
        },
        headers=MARKER,
    )
    assert answer.status_code == 200, answer.text
    return str(answer.json()["updated_at"])


def _draft(folder: Path, branch: str = "main") -> tuple[str, str | None, str] | None:
    """(cards payload, base revision, stamp) of the stored draft, or ``None``."""
    store = StudioStore.open(folder)
    try:
        row = store.connection.execute(
            "SELECT cards, base_revision_id, updated_at FROM deck_draft "
            "WHERE deck_id = 'mein-deck' AND branch = ?",
            (branch,),
        ).fetchone()
        return None if row is None else (str(row[0]), row[1], str(row[2]))
    finally:
        store.close()


def test_a_save_with_a_superseded_draft_stamp_is_409_and_writes_nothing(folder: Path) -> None:
    """The #2312 repro: A drafts X (t1), B drafts Y over it (t2), A saves X naming t1."""
    head0 = _head(folder)
    assert head0 is not None
    cards_x = _deck()
    cards_y = [*_deck()[:-1], RevisionCard("card:project:0002", 28)]
    with TestClient(create_app(folder)) as client:
        stamp_a = _put_draft(client, cards_x[:10], head0, None)
        stamp_b = _put_draft(client, cards_y[:10], head0, stamp_a)
        assert stamp_b != stamp_a
        before = _state(folder)
        refused = client.post(
            URL,
            json={
                "cards": _json(cards_x),
                "parent_revision_id": head0,
                "expected_parent": head0,
                "expected_draft_updated_at": stamp_a,
            },
            headers=MARKER,
        )
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == STALE_DRAFT_MESSAGE
    assert _state(folder) == before  # no revision, branch unmoved, draft Y with stamp t2 intact
    draft = _draft(folder)
    assert draft is not None and draft[1] == head0 and draft[2] == stamp_b


def test_a_save_with_the_exact_draft_stamp_drops_only_that_draft(folder: Path) -> None:
    head0 = _head(folder)
    assert head0 is not None
    with TestClient(create_app(folder)) as client:
        stamp = _put_draft(client, _deck()[:10], head0, None)
        saved = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "parent_revision_id": head0,
                "expected_parent": head0,
                "expected_draft_updated_at": stamp,
            },
            headers=MARKER,
        )
    assert saved.status_code == 200, saved.text
    assert saved.json()["draft_status"] == "dropped"
    assert _draft(folder) is None
    assert _head(folder) == saved.json()["revision_id"] != head0
    revisions = dict(_state(folder)["revisions"])  # type: ignore[arg-type]
    assert revisions[saved.json()["revision_id"]] == head0


def test_explicit_null_means_no_draft_and_a_present_draft_refuses_the_save(
    folder: Path,
) -> None:
    head0 = _head(folder)
    assert head0 is not None
    with TestClient(create_app(folder)) as client:
        stamp = _put_draft(client, _deck()[:10], head0, None)
        before = _state(folder)
        refused = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "expected_parent": head0,
                "expected_draft_updated_at": None,
            },
            headers=MARKER,
        )
        assert refused.status_code == 409, refused.text
        assert refused.json()["detail"] == STALE_DRAFT_MESSAGE
        assert _state(folder) == before
        # the observed draft can still be saved by naming its exact stamp
        saved = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "expected_parent": head0,
                "expected_draft_updated_at": stamp,
            },
            headers=MARKER,
        )
        assert saved.status_code == 200, saved.text
        # and explicit null with no draft present saves and reports that there was none
        again = client.post(
            URL,
            json={
                "cards": _json(_deck()[:9]),
                "expected_parent": saved.json()["revision_id"],
                "expected_draft_updated_at": None,
            },
            headers=MARKER,
        )
    assert again.status_code == 200, again.text
    assert again.json()["draft_status"] == "none"
    assert _draft(folder) is None


def test_a_legacy_save_without_the_stamp_field_preserves_the_draft_and_says_so(
    folder: Path,
) -> None:
    head0 = _head(folder)
    assert head0 is not None
    with TestClient(create_app(folder)) as client:
        stamp = _put_draft(client, _deck()[:10], head0, None)
        before_draft = _draft(folder)
        saved = client.post(
            URL, json={"cards": _json(_deck()), "expected_parent": head0}, headers=MARKER
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["draft_status"] == "preserved"
        assert saved.json()["draft_dropped"] is False
        assert saved.json()["expected_draft_updated_at_missing"] is True
        assert "Stand gespeichert" in saved.json()["hinweis"]
        assert _draft(folder) == before_draft  # payload, base and stamp untouched
        assert stamp == before_draft[2]  # type: ignore[index]
        # fully legacy (neither field): the branch moves unchecked, the draft still stays
        legacy = client.post(URL, json={"cards": _json(_deck()[:9])}, headers=MARKER)
    assert legacy.status_code == 200, legacy.text
    assert legacy.json()["expected_parent_missing"] is True
    assert legacy.json()["expected_draft_updated_at_missing"] is True
    assert legacy.json()["draft_status"] == "preserved"
    assert _draft(folder) == before_draft


def test_an_exact_stamp_on_a_mismatched_draft_base_is_409(folder: Path) -> None:
    head0 = _head(folder)
    assert head0 is not None
    with TestClient(create_app(folder)) as client:
        # a draft based on head0; the head then moves under it (legacy save preserves it),
        # so the exactly named draft no longer sits on the expected head
        stamp = _put_draft(client, _deck()[:10], head0, None)
        moved = client.post(
            URL, json={"cards": _json(_deck()[:8]), "expected_parent": head0}, headers=MARKER
        )
        assert moved.status_code == 200, moved.text
        assert moved.json()["draft_status"] == "preserved"
        before = _state(folder)
        refused = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "expected_parent": moved.json()["revision_id"],
                "expected_draft_updated_at": stamp,
            },
            headers=MARKER,
        )
        assert refused.status_code == 409, refused.text
        assert refused.json()["detail"] == STALE_DRAFT_MESSAGE
        assert _state(folder) == before
        # a draft without any base does not match an expected head either
        stamp_null = _put_draft(client, _deck()[:9], None, stamp)
        before = _state(folder)
        refused_null = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "expected_parent": moved.json()["revision_id"],
                "expected_draft_updated_at": stamp_null,
            },
            headers=MARKER,
        )
    assert refused_null.status_code == 409, refused_null.text
    assert refused_null.json()["detail"] == STALE_DRAFT_MESSAGE
    assert _state(folder) == before


def test_a_b_a_the_new_branch_rescue_and_the_conditional_delete_keep_the_newer_draft(
    folder: Path,
) -> None:
    head0 = _head(folder)
    assert head0 is not None
    cards_x = _deck()
    cards_y = [*_deck()[:-1], RevisionCard("card:project:0002", 28)]
    with TestClient(create_app(folder)) as client:
        stamp_a = _put_draft(client, cards_x[:10], head0, None)
        stamp_b = _put_draft(client, cards_y[:10], head0, stamp_a)
        # A is refused on the same branch ...
        refused = client.post(
            URL,
            json={
                "cards": _json(cards_x),
                "expected_parent": head0,
                "expected_draft_updated_at": stamp_a,
            },
            headers=MARKER,
        )
        assert refused.status_code == 409, refused.text
        # ... rescues its list as a new variant (no stamp field: the draft is not on the
        # target branch), and the conditional transfer delete with the old stamp is refused
        rescue = client.post(
            URL,
            json={"cards": _json(cards_x), "branch": "a-rescue", "expected_parent": None},
            headers=MARKER,
        )
        assert rescue.status_code == 200, rescue.text
        assert "expected_draft_updated_at_missing" not in rescue.json()
        deleted = client.delete(f"{DRAFT_URL}?expected_updated_at={stamp_a}", headers=MARKER)
        assert deleted.status_code == 409, deleted.text
        draft = _draft(folder)
        assert draft is not None and draft[2] == stamp_b  # B's draft survived both attempts
        # B saves its own draft with its exact stamp
        saved_b = client.post(
            URL,
            json={
                "cards": _json(cards_y),
                "expected_parent": head0,
                "expected_draft_updated_at": stamp_b,
            },
            headers=MARKER,
        )
        assert saved_b.status_code == 200, saved_b.text
        assert saved_b.json()["draft_status"] == "dropped"
        # A retries its original same-branch save: the head moved, still a 409, nothing written
        before = _state(folder)
        retry_a = client.post(
            URL,
            json={
                "cards": _json(cards_x),
                "expected_parent": head0,
                "expected_draft_updated_at": stamp_a,
            },
            headers=MARKER,
        )
    assert retry_a.status_code == 409, retry_a.text
    assert _state(folder) == before
    assert _head(folder) == saved_b.json()["revision_id"]
    assert _head(folder, "a-rescue") == rescue.json()["revision_id"]


def test_a_lost_response_retry_never_deletes_a_newer_draft_on_the_saved_head(
    folder: Path,
) -> None:
    head0 = _head(folder)
    assert head0 is not None
    with TestClient(create_app(folder)) as client:
        stamp_a = _put_draft(client, _deck()[:10], head0, None)
        body = {
            "cards": _json(_deck()),
            "parent_revision_id": head0,
            "expected_parent": head0,
            "expected_draft_updated_at": stamp_a,
        }
        first = client.post(URL, json=body, headers=MARKER)
        assert first.status_code == 200, first.text
        assert first.json()["draft_status"] == "dropped"
        # the answer is lost; meanwhile B starts a new draft on the saved head
        rev1 = first.json()["revision_id"]
        stamp_b = _put_draft(client, _deck()[:9], rev1, None)
        before = _state(folder)
        retry = client.post(URL, json=body, headers=MARKER)
    assert retry.status_code == 200, retry.text
    assert retry.json()["revision_id"] == rev1
    assert retry.json()["draft_status"] == "preserved"
    assert retry.json()["draft_dropped"] is False
    assert _state(folder) == before
    draft = _draft(folder)
    assert draft is not None and draft[1] == rev1 and draft[2] == stamp_b


def test_a_lost_response_retry_with_explicit_null_preserves_a_newer_draft(
    folder: Path,
) -> None:
    head0 = _head(folder)
    assert head0 is not None
    body = {
        "cards": _json(_deck()),
        "expected_parent": head0,
        "expected_draft_updated_at": None,
    }
    with TestClient(create_app(folder)) as client:
        first = client.post(URL, json=body, headers=MARKER)
        assert first.status_code == 200, first.text
        assert first.json()["draft_status"] == "none"
        rev1 = first.json()["revision_id"]
        stamp_b = _put_draft(client, _deck()[:9], rev1, None)
        before = _state(folder)
        retry = client.post(URL, json=body, headers=MARKER)
    assert retry.status_code == 200, retry.text
    assert retry.json()["revision_id"] == rev1
    assert retry.json()["draft_status"] == "preserved"
    assert _state(folder) == before
    draft = _draft(folder)
    assert draft is not None and draft[2] == stamp_b


def test_saving_the_head_content_again_drops_only_the_exactly_named_draft(
    folder: Path,
) -> None:
    head0 = _head(folder)
    assert head0 is not None
    head_cards = _deck()[:1]  # the fixture's head revision
    with TestClient(create_app(folder)) as client:
        stamp = _put_draft(client, head_cards, head0, None)
        saved = client.post(
            URL,
            json={
                "cards": _json(head_cards),
                "expected_parent": head0,
                "expected_draft_updated_at": stamp,
            },
            headers=MARKER,
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["revision_id"] == head0
        assert saved.json()["draft_status"] == "dropped"
        assert _draft(folder) is None
        # a newer draft with other content: the same-content save succeeds, the draft stays
        stamp_b = _put_draft(client, _deck()[:9], head0, None)
        before = _state(folder)
        again = client.post(
            URL,
            json={
                "cards": _json(head_cards),
                "expected_parent": head0,
                "expected_draft_updated_at": stamp,
            },
            headers=MARKER,
        )
    assert again.status_code == 200, again.text
    assert again.json()["revision_id"] == head0
    assert again.json()["draft_status"] == "preserved"
    assert _state(folder) == before
    draft = _draft(folder)
    assert draft is not None and draft[2] == stamp_b


def test_a_stamp_for_an_already_discarded_draft_saves_and_reports_none(folder: Path) -> None:
    head0 = _head(folder)
    assert head0 is not None
    with TestClient(create_app(folder)) as client:
        stamp = _put_draft(client, _deck()[:10], head0, None)
        dropped = client.delete(f"{DRAFT_URL}?expected_updated_at={stamp}", headers=MARKER)
        assert dropped.status_code == 200, dropped.text
        saved = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "expected_parent": head0,
                "expected_draft_updated_at": stamp,
            },
            headers=MARKER,
        )
    assert saved.status_code == 200, saved.text
    assert saved.json()["draft_status"] == "none"
    assert _head(folder) == saved.json()["revision_id"]


def test_an_orphan_draft_on_a_new_branch_is_bound_the_same_way(folder: Path) -> None:
    with TestClient(create_app(folder)) as client:
        stamp = _put_draft(client, _deck()[:10], None, None, branch="neu")
        before = _state(folder)
        refused = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "branch": "neu",
                "expected_parent": None,
                "expected_draft_updated_at": None,
            },
            headers=MARKER,
        )
        assert refused.status_code == 409, refused.text
        assert _state(folder) == before
        # legacy omission preserves the orphan draft and says so
        legacy = client.post(
            URL,
            json={"cards": _json(_deck()[:9]), "branch": "neu2", "expected_parent": None},
            headers=MARKER,
        )
        assert legacy.status_code == 200, legacy.text
        # the exact stamp (base null matches the new branch) drops it
        saved = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "branch": "neu",
                "expected_parent": None,
                "expected_draft_updated_at": stamp,
            },
            headers=MARKER,
        )
    assert saved.status_code == 200, saved.text
    assert saved.json()["draft_status"] == "dropped"
    assert _draft(folder, "neu") is None


def test_an_empty_draft_stamp_is_a_422_and_writes_nothing(folder: Path) -> None:
    before = _state(folder)
    with TestClient(create_app(folder)) as client:
        answer = client.post(
            URL,
            json={
                "cards": _json(_deck()),
                "expected_parent": _head(folder),
                "expected_draft_updated_at": "",
            },
            headers=MARKER,
        )
    assert answer.status_code == 422
    assert _state(folder) == before


def test_the_plain_create_revision_never_touches_a_draft(folder: Path) -> None:
    """Imports and other internal callers keep the old contract: no draft is dropped."""
    head0 = _head(folder)
    assert head0 is not None
    store = StudioStore.open(folder)
    try:
        stamp = builder.write_draft(store, "mein-deck", "main", _deck()[:10], head0)
        revision_id = create_revision(
            store, deck_id="mein-deck", name="Mein Deck", cards=_deck(), expected_parent=head0
        )
        draft = builder.read_draft(store, "mein-deck", "main")
    finally:
        store.close()
    assert _head(folder) == revision_id
    assert draft is not None and draft["updated_at"] == stamp


def test_two_connections_the_write_lock_and_a_failing_delete_roll_back_everything(
    folder: Path,
) -> None:
    head0 = _head(folder)
    assert head0 is not None
    store_a = StudioStore.open(folder)
    store_b = StudioStore.open(folder)
    try:
        stamp = builder.write_draft(store_a, "mein-deck", "main", _deck()[:10], head0)
        before = _state(folder)
        # connection A holds the write lock with an uncommitted newer draft stamp:
        # B's save cannot sneak past it and fails busy instead of deleting blind
        store_a.connection.execute("BEGIN IMMEDIATE")
        store_a.connection.execute(
            "UPDATE deck_draft SET updated_at = '2999-01-01T00:00:00.000000Z' "
            "WHERE deck_id = 'mein-deck' AND branch = 'main'"
        )
        store_b.connection.execute("PRAGMA busy_timeout = 100")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            create_revision_with_draft(
                store_b,
                deck_id="mein-deck",
                name="Mein Deck",
                cards=_deck(),
                expected_parent=head0,
                expected_draft_updated_at=stamp,
            )
        assert not store_b.connection.in_transaction
        store_a.connection.rollback()
        assert _state(folder) == before
        # a failing draft delete inside the save transaction rolls the whole save back:
        # no revision, no branch move, the draft intact, and a retry then succeeds
        store_b.connection.execute(
            "CREATE TEMP TRIGGER fail_2312 BEFORE DELETE ON deck_draft "
            "BEGIN SELECT RAISE(ABORT, 'fail_2312'); END"
        )
        with pytest.raises(sqlite3.IntegrityError):
            create_revision_with_draft(
                store_b,
                deck_id="mein-deck",
                name="Mein Deck",
                cards=_deck(),
                expected_parent=head0,
                expected_draft_updated_at=stamp,
            )
        assert not store_b.connection.in_transaction
        assert _state(folder) == before
        store_b.connection.execute("DROP TRIGGER fail_2312")
        revision_id, status = create_revision_with_draft(
            store_b,
            deck_id="mein-deck",
            name="Mein Deck",
            cards=_deck(),
            expected_parent=head0,
            expected_draft_updated_at=stamp,
        )
    finally:
        store_a.close()
        store_b.close()
    assert status == "dropped"
    assert _head(folder) == revision_id
    assert _draft(folder) is None


def test_the_client_sends_the_captured_stamp_and_reports_a_preserved_draft() -> None:
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    # the same-branch save names the captured stamp, explicit null when this tab held no
    # draft; a new variant sends no stamp for the target branch (undefined is dropped)
    assert "expected_draft_updated_at: isNew ? undefined : (fromDraftUpdatedAt || null)" in app_js
    # a preserved draft is surfaced, never reported as dropped
    assert 'result.draft_status === "preserved"' in app_js


def test_browser_leave_guard_only_while_local_draft_unacknowledged() -> None:
    from tests.unit.test_studio_static_guards import _node_json

    result = _node_json(
        r"""
const source = require("node:fs").readFileSync("app.js", "utf8");
const first = source.indexOf("function renderSaveState()");
const last = source.indexOf("function changed()", first);
const handlers = new Set(), window = {
  addEventListener(type, cb) { if (type === "beforeunload") handlers.add(cb); },
  removeEventListener(type, cb) { if (type === "beforeunload") handlers.delete(cb); }
};
const state = {}, $ = () => ({}), buildCopy = en => en, recheckTamAbilityScope = () => {};
let branchLoading = 0, loadFailed = false;
const render = eval(source.slice(first,last) + "renderSaveState");
function attempt() {
  render();
  const event = { preventDefault() { this.stopped = true; } };
  for (const handler of handlers) handler(event);
  return [handlers.size, Boolean(event.stopped && event.returnValue)];
}
const steps = [attempt()];
branchLoading = 1; steps.push(attempt());
branchLoading = 0; state.dirty = true; steps.push(attempt());
state.needsDraftPut = true; steps.push(attempt(), attempt());
branchLoading = 1; steps.push(attempt());
state.needsDraftPut = false; steps.push(attempt());
branchLoading = 0; steps.push(attempt());
console.log(JSON.stringify(steps));
"""
    )
    assert result == [[0, False]] * 3 + [[1, True]] * 3 + [[0, False]] * 2


def test_commander_switch_veto_precedes_persistence_and_busy_state() -> None:
    from tests.unit.test_studio_static_guards import _node_json

    result = _node_json(
        r"""
const source = require("node:fs").readFileSync("app.js", "utf8");
const first = source.indexOf("function renderSaveState()");
const last = source.indexOf("function changed()", first);
const window = new EventTarget(), select = { value: "New" }, location = {href:"https://studio.test/?commander=Old",search:"?commander=Old"};
let stored = "Previous", busy = 0, allow = false, prompts = 0;
const document = {getElementById: id => id === "commander-select" ? select : null};
const localStorage = {setItem(key,value) {stored=value;}};
const StudioUI = {setControlsBusy() {busy++;}};
const state = {needsDraftPut:true}, $ = () => ({}), buildCopy = en => en, recheckTamAbilityScope = () => {};
let branchLoading = 0, loadFailed = false;
window.confirm = () => { prompts++; return allow; };
eval(source.slice(first,last) + "renderSaveState()");
const commander = eval(require("node:fs").readFileSync("commander.js","utf8")+";StudioCommander");
const leave = () => window.dispatchEvent(new Event("beforeunload", {cancelable:true}));
const snapshot = () => [stored, busy, select.value, new URL(location.href).searchParams.get("commander"), prompts, leave()];
commander.choose("New");
const cancelled = snapshot();
allow = true; select.value = "New"; commander.choose("New");
console.log(JSON.stringify([cancelled,snapshot()]));
"""
    )
    assert result == [
        ["Previous", 0, "Old", "Old", 1, False],
        ["New", 1, "New", "New", 2, True],
    ]
