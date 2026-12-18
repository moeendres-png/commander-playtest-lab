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
  const passGate = {release_status: "PASS", live_sf_tiers_enabled: true, nonland_sf_tiers_enabled: true, land_sf_tiers_enabled: true};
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

  const l3Gate = {
    release_status: "RELEASED_NONLAND_L3_LAND_HOLD",
    live_sf_tiers_enabled: true,
    nonland_sf_tiers_enabled: true,
    land_sf_tiers_enabled: false,
  };
  assert.equal(P.tierFromH(90, l3Gate, false), "S");
  assert.equal(P.tierFromH(90, l3Gate, true), null);
});

test("projectPoolBoard validates 4-8P bracket-free contexts, tier leaks, and HOLD invariants", () => {
  assert.equal(P.BRACKETS, undefined);
  assert.deepEqual(P.PLAYERS, [4, 5, 6, 7, 8]);
  assert.deepEqual(P.FOCUS_PLAYERS, [6, 7, 8]);

  const basePayload = {
    deck: "chulane",
    commander: P.DECKS.chulane,
    players: 8,
    bracket_scoring_removed: true,
    h_determines_tier_alone: true,
    release_gate: {release_status: "STOP", live_sf_tiers_enabled: false},
    rows: [
      {
        oracle_id: P.CARPET_OF_FLOWERS_OID,
        name: "Carpet of Flowers",
        status: "hold",
        h_base: null,
        h: null,
        scaling_delta: null,
        scaling_direction: "unassessed",
        tier: null,
        pool_status: "relevant_owned",
      },
      {
        oracle_id: "03dee43b-6377-4f7b-956b-a384160322e4",
        name: "Drumbellower",
        status: "reviewed",
        h_base: 80,
        h: 90,
        scaling_delta: 10,
        scaling_direction: "positive",
        scaling_affected: true,
        tier: null,
        pool_status: "relevant_within_budget",
      },
    ],
  };

  const ok = P.projectPoolBoard(basePayload, "chulane", 8);
  assert.equal(ok.live_sf_tiers_enabled, false);
  assert.equal(ok.bracket_scoring_removed, true);
  assert.equal(ok.rows[0].tier, null);
  assert.equal(ok.rows[1].h, 90);
  assert.equal(ok.rows[1].h_base, 80);

  assert.throws(() => P.projectPoolBoard(basePayload, "tam", 8), /scope/);
  assert.throws(() => P.projectPoolBoard(basePayload, "chulane", 6), /scope/);
  assert.throws(() => P.projectPoolBoard(basePayload, "chulane", 3), /scope/);

  const withBracket = structuredClone(basePayload);
  withBracket.bracket = 3;
  assert.throws(() => P.projectPoolBoard(withBracket, "chulane", 8), /scope/);

  const tierLeak = structuredClone(basePayload);
  tierLeak.rows[0].tier = "S";
  assert.throws(() => P.projectPoolBoard(tierLeak, "chulane", 8), /tier_leak/);

  const holdLeak = structuredClone(basePayload);
  holdLeak.rows[0].h = 75;
  holdLeak.rows[0].status = "reviewed";
  assert.throws(() => P.projectPoolBoard(holdLeak, "chulane", 8), /hold_violation/);
});

