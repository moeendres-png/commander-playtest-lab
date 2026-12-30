"""Tests for #2032 (Bold-UX C5): the classified event index in the replay.

The index is a second view onto the log's one classification: StudioReplay.buildEventIndex
is fed the same StudioBoardUX.classifyLogEntry the log tiles use, so these tests pin that
both views agree per frame (same cardName, and the index kind is the documented mapping of
the log kind), that the mapping covers every classifyLogEntry kind of the base state (a
future classifier kind must fail here until it is mapped on purpose), that entries without
a recognised card keep cardName null and carry the classification's own text (no guessed
names), that eliminations are death entries at the lost flip (once per seat, before the
frame's own entry, as in the log), and that passes and mana payments are skipped exactly
like the log skips them.

The page wiring runs in node over functions lifted out of the real partie.js (the
1169/1829 harness pattern) with a fake DOM: the toggle opens the index, a filter chip
narrows the rows, a row click jumps via go(frameIndex), ArrowUp/ArrowDown walk the
filtered stream only, and a 1,000-frame game renders capped with an expand button.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    replay_js = (STATIC / "replay.js").read_text(encoding="utf-8")
    proc = subprocess.run(
        ["node", "-"],
        input=board_js + "\n" + replay_js + "\n" + script,
        capture_output=True,
        text=True,
        cwd=STATIC,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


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


# A fixture game exercising every classifyLogEntry kind of the base state. `_ans` is the
# answer text the page would build for the frame (partie.js answer()); the harness feeds it
# to the real classifier exactly like eventIndexEvents does.
_FIXTURE = r"""
const facts = {
  "Lightning Bolt": { type_line: "Instant", oracle_text: "Lightning Bolt deals 3 damage to any target." },
  "Chulane, Teller of Tales": { type_line: "Legendary Creature — Human Wizard", oracle_text: "Vigilance" },
  "Grizzly Bears": { type_line: "Creature — Bear", oracle_text: "" },
  "Forest": { type_line: "Basic Land — Forest", oracle_text: "" }
};
const P = (seat, lost = false) => ({ seat, life: lost ? 0 : 40, lost, command: [] });
const allAlive = () => [P(0), P(1), P(2), P(3)];
const frames = [
  // 0: a plain spell
  { seat: 0, turn: 1, decision_class: "priority", chosen: ["Lightning Bolt — Seat 2"], players: allAlive(), _ans: "Cast Lightning Bolt" },
  // 1: the commander, published in frame.commanders
  { seat: 0, turn: 1, decision_class: "priority", chosen: ["Chulane, Teller of Tales — Seat 2"], players: allAlive(), _ans: "Cast Chulane, Teller of Tales",
    commanders: { 0: { commanders: [{ name: "Chulane, Teller of Tales", casts: 0 }], received: [] } } },
  // 2: the commander again, published only via the seat's command zone
  { seat: 1, turn: 2, decision_class: "priority", chosen: ["Chulane, Teller of Tales — Seat 1"], players: [P(0), { seat: 1, life: 40, lost: false, command: ["Chulane, Teller of Tales"] }, P(2), P(3)], _ans: "Cast Chulane, Teller of Tales" },
  // 3: an attack
  { seat: 1, turn: 2, decision_class: "declare_attacker", chosen: ["Grizzly Bears"], players: allAlive(), _ans: "Grizzly Bears attacks Seat 1" },
  // 4: a block
  { seat: 2, turn: 2, decision_class: "declare_blocker", chosen: ["Grizzly Bears"], players: allAlive(), _ans: "Grizzly Bears blocks Grizzly Bears" },
  // 5: a land (classifier kind "land" -> index "other", card still named)
  { seat: 0, turn: 3, decision_class: "priority", chosen: ["Forest"], players: allAlive(), _ans: "Play land: Forest" },
  // 6: a trigger with no recognisable card (label is the classification's own text)
  { seat: 0, turn: 3, decision_class: "trigger_order", chosen: [], players: allAlive(), _ans: "Triggered ability on the stack" },
  // 7: a mana decision that is not a mana payment (classifier kind "mana")
  { seat: 0, turn: 3, decision_class: "priority", chosen: ["Spend green mana from pool"], players: allAlive(), _ans: "Spend mana from pool: green" },
  // 8: a mana payment — minor, the log skips it and so does the index
  { seat: 0, turn: 3, decision_class: "mana_payment", chosen: ["Lightning Bolt"], players: allAlive(), _ans: "Pay mana" },
  // 9: a pass — minor, skipped like frame 8
  { seat: 1, turn: 3, decision_class: "priority", chosen: ["Pass priority"], players: allAlive(), _ans: "passes" },
  // 10: a mulligan (classifier kind "mulligan" -> "other")
  { seat: 2, turn: 3, decision_class: "mulligan", chosen: ["Take mulligan"], players: allAlive(), _ans: "takes a mulligan" },
  // 11: a target decision (classifier kind "target" -> "other")
  { seat: 0, turn: 4, decision_class: "target", chosen: [], players: allAlive(), _ans: "chooses nothing" },
  // 12: a yes/no choice (classifier kind "choice" -> "other")
  { seat: 0, turn: 4, decision_class: "choose_use", chosen: ["Yes"], players: allAlive(), _ans: "Yes" },
  // 13: an unclassified action (classifier kind "action" -> "other", no card)
  { seat: 0, turn: 4, decision_class: "priority", chosen: [], players: allAlive(), _ans: "Draw a card" },
  // 14: seat 3 is eliminated at this frame; the frame also casts a spell — the death
  // entry precedes the frame's own entry, as the log's elimination line precedes its tile
  { seat: 0, turn: 5, decision_class: "priority", chosen: ["Lightning Bolt — Seat 2"], players: [P(0), P(1), P(2), P(3, true)], _ans: "Cast Lightning Bolt" },
  // 15: seat 3 stays lost — no second death entry
  { seat: 1, turn: 5, decision_class: "priority", chosen: ["Lightning Bolt — Seat 2"], players: [P(0), P(1), P(2), P(3, true)], _ans: "Cast Lightning Bolt" },
];
const classifyFn = (frame, knownFacts) => StudioBoardUX.classifyLogEntry(frame, frame._ans, knownFacts);
const events = StudioReplay.buildEventIndex(frames, classifyFn, facts);
"""


def test_event_index_kinds_cards_and_order() -> None:
    out = _run_node(
        _FIXTURE
        + r"""
