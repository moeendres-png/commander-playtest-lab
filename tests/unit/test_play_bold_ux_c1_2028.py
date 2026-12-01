"""Unit and DOM-harness tests for Bold-UX C1 remainder (#2028)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = ROOT / "src" / "commander_lab" / "studio" / "static"


def _node_json(script: str) -> object:
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_life_deltas_pure_helper() -> None:
    seat_plate_path = json.dumps(str(STATIC_DIR / "seat_plate.js"))
    out = _node_json(
        f"""
const SP = require({seat_plate_path});
const f1 = {{ players: [
  {{ seat: 0, life: 40 }},
  {{ seat: 1, life: 35 }},
  {{ seat: 2, life: 20 }},
  {{ seat: 3, life: null }},
]}};
const f2 = {{ players: [
  {{ seat: 0, life: 33 }},
  {{ seat: 1, life: 39 }},
  {{ seat: 2, life: 20 }},
  {{ seat: 3, life: 10 }},
]}};
const firstFrame = SP.lifeDeltas(null, f1);
const step = SP.lifeDeltas(f1, f2);
console.log(JSON.stringify({{ firstFrame, step }}));
"""
    )
    assert out["firstFrame"] == {}
    assert out["step"] == {
        "0": {"delta": -7, "text": "-7", "sign": "loss"},
        "1": {"delta": 4, "text": "+4", "sign": "gain"},
    }


def test_build_plate_projected_life_and_delta_ghost() -> None:
    seat_plate_path = json.dumps(str(STATIC_DIR / "seat_plate.js"))
    out = _node_json(
        f"""
const SP = require({seat_plate_path});
function h(tag, props, ...children) {{
  const flat = [];
  for (const c of children) {{
    if (Array.isArray(c)) flat.push(...c);
    else if (c !== null && c !== undefined && c !== false) flat.push(c);
  }}
  return {{ tag, props: props || {{}}, children: flat }};
}}
const projected = SP.buildPlate(h, {{
  seat: 0,
  own: true,
  lifeText: "≈ 12",
  currentLifeText: "40",
  lifeDelta: {{ delta: -7, text: "-7", sign: "loss" }},
  danger: "warn",
  name: "Seat 1",
}});
const plain = SP.buildPlate(h, {{
  seat: 1,
  own: false,
  lifeText: 40,
  danger: "ok",
  name: "Seat 2",
}});
console.log(JSON.stringify({{ projected, plain }}));
"""
    )
    proj_classes = [
        c["props"]["class"] for c in out["projected"]["children"] if isinstance(c, dict)
    ]
    assert any("life" in cls and "projected" in cls for cls in proj_classes)
    assert "life-current" in proj_classes
    assert "life-delta-ghost loss" in proj_classes

    plain_classes = [c["props"]["class"] for c in out["plain"]["children"] if isinstance(c, dict)]
    assert "life-current" not in plain_classes
    assert not any("life-delta-ghost" in cls for cls in plain_classes)


def test_clash_object_ids_and_hover_highlight_dom() -> None:
    partie_src = (STATIC_DIR / "partie.js").read_text(encoding="utf-8")
    css_src = (STATIC_DIR / "partie.css").read_text(encoding="utf-8")

    assert "seat-life-preview" not in partie_src
    assert ".seat-life-preview" not in css_src
    assert "position:sticky" in css_src
    assert ".card.clash-hover" in css_src
    assert ".life-delta-ghost" in css_src
    assert "prefers-reduced-motion:reduce" in css_src
    assert (
        ".card .badge.preview-dies,.card .badge.preview-survives,.card .badge.preview-uncertain"
        in css_src
    )
    assert "font-size:var(--fs-s)" in css_src

    out = _node_json(
        f"""
const fs = require("fs");
const vm = require("vm");
function makeEl(tag, id) {{
  const classes = new Set();
  const listeners = {{}};
  const el = {{
    tagName: tag.toUpperCase(),
    id: id || "",
    className: "",
    textContent: "",
    hidden: false,
    dataset: {{}},
    children: [],
    classList: {{
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      contains: (c) => classes.has(c),
    }},
    append: (...items) => {{
      for (const item of items) {{
        if (Array.isArray(item)) el.children.push(...item);
        else if (item !== null && item !== undefined && item !== false) el.children.push(item);
      }}
    }},
    addEventListener: (ev, fn) => {{ listeners[ev] = fn; }},
    _listeners: listeners,
    _classes: classes,
    querySelectorAll: () => [],
  }};
  return el;
}}
const atkTile = makeEl("div");
atkTile.dataset.objectId = "101";
const blkTile = makeEl("div");
blkTile.dataset.objectId = "202";
const tableEl = makeEl("div", "table");
tableEl.querySelectorAll = (sel) => (sel === "[data-object-id]" ? [atkTile, blkTile] : []);
const previewEl = makeEl("section", "combat-preview");

const src = fs.readFileSync({json.dumps(str(STATIC_DIR / "partie.js"))}, "utf8");
const start = src.indexOf("function clashObjectIds(");
const end = src.indexOf("function refreshCombatPreviewLive(");
const slice = src.slice(start, end);

const ctx = {{
  $: (id) => (id === "combat-preview" ? previewEl : (id === "table" ? tableEl : null)),
  h: (tag, props, ...children) => {{
    const el = makeEl(tag);
    for (const [k, v] of Object.entries(props || {{}})) {{
      if (k === "class") el.className = v;
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
      else el[k] = v;
    }}
    el.append(...children);
    return el;
  }},
}};
vm.runInNewContext(slice, ctx);

const ids = ctx.clashObjectIds({{ attackerId: "101", blockers: [{{ blockerId: "202" }}] }});
ctx.renderCombatPreview({{
  visible: true,
  certainty: "certain",
  uncertaintyReasons: [],
  seatEffects: {{}},
  clashes: [{{
    attackerId: "101",
    blockers: [{{ blockerId: "202" }}],
    staged: false,
    summaryText: "Bear (2/2) vs. Elf (1/1)",
    reasons: [],
  }}],
}});
const listEl = previewEl.children.find((c) => c.className === "combat-preview-list");
const rowEl = listEl.children[0];
rowEl._listeners.mouseenter();
const onEnter = [atkTile.classList.contains("clash-hover"), blkTile.classList.contains("clash-hover")];
rowEl._listeners.mouseleave();
const onLeave = [atkTile.classList.contains("clash-hover"), blkTile.classList.contains("clash-hover")];
console.log(JSON.stringify({{ ids, onEnter, onLeave, tabIndex: rowEl.tabIndex }}));
"""
    )
    assert out["ids"] == ["101", "202"]
    assert out["onEnter"] == [True, True]
    assert out["onLeave"] == [False, False]
    assert out["tabIndex"] == 0
