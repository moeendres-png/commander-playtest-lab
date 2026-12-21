"""Tests for #2031 (Bold-UX C4 / P3): the PLAY match report.

The report model lives in StudioBoardUX.buildMatchReport (board_ux.js): pure
projections of the recorded frames plus the commander end state the client froze
from the last live frame (frame.commanders exists only on live frames). A game
loaded from the list has no frozen end state, so its commander columns stay
"not recorded" — the model returns null there, never an invented value.

Moments reuse the one shared classification (the tests feed buildMatchMoments
the real classifyLogEntry output, exactly like partie.js does) and the #1951
recap tracker: the clash moments are the tracker's own emissions, so a clash
that never closed is not a moment, and no second classifier exists.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> str:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    proc = subprocess.run(
        ["node", "-"],
        input=board_js + "\n" + script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return proc.stdout


def _node_json(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    return json.loads(_run_node(script))


_PREAMBLE = r"""
const seatName = (s) => `Seat ${s + 1}`;
const perms = (n, damage = 0) => Array.from({ length: n }, () => ({ name: "Creature", damage }));
const P = (seat, life, bf, lost = false) => ({ seat, life, lost, battlefield: bf });
const F = (over) => Object.assign({
  turn: 3, phase: "precombat_main", step: null, seat: 0,
  decision_class: "priority", chosen: [], stack: [], players: [],
}, over);
const END = {
  0: { commanders: [{ name: "Chulane, Teller of Tales", casts: 2 }],
       received: [{ fromSeat: 1, fromName: "Kaervek", total: 7 }] },
  1: { commanders: [{ name: "Kaervek", casts: 3 }],
       received: [{ fromSeat: 0, fromName: "Chulane, Teller of Tales", total: 21 },
                  { fromSeat: 2, fromName: "Yuriko", total: 5 }] },
  2: { commanders: [{ name: "Yuriko", casts: 1 }],
       received: [{ fromSeat: 0, fromName: "Chulane, Teller of Tales", total: 4 }] },
};
"""


def test_match_balance_live_seen_pairwise_and_arch_enemy() -> None:
    out = _node_json(
        _PREAMBLE
        + r"""
const frames = [
  F({ turn: 5, players: [P(0, 40, perms(2)), P(1, 40, perms(2)), P(2, 40, perms(1))] }),
  F({ turn: 8, players: [P(0, 33, perms(2)), P(1, 0, [], true), P(2, 38, perms(1))] }),
  F({ turn: 9, players: [P(0, 25, perms(3)), P(1, 0, [], true), P(2, 12, perms(2))] }),
];
const report = StudioBoardUX.buildMatchReport(frames, [], END, {}, seatName);
console.log(JSON.stringify(report));
"""
    )
    assert out["commanderKnown"] is True
    rows = {row["seat"]: row for row in out["balance"]}
    # End life is the last published life; an eliminated seat displays 0.
    assert rows[0]["life"] == 25
    assert rows[1]["life"] == 0
    assert rows[2]["life"] == 12
    # Taken/dealt stay pairwise — exact pairs, sorted, never summed across commanders.
    assert rows[0]["taken"] == [{"fromSeat": 1, "fromName": "Kaervek", "total": 7}]
    assert rows[0]["dealt"] == [
        {"toSeat": 1, "fromName": "Chulane, Teller of Tales", "total": 21},
        {"toSeat": 2, "fromName": "Chulane, Teller of Tales", "total": 4},
    ]
    assert rows[1]["taken"] == [
        {"fromSeat": 0, "fromName": "Chulane, Teller of Tales", "total": 21},
        {"fromSeat": 2, "fromName": "Yuriko", "total": 5},
    ]
    assert rows[2]["dealt"] == [{"toSeat": 1, "fromName": "Yuriko", "total": 5}]
    # Elimination order comes from the lost flip (frame 1, turn 8).
    assert rows[1]["elimination"] == {"state": "out", "order": 1, "index": 1, "turn": 8}
    assert rows[0]["elimination"] == {"state": "in_at_end"}
    assert rows[2]["elimination"] == {"state": "in_at_end"}
    # Arch-enemy is the single highest published pair, exact from the matrix.
    assert out["archEnemy"] == {
        "fromSeat": 0,
        "toSeat": 1,
        "fromName": "Chulane, Teller of Tales",
        "total": 21,
    }


def test_match_balance_without_live_end_state_is_not_recorded() -> None:
    out = _node_json(
        _PREAMBLE
        + r"""
