"""Tests for EFF-23 P0/P1/P2 interrupt routing, Decision Cards, and pre-flight (#1976)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_handoff():
    spec = importlib.util.spec_from_file_location(
        "handoff_1976", ROOT / "scripts/handoff_packet.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hp = _load_handoff()


def test_classify_interrupt_routes_p0_p1_p2() -> None:
    assert hp.classify_interrupt(invariant_breach=True) == "P0"
    assert hp.classify_interrupt(security_defect=True) == "P0"
    assert hp.classify_interrupt(consecutive_429=2) == "P0"
    assert hp.classify_interrupt(one_way_door=True) == "P1"
    assert hp.classify_interrupt(needs_owner_decision=True) == "P1"
    assert hp.classify_interrupt() == "P2"


def test_decision_card_validation_enforces_150_word_limit() -> None:
    valid_card = {
        "decision_id": "D-101",
        "blocked_lanes": ["#1703"],
        "options": ["A: 22a migration", "B: defer"],
        "recommendation": "A",
        "reversibility": "1-way",
        "summary": "Migrate exported snapshot cleanly.",
    }
    assert hp.validate_decision_card(valid_card) == []

    too_long = dict(valid_card, summary=" ".join(["word"] * 160))
    errors = hp.validate_decision_card(too_long)
    assert any("150 words" in e for e in errors)


def test_preflight_issue_and_routing_doc() -> None:
    doc = (ROOT / "docs/workflow/interrupt_routing.md").read_text(encoding="utf-8")
    assert "P0" in doc and "P1" in doc and "P2" in doc
    ok = hp.preflight_issue(title="Add test", body="Abnahme:\n- [ ] works")
    assert ok["ready"] is True
    blocked = hp.preflight_issue(
        title="Schema change",
        body="Abnahme:\n- [ ] works",
        unresolved_one_way_doors=["sqlite_schema"],
    )
    assert blocked["ready"] is False
    assert blocked["route"] == "P1"