test("filterRows reversibly hides over_budget_hidden, filters scaling, and sorts by H(p) or delta", () => {
  const rows = [
    {
      oracle_id: "1",
      name: "Owned Neutral Card",
      pool_status: "relevant_owned",
      status: "reviewed",
      h_base: 85,
      h: 85,
      scaling_delta: 0,
      scaling_direction: "neutral",
      scaling_affected: false,
      land: false,
      role: "ramp",
    },
    {
      oracle_id: "2",
      name: "Drumbellower",
      pool_status: "relevant_within_budget",
      status: "reviewed",
      h_base: 80,
      h: 90,
      scaling_delta: 10,
      scaling_direction: "positive",
      scaling_affected: true,
      land: false,
      role: "untap",
    },
    {
      oracle_id: "3",
      name: "Expensive Card",
      pool_status: "over_budget_hidden",
      status: "reviewed",
      h_base: 90,
      h: 90,
      scaling_delta: 0,
      scaling_direction: "neutral",
      scaling_affected: false,
      land: false,
      role: "interaction",
    },
    {
      oracle_id: "4",
      name: "TRC Unknown",
      pool_status: "budget_unknown",
      status: "unrated",
      h_base: null,
      h: null,
      scaling_delta: null,
      scaling_direction: "unassessed",
      scaling_affected: false,
      land: false,
      role: "",
    },
  ];

  const hiddenDefault = P.filterRows(rows, {poolStatus: "all", includeHidden: false});
  assert.deepEqual(hiddenDefault.map(r => r.oracle_id), ["1", "2", "4"]);

  const sortedH8 = P.filterRows(rows, {
    poolStatus: "all",
    includeHidden: false,
    sortMode: "h_desc",
    players: 8,
  });
  assert.deepEqual(sortedH8.map(r => r.oracle_id), ["2", "1", "4"]);

  const sortedDelta = P.filterRows(rows, {
    poolStatus: "all",
    includeHidden: false,
    sortMode: "scaling_desc",
    players: 8,
  });
  assert.deepEqual(sortedDelta.map(r => r.oracle_id), ["2", "1", "4"]);

  const affectedOnly = P.filterRows(rows, {scalingFilter: "affected", includeHidden: false});
  assert.deepEqual(affectedOnly.map(r => r.oracle_id), ["2"]);

  const revealed = P.filterRows(rows, {poolStatus: "all", includeHidden: true});
  assert.deepEqual(revealed.map(r => r.oracle_id), ["1", "2", "3", "4"]);

  const activeOnly = P.filterRows(rows, {poolStatus: "active", includeHidden: true});
  assert.deepEqual(activeOnly.map(r => r.oracle_id), ["1", "2"]);

  const unknownOnly = P.filterRows(rows, {poolStatus: "budget_unknown", includeHidden: false});
  assert.deepEqual(unknownOnly.map(r => r.oracle_id), ["4"]);

  const lockedTier = P.filterRows(rows, {
    poolStatus: "all",
    includeHidden: true,
    tier: "S",
    releaseGate: {live_sf_tiers_enabled: false},
  });
  assert.deepEqual(lockedTier, []);

  // Only rank rows that are explicitly qualified and have a canonical server tier.
  const qualified = rows.map(r => r.oracle_id === "2" ? {...r, h_base:90, scaling_delta:0, eligibility_status: "verified", qualification_status: "qualified", tier: "S"} : r);
  const unlockedTier = P.filterRows(qualified, {
    poolStatus: "all",
    includeHidden: true,
    tier: "S",
    releaseGate: {live_sf_tiers_enabled: true, nonland_sf_tiers_enabled: true},
  });
  assert.deepEqual(unlockedTier.map(r => r.oracle_id), ["2"]);
});

test("toggleCompare supports up to 4 cards and blocks a 5th selection", () => {
  let ids = [];
  ids = P.toggleCompare(ids, "a");
  ids = P.toggleCompare(ids, "b");
  ids = P.toggleCompare(ids, "c");
  ids = P.toggleCompare(ids, "d");
  assert.deepEqual(ids, ["a", "b", "c", "d"]);
  ids = P.toggleCompare(ids, "e");
  assert.deepEqual(ids, ["a", "b", "c", "d"]);
  ids = P.toggleCompare(ids, "b");
  assert.deepEqual(ids, ["a", "c", "d"]);
  ids = P.toggleCompare(ids, "e");
  assert.deepEqual(ids, ["a", "c", "d", "e"]);
});

