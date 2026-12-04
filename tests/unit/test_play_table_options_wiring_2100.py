"""Discriminating tests for PLAY table options wiring (free_mulligans, range_of_influence) (Refs #2100)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from commander_lab.candidates.models import FutureXmageScenario
from commander_lab.engine.rules.full_game import (
    FULL_GAME_EVIDENCE_CLASS,
    FULL_GAME_LANE,
    XmageFullGameRunner,
    normalize_table_options,
)
from commander_lab.models import RulesDeckInput
from commander_lab.qualification.current_boundary.bridge_launcher import canonical_xmage_engine_pin
from commander_lab.studio import launch, play
from commander_lab.studio.play import _with_hash, prepare_game
from commander_lab.studio.web import GameBody

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"


def _deck(deck_id: str, commander: str) -> RulesDeckInput:
    return _with_hash(
        RulesDeckInput(
            deck_id=deck_id,
            name=f"Deck {deck_id}",
            commander_names=(commander,),
            mainboard=("Forest",) * 99,
            sideboard=(),
        )
    )


def test_normalize_table_options_valid_and_negative_controls() -> None:
    assert normalize_table_options(None, None) == (None, None)
    assert normalize_table_options(0, "all") == (0, "ALL")
    assert normalize_table_options(2, " one ") == (2, "ONE")
    assert normalize_table_options(7, "TWO") == (7, "TWO")

    for bad_free in (-1, 8, True, False, "1"):
        with pytest.raises(ValueError, match="free_mulligans"):
            normalize_table_options(bad_free, None)  # type: ignore[arg-type]

    for bad_roi in ("", "THREE", "0", 1):
        with pytest.raises(ValueError, match="range_of_influence"):
            normalize_table_options(None, bad_roi)  # type: ignore[arg-type]


def test_open_game_and_create_game_forward_table_options_only_when_given() -> None:
    decks = (_deck("d1", "Chulane, Teller of Tales"), _deck("d2", "Kinnan, Bonder Prodigy"))
    scenario = FutureXmageScenario(
        candidate_id="d1",
        deck_hash=decks[0].deck_hash or "h",
        opponent_deck_ids=("d2",),
        player_count=2,
        seat=1,
        scenario_id="s-table-opts",
        seed=42,
        xmage_commit=canonical_xmage_engine_pin(),
        bridge_version="0.1",
        pilot_identity="GenericCommanderPilot",
        pilot_version="1.0.0",
        decision_policy_version="xmage-full-game-policy-1.0.0",
    )

    class _RecordingClient:
        def __init__(self) -> None:
            self.payloads: list[tuple[str, dict[str, Any] | None]] = []

        def request(
            self, message_type: str, payload: dict[str, Any] | None = None
        ) -> dict[str, Any]:
            self.payloads.append((message_type, payload))
            if message_type == "start_engine":
                return {"lane": FULL_GAME_LANE}
            if message_type == "get_provider_version":
                return {
                    "engine": "xmage",
                    "engine_commit": scenario.xmage_commit,
                    "bridge_version": scenario.bridge_version,
                }
            if message_type == "get_capabilities":
                return {"lane": FULL_GAME_LANE, "supports_full_game": True}
            if message_type == "import_deck":
                return {"deck_handle": {"handle_id": f"h-{len(self.payloads)}"}}
            if message_type == "create_full_game":
                return {
                    "player_count": 2,
                    "seed": 42,
                    "evidence_class": FULL_GAME_EVIDENCE_CLASS,
                    "holdout_consumed": False,
                }
            return {}

    runner = XmageFullGameRunner(command=("java", "-jar", "x.jar", "full-game"))
    runner._validate_handshake = lambda *_a, **_kw: None  # type: ignore[method-assign]

    # Default: no table options keys sent
    c_default = _RecordingClient()
    sess_default = runner.open_session(client_factory=lambda *_a, **_kw: c_default)  # type: ignore[arg-type,return-value]
    sess_default.create_game(scenario, decks, object())  # type: ignore[arg-type]
    create_default = dict(
        next(p for m, p in c_default.payloads if m == "create_full_game" and p is not None)
    )
    assert "free_mulligans" not in create_default
    assert "range_of_influence" not in create_default

    # Explicit overrides: forwarded verbatim into create_full_game payload
    c_override = _RecordingClient()
    sess_override = runner.open_session(client_factory=lambda *_a, **_kw: c_override)  # type: ignore[arg-type,return-value]
    sess_override.create_game(
        scenario,
        decks,
        object(),  # type: ignore[arg-type]
        human_seats=[0],
        decision_timeout_seconds=0,
        free_mulligans=1,
        range_of_influence="one",
    )
    create_override = dict(
        next(p for m, p in c_override.payloads if m == "create_full_game" and p is not None)
    )
    assert create_override["free_mulligans"] == 1
    assert create_override["range_of_influence"] == "ONE"
    assert create_override["human_seats"] == [0]
    assert create_override["decision_timeout_seconds"] == 0


def test_prepare_game_records_table_options_in_header_and_rejects_invalid() -> None:
    decks = (_deck("d1", "Chulane, Teller of Tales"), _deck("d2", "Kinnan, Bonder Prodigy"))
    plain = prepare_game(decks, seed=7, game_id="g-plain")
    assert plain.free_mulligans is None
    assert plain.range_of_influence is None
    assert "free_mulligans" not in plain.header
    assert "range_of_influence" not in plain.header

    custom = prepare_game(
        decks,
        seed=7,
        game_id="g-custom",
        free_mulligans=2,
        range_of_influence="two",
    )
    assert custom.free_mulligans == 2
    assert custom.range_of_influence == "TWO"
    assert custom.header["free_mulligans"] == 2
    assert custom.header["range_of_influence"] == "TWO"

    with pytest.raises(ValueError, match="range_of_influence"):
        prepare_game(decks, seed=7, game_id="g-bad", range_of_influence="FOUR")


def test_game_body_validates_table_options() -> None:
    ok = GameBody(
        revision_id="rev-1",
        opponent_ids=["opp-1"],
        seed=12,
        free_mulligans=1,
        range_of_influence="ONE",
    )
    assert ok.free_mulligans == 1
    assert ok.range_of_influence == "ONE"

    with pytest.raises(ValueError):
        GameBody(revision_id="rev-1", opponent_ids=["opp-1"], seed=12, free_mulligans=9)
    with pytest.raises(ValueError):
        GameBody(revision_id="rev-1", opponent_ids=["opp-1"], seed=12, free_mulligans=True)
    with pytest.raises(ValueError):
        GameBody(revision_id="rev-1", opponent_ids=["opp-1"], seed=12, free_mulligans=False)
    with pytest.raises(ValueError):
        GameBody.model_validate_json(
            '{"revision_id":"rev-1","opponent_ids":["opp-1"],"seed":12,"free_mulligans":true}'
        )
    with pytest.raises(ValueError):
        GameBody.model_validate_json(
            '{"revision_id":"rev-1","opponent_ids":["opp-1"],"seed":12,"free_mulligans":false}'
        )
    with pytest.raises(ValueError):
        GameBody(
            revision_id="rev-1",
            opponent_ids=["opp-1"],
            seed=12,
            range_of_influence="INVALID",  # type: ignore[arg-type]
        )


def test_games_frame_of_preserves_boolean_in_range() -> None:
    from commander_lab.studio.games import frame_of

    frame = frame_of(
        0,
        {
            "decision_id": "d-1",
            "seat": 0,
            "decision_class": "priority",
            "prompt": "Pass",
            "pilot_state": {
                "turn": 1,
                "phase": "PRECOMBAT_MAIN",
                "step": "PRECOMBAT_MAIN",
                "active_player_id": "p0",
                "players": [
                    {"seat": 0, "player_id": "p0", "life": 40, "in_range": True},
                    {"seat": 1, "player_id": "p1", "life": 40, "in_range": False},
                    {"seat": 2, "player_id": "p2", "life": 40},
                ],
            },
        },
        {"selected_option_ids": ["pass"]},
    )
    players = frame["players"]
    assert isinstance(players, list)
    assert players[0]["in_range"] is True
    assert players[1]["in_range"] is False
    assert "in_range" not in players[2]


def test_launch_start_game_appends_table_option_cli_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured_cmd: list[list[str]] = []
    own = tmp_path / "own.json"
    opp = tmp_path / "opp.json"
    own.write_text("{}", encoding="utf-8")
    opp.write_text("{}", encoding="utf-8")
    games_dir = tmp_path / "games"
    games_dir.mkdir()

    monkeypatch.setattr(
        launch,
        "prepare_table_deck_paths",
        lambda *_a, **_kw: ("g-opts-1", [own, opp]),
    )

    class _FakeProc:
        def poll(self) -> int | None:
            return 0

    def fake_popen(cmd: list[str], **_kw: Any) -> _FakeProc:
        captured_cmd.append(list(cmd))
        (games_dir / "g-opts-1.jsonl").write_text("", encoding="utf-8")
        return _FakeProc()

    monkeypatch.setattr(launch.subprocess, "Popen", fake_popen)

    gid = launch.start_game(
        object(),  # type: ignore[arg-type]
        tmp_path,
        revision_id="rev-1",
        opponent_ids=["opp-1"],
        seed=5,
        free_mulligans=1,
        range_of_influence="ONE",
    )
    assert gid == "g-opts-1"
    assert len(captured_cmd) == 1
    cmd = captured_cmd[0]
    assert "--free-mulligans" in cmd and cmd[cmd.index("--free-mulligans") + 1] == "1"
    assert "--range-of-influence" in cmd and cmd[cmd.index("--range-of-influence") + 1] == "ONE"


def test_partie_js_new_game_table_options_and_out_of_range_badge() -> None:
    partie_js = STATIC_DIR / "partie.js"
    partie_css = (STATIC_DIR / "partie.css").read_text(encoding="utf-8")

    # Syntax check & CSS rules
    subprocess.run(["node", "--check", str(partie_js)], check=True)
    assert ".postgame-meta{" in partie_css
    assert ".out-of-range-badge{" in partie_css

    script = """
