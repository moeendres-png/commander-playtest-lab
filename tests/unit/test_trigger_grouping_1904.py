"""Tests for #1904 (PLAY follow-up to #1825): identical triggered/activated abilities on the
stack rail are grouped with a xN counter (display only, keyed on the identity the frame
itself publishes: controller id + verbatim published name + published targets), and the game
log can be pinned so its scroll position survives while the game moves on (pin persisted in
localStorage). Follows the Node DOM-shim pattern of
test_play_board_grid_matrix_stack_log_1824_1825.py.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def test_1904_static_hooks() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert 'id="log-pin"' in html
    assert 'aria-pressed="false"' in html
    assert "function groupStackRail" in partie_js
    assert "function stackGroupKey" in partie_js
    assert "studio.partie.logPinned" in partie_js
    # Grouping must stay display-only: renderStackRail still renders the full rail and the
    # header badge still counts stack objects, not rows.
    assert "countBadge.textContent = rail.length" in partie_js


_PRELUDE = r"""
const elements = new Map();
function makeEl(tag, id) {
  const listeners = new Map();
  const el = {
    nodeType: 1,
    tagName: String(tag || "div").toUpperCase(),
    id: id || "",
    className: "",
    dataset: {},
    children: [],
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    options: [],
    title: "",
    style: {},
    parentNode: null,
    _text: "",
    classList: {
      _set: new Set(),
      add(...cs) { cs.forEach(c => this._set.add(c)); el.className = [...this._set].join(" "); },
      remove(...cs) { cs.forEach(c => this._set.delete(c)); el.className = [...this._set].join(" "); },
      toggle(c, f) { if (f === undefined ? !this._set.has(c) : f) this._set.add(c); else this._set.delete(c); el.className = [...this._set].join(" "); },
      contains(c) { return this._set.has(c); }
    },
    get textContent() {
      return this._text + this.children.map(c => c.textContent || "").join(" ");
    },
    set textContent(v) {
      this._text = String(v ?? "");
      this.children = [];
    },
    setAttribute(k, v) { this[k] = String(v); },
    getAttribute(k) { return this[k] ?? null; },
    append(...kids) {
      for (const k of kids.flat()) {
        if (k === null || k === undefined || k === false) continue;
        if (typeof k === "string" || typeof k === "number") {
          this._text += String(k);
        } else {
          k.parentNode = this;
          this.children.push(k);
        }
      }
    },
    replaceChildren(...kids) { this._text = ""; this.children = []; this.append(...kids); },
    replaceWith(other) {
      if (!this.parentNode) return;
      const idx = this.parentNode.children.indexOf(this);
      if (idx >= 0) { other.parentNode = this.parentNode; this.parentNode.children[idx] = other; }
    },
    remove() {
      if (!this.parentNode) return;
      this.parentNode.children = this.parentNode.children.filter(c => c !== this);
    },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    dispatch(type, ev) {
      for (const fn of listeners.get(type) || []) fn(ev || { target: this, currentTarget: this, stopPropagation() {}, preventDefault() {} });
    },
    click() { this.dispatch("click"); },
    closest() { return null; },
    scrollIntoView() {},
    focus() {},
    querySelectorAll(sel) {
      const out = [];
      const walk = (node) => {
        for (const c of node.children || []) {
          if (sel === "button:not([disabled])" && c.tagName === "BUTTON" && !c.disabled) out.push(c);
          if (sel === "input:not([disabled]), button:not([disabled])" && (c.tagName === "INPUT" || c.tagName === "BUTTON") && !c.disabled) out.push(c);
          walk(c);
        }
      };
      walk(this);
      return out;
    },
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  };
  return el;
}
for (const id of [
  "brand", "top", "game-select", "sim-pill", "game-info", "concede-btn", "delete-game", "new-game",
  "bridge-status", "conn-status", "sr-announce", "controls", "replay-controls", "first", "prev-turn",
  "back", "play", "next", "next-turn", "turn-jump", "skip", "position", "replay-note", "speed",
  "hold-confirm-wrap", "hold-confirm-toggle",
  "pass-element", "pass-once", "pass-continue", "pass-to-my-turn", "pass-rule", "where", "ff-status",
  "phase-bar", "table-mode-bar", "board-bar", "table", "spectator-status", "human-decision", "now",
  "own-combat", "stack", "stack-count", "log-pin", "log-search", "log", "decision-bar", "hand-dock", "mana-stage-bar",
  "hand-title", "hand-summary", "hand", "preview", "preview-info", "board-menu", "board-links", "modal",
  "modal-box", "toast"
]) elements.set(id, makeEl(id === "log-search" ? "input" : "div", id));
elements.get("hold-confirm-toggle").checked = true;
elements.get("skip").checked = false;

