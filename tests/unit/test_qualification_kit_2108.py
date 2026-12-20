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


def _build_synthetic_inputs(
    base_dir: Path, *, include_holdout_lands: bool = True
) -> tuple[Path, Path, Path]:
    snap_tam_controls = card_assessments.land_controls("tam")
    first_ctrl_oid = next(iter(snap_tam_controls))

    oracle_rows: list[dict[str, Any]] = []
    ch_rel: list[dict[str, Any]] = []
    tm_rel: list[dict[str, Any]] = []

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
        ("simple", "Creature - Elf", "Flying", "1111"),
        (
            "secondary",
            "Instant",
            "Whenever an opponent casts a spell, choose one: counter or draw cards and proliferate twice across all tables in multiplayer Commander.",
            "2222",
        ),
        (
            "resource",
            "Artifact",
            "{T}: Add {G} or {U}. Search your library for a land or Forest.",
            "3333",
        ),
    )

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

    if include_holdout_lands:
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

    oracle_path = base_dir / "oracle.jsonl.gz"
    ch_path = base_dir / "ch_rel.jsonl"
    tm_path = base_dir / "tm_rel.jsonl"
    _write_jsonl_gz(oracle_path, oracle_rows)
    _write_jsonl(ch_path, ch_rel)
    _write_jsonl(tm_path, tm_rel)
    return oracle_path, ch_path, tm_path


def _build_synthetic_kit(tmp_path: Path) -> Path:
    oracle_path, ch_path, tm_path = _build_synthetic_inputs(tmp_path, include_holdout_lands=True)

    kit_dir = tmp_path / "kit"
    summary = qk.build_kit(
        chulane_relevant_jsonl=ch_path,
        tam_relevant_jsonl=tm_path,
        oracle_path=oracle_path,
        out_dir=kit_dir,
        comparison_studio_dir=None,
    )
    assert summary["overlap_with_exposed"] == 0
    assert summary["kit_scope"] == rating_release_gate.SCOPE_FULL
    assert summary["track2_included"] is True
    assert summary["track2_commander"] == "tam"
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


def _write_balanced_nonland_pair(
    kit_dir: Path,
    a_out: Path,
    b_out: Path,
    *,
    b_overrides: dict[str, int] | None = None,
) -> None:
    """Write directionally balanced nonland pairs (<=4 higher per side per 12-card panel)."""
    sealed = qk._verify_kit_manifest(kit_dir)
    a_map: dict[str, int] = {}
    b_map: dict[str, int] = {}
    idx_by_panel: dict[str, int] = {}
    for rec in sealed["records"]:
        if rec["track"] != "track1_nonland":
            continue
        pkey = f"{rec['commander']}_p{rec['panel_number']}"
        idx = idx_by_panel.get(pkey, 0)
        idx_by_panel[pkey] = idx + 1
        mod = idx % 3
        if mod == 0:
            a_val, b_val = 60, 65
        elif mod == 1:
            a_val, b_val = 65, 60
        else:
            a_val, b_val = 60, 60
        a_map[rec["alias_a"]] = a_val
        b_map[rec["alias_b"]] = b_val
    if b_overrides:
        b_map.update(b_overrides)
    _write_blind_responses(kit_dir / "rater_a_nonland_packet.jsonl", a_out, h_map=a_map)
    _write_blind_responses(kit_dir / "rater_b_nonland_packet.jsonl", b_out, h_map=b_map)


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

    # Only the two materially revised L4 cases rotate their aliases.
    revised = {"SYN-L4-08-R2", "SYN-L4-22-R2"}
    l4_records = [r for r in sealed["records"] if r["track"] == "track2_l4"]
    assert {r["synthetic_id"] for r in l4_records if r["synthetic_id"].endswith("-R2")} == revised
    for prefix, family, suffix in (("ra-l4", "A", "a"), ("rb-l4", "B", "b")):
        packet = kit_dir / f"rater_{suffix}_land_l4_packet.jsonl"
        l4_rows = {r["alias_id"]: r for r in qk._iter_jsonl_strict(packet)}
        for rec in l4_records:
            sid = rec["synthetic_id"]
            alias = rec[f"alias_{suffix}"]
            former = qk._make_alias(prefix, family, sid.removesuffix("-R2"), sealed["seed"])
            assert (alias != former) == (sid in revised)
            if sid in revised:
                assert former not in l4_rows
        by_name = {r["name"]: r["oracle_text"] for r in l4_rows.values()}
        assert "you have begun your third turn" in by_name["Amber Silt Terraces"]
        assert (
            "an opponent attacks one or more of your opponents with two or more creatures"
            in by_name["Tablewatch Citadel"]
        )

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
        "prior_exposure_exclusions_verified": True,
        "holdout_eligibility_verified": True,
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
    _write_balanced_nonland_pair(kit_dir, a_nl, b_nl)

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
    assert l3_receipt["land_evidence_commander"] is None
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
    assert full_receipt["land_evidence_commander"] == "tam"
    assert full_receipt["track2_land_summary"]["commander"] == "tam"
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


