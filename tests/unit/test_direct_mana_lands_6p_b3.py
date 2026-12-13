"""Unit tests for the direct mana lands 6P/B3 mechanics-facts pilot (Refs #2108)."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_ANALYSIS = REPO_ROOT / "scripts" / "analysis"
if str(SCRIPTS_ANALYSIS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ANALYSIS))

import direct_mana_lands_6p_b3_check as checker  # noqa: E402


@pytest.fixture(scope="module")
def mechanics_data() -> dict:
    return json.loads(checker.DEFAULT_FACTS_PATH.read_text(encoding="utf-8"))


def test_mechanics_dataset_passes_all_invariants(mechanics_data: dict) -> None:
    assert checker.validate_mechanics_dataset(mechanics_data) == []


def test_counts_and_strict_deck_separation(mechanics_data: dict) -> None:
    assert len(mechanics_data["negative_controls"]) == 10
    assert len(mechanics_data["tam_fresh_cases"]) == 12
    assert len(mechanics_data["chulane_fresh_cases"]) == 12
    assert {r["deck"] for r in mechanics_data["tam_fresh_cases"]} == {"TAM"}
    assert {r["deck"] for r in mechanics_data["chulane_fresh_cases"]} == {"CHULANE"}
    assert mechanics_data["table_context"] == {
        "players": 6,
        "bracket": 3,
        "transferable_to_other_tables": False,
    }


def test_negative_controls_fail_direct_immediate_colored_fixer(mechanics_data: dict) -> None:
    by_id = {r["candidate_id"]: r for r in mechanics_data["negative_controls"]}
    assert by_id["NEG-01"]["mechanics"]["enters_tapped_mode"] == "ALWAYS_TAPPED"
    assert by_id["NEG-03"]["card_name"] == "Evolving Wilds"
    assert by_id["NEG-04"]["mechanics"]["immediate_colorless_on_entry"] is True
    assert by_id["NEG-04"]["mechanics"]["immediate_colors_on_entry"] == []
    assert by_id["NEG-06"]["mechanics"]["searches_to_hand_not_battlefield"] is True
    assert by_id["NEG-07"]["mechanics"]["searches_to_hand_not_battlefield"] is True
    assert by_id["NEG-08"]["mechanics"]["works_standalone_for_any_mana"] is False
    assert by_id["NEG-09"]["mechanics"]["works_standalone_for_any_mana"] is False
    assert by_id["NEG-10"]["mechanics"]["works_standalone_for_colored_mana"] is False
    for row in mechanics_data["negative_controls"]:
        assert row["mechanics"]["direct_immediate_colored_fixer"] is False


def test_mdfc_back_faces_verified_on_land_face(mechanics_data: dict) -> None:
    tam_12 = next(r for r in mechanics_data["tam_fresh_cases"] if r["candidate_id"] == "TAM-12")
    chu_12 = next(r for r in mechanics_data["chulane_fresh_cases"] if r["candidate_id"] == "CHU-12")
    assert tam_12["evaluated_face"] == "Bala Ged Sanctuary"
    assert tam_12["type_line"] == "Land"
    assert tam_12["local_oracle_discrepancy"] is True
    assert chu_12["evaluated_face"] == "Glasspool Shore"
    assert chu_12["type_line"] == "Land"
    assert chu_12["local_oracle_discrepancy"] is True


def test_forbidden_blindness_or_score_keys_fail_closed(mechanics_data: dict) -> None:
    for bad_key in ("owned", "price_eur", "edhrec_inclusion", "numeric_score"):
        mutated = copy.deepcopy(mechanics_data)
        mutated["tam_fresh_cases"][0][bad_key] = 1
        errors = checker.validate_mechanics_dataset(mutated)
        assert any("Forbidden blindness/rubric key" in e for e in errors), bad_key


def test_non_transferable_table_context_enforced(mechanics_data: dict) -> None:
    mutated = copy.deepcopy(mechanics_data)
    mutated["table_context"]["transferable_to_other_tables"] = True
    errors = checker.validate_mechanics_dataset(mutated)
    assert any("transferable_to_other_tables" in e for e in errors)


def test_chulane_color_identity_violation_fails_closed(mechanics_data: dict) -> None:
    mutated = copy.deepcopy(mechanics_data)
    mutated["chulane_fresh_cases"][0]["color_identity"] = ["B"]
    errors = checker.validate_mechanics_dataset(mutated)
    assert any("not legal in Chulane" in e for e in errors)


def test_neutral_blind_packet_strips_mechanics_and_preserves_blindness(
    mechanics_data: dict,
) -> None:
    for deck in ("TAM", "CHULANE"):
        pkt = checker.build_neutral_blind_packet(mechanics_data, deck)
        assert pkt["deck"] == deck
        assert pkt["candidate_count"] == 12
        assert pkt["rubric_status"] == "HOLD_MISSING_FROZEN_RUBRIC"
        for card in pkt["candidates"]:
            assert "mechanics" not in card
            assert "rating_status" not in card
            assert set(card.keys()).isdisjoint(checker.FORBIDDEN_BLINDNESS_KEYS)


def test_seal_manifest_and_diagnostic_results_integrity() -> None:
    base_dir = checker.DEFAULT_FACTS_PATH.parent
    seal = json.loads((base_dir / "seal_manifest.json").read_text(encoding="utf-8"))
    diag = json.loads((base_dir / "diagnostic_results.json").read_text(encoding="utf-8"))

    assert seal["status"] == "SEALED_PRE_OPENING"
    assert seal["rubric_status"] == "HOLD_MISSING_FROZEN_RUBRIC"
    assert seal["provenance_checksums_sha256"]["mechanics_facts_repo"] == checker.sha256_file(
        checker.DEFAULT_FACTS_PATH
    )
    assert seal["counts"]["independent_assessors"] == 2

    assert diag["seal_verification_passed"] is True
    assert diag["rubric_status"] == "HOLD_MISSING_FROZEN_RUBRIC"
    assert diag["table_context"] == {
        "players": 6,
        "bracket": 3,
        "transferable_to_other_tables": False,
    }
    assert diag["summary"]["tam"] == {
        "total": 12,
        "mechanics_pass": 11,
        "mechanics_hold": 1,
        "rating_hold": 12,
    }
    assert diag["summary"]["chulane"] == {
        "total": 12,
        "mechanics_pass": 12,
        "mechanics_hold": 0,
        "rating_hold": 12,
    }
    assert diag["summary"]["negative_controls_count"] == 10

    # Ensure TAM-05 divergence is preserved verbatim as HOLD (never smoothed)
    tam_05 = next(r for r in diag["tam_results"] if r["candidate_id"] == "TAM-05")
    assert tam_05["card_name"] == "Plaza of Heroes"
    assert tam_05["mechanics_status"] == "HOLD"
    assert tam_05["divergence"] is not None
    assert tam_05["overall_rating_status"] == "HOLD"

    # All 24 candidates must stay HOLD for numeric rating while frozen rubric is missing
    for row in diag["tam_results"] + diag["chulane_results"]:
        assert row["overall_rating_status"] == "HOLD"
        assert row["role"] == "direct_mana_land"

