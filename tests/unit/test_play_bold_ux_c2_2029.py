"""Unit and DOM-harness tests for Bold-UX C2 commander radar & outgoing matrix (#2029)."""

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


def test_build_lethal_radar_and_outgoing_pure_models() -> None:
    board_ux_path = json.dumps(str(STATIC_DIR / "board_ux.js"))
    out = _node_json(
        f"""
const fs = require("fs");
const vm = require("vm");
const BUX = vm.runInNewContext(fs.readFileSync({board_ux_path}, "utf8") + "\\n;StudioBoardUX;", {{}});
const empty = BUX.buildLethalRadar({{ players: [{{ seat: 0 }}] }});
const emptyOut = BUX.buildCommanderOutgoing({{ players: [{{ seat: 0 }}] }});
const frame = {{
  commanders: {{
    0: {{
      commanders: [{{ name: "Chulane", casts: 1 }}],
      received: [
        {{ fromSeat: 1, fromName: "Partner A", total: 12 }},
        {{ fromSeat: 1, fromName: "Partner B", total: 10 }},
        {{ fromSeat: 2, fromName: "Yuriko", total: 18 }},
      ],
    }},
    1: {{
      commanders: [{{ name: "Partner A" }}, {{ name: "Partner B" }}],
      received: [
        {{ fromSeat: 0, fromName: "Chulane", total: 15 }},
      ],
    }},
    2: {{
      commanders: [{{ name: "Yuriko" }}],
      received: [
        {{ fromSeat: 0, fromName: "Chulane", total: 21 }},
      ],
    }},
  }},
}};
const radar = BUX.buildLethalRadar(frame, (s) => `Seat ${{s + 1}}`);
const outgoing = BUX.buildCommanderOutgoing(frame);
console.log(JSON.stringify({{ empty, emptyOut, radar, outgoing }}));
"""
    )
    assert out["empty"] == []
    assert out["emptyOut"] == {}
    assert [r["total"] for r in out["radar"]] == [21, 18, 15]
    assert [r["remaining"] for r in out["radar"]] == [0, 3, 6]
    assert [r["level"] for r in out["radar"]] == ["critical", "high", "warn"]
    # Partner A (12) + Partner B (10) are never summed to 22: neither reaches 15 alone
    assert all(r["fromSeat"] != 1 for r in out["radar"])
    # Outgoing matches others' received entries per commander, never summed across partners
    assert out["outgoing"]["0"] == [
        {
            "fromName": "Chulane",
            "targets": [{"victimSeat": 2, "total": 21}, {"victimSeat": 1, "total": 15}],
        }
    ]
    assert out["outgoing"]["1"] == [
        {"fromName": "Partner A", "targets": [{"victimSeat": 0, "total": 12}]},
        {"fromName": "Partner B", "targets": [{"victimSeat": 0, "total": 10}]},
    ]


def test_seat_plate_poison_lethal_prominent_chip_and_matrix_outgoing() -> None:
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
const hotPlate = SP.buildPlate(h, {{
  seat: 0,
  own: true,
  lifeText: 30,
  danger: "ok",
  name: "Seat 1",
  poison: 10,
  chips: [{{ fromSeat: 1, fromName: "Yuriko", total: 16, pulse: true, rising: false }}],
}});
const mildPlate = SP.buildPlate(h, {{
  seat: 1,
  own: false,
  lifeText: 40,
  danger: "ok",
  name: "Seat 2",
  poison: 4,
  chips: [],
}});
const model = SP.matrix(
  {{
    0: {{ commanders: [{{ name: "Chulane", casts: 1 }}], received: [] }},
    1: {{ commanders: [{{ name: "Yuriko", casts: 0 }}], received: [{{ fromSeat: 0, fromName: "Chulane", total: 16 }}] }},
  }},
  [0, 1]
);
const dialog = SP.buildMatrixDialog(h, model, (s) => `Seat ${{s + 1}}`, () => {{}}, {{
  0: [{{ fromName: "Chulane", targets: [{{ victimSeat: 1, total: 16 }}] }}],
}});
console.log(JSON.stringify({{ hotPlate, mildPlate, dialog }}));
"""
    )
    hot_classes = [c["props"]["class"] for c in out["hotPlate"]["children"] if isinstance(c, dict)]
    assert "poison-pill hot" in hot_classes
    assert any("cmd-chip hot prominent" in cls for cls in hot_classes)

    mild_classes = [
        c["props"]["class"] for c in out["mildPlate"]["children"] if isinstance(c, dict)
    ]
    assert "poison-pill" in mild_classes
    assert "poison-pill hot" not in mild_classes

    dialog_classes = [c["props"].get("class") for c in out["dialog"] if isinstance(c, dict)]
    assert "cmd-outgoing-section" in dialog_classes


def test_commander_radar_dom_and_replay_fixture() -> None:
    html_src = (STATIC_DIR / "partie.html").read_text(encoding="utf-8")
    css_src = (STATIC_DIR / "partie.css").read_text(encoding="utf-8")
    assert 'id="cmd-radar"' in html_src
    assert ".cmd-radar" in css_src
    assert ".seat.radar-highlight" in css_src
    assert ".poison-pill.hot" in css_src

    out = _node_json(
        f"""
