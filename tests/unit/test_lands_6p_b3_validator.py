"""Unit and adversarial tests for the hardened 6P/B3 land mechanics validator.

Refs #2108.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
ANALYSIS_DIR = REPO_ROOT / "scripts" / "analysis"
if str(ANALYSIS_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYSIS_DIR))

import lands_6p_b3_validator as validator  # noqa: E402

PILOT_PATH = (
    REPO_ROOT
    / "data"
    / "research"
    / "direct_mana_lands_6p_b3_20261213"
    / "mechanics_facts.json"
)


@pytest.fixture(scope="module")
def catalog() -> validator.CatalogIndex:
    return validator.load_local_catalogs()


def _make_batch_shell(
    entries: list[dict[str, Any]],
    *,
    batch_id: str = "test-batch-01",
    allowed_roles: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": validator.BATCH_SCHEMA_VERSION,
        "batch_id": batch_id,
        "generated_date": "2026-12-13",
        "tracking_issue": "#2108",
        "main_source_lock_sha": validator.MAIN_SOURCE_LOCK_SHA,
        "rubric_status": validator.RUBRIC_STATUS,
        "table_context": {
            "players": 6,
            "bracket": 3,
            "transferable_to_other_tables": False,
        },
        "allowed_roles": allowed_roles
        or [
            "direct_mana_land",
            "fetch_land",
            "conditional_mana_land",
            "mdfc_land_face",
        ],
        "entries": entries,
    }


def _breeding_pool_entry(
    *,
    candidate_id: str = "B1-TAM-01",
    deck: str = "TAM",
) -> dict[str, Any]:
    return {
        "candidate_id": candidate_id,
        "deck": deck,
        "role": "direct_mana_land",
        "card_name": "Breeding Pool",
        "evaluated_face": "Breeding Pool",
        "oracle_id": "20283c4a-f1f0-42f0-bc08-6da87474426b",
        "layout": "normal",
        "type_line": "Land — Forest Island",
        "color_identity": ["G", "U"],
        "commander_legality": "legal",
        "oracle_text": "({T}: Add {G} or {U}.)\nAs this land enters, you may pay 2 life. If you don't, it enters tapped.",
        "scryfall_retrieved_at": "2026-12-13T11:48:12Z",
        "local_oracle_discrepancy": False,
        "mechanics": {
            "immediate_colors_on_entry": ["G", "U"],
            "restricted_immediate_colors": [],
            "unrestricted_conditional_colors": [],
            "immediate_colorless_on_entry": False,
            "delayed_or_conditional_colors": [],
            "enters_tapped_mode": "OPTIONAL_UNTAPPED_WITH_COST",
            "enters_tapped_condition": "pay_2_life_or_enters_tapped",
            "costs_and_prerequisites": ["pay_2_life_to_enter_untapped"],
            "works_standalone_for_any_mana": True,
            "works_standalone_for_colored_mana": True,
            "searches_to_hand_not_battlefield": False,
            "direct_immediate_colored_fixer": True,
        },
        "rating_status": validator.RUBRIC_STATUS,
    }


def _plaza_of_heroes_entry(candidate_id: str = "B1-TAM-PLAZA") -> dict[str, Any]:
    return {
        "candidate_id": candidate_id,
        "deck": "TAM",
        "role": "conditional_mana_land",
        "card_name": "Plaza of Heroes",
        "evaluated_face": "Plaza of Heroes",
        "oracle_id": "9c58d241-4d9f-4b46-b8ee-f4587f9acfd6",
        "layout": "normal",
        "type_line": "Land",
        "color_identity": [],
        "commander_legality": "legal",
        "oracle_text": (
            "{T}: Add {C}.\n"
            "{T}: Add one mana of any color. Spend this mana only to cast a legendary spell.\n"
            "{T}: Add one mana of any color among legendary permanents you control.\n"
            "{3}, {T}, Exile this land: Target legendary creature gains hexproof and indestructible until end of turn."
        ),
        "scryfall_retrieved_at": "2026-12-13T11:48:10Z",
        "local_oracle_discrepancy": False,
        "mechanics": {
            "immediate_colors_on_entry": [],
            "restricted_immediate_colors": ["W", "U", "B", "R", "G"],
            "unrestricted_conditional_colors": ["W", "U", "B", "R", "G"],
            "immediate_colorless_on_entry": True,
            "delayed_or_conditional_colors": ["W", "U", "B", "R", "G"],
            "enters_tapped_mode": "UNTAPPED",
            "enters_tapped_condition": None,
            "costs_and_prerequisites": [
                "standalone_colored_mana_restricted_to_legendary_spells",
                "unrestricted_colored_mana_requires_legendary_permanent",
            ],
            "works_standalone_for_any_mana": True,
            "works_standalone_for_colored_mana": False,
            "searches_to_hand_not_battlefield": False,
            "direct_immediate_colored_fixer": False,
        },
        "rating_status": validator.RUBRIC_STATUS,
    }


def _bala_ged_mdfc_entry(candidate_id: str = "B1-MDFC-BALA") -> dict[str, Any]:
    return {
        "candidate_id": candidate_id,
        "deck": "CHULANE",
        "role": "mdfc_land_face",
        "card_name": "Bala Ged Recovery // Bala Ged Sanctuary",
        "evaluated_face": "Bala Ged Sanctuary",
        "oracle_id": "d2075f58-b0e9-4e85-b7e6-0523a27a1d5b",
        "layout": "modal_dfc",
        "type_line": "Land",
        "color_identity": ["G"],
        "commander_legality": "legal",
        "oracle_text": "This land enters tapped.\n{T}: Add {G}.",
        "scryfall_retrieved_at": "2026-12-13T11:48:25Z",
        "local_oracle_discrepancy": True,
        "mechanics": {
            "immediate_colors_on_entry": [],
            "restricted_immediate_colors": [],
            "unrestricted_conditional_colors": [],
            "immediate_colorless_on_entry": False,
            "delayed_or_conditional_colors": ["G"],
            "enters_tapped_mode": "ALWAYS_TAPPED",
            "enters_tapped_condition": None,
            "costs_and_prerequisites": ["enters_tapped_unconditionally"],
            "works_standalone_for_any_mana": False,
            "works_standalone_for_colored_mana": False,
            "searches_to_hand_not_battlefield": False,
            "direct_immediate_colored_fixer": False,
        },
        "rating_status": validator.RUBRIC_STATUS,
    }


def _glasspool_mdfc_entry(candidate_id: str = "B1-MDFC-GLASS") -> dict[str, Any]:
    return {
        "candidate_id": candidate_id,
        "deck": "TAM",
        "role": "mdfc_land_face",
        "card_name": "Glasspool Mimic // Glasspool Shore",
        "evaluated_face": "Glasspool Shore",
        "oracle_id": "c178953c-3888-4edd-9d0c-265bd82b1d24",
        "layout": "modal_dfc",
        "type_line": "Land",
        "color_identity": ["U"],
        "commander_legality": "legal",
        "oracle_text": "This land enters tapped.\n{T}: Add {U}.",
        "scryfall_retrieved_at": "2026-12-13T11:48:49Z",
        "local_oracle_discrepancy": True,
        "mechanics": {
            "immediate_colors_on_entry": [],
            "restricted_immediate_colors": [],
            "unrestricted_conditional_colors": [],
            "immediate_colorless_on_entry": False,
            "delayed_or_conditional_colors": ["U"],
            "enters_tapped_mode": "ALWAYS_TAPPED",
            "enters_tapped_condition": None,
            "costs_and_prerequisites": ["enters_tapped_unconditionally"],
            "works_standalone_for_any_mana": False,
            "works_standalone_for_colored_mana": False,
            "searches_to_hand_not_battlefield": False,
            "direct_immediate_colored_fixer": False,
        },
        "rating_status": validator.RUBRIC_STATUS,
    }


def _misty_rainforest_fetch_entry(candidate_id: str = "B1-FETCH-MISTY") -> dict[str, Any]:
    return {
        "candidate_id": candidate_id,
        "deck": "CHULANE",
        "role": "fetch_land",
        "card_name": "Misty Rainforest",
        "evaluated_face": "Misty Rainforest",
        "oracle_id": "2c6f1863-5092-4550-8f44-04b3f5e0c39a",
        "layout": "normal",
        "type_line": "Land",
        "color_identity": [],
        "commander_legality": "legal",
        "oracle_text": (
            "{T}, Pay 1 life, Sacrifice this land: Search your library for a Forest or Island card, "
            "put it onto the battlefield, then shuffle."
        ),
        "scryfall_retrieved_at": "2026-12-13T12:00:00Z",
        "local_oracle_discrepancy": False,
        "mechanics": {
            "immediate_colors_on_entry": [],
            "restricted_immediate_colors": [],
            "unrestricted_conditional_colors": [],
            "immediate_colorless_on_entry": False,
            "delayed_or_conditional_colors": ["G", "U"],
            "enters_tapped_mode": "UNTAPPED",
            "enters_tapped_condition": None,
            "costs_and_prerequisites": ["pay_1_life", "sacrifice_self"],
            "works_standalone_for_any_mana": False,
            "works_standalone_for_colored_mana": False,
            "searches_to_hand_not_battlefield": False,
            "direct_immediate_colored_fixer": False,
        },
        "rating_status": validator.RUBRIC_STATUS,
    }


def test_pilot_mechanics_facts_passes(catalog: validator.CatalogIndex) -> None:
    data = json.loads(PILOT_PATH.read_text(encoding="utf-8"))
    errors = validator.validate_pilot_dataset(data, catalog=catalog)
    assert errors == []

    summary = validator.validate_all_packages(PILOT_PATH, [], catalog=catalog)
    assert summary["status"] == "PASS"
    assert summary["deduplication"]["status"] == "PASS"
    assert summary["totals"]["entry_count"] == 34


def test_plaza_of_heroes_restricted_vs_unrestricted_schema_boundary(
    catalog: validator.CatalogIndex,
) -> None:
    entry = _plaza_of_heroes_entry()
    batch = _make_batch_shell([entry])
    assert validator.validate_batch_dataset(batch, catalog=catalog) == []

    # Missing restricted_immediate_colors in batch v2 must fail
    missing_restricted = copy.deepcopy(batch)
    del missing_restricted["entries"][0]["mechanics"]["restricted_immediate_colors"]
    errs = validator.validate_batch_dataset(missing_restricted, catalog=catalog)
    assert any("restricted_immediate_colors" in e for e in errs)

    # Missing unrestricted_conditional_colors in batch v2 must fail
    missing_unrestricted = copy.deepcopy(batch)
    del missing_unrestricted["entries"][0]["mechanics"]["unrestricted_conditional_colors"]
    errs = validator.validate_batch_dataset(missing_unrestricted, catalog=catalog)
    assert any("unrestricted_conditional_colors" in e for e in errs)


@pytest.mark.parametrize(
    ("card_name", "front_face", "entry_factory"),
    [
        (
            "Bala Ged Recovery // Bala Ged Sanctuary",
            "Bala Ged Recovery",
            _bala_ged_mdfc_entry,
        ),
        (
            "Glasspool Mimic // Glasspool Shore",
            "Glasspool Mimic",
            _glasspool_mdfc_entry,
        ),
    ],
)
def test_mdfc_missing_local_back_faces(
    catalog: validator.CatalogIndex,
    card_name: str,
    front_face: str,
    entry_factory: Any,
) -> None:
    # Verify local pilot_card_knowledge.json omits the land back face
    local_card = catalog.pilot_cards[card_name]
    assert "Land" not in local_card["type_line"]

    # Verified land back face with local_oracle_discrepancy=True passes
    valid_entry = entry_factory()
    assert validator.validate_batch_dataset(_make_batch_shell([valid_entry]), catalog=catalog) == []

    # Contradictory front-face evaluated_face fails
    bad_face = copy.deepcopy(valid_entry)
    bad_face["evaluated_face"] = front_face
    errs = validator.validate_batch_dataset(_make_batch_shell([bad_face]), catalog=catalog)
    assert any("non-land front face" in e for e in errs)

    # Front-face oracle_text fails
    bad_oracle = copy.deepcopy(valid_entry)
    bad_oracle["oracle_text"] = local_card["oracle_text"]
    errs = validator.validate_batch_dataset(_make_batch_shell([bad_oracle]), catalog=catalog)
    assert any("matches non-land front face" in e for e in errs)

    # local_oracle_discrepancy=False when local catalog omits back face fails
    bad_flag = copy.deepcopy(valid_entry)
    bad_flag["local_oracle_discrepancy"] = False
    errs = validator.validate_batch_dataset(_make_batch_shell([bad_flag]), catalog=catalog)
    assert any("local_oracle_discrepancy must be True" in e for e in errs)


def test_adversarial_01_wrong_oracle_id_format(catalog: validator.CatalogIndex) -> None:
    entry = _breeding_pool_entry()
    entry["oracle_id"] = "NOT-A-VALID-UUID-1234"
    errs = validator.validate_batch_dataset(_make_batch_shell([entry]), catalog=catalog)
    assert any("oracle_id" in e for e in errs)


def test_adversarial_02_wrong_color_identity_vs_local_catalog(
    catalog: validator.CatalogIndex,
) -> None:
    entry = _breeding_pool_entry()
    entry["color_identity"] = ["G", "U", "B"]
    errs = validator.validate_batch_dataset(_make_batch_shell([entry]), catalog=catalog)
    assert any("color_identity" in e and "pilot_card_knowledge.json" in e for e in errs)


def test_adversarial_03_unknown_fabricated_card_name(
    catalog: validator.CatalogIndex,
) -> None:
    entry = _breeding_pool_entry()
    entry["card_name"] = "Imaginary Six-Color Dual Land"
    entry["evaluated_face"] = "Imaginary Six-Color Dual Land"
    errs = validator.validate_batch_dataset(_make_batch_shell([entry]), catalog=catalog)
    assert any("not found in pilot_card_knowledge.json" in e for e in errs)
    assert any("not found in xmage_card_facts.json" in e for e in errs)


def test_adversarial_04_wrong_mana_claim_on_breeding_pool(
    catalog: validator.CatalogIndex,
) -> None:
    entry = _breeding_pool_entry()
    entry["mechanics"]["immediate_colors_on_entry"] = ["B"]
    errs = validator.validate_batch_dataset(_make_batch_shell([entry]), catalog=catalog)
    assert any("produced_mana" in e and "immediate_colors_on_entry" in e for e in errs)


def test_adversarial_05_strict_bool_type_trap(catalog: validator.CatalogIndex) -> None:
    entry = _breeding_pool_entry()
    entry["mechanics"]["works_standalone_for_any_mana"] = 1
    entry["local_oracle_discrepancy"] = 0
    errs = validator.validate_batch_dataset(_make_batch_shell([entry]), catalog=catalog)
    assert any("works_standalone_for_any_mana must be strict bool" in e for e in errs)
    assert any("local_oracle_discrepancy must be strict bool" in e for e in errs)


def test_adversarial_06_duplicate_across_pilot_and_batch(
    tmp_path: Path,
    catalog: validator.CatalogIndex,
) -> None:
    # Breeding Pool for TAM is already TAM-07 in pilot mechanics_facts.json
    dup_entry = _breeding_pool_entry(candidate_id="B1-TAM-DUP-BP", deck="TAM")
    batch_path = tmp_path / "direct_mana_lands_batch_01.json"
    batch_path.write_text(
        json.dumps(_make_batch_shell([dup_entry]), indent=2),
        encoding="utf-8",
    )
    summary = validator.validate_all_packages(PILOT_PATH, [batch_path], catalog=catalog)
    assert summary["status"] == "FAIL"
    assert summary["deduplication"]["status"] == "FAIL"
    assert len(summary["deduplication"]["duplicate_oracle_deck_face_tuples"]) == 1


def test_adversarial_07_contradictory_mdfc_front_face_and_type_line(
    catalog: validator.CatalogIndex,
) -> None:
    entry = _bala_ged_mdfc_entry()
    entry["evaluated_face"] = "Bala Ged Recovery"
    entry["type_line"] = "Sorcery"
    errs = validator.validate_batch_dataset(_make_batch_shell([entry]), catalog=catalog)
    assert any("type_line must contain 'Land'" in e for e in errs)
    assert any("non-land front face" in e for e in errs)


def test_adversarial_08_fetch_land_misclassified_as_direct_fixer(
    catalog: validator.CatalogIndex,
) -> None:
    # Valid fetch passes
    valid_fetch = _misty_rainforest_fetch_entry()
    assert validator.validate_batch_dataset(_make_batch_shell([valid_fetch]), catalog=catalog) == []

    # Misclassified with direct_immediate_colored_fixer=True fails
    bad_fixer = copy.deepcopy(valid_fetch)
    bad_fixer["mechanics"]["direct_immediate_colored_fixer"] = True
    errs = validator.validate_batch_dataset(_make_batch_shell([bad_fixer]), catalog=catalog)
    assert any("direct_immediate_colored_fixer" in e for e in errs)

    # Fetch land placed under role='direct_mana_land' fails role separation
    bad_role = copy.deepcopy(valid_fetch)
    bad_role["role"] = "direct_mana_land"
    errs = validator.validate_batch_dataset(_make_batch_shell([bad_role]), catalog=catalog)
    assert any("role='fetch_land'" in e for e in errs)


@pytest.mark.parametrize("forbidden_key", ["price_eur", "numeric_score", "owned"])
def test_adversarial_09_forbidden_blindness_and_score_keys(
    catalog: validator.CatalogIndex,
    forbidden_key: str,
) -> None:
    entry = _breeding_pool_entry()
    entry[forbidden_key] = 42
    errs = validator.validate_batch_dataset(_make_batch_shell([entry]), catalog=catalog)
    assert any("Forbidden blindness/rubric key" in e and forbidden_key in e for e in errs)


def test_rubric_hold_enforced_and_mdfc_role_separation(
    catalog: validator.CatalogIndex,
) -> None:
    entry = _bala_ged_mdfc_entry()
    entry["role"] = "direct_mana_land"
    entry["rating_status"] = "SCORED_10_OF_10"
    batch = _make_batch_shell([entry])
    batch["rubric_status"] = "INVENTED_SCALE"
    errs = validator.validate_batch_dataset(batch, catalog=catalog)
    assert any("rubric_status" in e for e in errs)
    assert any("rating_status" in e for e in errs)
    assert any("role='mdfc_land_face'" in e for e in errs)