const fs = require("fs");
const path = require("path");
const staticDir = __STATIC_DIR__;

class El {
  constructor(tag, id) {
    this.nodeType = 1;
    this.tagName = String(tag).toUpperCase();
    this.id = id || "";
    this.children = [];
    this.listeners = {};
    this.dataset = {};
    this.attrs = {};
    this.className = "";
    this.hidden = false;
    this.disabled = false;
    this.checked = false;
    this.value = "";
    this._text = "";
    this.style = { setProperty() {} };
    this.classList = { add() {}, remove() {}, toggle() {}, contains: () => false };
  }
  setAttribute(k, v) {
    this.attrs[k] = String(v);
    if (k === "id") { this.id = String(v); registry[this.id] = this; }
    if (k === "class") this.className = String(v);
    if (k === "value") this.value = String(v);
    if (k === "type") this.type = String(v);
    if (k.startsWith("data-")) this.dataset[k.slice(5)] = String(v);
  }
  getAttribute(k) { return this.attrs[k] ?? null; }
  append(...kids) {
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      this.children.push(kid);
      if (this.tagName === "SELECT" && kid && kid.tagName === "OPTION" && (this.value === "" || kid.selected)) {
        this.value = String(kid.value);
      }
    }
  }
  appendChild(kid) { this.append(kid); return kid; }
  replaceChildren(...kids) { this.children = []; this.append(...kids); }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  focus() {}
  async click() {
    if (typeof this.onclick === "function") await this.onclick({ currentTarget: this });
    for (const fn of this.listeners.click || []) await fn({ currentTarget: this });
  }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() {
    return this._text + this.children.map((c) => (typeof c === "string" ? c : c.textContent)).join("");
  }
  findAll(pred, out = []) {
    if (pred(this)) out.push(this);
    for (const c of this.children) if (c && typeof c === "object" && c.findAll) c.findAll(pred, out);
    return out;
  }
  querySelectorAll(sel) {
    if (sel.startsWith(".")) {
      const cls = sel.slice(1);
      return this.findAll((el) => (el.className || "").split(/\\s+/).includes(cls));
    }
    return [];
  }
}

