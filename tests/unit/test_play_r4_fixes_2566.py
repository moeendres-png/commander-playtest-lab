"""Regression tests for PLAY review findings R4-01..R4-08 and R4-10..R4-16 (#2566)."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from commander_lab.studio import games, play
from commander_lab.studio.web import create_app
from tests.unit.test_human_seat_play_1169 import (
    _FakeInteractiveClient,
    _make_deck,
    _pilot_state,
    _start_fake_session,
    _wait_finished,
    _wait_for_pending,
)

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"


def _node_json(script: str, static_dir: Path = STATIC) -> dict[str, object]:
    preamble = f"const STATIC = {json.dumps(str(static_dir))};\n"
    proc = subprocess.run(
        ["node", "-e", preamble + script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"node failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


def test_r4_01_multi_option_hand_and_tray_open_menu_never_first_option() -> None:
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const StudioHandUX = require(path.join(STATIC, "hand_ux.js"));
const StudioDragTargetUX = require(path.join(STATIC, "drag_target_ux.js"));

const facts = {
  "Ketria Triome": { type_line: "Land — Forest Island Mountain", mana_cost: "", oracle_text: "Cycling {3}" }
};
const frame = {
  turn: 4,
  step: "precombat_main",
  phase: "precombat_main",
  active_seat: 0,
  stack: [],
  players: [{ seat: 0, hand: ["Ketria Triome"], hand_ids: ["tri-1"], graveyard: [], graveyard_ids: [], exile: ["Triome Exile"], exile_ids: ["ex-1"], battlefield: [], command: [], command_ids: [] }]
};
for (const order of [
  [
    { option_id: "cyc", option_type: "activated_ability", label: "Cycling {3}", metadata: { source_object_id: "tri-1" } },
    { option_id: "land", option_type: "play_land", label: "Play Ketria Triome", metadata: { source_object_id: "tri-1" } }
  ],
  [
    { option_id: "land", option_type: "play_land", label: "Play Ketria Triome", metadata: { source_object_id: "tri-1" } },
    { option_id: "cyc", option_type: "activated_ability", label: "Cycling {3}", metadata: { source_object_id: "tri-1" } }
  ]
]) {
  const pending = { decision_id: "dec-1", decision_class: "priority", seat: 0, legal_options: order };
  const [info] = StudioHandUX.classifyHandCards(["Ketria Triome"], ["tri-1"], {
    pendingDecision: pending, frame, handSeat: 0, humanSeats: [0], facts
  });
  assert.strictEqual(info.actionKind, "multiple");
  assert.strictEqual(info.primaryOptionId, null);
  assert.deepStrictEqual(info.optionIds, order.map((o) => o.option_id));
  assert.strictEqual(info.badgeLabel, "2 actions");

  const drag = StudioDragTargetUX.classifyHandDrag(info, pending, true, false, false);
  assert.strictEqual(drag.draggable, true);
  assert.strictEqual(drag.actionKind, "multiple");
  assert.strictEqual(drag.primaryOptionId, null);
  assert.deepStrictEqual(drag.optionIds, order.map((o) => o.option_id));

  // Verify onHandCardActivate in partie.js opens menu instead of submitting.
  const partieSrc = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
  const start = partieSrc.indexOf("function menuOptionsForIds(");
  const end = partieSrc.indexOf("function sendBoardOption(");
  const actStart = partieSrc.indexOf("function onHandCardActivate(");
  const actEnd = partieSrc.indexOf("// Near-hand dock");
  const calls = { menus: [], submits: [], toasts: [] };
  const ctx = {
    state: { pendingDecision: pending, click: { decisionId: "dec-1" }, stagedHand: null },
    offeredOption: (id) => pending.legal_options.find((o) => String(o.option_id) === String(id)) || null,
    openBoardMenu: (anchor, result, key, title) => calls.menus.push({ result, key, title }),
    submitHumanChoice: (body) => calls.submits.push(body),
    toast: (msg) => calls.toasts.push(msg),
    render: () => {},
  };
  vm.createContext(ctx);
  vm.runInContext(partieSrc.slice(start, end) + "\n" + partieSrc.slice(actStart, actEnd), ctx);
  ctx.onHandCardActivate(info, true, null);
  assert.strictEqual(calls.submits.length, 0);
  assert.strictEqual(calls.menus.length, 1);
  assert.strictEqual(
    JSON.stringify(calls.menus[0].result.options.map((o) => o.optionId)),
    JSON.stringify(order.map((o) => o.option_id))
  );
  // Capture onPick and ensure stale decision_id or submitting=true cannot submit.
  let capturedPick = null;
  ctx.openBoardMenu = (_a, _r, _k, _t, onPick) => { capturedPick = onPick; };
  ctx.onHandCardActivate(info, true, null);
  assert.strictEqual(typeof capturedPick, "function");
  ctx.state.submitting = true;
  capturedPick(order[0].option_id);
  assert.strictEqual(calls.submits.length, 0);
  ctx.state.submitting = false;
  ctx.state.pendingDecision = { ...pending, decision_id: "dec-2" };
  capturedPick(order[0].option_id);
  assert.strictEqual(calls.submits.length, 0);
}

// Castable tray with 2 options clears primaryOptionId too.
const dock = StudioHandUX.buildNearHandDock(
  frame.players[0],
  [
    { option_id: "ex-a", option_type: "cast_spell", label: "Cast A", metadata: { source_object_id: "ex-1" } },
    { option_id: "ex-b", option_type: "activated_ability", label: "Ability B", metadata: { source_object_id: "ex-1" } }
  ],
  []
);
assert.strictEqual(dock.castables.length, 1);
assert.strictEqual(dock.castables[0].primaryOptionId, null);
assert.strictEqual(dock.castables[0].actionKind, "multiple");
assert.deepStrictEqual(dock.castables[0].optionIds, ["ex-a", "ex-b"]);
console.log(JSON.stringify({ ok: true }));
"""
    assert _node_json(script)["ok"] is True


