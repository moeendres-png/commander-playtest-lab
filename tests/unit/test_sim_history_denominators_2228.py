"""Saved paired-run counts from the native API and the real comparison renderer (#2228)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import web
from commander_lab.studio.paired_comparison import MAX_BUDGET_PAIRS
from commander_lab.studio.paired_series import SCHEMA_PAIRED_JOB

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"

_RENDER = """
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const [root, language] = process.argv.slice(1);
const document = { documentElement: { dataset: {} }, addEventListener() {} };
const localStorage = { getItem(key) { return key === 'studio.workspace.language' ? language : null; } };
const context = vm.createContext({ document, localStorage, window: {}, state: { tab: 'sim' } });
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8');
// Exercise the real renderDeck pane stamp; SIMULATE deliberately keeps legacy numeric formatting.
const stampPane = read('app.js').split('\\n').find((line) =>
  line.includes('document.documentElement.dataset.studioPane = '));
assert.ok(stampPane);
vm.runInContext(stampPane, context);
assert.equal(document.documentElement.dataset.studioPane, 'simulate');
vm.runInContext(['workspace_locale.js', 'ui.js', 'run_compare.js'].map(read).join('\\n')
  + '\\nthis.compare = StudioRunCompare;', context);
assert.equal(document.documentElement.lang, language);
const cmp = context.compare;
const items = JSON.parse(fs.readFileSync(0, 'utf8'));
const h = (tag, attrs, ...children) => ({ tag, attrs, children: children.flat(Infinity) });
const view = cmp.renderComparePanel(h, items, {axes: ['seats', 'budget', 'delta_pp']}, () => {});
const table = view.children.find((n) => n?.attrs?.class === 'table-wrap').children[0];
const body = table.children.find((n) => n.tag === 'tbody');
const rows = Object.fromEntries(body.children.map((row) => row.children.map((td) => td.children[0]))
  .map(([label, ...cells]) => [label, cells]));
console.log(JSON.stringify({
  counts: items.map(cmp.extractRunSummary).map((r) => [r.budget, r.attempted, r.n, r.censored]),
  rows,
  plotted: view.children.find((n) => n?.tag === 'svg').children.filter((n) => n.tag === 'polyline')
    .map((n) => n.attrs['data-run-id']),
}));
"""


def _saved_runs() -> list[dict[str, object]]:
    def run(label: str, **fields: object) -> dict[str, object]:
        return {
            "schema": SCHEMA_PAIRED_JOB,
            "series_id": f"paired-{label}",
            "status": "completed",
            "base_ref": "saved-a",
            "variant_ref": "saved-b",
            "seed_plan": {"player_count": 8, "seats_per_seed": 1, "run_mode": "estimate"},
            **fields,
        }

    return [
        run(
            "complete",
            budget_pairs=8,
            pairs_attempted=4,
            result={
                "pairs_completed": 3,
                "pairs_played": 4,
                "pairs_censored": 1,
                "difference_pp": 0,
            },
        ),
        run(
            "cancelled",
            status="cancelled",
            budget_pairs=8,
            pairs_attempted=5,
            games_played=11,
            result=None,
        ),
        run(
            "interrupted",
            status="running",
            budget_pairs=12,
            pairs_attempted=2,
            games_played=5,
            result=None,
        ),
        run("legacy", status="interrupted", result=None),
        run(
            "zero-completed",
            budget_pairs=8,
            result={"pairs_completed": 0, "pairs_played": 4, "pairs_censored": 4},
        ),
        run(
            "legacy-result",
            result={"pairs_planned": 12, "pairs_completed": 2, "pairs_censored": 0},
        ),
        run(
            "malformed-counts",
            budget_pairs=-8,
            pairs_attempted=0,
            result={"pairs_completed": "3", "pairs_censored": 1.5},
        ),
        run(
            "max-completed",
            budget_pairs=MAX_BUDGET_PAIRS,
            result={
                "pairs_completed": MAX_BUDGET_PAIRS,
                "pairs_played": MAX_BUDGET_PAIRS,
                "pairs_censored": 0,
            },
        ),
        run(
            "max-censored",
            budget_pairs=MAX_BUDGET_PAIRS,
            result={
                "pairs_completed": 0,
                "pairs_played": MAX_BUDGET_PAIRS,
                "pairs_censored": MAX_BUDGET_PAIRS,
            },
        ),
    ]


@pytest.mark.parametrize(
    ("language", "labels"),
    [
        ("en", ["Pairs planned", "Pairs attempted", "Pairs completed", "Pairs censored"]),
        ("de", ["Paare geplant", "Paare versucht", "Paare ausgewertet", "Paare zensiert"]),
    ],
)
def test_saved_run_comparison_distinguishes_pair_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, language: str, labels: list[str]
) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    monkeypatch.setattr(web, "_warm_up_once", lambda: None)
    games = tmp_path / "games"
    games.mkdir()
    saved = _saved_runs()
    for item in saved:
        (games / f"{item['series_id']}.paired.json").write_text(json.dumps(item), encoding="utf-8")
    with TestClient(web.create_app(tmp_path), headers={"X-Studio": "1"}) as client:
        response = client.get("/api/simulations/paired")
    assert response.status_code == 200, response.text
    rows = {item["series_id"]: item for item in response.json()}
    assert set(rows) == {item["series_id"] for item in saved}
    ordered = [rows[item["series_id"]] for item in saved]
    assert ordered[1]["pairs_attempted"] == 5 and ordered[1]["result"] is None
    assert ordered[2]["status"] == "interrupted" and ordered[2]["result"] is None
    rendered = subprocess.run(
        [node, "-e", _RENDER, str(STATIC), language],
        input=json.dumps(ordered),
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    assert rendered.returncode == 0, rendered.stdout + rendered.stderr
    actual = json.loads(rendered.stdout)
    # The original comparison displayed all five attempted pairs as completed.
    assert actual["counts"][1][2] is None
    expected = [
        [8, 4, 3, 1],
        [8, 5, None, None],
        [12, 2, None, None],
        [None, None, None, None],
        [8, 4, 0, 4],
        [12, None, 2, 0],
        [None, 0, None, None],
        [MAX_BUDGET_PAIRS, MAX_BUDGET_PAIRS, MAX_BUDGET_PAIRS, 0],
        [MAX_BUDGET_PAIRS, MAX_BUDGET_PAIRS, 0, MAX_BUDGET_PAIRS],
    ]
    assert actual["counts"] == expected
    assert {label: actual["rows"][label] for label in labels} == {
        label: ["\u2013" if value is None else str(value) for value in column]
        for label, column in zip(labels, zip(*expected, strict=True), strict=True)
    }
    assert actual["plotted"] == [
        "paired-complete"
    ]  # zero delta is measured; absent deltas are not.