const registry = {};
const getEl = (id) => (registry[id] ||= new El("div", id));
registry.speed = Object.assign(new El("select", "speed"), { value: "250" });
registry.modal = Object.assign(new El("div", "modal"), { hidden: true });
registry["modal-box"] = new El("div", "modal-box");
registry["rematch-btn"] = Object.assign(new El("button", "rematch-btn"), { hidden: true });

const store = new Map();
const localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
};
const document = {
  getElementById: getEl,
  createElement: (tag) => new El(tag),
  createTextNode: (t) => String(t),
  body: new El("body"),
  documentElement: new El("html"),
  addEventListener: () => {},
  querySelectorAll: () => [],
  querySelector: () => null,
  activeElement: null,
};
const window = {
  localStorage,
  location: { search: "", href: "", pathname: "/partie.html" },
  addEventListener: () => {},
  matchMedia: () => ({ matches: false, addEventListener: () => {} }),
  innerWidth: 1280,
};
const posts = [];
const okJson = (obj) => ({
  ok: true,
  status: 200,
  headers: { get: () => "application/json" },
  json: async () => obj,
  text: async () => JSON.stringify(obj),
});
const fetchStub = async (url, opts) => {
  const method = (opts && opts.method) || "GET";
  if (url === "/api/table") {
    return okJson({
      engine: { ready: true, pin: "deadbeef00000000000000000000000000000000" },
      decks: [{ name: "Chulane", branches: [{ revision_id: "rev@a", branch: "main", cards: 100 }] }],
      opponents: [
        { deck_id: "opp-1", name: "Opp 1", year: 2024, commanders: ["A"] },
        { deck_id: "opp-2", name: "Opp 2", year: 2024, commanders: ["B"] },
        { deck_id: "opp-3", name: "Opp 3", year: 2024, commanders: ["C"] },
      ],
      pods: null,
    });
  }
  if (url === "/api/games" && method === "POST") {
    posts.push(JSON.parse(opts.body));
    return okJson({ game_id: "g-" + posts.length, interactive: false });
  }
  if (url === "/api/games") return okJson([]);
  return okJson({});
};

