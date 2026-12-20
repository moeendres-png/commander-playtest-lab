import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {createRequire} from "node:module";

// #2108 / #2462 · Provisional corrections layer in the client. All rows are synthetic.
const P = createRequire(import.meta.url)("../../src/commander_lab/studio/static/finder_pool_view.js");
const appSource = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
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
  h_base: 40,
  h: 40,
  scaling_delta: 0,
  scaling_direction: "neutral",
  tier: null,
  provisional: true,
  tier_provisional: "D",
  provisional_corrected: true,
  h_provisional_original: 80,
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
  provisional_corrected_count: 1,
  provisional_correction_stale_count: 2,
  rows,
  ...over,
});
const project = (rows, over = {}) => P.projectPoolBoard(payload(rows, over), "chulane", 6);
const WORDS = ["provisional", "provisional: scaling only", "provisional: rules-verified scaling", "provisional: corrected from H"];

test("a corrected row is carried with its original H and the board counters", () => {
  const board = project([row("a", "Alpha"), row("b", "Beta", {provisional_corrected: false, h_provisional_original: null})]);
  const [a, b] = board.rows;
  assert.equal(a.provisional_corrected, true);
  assert.equal(a.h_provisional_original, 80);
  assert.equal(b.provisional_corrected, false);
  assert.equal(b.h_provisional_original, null);
  assert.equal(a.tier, null);
  assert.equal(a.tier_provisional, "D");
  assert.equal(board.provisional_corrected_count, 1);
  assert.equal(board.provisional_correction_stale_count, 2);
  const legacy = P.projectPoolBoard(
    {...payload([{...row("c", "Gamma"), provisional_corrected: undefined, h_provisional_original: undefined}]),
     provisional_corrected_count: undefined, provisional_correction_stale_count: undefined},
    "chulane", 6
  );
  assert.equal(legacy.rows[0].provisional_corrected, false);
  assert.equal(legacy.provisional_corrected_count, 0);
  assert.equal(legacy.provisional_correction_stale_count, 0);
});

test("the corrected marker words the original H and shows only with the provisional flag", () => {
  const board = project([row("a", "Alpha"), row("b", "Beta", {provisional_corrected: false, h_provisional_original: null})]);
  const [a, b] = board.rows;
  assert.equal(P.provisionalSuffix(a, ...WORDS), " (provisional: corrected from H 80)");
  assert.equal(P.provisionalSuffix(b, ...WORDS), " (provisional)");
  assert.equal(P.provisionalSuffix(a, "provisional"), " (provisional)");
  assert.equal(P.provisionalSuffix(a, ""), "");
  assert.equal(
    P.provisionalSuffix(a, "vorläufig", "", "", "vorläufig: korrigiert von H"),
    " (vorläufig: korrigiert von H 80)"
  );
  assert.equal(P.valueText(a, board, ...WORDS), "D* · H 40 (provisional: corrected from H 80)");
  assert.equal(P.valueText(a, board), "D* · H 40");
});

test("a corrected marker outside the lane, without the flag, or on a land, hold or tiered row is a tier_leak", () => {
  const LEAK = /tier_leak: corrected marker/;
  assert.throws(() => project([row("a", "Alpha", {provisional: false, tier_provisional: null})]), LEAK);
  assert.throws(() => project([row("a", "Alpha", {land: true, tier_provisional: null})]), LEAK);
  assert.throws(
    () => project([row("a", "Alpha", {status: "hold", h: null, h_base: null, tier_provisional: null})]),
    LEAK
  );
  const noLane = payload([row("a", "Alpha", {tier_provisional: null})], {provisional_sf_tiers_enabled: false});
  assert.throws(() => P.projectPoolBoard(noLane, "chulane", 6), LEAK);
  const live = payload([row("a", "Alpha", {tier_provisional: null})], {
    release_gate: {release_status: "PASS", live_sf_tiers_enabled: true},
  });
  assert.throws(() => P.projectPoolBoard(live, "chulane", 6), /tier_leak|scope/);
  assert.throws(() => project([row("a", "Alpha", {tier: "D", status: "reviewed"})]), /tier_leak/);
  assert.throws(() => project([row("a", "Alpha", {provisional_scaling_only: true})]), /tier_leak/);
  assert.throws(
    () => project([row("a", "Alpha", {provisional_companion_scaling: true, scaling_status: "verified_rules_companion"})]),
    /tier_leak/
  );
});

test("a corrected marker needs a valid original H that differs from the corrected H", () => {
  const LEAK = /tier_leak: corrected marker/;
  for (const original of [null, undefined, 82, "80", 105, -5, 40]) {
    assert.throws(() => project([row("a", "Alpha", {h_provisional_original: original})]), LEAK, String(original));
  }
  assert.throws(() => project([row("a", "Alpha", {h_provisional_original: 40, h_base: 40})]), LEAK);
  assert.equal(project([row("a", "Alpha", {provisional_corrected: "yes", h_provisional_original: null})]).rows[0].provisional_corrected, false);
  // An uncorrected row never carries an original H.
  assert.throws(
    () => project([row("a", "Alpha", {provisional_corrected: false, h_provisional_original: 80})]),
    LEAK
  );
});

test("Finder page and deck builder word the corrected label in English and German", () => {
  assert.match(pageSource, /provisional: corrected from H/);
  assert.match(pageSource, /vorläufig: korrigiert von H/);
  assert.match(pageSource, /provisional_corrected === true/);
  assert.match(appSource, /rating_provisional_corrected === true/);
  assert.match(appSource, /\(provisional: corrected from H /);
  assert.match(appSource, /\(vorläufig: korrigiert von H /);

  const corrected = {
    card_id: "c", rating_h: 40, rating_scaling_delta: 0, rating_provisional: true,
    rating_provisional_corrected: true, rating_h_provisional_original: 80,
  };
  const plain = {card_id: "p", rating_h: 90, rating_scaling_delta: 0, rating_provisional: true};
  const badOriginal = {...corrected, card_id: "b", rating_h_provisional_original: null};
  const state = {
    ratingPlayers: 6,
    confirmedRatingPlayers: 6,
    byId: new Map([["c", corrected], ["p", plain], ["b", badOriginal]]),
  };
  const start = appSource.indexOf("function ratingForCard(");
  const end = appSource.indexOf("function tierMark(", start);
  const get = runInNewContext(
    appSource.slice(start, end) + "\n({ratingSummaryText, ratingMark})",
    {state, buildCopy: text => text, h: (tag, props, ...kids) => ({tag, props, kids})}
  );
  assert.match(get.ratingSummaryText(corrected), /\(provisional: corrected from H 80\)/);
  assert.match(get.ratingMark(corrected).kids[0], /\(provisional: corrected from H 80\)/);
  assert.match(get.ratingSummaryText(plain), /\(provisional\)/);
  assert.doesNotMatch(get.ratingSummaryText(plain), /corrected/);
  assert.doesNotMatch(get.ratingSummaryText(badOriginal), /corrected/);
  assert.match(get.ratingSummaryText(badOriginal), /\(provisional\)/);
});
