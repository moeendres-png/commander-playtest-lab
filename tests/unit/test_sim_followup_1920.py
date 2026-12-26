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


def test_b1_progress_curve_shrinking_ci_and_not_decided_state() -> None:
    """B1: progress curve renders SVG CI band, n/budget, shrinking CI, and NOT_DECIDED label."""
    out = _run_node(
        f"""
        globalThis.StudioUI = {{ num: (v, d) => Number(v).toFixed(d || 0), numFlex: (v) => String(v) }};
        const {{ renderPairedProgressCurve }} = require({json.dumps(str(PAIRED_JS))});
        function h(tag, attrs, ...children) {{
          return {{ tag, attrs: attrs || {{}}, children: children.flat(Infinity).filter((c) => c !== null && c !== undefined) }};
        }}
        function textOf(node) {{
          if (typeof node === "string" || typeof node === "number") return String(node);
          if (!node || typeof node !== "object") return "";
          return (node.children || []).map(textOf).join(" ");
        }}
        const effectPts = [
          {{ pair: 50, difference_pp: 8.0, ci95_pp: [-4.0, 20.0] }},
          {{ pair: 100, difference_pp: 9.0, ci95_pp: [1.0, 17.0] }},
          {{ pair: 200, difference_pp: 9.5, ci95_pp: [4.0, 15.0] }},
        ];
        const widths = effectPts.map((p) => p.ci95_pp[1] - p.ci95_pp[0]);
        const treeDecided = renderPairedProgressCurve(h, effectPts, {{
          pairsDone: 200,
          pairsBudget: 400,
          thresholdPp: 2.0,
          result: {{ status: "DECIDED", answer: "ABOVE", difference_pp: 9.5 }},
        }});
        const treeNull = renderPairedProgressCurve(h, [
          {{ pair: 200, difference_pp: 0.2, ci95_pp: [-5.0, 5.4] }},
          {{ pair: 400, difference_pp: 0.1, ci95_pp: [-3.5, 3.7] }},
        ], {{
          pairsDone: 400,
          pairsBudget: 400,
          thresholdPp: 0,
          result: {{ status: "NOT_DECIDED", stop_reason: "BUDGET_EXHAUSTED" }},
        }});
        console.log(JSON.stringify({{
          shrinking: widths[0] > widths[1] && widths[1] > widths[2],
          decidedText: textOf(treeDecided),
          nullText: textOf(treeNull),
          hasSvg: JSON.stringify(treeDecided).includes('"tag":"svg"'),
        }}));
        """
    )
    assert out["shrinking"] is True
    assert out["hasSvg"] is True
    assert "n = 200 / 400 Paare" in str(out["decidedText"])
    assert "beantwortet: B besser" in str(out["decidedText"])
    assert "NOT_DECIDED (Budget erreicht)" in str(out["nullText"])


def test_b5_manual_stop_partial_and_not_decided_detection_bound() -> None:
    """B5: manual stop produces Teilergebnis + plan note; NOT_DECIDED states detection limit."""
    out = _run_node(
        f"""
        globalThis.StudioUI = {{ num: (v, d) => Number(v).toFixed(d || 0), numFlex: (v) => String(v) }};
        const {{ formatStopAndNotDecidedSummary }} = require({json.dumps(str(PAIRED_JS))});
        const stopped = formatStopAndNotDecidedSummary({{
          stopped: true,
          pairs_completed: 100,
          pairs_planned: 200,
          pairs_censored: 3,
          difference_ci95_pp: [-2.5, 7.5],
        }});
        const notDecided = formatStopAndNotDecidedSummary({{
          status: "NOT_DECIDED",
          stop_reason: "BUDGET_EXHAUSTED",
          pairs_completed: 200,
          pairs_planned: 200,
          pairs_censored: 1,
          detectable_difference_pp: 6.4,
          difference_ci95_pp: [-3.1, 3.3],
        }});
        console.log(JSON.stringify({{ stopped, notDecided }}));
        """
    )
    stopped = out["stopped"]
    not_decided = out["notDecided"]
    assert isinstance(stopped, dict)
    assert stopped["title"] == "Gestoppt — Teilergebnis"
    assert stopped["note"] == "keine Entscheidung nach Plan-Regel"
    assert stopped["historyBadge"] == "Teilergebnis"
    assert "100 / 200 Paare" in str(stopped["countsText"])
    assert isinstance(not_decided, dict)
    assert "Effekte unter 6.4 pp waren mit diesem Budget nicht nachweisbar" in str(
        not_decided["note"]
    )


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
