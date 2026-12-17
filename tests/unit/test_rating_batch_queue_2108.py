"""Synthetic unit tests for persistent 18-context rating batch queue and fail-closed gates."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from scripts.analysis import rating_batch_queue_2108 as rbq

from commander_lab.studio import card_assessments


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


def test_build_verify_quarantine_blindness_and_18_context_conservation(tmp_path: Path) -> None:
    pool_dir = tmp_path / "pool"
    queue_dir = tmp_path / "queue"
    cal_dir = tmp_path / "cal"
    cal_dir.mkdir()
    (cal_dir / "calibration_freeze_manifest.json").write_text(
        json.dumps({"panels": {"C2": {"roster_names_sorted": ["Cinder Marsh"]}}}),
        encoding="utf-8",
    )
    blooming_oid = _build_synthetic_pool(pool_dir)
    cinder_oid = "6f8cc374-e76c-4bfa-bf20-28dea0bfefbe"

    manifest = rbq.build_queue(
        pool_dir=pool_dir, out_dir=queue_dir, batch_size=2, calibration_dir=cal_dir
    )
    assert manifest["total_contexts"] == 18
    assert manifest["qualification_lock"]["unlocked"] is False
    assert blooming_oid in manifest["global_quarantine_ids"]
    assert cinder_oid in manifest["global_quarantine_ids"]

    ch_6_3 = manifest["contexts"]["chulane_6p_b3"]
    assert ch_6_3["relevant_total"] == 5
    assert ch_6_3["preserved_reviewed"] == 1
    assert ch_6_3["manual_hold"] == 1
    assert ch_6_3["second_read_queued"] == 1
    assert ch_6_3["first_read_queued"] == 2
    assert ch_6_3["first_read_nonland"] == 1
    assert ch_6_3["first_read_land_lane"] == 1
    assert ch_6_3["over_budget_preserved_count"] == 1
    assert ch_6_3["price_unknown_hold_count"] == 1

    # Other contexts start strictly unrated with no 6P/B3 H transfer
    ch_7_4 = manifest["contexts"]["chulane_7p_b4"]
    assert ch_7_4["prior_context_transfer_allowed"] is False
    assert ch_7_4["preserved_reviewed"] == 0
    assert ch_7_4["second_read_queued"] == 0
    assert ch_7_4["first_read_queued"] == 5

    tm_6_3 = manifest["contexts"]["tam_6p_b3"]
    assert tm_6_3["qualification_quarantine_in_relevant"] == 2
    assert tm_6_3["qualification_quarantine_ids"] == sorted([blooming_oid, cinder_oid])
    assert tm_6_3["second_read_queued"] == 1
    assert tm_6_3["first_read_queued"] == 1

    verified = rbq.verify_queue(queue_dir)
    assert verified["verified"] is True

    # Ensure no batch leaks h_working, price_cents, ownership_status, or quarantined IDs
    for entry in manifest["batches"]:
        payload = json.loads((queue_dir / entry["path"]).read_text(encoding="utf-8"))
        for item in payload["items"]:
            assert item["oracle_id"] not in {blooming_oid, cinder_oid}
            assert "h_working" not in item
            assert "price_cents" not in item
            assert "ownership_status" not in item


def test_fail_closed_dispatch_and_tamper_detection(tmp_path: Path) -> None:
    pool_dir = tmp_path / "pool"
    queue_dir = tmp_path / "queue"
    _build_synthetic_pool(pool_dir)
    manifest = rbq.build_queue(pool_dir=pool_dir, out_dir=queue_dir, batch_size=2)
    batch_id = manifest["batches"][0]["batch_id"]
    second_batch_id = manifest["batches"][1]["batch_id"]

    # Missing clearance fails closed (CLI exit 2 & raises QualificationBlockedError)
    missing_clearance = tmp_path / "missing_clearance.json"
    with pytest.raises(rbq.QualificationBlockedError):
        rbq.dispatch_batch(queue_dir, batch_id, clearance_path=missing_clearance)
    assert (
        rbq.main(
            [
                "dispatch",
                "--queue-dir",
                str(queue_dir),
                "--batch-id",
                batch_id,
                "--clearance",
                str(missing_clearance),
            ]
        )
        == 2
    )

    # Incomplete / single-family clearance fails closed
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
        rbq.dispatch_batch(queue_dir, batch_id, clearance_path=bad_clearance)

    # Complete test clearance enforces state transitions and preserves MANIFEST integrity
    good_clearance = tmp_path / "good_clearance.json"
    good_bytes = json.dumps(
        {
            "first_read_2108": "PASS",
            "option_a_followup_2108": "PASS",
            "land_qualification": "PASS",
            "operative_isolation": "VERIFIED_TWO_FAMILIES",
            "custodian_verified": True,
        }
    ).encode("utf-8")
    good_clearance.write_bytes(good_bytes)
    good_sha = hashlib.sha256(good_bytes).hexdigest()

    result_sha = hashlib.sha256(b"synthetic-result").hexdigest()
    # Recording before dispatch must fail
    with pytest.raises(ValueError, match="invalid status transition"):
        rbq.record_batch_completion(
            queue_dir,
            batch_id,
            clearance_path=good_clearance,
            result_sha256=result_sha,
            expected_clearance_sha256=good_sha,
        )

    dispatched = rbq.dispatch_batch(
        queue_dir,
        batch_id,
        clearance_path=good_clearance,
        expected_clearance_sha256=good_sha,
    )
    assert dispatched["status"] == "dispatched"

    # Dispatching a second time must fail
    with pytest.raises(ValueError, match="invalid status transition"):
        rbq.dispatch_batch(
            queue_dir,
            batch_id,
            clearance_path=good_clearance,
            expected_clearance_sha256=good_sha,
        )

    completed = rbq.record_batch_completion(
        queue_dir,
        batch_id,
        clearance_path=good_clearance,
        result_sha256=result_sha,
        expected_clearance_sha256=good_sha,
    )
    assert completed["status"] == "completed"
    assert rbq.verify_queue(queue_dir)["verified"] is True
    assert rbq.status_summary(queue_dir)["batch_status_counts"]["completed"] == 1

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
            second_batch_id,
            clearance_path=good_clearance,
            expected_clearance_sha256=good_sha,
        )
    sums_path.write_text(original_sums, encoding="utf-8")

    # Tampering a sealed batch breaks verification
    tamper_target = queue_dir / manifest["batches"][0]["path"]
    tamper_target.write_text('{"tampered": true}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="sha256 mismatch"):
        rbq.verify_queue(queue_dir)