console.log(JSON.stringify({
  events,
  kinds: StudioReplay.EVENT_INDEX_KINDS,
  filters: StudioReplay.EVENT_INDEX_FILTERS.map((f) => f.kind),
}));
"""
    )
    events = out["events"]
    by_frame: dict[int, list[dict]] = {}
    for event in events:
        by_frame.setdefault(event["frameIndex"], []).append(event)
    # Minor frames (8 = mana payment, 9 = pass) produce no entry, like the log.
    assert 8 not in by_frame and 9 not in by_frame
    # Kinds and cards per frame.
    assert by_frame[0][0]["kind"] == "spell" and by_frame[0][0]["cardName"] == "Lightning Bolt"
    assert by_frame[0][0]["seat"] == 0 and by_frame[0][0]["turn"] == 1
    assert (
        by_frame[1][0]["kind"] == "commander"
        and by_frame[1][0]["cardName"] == "Chulane, Teller of Tales"
    )
    assert by_frame[2][0]["kind"] == "commander"
    assert by_frame[3][0]["kind"] == "combat" and by_frame[3][0]["cardName"] == "Grizzly Bears"
    assert by_frame[4][0]["kind"] == "combat"
    assert by_frame[5][0]["kind"] == "other" and by_frame[5][0]["cardName"] == "Forest"
    assert by_frame[7][0]["kind"] == "mana"
    assert by_frame[10][0]["kind"] == "other"
    assert by_frame[11][0]["kind"] == "other"
    assert by_frame[12][0]["kind"] == "other"
    assert by_frame[13][0]["kind"] == "other"
    # The death at frame 14 comes first, the frame's own spell second; seat 3 dies once.
    assert [e["kind"] for e in by_frame[14]] == ["death", "spell"]
    death = by_frame[14][0]
    assert (
        death["seat"] == 3 and death["cardName"] is None and death["label"] == "Player eliminated"
    )
    assert [e["kind"] for e in by_frame[15]] == ["spell"]
    assert sum(1 for e in events if e["kind"] == "death") == 1
    # The list is flat and sorted by frame.
    indices = [e["frameIndex"] for e in events]
    assert indices == sorted(indices)
    # The filter constants: exactly the documented classes, each reachable by one chip.
    assert out["kinds"] == ["spell", "combat", "death", "commander", "mana", "other"]
    assert out["filters"] == ["all", "spell", "combat", "death", "commander", "mana", "other"]


def test_event_index_entry_without_card_is_labelled_not_named() -> None:
    out = _run_node(
        _FIXTURE
        + r"""
