"""Tests for #1824 (PLAY responsive 2-6 seat grid, Focus/Grid toggle, Commander-Damage matrix,
danger frames, casting spotlight, non-negative eliminated life) and #1825 (ordered clickable
Stack rail, Icon-Tile Log collapsing >=5 identical triggers, log search, card zoom).
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_play_animation_pipeline_1937 import _drive

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def test_board_ux_life_matrix_spotlight_stack_and_log() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    play_p1a_js = (STATIC / "play_p1a.js").read_text(encoding="utf-8")
    out = _run_node(
        f"""
{play_p1a_js}
{board_js}
const seatName = (s) => `Seat ${{s + 1}}`;

// 1. Grid mode classes for 2..6 seats + focus toggle
const grid6 = StudioBoardUX.gridModeClass(6, null);
const focus2 = StudioBoardUX.gridModeClass(6, 2);

// 2. Life status: negative life on eliminated seat must show 0, never negative
const elimNeg = StudioBoardUX.lifeStatus({{ seat: 3, life: -17, lost: true }});
const critical = StudioBoardUX.lifeStatus({{ seat: 1, life: 5, lost: false }});
const warn = StudioBoardUX.lifeStatus({{ seat: 2, life: 10, lost: false }});
const ok = StudioBoardUX.lifeStatus({{ seat: 0, life: 40, lost: false }});

// 3. The commander damage matrix moved to seat_plate.js (#1933); its tests are in test_play_table_v2_1933.py

// 4. Casting spotlight on stack controller or active casting decision
const castFromStack = StudioBoardUX.detectCastingSeat(
  {{ seat: 0, decision_class: "priority", stack: ["Sol Ring"], stack_controllers: [2] }},
  null
);
const castFromDecision = StudioBoardUX.detectCastingSeat(
  {{ seat: 1, decision_class: "pay_mana", source: "Rhystic Study", stack: [] }},
  {{ seat: 1, decision_class: "pay_mana" }}
);

// 5. Ordered numbered Stack rail with 3 objects (source + published targets)
const pilotState = {{
  players: [
    {{ seat: 0, player_id: "p0", battlefield: [] }},
    {{ seat: 1, player_id: "p1", battlefield: [{{ object_id: "obj-sol", name: "Sol Ring" }}] }},
    {{ seat: 2, player_id: "p2", battlefield: [] }}
  ],
  stack: [
    {{ object_id: "st1", name: "Counterspell", controller_id: "p1", target_names: ["Cultivate"] }},
    {{ object_id: "st2", name: "stack ability (Rhystic Study: Whenever an opponent casts a spell)", controller_id: "p2", target_ids: ["p0"] }},
    {{ object_id: "st3", name: "Cultivate", controller_id: "p0", targets: [] }}
  ]
}};
const rawRail = StudioPlayP1a.buildStackRail(pilotState, seatName);
const stackRail = StudioBoardUX.annotateStackRail(rawRail, {{ "Rhystic Study": {{ type_line: "Enchantment" }} }});

// 6. Log classification & concise shortText without verbose rule-text dumps
const longAbilityLog = StudioBoardUX.classifyLogEntry(
  {{ seat: 2, decision_class: "trigger_order", source: "Rhystic Study", prompt: "Choose the order of the triggered abilities" }},
  "Ability: Rhystic Study: Whenever an opponent casts a spell, you may draw a card unless that player pays {{1}}.",
  {{ "Rhystic Study": {{ type_line: "Enchantment" }} }}
);
const hiddenLog = StudioBoardUX.classifyLogEntry(
  {{ seat: 1, decision_class: "choose_object", private_selection: true, source: "(verdeckt)" }},
  "chooses in secret (hidden until the game ends)",
  {{ "Secret Card": {{ type_line: "Instant" }} }}
);

