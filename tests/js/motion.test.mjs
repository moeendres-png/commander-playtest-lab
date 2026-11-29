// node --test tests/js/  (#1937 MP-12, decoupled non-blocking animation pipeline)
// The pure logic of static/motion.js: speed levels, durations, pacing, the FLIP plan and the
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

test("pacing staggers a batch, compresses it into the 1.5 s window and scales with speed", () => {
  assert.equal(M.pacingDelayMs(0, 10, "1x", false), 0);
  assert.equal(M.pacingDelayMs(3, 1, "1x", false), 0);
  assert.equal(M.pacingDelayMs(1, 10, "1x", false), 35);
  assert.equal(M.pacingDelayMs(2, 10, "1x", false), 70);
  assert.equal(M.pacingDelayMs(2, 10, "2x", false), 35);
  assert.equal(M.pacingDelayMs(5, 10, "instant", false), 0);
  assert.equal(M.pacingDelayMs(5, 10, "1x", true), 0);
  // A 60-permanent batch: the last item still starts inside the cascade window (V-03).
  const last = M.pacingDelayMs(59, 60, "1x", false);
  assert.ok(last > 0 && last <= M.PACING_WINDOW_MS, `last delay ${last} within window`);
  assert.equal(M.PACING_WINDOW_MS, 1500);
  assert.equal(M.PACING_STEP_MS, 35);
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