const trigger = events.find((e) => e.frameIndex === 6);
const draw = events.find((e) => e.frameIndex === 13);
const logInfo = StudioBoardUX.classifyLogEntry(frames[6], frames[6]._ans, facts);
console.log(JSON.stringify({
  triggerCard: trigger.cardName, triggerLabel: trigger.label, triggerKind: trigger.kind,
  drawCard: draw.cardName, drawLabel: draw.label,
  logShortText: logInfo.shortText, logCard: logInfo.cardName,
}));
"""
    )
    # No guessed name: cardName stays null and the label is the classification's own text.
    assert out["triggerCard"] is None and out["logCard"] is None
    assert out["triggerLabel"] == out["logShortText"] == "Triggered ability on the stack"
    assert out["triggerKind"] == "other"
    assert out["drawCard"] is None and out["drawLabel"] == "Draw a card"


def test_event_index_parity_with_log_classification() -> None:
    out = _run_node(
        _FIXTURE
        + r"""
const pairs = [];
for (let i = 0; i < frames.length; i += 1) {
  if (StudioReplay.isMinor(frames[i])) continue;
  const info = StudioBoardUX.classifyLogEntry(frames[i], frames[i]._ans, facts);
  const entry = events.find((e) => e.frameIndex === i && e.kind !== "death");
  pairs.push({ frame: i, logKind: info.kind, logCard: info.cardName, indexKind: entry ? entry.kind : null, indexCard: entry ? entry.cardName : null });
}
console.log(JSON.stringify({ pairs }));
"""
    )
    # One classification, two views: same card per frame, and the index kind is the
    # documented mapping of the log kind — this table IS the mapping contract. A future
    # classifyLogEntry kind that is not in this table fails the parity assert below
    # until it is mapped on purpose.
    mapping = {
        "cast": {"spell", "commander"},
        "attack": {"combat"},
        "block": {"combat"},
        "mana": {"mana"},
        "trigger": {"other"},
        "land": {"other"},
        "target": {"other"},
        "mulligan": {"other"},
        "choice": {"other"},
        "action": {"other"},
    }
    seen_kinds = set()
    for pair in out["pairs"]:
        seen_kinds.add(pair["logKind"])
        assert pair["indexCard"] == pair["logCard"], pair
        assert pair["indexKind"] in mapping[pair["logKind"]], pair
    # The fixture really exercises every classifier kind of the base state.
    assert seen_kinds == set(mapping)


def test_event_index_filter_and_step() -> None:
    out = _run_node(
        _FIXTURE
        + r"""
const combat = StudioReplay.filterEventIndex(events, "combat");
const deaths = StudioReplay.filterEventIndex(events, "death");
console.log(JSON.stringify({
  total: events.length,
  all: StudioReplay.filterEventIndex(events, "all").length,
  unknownFilter: StudioReplay.filterEventIndex(events, "nonsense").length,
  combat: combat.map((e) => e.frameIndex),
  deaths: deaths.map((e) => e.frameIndex),
  spells: StudioReplay.filterEventIndex(events, "spell").map((e) => e.frameIndex),
  downFrom0: StudioReplay.stepEvent(events, 0, 1).frameIndex,
  downFrom13: StudioReplay.stepEvent(events, 13, 1).frameIndex,
  upFrom14: StudioReplay.stepEvent(events, 14, -1).frameIndex,
  downAtEnd: StudioReplay.stepEvent(events, 15, 1).frameIndex,
  upAtStart: StudioReplay.stepEvent(events, 0, -1).frameIndex,
  combatDownFrom3: StudioReplay.stepEvent(combat, 3, 1).frameIndex,
  combatUpFrom4: StudioReplay.stepEvent(combat, 4, -1).frameIndex,
  empty: StudioReplay.stepEvent([], 0, 1),
  noFrames: StudioReplay.buildEventIndex([], classifyFn, facts),
  noClassifier: StudioReplay.buildEventIndex(frames, null, facts),
}));
"""
    )
    assert out["all"] == out["total"] == out["unknownFilter"]
    assert out["combat"] == [3, 4]
    assert out["deaths"] == [14]
    assert out["spells"] == [0, 14, 15]
    # The walk is frame-based: from frame 0 (an event frame) Down lands on frame 1's
    # event; standing on 13, Down lands on 14 (death and spell share the stop); Up from
    # 14 lands on 13; at the ends the walk stays on the first/last event.
    assert out["downFrom0"] == 1
    assert out["downFrom13"] == 14
    assert out["upFrom14"] == 13
    assert out["downAtEnd"] == 15
    assert out["upAtStart"] == 0
    # Within a filtered stream the walk never leaves the filter.
    assert out["combatDownFrom3"] == 4
    assert out["combatUpFrom4"] == 3
    assert out["empty"] is None and out["noFrames"] == [] and out["noClassifier"] == []


def test_event_index_fail_closed_inputs() -> None:
    out = _run_node(
        r"""
