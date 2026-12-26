"""PLAY page R4-play-02 tests (#2566): the page script runs as written in node on a small DOM and
server stand-in (tests/fixtures/play_page_harness.js).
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
    ("viewed", "shown"), [(3, 6), (1, 3), (0, 1)], ids=["at-end", "second", "first"]
)
def test_the_end_of_a_watched_game_reloads_every_frame_and_keeps_the_viewed_decision(
    viewed: int, shown: int
) -> None:
    """While the game runs the server leaves the AI passes and declined offers out and numbers the rest anew."""
    out = run_page(
        f"""
const frame = (seat, chosen, cls = "priority") => ({{ turn: 2, phase: "precombat_main", step: "precombat_main",
  active_seat: 0, seat, decision_class: cls, prompt: "Act", options: 2, chosen: [chosen],
  stack: [], players: [{{ seat: 0, life: 40, battlefield: [], graveyard: [], exile: [] }},
  {{ seat: 1, life: 40, battlefield: [], graveyard: [], exile: [] }}] }});
const full = [frame(1, "Pass priority"), frame(0, "Pass priority"), {{ ...frame(1, "To hand", "choose_use"), declined: true }},
  frame(1, "Cast Shock"),
  frame(1, "Pass priority"), frame(0, "Play Island"), frame(0, "Pass priority")]
  .map((f, i) => ({{ ...f, n: i + 1 }}));
const reduced = full.filter((f) => !(f.seat === 1 && ["Pass priority", "To hand"].includes(f.chosen[0])))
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
    assert out["numbers"] == [1, 2, 3, 4, 5, 6, 7]
    assert out["index"] == shown


def test_prefetched_game_end_reloads_from_zero_and_reanchors() -> None:
    """When hands_revealed arrives in a prefetched state, loadMoreOnce still reloads from start=0."""
    out = run_page(
        """
const frame = (seat, chosen) => ({ turn: 2, phase: "precombat_main", step: "precombat_main",
  active_seat: 0, seat, decision_class: "priority", prompt: "Act", options: 2, chosen: [chosen],
  stack: [], players: [{ seat: 0, life: 40, battlefield: [], graveyard: [], exile: [] },
  { seat: 1, life: 40, battlefield: [], graveyard: [], exile: [] }] });
const full = [frame(1, "Pass priority"), frame(0, "Pass priority"), frame(1, "Cast Shock"),
  frame(0, "Pass priority")].map((f, i) => ({ ...f, n: i + 1 }));
const reduced = full.filter((f) => !(f.seat === 1 && f.chosen[0] === "Pass priority"))
  .map((f, i) => ({ ...f, n: i + 1 }));
await start();
const asked = [];
routes = (path) => {
  if (!path.startsWith("/api/play/g1?")) return {};
  const from = Number(new URL(path, "http://studio").searchParams.get("start"));
  asked.push(from);
  return { game_id: "g1", interactive: true, running: false, hands_revealed: true, revision: 5,
    header: { human_seats: [0], seats: [] }, human_seats: [0], pending_decision: null,
    frames: full.slice(from), start: from, total: full.length, result: { status: "finished" } };
};
Object.assign(state, { gameId: "g1", interactive: true, running: true, humanSeats: [0],
  frames: reduced.slice(0, 3), index: 1, handsRevealed: false, pendingDecision: null, revision: 4 });
const prefetched = {
  game_id: "g1", interactive: true, running: false, hands_revealed: true, revision: 5,
  header: { human_seats: [0], seats: [] }, human_seats: [0], pending_decision: null,
  frames: full.slice(3), start: 3, total: full.length, result: { status: "finished" }
};
await loadMore({ prefetched });
console.log(JSON.stringify({ asked, numbers: state.frames.map((f) => f.n), index: state.index }));
"""
    )
    assert out["asked"] == [0]
    assert out["numbers"] == [1, 2, 3, 4]
    assert out["index"] == 2


def test_reanchor_survives_mid_reload_gap_until_all_frames_load() -> None:
    """If a multi-page reload after hands_revealed breaks on a gap, reanchor stays armed."""
    out = run_page(
        """
const frame = (seat, chosen) => ({ turn: 2, phase: "precombat_main", step: "precombat_main",
  active_seat: 0, seat, decision_class: "priority", prompt: "Act", options: 2, chosen: [chosen],
  stack: [], players: [{ seat: 0, life: 40, battlefield: [], graveyard: [], exile: [] },
  { seat: 1, life: 40, battlefield: [], graveyard: [], exile: [] }] });
const full = [frame(1, "Pass priority"), frame(0, "Pass priority"), frame(1, "Cast Shock"),
  frame(0, "Pass priority")].map((f, i) => ({ ...f, n: i + 1 }));
const reduced = full.filter((f) => !(f.seat === 1 && f.chosen[0] === "Pass priority"))
  .map((f, i) => ({ ...f, n: i + 1 }));
await start();
let calls = 0;
routes = (path) => {
  if (!path.startsWith("/api/play/g1?")) return {};
  const from = Number(new URL(path, "http://studio").searchParams.get("start"));
  calls += 1;
  if (calls === 1) {
    return { game_id: "g1", interactive: true, running: false, hands_revealed: true, revision: 5,
      header: { human_seats: [0], seats: [] }, human_seats: [0], pending_decision: null,
      frames: full.slice(0, 2), start: 0, total: full.length, result: { status: "finished" } };
  }
  if (calls === 2) {
    return { game_id: "g1", interactive: true, running: false, hands_revealed: true, revision: 5,
      header: { human_seats: [0], seats: [] }, human_seats: [0], pending_decision: null,
      frames: full.slice(2), start: 2, total: full.length, result: { status: "finished" } };
  }
  return { game_id: "g1", interactive: true, running: false, hands_revealed: true, revision: 5,
    header: { human_seats: [0], seats: [] }, human_seats: [0], pending_decision: null,
    frames: full.slice(from), start: from, total: full.length, result: { status: "finished" } };
};
Object.assign(state, { gameId: "g1", interactive: true, running: true, humanSeats: [0],
  frames: reduced.slice(0, 3), index: 1, handsRevealed: false, pendingDecision: null, revision: 4 });
const prefetched = {
  game_id: "g1", interactive: true, running: false, hands_revealed: true, revision: 5,
  header: { human_seats: [0], seats: [] }, human_seats: [0], pending_decision: null,
  frames: full.slice(3), start: 3, total: full.length, result: { status: "finished" }
};
const origReset = resetSnapshotStore;
resetSnapshotStore = () => {
  origReset();
  const realStore = snapshotStore();
  const origAdmit = realStore.admit.bind(realStore);
  let forceGap = true;
  realStore.admit = (packet) => {
    if (forceGap && packet.start === 2) { forceGap = false; return { accepted: [], gap: true }; }
    return origAdmit(packet);
  };
};
await loadMore({ prefetched });
const mid = { reanchor: state.reanchor, len: state.frames.length, index: state.index };
await loadMore();
console.log(JSON.stringify({ mid, reanchorAfter: state.reanchor, len: state.frames.length, index: state.index }));
"""
    )
    assert out["mid"]["len"] == 2 and out["mid"]["reanchor"] is not None
    assert out["reanchorAfter"] is None and out["len"] == 4 and out["index"] == 2
