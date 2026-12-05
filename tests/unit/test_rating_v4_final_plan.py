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


def test_evaluator_negative_controls_g1_g7_and_a8(tmp_path: Path) -> None:
    """Synthetic negative controls: compressed scores fail G1, dominance inversion fails G7, A8 blocks PASS."""
    inputs_dir = tmp_path / "inputs"
    rater_dir = tmp_path / "raters"
    inputs_dir.mkdir()
    rater_dir.mkdir()
    (inputs_dir / "GUIDE_v4_final.md").write_text(
        "# Clean guide without card names\n", encoding="utf-8"
    )

    # Two cards in a hard dominance pair + 3 FM cards + 1 anchor (compressed scores 40..55 -> fails G1)
    cards = [
        ("oid-hi", "Card Hi", "land", 0, "dominanz", None),
        ("oid-lo", "Card Lo", "land", 0, "dominanz", None),
        ("oid-fm1", "Card FM1", "kreatur", 2, "FM1", None),
        ("oid-fm2", "Card FM2", "nicht_kreatur", 1, "FM2", None),
        ("oid-fm3", "Card FM3", "kreatur", 3, "FM3", None),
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
    karten = {
        oid: {"card": nm, "art": art, "mana_value": mv, "schicht": sch, "anker": anc}
        for oid, nm, art, mv, sch, anc in cards
    }
    dom_path = tmp_path / "dom.json"
    dom_path.write_text(
        json.dumps(
            {
                "pairs": [
                    {
                        "id": 1,
                        "higher_card": "Card Hi",
                        "higher_oracle_id": "oid-hi",
                        "lower_card": "Card Lo",
                        "lower_oracle_id": "oid-lo",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    chargen_je_rater: dict[str, list[dict[str, object]]] = {}
    sums: list[str] = []
    for rater in ("R1", "R2", "R3"):
        in_name = f"input_pilot_a_{rater}_1.jsonl"
        (inputs_dir / in_name).write_text(
            "\n".join(
                json.dumps(
                    {"seq": i, "oracle_id": c[0], "card": c[1], "card_block": "Draw a card."}
                )
                for i, c in enumerate(cards, 1)
            )
            + "\n",
            encoding="utf-8",
        )
        chargen_je_rater[rater] = [
            {
                "k": 1,
                "n_cards": len(cards),
                "eingabe": in_name,
                "reihenfolge": [c[0] for c in cards],
            }
        ]
        out_name = f"output_pilot_a_{rater}_1.jsonl"
        out_lines = []
        for oid, _nm, _art, _mv, _sch, _anc in cards:
            # Invert dominance: Card Lo scores HIGHER (60) than Card Hi (50); all compressed in [40, 60]
            base = 60 if oid == "oid-lo" else 50
            out_lines.append(
                json.dumps(
                    {
                        "oracle_id": oid,
                        "reason": "Synthetic test card explanation exceeding minimum character length cleanly.",
                        "confidence": "high",
                        "uncertainty": "",
                        "rule_claims": [
                            {
                                "quote": "Draw a card.",
                                "interaction": "draw",
                                "claim": "draws one",
                                "basis": "card_text",
                            }
                        ],
                        "pattern_check": [],
                        "notes": {k: "ok" for k in fev.ALL_SCORE_KEYS},
                        "scores": {
                            "K1": base,
                            "K2": base,
                            "K3": 0,
                            "K4": base,
                            "K5": base,
                            "N_risk": 10,
                            "G_hol": base,
                        },
                    }
                )
            )
        p_out = rater_dir / out_name
        p_out.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
        sums.append(f"{_sha256(p_out)}  {out_name}")

    checksums_path = tmp_path / "SHA256SUMS"
    checksums_path.write_text("\n".join(sums) + "\n", encoding="utf-8")
    manifest = {
        "schema": "rating-v4-final-manifest-1",
        "phase": "pilot_a",
        "karten": karten,
        "chargen_je_rater": chargen_je_rater,
    }

    res = fev.evaluate_phase(
        manifest, inputs_dir, rater_dir, checksums_path, dom_path, {"a8_abweichungen": []}
    )
    assert res["gates"]["G1"]["status"] == "verfehlt"
    assert res["gates"]["G7"]["status"] == "verfehlt"
    assert len(res["gates"]["G7"]["dominance_inversions"]) == 1
    assert res["decision"] == "nicht bestanden"

    res_a8 = fev.evaluate_phase(
        manifest,
        inputs_dir,
        rater_dir,
        checksums_path,
        dom_path,
        {"a8_abweichungen": ["Restarted batch 1"]},
    )
    assert res_a8["decision"] == "kein Schluss (Sperre: A8)"
    assert res_a8["passed"] is False