console.log(JSON.stringify({{
  grid6, focus2, elimNeg, critical, warn, ok,
  castFromStack, castFromDecision, stackRail, longAbilityLog, hiddenLog
}}));
"""
    )

    assert out["grid6"] == ["seats-6"]
    assert out["focus2"] == ["seats-6", "focus-mode"]
    assert out["elimNeg"]["displayLife"] == 0
    assert out["elimNeg"]["dangerLevel"] == "eliminated"
    assert out["critical"]["dangerLevel"] == "critical"
    assert out["warn"]["dangerLevel"] == "warn"
    assert out["ok"]["dangerLevel"] == "ok"

    assert out["castFromStack"]["seat"] == 2 and "Sol Ring" in out["castFromStack"]["label"]
    assert (
        out["castFromDecision"]["seat"] == 1 and "Rhystic Study" in out["castFromDecision"]["label"]
    )

    rail = out["stackRail"]
    assert len(rail) == 3
    assert rail[0]["orderLabel"].startswith("#1") and "resolves first" in rail[0]["orderLabel"]
    assert rail[1]["orderLabel"] == "#2" and rail[1]["zoomCardName"] == "Rhystic Study"
    assert rail[2]["orderLabel"] == "#3" and "Cultivate" in rail[2]["zoomCardName"]
    assert rail[0]["targetSummary"] == "Cultivate"
    assert rail[1]["targetSummary"] == "Seat 1"

    assert out["longAbilityLog"]["icon"] == "⚡"
    assert out["longAbilityLog"]["kind"] == "trigger"
    assert out["longAbilityLog"]["cardName"] == "Rhystic Study"
    assert "draw a card" not in out["longAbilityLog"]["shortText"]
    assert "draw a card" in out["longAbilityLog"]["fullText"]
    assert out["longAbilityLog"]["hasExtraDetail"] is True
    assert out["longAbilityLog"]["collapseKey"] is not None

    assert out["hiddenLog"]["cardName"] is None


def test_partie_js_6_seat_matrix_focus_stack_and_50_event_collapsed_log() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    prompts_js = (STATIC / "prompts.js").read_text(encoding="utf-8")
    hand_js = (STATIC / "hand_ux.js").read_text(encoding="utf-8")
    turn_bar_js = (STATIC / "turn_bar.js").read_text(encoding="utf-8")
    vorspulen_js = (STATIC / "vorspulen.js").read_text(encoding="utf-8")
    boardclick_js = (STATIC / "boardclick.js").read_text(encoding="utf-8")
    replay_js = (STATIC / "replay.js").read_text(encoding="utf-8")
    play_p1a_js = (STATIC / "play_p1a.js").read_text(encoding="utf-8")
    follow_js = (STATIC / "follow.js").read_text(encoding="utf-8")
    snapshot_store_js = (STATIC / "snapshot_store.js").read_text(encoding="utf-8")
    cohort_js = (STATIC / "cohort.js").read_text(encoding="utf-8")
    seat_plate_js = (STATIC / "seat_plate.js").read_text(encoding="utf-8")
    permanent_state_js = (STATIC / "permanent_state.js").read_text(encoding="utf-8")
    motion_js = (STATIC / "motion.js").read_text(encoding="utf-8")
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")

    assert html.index('src="board_ux.js"') < html.index('src="partie.js"')
    assert 'id="table-mode-bar"' in html
    assert 'id="log-search"' in html
    assert "#table.seats-5,#table.seats-6{grid-template-columns:repeat(3,minmax(0,1fr))" in css
    assert ".seat.life-critical{" in css
    assert "#side input.log-search{flex:0 0 auto;min-width:0;" in css
    assert ".line.here details.log-detail,.line.here .log-detail-body{color:inherit}" in css

    # Verify static guards on board_ux.js
    for forbidden in ("innerHTML", "outerHTML", "style=", 'setAttribute("style"', ".toFixed("):
        assert forbidden not in board_js, f"board_ux.js must not contain {forbidden}"
    for sink in ("document.", "window.", "fetch(", "eval("):
        assert sink not in board_js, f"board_ux.js must remain pure without {sink}"

    # Boot partie.js in a rich lightweight DOM in Node and test 6 seats, Focus/Grid toggle,
    # Commander matrix, eliminated seat non-negative life, stack order, 55 log events + 5 triggers
    script = f"""
