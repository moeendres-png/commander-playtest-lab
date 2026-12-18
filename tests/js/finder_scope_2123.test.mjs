import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

// Exercise the production scope handler and real pool replacement. Fake the
// transport so an older request can be delivered last on purpose.
const src = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const part = (start, end) => {
  const offset = src.indexOf(start), limit = src.indexOf(end, offset);
  assert.ok(offset > 0 && limit > offset);
  return src.slice(offset, limit);
};
function fixture() {
  const state = { tab: "primer", deckId: "a", includeUnowned: false, colors: new Set(), list: new Map(), ratingPlayers: 6 };
  const fields = {}, queue = [], errors = [];
  const noop = () => {};
  const $ = id => fields[id] ??= { checked: false, value: "", querySelectorAll: () => [], addEventListener: noop };
  $("f-free").checked = true;
  const api = url => new Promise((resolve, reject) => queue.push({
    url, reject,
    resolve: result => resolve({
      rating_deck: "chulane", rating_players: 6, rating_release_status: "STOP",
      rating_live_sf_enabled: false, ...result,
    }),
  }));
  const renderDeck = () => { $("primer-editor").value = "persisted"; };
  const scope = runInNewContext([
    part("const COMMANDER =", "const GROUPS ="),
    part("function matchesPoolRatingContext(", "function ratingView("),
    part("function renderOpenCardRating()", "async function openCard("),
    part("function applyPool(", "// Archetype labels"),
    part("async function loadPool()", "// ---------- decks"),
    part("const applyBuilderFilterPreset =", "const renderQuickFilterPresets ="),
    "({applyBuilderFilterPreset," + part("switchScope: async (target) => {", "\n    });") + "})",
  ].join("\n"), {
    state, $, api, StudioCommander: {current: "Chulane, Teller of Tales", query: "commander=test"}, strengthQuery: () => "",
    StudioGcBand: {scopeQuery: () => ""}, fail: error => errors.push(error),
    renderDeck, renderAll: renderDeck, renderPool: noop, renderHeader: noop,
    renderUniverseInfo: noop, renderBracketBar: noop, renderGcBandBar: noop,
    renderSimReadiness: noop, renderUnownedSelection: noop,
    renderQuickFilterPresets: noop, renderLabelFilter: noop,
  });
  return {state, $, queue, errors, ...scope};
}
const owned = {card_id: "one", owned: 1}, extra = {card_id: "extra", owned: 0};
for (const note of ["unsaved", ""]) {
  test("Finder keeps unsaved " + (note ? "edits" : "deletions") + " in the Primer", async () => {
    const { $, switchScope, applyBuilderFilterPreset, queue } = fixture();
    const area = $("primer-editor");
    area.value = note;
    await switchScope("free");
    assert.equal(area.value, note);
    const request = switchScope("missing");
    queue[0].resolve({cards: [owned, extra]});
    await request;
    assert.equal(area.value, note);
    const reset = applyBuilderFilterPreset({free: true, resetAll: true});
    queue[1].resolve({cards: [owned]});
    await reset;
    assert.equal(area.value, note);
    await applyBuilderFilterPreset({free: true, resetAll: true});
    assert.equal(area.value, note);
  });
}
for (const reject of [false, true]) {
  test("reset supersedes a stale purchase-pool " + (reject ? "error" : "response"), async () => {
    const { $, state, switchScope, applyBuilderFilterPreset, queue, errors } = fixture();
    const request = switchScope("missing");
    const reset = applyBuilderFilterPreset({free: true, resetAll: true});
    assert.match(queue[0].url, /include_unowned=true/);
    assert.doesNotMatch(queue[1].url, /include_unowned=true/);
    queue[1].resolve({cards: [owned]});
    await reset;
    if (reject) queue[0].reject(new Error("obsolete"));
    else queue[0].resolve({cards: [owned, extra]});
    await request;
    assert.deepEqual(errors, []);
    assert.deepEqual(state.pool, [owned]);
    assert.equal(state.byId.has("extra"), false);
    assert.equal(state.ratingPoolContext.players, 6);
    assert.equal(state.ratingPoolContext.live, false);
    assert.equal(state.includeUnowned, false);
    assert.equal($("f-unowned").checked, false);
    assert.equal($("f-free").checked, true);
    assert.equal(state.superfriendsFilter, "");
  });
}
test("a current error rolls back the purchase request and is reported", async () => {
  const { $, state, switchScope, queue, errors } = fixture();
  const request = switchScope("missing");
  const failure = new Error("offline");
  queue[0].reject(failure);
  await request;
  assert.deepEqual(errors, [failure]);
  assert.equal(state.includeUnowned, false);
  assert.equal($("f-unowned").checked, false);
  assert.equal($("f-free").checked, true);
  assert.notEqual(state.superfriendsFilter, "missing");
});