const frames = [
  F({ turn: 5, players: [P(0, 40, perms(2)), P(1, 40, perms(2))] }),
  F({ turn: 6, players: [P(0, 31, perms(2)), P(1, 0, [], true)] }),
];
const report = StudioBoardUX.buildMatchReport(frames, [], null, {}, seatName);
console.log(JSON.stringify(report));
"""
    )
    # A game loaded from the list: no frozen end state — commander columns are
    # unknown (null), the arch-enemy line does not exist, nothing is fabricated.
    assert out["commanderKnown"] is False
    assert out["archEnemy"] is None
    for row in out["balance"]:
        assert row["taken"] is None
        assert row["dealt"] is None
    rows = {row["seat"]: row for row in out["balance"]}
    assert rows[0]["life"] == 31
    assert rows[1]["elimination"]["state"] == "out"


def test_match_report_uses_terminal_loss_without_inventing_order() -> None:
    out = _node_json(
        _PREAMBLE
        + r"""
const frames = [
  F({ turn: 1, players: [P(0, 40, []), P(1, 40, []), P(2, 40, [])] }),
  F({ turn: 4, players: [P(0, 40, []), P(1, 40, []), P(2, 0, [], true)] }),
];
const report = StudioBoardUX.buildMatchReport(frames, [], null, {}, seatName, [0, 2]);
console.log(JSON.stringify(report.balance.map((row) => row.elimination)));
"""
    )
    assert out == [
        {"state": "out_unordered"},
        {"state": "in_at_end"},
        {"state": "out", "order": 1, "index": 1, "turn": 4},
    ]


def test_match_elimination_order_flip_order_and_unproven_seats() -> None:
    out = _node_json(
        _PREAMBLE
        + r"""
const frames = [
  // Seat 2 is already lost at its first loaded sighting: no flip is provable.
  F({ turn: 4, players: [P(0, 40, []), P(1, 40, []), P(2, 0, [], true), P(3, 40, [])] }),
  F({ turn: 5, players: [P(0, 40, []), P(1, 40, []), P(2, 0, [], true), P(3, 40, [])] }),
  F({ turn: 6, players: [P(0, 40, []), P(1, 0, [], true), P(2, 0, [], true), P(3, 40, [])] }),
  F({ turn: 7, players: [P(0, 40, []), P(1, 0, [], true), P(2, 0, [], true), P(3, 40, [])] }),
  F({ turn: 9, players: [P(0, 0, [], true), P(1, 0, [], true), P(2, 0, [], true), P(3, 40, [])] }),
];
const order = StudioBoardUX.matchEliminationOrder(frames);
const balance = StudioBoardUX.matchEndBalance(frames, null);
console.log(JSON.stringify({
  flips: [...order.flips.entries()].map(([seat, f]) => ({ seat, ...f })),
  balance,
}));
"""
    )
    flips = {entry["seat"]: entry for entry in out["flips"]}
    # Order follows the flips in frame order (seat 1 out before seat 0), not seat order.
    assert flips[1] == {"seat": 1, "order": 1, "index": 2, "turn": 6}
    assert flips[0] == {"seat": 0, "order": 2, "index": 4, "turn": 9}
    assert 2 not in flips
    rows = {row["seat"]: row for row in out["balance"]}
    # Seat 2 ends lost without a provable flip in the loaded frames: not recorded.
    assert rows[2]["elimination"] == {"state": "not_recorded"}
    assert rows[3]["elimination"] == {"state": "in_at_end"}


def test_match_moments_commander_cast_and_stack_war() -> None:
    out = _node_json(
        _PREAMBLE
        + r"""
