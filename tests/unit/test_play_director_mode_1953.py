"""Tests for #1953 (MP-28 core form): the director's chair after elimination.

The spectator view and the continued run already exist (bridge audit #1933,
Q10): after the human's last seat is out, the server loop plays the game to
its end and the page follows. New in this package, and pinned here:

1. The follow loop's one new halt: at the "to the next knockout" tempo the
   view stops EXACTLY at the first frame that publishes a new elimination —
   not at a frame before it, not at a later one — and holds there while the
   game keeps running on the server.
2. The life series is the recorded frame history verbatim: one point per
   published life value (an eliminated seat reads 0, as on the table), gaps
   where a frame publishes no life for a seat, no interpolation.
3. The entry panel's short summary shows placement and loss reason as
   "unknown" — they are bridge data (A-22, #1905) and are never derived
   from the elimination order; the only flow fact shown is the human's own
   concede, which the page knows itself.
4. A taken halt lasts exactly as long as the view sits on the halt frame:
   navigating away from it (a manual timeline jump to the live tail, or
   scrubbing back behind the flip) releases the halt record, so the panel
   never shows a stale "Held at the knockout" with a Resume offer while
   the view already sits at the live end — and the released halt re-arms
   for the next knockout (review P3-1).

The pure models run in node over the real board_ux.js; the follow halt and
the panel run in node over functions lifted out of the real partie.js (the
1169/1829 harness pattern); the wiring is pinned statically.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> str:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    proc = subprocess.run(
        ["node", "-"],
        input=board_js + "\n" + script,
        capture_output=True,
        text=True,
        cwd=STATIC,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return proc.stdout


def _grab(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    if source[max(0, start - 6) : start] == "async ":
        start -= 6
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1]
    raise AssertionError(name)


def _partie_grabs(*names: str) -> str:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    return "\n".join(_grab(partie_js, name) for name in names)


_FRAMES_PREAMBLE = r"""
const P = (seat, life, lost = false) => ({ seat, life, lost });
const F = (turn, players) => ({ turn, players });
"""


def test_next_knockout_index_stops_exactly_at_the_flip() -> None:
    out = _run_node(
        _FRAMES_PREAMBLE
        + r"""
// Seat 2 flips at index 4, seat 3 at index 7; seat 1 is already out at 1.
const frames = [
  F(1, [P(0, 40), P(1, 40), P(2, 40), P(3, 40)]),
  F(2, [P(0, 40), P(1, 9, true), P(2, 40), P(3, 40)]),
  F(3, [P(0, 38), P(1, 9, true), P(2, 35), P(3, 40)]),
  F(4, [P(0, 38), P(1, 9, true), P(2, 20), P(3, 33)]),
  F(5, [P(0, 38), P(1, 9, true), P(2, 4, true), P(3, 33)]),
  F(6, [P(0, 30), P(1, 9, true), P(2, 4, true), P(3, 21)]),
  F(7, [P(0, 30), P(1, 9, true), P(2, 4, true), P(3, 21)]),
  F(8, [P(0, 30), P(1, 9, true), P(2, 4, true), P(3, 2, true)]),
];
console.log(JSON.stringify({
  fromStart: StudioBoardUX.nextKnockoutIndex(frames, 0),
  fromTwo: StudioBoardUX.nextKnockoutIndex(frames, 2),
  fromTheFlipItself: StudioBoardUX.nextKnockoutIndex(frames, 4),
  fromEnd: StudioBoardUX.nextKnockoutIndex(frames, 7),
  pastEnd: StudioBoardUX.nextKnockoutIndex(frames, 99),
  empty: StudioBoardUX.nextKnockoutIndex([], 0),
}));
"""
    )
    data = json.loads(out)
    # The first flip overall is seat 1 at index 1.
    assert data["fromStart"] == {"index": 1, "seats": [1], "turn": 2}
    # From index 2 the already-out seat 1 does not count again: the halt is
    # seat 2's flip at index 4 — not earlier (2/3), not later (7).
    assert data["fromTwo"] == {"index": 4, "seats": [2], "turn": 5}
    # Standing ON a flip frame, the next halt is the NEXT flip.
    assert data["fromTheFlipItself"] == {"index": 7, "seats": [3], "turn": 8}
    # No further flip published: no halt.
    assert data["fromEnd"] is None
    assert data["pastEnd"] is None
    assert data["empty"] is None


def test_next_knockout_index_lists_all_seats_of_one_frame() -> None:
    out = _run_node(
        _FRAMES_PREAMBLE
        + r"""