def test_r4_02_ai_option_count_and_face_down_exile_redacted_while_running(tmp_path: Path) -> None:
    decks = (
        _make_deck("own", "Chulane, Teller of Tales"),
        _make_deck("opp", "Kinnan, Bonder Prodigy"),
    )
    prep = play.prepare_game(
        decks, seed=42, game_id="g-r402", human_seats=[0], decision_timeout_seconds=0
    )
    recorder = games.GameRecorder(tmp_path, "g-r402", prep.header)
    ps = _pilot_state(seat=1, turn=2, active_player_id="p0", secret_opp_card="Hidden Instant")
    recorder.record(
        {
            "seat": 1,
            "decision_class": "priority",
            "prompt": "Act",
            "legal_options": [
                {"option_id": "p", "label": "Pass"},
                {"option_id": "c", "label": "Cast Hidden Instant"},
            ],
            "pilot_state": ps,
        },
        {"selected_option_ids": ["p"]},
    )
    recorder.record(
        {
            "seat": 0,
            "decision_class": "priority",
            "prompt": "Act",
            "legal_options": [
                {"option_id": "p0", "label": "Pass"},
                {"option_id": "l0", "label": "Play Forest"},
            ],
            "pilot_state": ps,
        },
        {"selected_option_ids": ["p0"]},
    )
    recorder.record(
        {
            "seat": 1,
            "decision_class": "choose_object",
            "prompt": "Choose exiled card",
            "legal_options": [
                {
                    "option_id": "ex-fd",
                    "label": "Face Down Secret",
                    "metadata": {"zone": "exiled", "face_down": True},
                }
            ],
            "pilot_state": ps,
        },
        {"selected_option_ids": ["ex-fd"]},
    )

    running = games.read_game(tmp_path, "g-r402")
    assert running["frames"][0]["options"] is None
    assert running["frames"][1]["options"] == 2
    assert running["frames"][2]["options"] is None
    assert running["frames"][2]["private_selection"] is True
    assert running["frames"][2]["chosen"] == []
    assert "Face Down Secret" not in json.dumps(running)

    snap = play.InteractivePlayManager().snapshot(tmp_path, "g-r402")
    assert snap["frames"][0]["options"] is None
    assert snap["frames"][1]["options"] == 2

    recorder.close({"status": "finished", "winner_seats": [0], "decision_count": 3})
    finished = games.read_game(tmp_path, "g-r402")
    assert finished["frames"][0]["options"] == 2
    assert finished["frames"][1]["options"] == 2
    assert finished["frames"][2]["chosen"] == ["Face Down Secret"]

    # UI must not render "null options" when options is null.
    partie_src = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert 'typeof frame.options === "number" ? `${frame.options} options` : null' in partie_src


def test_r4_03_abandoned_human_log_ends_immediately_without_stale_wait(tmp_path: Path) -> None:
    decks = (
        _make_deck("own", "Chulane, Teller of Tales"),
        _make_deck("opp", "Kinnan, Bonder Prodigy"),
    )
    prep = play.prepare_game(
        decks, seed=7, game_id="abandoned-h", human_seats=[0], decision_timeout_seconds=0
    )
    recorder = games.GameRecorder(tmp_path, "abandoned-h", prep.header)
    ps = _pilot_state(seat=1, turn=1, active_player_id="p1", secret_opp_card="Top Secret Card")
    recorder.record(
        {
            "seat": 1,
            "decision_class": "priority",
            "prompt": "Act",
            "legal_options": [{"option_id": "p", "label": "Pass"}],
            "pilot_state": ps,
        },
        {"selected_option_ids": ["p"]},
    )

    # Fresh mtime, no live session: snapshot/API/list report ended immediately, still redacted.
    app = create_app(tmp_path)
    with TestClient(app) as client:
        snap = client.get("/api/play/abandoned-h").json()
        assert snap["running"] is False
        assert snap["can_concede"] is False
        assert snap["result"]["failure_class"] == "abgebrochen"
        assert "Top Secret Card" not in json.dumps(snap)

        listed = client.get("/api/games").json()
        row = next(item for item in listed if item["game_id"] == "abandoned-h")
        assert row["running"] is False
        assert row["result"]["failure_class"] == "abgebrochen"

    # When marked live, it stays running.
    live = games.read_game(tmp_path, "abandoned-h", live_game_ids=frozenset({"abandoned-h"}))
    assert live["running"] is True
    assert live["result"] is None


def test_r4_04_game_export_returns_all_frames_and_keeps_redaction(tmp_path: Path) -> None:
    decks = (
        _make_deck("own", "Chulane, Teller of Tales"),
        _make_deck("opp", "Kinnan, Bonder Prodigy"),
    )
    prep = play.prepare_game(
        decks, seed=8, game_id="long-export", human_seats=[0], decision_timeout_seconds=0
    )
    recorder = games.GameRecorder(tmp_path, "long-export", prep.header)
    ps = _pilot_state(seat=1, turn=1, active_player_id="p1", secret_opp_card="Export Secret")
    for _ in range(1300):
        recorder.record(
            {
                "seat": 1,
                "decision_class": "priority",
                "prompt": "Act",
                "legal_options": [{"option_id": "p", "label": "Pass"}],
                "pilot_state": ps,
            },
            {"selected_option_ids": ["p"]},
        )

    app = create_app(tmp_path)
    with TestClient(app) as client:
        # While unclosed, export returns all 1300 frames and still redacts AI hand/options.
        resp = client.get("/api/games/long-export/export")
        assert resp.status_code == 200
        assert 'filename="long-export.json"' in resp.headers.get("content-disposition", "")
        data = resp.json()
        assert data["total"] == 1300
        assert len(data["frames"]) == 1300
        assert data["frames"][0]["options"] is None
        assert "Export Secret" not in resp.text

        recorder.close({"status": "finished", "winner_seats": [0], "decision_count": 1300})
        resp_done = client.get("/api/games/long-export/export")
        assert resp_done.status_code == 200
        done_data = resp_done.json()
        assert len(done_data["frames"]) == 1300
        assert done_data["frames"][0]["options"] == 1
        assert "Export Secret" in resp_done.text

    partie_src = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert "/api/games/${encodeURIComponent(gameId)}/export" in partie_src
    assert "?start=0&count=1000" not in partie_src


