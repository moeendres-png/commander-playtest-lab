import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {createRequire} from "node:module";

// #2108 · Provisional working-rating lane in the client. All rows are synthetic.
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
const row = (oracle_id, name, over = {}) => ({
  oracle_id,
  name,
  status: "single",
  land: false,
  h_base: 80,
  h: 80,
  scaling_delta: 0,
  scaling_direction: "neutral",
  tier: null,
  provisional: true,
  tier_provisional: "A",
  pool_status: "relevant_within_budget",
  ...over,
});
const payload = (rows, over = {}) => ({
  deck: "chulane",
  commander: P.DECKS.chulane,
  players: 6,
  bracket_scoring_removed: true,
  h_determines_tier_alone: true,
  release_gate: STOP,
  provisional_sf_tiers_enabled: true,
  provisional_row_count: rows.length,
  rows,
  ...over,
});
const project = (rows, over = {}) => P.projectPoolBoard(payload(rows, over), "chulane", 6);

test("tier_provisional passes only with the provisional flag, the lane and the H band", () => {
  const board = project([row("a", "Alpha"), row("b", "Beta", {h: 95, h_base: 95, tier_provisional: "S"})]);
  assert.equal(board.live_sf_tiers_enabled, false);
  assert.equal(board.evidence_only, true);
  assert.equal(board.provisional_sf_tiers_enabled, true);
  assert.deepEqual(board.rows.map(r => r.tier_provisional), ["A", "S"]);
  assert.deepEqual(board.rows.map(r => r.tier), [null, null]);
  assert.equal(P.provisionalTiersActive(board), true);

  const noFlag = payload([row("a", "Alpha")], {provisional_sf_tiers_enabled: false});
  assert.throws(() => P.projectPoolBoard(noFlag, "chulane", 6), /tier_leak/);
  const missingFlag = payload([row("a", "Alpha")]);
  delete missingFlag.provisional_sf_tiers_enabled;
  assert.throws(() => P.projectPoolBoard(missingFlag, "chulane", 6), /tier_leak/);
  assert.throws(() => project([row("a", "Alpha", {provisional: false})]), /tier_leak/);
  assert.throws(() => project([row("a", "Alpha", {provisional: undefined})]), /tier_leak/);
  assert.throws(() => project([row("a", "Alpha", {tier_provisional: "S"})]), /tier_leak/);
  assert.throws(() => project([row("a", "Alpha", {land: true})]), /tier_leak/);
  assert.throws(() => project([row("a", "Alpha", {status: "hold", h: null, h_base: null})]), /tier_leak/);
  assert.throws(() => project([row("a", "Alpha", {scaling_delta: null})]), /tier_leak/);
});

test("without the provisional flag nothing changes: no provisional tier is exposed", () => {
  const plain = {
    ...payload([row("a", "Alpha", {provisional: false, tier_provisional: null})]),
    provisional_sf_tiers_enabled: undefined,
  };
  const board = P.projectPoolBoard(plain, "chulane", 6);
  assert.equal(board.provisional_sf_tiers_enabled, false);
  assert.equal(P.provisionalTiersActive(board), false);
  assert.equal(P.displayTier(board.rows[0], board), null);
  assert.equal(P.valueText(board.rows[0], board), "H 80");
  const shown = P.filterRows(board.rows, {tier: "A", releaseGate: STOP, provisionalTiers: true});
  assert.deepEqual(shown, []);
});

test("a bad server tier still throws tier_leak, also next to provisional rows", () => {
  const bad = row("b", "Beta", {tier: "S", status: "single"});
  assert.throws(() => project([row("a", "Alpha"), bad]), /tier_leak: released row tier/);
  const reviewedBad = row("c", "Gamma", {tier: "S", status: "reviewed", h: 80});
  assert.throws(() => project([reviewedBad]), /tier_leak/);
});

test("the provisional lane cannot coexist with a live qualified gate", () => {
  const live = {release_status: "PASS", live_sf_tiers_enabled: true, nonland_sf_tiers_enabled: true};
  assert.throws(
    () => project([row("a", "Alpha", {provisional: false, tier_provisional: null})], {release_gate: live}),
    /scope/
  );
  const ok = P.projectPoolBoard(
    payload([row("a", "Alpha", {provisional: false, tier_provisional: null, status: "reviewed", tier: "A"})], {
      release_gate: live,
      provisional_sf_tiers_enabled: false,
    }),
    "chulane",
    6
  );
  assert.equal(ok.provisional_sf_tiers_enabled, false);
  assert.equal(ok.rows[0].tier, "A");
  assert.equal(P.displayTier(ok.rows[0], ok), "A");
});

