"""Unit tests for Chulane Rating v4 Final (Plan-Nachtrag 4, K1-K5 + N_risk) and Round 1 X1/probe artifacts."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "analysis"))

import rating_v4_final_eval as fev  # noqa: E402
import rating_v4_final_pilot as fpil  # noqa: E402

V4 = REPO / "data" / "research" / "chulane_rubric_v4_20261204"
FINAL = V4 / "final"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_final_guide_has_zero_pool_card_name_leaks() -> None:
    facts_path = REPO / "data" / "research" / "chulane_rubric_v3_20261123" / "facts_v2.jsonl"
    pool_names = [
        json.loads(line)["name"]
        for line in facts_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(pool_names) == 922
    guide_text = (FINAL / "GUIDE_v4_final.md").read_text(encoding="utf-8")
    assert fpil.guide_card_leaks(guide_text, pool_names) == []


def test_guide_leak_detector_negative_control() -> None:
    assert fpil.guide_card_leaks(
        "Rate Sol Ring at 98 and Command Tower at 100.", ["Sol Ring", "Command Tower", "Opt"]
    ) == [
        "Command Tower",
        "Sol Ring",
    ]


def test_anchors_and_dominance_pairs_exist_in_pool_and_span_all_bands() -> None:
    facts_path = REPO / "data" / "research" / "chulane_rubric_v3_20261123" / "facts_v2.jsonl"
    by_oid = {
        json.loads(line)["oracle_id"]: json.loads(line)
        for line in facts_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    anchors = json.loads((FINAL / "anchors_v4_final.json").read_text(encoding="utf-8"))["anchors"]
    assert len(anchors) == 16
    assert {a["band"] for a in anchors} == {"S", "A", "B", "C", "D", "F"}
    for a in anchors:
        f = by_oid[a["oracle_id"]]
        assert f["name"] == a["card"]
        g, _, _ = fev.calc_g_ref(
            a["target_scores"], fpil.card_art(f), float(f.get("mana_value") or 0)
        )
        assert g == pytest.approx(a["target_G_ref"], abs=0.05)

    dom = json.loads((FINAL / "dominance_pairs_v4_final.json").read_text(encoding="utf-8"))["pairs"]
    assert len(dom) == 16
    for p in dom:
        assert by_oid[p["higher_oracle_id"]]["name"] == p["higher_card"]
        assert by_oid[p["lower_oracle_id"]]["name"] == p["lower_card"]


def test_calc_g_ref_profiles_and_vetoes() -> None:
    # Uncompressed top land (Command Tower) -> 100.0
    g_ct, _, v_ct = fev.calc_g_ref(
        {"K1": 100, "K2": 100, "K3": 0, "K4": 100, "K5": 100, "N_risk": 0}, "land", 0
    )
    assert g_ct == 100.0
    assert v_ct == []

    # Veto 1: anti-synergy (K3 <= -30) capped at <= 15
    g_rol, _, v_rol = fev.calc_g_ref(
        {"K1": 60, "K2": 70, "K3": -35, "K4": 60, "K5": 50, "N_risk": 20}, "nicht_kreatur", 3
    )
    assert g_rol <= 15.0
    assert "V1_anti_synergy_or_dead" in v_rol

    # Veto 2: FM1 vanilla creature MV <= 2 capped at <= 25 even if inflated K2/K4
    g_van, _, v_van = fev.calc_g_ref(
        {"K1": 15, "K2": 80, "K3": 0, "K4": 80, "K5": 20, "N_risk": 10}, "kreatur", 2
    )
    assert g_van <= 25.0
    assert "V2_functionless_body" in v_van


def test_uncertainty_mark_boundaries() -> None:
    assert fev.uncertainty_mark(0.0) == "scharf"
    assert fev.uncertainty_mark(9.9) == "scharf"
    assert fev.uncertainty_mark(10.0) == "mittel"
    assert fev.uncertainty_mark(14.9) == "mittel"
    assert fev.uncertainty_mark(15.0) == "unscharf"


def test_pilot_draw_populates_all_mandatory_classes_and_separates_pairs(tmp_path: Path) -> None:
    draw = fpil.draw_pilot(REPO, seed=123456)
    assert draw["n_anchors"] == 16
    assert draw["n_non_anchors"] == 84
    assert draw["n_total"] == 100
    assert len(draw["strata"]["FM1"]) == 8
    assert len(draw["strata"]["FM2"]) == 6
    assert len(draw["strata"]["FM3"]) == 4
    assert len(draw["twin_pairs"]) == 3
    assert len(draw["dominance_pair_ids"]) >= 8

    # Verify independent batching separates every twin & dominance pair for all 3 raters
    facts, blocks = fpil.load_card_data(REPO)
    anchors = json.loads((FINAL / "anchors_v4_final.json").read_text(encoding="utf-8"))
    dominance = json.loads((FINAL / "dominance_pairs_v4_final.json").read_text(encoding="utf-8"))
    strata_of = {oid: s for s, ids in draw["strata"].items() for oid in ids}
    forbidden = [(p[0], p[1]) for p in draw["twin_pairs"]] + [
        (p["higher_oracle_id"], p["lower_oracle_id"]) for p in dominance["pairs"]
    ]
    all_ids = sorted(set(draw["anchor_ids"]) | set(strata_of.keys()))
    res = fpil._stage_rater_batches(
        REPO,
        "pilot_a",
        all_ids,
        7,
        123456,
        forbidden,
        facts,
        blocks,
        anchors,
        strata_of,
        tmp_path / "inputs",
        tmp_path / "raters",
        tmp_path / "analyst",
    )
    assert res["n_instances"] == 21
    man = json.loads((tmp_path / "inputs" / "manifest_pilot_a.json").read_text(encoding="utf-8"))
    # R1 and R2 have different batch compositions
    r1_sets = [frozenset(ch["reihenfolge"]) for ch in man["chargen_je_rater"]["R1"]]
    r2_sets = [frozenset(ch["reihenfolge"]) for ch in man["chargen_je_rater"]["R2"]]
    assert set(r1_sets) != set(r2_sets)
    # No forbidden pair shares a batch for any rater
    for rater, batches in man["chargen_je_rater"].items():
        batch_of = {o: ch["k"] for ch in batches for o in ch["reihenfolge"]}
        for a, b in forbidden:
            if a in batch_of and b in batch_of:
                assert batch_of[a] != batch_of[b], f"{rater} placed forbidden pair in same batch"


def test_round1_x1_and_k1k5_probe_frozen_checksums_and_metrics() -> None:
    x_dir = V4 / "pilot" / "r1" / "pilot_a_run_with_x"
    for line in (x_dir / "SHA256SUMS_freeze_x").read_text(encoding="utf-8").splitlines():
        if line.strip():
            sha, fn = line.split()
            assert _sha256(x_dir / "raterdir_x" / fn) == sha

    res = json.loads((x_dir / "auswertung" / "result_pilot_a.json").read_text(encoding="utf-8"))
    x1 = res["X"]["X1"]
    assert x1["n"] == 90
    assert x1["icc21"] == pytest.approx(0.931, abs=0.002)
    assert x1["spearman"] == pytest.approx(0.949, abs=0.002)
    assert x1["anteil_ge15"] == pytest.approx(2 / 90, abs=0.001)

    p_dir = V4 / "pilot" / "r1" / "k1k5_probe"
    count = 0
    for line in (p_dir / "SHA256SUMS_freeze").read_text(encoding="utf-8").splitlines():
        if line.strip():
            sha, fn = line.split()
            assert _sha256(p_dir / "raterdir" / fn) == sha
            count += len(
                [
                    raw_line
                    for raw_line in (p_dir / "raterdir" / fn)
                    .read_text(encoding="utf-8")
                    .splitlines()
                    if raw_line.strip()
                ]
            )
    assert count == 100


def _make_record(
    oid: str,
    scores: dict[str, int],
    quote: str = "Draw a card.",
    *,
    reason: str = "Synthetic test card explanation exceeding minimum character length cleanly.",
    rule_claims: list[dict[str, str]] | None = None,
    extra: dict[str, object] | None = None,
) -> dict[str, object]:
    rec: dict[str, object] = {
        "oracle_id": oid,
        "reason": reason,
        "confidence": "high",
        "uncertainty": "",
        "rule_claims": (
            [
                {
                    "quote": quote,
                    "interaction": "draw",
                    "claim": "draws one",
                    "basis": "card_text",
                }
            ]
            if rule_claims is None
            else rule_claims
        ),
        "pattern_check": [],
        "notes": {k: "ok" for k in fev.ALL_SCORE_KEYS},
        "scores": scores,
    }
    if extra:
        rec.update(extra)
    return rec


def _build_synthetic_bundle(
    tmp_path: Path,
    cards: list[tuple[str, str, str, float, str, dict[str, object] | None]],
    per_rater_scores: dict[str, dict[str, dict[str, int]]],
    *,
    phase: str = "pilot_a",
    guide_text: str = "# Clean guide without card names\n",
    dom_pairs: list[dict[str, object]] | None = None,
    rule_claims_override: dict[tuple[str, str], list[dict[str, str]]] | None = None,
    extra_fields_override: dict[tuple[str, str], dict[str, object]] | None = None,
    duplicate_last_on_r1: bool = False,
) -> tuple[dict[str, object], Path, Path, Path, Path]:
    inputs_dir = tmp_path / f"inputs_{phase}"
    rater_dir = tmp_path / f"raters_{phase}"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    rater_dir.mkdir(parents=True, exist_ok=True)

    guide_path = inputs_dir / "GUIDE_v4_final.md"
    guide_path.write_text(guide_text, encoding="utf-8")
    dateien: dict[str, str] = {"GUIDE_v4_final.md": _sha256(guide_path)}

    karten = {
        oid: {"card": nm, "art": art, "mana_value": mv, "schicht": sch, "anker": anc}
        for oid, nm, art, mv, sch, anc in cards
    }
    dom_path = tmp_path / f"dom_{phase}.json"
    dom_path.write_text(
        json.dumps(
            {
                "pairs": (
                    dom_pairs
                    if dom_pairs is not None
                    else [
                        {
                            "id": 1,
                            "higher_card": "Card Hi",
                            "higher_oracle_id": "oid-hi",
                            "lower_card": "Card Lo",
                            "lower_oracle_id": "oid-lo",
                        }
                    ]
                )
            }
        ),
        encoding="utf-8",
    )

    chargen_je_rater: dict[str, list[dict[str, object]]] = {}
    sums: list[str] = []
    for rater in ("R1", "R2", "R3"):
        in_name = f"input_{phase}_{rater}_1.jsonl"
        in_path = inputs_dir / in_name
        in_path.write_text(
            "\n".join(
                json.dumps(
                    {"seq": i, "oracle_id": c[0], "card": c[1], "card_block": "Draw a card."}
                )
                for i, c in enumerate(cards, 1)
            )
            + "\n",
            encoding="utf-8",
        )
        dateien[in_name] = _sha256(in_path)
        chargen_je_rater[rater] = [
            {
                "k": 1,
                "n_cards": len(cards),
                "eingabe": in_name,
                "reihenfolge": [c[0] for c in cards],
            }
        ]
        out_name = f"output_{phase}_{rater}_1.jsonl"
        out_lines = []
        for idx, (oid, _nm, _art, _mv, _sch, _anc) in enumerate(cards):
            use_oid = (
                cards[0][0]
                if (duplicate_last_on_r1 and rater == "R1" and idx == len(cards) - 1)
                else oid
            )
            sc = per_rater_scores[rater][oid]
            rc_ov = (rule_claims_override or {}).get((rater, oid))
            ex_ov = (extra_fields_override or {}).get((rater, oid))
            out_lines.append(json.dumps(_make_record(use_oid, sc, rule_claims=rc_ov, extra=ex_ov)))
        p_out = rater_dir / out_name
        p_out.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
        sums.append(f"{_sha256(p_out)}  {out_name}")

    checksums_path = tmp_path / f"SHA256SUMS_{phase}"
    checksums_path.write_text("\n".join(sums) + "\n", encoding="utf-8")
    manifest: dict[str, object] = {
        "schema": "rating-v4-final-manifest-1",
        "phase": phase,
        "dateien": dateien,
        "karten": karten,
        "chargen_je_rater": chargen_je_rater,
    }
    return manifest, inputs_dir, rater_dir, checksums_path, dom_path


def _clean_passing_fixture_data() -> tuple[
    list[tuple[str, str, str, float, str, dict[str, object] | None]],
    dict[str, dict[str, dict[str, int]]],
]:
    cards: list[tuple[str, str, str, float, str, dict[str, object] | None]] = [
        ("oid-hi", "Card Hi", "land", 0, "dominanz", None),
        ("oid-lo", "Card Lo", "land", 0, "dominanz", None),
        ("oid-fm1", "Card FM1", "kreatur", 2, "FM1", None),
        ("oid-fm2", "Card FM2", "nicht_kreatur", 1, "FM2", None),
        ("oid-fm3", "Card FM3", "kreatur", 3, "FM3", None),
        ("oid-bb", "Brazen Borrower // Petty Theft", "kreatur", 3, "kontrolle_multiface", None),
        ("oid-nc2", "Card NC2", "nicht_kreatur", 2, "mitte", None),
        (
            "oid-anc",
            "Card Anc",
            "nicht_kreatur",
            1,
            "anker",
            {
                "band": "S",
                "target_scores": {"K1": 100, "K2": 100, "K3": 0, "K4": 95, "K5": 100, "N_risk": 5},
                "target_G_ref": 98.1,
            },
        ),
    ]
    base_scores: dict[str, dict[str, int]] = {
        "oid-hi": {"K1": 95, "K2": 95, "K3": 0, "K4": 95, "K5": 95, "N_risk": 0, "G_hol": 95},
        "oid-lo": {"K1": 35, "K2": 35, "K3": 0, "K4": 35, "K5": 35, "N_risk": 10, "G_hol": 35},
        "oid-fm1": {"K1": 5, "K2": 5, "K3": 0, "K4": 5, "K5": 5, "N_risk": 10, "G_hol": 5},
        "oid-fm2": {"K1": 45, "K2": 45, "K3": 5, "K4": 45, "K5": 45, "N_risk": 10, "G_hol": 45},
        "oid-fm3": {"K1": 50, "K2": 50, "K3": 10, "K4": 50, "K5": 50, "N_risk": 10, "G_hol": 55},
        "oid-bb": {"K1": 70, "K2": 75, "K3": 10, "K4": 70, "K5": 70, "N_risk": 10, "G_hol": 75},
        "oid-nc2": {"K1": 60, "K2": 60, "K3": 0, "K4": 60, "K5": 60, "N_risk": 10, "G_hol": 60},
        "oid-anc": {"K1": 100, "K2": 100, "K3": 0, "K4": 95, "K5": 100, "N_risk": 5, "G_hol": 100},
    }
    # Slight balanced variation so ICC/Spearman and G8 variances are well-defined without bias
    per_rater = {
        "R1": {k: dict(v) for k, v in base_scores.items()},
        "R2": {k: dict(v) for k, v in base_scores.items()},
        "R3": {k: dict(v) for k, v in base_scores.items()},
    }
    per_rater["R2"]["oid-fm3"]["K1"] = 55
    per_rater["R2"]["oid-nc2"]["K1"] = 65
    per_rater["R3"]["oid-bb"]["K1"] = 65
    per_rater["R3"]["oid-fm2"]["K1"] = 40
    return cards, per_rater


def test_evaluator_clean_passing_fixture_and_a8_lock(tmp_path: Path) -> None:
    cards, per_rater = _clean_passing_fixture_data()
    manifest, inputs_dir, rater_dir, checksums_path, dom_path = _build_synthetic_bundle(
        tmp_path, cards, per_rater
    )
    res = fev.evaluate_phase(
        manifest,
        inputs_dir,
        rater_dir,
        checksums_path,
        dom_path,
        {"a8_abweichungen": []},
        pool_names=[c[1] for c in cards],
    )
    assert res["decision"] == "bestanden", res["failed_gates"]
    assert res["passed"] is True

    res_a8 = fev.evaluate_phase(
        manifest,
        inputs_dir,
        rater_dir,
        checksums_path,
        dom_path,
        {"a8_abweichungen": ["Restarted batch 1"]},
        pool_names=[c[1] for c in cards],
    )
    assert res_a8["decision"] == "kein Schluss (Sperre: A8)"
    assert res_a8["passed"] is False


def test_evaluator_negative_controls_g1_g7_and_fm1_mv_cap(tmp_path: Path) -> None:
    """Compressed scores fail G1, dominance inversion fails G7, MV<=2 FM1 > 25 fails G7."""
    cards, per_rater = _clean_passing_fixture_data()
    # Compress everything into 40..60 and invert dominance (Card Lo > Card Hi)
    for r in ("R1", "R2", "R3"):
        for oid in per_rater[r]:
            val = 60 if oid == "oid-lo" else 50
            per_rater[r][oid] = {
                "K1": val,
                "K2": val,
                "K3": 0,
                "K4": val,
                "K5": val,
                "N_risk": 10,
                "G_hol": val,
            }
    manifest, inputs_dir, rater_dir, checksums_path, dom_path = _build_synthetic_bundle(
        tmp_path, cards, per_rater
    )
    res = fev.evaluate_phase(
        manifest,
        inputs_dir,
        rater_dir,
        checksums_path,
        dom_path,
        {"a8_abweichungen": []},
        pool_names=[c[1] for c in cards],
    )
    assert res["gates"]["G1"]["status"] == "verfehlt"
    assert res["gates"]["G7"]["status"] == "verfehlt"
    assert len(res["gates"]["G7"]["dominance_inversions"]) == 1
    assert res["decision"] == "nicht bestanden"

    # Dedicated MV<=2 FM1 cap negative control (G_ref = 27.5 > 25.0 must fail FM1 even though <= 30.0)
    cards2, per_rater2 = _clean_passing_fixture_data()
    for r in ("R1", "R2", "R3"):
        per_rater2[r]["oid-fm1"] = {
            "K1": 30,
            "K2": 30,
            "K3": 0,
            "K4": 30,
            "K5": 30,
            "N_risk": 15,
            "G_hol": 25,
        }
    m2, in2, rd2, cs2, dp2 = _build_synthetic_bundle(tmp_path / "fm1cap", cards2, per_rater2)
    res2 = fev.evaluate_phase(
        m2, in2, rd2, cs2, dp2, {"a8_abweichungen": []}, pool_names=[c[1] for c in cards2]
    )
    assert res2["gates"]["G7"]["status"] == "verfehlt"
    assert any(v["schicht"] == "FM1" for v in res2["gates"]["G7"]["fm_violations"])


def test_p1_1_freeze_completeness_manifest_integrity_and_retest_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cards, per_rater = _clean_passing_fixture_data()
    manifest, inputs_dir, rater_dir, checksums_path, dom_path = _build_synthetic_bundle(
        tmp_path, cards, per_rater
    )

    # 1. Missing entry in freeze checksums must raise ValueError
    lines = checksums_path.read_text(encoding="utf-8").splitlines()
    partial_cs = tmp_path / "partial_SHA256SUMS"
    partial_cs.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing expected output files"):
        fev.verify_freeze_checksums(manifest, rater_dir, partial_cs)

    # 2. Tampered guide file (mismatching manifest['dateien']) must raise ValueError
    (inputs_dir / "GUIDE_v4_final.md").write_text("# Tampered guide\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Manifest input SHA mismatch"):
        fev.evaluate_phase(
            manifest,
            inputs_dir,
            rater_dir,
            checksums_path,
            dom_path,
            {"a8_abweichungen": []},
            pool_names=[c[1] for c in cards],
        )

    # 3. --require-pin must reject unpinned or mismatched retest manifest SHA
    m_main_path = tmp_path / "manifest_pilot_a.json"
    m_main_path.write_text(json.dumps(manifest), encoding="utf-8")
    m_rt = dict(manifest)
    m_rt["phase"] = "pilot_b"
    m_rt_path = tmp_path / "manifest_pilot_b.json"
    m_rt_path.write_text(json.dumps(m_rt), encoding="utf-8")
    run_log_path = tmp_path / "run_log.json"
    run_log_path.write_text(json.dumps({"a8_abweichungen": []}), encoding="utf-8")

    monkeypatch.setattr(
        fev,
        "PINNED_MANIFEST_SHA256",
        {"pilot_a": _sha256(m_main_path), "pilot_b": "0" * 64},
    )
    rc = fev.main(
        [
            "--manifest",
            str(m_main_path),
            "--inputs-dir",
            str(inputs_dir),
            "--rater-dir",
            str(rater_dir),
            "--checksums",
            str(checksums_path),
            "--dominance",
            str(dom_path),
            "--run-log",
            str(run_log_path),
            "--retest-manifest",
            str(m_rt_path),
            "--retest-rater-dir",
            str(rater_dir),
            "--retest-checksums",
            str(checksums_path),
            "--out",
            str(tmp_path / "out.json"),
            "--require-pin",
        ]
    )
    assert rc == 2


def test_p1_2_fail_closed_fullrun_missing_gates_brazen_borrower_and_zero_quotes(
    tmp_path: Path,
) -> None:
    cards, per_rater = _clean_passing_fixture_data()

    # 1. Fullrun without G4/G11 MUST fail closed
    m_full, in_f, rd_f, cs_f, dp_f = _build_synthetic_bundle(
        tmp_path / "full", cards, per_rater, phase="fullrun"
    )
    res_full = fev.evaluate_phase(
        m_full, in_f, rd_f, cs_f, dp_f, {"a8_abweichungen": []}, pool_names=[c[1] for c in cards]
    )
    assert res_full["passed"] is False
    assert "G4" in res_full["failed_gates"]
    assert "G11" in res_full["failed_gates"]

    # 2. Missing expected Brazen Borrower in pilot_a MUST fail G9
    cards_no_bb = [c for c in cards if c[0] != "oid-bb"]
    pr_no_bb = {r: {k: v for k, v in d.items() if k != "oid-bb"} for r, d in per_rater.items()}
    m_bb, in_b, rd_b, cs_b, dp_b = _build_synthetic_bundle(
        tmp_path / "nobb", cards_no_bb, pr_no_bb, phase="pilot_a"
    )
    res_bb = fev.evaluate_phase(
        m_bb,
        in_b,
        rd_b,
        cs_b,
        dp_b,
        {"a8_abweichungen": []},
        pool_names=[c[1] for c in cards_no_bb],
    )
    assert res_bb["gates"]["G9"]["status"] == "verfehlt"

    # 3. Zero rule_claims (total_quotes == 0) MUST fail G10 with rate == 0.0
    zero_claims = {(r, c[0]): [] for r in ("R1", "R2", "R3") for c in cards}
    m_zq, in_z, rd_z, cs_z, dp_z = _build_synthetic_bundle(
        tmp_path / "zq", cards, per_rater, rule_claims_override=zero_claims
    )
    res_zq = fev.evaluate_phase(
        m_zq, in_z, rd_z, cs_z, dp_z, {"a8_abweichungen": []}, pool_names=[c[1] for c in cards]
    )
    assert res_zq["gates"]["G10"]["quote_audit"]["total_quotes"] == 0
    assert res_zq["gates"]["G10"]["quote_audit"]["rate"] == 0.0
    assert res_zq["gates"]["G10"]["status"] == "verfehlt"


def test_p1_3_adjudication_cannot_rescue_pre_adjudication_g7_failure(tmp_path: Path) -> None:
    cards, per_rater = _clean_passing_fixture_data()
    # Make R1 and R2 fail FM1 (so pre-adjudication median fails FM1), while R3 is clean;
    # dropping R1 leaves {R2, R3} whose median could drop below 25 if R2 is 30 and R3 is 5 -> 17.5!
    per_rater["R1"]["oid-fm1"] = {
        "K1": 50,
        "K2": 50,
        "K3": 0,
        "K4": 50,
        "K5": 50,
        "N_risk": 0,
        "G_hol": 50,
    }
    per_rater["R2"]["oid-fm1"] = {
        "K1": 30,
        "K2": 30,
        "K3": 0,
        "K4": 30,
        "K5": 30,
        "N_risk": 10,
        "G_hol": 30,
    }
    manifest, inputs_dir, rater_dir, checksums_path, dom_path = _build_synthetic_bundle(
        tmp_path, cards, per_rater
    )
    res = fev.evaluate_phase(
        manifest,
        inputs_dir,
        rater_dir,
        checksums_path,
        dom_path,
        {"a8_abweichungen": []},
        adjudications={"oid-fm1": {"drop_raters": ["R1"], "rationale": "Misread vanilla body"}},
        pool_names=[c[1] for c in cards],
    )
    # Post-adjudication G_ref is <= 25, YET G7 MUST remain verfehlt because pre-adjudication failed!
    assert res["cards"]["oid-fm1"]["adjudiziert"] is True
    assert res["cards"]["oid-fm1"]["G_ref"] <= 25.0
    assert res["cards"]["oid-fm1"]["G_ref_pre"] > 25.0
    assert res["gates"]["G7"]["status"] == "verfehlt"


def test_p1_4_guide_leak_detects_non_anchor_pool_card(tmp_path: Path) -> None:
    cards, per_rater = _clean_passing_fixture_data()
    # Leak a real non-anchor pool card name ("Arcane Signet") that is NOT in this synthetic manifest
    manifest, inputs_dir, rater_dir, checksums_path, dom_path = _build_synthetic_bundle(
        tmp_path,
        cards,
        per_rater,
        guide_text="# Guide mentioning Arcane Signet as an example\n",
    )
    res = fev.evaluate_phase(
        manifest, inputs_dir, rater_dir, checksums_path, dom_path, {"a8_abweichungen": []}
    )
    assert "Arcane Signet" in res["gates"]["G6"]["guide_leaks"]
    assert res["gates"]["G6"]["status"] == "verfehlt"


def test_p2_1_noiseless_g8_position_drift_and_card_type_bias_fail_closed(tmp_path: Path) -> None:
    cards, per_rater = _clean_passing_fixture_data()
    # Constant +15 shift on creatures for R1 vs R2/R3 and 0 shift on non-creatures -> SE == 0, z == inf!
    for oid, _nm, art, _mv, _sch, _anc in cards:
        base = dict(per_rater["R1"][oid])
        per_rater["R2"][oid] = dict(base)
        per_rater["R3"][oid] = dict(base)
        if art == "kreatur":
            per_rater["R1"][oid] = {
                **base,
                "K1": min(100, base["K1"] + 15),
                "K2": min(100, base["K2"] + 15),
                "K4": min(100, base["K4"] + 15),
                "K5": min(100, base["K5"] + 15),
            }
    manifest, inputs_dir, rater_dir, checksums_path, dom_path = _build_synthetic_bundle(
        tmp_path / "s3zero", cards, per_rater
    )
    res = fev.evaluate_phase(
        manifest,
        inputs_dir,
        rater_dir,
        checksums_path,
        dom_path,
        {"a8_abweichungen": []},
        pool_names=[c[1] for c in cards],
    )
    assert res["gates"]["G8"]["card_type_pairs"]["R1-R2"]["z_infinite"] is True
    assert res["gates"]["G8"]["card_type_pairs"]["R1-R2"]["verfehlt"] is True
    assert res["gates"]["G8"]["status"] == "verfehlt"

    # Noiseless linear position drift (+5 per position for R1 vs exact R2==R3) -> se == 0, t_infinite == True!
    cards2, per_rater2 = _clean_passing_fixture_data()
    for idx, (oid, *_rest) in enumerate(cards2, 1):
        base = dict(per_rater2["R1"][oid])
        per_rater2["R2"][oid] = dict(base)
        per_rater2["R3"][oid] = dict(base)
        # Keep within [0, 100] and away from vetoes by setting mid base + exact 5*idx shift
        mid = {
            "K1": 30,
            "K2": 30,
            "K3": 0,
            "K4": 30,
            "K5": 30,
            "N_risk": 0,
            "G_hol": 30,
        }
        per_rater2["R2"][oid] = dict(mid)
        per_rater2["R3"][oid] = dict(mid)
        per_rater2["R1"][oid] = {
            "K1": 30 + 5 * idx,
            "K2": 30 + 5 * idx,
            "K3": 0,
            "K4": 30 + 5 * idx,
            "K5": 30 + 5 * idx,
            "N_risk": 0,
            "G_hol": 30 + 5 * idx,
        }
    m2, in2, rd2, cs2, dp2 = _build_synthetic_bundle(tmp_path / "poszero", cards2, per_rater2)
    res2 = fev.evaluate_phase(
        m2, in2, rd2, cs2, dp2, {"a8_abweichungen": []}, pool_names=[c[1] for c in cards2]
    )
    assert res2["gates"]["G8"]["position_drift"]["je_rater"]["R1"]["t_infinite"] is True
    assert res2["gates"]["G8"]["position_drift"]["verfehlt"] is True
    assert res2["gates"]["G8"]["status"] == "verfehlt"


def test_p2_2_strict_schema_additional_properties_and_duplicates(tmp_path: Path) -> None:
    cards, per_rater = _clean_passing_fixture_data()
    m1, in1, rd1, cs1, dp1 = _build_synthetic_bundle(
        tmp_path / "extra",
        cards,
        per_rater,
        extra_fields_override={("R1", "oid-hi"): {"unexpected_field": 123}},
    )
    res1 = fev.evaluate_phase(
        m1, in1, rd1, cs1, dp1, {"a8_abweichungen": []}, pool_names=[c[1] for c in cards]
    )
    assert res1["gates"]["G10"]["n_schema_errors"] >= 1
    assert res1["gates"]["G10"]["status"] == "verfehlt"

    m2, in2, rd2, cs2, dp2 = _build_synthetic_bundle(
        tmp_path / "dup", cards, per_rater, duplicate_last_on_r1=True
    )
    res2 = fev.evaluate_phase(
        m2, in2, rd2, cs2, dp2, {"a8_abweichungen": []}, pool_names=[c[1] for c in cards]
    )
    assert any("duplicate" in e for e in res2["gates"]["G10"]["schema_errors_sample"])
    assert res2["gates"]["G10"]["status"] == "verfehlt"


def test_p2_3_draw_pilot_guarantees_8_dominance_pairs_across_500_seeds() -> None:
    facts, _ = fpil.load_card_data(REPO)
    anchors = json.loads((FINAL / "anchors_v4_final.json").read_text(encoding="utf-8"))
    dominance = json.loads((FINAL / "dominance_pairs_v4_final.json").read_text(encoding="utf-8"))
    pooled = fpil.load_pooled_h(REPO)
    classes = fpil.classify_pool(facts, anchors, dominance, pooled)

    # P3-1 checks: Ethereal Investigator excluded from FM3; pure combat keywords only in FM1
    fm3_names = {facts[oid]["name"] for oid in classes["FM3"]}
    assert "Ethereal Investigator" not in fm3_names
    assert len(classes["FM3"]) >= 4
    fm1_names = {facts[oid]["name"] for oid in classes["FM1"]}
    assert "Ambush Viper" not in fm1_names
    assert len(classes["FM1"]) >= 8

    preloaded = (facts, anchors, dominance, pooled)
    for seed in range(1, 501):
        draw = fpil.draw_pilot(REPO, seed=seed * 7919, preloaded=preloaded)
        assert draw["n_total"] == 100
        assert len(draw["dominance_pair_ids"]) >= 8
        assert len(draw["strata"]["FM1"]) == 8
        assert len(draw["strata"]["FM2"]) == 6
        assert len(draw["strata"]["FM3"]) == 4


def test_p3_5_fullrun_retest_honors_seed_override(tmp_path: Path) -> None:
    rc1 = fpil.main(
        [
            "build-fullrun",
            "--repo",
            str(REPO),
            "--phase",
            "fullrun_retest",
            "--seed",
            "1111",
            "--inputs-out",
            str(tmp_path / "in1"),
            "--rater-root",
            str(tmp_path / "rt1"),
            "--analyst-out",
            str(tmp_path / "an1"),
        ]
    )
    rc2 = fpil.main(
        [
            "build-fullrun",
            "--repo",
            str(REPO),
            "--phase",
            "fullrun_retest",
            "--seed",
            "2222",
            "--inputs-out",
            str(tmp_path / "in2"),
            "--rater-root",
            str(tmp_path / "rt2"),
            "--analyst-out",
            str(tmp_path / "an2"),
        ]
    )
    assert rc1 == 0 and rc2 == 0
    m1 = json.loads((tmp_path / "in1" / "manifest_fullrun_retest.json").read_text(encoding="utf-8"))
    m2 = json.loads((tmp_path / "in2" / "manifest_fullrun_retest.json").read_text(encoding="utf-8"))
    assert len(m1["karten"]) == 93 and len(m2["karten"]) == 93
    assert set(m1["karten"].keys()) != set(m2["karten"].keys())
