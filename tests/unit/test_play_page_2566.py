"""PLAY page fixes of #2566 (code review R4-play): the page script runs as written in node, on a
small DOM and server stand-in (tests/fixtures/play_page_harness.js). No engine: every option is
the test's own engine-shaped decision, and the page only ever sends an id that decision offers.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"
HARNESS = ROOT / "tests" / "fixtures" / "play_page_harness.js"


def _page_scripts() -> list[str]:
    """The page's own script list in load order, without the shell (stubbed by the harness)."""
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    names = re.findall(r'<script src="([\w.]+)"></script>', html)
    return [name for name in names if name not in {"ui.js", "shell.js", "partie_tisch.js"}]


def run_page(scenario: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    sources = [HARNESS.read_text(encoding="utf-8")]
    for name in _page_scripts():
        source = (STATIC / name).read_text(encoding="utf-8")
        if name == "partie.js":
            assert source.rstrip().endswith("start();")
            source = source.rstrip().removesuffix("start();")
        sources.append(source)
    sources.append(
        "(async () => {\n"
        + scenario
        + "\n})().then(() => process.exit(0), (error) => { console.error(error); process.exit(1); });"
    )
    proc = subprocess.run(
        [node, "-"], input="\n".join(sources), capture_output=True, encoding="utf-8", timeout=60
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads([line for line in proc.stdout.splitlines() if line.strip()][-1])


# --- R4-play-01: a card with several engine options is a choice of the player ---------------------

_LAND = {
    "option_id": "o_land",
    "option_type": "play_land",
    "label": "Ketria Triome — Play Ketria Triome",
    "metadata": {"source_object_id": "h_triome", "ability_type": "play_land"},
}
_CYCLING = {
    "option_id": "o_cycling",
    "option_type": "activated_ability",
    "label": "Ketria Triome — Cycling {3}",
    "metadata": {"source_object_id": "h_triome", "ability_type": "activated"},
}
_CAST = {
    "option_id": "o_cast",
    "option_type": "cast_spell",
    "label": "Krosan Tusker — Cast Krosan Tusker",
    "metadata": {"source_object_id": "h_tusker", "ability_type": "spell"},
}
_TUSKER_CYCLING = {
    "option_id": "o_landcycling",
    "option_type": "activated_ability",
    "label": "Krosan Tusker — Basic landcycling {2}{G}",
    "metadata": {"source_object_id": "h_tusker", "ability_type": "activated"},
}
_PASS = {"option_id": "o_pass", "option_type": "pass_priority", "label": "Pass priority"}


def _setup(options: list[dict]) -> str:
    """A live priority decision of seat 0 and the rendered hand tile of the first option's card."""
    return f"""
const options = {json.dumps(options)};
Object.assign(state, {{ gameId: "g1", interactive: true, running: true, humanSeats: [0],
  pendingDecision: {{ decision_id: "d1", seat: 0, decision_class: "priority", legal_options: options,
    minimum_selections: 1, maximum_selections: 1 }} }});
state.facts = {{
  "Ketria Triome": {{ type_line: "Land — Forest Island Mountain", mana_cost: "", oracle_text: "" }},
  "Krosan Tusker": {{ type_line: "Creature — Boar Beast", mana_cost: "{{5}}{{G}}", oracle_text: "" }},
}};
const sent = [];
submitHumanChoice = (payload) => {{ sent.push(payload.selected_option_ids[0]); }};
render = () => {{}};
const name = options[0].label.split(" — ")[0];
const handId = options[0].metadata.source_object_id;
const frame = {{ turn: 2, phase: "precombat_main", step: "precombat_main", active_seat: 0, stack: [],
  players: [{{ seat: 0, battlefield: [], mana_pool: {{}} }}] }};
const classify = () => StudioHandUX.classifyHandCards([name], [handId], {{
  pendingDecision: state.pendingDecision, frame, handSeat: 0, humanSeats: [0], facts: state.facts }})[0];
await start();
posts.length = 0;
state.gameId = "g1"; state.interactive = true; state.running = true; state.humanSeats = [0];
const info = classify();
const tile = handCardTile(name, 0, info, true);
$("hand").textContent = "";
$("hand").append(tile);
const button = tile.querySelector(".hand-card-main");
const menu = $("board-menu");
const items = () => menu.querySelectorAll("button").map((b) => b.textContent);
const pick = (at) => menu.querySelectorAll("button")[at].click();
"""


@pytest.mark.parametrize("order", [[_CYCLING, _LAND], [_LAND, _CYCLING]], ids=["cyc", "land"])
def test_a_land_with_cycling_asks_instead_of_taking_the_first_option(order: list[dict]) -> None:
    out = run_page(
        _setup([*order, _PASS])
        + """
button.click();
const first = { open: !menu.hidden, items: items(), sent: [...sent],
  focused: document.activeElement === menu.querySelectorAll("button")[0] };
const at = items().findIndex((text) => text.includes("Play land"));
pick(at);
console.log(JSON.stringify({ first, sent, closed: menu.hidden, badge: info.badgeLabel,
  aria: button.getAttribute("aria-label"), primary: info.primaryOptionId }));
"""
    )
    assert out["first"]["sent"] == [], "a click on the card must not answer by itself"
    assert out["first"]["open"] is True, "the menu must survive the click that opened it"
    assert out["first"]["focused"] is True
    expected = [o["label"] for o in order]
    assert [("Play land" in t) for t in out["first"]["items"]] == [
        "Play" in label for label in expected
    ], "engine order is kept"
    assert out["sent"] == ["o_land"]
    assert out["closed"] is True
    assert out["primary"] is None
    assert out["badge"] == "Choose action"
    assert "Choose action" in out["aria"]
    assert "Play land" not in out["aria"] and "Ability" not in out["aria"]


def test_choosing_cycling_sends_the_cycling_option() -> None:
    out = run_page(
        _setup([_CYCLING, _LAND, _PASS])
        + """
button.click();
pick(0);
console.log(JSON.stringify({ sent }));
"""
    )
    assert out["sent"] == ["o_cycling"]


def test_a_card_with_one_option_is_still_sent_directly() -> None:
    out = run_page(
        _setup([_LAND, _PASS])
        + """
button.click();
console.log(JSON.stringify({ sent, open: !menu.hidden, badge: info.badgeLabel }));
"""
    )
    assert out == {"sent": ["o_land"], "open": False, "badge": "Play land"}


def test_a_cast_chosen_from_the_menu_goes_through_the_staging_preview() -> None:
    out = run_page(
        _setup([_TUSKER_CYCLING, _CAST, _PASS])
        + """
button.click();
pick(1);
const staged = { sent: [...sent], staged: state.stagedHand && state.stagedHand.optionId };
snapshotStore().annotate(frame, "handClassified", [classify()]);
renderManaStageBar(frame, true);
const cast = $("mana-stage-bar").querySelectorAll("button")
  .find((b) => b.textContent === "Cast spell (auto-mana)");
if (cast) cast.click();
console.log(JSON.stringify({ staged, sent, offered: Boolean(cast),
  title: $("mana-stage-bar").textContent }));
"""
    )
    assert out["staged"] == {"sent": [], "staged": "o_cast"}
    assert out["offered"] is True
    assert out["sent"] == ["o_cast"]
    assert "Cast spell" in out["title"]


def test_a_menu_of_an_outdated_decision_sends_nothing() -> None:
    out = run_page(
        _setup([_CYCLING, _LAND, _PASS])
        + """
button.click();
const stale = menu.querySelectorAll("button")[0];
adoptPendingDecision({ decision_id: "d2", seat: 0, decision_class: "priority", legal_options: options });
const closed = menu.hidden;
stale.click();
console.log(JSON.stringify({ closed, sent }));
"""
    )
    assert out == {"closed": True, "sent": []}


def test_drag_and_zoom_lead_to_the_same_menu() -> None:
    out = run_page(
        _setup([_CYCLING, _LAND, _PASS])
        + """
const drag = StudioDragTargetUX.classifyHandDrag(info, state.pendingDecision, true, false, false);
// the drop handler of the page calls exactly this
onHandCardActivate(info, true);
const dropped = { items: items().length, sent: [...sent] };
closeBoardMenu(false);
tile.querySelector(".hand-zoom-btn").click();
const zoomButton = $("modal-box").querySelector("button");
const zoomLabel = zoomButton.textContent;
zoomButton.click();
console.log(JSON.stringify({ drag, dropped, zoomLabel, items: items().length, sent,
  open: !menu.hidden }));
"""
    )
    assert out["drag"]["draggable"] is True
    assert out["drag"]["primaryOptionId"] is None
    assert "choose action" in out["drag"]["dropHint"]
    assert out["dropped"] == {"items": 2, "sent": []}
    assert out["zoomLabel"] == "Choose action"
    assert out["open"] is True and out["items"] == 2 and out["sent"] == []


def test_the_castable_tray_asks_too() -> None:
    options = [
        {
            "option_id": "o_flash",
            "option_type": "cast_spell",
            "label": "Deep Analysis — Flashback",
            "metadata": {"source_object_id": "gy1"},
        },
        {
            "option_id": "o_other",
            "option_type": "activated_ability",
            "label": "Deep Analysis — Other ability",
            "metadata": {"source_object_id": "gy1"},
        },
    ]
    out = run_page(
        f"""
await start();
Object.assign(state, {{ gameId: "g1", interactive: true, running: true, humanSeats: [0],
  pendingDecision: {{ decision_id: "d1", seat: 0, decision_class: "priority",
    legal_options: {json.dumps(options)} }} }});
const sent = [];
submitHumanChoice = (payload) => {{ sent.push(payload.selected_option_ids[0]); }};
const owner = {{ seat: 0, graveyard: ["Deep Analysis"], graveyard_ids: ["gy1"] }};
renderNearHandDock(owner, 0, {{ players: [owner] }}, true);
const button = $("castable-tray").querySelector(".castable-card");
button.click();
const menu = $("board-menu");
const first = {{ sent: [...sent], open: !menu.hidden, items: menu.querySelectorAll("button").length }};
menu.querySelectorAll("button")[1].click();
console.log(JSON.stringify({{ first, sent, label: button.getAttribute("aria-label") }}));
"""
    )
    assert out["first"] == {"sent": [], "open": True, "items": 2}
    assert out["sent"] == ["o_other"]
    assert "choose action" in out["label"].lower()


def test_two_copies_of_a_card_keep_their_own_options() -> None:
    other = json.loads(json.dumps(_LAND))
    other["option_id"] = "o_land_2"
    other["metadata"]["source_object_id"] = "h_triome_2"
    out = run_page(
        _setup([_LAND, _CYCLING, other, _PASS])
        + """
const both = StudioHandUX.classifyHandCards([name, name], ["h_triome", "h_triome_2"], {
  pendingDecision: state.pendingDecision, frame, handSeat: 0, humanSeats: [0], facts: state.facts });
console.log(JSON.stringify({ ids: both.map((c) => c.optionIds) }));
"""
    )
    assert out["ids"] == [["o_land", "o_cycling"], ["o_land_2"]]


# --- R4-play-02: the "now" box prints an option count only when it has one -------------------------


@pytest.mark.parametrize(("options", "shown"), [(None, False), (2, True)])
def test_the_now_box_names_the_option_count_only_when_known(
    options: int | None, shown: bool
) -> None:
    out = run_page(
        f"""
await start();
const frame = {{ n: 1, turn: 2, phase: "precombat_main", step: "precombat_main", active_seat: 1,
  seat: 1, decision_class: "priority", prompt: "Choose priority action", options: {json.dumps(options)},
  chosen: ["Cast Shock"], stack: [], players: [{{ seat: 0, life: 40, battlefield: [], graveyard: [],
  exile: [] }}, {{ seat: 1, life: 40, battlefield: [], graveyard: [], exile: [] }}] }};
Object.assign(state, {{ gameId: "g1", interactive: false, running: false, header: {{ seats: [] }},
  frames: [frame], index: 0 }});
render();
console.log(JSON.stringify({{ text: $("now").textContent }}));
"""
    )
    assert ("options" in out["text"]) is shown, out["text"]
    assert "null" not in out["text"]


# --- R4-play-02: the ended game is numbered over every frame; the page reloads it from the start ---


@pytest.mark.parametrize(
    ("viewed", "shown"), [(3, 5), (1, 2), (0, 1)], ids=["at-end", "second", "first"]
)
def test_the_end_of_a_watched_game_reloads_every_frame_and_keeps_the_viewed_decision(
    viewed: int, shown: int
) -> None:
    """While the game runs the server leaves the AI passes out and numbers the rest anew."""
    out = run_page(
        f"""
const frame = (seat, chosen) => ({{ turn: 2, phase: "precombat_main", step: "precombat_main",
  active_seat: 0, seat, decision_class: "priority", prompt: "Act", options: 2, chosen: [chosen],
  stack: [], players: [{{ seat: 0, life: 40, battlefield: [], graveyard: [], exile: [] }},
  {{ seat: 1, life: 40, battlefield: [], graveyard: [], exile: [] }}] }});
const full = [frame(1, "Pass priority"), frame(0, "Pass priority"), frame(1, "Cast Shock"),
  frame(1, "Pass priority"), frame(0, "Play Island"), frame(0, "Pass priority")]
  .map((f, i) => ({{ ...f, n: i + 1 }}));
const reduced = full.filter((f) => !(f.seat === 1 && f.chosen[0] === "Pass priority"))
  .map((f, i) => ({{ ...f, n: i + 1 }}));
await start();
let over = false;
const asked = [];
routes = (path) => {{
  if (!path.startsWith("/api/play/g1?")) return {{}};
  const from = Number(new URL(path, "http://studio").searchParams.get("start"));
  asked.push(from);
  const all = over ? full : reduced;
  return {{ game_id: "g1", interactive: true, running: !over, hands_revealed: over,
    header: {{ human_seats: [0], seats: [] }}, human_seats: [0], pending_decision: null,
    frames: all.slice(from), start: from, total: all.length, result: null }};
}};
Object.assign(state, {{ gameId: "g1", interactive: true, running: true, humanSeats: [0],
  frames: [], index: 0, handsRevealed: false, pendingDecision: null, revision: null }});
await loadMore();
go({viewed});
over = true;
asked.length = 0;
await loadMore();
console.log(JSON.stringify({{ asked, numbers: state.frames.map((f) => f.n), index: state.index }}));
"""
    )
    assert out["asked"] == [4, 0], "the reduced list is never continued with a full-log slice"
    assert out["numbers"] == [1, 2, 3, 4, 5, 6]
    assert out["index"] == shown