const elements = new Map();
function makeEl(tag, id) {{
  const listeners = new Map();
  const el = {{
    nodeType: 1,
    tagName: String(tag || "div").toUpperCase(),
    id: id || "",
    className: "",
    dataset: {{}},
    children: [],
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    options: [],
    title: "",
    style: {{}},
    parentNode: null,
    _text: "",
    classList: {{
      _set: new Set(),
      add(...cs) {{ cs.forEach(c => this._set.add(c)); el.className = [...this._set].join(" "); }},
      remove(...cs) {{ cs.forEach(c => this._set.delete(c)); el.className = [...this._set].join(" "); }},
      toggle(c, f) {{ if (f === undefined ? !this._set.has(c) : f) this._set.add(c); else this._set.delete(c); el.className = [...this._set].join(" "); }},
      contains(c) {{ return this._set.has(c); }}
    }},
    get textContent() {{
      return this._text + this.children.map(c => c.textContent || "").join(" ");
    }},
    set textContent(v) {{
      this._text = String(v ?? "");
      this.children = [];
    }},
    setAttribute(k, v) {{ this[k] = String(v); }},
    getAttribute(k) {{ return this[k] ?? null; }},
    append(...kids) {{
      for (const k of kids.flat()) {{
        if (k === null || k === undefined || k === false) continue;
        if (typeof k === "string" || typeof k === "number") {{
          this._text += String(k);
        }} else {{
          k.parentNode = this;
          this.children.push(k);
        }}
      }}
    }},
    replaceChildren(...kids) {{ this._text = ""; this.children = []; this.append(...kids); }},
    replaceWith(other) {{
      if (!this.parentNode) return;
      const idx = this.parentNode.children.indexOf(this);
      if (idx >= 0) {{ other.parentNode = this.parentNode; this.parentNode.children[idx] = other; }}
    }},
    remove() {{
      if (!this.parentNode) return;
      this.parentNode.children = this.parentNode.children.filter(c => c !== this);
    }},
    addEventListener(type, fn) {{
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    }},
    dispatch(type, ev) {{
      for (const fn of listeners.get(type) || []) fn(ev || {{ target: this, currentTarget: this, stopPropagation() {{}}, preventDefault() {{}} }});
    }},
    click() {{ this.dispatch("click"); }},
    closest() {{ return null; }},
    scrollIntoView() {{}},
    focus() {{}},
    querySelectorAll(sel) {{
      const out = [];
      const walk = (node) => {{
        for (const c of node.children || []) {{
          if (sel === "button:not([disabled])" && c.tagName === "BUTTON" && !c.disabled) out.push(c);
          if (sel === "input:not([disabled]), button:not([disabled])" && (c.tagName === "INPUT" || c.tagName === "BUTTON") && !c.disabled) out.push(c);
          walk(c);
        }}
      }};
      walk(this);
      return out;
    }},
    querySelector(sel) {{ return this.querySelectorAll(sel)[0] || null; }}
  }};
  return el;
}}
for (const id of [
  "brand", "top", "game-select", "sim-pill", "game-info", "concede-btn", "delete-game", "new-game",
  "bridge-status", "conn-status", "sr-announce", "controls", "replay-controls", "first", "prev-turn",
  "back", "play", "next", "next-turn", "turn-jump", "skip", "position", "replay-note", "speed",
  "hold-confirm-wrap", "hold-confirm-toggle",
  "pass-element", "pass-once", "pass-continue", "pass-to-my-turn", "pass-rule", "where", "ff-status",
  "phase-bar", "table-mode-bar", "board-bar", "table", "spectator-status", "human-decision", "now",
  "own-combat", "stack", "stack-count", "log-search", "log", "decision-bar", "hand-dock", "mana-stage-bar",
  "hand-title", "hand-summary", "hand", "preview", "preview-info", "board-menu", "board-links", "modal",
  "modal-box", "toast"
]) elements.set(id, makeEl(id === "log-search" ? "input" : "div", id));
elements.get("hold-confirm-toggle").checked = true;
elements.get("skip").checked = false;

const document = {{
  getElementById: (id) => elements.get(id) || null,
  createElement: (tag) => makeEl(tag, ""),
  createTextNode: (t) => ({{ nodeType: 3, textContent: String(t) }}),
  addEventListener() {{}},
  querySelectorAll() {{ return []; }},
  querySelector() {{ return null; }},
  activeElement: null
}};
const window = {{ addEventListener() {{}}, location: {{ search: "" }}, innerWidth: 1280 }};
const location = window.location;
const history = {{ replaceState() {{}} }};
const sessionStorage = {{ getItem() {{ return null; }}, removeItem() {{}} }};
const StudioUI = {{
  germanError: (e) => String(e),
  classifyError: () => ({{ title: "F", sentence: "S", actions: [] }}),
  renderErrorCard: () => makeEl("div"),
  sanitizeTechnicalText: (s) => s,
  kids: (...a) => a.flat().filter(Boolean),
  setControlsBusy() {{}},
  createBusyView: () => null
}};

const players6 = Array.from({{ length: 6 }}, (_, s) => ({{
  seat: s,
  life: s === 1 ? 4 : s === 2 ? 9 : s === 3 ? -17 : 40,
  poison: 0,
  hand_count: 4,
  hand: ["Sol Ring"],
  hand_ids: [`hand-${{s}}`],
  library_count: 80,
  lost: s === 3,
  won: false,
  battlefield: s === 0 ? [{{ object_id: "b1", name: "Sol Ring", tapped: false }}] : [],
  graveyard: [],
  command: ["Chulane, Teller of Tales"],
  command_ids: [`cmd-${{s}}`],
  exile_count: 0,
  exile: []
}}));

