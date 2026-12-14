"""Deterministic verification tests for #2413 prospective TAM land calibration."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CAL_DIR = REPO / "data/research/tam_land_calibration_20261214"
FREEZE_PATH = CAL_DIR / "calibration_freeze_manifest.json"
ADJ_PATH = CAL_DIR / "calibration_adjudication_20261214.json"

BAND_RANGES = {
    "0-10": (0, 10),
    "15-25": (15, 25),
    "30-40": (30, 40),
    "45-55": (45, 55),
    "60-70": (60, 70),
    "75-85": (75, 85),
    "90-100": (90, 100),
}


def test_calibration_freeze_has_zero_overlap_with_rc2_and_2358() -> None:
    """All 24 prospective TAM calibration lands must be disjoint from RC2 and #2358."""
    freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
    c1 = {n.casefold() for n in freeze["panels"]["C1"]["roster_names_sorted"]}
    c2 = {n.casefold() for n in freeze["panels"]["C2"]["roster_names_sorted"]}
    assert len(c1) == 12
    assert len(c2) == 12
    assert not (c1 & c2)
    assert freeze["panels"]["C1"]["order_differs"] is True
    assert freeze["panels"]["C2"]["order_differs"] is True

    excluded = set()
    with gzip.open(
        REPO / "src/commander_lab/studio/comparison.jsonl.gz", "rt", encoding="utf-8"
    ) as fh:
        for line in fh:
            row = json.loads(line)
            if row.get("name"):
                excluded.add(str(row["name"]).casefold())

    for p in (REPO / "data/research/direct_mana_lands_6p_b3_20261213").glob("*.json"):
        obj = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            for v in obj.values():
                if isinstance(v, list):
                    for item in v:
                        if isinstance(item, dict) and item.get("name"):
                            excluded.add(str(item["name"]).casefold())

    assert not ((c1 | c2) & excluded)


def test_calibration_adjudication_matches_freeze_and_fail_closed_gates() -> None:
    """Adjudication SHA-256 binding, pair agreement, directional bias, and fail-closed HOLD."""
    adj = json.loads(ADJ_PATH.read_text(encoding="utf-8"))
    expected_freeze_sha = hashlib.sha256(FREEZE_PATH.read_bytes()).hexdigest()
    assert adj["freeze_manifest_sha256"] == expected_freeze_sha
    assert adj["no_averaging"] is True
    assert adj["no_live_tierlist_or_import"] is True

    for pid, expected_verdict, expected_pair in (("C1", "PASS", 10), ("C2", "HOLD", 9)):
        panel = adj["panels"][pid]
        assert panel["seal_verification_passed"] is True
        assert panel["schema_errors"] == []
        cases = panel["cases"]
        assert len(cases) == 12
        recomputed_pass = 0
        higher_a = 0
        higher_b = 0
        for row in cases:
            ha, hb = row["H_a"], row["H_b"]
            assert type(ha) is int and ha % 5 == 0
            assert type(hb) is int and hb % 5 == 0
            lo_a, hi_a = BAND_RANGES[row["band_a"]]
            lo_b, hi_b = BAND_RANGES[row["band_b"]]
            assert lo_a <= ha <= hi_a
            assert lo_b <= hb <= hi_b
            pp = (row["band_a"] == row["band_b"]) and (abs(ha - hb) <= 5)
            assert row["pair_pass"] is pp
            if pp:
                recomputed_pass += 1
            if ha > hb:
                higher_a += 1
            elif hb > ha:
                higher_b += 1
        assert recomputed_pass == expected_pair
        assert panel["pair_agreement"]["passed"] == recomputed_pass
        assert panel["directional_bias"]["strictly_higher_a"] == higher_a
        assert panel["directional_bias"]["strictly_higher_b"] == higher_b
        assert panel["verdict"] == expected_verdict

    assert adj["overall_verdict"] == "HOLD"


