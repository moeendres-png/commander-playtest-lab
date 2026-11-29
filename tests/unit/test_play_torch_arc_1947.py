"""Tests for #1947 (MP-22): Round-Table Passing Torch (seat spotlight + turn-order
compass), observed turn direction, and the optional horseshoe Arc focus layout.

The models are pure projections of engine-published frame values (active seat, lost
flags, seat ring) in StudioBoardUX; partie.js only turns them into classes/DOM.
"""

from __future__ import annotations

import json
import re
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
  dirCw: StudioBoardUX.inferTurnDirection(2, 3, 6),
  dirCcw: StudioBoardUX.inferTurnDirection(3, 2, 6),
  dirOpposite: StudioBoardUX.inferTurnDirection(0, 3, 6),
  dirSame: StudioBoardUX.inferTurnDirection(2, 2, 6),
  dirSkipStep: StudioBoardUX.inferTurnDirection(5, 1, 6),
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

    assert out["dirCw"] == 1
    assert out["dirCcw"] == -1
    assert out["dirOpposite"] is None  # exactly opposite: no direction information
    assert out["dirSame"] is None
    assert out["dirSkipStep"] == 1  # 5 -> 1 over the wrap is a clockwise step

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


def test_board_ux_turn_direction_info_observed_vs_projected() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    out = _run_node(
        f"""
{board_js}
const TDI = StudioBoardUX.turnDirectionInfo;
const result = {{
  singleFrame: TDI([0], 0, 4),
  noChange: TDI([0, 0, 0], 0, 4),
  clockwise: TDI([0, 1], 1, 4),
  reversed: TDI([0, 1, 2, 1], 1, 4),
  oppositeOnly: TDI([0, 2], 2, 4),
  oppositeThenStep: TDI([0, 2, 3], 3, 4),
  staleEntries: TDI([null, 0, 1], 1, 4),
  anchorDiffers: TDI([0, 1, 2], 1, 4),
  empty: TDI([], 0, 4),
  noCurrent: TDI([0, 1], null, 4),
}};
console.log(JSON.stringify(result));
"""
    )

    # No transition seen yet: the direction is the clockwise projection, honestly
    # flagged as not observed.
    assert out["singleFrame"] == {"direction": 1, "observed": False}
    assert out["noChange"] == {"direction": 1, "observed": False}
    # A real transition carries the direction with it.
    assert out["clockwise"] == {"direction": 1, "observed": True}
    assert out["reversed"] == {"direction": -1, "observed": True}
    # A jump to the exactly opposite seat carries no direction information, so the
    # display falls back to the projection even though a transition happened.
    assert out["oppositeOnly"] == {"direction": 1, "observed": False}
    # The most recent differing seat decides (the scan stops there, as partie.js did).
    assert out["oppositeThenStep"] == {"direction": 1, "observed": True}
    # Unpublished entries in the history are skipped, never read as a transition.
    assert out["staleEntries"] == {"direction": 1, "observed": True}
    # The anchor seat is explicit: scanning back from it finds seat 2 -> -1.
    assert out["anchorDiffers"] == {"direction": -1, "observed": True}
    assert out["empty"] == {"direction": 1, "observed": False}
    assert out["noCurrent"] == {"direction": 1, "observed": False}


