"use strict";
// Play decks: build a deck out of every card the engine supports, or bring a list, and check it.
// Runs in the Studio and in the guests' app, so it talks to /api/play-decks only. Whether a deck is
// fine is always the server's answer (/check); this file only shows it. All data is set as text.

// ---------------------------------------------------------------------------------- pure parts
const PlayDeck = (() => {
  const SIZE = 100;
  const COLORS = ["W", "U", "B", "R", "G"];
  const BASICS = { W: "Plains", U: "Island", B: "Swamp", R: "Mountain", G: "Forest" };
  const GROUPS = ["creature", "planeswalker", "battle", "instant", "sorcery", "artifact", "enchantment", "land", "other"];

  const front = (card) => String(card.type_line || "").split(" // ")[0];
  const isBasic = (card) => front(card).startsWith("Basic ");
  const isLand = (card) => /\bLand\b/.test(front(card));
  const many = (card) => isBasic(card) || /A deck can have (any number|up to)/.test(card.oracle_text || "");
  function group(card) {
    const line = front(card);
    if (/\bCreature\b/.test(line)) return "creature";
    if (/\bLand\b/.test(line)) return "land";
    return GROUPS.find((name) => new RegExp(`\\b${name}\\b`, "i").test(line)) || "other";
  }
  // rows: [{ card, qty }] -> [{ group, count, rows }] in reading order, by mana value and name
  function grouped(rows) {
    const found = new Map(GROUPS.map((name) => [name, []]));
    for (const row of rows) found.get(group(row.card)).push(row);
    return [...found].filter(([, items]) => items.length).map(([name, items]) => ({
      group: name,
      count: items.reduce((sum, item) => sum + item.qty, 0),
      rows: items.sort((a, b) => a.card.mana_value - b.card.mana_value || a.card.name.localeCompare(b.card.name)),
    }));
  }
  // eight bars, 0 to 7 and more; lands do not count
  function curve(rows) {
    const bars = new Array(8).fill(0);
    for (const { card, qty } of rows) if (!isLand(card) || group(card) === "creature") bars[Math.min(7, Math.floor(card.mana_value))] += qty;
    return bars;
  }
  function pips(rows) {
    const sum = { W: 0, U: 0, B: 0, R: 0, G: 0 };
    for (const { card, qty } of rows) {
      for (const symbol of String(card.mana_cost || "").match(/\{[^}]+\}/g) || []) {
        const hit = COLORS.filter((color) => symbol.slice(1, -1).split("/").includes(color));
        for (const color of hit) sum[color] += qty / hit.length;
      }
    }
    return sum;
  }
  // The basic lands that fill the deck up: the finished mix follows the coloured mana symbols, what is
  // already there counts and nothing is taken away. -> { Forest: 12, ... }
  function fillBasics(rows, identity, size = SIZE) {
    const missing = size - rows.reduce((sum, row) => sum + row.qty, 0);
    if (missing <= 0) return {};
    const colors = COLORS.filter((color) => identity.includes(color));
    if (!colors.length) return { Wastes: missing };
    const wanted = pips(rows), have = {};
    for (const color of colors) have[color] = rows.filter(({ card }) => isBasic(card) && card.name.endsWith(BASICS[color])).reduce((sum, row) => sum + row.qty, 0);
    if (!colors.some((color) => wanted[color] > 0)) for (const color of colors) wanted[color] = 1;
    const weight = colors.reduce((sum, color) => sum + wanted[color], 0);
    const total = missing + colors.reduce((sum, color) => sum + have[color], 0);
    const need = colors.map((color) => Math.max(0, (total * wanted[color]) / weight - have[color]));
    const scale = missing / (need.reduce((sum, value) => sum + value, 0) || 1);
    const share = need.map((value) => value * scale), whole = share.map(Math.floor);
    const order = share.map((value, i) => [value - whole[i], i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    for (let left = missing - whole.reduce((sum, value) => sum + value, 0), i = 0; left > 0; left -= 1, i += 1) whole[order[i % order.length][1]] += 1;
    return Object.fromEntries(colors.map((color, i) => [BASICS[color], whole[i]]).filter(([, count]) => count > 0));
  }
  // unread: [{ text, commander }], the lines nobody could read: they stay in the text
  function deckText(commanders, rows, unread = []) {
    const lines = ["Commander", ...commanders.map((card) => `1 ${card.name}`), ...unread.filter((item) => item.commander).map((item) => item.text), "", "Deck"];
    const sorted = [...rows].sort((a, b) => (a.card.name < b.card.name ? -1 : a.card.name > b.card.name ? 1 : 0));
    return [...lines, ...sorted.map(({ card, qty }) => `${qty} ${card.name}`), ...unread.filter((item) => !item.commander).map((item) => item.text)].join("\n") + "\n";
  }
  // Only a page of this very folder: never another site.
  function returnPage(search) {
    const page = new URLSearchParams(search).get("return") || "";
    return /^[a-z_]+\.html$/.test(page) ? page : null;
  }
  const artOf = (url) => (url ? url.replace("/normal/", "/art_crop/") : null);
  return { SIZE, COLORS, BASICS, GROUPS, isBasic, many, group, grouped, curve, pips, fillBasics, deckText, returnPage, artOf };
})();
if (typeof module !== "undefined") module.exports = PlayDeck;

// ---------------------------------------------------------------------------------- the page
if (typeof document !== "undefined") (() => {
  const API = "/api/play-decks";
  const DRAFT = "studio.spieldeck.draft";
  const { SIZE, COLORS } = PlayDeck;
  const german = StudioLocale.language === "de";
  const say = StudioLocale.text; // (english, german)
  const $ = (id) => document.getElementById(id);
  const back = PlayDeck.returnPage(location.search);
  const touch = matchMedia("(hover: none)");

  try { const theme = localStorage.getItem("studio-theme"); if (theme === "dark" || theme === "light") document.documentElement.dataset.theme = theme; } catch (error) { /* no storage */ }

  function h(tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (key === "class") node.className = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : value);
    }
    node.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false).map((child) => (child.nodeType ? child : String(child))));
    return node;
  }
  const SVG = "http://www.w3.org/2000/svg";
  function icon(path) {
    const svg = document.createElementNS(SVG, "svg"), line = document.createElementNS(SVG, "path");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true"); line.setAttribute("d", path);
    svg.append(line);
    return svg;
  }
  const PLUS = "M12 5v14M5 12h14", MINUS = "M5 12h14", CHECK = "M5 12.5l4.5 4.5L19 7.5";

  let toastTimer = 0;
  function toast(text, bad = false) {
    const box = $("toast");
    box.textContent = text; box.hidden = false; box.classList.toggle("error", bad);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { box.hidden = true; }, bad ? 6000 : 2600);
  }

  // ----- server
  class Refused extends Error { constructor(message, status) { super(message); this.words = message; this.status = status; } }
  // Only sentences written for people are shown, never the text of a script error.
  const reason = (error) => (error instanceof Refused ? error.words : say("That did not work. Please reload the page.", "Das hat nicht geklappt. Bitte lade die Seite neu."));
  async function api(path, options = {}) {
    let answer;
    try {
      answer = await fetch(API + path, options.body === undefined && !options.method ? {} : {
        method: options.method || "POST",
        headers: { "x-studio": "1", ...(options.body === undefined ? {} : { "content-type": "application/json" }) },
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
      });
    } catch (error) { throw new Refused(say("No connection to the host. Is the Studio still running?", "Keine Verbindung zum Gastgeber. Läuft das Studio noch?"), 0); }
    if (answer.ok) return answer.json();
    let detail = null;
    try { detail = (await answer.json()).detail; } catch (error) { /* no JSON */ }
    const text = detail && detail.message ? say(detail.message_en, detail.message)
      : answer.status === 404 ? say("This deck no longer exists.", "Dieses Deck gibt es nicht mehr.")
      : answer.status === 422 ? say("The host cannot read this input.", "Der Gastgeber kann diese Eingabe nicht lesen.")
      : say(`The host answered with an error (${answer.status}).`, `Der Gastgeber meldet einen Fehler (${answer.status}).`);
    throw new Refused(text, answer.status);
  }

  // ----- pictures and symbols
  function picture(card, { back: behind = false, eager = false } = {}) {
    const url = behind ? card.image_back : card.image;
    const box = h("span", { class: "card-pic" }, h("span", { class: "card-pic-name", "aria-hidden": "true" }, card.name));
    if (url) {
      const img = h("img", { src: url, alt: card.name, loading: eager ? "eager" : "lazy", decoding: "async", referrerpolicy: "no-referrer", width: 488, height: 680 });
      img.addEventListener("load", () => box.classList.add("loaded"), { once: true });
      img.addEventListener("error", () => img.remove(), { once: true });
      box.append(img);
    }
    return box;
  }
  function art(url, name) {
    const box = h("span", { class: "art", "aria-hidden": "true" });
    if (url) {
      const img = h("img", { src: PlayDeck.artOf(url), alt: "", loading: "lazy", decoding: "async", referrerpolicy: "no-referrer" });
      img.addEventListener("error", () => img.remove(), { once: true });
      box.append(img);
    } else box.append(h("span", { class: "art-letter" }, (name || "?").slice(0, 1)));
    return box;
  }
  const NAMES = { W: ["white", "Weiß"], U: ["blue", "Blau"], B: ["black", "Schwarz"], R: ["red", "Rot"], G: ["green", "Grün"], C: ["colorless", "Farblos"] };
  function symbol(token) {
    const colors = COLORS.filter((color) => token.split("/").includes(color));
    const node = h("span", { class: `ms${colors.length ? ` ms-${colors[0]}` : ""}${colors.length > 1 ? " ms-two" : ""}` }, colors.length === 1 && token.length === 1 ? token : token.replaceAll("/", ""));
    if (colors.length > 1) node.style.setProperty("--second", `var(--${colors[1].toLowerCase()})`);
    return node;
  }
  function mana(text) {
    const symbols = String(text || "").match(/\{[^}]+\}|\/\//g) || [];
    return symbols.length ? h("span", { class: "mana", role: "img", "aria-label": String(text) }, symbols.map((item) => (item === "//" ? " / " : symbol(item.slice(1, -1))))) : null;
  }
  const rules = (text) => String(text || "").split("\n").map((line) => (line === "//" ? h("hr") : h("p", {}, line.split(/(\{[^}]+\})/).map((part) => (/^\{.+\}$/.test(part) ? symbol(part.slice(1, -1)) : part)))));
  const identityDots = (identity) => h("span", { class: "mana", role: "img", "aria-label": (identity ? [...identity] : ["C"]).map((c) => NAMES[c][german ? 1 : 0]).join(", ") }, (identity ? [...identity] : ["C"]).map(symbol));

  // ----- state
  const state = {
    id: null, updated: null, name: "", named: false, dirty: false, saving: false,
    commanders: [], cards: new Map(), unread: [], notes: [], ignored: 0,
    check: null, checking: false, mayDelete: false, saved: null, partner: false,
  };
  const rows = () => [...state.cards.values()];
  const all = () => [...state.commanders.map((card) => ({ card, qty: 1 })), ...rows()];
  const count = () => all().reduce((sum, row) => sum + row.qty, 0);
  const identity = () => COLORS.filter((color) => state.commanders.some((card) => (card.color_identity || "").includes(color))).join("");
  const text = () => PlayDeck.deckText(state.commanders, rows(), state.unread);
  const deckName = () => state.name.trim() || state.commanders.map((card) => card.name.split(" // ")[0]).join(" + ") || say("New deck", "Neues Deck");
  const empty = () => !state.commanders.length && !state.cards.size && !state.unread.length;

  function reset() {
    Object.assign(state, { id: null, updated: null, name: "", dirty: false, commanders: [], cards: new Map(), unread: [], notes: [], ignored: 0, check: null, partner: false });
  }
  // The answer of the server about a whole list becomes the deck on screen.
  function take(check, { id = null, updated = null, dirty = false } = {}) {
    reset();
    Object.assign(state, { id, updated, dirty, name: check.named === false ? "" : check.name || "", unread: check.unread || [], notes: check.notes || [], ignored: check.ignored || 0, check });
    for (const card of check.cards) {
      if (card.commander) for (let i = 0; i < card.qty; i += 1) state.commanders.push(card);
      else state.cards.set(card.name, { card, qty: card.qty });
    }
  }
  function remember() {
    try {
      if (empty() || !state.dirty) localStorage.removeItem(DRAFT);
      else localStorage.setItem(DRAFT, JSON.stringify({ id: state.id, updated: state.updated, name: state.name, text: text() }));
    } catch (error) { /* no storage: the deck lives until the page closes */ }
  }
  function draft() {
    try { const kept = JSON.parse(localStorage.getItem(DRAFT)); return kept && typeof kept.text === "string" ? kept : null; } catch (error) { return null; }
  }

  let checkTimer = 0, checkRun = 0;
  function changed() {
    state.dirty = true; state.notes = [];
    remember();
    state.checking = true;
    paintDeck(); paintMarks();
    clearTimeout(checkTimer);
    checkTimer = setTimeout(runCheck, 280);
  }
  async function runCheck() {
    const run = (checkRun += 1);
    try {
      const check = await api("/check", { body: { text: text(), name: state.name } });
      if (run !== checkRun) return;
      state.check = check; state.checking = false;
    } catch (error) {
      if (run !== checkRun) return;
      state.check = null; state.checking = false;
      toast(reason(error), true);
    }
    paintDeck();
  }

  function setQuantity(card, qty) {
    if (qty <= 0) state.cards.delete(card.name);
    else state.cards.set(card.name, { card, qty: Math.min(99, qty) });
    changed();
  }
  const quantity = (card) => (state.cards.get(card.name)?.qty || 0) + (state.commanders.some((item) => item.name === card.name) ? 1 : 0);
  const isLeader = (card) => state.commanders.some((item) => item.name === card.name);
  function lead(card, second) {
    const kept = state.cards.get(card.name);
    if (kept) { if (kept.qty > 1) kept.qty -= 1; else state.cards.delete(card.name); }
    state.commanders = second ? [...state.commanders.slice(0, 1), card] : [card];
    changed();
  }

  // ----- views: the address keeps the view, so the phone's back button works
  let side = "pool"; // what a phone shows first in the builder
  function go(view, first = "pool") {
    side = first;
    if (location.hash === `#${view}`) show(); else location.hash = view;
  }
  function show() {
    const asked = location.hash.slice(1), view = ["commander", "build"].includes(asked) ? asked : "start";
    if (view === "build" && empty()) { const kept = draft(); if (kept) { openDraft(kept); return; } location.replace("#start"); return; }
    document.body.dataset.view = view;
    $("pd-menu").hidden = true; $("pd-more").setAttribute("aria-expanded", "false");
    scrollTo(0, 0);
    if (view === "start") loadSaved();
    if (view === "commander") openCommander();
    if (view === "build") { pane(side); side = "pool"; pool.reload(); paintDeck(); }
    paintHead();
  }
  function pane(name) {
    document.body.dataset.pane = name;
    $("tab-pool").setAttribute("aria-pressed", String(name === "pool"));
    $("tab-deck").setAttribute("aria-pressed", String(name === "deck"));
    scrollTo(0, 0);
  }
  function paintHead() {
    const build = document.body.dataset.view === "build";
    for (const id of ["pd-name", "pd-save", "pd-state"]) $(id).hidden = !build;
    $("pd-title").hidden = build;
    $("pd-use").hidden = !build || !back;
    for (const button of document.querySelectorAll("#pd-menu [data-build]")) button.hidden = !build;
    const link = $("pd-back"), start = document.body.dataset.view === "start";
    link.setAttribute("href", start ? back || "./" : "#start");
    if (!build) return;
    if (document.activeElement !== $("pd-name")) $("pd-name").value = state.name;
    $("pd-name").placeholder = deckName();
    $("pd-state").textContent = state.saving ? say("Saving…", "Speichert…") : state.dirty ? say("Not saved", "Nicht gespeichert") : state.id ? say("Saved", "Gespeichert") : "";
    $("pd-state").dataset.dirty = String(state.dirty);
    $("pd-save").disabled = state.saving || (!state.dirty && Boolean(state.id));
    const ready = Boolean(state.check?.ok) && !state.checking;
    $("pd-use").disabled = !ready || state.saving;
    $("pd-use").title = ready ? "" : say("The deck still has open points.", "Am Deck ist noch etwas offen.");
  }

  // ----- a page of cards: search, filters, "show more"
  function browser({ grid, next, countNode, query, tile, note }) {
    let run = 0, cards = [], total = 0, timer = 0, loading = false;
    async function load(more) {
      const mine = (run += 1);
      loading = true;
      if (!more) grid.classList.add("busy-grid");
      try {
        const params = new URLSearchParams({ ...query(), offset: String(more ? cards.length : 0), limit: "60" });
        const answer = await api(`/cards?${params}`);
        if (mine !== run) return;
        total = answer.total;
        if (!more) { cards = []; grid.replaceChildren(); }
        cards.push(...answer.cards);
        grid.append(...answer.cards.map((card) => tile(card, () => cards)));
        countNode.textContent = note(total);
        if (!total) grid.replaceChildren(h("p", { class: "empty" }, h("b", {}, say("No card found.", "Keine Karte gefunden.")), say("Try fewer words or another filter.", "Versuch es mit weniger Wörtern oder einem anderen Filter.")));
      } catch (error) {
        if (mine === run) countNode.textContent = reason(error);
      } finally {
        if (mine === run) { loading = false; grid.classList.remove("busy-grid"); next.hidden = cards.length >= total; }
      }
    }
    next.addEventListener("click", () => load(true));
    new IntersectionObserver((seen) => { if (seen.some((item) => item.isIntersecting) && !loading && !next.hidden) load(true); }, { rootMargin: "600px" }).observe(next);
    return {
      reload: () => load(false),
      soon: () => { clearTimeout(timer); timer = setTimeout(() => load(false), 160); },
      cards: () => cards,
    };
  }
  const number = (value) => value.toLocaleString(say("en-US", "de-DE"));

  // ----- choosing the commander
  const wantedColors = new Set();
  const commanders = browser({
    grid: $("commander-grid"), next: $("commander-next"), countNode: $("commander-count"),
    query: () => ({
      q: $("commander-q").value, sort: "rank",
      ...(state.partner ? { partner_of: state.commanders[0]?.name || "" } : { commanders: "1" }),
      ...(wantedColors.size ? { identity: wantedColors.has("C") ? "C" : [...wantedColors].join("") } : {}),
    }),
    note: (total) => (state.partner ? say(`${number(total)} matching partners`, `${number(total)} passende Partner`) : say(`${number(total)} possible commanders`, `${number(total)} mögliche Commander`)),
    tile: (card, list) => h("article", { class: "tile" },
      h("button", { type: "button", class: "tile-pic", "aria-label": say(`Look at ${card.name}`, `${card.name} ansehen`), onclick: () => openCard(card, list(), "commander") }, picture(card)),
      h("button", { type: "button", class: "tile-pick", onclick: () => pickCommander(card) }, say("Choose", "Wählen"), h("span", { class: "visually-hidden" }, ` ${card.name}`))),
  });
  function openCommander() {
    if (state.partner && !state.commanders.length) state.partner = false;
    const first = state.commanders[0];
    $("commander-heading").textContent = state.partner ? say(`Second commander beside ${first.name}`, `Zweiter Commander zu ${first.name}`) : say("Choose your commander", "Wähle deinen Commander");
    commanders.reload();
  }
  function pickCommander(card) {
    const second = state.partner;
    state.partner = false;
    lead(card, second);
    go("build");
  }
  function paintColors() {
    $("commander-colors").replaceChildren(...[...COLORS, "C"].map((color) => h("button", {
      type: "button", class: `color color-${color}`, "aria-pressed": String(wantedColors.has(color)), title: NAMES[color][german ? 1 : 0], "aria-label": NAMES[color][german ? 1 : 0],
      onclick: () => {
        if (wantedColors.has(color)) wantedColors.delete(color);
        else { if (color === "C") wantedColors.clear(); else wantedColors.delete("C"); wantedColors.add(color); }
        paintColors(); commanders.reload();
      },
    }, color)));
  }

  // ----- the card pool
  let type = "";
  const TYPES = [["", "All", "Alle"], ["creature", "Creatures", "Kreaturen"], ["instant", "Instants", "Spontan"], ["sorcery", "Sorceries", "Hexerei"], ["artifact", "Artifacts", "Artefakte"], ["enchantment", "Enchantments", "Verzauber."], ["planeswalker", "Planeswalkers", "Planeswalker"], ["land", "Lands", "Länder"]];
  const VALUES = [["", "Any mana value", "Jeder Manawert"], ["0-1", "0 to 1", "0 bis 1"], ["2-2", "2", "2"], ["3-3", "3", "3"], ["4-4", "4", "4"], ["5-5", "5", "5"], ["6-", "6 or more", "6 und mehr"]];
  const SORTS = [["rank", "Most played first", "Beliebte zuerst"], ["name", "By name", "Nach Name"], ["mv", "By mana value", "Nach Manawert"]];
  const pool = browser({
    grid: $("pool-grid"), next: $("pool-next"), countNode: $("pool-count"),
    query: () => {
      const [low, high] = $("pool-mv").value.split("-");
      return { q: $("pool-q").value, sort: $("pool-sort").value, ...(state.commanders.length ? { identity: identity() || "C" } : {}), ...(type ? { type } : {}), ...(low ? { mv_min: low } : {}), ...(high ? { mv_max: high } : {}) };
    },
    note: (total) => (state.commanders.length ? say(`${number(total)} cards in your commander's colors`, `${number(total)} Karten in den Farben deines Commanders`) : say(`${number(total)} cards`, `${number(total)} Karten`)),
    tile: poolTile,
  });
  function poolTile(card, list) {
    const node = h("article", { class: "tile", "data-card": card.name },
      h("button", { type: "button", class: "tile-pic", "aria-label": say(`Look at ${card.name}`, `${card.name} ansehen`), onclick: () => openCard(card, list(), "pool") }, picture(card)),
      h("div", { class: "tile-foot" }));
    node.card = card;
    paintTile(node);
    return node;
  }
  function stepper(card, compact = false) {
    const qty = quantity(card);
    if (isLeader(card)) return h("span", { class: "in-deck" }, say("Your commander", "Dein Commander"));
    const less = h("button", { type: "button", class: "step", "aria-label": say(`Remove ${card.name}`, `${card.name} entfernen`), onclick: () => setQuantity(card, qty - 1) }, icon(MINUS));
    const more = h("button", { type: "button", class: "step", "aria-label": say(`One more ${card.name}`, `${card.name} hinzufügen`), onclick: () => setQuantity(card, qty + 1) }, icon(PLUS));
    if (PlayDeck.many(card) && (qty || compact)) return h("span", { class: "steps" }, less, h("b", {}, qty), more);
    if (compact) return less;
    return h("button", { type: "button", class: `tile-add${qty ? " on" : ""}`, "aria-pressed": String(qty > 0), "aria-label": qty ? say(`Remove ${card.name}`, `${card.name} entfernen`) : say(`Add ${card.name}`, `${card.name} hinzufügen`), onclick: () => setQuantity(card, qty ? 0 : 1) }, icon(qty ? CHECK : PLUS), qty ? say("In the deck", "Im Deck") : say("Add", "Dazu"));
  }
  // A repainted control must not lose the keyboard: the focus goes to its successor.
  function swap(box, ...nodes) {
    const held = box.contains(document.activeElement) ? document.activeElement.getAttribute("aria-label") : null;
    box.replaceChildren(...nodes);
    if (held !== null) ([...box.querySelectorAll("button")].find((button) => button.getAttribute("aria-label") === held) || box.querySelector("button"))?.focus({ preventScroll: true });
  }
  function paintTile(node) {
    node.classList.toggle("chosen", quantity(node.card) > 0);
    swap(node.querySelector(".tile-foot"), stepper(node.card));
  }
  function paintMarks() {
    for (const node of $("pool-grid").querySelectorAll(".tile")) paintTile(node);
    if ($("card-dialog").open) paintCardActions();
  }
  function paintTypes() {
    $("pool-types").replaceChildren(...TYPES.map(([value, english, deutsch]) => h("button", { type: "button", class: `chip${type === value ? " on" : ""}`, "aria-pressed": String(type === value), onclick: () => { type = value; paintTypes(); pool.reload(); } }, say(english, deutsch))));
  }

  // ----- the deck
  const GROUP_NAMES = { creature: ["Creatures", "Kreaturen"], planeswalker: ["Planeswalkers", "Planeswalker"], battle: ["Battles", "Schlachten"], instant: ["Instants", "Spontanzauber"], sorcery: ["Sorceries", "Hexereien"], artifact: ["Artifacts", "Artefakte"], enchantment: ["Enchantments", "Verzauberungen"], land: ["Lands", "Länder"], other: ["Other", "Andere"] };

  function paintDeck() {
    peek(null);
    const total = count(), check = state.check, problems = check?.problems || [];
    $("tab-count").textContent = `${total}/${SIZE}`;
    $("tab-count").dataset.tone = state.checking ? "" : check?.ok ? "good" : "open";
    paintHead(); paintBanner(); paintCheck(total, problems); paintCurve();
    const wrong = new Set(problems.map((problem) => problem.card).filter(Boolean));
    $("deck-list").replaceChildren(...PlayDeck.grouped(rows()).map((part) => h("section", { class: "deck-group" },
      h("h3", {}, GROUP_NAMES[part.group][german ? 1 : 0], h("span", {}, part.count)),
      h("ul", {}, part.rows.map(({ card, qty }) => deckRow(card, qty, wrong.has(card.name)))))));
    if (!state.cards.size) $("deck-list").replaceChildren(h("p", { class: "empty" }, h("b", {}, say("No cards yet.", "Noch keine Karten.")), say("Add cards from the search. Everything shown there fits your commander.", "Füg Karten aus der Suche hinzu. Alles, was dort steht, passt zu deinem Commander.")));
    const missing = SIZE - total, button = $("deck-basics");
    button.disabled = missing <= 0 || !state.commanders.length;
    button.textContent = missing > 0 ? say(`Fill up with ${missing} basic lands`, `Mit ${missing} Standardländern auffüllen`) : say("Fill up with basic lands", "Mit Standardländern auffüllen");
  }
  function deckRow(card, qty, wrong) {
    const row = h("li", { class: wrong ? "wrong" : "" },
      h("button", { type: "button", class: "row-card", onclick: () => openCard(card, PlayDeck.grouped(rows()).flatMap((part) => part.rows.map((item) => item.card)), "deck") },
        h("span", { class: "row-qty" }, qty), h("span", { class: "row-name" }, card.name.split(" // ")[0]), mana((card.mana_cost || "").split(" // ")[0])),
      stepper(card, true));
    row.addEventListener("pointerenter", (event) => { if (event.pointerType === "mouse") peek(card, row); });
    row.addEventListener("pointerleave", () => peek(null));
    return row;
  }
  function peek(card, row) {
    const box = $("pd-peek");
    if (!card || touch.matches || innerWidth < 1100) { box.hidden = true; return; }
    box.replaceChildren(picture(card, { eager: true }));
    box.hidden = false;
    const at = row.getBoundingClientRect(), high = box.offsetHeight;
    box.style.setProperty("top", `${Math.max(8, Math.min(innerHeight - high - 8, at.top - high / 2))}px`);
    box.style.setProperty("left", `${at.left - box.offsetWidth - 20}px`);
  }
  function paintBanner() {
    const leaders = state.commanders;
    $("deck-banner").replaceChildren(
      h("div", { class: `banner-art n${Math.min(2, leaders.length)}` }, leaders.slice(0, 2).map((card) => art(card.image, card.name))),
      h("div", { class: "banner-words" },
        leaders.length ? h("div", { class: "banner-names" }, leaders.map((card) => h("button", { type: "button", class: "banner-name", onclick: () => openCard(card, leaders, "leader") }, card.name.split(" // ")[0]))) : h("p", { class: "banner-names" }, say("No commander yet", "Noch kein Commander")),
        h("div", { class: "banner-actions" },
          leaders.length ? identityDots(identity()) : null,
          h("button", { type: "button", onclick: () => { state.partner = false; go("commander"); } }, leaders.length ? say("Change", "Ändern") : say("Choose commander", "Commander wählen")),
          leaders.length === 1 && pairs(leaders[0]) ? h("button", { type: "button", onclick: () => { state.partner = true; go("commander"); } }, say("Add a second one", "Zweiten dazu")) : null,
          leaders.length > 1 ? h("button", { type: "button", onclick: () => { state.commanders = leaders.slice(0, 1); changed(); pool.reload(); } }, say("Without the second", "Ohne den zweiten")) : null)));
  }
  // Only whether the button is offered; which pairs are allowed is the server's answer.
  const pairs = (card) => card.partner ?? /^(Partner|Friends forever|Choose a Background|Doctor's companion)|Time Lord Doctor/m.test(`${card.oracle_text}\n${card.type_line}`);

  function paintCheck(total, problems) {
    const ok = Boolean(state.check?.ok), box = $("deck-check");
    const tone = state.checking ? "wait" : ok ? "good" : "open";
    const bar = h("div", { class: "fill" }, h("span"));
    bar.firstChild.style.setProperty("width", `${Math.min(100, total)}%`);
    const head = h("div", { class: "check-head", "data-tone": tone },
      h("strong", {}, total, h("small", {}, ` / ${SIZE}`)),
      h("span", { class: "check-word" }, state.checking ? say("Checking…", "Wird geprüft…") : ok ? say("Ready to play", "Spielbereit") : problems.length ? say(`${problems.length} open`, problems.length === 1 ? "1 Punkt offen" : `${problems.length} Punkte offen`) : say("Not checked", "Nicht geprüft")),
      bar);
    const strangers = problems.filter((problem) => problem.kind === "color_identity" && problem.card && state.cards.has(problem.card));
    const notes = [...state.notes.map((note) => say(note.message_en, note.message)), state.ignored ? say(`Left out from sideboard, maybeboard or companion: ${state.ignored}.`, `Aus Sideboard, Maybeboard oder Companion weggelassen: ${state.ignored}.`) : null].filter(Boolean);
    const list = problems.length ? h("ul", { class: "problems" }, problems.map(problemRow)) : null;
    const opened = box.querySelector("details")?.open;
    const kids = [head, ...notes.map((note) => h("p", { class: "check-note" }, note))];
    if (strangers.length > 1) kids.push(h("button", { type: "button", class: "wide", onclick: () => { for (const problem of strangers) state.cards.delete(problem.card); changed(); } }, say(`Remove all ${strangers.length} cards of other colors`, `Alle ${strangers.length} Karten anderer Farben entfernen`)));
    if (list && problems.length > 5) { const details = h("details", { class: "problem-box" }, h("summary", {}, say(`Show all ${problems.length} points`, `Alle ${problems.length} Punkte zeigen`)), list); details.open = opened ?? true; kids.push(details); } else if (list) kids.push(list);
    box.replaceChildren(...kids);
  }
  function problemRow(problem) {
    const actions = [];
    for (const name of problem.candidates || []) {
      const row = state.cards.get(name);
      if (row) actions.push(h("button", { type: "button", class: "candidate", onclick: () => { lead(row.card, false); pool.reload(); } }, art(row.card.image, name), h("span", {}, name.split(" // ")[0])));
    }
    if (problem.kind === "commander" && !problem.card && !actions.length) actions.push(h("button", { type: "button", onclick: () => go("commander") }, say("Choose commander", "Commander wählen")));
    if (problem.kind === "count" && count() < SIZE && state.commanders.length) actions.push(h("button", { type: "button", onclick: addBasics }, say("Fill up with basic lands", "Mit Standardländern auffüllen")));
    if (problem.kind === "unknown" && problem.line) for (const name of problem.similar || []) actions.push(h("button", { type: "button", onclick: () => correct(problem.card, name) }, say(`Take ${name}`, `${name} nehmen`)));
    if (problem.kind === "unknown" && problem.line) actions.push(h("button", { type: "button", onclick: () => { const at = state.unread.findIndex((item) => item.text === problem.card); if (at >= 0) state.unread.splice(at, 1); changed(); } }, say("Drop the line", "Zeile weglassen")));
    const row = problem.card ? state.cards.get(problem.card) : null;
    if (row) actions.push(problem.kind === "singleton" ? h("button", { type: "button", onclick: () => setQuantity(row.card, 1) }, say("Keep one", "Nur eine behalten")) : h("button", { type: "button", onclick: () => setQuantity(row.card, 0) }, say("Remove", "Entfernen")));
    // The offered names stand on the buttons already.
    // The line numbers are those of the text sent, not of the list the person pasted.
    const words = problem.candidates?.length ? say("No commander chosen. Who leads the deck?", "Kein Commander gewählt. Wer führt das Deck an?") : say(problem.message_en, problem.message).replace(/^(Zeile|Line) \d+: /, "");
    return h("li", { "data-kind": problem.kind }, h("p", {}, words), actions.length ? h("div", { class: "problem-actions" }, actions) : null);
  }
  function paintCurve() {
    const bars = PlayDeck.curve(rows()), high = Math.max(...bars, 1), spells = bars.reduce((sum, bar) => sum + bar, 0);
    const lands = PlayDeck.grouped(rows()).find((part) => part.group === "land")?.count || 0;
    const mean = spells ? rows().filter(({ card }) => PlayDeck.group(card) !== "land").reduce((sum, { card, qty }) => sum + card.mana_value * qty, 0) / spells : 0;
    const box = $("deck-curve");
    box.hidden = !state.cards.size;
    box.replaceChildren(
      h("p", { class: "curve-words" }, h("span", {}, h("b", {}, lands), say(" lands", " Länder")), h("span", {}, h("b", {}, mean.toLocaleString(say("en-US", "de-DE"), { minimumFractionDigits: 1, maximumFractionDigits: 1 })), say(" average mana value", " Manawert im Schnitt"))),
      h("div", { class: "curve", role: "img", "aria-label": say("Cards by mana value: ", "Karten nach Manawert: ") + bars.map((bar, i) => `${i}${i === 7 ? "+" : ""}: ${bar}`).join(", ") },
        bars.map((bar, i) => { const pillar = h("i"); pillar.style.setProperty("height", `${(bar / high) * 100}%`); return h("span", {}, h("em", {}, bar || ""), h("span", { class: "pillar" }, pillar), h("small", {}, i === 7 ? "7+" : i)); })));
  }

  const known = new Map();
  async function cardNamed(name) {
    if (!known.has(name)) {
      const answer = await api(`/cards?${new URLSearchParams({ q: name, limit: "20" })}`);
      const card = answer.cards.find((item) => item.name === name);
      if (!card) throw new Refused(say(`${name} cannot be played here.`, `${name} ist hier nicht spielbar.`), 0);
      known.set(name, card);
    }
    return known.get(name);
  }
  // A misspelt line becomes the card the person meant; its quantity stays.
  async function correct(line, name) {
    try {
      const card = await cardNamed(name), at = state.unread.findIndex((item) => item.text === line);
      if (at < 0) return;
      const [gone] = state.unread.splice(at, 1);
      if (gone.commander) state.commanders.push(card);
      else state.cards.set(name, { card, qty: (state.cards.get(name)?.qty || 0) + (Number(/^\d{1,2}/.exec(line)?.[0]) || 1) });
      changed();
    } catch (error) { toast(reason(error), true); }
  }
  async function addBasics() {
    const plan = Object.entries(PlayDeck.fillBasics(all(), identity()));
    try {
      const cards = await Promise.all(plan.map(([name]) => cardNamed(name)));
      plan.forEach(([name, more], i) => state.cards.set(name, { card: cards[i], qty: (state.cards.get(name)?.qty || 0) + more }));
      changed();
      toast(plan.map(([name, more]) => `${more} ${name}`).join(", "));
    } catch (error) { toast(reason(error), true); }
  }

  // ----- one card, large
  let shown = { card: null, list: [], place: "", behind: false };
  function openCard(card, list, place) {
    peek(null);
    shown = { card, list: [...list], place, behind: false };
    paintCard();
    if (!$("card-dialog").open) $("card-dialog").showModal();
  }
  function paintCard() {
    const { card, list } = shown, at = list.findIndex((item) => item.name === card.name);
    $("card-image").replaceChildren(picture(card, { back: shown.behind, eager: true }), card.image_back ? h("button", { type: "button", class: "turn", onclick: () => { shown.behind = !shown.behind; paintCard(); } }, say("Turn over", "Umdrehen")) : "");
    $("card-name").textContent = card.name;
    $("card-cost").replaceChildren(mana(card.mana_cost) || "");
    $("card-type").textContent = card.type_line;
    $("card-text").replaceChildren(...rules(card.oracle_text));
    $("card-size").textContent = card.power !== null && card.power !== undefined ? `${card.power}/${card.toughness}` : "";
    $("card-prev").disabled = at <= 0; $("card-following").disabled = at < 0 || at >= list.length - 1;
    paintCardActions();
  }
  function paintCardActions() {
    const { card, place } = shown;
    const close = h("button", { type: "button", onclick: () => $("card-dialog").close() }, say("Close", "Schließen"));
    const main = place === "commander" ? h("button", { type: "button", class: "primary", onclick: () => { $("card-dialog").close(); pickCommander(card); } }, state.partner ? say("Choose as second commander", "Als zweiten Commander wählen") : say("Choose as commander", "Als Commander wählen")) : place === "leader" ? null : stepper(card);
    swap($("card-actions"), ...[main, close].filter(Boolean));
  }
  function turnPage(step) {
    const at = shown.list.findIndex((item) => item.name === shown.card.name), next = shown.list[at + step];
    if (at >= 0 && next) { shown.card = next; shown.behind = false; paintCard(); }
  }

  // ----- saved decks
  async function loadSaved() {
    const box = $("saved");
    paintResume();
    if (!state.saved) box.replaceChildren(h("p", { class: "loading" }, h("span", { class: "spinner" }), say("Loading decks…", "Decks werden geladen…")));
    try {
      const answer = await api("");
      state.saved = answer.decks; state.mayDelete = answer.may_delete === true;
      paintSaved();
    } catch (error) { box.replaceChildren(h("p", { class: "empty" }, h("b", {}, say("The decks could not be loaded.", "Die Decks konnten nicht geladen werden.")), reason(error))); }
  }
  function paintSaved() {
    $("saved").replaceChildren(...(state.saved.length ? state.saved.map(savedTile) : [h("p", { class: "empty" }, h("b", {}, say("No deck saved yet.", "Noch kein Deck gespeichert.")), say("Decks you save here can be used by everyone at the table.", "Decks, die du hier speicherst, kann jeder am Tisch benutzen."))]));
  }
  function savedTile(deck) {
    const names = deck.commanders.map((name) => name.split(" // ")[0]).join(" + ");
    return h("article", { class: "saved-deck" },
      h("button", { type: "button", class: "saved-open", onclick: () => leaving(() => openSaved(deck.id)) }, art(deck.image, deck.name),
        h("span", { class: "saved-words" }, h("strong", {}, deck.name), names && names !== deck.name ? h("span", {}, names) : null,
          h("span", { class: "saved-line" }, deck.commanders.length ? identityDots(deck.identity) : null, h("span", { class: `pill ${deck.ok ? "good" : "warn"}` }, deck.ok ? say("Ready to play", "Spielbereit") : deck.count !== SIZE ? say(`Draft, ${deck.count} cards`, `Entwurf, ${deck.count} Karten`) : say(`${deck.problems} open`, `${deck.problems} offen`))))),
      h("div", { class: "saved-actions" },
        back && deck.ok ? h("button", { type: "button", class: "primary", onclick: () => use(deck.id) }, say("Play it", "Damit spielen")) : null,
        h("button", { type: "button", onclick: () => duplicate(deck) }, say("Copy", "Kopieren")),
        state.mayDelete ? h("button", { type: "button", class: "danger", onclick: () => ask(say(`Delete “${deck.name}”?`, `„${deck.name}“ löschen?`), say("This cannot be undone.", "Das lässt sich nicht rückgängig machen."), [[say("Delete", "Löschen"), "danger", () => remove(deck)]]) }, say("Delete", "Löschen")) : null));
  }
  function paintResume() {
    const kept = draft();
    $("start-resume").replaceChildren(kept ? h("button", { type: "button", class: "resume", onclick: () => openDraft(kept) }, h("strong", {}, say("Continue where you stopped", "Da weitermachen, wo du warst")), h("span", {}, `${kept.name || say("Deck without a name", "Deck ohne Namen")} · ${say("not saved", "nicht gespeichert")}`)) : "");
  }
  async function openDraft(kept) {
    try { take(await api("/check", { body: { text: kept.text, name: kept.name } }), { id: kept.id, updated: kept.updated, dirty: true }); state.name = kept.name || ""; go("build", "deck"); } catch (error) { toast(reason(error), true); if (document.body.dataset.view !== "start") location.replace("#start"); }
  }
  async function openSaved(id) {
    try { const deck = await api(`/${encodeURIComponent(id)}`); take(deck, { id: deck.id, updated: deck.updated }); remember(); go("build", "deck"); } catch (error) { toast(reason(error), true); }
  }
  // An unsaved deck is only replaced after a question.
  function leaving(then) {
    if (!state.dirty && !draft()) { then(); return; }
    ask(say("Unsaved deck", "Nicht gespeichertes Deck"), say(`“${draft()?.name || deckName()}” has changes that are not saved.`, `„${draft()?.name || deckName()}“ hat Änderungen, die nicht gespeichert sind.`), [
      [say("Discard it", "Verwerfen"), "danger", () => { reset(); remember(); then(); }],
    ]);
  }
  async function duplicate(deck) {
    try {
      const full = await api(`/${encodeURIComponent(deck.id)}`);
      await api("", { body: { name: `${full.name.slice(0, 70)} (${say("copy", "Kopie")})`, text: full.text } });
      toast(say("Copy saved.", "Kopie gespeichert."));
      loadSaved();
    } catch (error) { toast(reason(error), true); }
  }
  async function remove(deck) {
    try { await api(`/${encodeURIComponent(deck.id)}`, { method: "DELETE" }); if (state.id === deck.id) { state.id = null; state.updated = null; } toast(say("Deck deleted.", "Deck gelöscht.")); } catch (error) { toast(reason(error), true); }
    loadSaved();
  }
  async function save(copy = false) {
    if (state.saving) return false;
    state.saving = true; paintHead();
    const sent = text();
    const name = copy && state.id ? `${deckName().slice(0, 70)} (${say("copy", "Kopie")})` : deckName();
    try {
      const answer = await api("", { body: { name, text: sent, ...(state.id && !copy ? { id: state.id, updated: state.updated } : {}) } });
      Object.assign(state, { id: answer.id, updated: answer.updated, name: answer.name, dirty: text() !== sent });
      if (!state.dirty) { state.check = answer; state.checking = false; checkRun += 1; clearTimeout(checkTimer); }
      remember();
      toast(answer.ok ? say("Saved. Ready to play.", "Gespeichert. Spielbereit.") : say("Saved as a draft.", "Als Entwurf gespeichert."));
      return !state.dirty && answer.ok;
    } catch (error) {
      if (error.status === 409 || error.status === 404) ask(say("Not saved", "Nicht gespeichert"), reason(error), [[say("Save as a copy", "Als Kopie speichern"), "primary", () => save(true)]]);
      else toast(reason(error), true);
      return false;
    } finally { state.saving = false; paintDeck(); }
  }
  const use = (id) => { location.href = `${back}?deck=${encodeURIComponent(id)}`; };

  function ask(title, words, choices) {
    const box = $("ask-dialog");
    $("ask-title").textContent = title; $("ask-text").textContent = words;
    $("ask-foot").replaceChildren(h("button", { type: "button", onclick: () => box.close() }, say("Cancel", "Abbrechen")), ...choices.map(([label, kind, act]) => h("button", { type: "button", class: kind, onclick: () => { box.close(); act(); } }, label)));
    if (!box.open) box.showModal();
  }

  // ----- text in and out
  function openImport() {
    $("pd-menu").hidden = true;
    $("import-error").hidden = true;
    $("import-dialog").showModal();
    $("import-text").focus();
  }
  async function readImport() {
    const button = $("import-go"), problem = $("import-error"), list = $("import-text").value;
    problem.hidden = true;
    if (!list.trim()) { problem.textContent = say("The list is empty.", "Die Liste ist leer."); problem.hidden = false; return; }
    button.disabled = true;
    try {
      const check = await api("/check", { body: { text: list } });
      if (!check.cards.length && !check.unread.length) throw new Refused(say("No card was found in this text.", "In diesem Text steht keine Karte."), 0);
      take(check, { dirty: true });
      remember();
      $("import-dialog").close(); $("import-text").value = "";
      go("build", "deck");
    } catch (error) { problem.textContent = reason(error); problem.hidden = false; } finally { button.disabled = false; }
  }
  function openExport() {
    $("pd-menu").hidden = true;
    $("export-text").value = text();
    $("export-dialog").showModal();
  }
  async function copyExport() {
    const area = $("export-text");
    try { await navigator.clipboard.writeText(area.value); toast(say("Copied.", "Kopiert.")); $("export-dialog").close(); } catch (error) {
      // Without https (a guest on the home network) browsers offer only the old way.
      area.focus(); area.select();
      toast(document.execCommand("copy") ? say("Copied.", "Kopiert.") : say("Please copy the marked text yourself.", "Bitte den markierten Text selbst kopieren."));
    }
  }
  function download() {
    const link = h("a", { href: URL.createObjectURL(new Blob([$("export-text").value], { type: "text/plain;charset=utf-8" })), download: `${deckName().replace(/[^\p{L}\p{N} _-]/gu, "").trim() || "deck"}.txt` });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  // ----- wiring
  function options(id, entries) { $(id).replaceChildren(...entries.map(([value, english, deutsch]) => h("option", { value }, say(english, deutsch)))); }
  options("pool-mv", VALUES); options("pool-sort", SORTS); paintTypes(); paintColors();
  $("menu-language").textContent = say("Auf Deutsch umstellen", "Switch to English");
  $("menu-language").lang = say("de", "en");
  $("menu-language").addEventListener("click", () => { const problem = StudioLocale.selectLanguage(german ? "en" : "de"); if (problem) toast(problem, true); });
  $("pool-q").addEventListener("input", pool.soon);
  $("commander-q").addEventListener("input", commanders.soon);
  for (const id of ["pool-q", "commander-q"]) $(id).addEventListener("keydown", (event) => { if (event.key === "Enter" && touch.matches) event.target.blur(); });
  for (const id of ["pool-mv", "pool-sort"]) $(id).addEventListener("change", pool.reload);
  $("tab-pool").addEventListener("click", () => pane("pool"));
  $("tab-deck").addEventListener("click", () => pane("deck"));
  $("start-new").addEventListener("click", () => leaving(() => { reset(); go("commander"); }));
  $("start-import").addEventListener("click", () => leaving(openImport));
  $("menu-import").addEventListener("click", () => { $("pd-menu").hidden = true; leaving(openImport); });
  $("menu-all").addEventListener("click", () => go("start"));
  $("menu-export").addEventListener("click", openExport);
  $("menu-copy").addEventListener("click", () => { $("pd-menu").hidden = true; save(true); });
  $("deck-export").addEventListener("click", openExport);
  $("deck-basics").addEventListener("click", addBasics);
  $("pd-save").addEventListener("click", () => save());
  $("pd-use").addEventListener("click", async () => { if ((!state.dirty && state.id && state.check?.ok) || await save()) use(state.id); });
  $("pd-name").addEventListener("input", (event) => { state.name = event.target.value; state.dirty = true; remember(); paintHead(); });
  $("pd-name").addEventListener("keydown", (event) => { if (event.key === "Enter") event.target.blur(); });
  $("pd-more").addEventListener("click", () => { const menu = $("pd-menu"); menu.hidden = !menu.hidden; $("pd-more").setAttribute("aria-expanded", String(!menu.hidden)); });
  document.addEventListener("pointerdown", (event) => { if (!$("pd-menu").hidden && !event.target.closest("#pd-menu,#pd-more")) { $("pd-menu").hidden = true; $("pd-more").setAttribute("aria-expanded", "false"); } });
  $("import-go").addEventListener("click", readImport);
  $("import-cancel").addEventListener("click", () => $("import-dialog").close());
  $("import-form").addEventListener("submit", (event) => event.preventDefault());
  $("import-file").addEventListener("change", async (event) => { const file = event.target.files[0]; if (file && file.size <= 200000) $("import-text").value = await file.text(); else if (file) toast(say("The file is too large for a decklist.", "Die Datei ist zu groß für eine Deckliste."), true); event.target.value = ""; });
  $("export-close").addEventListener("click", () => $("export-dialog").close());
  $("export-copy").addEventListener("click", copyExport);
  $("export-file").addEventListener("click", download);
  $("card-prev").addEventListener("click", () => turnPage(-1));
  $("card-following").addEventListener("click", () => turnPage(1));
  $("card-dialog").addEventListener("keydown", (event) => { if (event.key === "ArrowLeft") turnPage(-1); if (event.key === "ArrowRight") turnPage(1); });
  let startX = null;
  $("card-image").addEventListener("touchstart", (event) => { startX = event.touches[0].clientX; }, { passive: true });
  $("card-image").addEventListener("touchend", (event) => { if (startX === null) return; const moved = event.changedTouches[0].clientX - startX; startX = null; if (Math.abs(moved) > 50) turnPage(moved > 0 ? -1 : 1); }, { passive: true });
  for (const dialog of document.querySelectorAll("dialog")) dialog.addEventListener("click", (event) => { if (event.target === dialog && dialog.id !== "import-dialog") dialog.close(); });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") $("pd-menu").hidden = true;
    if ((event.ctrlKey || event.metaKey) && event.key === "s" && document.body.dataset.view === "build") { event.preventDefault(); save(); }
    if (event.key === "/" && document.body.dataset.view === "build" && !/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName) && !document.querySelector("dialog[open]")) { event.preventDefault(); $("pool-q").focus(); }
  });
  addEventListener("hashchange", show);

  const asked = new URLSearchParams(location.search).get("deck");
  if (asked && !location.hash) { document.body.dataset.view = "start"; paintHead(); loadSaved(); leaving(() => openSaved(asked)); } else show();
})();
