"""Synthetic unit tests for #2108 blind Qualification Kit and fail-closed adjudication."""

from __future__ import annotations

import gzip
import json
from pathlib import Path
from typing import Any

import pytest
from scripts.analysis import qualification_kit_2108 as qk
from scripts.analysis import qualification_readiness_2108 as qr

from commander_lab.studio import card_assessments, rating_release_gate


def _write_jsonl_gz(path: Path, rows: list[dict[str, Any]]) -> None:
    payload = "\n".join(json.dumps(r) for r in rows) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(payload.encode("utf-8")))


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def _build_synthetic_kit(tmp_path: Path) -> Path:
    snap_tam_controls = card_assessments.land_controls("tam")
    first_ctrl_oid = next(iter(snap_tam_controls))

    oracle_rows: list[dict[str, Any]] = []
    ch_rel: list[dict[str, Any]] = []
    tm_rel: list[dict[str, Any]] = []

    # Add exposed controls / Carpet / snapshot entries to verify 0 overlap guarantee
    oracle_rows.append(
        {
            "oracle_id": qr.CARPET_OF_FLOWERS_OID,
            "name": "Carpet of Flowers",
            "layout": "normal",
            "type_line": "Enchantment",
            "oracle_text": "During your main phase...",
            "color_identity": ["G"],
            "legalities": {"commander": "legal"},
        }
    )
    ch_rel.append(
        {
            "oracle_id": qr.CARPET_OF_FLOWERS_OID,
            "name": "Carpet of Flowers",
            "type_line": "Enchantment",
            "layout": "normal",
            "color_identity": "G",
        }
    )
    oracle_rows.append(
        {
            "oracle_id": first_ctrl_oid,
            "name": snap_tam_controls[first_ctrl_oid]["name"],
            "layout": "normal",
            "type_line": "Land",
            "oracle_text": "Exposed C3/C4 control land.",
            "color_identity": ["B", "G"],
            "legalities": {"commander": "legal"},
        }
    )
    tm_rel.append(
        {
            "oracle_id": first_ctrl_oid,
            "name": snap_tam_controls[first_ctrl_oid]["name"],
            "type_line": "Land",
            "layout": "normal",
            "color_identity": "BG",
        }
    )

    strata_templates = (
        ("simple", "Creature — Elf", "Flying", "1111"),
        (
            "secondary",
            "Instant",
            "Whenever an opponent casts a spell, choose one — counter or draw cards and proliferate twice across all tables in multiplayer Commander.",
            "2222",
        ),
        (
            "resource",
            "Artifact",
            "{T}: Add {G} or {U}. Search your library for a land or Forest.",
            "3333",
        ),
    )

    # 10 per stratum x 3 strata = 30 unexposed Chulane nonlands; 30 disjoint TAM nonlands
    for deck, rel_out, head_base in (("chulane", ch_rel, 1000), ("tam", tm_rel, 2000)):
        for s_idx, (s_name, tline, text, s_hex) in enumerate(strata_templates):
            for idx in range(10):
                oid = f"{head_base + s_idx * 100 + idx:08x}-{s_hex}-4000-8000-000000000000"
                name = f"Synthetic {deck.upper()} {s_name} {idx}"
                ci = ["G", "U"] if deck == "chulane" else ["B", "R"]
                oracle_rows.append(
                    {
                        "oracle_id": oid,
                        "name": name,
                        "layout": "normal",
                        "mana_cost": "{2}",
                        "type_line": tline,
                        "oracle_text": text,
                        "color_identity": ci,
                        "legalities": {"commander": "legal"},
                    }
                )
                rel_out.append(
                    {
                        "oracle_id": oid,
                        "name": name,
                        "type_line": tline,
                        "layout": "normal",
                        "color_identity": "".join(ci),
                    }
                )

    # 15 unexposed real synthetic TAM nonbasic holdout lands
    for idx in range(15):
        oid = f"999900{idx:02d}-0000-4000-8000-000000000000"
        name = f"Synthetic Unexposed Nonbasic Holdout {idx:02d}"
        oracle_rows.append(
            {
                "oracle_id": oid,
                "name": name,
                "layout": "normal",
                "type_line": "Land",
                "oracle_text": "{T}: Add {C}. {T}, Sacrifice: Draw a card.",
                "color_identity": [],
                "legalities": {"commander": "legal"},
            }
        )
        tm_rel.append(
            {
                "oracle_id": oid,
                "name": name,
                "type_line": "Land",
                "layout": "normal",
                "color_identity": "",
            }
        )

    oracle_path = tmp_path / "oracle.jsonl.gz"
    ch_path = tmp_path / "ch_rel.jsonl"
    tm_path = tmp_path / "tm_rel.jsonl"
    _write_jsonl_gz(oracle_path, oracle_rows)
    _write_jsonl(ch_path, ch_rel)
    _write_jsonl(tm_path, tm_rel)

    kit_dir = tmp_path / "kit"
    summary = qk.build_kit(
        chulane_relevant_jsonl=ch_path,
        tam_relevant_jsonl=tm_path,
        oracle_path=oracle_path,
        out_dir=kit_dir,
        comparison_studio_dir=None,
    )
    assert summary["overlap_with_exposed"] == 0
    assert summary["track1_nonland_count"] == 48
    assert summary["track1_chulane_count"] == 24
    assert summary["track1_tam_count"] == 24
    assert summary["track2_l2_count"] == 12
    assert summary["track2_l4_count"] == 24
    assert summary["track2_holdout_count"] == 15
    assert summary["bracket_scoring_removed"] is True
    return kit_dir