def test_board_ux_arc_layout_model_roles_and_lift() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    out = _run_node(
        f"""
{board_js}
const P = (n, lost = []) => Array.from({{ length: n }}, (_, s) => ({{ seat: s, lost: lost.includes(s) }}));
const result = {{
  arc: StudioBoardUX.arcLayoutModel(P(6), {{ arcMode: true, humanSeats: [0], focusSeat: null, activeSeat: 2 }}),
  arcFocus: StudioBoardUX.arcLayoutModel(P(6), {{ arcMode: true, humanSeats: [0], focusSeat: 4, activeSeat: 2 }}),
  arcFocusHuman: StudioBoardUX.arcLayoutModel(P(4), {{ arcMode: true, humanSeats: [0], focusSeat: 0, activeSeat: 1 }}),
  arcSpectate: StudioBoardUX.arcLayoutModel(P(5), {{ arcMode: true, humanSeats: [], focusSeat: null, activeSeat: 3 }}),
  arcOff: StudioBoardUX.arcLayoutModel(P(6), {{ arcMode: false, humanSeats: [0], focusSeat: null, activeSeat: 2 }}),
  arcTwoPlayers: StudioBoardUX.arcLayoutModel(P(2), {{ arcMode: true, humanSeats: [0], focusSeat: null, activeSeat: 1 }}),
  lift4: [0, 1, 2, 3].map((i) => StudioBoardUX.arcWingLiftPx(i, 4)),
  lift5: [0, 1, 2, 3, 4].map((i) => StudioBoardUX.arcWingLiftPx(i, 5)),
  liftSingle: StudioBoardUX.arcWingLiftPx(0, 1),
}};
console.log(JSON.stringify(result));
"""
    )

    arc = out["arc"]
    assert arc["baySeat"] == 2  # no focus chosen: the active opponent takes the bay
    assert arc["wingSeats"] == [1, 3, 4, 5]  # exactly the four other opponents in the arc
    assert arc["roles"]["0"]["role"] == "self"
    assert arc["roles"]["2"]["role"] == "bay"
    assert [arc["roles"][str(s)]["liftPx"] for s in (1, 3, 4, 5)] == [28, 3, 3, 28]

    assert out["arcFocus"]["baySeat"] == 4  # an explicit focus choice wins over the active seat
    assert out["arcFocus"]["wingSeats"] == [1, 2, 3, 5]

    focus_human = out["arcFocusHuman"]
    assert focus_human["baySeat"] == 0  # focusing your own seat puts it in the bay
    assert focus_human["roles"]["0"]["role"] == "bay"
    assert focus_human["wingSeats"] == [1, 2, 3]

    spectate = out["arcSpectate"]
    assert spectate["baySeat"] == 3
    assert spectate["wingSeats"] == [0, 1, 2, 4]
    assert all(role["role"] != "self" for role in spectate["roles"].values())

    assert out["arcOff"] is None
    assert out["arcTwoPlayers"] is None  # a two-seat table has no arc to form

    assert out["lift4"] == [28, 3, 3, 28]  # shallow parabola: outer wings drop, middle stays high
    assert out["lift5"] == [28, 7, 0, 7, 28]
    assert out["liftSingle"] == 0


def test_partie_torch_arc_static_wiring() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")

    # The layout toggle sits next to the standard controls; both buttons are wired.
    assert 'id="layout-grid"' in partie_html
    assert 'id="layout-arc"' in partie_html
    assert "setArcMode(true)" in partie_js and "setArcMode(false)" in partie_js
    assert "syncLayoutToggle" in partie_js

    # render() computes both pure models once and seatPanel consumes them via viewLayout.
    assert "StudioBoardUX.torchModel(" in partie_js
    assert "StudioBoardUX.arcLayoutModel(" in partie_js
    # The direction scan is delegated to the pure model: partie.js asks
    # turnDirectionInfo, which itself infers from the observed transition.
    assert "StudioBoardUX.turnDirectionInfo(" in partie_js
    assert "inferTurnDirection(prev, currentSeat, seatCount)" in board_js
    assert "(projected)" in partie_js  # the projected-next marker (new English string)
    # Escape order: in arc mode the arc exit precedes the focus-seat release, so the
    # first Escape keeps the mode bar's "Grid view (Esc)" promise.
    esc_line = next(line for line in partie_js.splitlines() if 'event.key === "Escape"' in line)
    assert esc_line.index("state.arcMode") < esc_line.index("state.focusSeat !== null")
    assert "viewLayout" in partie_js
    assert (
        '"torch-active"' in partie_js
        and '"torch-next"' in partie_js
        and '"torch-rest"' in partie_js
    )
    assert "`arc-${arcSeat.role}`" in partie_js
    assert '"Next"' in partie_js  # the next-seat pill is a new, English UI string
    assert "Grid view" in partie_js and "Arc view" in partie_js

    # Spotlight: warm-amber frame for the active seat, resting seats recede in chrome only.
    # (Colour re-host on the integrated base: --gold is reserved for .seat.human-turn
    # alone by the foundation guard, #1965/#1977 — the torch uses --warn amber.)
    assert ".seat.torch-active{border-color:var(--warn)" in partie_css
    assert ".seat.torch-rest .seat-head,.seat.torch-rest .zone-title{opacity:.88}" in partie_css
    assert (
        ".torch-arc{fill:none;stroke:var(--warn);stroke-width:2" in partie_css
    )  # the 2px torch arc

    # Arc layout: four-column horseshoe, bay in the center, own seat on the near row,
    # and a one-column collapse that also neutralises the wing lift (no clipping).
    assert "#table.arc-mode{grid-template-columns:repeat(4,minmax(0,1fr))}" in partie_css
    assert ".seat.arc-bay{order:2;grid-column:2/4" in partie_css
    assert ".seat.arc-self{order:3;grid-column:1/-1}" in partie_css
    assert ".seat.arc-wing{margin-top:0!important}" in partie_css

    # board_ux.js stays a pure projection module (same guards as #1824/#1825).
    for forbidden in ("innerHTML", "outerHTML", "style=", 'setAttribute("style"', ".toFixed("):
        assert forbidden not in board_js, f"board_ux.js must not contain {forbidden}"
    for sink in ("document.", "window.", "fetch(", "eval("):
        assert sink not in board_js, f"board_ux.js must remain pure without {sink}"


