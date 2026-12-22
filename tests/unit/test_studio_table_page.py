"""The table page: the deck as a spread of cards, its candidates, and the start address."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio.decks import RevisionCard, list_rows
from commander_lab.studio.store import StudioStore
from commander_lab.studio.web import STATIC, create_app

from .studio_synth import SOURCE, add_card, make_store

HEADERS = {"X-Studio": "1"}
SPREAD = "/api/decks/{deck}/branches/main/spread"


def _scryfall_card(store: StudioStore, oracle_id: str, name: str) -> None:
    store.connection.execute(
        "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, mana_cost, "
        "mana_value, type_line, oracle_text, color_identity, commander_legality, keywords, "
        "produced_mana, image_front, source_id) VALUES (?, ?, ?, ?, 'normal', '{2}', 2, "
        "'Artifact', '', '', 'legal', '[]', '[]', ?, ?)",
        (
            oracle_id,
            f"s-{oracle_id}",
            name,
            name,
            f"https://cards.scryfall.io/normal/front/0/0/{oracle_id}.jpg",
            SOURCE,
        ),
    )


@pytest.fixture
def table(tmp_path: Path) -> tuple[TestClient, dict[str, str], str]:
    store = make_store(tmp_path / "studio")
    ids = {
        "cmd": add_card(store, "Cmd A", type_line="Legendary Creature — Test", identity="G"),
        "elf": add_card(store, "Early Elf", type_line="Creature — Elf", identity="G"),
        "big": add_card(store, "Big Wurm", type_line="Creature — Wurm", identity="G"),
        "odd": add_card(store, "Odd Relic", type_line="Artifact"),
        "red": add_card(store, "Red Bolt", type_line="Instant", identity="R"),
        "forest": add_card(
            store, "Wood", type_line="Basic Land — Forest", identity="G", basic=True
        ),
        "gone": add_card(store, "Gone Relic", type_line="Artifact"),
    }
    db = store.connection
    for key, value in (("cmd", 4), ("elf", 1), ("big", 9), ("red", 1), ("forest", 0)):
        db.execute("UPDATE card SET mana_value = ? WHERE card_id = ?", (value, ids[key]))
    db.execute("UPDATE inventory SET available_lower_bound = 0 WHERE card_id = ?", (ids["gone"],))
    db.execute("UPDATE inventory SET available_lower_bound = 3 WHERE card_id = ?", (ids["forest"],))
    _scryfall_card(store, "o-public", "Public Relic")
    db.commit()
    store.close()
    client = TestClient(create_app(tmp_path / "studio"), headers=HEADERS)
    created = client.post("/api/decks", json={"name": "Synth", "commander_card_ids": [ids["cmd"]]})
    assert created.status_code == 200, created.text
    deck = str(created.json()["deck_id"])
    saved = client.post(
        f"/api/decks/{deck}/revisions",
        json={
            "branch": "main",
            "cards": [
                {"card_id": ids["cmd"], "quantity": 1, "zone": "commander"},
                {"card_id": ids["elf"], "quantity": 1, "zone": "main"},
                {"card_id": ids["forest"], "quantity": 2, "zone": "main"},
            ],
        },
    )
    assert saved.status_code == 200, saved.text
    return client, ids, deck


def test_the_spread_is_the_saved_list_with_its_facts(
    table: tuple[TestClient, dict[str, str], str],
) -> None:
    client, ids, deck = table
    answer = client.get(SPREAD.format(deck=deck)).json()
    cards = {card["card_id"]: card for card in answer["cards"]}
    assert set(cards) == {ids["cmd"], ids["elf"], ids["forest"]}
    assert cards[ids["cmd"]]["zone"] == "commander"
    assert (cards[ids["elf"]]["type"], cards[ids["elf"]]["mana_value"]) == ("Creature", 1.0)
    assert (cards[ids["forest"]]["quantity"], cards[ids["forest"]]["basic"]) == (2, True)
    assert answer["working"] == answer["saved"]
    assert answer["draft_updated_at"] is None and answer["taken_off"] == []
    assert answer["shape"]["cards"] == 4 and answer["shape"]["lands"] == 2
    assert client.get(SPREAD.format(deck="nope")).status_code == 404


def test_a_draft_moves_a_card_aside_and_keeps_its_facts(
    table: tuple[TestClient, dict[str, str], str],
) -> None:
    client, ids, deck = table
    route = f"/api/decks/{deck}/branches/main/draft/card"
    assert client.post(route, json={"card_id": ids["elf"], "delta": -1}).status_code == 200
    assert client.post(route, json={"card_id": ids["odd"], "delta": 1}).status_code == 200
    answer = client.get(SPREAD.format(deck=deck)).json()
    assert {card["card_id"] for card in answer["cards"]} == {ids["cmd"], ids["odd"], ids["forest"]}
    assert [card["name"] for card in answer["taken_off"]] == ["Early Elf"]
    assert answer["draft_updated_at"] is not None
    # an unknown mana value stays unknown, it is never shown as zero
    odd = next(card for card in answer["cards"] if card["card_id"] == ids["odd"])
    assert odd["mana_value"] is None


def test_every_candidate_may_really_join_and_nothing_else_is_offered(
    table: tuple[TestClient, dict[str, str], str],
) -> None:
    client, ids, deck = table
    route = SPREAD.format(deck=deck) + "/candidates"
    answer = client.get(route).json()
    # no Red Bolt (colour), no Gone Relic (no free copy), no Early Elf (already in the deck)
    assert [card["name"] for card in answer["cards"]] == ["Big Wurm", "Odd Relic", "Wood"]
    assert answer["pool"] == answer["matches"] == 3
    add = f"/api/decks/{deck}/branches/main/draft/card"
    for card in answer["cards"]:
        done = client.post(add, json={"card_id": card["card_id"], "delta": 1})
        assert done.status_code == 200, (card["name"], done.text)
    assert client.get(route).json()["pool"] == 0
    for key in ("red", "gone", "elf"):
        refused = client.post(add, json={"card_id": ids[key], "delta": 1})
        assert refused.status_code >= 400, key


@pytest.mark.parametrize(
    ("params", "names"),
    [
        ({"mana_value": 7}, ["Big Wurm"]),
        ({"mana_value": 0}, []),
        ({"group": "Land"}, ["Wood"]),
        ({"q": "relic"}, ["Odd Relic"]),
        ({"q": "wurm", "group": "Artifact"}, []),
        ({"limit": 1}, ["Big Wurm"]),
    ],
)
def test_candidate_filters(
    table: tuple[TestClient, dict[str, str], str], params: dict[str, str | int], names: list[str]
) -> None:
    client, _ids, deck = table
    answer = client.get(SPREAD.format(deck=deck) + "/candidates", params=params).json()
    assert [card["name"] for card in answer["cards"]] == names
    assert answer["pool"] == 3


def test_list_rows_finds_public_cards_by_key() -> None:
    store = make_store()
    owned = add_card(store, "Own Relic")
    _scryfall_card(store, "o-public", "Public Relic")
    listed = [
        RevisionCard(owned, 1, "main"),
        RevisionCard("scryfall:o-public", 1, "main"),
        RevisionCard("scryfall:o-missing", 1, "main"),
        RevisionCard("o-public", 1, "main"),
    ]
    rows = list_rows(store, listed)
    assert [(row["card_id"], row["oracle_name"]) for row in rows] == [
        (owned, "Own Relic"),
        ("scryfall:o-public", "Public Relic"),
    ]
    # the public catalogue is reached through its key, never read from end to end
    seen: list[str] = []
    store.connection.set_trace_callback(seen.append)
    list_rows(store, listed)
    store.connection.set_trace_callback(None)
    query = next(text for text in seen if "FROM work_list rc" in text)
    plan = [str(row["detail"]) for row in store.connection.execute("EXPLAIN QUERY PLAN " + query)]
    assert not [step for step in plan if step.startswith("SCAN s")], plan


def test_a_missing_commander_portrait_is_no_error(
    table: tuple[TestClient, dict[str, str], str],
) -> None:
    client, _ids, _deck = table
    params = {"name": "Cmd A"}
    assert client.get("/img/by-name", params=params).status_code == 404
    assert client.get("/img/by-name", params={**params, "optional": "true"}).status_code == 204


def test_the_studio_opens_on_the_table(table: tuple[TestClient, dict[str, str], str]) -> None:
    client, _ids, _deck = table
    page = client.get("/")
    assert page.status_code == 200 and 'id="mat-cards"' in page.text
    start = client.get("/?commander=Cmd%20A", follow_redirects=False)
    assert start.headers["location"] == "tisch.html?commander=Cmd%20A"


def test_the_table_page_holds_no_inline_code_price_or_unsafe_markup() -> None:
    html = (STATIC / "tisch.html").read_text(encoding="utf-8")
    script = (STATIC / "tisch.js").read_text(encoding="utf-8")
    css = (STATIC / "tisch.css").read_text(encoding="utf-8")
    assert "innerHTML" not in script and " style=" not in html and "onclick=" not in html
    for word in ("preis", "price", "kaufen", "€"):
        assert word not in (html + script).lower(), word
    assert '<html lang="en">' in html and "prefers-reduced-motion" in (
        css + (STATIC / "base.css").read_text(encoding="utf-8")
    )


def test_stacks_and_layout_of_the_table() -> None:
    """Runs tests/js/table_page.test.mjs. No node: skipped, which is NOT_RUN, not a pass."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    suite = Path(__file__).resolve().parents[1] / "js" / "table_page.test.mjs"
    done = subprocess.run([node, "--test", str(suite)], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout[-3000:]