const frames = [
  F(1, [P(0, 40), P(1, 40), P(2, 40)]),
  F(2, [P(0, 40), P(1, 3, true), P(2, 5, true)]),
  // Seat 3 only appears mid-stream, already out: no published flip.
  F(3, [P(0, 40), P(1, 3, true), P(2, 5, true), P(3, 7, true)]),
];
console.log(JSON.stringify({
  both: StudioBoardUX.nextKnockoutIndex(frames, 0),
  lateArrival: StudioBoardUX.nextKnockoutIndex(frames, 1),
}));
"""
    )
    data = json.loads(out)
    assert data["both"] == {"index": 1, "seats": [1, 2], "turn": 2}
    assert data["lateArrival"] is None


def test_life_history_series_is_the_frame_history_verbatim() -> None:
    out = _run_node(
        _FRAMES_PREAMBLE
        + r"""
const frames = [
  F(1, [P(0, 40), P(1, 40)]),
  F(2, [P(0, 37), P(1, 40)]),
  // Frame 2 publishes no life for seat 0: a gap, never an interpolated point.
  F(3, [{ seat: 0, lost: false }, P(1, 31)]),
  F(4, [P(0, 20), P(1, 31)]),
  // Eliminated: the table reads 0, and so does the series.
  F(5, [P(0, 20, true), P(1, 31)]),
];
console.log(JSON.stringify(StudioBoardUX.lifeHistorySeries(frames)));
"""
    )
    series = json.loads(out)
    assert [entry["seat"] for entry in series] == [0, 1]
    seat0, seat1 = series
    assert [(p["index"], p["life"]) for p in seat0["points"]] == [
        (0, 40),
        (1, 37),
        (3, 20),
        (4, 0),
    ]
    assert seat0["currentLife"] == 0
    assert seat0["lost"] is True
    assert [(p["index"], p["life"]) for p in seat1["points"]] == [
        (0, 40),
        (1, 40),
        (2, 31),
        (3, 31),
        (4, 31),
    ]
    assert seat1["currentLife"] == 31
    assert seat1["lost"] is False


def test_seat_elimination_info_publishes_only_what_frames_carry() -> None:
    out = _run_node(
        _FRAMES_PREAMBLE
        + r"""
const frames = [
  F(1, [P(0, 40), P(1, 40)]),
  F(4, [P(0, 33), P(1, 40)]),
  F(6, [P(0, 12, true), P(1, 40)]),
  // Seat 2 appears for the first time already out: nothing precedes it.
  F(7, [P(0, 12, true), P(1, 40), P(2, 5, true)]),
];
console.log(JSON.stringify({
  own: StudioBoardUX.seatEliminationInfo(frames, 0),
  survivor: StudioBoardUX.seatEliminationInfo(frames, 1),
  late: StudioBoardUX.seatEliminationInfo(frames, 2),
  absent: StudioBoardUX.seatEliminationInfo(frames, 5),
}));
"""
    )
    data = json.loads(out)
    assert data["own"] == {
        "seat": 0,
        "index": 2,
        "turn": 6,
        "startLife": 40,
        "lifeBefore": 33,
    }
    assert data["survivor"] is None
    assert data["late"] == {
        "seat": 2,
        "index": 3,
        "turn": 7,
        "startLife": None,
        "lifeBefore": None,
    }
    assert data["absent"] is None


_FOLLOW_GRABS = _partie_grabs("viewState", "directorTailTarget", "resumeDirector", "followTick")


def test_follow_halt_stops_at_the_next_knockout_and_holds() -> None:
    out = _run_node(
        _FOLLOW_GRABS
        + r"""
