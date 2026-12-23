"""Tests for Bold-UX tranche A (X1 loading system + P1 error faces).

The shared error taxonomy in ui.js speaks plain English, keeps every diagnostic
(class, diagnostics hash, raw output) inside the always-present collapsible
details, and never invents a mapping for an unknown failure class. The partie
connection banner shows at the shipped poll-failure threshold with a live
failure count, and the engine-start busy views claim no phases the start
request never reports.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"

_PRELUDE = """
const fs = require('fs');
const path = require('path');
const staticDir = __STATIC__;
const windowObj = {};
const storage = new Map();
global.window = windowObj;
global.localStorage = { getItem: (k) => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, v) };
const intervals = [];
global.setInterval = (fn, ms) => { intervals.push(fn); return intervals.length; };
global.clearInterval = () => {};
function mkNode(tag) {
  const classes = new Set();
  const attrs = {};
  const node = {
    tag,
    nodeType: 1,
    tagName: String(tag).toUpperCase(),
    children: [],
    attrs,
    disabled: false,
    isConnected: true,
    _text: '',
    classList: {
      add: (c) => classes.add(c),
      remove: (c) => classes.delete(c),
      has: (c) => classes.has(c),
    },
    hasAttribute(k) { return k in attrs; },
    setAttribute(k, v) { attrs[k] = String(v); },
    removeAttribute(k) { delete attrs[k]; },
    getAttribute(k) { return attrs[k] ?? null; },
    addEventListener() {},
    append(...args) {
      for (const a of args) {
        if (Array.isArray(a)) this.children.push(...a);
        else if (a !== null && a !== undefined && a !== false) this.children.push(a);
      }
    },
    replaceChildren(...args) { this.children = args; },
    get textContent() {
      if (this._text) return this._text;
      return this.children.map((c) => (typeof c === 'object' && c !== null ? c.textContent : String(c))).join('');
    },
    set textContent(v) { this._text = String(v); this.children = []; },
  };
  Object.defineProperty(node, 'className', {
    get() { return [...classes].join(' '); },
    set(v) { classes.clear(); String(v).split(/\\s+/).filter(Boolean).forEach((c) => classes.add(c)); },
  });
  return node;
}
global.document = {
  documentElement: { dataset: {}, lang: 'en', setAttribute: () => {} },
  addEventListener: () => {},
  getElementById: () => null,
  createTextNode: (t) => String(t),
  createElement: mkNode,
};
const uiCode = fs.readFileSync(path.join(staticDir, 'ui.js'), 'utf8');
const StudioUI = new Function('window', 'document', 'localStorage', uiCode + '; return StudioUI;')(windowObj, global.document, global.localStorage);
function allText(node) {
  if (node === null || node === undefined) return '';
  if (typeof node !== 'object') return String(node);
  const own = node._text || '';
  return own + (node.children || []).map(allText).join(' ');
}
function findAll(node, pred, out = []) {
  if (!node || typeof node !== 'object') return out;
  if (pred(node)) out.push(node);
  for (const child of node.children || []) findAll(child, pred, out);
  return out;
}
"""


def _run_node(body: str) -> dict:
    node = shutil.which("node")
    assert node is not None
    script = (_PRELUDE + body).replace("__STATIC__", json.dumps(str(STATIC)))
    raw = subprocess.check_output([node, "-e", script], text=True)
    return json.loads(raw)


def test_error_taxonomy_maps_classes_and_keeps_diagnostics_in_details() -> None:
    out = _run_node(
        """
