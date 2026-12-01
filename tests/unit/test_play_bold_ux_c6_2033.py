"""Unit and DOM-harness tests for Bold-UX C6 stack-rail rest (#2033)."""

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


def test_stack_rail_helpers_threshold_and_controller_chip() -> None:
    rail_path = json.dumps(str(STATIC_DIR / "stack_rail.js"))
    out = _node_json(
        f"""
const SR = require({rail_path});
const seven = Array.from({{ length: 7 }}, (_, i) => ({{ id: i }}));
const eight = Array.from({{ length: 8 }}, (_, i) => ({{ id: i }}));
const chip0 = SR.controllerChip({{ controllerSeat: 0, controllerLabel: "Seat 1" }});
const chip2 = SR.controllerChip({{ controllerSeat: 2, controllerLabel: "Seat 3" }});
const chipMissing = SR.controllerChip({{ controllerSeat: null, controllerLabel: null }});
console.log(JSON.stringify({{
  threshold: SR.EXPAND_THRESHOLD,
  need7: SR.needsExpand(seven),
  need8: SR.needsExpand(eight),
  chip0,
  chip2,
  chipMissing,
}}));
"""
    )
    assert out["threshold"] == 8
    assert out["need7"] is False
    assert out["need8"] is True
    assert out["chip0"] == {"seat": 0, "label": "Seat 1", "seatClass": "s0"}
    assert out["chip2"] == {"seat": 2, "label": "Seat 3", "seatClass": "s2"}
    assert out["chipMissing"] is None


def test_stack_rail_hover_controller_chip_and_expand_dom() -> None:
    css_src = (STATIC_DIR / "partie.css").read_text(encoding="utf-8")
    assert ".stack-controller-chip" in css_src
    assert ".stack-expand-btn" in css_src
    assert ".card.stack-source-hover" in css_src

    out = _node_json(
        f"""
const fs = require("fs");
const vm = require("vm");
const SR = require({json.dumps(str(STATIC_DIR / "stack_rail.js"))});
const P1A = require({json.dumps(str(STATIC_DIR / "play_p1a.js"))});

function makeEl(tag, id) {{
  const classes = new Set();
  const listeners = {{}};
  const attrs = {{}};
  const el = {{
    tagName: tag.toUpperCase(),
    id: id || "",
    className: "",
    _text: "",
    get textContent() {{ return el._text; }},
    set textContent(v) {{ el._text = String(v); if (v === "") el.children.length = 0; }},
    hidden: false,
    dataset: {{}},
    children: [],
    classList: {{
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      toggle: (c, force) => (force ? classes.add(c) : classes.delete(c)),
      contains: (c) => classes.has(c),
    }},
    setAttribute: (k, v) => {{ attrs[k] = v; }},
    getAttribute: (k) => attrs[k],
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

const boardTile = makeEl("div");
boardTile.dataset.objectId = "obj-77";
const tableEl = makeEl("div", "table");
tableEl.querySelectorAll = (sel) => (sel === "[data-object-id]" ? [boardTile] : []);
const stackEl = makeEl("div", "stack");
const countEl = makeEl("span", "stack-count");

const src = fs.readFileSync({json.dumps(str(STATIC_DIR / "partie.js"))}, "utf8");
const start = src.indexOf("function highlightStackSource(");
const end = src.indexOf("// Scale Theatre mega-hit shockwave");
const slice = src.slice(start, end);

const ctx = {{
  StudioStackRail: SR,
  StudioPlayP1a: P1A,
  state: {{
    pendingDecision: null,
    facts: {{}},
    sideTab: "stack",
    stackExpanded: false,
  }},
  seatName: (s) => `Seat ${{s + 1}}`,
  groupStackRail: (rail) => rail.map((item) => ({{ items: [item] }})),
  cardTile: (name, opts) => makeEl("div"),
  showCardZoom: () => {{}},
  bindCardZoom: () => {{}},
  $: (id) => ({{ stack: stackEl, "stack-count": countEl, table: tableEl }}[id] || null),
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

// 1. Live stack with 2 items: one on board (obj-77), one off-board (obj-missing), different controllers
const liveFrame = {{
  players: [{{ seat: 0 }}, {{ seat: 1 }}],
  stack: ["Sol Ring", "Counterspell"],
  stack_ids: ["obj-77", "obj-missing"],
  stack_controllers: [0, 1],
}};
ctx.renderStackRail(liveFrame, false);
const items2 = stackEl.children.filter((c) => c.className.includes("stack-item"));
const hasExpandAt2 = stackEl.children.some((c) => c.className === "stack-expand-btn");
items2[0]._listeners.mouseenter();
const hoverOnHit = boardTile.classList.contains("stack-source-hover");
items2[0]._listeners.mouseleave();
const hoverAfterLeave = boardTile.classList.contains("stack-source-hover");
items2[1]._listeners.mouseenter();
const hoverOnMissing = boardTile.classList.contains("stack-source-hover");

function findChips(node) {{
  const out = [];
  if (typeof node === "object" && node) {{
    if (String(node.className || "").includes("stack-controller-chip")) out.push(node.className);
    for (const c of node.children || []) out.push(...findChips(c));
  }}
  return out;
}}
const chips = items2.map((row) => findChips(row));

// 2. Replay frame (no IDs): hover produces no highlight and no error
const replayFrame = {{
  players: [{{ seat: 0 }}],
  stack: ["Cultivate"],
  stack_ids: [],
  stack_controllers: [0],
}};
ctx.renderStackRail(replayFrame, false);
const replayRow = stackEl.children.find((c) => c.className.includes("stack-item"));
if (replayRow._listeners.mouseenter) replayRow._listeners.mouseenter();
const replayHoverHighlight = boardTile.classList.contains("stack-source-hover");

// 3. Long stack (>= 8 entries) shows expand toggle and preserves order/count
const longFrame = {{
  players: [{{ seat: 0 }}, {{ seat: 1 }}],
  stack: Array.from({{ length: 8 }}, (_, i) => `Spell ${{i}}`),
  stack_ids: Array.from({{ length: 8 }}, (_, i) => `s-${{i}}`),
  stack_controllers: Array.from({{ length: 8 }}, (_, i) => i % 2),
}};
ctx.renderStackRail(longFrame, false);
const expandBtn = stackEl.children.find((c) => c.className === "stack-expand-btn");
const collapsedCount = stackEl.children.filter((c) => c.className.includes("stack-item")).length;
expandBtn._listeners.click();
const expandedCount = stackEl.children.filter((c) => c.className.includes("stack-item")).length;
const expandedClass = stackEl.classList.contains("stack-rail-expanded");

console.log(JSON.stringify({{
  hasExpandAt2,
  hoverOnHit,
  hoverAfterLeave,
  hoverOnMissing,
  chips,
  replayHoverHighlight,
  hasExpandAt8: Boolean(expandBtn),
  collapsedCount,
  expandedCount,
  expandedClass,
}}));
"""
    )
    assert out["hasExpandAt2"] is False
    assert out["hoverOnHit"] is True
    assert out["hoverAfterLeave"] is False
    assert out["hoverOnMissing"] is False
    assert out["chips"] == [["stack-controller-chip s0"], ["stack-controller-chip s1"]]
    assert out["replayHoverHighlight"] is False
    assert out["hasExpandAt8"] is True
    assert out["collapsedCount"] == 8
    assert out["expandedCount"] == 8
    assert out["expandedClass"] is True
