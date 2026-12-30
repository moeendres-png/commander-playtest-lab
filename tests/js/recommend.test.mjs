import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

// The "Recommendations" tab of BUILD (#2630): what is shown, and what "Take over" and "Undo" do.
const source = readFileSync(new URL("../../src/commander_lab/studio/static/recommend.js", import.meta.url), "utf8");

let onFocus = () => {};
const h = (tag, props, ...children) => ({
  dataset: props?.dataset,
  focus() { onFocus(this.dataset.focus); },
  // one level only, as the page's h(): a deeper array would reach the screen as "[object ...]"
  tag, props: props || {}, children: children.flat().filter((item) => item !== null && item !== undefined && item !== false).map((item) => Array.isArray(item) ? String(item) : item),
  append(...items) { this.children.push(...items); },
  replaceChildren(...items) { this.children = items; },
  addEventListener() {},
  contains: () => false,
  querySelectorAll() { return walk(this).filter((node) => node.dataset?.focus); },
  setAttribute(name, value) { this.props[name] = value; },
});
const walk = (node, out = []) => {
  if (node && typeof node === "object") { out.push(node); node.children.forEach((child) => walk(child, out)); }
  return out;
};
const text = (node) => typeof node === "object" && node ? node.children.map(text).join(" ") : String(node ?? "");
const buttons = (root, label) => walk(root).filter((node) => node.tag === "button" && text(node) === label);
const settle = () => new Promise((resolve) => setImmediate(resolve));

const loc = (value) => ({ de: value + " (de)", en: value + " (en)" });
const rec = (extra) => ({
  oracle_id: "o-" + extra.name, card_id: "id-" + extra.name, task: loc("task"), why: loc("why"), cut_hint: null,
  cut: null, sources: ["g"], basis: "guide", in_deck: false, owned: 1, free: 1, source: "own",
  legality: "legal", rating: null, image: null, tam_note: false, ...extra,
});
const answer = () => ({
  stored: true, rating_unavailable: false, note: loc("A guide is an opinion"), observed_on: "2026-12-30",
  sources: [
    { id: "g", title: "Guide title", author_or_site: "Guide site", url: "https://example.org/g", kind: "primer", status: "read", transfer: false, published: null, accessed: "2026-12-30" },
    { id: "bad", title: "Bad", author_or_site: "Bad site", url: "javascript:alert(1)", kind: "data", status: "snippet_only", transfer: true, published: null, accessed: "2026-12-30" },
  ],
  disagreements: [{ ...loc("they disagree"), sources: ["g"] }],
  styles: [
    { id: "one", title: loc("Style one"), plan: loc("plan"), mulligan: loc("keep"), key_turns: loc("turns"), win_conditions: loc("win"), weaknesses: loc("weak"), inferred: ["mulligan", "key_turns"], sources: ["g"],
      refused: [{ oracle_id: "x", name: "Banned One", reason: "not_legal" }],
      recommendations: [
        rec({ name: "Mine", cut: { card_id: "id-Old", oracle_id: "o-old", name: "Old", origin: "cut_lab" }, rating: { value: 61, tier: "B", players: 6 } }),
        rec({ name: "Theirs", source: "purchase", owned: 0, free: 0, basis: "deck_data", sources: ["g", "bad"], cut: { card_id: "id-Guide", oracle_id: "o-guide", name: "Guide Cut", origin: "guide" } }),
        rec({ name: "Held", in_deck: true }),
        rec({ name: "Ghost", card_id: null, source: null, owned: null, free: null, legality: "unknown" }),
      ] },
    { id: "two", title: loc("Style two"), plan: loc("plan two"), mulligan: loc("keep"), key_turns: loc("turns"), win_conditions: loc("win"), weaknesses: loc("weak"), inferred: [], sources: [], refused: [], recommendations: [] },
  ],
});