const facts = { "Lightning Bolt": {}, "Chulane, Teller of Tales": {}, "Counterspell": {} };
const frames = [
  F({ turn: 2, seat: 1, chosen: ["Cast Lightning Bolt"] }),
  F({ turn: 3, seat: 0, chosen: ["Cast Chulane, Teller of Tales"] }),
  F({ turn: 4, seat: 1, chosen: ["Cast Counterspell"], stack: ["A", "B", "C"] }),
  F({ turn: 4, seat: 0, chosen: [], stack: [] }),
  F({ turn: 5, seat: 0, chosen: [], stack: ["X", "Y", "Z"] }),
];
const infos = frames.map((f, i) => StudioBoardUX.classifyLogEntry(f, ["Cast Lightning Bolt", "Cast Chulane, Teller of Tales", "Cast Counterspell", "", ""][i], facts));
const moments = StudioBoardUX.buildMatchMoments(frames, infos, { 0: ["Chulane, Teller of Tales"], 1: ["Kaervek"] }, seatName);
console.log(JSON.stringify(moments));
"""
    )
    by_kind = {}
    for moment in out:
        by_kind.setdefault(moment["kind"], []).append(moment)
    # The first commander cast is seat 0's Chulane at frame 1 — the earlier
    # non-commander cast (Lightning Bolt) does not produce the moment.
    assert len(by_kind["commander_cast"]) == 1
    cast = by_kind["commander_cast"][0]
    assert cast["index"] == 1
    assert cast["cardName"] == "Chulane, Teller of Tales"
    assert cast["seat"] == 0
    # The stack war closed at frame 3: one clash moment, flagged as largest stack.
    assert len(by_kind["clash"]) == 1
    clash = by_kind["clash"][0]
    assert clash["index"] == 3
    assert clash["largestStack"] is True
    assert clash["lethal"] is False
    assert {"kind": "stack", "peak": 3, "spells": 3} in clash["triggers"]
    # The second stack (frame 4) never closed before the frames end: the tracker
    # never emitted it, so it is not a moment — nothing is invented for it.
    assert all(moment["index"] != 4 for moment in out)


def test_match_moments_lethal_clash_and_elimination_indices() -> None:
    out = _node_json(
        _PREAMBLE
        + r"""
const frames = [
  F({ turn: 6, phase: "combat", players: [P(0, 40, perms(3)), P(1, 40, perms(2))] }),
  F({ turn: 6, phase: "combat", players: [P(0, 40, perms(3)), P(1, 18, perms(2))] }),
  F({ turn: 6, phase: "combat", players: [P(0, 40, perms(3)), P(1, 0, [], true)] }),
  F({ turn: 7, phase: "precombat_main", players: [P(0, 40, perms(3)), P(1, 0, [], true)] }),
];
const moments = StudioBoardUX.buildMatchMoments(frames, [], {}, seatName);
console.log(JSON.stringify(moments));
"""
    )
    by_kind = {}
    for moment in out:
        by_kind.setdefault(moment["kind"], []).append(moment)
    # The elimination moment jumps to the flip frame itself.
    assert len(by_kind["elimination"]) == 1
    assert by_kind["elimination"][0]["index"] == 2
    assert by_kind["elimination"][0]["seat"] == 1
    # The clash closes on the first frame after combat: combat >= 15 plus the
    # elimination make it the lethal moment.
    assert len(by_kind["clash"]) == 1
    clash = by_kind["clash"][0]
    assert clash["index"] == 3
    assert clash["lethal"] is True
    kinds = {trigger["kind"] for trigger in clash["triggers"]}
    assert kinds == {"combat", "elimination"}


def test_match_report_glue_static_pins() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")

    # The glue is guarded: harnesses that lift partie.js without board_ux.js
    # keep the plain sheet (no report is invented without the model).
    assert 'typeof StudioBoardUX.buildMatchReport !== "function"' in partie_js
    assert "function renderMatchReport(" in partie_js
    assert "renderMatchReport(postgame, gameId)" in partie_js
    # The commander end state is frozen from the live pilot_state (commanderRows),
    # keyed to the game it belongs to, and read back only for that game.
    assert "state.liveCommanders = frozenCommanders" in partie_js
    assert "state.liveCommandersGameId === gameId" in partie_js
    # Honest labels of the report.
    assert "not recorded" in partie_js
    assert "Arch-enemy of the game" in partie_js
    assert "Replay at this moment" in partie_js
    assert "End balance" in partie_js
    assert "Key moments" in partie_js
    # The moment jump uses the existing replay path and its availability rule.
    assert "StudioReplay.isReplayAvailable(state)" in partie_js
    # The full view is a class on the existing sheet element (partie.html is pinned
    # by the #1662 tests and stays untouched).
    assert 'classList.toggle("match-report"' in partie_js
    assert ".postgame-sheet.match-report" in partie_css
    # No second classifier: board_ux.js still defines classifyLogEntry exactly once,
    # and the match moments consume the #1951 tracker.
    assert board_js.count("function classifyLogEntry") == 1
    assert "function buildMatchMoments" in board_js
    assert "observeRecapFrame(tracker, list[i], infoList[i] || null)" in board_js
    assert "buildMatchReport" in board_js


# --- Glue: renderPostgameSheet renders the report (node DOM harness, the #1662 pattern) ---

_GLUE_PREAMBLE = r"""
const fs = require('fs');
const assert = require('assert');