def _valid_attestation_payload() -> dict[str, Any]:
    return {
        "custodian_verified": True,
        "isolation_verified": True,
        "prior_exposure_exclusions_verified": True,
        "holdout_eligibility_verified": True,
        "c3_c4_counted_as_fresh": False,
        "option_a_followup_status": "PASS",
        "family_a_id": "model-family-alpha",
        "family_b_id": "model-family-beta",
        "checks": dict.fromkeys(
            ["plan_merged", "sources", "exclusions", "isolation", "custody", "semantics"], True
        ),
    }


def _copy_and_reseal_kit(src_kit: Path, dst_kit: Path, mutate_sealed: Any) -> Path:
    dst_kit.mkdir(parents=True, exist_ok=True)
    for item in src_kit.iterdir():
        if item.is_file() and item.name != "MANIFEST.sha256":
            (dst_kit / item.name).write_bytes(item.read_bytes())
    sealed_path = dst_kit / "custodian_sealed_manifest.json"
    sealed = json.loads(sealed_path.read_text(encoding="utf-8"))
    mutate_sealed(sealed)
    sealed_path.write_text(json.dumps(sealed, indent=2) + "\n", encoding="utf-8")
    manifest_lines = [
        f"{qk._sha256_file(path)}  {path.name}"
        for path in sorted(dst_kit.iterdir())
        if path.is_file() and path.name != "MANIFEST.sha256"
    ]
    (dst_kit / "MANIFEST.sha256").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    return dst_kit


def test_build_kit_nonland_only_l3_without_holdout_lands_and_rejects_lowering(
    tmp_path: Path,
) -> None:
    oracle_path, ch_path, tm_path = _build_synthetic_inputs(tmp_path, include_holdout_lands=False)

    # Full scope cannot build when 0 unexposed holdout lands exist, and cannot lower min_holdout_lands
    with pytest.raises(ValueError, match="insufficient unexposed TAM nonbasic holdout lands"):
        qk.build_kit(
            chulane_relevant_jsonl=ch_path,
            tam_relevant_jsonl=tm_path,
            oracle_path=oracle_path,
            out_dir=tmp_path / "full_fail",
            comparison_studio_dir=None,
            kit_scope=rating_release_gate.SCOPE_FULL,
        )
    with pytest.raises(ValueError, match="cannot lower threshold"):
        qk.build_kit(
            chulane_relevant_jsonl=ch_path,
            tam_relevant_jsonl=tm_path,
            oracle_path=oracle_path,
            out_dir=tmp_path / "lower_fail",
            comparison_studio_dir=None,
            kit_scope=rating_release_gate.SCOPE_FULL,
            min_holdout_lands=10,
        )

    # Standalone Option L3 kit succeeds even with 0 holdout lands in catalog
    l3_kit = tmp_path / "l3_only_kit"
    summary = qk.build_kit(
        chulane_relevant_jsonl=ch_path,
        tam_relevant_jsonl=tm_path,
        oracle_path=oracle_path,
        out_dir=l3_kit,
        comparison_studio_dir=None,
        kit_scope=rating_release_gate.SCOPE_NONLAND_L3,
    )
    assert summary["kit_scope"] == rating_release_gate.SCOPE_NONLAND_L3
    assert summary["track2_included"] is False
    assert summary["track2_commander"] is None
    assert summary["track2_l2_count"] == 0
    assert summary["track2_l4_count"] == 0
    assert summary["track2_holdout_count"] == 0
    assert not (l3_kit / "rater_a_land_holdout_packet.jsonl").exists()
    assert not (l3_kit / "rater_b_land_l2_packet.jsonl").exists()
    qk._verify_kit_manifest(l3_kit)
    for fname in (
        "ANLEITUNG_EXTERNE_SITZUNGEN_20261217.md",
        "PROMPTS_RATER_A.md",
        "PROMPTS_EXTERN_RATER_B.md",
    ):
        qr._assert_public_summary_clean((l3_kit / fname).read_text(encoding="utf-8"))

    resp_dir = tmp_path / "l3_resp"
    resp_dir.mkdir(parents=True)
    att_path = resp_dir / "att.json"
    att_payload = _valid_attestation_payload()
    att_payload["holdout_eligibility_verified"] = False
    att_path.write_text(json.dumps(att_payload), encoding="utf-8")

    a_nl = resp_dir / "a_nl.jsonl"
    b_nl = resp_dir / "b_nl.jsonl"
    _write_balanced_nonland_pair(l3_kit, a_nl, b_nl)

    for deck_name in ("chulane", "tam"):
        rec = qk.adjudicate(
            kit_dir=l3_kit,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=resp_dir / f"receipt_{deck_name}.json",
            deck=deck_name,
            owner_l3_decision_ref="2026-12-17 L3",
        )
        assert rec["qualification_scope"] == rating_release_gate.SCOPE_NONLAND_L3
        assert rec["land_evidence_commander"] is None

    # Submitting Track 2 paths against a standalone L3-only kit fails closed
    with pytest.raises(ValueError, match="built for nonland_only_l3"):
        qk.adjudicate(
            kit_dir=l3_kit,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=a_nl,
            l2_b_responses=b_nl,
            l4_a_responses=a_nl,
            l4_b_responses=b_nl,
            holdout_a_responses=a_nl,
            holdout_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "bad_l3_t2.json",
            deck="tam",
        )


