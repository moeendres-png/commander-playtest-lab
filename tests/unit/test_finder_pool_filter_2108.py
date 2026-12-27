"""Card pool of Chulane and Tam (#2108): budget caps, over-budget hiding, unknown prices,
data problems, manifest integrity and the builder's relevant pool."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import builder, finder_pool_core, ratings, web
from commander_lab.studio.store import DataClass, StudioStore
from tests.unit import studio_answer_models as answer_models

CHULANE_OID = "ebf7ce9b-9e5e-4557-9e28-76556997f0ee"
TAM_OID = "c92c7744-0c92-4a36-9ada-4ffca812009e"
CARPET_OID = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412"
SOL_RING_OID = "6ad8011d-3471-4369-9d68-b264cc027487"
DYRAD_ARBOR_OID = "e996cd67-739c-40f4-b276-0042acf26c71"

OID_OWNED_EXPENSIVE = "10000000-0000-4000-8000-000000000001"
OID_CREATURE_500 = "10000000-0000-4000-8000-000000000002"
OID_CREATURE_501 = "10000000-0000-4000-8000-000000000003"
OID_SPELL_200 = "10000000-0000-4000-8000-000000000004"
OID_SPELL_201 = "10000000-0000-4000-8000-000000000005"
OID_PW_1500 = "10000000-0000-4000-8000-000000000006"
OID_PW_1501 = "10000000-0000-4000-8000-000000000007"
OID_UNKNOWN_PRICE = "10000000-0000-4000-8000-000000000008"
OID_BANNED_OWNED = "4692740f-be90-459f-8d90-c4ae71771595"
CHULANE_POOL = "/api/pool?commander=Chulane%2C+Teller+of+Tales"


def _seed_synthetic_studio(tmp_path: Path) -> Path:
    store = StudioStore.open(tmp_path)
    try:
        src = store.register_source(
            title="synthetic-seed",
            data_class=DataClass.ORIGINAL_SOURCE,
            url="https://example.invalid/seed",
            snapshot_date="2026-12-17",
            sha256="a" * 64,
        )
        conn = store.connection
        commanders = [
            (
                "card:chulane",
                CHULANE_OID,
                "Chulane, Teller of Tales",
                "WUG",
                "Legendary Creature — Human Druid",
                1,
                1,
            ),
            (
                "card:tam",
                TAM_OID,
                "Tam, the Possibility",
                "WUBRG",
                "Legendary Creature — Gorgon Wizard",
                1,
                1,
            ),
            ("card:owned_exp", OID_OWNED_EXPENSIVE, "Owned Expensive Relic", "U", "Artifact", 1, 1),
            ("card:banned", OID_BANNED_OWNED, "Banned Owned Card", "W", "Enchantment", 0, 1),
        ]
        for cid, oid, name, ci, tl, legal, owned in commanders:
            conn.execute(
                "INSERT INTO card(card_id, oracle_id, oracle_name, color_identity, type_line, "
                "is_basic_land, commander_legal, source_id) VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
                (cid, oid, name, ci, tl, legal, src),
            )
            if owned:
                conn.execute(
                    "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, "
                    "available_lower_bound, quantity_exact, source_id) VALUES (?, 1, 1, 0, 1, 1, ?)",
                    (cid, src),
                )

        scry_cards = [
            (
                OID_CREATURE_500,
                "Creature At 500",
                "Creature — Elf",
                "G",
                "normal",
                "https://cards.scryfall.io/normal/c500.jpg",
            ),
            (
                OID_CREATURE_501,
                "Creature Over 501",
                "Creature — Beast",
                "G",
                "normal",
                "https://cards.scryfall.io/normal/c501.jpg",
            ),
            (
                OID_SPELL_200,
                "Spell At 200",
                "Instant",
                "U",
                "normal",
                "https://cards.scryfall.io/normal/s200.jpg",
            ),
            (
                OID_SPELL_201,
                "Spell Over 201",
                "Sorcery",
                "W",
                "normal",
                "https://cards.scryfall.io/normal/s201.jpg",
            ),
            (
                OID_PW_1500,
                "Walker At 1500",
                "Creature // Planeswalker",
                "B",
                "transform",
                "https://cards.scryfall.io/normal/pw1500.jpg",
            ),
            (
                OID_PW_1501,
                "Walker Over 1501",
                "Legendary Planeswalker",
                "R",
                "normal",
                "https://cards.scryfall.io/normal/pw1501.jpg",
            ),
            (OID_UNKNOWN_PRICE, "Unpriced TRC Card", "Artifact", "G", "normal", None),
            (
                DYRAD_ARBOR_OID,
                "Dryad Arbor",
                "Land Creature — Forest Dryad",
                "G",
                "normal",
                "https://cards.scryfall.io/normal/da.jpg",
            ),
            (
                SOL_RING_OID,
                "Sol Ring",
                "Artifact",
                "",
                "normal",
                "https://cards.scryfall.io/normal/sol.jpg",
            ),
            (
                CARPET_OID,
                "Carpet of Flowers",
                "Enchantment",
                "G",
                "normal",
                "https://cards.scryfall.io/normal/carpet.jpg",
            ),
        ]
        for oid, name, tl, ci, layout, img in scry_cards:
            conn.execute(
                "INSERT INTO scryfall_card(oracle_id, scryfall_id, name, front_name, layout, mana_cost, "
                "mana_value, type_line, oracle_text, color_identity, commander_legality, keywords, "
                "produced_mana, image_front, source_id) "
                "VALUES (?, ?, ?, ?, ?, '{1}', 1.0, ?, 'Synthetic text.', ?, 'legal', '[]', '', ?, ?)",
                (oid, oid, name, name.split(" // ")[0], layout, tl, ci, img, src),
            )
            conn.execute(
                "INSERT INTO scryfall_card_paper(oracle_id, source_id, in_paper) VALUES (?, ?, 1)",
                (oid, src),
            )

        # Sentinel prices stored in local SQLite prove the pool never reads price tables.
        for oid, cents in (
            (OID_OWNED_EXPENSIVE, 99999),
            (OID_CREATURE_500, 500),
            (OID_CREATURE_501, 501),
            (OID_SPELL_200, 200),
            (OID_SPELL_201, 201),
            (OID_PW_1500, 1500),
            (OID_PW_1501, 1501),
            (DYRAD_ARBOR_OID, 300),
            (SOL_RING_OID, 250),
            (CARPET_OID, 900),
        ):
            conn.execute(
                "INSERT INTO tam_price_eur(oracle_id, eur_cents, finish, set_code, collector_number) "
                "VALUES (?, ?, 'nonfoil', 'tst', '1')",
                (oid, cents),
            )
        conn.commit()
    finally:
        store.close()

    overlay_dir = tmp_path / "finder_pool_2108"
    overlay_dir.mkdir(parents=True)

    def _overlay_row(
        deck: str,
        oid: str,
        name: str,
        type_line: str,
        cat: str,
        in_budget: bool | None,
        bucket: str,
        *,
        problem_type: str = "",
        layout: str = "normal",
    ) -> dict[str, object]:
        row: dict[str, object] = {
            "commander": deck,
            "oracle_id": oid,
            "name": name,
            "type_line": type_line,
            "layout": layout,
            "budget_category": cat,
            "ownership_status": "nicht_besitz",
            "in_budget": in_budget,
            "filter_bucket": bucket,
        }
        if problem_type:
            row["problem_type"] = problem_type
        return row

    overlay_files: dict[str, list[dict[str, object]]] = {
        "relevante_karten_chulane.jsonl": [
            _overlay_row(
                "chulane",
                OID_CREATURE_500,
                "Creature At 500",
                "Creature — Elf",
                "Kreatur",
                True,
                "relevant_unowned_in_budget",
            ),
            _overlay_row(
                "chulane",
                OID_SPELL_200,
                "Spell At 200",
                "Instant",
                "Sonstige",
                True,
                "relevant_unowned_in_budget",
            ),
        ],
        "bewertete_karten_ausserhalb_budget_chulane.jsonl": [
            _overlay_row(
                "chulane",
                OID_CREATURE_501,
                "Creature Over 501",
                "Creature — Beast",
                "Kreatur",
                False,
                "excluded_over_budget_rated",
            ),
            _overlay_row(
                "chulane",
                OID_SPELL_201,
                "Spell Over 201",
                "Sorcery",
                "Sonstige",
                False,
                "excluded_over_budget_rated",
            ),
            _overlay_row(
                "chulane",
                DYRAD_ARBOR_OID,
                "Dryad Arbor",
                "Land Creature — Forest Dryad",
                "Sonstige",
                False,
                "excluded_over_budget_rated",
            ),
            _overlay_row(
                "chulane",
                SOL_RING_OID,
                "Sol Ring",
                "Artifact",
                "Sonstige",
                False,
                "excluded_over_budget_rated",
            ),
            _overlay_row(
                "chulane",
                CARPET_OID,
                "Carpet of Flowers",
                "Enchantment",
                "Sonstige",
                False,
                "excluded_over_budget_rated",
            ),
        ],
        "datenprobleme_und_ungeklaerte_preise_chulane.jsonl": [
            _overlay_row(
                "chulane",
                OID_UNKNOWN_PRICE,
                "Unpriced TRC Card",
                "Artifact",
                "Sonstige",
                None,
                "unknown_price_unowned",
                problem_type="preis_unbekannt",
            ),
        ],
        "relevante_karten_tam.jsonl": [
            _overlay_row(
                "tam",
                SOL_RING_OID,
                "Sol Ring",
                "Artifact",
                "Sonstige",
                True,
                "relevant_unowned_in_budget",
            ),
            _overlay_row(
                "tam",
                DYRAD_ARBOR_OID,
                "Dryad Arbor",
                "Land Creature — Forest Dryad",
                "Sonstige",
                True,
                "relevant_unowned_in_budget",
            ),
            _overlay_row(
                "tam",
                OID_PW_1500,
                "Walker At 1500",
                "Creature // Planeswalker",
                "Planeswalker",
                True,
                "relevant_unowned_in_budget",
                layout="transform",
            ),
        ],
        "bewertete_karten_ausserhalb_budget_tam.jsonl": [
            _overlay_row(
                "tam",
                OID_PW_1501,
                "Walker Over 1501",
                "Legendary Planeswalker",
                "Planeswalker",
                False,
                "excluded_over_budget_rated",
            ),
            _overlay_row(
                "tam",
                CARPET_OID,
                "Carpet of Flowers",
                "Enchantment",
                "Sonstige",
                False,
                "excluded_over_budget_rated",
            ),
        ],
        "datenprobleme_und_ungeklaerte_preise_tam.jsonl": [
            _overlay_row(
                "tam",
                OID_UNKNOWN_PRICE,
                "Unpriced TRC Card",
                "Artifact",
                "Sonstige",
                None,
                "unknown_price_unowned",
                problem_type="preis_unbekannt",
            ),
        ],
    }
    for fname, items in overlay_files.items():
        path = overlay_dir / fname
        path.write_text("".join(json.dumps(item) + "\n" for item in items), encoding="utf-8")
    _write_manifest(overlay_dir)
    return tmp_path


def _write_manifest(overlay_dir: Path) -> None:
    lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(overlay_dir.glob("*.jsonl"))
    ]
    (overlay_dir / "MANIFEST.sha256").write_text("".join(lines), encoding="utf-8")


def _classify(data_dir: Path, deck: str) -> dict[str, dict[str, object]]:
    overlay, _ = finder_pool_core.load_local_pool_overlay(data_dir, deck)
    store = StudioStore.open(data_dir)
    try:
        return finder_pool_core.classify_store_pool(store.connection, deck, overlay=overlay)
    finally:
        store.close()


def test_budget_caps() -> None:
    cap = finder_pool_core.budget_cap_cents
    assert cap("chulane", "Creature — Elf") == ("Kreatur", 500)
    assert cap("chulane", "Land Creature — Forest Dryad") == ("Sonstige", 200)
    assert cap("chulane", "Legendary Planeswalker") == ("Planeswalker", 200)
    assert cap("tam", "Creature // Planeswalker", "transform") == ("Planeswalker", 1500)
    assert cap("tam", "Instant") == ("Sonstige", 500)


def test_pool_status_keeps_owned_and_never_reads_an_unknown_price_as_zero(tmp_path: Path) -> None:
    data_dir = _seed_synthetic_studio(tmp_path)
    chulane = _classify(data_dir, "chulane")
    status = {oid: row["pool_status"] for oid, row in chulane.items()}
    assert status[OID_OWNED_EXPENSIVE] == finder_pool_core.POOL_STATUS_OWNED
    assert OID_BANNED_OWNED not in status and CHULANE_OID not in status
    for oid in (OID_CREATURE_500, OID_SPELL_200):
        assert status[oid] == finder_pool_core.POOL_STATUS_WITHIN_BUDGET
    for oid in (OID_CREATURE_501, OID_SPELL_201, SOL_RING_OID, CARPET_OID, DYRAD_ARBOR_OID):
        assert status[oid] == finder_pool_core.POOL_STATUS_OVER_BUDGET_HIDDEN
    assert status[OID_UNKNOWN_PRICE] == finder_pool_core.POOL_STATUS_BUDGET_UNKNOWN
    assert chulane[OID_UNKNOWN_PRICE]["in_budget"] is None
    assert not any("price" in key or "cents" in key for row in chulane.values() for key in row)

    tam = _classify(data_dir, "tam")
    for oid in (SOL_RING_OID, DYRAD_ARBOR_OID, OID_PW_1500):
        assert tam[oid]["pool_status"] == finder_pool_core.POOL_STATUS_WITHIN_BUDGET
    for oid in (OID_PW_1501, CARPET_OID):
        assert tam[oid]["pool_status"] == finder_pool_core.POOL_STATUS_OVER_BUDGET_HIDDEN


def test_data_problem_rows_never_enter_the_pool(tmp_path: Path) -> None:
    data_dir = _seed_synthetic_studio(tmp_path)
    overlay_dir = data_dir / "finder_pool_2108"
    problem_oid = "40000000-0000-4000-8000-000000000099"
    path = overlay_dir / "datenprobleme_und_ungeklaerte_preise_chulane.jsonl"
    row = {
        "commander": "chulane",
        "oracle_id": problem_oid,
        "name": "Synthetic Banned Owned",
        "type_line": "Enchantment",
        "ownership_status": "besitz",
        "problem_type": "nicht_commander_legal",
    }
    path.write_text(path.read_text(encoding="utf-8") + json.dumps(row) + "\n", encoding="utf-8")
    _write_manifest(overlay_dir)
    overlay, _ = finder_pool_core.load_local_pool_overlay(data_dir, "chulane")
    assert OID_UNKNOWN_PRICE in overlay
    assert problem_oid not in overlay
    assert problem_oid not in _classify(data_dir, "chulane")


def test_a_tampered_overlay_fails_closed(tmp_path: Path) -> None:
    data_dir = _seed_synthetic_studio(tmp_path)
    path = data_dir / "finder_pool_2108" / "relevante_karten_chulane.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="checksum mismatch"):
        finder_pool_core.load_local_pool_overlay(data_dir, "chulane")
    with TestClient(web.create_app(data_dir)) as client:
        answer = client.get(f"{CHULANE_POOL}&include_unowned=true&relevant_pool=true")
        assert answer.status_code == 422
        assert client.get("/api/ratings/chulane").status_code == 503


def test_builder_relevant_pool_hides_over_budget_and_can_show_it(tmp_path: Path) -> None:
    data_dir = _seed_synthetic_studio(tmp_path)
    with TestClient(web.create_app(data_dir)) as client:
        answer = client.get(f"{CHULANE_POOL}&include_unowned=true&relevant_pool=true&players=8")
        assert answer.status_code == 200
        body = answer.json()
        answer_models.PoolAnswer.model_validate(body)
        assert body["relevant_pool"] is True and body["rating_players"] == 8
        cards = {card["oracle_id"]: card for card in body["cards"]}
        assert cards[OID_OWNED_EXPENSIVE]["pool_status"] == finder_pool_core.POOL_STATUS_OWNED
        assert cards[OID_CREATURE_500]["pool_status"] == (
            finder_pool_core.POOL_STATUS_WITHIN_BUDGET
        )
        assert OID_CREATURE_501 not in cards and OID_SPELL_201 not in cards
        assert OID_UNKNOWN_PRICE not in cards  # an unknown price is not "within budget"
        assert body["relevant_pool_summary"]["hidden_omitted"] >= 2

        shown = client.get(
            f"{CHULANE_POOL}&include_unowned=true&relevant_pool=true&include_hidden_over_budget=true"
        ).json()
        over = {card["oracle_id"]: card for card in shown["cards"]}[OID_CREATURE_501]
        assert over["pool_status"] == finder_pool_core.POOL_STATUS_OVER_BUDGET_HIDDEN

    store = StudioStore.open(data_dir)
    try:
        with pytest.raises(ValueError, match="include_unowned"):
            builder.pool_cards(store, ["Chulane, Teller of Tales"], relevant_pool=True)
    finally:
        store.close()


def _broken_ratings(tmp_path: Path, how: str) -> Path:
    """A ratings folder that the loader must refuse."""
    folder = tmp_path / "broken-ratings"
    folder.mkdir()
    if how == "missing":
        return folder
    files = {}
    for deck in ratings.DECKS:
        (folder / deck).mkdir()
        block = folder / deck / "20270101-a.jsonl"
        block.write_text("{}\n", encoding="utf-8")
        files[f"{deck}/{block.name}"] = ratings.file_entry(block)
    manifest = {"files": files}
    if how == "digest":
        for entry in files.values():
            entry["sha256"] = "0" * 64
    (folder / "manifest.json").write_text(
        "{}" if how == "no-file-list" else json.dumps(manifest), encoding="utf-8"
    )
    return folder


@pytest.mark.parametrize("how", ["missing", "digest", "no-file-list", "empty-row"])
@pytest.mark.parametrize("deck", sorted(ratings.DECKS))
def test_the_builder_works_without_ratings_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deck: str, how: str
) -> None:
    data_dir = _seed_synthetic_studio(tmp_path / "studio")
    broken = _broken_ratings(tmp_path, how)
    real_load = ratings.load
    monkeypatch.setattr(ratings, "load", lambda name, folder=broken: real_load(name, folder))
    params: dict[str, str | int] = {"commander": ratings.DECKS[deck], "players": 8}
    with TestClient(web.create_app(data_dir), raise_server_exceptions=False) as client:
        answer = client.get("/api/pool", params=params)
        assert answer.status_code == 200, answer.text
        body = answer.json()
        answer_models.PoolAnswer.model_validate(body)
        assert body["rating_unavailable"] is True
        assert body["cards"]
        assert not any(key.startswith("rating_") for card in body["cards"] for key in card)
        assert "rating_players" not in body

        board = client.get(f"/api/ratings/{deck}")
        assert board.status_code == 503
        assert board.json()["detail"] == "Card ratings unavailable."


def test_an_intact_pool_does_not_report_missing_ratings(tmp_path: Path) -> None:
    data_dir = _seed_synthetic_studio(tmp_path)
    with TestClient(web.create_app(data_dir)) as client:
        body = client.get(CHULANE_POOL).json()
        assert "rating_unavailable" not in body and body["rating_players"] == 6