const frames = [];
// 45 distinct minor-free cast/action frames + 6 identical Rhystic Study triggers + 4 more events = 55 events
for (let i = 0; i < 45; i++) {{
  frames.push({{
    n: i + 1,
    turn: Math.floor(i / 4) + 1,
    phase: "precombat_main",
    step: "precombat_main",
    active_seat: i % 6,
    seat: i % 6,
    decision_class: "priority",
    prompt: "Priority: choose an action",
    options: 2,
    chosen: [`Sol Ring — Activate: {{T}}: Add {{C}}{{C}}.`],
    source: "Sol Ring",
    players: players6,
    stack: i === 44 ? ["Counterspell", "Sol Ring", "Cultivate"] : [],
    stack_ids: i === 44 ? ["s1", "s2", "s3"] : [],
    stack_controllers: i === 44 ? [2, 0, 1] : [],
    commanders: {{
      0: {{
        commanders: [{{ name: "Chulane, Teller of Tales", casts: 1 }}],
        received: [{{ fromSeat: 1, fromName: "Krenko", total: 16 }}, {{ fromSeat: 2, fromName: "Atraxa", total: 21 }}]
      }}
    }}
  }});
}}
for (let t = 0; t < 6; t++) {{
  frames.push({{
    n: 46 + t,
    turn: 12,
    phase: "precombat_main",
    step: "precombat_main",
    active_seat: 0,
    seat: 2,
    decision_class: "trigger_order",
    prompt: "Sort triggers",
    options: 2,
    chosen: ["Ability: Rhystic Study: Whenever an opponent casts a spell, draw a card."],
    source: "Rhystic Study",
    players: players6,
    stack: ["Counterspell", "Sol Ring", "Cultivate"],
    stack_controllers: [2, 0, 1],
    commanders: frames[0].commanders
  }});
}}
for (let k = 0; k < 4; k++) {{
  frames.push({{
    n: 52 + k,
    turn: 12,
    phase: "combat",
    step: "declare_attackers",
    active_seat: 0,
    seat: 0,
    decision_class: "declare_attacker",
    prompt: "Angreifer bestimmen",
    options: 1,
    chosen: ["Chulane attacks Seat 2"],
    source: "Chulane, Teller of Tales",
    players: players6,
    stack: [],
    commanders: frames[0].commanders
  }});
}}

const fetch = async (path) => {{
  const ok = (payload) => ({{ ok: true, status: 200, statusText: "OK", json: async () => payload }});
  if (path === "/api/games") return ok([{{ game_id: "g6", running: false, frames: frames.length, header: {{ seats: players6.map((_, i) => ({{ seat: i, deck_id: `d${{i}}`, commanders: [`Cmd ${{i+1}}`] }})) }} }}]);
  if (path.startsWith("/api/games/g6?")) return ok({{
    start: 0, total: frames.length, running: false, interactive: false, cohort: "played",
    header: {{ seed: 42, engine_commit: "abc", seats: players6.map((_, i) => ({{ seat: i, deck_id: `d${{i}}`, commanders: [`Cmd ${{i+1}}`] }})) }},
    result: {{ status: "finished", winner_seats: [0] }},
    frames
  }});
  if (path === "/api/public-cards") return ok({{ "Sol Ring": {{ type_line: "Artifact" }}, "Rhystic Study": {{ type_line: "Enchantment" }} }});
  return ok({{}});
}};

{prompts_js}
{hand_js}
{turn_bar_js}
{board_js}
{seat_plate_js}
{permanent_state_js}
{vorspulen_js}
{boardclick_js}
{replay_js}
{play_p1a_js}
{follow_js}
{snapshot_store_js}
{cohort_js}
{motion_js}
{partie_js.replace("start();", "window.__bootPromise = start();")}