function setup({ german = false, data = answer(), document, onFocus: seen, over = () => ({}) } = {}) {
  onFocus = seen || (() => {});
  const deck = new Map([["id-Old", 1], ["id-Held", 1]]);
  const pool = new Map([["id-Mine", { card_id: "id-Mine", available: 1 }], ["id-Old", { card_id: "id-Old", available: 1 }]]);
  const log = [], toasts = [];
  let unowned = false, token = 0, body;
  const context = {
    StudioUI: { num: String, recall: (key, fallback) => fallback, remember() {} },
    StudioLocale: { language: german ? "de" : "en" },
    ...(document ? { document } : {}),
  };
  runInNewContext(source + "\nthis.StudioRecommend = StudioRecommend;", context);
  const render = () => { token += 1; body = h("div"); context.StudioRecommend.render(body, deps); };
  const deps = {
    h, api: async (url, method, payload) => { log.push(["api", url, payload.commander]); return data; },
    entries: () => [...deck].map(([card_id, quantity]) => ({ card_id, quantity, zone: "main" })),
    fail: String, toast: (value) => toasts.push(value), openCard: (card) => log.push(["open", card.card_id]),
    add: (card) => { log.push(["add", card.card_id]); deck.set(card.card_id, 1); render(); },
    remove: (card) => { log.push(["remove", card.card_id]); deck.delete(card.card_id); render(); },
    qty: (id) => deck.get(id) || 0, maxCopies: (card) => Math.min(1, card.available), hoverPreview() {},
    commander: "Chulane, Teller of Tales", card: (id) => pool.get(id), deckKey: () => "d::main", players: () => 6,
    cutOrder: () => ({ cohort: "all" }), unownedShown: () => unowned,
    showUnowned: async () => { unowned = true; pool.set("id-Theirs", { card_id: "id-Theirs", available: 1 }); log.push(["showUnowned"]); return true; },
    canTest: () => true, saveAndTest: () => log.push(["test"]),
    openTamNote: (name) => log.push(["note", name]),
    token: () => token, isCurrent: (value) => value === token,
  };
  Object.assign(deps, over({ deck, pool, log }));
  render();
  return { body: () => body, deps, deck, pool, log, toasts, render };
}

test("shows the playstyle, every field per card and the marks, in both languages", async () => {
  for (const german of [false, true]) {
    const page = setup({ german });
    await settle();
    const shown = text(page.body());
    const lang = german ? "(de)" : "(en)";
    for (const part of ["Style one", "plan", "keep", "turns", "win", "weak", "task", "why", "A guide is an opinion"]) assert.ok(shown.includes(part + " " + lang), part);
    const words = german
      ? ["Mulligan", "Aufgabe", "Warum", "Raus dafür", "Quelle", "Besitz", "Vorschlag aus „Kürzen“, nicht aus dem Guide", "Quelle: Guide oder Artikel", "Quelle: nur Deckdaten", "Zukauf", "Schon im Deck", "Kartenbewertung (Modellurteil)", "unbekannt", "Abgeleitet"]
      : ["Mulligan", "Task", "Why", "Cut for it", "Source", "Owned", "Suggestion from “Cuts”, not from the guide", "Source: guide or article", "Source: deck data only", "Not owned", "Already in deck", "Card rating (model judgement)", "unknown", "Inferred"];
    for (const word of words) assert.ok(shown.includes(word), word);
    assert.ok(!shown.includes("[object"), "a nested list reached the screen");
    assert.ok(shown.includes("Banned One"));
    // the order of the file, no sorting
    assert.ok(shown.indexOf("Mine") < shown.indexOf("Theirs") && shown.indexOf("Theirs") < shown.indexOf("Held"));
    const links = walk(page.body()).filter((node) => node.tag === "a");
    assert.ok(links.length && links.every((node) => node.props.href.startsWith("https://") && node.props.rel === "noreferrer noopener"));
    assert.ok(!/price|preis|€/i.test(shown));
  }
});

test("the source label claims the kind of source only, and the cut rule is said above the cards", async () => {
  for (const german of [false, true]) {
    const page = setup({ german });
    await settle();
    const shown = text(page.body());
    assert.ok(!/erklärt die Karte|explains the card/i.test(shown));
    const line = german
      ? "Jeder Schnitt gilt für einen Tausch allein und wird nach einer Übernahme neu berechnet."
      : "Each cut is meant for one swap alone and is recomputed after a takeover.";
    assert.ok(shown.includes(line) && shown.indexOf(line) < shown.indexOf("Mine"));
  }
});

test("chips switch the playstyle and filters narrow the list", async () => {
  const page = setup();
  await settle();
  const names = () => walk(page.body()).filter((node) => node.tag === "li" && node.props.class === "card-box").map((node) => walk(node).find((item) => item.props.class === "recommend-name")).map(text);
  assert.deepEqual(names(), ["Mine", "Theirs", "Held", "Ghost"]);
  for (const [label, expected] of [["Owned", ["Mine", "Held"]], ["Not owned", ["Theirs"]], ["Already in deck", ["Held"]], ["All", ["Mine", "Theirs", "Held", "Ghost"]]]) {
    const chip = walk(page.body()).find((node) => node.tag === "button" && text(node).startsWith(label) && node.props.dataset?.focus?.startsWith("filter:"));
    chip.props.onclick();
    assert.equal(chip.tag, "button");
    assert.deepEqual(names(), expected, label);
  }
  buttons(page.body(), "Style two (en)")[0].props.onclick();
  assert.ok(text(page.body()).includes("plan two (en)"));
  assert.deepEqual(names(), []);
});

