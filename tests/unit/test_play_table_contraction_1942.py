"""#1942 (MP-17, Teilform): table contraction on elimination, memorial plaque, final duel.

The frontend core of MP-17: once a frame publishes eliminated seats
(``player.lost``), the table grid follows the SURVIVOR count, eliminated seats
render as a slim memorial plaque instead of the full panel, and at two
survivors the layout switches to the duel form (large tiles, FINALE banner,
head-to-head commander-damage balance instead of the full matrix). The layout
is applied from ONE effective model (``effectiveTableLayout``: the frozen
``state.appliedTable`` renderView only updates while no human decision is
open, else the frame's current contraction model), so nothing jumps
mid-targeting and grid, mode bar and panels never read different truths.

A-22 honesty: placement, loss reason and causer are bridge data (#1905) and
are NOT published. The plaque names all three as unknown; nothing in this
package derives a placement from the observed elimination order. The
elimination stamp (500 ms) and a plaque inside the turn-order bar are not part
of this Teilform.

Pure-model tests run board_ux.js in Node; the render test drives the real
partie.js in the fake-DOM harness of the wave-2 packages (#1947/#1948 style).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed, the board_ux/partie harness did not run")
    # Script via stdin ("node -"), not -e: the full partie harness exceeds ARG_MAX.
    result = subprocess.run([node, "-"], input=script, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def _model_script(body: str) -> dict:
    # board_ux.js declares `const StudioBoardUX` at script level (not on window),
    # so the harness concatenates the source into the same scope, like #1947.
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    return _run_node(board_js + "\nconst UX = StudioBoardUX;\n" + body)


def test_contraction_model_counts_survivors_and_marks_the_duel() -> None:
    out = _model_script(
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
    assert out["empty"]["total"] == 0 and out["empty"]["contracted"] is False
    assert out["noArg"]["total"] == 0


def test_contraction_grid_classes_follow_survivors_and_validate_focus_by_seat() -> None:
    out = _model_script(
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
    # The class list follows the board_ux convention (array, like gridModeClass);
    # partie.js only calls this under its layoutModel.contracted gate and keeps
    # the exact legacy gridModeClass path otherwise — hence no markers here.
    assert out["notContracted"] == ["seats-6"]
    assert "contracted" not in out["empty"]
    assert out["fiveAlive"] == ["seats-5", "contracted"]
    # Seat 5 survives with five players left: the legacy count clamp would drop
    # the focus, the survivor-membership check keeps it.
    assert out["focusHighSeat"] == ["seats-5", "focus-mode", "contracted"]
    # A focus on the eliminated seat itself is dropped, never rendered.
    assert out["focusDeadSeat"] == ["seats-5", "contracted"]
    assert out["duel"] == ["seats-2", "contracted", "duel"]


def test_duel_balance_model_is_head_to_head_per_single_commander() -> None:
    out = _model_script(
        """
