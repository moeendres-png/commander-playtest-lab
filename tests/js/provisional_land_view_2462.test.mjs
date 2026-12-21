import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {createRequire} from "node:module";

// #2462 · Provisional star tier for lands in the client. All rows are synthetic.
const P = createRequire(import.meta.url)("../../src/commander_lab/studio/static/finder_pool_view.js");
const appSource = readFileSync(
  new URL("../../src/commander_lab/studio/static/app.js", import.meta.url),
  "utf8"
);
const pageSource = readFileSync(
  new URL("../../src/commander_lab/studio/static/card_assessments.js", import.meta.url),
  "utf8"
);

const STOP = {release_status: "STOP", live_sf_tiers_enabled: false};
const land = (oracle_id, name, over = {}) => ({
  oracle_id,
  name,
  status: "single",
  land: true,
  h_base: 70,
  h: 70,
  scaling_delta: null,
  scaling_direction: "unassessed",
  tier: null,
  provisional: true,
  provisional_land: true,
  tier_provisional: "B",
  pool_status: "relevant_within_budget",
  ...over,
});
const payload = (rows, over = {}) => ({
  deck: "chulane",
  commander: P.DECKS.chulane,
  players: 4,
  bracket_scoring_removed: true,
  h_determines_tier_alone: true,
  release_gate: STOP,
  provisional_sf_tiers_enabled: true,
  provisional_row_count: 1,
  rows,
  ...over,
});
const project = (rows, over = {}) => P.projectPoolBoard(payload(rows, over), "chulane", 4);
const LEAK = /tier_leak: land marker/;
const WORDS = [
  "provisional",
  "provisional: scaling only",
  "provisional: rules-verified scaling",
  "provisional: corrected from H",
  "provisional: land",
];

test("a land with the marker, the lane, a valid H and no scaling delta keeps its star tier at 4P", () => {
  const board = project([land("a", "Alpha Land"), land("b", "Beta Land", {h: 95, h_base: 95, tier_provisional: "S"})]);
  assert.deepEqual(board.rows.map(r => r.tier_provisional), ["B", "S"]);
  assert.deepEqual(board.rows.map(r => r.tier), [null, null]);
  assert.deepEqual(board.rows.map(r => r.provisional_land), [true, true]);
  assert.equal(P.displayTier(board.rows[0], board), "B");
  assert.equal(board.live_sf_tiers_enabled, false);
});

test("a land tier without the marker, the flag or the lane is a tier_leak (the old rule stays)", () => {
  assert.throws(() => project([land("a", "Alpha Land", {provisional_land: false})]), /tier_leak/);
  assert.throws(() => project([land("a", "Alpha Land", {provisional_land: undefined})]), /tier_leak/);
  assert.throws(() => project([land("a", "Alpha Land", {provisional: false})]), /tier_leak/);
  const noLane = payload([land("a", "Alpha Land", {tier_provisional: null})], {provisional_sf_tiers_enabled: false});
  assert.throws(() => P.projectPoolBoard(noLane, "chulane", 4), LEAK);
  const live = payload([land("a", "Alpha Land", {tier_provisional: null})], {
    release_gate: {release_status: "PASS", live_sf_tiers_enabled: true, land_sf_tiers_enabled: true},
  });
  assert.throws(() => P.projectPoolBoard(live, "chulane", 4), /tier_leak|scope/);
});

test("the land marker never sits on a nonland, a qualified tier or a mismatching band", () => {
  assert.throws(() => project([land("a", "Alpha", {land: false, scaling_delta: 0})]), LEAK);
  assert.throws(() => project([land("a", "Alpha Land", {tier: "B", status: "reviewed"})]), /tier_leak/);
  assert.throws(() => project([land("a", "Alpha Land", {tier_provisional: "A"})]), /tier_leak/);
  assert.throws(
    () => project([land("a", "Alpha Land", {status: "hold", h: null, h_base: null})]),
    /tier_leak/
  );
  // a HOLD land may carry the marker but never a tier
  const hold = project([land("a", "Alpha Land", {status: "hold", h: null, h_base: null, tier_provisional: null})]);
  assert.equal(hold.rows[0].tier_provisional, null);
  assert.equal(P.valueText(hold.rows[0], hold, ...WORDS), "HOLD");
});

test("scaling-only, companion and non-land provisional rules stay closed for lands", () => {
  assert.throws(() => project([land("a", "Alpha Land", {provisional_scaling_only: true, tier_provisional: null})]), /tier_leak/);
  assert.throws(
    () => project([land("a", "Alpha Land", {
      provisional_companion_scaling: true, scaling_status: "verified_rules_companion", tier_provisional: null,
    })]),
    /tier_leak/
  );
  assert.throws(() => project([land("a", "Alpha Land", {land: false, provisional_land: false, tier_provisional: "B"})]), /tier_leak/);
});

