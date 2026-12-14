"""Catalog-only Finder detail panels before the user adds a purchase. Refs #2123."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import StudioStore, card_understanding, card_understanding_v4
from commander_lab.studio.web import create_app
from tests.unit.test_studio_builder import _fill, _insert_scryfall

CMD = "Chulane, Teller of Tales"


def test_purchase_reads_roles_without_acquiring_card_or_inventing_a_rating(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    db = store.connection
    _insert_scryfall(store, oracle_id="first", name="First", colors="G", type_line="Creature")
    db.execute(
        "INSERT INTO card_role SELECT oracle_id, 'ramp', source_id FROM scryfall_card WHERE oracle_id IN ('first','oracle-swarm-rat')"
    )
    db.execute("UPDATE scryfall_card SET mana_value = NULL WHERE oracle_id = 'first'")
    rat = db.execute("SELECT card_id FROM card WHERE oracle_id = 'oracle-swarm-rat'").fetchone()[0]
    db.commit()
    store.close()
    monkeypatch.setattr(card_understanding, "load_cached", lambda: {})
    monkeypatch.setattr(card_understanding_v4, "load_cached", lambda: {})
    body = {
        "commander": "Test Commander",
        "deck_card_ids": [rat],
        "card_id": "scryfall:first",
        "mode": "cut",
    }
    with TestClient(create_app(tmp_path / "studio"), headers={"X-Studio": "1"}) as client:
        for path in ("understanding", "understanding/v4"):
            url = "/api/cards/scryfall:first/" + path
            response = client.get(url, params={"commander": CMD})
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["karte"] == "First" and result["card_id"] == "scryfall:first"
            assert result["bewertet"] is False
            assert result["kriterien"] and all(item["zahl"] is None for item in result["kriterien"])
            assert (
                client.get(url, params={"commander": "Tam, the Possibility"}).json()["anzeigen"]
                is False
            )
        response = client.post("/api/swap", json=body)
        assert response.status_code == 200, response.text
        assert response.json()["roles"] == ["ramp"]
        assert [row["card_id"] for row in response.json()["items"]] == [rat]
        assert response.json()["items"][0]["mv_delta"] is None
        alias = client.post("/api/swap", json={**body, "card_id": "scryfall:oracle-swarm-rat"})
        assert alias.status_code == 200 and alias.json()["items"] == []
    check = StudioStore.open(tmp_path / "studio")
    try:
        for table in ("card", "inventory"):
            assert not check.connection.execute(
                f"SELECT 1 FROM {table} WHERE card_id='scryfall:first'"
            ).fetchall()
    finally:
        check.close()


@pytest.mark.parametrize(
    "key", ["scryfall:missing", "scryfall:oracle-swarm-rat", "oracle-swarm-rat"]
)
def test_missing_or_crossed_panel_keys_still_return_404(tmp_path: Path, key: str) -> None:
    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    with store.connection as db:
        db.execute(
            "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, source_id) "
            "SELECT 'scryfall:oracle-swarm-rat', 'different', 'Wrong row', 'W', source_id FROM card LIMIT 1"
        )
    store.close()
    with TestClient(create_app(tmp_path / "studio"), headers={"X-Studio": "1"}) as client:
        for path in ("understanding", "understanding/v4"):
            assert (
                client.get(f"/api/cards/{key}/{path}", params={"commander": CMD}).status_code == 404
            )
        assert (
            client.post(
                "/api/swap",
                json={
                    "commander": "Test Commander",
                    "deck_card_ids": [],
                    "mode": "cut",
                    "card_id": key,
                },
            ).status_code
            == 404
        )