test("take over removes the cut and adds the card; undo restores both", async () => {
  const page = setup();
  await settle();
  assert.equal(buttons(page.body(), "Take over").length, 2); // not for the held and the unknown card
  buttons(page.body(), "Take over")[0].props.onclick();
  await settle();
  assert.deepEqual(page.log.filter(([what]) => what === "add" || what === "remove"), [["remove", "id-Old"], ["add", "id-Mine"]]);
  assert.deepEqual([...page.deck.keys()].sort(), ["id-Held", "id-Mine"]);
  buttons(page.body(), "Undo")[0].props.onclick();
  await settle();
  assert.deepEqual([...page.deck.keys()].sort(), ["id-Held", "id-Old"]);
  assert.equal(buttons(page.body(), "Undo").length, 0);
});

test("a card outside the collection switches the unowned pool on; a gone cut is not removed", async () => {
  const page = setup();
  await settle();
  buttons(page.body(), "Take over")[1].props.onclick();
  await settle();
  assert.ok(page.log.some(([what]) => what === "showUnowned"));
  assert.ok(page.deck.has("id-Theirs"));
  assert.ok(!page.log.some(([what]) => what === "remove"));
});

test("no stored research is said plainly", async () => {
  for (const german of [false, true]) {
    const page = setup({ german, data: { stored: false, styles: [] } });
    await settle();
    assert.ok(text(page.body()).includes(german ? "keine Recherche gespeichert" : "No research is stored"));
  }
});

test("a redraw of the deck panel gives the focused control its focus back", async () => {
  const focused = [];
  const body = {};
  const page = setup({ document: { addEventListener() {}, body, activeElement: body }, onFocus: (name) => focused.push(name) });
  await settle();
  buttons(page.body(), "Style two (en)")[0].props.onclick();
  focused.length = 0;
  page.render(); // the editor redraws the tab, for example after the draft was saved
  assert.deepEqual(focused.slice(0, 1), ["playstyle:two"]);
});

// "Take over" may wait for the purchase pool; what was clicked must still be what is edited.
for (const [what, change] of [
  ["another variant", (page) => { page.variant = "d::b"; }],
  ["another deck list", (page) => { page.deck.set("id-Other", 1); }],
]) {
  test(`take over changes nothing when ${what} is open after the pool has loaded`, async () => {
    const live = { variant: "d::main" };
    const page = setup({
      over: ({ deck, pool }) => {
        live.deck = deck;
        return {
          deckKey: () => live.variant,
          showUnowned: async () => { pool.set("id-Theirs", { card_id: "id-Theirs", available: 1 }); change(live); return true; },
        };
      },
    });
    await settle();
    buttons(page.body(), "Take over")[1].props.onclick();
    await settle();
    assert.deepEqual(page.log.filter(([name]) => name === "add" || name === "remove"), []);
    assert.ok(page.toasts.some((value) => value.includes("nothing was changed")), page.toasts.join("|"));
  });
}

test("a superseded or failed pool load changes nothing and says so", async () => {
  for (const showUnowned of [async () => false, async () => { throw new Error("offline"); }]) {
    const page = setup({ over: ({ pool }) => ({ showUnowned: () => { pool.set("id-Theirs", { card_id: "id-Theirs", available: 1 }); return showUnowned(); } }) });
    await settle();
    buttons(page.body(), "Take over")[1].props.onclick();
    await settle();
    assert.deepEqual(page.log.filter(([name]) => name === "add" || name === "remove"), []);
    assert.equal(page.toasts.length, 1);
  }
});

test("an answer that arrives after a newer redraw is not painted", async () => {
  const waiting = [];
  const page = setup({ over: () => ({ api: () => new Promise((resolve) => waiting.push(resolve)) }) });
  const first = page.body();
  page.render();
  const second = page.body();
  waiting[0](answer());
  await settle();
  assert.ok(!text(first).includes("Style one") && !text(second).includes("Style one"));
  waiting[1](answer());
  await settle();
  assert.ok(text(second).includes("Style one (en)") && !text(first).includes("Style one"));
});

test("a failed request is said in the tab", async () => {
  const page = setup({ over: () => ({ api: async () => { throw new Error("server down"); } }) });
  await settle();
  assert.ok(text(page.body()).includes("Could not load recommendations: Error: server down"));
});

test("undo changes nothing when the removed card is gone, and is not offered once the card left", async () => {
  const page = setup();
  await settle();
  buttons(page.body(), "Take over")[0].props.onclick();
  await settle();
  page.pool.delete("id-Old");
  buttons(page.body(), "Undo")[0].props.onclick();
  await settle();
  assert.deepEqual([...page.deck.keys()].sort(), ["id-Held", "id-Mine"]);
  assert.ok(page.toasts.some((value) => value.includes("nothing was changed")));
  page.deck.delete("id-Mine"); // removed by hand in the editor
  page.render();
  await settle();
  assert.equal(buttons(page.body(), "Undo").length, 0);
});

