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
    if (sameEnv.warning !== 'nicht ohne Weiteres vergleichbar: Sitze') {
      throw new Error('expected table-size warning: ' + sameEnv.warning);
    }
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


def test_the_compare_page_loads_run_compare_before_paired() -> None:
    html = (REPO_ROOT / "src/commander_lab/studio/static/vergleich.html").read_text(
        encoding="utf-8"
    )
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


def test_paired_api_comparison_checks_recorded_provenance_and_table_size(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from commander_lab.studio.paired_series import SCHEMA_PAIRED_JOB
    from commander_lab.studio.web import create_app

    def paired(
        label: str, seats: int | None, policies: list[str], pilot: str | None, jars: list[str]
    ) -> dict[str, object]:
        result = {
            "schema": "studio-paired-comparison-1",
            "data_class": "SIMULATED_RESULT",
            "status": "NOT_DECIDED",
            "pairs_completed": 24,
            "difference_pp": 2.5,
            "decision_policies": policies,
            "bridge_jar_sha256s": jars,
        }
        validity = {"pilot_fingerprint": pilot or "unbekannt"}
        return {
            "schema": SCHEMA_PAIRED_JOB,
            "series_id": f"paired-{label}",
            "status": "completed",
            "budget_pairs": 24,
            "seed_plan": {"player_count": seats, "seats_per_seed": 1, "run_mode": "estimate"},
            # Older launch data can also appear alongside measured provenance; it must not
            # replace an explicit empty/mixed set of observed bridge hashes.
            "bridge_jar_sha256": "a" * 64,
            "validity_block": validity,
            "result": {**result, "validity_block": validity},
        }

    jar, other_jar = "a" * 64, "b" * 64
    games = tmp_path / "games"
    games.mkdir()
    for payload in (
        paired("8-a", 8, ["policy-v1"], "fp-a", [jar]),
        paired("8-b", 8, ["policy-v2"], "fp-b", [jar]),
        paired("8-equal", 8, ["policy-v1"], "fp-a", [jar]),
        paired("8-bridge", 8, ["policy-v1"], "fp-a", [other_jar]),
        paired("6-a", 6, ["policy-v1"], "fp-a", [jar]),
        paired("7-a", 7, ["policy-v1"], "fp-a", [jar]),
        paired("legacy-a", None, [], None, []),
        paired("legacy-b", None, [], None, []),
        paired("mixed-a", 8, ["policy-v2", "policy-v1"], "fp-b, fp-a", [other_jar, jar]),
        paired("mixed-b", 8, ["policy-v1", "policy-v2"], "fp-a, fp-b", [jar, other_jar]),
    ):
        (games / f"{payload['series_id']}.paired.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )
    with TestClient(create_app(tmp_path), headers={"X-Studio": "1"}) as client:
        response = client.get("/api/simulations/paired")
    assert response.status_code == 200
    assert len(response.json()) == 10
    script = """
    const items = Object.fromEntries(PAYLOAD.map(i => [i.series_id.slice(7), i]));
    const cmp = require('./src/commander_lab/studio/static/run_compare.js');
    function h(tag, attrs, ...children) {
      return { tag, attrs, children: children.flat(Infinity) };
    }
    const compare = (...labels) => cmp.compareRuns(labels.map(label => items[label]));
    const different = compare('8-a', '8-b');
    const equal = compare('8-a', '8-equal');
    const bridge = compare('8-a', '8-bridge');
    const sizes = compare('6-a', '7-a', '8-a');
    const unknown = compare('legacy-a', 'legacy-b');
    const partial = compare('legacy-a', '8-a');
    const mixed = compare('mixed-a', 'mixed-b');
    const chart = cmp.buildParallelCoords([items['8-a'], items['legacy-a']], ['budget', 'delta_pp'], {h});
    console.log(JSON.stringify({
      different: [different.differing_params, different.incompatible_fields, different.warning],
      recorded: different.runs.map(r => [r.policy, r.pilot, r.bridge]),
      equal: [equal.differing_params, equal.warning],
      bridge: [bridge.incompatible_fields, bridge.runs.map(r => r.bridge)],
      sizes: [sizes.runs.map(r => r.seats), sizes.incompatible_fields, sizes.warning],
      unknown: [unknown.differing_params, unknown.unknown_fields, unknown.warning],
      unknownRow: unknown.rows.find(r => r.key === 'pilot').values,
      partial: [partial.incompatible_fields, partial.unknown_fields, partial.warning],
      mixed: [mixed.differing_params, mixed.mixed_fields, mixed.warning],
      mixedNormalized: mixed.runs.map(r => [r.policy, r.pilot, r.bridge]),
      plotted: chart.children.filter(n => n.tag === 'polyline').map(n => n.attrs['data-run-id']),
      strategyOnly: cmp.extractRunSummary({pilot_strategy: 'balanced'}).pilot,
    }));
    """.replace("PAYLOAD", json.dumps(response.json()))
    data = json.loads(_run_node(script))
    assert data["different"] == [
        ["policy", "pilot"],
        ["Policy", "Pilot"],
        "nicht ohne Weiteres vergleichbar: Policy, Pilot",
    ]
    assert data["recorded"] == [["policy-v1", "fp-a", jar], ["policy-v2", "fp-b", jar]]
    assert data["equal"] == [[], None]
    assert data["bridge"] == [["Bridge"], [jar, other_jar]]
    assert data["sizes"] == [
        [6, 7, 8],
        ["Sitze"],
        "nicht ohne Weiteres vergleichbar: Sitze",
    ]
    missing = ["Sitze", "Policy", "Pilot", "Bridge"]
    missing_warning = "nicht ohne Weiteres vergleichbar: Unbekannt: Sitze, Policy, Pilot, Bridge"
    assert data["unknown"] == [[], missing, missing_warning]
    assert data["partial"] == [[], missing, missing_warning]
    assert data["unknownRow"] == ["Unbekannt", "Unbekannt"]
    assert data["mixed"] == [
        [],
        ["Policy", "Pilot", "Bridge"],
        "nicht ohne Weiteres vergleichbar: Gemischt: Policy, Pilot, Bridge",
    ]
    assert (
        data["mixedNormalized"]
        == [["policy-v1, policy-v2", "fp-a, fp-b", f"{jar}, {other_jar}"]] * 2
    )
    assert data["plotted"] == ["paired-8-a", "paired-legacy-a"]
    assert data["strategyOnly"] is None


def _recorded_provenance_runs() -> dict:
    from commander_lab.studio.card_outcomes import GameExposure
    from commander_lab.studio.paired_comparison import _summarize, pair_exposures

    def paired(label: str) -> dict:
        exposures: list[GameExposure] = []
        for arm in ("base", "variant"):
            differing = arm == "variant"
            winner = 1 if differing else 2
            exposures.append(
                {
                    "game_id": f"{label}-{arm}",
                    "seed": 2213,
                    "engine_commit": "f" * 40,
                    "bridge_jar_sha256": None
                    if differing and label == "partial-bridge"
                    else "a" * 64,
                    "pilot": "legacy-version"
                    if differing and label == "mixed-pilot"
                    else "current",
                    "pilot_fingerprint": None if differing and label == "mixed-pilot" else "b" * 64,
                    "decision_policy": None if differing and label == "unreported-policy" else "p1",
                    "table_size": 8,
                    "winner_seats": [winner],
                    "seats": [
                        {
                            "seat": seat,
                            "deck_id": arm if seat == 1 else f"opponent-{seat}",
                            "commanders": [],
                            "first_dealt_hand": None,
                            "mulligans_taken": 0,
                            "seen_by_own_turn_3": [],
                            "result": "win" if seat == winner else "loss",
                            "win_credit": float(seat == winner),
                        }
                        for seat in range(1, 9)
                    ],
                }
            )
        pairs, *unpaired = pair_exposures(exposures, base_deck_id="base", variant_deck_id="variant")
        assert len(pairs) == 1
        assert unpaired == [0, 0, 0]
        result, _ = _summarize(
            pairs,
            exposures=exposures,
            base_deck_id="base",
            variant_deck_id="variant",
            threshold_pp=0.0,
            significance_level=0.05,
            alpha=0.05,
            allow_mixed=True,
            series=True,
        )
        return {
            "series_id": label,
            "status": "completed",
            "seed_plan": {"player_count": 8, "run_mode": "estimate"},
            "budget_pairs": 8,
            "result": result,
        }

    return {
        label: paired(label)
        for label in ("complete", "partial-bridge", "mixed-pilot", "unreported-policy")
    }


@pytest.mark.parametrize(
    ("label", "incomplete", "mixed", "warning"),
    [
        ("partial-bridge", ["Bridge"], [], "Unvollständig: Bridge"),
        ("mixed-pilot", [], ["Pilot"], "Gemischt: Pilot"),
        ("unreported-policy", [], [], None),
    ],
)
def test_comparison_respects_aggregate_provenance_markers(
    label: str, incomplete: list[str], mixed: list[str], warning: str | None
) -> None:
    runs = _recorded_provenance_runs()
    complete, comparison = runs["complete"], runs[label]
    actual = comparison["result"]
    full = complete["result"]
    assert actual["bridge_jar_sha256s"] == full["bridge_jar_sha256s"] == ["a" * 64]
    assert (
        actual["validity_block"]["pilot_fingerprint"]
        == full["validity_block"]["pilot_fingerprint"]
        == "b" * 64
    )
    assert actual["decision_policies"] == full["decision_policies"] == ["p1"]
    if label == "partial-bridge":
        assert "some paired games carry no bridge jar sha256" in actual["warnings"]
    elif label == "mixed-pilot":
        assert actual["pilots"] == [f"fp:{'b' * 64}", "legacy-version"]
        assert any(w.startswith("mixed pilot versions pooled: ") for w in actual["warnings"])
    else:
        assert actual["warnings"] == [
            "table size 8 is outside the 4-seat sealed qualification range "
            "(SIMULATED_RESULT only; not covered by the sealed epoch)"
        ]  # no completeness marker for a partially recorded policy
    script = """
    const items = PAYLOAD;
    const cmp = require('./src/commander_lab/studio/static/run_compare.js');
    function h(tag, attrs, ...children) {return {tag, attrs, children: children.flat(Infinity)};}
    const axes = ['seats', 'budget', 'delta_pp'];
    const panel = cmp.renderComparePanel(h, items, {axes, showPlot:true});
    const result = cmp.compareRuns(items);
    const warning = panel.children.find(x => x.attrs?.class === 'note compare-warning');
    console.log(JSON.stringify({
      incomplete: result.incomplete_fields || [], mixed: result.mixed_fields,
      warning: warning?.children[0] ?? null, incompatible: result.incompatible_fields,
      unknown: result.unknown_fields, proven: result.runs.map(r => [r.policy, r.pilot, r.bridge]),
      plotted: cmp.buildParallelCoords(items, axes, {h}).children
        .filter(node => node.tag === 'polyline').map(node => node.attrs['data-run-id']),
    }));
    """.replace("PAYLOAD", json.dumps([complete, comparison]))
    out = json.loads(_run_node(script))
    assert out == {
        "incomplete": incomplete,
        "mixed": mixed,
        "warning": f"nicht ohne Weiteres vergleichbar: {warning}" if warning else None,
        "incompatible": [],
        "unknown": [],
        "proven": [["p1", "b" * 64, "a" * 64]] * 2,
        "plotted": ["complete", label],
    }