const name = (s) => `Seat ${s + 1}`;
const players = [0, 1, 2, 3, 4, 5].map((s) => ({ seat: s, life: 20, lost: [1, 3, 4, 5].includes(s) }));
const frame = {
  players,
  commanders: {
    0: { commanders: [{ name: "Cmd 1", casts: 2 }],
         received: [{ fromSeat: 2, fromName: "Cmd 3", total: 21 }, { fromSeat: 1, fromName: "Cmd 2", total: 7 }] },
    2: { commanders: [{ name: "Cmd 3", casts: 1 }],
         received: [{ fromSeat: 0, fromName: "Cmd 1", total: 16 }] }
  }
};
const bare = { players };
const partnerFrame = {
  players,
  commanders: {
    0: { commanders: [{ name: "Cmd A1", casts: 1 }, { name: "Cmd A2", casts: 3 }],
         received: [{ fromSeat: 2, fromName: "Cmd B1", total: 9 }, { fromSeat: 2, fromName: "Cmd B2", total: 6 }, { fromSeat: 1, fromName: "Cmd 2", total: 7 }] },
    2: { commanders: [{ name: "Cmd B1", casts: 2 }, { name: "Cmd B2", casts: 1 }],
         received: [{ fromSeat: 0, fromName: "Cmd A1", total: 4 }, { fromSeat: 0, fromName: "Cmd A2", total: 3 }] }
  }
};
console.log(JSON.stringify({
  seat0: UX.duelBalanceModel(frame, 0, name),
  seat2: UX.duelBalanceModel(frame, 2, name),
  deadSeat: UX.duelBalanceModel(frame, 1, name),
  noData: UX.duelBalanceModel(bare, 0, name),
  notDuel: UX.duelBalanceModel({ players: players.map((p) => ({ ...p, lost: p.seat === 5 })) }, 0, name),
  partner0: UX.duelBalanceModel(partnerFrame, 0, name),
  partner2: UX.duelBalanceModel(partnerFrame, 2, name)
}));
"""
    )
    seat0 = out["seat0"]
    assert seat0["opponent"] == 2 and seat0["myLife"] == 20
    # Taken: only the duel opponent's commander counts; the eliminated seat 1's
    # 7 damage stays out of the balance. Rows are the buildCommanderMatrix rows
    # themselves (per single commander, never summed), badges included.
    assert seat0["takenFromOpponent"] == [
        {
            "fromSeat": 2,
            "fromName": "Cmd 3",
            "seatLabel": "Seat 3",
            "total": 21,
            "level": "lethal",
            "badgeText": "☠ 21+ Lethal",
        }
    ]
    assert seat0["dealtToOpponent"] == [
        {
            "fromSeat": 0,
            "fromName": "Cmd 1",
            "seatLabel": "Seat 1",
            "total": 16,
            "level": "warn",
            "badgeText": "⚠ 15+",
        }
    ]
    assert seat0["commanderDataKnown"] is True
    seat2 = out["seat2"]
    assert seat2["takenFromOpponent"][0]["total"] == 16
    assert seat2["dealtToOpponent"] == [
        {
            "fromSeat": 2,
            "fromName": "Cmd 3",
            "seatLabel": "Seat 3",
            "total": 21,
            "level": "lethal",
            "badgeText": "☠ 21+ Lethal",
        }
    ]
    assert out["deadSeat"] is None and out["notDuel"] is None
    assert out["noData"]["commanderDataKnown"] is False
    assert out["noData"]["takenFromOpponent"] == [] and out["noData"]["dealtToOpponent"] == []
    # Partner commanders: BOTH duel seats field two commanders each. The
    # balance lists every single commander's damage as its own row and NEVER
    # sums across a seat's commanders — a summing mutation would collapse
    # B1+B2 into one row of 15 (and A1+A2 into one row of 7). The eliminated
    # seat 1's 7 damage stays out of the partner balance as well.
    partner0 = out["partner0"]
    assert partner0["takenFromOpponent"] == [
        {
            "fromSeat": 2,
            "fromName": "Cmd B1",
            "seatLabel": "Seat 3",
            "total": 9,
            "level": "normal",
            "badgeText": "",
        },
        {
            "fromSeat": 2,
            "fromName": "Cmd B2",
            "seatLabel": "Seat 3",
            "total": 6,
            "level": "normal",
            "badgeText": "",
        },
    ]
    assert partner0["dealtToOpponent"] == [
        {
            "fromSeat": 0,
            "fromName": "Cmd A1",
            "seatLabel": "Seat 1",
            "total": 4,
            "level": "normal",
            "badgeText": "",
        },
        {
            "fromSeat": 0,
            "fromName": "Cmd A2",
            "seatLabel": "Seat 1",
            "total": 3,
            "level": "normal",
            "badgeText": "",
        },
    ]
    partner2 = out["partner2"]
    assert [row["fromName"] for row in partner2["takenFromOpponent"]] == ["Cmd A1", "Cmd A2"]
    assert [row["total"] for row in partner2["takenFromOpponent"]] == [4, 3]
    assert [row["fromName"] for row in partner2["dealtToOpponent"]] == ["Cmd B1", "Cmd B2"]
    assert [row["total"] for row in partner2["dealtToOpponent"]] == [9, 6]


def test_partie_contraction_static_wiring_and_a22_honesty() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    # One applied layout, frozen while a human decision is open (atLiveTail), and
    # dropped entirely on the finished end frame (classic postgame board).
    assert "contractionModel && !atLiveTail" in partie_js
    assert "state.appliedTable = contractionModel;" in partie_js
    assert "if (viewFinished) {" in partie_js and "state.appliedTable = null;" in partie_js
    assert "layoutModel.contracted" in partie_js
    assert "StudioBoardUX.contractionGridClasses(layoutModel, state.focusSeat)" in partie_js
    # Grid, mode bar and panels share ONE effective-layout helper (the frozen
    # applied table, else the frame's current contraction model) — the panels
    # must not read the raw state.appliedTable, or a first render at the live
    # tail (no freeze yet) pairs a contracted grid with full panels.
    assert "function effectiveTableLayout(frame, contractionModel)" in partie_js
    assert (
        'typeof effectiveTableLayout === "function" ? effectiveTableLayout(frame, contractionModel)'
        in partie_js
    )
    assert "const layoutModel = viewFinished ? null : effectiveTableLayout(frame);" in partie_js
    assert "layoutModel.lostSeats.includes(player.seat)" in partie_js
    assert "function memorialPlaque(player, frame, info)" in partie_js
    assert "function duelBalanceLine(balance)" in partie_js
    assert "finale-banner" in partie_js and "FINALE" in partie_js
    # A-22 honesty: the plaque names placement / reason / causer as unknown,
    # exactly once each, and no code path derives a placement or a rank.
    # (Scoped to the plaque body on the integrated base: #1953's director
    # summary carries its own honest "Placement: unknown — the engine does
    # not publish placements" line, which is a separate statement, not a
    # second plaque.)
    plaque_body = partie_js[partie_js.index("function memorialPlaque(player, frame, info)") :]
    plaque_body = plaque_body[: plaque_body.index("\nfunction ", 1)]
    assert plaque_body.count("Placement: unknown") == 1
    assert plaque_body.count("Reason: unknown") == 1
    assert plaque_body.count("Eliminated by: unknown") == 1
    assert "placementRank" not in partie_js and "placementRank" not in board_js
    assert "eliminationOrder" not in partie_js and "eliminationOrder" not in board_js
    # Models are exported for the page (and for #1953 to build on later).
    for name in ("tableContractionModel", "contractionGridClasses", "duelBalanceModel"):
        assert f"{name}," in board_js
    # CSS: plaque shape, duel tiles at the issue's 92x112, FINALE banner.
    assert ".seat.plaque{" in css
    assert "#table.duel .seat.duel-seat .card" in css and "width:92px" in css
    assert "height:112px" in css and ".finale-banner{" in css


def test_partie_render_contraction_plaque_duel_endframe_and_prompt_guard() -> None:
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
      toggle(c, f) { if (f === undefined ? !this._set.has(c) : f) this.add(c); else this.remove(c); },
      contains(c) { return this._set.has(c) || String(el.className || "").split(/\s+/).includes(c); }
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

const mkPlayers = (lostSeats, wonSeat = -1) => [0, 1, 2, 3, 4, 5].map((s) => ({
  seat: s, life: s === 0 ? 25 : s === 2 ? 9 : 40 - s, poison: 0,
  hand_count: 5, library_count: 80, lost: lostSeats.includes(s), won: s === wonSeat,
  battlefield: [], graveyard: [], exile: [], exile_count: 0,
  command: [`Cmd ${s + 1}`], command_ids: [`cmd-${s}`]
}));
const duelCommanders = {
  0: { commanders: [{ name: "Cmd 1", casts: 2 }],
       received: [{ fromSeat: 2, fromName: "Cmd 3", total: 21 }, { fromSeat: 1, fromName: "Cmd 2", total: 7 }] },
  2: { commanders: [{ name: "Cmd 3", casts: 1 }],
       received: [{ fromSeat: 0, fromName: "Cmd 1", total: 16 }] }
};
const mkFrame = (n, lostSeats, wonSeat = -1, commanders = null) => ({
  n, turn: 3, phase: "combat", step: "declare_blockers", active_seat: 0, seat: 0,
  decision_class: "priority", prompt: "Priority", options: 1, chosen: [],
  players: mkPlayers(lostSeats, wonSeat), stack: [], stack_ids: [], stack_controllers: [],
  ...(commanders ? { commanders } : {})
});
const frames = [
  mkFrame(1, []),
  mkFrame(2, [5]),
  mkFrame(3, [5, 3]),
  mkFrame(4, [5, 3, 4]),
  mkFrame(5, [5, 3, 4, 1], -1, duelCommanders),
  mkFrame(6, [5, 3, 4, 1, 2], 0, duelCommanders)
];
const seats = [0, 1, 2, 3, 4, 5].map((i) => ({ seat: i, deck_id: `d${i}`, commanders: [`Cmd ${i + 1}`] }));
const fetch = async (path) => {
  const ok = (payload) => ({ ok: true, status: 200, statusText: "OK", json: async () => payload });
  if (path === "/api/games") return ok([{ game_id: "g1942", running: false, frames: frames.length, header: { seats } }]);
  if (path.startsWith("/api/games/g1942?")) return ok({
    start: 0, total: frames.length, running: false, interactive: false, cohort: "played",
    header: { seed: 7, engine_commit: "abc", seats },
    result: { status: "finished", winner_seats: [0] }, frames
  });
  if (path === "/api/public-cards") return ok({});
  return ok({});
};

__PROMPTS_JS__
__HAND_UX_JS__
__TURN_BAR_JS__
__BOARD_UX_JS__
__VORSPULEN_JS__
__BOARDCLICK_JS__
__PRECOMMIT_UX_JS__
__BADGE_UX_JS__
__REPLAY_JS__
__PLAY_P1A_JS__
__FOLLOW_JS__
__SNAPSHOT_STORE_JS__
__COHORT_JS__
__MOTION_JS__
__AUDIO_UX_JS__
__PARTIE_JS__

(async () => {
  await window.__bootPromise;
  const tableEl = elements.get("table");
  const modeBar = elements.get("table-mode-bar");
  const panels = () => tableEl.children.filter((c) => String(c.className || "").split(/\s+/).includes("seat"));
  const snap = () => ({
    tableClass: tableEl.className,
    order: panels().map((p) => p["data-seat"]),
    plaqueSeats: panels().filter((p) => String(p.className || "").split(/\s+/).includes("plaque")).map((p) => p["data-seat"]),
    modeBarHidden: modeBar.hidden,
    modeBarText: modeBar.textContent,
    seat0Text: panels()[0] ? panels()[0].textContent : "",
    seat5Text: panels()[5] ? panels()[5].textContent : ""
  });
  const out = {};
  out.f0 = snap();
  go(1); out.f1 = snap();
  go(3); out.f3 = snap();
  go(4); out.duel = snap();
  go(5); out.end = snap();

  // Live prompt guard: the layout freezes while a human decision is open.
  const pilotPlayers = (lostSeats) => [0, 1, 2, 3, 4, 5].map((s) => ({
    player_id: `p${s}`, seat: s, life: 30, poison_counters: 0, hand_count: 5, library_count: 80,
    has_lost: lostSeats.includes(s), has_won: false,
    battlefield: [], graveyard: [], exile: [], command: [{ name: `Cmd ${s + 1}` }]
  }));
  state.result = null;
  state.running = true;
  state.interactive = true;
  state.humanSeats = [0];
  state.focusSeat = null;
  state.appliedTable = null;
  state.frames = [mkFrame(10, [5])];
  state.index = 0;
  state.pendingDecision = null;
  render();
  out.liveBase = snap();
  state.pendingDecision = {
    decision_id: "d-guard", decision_class: "priority", seat: 0,
    prompt: "Priority: choose an action",
    legal_options: [{ option_id: "pass-opt", option_type: "pass_priority", label: "Pass priority" }],
    pilot_state: {
      active_player_id: "p0", turn_number: 4, phase: "combat", step: "declare_blockers",
      players: pilotPlayers([5, 3]), stack: []
    }
  };
  render();
  out.frozen = snap();
  state.pendingDecision = null;
  state.frames = [mkFrame(11, [5, 3])];
  state.index = 0;
  render();
  out.afterPrompt = snap();

  // Rejoin (P3-2): the VERY FIRST render already sits at the live tail with a
  // decision open and seat 5 already eliminated. No frozen table exists yet
  // (state.appliedTable is null and the prompt guard keeps it that way), so
  // grid AND panels must both fall back to the frame's current contraction
  // model — a contracted grid over a full seat-5 panel would be a split
  // layout truth. Once the prompt ends, the freeze lands on the same shape.
  state.appliedTable = null;
  state.seatKeys = [];
  state.frames = [mkFrame(20, [5])];
  state.index = 0;
  state.pendingDecision = {
    decision_id: "d-rejoin", decision_class: "priority", seat: 0,
    prompt: "Priority: choose an action",
    legal_options: [{ option_id: "pass-opt", option_type: "pass_priority", label: "Pass priority" }],
    pilot_state: {
      active_player_id: "p0", turn_number: 4, phase: "combat", step: "declare_blockers",
      players: pilotPlayers([5]), stack: []
    }
  };
  render();
  out.rejoin = snap();
  state.pendingDecision = null;
  render();
  out.rejoinAfter = snap();

  console.log(JSON.stringify(out));
})();
"""
    for placeholder, name in (
        ("__PROMPTS_JS__", "prompts.js"),
        ("__HAND_UX_JS__", "hand_ux.js"),
        ("__TURN_BAR_JS__", "turn_bar.js"),
        ("__BOARD_UX_JS__", "board_ux.js"),
        ("__VORSPULEN_JS__", "vorspulen.js"),
        ("__BOARDCLICK_JS__", "boardclick.js"),
        ("__PRECOMMIT_UX_JS__", "precommit_ux.js"),
        ("__BADGE_UX_JS__", "badge_ux.js"),
        ("__REPLAY_JS__", "replay.js"),
        ("__PLAY_P1A_JS__", "play_p1a.js"),
        ("__FOLLOW_JS__", "follow.js"),
        ("__SNAPSHOT_STORE_JS__", "snapshot_store.js"),
        ("__COHORT_JS__", "cohort.js"),
        ("__MOTION_JS__", "motion.js"),
        ("__AUDIO_UX_JS__", "audio_ux.js"),
    ):
        script = script.replace(placeholder, files[name])
    script = script.replace(
        "__PARTIE_JS__",
        files["partie.js"].replace("start();", "window.__bootPromise = start();"),
    )
    out = _run_node(script)

    # Full table: legacy classes, seat order untouched, no plaque.
    assert out["f0"]["tableClass"] == "seats-6"
    assert out["f0"]["order"] == ["0", "1", "2", "3", "4", "5"]
    assert out["f0"]["plaqueSeats"] == []
    # One elimination: grid follows the five survivors, seat 5 becomes a plaque
    # that names placement / reason / causer as unknown (A-22, #1905).
    assert out["f1"]["tableClass"] == "seats-5 contracted"
    assert out["f1"]["order"] == ["0", "1", "2", "3", "4", "5"]
    assert out["f1"]["plaqueSeats"] == ["5"]
    assert "Placement: unknown" in out["f1"]["seat5Text"]
    assert "Reason: unknown" in out["f1"]["seat5Text"]
    assert "Eliminated by: unknown" in out["f1"]["seat5Text"]
    # Re-hosted on the integrated base: MP-22 (#1947) always writes the turn-order
    # summary into the mode bar, so at f1 the bar is shown with that summary (on the
    # MP-17 branch's page nothing else used the bar and it stayed hidden).
    assert out["f1"]["modeBarHidden"] is False
    assert "Turn order" in out["f1"]["modeBarText"]
    # Three survivors: contracted 3-seat grid, plaques in seat order.
    assert out["f3"]["tableClass"] == "seats-3 contracted"
    assert out["f3"]["plaqueSeats"] == ["3", "4", "5"]
    # Duel: duel classes, FINALE banner with both lives, head-to-head balance in
    # the surviving panels instead of the matrix, no third-party damage shown.
    assert out["duel"]["tableClass"] == "seats-2 contracted duel"
    assert out["duel"]["modeBarHidden"] is False
    assert "FINALE" in out["duel"]["modeBarText"]
    assert "25 life" in out["duel"]["modeBarText"] and "9 life" in out["duel"]["modeBarText"]
    assert "Duel balance" in out["duel"]["seat0Text"]
    assert "21 from Cmd 3" in out["duel"]["seat0Text"]
    assert "16 by Cmd 1" in out["duel"]["seat0Text"]
    assert "Cmd 2" not in out["duel"]["seat0Text"]
    assert "Commander damage received" not in out["duel"]["seat0Text"]
    # Finished end frame: classic full board, no contraction, no plaque.
    assert out["end"]["tableClass"] == "seats-6"
    assert out["end"]["plaqueSeats"] == []
    assert "eliminated" in out["end"]["seat5Text"]
    # Prompt guard: with a human decision open, a newly published elimination
    # (seat 3) does NOT move the layout; once the prompt is gone it applies.
    assert out["liveBase"]["tableClass"] == "seats-5 contracted"
    assert out["liveBase"]["plaqueSeats"] == ["5"]
    assert out["frozen"]["tableClass"] == "seats-5 contracted"
    assert out["frozen"]["plaqueSeats"] == ["5"]
    assert out["afterPrompt"]["tableClass"] == "seats-4 contracted"
    assert out["afterPrompt"]["plaqueSeats"] == ["3", "5"]
    # Rejoin (P3-2): first render at the live tail with a decision open and no
    # frozen table yet — the panels read the same contraction fallback as the
    # grid, so seat 5 is a plaque immediately (not a full panel under a
    # contracted grid), and the shape is unchanged once the prompt ends and
    # the layout freezes onto it.
    assert out["rejoin"]["tableClass"] == "seats-5 contracted"
    assert out["rejoin"]["plaqueSeats"] == ["5"]
    assert "Placement: unknown" in out["rejoin"]["seat5Text"]
    assert out["rejoinAfter"]["tableClass"] == "seats-5 contracted"
    assert out["rejoinAfter"]["plaqueSeats"] == ["5"]