test("tierFromHProvisional follows the S-F bands without any gate", () => {
  const expected = {
    100: "S", 90: "S", 85: "A", 75: "A", 70: "B", 60: "B", 55: "C", 45: "C", 40: "D", 25: "D",
    20: "F", 0: "F",
  };
  assert.equal(Object.keys(expected).length, 12);
  for (const [h, tier] of Object.entries(expected)) assert.equal(P.tierFromHProvisional(Number(h)), tier);
  for (const h of [null, undefined, 42, -5, 105, "80", NaN]) assert.equal(P.tierFromHProvisional(h), null);
  assert.equal(P.tierFromH(90, STOP), null);
});

test("provisional tier filter matches tier_provisional only and never the qualified tier", () => {
  const board = project([
    row("a", "Alpha"),
    row("b", "Beta", {h: 95, h_base: 95, tier_provisional: "S"}),
    row("c", "Gamma", {h: 50, h_base: 50, scaling_delta: null, tier_provisional: null}),
  ]);
  const opts = {releaseGate: STOP, provisionalTiers: true};
  assert.deepEqual(P.filterRows(board.rows, {...opts, tier: "A"}).map(r => r.oracle_id), ["a"]);
  assert.deepEqual(P.filterRows(board.rows, {...opts, tier: "S"}).map(r => r.oracle_id), ["b"]);
  assert.deepEqual(P.filterRows(board.rows, {...opts, tier: "C"}), []);
  assert.deepEqual(P.filterRows(board.rows, {releaseGate: STOP, tier: "A"}), []);
  assert.equal(P.filterRows(board.rows, {...opts, tier: "all"}).length, 3);
});

test("value text shows the asterisk and the visible provisional label, never a qualified tier", () => {
  const board = project([
    row("a", "Alpha", {h: 90, h_base: 90, tier_provisional: "S"}),
    row("c", "Gamma", {h: 50, h_base: 50, scaling_delta: null, tier_provisional: null}),
  ]);
  assert.equal(P.valueText(board.rows[0], board), "S* · H 90");
  assert.equal(P.valueText(board.rows[0], board, "vorläufig"), "S* · H 90 (vorläufig)");
  assert.equal(P.valueText(board.rows[1], board), "H 50*");
  assert.equal(P.valueText(board.rows[1], board, "vorläufig"), "H 50* (vorläufig)");
  const hold = P.projectPoolBoard(
    payload([row("h", "Hold", {status: "hold", h: null, h_base: null, tier_provisional: null})]),
    "chulane",
    6
  );
  assert.equal(P.valueText(hold.rows[0], hold, "vorläufig"), "HOLD");
});

test("the Finder page labels provisional values and keeps the qualified tier code path", () => {
  assert.match(pageSource, /provisionalTiersActive/);
  assert.match(pageSource, /Vorläufig \/ Provisional working rating - not qualified/);
  assert.match(pageSource, /sfTier === "all" \|\| tierOf\(r\) === sfTier/);
  assert.match(pageSource, /const tier = tierOf\(r\);/);
  assert.match(pageSource, /P\.valueText\(row, poolData\)/);
});

test("deck builder summary marks provisional H and carries no tier", () => {
  const provisional = {card_id: "p", rating_h: 90, rating_scaling_delta: 10, rating_provisional: true};
  const qualified = {card_id: "q", rating_h: 90, rating_scaling_delta: 10, rating_tier: "S"};
  const state = {
    ratingPlayers: 8,
    confirmedRatingPlayers: 8,
    byId: new Map([["p", provisional], ["q", qualified]]),
  };
  const start = appSource.indexOf("function ratingForCard(");
  const end = appSource.indexOf("function tierMark(", start);
  assert.ok(start > 0 && end > start);
  const get = runInNewContext(
    appSource.slice(start, end) + "\n({ratingSummaryText, ratingMark})",
    {state, buildCopy: text => text, h: (tag, props, ...kids) => ({tag, props, kids})}
  );
  assert.match(get.ratingSummaryText(provisional), /90 \(8P Δ\+10\) \(provisional\)/);
  assert.doesNotMatch(get.ratingSummaryText(qualified), /provisional/);
  assert.match(get.ratingMark(provisional).kids[0], /\(provisional\)/);
  assert.doesNotMatch(get.ratingMark(qualified).kids[0], /provisional/);
});