const fs = require("fs");
const vm = require("vm");
const BUX = vm.runInNewContext(fs.readFileSync({json.dumps(str(STATIC_DIR / "board_ux.js"))}, "utf8") + "\\n;StudioBoardUX;", {{}});

function makeEl(tag, id) {{
  const listeners = {{}};
  const el = {{
    tagName: tag.toUpperCase(),
    id: id || "",
    className: "",
    _text: "",
    get textContent() {{ return el._text; }},
    set textContent(v) {{ el._text = String(v); if (v === "") el.children.length = 0; }},
    hidden: false,
    children: [],
    append: (...items) => {{
      for (const item of items) {{
        if (Array.isArray(item)) el.children.push(...item);
        else if (item !== null && item !== undefined && item !== false) el.children.push(item);
      }}
    }},
    addEventListener: (ev, fn) => {{ listeners[ev] = fn; }},
    _listeners: listeners,
  }};
  return el;
}}

const radarEl = makeEl("div", "cmd-radar");
const src = fs.readFileSync({json.dumps(str(STATIC_DIR / "partie.js"))}, "utf8");
const start = src.indexOf("function renderCommanderRadar(");
const end = src.indexOf("function pilotStateToFrame(");
const slice = src.slice(start, end);

let renderCalls = 0;
const ctx = {{
  StudioBoardUX: BUX,
  seatName: (s) => `Seat ${{s + 1}}`,
  state: {{ radarHighlight: null }},
  render: () => {{ renderCalls += 1; }},
  $: (id) => (id === "cmd-radar" ? radarEl : null),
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

// Replay frame without commanders: hidden, no error
ctx.renderCommanderRadar({{ players: [{{ seat: 0 }}, {{ seat: 1 }}] }});
const replayHidden = radarEl.hidden;

// Low commander damage (< 15): hidden
ctx.renderCommanderRadar({{ commanders: {{ 0: {{ received: [{{ fromSeat: 1, fromName: "A", total: 14 }}] }} }} }});
const lowHidden = radarEl.hidden;

// Threat (>= 15): visible, click sets highlight on both seats
ctx.renderCommanderRadar({{ commanders: {{ 0: {{ received: [{{ fromSeat: 2, fromName: "Yuriko", total: 17 }}] }} }} }});
const hotHidden = radarEl.hidden;
const btn = radarEl.children.find((c) => c.tagName === "BUTTON");
btn._listeners.click();
const highlightAfterClick = ctx.state.radarHighlight;
btn._listeners.click();
const highlightAfterSecondClick = ctx.state.radarHighlight;

console.log(JSON.stringify({{
  replayHidden,
  lowHidden,
  hotHidden,
  highlightAfterClick,
  highlightAfterSecondClick,
  renderCalls,
}}));
"""
    )
    assert out["replayHidden"] is True
    assert out["lowHidden"] is True
    assert out["hotHidden"] is False
    assert out["highlightAfterClick"] == {"fromSeat": 2, "victimSeat": 0}
    assert out["highlightAfterSecondClick"] is None
    assert out["renderCalls"] == 2