(async () => {{
  await window.__bootPromise;
  go(44);
  const tableEl = elements.get("table");
  const seatPanels = tableEl.children.filter(c => (c.className || "").includes("seat"));
  const elimSeat = seatPanels[3];
  const elimText = elimSeat.textContent;
  const stackNodes = elements.get("stack").children;

  // Toggle Focus Mode on seat 0
  toggleFocusSeat(0);
  const focusClasses = tableEl.className;
  const modeBarHiddenWhenFocused = elements.get("table-mode-bar").hidden;
  toggleFocusSeat(null);
  const gridClasses = tableEl.className;

  const logChildren = elements.get("log").children;
  const groupedTriggers = logChildren.filter(c => (c.className || "").includes("log-group-tile"));

  // Filter log by Rhystic, then clear search and ensure collapsed children stay visible
  elements.get("log-search").value = "Rhystic";
  elements.get("log-search").dispatch("input");
  const visibleAfterFilter = logChildren.filter(c => !c.hidden).length;
  elements.get("log-search").value = "";
  elements.get("log-search").dispatch("input");
  const hiddenChildrenInGroup = groupedTriggers[0]
    ? groupedTriggers[0].querySelectorAll("input:not([disabled]), button:not([disabled])").filter(() => false).length
    : 0;
  const anyCollapsedChildHidden = groupedTriggers[0]
    ? [...(groupedTriggers[0].children[1]?.children || [])].some((c) => Boolean(c.hidden))
    : true;

  // Clicking a nested button inside a .stack-item must NOT open Card Zoom
  elements.get("modal").hidden = true;
  const firstStackRow = stackNodes[0];
  const fakeChildBtn = {{ closest: (sel) => (sel === "button" ? {{}} : null) }};
  if (firstStackRow) {{
    firstStackRow.dispatch("click", {{ target: fakeChildBtn, shiftKey: false }});
  }}
  const stackBtnClickOpenedModal = !elements.get("modal").hidden;

  const handTile = elements.get("hand").children.find(c => (c.className || "").includes("hand-card"));
  const handMain = handTile ? handTile.children.find(c => (c.className || "").includes("hand-card-main")) : null;
  const handObjectId = handTile ? (handTile.dataset.objectId || handTile["data-object-id"]) : null;
  elements.get("toast").textContent = "";
  if (handMain) handMain.dispatch("click", {{ shiftKey: false }});
  const handClickToast = elements.get("toast").textContent;

  console.log(JSON.stringify({{
    seatCount: seatPanels.length,
    elimContainsNeg17: elimText.includes("-17"),
    elimTextSample: elimText.slice(0, 60),
    elimIsPlaque: elimSeat.className.includes("plaque"),
    seat1Danger: seatPanels[1].className,
    seat2Spotlight: seatPanels[2].className,
    focusClasses,
    modeBarHiddenWhenFocused,
    gridClasses,
    stackItems: stackNodes.length,
    stackFirstText: stackNodes[0] ? stackNodes[0].textContent : "",
    logTotalDomNodes: logChildren.length,
    groupedTriggerCount: groupedTriggers.length,
    firstGroupBadge: groupedTriggers[0] ? groupedTriggers[0].dataset.collapseCount : null,
    visibleAfterFilter,
    anyCollapsedChildHidden,
    stackBtnClickOpenedModal,
    handObjectId,
    handMainTag: handMain ? handMain.tagName : null,
    handClickToast,
    handStrip: elements.get("hand").dataset.handStrip,
    missingModules: [...missingModuleNotes]
  }}));
  clearTimeout(toastTimer);
  if (typeof tickerFlashTimer !== "undefined") clearTimeout(tickerFlashTimer);
  clearTimeout(state.timer);
  clearTimeout(state.poll);
}})();
"""
    out = _run_node(script)
    assert out["missingModules"] == []
    assert out["seatCount"] == 6
    assert out["elimContainsNeg17"] is False
    assert "eliminated" in out["elimTextSample"]
    assert "life-critical" in out["seat1Danger"]
    assert "casting-spotlight" in out["seat2Spotlight"]
    assert "focus-mode" in out["focusClasses"]
    assert out["modeBarHiddenWhenFocused"] is False
    # MP-17 (#1942): seat 3 is out in this frame, so the eliminated seat is a memorial plaque and the
    # grid carries the contracted marker (the grid class keeps the total seat count)
    assert out["elimIsPlaque"] is True
    assert out["gridClasses"] == "seats-6 contracted"
    assert out["stackItems"] == 3
    assert "#1" in out["stackFirstText"]
    assert out["groupedTriggerCount"] == 1
    assert out["firstGroupBadge"] == "6"
    assert out["visibleAfterFilter"] >= 1
    assert out["anyCollapsedChildHidden"] is False
    assert out["stackBtnClickOpenedModal"] is False
    assert out["handObjectId"] == "hand-2"
    assert out["handMainTag"] == "BUTTON"
    assert "Sol Ring" in out["handClickToast"]
    assert float(out["handStrip"]) >= 56.0


# ---- #1947 (MP-22): passing torch, turn-order compass, optional arc layout --------------------
# Pure projections of engine-published frame values (active seat, lost flags, the seat ring) in
# StudioBoardUX; partie.js only turns them into classes and DOM. Folded into this file on purpose:
# a new test file would break the unweighted-file limit of tests/unit/test_pytest_shards.py.


def test_board_ux_torch_model_clockwise_reversed_and_eliminations() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    out = _run_node(
        f"""
{board_js}
const P = (n, lost = []) => Array.from({{ length: n }}, (_, s) => ({{ seat: s, lost: lost.includes(s) }}));
const result = {{
  nextCw: StudioBoardUX.nextSeatInTurn(P(6), 2, 1),
  nextCcw: StudioBoardUX.nextSeatInTurn(P(6), 2, -1),
  nextSkipLost: StudioBoardUX.nextSeatInTurn(P(6, [3]), 2, 1),
  nextWrap: StudioBoardUX.nextSeatInTurn(P(6), 5, 1),
  nextAlone: StudioBoardUX.nextSeatInTurn(P(4, [1, 2, 3]), 0, 1),
  nextInvalid: StudioBoardUX.nextSeatInTurn(P(4), 9, 1),
  compassTop: StudioBoardUX.compassPoint(0, 6),
  compassBottom: StudioBoardUX.compassPoint(3, 6),
  torch: StudioBoardUX.torchModel(P(6, [3]), 2, 1),
  torchReversed: StudioBoardUX.torchModel(P(6), 2, -1),
  torchNoActive: StudioBoardUX.torchModel(P(6), null, 1),
}};
console.log(JSON.stringify(result));
"""
    )

    assert out["nextCw"] == 3
    assert out["nextCcw"] == 1
    assert out["nextSkipLost"] == 4  # eliminated seat 3 is skipped, never named next
    assert out["nextWrap"] == 0
    assert out["nextAlone"] is None  # only one seat alive: no next seat is claimed
    assert out["nextInvalid"] is None

    assert out["compassTop"] == {"x": 50, "y": 12}  # seat 0 at the top of the ring
    assert out["compassBottom"] == {"x": 50, "y": 88}

    torch = out["torch"]
    assert torch["activeSeat"] == 2
    assert torch["nextSeat"] == 4  # seat 3 is out, so the torch passes to seat 4
    assert torch["direction"] == 1
    assert [n["state"] for n in torch["nodes"]] == ["idle", "idle", "active", "out", "next", "idle"]
    assert re.search(r"A 27 27 0 0 1 ", torch["arcPath"])  # sweep=1: clockwise arc

    reversed_torch = out["torchReversed"]
    assert reversed_torch["nextSeat"] == 1
    assert re.search(r"A 27 27 0 0 0 ", reversed_torch["arcPath"])  # sweep=0: reversed arc

    assert out["torchNoActive"] is None


def test_board_ux_turn_direction_needs_two_adjacent_steps_on_the_live_ring() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    out = _run_node(
        f"""
{board_js}
const TDI = StudioBoardUX.turnDirectionInfo;
const at = (seat, lost = []) => ({{ seat, lost }});
const seq = (seats, lostFrom = {{}}) => seats.map((s, i) => at(s, lostFrom[i] || []));
const result = {{
  singleFrame: TDI([0], 0, 4),
  noChange: TDI([0, 0, 0], 0, 4),
  // one adjacent step is not corroborated yet
  oneStep: TDI([0, 1], 1, 4),
  clockwise: TDI([0, 1, 2], 2, 4),
  reversed: TDI([3, 2, 1], 1, 4),
  // a jump to the opposite seat carries no direction
  oppositeThenStep: TDI([0, 2, 3], 3, 4),
  // 5 seats, seats 1 and 2 out: 0 -> 3 is the clockwise neighbour on the live ring {{0,3,4}} (not the
  // counter-clockwise reading of the raw ring), then 3 -> 4 is clockwise again
  skipOut: TDI(seq([4, 0, 3, 4], {{ 1: [1, 2], 2: [1, 2], 3: [1, 2] }}), 4, 5),
  skipOutNext: StudioBoardUX.torchModel(
    [0, 1, 2, 3, 4].map((seat) => ({{ seat, lost: seat === 1 || seat === 2 }})), 3, 1).nextSeat,
  skipOutOnlyOne: TDI(seq([0, 3], {{ 1: [1, 2] }}), 3, 5),
  // an extra turn / a jump over a live seat in between never flips the display to an observed
  // counter-clockwise: 1 -> 3 (jump) -> 2 is one adjacent step after a non-adjacent one
  extraTurnJump: TDI([1, 3, 2], 2, 5),
  extraTurnRepeat: TDI([1, 2, 2, 3], 3, 4),
  eliminatedEnd: TDI(seq([1, 2, 3], {{ 1: [2], 2: [2] }}), 3, 4),
  twoAliveOnly: TDI(seq([0, 1, 0], {{ 1: [2, 3], 2: [2, 3] }}), 0, 4),
  staleEntries: TDI([null, 0, 1, 2], 2, 4),
  empty: TDI([], 0, 4),
  noCurrent: TDI([0, 1], null, 4),
  anchorMismatch: TDI([0, 1, 2], 1, 4),
}};
console.log(JSON.stringify(result));
"""
    )
    projection = {"direction": 1, "observed": False}
    assert out["singleFrame"] == projection and out["noChange"] == projection
    assert out["oneStep"] == projection  # a single step is a projection, honestly flagged
    assert out["clockwise"] == {"direction": 1, "observed": True}
    assert out["reversed"] == {"direction": -1, "observed": True}
    assert out["oppositeThenStep"] == projection
    # eliminated seats are skipped on the ring: 4 -> 0 -> 3 -> 4 is clockwise on {0,3,4}
    assert out["skipOut"] == {"direction": 1, "observed": True}
    assert out["skipOutNext"] == 4  # the next live seat, never an eliminated one
    assert out["skipOutOnlyOne"] == projection
    assert out["extraTurnJump"] == projection
    # a repeated seat (an extra turn) is no direction change: 1 -> 2 -> (2) -> 3 stays clockwise
    assert out["extraTurnRepeat"] == {"direction": 1, "observed": True}
    assert out["eliminatedEnd"] == projection
    assert out["twoAliveOnly"] == projection
    assert out["staleEntries"] == {"direction": 1, "observed": True}
    assert out["empty"] == projection and out["noCurrent"] == projection
    assert out["anchorMismatch"] == projection  # the history must end at the current seat


def test_partie_torch_static_wiring() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")

    # The horseshoe arc layout is a later package (build plan #1947): none of it is here, and the
    # controls row got no new element (the compass sits in the phase bar).
    for gone in (
        "arcMode",
        "arcLayoutModel",
        "setArcMode",
        "arc-mode",
        "arc-bay",
        "layout-arc",
        "torch-slot",
    ):
        assert gone not in partie_js and gone not in partie_css and gone not in partie_html, gone
        assert gone not in board_js, gone

    # renderView computes the pure model once; seatPanel consumes it via viewLayout.
    assert "StudioBoardUX.torchModel(" in partie_js
    assert "StudioBoardUX.turnDirectionInfo(" in partie_js
    assert "viewLayout" in partie_js
    assert '"torch-active"' in partie_js and '"torch-next"' in partie_js
    assert "(projected)" in partie_js  # the next seat always stays a projection
    assert "bar.append(track, viewLayout.compass, waitBox)" in partie_js  # compass in the phase bar
    # the seat render key carries the torch, or the ring would not move with the turn
    assert "previewSig, fanSig, layoutSig]" in partie_js

    # Geometry-free torch (#1977 item 10): no automatic view switching, no seat chrome in the plate.
    torch_wiring = partie_js.split("let viewLayout", 1)[1]
    assert "toggleFocusSeat(torch" not in torch_wiring and "focusSeat = torch" not in torch_wiring
    assert "torch-next-pill" not in partie_js and "torch-rest" not in partie_js
    # the next seat is marked by a dashed outline and the plate's title, not by a new pill
    assert ".seat.torch-next:not(" in partie_css and "border-style:dashed" in partie_css
    # the compass is ring + arrow only (no unreadable numerals) with a <title> child
    compass = partie_js.split("function buildTorchCompass(", 1)[1].split("\n}\n", 1)[0]
    assert "torch-node-label" not in compass and 'createElementNS(SVG_NS, "title")' in compass

    # Spotlight colours: --warn (gold is reserved for .seat.human-turn by the foundation guard), and the
    # torch never overrides the casting / waiting / human-turn seat states (same specificity, later).
    assert (
        ".seat.torch-active:not(.casting-spotlight):not(.human-turn):not(.waiting-decision){border-color:var(--warn)"
        in partie_css
    )
    assert ".torch-arc{fill:none;stroke:var(--warn);stroke-width:2" in partie_css
    torch_rules = "".join(line for line in partie_css.splitlines() if "torch" in line)
    for forbidden in ("filter:", "will-change", "animation", "transition", "@keyframes"):
        assert forbidden not in torch_rules, forbidden
    for layout in ("width:", "height:", "margin", "padding", "border-width"):
        torch_seat_rules = "".join(
            line for line in torch_rules.splitlines() if line.startswith(".seat.torch")
        )
        assert layout not in torch_seat_rules, layout  # seat plates keep their geometry

    # board_ux.js stays a pure projection module (same guards as #1824/#1825).
    for forbidden in ("innerHTML", "outerHTML", "style=", 'setAttribute("style"', ".toFixed("):
        assert forbidden not in board_js, f"board_ux.js must not contain {forbidden}"
    for sink in ("document.", "window.", "fetch(", "eval("):
        assert sink not in board_js, f"board_ux.js must remain pure without {sink}"


# ---- #1942 (MP-17 partial): table contraction on elimination, memorial plaque, final duel -------
# Pure projection of the published lost flags (board_ux.js); partie.js applies it. Folded into this file
# on purpose (shard limit). Placement, loss reason and causer are not published (#1905): unknown.


def _mp17_model_script(body: str) -> dict:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    return _run_node(board_js + "\nconst UX = StudioBoardUX;\n" + body)


def test_mp17_contraction_model_counts_survivors_and_marks_the_duel() -> None:
    out = _mp17_model_script(
        """