def test_partie_render_torch_spotlight_and_arc_toggle() -> None:
    files = {
        name: (STATIC / name).read_text(encoding="utf-8")
        for name in (
            "prompts.js",
            "hand_ux.js",
            "turn_bar.js",
            "board_ux.js",
            "vorspulen.js",
            "boardclick.js",
            "precommit_ux.js",
            "badge_ux.js",
            "replay.js",
            "play_p1a.js",
            "follow.js",
            "snapshot_store.js",
            "cohort.js",
            "motion.js",
            "audio_ux.js",
            "partie.js",
        )
    }
    script = r"""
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
  "brand", "top", "game-select", "sim-pill", "game-info", "concede-btn", "delete-game", "rematch-btn", "new-game",
  "bridge-status", "conn-status", "sr-announce", "controls", "replay-controls", "first", "prev-turn",
  "back", "play", "next", "next-turn", "turn-jump", "skip", "position", "replay-note", "speed",
  "layout-grid", "layout-arc",
  "hold-confirm-wrap", "hold-confirm-toggle",
  "pass-element", "pass-once", "pass-continue", "pass-to-my-turn", "pass-rule", "where", "ff-status",
  "phase-bar", "table-mode-bar", "board-bar", "table", "spectator-status", "human-decision", "now",
  "own-combat", "postgame-sheet", "stack", "stack-count", "log-search", "log", "decision-bar", "hand-dock", "mana-stage-bar",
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
const StudioUI = {
  germanError: (e) => String(e),
  classifyError: () => ({ title: "F", sentence: "S", actions: [] }),
  renderErrorCard: () => makeEl("div"),
  sanitizeTechnicalText: (s) => s,
  kids: (...a) => a.flat().filter(Boolean),
  setControlsBusy() {},
  createBusyView: () => null
};

const players4 = Array.from({ length: 4 }, (_, s) => ({
  seat: s,
  life: 40,
  poison: 0,
  hand_count: 4,
  library_count: 80,
  lost: false,
  won: false,
  battlefield: [],
  graveyard: [],
  command: ["Cmd " + (s + 1)],
  command_ids: [`cmd-${s}`],
  exile_count: 0,
  exile: []
}));
// Turn order runs 0 -> 1 -> 2, then reverses: 2 -> 1 -> 0.
const actives = [0, 1, 2, 1, 0];
const frames = actives.map((active, i) => ({
  n: i + 1,
  turn: i + 1,
  phase: "precombat_main",
  step: "precombat_main",
  active_seat: active,
  seat: active,
  decision_class: "priority",
  prompt: "Priorität: wähle eine Aktion",
  options: 2,
  chosen: [],
  players: players4,
  stack: [],
  stack_ids: [],
  stack_controllers: [],
  commanders: {}
}));
const header = {
  seed: 7,
  seats: players4.map((_, i) => ({ seat: i, deck_id: `d${i}`, commanders: [`Cmd ${i + 1}`] }))
};
const fetch = async (path) => {
  const ok = (payload) => ({ ok: true, status: 200, statusText: "OK", json: async () => payload });
  if (path === "/api/games") return ok([{ game_id: "g4", running: false, frames: frames.length, header }]);
  if (path.startsWith("/api/games/g4?")) return ok({
    start: 0, total: frames.length, running: false, interactive: false, cohort: "played",
    header,
    result: { status: "finished", winner_seats: [1] },
    frames
  });
  if (path === "/api/public-cards") return ok({});
  return ok({});
};

__PROMPTS_JS__
__HAND_JS__
__TURN_BAR_JS__
__BOARD_JS__
__VORSPULEN_JS__
__BOARDCLICK_JS__
__PRECOMMIT_JS__
__BADGE_JS__
__REPLAY_JS__
__PLAY_P1A_JS__
__FOLLOW_JS__
__SNAPSHOT_JS__
__COHORT_JS__
__MOTION_JS__
__AUDIO_JS__
__PARTIE_JS__

(async () => {
  await window.__bootPromise;
  const tableEl = elements.get("table");
  const modeBar = elements.get("table-mode-bar");
  const panels = () => tableEl.children.filter(c => (c.className || "").split(" ").includes("seat"));

  go(2);  // active seat 2, clockwise: next is seat 3
  const atF2 = {
    tableClass: tableEl.className,
    seat0: panels()[0].className,
    seat2: panels()[2].className,
    seat3: panels()[3].className,
    seat3Text: panels()[3].textContent,
    modeBarHidden: modeBar.hidden,
    modeBarText: modeBar.textContent
  };

  go(3);  // active seat 1 after seat 2: the turn order has reversed, next is seat 0
  const atF3 = {
    seat0: panels()[0].className,
    seat1: panels()[1].className,
    seat2: panels()[2].className
  };

  // A finished game is spectated (state.humanSeats stays empty, as in production replays):
  // bay = active seat 1, the other three seats form the wing arc. The "self" role for a
  // human seat is covered by the pure arcLayoutModel test above.
  setArcMode(true);
  const arcOn = {
    tableClass: tableEl.className,
    seat0: panels()[0].className,
    seat1: panels()[1].className,
    seat2: panels()[2].className,
    seat0MarginTop: panels()[0].style.marginTop || "",
    seat2MarginTop: panels()[2].style.marginTop || "",
    seat3MarginTop: panels()[3].style.marginTop || "",
    modeBarText: modeBar.textContent,
    arcPressed: elements.get("layout-arc").getAttribute("aria-pressed"),
    gridPressed: elements.get("layout-grid").getAttribute("aria-pressed")
  };

  toggleFocusSeat(3);  // focusing a wing seat moves it into the bay
  const arcFocus = {
    seat1: panels()[1].className,
    seat3: panels()[3].className
  };

  toggleFocusSeat(3);  // release the focus again, then leave the arc view
  setArcMode(false);
  const arcOff = {
    tableClass: tableEl.className,
    seat1: panels()[1].className
  };

  console.log(JSON.stringify({ atF2, atF3, arcOn, arcFocus, arcOff }));
})();
"""
    for placeholder, name in (
        ("__PROMPTS_JS__", "prompts.js"),
        ("__HAND_JS__", "hand_ux.js"),
        ("__TURN_BAR_JS__", "turn_bar.js"),
        ("__BOARD_JS__", "board_ux.js"),
        ("__VORSPULEN_JS__", "vorspulen.js"),
        ("__BOARDCLICK_JS__", "boardclick.js"),
        ("__PRECOMMIT_JS__", "precommit_ux.js"),
        ("__BADGE_JS__", "badge_ux.js"),
        ("__REPLAY_JS__", "replay.js"),
        ("__PLAY_P1A_JS__", "play_p1a.js"),
        ("__FOLLOW_JS__", "follow.js"),
        ("__SNAPSHOT_JS__", "snapshot_store.js"),
        ("__COHORT_JS__", "cohort.js"),
        ("__MOTION_JS__", "motion.js"),
        ("__AUDIO_JS__", "audio_ux.js"),
    ):
        script = script.replace(placeholder, files[name])
    script = script.replace(
        "__PARTIE_JS__", files["partie.js"].replace("start();", "window.__bootPromise = start();")
    )
    out = _run_node(script)

    at_f2 = out["atF2"]
    assert at_f2["tableClass"] == "seats-4"
    assert "torch-active" in at_f2["seat2"]
    assert "torch-next" in at_f2["seat3"]
    assert "Next" in at_f2["seat3Text"]
    assert "torch-rest" in at_f2["seat0"]
    assert at_f2["modeBarHidden"] is False
    assert "Turn order" in at_f2["modeBarText"]

    at_f3 = out["atF3"]  # after the reversal the next seat is seat 0, not seat 2
    assert "torch-active" in at_f3["seat1"]
    assert "torch-next" in at_f3["seat0"]
    assert "torch-rest" in at_f3["seat2"]

    arc_on = out["arcOn"]
    assert "arc-mode" in arc_on["tableClass"] and "seats-4" in arc_on["tableClass"]
    assert "focus-mode" not in arc_on["tableClass"]
    assert "arc-bay" in arc_on["seat1"]
    assert "arc-wing" in arc_on["seat0"] and "arc-wing" in arc_on["seat2"]
    assert arc_on["seat0MarginTop"] == "28px"  # outer wings drop along the horseshoe
    assert arc_on["seat2MarginTop"] == ""  # the middle wing stays at the top of the arc
    assert arc_on["seat3MarginTop"] == "28px"
    assert "Arc view" in arc_on["modeBarText"]
    assert arc_on["arcPressed"] == "true" and arc_on["gridPressed"] == "false"

    arc_focus = out["arcFocus"]
    assert "arc-bay" in arc_focus["seat3"]
    assert "arc-wing" in arc_focus["seat1"]

    arc_off = out["arcOff"]
    assert arc_off["tableClass"] == "seats-4"  # toggling back restores the plain grid exactly
    assert "arc-" not in arc_off["seat1"]