def test_r4_05_zoom_focuses_close_button_not_play_button() -> None:
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const fnStart = src.indexOf("function showCardZoom(");
const fnEnd = src.indexOf("const zoomMetaRegistry");
let focused = null;
const els = {
  preview: { hidden: false },
  modal: { hidden: true },
  "modal-box": { textContent: "", className: "", dataset: {}, append(...kids) { this.kids = kids; } },
};
const h = (tag, props, ...children) => {
  const el = {
    tag, props: props || {}, children: children.flat().filter(Boolean),
    append(...kids) { this.children.push(...kids.flat().filter(Boolean)); },
    addEventListener() {},
    focus() { focused = this; },
    querySelector() { return this.children[0] || null; },
  };
  return el;
};
const ctx = {
  h, $: (id) => els[id], state: { noImage: new Set(), facts: {} },
  finishConfirmModal: () => {}, fillCardMetaNodes: () => {},
  StudioHandUX: undefined, StudioKeywords: undefined,
};
vm.createContext(ctx);
vm.runInContext(src.slice(fnStart, fnEnd), ctx);
ctx.showCardZoom("Forest", { onPlay: () => { throw new Error("must not play"); }, playLabel: "Play land" });
assert.strictEqual(els.modal.hidden, false);
assert.ok(focused, "close button must receive focus");
assert.deepStrictEqual(focused.children, ["Close (Esc)"]);
console.log(JSON.stringify({ ok: true }));
"""
    assert _node_json(script)["ok"] is True


def test_r4_06_r4_16_open_game_error_card_and_speed_sync() -> None:
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const openStart = src.indexOf("let lastServerAiDelay = null;");
const openEnd = src.indexOf("const POLL_FAILURES_BEFORE_BANNER");
const loadStart = src.indexOf("async function loadMoreOnce(");
const loadEnd = src.indexOf("let lastServerAiDelay = null;");

function makeCtx(apiImpl) {
  const toasts = [];
  const posts = [];
  const table = {
    dataset: {}, textContent: "", children: [],
    classList: { toggle() {} },
    replaceChildren(...kids) { this.children = kids; },
  };
  const speed = { value: "250", options: [{ value: "0" }, { value: "250" }, { value: "1000" }] };
  const els = {
    "postgame-sheet": { hidden: false, textContent: "", dataset: {} },
    "log-search": { value: "" },
    "table-mode-bar": { hidden: false },
    log: { textContent: "" },
    table,
    "game-info": { textContent: "", title: "" },
    position: { max: "0" },
    speed,
  };
  const ctx = {
    state: { games: [], gameId: null, frames: [], interactive: false, revision: null, foreground: 0, followGen: 0, poll: 0 },
    $: (id) => els[id] || null,
    api: apiImpl,
    setPlaying: () => {}, clearTimeout: () => {}, abortHeldRequest: () => {},
    ffStatus: () => {}, showConnectionLost: () => {}, renderCohortPill: () => {},
    render: () => {}, follow: () => {}, toast: (m) => toasts.push(m),
    formatPlayError: (e) => e.message,
    buildResultErrorCard: (res) => ({ kind: "error-card", res }),
    setAiDelay: (ms) => posts.push(ms),
    StudioPlayP1a: { emptyCombatLedger: () => ({}) },
    StudioCohort: { cohortOf: () => "PLAYED_GAME", PLAYED: "PLAYED_GAME", SIMULATED: "SIMULATED_RESULT" },
    StudioFollow: { statePath: () => "/api/play/g1", parseRevision: () => 1 },
    snapshotStore: () => ({ revision: () => null, admit: (p) => ({ accepted: p.frames, gap: false }) }),
    adoptPendingDecision: () => {},
    loadFacts: async () => {}, appendLog: () => {},
    toasts, posts, els,
  };
  ctx.loadMore = () => ctx.loadMoreOnce(false, null);
  vm.createContext(ctx);
  vm.runInContext(src.slice(loadStart, loadEnd) + "\n" + src.slice(openStart, openEnd), ctx);
  return ctx;
}

(async () => {
  // R4-06: 404 renders error card instead of leaving table empty.
  const errCtx = makeCtx(async () => { const e = new Error("unknown game"); e.status = 404; throw e; });
  await errCtx.openGame("missing-game");
  assert.strictEqual(errCtx.els.table.children.length, 1);
  assert.strictEqual(errCtx.els.table.children[0].kind, "error-card");
  assert.strictEqual(errCtx.state.running, false);
  assert.ok(errCtx.toasts.some((t) => /could not be opened/i.test(t)));

  // R4-16: opening a running interactive game syncs speed from server without POSTing /speed.
  const okCtx = makeCtx(async () => ({
    interactive: true, running: true, revision: 1, ai_delay_ms: 1000,
    header: { human_seats: [0], seats: [] }, human_seats: [0],
    frames: [], start: 0, total: 0, result: null, pending_decision: null,
  }));
  await okCtx.openGame("live-g1");
  assert.strictEqual(okCtx.els.speed.value, "1000");
  assert.deepStrictEqual(okCtx.posts, []);

  // Finished interactive game (evicted disk fallback returns ai_delay_ms: 0) must not reset #speed.
  const doneCtx = makeCtx(async () => ({
    interactive: true, running: false, revision: 1, ai_delay_ms: 0,
    header: { human_seats: [0], seats: [] }, human_seats: [0],
    frames: [], start: 0, total: 0, result: { status: "finished" }, pending_decision: null,
  }));
  await doneCtx.openGame("done-g1");
  assert.strictEqual(doneCtx.els.speed.value, "250");
  console.log(JSON.stringify({ ok: true }));
})().catch((err) => { console.error(err); process.exit(1); });
"""
    assert _node_json(script)["ok"] is True


def test_r4_07_r4_11_submit_single_render_and_timeout_reload() -> None:
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const start = src.indexOf("async function submitHumanChoice(");
const end = src.indexOf("// ---- the one pass element");

function makeCtx(postImpl) {
  const renders = [];
  const loads = [];
  const toasts = [];
  const ctx = {
    state: {
      gameId: "g1", pendingDecision: { decision_id: "d1" }, submitting: false,
      ff: { on: false }, frames: [{}], index: 0, selectedOptions: [], orderList: [],
    },
    renderHumanDecision: () => {}, clearTimeout: () => {}, abortHeldRequest: () => {},
    ffStatus: () => {}, toast: (m) => toasts.push(m), endFastForward: () => {},
    formatPlayError: (e) => e.message, follow: () => {},
    loadMore: async () => { loads.push(true); ctx.state.frames.push({}); },
    render: () => renders.push({ submitting: ctx.state.submitting }),
    go: () => renders.push({ via: "go", submitting: ctx.state.submitting }),
    api: postImpl,
    StudioPlayP1a: { submitAnswer: async (deps, sent) => { await deps.post(sent); } },
    renders, loads, toasts,
  };
  vm.createContext(ctx);
  vm.runInContext(src.slice(start, end), ctx);
  return ctx;
}

