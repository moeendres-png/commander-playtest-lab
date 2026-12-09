"""Regression: unknown SIMULATE comparison values are not plotted (#2149)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_parallel_coordinates_omit_unknown_values() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    script = """
    const assert = require('node:assert/strict');
    const cmp = require('./src/commander_lab/studio/static/run_compare.js');
    function h(tag, attrs, ...children) {
      return { tag, attrs: attrs || {}, children: children.flat(Infinity)
        .filter(c => c != null && c !== false) };
    }
    function textOf(node) {
      if (typeof node !== 'object') return String(node);
      return (node.children || []).map(textOf).join(' ');
    }
    function plotted(runs, axes) {
      const svg = cmp.buildParallelCoords(runs, axes, { h });
      return svg.children.filter(c => c.tag === 'polyline')
        .map(c => c.attrs['data-run-id']);
    }
    const run = (id, seats, delta, policy = 'v1') => ({
      series_id: id, seats_per_seed: seats, budget_pairs: 40,
      policy_version: policy, result: { difference_pp: delta, pairs_completed: 40 }
    });
    const good = [run('six', 6, -2), run('seven', 7, 0), run('eight', 8, 2)];
    const missing = run('missing', 8, null);
    const invalid = run('invalid', 6, Infinity);
    const noPolicy = run('no-policy', 7, 1, '');
    const axes = ['seats', 'delta_pp'];
    assert.deepEqual(plotted(good, axes), ['six', 'seven', 'eight']);
    assert.deepEqual(plotted([...good, missing, invalid], axes), ['six', 'seven', 'eight']);
    assert.deepEqual(plotted([missing, invalid], axes), []);
    assert.deepEqual(plotted([good[0], noPolicy], ['seats', 'policy']), ['six']);
    assert.deepEqual(plotted([good[0], noPolicy], axes), ['six', 'no-policy']);
    assert.deepEqual(plotted([good[0], missing], ['seats', 'budget']), ['six', 'missing']);
    assert.deepEqual(plotted([good[0], missing], ['seats', 'mode']), []);
    const panel = cmp.renderComparePanel(h, [...good, missing, invalid],
      { axes, showPlot: true });
    const txt = textOf(panel);
    assert.ok(txt.includes('3 of 5 runs plotted'), txt);
    assert.ok(txt.includes('missing (Delta') && txt.includes('invalid (Delta'), txt);
    assert.ok(txt.includes('+0 pp'), txt);
    const empty = textOf(cmp.renderComparePanel(h, [missing, invalid],
      { axes, showPlot: true }));
    assert.ok(empty.includes('0 of 2 runs plotted'), empty);
    console.log('OK');
    """
    proc = subprocess.run(
        [node, "-e", script], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert proc.stdout.strip() == "OK"
