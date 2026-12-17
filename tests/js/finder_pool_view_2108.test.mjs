import test from "node:test";
import assert from "node:assert/strict";
import {createRequire} from "node:module";

const P = createRequire(import.meta.url)("../../src/commander_lab/studio/static/finder_pool_view.js");

test("tierFromH stays fail-closed when gate is STOP and maps H alone when PASS", () => {
  const stopGate = {release_status: "STOP", live_sf_tiers_enabled: false};
  for (const h of [0, 20, 25, 45, 60, 75, 90, 100]) {
    assert.equal(P.tierFromH(h, stopGate), null);
    assert.equal(P.tierFromH(h, null), null);
  }
  const passGate = {release_status: "PASS", live_sf_tiers_enabled: true};
  assert.equal(P.tierFromH(100, passGate), "S");
  assert.equal(P.tierFromH(90, passGate), "S");
  assert.equal(P.tierFromH(85, passGate), "A");
  assert.equal(P.tierFromH(75, passGate), "A");
  assert.equal(P.tierFromH(70, passGate), "B");
  assert.equal(P.tierFromH(60, passGate), "B");
  assert.equal(P.tierFromH(55, passGate), "C");
  assert.equal(P.tierFromH(45, passGate), "C");
  assert.equal(P.tierFromH(40, passGate), "D");
  assert.equal(P.tierFromH(25, passGate), "D");
  assert.equal(P.tierFromH(20, passGate), "F");
  assert.equal(P.tierFromH(0, passGate), "F");
  assert.equal(P.tierFromH(null, passGate), null);
});

test("projectPoolBoard rejects context drift, tier leaks while STOP, and HOLD violations", () => {
  const basePayload = {
    deck: "chulane",
    commander: P.DECKS.chulane,
    players: 6,
    bracket: 3,
    h_determines_tier_alone: true,
    release_gate: {release_status: "STOP", live_sf_tiers_enabled: false},
    rows: [
      {
        oracle_id: P.CARPET_OF_FLOWERS_OID,
        name: "Carpet of Flowers",
        status: "hold",
        h: null,
        tier: null,
        pool_status: "relevant_owned",
      },
    ],
  };

  const ok = P.projectPoolBoard(basePayload, "chulane", 6, 3);
  assert.equal(ok.live_sf_tiers_enabled, false);
  assert.equal(ok.rows[0].tier, null);

  assert.throws(() => P.projectPoolBoard(basePayload, "tam", 6, 3), /scope/);
  assert.throws(() => P.projectPoolBoard(basePayload, "chulane", 8, 3), /scope/);
  assert.throws(() => P.projectPoolBoard(basePayload, "chulane", 6, 4), /scope/);
  assert.throws(() => P.projectPoolBoard(basePayload, "chulane", 4, 3), /scope/);

  const tierLeak = structuredClone(basePayload);
  tierLeak.rows[0].tier = "S";
  assert.throws(() => P.projectPoolBoard(tierLeak, "chulane", 6, 3), /tier_leak/);

  const holdLeak = structuredClone(basePayload);
  holdLeak.rows[0].h = 75;
  holdLeak.rows[0].status = "reviewed";
  assert.throws(() => P.projectPoolBoard(holdLeak, "chulane", 6, 3), /hold_violation/);
});

test("filterRows reversibly hides over_budget_hidden and preserves unknown prices", () => {
  const rows = [
    {oracle_id: "1", name: "Owned Card", pool_status: "relevant_owned", status: "reviewed", h: 85, land: false, role: "ramp"},
    {oracle_id: "2", name: "Budget Card", pool_status: "relevant_within_budget", status: "single", h: 65, land: false, role: "draw"},
    {oracle_id: "3", name: "Expensive Card", pool_status: "over_budget_hidden", status: "reviewed", h: 90, land: false, role: "interaction"},
    {oracle_id: "4", name: "TRC Unknown", pool_status: "price_unknown", status: "unrated", h: null, land: false, role: ""},
  ];

  const hiddenDefault = P.filterRows(rows, {poolStatus: "all", includeHidden: false});
  assert.deepEqual(hiddenDefault.map(r => r.oracle_id), ["1", "2", "4"]);

  const revealed = P.filterRows(rows, {poolStatus: "all", includeHidden: true});
  assert.deepEqual(revealed.map(r => r.oracle_id), ["1", "2", "3", "4"]);

  const activeOnly = P.filterRows(rows, {poolStatus: "active", includeHidden: true});
  assert.deepEqual(activeOnly.map(r => r.oracle_id), ["1", "2"]);

  const unknownOnly = P.filterRows(rows, {poolStatus: "price_unknown", includeHidden: false});
  assert.deepEqual(unknownOnly.map(r => r.oracle_id), ["4"]);

  // Tier filter stays closed while releaseGate is STOP
  const lockedTier = P.filterRows(rows, {
    poolStatus: "all",
    includeHidden: true,
    tier: "S",
    releaseGate: {live_sf_tiers_enabled: false},
  });
  assert.deepEqual(lockedTier, []);

  // Tier filter works strictly from H when unlocked
  const unlockedTier = P.filterRows(rows, {
    poolStatus: "all",
    includeHidden: true,
    tier: "S",
    releaseGate: {live_sf_tiers_enabled: true},
  });
  assert.deepEqual(unlockedTier.map(r => r.oracle_id), ["3"]);
});

test("toggleCompare supports up to 4 cards and blocks a 5th selection", () => {
  let ids = [];
  ids = P.toggleCompare(ids, "a");
  ids = P.toggleCompare(ids, "b");
  ids = P.toggleCompare(ids, "c");
  ids = P.toggleCompare(ids, "d");
  assert.deepEqual(ids, ["a", "b", "c", "d"]);

  // Adding 5th is ignored
  ids = P.toggleCompare(ids, "e");
  assert.deepEqual(ids, ["a", "b", "c", "d"]);

  // Removing one allows adding a replacement
  ids = P.toggleCompare(ids, "b");
  assert.deepEqual(ids, ["a", "c", "d"]);
  ids = P.toggleCompare(ids, "e");
  assert.deepEqual(ids, ["a", "c", "d", "e"]);
});