(async () => {
  // R4-11: single render on success with submitting === false.
  const okCtx = makeCtx(async () => ({ accepted: true }));
  await okCtx.submitHumanChoice({ decision_id: "d1", selected_option_ids: ["p"], ordering: [] });
  assert.strictEqual(okCtx.renders.length, 1);
  assert.strictEqual(okCtx.renders[0].submitting, false);

  // R4-07: timeout (504) says "No answer" (not "Decision rejected") and reloads state.
  const toCtx = makeCtx(async () => { const e = new Error("Gateway Timeout"); e.status = 504; throw e; });
  await toCtx.submitHumanChoice({ decision_id: "d1", selected_option_ids: ["p"], ordering: [] });
  assert.strictEqual(toCtx.loads.length, 1);
  assert.ok(toCtx.toasts.some((t) => /No answer/i.test(t) && !/Decision rejected/i.test(t)));
  console.log(JSON.stringify({ ok: true }));
})().catch((err) => { console.error(err); process.exit(1); });
"""
    assert _node_json(script)["ok"] is True


def test_r4_08_unknown_mana_value_excluded_from_curve_average_and_mv0() -> None:
    script = r"""
const path = require("path");
const assert = require("assert");
const HUD = require(path.join(STATIC, "deckhud.js"));
const cards = [
  { card_id: "c3", name: "Three Drop", group: "Creature", mana_value: 3, mana_cost: "{2}{G}", roles: [] },
  { card_id: "cn", name: "Null MV", group: "Instant", mana_value: null, mana_cost: "", roles: [] },
  { card_id: "ce", name: "Empty MV", group: "Sorcery", mana_value: "", mana_cost: "", roles: [] },
  { card_id: "cs", name: "Spaces MV", group: "Artifact", mana_value: "   ", mana_cost: "", roles: [] },
  { card_id: "ct", name: "True MV", group: "Enchantment", mana_value: true, mana_cost: "", roles: [] },
  { card_id: "cf", name: "False MV", group: "Artifact", mana_value: false, mana_cost: "", roles: [] },
];
const sum = HUD.summarize(cards, () => 1);
assert.strictEqual(sum.avgMv, 3);
assert.strictEqual(sum.curve[0], 0);
assert.strictEqual(sum.curve[3], 1);
assert.strictEqual(sum.unknownMv, 5);

const health = HUD.healthSummary(cards, () => 1, ["G"], []);
assert.strictEqual(health.avgMv, 3);
assert.strictEqual(health.curve[0], 0);
assert.strictEqual(health.curve[3], 1);
assert.strictEqual(health.unknownMv, 5);

const fs = require("fs");
const hudSrc = fs.readFileSync(path.join(STATIC, "deckhud.js"), "utf8");
assert.ok(hudSrc.includes("hs.unknownMv > 0"));
assert.ok(hudSrc.includes("summary.unknownMv > 0"));

const cols = [];
const h = (tag, props, ...children) => ({ tag, props: props || {}, children: children.flat().filter(Boolean) });
const body = { textContent: "", append(node) { this.root = node; } };
HUD.renderStacks(
  body,
  {
    h,
    deckCards: () => cards,
    qty: () => 1,
    GROUPS: ["Creature", "Instant", "Sorcery", "Land"],
    GROUP_NAMES: { Creature: "Creature", Instant: "Instant", Sorcery: "Sorcery", Land: "Land" },
    state: { stackMode: "curve" },
    maxCopies: () => 1,
    mana: () => "",
    hoverPreview: () => {},
    openCard: () => {},
    cardImageUrl: () => "",
    add: () => {}, remove: () => {}, inspect: () => {},
    editable: () => true,
  },
  "curve"
);
const board = body.root;
for (const col of board.children) {
  cols.push(col.children[0].children[0].children[0]);
}
assert.ok(cols.includes("MV 3"), cols.join(","));
assert.ok(cols.includes("Unknown") || cols.includes("Unbekannt"), cols.join(","));
assert.ok(!cols.includes("MV 0"), cols.join(","));
console.log(JSON.stringify({ ok: true }));
"""
    assert _node_json(script)["ok"] is True


def test_r4_10_finished_interactive_session_is_evicted_and_readable_from_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = _FakeInteractiveClient()
    app = create_app(tmp_path)
    decks = (
        _make_deck("own", "Chulane, Teller of Tales"),
        _make_deck("opp", "Kinnan, Bonder Prodigy"),
    )
    prepared = play.prepare_game(
        decks, seed=11, game_id="evict-me", human_seats=[0], decision_timeout_seconds=0
    )
    monkeypatch.setattr(play, "load_decks", lambda _paths: list(decks))
    monkeypatch.setattr(play, "engine_command", lambda _df: ("fake-bridge",))
    monkeypatch.setattr(play, "bridge_jar_sha256", lambda _df, _cmd: "deadbeef")
    monkeypatch.setattr(play, "prepare_game", lambda *_a, **_kw: prepared)
    app.state.play_manager.start_game(
        tmp_path,
        [tmp_path / "a.txt", tmp_path / "b.txt"],
        seed=11,
        human_seats=[0],
        decision_timeout_seconds=0,
        ai_delay_ms=0,
        game_id="evict-me",
        client_factory=lambda *_a, **_kw: fake,
    )
    client = TestClient(app, headers={"X-Studio": "1"})
    try:
        _wait_for_pending(client, "evict-me", "dec-h-1")
        session = app.state.play_manager.get("evict-me")
        assert session is not None
        assert client.post("/api/play/evict-me/concede", json={}).status_code == 200
        _wait_finished(client, "evict-me")
        session._thread.join(timeout=5.0)
        deadline = time.monotonic() + 2.0
        while app.state.play_manager.get("evict-me") is not None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert app.state.play_manager.get("evict-me") is None
        from_disk = client.get("/api/play/evict-me").json()
        assert from_disk["running"] is False
        assert from_disk["hands_revealed"] is True
        assert from_disk["result"] is not None
        # Also verify evicted disk-fallback preserves forced_passes_answered_by_engine (#1591).
        rec = games.GameRecorder(tmp_path, "evict-skipped", prepared.header)
        rec.close(
            {
                "status": "finished",
                "winner_seats": [0],
                "decision_count": 5,
                "forced_decisions_skipped": 282,
            }
        )
        skipped_snap = client.get("/api/play/evict-skipped").json()
        assert skipped_snap["forced_passes_answered_by_engine"] == 282
    finally:
        app.state.play_manager.shutdown_all()


def test_r4_12_failed_public_cards_request_retries_instead_of_caching_null() -> None:
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const start = src.indexOf("async function ensureCardFacts(");
const end = src.indexOf("function collectPilotStateCardNames(");
let attempt = 0;
const ctx = {
  state: { facts: {} },
  api: async () => {
    attempt += 1;
    if (attempt === 1) throw new Error("network down");
    return { "Sol Ring": { type_line: "Artifact" } };
  },
};
vm.createContext(ctx);
vm.runInContext(src.slice(start, end), ctx);
(async () => {
  await ctx.ensureCardFacts(["Sol Ring"]);
  assert.strictEqual("Sol Ring" in ctx.state.facts, false);
  await ctx.ensureCardFacts(["Sol Ring"]);
  assert.deepStrictEqual(ctx.state.facts["Sol Ring"], { type_line: "Artifact" });
  console.log(JSON.stringify({ ok: true }));
})().catch((err) => { console.error(err); process.exit(1); });
"""
    assert _node_json(script)["ok"] is True


