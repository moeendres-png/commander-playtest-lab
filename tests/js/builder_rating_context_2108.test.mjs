import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const app = fs.readFileSync(process.env.CPL_BUILDER_SOURCE || new URL(
  "../../src/commander_lab/studio/static/app.js", import.meta.url,
), "utf8");
const withoutStartup = app.replace(/\nstart\(\);\s*$/, "\n");
assert.notEqual(withoutStartup, app, "only the app's automatic startup is excluded");

const NAMES = {chulane: "Chulane, Teller of Tales", tam: "Tam, the Possibility"};
class Element {
  constructor(tagName = "div") {
    this.tagName = tagName.toUpperCase();
    this.nodeType = 1;
    this.value = "";
    this.hidden = false;
    this.dataset = {};
    this.attrs = {};
    this.children = [];
    this.listeners = {};
  }
  get textContent() { return this.children.map((child) => child.textContent ?? String(child)).join(""); }
  set textContent(value) { this.children = [String(value)]; }
  append(...children) { this.children.push(...children); }
  setAttribute(name, value) { this.attrs[name] = value; }
  removeAttribute(name) { delete this.attrs[name]; }
  addEventListener(name, callback) { (this.listeners[name] ||= []).push(callback); }
  async emit(name) {
    for (const fn of this.listeners[name] || []) await fn({target: this});
  }
}

function row(overrides = {}) {
  return {
    card_id: "synthetic-only",
    rating_status: "reviewed",
    rating_h_base: 75,
    rating_h: 85,
    rating_scaling_delta: 10,
    rating_scaling_status: "qualified",
    rating_eligibility_status: "verified",
    rating_qualification_status: "qualified",
    rating_tier: "A",
    ...overrides,
  };
}
function pool(players, card = row(), overrides = {}) {
  return {
    cards: card ? [card] : [],
    roles: [], cohorts: {}, commander_ids: [], small_denominator: 30,
    rating_deck: "chulane",
    rating_players: players,
    rating_release_status: "PASS",
    rating_live_sf_enabled: true,
    ...overrides,
  };
}
function harness(deck = "chulane", german = false) {
  const requests = [], errors = [], painted = [], ratingNodes = [];
  const nodes = {
    "pool-players": new Element("select"), "commander-select": new Element("select"),
    modal: new Element(), "card-rating-detail": new Element("p"),
  };
  nodes["commander-select"].value = NAMES[deck];
  const context = vm.createContext({
    StudioUI: {
      request: (url) => new Promise((resolve, reject) => requests.push({url, resolve, reject})),
      englishError: (error) => error.message, germanError: (error) => error.message,
      fail: (message) => errors.push(message),
    },
    StudioCommander: {current: NAMES[deck], query: "commander=" + encodeURIComponent(NAMES[deck])},
    StudioLocale: {text: (en, de) => german ? de : en},
    StudioGcBand: {scopeQuery: () => ""},
    window: {addEventListener: () => {}},
    document: {
      addEventListener: () => {},
      getElementById: (id) => nodes[id] || null,
      createElement: (tag) => new Element(tag),
      createTextNode: (textContent) => ({nodeType: 3, textContent}),
      querySelectorAll: (selector) => selector === "[data-builder-rating]" ? ratingNodes : [],
    },
    localStorage: {getItem: () => null, setItem: () => {}},
    errors, painted,
  });
  vm.runInContext(withoutStartup, context, {filename: "app.js"});
  const b = vm.runInContext(`
    renderUniverseInfo = renderBracketBar = renderGcBandBar = renderSimReadiness =
      renderUnownedSelection = renderLabelFilter = () => {};
    renderPool = () => painted.push(ratingSummaryText(state.pool[0] || {}));
    ({
      state, applyPool, loadPool, ratingSummaryText, ratingMark, cell, sortValue,
      wire: typeof wireBuilderRatingControls === "function" ? wireBuilderRatingControls : null,
    })
  `, context);
  return {...b, nodes, requests, errors, painted, ratingNodes,
    select: nodes["pool-players"], commander: nodes["commander-select"], detail: nodes["card-rating-detail"]};
}