const StudioFollow = require('./follow.js');
const mkP = (seat, life, lost = false) => ({ seat, life, lost, hand_count: 0, library_count: 40, battlefield: [], graveyard: [], command: [], exile_count: 0 });
const mkF = (turn, rows) => ({ turn, phase: "main", step: "precombat_main", active_seat: 0, players: rows.map(([s, l, lost]) => mkP(s, l, lost)) });
const A = (s, l) => [s, l, false];
const X = (s, l) => [s, l, true];
let staged = [];
const calls = { go: [], renders: 0 };
let state = {
  gameId: "g", revision: null, frames: [], index: 0, running: true, interactive: true,
  pendingDecision: null, handsRevealed: false, canConcede: false, result: null,
  ff: { on: false }, autoPassAttempt: null, submitting: false, playing: false,
  focusSeat: null, followGen: 1, pollFailures: 0, renderedKey: null,
  postgame: null, postgameGameId: null, postgameLoadingFor: null, postgameFailedFor: null,
  director: { active: true, tempo: "knockout", haltedAt: null, haltSeats: [], haltTurn: null },
};
async function loadMore() {
  if (!staged.length) return false;
  state.frames.push(...staged); staged = [];
  return true;
}
function go(i) { calls.go.push(i); state.index = i; }
function render() { calls.renders += 1; state.renderedKey = StudioFollow.viewKey(viewState()); }
function armFollow() {}
function showConnectionLost() {}
function refreshTitles() {}
function toast() {}
async function loadPostgameSheet() {}

