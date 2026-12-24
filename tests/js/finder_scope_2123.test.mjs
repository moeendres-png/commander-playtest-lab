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
  const state = { tab: "primer", deckId: "a", includeUnowned: false, colors: new Set(), list: new Map() };
  const fields = {}, queue = [], errors = [];
  const $ = id => fields[id] ??= { checked: false, value: "", querySelectorAll: () => [] };
  $("f-free").checked = true;
  const api = url => new Promise((resolve, reject) => queue.push({url, resolve, reject}));
  const renderDeck = () => { $("primer-editor").value = "persisted"; };
  const noop = () => {};
  const scope = runInNewContext([
    part("function applyPool(", "// Archetype labels"),
    part("async function loadPool()", "// ---------- decks"),
    part("const applyBuilderFilterPreset =", "const renderQuickFilterPresets ="),
    "({applyBuilderFilterPreset," + part("switchScope: async (target) => {", "\n    });") + "})",
  ].join("\n"), {
    state, $, api, StudioCommander: {query:"commander=test"}, strengthQuery: () => "",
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

test("Builder ignores stale card objects held by asynchronous dialogs", () => {
  const eight = {card_id: "one", rating_h: 85, rating_h6: 75, rating_tier: "A"};
  const six = {card_id: "one", rating_h: 75, rating_h6: 75, rating_tier: "A"};
  const state = {ratingPlayers: 8, confirmedRatingPlayers: 8, byId: new Map([["one", eight]])};
  const get = runInNewContext([
    part("function ratingForCard(", "function ratingMark("),
    "({ratingForCard, ratingSummaryText})",
  ].join("\n"), {state, buildCopy: text => text});
  assert.match(get.ratingSummaryText(eight), /^Card rating \(model judgement\) 85 \(8P Δ\+10\)/);
  state.ratingPlayers = 6;
  assert.equal(get.ratingSummaryText(eight), "");
  state.confirmedRatingPlayers = 6;
  state.byId.set("one", six);
  assert.equal(get.ratingForCard(eight), six);
  assert.match(get.ratingSummaryText(eight), /75 \(6P\)/);
  state.byId.delete("one");
  assert.equal(get.ratingSummaryText(eight), "");
});

test("Builder says visibly when the card ratings are unavailable", () => {
  const state = {ratingPlayers: 6, list: new Map(), byId: new Map()};
  const note = {hidden: true, textContent: ""};
  const noop = () => {};
  const apply = runInNewContext([part("function applyPool(", "// Archetype labels"), "applyPool"].join("\n"), {
    state, $: id => (id === "rating-notice" ? note : null), buildCopy: text => text,
    roleName: role => role, renderUniverseInfo: noop, renderBracketBar: noop, renderGcBandBar: noop,
    renderSimReadiness: noop, renderUnownedSelection: noop, renderLabelFilter: noop,
  });
  apply({cards: [], rating_unavailable: true});
  assert.equal(note.hidden, false);
  assert.match(note.textContent, /Card ratings unavailable/);
  apply({cards: [], rating_players: 6});
  assert.equal(note.hidden, true);
  assert.equal(note.textContent, "");
  assert.match(readFileSync(new URL("../../src/commander_lab/studio/static/index.html", import.meta.url), "utf8"),
    /id="rating-notice"[^>]*role="status"[^>]*hidden/);
});
