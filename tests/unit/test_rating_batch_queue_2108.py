"""Synthetic unit tests for simplified 2-commander 4-8P batch queue and fail-closed gates."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from scripts.analysis import rating_batch_queue_2108 as rbq

from commander_lab.studio import card_assessments, rating_release_gate


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(r) for r in rows) + ("\n" if rows else "")
    path.write_text(text, encoding="utf-8")


def _build_synthetic_pool(pool_dir: Path) -> str:
    controls = card_assessments.land_controls("tam")
    blooming_oid = next(oid for oid, row in controls.items() if row["name"] == "Blooming Marsh")

    ch_rel = [
        {
            "oracle_id": "00000000-0000-4000-8000-000000000001",
            "name": "Reviewed Ramp",
            "type_line": "Sorcery",
            "layout": "normal",
            "color_identity": "G",
            "rating_status": "reviewed",
            "h_working": 85,
            "ownership_status": "besitz",
            "price_cents": 120,
        },
        {
            "oracle_id": "00000000-0000-4000-8000-000000000002",
            "name": "Single Counter",
            "type_line": "Instant",
            "layout": "normal",
            "color_identity": "U",
            "rating_status": "single",
            "h_working": 70,
            "ownership_status": "nicht_besitz",
            "price_cents": 80,
        },
        {
            "oracle_id": "00000000-0000-4000-8000-000000000003",
            "name": "Unrated Creature A",
            "type_line": "Creature — Elf",
            "layout": "normal",
            "color_identity": "G",
            "rating_status": "unrated",
            "h_working": None,
            "ownership_status": "nicht_besitz",
            "price_cents": 300,
        },
        {
            "oracle_id": "00000000-0000-4000-8000-000000000004",
            "name": "Unrated Dual Land",
            "type_line": "Land — Forest Island",
            "layout": "normal",
            "color_identity": "GU",
            "rating_status": "unrated",
            "h_working": None,
            "ownership_status": "nicht_besitz",
            "price_cents": 190,
        },
        {
            "oracle_id": "2ffc6372-f63b-4f32-8dd0-2d7938aeb412",
            "name": "Carpet of Flowers",
            "type_line": "Enchantment",
            "layout": "normal",
            "color_identity": "G",
            "rating_status": "hold",
            "h_working": None,
            "ownership_status": "nicht_besitz",
            "price_cents": 150,
        },
    ]
    ch_over = [
        {
            "oracle_id": "00000000-0000-4000-8000-000000000009",
            "name": "Expensive Staple",
            "rating_status": "reviewed",
            "rating_source": "comparison_rc2",
            "finder_status": "im_build_finder",
        }
    ]
    ch_prob = [
        {
            "problem_type": "preis_unbekannt",
            "oracle_id": "bb8c2c0f-fc63-40c6-98c6-691e42b3b8c9",
            "name": "Disruptor Pistol",
            "has_rating": False,
        }
    ]

    tm_rel = [
        {
            "oracle_id": blooming_oid,
            "name": "Blooming Marsh",
            "type_line": "Land",
            "layout": "normal",
            "color_identity": "BG",
            "rating_status": "unrated",
            "h_working": None,
            "ownership_status": "nicht_besitz",
            "price_cents": 250,
        },
        {
            "oracle_id": "6f8cc374-e76c-4bfa-bf20-28dea0bfefbe",
            "name": "Cinder Marsh",
            "type_line": "Land",
            "layout": "normal",
            "color_identity": "BR",
            "rating_status": "unrated",
            "h_working": None,
            "ownership_status": "nicht_besitz",
            "price_cents": 150,
        },
        {
            "oracle_id": "00000000-0000-4000-8000-000000000011",
            "name": "TAM Unrated Walker",
            "type_line": "Legendary Planeswalker — Teferi",
            "layout": "normal",
            "color_identity": "WU",
            "rating_status": "unrated",
            "h_working": None,
            "ownership_status": "nicht_besitz",
            "price_cents": 900,
        },
        {
            "oracle_id": "00000000-0000-4000-8000-000000000012",
            "name": "TAM Single Spell",
            "type_line": "Sorcery",
            "layout": "normal",
            "color_identity": "BR",
            "rating_status": "single",
            "h_working": 65,
            "ownership_status": "nicht_besitz",
            "price_cents": 200,
        },
    ]
    tm_over = [
        {
            "oracle_id": "00000000-0000-4000-8000-000000000019",
            "name": "Expensive Land",
            "rating_status": "single",
            "rating_source": "comparison_rc2",
            "finder_status": "im_discovery_fokus (lands)",
        }
    ]
    tm_prob = [
        {
            "problem_type": "preis_unbekannt",
            "oracle_id": "286213a8-ae53-4f97-9f81-e13bed462d0a",
            "name": "Gin'tak Charge",
            "has_rating": False,
        }
    ]

    _write_jsonl(pool_dir / "relevante_karten_chulane.jsonl", ch_rel)
    _write_jsonl(pool_dir / "bewertete_karten_ausserhalb_budget_chulane.jsonl", ch_over)
    _write_jsonl(pool_dir / "datenprobleme_und_ungeklaerte_preise_chulane.jsonl", ch_prob)
    _write_jsonl(pool_dir / "relevante_karten_tam.jsonl", tm_rel)
    _write_jsonl(pool_dir / "bewertete_karten_ausserhalb_budget_tam.jsonl", tm_over)
    _write_jsonl(pool_dir / "datenprobleme_und_ungeklaerte_preise_tam.jsonl", tm_prob)
    return blooming_oid


def test_build_verify_quarantine_blindness_and_two_commander_conservation(tmp_path: Path) -> None:
    pool_dir = tmp_path / "pool"
    cal_dir = tmp_path / "cal"
    cal_dir.mkdir(parents=True)
    (cal_dir / "c1_c4.json").write_text(
        json.dumps({"panels": {"C1": {"roster_names_sorted": ["Cinder Marsh"]}}}),
        encoding="utf-8",
    )
    blooming_oid = _build_synthetic_pool(pool_dir)

    queue_dir = tmp_path / "queue"
    manifest = rbq.build_queue(
        pool_dir=pool_dir, out_dir=queue_dir, batch_size=2, calibration_dir=cal_dir
    )
    assert manifest["schema_version"] == rbq.SCHEMA_VERSION
    assert manifest["bracket_scoring_removed"] is True
    assert manifest["anchor_players"] == 6
    assert manifest["supported_players"] == [4, 5, 6, 7, 8]
    assert manifest["focus_players"] == [6, 7, 8]
    assert manifest["total_commanders"] == 2
    assert "contexts" not in manifest
    assert rbq._contains_bracket_key(manifest) is None

    verified = rbq.verify_queue(queue_dir)
    assert verified["verified"] is True
    assert verified["total_commanders"] == 2

    ch_meta = manifest["commanders"]["chulane"]
    assert ch_meta["relevant_total"] == 5
    assert ch_meta["preserved_reviewed"] == 1
    assert ch_meta["manual_hold"] == 1
    assert ch_meta["second_read_queued"] == 1
    assert ch_meta["first_read_queued"] == 2
    assert ch_meta["scaling_enrichment_queued"] == 1
    assert ch_meta["over_budget_preserved_count"] == 1

    tm_meta = manifest["commanders"]["tam"]
    assert tm_meta["relevant_total"] == 4
    assert tm_meta["qualification_quarantine_in_relevant"] == 2
    assert set(tm_meta["qualification_quarantine_ids"]) == {
        blooming_oid,
        "6f8cc374-e76c-4bfa-bf20-28dea0bfefbe",
    }
    assert tm_meta["first_read_queued"] == 1
    assert tm_meta["second_read_queued"] == 1

    # Check blind packet hygiene, zero brackets, and additive scaling_enrichment marker
    scaling_batches = [b for b in manifest["batches"] if b["phase"] == "scaling_enrichment"]
    assert len(scaling_batches) == 1
    assert scaling_batches[0]["additive_only_preserve_h_base"] is True
    for entry in manifest["batches"]:
        batch = json.loads((queue_dir / entry["path"]).read_text(encoding="utf-8"))
        assert "bracket" not in batch
        for item in batch["items"]:
            assert item["blind_redacted"] is True
            assert item["request_integrated_player_scaling"] is True
            assert item["anchor_players"] == 6
            assert item["supported_players"] == [4, 5, 6, 7, 8]
            assert "bracket" not in item
            assert "h_working" not in item
            assert "price_cents" not in item
            assert "ownership_status" not in item

    preserved = json.loads((queue_dir / "preserved_records_index.json").read_text(encoding="utf-8"))
    assert len(preserved["chulane"]["over_budget_preserved"]) == 1
    assert len(preserved["tam"]["over_budget_preserved"]) == 1


def test_fail_closed_dispatch_option_l3_and_tamper_detection(tmp_path: Path) -> None:
    pool_dir = tmp_path / "pool"
    _build_synthetic_pool(pool_dir)
    queue_dir = tmp_path / "queue"
    manifest = rbq.build_queue(
        pool_dir=pool_dir,
        out_dir=queue_dir,
        batch_size=10,
        calibration_dir=None,
    )

    nonland_batch = next(
        entry["batch_id"]
        for entry in manifest["batches"]
        if entry["lane"] == "nonland" and entry["phase"] == "first_read"
    )
    land_batch = next(
        entry["batch_id"] for entry in manifest["batches"] if entry["lane"] == "land_lane"
    )
    second_nonland_batch = next(
        entry["batch_id"]
        for entry in manifest["batches"]
        if entry["lane"] == "nonland" and entry["phase"] == "second_read"
    )

    # Missing clearance must raise QualificationBlockedError
    missing_clearance = tmp_path / "missing.json"
    with pytest.raises(rbq.QualificationBlockedError):
        rbq.dispatch_batch(queue_dir, nonland_batch, clearance_path=missing_clearance)

    # Incomplete clearance or forbidden bracket field must raise QualificationBlockedError
    bad_clearance = tmp_path / "bad_clearance.json"
    bad_clearance.write_text(
        json.dumps(
            {
                "first_read_2108": "PASS",
                "option_a_followup_2108": "PASS",
                "land_qualification": "NOT_RUN",
                "operative_isolation": "SINGLE_FAMILY_SHARED_VM",
                "custodian_verified": False,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(rbq.QualificationBlockedError):
        rbq.dispatch_batch(queue_dir, nonland_batch, clearance_path=bad_clearance)

    bracket_clearance = tmp_path / "bracket_clearance.json"
    bracket_clearance.write_text(
        json.dumps(
            {
                "first_read_2108": "PASS",
                "option_a_followup_2108": "PASS",
                "land_qualification": "PASS",
                "operative_isolation": "VERIFIED_TWO_FAMILIES",
                "custodian_verified": True,
                "bracket": 3,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(rbq.QualificationBlockedError, match="forbidden bracket key"):
        rbq.dispatch_batch(queue_dir, nonland_batch, clearance_path=bracket_clearance)

    # Option L3 clearance unlocks nonland_lane ONLY and keeps land_lane fail-closed
    l3_clearance = tmp_path / "l3_clearance.json"
    l3_bytes = json.dumps(
        {
            "first_read_2108": "PASS",
            "option_a_followup_2108": "PASS",
            "land_qualification": "HOLD",
            "qualification_scope": rating_release_gate.SCOPE_NONLAND_L3,
            "owner_l3_decision_ref": "2026-12-17 L3",
            "land_lane_hold": True,
            "operative_isolation": "VERIFIED_TWO_FAMILIES",
            "custodian_verified": True,
        }
    ).encode("utf-8")
    l3_clearance.write_bytes(l3_bytes)
    l3_sha = hashlib.sha256(l3_bytes).hexdigest()

    with pytest.raises(rbq.QualificationBlockedError, match="land_lane locked"):
        rbq.dispatch_batch(
            queue_dir,
            land_batch,
            clearance_path=l3_clearance,
            expected_clearance_sha256=l3_sha,
        )

    result_sha = hashlib.sha256(b"synthetic-result").hexdigest()
    # Recording before dispatch must fail
    with pytest.raises(ValueError, match="invalid status transition"):
        rbq.record_batch_completion(
            queue_dir,
            nonland_batch,
            clearance_path=l3_clearance,
            result_sha256=result_sha,
            expected_clearance_sha256=l3_sha,
        )

    dispatched = rbq.dispatch_batch(
        queue_dir,
        nonland_batch,
        clearance_path=l3_clearance,
        expected_clearance_sha256=l3_sha,
    )
    assert dispatched["status"] == "dispatched"

    # Dispatching a second time must fail
    with pytest.raises(ValueError, match="invalid status transition"):
        rbq.dispatch_batch(
            queue_dir,
            nonland_batch,
            clearance_path=l3_clearance,
            expected_clearance_sha256=l3_sha,
        )

    completed = rbq.record_batch_completion(
        queue_dir,
        nonland_batch,
        clearance_path=l3_clearance,
        result_sha256=result_sha,
        expected_clearance_sha256=l3_sha,
    )
    assert completed["status"] == "completed"
    assert rbq.verify_queue(queue_dir)["verified"] is True
    assert rbq.status_summary(queue_dir)["batch_status_counts"]["completed"] == 1

    # Full PASS receipt unlocks remaining nonland AND land_lane
    full_receipt = tmp_path / "full_receipt.json"
    full_bytes = json.dumps(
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
            "dataset_sha256": hashlib.sha256(b"dataset").hexdigest(),
            "manifest_sha256": hashlib.sha256(b"manifest").hexdigest(),
            "custodian_attestation_sha256": hashlib.sha256(b"custodian").hexdigest(),
            "family_a_attestation_sha256": hashlib.sha256(b"fam-a").hexdigest(),
            "family_b_attestation_sha256": hashlib.sha256(b"fam-b").hexdigest(),
            "gates": {
                gate_name: {"status": "PASS", "detail": "synthetic pass"}
                for gate_name in rating_release_gate.REQUIRED_GATES
            },
        }
    ).encode("utf-8")
    full_receipt.write_bytes(full_bytes)
    full_sha = hashlib.sha256(full_bytes).hexdigest()
    land_dispatched = rbq.dispatch_batch(
        queue_dir,
        land_batch,
        clearance_path=full_receipt,
        expected_clearance_sha256=full_sha,
    )
    assert land_dispatched["status"] == "dispatched"

    # Tampering MANIFEST.sha256 by stripping preserved_records_index.json must fail verify and dispatch
    sums_path = queue_dir / "MANIFEST.sha256"
    original_sums = sums_path.read_text(encoding="utf-8")
    stripped = "\n".join(
        line for line in original_sums.splitlines() if "preserved_records_index.json" not in line
    )
    sums_path.write_text(stripped + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing required sealed index"):
        rbq.verify_queue(queue_dir)
    with pytest.raises(ValueError, match="missing required sealed index"):
        rbq.dispatch_batch(
            queue_dir,
            second_nonland_batch,
            clearance_path=full_receipt,
            expected_clearance_sha256=full_sha,
        )
    sums_path.write_text(original_sums, encoding="utf-8")

    # Tampering a sealed batch breaks verification
    tamper_target = queue_dir / manifest["batches"][0]["path"]
    tamper_target.write_text('{"tampered": true}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="sha256 mismatch"):
        rbq.verify_queue(queue_dir)

    # Direct land_lane clearance bound to tam must reject chulane
    tam_only_clearance = tmp_path / "tam_land_clearance.json"
    tam_only_clearance.write_text(
        json.dumps(
            {
                "first_read_2108": "PASS",
                "option_a_followup_2108": "PASS",
                "land_qualification": "PASS",
                "land_evidence_commander": "tam",
                "operative_isolation": "VERIFIED_TWO_FAMILIES",
                "custodian_verified": True,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(rbq.QualificationBlockedError, match="bound to 'tam'"):
        rbq.verify_clearance(tam_only_clearance, required_lane="land_lane", commander="chulane")
    assert (
        rbq.verify_clearance(tam_only_clearance, required_lane="land_lane", commander="tam")[
            "land_evidence_commander"
        ]
        == "tam"
    )