def _neutral_scaling() -> dict[str, Any]:
    return {
        "direction": "neutral",
        "mechanism": "none",
        "deltas": {"4": 0, "5": 0, "6": 0, "7": 0, "8": 0},
        "note": "Constant single-seat baseline across 4-8 players.",
    }


def _scaling_for_direction(direction: str | None) -> dict[str, Any]:
    if direction == "positive":
        return {
            "direction": "positive",
            "mechanism": "direct",
            "deltas": {"4": -5, "5": -5, "6": 0, "7": 5, "8": 5},
            "note": "Scales positively with extra opponents across 6-8 players.",
        }
    if direction == "negative":
        return {
            "direction": "negative",
            "mechanism": "indirect",
            "deltas": {"4": 5, "5": 0, "6": 0, "7": -5, "8": -5},
            "note": "Looses value in larger 6-8 player pods.",
        }
    return _neutral_scaling()


def _write_blind_responses(
    packet_path: Path,
    out_path: Path,
    *,
    h_map: dict[str, int] | None = None,
    default_h: int = 60,
    scaling_override: dict[str, Any] | None = None,
    scaling_map: dict[str, dict[str, Any]] | None = None,
    extra_fields: dict[str, Any] | None = None,
) -> None:
    lines: list[str] = []
    for row in qk._iter_jsonl_strict(packet_path):
        alias = str(row["alias_id"])
        h_val = h_map.get(alias, default_h) if h_map else default_h
        scaling = (
            scaling_map[alias]
            if scaling_map is not None and alias in scaling_map
            else (scaling_override or _neutral_scaling())
        )
        resp: dict[str, Any] = {
            "alias_id": alias,
            "h_base": h_val,
            "status": "ok",
            "semantics_ok": True,
            "player_scaling": scaling,
            "role": "utility",
            "reason": "Evaluated strictly from rules text at 6P anchor.",
            "limit": "Mana cost and timing condition.",
        }
        if extra_fields:
            resp.update(extra_fields)
        lines.append(json.dumps(resp))
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_build_kit_blind_hygiene_disjointness_and_prompts(tmp_path: Path) -> None:
    kit_dir = _build_synthetic_kit(tmp_path)
    sealed = qk._verify_kit_manifest(kit_dir)
    assert len(sealed["records"]) == 48 + 12 + 24 + 15

    # Verify zero oracle_id / H / price / bracket leakage inside blind packets
    t1_a = list(qk._iter_jsonl_strict(kit_dir / "rater_a_nonland_packet.jsonl"))
    t1_b = list(qk._iter_jsonl_strict(kit_dir / "rater_b_nonland_packet.jsonl"))
    assert len(t1_a) == 48 and len(t1_b) == 48
    assert {r["alias_id"] for r in t1_a}.isdisjoint({r["alias_id"] for r in t1_b})
    for row in t1_a + t1_b:
        assert "oracle_id" not in row
        assert "h_working" not in row
        assert "price_cents" not in row
        assert "bracket" not in row
        assert row["name"] != "Carpet of Flowers"

    # Prompt and runbook hygiene check
    for fname in (
        "ANLEITUNG_EXTERNE_SITZUNGEN_20261217.md",
        "PROMPTS_RATER_A.md",
        "PROMPTS_EXTERN_RATER_B.md",
    ):
        text = (kit_dir / fname).read_text(encoding="utf-8")
        qr._assert_public_summary_clean(text)