def test_r4_13_empty_numeric_inputs_disable_confirm_and_do_not_submit() -> None:
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const fnStart = src.indexOf("function renderHumanDecision(");
const fnEnd = src.indexOf("function renderBridgeBanner(");
const body = src.slice(fnStart, fnEnd);

function runCase(pending) {
  const inputs = [];
  let confirmBtn = null;
  const submits = [];
  const makeEl = (tag, props, ...children) => {
    const el = {
      tag, props: props || {}, value: props && props.value !== undefined ? String(props.value) : "",
      disabled: Boolean(props && props.disabled), children: children.flat().filter(Boolean),
      listeners: {}, textContent: "", className: "", hidden: false, dataset: {},
      append(...kids) { this.children.push(...kids.flat().filter(Boolean)); },
      replaceChildren(...kids) { this.children = kids.flat().filter(Boolean); },
      addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
      setAttribute() {},
    };
    if (tag === "input") inputs.push(el);
    if (tag === "button" && el.children.includes("Confirm selection")) confirmBtn = el;
    return el;
  };
  const panel = makeEl("div");
  const ctx = {
    h: makeEl,
    $: (id) => (id === "human-decision" ? panel : null),
    state: {
      interactive: true, running: true, submitting: false,
      humanSeats: [0], pendingDecision: pending, pendingDecisionId: pending.decision_id,
      selectedOptions: [], orderList: [], ff: { on: false },
    },
    CLASSES: { announce_x: "Value for X", multi_amount: "Distribution" },
    isHumanSpectator: () => false, isAtLiveTail: () => true,
    renderSpectatorStatus: () => {}, renderBoardBar: () => {}, closeBoardMenu: () => {},
    maybeAutoPassHuman: () => false, announceDecision: () => {},
    StudioBoardClick: { build: () => ({ decisionId: pending.decision_id }) },
    renderPassElement: () => {}, renderPrecommitGuard: () => {},
    localizeActionText: (s) => s,
    submitHumanChoice: (b) => submits.push(b),
    seatName: () => "Seat 1",
    document: { activeElement: null },
  };
  vm.createContext(ctx);
  vm.runInContext(body, ctx);
  ctx.renderHumanDecision();
  assert.ok(confirmBtn, "confirm button rendered");
  assert.ok(inputs.length > 0, "numeric input rendered");
  assert.strictEqual(confirmBtn.disabled, false);
  inputs[0].value = "";
  for (const fn of inputs[0].listeners.input || []) fn();
  assert.strictEqual(confirmBtn.disabled, true);
  if (confirmBtn.props.onclick) confirmBtn.props.onclick();
  assert.strictEqual(submits.length, 0);
}

runCase({
  decision_id: "x1", decision_class: "announce_x", seat: 0, prompt: "Choose X",
  legal_options: [], context: { numeric_min: 0, numeric_max: 10 },
});
runCase({
  decision_id: "m1", decision_class: "multi_amount", seat: 0, prompt: "Split damage",
  legal_options: [], context: { numeric_total_min: 0, numeric_total_max: 4, numeric_legs: [{ prompt: "A", min: 0, max: 4 }, { prompt: "B", min: 0, max: 4 }] },
});
console.log(JSON.stringify({ ok: true }));
"""
    assert _node_json(script)["ok"] is True


def test_r4_14_combat_and_target_marks_match_by_object_id() -> None:
    def elf(object_id: str, seat: int, **extra: object) -> dict[str, object]:
        row = {"object_id": object_id, "controller_seat": seat, "name": "Llanowar Elves"}
        return {**row, **extra}

    rows = [[elf("e1", 0), elf("e2", 0), elf("f1", 0, face_down=True)], [elf("e3", 1)]]
    state = {
        "turn_number": 3,
        "phase": "combat",
        "active_player_id": "p0",
        "players": [
            {"seat": n, "player_id": f"p{n}", "battlefield": row} for n, row in enumerate(rows)
        ],
    }

    def frame(decision_class: str, **options: tuple[str, dict[str, str]]) -> dict[str, object]:
        decision = {
            "seat": 0,
            "decision_class": decision_class,
            "pilot_state": state,
            "legal_options": [
                {"option_id": oid, "label": label, "metadata": metadata}
                for oid, (label, metadata) in options.items()
            ],
        }
        return games.frame_of(1, decision, {"selected_option_ids": list(options)}, ids=True)

    attack = frame(
        "declare_attacker",
        a=("Llanowar Elves attacks Seat 2", {"object_id": "e1"}),
        f=("Face-down creature attacks Seat 2", {"object_id": "f1"}),
    )
    block = frame(
        "declare_blocker",
        b=("Llanowar Elves blocks Bear", {"blocker_id": "e3", "attacker_id": "gone"}),
    )
    target = frame(
        "target",
        t=("Llanowar Elves", {"object_id": "e2", "zone": "battlefield"}),
        p=("Seat 2", {"object_id": "p1"}),
    )
    # no id names the face-down permanent, neither on its tile nor in combat or targets
    assert "f1" not in json.dumps([attack, block, target])
    assert target["target_ids"] == ["e2"]
    # the player in the same pick makes it private: the running game shows no target of the AI
    assert "target_ids" not in games.redact_frame_for_human_seats(target, {1})

    shown = {
        **target,
        "combat": {**attack["combat"], **block["combat"]},  # type: ignore[dict-item]
    }
    tiles = [row for player in attack["players"] for row in player["battlefield"]]  # type: ignore[attr-defined]
    script = (
        r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const code = src.slice(src.indexOf("function permanentTile("), src.indexOf("function seatPanel("));
const marks = [];
const ctx = {
  state: { facts: {} },
  isCreature: () => true,
  printedKeywordNames: () => null,
  cardTile: (name, o) => { marks.push([o.attacking, o.blocking, o.targeted]); return { classList: { add() {} } }; },
  StudioPermanentState: { tileModel: () => ({ pt: null, damage: null, counters: [], faceDown: false, ownerMarker: null }) },
};
vm.createContext(ctx);
vm.runInContext(code, ctx);
"""
        + f"const frame = {json.dumps(shown)};\nconst tiles = {json.dumps(tiles)};\n"
        + r"""
for (const card of tiles) ctx.permanentTile({ card, count: 1, objectIds: [card.object_id || null] }, frame);
console.log(JSON.stringify({ marks }));
"""
    )
    assert _node_json(script)["marks"] == [
        [True, False, False],  # e1 attacks
        [False, False, True],  # e2, the same name, is only the target
        [False, False, False],  # face down
        [False, True, False],  # e3 of the other seat blocks
    ]


