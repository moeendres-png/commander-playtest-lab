"""Tests for fail-closed qualification gate and H-only S-F tierlist/import guard (#2108)."""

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
    players: int = 6,
    bracket: int = 3,
    dataset_sha256: str = "a" * 64,
) -> dict[str, object]:
    return {
        "schema": gate.RECEIPT_SCHEMA,
        "deck": deck,
        "players": players,
        "bracket": bracket,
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


def test_validate_context_enforces_18_contexts_and_rejects_b2_or_4p() -> None:
    for deck in ("chulane", "tam"):
        for players in (6, 7, 8):
            for bracket in (3, 4, 5):
                assert gate.validate_context(deck, players, bracket) == (deck, players, bracket)
    for bad in (("other", 6, 3), ("tam", 4, 3), ("tam", 5, 3), ("tam", 6, 2), ("tam", True, 3)):
        with pytest.raises(ValueError):
            gate.validate_context(*bad)  # type: ignore[arg-type]


def test_default_release_gate_is_stop_and_rejects_incomplete_receipts(tmp_path: Path) -> None:
    res = gate.evaluate_release_gate("tam", 6, 3, data_folder=tmp_path)
    assert res["release_status"] == "STOP"
    assert res["live_sf_tiers_enabled"] is False
    assert res["evidence_only"] is True
    assert res["land_alternatives_not_activated"] == ["L1", "L2", "L3"]
    assert "two_independent_model_families" in res["blocking_gates"]
    assert "fresh_land_panels_qualified" in res["blocking_gates"]

    # Any non-PASS gate status (NOT_RUN / UNKNOWN / BLOCKED) stays STOP
    for bad_status in ("NOT_RUN", "UNKNOWN", "BLOCKED", "EXHAUSTED"):
        rec = _passing_receipt()
        gates_map = dict(rec["gates"])  # type: ignore[arg-type]
        gates_map["first_read_2108"] = {"status": bad_status, "detail": "not ready"}
        rec["gates"] = gates_map
        r = gate.evaluate_release_gate("tam", 6, 3, receipt=rec)
        assert r["release_status"] == "STOP"
        assert r["live_sf_tiers_enabled"] is False

    # Same model family fails closed
    same_fam = _passing_receipt()
    same_fam["family_b_id"] = "FAMILY-ALPHA"
    assert gate.evaluate_release_gate("tam", 6, 3, receipt=same_fam)["release_status"] == "STOP"

    # Counting C3/C4 as fresh fails closed
    c34 = _passing_receipt()
    c34["c3_c4_counted_as_fresh"] = True
    assert gate.evaluate_release_gate("tam", 6, 3, receipt=c34)["release_status"] == "STOP"

    # Context mismatch fails closed
    wrong_ctx = _passing_receipt(deck="tam", players=6, bracket=3)
    assert gate.evaluate_release_gate("tam", 7, 3, receipt=wrong_ctx)["release_status"] == "STOP"
    assert (
        gate.evaluate_release_gate("chulane", 6, 3, receipt=wrong_ctx)["release_status"] == "STOP"
    )


def test_production_import_succeeds_only_for_exact_qualified_context_and_rejects_tamper(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "studio_data"
    src_dir = tmp_path / "inputs"
    src_dir.mkdir(parents=True)

    rows = [
        {
            "oracle_id": "11111111-1111-4111-8111-111111111111",
            "name": "Synthetic Ramp Card",
            "deck": "chulane",
            "players": 6,
            "bracket": 3,
            "status": "reviewed",
            "h": 90,
            "role": "ramp",
            "reason": "Synthetic ramp test.",
            "pool_status": "relevant_within_budget",
        },
        {
            "oracle_id": gate.CARPET_OF_FLOWERS_OID,
            "name": "Carpet of Flowers",
            "deck": "chulane",
            "players": 6,
            "bracket": 3,
            "status": "hold",
            "h": None,
            "role": "mana",
            "reason": "Opponent-specific Island count.",
            "pool_status": "relevant_owned",
        },
        {
            "oracle_id": "22222222-2222-4222-8222-222222222222",
            "name": "Synthetic Over-Budget Card",
            "deck": "chulane",
            "players": 6,
            "bracket": 3,
            "status": "reviewed",
            "h": 80,
            "role": "card_advantage",
            "reason": "Preserved even when hidden.",
            "pool_status": "over_budget_hidden",
        },
    ]
    dataset_bytes = ("\n".join(json.dumps(r) for r in rows) + "\n").encode("utf-8")
    dataset_path = src_dir / "chulane_6p_b3.jsonl"
    dataset_path.write_bytes(dataset_bytes)
    receipt_obj = _passing_receipt(
        deck="chulane", players=6, bracket=3, dataset_sha256=_sha256_bytes(dataset_bytes)
    )
    receipt_path = src_dir / "receipt.json"
    receipt_path.write_text(json.dumps(receipt_obj), encoding="utf-8")

    # Refuses writing inside synthetic repo root
    with pytest.raises(gate.ReleaseGateBlockedError):
        gate.production_import_dataset(
            tmp_path / "repo" / "inside",
            "chulane",
            6,
            3,
            dataset_path=dataset_path,
            receipt_path=receipt_path,
            repo_root=tmp_path / "repo",
        )

    res = gate.production_import_dataset(
        data_dir,
        "chulane",
        6,
        3,
        dataset_path=dataset_path,
        receipt_path=receipt_path,
        repo_root=tmp_path / "other_repo",
    )
    assert res["status"] == "IMPORTED"
    assert res["row_count"] == 3

    # Exact context unlocks S-F tiers; other 17 contexts stay blocked
    assert gate.evaluate_release_gate("chulane", 6, 3, data_folder=data_dir)[
        "live_sf_tiers_enabled"
    ]
    assert not gate.evaluate_release_gate("chulane", 7, 3, data_folder=data_dir)[
        "live_sf_tiers_enabled"
    ]
    assert not gate.evaluate_release_gate("tam", 6, 3, data_folder=data_dir)[
        "live_sf_tiers_enabled"
    ]

    loaded = gate.load_qualified_ratings(data_dir, "chulane", 6, 3)
    assert loaded is not None
    assert loaded["11111111-1111-4111-8111-111111111111"]["tier"] == "S"
    assert loaded["22222222-2222-4222-8222-222222222222"]["tier"] == "A"
    assert loaded[gate.CARPET_OF_FLOWERS_OID]["status"] == "hold"
    assert loaded[gate.CARPET_OF_FLOWERS_OID]["h"] is None
    assert loaded[gate.CARPET_OF_FLOWERS_OID]["tier"] is None
    assert gate.load_qualified_ratings(data_dir, "chulane", 6, 4) is None

    # Tampering stored JSONL fails closed on read
    stored_jsonl = data_dir / "qualified_ratings" / "chulane_6p_b3.jsonl"
    stored_jsonl.write_text(stored_jsonl.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert gate.load_qualified_ratings(data_dir, "chulane", 6, 3) is None


def test_production_import_rejects_mixed_formula_and_fabricated_carpet_h(tmp_path: Path) -> None:
    data_dir = tmp_path / "studio_data"
    src_dir = tmp_path / "inputs"
    src_dir.mkdir(parents=True)

    mixed_row = {
        "oracle_id": "11111111-1111-4111-8111-111111111111",
        "name": "Mixed Card",
        "status": "reviewed",
        "h": 75,
        "usage_weight": 0.25,
    }
    mixed_bytes = (json.dumps(mixed_row) + "\n").encode("utf-8")
    mixed_ds = src_dir / "mixed.jsonl"
    mixed_ds.write_bytes(mixed_bytes)
    mixed_rec = src_dir / "mixed_rec.json"
    mixed_rec.write_text(
        json.dumps(
            _passing_receipt(
                deck="tam", players=6, bracket=3, dataset_sha256=_sha256_bytes(mixed_bytes)
            )
        ),
        encoding="utf-8",
    )
    with pytest.raises(gate.ReleaseGateBlockedError, match="mixed-formula"):
        gate.production_import_dataset(
            data_dir,
            "tam",
            6,
            3,
            dataset_path=mixed_ds,
            receipt_path=mixed_rec,
            repo_root=tmp_path / "repo",
        )

    carpet_bad = {
        "oracle_id": gate.CARPET_OF_FLOWERS_OID,
        "name": "Carpet of Flowers",
        "status": "reviewed",
        "h": 85,
    }
    carpet_bytes = (json.dumps(carpet_bad) + "\n").encode("utf-8")
    carpet_ds = src_dir / "carpet.jsonl"
    carpet_ds.write_bytes(carpet_bytes)
    carpet_rec = src_dir / "carpet_rec.json"
    carpet_rec.write_text(
        json.dumps(
            _passing_receipt(
                deck="chulane", players=6, bracket=3, dataset_sha256=_sha256_bytes(carpet_bytes)
            )
        ),
        encoding="utf-8",
    )
    with pytest.raises(gate.ReleaseGateBlockedError, match="Carpet of Flowers"):
        gate.production_import_dataset(
            data_dir,
            "chulane",
            6,
            3,
            dataset_path=carpet_ds,
            receipt_path=carpet_rec,
            repo_root=tmp_path / "repo",
        )