const document = {
  getElementById: (id) => elements.get(id) || null,
  createElement: (tag) => makeEl(tag, ""),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
  addEventListener() {},
  querySelectorAll() { return []; },
  querySelector() { return null; },
  activeElement: null
};
const window = { addEventListener() {}, location: { search: "" }, innerWidth: 1280 };
const location = window.location;
const history = { replaceState() {} };
const sessionStorage = { getItem() { return null; }, removeItem() {} };
const localStorage = {
  _m: new Map(),
  getItem(k) { return this._m.has(k) ? this._m.get(k) : null; },
  setItem(k, v) { this._m.set(k, String(v)); },
  removeItem(k) { this._m.delete(k); }
};
const StudioUI = {
  germanError: (e) => String(e),
  classifyError: () => ({ title: "F", sentence: "S", actions: [] }),
  renderErrorCard: () => makeEl("div"),
  sanitizeTechnicalText: (s) => s,
  kids: (...a) => a.flat().filter(Boolean),
  setControlsBusy() {},
  createBusyView: () => null
};

const players2 = Array.from({ length: 2 }, (_, s) => ({
  seat: s,
  life: 40,
  poison: 0,
  hand_count: 4,
  library_count: 80,
  lost: false,
  won: false,
  battlefield: s === 0 ? [{ object_id: "b1", name: "Sol Ring", tapped: false }] : [],
  graveyard: [],
  command: ["Chulane, Teller of Tales"],
  command_ids: [`cmd-${s}`],
  exile_count: 0,
  exile: []
}));

const RHYSTIC = "stack ability (Rhystic Study: Whenever an opponent casts a spell)";
const stackNames = [RHYSTIC, RHYSTIC, RHYSTIC, "Lightning Bolt", "Lightning Bolt", RHYSTIC,
  "stack ability (Draw a card.)", "stack ability (Draw a card.)"];
const stackCtrls = [1, 1, 1, 0, 0, 1, 1, 0];
const stackIds = ["t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8"];

const frames = [];
for (let i = 0; i < 6; i++) {
  frames.push({
    n: i + 1,
    turn: 1,
    phase: "precombat_main",
    step: "precombat_main",
    active_seat: 0,
    seat: i % 2,
    decision_class: "priority",
    prompt: "Priorität: wähle eine Aktion",
    options: 2,
    chosen: ["Sol Ring — Activate: {T}: Add {C}{C}."],
    source: "Sol Ring",
    players: players2,
    stack: i === 5 ? stackNames : [],
    stack_ids: i === 5 ? stackIds : [],
    stack_controllers: i === 5 ? stackCtrls : [],
    commanders: {
      0: {
        commanders: [{ name: "Chulane, Teller of Tales", casts: 1 }],
        received: [{ fromSeat: 1, fromName: "Krenko", total: 3 }]
      }
    }
  });
}