def test_r4_15_english_play_strings() -> None:
    script = r"""
const path = require("path");
const fs = require("fs");
const assert = require("assert");
const TurnBar = require(path.join(STATIC, "turn_bar.js"));
const tl = TurnBar.buildPhaseTimeline({ turn: 0, phase: "", step: "" });
assert.strictEqual(tl.activeStepLabel, "Game start");
const partie = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
assert.ok(!partie.includes('"oben"'), 'German pill "oben" must be gone');
assert.ok(partie.includes('name === "(verdeckt)" ? "Face-down" : name'));
const deckhud = fs.readFileSync(path.join(STATIC, "deckhud.js"), "utf8");
assert.ok(deckhud.includes('deckhudGerman ? "Suchergebnisse" : "Search results"'));
console.log(JSON.stringify({ ok: true }));
"""
    assert _node_json(script)["ok"] is True


def test_conceded_seats_survive_the_end_of_the_live_session(tmp_path: Path) -> None:
    app, client = _start_fake_session(tmp_path, "p2-concede", _FakeInteractiveClient())
    manager = app.state.play_manager  # type: ignore[attr-defined]
    try:
        _wait_for_pending(client, "p2-concede", "dec-h-1")
        session = manager.get("p2-concede")
        assert client.post("/api/play/p2-concede/concede", json={}).status_code == 200
        session._thread.join(timeout=10.0)
        manager._release_finished("p2-concede", session)  # the page now reads the log from disk
        page = manager.snapshot(tmp_path, "p2-concede")
        assert page["conceded_seats"] == [0]
        assert page["eliminated_seats"] == [0]
    finally:
        manager.shutdown_all()


def test_a_log_without_the_lists_does_not_claim_nobody_conceded(tmp_path: Path) -> None:
    recorder = games.GameRecorder(tmp_path, "p2-old", {"human_seats": [0]})
    recorder.close({"status": "finished", "winner_seats": [1]})
    page = play.InteractivePlayManager().snapshot(tmp_path, "p2-old")
    assert "conceded_seats" not in page
    assert "eliminated_seats" not in page


def test_the_page_keeps_conceded_seats_when_the_answer_names_none() -> None:
    script = r"""
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const code = src.slice(src.indexOf("async function loadMoreOnce("), src.indexOf("let lastServerAiDelay"));
const state = { gameId: "g", interactive: true, foreground: 0, frames: [], index: 0, revision: null,
  handsRevealed: true, humanSeats: [0], concededSeats: [0], eliminatedSeats: [0] };
const ctx = { state, lastServerAiDelay: null,
  StudioFollow: require(path.join(STATIC, "follow.js")),
  api: async () => ({ interactive: true, running: false, frames: [], start: 0, total: 0, human_seats: [0] }),
  snapshotStore: () => ({ revision: () => null, admit: () => ({ accepted: [] }) }),
  renderCohortPill() {}, adoptPendingDecision() {}, $: () => ({}) };
vm.createContext(ctx);
vm.runInContext(code, ctx);
ctx.loadMoreOnce(false).then(() =>
  console.log(JSON.stringify({ conceded: state.concededSeats, eliminated: state.eliminatedSeats })));
"""
    assert _node_json(script) == {"conceded": [0], "eliminated": [0]}