def test_adjudicate_l3_and_full_pass_plus_fail_closed_controls(tmp_path: Path) -> None:
    kit_dir = _build_synthetic_kit(tmp_path)
    sealed = qk._verify_kit_manifest(kit_dir)

    resp_dir = tmp_path / "responses"
    resp_dir.mkdir(parents=True)

    att_path = resp_dir / "custodian_attestation.json"
    att_payload: dict[str, Any] = {
        "custodian_verified": True,
        "isolation_verified": True,
        "c3_c4_counted_as_fresh": False,
        "option_a_followup_status": "PASS",
        "family_a_id": "model-family-alpha",
        "family_b_id": "model-family-beta",
        "checks": dict.fromkeys(
            ["plan_merged", "sources", "exclusions", "isolation", "custody", "semantics"], True
        ),
    }
    att_path.write_text(json.dumps(att_payload), encoding="utf-8")

    a_nl = resp_dir / "a_nl.jsonl"
    b_nl = resp_dir / "b_nl.jsonl"
    _write_blind_responses(kit_dir / "rater_a_nonland_packet.jsonl", a_nl, default_h=60)
    _write_blind_responses(kit_dir / "rater_b_nonland_packet.jsonl", b_nl, default_h=65)

    # 1. Option L3 nonland-only pass emits valid L3 receipt with land_lane held
    l3_receipt_path = resp_dir / "receipt_l3.json"
    l3_receipt = qk.adjudicate(
        kit_dir=kit_dir,
        rater_a_responses=a_nl,
        rater_b_responses=b_nl,
        custodian_attestation=att_path,
        out_receipt=l3_receipt_path,
        deck="chulane",
        owner_l3_decision_ref="2026-12-17 L3",
    )
    assert l3_receipt["qualification_scope"] == rating_release_gate.SCOPE_NONLAND_L3
    gate_l3 = rating_release_gate.evaluate_release_gate("chulane", 6, receipt=l3_receipt)
    assert gate_l3["nonland_sf_tiers_enabled"] is True
    assert gate_l3["land_sf_tiers_enabled"] is False
    assert gate_l3["release_status"] == "RELEASED_NONLAND_L3_LAND_HOLD"

    # 2. Full Track 1 + Track 2 (L2 12/12 + L4 2x12 + Holdout 15) emits SCOPE_FULL receipt
    l2_h_by_alias_a = {
        rec["alias_a"]: (rec["min_h"] // 5) * 5
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_h_by_alias_b = {
        rec["alias_b"]: (rec["min_h"] // 5) * 5
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_scaling_by_alias_a = {
        rec["alias_a"]: _scaling_for_direction(rec.get("expected_direction"))
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_scaling_by_alias_b = {
        rec["alias_b"]: _scaling_for_direction(rec.get("expected_direction"))
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_a = resp_dir / "l2_a.jsonl"
    l2_b = resp_dir / "l2_b.jsonl"
    l4_a = resp_dir / "l4_a.jsonl"
    l4_b = resp_dir / "l4_b.jsonl"
    ho_a = resp_dir / "ho_a.jsonl"
    ho_b = resp_dir / "ho_b.jsonl"
    _write_blind_responses(
        kit_dir / "rater_a_land_l2_packet.jsonl",
        l2_a,
        h_map=l2_h_by_alias_a,
        scaling_map=l2_scaling_by_alias_a,
    )
    _write_blind_responses(
        kit_dir / "rater_b_land_l2_packet.jsonl",
        l2_b,
        h_map=l2_h_by_alias_b,
        scaling_map=l2_scaling_by_alias_b,
    )
    _write_blind_responses(kit_dir / "rater_a_land_l4_packet.jsonl", l4_a, default_h=55)
    _write_blind_responses(kit_dir / "rater_b_land_l4_packet.jsonl", l4_b, default_h=60)
    _write_blind_responses(kit_dir / "rater_a_land_holdout_packet.jsonl", ho_a, default_h=45)
    _write_blind_responses(kit_dir / "rater_b_land_holdout_packet.jsonl", ho_b, default_h=50)

    full_receipt_path = resp_dir / "receipt_full.json"
    full_dataset_path = resp_dir / "verified_tam.jsonl"
    full_receipt = qk.adjudicate(
        kit_dir=kit_dir,
        rater_a_responses=a_nl,
        rater_b_responses=b_nl,
        l2_a_responses=l2_a,
        l2_b_responses=l2_b,
        l4_a_responses=l4_a,
        l4_b_responses=l4_b,
        holdout_a_responses=ho_a,
        holdout_b_responses=ho_b,
        custodian_attestation=att_path,
        out_receipt=full_receipt_path,
        out_dataset=full_dataset_path,
        deck="tam",
    )
    assert full_receipt["qualification_scope"] == rating_release_gate.SCOPE_FULL
    gate_full = rating_release_gate.evaluate_release_gate("tam", 6, receipt=full_receipt)
    assert gate_full["release_status"] == "PASS"
    assert gate_full["land_sf_tiers_enabled"] is True

    # Negative Control A: Same model family must fail closed
    same_fam_att = resp_dir / "same_fam.json"
    same_fam_att.write_text(json.dumps({**att_payload, "family_b_id": "MODEL-FAMILY-ALPHA"}))
    with pytest.raises(ValueError, match="distinct family_a_id"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=same_fam_att,
            out_receipt=l3_receipt_path,
        )

    # Negative Control B: Forbidden bracket field in response must fail closed
    bad_br_nl = resp_dir / "bad_br.jsonl"
    _write_blind_responses(
        kit_dir / "rater_a_nonland_packet.jsonl",
        bad_br_nl,
        default_h=60,
        extra_fields={"bracket": 3},
    )
    with pytest.raises(ValueError, match="forbidden bracket key"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=bad_br_nl,
            rater_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=l3_receipt_path,
        )

    # Negative Control C: Non-zero 6P anchor delta (double-weighting guard) must fail closed
    bad_anchor_nl = resp_dir / "bad_anchor.jsonl"
    _write_blind_responses(
        kit_dir / "rater_a_nonland_packet.jsonl",
        bad_anchor_nl,
        default_h=60,
        scaling_override={
            "direction": "positive",
            "mechanism": "direct",
            "deltas": {"4": -5, "5": 0, "6": 5, "7": 5, "8": 10},
            "note": "Invalid non-zero 6P anchor delta.",
        },
    )
    with pytest.raises(ValueError, match="deltas\\['6'\\] must be 0"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=bad_anchor_nl,
            rater_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=l3_receipt_path,
        )

    # Negative Control D: L2 failure (11/12) must fail closed (never downgrade)
    bad_l2_b = resp_dir / "bad_l2_b.jsonl"
    first_l2_b = next(iter(l2_h_by_alias_b))
    _write_blind_responses(
        kit_dir / "rater_b_land_l2_packet.jsonl",
        bad_l2_b,
        h_map={**l2_h_by_alias_b, first_l2_b: 0},
        scaling_map=l2_scaling_by_alias_b,
    )
    with pytest.raises(ValueError, match="Track 2 L2 gate requires 12/12"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=bad_l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=full_receipt_path,
            deck="tam",
        )

    # Negative Control E: L4 panel failure (9/12 on Panel 2) must fail closed
    p2_bad = {
        rec["alias_b"]: 95
        for rec in [
            r for r in sealed["records"] if r["track"] == "track2_l4" and r["panel_number"] == 2
        ][:3]
    }
    bad_l4_b = resp_dir / "bad_l4_b.jsonl"
    _write_blind_responses(
        kit_dir / "rater_b_land_l4_packet.jsonl", bad_l4_b, h_map=p2_bad, default_h=60
    )
    with pytest.raises(ValueError, match="Track 2 L4 gate requires >=10/12"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=bad_l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=full_receipt_path,
            deck="tam",
        )

    # Negative Control F: option_a_followup_status != PASS must fail closed
    bad_att_path = resp_dir / "bad_option_a_att.json"
    bad_att_path.write_text(
        json.dumps({**att_payload, "option_a_followup_status": "NOT_RUN"}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="option_a_followup_status must be 'PASS'"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=bad_att_path,
            out_receipt=l3_receipt_path,
        )

    # Negative Control G: Wrong L2 scaling direction on expected_direction card fails closed
    pos_l2 = next(
        rec
        for rec in sealed["records"]
        if rec["track"] == "track2_l2" and rec.get("expected_direction") == "positive"
    )
    bad_dir_l2_b = resp_dir / "bad_dir_l2_b.jsonl"
    _write_blind_responses(
        kit_dir / "rater_b_land_l2_packet.jsonl",
        bad_dir_l2_b,
        h_map=l2_h_by_alias_b,
        scaling_map={**l2_scaling_by_alias_b, pos_l2["alias_b"]: _neutral_scaling()},
    )
    with pytest.raises(ValueError, match="Track 2 L2 gate requires 12/12"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=bad_dir_l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=full_receipt_path,
            deck="tam",
        )

    # Negative Control H: Tampered blind packet in kit dir must fail closed
    nl_path = kit_dir / "rater_a_nonland_packet.jsonl"
    nl_orig = nl_path.read_text(encoding="utf-8")
    nl_path.write_text(nl_orig + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="sha256 mismatch"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=l3_receipt_path,
        )
    nl_path.write_text(nl_orig, encoding="utf-8")

    # Negative Control I: Packet stripped from MANIFEST.sha256 must fail closed
    sums_path = kit_dir / "MANIFEST.sha256"
    sums_stripped = (
        "\n".join(
            line
            for line in sums_path.read_text(encoding="utf-8").splitlines()
            if "rater_a_nonland_packet.jsonl" not in line
        )
        + "\n"
    )
    sums_path.write_text(sums_stripped, encoding="utf-8")
    with pytest.raises(ValueError, match=r"packet missing from MANIFEST\.sha256"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=l3_receipt_path,
        )