const P = (lostSeats, wonSeat = -1) => [0, 1, 2, 3, 4, 5].map((s) => ({
  seat: s, lost: lostSeats.includes(s), won: s === wonSeat
}));
const m = UX.tableContractionModel;
console.log(JSON.stringify({
  full: m(P([])),
  oneOut: m(P([5])),
  firstSeatOut: m(P([0])),
  duel: m(P([1, 3, 4, 5])),
  winnerStillAlive: m(P([1, 3, 4, 5], 0)),
  twoSeatGame: m([{ seat: 0 }, { seat: 1 }]),
  threeSeatOneOut: m([{ seat: 0 }, { seat: 1 }, { seat: 2, lost: true }]),
  empty: m([]),
  noArg: m(null)
}));
"""
    )
    assert out["full"] == {
        "seats": [0, 1, 2, 3, 4, 5],
        "aliveSeats": [0, 1, 2, 3, 4, 5],
        "lostSeats": [],
        "total": 6,
        "survivors": 6,
        "contracted": False,
        "duel": False,
    }
    assert out["oneOut"]["survivors"] == 5 and out["oneOut"]["contracted"] is True
    assert out["oneOut"]["duel"] is False and out["oneOut"]["lostSeats"] == [5]
    assert out["firstSeatOut"]["aliveSeats"] == [1, 2, 3, 4, 5]
    assert out["duel"]["survivors"] == 2 and out["duel"]["duel"] is True
    assert out["duel"]["aliveSeats"] == [0, 2] and out["duel"]["lostSeats"] == [1, 3, 4, 5]
    # The winner (won, not lost) still counts as a survivor of the duel.
    assert out["winnerStillAlive"]["duel"] is True
    assert out["winnerStillAlive"]["aliveSeats"] == [0, 2]
    # a game that STARTS with two seats is not a duel: the final duel needs an elimination
    assert out["twoSeatGame"]["duel"] is False and out["twoSeatGame"]["contracted"] is False
    # three seats with one out is a final duel
    assert out["threeSeatOneOut"]["duel"] is True and out["threeSeatOneOut"]["contracted"] is True
    assert out["empty"]["total"] == 0 and out["empty"]["contracted"] is False
    assert out["noArg"]["total"] == 0


def test_mp17_contraction_grid_classes_keep_the_total_and_validate_focus_by_seat() -> None:
    out = _mp17_model_script(
        """
