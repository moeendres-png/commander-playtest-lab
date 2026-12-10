"""Public life-total observations, not attributed damage or decision classifications."""

import subprocess
from pathlib import Path

from tests.unit.test_play_event_index_2032 import _PAGE_GRABS, _PAGE_PREAMBLE, _run_node

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_replay_life_changes_group_adjacent_public_totals_by_seat() -> None:
    result = subprocess.run(
        [
            "node",
            "-e",
            r"""
const assert = require("node:assert/strict");
const replay = require("./replay.js");
const frame = (n, entries) => ({ n, turn: 2, players: entries.map(([seat, life]) => ({ seat, life })) });
const before = [[0, 40], [1, 25], [2, 19], [3, 10], [4, 33], [5, 12]];
const frames = [
  frame(10, before),
  { ...frame(11, [[5, 0], [3, 10], [2, null], [1, 25], [4, 33], [0, 43]]),
    decision_class: "priority", chosen: ["Pass priority"] },
  frame(12, [[0, 43], [2, 15], [3, 10], [4, 33], [5, 0]]),
  frame(13, [[0, 43], [1, 22], [2, 15], [3, 10], [4, "0"], [5, -2]]),
  frame(15, [[0, 12], [1, 22], [2, 10], [3, 10], [4, 3], [5, -2]]), // missing n=14
  { n: 16, players: null }, // unavailable frame
  frame(17, [[0, 1], [1, 22], [2, 6], [3, 0], [4, 2], [4, 8], [5, -2]]),
  frame(18, [[0, 1], [1, 22], [2, 6], [3, null], [4, 5], [5, -2], [null, 9]]),
  frame(19, [[0, 1], [1, 22], [2, 6], [3, 1], [4, 5], [5, -2], [null, 3]]),
  frame(20, [[0, 1], [1, 22], [2, 6], [3, 1], [4, 5], [5, -1], [5, -3]]),
  frame(undefined, [[0, 33]]), // adjacency cannot be verified
];
const events = replay.buildLifeChangeIndex(frames);
assert.deepEqual(events.map(({ frameIndex, turn, changes }) => ({ frameIndex, turn, changes })), [
  { frameIndex: 1, turn: 2, changes: [
    { seat: 0, oldLife: 40, newLife: 43, delta: 3 },
    { seat: 5, oldLife: 12, newLife: 0, delta: -12 },
  ] },
  { frameIndex: 3, turn: 2, changes: [{ seat: 5, oldLife: 0, newLife: -2, delta: -2 }] },
]);
assert.equal(replay.stepEvent(events, 1, 1).frameIndex, 3);
assert.equal(replay.stepEvent(events, 3, -1).frameIndex, 1);
assert.deepEqual(replay.buildLifeChangeIndex(null), []);
""",
        ],
        capture_output=True,
        text=True,
        cwd=STATIC,
    )
    assert result.returncode == 0, result.stderr


def test_life_replay_keyboard_keeps_the_window_bounded_at_a_distant_frame() -> None:
    data = _run_node(
        _PAGE_PREAMBLE
        + _PAGE_GRABS
        + r"""
const frames = Array.from({ length: 2502 }, (_, index) => ({
  n: index + 1, decision_class: "priority", chosen: ["Pass priority"],
  players: [{ seat: 0, life: 40 + index }],
}));
const tl = freshPage(frames, {});
tl.querySelector = () => buttons(tl).find((button) => button.dataset.lifeFilter === "true");
state.eventOpen = true;
state.eventFilter = "life";
renderReplayTimeline();
function observed() {
  const visible = rows(tl);
  return {
    current: state.index, count: visible.length, first: visible[0].dataset.frameIndex,
    last: visible.at(-1).dataset.frameIndex,
    focus: visible.find((row) => row.focused)?.dataset.frameIndex || null,
    more: buttons(tl).some((button) => button.textContent === "Show all 2501 events"),
  };
}
function arrow(key) { tl.querySelectorAll(".event-list")[0].dispatch("keydown", { key, preventDefault() {} }); }
const initial = observed();
go(150);
arrow("ArrowDown");
const boundary = observed();
arrow("ArrowUp");
const back = observed();
go(2400); // range position changed without explicitly opening the full list
arrow("ArrowDown");
const distant = observed();
buttons(tl).find((button) => button.textContent === "Show all 2501 events").click();
const expanded = observed();
buttons(tl).find((button) => button.textContent === "All (0)").click();
buttons(tl).find((button) => button.textContent === "Life changes").click();
const reopened = observed();
console.log(JSON.stringify({ initial, boundary, back, distant, expanded, reopened }));
"""
    )
    assert data == {
        "initial": {
            "current": 0,
            "count": 150,
            "first": "1",
            "last": "150",
            "focus": None,
            "more": True,
        },
        "boundary": {
            "current": 151,
            "count": 150,
            "first": "151",
            "last": "300",
            "focus": "151",
            "more": True,
        },
        "back": {
            "current": 150,
            "count": 150,
            "first": "1",
            "last": "150",
            "focus": "150",
            "more": True,
        },
        "distant": {
            "current": 2401,
            "count": 101,
            "first": "2401",
            "last": "2501",
            "focus": "2401",
            "more": True,
        },
        "expanded": {
            "current": 2401,
            "count": 2501,
            "first": "1",
            "last": "2501",
            "focus": "2401",
            "more": False,
        },
        "reopened": {
            "current": 2401,
            "count": 150,
            "first": "1",
            "last": "150",
            "focus": None,
            "more": True,
        },
    }


def test_life_replay_events_toggle_does_not_report_zero_when_only_life_changes_exist() -> None:
    data = _run_node(
        _PAGE_PREAMBLE
        + _PAGE_GRABS
        + r"""
const frame = (n, life) => ({
  n, turn: 1, decision_class: "priority", chosen: ["Pass priority"], players: [{ seat: 0, life }],
});
function toggleText(frames) {
  const tl = freshPage(frames, {});
  renderReplayTimeline();
  return buttons(tl).find((button) => button.textContent.startsWith("Events"))?.textContent;
}
const changed = toggleText([frame(1, 40), frame(2, 39)]);
const unchanged = toggleText([frame(1, 40), frame(2, 40)]);
const classified = toggleText([
  frame(1, 40), { ...frame(2, 39), decision_class: "choose_use", chosen: ["Yes"], _ans: "Yes" },
]);
console.log(JSON.stringify({ changed, unchanged, classified }));
"""
    )
    assert data == {"changed": "Events", "unchanged": "Events (0)", "classified": "Events (1)"}
