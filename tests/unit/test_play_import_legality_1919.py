"""Tests for PLAY live deck import legality preview and fixable error rows (#1919)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from commander_lab.studio import import_legality, web
from commander_lab.studio.store import DataClass, StudioStore

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADERS = {"Origin": "http://127.0.0.1:8765", "X-Studio": "1"}


def _seed_catalog(tmp_path: Path) -> tuple[StudioStore, Path]:
    data_dir = tmp_path / "studio_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    store = StudioStore.open(data_dir)
    src = store.register_source(
        data_class=DataClass.NORMALIZED_SOURCE, title="import_legality_src", sha256="1" * 64
    )
    cards = [
        (
            "c_chulane",
            "Chulane, Teller of Tales",
            "WUG",
            5,
            "Legendary Creature — Human Druid",
            0,
            1,
        ),
        (
            "c_leovold",
            "Leovold, Emissary of Trest",
            "UBG",
            3,
            "Legendary Creature — Elf Advisor",
            0,
            0,
        ),
        ("c_island", "Island", "U", 0, "Basic Land — Island", 1, 1),
        ("c_forest", "Forest", "G", 0, "Basic Land — Forest", 1, 1),
        ("c_plains", "Plains", "W", 0, "Basic Land — Plains", 1, 1),
        ("c_bolt", "Lightning Bolt", "R", 1, "Instant", 0, 1),
        ("c_sol", "Sol Ring", "", 1, "Artifact", 0, 1),
        ("c_kaheera", "Kaheera, the Orphanguard", "WG", 3, "Legendary Creature — Cat Beast", 0, 1),
    ]
    for cid, name, ci, mv, tl, basic, legal in cards:
        store.connection.execute(
            "INSERT OR IGNORE INTO card(card_id, oracle_name, color_identity, mana_value, "
            "type_line, is_basic_land, commander_legal, source_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (cid, name, ci, mv, tl, basic, legal, src),
        )
    store.connection.commit()
    return store, data_dir


def test_import_preview_distinguishes_size_identity_and_ban_classes(tmp_path: Path) -> None:
    store, data_dir = _seed_catalog(tmp_path)
    try:
        # Illegal deck: 101 cards, off-identity Lightning Bolt (R vs WUG), banned Leovold
        text = "\n".join(
            [
                "Commander: Leovold, Emissary of Trest",
                "1 Lightning Bolt",
                "1 Sol Ring",
                "50 Island",
                "48 Forest",
            ]
        )
        res = import_legality.preview_import_legality(store, data_dir, text=text)
        assert res["schema"] == import_legality.SCHEMA_IMPORT_PREVIEW
        assert res["status"] == "FAIL"
        assert res["total_cards"] == 101
        rows = res["fixable_rows"]
        classes = {r["error_class"] for r in rows}
        assert {"deck_size", "color_identity", "ban_tier"}.issubset(classes)
        id_row = next(r for r in rows if r["error_class"] == "color_identity")
        assert id_row["card_name"] == "Lightning Bolt"
        assert id_row["offending_colors"] == "R"
        assert "R" in id_row["reason"]
    finally:
        store.close()


def test_import_preview_http_route_and_companion_101_size(tmp_path: Path) -> None:
    store, data_dir = _seed_catalog(tmp_path)
    store.close()
    app = web.create_app(data_folder=data_dir)
    client = TestClient(app)
    text = "\n".join(
        [
            "1 Sol Ring",
            "40 Island",
            "40 Forest",
            "20 Plains",
        ]
    )
    res = client.post(
        "/api/decks/import-preview",
        headers=HEADERS,
        json={
            "text": text,
            "commander": "Chulane, Teller of Tales",
            "companion": "Kaheera, the Orphanguard",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["expected_cards"] == 101
    # 1 commander + 101 mainboard = 102 -> deck_size error
    assert any(r["error_class"] == "deck_size" for r in body["fixable_rows"])


def test_import_legality_js_helper_renders_and_removes_card() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not available")
    script = """
    const imp = require('./src/commander_lab/studio/static/import_legality.js');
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
    const cleaned = imp.removeCardFromDeckText('1 Sol Ring\\n1 Lightning Bolt\\n40 Island', 'Lightning Bolt');
    if (cleaned.includes('Lightning Bolt')) throw new Error('card not removed');
    const view = imp.renderImportPreview(h, {
      status: 'FAIL',
      headline: '1 Problem',
      total_cards: 100,
      expected_cards: 100,
      commander: 'Chulane',
      mana_curve: { '1': 2 },
      fixable_rows: [{ error_class: 'color_identity', card_name: 'Lightning Bolt', reason: 'R außerhalb WUG', fix_action: 'remove' }],
    }, () => {});
    const txt = textOf(view);
    if (!txt.includes('Lightning Bolt') || !txt.includes('Entfernen')) throw new Error('missing fix row');
    console.log('OK');
    """
    proc = subprocess.run(
        [node, "-e", script], cwd=REPO_ROOT, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert proc.stdout.strip() == "OK"
