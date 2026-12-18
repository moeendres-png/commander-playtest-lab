"""Tests for fail-closed qualification gate and bracket-free 4-8P S-F release guard (#2108)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from commander_lab.studio import rating_release_gate as gate


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _passing_receipt(
    *,
    deck: str = "tam",
    dataset_sha256: str = "a" * 64,
) -> dict[str, object]:
    return {
        "schema": gate.RECEIPT_SCHEMA,
        "deck": deck,
        "anchor_players": 6,
        "supported_players": [4, 5, 6, 7, 8],
        "bracket_scoring_removed": True,
        "c3_c4_counted_as_fresh": False,
        "h_only_tier_rule": True,
        "carpet_of_flowers_chulane_hold_preserved": True,
        "family_a_id": "family-alpha",
        "family_b_id": "family-beta",
        "dataset_sha256": dataset_sha256,
        "manifest_sha256": "b" * 64,
        "custodian_attestation_sha256": "c" * 64,
        "family_a_attestation_sha256": "d" * 64,
        "family_b_attestation_sha256": "e" * 64,
        "gates": {
            name: {"status": "PASS", "detail": "synthetic verified"} for name in gate.REQUIRED_GATES
        },
    }


def test_h_to_sf_tier_maps_exact_5_point_grid_only() -> None:
    expected = {
        100: "S",
        95: "S",
        90: "S",
        85: "A",
        80: "A",
        75: "A",
        70: "B",
        65: "B",
        60: "B",
        55: "C",
        50: "C",
        45: "C",
        40: "D",
        35: "D",
        30: "D",
        25: "D",
        20: "F",
        15: "F",
        10: "F",
        5: "F",
        0: "F",
    }
    assert gate.h_to_sf_tier(None) is None
    for h, tier in expected.items():
        assert gate.h_to_sf_tier(h) == tier
    for bad in (-5, 3, 77, 105, True, False, 50.0, "60"):
        with pytest.raises(ValueError):
            gate.h_to_sf_tier(bad)  # type: ignore[arg-type]


def test_validate_context_enforces_2_commanders_4_to_8_players() -> None:
    for deck in ("chulane", "tam"):
        for players in (4, 5, 6, 7, 8):
            assert gate.validate_context(deck, players) == (deck, players)
    for bad in (("other", 6), ("tam", 3), ("tam", 9), ("tam", True)):
        with pytest.raises(ValueError):
            gate.validate_context(*bad)  # type: ignore[arg-type]


def test_default_release_gate_is_stop_and_rejects_incomplete_or_bracketed_receipts(
    tmp_path: Path,
) -> None:
    res = gate.evaluate_release_gate("tam", 6, data_folder=tmp_path)
    assert res["release_status"] == "STOP"
    assert res["live_sf_tiers_enabled"] is False
    assert res["evidence_only"] is True
    assert res["bracket_scoring_removed"] is True
    assert res["land_alternatives_not_activated"] == ["L1", "L2", "L3", "L4"]
    assert "two_independent_model_families" in res["blocking_gates"]
    assert "fresh_land_panels_qualified" in res["blocking_gates"]

    # Any non-PASS gate status (NOT_RUN / UNKNOWN / BLOCKED) stays STOP
    for bad_status in ("NOT_RUN", "UNKNOWN", "BLOCKED", "EXHAUSTED"):
        rec = _passing_receipt()
        gates_map = dict(rec["gates"])  # type: ignore[arg-type]
        gates_map["first_read_2108"] = {"status": bad_status, "detail": "not ready"}
        rec["gates"] = gates_map
        r = gate.evaluate_release_gate("tam", 6, receipt=rec)
        assert r["release_status"] == "STOP"
        assert r["live_sf_tiers_enabled"] is False

    # Same model family fails closed
    same_fam = _passing_receipt()
    same_fam["family_b_id"] = "FAMILY-ALPHA"
    assert gate.evaluate_release_gate("tam", 6, receipt=same_fam)["release_status"] == "STOP"

    # Counting C3/C4 as fresh fails closed
    c34 = _passing_receipt()
    c34["c3_c4_counted_as_fresh"] = True
    assert gate.evaluate_release_gate("tam", 6, receipt=c34)["release_status"] == "STOP"

    # Receipt carrying bracket scoring fails closed
    bracketed = _passing_receipt()
    bracketed["bracket"] = 3
    assert (
        "bracket_scoring_forbidden"
        in gate.evaluate_release_gate("tam", 6, receipt=bracketed)["blocking_gates"]
    )

    # Commander mismatch fails closed
    wrong_cmd = _passing_receipt(deck="tam")
    assert gate.evaluate_release_gate("chulane", 6, receipt=wrong_cmd)["release_status"] == "STOP"

    # Cross-commander Track 2 land evidence (TAM land pass applied to Chulane) fails closed
    tam_land_on_chulane = _passing_receipt(deck="chulane")
    tam_land_on_chulane["land_evidence_commander"] = "tam"
    tam_land_on_chulane["track2_land_summary"] = {"commander": "tam", "status": "PASS"}
    cross_eval = gate.evaluate_release_gate("chulane", 6, receipt=tam_land_on_chulane)
    assert cross_eval["release_status"] == "STOP"
    assert cross_eval["land_sf_tiers_enabled"] is False
    assert "land_evidence_commander_mismatch" in cross_eval["blocking_gates"]


def test_production_import_derives_4_8p_scaling_and_rejects_tamper(tmp_path: Path) -> None:
    data_dir = tmp_path / "studio_data"
    src_dir = tmp_path / "inputs"
    src_dir.mkdir(parents=True)

    rows = [
        {
            "oracle_id": "11111111-1111-4111-8111-111111111111",
            "name": "Synthetic Ramp Scaling Card",
            "deck": "chulane",
            "land": False,
            "status": "reviewed",
            "h_base": 85,
            "player_scaling": {
                "anchor_players": 6,
                "direction": "positive",
                "mechanism": "direct",
                "deltas": {"4": -5, "5": 0, "6": 0, "7": 5, "8": 5},
                "note": "Triggers per opponent untap across 4..8 seats.",
                "confidence": "qualified",
            },
            "role": "ramp",
            "reason": "Synthetic ramp test.",
            "pool_status": "relevant_within_budget",
        },
        {
            "oracle_id": gate.CARPET_OF_FLOWERS_OID,
            "name": "Carpet of Flowers",
            "deck": "chulane",
            "land": False,
            "status": "hold",
            "h_base": None,
            "role": "mana",
            "reason": "Opponent-specific Island count.",
            "pool_status": "relevant_owned",
        },
        {
            "oracle_id": "22222222-2222-4222-8222-222222222222",
            "name": "Synthetic Over-Budget Card",
            "deck": "chulane",
            "land": False,
            "status": "reviewed",
            "h_base": 80,
            "role": "card_advantage",
            "reason": "Preserved even when hidden.",
            "pool_status": "over_budget_hidden",
        },
    ]
    dataset_bytes = ("\n".join(json.dumps(r) for r in rows) + "\n").encode("utf-8")
    dataset_path = src_dir / "chulane.jsonl"
    dataset_path.write_bytes(dataset_bytes)
    receipt_obj = _passing_receipt(deck="chulane", dataset_sha256=_sha256_bytes(dataset_bytes))
    receipt_path = src_dir / "receipt.json"
    receipt_path.write_text(json.dumps(receipt_obj), encoding="utf-8")

    # Refuses writing inside synthetic repo root
    with pytest.raises(gate.ReleaseGateBlockedError):
        gate.production_import_dataset(
            tmp_path / "repo" / "inside",
            "chulane",
            6,
            dataset_path=dataset_path,
            receipt_path=receipt_path,
            repo_root=tmp_path / "repo",
        )

    res = gate.production_import_dataset(
        data_dir,
        "chulane",
        6,
        dataset_path=dataset_path,
        receipt_path=receipt_path,
        repo_root=tmp_path / "other_repo",
    )
    assert res["status"] == "IMPORTED"
    assert res["row_count"] == 3
    assert res["bracket_scoring_removed"] is True

    # Chulane unlocked across 4..8P with seat-derived H(p); TAM stays STOP
    assert gate.evaluate_release_gate("chulane", 8, data_folder=data_dir)["live_sf_tiers_enabled"]
    assert not gate.evaluate_release_gate("tam", 6, data_folder=data_dir)["live_sf_tiers_enabled"]

    loaded_4p = gate.load_qualified_ratings(data_dir, "chulane", 4)
    loaded_6p = gate.load_qualified_ratings(data_dir, "chulane", 6)
    loaded_8p = gate.load_qualified_ratings(data_dir, "chulane", 8)
    assert loaded_4p is not None and loaded_6p is not None and loaded_8p is not None

    oid = "11111111-1111-4111-8111-111111111111"
    assert loaded_4p[oid]["h"] == 80 and loaded_4p[oid]["tier"] == "A"
    assert loaded_6p[oid]["h"] == 85 and loaded_6p[oid]["tier"] == "A"
    assert loaded_8p[oid]["h"] == 90 and loaded_8p[oid]["tier"] == "S"
    archived_over_budget = "22222222-2222-4222-8222-222222222222"
    assert loaded_6p[archived_over_budget]["tier"] == "A"
    assert loaded_8p[archived_over_budget]["h_base"] == 80
    assert loaded_8p[archived_over_budget]["h"] is None
    assert loaded_8p[archived_over_budget]["tier"] is None
    assert loaded_8p[gate.CARPET_OF_FLOWERS_OID]["status"] == "hold"
    assert loaded_8p[gate.CARPET_OF_FLOWERS_OID]["h"] is None
    assert loaded_8p[gate.CARPET_OF_FLOWERS_OID]["tier"] is None

    # Tampering stored JSONL fails closed on read
    stored_jsonl = data_dir / "qualified_ratings" / "chulane.jsonl"
    stored_jsonl.write_text(stored_jsonl.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert gate.load_qualified_ratings(data_dir, "chulane", 6) is None


def test_production_import_rejects_mixed_bracket_formula_and_fabricated_carpet_h(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "studio_data"
    src_dir = tmp_path / "inputs"
    src_dir.mkdir(parents=True)

    mixed_row = {
        "oracle_id": "11111111-1111-4111-8111-111111111111",
        "name": "Mixed Card",
        "status": "reviewed",
        "h_base": 75,
        "bracket_weight": 0.25,
    }
    mixed_bytes = (json.dumps(mixed_row) + "\n").encode("utf-8")
    mixed_ds = src_dir / "mixed.jsonl"
    mixed_ds.write_bytes(mixed_bytes)
    mixed_rec = src_dir / "mixed_rec.json"
    mixed_rec.write_text(
        json.dumps(_passing_receipt(deck="tam", dataset_sha256=_sha256_bytes(mixed_bytes))),
        encoding="utf-8",
    )
    with pytest.raises(gate.ReleaseGateBlockedError, match="forbidden mixed/bracket field"):
        gate.production_import_dataset(
            data_dir,
            "tam",
            6,
            dataset_path=mixed_ds,
            receipt_path=mixed_rec,
            repo_root=tmp_path / "repo",
        )

    carpet_bad = {
        "oracle_id": gate.CARPET_OF_FLOWERS_OID,
        "name": "Carpet of Flowers",
        "land": False,
        "status": "reviewed",
        "h_base": 85,
    }
    carpet_bytes = (json.dumps(carpet_bad) + "\n").encode("utf-8")
    carpet_ds = src_dir / "carpet.jsonl"
    carpet_ds.write_bytes(carpet_bytes)
    carpet_rec = src_dir / "carpet_rec.json"
    carpet_rec.write_text(
        json.dumps(_passing_receipt(deck="chulane", dataset_sha256=_sha256_bytes(carpet_bytes))),
        encoding="utf-8",
    )
    with pytest.raises(gate.ReleaseGateBlockedError, match="Carpet of Flowers"):
        gate.production_import_dataset(
            data_dir,
            "chulane",
            6,
            dataset_path=carpet_ds,
            receipt_path=carpet_rec,
            repo_root=tmp_path / "repo",
        )


def test_option_l3_nonland_only_keeps_lands_on_hold_and_requires_owner_ref(tmp_path: Path) -> None:
    data_dir = tmp_path / "studio_data"
    src_dir = tmp_path / "inputs"
    src_dir.mkdir(parents=True)

    rows = [
        {
            "oracle_id": "11111111-1111-4111-8111-111111111111",
            "name": "Qualified Nonland Spell",
            "deck": "tam",
            "land": False,
            "status": "reviewed",
            "h_base": 80,
            "role": "ramp",
            "reason": "Nonland passed L3.",
        },
        {
            "oracle_id": "33333333-3333-4333-8333-333333333333",
            "name": "Held Land Card",
            "deck": "tam",
            "land": True,
            "status": "reviewed",
            "h_base": 75,
            "role": "mana",
            "reason": "Land held under L3.",
        },
    ]
    dataset_bytes = ("\n".join(json.dumps(r) for r in rows) + "\n").encode("utf-8")
    dataset_path = src_dir / "tam.jsonl"
    dataset_path.write_bytes(dataset_bytes)

    l3_receipt = _passing_receipt(deck="tam", dataset_sha256=_sha256_bytes(dataset_bytes))
    l3_gates = dict(l3_receipt["gates"])  # type: ignore[arg-type]
    l3_gates["fresh_land_panels_qualified"] = {
        "status": "EXHAUSTED_0_OF_8",
        "detail": "Lands kept on hold under Option L3.",
    }
    l3_receipt["gates"] = l3_gates
    l3_receipt["qualification_scope"] = gate.SCOPE_NONLAND_L3
    l3_receipt["owner_l3_decision_ref"] = "owner-2026-12-17-l3"
    l3_receipt["land_lane_hold"] = True

    bad_l3 = dict(l3_receipt)
    bad_l3.pop("owner_l3_decision_ref")
    assert gate.evaluate_release_gate("tam", 6, receipt=bad_l3)["release_status"] == "STOP"
    bad_hold = dict(l3_receipt)
    bad_hold["land_lane_hold"] = False
    assert gate.evaluate_release_gate("tam", 6, receipt=bad_hold)["release_status"] == "STOP"

    ev = gate.evaluate_release_gate("tam", 6, receipt=l3_receipt)
    assert ev["release_status"] == "RELEASED_NONLAND_L3_LAND_HOLD"
    assert ev["qualification_scope"] == gate.SCOPE_NONLAND_L3
    assert ev["nonland_sf_tiers_enabled"] is True
    assert ev["land_sf_tiers_enabled"] is False
    assert ev["live_sf_tiers_enabled"] is True

    receipt_path = src_dir / "l3_receipt.json"
    receipt_path.write_text(json.dumps(l3_receipt), encoding="utf-8")
    res = gate.production_import_dataset(
        data_dir,
        "tam",
        6,
        dataset_path=dataset_path,
        receipt_path=receipt_path,
        repo_root=tmp_path / "repo",
    )
    assert res["nonland_sf_tiers_enabled"] is True
    assert res["land_sf_tiers_enabled"] is False


@pytest.mark.parametrize("deck", ["tam", "chulane"])
@pytest.mark.parametrize("invalid_flag", ["missing", None, 0, 1, "false"])
def test_unproven_land_value_is_not_normalized_to_nonland(deck: str, invalid_flag: object) -> None:
    row = {
        "oracle_id": "11111111-1111-4111-8111-111111111111",
        "name": "Synthetic status",
        "status": "reviewed",
        "h_base": 80,
    }
    if invalid_flag != "missing":
        row["land"] = invalid_flag
    with pytest.raises(gate.ReleaseGateBlockedError, match="explicit boolean"):
        gate._parse_and_validate_dataset_bytes(
            json.dumps(row).encode(), deck=deck, players=8, allow_nonland_l3_only=True
        )