const P = (lostSeats) => [0, 1, 2, 3, 4, 5].map((s) => ({ seat: s, lost: lostSeats.includes(s) }));
const g = UX.contractionGridClasses;
console.log(JSON.stringify({
  notContracted: g(UX.tableContractionModel(P([])), null),
  fiveAlive: g(UX.tableContractionModel(P([5])), null),
  focusHighSeat: g(UX.tableContractionModel(P([4])), 5),
  focusDeadSeat: g(UX.tableContractionModel(P([4])), 4),
  duel: g(UX.tableContractionModel(P([1, 3, 4, 5])), null),
  empty: g(UX.tableContractionModel([]), null)
}));
"""
    )
    # The grid keeps the TOTAL seat count: every seat (a plaque included) stays a grid cell, so the
    # table never needs more rows than before (a survivor-count grid made 5 seats scroll at 1440x900).
    assert out["notContracted"] == ["seats-6"]
    assert "contracted" not in out["empty"]
    assert out["fiveAlive"] == ["seats-6", "contracted"]
    # A focus on a surviving seat is kept; on the eliminated seat itself it is dropped.
    assert out["focusHighSeat"] == ["seats-6", "focus-mode", "contracted"]
    assert out["focusDeadSeat"] == ["seats-6", "contracted"]
    assert out["duel"] == ["seats-6", "contracted", "duel"]


def test_mp17_partie_contraction_static_wiring_and_a22_honesty() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    # One applied layout, frozen while a human decision is open (atLiveTail), dropped on the finished
    # end frame (classic postgame board); the panels read the same helper as the grid.
    assert "contractionModel && !atLiveTail" in partie_js
    assert "state.appliedTable = contractionModel" in partie_js
    assert "if (viewFinished) state.appliedTable = null;" in partie_js
    assert "StudioBoardUX.contractionGridClasses(layoutModel, state.focusSeat)" in partie_js
    assert "function effectiveTableLayout(frame, contractionModel)" in partie_js
    assert "const layoutModel = viewFinished ? null : effectiveTableLayout(frame);" in partie_js
    assert "layoutModel.lostSeats.includes(player.seat)" in partie_js
    assert "finale-banner" in partie_js and "FINALE" in partie_js
    # A-22 honesty: placement / reason / causer are unknown, exactly once each; nothing derives a rank.
    # Scoped to the plaque's own spans: the director's summary lines (MP-28) carry the same honesty
    # words in their own text form and are pinned by the MP-28 tests.
    assert partie_js.count('h("span", null, "Placement: unknown")') == 1
    assert partie_js.count('h("span", null, "Reason: unknown")') == 1
    assert partie_js.count('h("span", null, "Eliminated by: unknown")') == 1
    # no torch on a plaque; the FINALE banner is rebuilt only when its content changes
    assert (
        "const isTorchActive = Boolean(torch && torch.activeSeat === player.seat && !isPlaque)"
        in partie_js
    )
    assert "barKey" in partie_js and "modeBar.dataset.barKey" in partie_js
    for banned in ("placementRank", "eliminationOrder"):
        assert banned not in partie_js and banned not in board_js
    for name in ("tableContractionModel", "contractionGridClasses"):
        assert f"{name}," in board_js
    # geometry only on loss, no animation: the contraction CSS has no animation / transition / keyframes
    block = css.split("Table contraction, memorial plaque", 1)[1].split(".table-mode-bar{", 1)[0]
    for forbidden in ("animation", "transition", "@keyframes", "will-change"):
        assert forbidden not in block, forbidden
    assert ".seat.plaque{" in css and ".finale-banner{" in css


@pytest.mark.parametrize("seats", [5, 6])
def test_native_commander_matrix_modal_keyboard_and_live_restore_2178(
    monkeypatch: pytest.MonkeyPatch, seats: int
) -> None:
    monkeypatch.setenv("PLAY_2178_SEATS", str(seats))
    result = _drive(STATIC, "commander_matrix_keyboard_2178.js")
    assert result["cases"] == [
        {
            "seats": seats,
            "named": True,
            "tabContained": True,
            "backgroundInert": True,
            "untouchedAmounts": True,
            "restoredExact": True,
            "restoredReplacement": True,
            "restoredOverflow": True,
            "restoredSeatFallback": True,
            "posts": 0,
        }
    ]
