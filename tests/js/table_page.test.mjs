// The table page's pure helpers: which stack a card lies in and where it lies on the mat.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const T = createRequire(import.meta.url)("../../src/commander_lab/studio/static/tisch.js");
let serial = 0;
const card = (over = {}) => ({ card_id: `c${++serial}`, name: `Card ${serial}`, type: "Creature", mana_value: 2, colors: "G", roles: [], quantity: 1, zone: "main", basic: false, ...over });
const many = (n, over) => Array.from({ length: n }, () => card(over));

test("the curve keeps an empty step, caps at 7+, and keeps unknown values and lands apart", () => {
  const groups = T.stacks([card({ zone: "commander", mana_value: 5 }), card({ mana_value: 1 }), card({ mana_value: 3 }), card({ mana_value: 9 }), card({ mana_value: null }), card({ type: "Land", mana_value: 0, quantity: 8, basic: true })], "curve");
  assert.deepEqual(groups.map((g) => [g.key, g.count]), [["1", 1], ["2", 0], ["3", 1], ["4", 0], ["5", 0], ["6", 0], ["7", 1], ["unknown", 1], ["land", 8]]);
});

test("one card lies in exactly one stack in every order", () => {
  const cards = [card({ roles: ["ramp", "card_draw"] }), card({ roles: ["board_wipe", "removal"] }), card({ roles: ["something_new"] }), card(), card({ colors: "WU" }), card({ colors: "" }), card({ type: "Land" })];
  for (const mode of ["curve", "type", "role", "color"]) assert.equal(T.stacks(cards, mode).reduce((n, g) => n + g.cards.length, 0), cards.length, mode);
  assert.deepEqual(T.stacks(cards, "role").map((g) => g.key), ["ramp", "wipe", "other", "none", "land"]);
  assert.deepEqual(T.stacks(cards, "color").map((g) => g.key), ["G", "multi", "none", "land"]);
});

const groupsOf = (...sizes) => sizes.map((n, i) => ({ key: String(i), count: n, cards: many(n) }));
test("standing stacks stay inside the mat and keep every name line visible", () => {
  for (const [width, height] of [[984, 610], [1900, 1000], [725, 400], [700, 330]]) {
    const groups = groupsOf(12, 18, 11, 10, 7, 3, 2, 19), plan = T.layoutStanding(groups, width, height);
    assert.ok(plan, `${width}x${height}`);
    assert.equal(plan.places.size, 82);
    const columns = new Map();
    for (const spot of plan.places.values()) {
      assert.ok(spot.x >= 0 && spot.x + plan.card <= width + 1 && spot.y >= -1 && spot.y <= plan.height, JSON.stringify([width, height, spot]));
      if (!columns.has(spot.column)) columns.set(spot.column, []);
      columns.get(spot.column).push(spot.y);
    }
    for (const ys of columns.values()) for (let i = 1; i < ys.length; i += 1) assert.ok(ys[i] - ys[i - 1] >= plan.card * 0.157, `name line hidden at ${width}x${height}`);
  }
});

test("a mat too narrow for standing stacks says so, and lying rows take over", () => {
  const groups = groupsOf(12, 18, 11, 10, 7, 3, 2, 19);
  assert.equal(T.layoutStanding(groups, 420, 600), null);
  const plan = T.layoutLying(groups, 358);
  assert.equal(plan.places.size, 82);
  for (const spot of plan.places.values()) assert.ok(spot.x >= 0 && spot.x + plan.card <= 359);
});

test("changes count copies per card in both directions", () => {
  const list = (...entries) => entries.map(([card_id, quantity]) => ({ card_id, quantity }));
  const { added, removed } = T.changes(list(["forest", 5], ["new", 1]), list(["forest", 8], ["old", 1]));
  assert.deepEqual([...added], [["new", 1]]);
  assert.deepEqual([...removed], [["forest", 3], ["old", 1]]);
});

test("one card's copies change without touching the rest, whatever its id", () => {
  const before = [{ card_id: "cmd", quantity: 1, zone: "commander" }, { card_id: "forest", quantity: 8, zone: "main" }, { card_id: "scryfall:x", quantity: 1, zone: "main" }];
  assert.deepEqual(T.withDelta(before, "scryfall:x", -1), before.slice(0, 2));
  assert.equal(T.withDelta(before, "forest", -1)[1].quantity, 7);
  assert.deepEqual(T.withDelta(before, "new", 1)[3], { card_id: "new", quantity: 1, zone: "main" });
  assert.deepEqual(T.withDelta(before, "absent", -1), before);
  assert.equal(T.sameList(before, [...before].reverse()), true);
  assert.equal(T.sameList(before, T.withDelta(before, "forest", 1)), false);
});