// ---- Scaling supplement (#2108): older working H, provisional 4-8P scaling only.
const scalingRow = (oracle_id, name, over = {}) =>
  row(oracle_id, name, {provisional_scaling_only: true, status: "reviewed", scaling_delta: -10, ...over});

test("scaling-only rows are carried, labelled as scaling only and never get a qualified tier", () => {
  const board = project([scalingRow("a", "Alpha", {h: 75, h_base: 85}), row("b", "Beta")]);
  const [a, b] = board.rows;
  assert.equal(a.provisional_scaling_only, true);
  assert.equal(b.provisional_scaling_only, false);
  assert.equal(a.tier, null);
  assert.equal(a.tier_provisional, "A");
  assert.equal(P.provisionalSuffix(a, "provisional", "provisional: scaling only"), " (provisional: scaling only)");
  assert.equal(P.provisionalSuffix(b, "provisional", "provisional: scaling only"), " (provisional)");
  assert.equal(P.provisionalSuffix(b, "", "provisional: scaling only"), "");
  assert.equal(P.valueText(a, board, "provisional", "provisional: scaling only"), "A* · H 75 (provisional: scaling only)");
  assert.equal(P.valueText(b, board, "provisional", "provisional: scaling only"), "A* · H 80 (provisional)");
  const plain = {...row("c", "Gamma", {provisional: false, tier_provisional: null, h: 60, h_base: 60})};
  assert.equal(P.provisionalSuffix(plain, "provisional", "provisional: scaling only"), "");
});

test("a scaling-only marker without the provisional lane, or on a land or hold row, is a tier_leak", () => {
  assert.throws(() => project([scalingRow("a", "Alpha", {provisional: false, tier_provisional: null})]), /tier_leak/);
  assert.throws(() => project([scalingRow("a", "Alpha", {land: true, tier_provisional: null})]), /tier_leak/);
  assert.throws(
    () => project([scalingRow("a", "Alpha", {status: "hold", h: null, h_base: null, tier_provisional: null})]),
    /tier_leak/
  );
  const noLane = payload([scalingRow("a", "Alpha", {tier_provisional: null})], {provisional_sf_tiers_enabled: false});
  assert.throws(() => P.projectPoolBoard(noLane, "chulane", 6), /tier_leak/);
  assert.throws(() => project([scalingRow("a", "Alpha", {tier: "A"})]), /tier_leak/);
  assert.throws(() => project([scalingRow("a", "Alpha", {tier_provisional: "S"})]), /tier_leak/);
  assert.equal(project([scalingRow("a", "Alpha", {provisional_scaling_only: "yes"})]).rows[0].provisional_scaling_only, false);
});

test("Finder page and deck builder word the scaling-only label", () => {
  assert.match(pageSource, /provisional: scaling only/);
  assert.match(pageSource, /vorläufig: nur Skalierung/);
  assert.match(pageSource, /provisional_scaling_only === true/);
  assert.match(appSource, /rating_provisional_scaling_only === true/);
  assert.match(appSource, /\(provisional: scaling only\)/);
  assert.match(appSource, /\(vorläufig: nur Skalierung\)/);

  const only = {card_id: "s", rating_h: 85, rating_scaling_delta: -10, rating_provisional: true, rating_provisional_scaling_only: true};
  const full = {card_id: "p", rating_h: 90, rating_scaling_delta: 10, rating_provisional: true};
  const state = {ratingPlayers: 4, confirmedRatingPlayers: 4, byId: new Map([["s", only], ["p", full]])};
  const start = appSource.indexOf("function ratingForCard(");
  const end = appSource.indexOf("function tierMark(", start);
  const get = runInNewContext(
    appSource.slice(start, end) + "\n({ratingSummaryText, ratingMark})",
    {state, buildCopy: text => text, h: (tag, props, ...kids) => ({tag, props, kids})}
  );
  assert.match(get.ratingSummaryText(only), /85 \(4P Δ−10\) \(provisional: scaling only\)/);
  assert.match(get.ratingMark(only).kids[0], /\(provisional: scaling only\)/);
  assert.match(get.ratingSummaryText(full), /\(provisional\)/);
  assert.doesNotMatch(get.ratingSummaryText(full), /scaling only/);
});