def test_adjudicate_rejects_incomplete_panels_and_enforces_l2_neutral_and_custodian_checks(
    tmp_path: Path,
) -> None:
    kit_dir = _build_synthetic_kit(tmp_path)
    sealed = qk._verify_kit_manifest(kit_dir)
    resp_dir = tmp_path / "resp"
    resp_dir.mkdir(parents=True)

    att_payload = _valid_attestation_payload()
    att_path = resp_dir / "att.json"
    att_path.write_text(json.dumps(att_payload), encoding="utf-8")

    a_nl = resp_dir / "a_nl.jsonl"
    b_nl = resp_dir / "b_nl.jsonl"
    _write_balanced_nonland_pair(kit_dir, a_nl, b_nl)

    l2_h_a = {
        rec["alias_a"]: (rec["min_h"] // 5) * 5
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_h_b = {
        rec["alias_b"]: (rec["min_h"] // 5) * 5
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_s_a = {
        rec["alias_a"]: _scaling_for_direction(rec.get("expected_direction"))
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_s_b = {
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
        kit_dir / "rater_a_land_l2_packet.jsonl", l2_a, h_map=l2_h_a, scaling_map=l2_s_a
    )
    _write_blind_responses(
        kit_dir / "rater_b_land_l2_packet.jsonl", l2_b, h_map=l2_h_b, scaling_map=l2_s_b
    )
    _write_blind_responses(kit_dir / "rater_a_land_l4_packet.jsonl", l4_a, default_h=55)
    _write_blind_responses(kit_dir / "rater_b_land_l4_packet.jsonl", l4_b, default_h=60)
    _write_blind_responses(kit_dir / "rater_a_land_holdout_packet.jsonl", ho_a, default_h=50)
    _write_blind_responses(kit_dir / "rater_b_land_holdout_packet.jsonl", ho_b, default_h=55)

    # 1. Pre-dispatch custodian checks: missing prior_exposure_exclusions_verified blocks L3 & Full
    no_excl_att = resp_dir / "no_excl_att.json"
    no_excl_att.write_text(
        json.dumps({**att_payload, "prior_exposure_exclusions_verified": False}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="prior_exposure_exclusions_verified=True"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=no_excl_att,
            out_receipt=resp_dir / "fail_excl.json",
            deck="chulane",
        )

    # Missing holdout_eligibility_verified blocks Track 2 Full while still allowing Option L3
    no_ho_att = resp_dir / "no_ho_att.json"
    no_ho_att.write_text(
        json.dumps({**att_payload, "holdout_eligibility_verified": False}),
        encoding="utf-8",
    )
    assert (
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=no_ho_att,
            out_receipt=resp_dir / "ok_l3_without_ho_att.json",
            deck="chulane",
        )["qualification_scope"]
        == rating_release_gate.SCOPE_NONLAND_L3
    )
    with pytest.raises(ValueError, match="holdout_eligibility_verified=True"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=no_ho_att,
            out_receipt=resp_dir / "fail_ho_att.json",
            deck="tam",
        )

    # 2. L2 enforces expected_direction == "neutral" as strictly as positive/negative
    neutral_l2 = next(
        rec
        for rec in sealed["records"]
        if rec["track"] == "track2_l2" and rec.get("expected_direction") == "neutral"
    )
    wrong_neutral_b = resp_dir / "wrong_neutral_l2_b.jsonl"
    _write_blind_responses(
        kit_dir / "rater_b_land_l2_packet.jsonl",
        wrong_neutral_b,
        h_map=l2_h_b,
        scaling_map={**l2_s_b, neutral_l2["alias_b"]: _scaling_for_direction("positive")},
    )
    with pytest.raises(ValueError, match="Track 2 L2 gate requires 12/12"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=wrong_neutral_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "fail_neutral_l2.json",
            deck="tam",
        )

    # 3. Undersized / incomplete panels must fail closed (never lower 13/15 or 10/12 thresholds)
    trunc_ho_kit = _copy_and_reseal_kit(
        kit_dir,
        tmp_path / "trunc_ho_kit",
        lambda s: s.__setitem__(
            "records",
            [r for r in s["records"] if r["track"] != "track2_holdout"]
            + [r for r in s["records"] if r["track"] == "track2_holdout"][:10],
        ),
    )
    with pytest.raises(ValueError, match="Track 2 Holdout panel incomplete"):
        qk.adjudicate(
            kit_dir=trunc_ho_kit,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "fail_trunc_ho.json",
            deck="tam",
        )

    # An intact but superseded L4 kit cannot qualify the revised scenarios.
    def restore_old_l4_id(sealed_kit: dict[str, Any]) -> None:
        for record in sealed_kit["records"]:
            if record.get("synthetic_id") == "SYN-L4-08-R2":
                record["synthetic_id"] = "SYN-L4-08"

    old_l4_kit = _copy_and_reseal_kit(kit_dir, tmp_path / "old_l4_kit", restore_old_l4_id)
    with pytest.raises(ValueError, match="L4 scenario revisions do not match"):
        qk.adjudicate(
            kit_dir=old_l4_kit,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "fail_old_l4.json",
            deck="tam",
        )
    assert not (resp_dir / "fail_old_l4.json").exists()

    # Valid checksums alone cannot qualify stale text relabelled with revised aliases.
    stale_path = tmp_path / "resealed_stale_l4"
    l4_filename = "rater_b_land_l4_packet.jsonl"

    def reseal_stale_l4_text(sealed_kit: dict[str, Any]) -> None:
        packet = stale_path / l4_filename
        rows = list(qk._iter_jsonl_strict(packet))
        for row in rows:
            if row["name"] == "Amber Silt Terraces":
                row["oracle_text"] = (
                    "This land enters tapped unless it is turn three or later.\n{T}: Add {R} or {G}."
                )
        _write_jsonl(packet, rows)
        sealed_kit["packet_hashes"][l4_filename] = qk._sha256_file(packet)

    stale_kit = _copy_and_reseal_kit(kit_dir, stale_path, reseal_stale_l4_text)
    stale_snapshot = qk._verify_kit_snapshot(stale_kit)
    stale_seal = stale_snapshot.sealed
    stale_l4 = [r for r in stale_seal["records"] if r["track"] == "track2_l4"]
    with pytest.raises(ValueError, match="L4 revision packet differs from canonical rules"):
        qk._verify_l4_revision(stale_seal, stale_l4, stale_snapshot.packets)

    # Replacing a revised alias by a deterministic pre-revision alias also stops.
    for record in stale_l4:
        if record["synthetic_id"] == "SYN-L4-08-R2":
            record["alias_b"] = qk._make_alias("rb-l4", "B", "SYN-L4-08", stale_seal["seed"])
    with pytest.raises(ValueError, match="L4 sealed aliases or scenario metadata do not match"):
        qk._verify_l4_revision(stale_seal, stale_l4, stale_snapshot.packets)

    # A genuine semantic HOLD still stops the entire corrected L4 kit.
    revised_alias = next(
        r["alias_b"] for r in sealed["records"] if r.get("synthetic_id") == "SYN-L4-08-R2"
    )
    hold_rows = list(qk._iter_jsonl_strict(l4_b))
    for row in hold_rows:
        if row["alias_id"] == revised_alias:
            row.update(status="hold", h_base=None, semantics_ok=False)
    hold_l4 = resp_dir / "l4_semantic_hold.jsonl"
    hold_out = resp_dir / "fail_l4_semantic_hold.json"
    _write_jsonl(hold_l4, hold_rows)
    with pytest.raises(ValueError, match="semantics_ok must be True in track2_l4_rater_b"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=hold_l4,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=hold_out,
            deck="tam",
        )
    assert not hold_out.exists()

    trunc_l4_kit = _copy_and_reseal_kit(
        kit_dir,
        tmp_path / "trunc_l4_kit",
        lambda s: s.__setitem__(
            "records",
            [
                r
                for r in s["records"]
                if not (r["track"] == "track2_l4" and r["synthetic_id"] == "SYN-L4-24")
            ],
        ),
    )
    with pytest.raises(ValueError, match="Track 2 L4 panel incomplete"):
        qk.adjudicate(
            kit_dir=trunc_l4_kit,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "fail_trunc_l4.json",
            deck="tam",
        )

    trunc_l2_kit = _copy_and_reseal_kit(
        kit_dir,
        tmp_path / "trunc_l2_kit",
        lambda s: s.__setitem__(
            "records",
            [
                r
                for r in s["records"]
                if not (r["track"] == "track2_l2" and r["scenario_id"] == "L2-12")
            ],
        ),
    )
    with pytest.raises(ValueError, match="Track 2 L2 panel incomplete"):
        qk.adjudicate(
            kit_dir=trunc_l2_kit,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            l2_a_responses=l2_a,
            l2_b_responses=l2_b,
            l4_a_responses=l4_a,
            l4_b_responses=l4_b,
            holdout_a_responses=ho_a,
            holdout_b_responses=ho_b,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "fail_trunc_l2.json",
            deck="tam",
        )

    first_tam_nl_oid = next(
        r["oracle_id"]
        for r in sealed["records"]
        if r["track"] == "track1_nonland" and r["commander"] == "tam"
    )
    trunc_t1_kit = _copy_and_reseal_kit(
        kit_dir,
        tmp_path / "trunc_t1_kit",
        lambda s: s.__setitem__(
            "records",
            [
                r
                for r in s["records"]
                if not (r["track"] == "track1_nonland" and r.get("oracle_id") == first_tam_nl_oid)
            ],
        ),
    )
    with pytest.raises(ValueError, match="Track 1 nonland panel incomplete"):
        qk.adjudicate(
            kit_dir=trunc_t1_kit,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "fail_trunc_t1.json",
            deck="tam",
        )


def test_adjudicate_binds_land_release_to_commander_and_keeps_disagreed_rows_unqualified(
    tmp_path: Path,
) -> None:
    kit_dir = _build_synthetic_kit(tmp_path)
    sealed = qk._verify_kit_manifest(kit_dir)
    resp_dir = tmp_path / "resp"
    resp_dir.mkdir(parents=True)

    att_path = resp_dir / "att.json"
    att_path.write_text(json.dumps(_valid_attestation_payload()), encoding="utf-8")

    disagree_nl = next(
        r for r in sealed["records"] if r["track"] == "track1_nonland" and r["commander"] == "tam"
    )
    disagree_ho = next(r for r in sealed["records"] if r["track"] == "track2_holdout")

    a_nl = resp_dir / "a_nl.jsonl"
    b_nl = resp_dir / "b_nl.jsonl"
    _write_blind_responses(kit_dir / "rater_a_nonland_packet.jsonl", a_nl, default_h=60)
    # 11/12 aligned in panel -> passes gate, but disagreed item has spread 15 -> stays hold
    _write_blind_responses(
        kit_dir / "rater_b_nonland_packet.jsonl",
        b_nl,
        h_map={disagree_nl["alias_b"]: 75},
        default_h=60,
    )

    l2_h_a = {
        rec["alias_a"]: (rec["min_h"] // 5) * 5
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_h_b = {
        rec["alias_b"]: (rec["min_h"] // 5) * 5
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_s_a = {
        rec["alias_a"]: _scaling_for_direction(rec.get("expected_direction"))
        for rec in sealed["records"]
        if rec["track"] == "track2_l2"
    }
    l2_s_b = {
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
        kit_dir / "rater_a_land_l2_packet.jsonl", l2_a, h_map=l2_h_a, scaling_map=l2_s_a
    )
    _write_blind_responses(
        kit_dir / "rater_b_land_l2_packet.jsonl", l2_b, h_map=l2_h_b, scaling_map=l2_s_b
    )
    _write_blind_responses(kit_dir / "rater_a_land_l4_packet.jsonl", l4_a, default_h=55)
    _write_blind_responses(kit_dir / "rater_b_land_l4_packet.jsonl", l4_b, default_h=60)
    _write_blind_responses(kit_dir / "rater_a_land_holdout_packet.jsonl", ho_a, default_h=50)
    # Disagree scaling direction on 1st holdout land while 14/15 pass H tolerance -> stays hold
    _write_blind_responses(
        kit_dir / "rater_b_land_holdout_packet.jsonl",
        ho_b,
        default_h=55,
        scaling_map={disagree_ho["alias_b"]: _scaling_for_direction("positive")},
    )

    # 1. TAM-only Track 2 land evidence CANNOT emit SCOPE_FULL for Chulane
    with pytest.raises(ValueError, match="Track 2 land evidence is bound to commander"):
        qk.adjudicate(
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
            out_receipt=resp_dir / "chulane_full_blocked.json",
            deck="chulane",
        )

    # 2. TAM full pass emits dataset where disagreed nonland & holdout land stay unqualified (hold)
    receipt_path = resp_dir / "tam_full_receipt.json"
    dataset_path = resp_dir / "tam_full_dataset.jsonl"
    receipt = qk.adjudicate(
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
        out_receipt=receipt_path,
        out_dataset=dataset_path,
        deck="tam",
    )
    assert receipt["qualification_scope"] == rating_release_gate.SCOPE_FULL
    assert receipt["land_evidence_commander"] == "tam"
    assert receipt["qualified_row_count"] == 23 + 14
    assert receipt["unqualified_hold_row_count"] == 2

    rows_by_oid = {row["oracle_id"]: row for row in qk._iter_jsonl_strict(dataset_path)}
    assert rows_by_oid[disagree_nl["oracle_id"]]["status"] == "hold"
    assert rows_by_oid[disagree_nl["oracle_id"]]["h_base"] is None
    assert rows_by_oid[disagree_ho["oracle_id"]]["status"] == "hold"
    assert rows_by_oid[disagree_ho["oracle_id"]]["h_base"] is None

    studio_data = tmp_path / "studio_store"
    rating_release_gate.production_import_dataset(
        studio_data,
        "tam",
        6,
        dataset_path=dataset_path,
        receipt_path=receipt_path,
        repo_root=tmp_path / "other_repo",
    )
    imported = rating_release_gate.load_qualified_ratings(studio_data, "tam", 6)
    assert imported is not None
    assert imported[disagree_nl["oracle_id"]]["tier"] is None
    assert imported[disagree_nl["oracle_id"]]["h"] is None
    assert imported[disagree_ho["oracle_id"]]["tier"] is None
    assert imported[disagree_ho["oracle_id"]]["h"] is None


def test_adjudicate_rejects_one_sided_systematic_bias_within_10(tmp_path: Path) -> None:
    kit_dir = _build_synthetic_kit(tmp_path)
    sealed = qk._verify_kit_manifest(kit_dir)
    resp_dir = tmp_path / "resp"
    resp_dir.mkdir(parents=True)

    att_path = resp_dir / "att.json"
    att_path.write_text(json.dumps(_valid_attestation_payload()), encoding="utf-8")

    # Spread is 5 <= 10 on all 48 cards, 0 severe, yet higher_b == 12 > 8 must fail closed.
    a_nl = resp_dir / "a_nl.jsonl"
    b_nl = resp_dir / "b_nl.jsonl"
    _write_blind_responses(kit_dir / "rater_a_nonland_packet.jsonl", a_nl, default_h=60)
    _write_blind_responses(kit_dir / "rater_b_nonland_packet.jsonl", b_nl, default_h=65)

    with pytest.raises(ValueError, match="failed anti-bias gate"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=a_nl,
            rater_b_responses=b_nl,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "biased_fail_b12.json",
            deck="chulane",
        )

    # Boundary: exact 8 higher_a (+ 4 ties) passes, whereas 9 higher_a (+ 3 ties) fails closed.
    ch_p1 = [
        r
        for r in sealed["records"]
        if r["track"] == "track1_nonland" and r["commander"] == "chulane" and r["panel_number"] == 1
    ]
    base_b_8 = resp_dir / "base_b_8.jsonl"
    base_a_8 = resp_dir / "base_a_8.jsonl"
    _write_balanced_nonland_pair(kit_dir, base_a_8, base_b_8)
    _write_blind_responses(
        kit_dir / "rater_b_nonland_packet.jsonl",
        base_b_8,
        h_map={
            **{
                r["alias_b"]: 60
                for r in sealed["records"]
                if r["track"] == "track1_nonland"
                and not (r["commander"] == "chulane" and r["panel_number"] == 1)
            },
            **{r["alias_b"]: 60 for r in ch_p1},
        },
    )
    a_overrides_8 = {
        **{r["alias_a"]: 60 for r in sealed["records"] if r["track"] == "track1_nonland"},
        **{r["alias_a"]: 65 for r in ch_p1[:8]},
    }
    _write_blind_responses(kit_dir / "rater_a_nonland_packet.jsonl", base_a_8, h_map=a_overrides_8)
    rec_8 = qk.adjudicate(
        kit_dir=kit_dir,
        rater_a_responses=base_a_8,
        rater_b_responses=base_b_8,
        custodian_attestation=att_path,
        out_receipt=resp_dir / "boundary_8_ok.json",
        deck="chulane",
    )
    assert rec_8["track1_panel_summary"]["chulane_p1"]["higher_a"] == 8

    base_a_9 = resp_dir / "base_a_9.jsonl"
    _write_blind_responses(
        kit_dir / "rater_a_nonland_packet.jsonl",
        base_a_9,
        h_map={**a_overrides_8, ch_p1[8]["alias_a"]: 65},
    )
    with pytest.raises(ValueError, match="failed anti-bias gate"):
        qk.adjudicate(
            kit_dir=kit_dir,
            rater_a_responses=base_a_9,
            rater_b_responses=base_b_8,
            custodian_attestation=att_path,
            out_receipt=resp_dir / "boundary_9_fail.json",
            deck="chulane",
        )


def test_build_kit_extra_exclude_ids_and_cli_flag(tmp_path: Path) -> None:
    oracle_path, ch_path, tm_path = _build_synthetic_inputs(tmp_path, include_holdout_lands=False)
    kit1 = tmp_path / "kit1"
    s1 = qk.build_kit(
        chulane_relevant_jsonl=ch_path,
        tam_relevant_jsonl=tm_path,
        oracle_path=oracle_path,
        out_dir=kit1,
        kit_scope=rating_release_gate.SCOPE_NONLAND_L3,
        seed="seed-a",
    )
    assert s1["extra_excluded_ids_count"] == 0
    picked_first = [
        r["oracle_id"]
        for r in qk._verify_kit_manifest(kit1)["records"]
        if r["track"] == "track1_nonland"
    ]
    # Exclude 3 IDs from each commander so >= 27 remain for each commander (synthetic pool has 30 each).
    to_exclude = [
        r["oracle_id"]
        for r in qk._verify_kit_manifest(kit1)["records"]
        if r["track"] == "track1_nonland" and r["commander"] == "chulane"
    ][:3] + [
        r["oracle_id"]
        for r in qk._verify_kit_manifest(kit1)["records"]
        if r["track"] == "track1_nonland" and r["commander"] == "tam"
    ][:3]
    assert len(picked_first) == 48 and len(to_exclude) == 6

    excl_json = tmp_path / "extra_excl.json"
    excl_json.write_text(
        json.dumps({"schema": "cpl.exposed_oracle_ids.v1", "oracle_ids": to_exclude[:4]}),
        encoding="utf-8",
    )
    excl_txt = tmp_path / "extra_excl.txt"
    excl_txt.write_text("# comment\n" + "\n".join(to_exclude[4:]) + "\n", encoding="utf-8")

    # Loader supports bare JSON list and rejects malformed types
    arr_json = tmp_path / "arr.json"
    arr_json.write_text(json.dumps(to_exclude), encoding="utf-8")
    assert qk._load_extra_exclude_ids(arr_json) == set(to_exclude)
    bad_json = tmp_path / "bad.json"
    bad_json.write_text(json.dumps({"oracle_ids": ["", 123]}), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid oracle_id entry"):
        qk._load_extra_exclude_ids(bad_json)

    kit2 = tmp_path / "kit2"
    rc = qk.main(
        [
            "build-kit",
            "--chulane-relevant",
            str(ch_path),
            "--tam-relevant",
            str(tm_path),
            "--oracle",
            str(oracle_path),
            "--out-dir",
            str(kit2),
            "--scope",
            rating_release_gate.SCOPE_NONLAND_L3,
            "--seed",
            "seed-a",
            "--extra-exclude-file",
            str(excl_json),
            "--extra-exclude-file",
            str(excl_txt),
        ]
    )
    assert rc == 0
    sealed2 = qk._verify_kit_manifest(kit2)
    assert sealed2["extra_excluded_ids_count"] == 6
    assert sealed2["overlap_with_exposed"] == 0
    picked_second = {r["oracle_id"] for r in sealed2["records"] if r["track"] == "track1_nonland"}
    assert len(picked_second) == 48
    assert picked_second.isdisjoint(set(to_exclude))


def test_build_kit_unbalanced_stratum_fallback_deduplication(tmp_path: Path) -> None:
    """Verify fallback across strata does not duplicate pool entries when a stratum has < 4 cards."""
    oracle_rows: list[dict[str, Any]] = []
    ch_rel: list[dict[str, Any]] = []
    tm_rel: list[dict[str, Any]] = []
    strata_counts = (
        ("simple", "Creature - Elf", "Flying", 10),
        ("secondary", "Instant", "Draw three cards cleanly whenever an opponent attacks you.", 10),
        ("resource", "Artifact", "{T}: Add {G}. Search your library for a land.", 6),
    )
    for deck, rel_out, head_base in (("chulane", ch_rel, 3100), ("tam", tm_rel, 4200)):
        for s_idx, (s_name, tline, text, cnt) in enumerate(strata_counts):
            for idx in range(cnt):
                oid = f"{head_base + s_idx * 100 + idx:08x}-7777-4000-8000-000000000000"
                name = f"Unbalanced {deck.upper()} {s_name} {idx}"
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
    oracle_path = tmp_path / "unbal_oracle.jsonl.gz"
    ch_path = tmp_path / "unbal_ch.jsonl"
    tm_path = tmp_path / "unbal_tm.jsonl"
    _write_jsonl_gz(oracle_path, oracle_rows)
    _write_jsonl(ch_path, ch_rel)
    _write_jsonl(tm_path, tm_rel)

    out_kit = tmp_path / "unbal_kit"
    summary = qk.build_kit(
        chulane_relevant_jsonl=ch_path,
        tam_relevant_jsonl=tm_path,
        oracle_path=oracle_path,
        out_dir=out_kit,
        kit_scope=rating_release_gate.SCOPE_NONLAND_L3,
        seed="seed-one",
    )
    assert summary["track1_nonland_count"] == 48
    sealed = qk._verify_kit_manifest(out_kit)
    assert len({r["oracle_id"] for r in sealed["records"] if r["track"] == "track1_nonland"}) == 48


def test_build_kit_seeded_sha256_sampling_determinism_and_diversity(tmp_path: Path) -> None:
    oracle_path, ch_path, tm_path = _build_synthetic_inputs(tmp_path, include_holdout_lands=False)
    kits = []
    for label, seed in (("s1a", "seed-one"), ("s1b", "seed-one"), ("s2", "seed-two")):
        kd = tmp_path / label
        qk.build_kit(
            chulane_relevant_jsonl=ch_path,
            tam_relevant_jsonl=tm_path,
            oracle_path=oracle_path,
            out_dir=kd,
            kit_scope=rating_release_gate.SCOPE_NONLAND_L3,
            seed=seed,
        )
        kits.append(
            [
                (r["commander"], r["panel_number"], r["oracle_id"])
                for r in qk._verify_kit_manifest(kd)["records"]
                if r["track"] == "track1_nonland"
            ]
        )
    assert kits[0] == kits[1]
    assert kits[0] != kits[2]


def test_prompts_embed_7_band_rubric_scaling_rules_and_hygiene(tmp_path: Path) -> None:
    kit_dir = _build_synthetic_kit(tmp_path)
    for fname in ("PROMPTS_RATER_A.md", "PROMPTS_EXTERN_RATER_B.md"):
        txt = (kit_dir / fname).read_text(encoding="utf-8")
        qr._assert_public_summary_clean(txt)
        for band in ("0-10", "15-25", "30-40", "45-55", "60-70", "75-85", "90-100"):
            assert band in txt
        for direction in ("neutral:", "positive:", "negative:", "conditional / nonlinear:"):
            assert direction in txt
        assert "deltas['6'] MUSS 0 sein" in txt


def test_repaired_synthetic_l2_l4_wording_in_specs_and_packets(tmp_path: Path) -> None:
    kit_dir = _build_synthetic_kit(tmp_path)
    l2_packets = list(qk._iter_jsonl_strict(kit_dir / "rater_b_land_l2_packet.jsonl"))
    l2_names = {row["name"] for row in l2_packets}
    assert "Scenario L2-10: Tapped Mono-White Sacrifice Land" in l2_names
    assert "Scenario L2-10: Tapped Storage-Counter Dual" not in l2_names

    l4_packets = list(qk._iter_jsonl_strict(kit_dir / "rater_b_land_l4_packet.jsonl"))
    by_name = {row["name"]: row["oracle_text"] for row in l4_packets}
    assert "you have begun your third turn" in by_name["Amber Silt Terraces"]
    assert "turn three or later" not in by_name["Amber Silt Terraces"]
    assert (
        "Whenever an opponent attacks one or more of your opponents with two or more creatures"
        in by_name["Tablewatch Citadel"]
    )
    assert (
        "two or more opponents control an attacking creature" not in by_name["Tablewatch Citadel"]
    )