test("a corrected land row passes with the marker and fails without it", () => {
  const corrected = {provisional_corrected: true, h_provisional_original: 80, h: 70, h_base: 70, tier_provisional: "B"};
  const board = project([land("a", "Alpha Land", corrected)]);
  assert.equal(board.rows[0].provisional_corrected, true);
  assert.throws(() => project([land("a", "Alpha Land", {...corrected, provisional_land: false})]), /tier_leak/);
});

test("value text for a land shows S* · H n and the land marker", () => {
  const board = project([land("a", "Alpha Land", {h: 90, h_base: 90, tier_provisional: "S"})]);
  const r = board.rows[0];
  assert.equal(P.valueText(r, board), "S* · H 90");
  assert.equal(P.valueText(r, board, "", "", "", "", "provisional: land"), "S* · H 90 (provisional: land)");
  assert.equal(P.valueText(r, board, ...WORDS), "S* · H 90 (provisional: land)");
  const de = P.valueText(r, board, "vorläufig", "", "", "", "vorläufig: Land");
  assert.equal(de, "S* · H 90 (vorläufig: Land)");
  const nonland = project([land("n", "Nonland", {land: false, provisional_land: false, scaling_delta: 0})]);
  assert.equal(P.valueText(nonland.rows[0], nonland, ...WORDS), "B* · H 70 (provisional)");
  assert.equal(P.valueText(nonland.rows[0], nonland, "", "", "", "", "provisional: land"), "B* · H 70");
});

test("the tier filter lists marked lands and still excludes unmarked ones", () => {
  const board = project([land("a", "Alpha Land"), land("b", "Beta", {land: false, provisional_land: false, scaling_delta: 0})]);
  const opts = {releaseGate: STOP, provisionalTiers: true, tier: "B"};
  assert.deepEqual(P.filterRows(board.rows, opts).map(r => r.oracle_id), ["a", "b"]);
  assert.deepEqual(P.filterRows(board.rows, {...opts, provisionalTiers: false}), []);
  const stripped = board.rows.map(r => (r.oracle_id === "a" ? {...r, provisional_land: false} : r));
  assert.deepEqual(P.filterRows(stripped, opts).map(r => r.oracle_id), ["b"]);
});

test("the projected board carries the land count", () => {
  assert.equal(project([land("a", "Alpha Land")], {provisional_land_count: 3}).provisional_land_count, 3);
  assert.equal(project([land("a", "Alpha Land")]).provisional_land_count, 0);
});

test("Finder page words the land marker in English and German", () => {
  assert.match(pageSource, /provisional: land/);
  assert.match(pageSource, /vorläufig: Land/);
  assert.match(pageSource, /provisional_land !== true/);
  assert.match(pageSource, /P\.provisionalSuffix\(row, "", "", "", "", landWord\)/);
});

function builder(cards) {
  const state = {
    ratingPlayers: 4,
    confirmedRatingPlayers: 4,
    byId: new Map(cards.map(c => [c.card_id, c])),
  };
  const start = appSource.indexOf("function ratingForCard(");
  const end = appSource.indexOf("function tierMark(", start);
  assert.ok(start > 0 && end > start);
  return runInNewContext(appSource.slice(start, end) + "\n({ratingSummaryText, ratingMark})", {
    state,
    buildCopy: text => text,
    h: (tag, props, ...kids) => ({tag, props, kids}),
  });
}

test("deck builder shows S* · H n plus the land marker and nothing without the lane", () => {
  const ok = {card_id: "l", rating_h: 90, rating_h_base: 90, rating_status: "single", rating_provisional: true,
    rating_provisional_land: true, rating_tier_provisional: "S", rating_tier: null};
  const leaky = {...ok, card_id: "x", rating_provisional: false};
  const qualified = {...ok, card_id: "q", rating_tier: "S"};
  const hold = {...ok, card_id: "h", rating_status: "hold", rating_h: null, rating_tier_provisional: null};
  const bad = {...ok, card_id: "b", rating_tier_provisional: "Z"};
  const get = builder([ok, leaky, qualified, hold, bad]);
  assert.match(get.ratingMark(ok).kids[0], /^S\* · H 90 \(provisional: land\)$/);
  assert.match(get.ratingSummaryText(ok), /^S\* · Working H 90 \(4P\) \(provisional: land\)$/);
  assert.doesNotMatch(get.ratingMark(leaky).kids[0], /land|S\*/);
  assert.doesNotMatch(get.ratingMark(qualified).kids[0], /land|S\*/);
  assert.equal(get.ratingMark(hold).kids[0], "HOLD");
  assert.doesNotMatch(get.ratingMark(bad).kids[0], /Z/);
  assert.match(appSource, /\(vorläufig: Land\)/);
});