const classifyFn = (frame, facts) => StudioBoardUX.classifyLogEntry(frame, frame._ans || "", facts || {});
const frames = [
  null,
  { seat: 0, turn: 1, decision_class: "priority", chosen: ["Pass priority"] },
  { seat: 0, turn: 1, decision_class: "priority", chosen: [], _ans: "Draw a card" },
  { seat: 0, turn: 1, decision_class: "priority", chosen: [], _ans: "Draw a card", players: "nope" },
];
const events = StudioReplay.buildEventIndex(frames, classifyFn, {});
console.log(JSON.stringify({ events, notArray: StudioReplay.buildEventIndex(null, classifyFn, {}) }));
"""
    )
    # Malformed frames are skipped, never guessed at; the two well-formed action
    # frames still index as card-less "other" entries.
    assert [e["frameIndex"] for e in out["events"]] == [2, 3]
    assert all(e["kind"] == "other" and e["cardName"] is None for e in out["events"])
    assert out["notArray"] == []


# ---- page wiring (fake DOM over the lifted partie.js functions) -----------------------------

_PAGE_GRABS = _partie_grabs(
    "eventIndexEvents",
    "eventIndexRow",
    "focusEventRow",
    "onEventIndexKeydown",
    "renderEventIndex",
    "renderReplayTimeline",
)

_PAGE_PREAMBLE = r"""
function makeEl(tag) {
  const el = {
    tagName: String(tag || "div").toUpperCase(), children: [], _text: "",
    hidden: false, className: "", dataset: {}, attributes: {}, listeners: {},
    focused: false,
    append(...kids) {
      for (const k of kids.flat(9)) {
        if (k === null || k === undefined || k === false) continue;
        this.children.push(k);
        this._text += k && typeof k === "object" ? String(k.textContent || "") : String(k);
      }
    },
    setAttribute(k, v) { this.attributes[k] = String(v); },
    addEventListener(type, fn) { (this.listeners[type] = this.listeners[type] || []).push(fn); },
    dispatch(type, event) { for (const fn of this.listeners[type] || []) fn(event || {}); },
    click() { this.dispatch("click", { stopPropagation() {}, preventDefault() {} }); },
    focus() { this.focused = true; },
    querySelectorAll(sel) {
      const cls = sel.startsWith(".") ? sel.slice(1) : null;
      const found = [];
      const walk = (node) => {
        if (!node || typeof node !== "object") return;
        if (cls && String(node.className || "").split(" ").includes(cls)) found.push(node);
        (node.children || []).forEach(walk);
      };
      walk(this);
      return found;
    },
  };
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
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k.startsWith("data-")) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
      el.dataset[camel] = String(v);
    }
    else if (k in el) el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...children);
  return el;
}
const elements = {};
const $ = (id) => elements[id] || null;
const seatName = (s) => (s === null || s === undefined ? "?" : `Seat ${s + 1}`);
const seatTag = seatName;
const answer = (frame) => frame._ans || "";
const calls = { go: [], playing: [], zooms: [], hovers: [] };
function setPlaying(on) { calls.playing.push(on); }
function go(i) { calls.go.push(i); state.index = i; renderReplayTimeline(); }
function hover(el, name) { calls.hovers.push(name); }
function bindCardZoom(el, name) { calls.zooms.push(name); }
let state;
function freshPage(frames, facts) {
  elements["replay-timeline"] = makeEl("div");
  calls.go = []; calls.playing = []; calls.zooms = []; calls.hovers = [];
  state = {
    frames, index: 0, running: false, interactive: false, result: { status: "finished" },
    handsRevealed: false, facts: facts || {},
    eventFilter: "all", eventOpen: false, eventShown: 0, eventCache: null,
  };
  return elements["replay-timeline"];
}
function buttons(root) {
  const found = [];
  const walk = (el) => { if (!el || typeof el !== "object") return; if (el.tagName === "BUTTON") found.push(el); (el.children || []).forEach(walk); };
  walk(root);
  return found;
}
function rows(root) { return root.querySelectorAll(".event-row"); }
"""


def test_event_index_page_flow() -> None:
    script = (
        _PAGE_PREAMBLE
        + _FIXTURE_JS
        + _PAGE_GRABS
        + r"""