def test_v23_calibration_freeze_has_zero_overlap_with_all_prior_sets() -> None:
    """All 24 v2.3 TAM calibration lands (C3/C4) must be disjoint from RC2, #2358, and C1/C2."""
    v23_freeze_path = CAL_DIR / "calibration_v23_freeze_manifest.json"
    v23_freeze = json.loads(v23_freeze_path.read_text(encoding="utf-8"))
    c3 = {n.casefold() for n in v23_freeze["panels"]["C3"]["roster_names_sorted"]}
    c4 = {n.casefold() for n in v23_freeze["panels"]["C4"]["roster_names_sorted"]}
    assert len(c3) == 12
    assert len(c4) == 12
    assert not (c3 & c4)
    assert v23_freeze["panels"]["C3"]["order_differs"] is True
    assert v23_freeze["panels"]["C4"]["order_differs"] is True

    prior_freeze = json.loads(FREEZE_PATH.read_text(encoding="utf-8"))
    excluded = {
        n.casefold()
        for pid in ("C1", "C2")
        for n in prior_freeze["panels"][pid]["roster_names_sorted"]
    }
    with gzip.open(
        REPO / "src/commander_lab/studio/comparison.jsonl.gz", "rt", encoding="utf-8"
    ) as fh:
        for line in fh:
            row = json.loads(line)
            if row.get("name"):
                excluded.add(str(row["name"]).casefold())

    for p in (REPO / "data/research/direct_mana_lands_6p_b3_20261213").glob("*.json"):
        obj = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            for v in obj.values():
                if isinstance(v, list):
                    for item in v:
                        if isinstance(item, dict) and item.get("name"):
                            excluded.add(str(item["name"]).casefold())

    assert not ((c3 | c4) & excluded)


def test_v23_calibration_adjudication_passes_two_consecutive_panels() -> None:
    """v2.3 adjudication SHA-256 binding, C3 (12/12) & C4 (11/12) PASS, no live activation."""
    v23_freeze_path = CAL_DIR / "calibration_v23_freeze_manifest.json"
    v23_adj_path = CAL_DIR / "calibration_v23_adjudication_20261214.json"
    adj = json.loads(v23_adj_path.read_text(encoding="utf-8"))
    expected_freeze_sha = hashlib.sha256(v23_freeze_path.read_bytes()).hexdigest()
    assert adj["freeze_manifest_sha256"] == expected_freeze_sha
    assert adj["no_averaging"] is True
    assert adj["no_live_tierlist_or_import"] is True
    assert adj["owner_go_required_for_live_tierlist"] is True

    for pid, expected_verdict, expected_pair in (("C3", "PASS", 12), ("C4", "PASS", 11)):
        panel = adj["panels"][pid]
        assert panel["seal_verification_passed"] is True
        assert panel["schema_errors"] == []
        cases = panel["cases"]
        assert len(cases) == 12
        recomputed_pass = 0
        higher_a = 0
        higher_b = 0
        for row in cases:
            ha, hb = row["H_a"], row["H_b"]
            assert type(ha) is int and ha % 5 == 0
            assert type(hb) is int and hb % 5 == 0
            lo_a, hi_a = BAND_RANGES[row["band_a"]]
            lo_b, hi_b = BAND_RANGES[row["band_b"]]
            assert lo_a <= ha <= hi_a
            assert lo_b <= hb <= hi_b
            pp = (row["band_a"] == row["band_b"]) and (abs(ha - hb) <= 5)
            assert row["pair_pass"] is pp
            if pp:
                recomputed_pass += 1
            if ha > hb:
                higher_a += 1
            elif hb > ha:
                higher_b += 1
        assert recomputed_pass == expected_pair
        assert panel["pair_agreement"]["passed"] == recomputed_pass
        assert panel["directional_bias"]["strictly_higher_a"] == higher_a
        assert panel["directional_bias"]["strictly_higher_b"] == higher_b
        assert higher_a < 9 and higher_b < 9
        assert panel["verdict"] == expected_verdict

    assert adj["overall_verdict"] == "PASS"