const specs = {
  bridge: StudioUI.classifyError({
    status: 'failed',
    failure_class: 'BRIDGE_ERROR',
    failure_message: 'ENGINE_FAILURE [BRIDGE_ERROR] (diagnostics sha256:abcdef1234567890abcdef)',
  }, { context: 'game' }),
  decisionTimeout: StudioUI.classifyError({ failure_class: 'DECISION_TIMEOUT' }, { context: 'game' }),
  bridgeTimeoutBatch: StudioUI.classifyError({ failure_class: 'BRIDGE_TIMEOUT' }, { context: 'batch' }),
  startFailedGame: StudioUI.classifyError({
    failure_class: 'start_failed',
    stdout: 'Traceback (most recent call last):\\n  File "/secret/play.py", line 3',
  }, { context: 'game' }),
  startFailedStart: StudioUI.classifyError({ failure_class: 'start_failed' }, { context: 'start' }),
  network: StudioUI.classifyError(new Error('Failed to fetch')),
  networkData: StudioUI.classifyError(new Error('Failed to fetch'), { context: 'data' }),
  cancelled: StudioUI.classifyError({ status: 'cancelled' }),
  validation: StudioUI.classifyError({ failure_message: 'Ungültiges Commander-Deck: 99 von 100 Karten' }),
  unclean: StudioUI.classifyError({
    game_reached_engine_end: true, shutdown_disposition: 'forced_kill', uncredited_winner_seats: [1],
  }, { context: 'game' }),
  unknownClass: StudioUI.classifyError({ failure_class: 'SOMETHING_NEW', failure_message: 'boom' }),
  empty: StudioUI.classifyError({}),
};
console.log(JSON.stringify(specs));
"""
    )
    bridge = out["bridge"]
    assert bridge["code"] == "BRIDGE_ERROR"
    assert "sha256" not in bridge["sentence"]
    assert "ENGINE_FAILURE" not in bridge["sentence"]
    assert "Code: BRIDGE_ERROR" in bridge["details"]
    assert "Diagnostics sha256: abcdef1234567890abcdef" in bridge["details"]
    assert [s["label"] for s in bridge["nextSteps"]] == [
        "Start a new game",
        "Delete this game",
        "Back to the game list",
    ]

    assert out["decisionTimeout"]["code"] == "DECISION_TIMEOUT"
    assert out["decisionTimeout"]["title"] == "Decision time limit reached"

    batch_timeout = out["bridgeTimeoutBatch"]
    assert batch_timeout["code"] == "BRIDGE_TIMEOUT"
    assert "win rate" in batch_timeout["consequence"]
    assert batch_timeout["nextSteps"][0]["label"] == "Try again"

    start_game = out["startFailedGame"]
    assert start_game["code"] == "START_FAILED"
    assert "Traceback" not in start_game["sentence"]
    assert "Traceback" in start_game["details"]
    assert "/secret/play.py" not in start_game["sentence"]
    assert "deleteGame" in [s["action"] for s in start_game["nextSteps"]]
    start_start = out["startFailedStart"]
    assert start_start["code"] == "START_FAILED"
    assert "deleteGame" not in [s["action"] for s in start_start["nextSteps"]]
    assert start_start["nextSteps"][0]["label"] == "Check the deck in the builder"

    assert out["network"]["code"] == "NETWORK"
    assert out["network"]["title"] == "Connection to the Studio lost"
    # A generic surface (data page) gets the retry step only — no game actions leak into it.
    assert [s["action"] for s in out["networkData"]["nextSteps"]] == ["retry"]

    assert out["cancelled"]["code"] == "CANCELLED"
    assert out["cancelled"]["title"] == "Run cancelled"

    validation = out["validation"]
    assert validation["code"] == "VALIDATION"
    assert "Code: VALIDATION" in validation["details"]

    unclean = out["unclean"]
    assert unclean["code"] == "UNCLEAN_SHUTDOWN"
    assert "Seat 2" in unclean["sentence"]
    assert "Sitz" not in unclean["sentence"]
    assert "shutdown_disposition: forced_kill" in unclean["details"]

    # Unknown classes are named in the details, never mapped to an invented sentence.
    unknown = out["unknownClass"]
    assert unknown["code"] == "SOMETHING_NEW"
    assert unknown["title"] == "Action did not finish"
    assert "Code: SOMETHING_NEW" in unknown["details"]
    assert "SOMETHING_NEW" not in unknown["sentence"]

    assert out["empty"]["code"] == "UNKNOWN"
    assert out["empty"]["details"] == "Code: UNKNOWN"

    for name, spec in out.items():
        assert spec["details"], f"{name}: details must always be present"
        assert "Traceback" not in spec["sentence"], name
        assert "sha256" not in spec["sentence"], name


def test_render_error_card_always_renders_details() -> None:
    out = _run_node(
        """