test("partial qualification retains working H but never derives new tiers for working rows", () => {
  const rows = [
    {oracle_id: "1", name: "Qualified", status: "reviewed", h: 90, tier: "S", land: false, eligibility_status: "verified", qualification_status: "qualified"},
    {oracle_id: "2", name: "Working", status: "reviewed", h: 85, tier: null, qualification_status: "working_only"},
    {oracle_id: "3", name: "Working land", status: "reviewed", h: 90, tier: null, land: true, qualification_status: "working_only"},
  ];
  const payload = {
    deck: "tam", commander: P.DECKS.tam, players: 6, bracket_scoring_removed: true, h_determines_tier_alone: true,
    release_gate: {release_status: "RELEASED_NONLAND_L3_LAND_HOLD", live_sf_tiers_enabled: true, nonland_sf_tiers_enabled: true, land_sf_tiers_enabled: false},
    rows,
  };
  const out = P.projectPoolBoard(payload, "tam", 6);
  assert.deepEqual(out.rows.map(r => [r.h,r.tier]), [[90,"S"],[85,null],[90,null]]);
  assert.deepEqual(P.filterRows(out.rows, {tier: "S",releaseGate: out.release_gate}).map(r => r.oracle_id), ["1"]);
  const bad = structuredClone(payload);
  bad.rows[1].tier = "A";
  assert.throws(() => P.projectPoolBoard(bad, "tam", 6), /tier_leak/);
  const badLand = structuredClone(payload);
  badLand.rows[2].tier = "S";
  badLand.rows[2].qualification_status = "qualified";
  assert.throws(() => P.projectPoolBoard(badLand, "tam", 6), /tier_leak/);
});

test("off-anchor or wrong-lane tiers cannot enter the Finder or comparison", () => {
  const receipt = {
    qualification_scope: "nonland_only_l3", release_status: "RELEASED_NONLAND_L3_LAND_HOLD",
    live_sf_tiers_enabled: true, land_sf_tiers_enabled: false, nonland_sf_tiers_enabled: true
  };
  const working = {oracle_id: "1", name: "Historical anchor", land: false, status: "reviewed", h: 95,
    h_base: 95, scaling_delta: null, qualification_status: "qualified", tier: null};
  const known = {...working, oracle_id: "2", name: "Verified neutral", h: 90, h_base: 90,
    scaling_delta: 0, scaling_status: "qualified", eligibility_status: "verified", tier: "S"};
  const land = {...known, oracle_id: "3", name: "Land", land: true};
  const payload = {
    deck: "tam", commander: P.DECKS.tam, players: 8, bracket_scoring_removed: true,
    h_determines_tier_alone: true, release_gate: receipt, rows: [working, known]
  };
  const out = P.projectPoolBoard(payload, "tam", 8);
  assert.deepEqual(P.filterRows(out.rows, {sortMode: "h_desc", players: 8}).map(r => r.oracle_id), ["2", "1"]);
  assert.deepEqual(P.filterRows(out.rows, {tier: "S", players: 8, releaseGate: receipt}).map(r => r.oracle_id), ["2"]);
  assert.throws(() => P.projectPoolBoard({...payload, rows: [{...working, tier: "S"}]}, "tam", 8), /tier_leak/);
  assert.throws(() => P.projectPoolBoard({...payload, rows: [{...known, land: null}]}, "tam", 8), /tier_leak/);
  for (const confidence of [undefined, null, "unassessed", "working_single", "verified_rules_companion"]) {
    assert.throws(() => P.projectPoolBoard({
      ...payload, rows: [{...known, scaling_status: confidence}],
    }, "tam", 8), /tier_leak/);
  }
  for (const bad of [
    {scaling_delta: -500}, {scaling_delta: 1}, {h_base: 5}, {h_base: null},
    {eligibility_status: "unknown"}, {eligibility_status: "unavailable"}, {eligibility_status: "conflict"},
  ]) {
    assert.throws(() => P.projectPoolBoard({
      ...payload, rows: [{...known, ...bad}],
    }, "tam", 8), /tier_leak/);
  }
  for (const flag of [undefined, null, false, "false", true]) {
    const malformed = {...receipt, land_sf_tiers_enabled: flag};
    assert.throws(() => P.projectPoolBoard({...payload, release_gate: malformed, rows: [land]}, "tam", 8), /tier_leak/);
  }
  for (const flag of [undefined, null, false, "true"]) {
    const malformed = {...receipt, nonland_sf_tiers_enabled: flag};
    assert.throws(() => P.projectPoolBoard({...payload, release_gate: malformed}, "tam", 8), /tier_leak/);
  }
});
