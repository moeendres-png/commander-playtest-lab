"""Tests for SIMULATE control-arm campaign HTTP routes and Plan-Editor UI (#1927)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import web
from commander_lab.studio.store import DataClass, StudioStore

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"Origin": "http://127.0.0.1:8765", "X-Studio": "1"}


def _seed_store(tmp_path: Path) -> Path:
    data_dir = tmp_path / "studio_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    store = StudioStore.open(data_dir)
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="ctl_ui_1927", sha256="1" * 64
    )
    store.connection.execute(
        "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, source_id) VALUES (?, ?, ?, ?)",
        ("c_chulane", "Chulane, Teller of Tales", "WUG", src),
    )
    store.connection.commit()
    store.close()
    return data_dir


def test_campaign_http_routes_404_and_422_validation(tmp_path: Path) -> None:
    data_dir = _seed_store(tmp_path)
    app = web.create_app(data_folder=data_dir)
    client = TestClient(app)

    r_missing = client.get("/api/campaigns/camp-does-not-exist", headers=HEADERS)
    assert r_missing.status_code == 404

    r_short = client.get("/api/campaigns/x", headers=HEADERS)
    assert r_short.status_code == 404

    r_bad = client.post("/api/campaigns", headers=HEADERS, json={"invalid": True})
    assert r_bad.status_code == 422

    r_start = client.post("/api/campaigns/camp-does-not-exist/start-control", headers=HEADERS)
    assert r_start.status_code == 404

    r_main = client.post(
        "/api/campaigns/camp-does-not-exist/start-main",
        headers=HEADERS,
        json={"confirm_bridge_change": False},
    )
    assert r_main.status_code == 404


def test_control_arms_builder_ui_shows_three_blocks_and_underpowered_warning() -> None:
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
    const el = paired.renderControlArmsBuilder(h, {
      enabledTypes: ['negative', 'positive', 'analytic'],
      contrastPp: 8,
      detectablePp: 16,
      gateRequired: true,
    });
    const txt = textOf(el);
    if (!txt.includes('Negativ (identisch)')) throw new Error('missing negative');
    if (!txt.includes('Positiv (bekannter Kontrast)')) throw new Error('missing positive');
    if (!txt.includes('Analytisch (Hypergeometrie-Gegenprobe)')) throw new Error('missing analytic');
    if (!txt.includes('Nachweisgrenze')) throw new Error('missing underpowered warning');
    console.log('OK');
    """
    proc = subprocess.run(
        [node, "-e", script], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert proc.stdout.strip() == "OK"