const card = StudioUI.renderErrorCard(
  StudioUI.classifyError({
    failure_class: 'BRIDGE_ERROR',
    failure_message: 'ENGINE_FAILURE (diagnostics sha256:abcdef1234567890abcdef)',
  }, { context: 'game' }),
  { newGame: () => {}, deleteGame: () => {}, gamesList: () => {} }
);
const detailsOf = (root) => findAll(root, (n) => n.tag === 'details').map((d) => allText(d));
const buttonsOf = (root) => findAll(root, (n) => n.tag === 'button').map((b) => allText(b).trim());
const custom = StudioUI.renderErrorCard({ code: 'CUSTOM', title: 'T', sentence: 'S', nextSteps: [] }, {});
const bare = StudioUI.renderErrorCard({ title: 'T', sentence: 'S' }, {});
const noHandler = StudioUI.renderErrorCard(
  StudioUI.classifyError({ failure_class: 'BRIDGE_ERROR' }, { context: 'game' }),
  { newGame: () => {}, gamesList: () => {} }
);
console.log(JSON.stringify({
  cardDetails: detailsOf(card),
  cardButtons: buttonsOf(card),
  customDetails: detailsOf(custom),
  bareDetails: detailsOf(bare),
  noHandlerButtons: buttonsOf(noHandler),
  pill: findAll(card, (n) => n.className && n.className.includes('pill')).map((p) => allText(p).trim()),
}));
"""
    )
    assert len(out["cardDetails"]) == 1
    assert "Technical details" in out["cardDetails"][0]
    assert "Code: BRIDGE_ERROR" in out["cardDetails"][0]
    assert "Diagnostics sha256: abcdef1234567890abcdef" in out["cardDetails"][0]
    assert "Delete this game" in out["cardButtons"]
    assert out["pill"] == ["Error"]
    # A hand-built spec without details still renders the collapsible with its code.
    assert len(out["customDetails"]) == 1
    assert "Code: CUSTOM" in out["customDetails"][0]
    # And a spec without any diagnostics says so honestly instead of hiding the details.
    assert len(out["bareDetails"]) == 1
    assert "No further diagnostics were reported." in out["bareDetails"][0]
    # Steps without a handler are not rendered (no dead buttons).
    assert "Delete this game" not in out["noHandlerButtons"]


def test_connection_banner_threshold_and_live_count() -> None:
    partie = (STATIC / "partie.js").read_text(encoding="utf-8")
    match = re.search(r"const POLL_FAILURES_BEFORE_BANNER = (\d+);", partie)
    assert match is not None
    threshold = int(match.group(1))
    # The plan asks for a banner after ~3 failed polls (instead of the former 25);
    # the shipped threshold sits in that band.
    assert 2 <= threshold <= 3
    out = _run_node(
        """
const partieCode = fs.readFileSync(path.join(staticDir, 'partie.js'), 'utf8');
function grab(src, name) {
  const start = src.indexOf('function ' + name + '(');
  let i = src.indexOf('{', start), depth = 0;
  for (; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}') { depth--; if (depth === 0) return src.slice(start, i + 1); }
  }
  throw new Error(name);
}
function mkEl(tag, attrs, ...children) {
  const flat = children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false);
  return { tag, attrs: attrs || {}, children: flat, className: (attrs && attrs.class) || '' };
}
const connEl = { hidden: true, children: [], replaceChildren(...args) { this.children = args; } };
const connState = { gameId: 'g-1', pollFailures: 0, running: true };
const showConn = new Function('StudioUI', 'h', '$', 'state', 'loadMore', 'listGames', 'render', 'follow', 'toast', 'formatPlayError', 'POLL_FAILURES_BEFORE_BANNER',
  grab(partieCode, 'showConnectionLost') + '; return showConnectionLost;'
)(StudioUI, mkEl, (id) => (id === 'conn-status' ? connEl : null), connState,
  async () => {}, async () => {}, () => {}, () => {}, () => {}, (e) => String(e), __THRESHOLD__);
showConn(__THRESHOLD__ - 1, 'Failed to fetch');
const hiddenBelow = connEl.hidden;
showConn(__THRESHOLD__, 'Failed to fetch');
const bannerText = allText(connEl);
const buttons = findAll(connEl, (n) => n.tag === 'button').map((b) => allText(b).trim());
const details = findAll(connEl, (n) => n.tag === 'details').map((d) => allText(d));
console.log(JSON.stringify({ hiddenBelow, hiddenAt: connEl.hidden, bannerText, buttons, details }));
""".replace("__THRESHOLD__", str(threshold))
    )
    assert out["hiddenBelow"] is True
    assert out["hiddenAt"] is False
    assert "Connection to the Studio lost" in out["bannerText"]
    assert f"{threshold} checks in a row failed" in out["bannerText"]
    assert out["buttons"] == ["Reconnect", "Back to the game list"]
    assert len(out["details"]) == 1
    assert "Technical details" in out["details"][0]
    assert "Failed to fetch" in out["details"][0]


def test_skeleton_and_busy_view_carry_no_fake_progress() -> None:
    out = _run_node(
        """