def test_a_declined_ai_offer_is_not_shown_while_the_game_runs(tmp_path: Path) -> None:
    """A "No" to an optional effect proves the hidden card that offered it (Leyline, miracle)."""
    game_id = "declined"
    app, client = _start_fake_session(tmp_path, game_id, _FakeInteractiveClient())
    manager = app.state.play_manager  # type: ignore[attr-defined]
    try:
        _wait_for_pending(client, game_id, "dec-h-1")
        session = manager.get(game_id)
        state = _pilot_state(seat=1, turn=1, active_player_id="p1", secret_opp_card="Hidden")

        taken = {"Yes", "To battlefield"}

        def record(seat: int, answer: str) -> None:
            session._record_decision(
                {
                    "seat": seat,
                    "decision_class": "choose_use",
                    "prompt": "Put Leyline of Sanctity onto the battlefield?",
                    "legal_options": [
                        {"option_id": "a", "label": answer, "metadata": {"value": answer in taken}}
                    ],
                    "pilot_state": state,
                },
                {"selected_option_ids": ["a"]},
            )

        def offers(page: dict[str, object]) -> list[tuple[object, object]]:
            frames = page["frames"]
            assert isinstance(frames, list)
            return [(f["seat"], f["chosen"]) for f in frames if f["decision_class"] == "choose_use"]

        record(0, "Yes")  # closes the open human decision: the session now waits
        before = client.get(f"/api/play/{game_id}").json()
        record(1, "No")
        hidden = client.get(f"/api/play/{game_id}").json()
        record(1, "To hand")  # a declined land drop (Risen Reef) proves the hidden card is a land
        hidden_too = client.get(f"/api/play/{game_id}").json()
        for key in ("revision", "total", "frames"):
            assert hidden[key] == hidden_too[key] == before[key], key
        record(1, "Yes")
        record(0, "No")
        live = client.get(f"/api/play/{game_id}").json()
        logged = games.read_game(tmp_path, game_id, live_game_ids={game_id})
        for page in (live, logged):
            assert page["total"] == before["total"] + 2
            assert [f["n"] for f in page["frames"]] == list(range(1, before["total"] + 3))
            assert offers(page) == [(0, ["Yes"]), (1, ["Yes"]), (0, ["No"])]
        assert games.read_game(tmp_path, game_id, count=0)["total"] == before["total"] + 2

        assert client.post(f"/api/play/{game_id}/concede", json={}).status_code == 200
        session._thread.join(timeout=10.0)
        for page in (session.snapshot(), games.read_game(tmp_path, game_id)):
            assert offers(page) == [
                (0, ["Yes"]),
                (1, ["No"]),
                (1, ["To hand"]),
                (1, ["Yes"]),
                (0, ["No"]),
            ]
    finally:
        manager.shutdown_all()


def _ai_frame(decision_class: str, chosen: list[str], **extra: object) -> dict[str, object]:
    """A recorded frame of an AI seat, with a public copy of Exalted Angel in its graveyard."""
    player = {"seat": 1, "battlefield": [], "graveyard": ["Exalted Angel"], "exile": []}
    return {
        "seat": 1,
        "decision_class": decision_class,
        "chosen": chosen,
        "players": [player],
        "stack": [],
        **extra,
    }


@pytest.mark.parametrize("decision_class", ["choice", "priority", "target", "choose_object"])
def test_a_face_down_action_of_an_ai_seat_names_nothing(decision_class: str) -> None:
    frame = _ai_frame(
        decision_class,
        ["Exalted Angel \u2014 Cast Exalted Angel using Morph"],
        prompt="Choose how to cast Exalted Angel",
        source="Exalted Angel",
    )
    shown = games.redact_frame_for_human_seats(frame, {0})
    assert shown["chosen"] == [] and shown["private_selection"] is True
    assert "source" not in shown
    assert "Exalted Angel" not in str(shown["prompt"])


def test_a_mode_of_an_ai_seat_is_announced_with_the_bridge_source_shape() -> None:
    decision = {
        "seat": 1,
        "decision_class": "mode",
        "prompt": "Choose one",
        # XmageFullGamePlayer.sourceMetadata: ``source_name``, never ``name``
        "source_object": {
            "source_object_id": "18438a5f-c0ac-4273-8880-1230323475d0",
            "ability_original_id": "d668eec9-c087-446b-baa0-4449a6d73bd0",
            "ability_type": "spell",
            "source_name": "Abzan Charm",
        },
        "legal_options": [{"option_id": "m", "label": "Draw two cards and lose 2 life."}],
        "pilot_state": {"players": []},
    }
    frame = games.frame_of(1, decision, {"selected_option_ids": ["m"]})
    shown = games.redact_frame_for_human_seats(frame, {0})
    assert shown["chosen"] == ["Draw two cards and lose 2 life."]
    assert "private_selection" not in shown
    assert shown["prompt"] == "Choose a mode"


def test_a_choice_answer_of_an_ai_seat_is_shown_only_from_the_fixed_list() -> None:
    named = games.redact_frame_for_human_seats(_ai_frame("choice", ["Exalted Angel"]), {0})
    assert named["chosen"] == [] and named["private_selection"] is True
    fixed = games.redact_frame_for_human_seats(_ai_frame("choice", ["Blue"]), {0})
    assert fixed["chosen"] == ["Blue"]


@pytest.mark.parametrize(("header", "written"), [({}, False), ({"human_seats": [0]}, True)])
def test_board_ids_are_logged_only_for_a_game_with_a_human_seat(
    tmp_path: Path, header: dict[str, object], written: bool
) -> None:
    bear = {"object_id": "bear-1", "controller_seat": 0, "name": "Bear"}
    state = {"phase": "combat", "players": [{"seat": 0, "battlefield": [bear]}]}
    recorder = games.GameRecorder(tmp_path, "g-ids", header)
    frames = []
    for decision_class, label in (("declare_attacker", "Bear attacks Seat 2"), ("target", "Bear")):
        option = {
            "option_id": "a",
            "label": label,
            "metadata": {"object_id": "bear-1", "zone": "battlefield"},
        }
        decision = {"seat": 0, "decision_class": decision_class, "pilot_state": state}
        frames.append(
            recorder.record({**decision, "legal_options": [option]}, {"selected_option_ids": ["a"]})
        )
    recorder.discard()
    text = json.dumps(frames)
    for name in ("object_id", "controller_seat", "attacker_id", "target_ids", "bear-1"):
        assert (name in text) is written, name


def test_neutral_amount_prompts_and_no_doubled_class_label() -> None:
    for decision_class, wording in (
        ("amount", "Choose an amount"),
        ("multi_amount", "Assign amounts"),
    ):
        frame = _ai_frame(decision_class, [], prompt="Life to pay for a hidden card?")
        assert games.redact_frame_for_human_seats(frame, {0})["prompt"] == wording

    script = r"""
const fs = require("fs");
const path = require("path");
const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
const line = src.slice(src.indexOf("const rawAskPrompt"), src.indexOf("const askNodes"));
const summary = new Function("frame", "CLASSES", line + "return askSummary;");
const CLASSES = { target: "Choose target" };
const ask = (prompt) => summary({ decision_class: "target", prompt }, CLASSES);
console.log(JSON.stringify({ same: ask("Choose target"), other: ask("Choose a creature") }));
"""
    assert _node_json(script) == {
        "same": "Choose target",
        "other": "Choose target \u00b7 Choose a creature",
    }