const tl = freshPage(frames, facts);
renderReplayTimeline();
// Collapsed: the toggle chip names the event count, no index is rendered.
const toggle = buttons(tl).find((b) => b.textContent.startsWith("Events ("));
const collapsed = { hidden: tl.hidden, toggle: toggle ? toggle.textContent : null, rows: rows(tl).length };
// Open it: filter chips with counts + one row per event.
toggle.click();
const chips = buttons(tl).filter((b) => /\(\d+\)$/.test(b.textContent));
const openRows = rows(tl).map((r) => ({ frame: r.dataset.frameIndex, kind: r.dataset.kind, text: r.textContent, cls: r.className }));
// Filter to Combat: only the two combat rows stay.
buttons(tl).find((b) => b.textContent.startsWith("Combat (")).click();
const combatRows = rows(tl).map((r) => r.dataset.frameIndex);
// Click the first combat row: the view jumps to its frame.
rows(tl)[0].click();
const afterClick = { go: calls.go.slice(), index: state.index };
// ArrowDown inside the list walks the FILTERED stream: from frame 3 to frame 4.
const list = tl.querySelectorAll(".event-list")[0];
list.dispatch("keydown", { key: "ArrowDown", preventDefault() {} });
const afterDown = { go: calls.go.slice(), focused: rows(tl).map((r) => r.focused) };
// ArrowUp walks back to frame 3; ArrowRight is not the index's key and does nothing.
list.dispatch("keydown", { key: "ArrowUp", preventDefault() {} });
const afterUp = calls.go.slice();
list.dispatch("keydown", { key: "ArrowRight", preventDefault() {} });
console.log(JSON.stringify({
  collapsed, openRows, chipTexts: chips.map((b) => b.textContent), combatRows,
  afterClick, afterDown, afterUp, goFinal: calls.go,
  zooms: calls.zooms, hovers: calls.hovers,
}));
"""
    )
    data = _run_node(script)
    assert data["collapsed"] == {"hidden": False, "toggle": "Events (15)", "rows": 0}
    # 16 frames - 2 minor = 14 classified entries + 1 death = 15 events.
    assert len(data["openRows"]) == 15
    assert data["chipTexts"] == [
        "All (15)",
        "Spells (3)",
        "Combat (2)",
        "Deaths (1)",
        "Commander (2)",
        "Mana (1)",
        "Other (6)",
    ]
    assert data["combatRows"] == ["3", "4"]
    assert data["afterClick"] == {"go": [3], "index": 3}
    # The walk stays in the filtered stream and focuses the row it lands on.
    assert data["afterDown"]["go"] == [3, 4]
    assert data["afterDown"]["focused"] == [False, True]
    assert data["afterUp"] == [3, 4, 3]
    assert data["goFinal"] == [3, 4, 3]
    # Card rows carry the hover preview + zoom wiring, by card name.
    assert "Lightning Bolt" in data["hovers"] and "Lightning Bolt" in data["zooms"]


# The fixture as JS for the page harness (same frames as _FIXTURE, without the
# node-side classifyFn/events lines).
_FIXTURE_JS = _FIXTURE.split("const classifyFn")[0]


def test_event_index_render_cap_on_a_long_game() -> None:
    script = (
        _PAGE_PREAMBLE
        + r"""
