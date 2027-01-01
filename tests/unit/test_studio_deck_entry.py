"""Decks from elsewhere: pasted text lists and the decks of the deck builder become revisions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import (
    StudioStore,
    deck_book,
    deck_entry,
    launch,
    paired_series,
    play_decks,
)
from commander_lab.studio.decks import revision_rows
from commander_lab.studio.web import create_app
from tests.unit.test_studio_play_decks import CHULANE, GOOD, MARK, card_store

CHANGED = GOOD.replace("1 Sol Ring\n1 Rhystic Study\n97", "1 Sol Ring\n98")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    home = tmp_path / "studio"
    card_store(home).close()
    return home


@pytest.fixture
def client(folder: Path) -> TestClient:
    return TestClient(create_app(folder), base_url="http://127.0.0.1", headers={"X-Studio": "1"})


def own(client: TestClient) -> list[dict]:
    decks = client.get("/api/table").json()["decks"]
    assert decks == client.get("/api/decks").json()
    return decks


def test_a_pasted_list_is_a_deck_and_a_changed_one_its_next_revision(client: TestClient) -> None:
    first = client.post("/api/decks/from-list", json={"text": GOOD, "name": "Druids"}).json()
    assert (first["deck_id"], first["name"], first["count"]) == ("druids", "Druids", 100)
    assert first["commanders"] == [CHULANE] and first["unchanged"] is False

    body = {"text": GOOD, "deck_id": "druids"}
    again = client.post("/api/decks/from-list", json=body).json()
    assert again["unchanged"] is True and again["revision_id"] == first["revision_id"]

    body = {"text": CHANGED, "deck_id": "druids", "note": "no Study"}
    second = client.post("/api/decks/from-list", json=body).json()
    assert second["revision_id"] != first["revision_id"]
    history = client.get("/api/decks/druids/history").json()
    rows = history if isinstance(history, list) else history["revisions"]
    assert [row["revision_id"] for row in rows] == [second["revision_id"], first["revision_id"]]
    assert rows[0]["note"] == "no Study"

    other = client.post("/api/decks/from-list", json={"text": GOOD, "name": "Druids"}).json()
    assert other["deck_id"] == "druids-2"


def test_a_list_with_a_problem_is_refused_and_leaves_nothing(client: TestClient) -> None:
    bad = GOOD.replace("97 Forest", "90 Forest\n1 Nonsense Card")
    answer = client.post("/api/decks/from-list", json={"text": bad})
    assert answer.status_code == 422
    problems = answer.json()["detail"]["problems"]
    assert problems and all(item["message"] and item["message_en"] for item in problems)
    unknown = client.post("/api/decks/from-list", json={"text": GOOD, "deck_id": "nobody"})
    assert unknown.status_code == 404
    assert own(client) == []


def save(client: TestClient, text: str, name: str = "Mine", **more: object) -> dict:
    answer = client.post("/api/play-decks", json={"name": name, "text": text, **more}, headers=MARK)
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_a_deck_of_the_deck_builder_can_take_a_seat_and_be_simulated(client: TestClient) -> None:
    saved = save(client, GOOD)
    [deck] = own(client)
    [branch] = deck["branches"]
    assert (deck["deck_id"], deck["name"], branch["cards"]) == (saved["id"], "Mine", 100)
    assert deck["commanders"] == [CHULANE]

    save(client, CHANGED, "Renamed", id=saved["id"], updated=saved["updated"])
    [changed] = own(client)
    assert changed["name"] == "Renamed"
    assert changed["branches"][0]["revision_id"] != branch["revision_id"]

    pasted = client.post("/api/decks/from-list", json={"text": GOOD, "deck_id": saved["id"]})
    assert pasted.status_code == 422 and "deck builder" in pasted.json()["detail"]["message_en"]

    gone = client.delete(f"/api/play-decks/{saved['id']}", headers=MARK)
    assert gone.status_code == 200 and own(client) == []


def test_drafts_and_decks_of_friends_stay_out(client: TestClient, folder: Path) -> None:
    draft = save(client, "Commander\n1 " + CHULANE)
    store = StudioStore.open(folder)
    try:
        index = play_decks.card_index(store)
        play_decks.save_deck(index, folder, name="Friend", text=GOOD, guest="device")
        assert deck_entry.sync_play_decks(store, folder) == 0
        assert deck_book.list_decks(store) == []
    finally:
        store.close()
    save(client, GOOD, id=draft["id"], updated=draft["updated"])  # finished: now it counts
    assert [deck["deck_id"] for deck in own(client)] == [draft["id"]]


def test_taking_over_happens_once_per_saved_state(client: TestClient, folder: Path) -> None:
    save(client, GOOD)
    store = StudioStore.open(folder)
    try:
        assert deck_entry.sync_play_decks(store, folder) == 1
        assert deck_entry.sync_play_decks(store, folder) == 0
        [deck] = deck_book.list_decks(store)
        rows = revision_rows(store, deck["branches"][0]["revision_id"])  # type: ignore[index]
        assert sum(int(str(row["quantity"])) for row in rows) == 100
    finally:
        store.close()


def test_a_checked_in_list_is_only_found_inside_its_folder(folder: Path, tmp_path: Path) -> None:
    lists = tmp_path / "lists"
    lists.mkdir()
    (lists / "mine.txt").write_text(GOOD, encoding="utf-8")
    store = StudioStore.open(folder)
    try:
        cards = deck_entry.resolve_repo_baseline_cards(store, "repo:mine", decks_dir=lists)
        assert sum(card.quantity for card in cards) == 100
        for wrong in ("mine", "repo:", "repo:../mine", "repo:other", "repo:a/b"):
            with pytest.raises(KeyError):
                deck_entry.resolve_repo_baseline_cards(store, wrong, decks_dir=lists)
        # one unknown line: refused, never a deck of the other cards
        (lists / "typo.txt").write_text(GOOD + "\n1 No Such Card Anywhere\n", encoding="utf-8")
        with pytest.raises(ValueError, match="nicht vollständig lesbar"):
            deck_entry.resolve_repo_baseline_cards(store, "repo:typo", decks_dir=lists)
    finally:
        store.close()


def test_the_readiness_audit_never_calls_an_unreadable_list_ready(tmp_path: Path) -> None:
    store = StudioStore.open(tmp_path)  # no card data at all
    try:
        audit = paired_series.simulator_readiness_audit(store, "repo:chulane_current")
    finally:
        store.close()
    assert audit["status"] == "UNKNOWN" and audit["available"] is False
    assert audit["deck"] == {"total": 0, "ready": None, "issues": []}


def _ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, forests: int) -> str:
    cards = [(CHULANE, 1, "commander"), ("Sol Ring", 1, "main"), ("Forest", forests, "main")]
    file = tmp_path / "ready.json"
    rows = [{"oracle_name": name, "quantity": count, "zone": zone} for name, count, zone in cards]
    file.write_text(json.dumps({"deck_id": "precon/2030/Druid Days", "cards": rows}), "utf-8")
    deck = ("precon/2030/Druid Days", "Druid Days", (CHULANE,), "2030", file)
    monkeypatch.setattr(launch, "_precons", lambda: (deck,))
    return deck[0]


def test_a_ready_made_deck_becomes_one_own_deck(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = {"deck_id": _ready(tmp_path, monkeypatch, 98)}
    first = client.post("/api/decks/from-ready", json=body).json()
    assert (first["deck_id"], first["name"]) == ("ready-precon-2030-druid-days", "Druid Days")
    assert (first["count"], first["commanders"]) == (100, [CHULANE])
    assert client.post("/api/decks/from-ready", json=body).json() == first
    (deck,) = own(client)
    assert (deck["deck_id"], deck["branches"][0]["cards"]) == (first["deck_id"], 100)
    assert deck["branches"][0]["revision_id"] == first["revision_id"]


def test_a_ready_made_deck_passes_the_same_check_and_must_exist(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = {"deck_id": _ready(tmp_path, monkeypatch, 90)}
    refused = client.post("/api/decks/from-ready", json=body)
    assert refused.status_code == 422 and refused.json()["detail"]["problems"]
    assert client.post("/api/decks/from-ready", json={"deck_id": "nope"}).status_code == 404
    assert own(client) == []
