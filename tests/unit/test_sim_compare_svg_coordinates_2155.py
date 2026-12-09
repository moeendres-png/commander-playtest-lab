"""Synthetic SIMULATE chart check with the production number formatter."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_svg_coordinates_are_not_localized() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    script = r"""
    const assert = require('node:assert/strict');
    const fs = require('node:fs');
    const vm = require('node:vm');
    const staticPath = './src/commander_lab/studio/static/';
    const ctx = vm.createContext({document: {
      documentElement: {dataset: {}}, addEventListener() {}
    }});
    vm.runInContext(fs.readFileSync(staticPath + 'ui.js', 'utf8') + '\n' +
      fs.readFileSync(staticPath + 'run_compare.js', 'utf8') +
      '\nglobalThis.cmp = StudioRunCompare; globalThis.format = StudioUI.num;', ctx);
    assert.equal(ctx.format(48, 1), '48,0');
    const h = (tag, attrs, ...children) =>
      ({tag, attrs: attrs || {}, children: children.flat(Infinity)});
    const run = (series_id, seats, difference_pp) => ({
      series_id, tested_seats: [0], seats_per_seed: 1, budget_pairs: 40,
      seed_plan: {player_count: seats},
      result: {difference_pp, pairs_completed: 40, ci_low_pp: -1.5, ci_high_pp: 2.5}
    });
    const data = [run('six', 6, -2), run('seven', 7, 0), run('eight', 8, 2),
      run('missing', 8, null), {...run('rotation-only', 8, 1), seed_plan: {}},
      {...run('table', 7, 0), seed_plan: {}, table: {table_size: 7}},
      {...run('estimate', 8, 2), seed_plan: {}, estimate: {table_size: 8}}];
    const axes = ['seats', 'budget', 'delta_pp'];
    const svg = ctx.cmp.buildParallelCoords(data, axes, {h});
    const coords = svg.children.filter(el => el.tag === 'line');
    assert.deepEqual(coords.map(el => Number(el.attrs.x1)), [48, 280, 512]);
    assert.deepEqual(coords.map(el => Number(el.attrs.x2)), [48, 280, 512]);
    assert.deepEqual(svg.children.filter(el => el.tag === 'text')
      .map(el => Number(el.attrs.x)), [48, 280, 512]);
    const polys = svg.children.filter(el => el.tag === 'polyline');
    assert.deepEqual(polys.map(el => el.attrs['data-run-id']), ['six', 'seven', 'eight', 'table', 'estimate']);
    assert.deepEqual(polys.map(el => el.attrs.points.split(' ')
      .map(pair => pair.split(',').map(Number))), [
        [[48, 154], [280, 90], [512, 154]],
        [[48, 90], [280, 90], [512, 90]],
        [[48, 26], [280, 90], [512, 26]],
        [[48, 90], [280, 90], [512, 90]],
        [[48, 26], [280, 90], [512, 26]],
      ]);
    """
    proc = subprocess.run(
        [node, "-e", script], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
