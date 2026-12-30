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

function setup({ german = false, data = answer(), document, onFocus: seen } = {}) {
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
    showUnowned: async () => { unowned = true; pool.set("id-Theirs", { card_id: "id-Theirs", available: 1 }); log.push(["showUnowned"]); },
    openTamNote: (name) => log.push(["note", name]),
    token: () => token, isCurrent: (value) => value === token,
  };
  render();
  return { body: () => body, deps, deck, log, toasts, render };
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
  assert.deepEqual(focused.slice(0, 1), ["style:two"]);
});
