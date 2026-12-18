"""Synthetic unit tests for #2108 qualification readiness, unknown-price audit, and L1-L3 alternatives."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

from scripts.analysis import card_pool_filter_2108 as cpf
from scripts.analysis import qualification_readiness_2108 as qr

from commander_lab.studio import card_assessments


def _write_jsonl_gz(path: Path, rows: list[dict[str, Any]]) -> None:
    payload = "\n".join(json.dumps(r) for r in rows) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(payload.encode("utf-8")))


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_frozen_and_l1_direct_land_classifiers() -> None:
    shock = {
        "layout": "normal",
        "type_line": "Land — Forest Island",
        "legalities": {"commander": "legal"},
        "oracle_text": "({T}: Add {G} or {U}.)",
    }
    pain = {
        "layout": "normal",
        "type_line": "Land",
        "legalities": {"commander": "legal"},
        "oracle_text": "{T}: Add {C}.\n{T}: Add {G} or {U}. This land deals 1 damage to you.",
    }
    surveil_tapped = {
        "layout": "normal",
        "type_line": "Land — Forest Island",
        "legalities": {"commander": "legal"},
        "oracle_text": "({T}: Add {G} or {U}.)\nThis land enters tapped.\nWhen this land enters, surveil 1.",
    }
    checkland = {
        "layout": "normal",
        "type_line": "Land",
        "legalities": {"commander": "legal"},
        "oracle_text": "This land enters tapped unless you control a Forest or an Island.\n{T}: Add {G} or {U}.",
    }
    scry_dual = {
        "layout": "normal",
        "type_line": "Land",
        "legalities": {"commander": "legal"},
        "oracle_text": "This land enters tapped.\nWhen this land enters, scry 1.\n{T}: Add {G} or {U}.",
    }
    basic_land = {
        "layout": "normal",
        "type_line": "Basic Land — Forest",
        "legalities": {"commander": "legal"},
        "oracle_text": "({T}: Add {G}.)",
    }
    banned = {**shock, "legalities": {"commander": "banned"}}
    mdfc = {**shock, "layout": "modal_dfc"}

    assert qr.classify_frozen_land_predicate(shock) == "straightforward"
    assert qr.classify_frozen_land_predicate(pain) == "straightforward"
    assert qr.classify_frozen_land_predicate(surveil_tapped) == "timing"
    assert qr.classify_frozen_land_predicate(checkland) == "conditional"
    assert qr.classify_frozen_land_predicate(scry_dual) is None
    assert qr.classify_frozen_land_predicate(banned) is None
    assert qr.classify_frozen_land_predicate(mdfc) is None

    assert qr.classify_l1_expanded_direct_land(shock) == "untapped_direct_fixing_or_utility"
    assert qr.classify_l1_expanded_direct_land(checkland) == "conditional_untapped_fixing"
    shockland = {
        "layout": "normal",
        "type_line": "Land — Forest Island",
        "legalities": {"commander": "legal"},
        "oracle_text": "({T}: Add {G} or {U}.)\nAs Breeding Pool enters, you may pay 2 life. If you don't, it enters tapped.",
    }
    subtype_fetch = {
        "layout": "normal",
        "type_line": "Land",
        "legalities": {"commander": "legal"},
        "oracle_text": "{T}, Pay 1 life, Sacrifice this land: Search your library for a Plains or Island card, put it onto the battlefield, then shuffle.",
    }
    assert qr.classify_l1_expanded_direct_land(shockland) == "conditional_untapped_fixing"
    assert qr.classify_l1_expanded_direct_land(subtype_fetch) == "untapped_direct_fixing_or_utility"
    assert qr.classify_l1_expanded_direct_land(scry_dual) == "mandatory_tapped_fixing_or_utility"
    assert qr.classify_l1_expanded_direct_land(basic_land) is None
    assert qr.classify_l1_expanded_direct_land(banned) is None
    assert qr.classify_l1_expanded_direct_land(mdfc) is None


def test_collect_exposed_oracle_ids_resolves_calibration_names(tmp_path: Path) -> None:
    research = tmp_path / "research"
    cal = research / "tam_land_calibration_20261214"
    cal.mkdir(parents=True)
    cal_payload = {
        "panels": {
            "C1": {"roster_names_sorted": ["Barad-dur"]},
            "C2": {"cases": [{"name": "Blightstep Pathway"}, {"name": "Cinder Marsh"}]},
        }
    }
    (cal / "calibration_freeze_manifest.json").write_text(json.dumps(cal_payload), encoding="utf-8")
    oracle_cards = {
        "aaaaaaaa-0000-4000-8000-000000000001": {"name": "Barad-dûr"},
        "aaaaaaaa-0000-4000-8000-000000000002": {"name": "Blightstep Pathway // Searstep Pathway"},
        "6f8cc374-e76c-4bfa-bf20-28dea0bfefbe": {"name": "Cinder Marsh"},
    }
    ledger = qr.collect_exposed_oracle_ids(research_dir=research, oracle_cards=oracle_cards)
    assert "aaaaaaaa-0000-4000-8000-000000000001" in ledger.public_ids
    assert "aaaaaaaa-0000-4000-8000-000000000002" in ledger.public_ids
    assert "6f8cc374-e76c-4bfa-bf20-28dea0bfefbe" in ledger.public_ids
    assert ledger.breakdown["public_calibration_json_ids"] == 3
    assert ledger.breakdown["public_calibration_unresolved_names"] == 0


def test_audit_unknown_prices_handles_missing_guide_and_playable_printings(
    tmp_path: Path,
) -> None:
    default_path = tmp_path / "default.jsonl.gz"
    guide_path = tmp_path / "price_guide_1.json"
    products_path = tmp_path / "products_singles_1.json"

    default_rows: list[dict[str, Any]] = []
    # 1st target omitted from priceGuides completely (missing entry must remain pending_cardmarket)
    # 2nd target has digital non-paper priced printing (must be ignored) + unpriced paper printing
    for idx, oid in enumerate(qr.UNKNOWN_PRICE_ORACLE_IDS):
        cmid = 900000 + idx
        if idx == 1:
            default_rows.append(
                {
                    "oracle_id": oid,
                    "name": f"Card {idx}",
                    "layout": "normal",
                    "type_line": "Artifact",
                    "set": "mtgo",
                    "collector_number": "1",
                    "games": ["mtgo"],
                    "legalities": {"commander": "legal"},
                    "cardmarket_id": cmid + 100,
                    "prices": {"eur": "1.50", "eur_foil": None, "usd": None},
                }
            )
        default_rows.append(
            {
                "oracle_id": oid,
                "name": f"Card {idx}",
                "layout": "normal",
                "type_line": "Artifact",
                "set": "trc",
                "collector_number": str(idx + 1),
                "games": ["paper"],
                "legalities": {"commander": "legal"},
                "cardmarket_id": cmid,
                "prices": {"eur": None, "eur_foil": None, "usd": None},
            }
        )
    _write_jsonl_gz(default_path, default_rows)
    guide_path.write_text(
        json.dumps(
            {
                "createdAt": "2026-12-17T02:44:41+0100",
                "priceGuides": [
                    {
                        "idProduct": 900001,
                        "avg": None,
                        "low": None,
                        "trend": None,
                        "avg1": None,
                        "avg7": None,
                        "avg30": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    products_path.write_text(
        json.dumps({"createdAt": "2026-12-17T12:34:03+0100", "products": []}),
        encoding="utf-8",
    )

    res = qr.audit_unknown_prices_and_holds(
        default_cards_path=default_path,
        cardmarket_guide_path=guide_path,
        cardmarket_products_path=products_path,
        chulane_pool_ids=frozenset(),
        tam_pool_ids=frozenset(qr.UNKNOWN_PRICE_ORACLE_IDS),
    )
    assert res["unknown_all_confirmed_pending_market"] is True
    assert res["unknown_price_cards"][0]["cardmarket_guide_present"] is False
    assert res["unknown_price_cards"][0]["cardmarket_guide_all_null"] is True


def test_run_readiness_audit_synthetic_end_to_end(tmp_path: Path) -> None:
    ch_cfg = cpf.COMMANDER_CONFIGS["chulane"]
    tm_cfg = cpf.COMMANDER_CONFIGS["tam"]
    oracle_path = tmp_path / "oracle-cards-20261217.jsonl.gz"
    default_path = tmp_path / "default-cards-20261217.jsonl.gz"
    guide_path = tmp_path / "price_guide_1.json"
    products_path = tmp_path / "products_singles_1.json"
    ch_rel_path = tmp_path / "relevante_chulane.jsonl"
    tm_rel_path = tmp_path / "relevante_tam.jsonl"
    out_json = tmp_path / "readiness.json"
    md_out = tmp_path / "readiness_report.txt"

    trc_meta = [
        ("bb8c2c0f-fc63-40c6-98c6-691e42b3b8c9", "Disruptor Pistol", [], "Artifact", "177", 918363),
        ("286213a8-ae53-4f97-9f81-e13bed462d0a", "Gin'tak Charge", ["R"], "Sorcery", "163", 918356),
        (
            "60ff591d-170d-410a-9710-510e811f9827",
            "Gorn Captain",
            ["G"],
            "Creature — Gorn Soldier",
            "172",
            918360,
        ),
        (
            "b03c6720-b899-4eba-b28d-54ded03e086d",
            "Kolinahr Priest",
            ["U"],
            "Creature — Vulcan Monk",
            "146",
            918348,
        ),
    ]

    oracle_rows: list[dict[str, Any]] = [
        {
            "oracle_id": ch_cfg.oracle_id,
            "name": ch_cfg.name,
            "layout": "normal",
            "type_line": "Legendary Creature",
            "color_identity": ["G", "U", "W"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": tm_cfg.oracle_id,
            "name": tm_cfg.name,
            "layout": "normal",
            "type_line": "Legendary Creature",
            "color_identity": ["W", "U", "B", "R", "G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
    ]
    default_rows: list[dict[str, Any]] = []
    products_list: list[dict[str, Any]] = []
    guide_list: list[dict[str, Any]] = []

    for oid, name, ci, tline, cn, cmid in trc_meta:
        oracle_rows.append(
            {
                "oracle_id": oid,
                "name": name,
                "layout": "normal",
                "type_line": tline,
                "color_identity": ci,
                "legalities": {"commander": "legal"},
                "games": ["paper"],
            }
        )
        default_rows.append(
            {
                "oracle_id": oid,
                "name": name,
                "layout": "normal",
                "type_line": tline,
                "set": "trc",
                "set_name": "Star Trek Commander",
                "released_at": "2026-11-13",
                "collector_number": cn,
                "games": ["paper"],
                "legalities": {"commander": "legal"},
                "cardmarket_id": cmid,
                "prices": {"eur": None, "eur_foil": None, "usd": None},
            }
        )
        products_list.append(
            {"idProduct": cmid, "name": name, "idExpansion": 6661, "categoryName": "Magic Single"}
        )
        guide_list.append(
            {
                "idProduct": cmid,
                "avg": None,
                "low": None,
                "trend": None,
                "avg1": None,
                "avg7": None,
                "avg30": None,
            }
        )

    ch_rel_rows: list[dict[str, Any]] = []
    tm_rel_rows: list[dict[str, Any]] = []

    # Add 26 unexposed nonlands for Chulane + TAM
    for idx in range(26):
        oid = f"11111111-1111-4111-8111-{idx:012d}"
        name = f"Synthetic Spell {idx}"
        oracle_rows.append(
            {
                "oracle_id": oid,
                "name": name,
                "layout": "normal",
                "type_line": "Instant",
                "color_identity": ["U"],
                "legalities": {"commander": "legal"},
                "games": ["paper"],
            }
        )
        default_rows.append(
            {
                "oracle_id": oid,
                "name": name,
                "layout": "normal",
                "set": "syn",
                "collector_number": str(idx + 1),
                "games": ["paper"],
                "legalities": {"commander": "legal"},
            }
        )
        row = {"oracle_id": oid, "name": name, "type_line": "Instant"}
        ch_rel_rows.append(row)
        tm_rel_rows.append(row)

    # Add 26 unexposed TAM-only black/red nonlands + 9 per L1 land class
    for idx in range(26):
        oid = f"22222222-2222-4222-8222-{idx:012d}"
        name = f"Synthetic Rakdos Spell {idx}"
        oracle_rows.append(
            {
                "oracle_id": oid,
                "name": name,
                "layout": "normal",
                "type_line": "Sorcery",
                "color_identity": ["B", "R"],
                "legalities": {"commander": "legal"},
                "games": ["paper"],
            }
        )
        default_rows.append(
            {
                "oracle_id": oid,
                "name": name,
                "layout": "normal",
                "set": "syn",
                "collector_number": str(100 + idx),
                "games": ["paper"],
                "legalities": {"commander": "legal"},
            }
        )
        tm_rel_rows.append({"oracle_id": oid, "name": name, "type_line": "Sorcery"})

    land_templates = (
        ("untapped", "Land", "{T}: Add {B} or {R}.\nActivate only once each turn.", "33333333"),
        (
            "cond",
            "Land",
            "This land enters tapped if you control three or more lands.\n{T}: Add {B}.",
            "44444444",
        ),
        (
            "tapped",
            "Land",
            "This land enters tapped.\nWhen it enters, scry 1.\n{T}: Add {R} or {W}.",
            "55555555",
        ),
    )
    for prefix_label, tline, text, oid_head in land_templates:
        for idx in range(9):
            oid = f"{oid_head}-{idx:04d}-4000-8000-000000000000"
            name = f"Synthetic {prefix_label} Land {idx}"
            oracle_rows.append(
                {
                    "oracle_id": oid,
                    "name": name,
                    "layout": "normal",
                    "type_line": tline,
                    "color_identity": ["B", "R"],
                    "legalities": {"commander": "legal"},
                    "oracle_text": text,
                    "games": ["paper"],
                }
            )
            default_rows.append(
                {
                    "oracle_id": oid,
                    "name": name,
                    "layout": "normal",
                    "set": "syn",
                    "collector_number": f"{oid_head[:2]}{idx}",
                    "games": ["paper"],
                    "legalities": {"commander": "legal"},
                }
            )
            tm_rel_rows.append({"oracle_id": oid, "name": name, "type_line": tline})

    _write_jsonl_gz(oracle_path, oracle_rows)
    _write_jsonl_gz(default_path, default_rows)
    guide_path.write_text(
        json.dumps({"createdAt": "2026-12-17T02:44:41+0100", "priceGuides": guide_list}),
        encoding="utf-8",
    )
    products_path.write_text(
        json.dumps({"createdAt": "2026-12-17T12:34:03+0100", "products": products_list}),
        encoding="utf-8",
    )
    _write_jsonl(ch_rel_path, ch_rel_rows)
    _write_jsonl(tm_rel_path, tm_rel_rows)

    res = qr.run_readiness_audit(
        oracle_path=oracle_path,
        default_cards_path=default_path,
        cardmarket_guide_path=guide_path,
        cardmarket_products_path=products_path,
        chulane_relevant_jsonl=ch_rel_path,
        tam_relevant_jsonl=tm_rel_path,
        out_json=out_json,
        public_md_out=md_out,
    )

    assert res["qualification_gates"]["production_import_and_live_sf_tiers"] == "STOP"
    assert res["qualification_gates"]["first_read_2108"] == "NOT_RUN"
    assert res["unknown_prices_and_holds"]["unknown_all_confirmed_pending_market"] is True
    cards_by_name = {c["name"]: c for c in res["unknown_prices_and_holds"]["unknown_price_cards"]}
    assert cards_by_name["Disruptor Pistol"]["in_chulane_legal_pool"] is True
    assert cards_by_name["Disruptor Pistol"]["in_tam_legal_pool"] is True
    assert cards_by_name["Gin'tak Charge"]["in_chulane_legal_pool"] is False
    assert cards_by_name["Gin'tak Charge"]["in_tam_legal_pool"] is True
    carpet = res["unknown_prices_and_holds"]["carpet_of_flowers_hold"]
    assert carpet["chulane"]["no_fabricated_numeric_h"] is True
    assert carpet["tam"]["h_working"] == 75
    assert card_assessments.snapshot("chulane")[qr.CARPET_OF_FLOWERS_OID]["h"] is None

    l1 = res["land_alternatives"]["alternative_l1_expanded_direct_mana_predicates"]
    assert l1["activated"] is False
    assert l1["within_tam_filtered_relevant_pool"]["untapped_direct_fixing_or_utility"] == 9
    assert l1["within_tam_filtered_relevant_pool"]["conditional_untapped_fixing"] == 9
    assert l1["within_tam_filtered_relevant_pool"]["mandatory_tapped_fixing_or_utility"] == 9
    assert l1["structural_capacity_sufficient"] is True

    nl = res["nonland_first_read_capacity"]
    assert nl["chulane_unexposed_nonlands_in_relevant_pool"] == 26
    assert nl["tam_unexposed_nonlands_in_relevant_pool"] == 52
    assert nl["disjoint_tam_only_nonlands"] == 26
    assert nl["structural_capacity_sufficient"] is True
    assert md_out.is_file()
    md_text = md_out.read_text(encoding="utf-8")
    assert "Disruptor Pistol" in md_text
    assert "Überschneidung" in md_text
    assert "4-8P-Spielerskalierung" in md_text
    assert "audit" in md_text.casefold()
    qr._assert_public_summary_clean(md_text)


def test_audit_bracket_impact_separates_true_distortion_from_benign_text_and_cli(
    tmp_path: Path,
) -> None:
    import io
    import zipfile

    research_zip = tmp_path / "research-judgments.zip"
    ch_rows = [
        {
            "oracle_id": "11111111-0000-4000-8000-000000000001",
            "name": "Solar Tide",
            "h_working": 45,
            "role": "selective creature sweep",
            "reason": "A six-mana wipe can spare one power bracket, but opponents retain the other.",
            "condition": "",
            "land_lane": "",
            "review": "single",
        },
        {
            "oracle_id": "53236dd7-845a-444c-96d5-f41ed7325d8f",
            "name": "Rhystic Study",
            "h_working": 95,
            "role": "repeatable draw",
            "reason": "Punishes every opponent spell across multiplayer tables.",
            "condition": "",
            "land_lane": "",
            "review": "single",
        },
        {
            "oracle_id": "11111111-0000-4000-8000-000000000002",
            "name": "Distorted Card Example",
            "h_working": 60,
            "role": "tutor",
            "reason": "Lowered to H 60 in B3 because Game Changer cap limits slots.",
            "condition": "Bracket 3 meta",
            "land_lane": "",
            "review": "single",
        },
    ]
    tm_rows = [
        {
            "oracle_id": "11111111-0000-4000-8000-000000000003",
            "name": "Time Walk Cousin",
            "h_working": 70,
            "role": "extra turn spell",
            "reason": "Grants an extra turn at six mana without chaining alone.",
            "condition": "",
            "land_lane": "",
            "review": "single",
        }
    ]
    with zipfile.ZipFile(research_zip, "w") as zf:
        zf.writestr("chulane.jsonl", "\n".join(json.dumps(r) for r in ch_rows) + "\n")
        zf.writestr("tam.jsonl", "\n".join(json.dumps(r) for r in tm_rows) + "\n")

    # Synthetic wheel + TAM-51 carrying header/scope bracket=3 metadata only (no text distortion)
    wheel_zip = tmp_path / "wheel.zip"
    whl_buf = io.BytesIO()
    with zipfile.ZipFile(whl_buf, "w") as inner:
        inner.writestr(
            "commander_lab/studio/finder_working.json",
            json.dumps(
                {
                    "bracket": 3,
                    "players": 6,
                    "rows": [
                        [
                            "tam",
                            "11111111-0000-4000-8000-000000000004",
                            "Clean Wheel Card",
                            False,
                            55,
                            "utility",
                            "Draws one card cleanly.",
                            "2U",
                            "Fair rate.",
                            "Needs board.",
                            None,
                        ]
                    ],
                }
            ),
        )
    with zipfile.ZipFile(wheel_zip, "w") as outer:
        outer.writestr("wheel/commander_playtest_lab-1.0-py3-none-any.whl", whl_buf.getvalue())

    tam51_zip = tmp_path / "tam51.zip"
    with zipfile.ZipFile(tam51_zip, "w") as zf:
        zf.writestr(
            "Breitkatalog-Arbeitsurteile-51.jsonl",
            json.dumps(
                {
                    "deck": "tam",
                    "oracle_id": "11111111-0000-4000-8000-000000000005",
                    "name": "Clean TAM51 Spell",
                    "h_working": 40,
                    "role": "removal",
                    "k1": "Destroys an artifact cleanly.",
                    "k2": "",
                    "k3": "",
                    "k4": "",
                    "seat_note": None,
                    "scope": {"bracket": 3, "seats": 6},
                }
            )
            + "\n",
        )

    out_json = tmp_path / "bracket_audit.json"
    out_md = tmp_path / "bracket_audit.md"
    rc = qr.main(
        [
            "audit-bracket-impact",
            "--research-zip",
            str(research_zip),
            "--wheel-zip",
            str(wheel_zip),
            "--tam51-zip",
            str(tam51_zip),
            "--out-json",
            str(out_json),
            "--public-md-out",
            str(out_md),
        ]
    )
    assert rc == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["total_judgments_scanned"] == 6
    assert payload["scope_metadata_only_count"] == 2
    assert payload["benign_rules_or_strategy_text_count"] == 2
    assert payload["true_bracket_score_distortion_count"] == 1
    assert payload["distorted_records"][0]["name"] == "Distorted Card Example"
    assert payload["game_changer_judgments_checked"] == 1
    assert payload["game_changer_distortions"] == 0
    md_text = out_md.read_text(encoding="utf-8")
    assert "Distorted Card Example" not in md_text
    qr._assert_public_summary_clean(md_text)