(async () => {
  const base = [mkF(1, [A(0, 40), A(1, 40), A(2, 40), A(3, 40)]),
                mkF(2, [A(0, 40), A(1, 40), A(2, 40), A(3, 40)]),
                mkF(3, [A(0, 38), A(1, 40), A(2, 35), A(3, 40)])];
  state.frames = base.slice(); state.index = 2;
  // Seat 2 flips at index 4 (turn 5); seat 3 flips later, at index 8.
  staged = [mkF(4, [A(0, 38), A(1, 40), A(2, 20), A(3, 33)]),
            mkF(5, [A(0, 38), A(1, 40), X(2, 4), A(3, 33)]),
            mkF(6, [A(0, 30), A(1, 40), X(2, 4), A(3, 21)]),
            mkF(7, [A(0, 30), A(1, 40), X(2, 4), A(3, 21)])];
  await followTick(1);
  const afterFirst = { go: calls.go.slice(), haltedAt: state.director.haltedAt, haltSeats: state.director.haltSeats, haltTurn: state.director.haltTurn, index: state.index };
  // The game keeps running on the server: more frames arrive, incl. seat 3's flip.
  staged = [mkF(8, [A(0, 30), A(1, 40), X(2, 4), X(3, 2)]),
            mkF(9, [A(0, 25), A(1, 40), X(2, 4), X(3, 2)])];
  await followTick(1);
  const whileHeld = { go: calls.go.slice(), index: state.index };
  // Resume catches up to the live tail and clears the halt.
  resumeDirector();
  const afterResume = { go: calls.go.slice(), haltedAt: state.director.haltedAt, index: state.index };
  // Seat 1 flips at array index 10 (the turn-11 frame): the halt stops there.
  staged = [mkF(10, [A(0, 25), A(1, 18), X(2, 4), X(3, 2)]),
            mkF(11, [A(0, 25), X(1, 3), X(2, 4), X(3, 2)]),
            mkF(12, [A(0, 20), X(1, 3), X(2, 4), X(3, 2)])];
  await followTick(1);
  const afterSecond = { go: calls.go.slice(), haltedAt: state.director.haltedAt, haltSeats: state.director.haltSeats };
  // Director mode off: the follow loop jumps straight to the tail again.
  state.director = { active: false, tempo: "knockout", haltedAt: null, haltSeats: [], haltTurn: null };
  state.index = state.frames.length - 1;
  staged = [mkF(13, [X(0, 2), X(1, 3), X(2, 4), X(3, 2)])];
  await followTick(1);
  const inactive = { go: calls.go.slice(), index: state.index };
  console.log(JSON.stringify({ afterFirst, whileHeld, afterResume, afterSecond, inactive }));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    )
    data = json.loads(out)
    # Exactly the flip frame of seat 2 — not 3 (too early), not 6 (too late).
    assert data["afterFirst"] == {
        "go": [4],
        "haltedAt": 4,
        "haltSeats": [2],
        "haltTurn": 5,
        "index": 4,
    }
    # While held, arriving frames never move the view.
    assert data["whileHeld"] == {"go": [4], "index": 4}
    # Resume jumps to the live tail (index 8) and clears the halt.
    assert data["afterResume"] == {"go": [4, 8], "haltedAt": None, "index": 8}
    # Re-armed: the next halt is seat 1's flip at array index 10.
    assert data["afterSecond"] == {"go": [4, 8, 10], "haltedAt": 10, "haltSeats": [1]}
    # Without director mode the tail target is the newest frame, as before.
    assert data["inactive"]["go"][-1] == data["inactive"]["index"] == 12


_PANEL_GRABS = _partie_grabs(
    "isHumanSpectator",
    "freshDirectorState",
    "resetDirector",
    "directorTempoDelay",
    "applyDirectorTempo",
    "enterDirectorMode",
    "exitDirectorMode",
    "setDirectorTempo",
    "resumeDirector",
    "directorSummaryLines",
    "directorLifeChart",
    "renderDirectorPanel",
)

_PANEL_PREAMBLE = r"""
const SVG_NS = "http://www.w3.org/2000/svg";
const seatName = (s) => `Seat ${s + 1}`;
function makeEl(tag) {
  const el = {
    tagName: String(tag || "div").toUpperCase(), children: [], _text: "",
    hidden: false, className: "", value: "250", dataset: {}, style: {}, attributes: {},
    classList: {
      _s: new Set(),
      add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); },
      toggle(c, f) { const on = f === undefined ? !this._s.has(c) : Boolean(f); if (on) this._s.add(c); else this._s.delete(c); return on; },
      contains(c) { return this._s.has(c); },
    },
    append(...kids) {
      for (const k of kids.flat(9)) {
        if (k === null || k === undefined || k === false) continue;
        this.children.push(k);
        this._text += k && typeof k === "object" ? String(k.textContent || "") : String(k);
      }
    },
    setAttribute(k, v) { this.attributes[k] = String(v); },
    addEventListener() {},
  };
  // DOM-faithful: assigning textContent replaces the children (the panel
  // clears itself with textContent = "" before every render).
  Object.defineProperty(el, "textContent", {
    get() { return this._text; },
    set(v) { this._text = String(v); if (v === "") this.children = []; },
  });
  return el;
}
function h(tag, props, ...children) {
  const el = makeEl(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...children);
  return el;
}
const elements = {};
const document = {
  body: makeEl("body"),
  getElementById: (id) => elements[id] || null,
  createElementNS: (ns, tag) => makeEl(tag),
  createElement: (tag) => makeEl(tag),
  createTextNode: (t) => String(t),
};
const $ = (id) => elements[id] || null;
const calls = { delays: [], renders: 0, newGames: 0 };
async function setAiDelay(ms) { calls.delays.push(ms); }
async function newGame() { calls.newGames += 1; }
// Mirrors the real chain render -> renderView -> renderHumanDecision ->
// renderDirectorPanel, so body-class sync happens exactly as in the page.
function render() { calls.renders += 1; if (typeof renderDirectorPanel === "function") renderDirectorPanel(); }
function go(i) { state.index = i; }
let state;
function freshPage(over) {
  elements["director-panel"] = makeEl("section");
  elements["speed"] = { value: "250" };
  document.body = makeEl("body");
  calls.delays = []; calls.renders = 0; calls.newGames = 0;
  const P = (seat, life, lost = false) => ({ seat, life, lost, hand_count: 0, library_count: 40, battlefield: [], graveyard: [], command: [], exile_count: 0 });
  const frames = [
    { turn: 1, players: [P(0, 40), P(1, 40), P(2, 40), P(3, 40)] },
    { turn: 3, players: [P(0, 33), P(1, 40), P(2, 38), P(3, 40)] },
    { turn: 6, players: [P(0, 12, true), P(1, 40), P(2, 38), P(3, 40)] },
    { turn: 6, players: [P(0, 12, true), P(1, 40), P(2, 35), P(3, 40)] },
  ];
  state = Object.assign({
    interactive: true, running: true, humanSeats: [0], eliminatedSeats: [0],
    concededSeats: [], frames, index: 3, gameId: "g",
    director: { active: false, tempo: "1x", haltedAt: null, haltSeats: [], haltTurn: null },
  }, over || {});
  return elements["director-panel"];
}
function buttons(root) {
  const found = [];
  const walk = (el) => { if (!el || typeof el !== "object") return; if (el.tagName === "BUTTON") found.push(el); (el.children || []).forEach(walk); };
  walk(root);
  return found;
}
function findByClass(root, cls) {
  let hit = null;
  const walk = (el) => { if (!el || typeof el !== "object" || hit) return; if (String(el.className || "").split(" ").includes(cls) || String(el.attributes && el.attributes.class || "").split(" ").includes(cls)) { hit = el; return; } (el.children || []).forEach(walk); };
  walk(root);
  return hit;
}
"""


def _panel_script() -> str:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    tempos = re.search(r"const DIRECTOR_TEMPOS = .*;", partie_js)
    assert tempos is not None
    return tempos.group(0) + "\n" + _PANEL_GRABS


def test_director_entry_panel_shows_unknowns_and_two_equal_options() -> None:
    out = _run_node(
        _panel_script()
        + "\n"
        + _PANEL_PREAMBLE
        + r"""
const panel = freshPage();
renderDirectorPanel();
const entry = {
  hidden: panel.hidden,
  text: panel.textContent,
  buttons: buttons(panel).map((b) => b.textContent),
  directorClass: document.body.classList.contains("director-mode"),
};
// The conceded variant: the one fact the page's own flow knows.
const panel2 = freshPage({ concededSeats: [0] });
renderDirectorPanel();
console.log(JSON.stringify({ entry, concededText: panel2.textContent }));
"""
    )
    data = json.loads(out)
    entry = data["entry"]
    assert entry["hidden"] is False
    # Placement and reason are bridge data (A-22): shown as unknown, never
    # derived from the elimination order.
    assert "Placement: unknown" in entry["text"]
    assert "Reason: unknown" in entry["text"]
    # The published part of the summary: turn and life from the frames.
    assert "Eliminated in turn 6" in entry["text"]
    assert "Life: 40 → 0" in entry["text"]
    # Stored frames publish no commander damage: unknown, not a number.
    assert "Commander damage taken: unknown" in entry["text"]
    # Two equal options: the existing new-game flow and the director mode.
    assert entry["buttons"] == ["New game", "Director mode — keep watching"]
    assert entry["directorClass"] is False
    assert "Reason: you conceded" in data["concededText"]
    assert "Reason: unknown" not in data["concededText"]


def test_director_mode_tempos_chart_and_exit() -> None:
    out = _run_node(
        _panel_script()
        + "\n"
        + _PANEL_PREAMBLE
        + r"""
const panel = freshPage();
enterDirectorMode();
const entered = {
  active: state.director.active,
  delays: calls.delays.slice(),
  directorClass: document.body.classList.contains("director-mode"),
};
renderDirectorPanel();
const tempoButtons = buttons(panel).filter((b) => ["1x", "2x", "4x", "To next knockout"].includes(b.textContent));
const chart = findByClass(panel, "director-chart");
const lines = [];
const walk = (el) => { if (!el || typeof el !== "object") return; if (el.tagName === "POLYLINE") lines.push(el.attributes); (el.children || []).forEach(walk); };
walk(panel);
const legend = findByClass(panel, "director-legend");
const shown = {
  tempoLabels: tempoButtons.map((b) => b.textContent),
  pressed: tempoButtons.filter((b) => b.attributes["aria-pressed"] === "true").map((b) => b.textContent),
  hasChart: Boolean(chart),
  lineCount: lines.length,
  seat0Points: lines.length ? lines[0].points.split(" ").length : 0,
  legend: legend ? legend.textContent : "",
  status: panel.textContent,
};
setDirectorTempo("2x");
setDirectorTempo("knockout");
const afterTempos = calls.delays.slice();
exitDirectorMode();
const exited = {
  active: state.director.active,
  directorClass: document.body.classList.contains("director-mode"),
  lastDelay: calls.delays[calls.delays.length - 1],
};
console.log(JSON.stringify({ entered, shown, afterTempos, exited }));
"""
    )
    data = json.loads(out)
    # Entering applies the 1x step of the existing speed system (1000 ms).
    assert data["entered"] == {"active": True, "delays": [1000], "directorClass": True}
    shown = data["shown"]
    assert shown["tempoLabels"] == ["1x", "2x", "4x", "To next knockout"]
    assert shown["pressed"] == ["1x"]
    # The life chart draws one polyline per seat from the recorded frames;
    # seat 0's line has exactly the four published values (40, 33, 0, 0).
    assert shown["hasChart"] is True
    assert shown["lineCount"] == 4
    assert shown["seat0Points"] == 4
    assert "Seat 1: 0 (out)" in shown["legend"]
    assert "Watching live at 1x." in shown["status"]
    # 2x = 500 ms, knockout = "No pause" (0 ms) on the same endpoint.
    assert data["afterTempos"] == [1000, 500, 0]
    # Exit restores the speed select's value (250 ms) and the normal view.
    assert data["exited"] == {"active": False, "directorClass": False, "lastDelay": 250}


def test_director_halt_releases_when_the_view_leaves_the_halt_frame() -> None:
    # Review P3-1: the halt record was only cleared by Resume, a tempo change
    # and the resets, so a manual timeline jump moved the view but left the
    # record behind — the panel kept showing "Held at the knockout" and the
    # Resume offer while the view already sat at the live end. go() is the
    # one navigation funnel: it releases the halt whenever it lands the view
    # on a frame other than the halt frame (landing on the halt frame itself,
    # as followTick's go(directorTailTarget()) does, keeps it). The real go()
    # is grabbed AFTER the panel preamble, so it overrides the preamble's
    # index-only go stub for every caller in this script.
    out = _run_node(
        _panel_script()
        + "\n"
        + _PANEL_PREAMBLE
        + "\n"
        + _partie_grabs("directorTailTarget", "clearDirectorHaltOffFrame", "go")
        + "\n"
        + r"""
const mkP = (seat, life, lost = false) => ({ seat, life, lost, hand_count: 0, library_count: 40, battlefield: [], graveyard: [], command: [], exile_count: 0 });
const A = (s, l) => mkP(s, l, false);
const X = (s, l) => mkP(s, l, true);
const mkF = (turn, players) => ({ turn, players });
// The human (seat 0) is out from frame 1 on; seat 2 flips at index 4.
const frames = [
  mkF(1, [A(0, 40), A(1, 40), A(2, 40), A(3, 40)]),
  mkF(2, [X(0, 12), A(1, 40), A(2, 40), A(3, 40)]),
  mkF(3, [X(0, 12), A(1, 40), A(2, 35), A(3, 40)]),
  mkF(4, [X(0, 12), A(1, 40), A(2, 20), A(3, 33)]),
  mkF(5, [X(0, 12), A(1, 40), X(2, 4), A(3, 33)]),
  mkF(6, [X(0, 12), A(1, 30), X(2, 4), A(3, 21)]),
  mkF(7, [X(0, 12), A(1, 30), X(2, 4), A(3, 21)]),
];
const panel = freshPage({ frames, index: 3,
  director: { active: true, tempo: "knockout", haltedAt: null, haltSeats: [], haltTurn: null } });
const snap = () => ({ index: state.index, haltedAt: state.director.haltedAt,
  haltSeats: state.director.haltSeats, text: panel.textContent,
  buttons: buttons(panel).map((b) => b.textContent) });
// followTick's step: the tail target finds seat 2's flip and go() lands there.
go(directorTailTarget());
const held = snap();
// (1) The user jumps to the live tail by hand: the halt is released.
go(state.frames.length - 1);
const atTail = snap();
// (2) A new knockout arrives (seat 1 flips at index 8, one frame behind the
// new tail): the released halt has re-armed and holds the view there again.
state.frames.push(
  mkF(8, [X(0, 12), A(1, 18), X(2, 4), A(3, 21)]),
  mkF(9, [X(0, 12), X(1, 3), X(2, 4), A(3, 15)]),
  mkF(10, [X(0, 12), X(1, 3), X(2, 4), A(3, 15)]));
go(directorTailTarget());
const rearmed = snap();
// (3) Scrubbing back behind that flip, with no new flip, shows no halt.
go(5);
const backBehind = snap();
console.log(JSON.stringify({ held, atTail, rearmed, backBehind }));
"""
    )
    data = json.loads(out)
    held = data["held"]
    # Baseline: the halt is taken on the flip frame and the panel says so.
    assert held["index"] == held["haltedAt"] == 4
    assert held["haltSeats"] == [2]
    assert "Held at the knockout" in held["text"]
    assert "Resume — catch up to the live game" in held["buttons"]
    at_tail = data["atTail"]
    # (1) At the live end there is no halt status and no Resume offer left.
    assert at_tail["index"] == 6
    assert at_tail["haltedAt"] is None
    assert "Held at the knockout" not in at_tail["text"]
    assert "Resume — catch up to the live game" not in at_tail["buttons"]
    rearmed = data["rearmed"]
    # (2) The next knockout halts the view again, exactly on its flip frame.
    assert rearmed["index"] == rearmed["haltedAt"] == 8
    assert rearmed["haltSeats"] == [1]
    assert "Held at the knockout" in rearmed["text"]
    assert "Resume — catch up to the live game" in rearmed["buttons"]
    back = data["backBehind"]
    # (3) Behind the flip the released halt does not come back on its own.
    assert back["index"] == 5
    assert back["haltedAt"] is None
    assert "Held at the knockout" not in back["text"]
    assert "Resume — catch up to the live game" not in back["buttons"]


def test_director_wiring_static() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")

    for name in ("nextKnockoutIndex", "lifeHistorySeries", "seatEliminationInfo"):
        assert f"function {name}(" in board_js
        assert re.search(rf"^\s+{name},$", board_js, re.MULTILINE), name

    # The render entry point and every reset sit behind typeof guards: the
    # node harnesses lift renderHumanDecision / followTick / resetFrames /
    # listGames out of the file on their own, without the director helpers.
    assert 'if (typeof renderDirectorPanel === "function") renderDirectorPanel();' in partie_js
    assert (
        'go(typeof directorTailTarget === "function" ? directorTailTarget() : Math.max(0, state.frames.length - 1))'
        in partie_js
    )
    assert partie_js.count('if (typeof resetDirector === "function") resetDirector();') == 2
    # go() releases a taken halt when the view leaves the halt frame (P3-1),
    # behind the same typeof guard pattern as the other director call sites.
    assert "function clearDirectorHaltOffFrame(" in partie_js
    assert (
        'if (typeof clearDirectorHaltOffFrame === "function") clearDirectorHaltOffFrame();'
        in partie_js
    )
    # State starts (and restarts in openGame) with a fresh director literal.
    assert (
        partie_js.count(
            'director: { active: false, tempo: "1x", haltedAt: null, haltSeats: [], haltTurn: null }'
        )
        == 2
    )
    # The tempo ladder rides the existing speed steps; placement stays unknown.
    assert (
        'const DIRECTOR_TEMPOS = [["1x", 1000], ["2x", 500], ["4x", 250], ["knockout", 0]];'
        in partie_js
    )
    assert "Placement: unknown" in partie_js

    # The panel lives in the side rail, right after the spectator status.
    i_spec = partie_html.index('id="spectator-status"')
    i_dir = partie_html.index('id="director-panel"')
    i_human = partie_html.index('id="human-decision"')
    assert i_spec < i_dir < i_human

    # Director mode hides the hand dock and gives the stage the full height.
    assert "body.director-mode #hand-dock{display:none}" in partie_css
    assert "body.director-mode #game{" in partie_css
    assert ".director-panel[hidden]{display:none}" in partie_css
    assert "#0d131d" not in partie_css