const facts = { "Lightning Bolt": { type_line: "Instant", oracle_text: "" } };
const frames = [];
for (let i = 0; i < 1000; i += 1) {
  frames.push({
    seat: i % 4, turn: 1 + Math.floor(i / 10), decision_class: "priority",
    chosen: ["Lightning Bolt — Seat 2"],
    players: [0, 1, 2, 3].map((seat) => ({ seat, life: 40, lost: false, command: [] })),
    _ans: "Cast Lightning Bolt",
  });
}
const tl = freshPage(frames, facts);
state.eventOpen = true;
renderReplayTimeline();
const capped = {
  rows: rows(tl).length,
  more: buttons(tl).filter((b) => b.textContent.startsWith("Show all")).map((b) => b.textContent),
  limit: StudioReplay.EVENT_INDEX_RENDER_LIMIT,
};
// Expand: every row renders, the expand button is gone.
buttons(tl).find((b) => b.textContent.startsWith("Show all")).click();
console.log(JSON.stringify({ capped, expanded: rows(tl).length,
  moreAfter: buttons(tl).filter((b) => b.textContent.startsWith("Show all")).length }));
"""
        + _PAGE_GRABS
    )
    data = _run_node(script)
    # The model holds all 1,000 events; the render is capped at the limit with an
    # honest expand button — never an unbounded list.
    assert data["capped"]["rows"] == data["capped"]["limit"] == 150
    assert data["capped"]["more"] == ["Show all 1000 events"]
    assert data["expanded"] == 1000 and data["moreAfter"] == 0


def test_event_index_stub_without_index_model_renders_no_chip() -> None:
    script = (
        _PAGE_PREAMBLE
        + _FIXTURE_JS
        + _PAGE_GRABS
        + r"""
// A stub StudioReplay without the index model, as the node harnesses lift it: the
// base replay helpers exist, the #2032 model does not.
delete StudioReplay.buildEventIndex;
delete StudioReplay.filterEventIndex;
delete StudioReplay.stepEvent;
delete StudioReplay.EVENT_INDEX_FILTERS;
delete StudioReplay.EVENT_INDEX_RENDER_LIMIT;
const tl = freshPage(frames, facts);
state.eventOpen = true;
renderReplayTimeline();
const box = renderEventIndex([{ frameIndex: 0, kind: "spell", label: "Cast", cardName: null, seat: 0, turn: 1, icon: "" }]);
console.log(JSON.stringify({
  hidden: tl.hidden,
  chips: buttons(tl).map((b) => b.textContent),
  rows: rows(tl).length,
  boxChildren: box.children.length,
}));
"""
    )
    data = _run_node(script)
    # The milestone chips still render and neither call throws; the events toggle
    # does not appear, and the (forced-open) index renders nothing.
    assert data["hidden"] is False
    assert data["chips"] and not any(text.startswith("Events (") for text in data["chips"])
    assert data["rows"] == 0 and data["boxChildren"] == 0


def test_event_index_render_without_studio_replay_does_not_throw() -> None:
    # No replay.js at all: StudioReplay is undefined, and renderEventIndex must
    # return its empty box behind the typeof guard instead of throwing.
    script = (
        _PAGE_PREAMBLE
        + _partie_grabs("eventIndexRow", "onEventIndexKeydown", "renderEventIndex")
        + r"""
freshPage([], {});
const box = renderEventIndex([{ frameIndex: 0, kind: "spell", label: "Cast", cardName: null, seat: 0, turn: 1, icon: "" }]);
console.log(JSON.stringify({ children: box.children.length, cls: box.className }));
"""
    )
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    proc = subprocess.run(
        ["node", "-"],
        input=board_js + "\n" + script,
        capture_output=True,
        text=True,
        cwd=STATIC,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    assert json.loads(proc.stdout) == {"children": 0, "cls": "event-index"}


def test_event_index_wiring_static() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    replay_js = (STATIC / "replay.js").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    # The model lives in replay.js and takes the classifier as an injection —
    # replay.js grows no classification of its own.
    assert "function buildEventIndex(frames, classifyFn, facts)" in replay_js
    assert "classifyFn(frame, facts)" in replay_js
    assert "function classifyLogEntry" not in replay_js
    assert "classifyLogEntry(frame" not in replay_js
    # The page feeds the model the log's one classification, over the same
    # answer text appendLog uses.
    assert "StudioReplay.buildEventIndex" in partie_js
    assert "StudioBoardUX.classifyLogEntry(frame, answer(frame), facts)" in partie_js
    assert "function renderEventIndex(events)" in partie_js
    assert "function onEventIndexKeydown(event)" in partie_js
    # The index expands the existing timeline region; no second region appears.
    assert partie_html.count('id="replay-timeline"') == 1
    assert ".event-index{" in partie_css and ".event-row{" in partie_css
    # The state fields exist in the page state and in the open-game reset.
    assert partie_js.count("eventFilter") >= 3 and "eventCache" in partie_js
