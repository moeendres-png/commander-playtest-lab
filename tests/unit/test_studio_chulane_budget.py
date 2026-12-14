"""Tests for Chulane Zukauf budget caps (creatures <= 5 EUR, other <= 2 EUR) and snapshot staleness."""

from __future__ import annotations

from datetime import date as calendar_date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import decks, tam_prices, web
from commander_lab.studio.store import DataClass, StudioStore

CHULANE_OID = "ebf7ce9b-9e5e-4557-9e28-76556997f0ee"
TAM_OID = "0196f85c-6950-467c-a700-917327d5b102"


def _seed_chulane_store(
    tmp_path: Path, *, bulk_date: str = "2026-12-10"
) -> tuple[TestClient, dict[str, str]]:
    store = StudioStore.open(tmp_path)
    try:
        src = store.register_source(
            title="test-seed",
            data_class=DataClass.ORIGINAL_SOURCE,
            url="https://example.test/seed",
            snapshot_date="2026-12-10",
            sha256="a" * 64,
        )
        conn = store.connection
        cards_data = [
            (
                "card:chulane",
                CHULANE_OID,
                "Chulane, Teller of Tales",
                "WUG",
                "Legendary Creature — Human Druid",
                1,
            ),
            (
                "card:tam",
                TAM_OID,
                "Tam, the Possibility",
                "WUBRG",
                "Legendary Creature — Gorgon Wizard",
                1,
            ),
            ("card:c_ok", "oid-c-ok", "Creature At Cap", "G", "Creature — Elf Scout", 0),
            (
                "card:c_over",
                "oid-c-over",
                "Creature Over Cap",
                "G",
                "Artifact Creature — Construct",
                0,
            ),
            ("card:s_ok", "oid-s-ok", "Spell At Cap", "G", "Sorcery", 0),
            ("card:s_over", "oid-s-over", "Spell Over Cap", "U", "Instant", 0),
            ("card:owned", "oid-owned", "Owned Expensive", "W", "Enchantment", 1),
            ("card:unknown", "oid-unknown", "Unpriced Card", "G", "Creature — Beast", 0),
            ("card:notype", "oid-notype", "Missing Type Card", "G", "", 0),
        ]
        for cid, oid, name, ci, tl, owned_qty in cards_data:
            conn.execute(
                """
                INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, type_line, is_basic_land, commander_legal, source_id)
                VALUES (?, ?, ?, ?, ?, 0, 1, ?)
                """,
                (cid, oid, name, ci, tl, src),
            )
            if owned_qty > 0:
                conn.execute(
                    "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, available_lower_bound, quantity_exact, source_id) VALUES (?, 1, ?, 0, ?, 1, ?)",
                    (cid, owned_qty, owned_qty, src),
                )
        conn.execute(
            "INSERT INTO tam_price_snapshot VALUES (1, 'synthetic.json', ?, ?, 'angegeben', "
            "'2026-12-10T00:00:00Z', 6, 0)",
            ("0" * 64, bulk_date),
        )
        price_rows = [
            ("oid-c-ok", 500, "nonfoil", "mh2", "178"),
            ("oid-c-over", 501, "nonfoil", "mh2", "179"),
            ("oid-s-ok", 200, "nonfoil", "cmr", "261"),
            ("oid-s-over", 201, "foil", "cmr", "262"),
            ("oid-owned", 9999, "nonfoil", "lea", "1"),
            ("oid-notype", 100, "nonfoil", "m21", "10"),
        ]
        for oid, cents, finish, sc, cn in price_rows:
            conn.execute(
                "INSERT INTO tam_price_eur(oracle_id, eur_cents, finish, set_code, collector_number) VALUES (?, ?, ?, ?, ?)",
                (oid, cents, finish, sc, cn),
            )
        conn.commit()
        decks.create_revision(
            store,
            deck_id="chulane-deck",
            name="Chulane Test",
            branch="main",
            cards=[
                decks.RevisionCard(card_id="card:chulane", quantity=1, zone="commander"),
                decks.RevisionCard(card_id="card:c_ok", quantity=1, zone="main"),
                decks.RevisionCard(card_id="card:c_over", quantity=1, zone="main"),
                decks.RevisionCard(card_id="card:s_ok", quantity=1, zone="main"),
                decks.RevisionCard(card_id="card:s_over", quantity=1, zone="main"),
                decks.RevisionCard(card_id="card:owned", quantity=1, zone="main"),
                decks.RevisionCard(card_id="card:unknown", quantity=1, zone="main"),
                decks.RevisionCard(card_id="card:notype", quantity=1, zone="main"),
            ],
        )
        decks.create_revision(
            store,
            deck_id="tam-deck",
            name="Tam Test",
            branch="main",
            cards=[
                decks.RevisionCard(card_id="card:tam", quantity=1, zone="commander"),
                decks.RevisionCard(card_id="card:c_ok", quantity=1, zone="main"),
            ],
        )
    finally:
        store.close()
    client = TestClient(web.create_app(tmp_path))
    return client, {
        "chulane_deck": "chulane-deck",
        "tam_deck": "tam-deck",
        "c_ok": "card:c_ok",
        "c_over": "card:c_over",
        "s_ok": "card:s_ok",
        "s_over": "card:s_over",
        "owned": "card:owned",
        "unknown": "card:unknown",
        "notype": "card:notype",
    }