test("pending GET and filter repaint cannot put an 8P H or tier under 6P", async () => {
  const b = harness();
  const old = row();
  b.state.ratingPlayers = 8;
  b.applyPool(pool(8, old), 8);
  assert.match(b.ratingSummaryText(old), /^Tier A · H 85 \(8P Δ\+10\)$/);
  b.state.modalCardId = old.card_id;
  b.state.ratingPlayers = 6;
  const read = b.loadPool();

  assert.match(b.ratingSummaryText(old), /^Working H 75 \(6P anchor · 6P result not confirmed\)$/);
  assert.equal(b.ratingMark(old).textContent, "H 75 · 6P anchor");
  assert.doesNotMatch(b.cell(old, "rating_h").textContent, /85|Tier|A ·/);
  assert.equal(b.sortValue(old, "rating_h"), 75);

  const anchor = row({rating_h: 75, rating_scaling_delta: 0});
  b.requests[0].resolve(pool(6, anchor));
  assert.equal(await read, true);
  assert.equal(b.ratingSummaryText(anchor), "Tier A · H 75 (6P)");
  assert.equal(b.cell(anchor, "rating_h").textContent, "A · 75");
  assert.equal(b.detail.textContent, "Tier A · H 75 (6P)");
});

test("an HTTP failure restores the confirmed selection, and retry accepts only a fresh result", async () => {
  const b = harness();
  b.state.ratingPlayers = 8;
  const old = row();
  b.applyPool(pool(8, old), 8);
  b.state.modalCardId = old.card_id;
  let commits = 0;
  b.wire(() => { commits += 1; });

  b.select.value = "6";
  const first = b.select.emit("change");
  assert.equal(b.select.value, "6");
  assert.equal(b.detail.textContent, "Working H 75 (6P anchor · 6P result not confirmed)");
  assert.equal(b.painted.at(-1), b.detail.textContent);
  b.requests[0].reject(new Error("synthetic 503"));
  await first;
  assert.equal(b.errors.at(-1), "synthetic 503");
  assert.equal(b.select.value, "8");
  assert.equal(b.detail.textContent, "Tier A · H 85 (8P Δ+10)");
  assert.equal(commits, 0);

  b.select.value = "6";
  const retry = b.select.emit("change");
  b.requests[1].resolve(pool(6, row({rating_h: 75, rating_scaling_delta: 0})));
  await retry;
  assert.equal(b.select.value, "6");
  assert.equal(b.detail.textContent, "Tier A · H 75 (6P)");
  assert.equal(commits, 1);
});

for (const oldOutcome of ["reject", "resolve"]) {
  test("superseded request cannot repaint or roll back a later selection: " + oldOutcome, async () => {
    const b = harness();
    b.state.ratingPlayers = 8;
    b.applyPool(pool(8), 8);
    let commits = 0;
    b.wire(() => { commits += 1; });
    b.select.value = "6";
    const earlier = b.select.emit("change");
    b.select.value = "7";
    const latest = b.select.emit("change");
    assert.match(b.requests[1].url, /&players=7(?:&|$)/);
    const fresh = row({rating_h: 80, rating_scaling_delta: 5});
    b.requests[1].resolve(pool(7, fresh));
    await latest;
    b.requests[0][oldOutcome](oldOutcome === "resolve"
      ? pool(6, row({rating_h: 75, rating_scaling_delta: 0})) : new Error("old 503"));
    await earlier;
    assert.equal(b.errors.length, 0);
    assert.equal(commits, 1);
    assert.equal(b.select.value, "7");
    assert.equal(b.state.byId.get(fresh.card_id), fresh);
    assert.equal(b.ratingSummaryText(fresh), "Tier A · H 80 (7P Δ+5)");
  });
}