test("a card without a free copy cannot be taken over", async () => {
  const data = answer();
  data.styles[0].recommendations[0].free = 0;
  const bound = setup({ data });
  await settle();
  assert.equal(buttons(bound.body(), "Take over")[0].props.disabled, true);
  assert.ok(text(bound.body()).includes("No free copy."));
  const full = setup();
  await settle();
  full.pool.set("id-Mine", { card_id: "id-Mine", available: 0 });
  buttons(full.body(), "Take over")[0].props.onclick();
  await settle();
  assert.deepEqual(full.log.filter(([name]) => name === "add" || name === "remove"), []);
  assert.ok(full.toasts.some((value) => value.includes("No free copy")));
});

test("the purchase pool has one switch, for its checkbox and for a recommended card", async () => {
  const app = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
  const start = app.indexOf("async function setUnownedPool(");
  assert.ok(start > 0, "setUnownedPool");
  const code = app.slice(start, app.indexOf("\n}", start) + 2);
  for (const current of [true, false]) {
    const state = { includeUnowned: false, shown: 7, superfriendsFilter: "missing" };
    const fields = { "f-unowned": { checked: false }, "f-free": { checked: true } };
    const calls = [];
    const set = runInNewContext(code + "\nsetUnownedPool;", {
      state, $: (id) => fields[id], loadPool: async () => { calls.push("load"); return current; },
      filterHooks: { presets: () => calls.push("presets"), scope: () => calls.push("scope") },
    });
    assert.equal(await set(true), current);
    assert.deepEqual([state.includeUnowned, fields["f-unowned"].checked, fields["f-free"].checked, state.shown], [true, true, false, 120]);
    assert.deepEqual(calls, current ? ["load", "scope"] : ["load"]);
    calls.length = 0;
    await set(false);
    assert.equal(state.superfriendsFilter, "");
    assert.deepEqual(calls, current ? ["presets", "load", "scope"] : ["presets", "load"]);
  }
  assert.ok(app.includes('await setUnownedPool($("f-unowned").checked)'));
  assert.ok(app.includes("showUnowned: () => setUnownedPool(true)"));
});

test("sources of one card that share a site are told apart by their page title", async () => {
  const data = answer();
  const source = (id, site, title) => ({ ...data.sources[0], id, author_or_site: site, title, url: "https://example.org/" + id });
  data.sources.push(source("a", "Same site", "Commander page"), source("b", "Same site", "Theme page"), source("c", "Other site", "Its article"));
  data.styles[0].recommendations = [rec({ name: "Mine", sources: ["a", "b", "c"] }), rec({ name: "Held", sources: ["a", "c"] })];
  const page = setup({ data });
  await settle();
  const links = walk(page.body()).filter((node) => node.tag === "li" && node.props.class === "card-box")
    .map((card) => walk(card).filter((node) => node.tag === "a").map(text));
  // only a site named twice for the same card changes its link text
  assert.deepEqual(links, [["Commander page", "Theme page", "Other site"], ["Same site", "Other site"]]);
});

test("the person picks the card that leaves; the first one offered is the preset", async () => {
  const cut = (name) => ({ card_id: "id-" + name, oracle_id: "o-" + name, name, origin: "cut_lab" });
  const data = answer();
  Object.assign(data.styles[0].recommendations[0], { cut: cut("Old"), cut_choices: [cut("Old"), cut("Held")] });
  const page = setup({ data, over: ({ pool }) => { pool.set("id-Held", { card_id: "id-Held", available: 1 }); return {}; } });
  await settle();
  const select = () => walk(page.body()).find((node) => node.tag === "select");
  assert.deepEqual(select().children.map((node) => [text(node), node.props.selected]), [["Old", true], ["Held", false]]);
  select().props.onchange({ target: { value: "id-Held" } });
  page.render();
  await settle();
  assert.deepEqual(select().children.map((node) => node.props.selected), [false, true]);
  buttons(page.body(), "Take over")[0].props.onclick();
  await settle();
  assert.deepEqual(page.log.filter(([what]) => what === "remove" || what === "add"), [["remove", "id-Held"], ["add", "id-Mine"]]);
});

test("a swap taken over leads to the paired games, without one there is nothing to test", async () => {
  const page = setup();
  await settle();
  assert.equal(buttons(page.body(), "Save and test in games").length, 0);
  buttons(page.body(), "Take over")[0].props.onclick();
  await settle();
  buttons(page.body(), "Save and test in games")[0].props.onclick();
  assert.deepEqual(page.log.at(-1), ["test"]);
  buttons(page.body(), "Undo")[0].props.onclick();
  await settle();
  assert.equal(buttons(page.body(), "Save and test in games").length, 0);
});