// ---- Companion scaling (#2108): working H, rules-verified companion scaling, provisional tier.
const companionRow = (oracle_id, name, over = {}) =>
  row(oracle_id, name, {
    provisional_companion_scaling: true,
    scaling_status: "verified_rules_companion",
    status: "single",
    scaling_delta: -5,
    h: 65,
    h_base: 70,
    tier_provisional: "B",
    ...over,
  });
const WORDS = ["provisional", "provisional: scaling only", "provisional: rules-verified scaling"];

test("companion rows are carried, labelled as rules-verified scaling and never get a qualified tier", () => {
  const board = project([companionRow("a", "Alpha"), scalingRow("s", "Sigma"), row("b", "Beta")]);
  const [a, s, b] = board.rows;
  assert.equal(a.provisional_companion_scaling, true);
  assert.equal(s.provisional_companion_scaling, false);
  assert.equal(b.provisional_companion_scaling, false);
  assert.equal(a.tier, null);
  assert.equal(a.tier_provisional, "B");
  assert.equal(P.provisionalSuffix(a, ...WORDS), " (provisional: rules-verified scaling)");
  assert.equal(P.provisionalSuffix(s, ...WORDS), " (provisional: scaling only)");
  assert.equal(P.provisionalSuffix(b, ...WORDS), " (provisional)");
  assert.equal(P.provisionalSuffix(a, "provisional", "x"), " (provisional)");
  assert.equal(P.provisionalSuffix(a, "", "", WORDS[2]), "");
  assert.equal(P.valueText(a, board, ...WORDS), "B* · H 65 (provisional: rules-verified scaling)");
  assert.equal(P.valueText(a, board), "B* · H 65");
  const noTier = project([companionRow("n", "Nu", {tier_provisional: null, scaling_delta: null})]);
  assert.equal(P.valueText(noTier.rows[0], noTier, ...WORDS), "H 65* (provisional: rules-verified scaling)");
});

test("a companion marker without the lane, the provisional flag, or on a land, hold or tiered row is a tier_leak", () => {
  assert.throws(() => project([companionRow("a", "Alpha", {provisional: false, tier_provisional: null})]), /tier_leak/);
  assert.throws(() => project([companionRow("a", "Alpha", {land: true, tier_provisional: null})]), /tier_leak/);
  assert.throws(
    () => project([companionRow("a", "Alpha", {status: "hold", h: null, h_base: null, tier_provisional: null})]),
    /tier_leak/
  );
  const noLane = payload([companionRow("a", "Alpha", {tier_provisional: null})], {provisional_sf_tiers_enabled: false});
  assert.throws(() => P.projectPoolBoard(noLane, "chulane", 6), /tier_leak/);
  assert.throws(() => project([companionRow("a", "Alpha", {tier: "A"})]), /tier_leak/);
  assert.throws(() => project([companionRow("a", "Alpha", {tier_provisional: "S"})]), /tier_leak/);
  const live = payload([companionRow("a", "Alpha", {tier_provisional: null})], {
    release_gate: {release_status: "PASS", live_sf_tiers_enabled: true},
    provisional_sf_tiers_enabled: false,
  });
  assert.throws(() => P.projectPoolBoard(live, "chulane", 6), /tier_leak/);
  assert.equal(project([companionRow("a", "Alpha", {provisional_companion_scaling: "yes"})]).rows[0].provisional_companion_scaling, false);
});

test("a companion marker needs the verified companion scaling status and a single or reviewed row", () => {
  const COMPANION = /companion-scaling marker/;
  for (const scaling_status of ["unassessed", "working_single", "verified_rules", undefined]) {
    assert.throws(() => project([companionRow("a", "Alpha", {scaling_status})]), COMPANION);
  }
  for (const status of ["ok", "unrated", undefined]) {
    assert.throws(() => project([companionRow("a", "Alpha", {status})]), COMPANION);
  }
  for (const status of ["single", "reviewed"]) {
    assert.equal(project([companionRow("a", "Alpha", {status})]).rows[0].provisional_companion_scaling, true);
  }
  // The specific companion message, not another guard's, for each broken condition.
  assert.throws(() => project([companionRow("a", "Alpha", {provisional: false, tier_provisional: null})]), COMPANION);
  assert.throws(() => project([companionRow("a", "Alpha", {provisional_scaling_only: true})]), COMPANION);
});

test("Finder page words the companion label in English and German", () => {
  assert.match(pageSource, /provisional: rules-verified scaling/);
  assert.match(pageSource, /vorläufig: regelgeprüfte Skalierung/);
  assert.match(pageSource, /provisional_companion_scaling === true/);
});