test("a superseding filter GET failing during a seat change still allows retry", async () => {
  const b = harness();
  b.state.ratingPlayers = 8;
  const old = row();
  b.applyPool(pool(8, old), 8);
  let commits = 0;
  b.wire(() => { commits += 1; });
  b.select.value = "6";
  const first = b.select.emit("change");
  b.state.includeUnowned = true;
  const newer = b.loadPool(); // e.g. a concurrent ownership/profile/filter change
  assert.match(b.requests[1].url, /&include_unowned=true/);
  b.requests[1].reject(new Error("synthetic latest filter failure"));
  await assert.rejects(newer, /latest filter failure/);
  assert.equal(b.select.value, "8");
  assert.equal(b.ratingSummaryText(old), "Tier A · H 85 (8P Δ+10)");
  b.requests[0].resolve(pool(6, row({rating_h: 75, rating_scaling_delta: 0})));
  await first;
  assert.equal(commits, 0);
  assert.equal(b.state.byId.get(old.card_id), old);

  b.select.value = "6";
  const retry = b.select.emit("change");
  b.requests[2].resolve(pool(6, row({rating_h: 75, rating_scaling_delta: 0})));
  await retry;
  assert.equal(commits, 1);
  assert.equal(b.select.value, "6");
});

test("retained deck row and a detached modal card cannot inherit a fresh pool tier", () => {
  const b = harness();
  b.state.ratingPlayers = 8;
  const old = row();
  b.state.list.set(old.card_id, 1);
  b.applyPool(pool(8, old), 8);
  b.state.modalCardId = old.card_id;
  b.applyPool(pool(8, null), 8); // current scope does not contain this existing deck card
  assert.equal(b.state.byId.get(old.card_id), old);
  assert.equal(b.ratingSummaryText(old), "Working H 75 (6P anchor · 8P result not confirmed)");
  assert.doesNotMatch(b.cell(old, "rating_h").textContent, /85|Tier|A ·/);
  assert.equal(b.detail.textContent, b.ratingSummaryText(old));
});

test("the live row grade needs confirmed response, seat qualification, eligibility and release", () => {
  const b = harness();
  b.state.ratingPlayers = 8;
  const attempts = [
    [row(), {rating_deck: null, rating_players: null}, ""],
    [row(), {rating_deck: "tam"}, ""],
    [row(), {rating_players: 6}, ""],
    [row(), {rating_live_sf_enabled: false}, "Working H 85"],
    [row(), {rating_release_status: "STOP"}, "Working H 85"],
    [row({rating_qualification_status: "working_only"}), {}, "Working H 85"],
    [row({rating_tier: ["A"]}), {}, "Working H 85"],
    [row({rating_eligibility_status: "unknown"}), {}, "Working H 85"],
    [row({rating_scaling_status: "working_single"}), {}, "Working H 85"],
    [row({rating_scaling_delta: null, rating_h: 89}), {}, "Working H 75"],
    [row({rating_h_base: null, rating_scaling_delta: null}), {}, ""],
    [row({rating_status: "hold", rating_h: 88}), {}, "HOLD"],
  ];
  for (const [card, responseOverrides, expected] of attempts) {
    b.applyPool(pool(8, card, responseOverrides), 8);
    assert.ok(b.ratingSummaryText(card).startsWith(expected));
    if (expected === "") assert.equal(b.ratingSummaryText(card), "");
    for (const view of [b.ratingSummaryText(card), b.ratingMark(card)?.textContent || "", b.cell(card, "rating_h").textContent]) {
      assert.doesNotMatch(view, /Tier A|A ·|88|89/);
    }
  }
  const realZero = row({rating_h_base: 0, rating_h: 0, rating_scaling_delta: 0, rating_tier: "F"});
  b.applyPool(pool(8, realZero, {rating_release_status: "RELEASED_NONLAND_L3_LAND_HOLD"}), 8);
  assert.equal(b.sortValue(realZero, "rating_h"), 0);
  assert.equal(b.ratingSummaryText(realZero), "Tier F · H 0 (8P)");
});