def test_chulane_budget_cap_cents_by_type_line() -> None:
    assert tam_prices.chulane_budget_cap_cents("Creature — Elf Druid") == 500
    assert tam_prices.chulane_budget_cap_cents("Legendary Artifact Creature — Golem") == 500
    assert tam_prices.chulane_budget_cap_cents("Creature — Elf // Land") == 500
    assert tam_prices.chulane_budget_cap_cents("Sorcery") == 200
    assert tam_prices.chulane_budget_cap_cents("Instant") == 200
    assert tam_prices.chulane_budget_cap_cents("Land") == 200
    assert tam_prices.chulane_budget_cap_cents("Enchantment") == 200
    assert (
        tam_prices.chulane_budget_cap_cents(
            "Enchantment — Saga // Enchantment Creature — Goblin Shaman"
        )
        == 200
    )
    assert tam_prices.chulane_budget_cap_cents("Land // Legendary Creature — Demon") == 200
    assert tam_prices.chulane_budget_cap_cents("Battle — Siege // Creature — Dinosaur") == 200
    assert tam_prices.chulane_budget_cap_cents("// Creature — Elf") is None
    assert tam_prices.chulane_budget_cap_cents("") is None
    assert tam_prices.chulane_budget_cap_cents(None) is None


def test_chulane_purchase_guide_values_caps_and_owned_exclusion(tmp_path: Path) -> None:
    _client, ids = _seed_chulane_store(tmp_path, bulk_date="2026-12-10")
    store = StudioStore.open(tmp_path)
    try:
        answer = tam_prices.chulane_purchase_guide_values(
            store,
            ids["chulane_deck"],
            "main",
            [
                ids["c_ok"],
                ids["c_over"],
                ids["s_ok"],
                ids["s_over"],
                ids["owned"],
                ids["unknown"],
                ids["notype"],
            ],
            commander="Chulane, Teller of Tales",
            today=calendar_date(2026, 12, 14),
        )
    finally:
        store.close()
    assert answer["budget_caps"] == {"creature_cents": 500, "other_cents": 200}
    assert answer["snapshot"]["stale"] is False
    assert answer["snapshot"]["age_days"] == 4
    by_id = {c["card_id"]: c for c in answer["cards"]}
    assert by_id[ids["owned"]] == {"card_id": ids["owned"], "status": "owned"}
    assert (by_id[ids["c_ok"]]["budget_cap_cents"], by_id[ids["c_ok"]]["within_budget"]) == (
        500,
        True,
    )
    assert (by_id[ids["c_over"]]["budget_cap_cents"], by_id[ids["c_over"]]["within_budget"]) == (
        500,
        False,
    )
    assert (by_id[ids["s_ok"]]["budget_cap_cents"], by_id[ids["s_ok"]]["within_budget"]) == (
        200,
        True,
    )
    assert (by_id[ids["s_over"]]["budget_cap_cents"], by_id[ids["s_over"]]["within_budget"]) == (
        200,
        False,
    )
    assert by_id[ids["unknown"]]["within_budget"] is None
    assert (by_id[ids["notype"]]["budget_cap_cents"], by_id[ids["notype"]]["within_budget"]) == (
        None,
        None,
    )


def test_chulane_purchase_route_enforces_commander_gate_and_staleness(tmp_path: Path) -> None:
    client, ids = _seed_chulane_store(tmp_path, bulk_date="2026-11-01")
    # TAM deck is rejected with 403 on the Chulane route
    forbidden = client.post(
        "/api/chulane/zukauf-richtwerte",
        json={
            "deck_id": ids["tam_deck"],
            "branch": "main",
            "commander": "Chulane, Teller of Tales",
            "card_ids": [ids["c_ok"]],
        },
    )
    assert forbidden.status_code == 403
    # Stale snapshot (> 14 days) marks within_budget as None (unknown, never free)
    store = StudioStore.open(tmp_path)
    try:
        stale_ans = tam_prices.chulane_purchase_guide_values(
            store,
            ids["chulane_deck"],
            "main",
            [ids["c_ok"], ids["s_ok"]],
            commander="Chulane, Teller of Tales",
            today=calendar_date(2026, 12, 14),
        )
        # Future-dated snapshot is also marked stale
        future_ans = tam_prices.chulane_purchase_guide_values(
            store,
            ids["chulane_deck"],
            "main",
            [ids["c_ok"]],
            commander="Chulane, Teller of Tales",
            today=calendar_date(2026, 10, 15),
        )
    finally:
        store.close()
    assert stale_ans["snapshot"]["stale"] is True
    assert all(c["within_budget"] is None for c in stale_ans["cards"])
    assert future_ans["snapshot"]["stale"] is True
    assert future_ans["cards"][0]["within_budget"] is None
    # TAM route still rejects Chulane decks (existing gate preserved)
    with pytest.raises(tam_prices.NotTamError):
        store = StudioStore.open(tmp_path)
        try:
            tam_prices.purchase_guide_values(store, ids["chulane_deck"], "main", [ids["c_ok"]])
        finally:
            store.close()
