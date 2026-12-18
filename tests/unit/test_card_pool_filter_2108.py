"""Synthetic unit tests for scripts/analysis/card_pool_filter_2108.py (Refs #2108)."""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest
from scripts.analysis import card_pool_filter_2108 as cpf

OID_CHULANE = cpf.CHULANE_ORACLE_ID
OID_TAM = cpf.TAM_ORACLE_ID


def _oid(n: int) -> str:
    return f"00000000-0000-4000-8000-{n:012x}"


def _write_gz_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row) + "\n")


def _build_synthetic_fixture(tmp_path: Path) -> dict[str, Path]:
    oid_cre_500 = _oid(1)
    oid_cre_501 = _oid(2)
    oid_pw_200 = _oid(3)
    oid_pw_201 = _oid(4)
    oid_pw_1500 = _oid(5)
    oid_pw_1501 = _oid(6)
    oid_dryad = _oid(7)
    oid_owned_expensive = _oid(8)
    oid_reserved = _oid(9)
    oid_illegal_owned = _oid(10)
    oid_digital_rep_paper = _oid(11)
    oid_mtgo_only = _oid(12)
    oid_emblem_trap = _oid(13)
    oid_unknown_price = _oid(14)
    oid_flipwalker = _oid(15)
    oid_mdfc_cre_back = _oid(16)
    oid_transform_cre_back = _oid(17)
    oid_ambig_cm = _oid(18)
    oid_token_dup = _oid(19)
    oid_sticker = _oid(20)
    oid_meld_result = _oid(21)
    oid_scry_fallback = _oid(22)

    oracle_rows: list[dict[str, object]] = [
        {
            "oracle_id": OID_CHULANE,
            "id": _oid(901),
            "name": "Chulane, Teller of Tales",
            "layout": "normal",
            "type_line": "Legendary Creature — Human Druid",
            "color_identity": ["W", "U", "G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": OID_TAM,
            "id": _oid(902),
            "name": "Tam, the Possibility",
            "layout": "normal",
            "type_line": "Legendary Creature — Avatar",
            "color_identity": ["W", "U", "B", "R", "G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_cre_500,
            "id": _oid(101),
            "name": "Budget Elf",
            "layout": "normal",
            "type_line": "Creature — Elf",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_cre_501,
            "id": _oid(102),
            "name": "Overpriced Elf",
            "layout": "normal",
            "type_line": "Creature — Elf",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_pw_200,
            "id": _oid(103),
            "name": "Cheap Walker",
            "layout": "normal",
            "type_line": "Legendary Planeswalker — Jace",
            "color_identity": ["U"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_pw_201,
            "id": _oid(104),
            "name": "Mid Walker",
            "layout": "normal",
            "type_line": "Legendary Planeswalker — Jace",
            "color_identity": ["U"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_pw_1500,
            "id": _oid(105),
            "name": "Red Walker 15",
            "layout": "normal",
            "type_line": "Legendary Planeswalker — Chandra",
            "color_identity": ["R"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_pw_1501,
            "id": _oid(106),
            "name": "Red Walker 1501",
            "layout": "normal",
            "type_line": "Legendary Planeswalker — Chandra",
            "color_identity": ["R"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_dryad,
            "id": _oid(107),
            "name": "Dryad Arbor",
            "layout": "normal",
            "type_line": "Land Creature — Forest Dryad",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_owned_expensive,
            "id": _oid(108),
            "name": "Expensive Owned Staple",
            "layout": "normal",
            "type_line": "Artifact",
            "color_identity": [],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_reserved,
            "id": _oid(109),
            "name": "Reserved Swamp",
            "layout": "normal",
            "type_line": "Sorcery",
            "color_identity": ["B"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_illegal_owned,
            "id": _oid(110),
            "name": "Banned Owned Enchantment",
            "layout": "normal",
            "type_line": "Enchantment",
            "color_identity": ["W"],
            "legalities": {"commander": "banned"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_digital_rep_paper,
            "id": _oid(111),
            "name": "Arena Rep Paper Card",
            "layout": "normal",
            "type_line": "Instant",
            "color_identity": ["W"],
            "legalities": {"commander": "legal"},
            "games": ["arena"],
        },
        {
            "oracle_id": oid_mtgo_only,
            "id": _oid(112),
            "name": "Digital Only Legal Card",
            "layout": "normal",
            "type_line": "Creature — Goblin",
            "color_identity": ["R"],
            "legalities": {"commander": "legal"},
            "games": ["mtgo"],
        },
        {
            "oracle_id": oid_emblem_trap,
            "id": _oid(113),
            "name": "Trap Walker",
            "layout": "normal",
            "type_line": "Legendary Planeswalker — Nissa",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_unknown_price,
            "id": _oid(114),
            "name": "Zero Price Sorcery",
            "layout": "normal",
            "type_line": "Sorcery",
            "color_identity": ["U"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_flipwalker,
            "id": _oid(115),
            "name": "Studious Prodigy // Enlightened Scholar",
            "layout": "transform",
            "type_line": "Legendary Creature — Moonfolk Wizard // Legendary Planeswalker — Tamiyo",
            "color_identity": ["U", "G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_mdfc_cre_back,
            "id": _oid(116),
            "name": "Spell Front // Creature Back",
            "layout": "modal_dfc",
            "type_line": "Sorcery // Creature — Elemental",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_transform_cre_back,
            "id": _oid(117),
            "name": "Battle Front // Creature Transform",
            "layout": "transform",
            "type_line": "Battle — Siege // Creature — Dinosaur",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_ambig_cm,
            "id": _oid(118),
            "name": "Ambiguous CM Card",
            "layout": "normal",
            "type_line": "Artifact",
            "color_identity": [],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_token_dup,
            "id": _oid(119),
            "name": "Budget Elf",
            "layout": "token",
            "type_line": "Token Creature — Elf",
            "color_identity": ["G"],
            "legalities": {"commander": "not_legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_sticker,
            "id": _oid(120),
            "name": "Sticker Sheet",
            "layout": "normal",
            "type_line": "Stickers",
            "color_identity": [],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_meld_result,
            "id": _oid(121),
            "name": "Urza, Planeswalker",
            "layout": "meld",
            "mana_cost": "",
            "type_line": "Legendary Planeswalker — Urza",
            "color_identity": ["W", "U"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
        {
            "oracle_id": oid_scry_fallback,
            "id": _oid(122),
            "name": "Scryfall Fallback Card",
            "layout": "normal",
            "type_line": "Instant",
            "color_identity": ["W"],
            "legalities": {"commander": "legal"},
            "games": ["paper"],
        },
    ]

    default_rows: list[dict[str, object]] = [
        {
            "oracle_id": OID_CHULANE,
            "id": _oid(901),
            "name": "Chulane, Teller of Tales",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "eld",
            "collector_number": "326",
            "cardmarket_id": 9001,
            "prices": {"eur": "1.00"},
        },
        {
            "oracle_id": OID_TAM,
            "id": _oid(902),
            "name": "Tam, the Possibility",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "tst",
            "collector_number": "1",
            "cardmarket_id": 9002,
            "prices": {"eur": "1.00"},
        },
        {
            "oracle_id": oid_cre_500,
            "id": _oid(101),
            "name": "Budget Elf",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "1",
            "cardmarket_id": 1001,
            "prices": {"eur": "9.99"},
        },
        {
            "oracle_id": oid_cre_501,
            "id": _oid(102),
            "name": "Overpriced Elf",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "2",
            "cardmarket_id": 1002,
            "prices": {"eur": "1.00"},
        },
        # Gold-bordered cheap printing must be ignored!
        {
            "oracle_id": oid_cre_501,
            "id": _oid(1202),
            "name": "Overpriced Elf",
            "layout": "normal",
            "games": ["paper"],
            "border_color": "gold",
            "finishes": ["nonfoil"],
            "set": "wc00",
            "collector_number": "2",
            "cardmarket_id": 1999,
            "prices": {"eur": "0.10"},
        },
        {
            "oracle_id": oid_pw_200,
            "id": _oid(103),
            "name": "Cheap Walker",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "3",
            "cardmarket_id": 1003,
        },
        {
            "oracle_id": oid_pw_201,
            "id": _oid(104),
            "name": "Mid Walker",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "4",
            "cardmarket_id": 1004,
        },
        {
            "oracle_id": oid_pw_1500,
            "id": _oid(105),
            "name": "Red Walker 15",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "5",
            "cardmarket_id": 1005,
        },
        {
            "oracle_id": oid_pw_1501,
            "id": _oid(106),
            "name": "Red Walker 1501",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "6",
            "cardmarket_id": 1006,
        },
        {
            "oracle_id": oid_dryad,
            "id": _oid(107),
            "name": "Dryad Arbor",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fut",
            "collector_number": "174",
            "cardmarket_id": 1007,
        },
        {
            "oracle_id": oid_owned_expensive,
            "id": _oid(108),
            "name": "Expensive Owned Staple",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "8",
            "cardmarket_id": 1008,
        },
        {
            "oracle_id": oid_reserved,
            "id": _oid(109),
            "name": "Reserved Swamp",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "9",
            "cardmarket_id": 1009,
        },
        {
            "oracle_id": oid_illegal_owned,
            "id": _oid(110),
            "name": "Banned Owned Enchantment",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "leg",
            "collector_number": "10",
            "cardmarket_id": 1010,
        },
        {
            "oracle_id": oid_digital_rep_paper,
            "id": _oid(111),
            "name": "Arena Rep Paper Card",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "11",
            "cardmarket_id": 1011,
        },
        {
            "oracle_id": oid_mtgo_only,
            "id": _oid(112),
            "name": "Digital Only Legal Card",
            "layout": "normal",
            "games": ["mtgo"],
            "finishes": ["nonfoil"],
            "set": "prm",
            "collector_number": "12",
            "prices": {"eur": "0.50"},
        },
        # Trap Walker has a wrong Emblem product linked on print A, and real trend on print B
        {
            "oracle_id": oid_emblem_trap,
            "id": _oid(113),
            "name": "Trap Walker",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "blc",
            "collector_number": "84",
            "cardmarket_id": 1013,
        },
        {
            "oracle_id": oid_emblem_trap,
            "id": _oid(2113),
            "name": "Trap Walker",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "war",
            "collector_number": "169",
            "cardmarket_id": 2013,
        },
        {
            "oracle_id": oid_unknown_price,
            "id": _oid(114),
            "name": "Zero Price Sorcery",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "14",
            "prices": {"eur": "0.00"},
        },
        {
            "oracle_id": oid_flipwalker,
            "id": _oid(115),
            "name": "Studious Prodigy // Enlightened Scholar",
            "layout": "transform",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "mh3",
            "collector_number": "15",
            "cardmarket_id": 1015,
        },
        {
            "oracle_id": oid_mdfc_cre_back,
            "id": _oid(116),
            "name": "Spell Front // Creature Back",
            "layout": "modal_dfc",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "znr",
            "collector_number": "16",
            "cardmarket_id": 1016,
        },
        {
            "oracle_id": oid_transform_cre_back,
            "id": _oid(117),
            "name": "Battle Front // Creature Transform",
            "layout": "transform",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "mom",
            "collector_number": "17",
            "cardmarket_id": 1017,
        },
        # Ambiguous cardmarket_id shared across two different oracle_ids
        {
            "oracle_id": oid_ambig_cm,
            "id": _oid(118),
            "name": "Ambiguous CM Card",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "18",
            "cardmarket_id": 8888,
        },
        {
            "oracle_id": oid_scry_fallback,
            "id": _oid(122),
            "name": "Scryfall Fallback Card",
            "layout": "normal",
            "games": ["paper"],
            "finishes": ["nonfoil"],
            "set": "fdn",
            "collector_number": "22",
            "cardmarket_id": 8888,
            "prices": {"eur": "1.25"},
        },
    ]

    guide_rows = [
        {"idProduct": 1001, "trend": 5.00},
        {"idProduct": 1002, "trend": 5.01},
        {"idProduct": 1999, "trend": 0.10},
        {"idProduct": 1003, "trend": 2.00},
        {"idProduct": 1004, "trend": 2.01},
        {"idProduct": 1005, "trend": 15.00},
        {"idProduct": 1006, "trend": 15.01},
        {"idProduct": 1007, "trend": 4.00},
        {"idProduct": 1008, "trend": 45.00},
        {"idProduct": 1009, "trend": 12.00},
        {"idProduct": 1010, "trend": 30.00},
        {"idProduct": 1011, "trend": 1.50},
        {"idProduct": 1013, "trend": 0.10},  # Emblem trap! Must be rejected by product name
        {"idProduct": 2013, "trend": 6.00},  # Real Trap Walker price
        {"idProduct": 1015, "trend": 12.00},
        {"idProduct": 1016, "trend": 3.50},
        {"idProduct": 1017, "trend": 3.50},
        {"idProduct": 8888, "trend": 0.50},  # Ambiguous CM ID!
    ]
    prod_rows = [
        {"idProduct": 1001, "name": "Budget Elf"},
        {"idProduct": 1002, "name": "Overpriced Elf"},
        {"idProduct": 1999, "name": "Overpriced Elf"},
        {"idProduct": 1003, "name": "Cheap Walker"},
        {"idProduct": 1004, "name": "Mid Walker"},
        {"idProduct": 1005, "name": "Red Walker 15"},
        {"idProduct": 1006, "name": "Red Walker 1501"},
        {"idProduct": 1007, "name": "Dryad Arbor"},
        {"idProduct": 1008, "name": "Expensive Owned Staple"},
        {"idProduct": 1009, "name": "Reserved Swamp"},
        {"idProduct": 1010, "name": "Banned Owned Enchantment"},
        {"idProduct": 1011, "name": "Arena Rep Paper Card"},
        {"idProduct": 1013, "name": "Trap Walker Emblem"},
        {"idProduct": 2013, "name": "Trap Walker"},
        {"idProduct": 1015, "name": "Studious Prodigy / Enlightened Scholar"},
        {"idProduct": 1016, "name": "Spell Front"},
        {"idProduct": 1017, "name": "Battle Front / Creature Transform"},
        {"idProduct": 8888, "name": "Ambiguous CM Card"},
    ]

    oracle_path = tmp_path / "oracle-cards-20261217100202.jsonl.gz"
    default_path = tmp_path / "default-cards-20261217100618.jsonl.gz"
    guide_path = tmp_path / "price_guide_1.json"
    prod_path = tmp_path / "products_singles_1.json"
    _write_gz_jsonl(oracle_path, oracle_rows)
    _write_gz_jsonl(default_path, default_rows)
    guide_path.write_text(
        json.dumps({"createdAt": "2026-12-17T02:44:41+0100", "priceGuides": guide_rows}),
        encoding="utf-8",
    )
    prod_path.write_text(
        json.dumps({"createdAt": "2026-12-17T12:34:03+0100", "products": prod_rows}),
        encoding="utf-8",
    )

    col_dir = tmp_path / "collection"
    col_dir.mkdir()
    id_rows = [
        ("c1", "", "Budget Elf", "Creature — Elf", "True"),  # collides with token if not filtered
        ("c2", oid_owned_expensive, "Expensive Owned Staple", "Artifact", "1"),
        ("c3", oid_reserved, "Reserved Swamp", "Sorcery", "True"),
        ("c4", oid_illegal_owned, "Banned Owned Enchantment", "Enchantment", "False"),
        ("c5", "", "Completely Unknown Mystery Card", "Instant", "True"),
    ]
    inv_rows = [
        ("c1", "1", "1", "0", "True", "True"),
        ("c2", "1", "1", "0", "1", "1"),
        ("c3", "1", "0", "1", "False", "True"),
        ("c4", "1", "1", "0", "True", "True"),
        ("c5", "1", "1", "0", "True", "True"),
    ]
    with (col_dir / "01_CARD_IDENTITY.csv").open("w", encoding="utf-8", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(["card_id", "oracle_id", "oracle_name", "type_line", "commander_legal"])
        w.writerows(id_rows)
    with (col_dir / "05_INVENTORY_CURRENT.csv").open("w", encoding="utf-8", newline="") as handle:
        w = csv.writer(handle)
        w.writerow(
            [
                "card_id",
                "physical_owned_quantity_lower_bound",
                "available_for_own_decks_quantity_lower_bound",
                "reserved_for_opponents_quantity",
                "currently_available_for_own_decks",
                "quantity_exact",
            ]
        )
        w.writerows(inv_rows)

    # Synthetic wheel zip + TAM-51 zip
    wheel_zip = tmp_path / "wheel.zip"
    fw_payload = {
        "version": "finder-first-read-synthetic",
        "rows": [
            [
                "chulane",
                oid_cre_501,
                "Overpriced Elf",
                False,
                65,
                "ramp",
                "r",
                "c",
                "comp",
                "lim",
                None,
            ],
            [
                "chulane",
                oid_dryad,
                "Dryad Arbor",
                True,
                70,
                "ramp",
                "r",
                "c",
                "comp",
                "lim",
                None,
            ],
            [
                "tam",
                oid_emblem_trap,
                "Trap Walker",
                False,
                60,
                "planeswalker",
                "r",
                "c",
                "comp",
                "lim",
                None,
            ],
        ],
    }
    whl_buf = io.BytesIO()
    with zipfile.ZipFile(whl_buf, "w") as whl:
        whl.writestr("commander_lab/studio/finder_working.json", json.dumps(fw_payload))
    with zipfile.ZipFile(wheel_zip, "w") as outer:
        outer.writestr("wheel/pkg-1.0.0-py3-none-any.whl", whl_buf.getvalue())

    tam51_zip = tmp_path / "tam51.zip"
    t51_bytes = (
        json.dumps(
            {
                "deck": "tam",
                "oracle_id": oid_pw_1501,
                "name": "Red Walker 1501",
                "h_working": 55,
                "role": "wincon",
                "k1": "Synthetic test judgment",
                "k4": "Costs 6 mana",
            }
        )
        + "\n"
    ).encode("utf-8")
    with zipfile.ZipFile(tam51_zip, "w") as zf:
        zf.writestr(cpf.TAM51_ARBEITSURTEILE_ENTRY, t51_bytes)
        zf.writestr(
            "MANIFEST.sha256",
            f"{hashlib.sha256(t51_bytes).hexdigest()}  {cpf.TAM51_ARBEITSURTEILE_ENTRY}\n",
        )

    baseline_path = tmp_path / "finder_baseline.json"
    baseline_path.write_text(
        json.dumps(
            {
                "chulane_build": {
                    oid_cre_500: {"selected_by": ["collection"], "in_collection": True}
                },
                "tam_build": {
                    oid_owned_expensive: {"selected_by": ["collection"], "in_collection": True}
                },
                "tam_discovery_focused": {oid_pw_1500: ["planeswalkers"]},
                "tam_discovery_catalog": [oid_scry_fallback],
            }
        ),
        encoding="utf-8",
    )

    return {
        "oracle": oracle_path,
        "default": default_path,
        "guide": guide_path,
        "products": prod_path,
        "collection": col_dir,
        "wheel": wheel_zip,
        "tam51": tam51_zip,
        "baseline": baseline_path,
    }


def test_filter_rules_boundaries_and_preservation(tmp_path: Path) -> None:
    paths = _build_synthetic_fixture(tmp_path)
    out_dir = tmp_path / "outputs"
    pub_out = tmp_path / "public_summary.md"

    result = cpf.run_pipeline(
        oracle_path=paths["oracle"],
        default_cards_path=paths["default"],
        cardmarket_guide_path=paths["guide"],
        cardmarket_products_path=paths["products"],
        collection_dir=paths["collection"],
        out_dir=out_dir,
        wheel_zip=paths["wheel"],
        tam51_zip=paths["tam51"],
        finder_baseline_path=paths["baseline"],
        comparison_studio_dir=None,
        v4_path=None,
        public_summary_out=pub_out,
        verify_wheel_sha=False,
    )

    ch_rows = {
        r["oracle_id"]: r
        for r in (
            json.loads(line)
            for line in (out_dir / "relevante_karten_chulane.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
    }
    ch_over_rated = {
        r["oracle_id"]: r
        for r in (
            json.loads(line)
            for line in (out_dir / "bewertete_karten_ausserhalb_budget_chulane.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
    }
    ch_over_unrated = {
        r["oracle_id"]: r
        for r in (
            json.loads(line)
            for line in (out_dir / "unbewertete_karten_ausserhalb_budget_chulane.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
    }
    ch_problems = [
        json.loads(line)
        for line in (out_dir / "datenprobleme_und_ungeklaerte_preise_chulane.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]

    # Budget Elf (500 ct, owned via token-filtered name resolution) -> relevant_owned
    assert _oid(1) in ch_rows and ch_rows[_oid(1)]["ownership_status"] == "besitz"
    # Overpriced Elf (501 ct > 500 ct, rated H=65) -> excluded_over_budget_rated (preserved!)
    assert _oid(2) in ch_over_rated and ch_over_rated[_oid(2)]["h_working"] == 65
    # Cheap Walker (200 ct <= 200 ct) vs Mid Walker (201 ct > 200 ct)
    assert _oid(3) in ch_rows and _oid(4) in ch_over_unrated
    # Dryad Arbor (Land Creature = Sonstige -> 200 ct cap, 400 ct price, rated H=70) -> over_budget_rated!
    assert _oid(7) in ch_over_rated
    # Expensive Owned Staple (4500 ct, owned) -> relevant_owned!
    assert _oid(8) in ch_rows
    # Arena Rep Paper Card (digital rep in oracle_cards, paper in default_cards, 150 ct) -> relevant!
    assert _oid(11) in ch_rows
    # Trap Walker: Emblem product rejected (0.10 EUR), real 6.00 EUR > 2.00 EUR -> over_budget_unrated!
    assert _oid(13) in ch_over_unrated and ch_over_unrated[_oid(13)]["price_cents"] == 600
    # Zero Price Sorcery -> NOT 0 EUR, stays in data problems (`preis_unbekannt`)
    assert _oid(14) not in ch_rows and _oid(14) not in ch_over_unrated
    assert any(
        p["oracle_id"] == _oid(14) and p["problem_type"] == "preis_unbekannt" for p in ch_problems
    )
    # MDFC Creature back -> 500 ct cap (350 ct <= 500 ct -> relevant); Transform Creature back -> 200 ct cap (350 ct > 200 ct -> over_budget_unrated)
    assert _oid(16) in ch_rows and _oid(17) in ch_over_unrated
    # A Scryfall estimate cannot qualify an unowned card for the Cardmarket budget.
    assert _oid(18) not in ch_rows and _oid(22) not in ch_rows
    assert any(
        p["oracle_id"] == _oid(22) and p["problem_type"] == "preis_unbekannt" for p in ch_problems
    )
    # Sticker, Meld result, Banned owned, MTGO-only, and Chulane self are excluded from legal paper pool
    for excluded_oid in (OID_CHULANE, _oid(10), _oid(12), _oid(20), _oid(21)):
        assert excluded_oid not in ch_rows
    assert any(
        p["oracle_id"] == _oid(10) and p["problem_type"] == "nicht_commander_legal"
        for p in ch_problems
    )
    assert any(p["problem_type"] == "unklare_besitzzuordnung" for p in ch_problems)

    # TAM checks: Planeswalker cap 1500 vs 1501, Flipwalker (back-face PW) 1200 <= 1500, Reserved owned
    tm_rows = {
        r["oracle_id"]: r
        for r in (
            json.loads(line)
            for line in (out_dir / "relevante_karten_tam.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
    }
    tm_over_rated = {
        r["oracle_id"]: r
        for r in (
            json.loads(line)
            for line in (out_dir / "bewertete_karten_ausserhalb_budget_tam.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
    }
    assert _oid(5) in tm_rows  # 1500 ct PW
    assert (
        _oid(6) in tm_over_rated and tm_over_rated[_oid(6)]["h_working"] == 55
    )  # 1501 ct PW rated in TAM51
    assert _oid(15) in tm_rows and tm_rows[_oid(15)]["budget_category"] == "Planeswalker"
    assert _oid(9) in tm_rows and tm_rows[_oid(9)]["ownership_status"] == "besitz_reserviert"
    assert _oid(13) in tm_rows  # Trap Walker 600 ct <= 1500 ct for TAM!

    combined_md = (out_dir / "bewertete_karten_ausserhalb_budget.md").read_text(encoding="utf-8")
    assert "Overpriced Elf" in combined_md
    assert "Red Walker 1501" in combined_md
    assert result["chulane"]["excluded_over_budget_rated"] == 2
    assert result["tam"]["excluded_over_budget_rated"] == 1
    assert (out_dir / "MANIFEST.sha256").is_file()
    assert pub_out.is_file()


def test_refuses_writing_per_card_outputs_inside_repository(tmp_path: Path) -> None:
    fake_repo = tmp_path / "repo"
    fake_repo.mkdir()
    inside = fake_repo / "artifacts"
    with pytest.raises(ValueError, match="Refusing to write"):
        cpf.write_outputs(
            results={
                "chulane": {
                    "summary": {},
                    "relevant": [],
                    "over_budget_rated": [],
                    "over_budget_unrated": [],
                    "relevant_unrated_or_partial": [],
                    "relevant_missing_finder": [],
                    "data_problems": [],
                },
                "tam": {
                    "summary": {},
                    "relevant": [],
                    "over_budget_rated": [],
                    "over_budget_unrated": [],
                    "relevant_unrated_or_partial": [],
                    "relevant_missing_finder": [],
                    "data_problems": [],
                },
            },
            meta={"generated_date": "2026-12-17", "sources": {}},
            out_dir=inside,
            repo_root=fake_repo,
        )


def test_duplicate_ratings_fail_closed(tmp_path: Path) -> None:
    wheel_zip = tmp_path / "wheel_dup.zip"
    fw_payload = {
        "version": "test",
        "rows": [
            ["tam", _oid(1), "Card A", False, 50, "ramp", "r", "c", "comp", "lim", None],
        ],
    }
    whl_buf = io.BytesIO()
    with zipfile.ZipFile(whl_buf, "w") as whl:
        whl.writestr("commander_lab/studio/finder_working.json", json.dumps(fw_payload))
    with zipfile.ZipFile(wheel_zip, "w") as outer:
        outer.writestr("wheel/pkg.whl", whl_buf.getvalue())

    tam51_zip = tmp_path / "tam51_dup.zip"
    with zipfile.ZipFile(tam51_zip, "w") as zf:
        zf.writestr(
            cpf.TAM51_ARBEITSURTEILE_ENTRY,
            json.dumps(
                {
                    "deck": "tam",
                    "oracle_id": _oid(1),
                    "name": "Card A",
                    "h_working": 60,
                    "role": "ramp",
                    "k1": "dup",
                }
            ),
        )
    with pytest.raises(ValueError, match="duplicate rating"):
        cpf.load_ratings(
            comparison_studio_dir=None,
            wheel_zip=wheel_zip,
            tam51_zip=tam51_zip,
            verify_wheel_sha=False,
        )


def test_public_summary_privacy_guard_rejects_leaks() -> None:
    with pytest.raises(ValueError, match="privacy check"):
        cpf._assert_public_summary_clean("Saved under /home/user/secret.txt")
    with pytest.raises(ValueError, match="privacy check"):
        cpf._assert_public_summary_clean("Contact person@gmail.com for prices")
    with pytest.raises(ValueError, match="privacy check"):
        cpf._assert_public_summary_clean("Generated with " + "cl" + "aude_" + "son" + "net")
    with pytest.raises(ValueError, match="privacy check"):
        cpf._assert_public_summary_clean("Engine " + "g" + "pt-4o")
    cpf._assert_public_summary_clean("# Clean summary\nAll aggregate counts verified.")


def test_historical_expulsions_are_preserved_in_private_archive(tmp_path: Path) -> None:
    paths = _build_synthetic_fixture(tmp_path)
    oracle_path = paths["oracle"]
    with gzip.open(oracle_path, "rt", encoding="utf-8") as file:
        source = [json.loads(line) for line in file if line.strip()]
    for card in source:
        if card["oracle_id"] == _oid(2):
            card["legalities"]["commander"] = "banned"
    source = [card for card in source if card["oracle_id"] != _oid(7)]
    _write_gz_jsonl(oracle_path, source)
    out = tmp_path / "only-local"
    public = tmp_path / "public.md"
    report = cpf.run_pipeline(
        oracle_path=oracle_path,
        default_cards_path=paths["default"],
        cardmarket_guide_path=paths["guide"],
        cardmarket_products_path=paths["products"],
        collection_dir=paths["collection"],
        out_dir=out,
        wheel_zip=paths["wheel"],
        tam51_zip=paths["tam51"],
        finder_baseline_path=paths["baseline"],
        comparison_studio_dir=None,
        v4_path=None,
        public_summary_out=public,
        verify_wheel_sha=False,
    )
    archive = out / "archiv_urteile_ausserhalb_regelpool_chulane.jsonl"
    rows = {
        row["oracle_id"]: row
        for row in (json.loads(line) for line in archive.read_text().splitlines())
    }
    assert set(rows) == {_oid(2), _oid(7)}
    assert rows[_oid(2)]["exclusion_reason"] == "commander_legality:banned"
    assert rows[_oid(7)]["exclusion_reason"] == "oracle_missing_from_snapshot"
    for oid, value in ((_oid(2), 65), (_oid(7), 70)):
        row = rows[oid]
        assert row["deck"] == "chulane" and row["h_working"] == value
        assert row["review_status"] == "single"
        assert row["source_dataset"] == "finder_working_3734"
        assert row["version"] == "finder-first-read-synthetic"
        assert row["limit_or_condition"] == "lim"
        assert row["reason_summary"]
    quoted = public.read_text()
    assert all(row["name"] not in quoted and oid not in quoted for oid, row in rows.items())
    assert "Gaze of Granite" not in quoted
    assert "Reclamation Sage" not in quoted
    assert "Vernal Fen" not in quoted
    assert report["chulane"]["retained_outside_legal_paper_pool"] == 2
    assert report["chulane"]["retained_outside_legal_paper_pool_numeric"] == 2
    manifest = (out / "MANIFEST.sha256").read_text()
    assert f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}" in manifest
    for prefix in ("relevante_karten", "bewertete_karten_ausserhalb_budget"):
        selected = (out / f"{prefix}_chulane.jsonl").read_text()
        assert all(oid not in selected for oid in rows)
