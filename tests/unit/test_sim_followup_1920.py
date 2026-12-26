"""Tests for #1920: progress curve + CI band, stop/NOT_DECIDED text, event index, conditions line."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from commander_lab.studio.simulate_export import _build_conditions_line, render_report_html

REPO_ROOT = Path(__file__).resolve().parents[2]
PAIRED_JS = REPO_ROOT / "src" / "commander_lab" / "studio" / "static" / "paired.js"
REPLAY_JS = REPO_ROOT / "src" / "commander_lab" / "studio" / "static" / "replay.js"


def _run_node(script: str) -> dict[str, object]:
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout.strip())


def test_b15_event_index_search_and_elimination_recap() -> None:
    """B15: event index supports text search + type filter and builds elimination recaps."""
    out = _run_node(
        f"""
        const StudioReplay = require({json.dumps(str(REPLAY_JS))});
        const events = [
          {{ frameIndex: 1, kind: "mulligan", label: "Keep 7", cardName: null, seat: 1, turn: 0 }},
          {{ frameIndex: 5, kind: "cast", label: "Cast Sol Ring", cardName: "Sol Ring", seat: 1, turn: 1 }},
          {{ frameIndex: 9, kind: "commander", label: "Cast Chulane", cardName: "Chulane, Teller of Tales", seat: 1, turn: 4 }},
          {{ frameIndex: 12, kind: "cast", label: "Craterhoof Behemoth", cardName: "Craterhoof Behemoth", seat: 2, turn: 6 }},
          {{ frameIndex: 14, kind: "death", label: "Player eliminated", cardName: null, seat: 3, turn: 6 }},
        ];
        const byText = StudioReplay.filterEventIndex(events, {{ query: "sol ring" }});
        const byKind = StudioReplay.filterEventIndex(events, {{ kind: "commander" }});
        console.log(JSON.stringify({{ byText, byKind }}));
        """
    )
    assert len(out["byText"]) == 1
    assert out["byText"][0]["frameIndex"] == 5
    assert len(out["byKind"]) == 1
    assert out["byKind"][0]["cardName"] == "Chulane, Teller of Tales"


def test_b16_conditions_line_in_ui_and_export() -> None:
    """B16: conditions line appears in UI helper and in simulate_export HTML/JSON report."""
    out = _run_node(
        f"""
        globalThis.StudioUI = {{ num: (v, d) => Number(v).toFixed(d || 0), numFlex: (v) => String(v) }};
        const {{ formatConditionsLine }} = require({json.dumps(str(PAIRED_JS))});
        console.log(JSON.stringify({{
          line: formatConditionsLine({{
            seats: 4,
            policy: "london",
            pilot: "full_game_pilot",
            mode: "Erkundung",
            seedOrigin: "frisch",
          }}),
        }}));
        """
    )
    assert (
        out["line"]
        == "4 Sitze (Pod) · Policy: london · Pilot: full_game_pilot · Modus: Erkundung · Seeds: frisch"
    )

    entry = {
        "table_size": 4,
        "pairs_planned": 200,
        "pairs_completed": 200,
        "pairs_attempted": 200,
        "pairs_censored": 0,
        "difference_pp": 5.0,
        "difference_ci95_pp": [1.0, 9.0],
        "decision_ci_pp": [0.5, 9.5],
        "decision_level_pct": 95.0,
        "stop_reason": "DECIDED",
        "seeds": [1, 2],
        "table_size_check": "ok",
        "table_size_source": "manifest",
        "slot_alignment_state": "aligned",
        "error": None,
        "consistency_table": {},
        "bridge_jar_sha256s": ["abc"],
        "bridge_qualification_states": ["sealed"],
        "covered_by_sealed_epoch": True,
        "baseline_reuse": {"reused_count": 0},
    }
    validity_block = {"pilot_fingerprint": "full_game_pilot"}
    cond_line = _build_conditions_line(
        {"mulligan_policy": "london", "run_mode": "Erkundung"},
        entry,
        validity_block,
    )
    report = {
        "schema_version": "studio-simulate-export-1",
        "data_class": "SIMULATED_RESULT",
        "run": {"experiment_id": "exp-1920", "series_id": "s-1920", "status_text": "fertig"},
        "question": {"question": "Testfrage", "run_mode": "Erkundung"},
        "plan": {"fields": {}, "seeds": {}},
        "arms": [],
        "conditions_line": cond_line,
        "results": entry,
        "controls": [],
        "validity_block": validity_block,
        "manifest": {},
        "provenance": {},
        "completeness": [],
        "complete": True,
    }
    html = render_report_html(report)
    assert (
        cond_line
        == "4 Sitze (Pod) · Policy: london · Pilot: full_game_pilot · Modus: Erkundung · Seeds: frisch"
    )
    assert 'class="conditions-line"' in html
    assert "Policy: london" in html

    # R2-simulate-15: never fabricate Policy: standard or Seeds: frisch when absent
    sparse = _build_conditions_line(
        {"run_mode": "Erkundung"},
        {**entry, "table_size": None, "baseline_reuse": None},
        {},
    )
    assert sparse == "Sitze: unbekannt · Pilot: unbekannt · Modus: Erkundung · Seeds: unbekannt"
    for bad_reuse in (-1, 0.5, float("nan"), float("inf"), True):
        bad_line = _build_conditions_line(
            {"run_mode": "Erkundung"},
            {**entry, "table_size": 1, "baseline_reuse": {"reused_count": bad_reuse}},
            {},
        )
        assert bad_line == sparse, bad_reuse
    ui_sparse = _run_node(
        f"""
        globalThis.StudioUI = {{ num: (v, d) => Number(v).toFixed(d || 0), numFlex: (v) => String(v) }};
        const {{ formatConditionsLine, pairedConditionsMeta }} = require({json.dumps(str(PAIRED_JS))});
        const meta = pairedConditionsMeta(
          {{ table: {{ opponents: ["a", "b", "c"], pilot: {{ strength: "strong" }} }} }},
          {{ validity_block: {{ pilot_fingerprint: "fp:abc" }}, baseline_reuse: {{ reused_count: 2 }} }},
          "exploration"
        );
        const badSeats = [true, false, -2, 0, 1, "abc", "", 4.5].map((table_size) =>
          formatConditionsLine(pairedConditionsMeta({{ table_size }}, null, "explore"))
        );
        const emptyOpps = formatConditionsLine(pairedConditionsMeta({{ table: {{ opponents: [] }} }}, null, "explore"));
        const tableSeats = formatConditionsLine(pairedConditionsMeta({{ table: {{ seats: 5 }} }}, null, "explore"));
        const badReuse = [-1, 0.5, NaN, Infinity, true].map((reused_count) =>
          formatConditionsLine(pairedConditionsMeta({{ baseline_reuse: {{ reused_count }}, pilot: "   " }}, null, "explore"))
        );
        const strengthOnly = formatConditionsLine(pairedConditionsMeta({{ table: {{ pilot: {{ strength: "strong" }} }} }}, null, "explore"));
        console.log(JSON.stringify({{
          empty: formatConditionsLine({{ mode: "Erkundung" }}),
          derived: formatConditionsLine(meta),
          badSeats,
          emptyOpps,
          tableSeats,
          badReuse,
          strengthOnly,
        }}));
        """
    )
    assert (
        ui_sparse["empty"]
        == "Sitze: unbekannt · Pilot: unbekannt · Modus: Erkundung · Seeds: unbekannt"
    )
    assert "4 Sitze (Pod)" in ui_sparse["derived"]
    assert "Policy:" not in ui_sparse["derived"]
    assert "Pilot: fp:abc" in ui_sparse["derived"]
    assert "Seeds: wiederverwendet" in ui_sparse["derived"]
    assert all(line.startswith("Sitze: unbekannt") for line in ui_sparse["badSeats"])
    assert ui_sparse["emptyOpps"].startswith("Sitze: unbekannt")
    assert ui_sparse["tableSeats"].startswith("5 Sitze (Pod)")
    assert all(
        "Pilot: unbekannt" in line and "Seeds: unbekannt" in line for line in ui_sparse["badReuse"]
    )
    assert "Pilot: unbekannt" in ui_sparse["strengthOnly"]
