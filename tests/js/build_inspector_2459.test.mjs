import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

// Runs the real build_inspector.js against a small DOM stand-in (#2459, review P2 of #2470).
// The real-browser acceptance at three sizes lives in tests/js/browser/build_inspector_2459.js.
const source = readFileSync(new URL("../../src/commander_lab/studio/static/build_inspector.js", import.meta.url), "utf8");

const textOf = node => node?.nodeType === 3 ? node.textContent : (node?.children ?? []).map(textOf).join("");

function simple(selector) {
  const m = /^([a-z0-9]+)?((?:[#.][\w-]+)*)$/i.exec(selector);
  assert.ok(m, "unsupported selector " + selector);
  return { tag: m[1], parts: (m[2].match(/[#.][\w-]+/g) ?? []) };
}
function matchesSimple(node, selector) {
  if (!node?.tag) return false;
  const { tag, parts } = simple(selector);
  if (tag && node.tag !== tag) return false;
  return parts.every(part => part[0] === "#"
    ? node.id === part.slice(1)
    : node.className.split(/\s+/).includes(part.slice(1)));
}
function matches(node, selectorList) {
  return selectorList.split(",").map(s => s.trim()).some(sel => {
    const chain = sel.split(/\s+/);
    if (!matchesSimple(node, chain.at(-1))) return false;
    let at = node.parentNode;
    for (let i = chain.length - 2; i >= 0; i -= 1) {
      while (at && !matchesSimple(at, chain[i])) at = at.parentNode;
      if (!at) return false;
      at = at.parentNode;
    }
    return true;
  });
}

function build() {
  const document = { activeElement: null, root: null };
  class El {
    constructor(tag) {
      this.tag = tag; this.children = []; this.parentNode = null; this.id = ""; this.className = "";
      this.dataset = {}; this.hidden = false; this.disabled = false; this.tabIndex = -1;
      this.attrs = {}; this.listeners = []; this.open = false; this.nodeType = 1;
    }
    get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === document.root; }
    get firstChild() { return this.children[0] ?? null; }
    get firstElementChild() { return this.children.find(c => c.nodeType === 1) ?? null; }
    get textContent() { return textOf(this); }
    set textContent(value) { this.children = [{ nodeType: 3, textContent: String(value), parentNode: this }]; }
    get classList() { return { contains: name => this.className.split(/\s+/).includes(name) }; }
    getClientRects() { return this.isConnected && !this.hidden ? [{}] : []; }
    getBoundingClientRect() { return { width: 0, right: 0 }; }
    setAttribute(name, value) { this.attrs[name] = String(value); }
    getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
    removeAttribute(name) { delete this.attrs[name]; }
    addEventListener(type, fn, capture = false) { this.listeners.push({ type, fn, capture: capture === true || capture?.capture }); }
    append(...items) {
      for (const item of items.flat()) {
        if (item === null || item === undefined || item === false) continue;
        const node = typeof item === "object" ? item : { nodeType: 3, textContent: String(item) };
        node.parentNode?.children?.splice(node.parentNode.children.indexOf(node), 1);
        node.parentNode = this;
        this.children.push(node);
      }
    }
    replaceChildren(...items) { this.children.forEach(c => { c.parentNode = null; }); this.children = []; this.append(...items); }
    contains(node) { for (let n = node; n; n = n.parentNode) if (n === this) return true; return false; }
    closest(selector) { for (let n = this; n?.tag; n = n.parentNode) if (matches(n, selector)) return n; return null; }
    matches(selector) { return matches(this, selector); }
    querySelectorAll(selector) {
      const out = [];
      const walk = node => { for (const c of node.children) { if (c.tag) { if (matches(c, selector)) out.push(c); walk(c); } } };
      walk(this);
      return out;
    }
    querySelector(selector) { return this.querySelectorAll(selector)[0] ?? null; }
    focus() { document.activeElement = this; }
    // dialog
    showModal() { this.open = true; }
    close() { if (!this.open) return; this.open = false; this.dispatch("close"); }
    dispatch(type) { for (const l of this.listeners) if (l.type === type) l.fn({ type }); }
  }
  const el = (tag, id = "", className = "") => Object.assign(new El(tag), { id, className });
  const body = el("body");
  document.root = body;
  const main = el("main");
  const ids = {};
  const add = (node, parent = body) => { parent.append(node); if (node.id) ids[node.id] = node; return node; };
  add(main);
  const poolBody = add(el("div", "pool-body"), main);
  const deckBody = add(el("div", "deck-body"), main);
  for (const id of ["build-inspector", "modal-box", "save-state", "branch-select", "q", "filter-toggle"]) add(el(id === "q" ? "input" : "div", id));
  ids["build-inspector"].hidden = true;
  const dialog = add(el("dialog", "build-inspector-dialog"));
  const modal = add(el("div", "modal"));
  modal.hidden = true;
  document.querySelector = selector => selector === "main" ? main : body.querySelector(selector);
  document.querySelectorAll = selector => body.querySelectorAll(selector);

  const h = (tag, props = {}, ...children) => {
    const node = el(tag);
    for (const [key, value] of Object.entries(props ?? {})) {
      if (key === "class") node.className = value;
      else if (key === "id") node.id = value;
      else if (key === "hidden" || key === "disabled") node[key] = Boolean(value);
      else if (key === "tabIndex") node.tabIndex = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value);
    }
    node.append(...children);
    return node;
  };

  const cards = new Map();
  const counts = new Map();
  const calls = { add: [], remove: [], legacy: [], applyDeckWidth: 0 };
  const queries = { wide: { matches: true, addEventListener() {} } };
  const observers = [];
  class MutationObserver {
    constructor(callback) { this.callback = callback; observers.push(this); }
    observe() {}
    disconnect() {}
  }
  const context = {
    window: { matchMedia: query => query.includes("max-width") ? { matches: false, addEventListener() {} } : queries.wide },
    document, $: id => ids[id], h, buildCopy: en => en, mana: cost => h("span", { class: "mana" }, cost ?? ""),
    cardImageUrl: (card, side) => `/img/${card.card_id}/${side}`,
    state: { tab: "build", deckId: "d1", branch: "main", baseRevision: "R1", commanderIds: ["cmd"], byId: cards },
    branchLoading: false, loadFailed: false, FILTER_OPEN_KEY: "k", setFiltersOpen() {},
    StudioWorkbench: { applyDeckWidth() { calls.applyDeckWidth += 1; } },
    StudioUI: { recall: () => "", num: (value, digits = 0) => Number(value).toFixed(digits).replace(".", ",") },
    ratingForCard: card => cards.get(card.card_id) ?? null,
    ratingSummaryText: card => card.rating_h == null ? "" : `Card rating (model judgement) ${card.rating_h}`,
    qty: id => counts.get(id) ?? 0,
    maxCopies: entry => entry.max ?? 1,
    add: entry => { calls.add.push(entry.card_id); counts.set(entry.card_id, (counts.get(entry.card_id) ?? 0) + 1); },
    remove: entry => { calls.remove.push(entry.card_id); counts.set(entry.card_id, counts.get(entry.card_id) - 1); },
    openCard: async (...args) => { calls.legacy.push(args); },
    MutationObserver, setTimeout, JSON, Boolean, Number, String, Array, Object, Map, Set,
  };
  const cardList = [
    { card_id: "a", name: "Alpha", type_line: "Creature", text: "Alpha text", mana_cost: "{1}", has_image: true, available: 2, in_collection: true, max: 2 },
    { card_id: "cmd", name: "Commander", type_line: "Legendary Creature", text: "", has_image: false },
    { card_id: "b", name: "Beta // Gamma", type_line: "Creature // Creature", text: "Front\n//\nBack", has_back: true, has_image: true, available: 0, in_collection: true },
  ];
  for (const card of cardList) cards.set(card.card_id, card);
  const tile = (card, parent, tileName = "tile-name") => {
    const holder = h("div", { class: "tile", "data-card-id": card.card_id });
    holder.dataset.cardId = card.card_id;
    // Mirrors the existing grid: the control hands the exact registry record to openCard.
    const control = h("button", { class: tileName, onclick: () => context.openCard(cards.get(card.card_id)) });
    holder.append(control);
    parent.append(holder);
    return control;
  };
  runInNewContext(source, context);
  const sidebar = ids["build-inspector"];

  function fire(target, type, extra = {}) {
    const event = { type, target, button: 0, repeat: false, key: "", defaultPrevented: false,
      preventDefault() { this.defaultPrevented = true; }, stopPropagation() { this.stopped = true; }, ...extra };
    const path = []; for (let n = target; n; n = n.parentNode) path.unshift(n);
    for (const n of path) for (const l of n.listeners ?? []) if (l.type === type && l.capture) l.fn(event);
    for (const l of target.listeners) if (l.type === type && !l.capture) l.fn(event);
    if (event.stopped) return event;
    for (const n of path.slice(0, -1).reverse()) for (const l of n.listeners ?? []) if (l.type === type && !l.capture) l.fn(event);
    return event;
  }
  const refresh = () => observers.forEach(o => o.callback());
  const panelButton = label => [...(dialog.querySelectorAll("button")), ...(sidebar.querySelectorAll("button"))]
    .find(b => textOf(b) === label);
  return { ctx: context, cards, counts, calls, queries, tile, poolBody, deckBody, dialog, sidebar, fire, refresh, panelButton, ids, h };
}

const tick = () => new Promise(resolve => setTimeout(resolve, 0));

test("a click on a pool tile inspects the exact registry card without touching the deck", async () => {
  const t = build();
  const control = t.tile(t.cards.get("a"), t.poolBody);
  t.fire(control, "click");
  await tick();
  assert.equal(t.calls.legacy.length, 0);
  assert.deepEqual([t.calls.add, t.calls.remove], [[], []]);
  assert.equal(t.sidebar.hidden, false, "wide layout docks the inspector");
  assert.match(textOf(t.sidebar), /Alpha/);
  assert.equal(t.dialog.open, false);
  assert.equal(t.ctx.document.activeElement.id, "inspector-heading");
});

test("the inspector shows a rating with its reason, and nothing for a card without a value", async () => {
  const t = build();
  Object.assign(t.cards.get("a"), { rating_h: 80, rating_tier: "A", rating_reason: "Flexible removal", rating_parts: [3.5, 2, 4, 1, 0] });
  t.fire(t.tile(t.cards.get("a"), t.poolBody), "click");
  await tick();
  assert.match(textOf(t.sidebar), /A · Card rating \(model judgement\) 80 · 3,5\/2\/4\/1\/0 – Flexible removal/);
  t.cards.get("b").rating_h = null;
  t.fire(t.tile(t.cards.get("b"), t.poolBody), "click");
  await tick();
  assert.doesNotMatch(textOf(t.sidebar), /rating|null|undefined/);
});

test("a narrow layout shows the same inspector in the dialog and focuses Close", () => {
  const t = build();
  t.queries.wide.matches = false;
  t.refresh();
  const control = t.tile(t.cards.get("a"), t.poolBody);
  t.fire(control, "click");
  assert.equal(t.dialog.open, true);
  assert.equal(t.sidebar.hidden, true);
  assert.equal(t.ctx.document.activeElement.textContent, "Close");
  assert.match(textOf(t.dialog), /Alpha/);
});

test("Add and Remove obey editable() and the copy limits", () => {
  const t = build();
  t.fire(t.tile(t.cards.get("a"), t.poolBody), "click");
  const plus = t.panelButton("Add to deck"), minus = t.panelButton("Remove");
  assert.equal(minus.disabled, true);
  assert.equal(plus.disabled, false);
  plus.listeners.find(l => l.type === "click").fn();
  assert.deepEqual(t.calls.add, ["a"]);
  plus.listeners.find(l => l.type === "click").fn();
  assert.deepEqual(t.calls.add, ["a", "a"]);
  plus.listeners.find(l => l.type === "click").fn();
  assert.deepEqual(t.calls.add, ["a", "a"], "no third copy over the limit of two");
  minus.listeners.find(l => l.type === "click").fn();
  assert.deepEqual(t.calls.remove, ["a"]);
  const guards = [
    ["no saved base revision", () => { t.ctx.state.baseRevision = ""; }],
    ["branch still loading", () => { t.ctx.branchLoading = true; }],
    ["load failed", () => { t.ctx.loadFailed = true; }],
  ];
  for (const [name, apply] of guards) {
    t.ctx.state.baseRevision = "R1"; t.ctx.branchLoading = false; t.ctx.loadFailed = false;
    apply();
    const adds = t.calls.add.length, removes = t.calls.remove.length;
    t.counts.set("a", 1);
    plus.listeners.find(l => l.type === "click").fn();
    minus.listeners.find(l => l.type === "click").fn();
    assert.equal(t.calls.add.length, adds, name + ": add blocked");
    assert.equal(t.calls.remove.length, removes, name + ": remove blocked");
  }
});

test("the commander card can be inspected but never added or removed", () => {
  const t = build();
  t.fire(t.tile(t.cards.get("cmd"), t.poolBody), "click");
  assert.match(textOf(t.sidebar), /Commander/);
  assert.match(textOf(t.sidebar), /1 in deck/);
  t.counts.set("cmd", 1);
  for (const label of ["Add to deck", "Remove"]) {
    const button = t.panelButton(label);
    assert.equal(button.disabled, true, label + " is disabled for the commander");
    button.listeners.find(l => l.type === "click").fn();
  }
  assert.deepEqual([t.calls.add, t.calls.remove], [[], []]);
});

test("openCard falls through to the existing detail view unless a real card click handed it the exact record", async () => {
  const t = build();
  const exact = t.cards.get("a");
  await t.ctx.openCard(exact);
  assert.equal(t.calls.legacy.length, 1, "no pending click: legacy");
  const clickWith = async open => {
    const control = t.h("button", { class: "tile-name", onclick: open });
    const holder = t.h("div", { class: "tile" }); holder.append(control); t.poolBody.append(holder);
    t.fire(control, "click");
    await tick();
  };
  await clickWith(() => t.ctx.openCard(exact, "swap-anchor"));
  assert.equal(t.calls.legacy.length, 2, "extra arguments (swap path): legacy");
  assert.doesNotMatch(textOf(t.sidebar), /Alpha/);
  await clickWith(() => t.ctx.openCard({ ...exact }));
  assert.equal(t.calls.legacy.length, 3, "a copy of the record is not inspected");
  await clickWith(() => t.ctx.openCard(exact));
  assert.equal(t.calls.legacy.length, 3, "the exact registry record is inspected, not forwarded");
  assert.match(textOf(t.sidebar), /Alpha/);
});

test("a pending handoff never survives its own event turn, even when bubbling is stopped", async () => {
  const t = build();
  const dead = t.h("button", { class: "tile-name", onclick: event => event.stopPropagation() });
  const holder = t.h("div", { class: "tile" }); holder.append(dead); t.poolBody.append(holder);
  t.fire(dead, "click");
  await tick();
  await t.ctx.openCard(t.cards.get("a"));
  assert.equal(t.calls.legacy.length, 1, "a later programmatic open is never turned into an inspection");
  assert.doesNotMatch(textOf(t.sidebar), /Alpha/);
});

test("a prevented event or a non-primary button never starts an inspection", async () => {
  const t = build();
  const control = t.tile(t.cards.get("a"), t.poolBody);
  t.fire(control, "click", { defaultPrevented: true });
  await tick();
  assert.equal(t.calls.legacy.length, 1);
  t.fire(control, "click", { button: 1 });
  await tick();
  assert.equal(t.calls.legacy.length, 2);
  assert.doesNotMatch(textOf(t.sidebar), /Alpha/);
});

test("repeated Enter or Space on a deck card is swallowed, a first press inspects", async () => {
  const t = build();
  const stack = t.h("div", { class: "stack-card", tabIndex: 0, onkeydown: event => { if (!event.defaultPrevented) t.ctx.openCard(t.cards.get("a")); } });
  t.deckBody.append(stack);
  const repeated = t.fire(stack, "keydown", { key: "Enter", repeat: true });
  assert.equal(repeated.defaultPrevented, true);
  assert.equal(t.calls.legacy.length, 0);
  assert.doesNotMatch(textOf(t.sidebar), /Alpha/);
  t.fire(stack, "keydown", { key: " " });
  assert.match(textOf(t.sidebar), /Alpha/);
  const other = t.fire(stack, "keydown", { key: "ArrowDown" });
  assert.equal(other.defaultPrevented, false);
  await tick();
});

test("on the Simulate tab the existing detail view is untouched", async () => {
  const t = build();
  t.ctx.state.tab = "sim";
  const control = t.tile(t.cards.get("a"), t.poolBody);
  t.fire(control, "click");
  await tick();
  assert.equal(t.calls.legacy.length, 1);
  assert.doesNotMatch(textOf(t.sidebar), /Alpha/);
});

test("switching deck or branch clears the selection and closes the dialog", () => {
  const t = build();
  t.queries.wide.matches = false;
  t.refresh();
  t.fire(t.tile(t.cards.get("a"), t.poolBody), "click");
  assert.equal(t.dialog.open, true);
  t.ctx.state.branch = "other";
  t.refresh();
  assert.equal(t.dialog.open, false);
  assert.match(textOf(t.dialog), /Choose a card/);
});

test("a flipped double-faced card shows the reverse text and keeps its own names", () => {
  const t = build();
  t.fire(t.tile(t.cards.get("b"), t.poolBody), "click");
  assert.match(textOf(t.sidebar), /Front/);
  const flip = t.panelButton("Show reverse");
  flip.listeners.find(l => l.type === "click").fn();
  assert.match(textOf(t.sidebar), /Back/);
  assert.ok(t.panelButton("Show front"));
});