const files = [
  "ui.js", "commander.js", "seat_plate.js", "turn_bar.js", "vorspulen.js",
  "boardclick.js", "replay.js", "play_p1a.js", "follow.js", "snapshot_store.js",
  "cohort.js", "partie.js",
];
let src = files.map((f) => fs.readFileSync(path.join(staticDir, f), "utf8")).join("\\n;\\n");
src = src.replace(/\\nstart\\(\\);\\s*$/, "\\n");
const make = new Function(
  "document", "window", "location", "history", "fetch", "localStorage", "sessionStorage",
  "setTimeout", "clearTimeout", "requestAnimationFrame",
  src + "\\n;return { state, newGame, rematchLastTable, readLastTable, pilotStateToFrame, seatPanel };"
);
const page = make(
  document, window, window.location, { replaceState() {} }, fetchStub, localStorage,
  { getItem: () => null, removeItem() {} }, () => 0, () => {}, () => 0
);
(async () => {
  await page.newGame("rev@a");
  const box = registry["modal-box"];
  const freeSel = box.findAll((el) => el.id === "new-free-mulligans")[0];
  const roiSel = box.findAll((el) => el.id === "new-range-of-influence")[0];
  if (!freeSel || !roiSel) throw new Error("missing table option selects: " + box.textContent);
  freeSel.value = "1";
  roiSel.value = "ONE";
  const startBtn = box.findAll((el) => el.tagName === "BUTTON" && el.textContent === "Start game")[0];
  await startBtn.click();

  await page.newGame();
  const freeSel2 = registry["modal-box"].findAll((el) => el.id === "new-free-mulligans")[0];
  const roiSel2 = registry["modal-box"].findAll((el) => el.id === "new-range-of-influence")[0];

  await page.rematchLastTable();

  // Drive pilotStateToFrame -> seatPanel end-to-end with in_range: false vs true vs omitted
  page.state.header = {
    seats: [
      { seat: 0, deck_id: "d0", commanders: ["Chulane"], pilot: "Mensch" },
      { seat: 1, deck_id: "d1", commanders: ["Kinnan"], pilot: "KI" },
      { seat: 2, deck_id: "d2", commanders: ["Tymna"], pilot: "KI" },
      { seat: 3, deck_id: "d3", commanders: ["Kraum"], pilot: "KI" },
    ],
  };
  const frame = page.pilotStateToFrame({
    seat: 0,
    decision_class: "priority",
    prompt: "Pass",
    pilot_state: {
      turn: 1,
      phase: "PRECOMBAT_MAIN",
      step: "PRECOMBAT_MAIN",
      active_player_id: "p0",
      players: [
        { seat: 0, player_id: "p0", life: 40, in_range: true, battlefield: [], graveyard: [], command: [], exile: [] },
        { seat: 1, player_id: "p1", life: 40, in_range: true, battlefield: [], graveyard: [], command: [], exile: [] },
        { seat: 2, player_id: "p2", life: 40, in_range: false, battlefield: [], graveyard: [], command: [], exile: [] },
        { seat: 3, player_id: "p3", life: 40, battlefield: [], graveyard: [], command: [], exile: [] },
      ],
    },
  });
  const panelOut = page.seatPanel(frame.players[2], frame, {});
  const panelIn = page.seatPanel(frame.players[1], frame, {});
  const panelAbsent = page.seatPanel(frame.players[3], frame, {});
  const outBadges = panelOut.findAll((el) => el.attrs && el.attrs["data-out-of-range"] === "true");
  const inBadges = panelIn.findAll((el) => el.attrs && el.attrs["data-out-of-range"] === "true");
  const absentBadges = panelAbsent.findAll((el) => el.attrs && el.attrs["data-out-of-range"] === "true");

  console.log(JSON.stringify({
    posts,
    restoredFree: freeSel2.value,
    restoredRoi: roiSel2.value,
    frameInRanges: frame.players.map((p) => p.in_range ?? null),
    outBadgeTexts: outBadges.map((el) => el.textContent),
    inBadgeCount: inBadges.length,
    absentBadgeCount: absentBadges.length,
  }));
})().catch((err) => { console.error(err); process.exit(1); });
""".replace("__STATIC_DIR__", json.dumps(str(STATIC_DIR)))
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    assert data["restoredFree"] == "1"
    assert data["restoredRoi"] == "ONE"
    assert len(data["posts"]) == 2
    assert data["posts"][0]["free_mulligans"] == 1
    assert data["posts"][0]["range_of_influence"] == "ONE"
    assert data["posts"][1]["free_mulligans"] == 1
    assert data["posts"][1]["range_of_influence"] == "ONE"
    assert data["frameInRanges"] == [True, True, False, None]
    assert data["outBadgeTexts"] == ["Out of range"]
    assert data["inBadgeCount"] == 0
    assert data["absentBadgeCount"] == 0


def test_interactive_session_forwards_prepared_table_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    decks = (_deck("d1", "Chulane, Teller of Tales"), _deck("d2", "Kinnan, Bonder Prodigy"))
    prepared = prepare_game(
        decks,
        seed=9,
        game_id="g-int-opts",
        human_seats=[0],
        decision_timeout_seconds=0,
        free_mulligans=1,
        range_of_influence="ONE",
    )
    seen_create_payloads: list[dict[str, Any]] = []

    class _FakeClient:
        shutdown_disposition = "graceful_shutdown"
        _transport_failure = None
        _process = None

        def start(self) -> None:
            return None

        def close(self) -> str:
            return "graceful_shutdown"

        def kill(self) -> None:
            return None

        def request(
            self, message_type: str, payload: dict[str, Any] | None = None
        ) -> dict[str, Any]:
            if message_type == "start_engine":
                return {"lane": FULL_GAME_LANE}
            if message_type == "get_provider_version":
                return {
                    "engine": "xmage",
                    "engine_commit": prepared.scenario.xmage_commit,
                    "bridge_version": prepared.scenario.bridge_version,
                }
            if message_type == "get_capabilities":
                return {"lane": FULL_GAME_LANE, "supports_full_game": True}
            if message_type == "import_deck":
                return {"deck_handle": {"handle_id": "h-deck"}}
            if message_type == "create_full_game":
                seen_create_payloads.append(dict(payload or {}))
                raise play.FullGameCancelled("stop after capture")
            return {}

    monkeypatch.setattr(XmageFullGameRunner, "_validate_handshake", lambda *_a, **_kw: None)
    session = play.InteractiveGameSession(
        tmp_path,
        prepared,
        human_seats=[0],
        decision_timeout_seconds=0,
        command=("java", "-jar", "x.jar", "full-game"),
        client_factory=lambda *_a, **_kw: _FakeClient(),  # type: ignore[arg-type,return-value]
    )
    session._run()

    assert len(seen_create_payloads) == 1
    assert seen_create_payloads[0]["free_mulligans"] == 1
    assert seen_create_payloads[0]["range_of_influence"] == "ONE"
    assert seen_create_payloads[0]["human_seats"] == [0]
    assert seen_create_payloads[0]["decision_timeout_seconds"] == 0
