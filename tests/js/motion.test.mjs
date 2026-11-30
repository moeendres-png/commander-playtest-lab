// node --test tests/js/  (#1937 MP-12, decoupled non-blocking animation pipeline)
// The pure logic of static/motion.js: speed levels, durations, the FLIP plan and the
// layer budget. The pipeline is cosmetic only — these tests pin that it can never invent a
// duration, a layer or a movement the snapshot did not make.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const SOURCE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src/commander_lab/studio/static/motion.js");
const M = require(SOURCE);

test("speed levels are exactly 1x, 2x and Instant (issue #1937)", () => {
  assert.deepEqual(M.SPEED_LEVELS.map((level) => level.id), ["1x", "2x", "instant"]);
  assert.equal(M.speedFactor("1x"), 1);
  assert.equal(M.speedFactor("2x"), 2);
  assert.equal(M.speedFactor("instant"), Infinity);
  assert.equal(M.normalizeSpeedId("2x"), "2x");
  assert.equal(M.normalizeSpeedId("bogus"), "1x");
  assert.equal(M.normalizeSpeedId(undefined), "1x");
  assert.equal(M.DEFAULT_SPEED_ID, "1x");
});

test("durations come from the FEELS timing basis and scale with the speed level", () => {
  assert.equal(M.MOVE_MS, 200);
  assert.equal(M.ENTER_MS, 150);
  assert.equal(M.planFor("move", "1x", false), 200);
  assert.equal(M.planFor("move", "2x", false), 100);
  assert.equal(M.planFor("enter", "1x", false), 150);
  assert.equal(M.planFor("enter", "2x", false), 75);
  // No cosmetic animation may reach the 300 ms standard-motion ceiling of the FEELS basis.
  for (const kind of ["move", "enter"]) assert.ok(M.planFor(kind, "1x", false) < 300);
});

test("instant and reduced motion never move anything", () => {
  assert.equal(M.planFor("move", "instant", false), 0);
  assert.equal(M.planFor("enter", "instant", false), 0);
  assert.equal(M.planFor("move", "1x", true), 0);
  assert.equal(M.planFor("move", "2x", true), 0);
  // Reduced motion replaces movement with the 150 ms opacity crossfade for new elements.
  assert.equal(M.planFor("enter", "1x", true), 150);
  assert.equal(M.planFor("enter", "2x", true), 150);
});

test("no stagger or delay exists: all animations of one snapshot start together (V-06)", () => {
  assert.equal(M.pacingDelayMs, undefined);
  assert.equal(M.PACING_STEP_MS, undefined);
  assert.equal(M.PACING_WINDOW_MS, undefined);
});

test("planFlips: moved cards get the inverse offset, new cards enter, gone cards stay gone", () => {
  const before = new Map([
    ["a", { x: 0, y: 0 }],
    ["b", { x: 100, y: 0 }],
    ["c", { x: 200, y: 0 }],
    ["d", { x: 300, y: 0 }],
  ]);
  const after = new Map([
    ["a", { x: 0, y: 0 }],
    ["b", { x: 60, y: 10 }],
    ["c", { x: 200, y: 1 }],
    ["e", { x: 400, y: 0 }],
  ]);
  const plan = M.planFlips(before, after);
  // b moved; c shifted by exactly the 1 px noise threshold and does not animate; d vanished and
  // is not resurrected; e is new.
  assert.deepEqual(plan.moves, [{ id: "b", dx: 40, dy: -10 }]);
  assert.deepEqual(plan.enters, ["e"]);
  // First render (nothing before) or a board with no card in common (another game): the board
  // simply is there — nothing moves, nothing fades in.
  assert.deepEqual(M.planFlips(new Map(), after), { moves: [], enters: [] });
  assert.deepEqual(M.planFlips(new Map([["z", { x: 0, y: 0 }]]), after), { moves: [], enters: [] });
  assert.deepEqual(M.planFlips(null, after), { moves: [], enters: [] });
  assert.deepEqual(M.planFlips(before, null), { moves: [], enters: [] });
});

test("keyframes animate transform and opacity only", () => {
  for (const frames of [M.moveKeyframes(12, -8), M.enterKeyframes()]) {
    for (const frame of frames) {
      for (const key of Object.keys(frame)) assert.ok(["transform", "opacity"].includes(key), key);
    }
  }
  assert.equal(M.moveKeyframes(12, -8)[0].transform, "translate(12px, -8px)");
  assert.equal(M.moveKeyframes(12, -8)[1].transform, "none");
  // a resting transform (a tapped card's rotation) is kept at both ends
  const kept = M.moveKeyframes(12, -8, "matrix(0, 1, -1, 0, 0, 0)");
  assert.equal(kept[0].transform, "translate(12px, -8px) matrix(0, 1, -1, 0, 0, 0)");
  assert.equal(kept[1].transform, "translate(0px, 0px) matrix(0, 1, -1, 0, 0, 0)");
  assert.deepEqual(M.enterKeyframes(), [{ opacity: "0" }, { opacity: "1" }]);
});

test("layer budget enforces the 20-layer cap and frees on release", () => {
  assert.equal(M.LAYER_CAP, 20);
  const budget = new M.LayerBudget(M.LAYER_CAP);
  for (let i = 0; i < 20; i++) assert.equal(budget.tryAcquire(), true);
  assert.equal(budget.tryAcquire(), false);
  assert.equal(budget.active, 20);
  budget.release();
  assert.equal(budget.active, 19);
  assert.equal(budget.tryAcquire(), true);
  budget.reset();
  assert.equal(budget.active, 0);
  budget.release();
  assert.equal(budget.active, 0);
});

test("watchdog TTL is the FEELS V-07 hard cap of 2,500 ms", () => {
  assert.equal(M.WATCHDOG_MS, 2500);
});
