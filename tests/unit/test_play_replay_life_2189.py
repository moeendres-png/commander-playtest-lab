"""Public life-total observations, not attributed damage or decision classifications."""

import subprocess
from pathlib import Path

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