const skel = StudioUI.skeleton(3);
const busy = StudioUI.createBusyView({ title: 'Working', lines: 2 });
busy.setStage('Real step');
const busyText = allText(busy.el);
const fill = findAll(busy.el, (n) => n.className && n.className.includes('busy-bar-fill'));
console.log(JSON.stringify({
  skelClass: skel.className,
  skelLines: skel.children.length,
  skelLineClasses: skel.children.map((c) => c.className),
  busyText,
  fillCount: fill.length,
}));
"""
    )
    assert out["skelClass"] == "skeleton-box"
    assert out["skelLines"] == 3
    assert out["skelLineClasses"] == ["skeleton"] * 3
    assert "Working" in out["busyText"]
    assert "Real step" in out["busyText"]
    # Indeterminate only: the busy view never prints a percentage or a fraction done.
    assert "%" not in out["busyText"]
    assert out["fillCount"] == 1


def test_engine_start_views_claim_no_unreported_phases() -> None:
    partie = (STATIC / "partie.js").read_text(encoding="utf-8")
    # The former time-guessed stage claims are gone: the start request reports no phases.
    assert "Decks werden geladen, geprüft und gemischt" not in partie
    assert "Starthände und erste Priorität werden vorbereitet" not in partie
    assert "Java-Prozess und Brücke werden initialisiert" not in partie
    assert "Loading, checking and shuffling the decks" not in partie
    assert "Preparing opening hands and first priority" not in partie
    assert "Initializing the Java process and the bridge" not in partie
    assert "The table appears as soon as the first decision is available" in partie
    # The lobby says only that the engine starts, and frees its button again when the start fails.
    lobby = (STATIC / "spielen.js").read_text(encoding="utf-8")
    assert "The engine starts" in lobby and "busy = false; drawStart();" in lobby
    assert "Loading" not in lobby and "Initializing" not in lobby
    # The result error card wires the delete step to the page's own delete flow.
    assert "deleteGame:" in partie and '$("delete-game")' in partie


def test_daten_sections_use_the_shared_error_face() -> None:
    daten = (STATIC / "daten.js").read_text(encoding="utf-8")
    assert "renderErrorCard" in daten
    assert 'context: "data"' in daten
    assert "showSectionError(id, err)" in daten


def test_bridge_start_failed_has_its_own_explicit_face() -> None:
    out = _run_node(
        """
const specs = {
  game: StudioUI.classifyError({
    status: 'failed',
    failure_class: 'BRIDGE_START_FAILED',
    failure_message: 'BRIDGE_START_FAILED (diagnostics sha256:0123456789abcdef0123)',
  }, { context: 'game' }),
  batch: StudioUI.classifyError({ failure_class: 'BRIDGE_START_FAILED' }, { context: 'batch' }),
  start: StudioUI.classifyError({ failure_class: 'BRIDGE_START_FAILED' }, { context: 'start' }),
};
console.log(JSON.stringify(specs));
"""
    )
    game = out["game"]
    # The explicit taxonomy entry wins: the public code is named as itself instead of
    # being folded into START_FAILED by the substring accident ("BRIDGE_START_FAILED"
    # contains "START_FAILED").
    assert game["code"] == "BRIDGE_START_FAILED"
    assert game["title"] == "Engine could not be started"
    # The face blames the engine start, never the deck — the accidental START_FAILED
    # sentence named a not-exactly-100-cards deck as a common cause.
    assert "could not be started" in game["sentence"]
    assert "100 cards" not in game["sentence"]
    assert "Code: BRIDGE_START_FAILED" in game["details"]
    assert "Diagnostics sha256: 0123456789abcdef0123" in game["details"]
    # Same recovery steps as the other bridge faces: fresh start, delete, back to the list.
    assert [s["label"] for s in game["nextSteps"]] == [
        "Start a new game",
        "Delete this game",
        "Back to the game list",
    ]
    batch = out["batch"]
    assert batch["code"] == "BRIDGE_START_FAILED"
    assert batch["nextSteps"][0]["label"] == "Restart the series"
    start = out["start"]
    assert start["code"] == "BRIDGE_START_FAILED"
    assert "deleteGame" not in [s["action"] for s in start["nextSteps"]]