def test_r4_02_bridge_shaped_exile_without_metadata_face_down_is_redacted(tmp_path: Path) -> None:
    """#2622 R4-02: bridge ``objectMetadata`` omits ``face_down``, so exiled picks stay private
    unless ``object_id`` appears face-up in ``pilot_state.players[].exile``."""
    decks = (
        _make_deck("own", "Chulane, Teller of Tales"),
        _make_deck("opp", "Kinnan, Bonder Prodigy"),
    )
    prep = play.prepare_game(
        decks, seed=99, game_id="g-r402-bridge", human_seats=[0], decision_timeout_seconds=0
    )
    recorder = games.GameRecorder(tmp_path, "g-r402-bridge", prep.header)
    ps = {
        "turn_number": 3,
        "phase": "precombat_main",
        "step": "precombat_main",
        "active_player_id": "p1",
        "stack": [],
        "players": [
            {
                "seat": 0,
                "player_id": "p0",
                "life": 40,
                "hand": [],
                "hand_count": 0,
                "library_count": 90,
                "battlefield": [],
                "graveyard": [],
                "command": [],
                "exile": [],
            },
            {
                "seat": 1,
                "player_id": "p1",
                "life": 40,
                "hand": [],
                "hand_count": 0,
                "library_count": 90,
                "battlefield": [],
                "graveyard": [],
                "command": [],
                "exile": [
                    {"object_id": "ex-fd", "name": "Hidden Foretold Card", "face_down": True},
                    {"object_id": "ex-up", "name": "Public Exiled Card", "face_down": False},
                ],
            },
        ],
    }
    cases = (
        # (option_id, label, oid)
        ("o-absent", "Absent Exile Secret", "ex-absent"),
        ("o-fd", "Hidden Foretold Card", "ex-fd"),
        ("o-up", "Public Exiled Card", "ex-up"),
    )
    for opt_id, label, oid in cases:
        recorder.record(
            {
                "seat": 1,
                "decision_class": "choose_object",
                "prompt": "Choose exiled card",
                "legal_options": [
                    {
                        "option_id": opt_id,
                        "label": label,
                        "metadata": {"zone": "exiled", "object_id": oid, "name": label},
                    }
                ],
                "pilot_state": ps,
            },
            {"selected_option_ids": [opt_id]},
        )

    running = games.read_game(tmp_path, "g-r402-bridge")
    f_absent, f_fd, f_up = running["frames"]  # type: ignore[misc]
    assert f_absent["private_selection"] is True
    assert f_absent["chosen"] == []
    assert "Absent Exile Secret" not in json.dumps(f_absent)
    assert f_fd["private_selection"] is True
    assert f_fd["chosen"] == []
    assert "Hidden Foretold Card" not in json.dumps(f_fd)
    assert f_up.get("private_selection") is not True
    assert f_up["chosen"] == ["Public Exiled Card"]

    recorder.close({"status": "finished", "winner_seats": [0], "decision_count": 3})
    finished = games.read_game(tmp_path, "g-r402-bridge")
    assert finished["frames"][0]["chosen"] == ["Absent Exile Secret"]  # type: ignore[index]
    assert finished["frames"][1]["chosen"] == ["Hidden Foretold Card"]  # type: ignore[index]


def test_source_object_id_prevents_name_collision_leak_and_stays_idempotent() -> None:
    """#2622 R4-02 P3: ``source_name`` is gated by ``source_object_id``, never by name alone."""
    ps = {
        "turn_number": 2,
        "phase": "precombat_main",
        "step": "precombat_main",
        "active_player_id": "p1",
        "stack": [{"object_id": "st-1", "name": "Opt"}],
        "players": [
            {
                "seat": 1,
                "player_id": "p1",
                "life": 40,
                "battlefield": [],
                "graveyard": [{"object_id": "gy-copy", "name": "Abzan Charm"}],
                "command": [],
                "exile": [],
            }
        ],
    }
    base_decision = {
        "seat": 1,
        "decision_class": "mode",
        "prompt": "Choose one",
        "legal_options": [{"option_id": "m", "label": "Draw two cards and lose 2 life."}],
        "pilot_state": ps,
    }
    # Public object_id on the stack keeps source while running.
    f_pub = games.frame_of(
        1,
        {
            **base_decision,
            "source_object": {"source_object_id": "st-1", "source_name": "Opt"},
        },
        {"selected_option_ids": ["m"]},
    )
    shown_pub = games.redact_frame_for_human_seats(f_pub, {0})
    assert shown_pub.get("source") == "Opt"
    assert "source_private" not in shown_pub

    # Hidden object_id sharing a name with a DIFFERENT public card in graveyard drops source.
    for source_obj in (
        {"source_object_id": "hidden-copy", "source_name": "Abzan Charm"},
        {"source_object_id": None, "source_name": "Abzan Charm"},
        {"source_name": "Abzan Charm"},
    ):
        f_priv = games.frame_of(
            2,
            {**base_decision, "source_object": source_obj},
            {"selected_option_ids": ["m"]},
        )
        assert f_priv["source"] == "Abzan Charm"
        assert f_priv["source_private"] is True
        once = games.redact_frame_for_human_seats(f_priv, {0})
        twice = games.redact_frame_for_human_seats(once, {0})
        assert "source" not in once
        assert "source_private" not in once
        assert twice == once


def test_r4_02_malformed_exile_face_down_fails_closed() -> None:
    """PR #2626 P3: non-bool ``face_down`` values in ``pilot_state.exile`` stay private."""
    for bad_fd in ("true", None, 1):
        decision = {
            "seat": 1,
            "decision_class": "choose_object",
            "prompt": "Choose exiled card",
            "legal_options": [
                {
                    "option_id": "o1",
                    "label": "Malformed Secret",
                    "metadata": {"zone": "exiled", "object_id": "ex-bad"},
                }
            ],
            "pilot_state": {
                "players": [
                    {
                        "seat": 1,
                        "exile": [
                            {"object_id": "ex-bad", "name": "Malformed Secret", "face_down": bad_fd}
                        ],
                    }
                ]
            },
        }
        frame = games.frame_of(1, decision, {"selected_option_ids": ["o1"]})
        assert frame.get("private_selection") is True, bad_fd
        shown = games.redact_frame_for_human_seats(frame, {0})
        assert shown["chosen"] == []
        assert "Malformed Secret" not in json.dumps(shown)
