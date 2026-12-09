"""Tests for SIMULATE history comparison view and parallel coordinates (#1930)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    proc = subprocess.run(
        [node, "-e", script], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    return proc.stdout.strip()


def test_compare_runs_highlights_single_diff_and_warns_on_incompatible() -> None:
    script = """
    const cmp = require('./src/commander_lab/studio/static/run_compare.js');
    function h(tag, attrs, ...children) {
      const el = { tag, attrs: attrs || {}, children: [] };
      for (const c of children.flat(Infinity)) {
        if (c == null || c === false) continue;
        el.children.push(typeof c === 'string' || typeof c === 'number' ? String(c) : c);
      }
      return el;
    }
    function textOf(node) {
      if (typeof node === 'string') return node;
      return (node.children || []).map(textOf).join(' ');
    }

    const r1 = {
      series_id: 's-1',
      run_mode: 'decide',
      table_size: 4,
      policy_version: 'v1',
      pilot_fingerprint: 'pilot-a',
      bridge_jar_sha256: 'jar-a',
      budget_pairs: 40,
      result: { pairs_completed: 40, difference_pp: 4.5, stop_reason: 'threshold' }
    };
    const r2 = {
      series_id: 's-2',
      run_mode: 'decide',
      table_size: 6,
      policy_version: 'v1',
      pilot_fingerprint: 'pilot-a',
      bridge_jar_sha256: 'jar-a',
      budget_pairs: 40,
      result: { pairs_completed: 40, difference_pp: 1.2, stop_reason: 'budget' }
    };
    const sameEnv = cmp.compareRuns([r1, r2]);
    if (sameEnv.warning !== null) throw new Error('unexpected warning: ' + sameEnv.warning);
    if (sameEnv.differing_params.length !== 1 || sameEnv.differing_params[0] !== 'seats') {
      throw new Error('expected only seats diff, got ' + JSON.stringify(sameEnv.differing_params));
    }

    const r3 = {
      ...r2,
      series_id: 's-3',
      pilot_fingerprint: 'pilot-b',
      policy_version: 'v2'
    };
    const incompat = cmp.compareRuns([r1, r3]);
    if (!incompat.warning || !incompat.warning.includes('nicht ohne Weiteres vergleichbar:')) {
      throw new Error('missing incompatibility warning');
    }
    if (!incompat.warning.includes('Pilot') || !incompat.warning.includes('Policy')) {
      throw new Error('warning must name differing fields: ' + incompat.warning);
    }

    const panel = cmp.renderComparePanel(h, [r1, r3], { axes: ['seats', 'budget', 'delta_pp'], showPlot: false });
    const txt = textOf(panel);
    if (!txt.includes('nicht ohne Weiteres vergleichbar:')) throw new Error('panel missing warning');
    console.log('OK');
    """
    assert _run_node(script) == "OK"


def test_parallel_coordinates_svg_with_three_runs_and_selectable_axes() -> None:
    script = """
    const cmp = require('./src/commander_lab/studio/static/run_compare.js');
    function h(tag, attrs, ...children) {
      const el = { tag, attrs: attrs || {}, children: [] };
      for (const c of children.flat(Infinity)) {
        if (c == null || c === false) continue;
        el.children.push(typeof c === 'string' || typeof c === 'number' ? String(c) : c);
      }
      return el;
    }
    const runs = [
      { series_id: 'a', run_mode: 'decide', lands: 36, table_size: 4, policy_version: 'v1', budget_pairs: 40, result: { difference_pp: 3.1, stop_reason: 'threshold' } },
      { series_id: 'b', run_mode: 'decide', lands: 38, table_size: 4, policy_version: 'v1', budget_pairs: 40, result: { difference_pp: 5.4, stop_reason: 'threshold' } },
      { series_id: 'c', lands: 40, table_size: 6, policy_version: 'v2', budget_pairs: 40, result: { difference_pp: -1.0, stop_reason: 'budget' } }
    ];
    const svg = cmp.buildParallelCoords(runs, ['lands', 'seats', 'policy', 'delta_pp'], { h });
    if (!svg || svg.tag !== 'svg') throw new Error('expected svg node');
    const lines = svg.children.filter((c) => c.tag === 'line');
    const polylines = svg.children.filter((c) => c.tag === 'polyline');
    if (lines.length !== 4) throw new Error('expected 4 axis lines, got ' + lines.length);
    if (polylines.length !== 3) throw new Error('expected 3 run polylines, got ' + polylines.length);
    if (polylines[0].attrs.class !== 'compare-line-answered') throw new Error('expected answered class');
    if (polylines[2].attrs.class !== 'compare-line-open') throw new Error('expected open class');
    console.log('OK');
    """
    assert _run_node(script) == "OK"


def test_index_html_loads_run_compare_before_paired() -> None:
    html = (REPO_ROOT / "src/commander_lab/studio/static/index.html").read_text(encoding="utf-8")
    assert html.index('src="run_compare.js"') < html.index('src="paired.js"')
    data = json.loads((REPO_ROOT / "tests/pytest_shard_weights.json").read_text(encoding="utf-8"))
    assert "tests/unit/test_sim_history_compare_1930.py" in data["files"]


def test_descriptive_runs_use_descriptive_intervals_without_a_verdict() -> None:
    script = """
    const cmp = require('./src/commander_lab/studio/static/run_compare.js');
    const mission = require('./src/commander_lab/studio/static/missioncontrol.js');
    const result = {
      answer: 'ABOVE', difference_pp: 20, decision_ci_pp: [15, 30],
      difference_ci95_pp: [7, 42], answered: true,
    };
    const out = {};
    for (const mode of ['decide', 'estimate', 'explore', 'unknown']) {
      const job = {
        status: 'completed', series_id: 'p-' + mode, seed_plan: mode === 'unknown' ? {purpose: 'confirmation'} : {run_mode: mode}, result,
        interim: result, interim_comparison: mode === 'unknown' ? null : result,
      };
      const compared = cmp.extractRunSummary(job);
      const live = mission.missionPairedDelta(job);
      out[mode] = [
        compared.answered, compared.ci_pp, mission.missionRecentPairedModel(job).answer,
        live.kind, live.intervalPp,
      ];
    }
    console.log(JSON.stringify(out));
    """
    assert json.loads(_run_node(script)) == {
        "decide": [True, [15, 30], "ABOVE", "look", [15, 30]],
        "estimate": [False, [7, 42], None, "descriptive", [7, 42]],
        "explore": [False, [7, 42], None, "descriptive", [7, 42]],
        "unknown": [False, [7, 42], None, "descriptive", [7, 42]],
    }


def test_compare_draws_answered_lines_for_canonical_decide_results_only() -> None:
    script = """
    const cmp = require('./src/commander_lab/studio/static/run_compare.js');
    function h(tag, attrs, ...children) {
      return { tag, attrs, children: children.flat(Infinity) };
    }
    const result = {
      schema: 'studio-paired-comparison-1', data_class: 'SIMULATED_RESULT',
      status: 'DECIDED', answer: 'ABOVE', stop_reason: 'DECIDED_ABOVE',
      pairs_completed: 16, difference_pp: 20,
      decision_ci_pp: [15, 30], difference_ci95_pp: [7, 42],
    };
    const decide = {
      status: 'completed', series_id: 'above', budget_pairs: 24,
      seed_plan: {run_mode: 'decide', player_count: 6}, result,
    };
    const items = [
      decide,
      {...decide, series_id: 'below', result: {
        ...result, answer: 'NOT_ABOVE', stop_reason: 'DECIDED_NOT_ABOVE',
        difference_pp: -20, decision_ci_pp: [-30, -15], difference_ci95_pp: [-42, -7],
      }},
      {...decide, series_id: 'exhausted', result: {
        ...result, status: 'NOT_DECIDED', answer: null, stop_reason: 'BUDGET_EXHAUSTED',
      }},
      {...decide, series_id: 'incomplete', result: {...result, answer: null}},
      {...decide, series_id: 'unknown', seed_plan: {player_count: 6}},
      ...['estimate', 'explore'].map(run_mode => ({
        ...decide, series_id: run_mode, seed_plan: {run_mode, player_count: 6},
      })),
    ];
    const svg = cmp.buildParallelCoords(items, ['seats', 'budget', 'delta_pp'], {h});
    const lines = svg.children.filter(node => node.tag === 'polyline');
    console.log(JSON.stringify(items.map((item, index) => {
        const {id, mode, answered, ci_pp} = cmp.extractRunSummary(item);
        return [id, mode, answered, ci_pp, lines[index].attrs.class];
    })));
    """
    assert json.loads(_run_node(script)) == [
        ["above", "decide", True, [15, 30], "compare-line-answered"],
        ["below", "decide", True, [-30, -15], "compare-line-answered"],
        ["exhausted", "decide", False, [15, 30], "compare-line-open"],
        ["incomplete", "decide", False, [15, 30], "compare-line-open"],
        ["unknown", "Unknown", False, [7, 42], "compare-line-open"],
        ["estimate", "estimate", False, [7, 42], "compare-line-open"],
        ["explore", "explore", False, [7, 42], "compare-line-open"],
    ]
