"""Tests for SIMULATE per-JVM/worker health and outlier marking (#1921)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from commander_lab.studio import paired_series

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_summarize_worker_health_flags_high_censor_timeout_worker() -> None:
    records = [
        {"worker_id": "jvm-1", "status": "paired"},
        {"worker_id": "jvm-1", "status": "paired"},
        {"worker_id": "jvm-1", "status": "paired"},
        {"worker_id": "jvm-1", "status": "paired"},
        {"worker_id": "jvm-2", "status": "censored", "error": "timeout", "error_kind": "timeout"},
        {"worker_id": "jvm-2", "status": "censored", "error": "timeout", "error_kind": "timeout"},
        {"worker_id": "jvm-2", "status": "paired"},
    ]
    summary = paired_series.summarize_worker_health(records)
    assert summary["pool_games"] == 7
    assert summary["pool_censored"] == 2
    assert summary["outlier_count"] == 1
    by_id = {w["worker_id"]: w for w in summary["workers"]}
    assert by_id["jvm-1"]["outlier"] is False
    assert by_id["jvm-1"]["censored"] == 0
    assert by_id["jvm-2"]["outlier"] is True
    assert by_id["jvm-2"]["timeouts"] == 2
    assert by_id["jvm-2"]["outlier_label"] == "Ausreißer"


def test_summarize_worker_health_all_clean_has_zero_outliers() -> None:
    records = [
        {"worker_id": "jvm-a", "status": "paired"},
        {"worker_id": "jvm-a", "status": "paired"},
        {"worker_id": "jvm-b", "status": "paired"},
        {"worker_id": "jvm-b", "status": "paired"},
    ]
    summary = paired_series.summarize_worker_health(records)
    assert summary["pool_games"] == 4
    assert summary["outlier_count"] == 0


def test_summarize_worker_health_handles_played_game_failure_class() -> None:
    records = [
        {"worker_id": "jvm-1", "failure_class": None, "game_key": "k1"},
        {"worker_id": "jvm-1", "failure_class": None, "game_key": "k2"},
        {"worker_id": "jvm-1", "failure_class": None, "game_key": "k3"},
        {"worker_id": "jvm-1", "failure_class": None, "game_key": "k4"},
        {"worker_id": "jvm-2", "failure_class": "timeout", "game_key": "k5"},
        {"worker_id": "jvm-2", "failure_class": "timeout", "game_key": "k6"},
    ]
    summary = paired_series.summarize_worker_health(records)
    assert summary["pool_games"] == 6
    assert summary["pool_censored"] == 2
    assert summary["outlier_count"] == 1
    by_id = {w["worker_id"]: w for w in summary["workers"]}
    assert by_id["jvm-2"]["censored"] == 2
    assert by_id["jvm-2"]["timeouts"] == 2
    assert by_id["jvm-2"]["outlier"] is True


def test_paired_js_renders_worker_health_with_text_and_badge() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    script = """
    global.StudioUI = { num: (v) => String(v) };
    const paired = require('./src/commander_lab/studio/static/paired.js');
    function h(tag, attrs, ...children) {
      const el = { tag, attrs: attrs || {}, children: [] };
      for (const c of children.flat(Infinity)) {
        if (c == null || c === false) continue;
        el.children.push(typeof c === 'string' || typeof c === 'number' ? String(c) : c);
      }
      return el;
    }
    function textOf(n) {
      if (typeof n === 'string') return n;
      return (n.children || []).map(textOf).join(' ');
    }
    const el = paired.renderPairedWorkerHealth(h, {
      workers: [
        { worker_id: 'jvm-1', games: 4, censored: 0, timeouts: 0, outlier: false },
        { worker_id: 'jvm-2', games: 3, censored: 2, timeouts: 2, outlier: true, outlier_label: 'Ausreißer', outlier_reason: 'Zensurrate 66.7 % > Grenze 57.1 %' },
      ]
    });
    const txt = textOf(el);
    if (!txt.includes('jvm-2') || !txt.includes('Ausreißer')) throw new Error('missing outlier text');
    console.log('OK');
    """
    proc = subprocess.run(
        [node, "-e", script], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert proc.stdout.strip() == "OK"
