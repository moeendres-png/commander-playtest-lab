"""Tests for Studio Finder pool filter, reversible over-budget hiding, and 18-context routes (#2108)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import (
    answer_models,
    builder,
    finder_pool_filter,
    rating_release_gate,
    web,
)
from commander_lab.studio.store import DataClass, StudioStore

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

        # Sentinel prices stored in local SQLite prove finder_pool_board never reads price tables.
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

    import hashlib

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
            "has_rating": False,
            "rating_status": "unrated",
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
    manifest_lines: list[str] = []
    for fname, items in overlay_files.items():
        path = overlay_dir / fname
        path.write_text("".join(json.dumps(item) + "\n" for item in items), encoding="utf-8")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest_lines.append(f"{digest}  {fname}\n")
    (overlay_dir / "MANIFEST.sha256").write_text("".join(manifest_lines), encoding="utf-8")
    return tmp_path


def test_budget_caps_owned_preservation_and_unknown_price_never_zero() -> None:
    assert finder_pool_filter.budget_cap_cents("chulane", "Creature — Elf") == ("Kreatur", 500)
    assert finder_pool_filter.budget_cap_cents("chulane", "Land Creature — Forest Dryad") == (
        "Sonstige",
        200,
    )
    assert finder_pool_filter.budget_cap_cents("chulane", "Legendary Planeswalker") == (
        "Planeswalker",
        200,
    )
    assert finder_pool_filter.budget_cap_cents("tam", "Creature // Planeswalker", "transform") == (
        "Planeswalker",
        1500,
    )
    assert finder_pool_filter.budget_cap_cents("tam", "Instant") == ("Sonstige", 500)


def test_finder_pool_board_reversible_hiding_no_prices_and_4_8p_scaling(tmp_path: Path) -> None:
    data_dir = _seed_synthetic_studio(tmp_path)

    # Default hidden=False hides over-budget rows (Dryad Arbor @300c, Sol Ring @250c, Carpet @900c, Creature@501, Spell@201)
    ch_hidden = finder_pool_filter.finder_pool_board("chulane", 6, data_dir, include_hidden=False)
    assert ch_hidden["release_gate"]["release_status"] == "STOP"  # type: ignore[index]
    assert ch_hidden["release_gate"]["live_sf_tiers_enabled"] is False  # type: ignore[index]
    assert ch_hidden["bracket_scoring_removed"] is True
    assert ch_hidden["evidence_only"] is True
    assert ch_hidden["h_determines_tier_alone"] is True

    by_oid_hidden = {row["oracle_id"]: row for row in ch_hidden["rows"]}  # type: ignore[attr-defined]
    assert by_oid_hidden[OID_OWNED_EXPENSIVE]["pool_status"] == finder_pool_filter.POOL_STATUS_OWNED
    assert OID_BANNED_OWNED not in by_oid_hidden
    assert CHULANE_OID not in by_oid_hidden
    assert (
        by_oid_hidden[OID_CREATURE_500]["pool_status"]
        == finder_pool_filter.POOL_STATUS_WITHIN_BUDGET
    )
    assert (
        by_oid_hidden[OID_SPELL_200]["pool_status"] == finder_pool_filter.POOL_STATUS_WITHIN_BUDGET
    )
    assert OID_CREATURE_501 not in by_oid_hidden
    assert OID_SPELL_201 not in by_oid_hidden
    assert SOL_RING_OID not in by_oid_hidden
    assert CARPET_OID not in by_oid_hidden
    assert (
        by_oid_hidden[OID_UNKNOWN_PRICE]["pool_status"]
        == finder_pool_filter.POOL_STATUS_BUDGET_UNKNOWN
    )
    assert by_oid_hidden[OID_UNKNOWN_PRICE]["in_budget"] is None
    assert ch_hidden["separate_signals"] == [
        "deck_fit",
        "usage",
        "budget",
        "ownership",
        "simulation",
    ]
    for row in ch_hidden["rows"]:  # type: ignore[attr-defined]
        assert row["tier"] is None
        assert "price_cents" not in row
        assert "price_eur" not in row

    # Reversible reveal restores hidden rated cards without losing any judgment (including Carpet HOLD)
    ch_shown = finder_pool_filter.finder_pool_board("chulane", 6, data_dir, include_hidden=True)
    by_oid_shown = {row["oracle_id"]: row for row in ch_shown["rows"]}  # type: ignore[attr-defined]
    assert (
        by_oid_shown[CARPET_OID]["pool_status"] == finder_pool_filter.POOL_STATUS_OVER_BUDGET_HIDDEN
    )
    assert by_oid_shown[CARPET_OID]["status"] == "hold"
    assert by_oid_shown[CARPET_OID]["h"] is None
    assert (
        by_oid_shown[SOL_RING_OID]["pool_status"]
        == finder_pool_filter.POOL_STATUS_OVER_BUDGET_HIDDEN
    )
    assert by_oid_shown[SOL_RING_OID]["h"] is not None
    assert (
        ch_hidden["counts"]["over_budget_rated_preserved"]
        == ch_shown["counts"]["over_budget_rated_preserved"]
    )  # type: ignore[index]
    assert ch_shown["counts"]["over_budget_rated_preserved"] >= 3  # type: ignore[index]

    # TAM cap differences: Sol Ring @250c and Dryad Arbor @300c and back-face PW @1500c are within budget!
    tam_board = finder_pool_filter.finder_pool_board("tam", 6, data_dir, include_hidden=False)
    tam_by_oid = {row["oracle_id"]: row for row in tam_board["rows"]}  # type: ignore[attr-defined]
    assert tam_by_oid[SOL_RING_OID]["pool_status"] == finder_pool_filter.POOL_STATUS_WITHIN_BUDGET
    assert (
        tam_by_oid[DYRAD_ARBOR_OID]["pool_status"] == finder_pool_filter.POOL_STATUS_WITHIN_BUDGET
    )
    assert tam_by_oid[OID_PW_1500]["pool_status"] == finder_pool_filter.POOL_STATUS_WITHIN_BUDGET
    assert OID_PW_1501 not in tam_by_oid
    assert CARPET_OID not in tam_by_oid

    # Integrated 4..8P player scaling shifts scaling-affected companion cards across seats
    ch_4p = finder_pool_filter.finder_pool_board("chulane", 4, data_dir, include_hidden=True)
    ch_8p = finder_pool_filter.finder_pool_board("chulane", 8, data_dir, include_hidden=True)
    drum_oid = "03dee43b-6377-4f7b-956b-a384160322e4"
    drum_4p = {r["oracle_id"]: r for r in ch_4p["rows"]}[drum_oid]  # type: ignore[attr-defined]
    drum_8p = {r["oracle_id"]: r for r in ch_8p["rows"]}[drum_oid]  # type: ignore[attr-defined]
    assert drum_4p["h_base"] == 80 and drum_4p["h"] == 75 and drum_4p["scaling_delta"] == -5
    assert drum_8p["h_base"] == 80 and drum_8p["h"] == 90 and drum_8p["scaling_delta"] == 10


def test_http_routes_and_builder_relevant_pool_integration(tmp_path: Path) -> None:
    import hashlib

    data_dir = _seed_synthetic_studio(tmp_path)

    overlay_dir = data_dir / "finder_pool_2108"
    extra_oid = "20000000-0000-4000-8000-000000000009"
    over_budget_path = overlay_dir / "bewertete_karten_ausserhalb_budget_chulane.jsonl"
    existing_text = over_budget_path.read_text(encoding="utf-8")
    over_budget_path.write_text(
        existing_text
        + json.dumps(
            {
                "commander": "chulane",
                "oracle_id": extra_oid,
                "name": "Synthetic Wheel Preserved",
                "type_line": "Enchantment",
                "layout": "normal",
                "color_identity": "U",
                "budget_category": "Sonstige",
                "ownership_status": "nicht_besitz",
                "in_budget": False,
                "filter_bucket": "excluded_over_budget_rated",
                "has_rating": True,
                "rating_status": "single",
                "h_working": 70,
                "rating_role": "card_advantage",
                "rating_source": "finder_working_3734",
                "rating_version": "finder-first-read-20261216",
                "rating_limit": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    manifest_lines = []
    for p in sorted(overlay_dir.glob("*.jsonl")):
        manifest_lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n")
    (overlay_dir / "MANIFEST.sha256").write_text("".join(manifest_lines), encoding="utf-8")

    with TestClient(web.create_app(data_dir)) as client:
        # Legacy /api/card-assessments remains unchanged
        legacy = client.get("/api/card-assessments/chulane")
        assert legacy.status_code == 200
        assert len(legacy.json()["scores"]) == 5660

        # Bracket-free /api/finder-pool and /api/rating-release-gate routes (players 4..8)
        r_ch = client.get("/api/finder-pool/chulane?players=6&include_hidden=true")
        assert r_ch.status_code == 200
        payload = r_ch.json()
        assert payload["bracket_scoring_removed"] is True
        by_oid = {row["oracle_id"]: row for row in payload["rows"]}
        assert by_oid[extra_oid]["pool_status"] == finder_pool_filter.POOL_STATUS_OVER_BUDGET_HIDDEN
        assert by_oid[extra_oid]["h"] == 70
        assert by_oid[extra_oid]["tier"] is None

        r_4p = client.get("/api/finder-pool/chulane?players=4")
        assert r_4p.status_code == 200 and r_4p.json()["players"] == 4

        # Unexpected query parameters (including removed bracket param) and out-of-range seats return 422
        assert client.get("/api/finder-pool/chulane?commander=Chulane").status_code == 422
        assert client.get("/api/rating-release-gate/chulane?commander=Chulane").status_code == 422
        assert client.get("/api/finder-pool/tam?players=6&bracket=3").status_code == 422
        assert client.get("/api/rating-release-gate/tam?players=6&bracket=3").status_code == 422
        assert client.get("/api/finder-pool/tam?players=3").status_code == 422
        assert client.get("/api/finder-pool/tam?players=9").status_code == 422
        assert client.get("/api/rating-release-gate/tam?players=8").status_code == 200
        assert (
            client.get("/api/rating-release-gate/tam?players=8").json()["release_status"] == "STOP"
        )

        # Builder /api/pool opt-in relevant_pool=true&players=8 validates Pydantic PoolAnswer cleanly
        pool_resp = client.get(
            "/api/pool?commander=Chulane%2C+Teller+of+Tales&include_unowned=true"
            "&relevant_pool=true&players=8"
        )
        assert pool_resp.status_code == 200
        pool_json = pool_resp.json()
        answer_models.PoolAnswer.model_validate(pool_json)
        assert pool_json["relevant_pool"] is True
        assert pool_json["rating_players"] == 8
        assert pool_json["bracket_scoring_removed"] is True
        pool_oids = {c["oracle_id"] for c in pool_json["cards"] if c.get("oracle_id")}
        assert OID_OWNED_EXPENSIVE in pool_oids
        assert OID_CREATURE_500 in pool_oids
        assert OID_CREATURE_501 not in pool_oids

        # Reversible reveal in /api/pool
        pool_rev = client.get(
            "/api/pool?commander=Chulane%2C+Teller+of+Tales&include_unowned=true"
            "&relevant_pool=true&include_hidden_over_budget=true"
        )
        assert pool_rev.status_code == 200
        rev_oids = {c["oracle_id"] for c in pool_rev.json()["cards"] if c.get("oracle_id")}
        assert OID_CREATURE_501 in rev_oids

    store = StudioStore.open(data_dir)
    try:
        try:
            builder.pool_cards(store, ["Chulane, Teller of Tales"], relevant_pool=True)
            raise AssertionError("expected ValueError when include_unowned=False")
        except ValueError:
            pass
    finally:
        store.close()


def test_non_price_data_problem_overlay_rows_never_enter_active_pool(tmp_path: Path) -> None:
    import hashlib

    data_dir = _seed_synthetic_studio(tmp_path)
    overlay_dir = data_dir / "finder_pool_2108"
    banned_overlay_oid = "40000000-0000-4000-8000-000000000099"
    prob_path = overlay_dir / "datenprobleme_und_ungeklaerte_preise_chulane.jsonl"
    existing_prob = prob_path.read_text(encoding="utf-8")
    prob_path.write_text(
        existing_prob
        + json.dumps(
            {
                "commander": "chulane",
                "oracle_id": banned_overlay_oid,
                "name": "Synthetic Banned Owned",
                "type_line": "Enchantment",
                "layout": "normal",
                "color_identity": "W",
                "ownership_status": "besitz",
                "problem_type": "nicht_commander_legal",
                "has_rating": False,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    manifest_lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
        for p in sorted(overlay_dir.glob("*.jsonl"))
    ]
    (overlay_dir / "MANIFEST.sha256").write_text("".join(manifest_lines), encoding="utf-8")

    board = finder_pool_filter.finder_pool_board("chulane", 6, data_dir, include_hidden=True)
    oids = {row["oracle_id"] for row in board["rows"]}  # type: ignore[attr-defined]
    assert banned_overlay_oid not in oids


@pytest.mark.parametrize("corruption_mode", ["tampered", "missing"])
def test_tampered_or_missing_qualified_dataset_fails_closed_everywhere(
    tmp_path: Path,
    corruption_mode: str,
) -> None:
    import hashlib

    data_dir = _seed_synthetic_studio(tmp_path / "studio")
    import_dir = tmp_path / "import"
    import_dir.mkdir(parents=True)
    dataset_bytes = (
        "\n".join(
            [
                json.dumps(
                    {
                        "oracle_id": OID_SPELL_200,
                        "name": "Spell At 200",
                        "deck": "chulane",
                        "land": False,
                        "status": "reviewed",
                        "h_base": 80,
                    }
                ),
                json.dumps(
                    {
                        "oracle_id": SOL_RING_OID,
                        "name": "Sol Ring",
                        "deck": "chulane",
                        "land": False,
                        "status": "reviewed",
                        "h_base": 95,
                    }
                ),
                json.dumps(
                    {
                        "oracle_id": CARPET_OID,
                        "name": "Carpet of Flowers",
                        "deck": "chulane",
                        "land": False,
                        "status": "hold",
                        "h_base": None,
                    }
                ),
            ]
        )
        + "\n"
    ).encode("utf-8")
    dataset_path = import_dir / "chulane.jsonl"
    dataset_path.write_bytes(dataset_bytes)
    receipt_path = import_dir / "chulane_receipt.json"
    receipt_path.write_text(
        json.dumps(
            {
                "schema": rating_release_gate.RECEIPT_SCHEMA,
                "deck": "chulane",
                "bracket_scoring_removed": True,
                "supported_players": [4, 5, 6, 7, 8],
                "qualification_scope": rating_release_gate.SCOPE_FULL,
                "c3_c4_counted_as_fresh": False,
                "h_only_tier_rule": True,
                "carpet_of_flowers_chulane_hold_preserved": True,
                "family_a_id": "family-alpha",
                "family_b_id": "family-beta",
                "dataset_sha256": hashlib.sha256(dataset_bytes).hexdigest(),
                "manifest_sha256": hashlib.sha256(b"manifest").hexdigest(),
                "custodian_attestation_sha256": hashlib.sha256(b"custodian").hexdigest(),
                "family_a_attestation_sha256": hashlib.sha256(b"family-a").hexdigest(),
                "family_b_attestation_sha256": hashlib.sha256(b"family-b").hexdigest(),
                "gates": {
                    gate_name: {"status": "PASS", "detail": "synthetic pass"}
                    for gate_name in rating_release_gate.REQUIRED_GATES
                },
            }
        ),
        encoding="utf-8",
    )

    rating_release_gate.production_import_dataset(
        data_dir,
        "chulane",
        6,
        dataset_path=dataset_path,
        receipt_path=receipt_path,
        repo_root=tmp_path / "repo",
    )

    # Positive baseline before corruption: live S-F tiers enabled only when dataset matches receipt
    clean_board = finder_pool_filter.finder_pool_board("chulane", 6, data_dir)
    assert clean_board["evidence_only"] is False
    assert clean_board["release_gate"]["release_status"] == "PASS"  # type: ignore[index]
    clean_rows = {row["oracle_id"]: row for row in clean_board["rows"]}  # type: ignore[attr-defined]
    assert clean_rows[OID_SPELL_200]["tier"] == "A"

    # Corrupt or delete stored qualified dataset while valid receipt remains in place
    stored_jsonl = data_dir / "qualified_ratings" / "chulane.jsonl"
    if corruption_mode == "tampered":
        stored_jsonl.write_bytes(stored_jsonl.read_bytes() + b" ")
    else:
        stored_jsonl.unlink()

    board = finder_pool_filter.finder_pool_board("chulane", 6, data_dir)
    assert board["evidence_only"] is True
    assert board["context_status"] == "working_evidence_6p_anchor_4_8p_scaling"
    gate = board["release_gate"]
    assert gate["release_status"] == "STOP"  # type: ignore[index]
    assert gate["live_sf_tiers_enabled"] is False  # type: ignore[index]
    assert gate["nonland_sf_tiers_enabled"] is False  # type: ignore[index]
    assert gate["land_sf_tiers_enabled"] is False  # type: ignore[index]
    assert gate["evidence_only"] is True  # type: ignore[index]
    assert "qualified_dataset_integrity" in gate["blocking_gates"]  # type: ignore[index]
    assert all(row["tier"] is None for row in board["rows"])  # type: ignore[attr-defined]

    board_hid = finder_pool_filter.finder_pool_board("chulane", 6, data_dir, include_hidden=True)
    by_oid = {row["oracle_id"]: row for row in board_hid["rows"]}  # type: ignore[attr-defined]
    assert by_oid[SOL_RING_OID]["status"] == "reviewed"
    assert by_oid[SOL_RING_OID]["h"] == 95
    assert by_oid[SOL_RING_OID]["tier"] is None
    assert all(row["tier"] is None for row in board_hid["rows"])  # type: ignore[attr-defined]

    # Direct attach_pool_ratings call must fail closed as well
    sample_pool: dict[str, object] = {
        "cards": [
            {
                "oracle_id": SOL_RING_OID,
                "name": "Sol Ring",
                "group": "Artifact",
            }
        ],
        "unowned": [
            {
                "oracle_id": OID_SPELL_200,
                "name": "Spell At 200",
                "group": "Instant",
            }
        ],
    }
    attached = finder_pool_filter.attach_pool_ratings(
        sample_pool,
        ["Chulane, Teller of Tales"],
        players=6,
        folder=data_dir,
    )
    assert attached["rating_release_status"] == "STOP"
    assert attached["rating_live_sf_enabled"] is False
    assert sample_pool["cards"][0]["rating_tier"] is None  # type: ignore[index]
    assert sample_pool["unowned"][0]["rating_tier"] is None  # type: ignore[index]

    # End-to-end HTTP checks on /api/finder-pool and /api/pool
    with TestClient(web.create_app(data_dir)) as client:
        finder_resp = client.get("/api/finder-pool/chulane?players=6")
        assert finder_resp.status_code == 200
        fjson = finder_resp.json()
        assert fjson["evidence_only"] is True
        assert fjson["release_gate"]["release_status"] == "STOP"
        assert fjson["release_gate"]["live_sf_tiers_enabled"] is False
        assert "qualified_dataset_integrity" in fjson["release_gate"]["blocking_gates"]
        assert all(row["tier"] is None for row in fjson["rows"])

        pool_resp = client.get(
            "/api/pool?commander=Chulane%2C+Teller+of+Tales&include_unowned=true"
            "&relevant_pool=true&players=6"
        )
        assert pool_resp.status_code == 200
        pjson = pool_resp.json()
        answer_models.PoolAnswer.model_validate(pjson)
        assert pjson["rating_release_status"] == "STOP"
        assert pjson["rating_live_sf_enabled"] is False
        assert len(pjson["cards"]) >= 1
        assert all(c["rating_tier"] is None for c in pjson["cards"])
        assert all(c["rating_tier"] is None for c in pjson.get("unowned", []))


def _install_synthetic_l3(tmp_path: Path, data_dir: Path) -> None:
    """Exercise the production parser using test bytes, never real custody or qualification."""
    import hashlib

    inputs = tmp_path / "synthetic-l3-inputs"
    inputs.mkdir()
    rows = [
        {
            "oracle_id": OID_OWNED_EXPENSIVE,
            "name": "Owned Expensive Relic",
            "deck": "chulane",
            "land": False,
            "status": "reviewed",
            "h_base": 80,
            "player_scaling": {
                "direction": "positive",
                "mechanism": "direct",
                "deltas": {"4": -10, "5": -5, "6": 0, "7": 5, "8": 10},
                "note": "Test fixture delta.",
                "confidence": "qualified",
                "source": "synthetic_fixture",
            },
        },
        {
            "oracle_id": OID_SPELL_200,
            "name": "Spell At 200",
            "deck": "chulane",
            "land": False,
            "status": "reviewed",
            "h_base": 75,
        },
        {
            "oracle_id": OID_CREATURE_500,
            "name": "Creature At 500",
            "deck": "chulane",
            "land": False,
            "status": "hold",
            "h_base": None,
        },
        {
            "oracle_id": DYRAD_ARBOR_OID,
            "name": "Dryad Arbor",
            "deck": "chulane",
            "land": True,
            "status": "reviewed",
            "h_base": 85,
        },
        {
            "oracle_id": CARPET_OID,
            "name": "Carpet of Flowers",
            "deck": "chulane",
            "land": False,
            "status": "hold",
            "h_base": None,
        },
    ]
    dataset_path = inputs / "synthetic_rows.jsonl"
    dataset_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    receipt_path = inputs / "synthetic_receipt.json"
    receipt_path.write_text(
        json.dumps(
            {
                "schema": rating_release_gate.RECEIPT_SCHEMA,
                "deck": "chulane",
                "bracket_scoring_removed": True,
                "supported_players": [4, 5, 6, 7, 8],
                "qualification_scope": rating_release_gate.SCOPE_NONLAND_L3,
                "owner_l3_decision_ref": "synthetic_fixture_not_real_custody",
                "land_lane_hold": True,
                "c3_c4_counted_as_fresh": False,
                "h_only_tier_rule": True,
                "carpet_of_flowers_chulane_hold_preserved": True,
                "family_a_id": "test-family-a",
                "family_b_id": "test-family-b",
                "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
                "manifest_sha256": "1" * 64,
                "custodian_attestation_sha256": "2" * 64,
                "family_a_attestation_sha256": "3" * 64,
                "family_b_attestation_sha256": "4" * 64,
                "gates": {
                    name: {
                        "status": "NOT_RUN" if name == "fresh_land_panels_qualified" else "PASS",
                        "detail": "Synthetic regression fixture, no real qualification.",
                    }
                    for name in rating_release_gate.REQUIRED_GATES
                },
            }
        ),
        encoding="utf-8",
    )
    rating_release_gate.production_import_dataset(
        data_dir, "chulane", dataset_path=dataset_path, receipt_path=receipt_path
    )


def test_studio_l3_keeps_working_rows_and_refreshes_same_url_when_dataset_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = _seed_synthetic_studio(tmp_path / "synthetic-studio")
    _install_synthetic_l3(tmp_path, data_dir)
    original_load = finder_pool_filter._load_working_scores

    def working_scores(*args, **kwargs):
        rows = original_load(*args, **kwargs)
        rows[OID_CREATURE_500] = {
            "name": "Creature At 500",
            "status": "reviewed",
            "h_base": 95,
            "role": "",
        }
        rows[DYRAD_ARBOR_OID] = {
            "name": "Dryad Arbor",
            "status": "single",
            "h_base": 40,
            "land": True,
            "role": "",
        }
        return rows

    monkeypatch.setattr(finder_pool_filter, "_load_working_scores", working_scores)
    with TestClient(web.create_app(data_dir)) as client:
        for players, expected_h, tier in [
            (4, 70, "B"),
            (5, 75, "A"),
            (6, 80, "A"),
            (7, 85, "A"),
            (8, 90, "S"),
        ]:
            base = f"/api/finder-pool/chulane?players={players}"
            board = client.get(base).json()
            assert board["context_status"] == "qualified_nonland_l3_land_hold"
            assert board["release_gate"]["land_sf_tiers_enabled"] is False
            rows = {r["oracle_id"]: r for r in board["rows"]}
            assert rows[OID_OWNED_EXPENSIVE]["owned"] is True
            assert rows[OID_OWNED_EXPENSIVE]["h_base"] == 80
            assert rows[OID_OWNED_EXPENSIVE]["h"] == expected_h
            assert rows[OID_OWNED_EXPENSIVE]["tier"] == tier
            assert rows[OID_CREATURE_500]["h"] == 95
            assert rows[OID_CREATURE_500]["status"] == "reviewed"
            assert rows[OID_CREATURE_500]["tier"] is None
            assert rows[OID_SPELL_200]["tier"] == ("A" if players == 6 else None)
            assert rows[OID_UNKNOWN_PRICE]["in_budget"] is None
            assert DYRAD_ARBOR_OID not in rows
            hidden = {
                r["oracle_id"]: r for r in client.get(base + "&include_hidden=true").json()["rows"]
            }
            assert hidden[DYRAD_ARBOR_OID]["h_base"] == 40
            assert hidden[DYRAD_ARBOR_OID]["status"] == "single"
            assert hidden[DYRAD_ARBOR_OID]["tier"] is None
            assert hidden[CARPET_OID]["h"] is None and hidden[CARPET_OID]["status"] == "hold"
            assert hidden[SOL_RING_OID]["h"] == 95 and hidden[SOL_RING_OID]["tier"] is None

        requests = [
            ("/api/pool?commander=Chulane%2C+Teller+of+Tales", 6),
            ("/api/pool?commander=Chulane%2C+Teller+of+Tales&players=8", 8),
        ]
        for url, players in requests:
            pool = client.get(url).json()
            assert pool["rating_players"] == players
            assert pool["rating_release_status"] == "RELEASED_NONLAND_L3_LAND_HOLD"
            owned = next(row for row in pool["cards"] if row["oracle_id"] == OID_OWNED_EXPENSIVE)
            assert owned["rating_tier"] == ("A" if players == 6 else "S")
        status_url = "/api/rating-release-gate/chulane?players=8"
        assert client.get(status_url).json()["release_status"] == "RELEASED_NONLAND_L3_LAND_HOLD"
        assert (
            client.get("/api/rating-release-gate/tam?players=8").json()["release_status"] == "STOP"
        )

        # No SQLite change and identical URLs: every consumer must withdraw released tiers.
        (data_dir / "qualified_ratings" / "chulane.jsonl").unlink()
        gate = client.get(status_url).json()
        assert gate["release_status"] == "STOP"
        assert "qualified_dataset_integrity" in gate["blocking_gates"]
        for url, _ in requests:
            pool = client.get(url).json()
            assert pool["rating_release_status"] == "STOP"
            assert all(row["rating_tier"] is None for row in pool["cards"])
        board = client.get("/api/finder-pool/chulane?players=8").json()
        assert board["release_gate"] == gate


def _install_synthetic_full_release(
    tmp_path: Path, data_dir: Path, rows: list[dict[str, object]]
) -> None:
    """Install a fully released synthetic dataset through the production importer."""
    import hashlib

    inputs = tmp_path / "synthetic-full-inputs"
    inputs.mkdir()
    dataset_path = inputs / "synthetic_rows.jsonl"
    dataset_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    receipt_path = inputs / "synthetic_receipt.json"
    receipt_path.write_text(
        json.dumps(
            {
                "schema": rating_release_gate.RECEIPT_SCHEMA,
                "deck": "chulane",
                "bracket_scoring_removed": True,
                "supported_players": [4, 5, 6, 7, 8],
                "qualification_scope": rating_release_gate.SCOPE_FULL,
                "c3_c4_counted_as_fresh": False,
                "h_only_tier_rule": True,
                "carpet_of_flowers_chulane_hold_preserved": True,
                "family_a_id": "family-alpha",
                "family_b_id": "family-beta",
                "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
                "manifest_sha256": "1" * 64,
                "custodian_attestation_sha256": "2" * 64,
                "family_a_attestation_sha256": "3" * 64,
                "family_b_attestation_sha256": "4" * 64,
                "gates": {
                    name: {"status": "PASS", "detail": "Synthetic regression fixture."}
                    for name in rating_release_gate.REQUIRED_GATES
                },
            }
        ),
        encoding="utf-8",
    )
    rating_release_gate.production_import_dataset(
        data_dir,
        "chulane",
        6,
        dataset_path=dataset_path,
        receipt_path=receipt_path,
        repo_root=tmp_path / "repo",
    )


def test_receipt_differing_from_pinned_sha_stops_with_integrity_gate_and_no_tiers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = _seed_synthetic_studio(tmp_path / "studio")
    _install_synthetic_full_release(
        tmp_path,
        data_dir,
        [
            {
                "oracle_id": OID_SPELL_200,
                "name": "Spell At 200",
                "deck": "chulane",
                "land": False,
                "status": "reviewed",
                "h_base": 80,
            }
        ],
    )
    # Baseline: files are intact and the pin matches, so the row is released with a tier.
    gate, scores = finder_pool_filter.evaluate_studio_release(data_dir, "chulane", 6)
    assert gate["live_sf_tiers_enabled"] is True
    assert OID_SPELL_200 in scores

    # The gate pinned a different receipt than the one installed now. Every file still verifies
    # against itself, so only the expected-receipt pin can reject the dataset.
    real_evaluate = rating_release_gate.evaluate_release_gate

    def evaluate_with_foreign_pin(*args, **kwargs):
        result = real_evaluate(*args, **kwargs)
        if "receipt" not in kwargs:
            result = dict(result)
            result["receipt_sha256"] = "0" * 64
        return result

    monkeypatch.setattr(rating_release_gate, "evaluate_release_gate", evaluate_with_foreign_pin)
    gate, scores = finder_pool_filter.evaluate_studio_release(data_dir, "chulane", 6)
    assert scores == {}
    assert gate["release_status"] == "STOP"
    assert gate["live_sf_tiers_enabled"] is False
    assert "qualified_dataset_integrity" in gate["blocking_gates"]
    assert gate["gates"]["qualified_dataset_integrity"]["status"] == "STOP"  # type: ignore[index]

    board = finder_pool_filter.finder_pool_board("chulane", 6, data_dir, include_hidden=True)
    assert board["evidence_only"] is True
    assert all(row["tier"] is None for row in board["rows"])  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("oid", "store_land", "qualified_land"),
    [(DYRAD_ARBOR_OID, True, False), (SOL_RING_OID, False, True)],
)
def test_land_flag_mismatch_between_store_and_qualified_row_withholds_tier(
    tmp_path: Path, oid: str, store_land: bool, qualified_land: bool
) -> None:
    data_dir = _seed_synthetic_studio(tmp_path / "studio")
    rows: list[dict[str, object]] = [
        {
            "oracle_id": OID_SPELL_200,
            "name": "Spell At 200",
            "deck": "chulane",
            "land": False,
            "status": "reviewed",
            "h_base": 80,
        },
        {
            "oracle_id": oid,
            "name": "Mismatch Card",
            "deck": "chulane",
            "land": qualified_land,
            "status": "reviewed",
            "h_base": 80,
        },
    ]
    _install_synthetic_full_release(tmp_path, data_dir, rows)

    board = finder_pool_filter.finder_pool_board("chulane", 6, data_dir, include_hidden=True)
    assert board["release_gate"]["land_sf_tiers_enabled"] is True  # type: ignore[index]
    assert board["release_gate"]["nonland_sf_tiers_enabled"] is True  # type: ignore[index]
    by_oid = {row["oracle_id"]: row for row in board["rows"]}  # type: ignore[attr-defined]
    # Control: a row whose land flag agrees with the store keeps its tier under the same release.
    assert by_oid[OID_SPELL_200]["tier"] == "A"
    # The store classifies this card by its type line; the qualified row says the opposite lane.
    assert by_oid[oid]["land"] is store_land
    assert by_oid[oid]["status"] == "reviewed"
    assert by_oid[oid]["h"] == 80
    assert by_oid[oid]["tier"] is None