test("retained working H is not invented from missing or malformed anchor", () => {
  const b = harness();
  b.state.ratingPlayers = 8;
  for (const anchor of [null, undefined, "75", -1, 101]) {
    const card = row({rating_h_base: anchor});
    b.applyPool(pool(8, card), 8);
    b.state.ratingPlayers = 4;
    assert.equal(b.sortValue(card, "rating_h"), null);
    assert.equal(b.ratingMark(card), null);
    b.state.ratingPlayers = 8;
  }
  const zero = row({rating_h_base: 0});
  b.applyPool(pool(8, zero), 8);
  b.state.ratingPlayers = 4;
  assert.equal(b.sortValue(zero, "rating_h"), 0);
  assert.equal(b.ratingSummaryText(zero), "Working H 0 (6P anchor · 4P result not confirmed)");
});

test("German labels distinguish a 4P score and the 6P anchor without reassigning the delta", () => {
  const b = harness("chulane", true);
  const card = row({rating_h: 70, rating_scaling_delta: -5, rating_tier: "B"});
  b.state.ratingPlayers = 4;
  b.applyPool(pool(4, card), 4);
  assert.equal(b.ratingSummaryText(card), "Tier B · H 70 (4P Δ−5)");
  assert.equal(b.sortValue(card, "rating_h"), 70);
  b.state.ratingPlayers = 5;
  assert.equal(b.ratingMark(card).textContent, "H 75 · 6P-Anker");
  assert.equal(b.ratingSummaryText(card), "Arbeitswert H 75 (6P-Anker · 5P-Ergebnis nicht bestätigt)");
});

test("a same-ticket response naming a different commander or seat fails without applying", async () => {
  const b = harness("tam");
  const old = row({rating_h: 75, rating_scaling_delta: 0});
  b.applyPool(pool(6, old, {rating_deck: "tam"}));
  b.wire(() => assert.fail("wrong scope cannot apply"));
  for (const reply of [pool(7), pool(8, row(), {rating_deck: "tam"}),
    pool(7, row(), {rating_deck: null, rating_players: null})]) {
    b.select.value = "7";
    const attempt = b.select.emit("change");
    const request = b.requests.at(-1);
    assert.match(request.url, /commander=Tam%2C%20the%20Possibility/);
    request.resolve(reply);
    await attempt;
    assert.equal(b.state.byId.get(old.card_id), old);
    assert.equal(b.select.value, "6");
    assert.match(b.errors.at(-1), /different rating context/);
  }
  assert.equal(b.ratingSummaryText(old), "Tier A · H 75 (6P)");
});

test("approved commander navigation clears visible old ratings and ignores the old GET; a veto does not", async () => {
  const b = harness();
  const old = row({rating_h: 75, rating_scaling_delta: 0});
  b.applyPool(pool(6, old));
  b.wire(() => assert.fail("old commander request cannot repaint"));
  const badge = b.ratingMark(old), cell = b.cell(old, "rating_h");
  b.ratingNodes.push(badge, cell, b.detail);
  b.commander.value = NAMES.chulane; // commander.js restores the old selection on a veto
  await b.commander.emit("change");
  assert.equal(badge.textContent, "A · H 75");
  b.select.value = "8";
  const prior = b.select.emit("change");
  b.commander.value = NAMES.tam;
  await b.commander.emit("change");
  assert.equal(badge.hidden, true);
  assert.equal(cell.textContent, "–");
  assert.equal(b.ratingSummaryText(old), "");
  b.requests[0].resolve(pool(8));
  await prior;
  assert.equal(b.state.byId.get(old.card_id), old);
  assert.equal(b.errors.length, 0);

  const freshDocument = harness("tam");
  freshDocument.applyPool(pool(6));
  assert.equal(freshDocument.ratingSummaryText(freshDocument.state.pool[0]), "");
  freshDocument.applyPool(pool(6, old, {rating_deck: "tam"}));
  assert.equal(freshDocument.ratingSummaryText(old), "Tier A · H 75 (6P)");
});
