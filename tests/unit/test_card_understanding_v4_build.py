"""Unit tests for the Chulane Rating v4.1 deterministic dataset builder and outputs (Refs #2108)."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "analysis"))

import build_card_understanding_v4 as builder  # noqa: E402

DATA_DIR = ROOT / "data" / "card_understanding"
V4_JSONL = DATA_DIR / "card_understanding_v4.jsonl"
V4_META = DATA_DIR / "card_understanding_v4.meta.json"
V4_SUMS = DATA_DIR / "SHA256SUMS_v4"
V2_JSONL = DATA_DIR / "card_understanding_v2_1.jsonl"

EXPECTED_CARDS = 922
REQUIRED_ROW_KEYS = {
    "schema",
    "version",
    "rubric",
    "commander",
    "bracket",
    "oracle_id",
    "card",
    "art",
    "mana_value",
    "mana_cost",
    "type_line",
    "main_role",
    "roles",
    "game_changer",
    "in_active_deck",
    "subpackage_tags",
    "context_mode",
    "primary_metric",
    "H_hol",
    "band",
    "G_hol_raters",
    "G_hol_span",
    "G_hol_span_pre",
    "G_hol_marke",
    "N_risk",
    "n_risk_band",
    "H_ref",
    "band_ref",
    "G_ref",
    "G_ref_pre",
    "G_raw",
    "G_nodbl",
    "konsistenz_delta",
    "konsistenz_flag_gt12",
    "scores",
    "scores_pre",
    "rater_G_ref",
    "rater_scores",
    "n_rater",
    "n_rater_pre",
    "spannweite",
    "spannweite_pre",
    "sd",
    "marke",
    "marke_pre",
    "vetoes",
    "adjudiziert",
    "dropped_raters",
    "adjudication_note",
    "arbitration_review",
    "claim_audit_flags",
    "schicht",
    "confidence",
    "uncertainty",
    "reason",
    "notes",
    "rule_claims",
    "representative_rater",
    "rater_tier",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_helper_bands_and_g_nodbl() -> None:
    assert builder.score_band(95) == "S"
    assert builder.score_band(90) == "S"
    assert builder.score_band(89.9) == "A"
    assert builder.score_band(75) == "A"
    assert builder.score_band(60) == "B"
    assert builder.score_band(45) == "C"
    assert builder.score_band(25) == "D"
    assert builder.score_band(24.9) == "F"
    assert builder.score_band(0) == "F"

    assert builder.risk_band(0) == "niedrig"
    assert builder.risk_band(20) == "niedrig"
    assert builder.risk_band(25) == "mittel"
    assert builder.risk_band(50) == "hoch"
    assert builder.risk_band(70) == "sehr_hoch"

    assert builder.span_mark(9.99) == "scharf"
    assert builder.span_mark(10.0) == "mittel"
    assert builder.span_mark(14.99) == "mittel"
    assert builder.span_mark(15.0) == "unscharf"

    spell = {"K1": 80, "K2": 60, "K3": -20, "K4": 70, "K5": 80}
    # core = 0.30*80 + 0.25*60 + 0.20*70 + 0.25*80 = 24 + 15 + 14 + 20 = 73; 73 - 7 = 66
    assert builder.calc_g_nodbl(spell, "spell") == 66.0
    land = {"K1": 80, "K2": 60, "K3": 20, "K4": 100, "K5": 80}
    # core = 24 + 18 + 15 + 20 = 77; 77 + 7 = 84
    assert builder.calc_g_nodbl(land, "land") == 84.0
    # clips cleanly to [0, 100]
    assert builder.calc_g_nodbl({"K1": 0, "K2": 0, "K3": -40, "K4": 0, "K5": 0}, "spell") == 0.0
    assert (
        builder.calc_g_nodbl({"K1": 100, "K2": 100, "K3": 40, "K4": 100, "K5": 100}, "spell")
        == 100.0
    )


def test_detect_subpackage_tags_rules() -> None:
    tags, mode = builder.detect_subpackage_tags(
        "At the beginning of each end step, if you created a token this turn, draw a card.",
        "spell",
        k3=5.0,
        g_hol=45.0,
        in_deck=True,
        roles=["card_draw"],
    )
    assert "token_synergy" in tags
    assert mode == "paket_abhaengig"

    tags_wipe, mode_wipe = builder.detect_subpackage_tags(
        "Destroy all creatures. You gain 1 life for each creature destroyed this way.",
        "spell",
        k3=-35.0,
        g_hol=30.0,
        in_deck=True,
        roles=["board_wipe"],
    )
    assert tags_wipe == ["board_wipe_class"]
    assert mode_wipe == "board_wipe"

    tags_land, mode_land = builder.detect_subpackage_tags(
        "{T}: Add {G} or {U}.",
        "land",
        k3=0.0,
        g_hol=75.0,
        in_deck=True,
        roles=[],
    )
    assert tags_land == []
    assert mode_land == "land"


def test_built_dataset_integrity_and_checksums() -> None:
    assert V4_JSONL.is_file()
    assert V4_META.is_file()
    assert V4_SUMS.is_file()
    assert V2_JSONL.is_file()

    # Check SHA256SUMS_v4 matches files on disk
    sum_entries: dict[str, str] = {}
    for line in V4_SUMS.read_text(encoding="utf-8").splitlines():
        digest, fname = line.split("  ", 1)
        sum_entries[fname] = digest
    assert set(sum_entries) == {V4_JSONL.name, V4_META.name}
    assert sum_entries[V4_JSONL.name] == _sha256(V4_JSONL)
    assert sum_entries[V4_META.name] == _sha256(V4_META)

    meta = json.loads(V4_META.read_text(encoding="utf-8"))
    assert meta["schema"] == builder.SCHEMA_META
    assert meta["version"] == "v4.1"
    assert meta["number_contract_class"] == "URTEIL"
    assert meta["n_cards"] == EXPECTED_CARDS
    assert meta["spread_floor"] == 8
    assert meta["noise_gate"] == 10
    assert meta["n_arbitration_reviewed"] == 13
    assert meta["n_arbitration_manual_flagged"] == 1
    assert "UNKNOWN" in meta["panel_classification"]["family_status"]
    assert meta["dataset_sha256"] == _sha256(V4_JSONL)

    lines = [ln for ln in V4_JSONL.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == EXPECTED_CARDS
    seen_oids: set[str] = set()
    by_name: dict[str, dict[str, object]] = {}
    for ln in lines:
        row = json.loads(ln)
        assert REQUIRED_ROW_KEYS.issubset(row.keys())
        oid = str(row["oracle_id"])
        assert oid not in seen_oids
        seen_oids.add(oid)
        assert row["version"] == "v4.1"
        assert row["commander"] == "Chulane, Teller of Tales"
        assert row["bracket"] == 3
        assert row["primary_metric"] == "H_hol"
        assert 0.0 <= float(row["H_hol"]) <= 100.0
        assert float(row["H_hol"]) % 5.0 == 0.0
        assert 0.0 <= float(row["N_risk"]) <= 100.0
        assert row["band"] == builder.score_band(float(row["H_hol"]))
        assert row["n_risk_band"] == builder.risk_band(float(row["N_risk"]))
        by_name[str(row["card"])] = row

    # Spot-check key invariants: no Fumigate < Storm Crow inversion, Spirit Mantle + Refute flagged
    assert float(by_name["Fumigate"]["H_hol"]) > float(by_name["Storm Crow"]["H_hol"])
    assert float(by_name["Farewell"]["H_hol"]) == 65.0
    sm_arb = by_name["Spirit Mantle"]["arbitration_review"]
    assert isinstance(sm_arb, dict)
    assert sm_arb["decision"] == "keep_manual_flagged"
    assert sm_arb["flagged_raters"] == ["R2", "R3"]
    ref_arb = by_name["Refute"]["arbitration_review"]
    assert isinstance(ref_arb, dict)
    assert ref_arb["decision"] == "keep"
    assert ref_arb["immaterial_slip_raters"] == ["R3"]
    # Key Clue/Token active-deck cards tagged paket_abhaengig
    for pkg_card in (
        "Tangletrove Kelp",
        "Mechanized Production",
        "Shimmer Dragon",
        "Academy Manufactor",
        "Adrix and Nev, Twincasters",
        "Killer Service",
        "Bennie Bracks, Zoologist",
        "Open the Armory",
    ):
        assert by_name[pkg_card]["context_mode"] == "paket_abhaengig", pkg_card


def test_deterministic_rebuild(tmp_path: Path) -> None:
    out_j = tmp_path / V4_JSONL.name
    out_m = tmp_path / V4_META.name
    out_s = tmp_path / V4_SUMS.name
    rc = builder.main(
        [
            "--out-jsonl",
            str(out_j),
            "--out-meta",
            str(out_m),
            "--out-sums",
            str(out_s),
        ]
    )
    assert rc == 0
    assert out_j.read_bytes() == V4_JSONL.read_bytes()
    assert out_m.read_bytes() == V4_META.read_bytes()
    assert out_s.read_bytes() == V4_SUMS.read_bytes()


def test_meta_and_sums_neutral_wording() -> None:
    meta = json.loads(V4_META.read_text(encoding="utf-8"))
    panel = meta["panel_classification"]
    assert panel["n_raters_nominal"] == 3
    assert "Familie A" in panel["family_status"]
    assert "UNKNOWN" in panel["family_status"]
    assert "Explorative Kalibrationsentscheidung" in meta["primary_display"]["calibration_note"]
