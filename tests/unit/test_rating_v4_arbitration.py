"""Tests for the blind arbitration tooling of Rating v4 Final (Refs #2108)."""

from __future__ import annotations

import importlib.util
import json
import random
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "analysis" / "rating_v4_arbitration.py"
ARB = ROOT / "data/research/chulane_rubric_v4_20261204/final/fullrun/fullrun_arbitration"
_spec = importlib.util.spec_from_file_location("rating_v4_arbitration", SCRIPT)
assert _spec is not None and _spec.loader is not None
arb = importlib.util.module_from_spec(_spec)
sys.modules["rating_v4_arbitration"] = arb
_spec.loader.exec_module(arb)


def _verdict(i: int, **kw: Any) -> dict[str, Any]:
    v: dict[str, Any] = {
        "rating": i,
        "error_found": False,
        "error_type": "none",
        "affects_criteria": [],
        "source": "",
        "source_quote": "",
        "rating_quote": "",
        "explanation": "",
    }
    v.update(kw)
    return v


def _record(**flag: dict[str, Any]) -> dict[str, Any]:
    return {
        "oracle_id": "x",
        "verdicts": [_verdict(i, **flag.get(str(i), {})) for i in (1, 2, 3)],
        "dispute_kind": "taste",
        "summary": "s",
    }


def test_split_groups_never_exceeds_ten_and_is_deterministic() -> None:
    oids = [f"o{i}" for i in range(13)]
    g1 = arb.split_groups(oids, random.Random(arb.SEED))
    g2 = arb.split_groups(oids, random.Random(arb.SEED))
    assert g1 == g2
    assert all(len(g) <= arb.GROUP_MAX for g in g1)
    assert sorted(x for g in g1 for x in g) == sorted(oids)
    assert len(arb.split_groups([f"o{i}" for i in range(10)], random.Random(1))) == 1
    assert len(arb.split_groups([f"o{i}" for i in range(11)], random.Random(1))) == 2


def test_validate_record_accepts_clean_and_rejects_inconsistent() -> None:
    assert arb.validate_record(_record(), "t") == []
    flagged = {
        "2": {
            "error_found": True,
            "error_type": "rule_error",
            "affects_criteria": ["K3"],
            "source": "card_text",
            "source_quote": "a",
            "rating_quote": "b",
            "explanation": "e",
        }
    }
    assert arb.validate_record(_record(**flagged), "t") == []
    no_quote = {"2": {**flagged["2"], "source_quote": ""}}
    assert arb.validate_record(_record(**no_quote), "t")
    stray = {"1": {"affects_criteria": ["K1"]}}
    assert arb.validate_record(_record(**stray), "t")
    bad_type = {"3": {**flagged["2"], "error_type": "none"}}
    assert arb.validate_record(_record(**bad_type), "t")
    rec = _record()
    rec["verdicts"].pop()
    assert arb.validate_record(rec, "t")


def test_proposal_requires_verbatim_quotes_and_material_error() -> None:
    def rec(flag: dict[str, Any], checks: list[dict[str, Any]]) -> dict[str, Any]:
        return {"output": _record(**flag), "checks": checks}

    err = {
        "error_found": True,
        "error_type": "text_misread",
        "affects_criteria": ["K1"],
        "source": "card_text",
        "source_quote": "a",
        "rating_quote": "b",
        "explanation": "e",
    }
    ok = {"source_quote_verbatim": True, "rating_quote_verbatim": True}
    bad = {"source_quote_verbatim": False, "rating_quote_verbatim": True}
    none = {"source_quote_verbatim": None, "rating_quote_verbatim": None}
    assert arb.propose(rec({}, [none, none, none]))["proposal"] == "keep"
    assert arb.propose(rec({"2": err}, [none, ok, none])) == {
        "proposal": "drop",
        "slot": 2,
        "flagged_slots": [2],
    }
    assert arb.propose(rec({"2": err}, [none, bad, none]))["proposal"] == "keep"
    immaterial = {"2": {**err, "affects_criteria": []}}
    assert arb.propose(rec(immaterial, [none, ok, none]))["proposal"] == "keep"
    assert arb.propose(rec({"1": err, "3": err}, [ok, none, ok]))["proposal"] == "manual"


def test_norm_quote_matches_evaluator_normalisation() -> None:
    assert arb.norm_quote("It\u2019s  a\u2014test") == "it's a-test"


@pytest.mark.skipif(not ARB.is_dir(), reason="arbitration inputs not committed")
def test_frozen_arbitration_inputs_are_consistent() -> None:
    inputs = ARB / "arbitration_inputs"
    manifest = json.loads((inputs / "manifest_arbitration.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == arb.SCHEMA_MANIFEST
    assert len(manifest["cards"]) == 13
    assert sum(g["n_cards"] for g in manifest["groups"]) == 13
    assert all(g["n_cards"] <= arb.GROUP_MAX for g in manifest["groups"])
    for g in manifest["groups"]:
        assert arb.sha256_file(inputs / g["file"]) == g["sha256"]
        lines = arb.read_jsonl(inputs / g["file"])
        assert [x["oracle_id"] for x in lines] == g["oracle_ids"]
        for line in lines:
            assert [r["rating"] for r in line["ratings"]] == [1, 2, 3]
    for info in manifest["cards"].values():
        assert sorted(info["slot_to_rater"].values()) == ["R1", "R2", "R3"]
    names = {c["card"] for c in manifest["cards"].values()}
    assert set(arb.EXTENSION_CARDS) <= names
    sel = [c for c in manifest["cards"].values() if c["selection"] == "spannweite_pre>=15"]
    assert len(sel) == 11
    assert all(c["spannweite_pre"] >= 15 for c in sel)
    assert (
        arb.sha256_file(inputs / arb.GUIDE_NAME)
        == "5b245ed5c3077780bdac168e414409bd49708ef8b32c2cd2f3058d98fd3ec4c7"
    )