class ClassList {
  constructor(el) { this.el = el; this.set = new Set(); }
  add(...names) { names.forEach((n) => n && this.set.add(n)); this.el._className = [...this.set].join(' '); }
  remove(...names) { names.forEach((n) => this.set.delete(n)); this.el._className = [...this.set].join(' '); }
  toggle(name, force) {
    if (force === undefined) force = !this.set.has(name);
    if (force) this.set.add(name); else this.set.delete(name);
    this.el._className = [...this.set].join(' ');
  }
  contains(name) { return this.set.has(name); }
}

class El {
  constructor(tag, id = '') {
    this.tagName = String(tag || 'DIV').toUpperCase();
    this.nodeType = 1;
    this.id = id;
    this.children = [];
    this.attrs = {};
    this.dataset = {};
    this.listeners = {};
    this.hidden = false;
    this.disabled = false;
    this._value = '';
    this.checked = false;
    this._text = '';
    this._className = '';
    this.classList = new ClassList(this);
    this.style = {};
    this.options = [];
  }
  set className(v) {
    this._className = String(v || '');
    this.classList.set = new Set(this._className.split(/\s+/).filter(Boolean));
  }
  get className() { return this._className; }
  set textContent(v) { this._text = v == null ? '' : String(v); this.children = []; }
  get textContent() {
    if (!this.children.length) return this._text;
    return this._text + this.children.map((c) => (typeof c === 'string' ? c : c.textContent)).join('');
  }
  set value(v) { this._value = v == null ? '' : String(v); }
  get value() {
    if (this.tagName === 'SELECT' && !this._value) {
      const opt = this.all().find((n) => n.tagName === 'OPTION');
      if (opt) return opt.value;
    }
    return this._value;
  }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
    if (k === 'id') this.id = String(v);
    if (k === 'class') this.className = String(v);
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  append(...nodes) {
    for (const n of nodes) {
      if (n == null) continue;
      if (typeof n === 'string' || n.nodeType === 3) {
        this.children.push(typeof n === 'string' ? n : n.textContent);
      } else {
        this.children.push(n);
        if (this.tagName === 'SELECT' && n.tagName === 'OPTION') this.options.push(n);
      }
    }
  }
  replaceChildren(...nodes) { this.children = []; this.options = []; this._text = ''; this.append(...nodes); }
  replaceWith() {}
  remove() {}
  addEventListener(k, f) { (this.listeners[k] ||= []).push(f); }
  removeEventListener() {}
  all() {
    const out = [this];
    for (const c of this.children) {
      if (c && typeof c !== 'string' && c.all) out.push(...c.all());
    }
    return out;
  }
  querySelectorAll(sel) {
    const nodes = this.all();
    if (sel.startsWith('.')) return nodes.filter((n) => n.classList.contains(sel.slice(1)));
    return nodes.filter((n) => n.tagName === sel.toUpperCase());
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest() { return null; }
  focus() {}
  getBoundingClientRect() { return { left: 0, right: 0, top: 0, bottom: 0, width: 0, height: 0 }; }
}

const registry = {};
for (const id of [
  'theme-toggle', 'game-select', 'sim-pill', 'game-info', 'concede-btn', 'delete-game',
  'rematch-btn', 'new-game', 'bridge-status', 'conn-status', 'sr-announce', 'replay-controls',
  'first', 'prev-turn', 'back', 'play', 'next', 'next-turn', 'turn-jump', 'skip', 'position',
  'replay-note', 'speed',
  'hold-confirm-wrap', 'hold-confirm-toggle',
  'pass-element', 'pass-once', 'pass-continue', 'pass-to-my-turn', 'pass-rule', 'where',
  'ff-status', 'replay-timeline', 'phase-bar', 'table-mode-bar', 'board-bar', 'table',
  'side', 'spectator-status', 'human-decision', 'combat-preview', 'now', 'own-combat',
  'postgame-sheet', 'recap-rail', 'stack-count', 'stack', 'log-search', 'log', 'decision-bar',
  'hand-dock', 'mana-stage-bar', 'hand-title', 'hand-summary', 'hand', 'preview',
  'board-menu', 'drag-ghost', 'board-links', 'modal', 'modal-box', 'toast', 'ticker',
  'director-panel', 'grudge-links', 'fx-canvas',
]) {
  registry[id] = new El(id === 'postgame-sheet' ? 'section' : 'div', id);
}
registry['postgame-sheet'].hidden = true;
for (const id of ['speed', 'game-select', 'turn-jump']) {
  registry[id] = new El('select', id);
}
for (const id of ['skip', 'hold-confirm-toggle']) {
  registry[id] = new El('input', id);
}
registry['skip'].checked = true;
registry['hold-confirm-toggle'].checked = true;

const document = {
  getElementById: (id) => registry[id] || null,
  createElement: (tag) => new El(tag),
  createTextNode: (text) => ({ nodeType: 3, textContent: String(text) }),
  addEventListener() {},
  querySelectorAll: () => [],
  querySelector: () => null,
  body: new El('body'),
  documentElement: new El('html'),
  activeElement: null,
};

const memStore = new Map();
const localStorage = {
  getItem: (k) => (memStore.has(k) ? memStore.get(k) : null),
  setItem: (k, v) => { memStore.set(k, String(v)); },
  removeItem: (k) => { memStore.delete(k); },
};
const window = { localStorage, addEventListener() {}, matchMedia: () => ({ matches: false, addEventListener() {} }), location: { search: '', pathname: '/partie.html' }, innerWidth: 1280 };

const fetchStub = async () => ({ ok: true, json: async () => ({}) });

const files = ['ui.js', 'commander.js', 'turn_bar.js', 'board_ux.js', 'vorspulen.js', 'boardclick.js', 'replay.js', 'play_p1a.js', 'follow.js', 'snapshot_store.js', 'cohort.js', 'partie.js'];
let src = files.map((f) => fs.readFileSync(f, 'utf8')).join('\n;\n');
src = src.replace(/\nstart\(\);\s*$/, '\n');
const make = new Function(
  'document', 'window', 'location', 'history', 'fetch', 'localStorage', 'sessionStorage', 'setTimeout', 'clearTimeout', 'requestAnimationFrame',
  src + '\n;return { state, renderPostgameSheet, openGame, adoptPendingDecision, commanderRows };'
);
const page = make(document, window, window.location, { replaceState() {} }, fetchStub, localStorage, { getItem: () => null, removeItem() {} }, () => 0, () => {}, () => 0);

const playerRow = (seat, life, lost = false) => ({
  seat, life, lost, poison: 0, battlefield: [], hand: [], hand_count: 7,
  graveyard: [], exile: [], command: [],
});
const frame = (over) => Object.assign({
  turn: 5, phase: 'precombat_main', step: 'precombat_main', active_seat: 0, seat: 0,
  decision_class: 'priority', chosen: [], prompt: '', stack: [],
  players: [playerRow(0, 40), playerRow(1, 40)],
}, over);
const frames = [
  frame({ turn: 5, seat: 0, chosen: ['Cast Chulane, Teller of Tales'] }),
  frame({ turn: 6, seat: 1, chosen: ['Cast Counterspell'], stack: ['A', 'B', 'C'] }),
  frame({ turn: 6, seat: 0, chosen: [], stack: [] }),
  frame({ turn: 7, seat: 0, chosen: [], players: [playerRow(0, 40), playerRow(1, 0, true)] }),
];
const summary = {
  game_id: 'g1', data_class: 'PLAYED_GAME', status: 'finished', finished: true,
  outcome: 'won', winner_seats: [0], seed: 7, deck_id: 'chulane', revision_id: 'chulane@rev1',
  bridge_jar_sha256: 'b'.repeat(64), bridge_qualification_state: 'ALIGNED',
  table_seats: [
    { seat: 0, deck_id: 'chulane', commanders: ['Chulane, Teller of Tales'], pilot: 'human' },
    { seat: 1, deck_id: 'opp', commanders: ['Kaervek'], pilot: 'ai' },
  ],
  cards_drawn: [], cards_cast: [], cards_left_in_hand: [], human_clicks: 5,
  duration_seconds: 600, total_turns: 7, notes: [],
};
const END = {
  0: { commanders: [{ name: 'Chulane, Teller of Tales', casts: 1 }],
       received: [{ fromSeat: 1, fromName: 'Kaervek', total: 7 }] },
  1: { commanders: [{ name: 'Kaervek', casts: 2 }],
       received: [{ fromSeat: 0, fromName: 'Chulane, Teller of Tales', total: 21 }] },
};
"""


def _glue(script_body: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    proc = subprocess.run(
        [node, "-e", _GLUE_PREAMBLE + script_body],
        capture_output=True,
        text=True,
        cwd=STATIC,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def test_match_report_glue_live_seen_full_report() -> None:
    out = _glue(
        r"""
page.state.gameId = 'g1';
page.state.running = false;
page.state.result = { status: 'finished', winner_seats: [0] };
page.state.frames = frames;
page.state.facts = { 'Chulane, Teller of Tales': {}, 'Counterspell': {}, 'Kaervek': {} };
page.state.liveCommanders = END;
page.state.liveCommandersGameId = 'g1';
const sheet = registry['postgame-sheet'];
page.renderPostgameSheet(summary, sheet);
const text = sheet.textContent;
const jumpButtons = sheet.querySelectorAll('.match-moment-jump');
// Click the elimination moment's jump button: it must land on the flip frame (3)
// and drop the full-view class so the table is visible again.
let indexAfterJump = null;
let reportClassAfterJump = null;
for (const btn of jumpButtons) {
  const holder = sheet.all().find((n) => n.classList && n.classList.contains('match-moment') && n.all().includes(btn));
  if (holder && holder.textContent.includes('Elimination')) {
    for (const fn of btn.listeners.click || []) fn({});
    indexAfterJump = page.state.index;
    reportClassAfterJump = sheet.classList.contains('match-report');
  }
}
let indexAfterCastJump = null;
for (const btn of jumpButtons) {
  const holder = sheet.all().find((n) => n.classList && n.classList.contains('match-moment') && n.all().includes(btn));
  if (holder && holder.textContent.includes('First commander cast')) {
    for (const fn of btn.listeners.click || []) fn({});
    indexAfterCastJump = page.state.index;
  }
}
console.log(JSON.stringify({
  hidden: sheet.hidden,
  reportClass: sheet.classList.contains('match-report') || reportClassAfterJump,
  hasWinner: text.includes('Winner'),
  hasStageName: text.includes('Chulane, Teller of Tales'),
  hasBalance: text.includes('End balance'),
  hasTaken: text.includes('7 from Kaervek (Seat 2)'),
  hasDealt: text.includes('21 to Seat 2 (Chulane, Teller of Tales)'),
  hasElimination: text.includes('Out #1 · Turn 7'),
  hasArchEnemy: text.includes('Arch-enemy of the game: Chulane, Teller of Tales (Seat 1) dealt 21 commander damage to Seat 2.'),
  hasMoments: text.includes('Key moments'),
  hasFirstCast: text.includes('First commander cast'),
  hasLargestStack: text.includes('Largest stack · 3 on the stack'),
  jumpCount: jumpButtons.length,
  indexAfterJump,
  indexAfterCastJump,
  reportClassAfterJump,
}));
"""
    )
    assert out["hidden"] is False
    assert out["hasWinner"] is True
    assert out["hasStageName"] is True
    assert out["hasBalance"] is True
    assert out["hasTaken"] is True
    assert out["hasDealt"] is True
    assert out["hasElimination"] is True
    assert out["hasArchEnemy"] is True
    assert out["hasMoments"] is True
    assert out["hasFirstCast"] is True
    assert out["hasLargestStack"] is True
    # Four moments, four jumps: first commander cast, the stack clash, the
    # elimination recap the #1951 tracker emits for the flip frame itself, and
    # the elimination moment — the last two share the flip frame as target.
    assert out["jumpCount"] == 4
    # The elimination jump lands exactly on the flip frame and closes the full view.
    assert out["indexAfterJump"] == 3
    assert out["reportClassAfterJump"] is False
    # The first-cast jump lands on frame 0. This is the pin that discriminates
    # an off-by-one jump target: go() clamps to the last frame, so the
    # elimination target (the last frame) cannot tell index from index + 1.
    assert out["indexAfterCastJump"] == 0


def test_match_report_glue_loaded_from_list_not_recorded() -> None:
    out = _glue(
        r"""
page.state.gameId = 'g1';
page.state.running = false;
page.state.result = { status: 'finished', winner_seats: [0] };
page.state.frames = frames;
page.state.facts = { 'Chulane, Teller of Tales': {}, 'Counterspell': {}, 'Kaervek': {} };
// Never watched live: no frozen commander end state for this game.
page.state.liveCommanders = null;
page.state.liveCommandersGameId = null;
const sheet = registry['postgame-sheet'];
page.renderPostgameSheet(summary, sheet);
const text = sheet.textContent;
console.log(JSON.stringify({
  hasBalance: text.includes('End balance'),
  notRecordedCount: text.split('not recorded').length - 1,
  hasArchEnemy: text.includes('Arch-enemy'),
  hasElimination: text.includes('Out #1 · Turn 7'),
}));
"""
    )
    assert out["hasBalance"] is True
    # Taken and dealt columns both fall back to the honest unknown.
    assert out["notRecordedCount"] >= 2
    # No arch-enemy line without the commander end state.
    assert out["hasArchEnemy"] is False
    # The elimination order still comes from the recorded frames alone.
    assert out["hasElimination"] is True


def test_match_arch_enemy_tie_break_total_then_from_seat_then_to_seat() -> None:
    out = _node_json(
        _PREAMBLE
        + r"""
// Three pairs tied at 10: the iteration reaches them in target-seat order
// (2 -> 0 first, then 0 -> 1, then 1 -> 2), so only the documented tie-break
// (total, then lowest dealer seat, then lowest target seat) picks seat 0
// dealing to seat 1 — a first-wins scan would keep 2 -> 0, a last-wins scan
// would end at 1 -> 2.
const tieAll = {
  0: { commanders: [], received: [{ fromSeat: 2, fromName: "Two", total: 10 }] },
  1: { commanders: [], received: [{ fromSeat: 0, fromName: "Zero", total: 10 }] },
  2: { commanders: [], received: [{ fromSeat: 1, fromName: "One", total: 10 }] },
};
// One dealer, two targets tied: the lowest target seat wins.
const tieSameDealer = {
  1: { commanders: [], received: [{ fromSeat: 0, fromName: "Zero", total: 12 }] },
  2: { commanders: [], received: [{ fromSeat: 0, fromName: "Zero", total: 12 }] },
};
// A higher total beats the tie-break order.
const totalWins = {
  0: { commanders: [], received: [{ fromSeat: 1, fromName: "One", total: 9 }] },
  1: { commanders: [], received: [{ fromSeat: 0, fromName: "Zero", total: 8 }] },
};
// No pair above zero: no arch-enemy at all.
const zeroOnly = {
  0: { commanders: [], received: [{ fromSeat: 1, fromName: "One", total: 0 }] },
};
console.log(JSON.stringify({
  tieAll: StudioBoardUX.matchArchEnemy(tieAll),
  tieSameDealer: StudioBoardUX.matchArchEnemy(tieSameDealer),
  totalWins: StudioBoardUX.matchArchEnemy(totalWins),
  zeroOnly: StudioBoardUX.matchArchEnemy(zeroOnly),
  noEnd: StudioBoardUX.matchArchEnemy(null),
}));
"""
    )
    assert out["tieAll"] == {"fromSeat": 0, "toSeat": 1, "fromName": "Zero", "total": 10}
    assert out["tieSameDealer"] == {
        "fromSeat": 0,
        "toSeat": 1,
        "fromName": "Zero",
        "total": 12,
    }
    assert out["totalWins"] == {"fromSeat": 1, "toSeat": 0, "fromName": "One", "total": 9}
    assert out["zeroOnly"] is None
    assert out["noEnd"] is None


def test_match_report_glue_draw_shows_no_winner_stage() -> None:
    out = _glue(
        r"""
page.state.gameId = 'g1';
page.state.running = false;
page.state.result = { status: 'finished', winner_seats: [] };
page.state.frames = frames;
page.state.facts = { 'Chulane, Teller of Tales': {}, 'Counterspell': {}, 'Kaervek': {} };
page.state.liveCommanders = END;
page.state.liveCommandersGameId = 'g1';
const drawSummary = Object.assign({}, summary, { outcome: 'draw', winner_seats: [] });
const sheet = registry['postgame-sheet'];
page.renderPostgameSheet(drawSummary, sheet);
const text = sheet.textContent;
console.log(JSON.stringify({
  hasDraw: text.includes('Draw — no winner'),
  hasWinnerLabel: text.includes('Winner'),
  stageArt: sheet.querySelectorAll('.match-stage-art').length,
  stageNames: sheet.querySelectorAll('.match-stage-name').map((n) => n.textContent),
  hasBalance: text.includes('End balance'),
  hasArchEnemy: text.includes('Arch-enemy of the game'),
}));
"""
    )
    # A draw renders the honest result line: no winner label and no winner art.
    assert out["hasDraw"] is True
    assert out["hasWinnerLabel"] is False
    assert out["stageArt"] == 0
    assert out["stageNames"] == ["Draw — no winner"]
    # The rest of the report is unchanged by the draw.
    assert out["hasBalance"] is True
    assert out["hasArchEnemy"] is True


def test_match_report_glue_unresolvable_commander_status_stays_not_recorded() -> None:
    out = _glue(
        r"""
page.state.gameId = 'g1';
page.state.running = false;
page.state.result = { status: 'finished', winner_seats: [0] };
page.state.frames = frames;
page.state.facts = { 'Chulane, Teller of Tales': {}, 'Counterspell': {}, 'Kaervek': {} };
// The engine published a commander status, but no entry's owner is a player
// of this game: nothing in it resolves to a seat at this table.
const ghostState = {
  players: [{ player_id: 'p1', seat: 0 }, { player_id: 'p2', seat: 1 }],
  commander_status: [
    { owner_id: 'ghost', name: 'Ghost', casts_from_command: 2,
      commander_damage_to_player: [{ player_id: 'p1', total: 9 }] },
  ],
};
const ghostRows = page.commanderRows(ghostState);
page.adoptPendingDecision({ decision_id: 'd1', decision_class: 'priority', seat: 0, pilot_state: ghostState });
const frozenAfterGhost = page.state.liveCommanders;
const sheet = registry['postgame-sheet'];
page.renderPostgameSheet(summary, sheet);
const text = sheet.textContent;
// Control: a status that does resolve still freezes, so the null above is
// the unresolvable status speaking, not a broken freeze path.
const realState = {
  players: [{ player_id: 'p1', seat: 0 }, { player_id: 'p2', seat: 1 }],
  commander_status: [
    { owner_id: 'p1', name: 'Chulane, Teller of Tales', casts_from_command: 1,
      commander_damage_to_player: [{ player_id: 'p2', total: 7 }] },
  ],
};
page.adoptPendingDecision({ decision_id: 'd2', decision_class: 'priority', seat: 0, pilot_state: realState });
console.log(JSON.stringify({
  ghostRows,
  frozenAfterGhost,
  notRecordedCount: text.split('not recorded').length - 1,
  hasArchEnemy: text.includes('Arch-enemy'),
  frozenAfterReal: page.state.liveCommanders,
}));
"""
    )
    # No resolvable seat: commanderRows says unknown (null), nothing freezes,
    # and the report keeps the honest "not recorded" instead of "none".
    assert out["ghostRows"] is None
    assert out["frozenAfterGhost"] is None
    assert out["notRecordedCount"] >= 2
    assert out["hasArchEnemy"] is False
    assert out["frozenAfterReal"] == {
        "0": {
            "commanders": [{"name": "Chulane, Teller of Tales", "casts": 1}],
            "received": [],
        },
        "1": {
            "commanders": [],
            "received": [{"fromSeat": 0, "fromName": "Chulane, Teller of Tales", "total": 7}],
        },
    }


def test_match_report_glue_open_game_drops_the_live_freeze() -> None:
    out = _glue(
        r"""
(async () => {
  page.state.gameId = 'g1';
  page.state.liveCommanders = END;
  page.state.liveCommandersGameId = 'g1';
  // The harness fetch stub cannot serve a real game page, so the load after
  // the reset cannot finish — the reset itself runs first and is what this
  // pin is about: opening a game starts from no frozen commander end state.
  try { await page.openGame('g1'); } catch (error) { /* the stub load cannot finish */ }
  console.log(JSON.stringify({
    liveCommanders: page.state.liveCommanders,
    liveCommandersGameId: page.state.liveCommandersGameId,
  }));
})();
"""
    )
    assert out["liveCommanders"] is None
    assert out["liveCommandersGameId"] is None