const fetch = async (path) => {
  const ok = (payload) => ({ ok: true, status: 200, statusText: "OK", json: async () => payload });
  if (path === "/api/games") return ok([{ game_id: "g1", running: false, frames: frames.length, header: { seats: players2.map((_, i) => ({ seat: i, deck_id: `d${i}`, commanders: [`Cmd ${i + 1}`] })) } }]);
  if (path.startsWith("/api/games/g1?")) return ok({
    start: 0, total: frames.length, running: false, interactive: false, cohort: "played",
    header: { seed: 42, engine_commit: "abc", seats: players2.map((_, i) => ({ seat: i, deck_id: `d${i}`, commanders: [`Cmd ${i + 1}`] })) },
    result: { status: "finished", winner_seats: [0] },
    frames
  });
  if (path === "/api/public-cards") return ok({ "Sol Ring": { type_line: "Artifact" }, "Rhystic Study": { type_line: "Enchantment" } });
  return ok({});
};
"""

_MAIN = r"""
(async () => {
  await window.__bootPromise;
  go(5);

  // ---- stack rail grouping (DOM) ----
  const stackEl = elements.get("stack");
  const rows = stackEl.children;
  const rowOrders = rows.map(r => r.getAttribute("data-stack-order") || "");
  const rowGroups = rows.map(r => r.getAttribute("data-stack-group-count") || "");
  const firstRowText = rows[0] ? rows[0].textContent : "";

  // ---- groupStackRail key rules (direct, synthetic annotated rail items) ----
  const ability = (over) => Object.assign({
    isAbility: true, faceDown: false, name: "stack ability (Draw a card.)",
    controllerId: "s1", targets: []
  }, over || {});
  const keyCases = {
    threeIdentical: groupStackRail([ability(), ability(), ability()]).map(g => g.items.length),
    differentTargets: groupStackRail([ability(), ability({ targets: ["Sitz 2"] })]).map(g => g.items.length),
    differentController: groupStackRail([ability(), ability({ controllerId: "s2" })]).map(g => g.items.length),
    noController: groupStackRail([ability({ controllerId: "" }), ability({ controllerId: "" })]).map(g => g.items.length),
    faceDown: groupStackRail([ability({ faceDown: true }), ability({ faceDown: true })]).map(g => g.items.length),
    spells: groupStackRail([ability({ isAbility: false }), ability({ isAbility: false })]).map(g => g.items.length),
    nonAdjacent: groupStackRail([ability(), ability({ name: "stack ability (Scry 1.)" }), ability()]).map(g => g.items.length)
  };
  const mixed = [ability({ objectId: "a" }), ability({ objectId: "b" }),
    ability({ objectId: "c", name: "stack ability (Scry 1.)" }), ability({ objectId: "d" })];
  const flattened = groupStackRail(mixed).flatMap(g => g.items.map(i => i.objectId));

  // ---- log pin ----
  const logEl = elements.get("log");
  const pinBtn = elements.get("log-pin");
  const pinInitial = { state: state.logPinned, pressed: pinBtn.getAttribute("aria-pressed") };
  // Give the current log line a geometry the follow-scroll can act on.
  logEl.clientHeight = 300;
  logEl.offsetTop = 0;
  for (const entry of state.lines) { entry.el.offsetTop = 900; entry.el.offsetParent = null; }
  logEl.scrollTop = 111;
  render();
  const scrollUnpinned = logEl.scrollTop;
  pinBtn.click();
  const pinAfterClick = {
    state: state.logPinned,
    pressed: pinBtn.getAttribute("aria-pressed"),
    stored: localStorage.getItem("studio.partie.logPinned"),
    label: pinBtn.textContent
  };
  logEl.scrollTop = 55;
  render();
  const scrollPinned = logEl.scrollTop;
  pinBtn.click();
  logEl.scrollTop = 55;
  render();
  const scrollAfterUnpin = logEl.scrollTop;

  console.log(JSON.stringify({
    rowCount: rows.length,
    rowOrders, rowGroups, firstRowText,
    stackCountBadge: elements.get("stack-count").textContent,
    keyCases, flattened,
    pinInitial, scrollUnpinned, pinAfterClick, scrollPinned, scrollAfterUnpin,
    storedAfterUnpin: localStorage.getItem("studio.partie.logPinned"),
    missingModules: [...missingModuleNotes]
  }));
  clearTimeout(toastTimer);
  if (typeof tickerFlashTimer !== "undefined") clearTimeout(tickerFlashTimer);
  clearTimeout(state.timer);
  clearTimeout(state.poll);
})();
"""


def test_1904_stack_grouping_and_pinnable_log() -> None:
    script = _PRELUDE
    for name in (
        "prompts.js",
        "hand_ux.js",
        "turn_bar.js",
        "board_ux.js",
        "seat_plate.js",
        "permanent_state.js",
        "vorspulen.js",
        "boardclick.js",
        "replay.js",
        "play_p1a.js",
        "follow.js",
        "snapshot_store.js",
        "cohort.js",
        "motion.js",
    ):
        script += "\n" + (STATIC / name).read_text(encoding="utf-8")
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    script += "\n" + partie_js.replace("start();", "window.__bootPromise = start();")
    script += "\n" + _MAIN

    out = _run_node(script)

    assert out["missingModules"] == []
    # 8 stack objects -> 6 rows: the 3 consecutive identical Rhystic triggers collapse
    # into one row; the two identical Lightning Bolts (spells) and the non-consecutive
    # 4th Rhystic trigger and the two Draw triggers of different controllers stay separate.
    assert out["rowCount"] == 6
    assert out["rowGroups"] == ["3", "", "", "", "", ""]
    # Visible order stays the engine order: group row carries position 1, the following
    # rows keep their own positions 4..8 (positions 2 and 3 are inside the group).
    assert out["rowOrders"] == ["1", "4", "5", "6", "7", "8"]
    assert "\u00d73" in out["firstRowText"]
    # Header badge still counts stack objects (8), not rendered rows (6).
    assert out["stackCountBadge"] == "(8)"

    kc = out["keyCases"]
    assert kc["threeIdentical"] == [3]
    assert kc["differentTargets"] == [1, 1]
    assert kc["differentController"] == [1, 1]
    assert kc["noController"] == [1, 1]
    assert kc["faceDown"] == [1, 1]
    assert kc["spells"] == [1, 1]
    assert kc["nonAdjacent"] == [1, 1, 1]
    # Grouping never reorders: flattening the groups reproduces the input order.
    assert out["flattened"] == ["a", "b", "c", "d"]

    # Log pin: off by default; follow-scroll moves the view when unpinned (111 -> 800),
    # the pin click persists the setting and holds the reader's position (55 stays 55),
    # unpinning restores the follow-scroll.
    assert out["pinInitial"] == {"state": False, "pressed": "false"}
    assert out["scrollUnpinned"] == 800
    assert out["pinAfterClick"]["state"] is True
    assert out["pinAfterClick"]["pressed"] == "true"
    assert out["pinAfterClick"]["stored"] == "1"
    assert "Pinned" in out["pinAfterClick"]["label"]
    assert out["scrollPinned"] == 55
    assert out["scrollAfterUnpin"] == 800
    assert out["storedAfterUnpin"] == "0"