def test_partie_escape_leaves_arc_first_and_projected_next_marker() -> None:
    files = {
        name: (STATIC / name).read_text(encoding="utf-8")
        for name in (
            "prompts.js",
            "hand_ux.js",
            "turn_bar.js",
            "board_ux.js",
            "vorspulen.js",
            "boardclick.js",
            "precommit_ux.js",
            "badge_ux.js",
            "replay.js",
            "play_p1a.js",
            "follow.js",
            "snapshot_store.js",
            "cohort.js",
            "motion.js",
            "audio_ux.js",
            "partie.js",
        )
    }
    script = r"""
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
  "brand", "top", "game-select", "sim-pill", "game-info", "concede-btn", "delete-game", "rematch-btn", "new-game",
  "bridge-status", "conn-status", "sr-announce", "controls", "replay-controls", "first", "prev-turn",
  "back", "play", "next", "next-turn", "turn-jump", "skip", "position", "replay-note", "speed",
  "layout-grid", "layout-arc",
  "hold-confirm-wrap", "hold-confirm-toggle",
  "pass-element", "pass-once", "pass-continue", "pass-to-my-turn", "pass-rule", "where", "ff-status",
  "phase-bar", "table-mode-bar", "board-bar", "table", "spectator-status", "human-decision", "now",
  "own-combat", "postgame-sheet", "stack", "stack-count", "log-search", "log", "decision-bar", "hand-dock", "mana-stage-bar",
  "hand-title", "hand-summary", "hand", "preview", "preview-info", "board-menu", "board-links", "modal",
  "modal-box", "toast"
]) elements.set(id, makeEl(id === "log-search" ? "input" : "div", id));
elements.get("hold-confirm-toggle").checked = true;
elements.get("skip").checked = false;
// Nothing is layered above the table: the modal and the board menu start hidden,
// so an Escape reaches the arc/focus layer of the keydown chain.
elements.get("modal").hidden = true;
elements.get("board-menu").hidden = true;

const docListeners = new Map();
const document = {
  getElementById: (id) => elements.get(id) || null,
  createElement: (tag) => makeEl(tag, ""),
  createElementNS: (ns, tag) => makeEl(tag, ""),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
  addEventListener(type, fn) {
    if (!docListeners.has(type)) docListeners.set(type, []);
    docListeners.get(type).push(fn);
  },
  removeEventListener() {},
  querySelectorAll() { return []; },
  querySelector() { return null; },
  activeElement: null
};
const window = { addEventListener() {}, location: { search: "" }, innerWidth: 1280 };
const location = window.location;
const history = { replaceState() {} };
const sessionStorage = { getItem() { return null; }, removeItem() {} };
const StudioUI = {
  germanError: (e) => String(e),
  classifyError: () => ({ title: "F", sentence: "S", actions: [] }),
  renderErrorCard: () => makeEl("div"),
  sanitizeTechnicalText: (s) => s,
  kids: (...a) => a.flat().filter(Boolean),
  setControlsBusy() {},
  createBusyView: () => null
};

const players4 = Array.from({ length: 4 }, (_, s) => ({
  seat: s,
  life: 40,
  poison: 0,
  hand_count: 4,
  library_count: 80,
  lost: false,
  won: false,
  battlefield: [],
  graveyard: [],
  command: ["Cmd " + (s + 1)],
  command_ids: [`cmd-${s}`],
  exile_count: 0,
  exile: []
}));
const actives = [0, 1, 2, 1, 0];
const frames = actives.map((active, i) => ({
  n: i + 1,
  turn: i + 1,
  phase: "precombat_main",
  step: "precombat_main",
  active_seat: active,
  seat: active,
  decision_class: "priority",
  prompt: "Priorität: wähle eine Aktion",
  options: 2,
  chosen: [],
  players: players4,
  stack: [],
  stack_ids: [],
  stack_controllers: [],
  commanders: {}
}));
const header = {
  seed: 7,
  seats: players4.map((_, i) => ({ seat: i, deck_id: `d${i}`, commanders: [`Cmd ${i + 1}`] }))
};
const fetch = async (path) => {
  const ok = (payload) => ({ ok: true, status: 200, statusText: "OK", json: async () => payload });
  if (path === "/api/games") return ok([{ game_id: "g4", running: false, frames: frames.length, header }]);
  if (path.startsWith("/api/games/g4?")) return ok({
    start: 0, total: frames.length, running: false, interactive: false, cohort: "played",
    header,
    result: { status: "finished", winner_seats: [1] },
    frames
  });
  if (path === "/api/public-cards") return ok({});
  return ok({});
};

__PROMPTS_JS__
__HAND_JS__
__TURN_BAR_JS__
__BOARD_JS__
__VORSPULEN_JS__
__BOARDCLICK_JS__
__PRECOMMIT_JS__
__BADGE_JS__
__REPLAY_JS__
__PLAY_P1A_JS__
__FOLLOW_JS__
__SNAPSHOT_JS__
__COHORT_JS__
__MOTION_JS__
__AUDIO_JS__
__PARTIE_JS__

(async () => {
  await window.__bootPromise;
  const tableEl = elements.get("table");
  const modeBar = elements.get("table-mode-bar");
  const compassLabel = () => {
    const svg = modeBar.children.find(c => ((c.getAttribute && c.getAttribute("class")) || "").includes("torch-compass"));
    return svg ? svg.getAttribute("aria-label") : null;
  };
  const esc = () => { for (const fn of docListeners.get("keydown") || []) fn({ key: "Escape", target: null }); };

  go(0);  // first frame: no active-seat transition observed yet -> projected next
  const atStart = { modeBarText: modeBar.textContent, compass: compassLabel() };

  go(2);  // transitions 0 -> 1 -> 2 observed: the next seat is real, no marker
  const atF2 = { modeBarText: modeBar.textContent, compass: compassLabel() };

  setArcMode(true);
  toggleFocusSeat(3);  // a focus seat inside arc mode (it sits in the bay)
  const arcFocus = { tableClass: tableEl.className, modeBarText: modeBar.textContent };

  esc();  // the first Escape must keep the bar's promise: leave the arc view
  const afterEsc1 = {
    tableClass: tableEl.className,
    modeBarText: modeBar.textContent,
    arcPressed: elements.get("layout-arc").getAttribute("aria-pressed"),
    gridPressed: elements.get("layout-grid").getAttribute("aria-pressed")
  };

  esc();  // only the second Escape releases the focus seat
  const afterEsc2 = { tableClass: tableEl.className, modeBarText: modeBar.textContent };

  toggleFocusSeat(2);  // grid focus outside arc mode: unchanged Escape behaviour
  const gridFocus = { tableClass: tableEl.className, modeBarText: modeBar.textContent };
  esc();
  const afterGridEsc = { tableClass: tableEl.className, modeBarText: modeBar.textContent };

  console.log(JSON.stringify({ atStart, atF2, arcFocus, afterEsc1, afterEsc2, gridFocus, afterGridEsc }));
})();
"""
    for placeholder, name in (
        ("__PROMPTS_JS__", "prompts.js"),
        ("__HAND_JS__", "hand_ux.js"),
        ("__TURN_BAR_JS__", "turn_bar.js"),
        ("__BOARD_JS__", "board_ux.js"),
        ("__VORSPULEN_JS__", "vorspulen.js"),
        ("__BOARDCLICK_JS__", "boardclick.js"),
        ("__PRECOMMIT_JS__", "precommit_ux.js"),
        ("__BADGE_JS__", "badge_ux.js"),
        ("__REPLAY_JS__", "replay.js"),
        ("__PLAY_P1A_JS__", "play_p1a.js"),
        ("__FOLLOW_JS__", "follow.js"),
        ("__SNAPSHOT_JS__", "snapshot_store.js"),
        ("__COHORT_JS__", "cohort.js"),
        ("__MOTION_JS__", "motion.js"),
        ("__AUDIO_JS__", "audio_ux.js"),
    ):
        script = script.replace(placeholder, files[name])
    script = script.replace(
        "__PARTIE_JS__", files["partie.js"].replace("start();", "window.__bootPromise = start();")
    )
    out = _run_node(script)

    at_start = out["atStart"]
    assert "Turn order" in at_start["modeBarText"]
    assert "next: Seat 2" in at_start["modeBarText"]
    assert "(projected)" in at_start["modeBarText"]  # no transition observed yet
    assert at_start["compass"] is not None
    assert "Seat 2 is next (projected)" in at_start["compass"]

    at_f2 = out["atF2"]
    assert "next: Seat 4" in at_f2["modeBarText"]
    assert "(projected)" not in at_f2["modeBarText"]  # observed clockwise: no marker
    assert at_f2["compass"] is not None
    assert "Seat 4 is next" in at_f2["compass"]
    assert "(projected)" not in at_f2["compass"]

    arc_focus = out["arcFocus"]
    assert "arc-mode" in arc_focus["tableClass"]
    assert "Grid view (Esc)" in arc_focus["modeBarText"]  # the promise being pinned

    after_esc1 = out["afterEsc1"]  # one Escape leaves the arc, focus seat survives
    assert "arc-mode" not in after_esc1["tableClass"]
    assert "focus-mode" in after_esc1["tableClass"]
    assert "Focus view" in after_esc1["modeBarText"]
    assert after_esc1["arcPressed"] == "false" and after_esc1["gridPressed"] == "true"

    after_esc2 = out["afterEsc2"]  # the second Escape releases the focus seat
    assert after_esc2["tableClass"] == "seats-4"
    assert "Turn order" in after_esc2["modeBarText"]

    grid_focus = out["gridFocus"]  # outside arc mode the chain is unchanged
    assert "focus-mode" in grid_focus["tableClass"]
    assert "arc-mode" not in grid_focus["tableClass"]

    after_grid_esc = out["afterGridEsc"]
    assert after_grid_esc["tableClass"] == "seats-4"
    assert "Turn order" in after_grid_esc["modeBarText"]
