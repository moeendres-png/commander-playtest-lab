import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import test from "node:test";

const read = (name) => readFileSync(new URL(`../../src/commander_lab/studio/static/${name}`, import.meta.url), "utf8");

function makeNode(tag, props, ...children) {
  const el = {
    tag,
    props: props || {},
    children: children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false),
    listeners: {},
    attributes: {},
    hidden: false,
    disabled: false,
    value: "",
    textContent: "",
    className: (props && props.class) || "",
    isConnected: true,
    focus() {},
    append(...items) { this.children.push(...items.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false)); },
    replaceChildren(...items) { this.children = items.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false); },
    addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); },
    setAttribute(k, v) { this.attributes[k] = String(v); },
  };
  for (const [k, v] of Object.entries(props || {})) {
    if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (v !== null && v !== undefined && v !== false) el[k] = v;
  }
  return el;
}

function flatten(node) {
  if (node === null || node === undefined || node === false) return "";
  if (typeof node !== "object") return String(node);
  const own = node.textContent ? [node.textContent] : [];
  return [...own, ...(node.children || []).map(flatten)].join(" ");
}

function walk(node, out = []) {
  if (!node || typeof node !== "object") return out;
  out.push(node);
  for (const child of node.children || []) walk(child, out);
  return out;
}

test("index.html #pool-players options are English by default with German data-de-text", () => {
  const html = read("index.html");
  const select = html.slice(html.indexOf('<select id="pool-players">'), html.indexOf("</select>", html.indexOf('<select id="pool-players">')));
  assert.match(select, /data-de-text="4 Spieler \(4P\)">4 players \(4P\)</);
  assert.match(select, /data-de-text="6 Spieler \(6P · Anker\)">6 players \(6P · anchor\)</);
  assert.match(select, /data-de-text="8 Spieler \(8P · Fokus\)">8 players \(8P · focus\)</);
});

test("app.js cohortName formats Tam cohorts in EN and DE without raw keys", () => {
  const src = read("app.js");
  const namesChunk = src.slice(src.indexOf("const COHORT_NAMES ="), src.indexOf("const ROLE_NAMES ="));
  const prefixChunk = src.slice(src.indexOf("const COHORT_PREFIX ="), src.indexOf("function mana("));
  for (const de of [false, true]) {
    const fn = runInNewContext(namesChunk + "\n" + prefixChunk + "\ncohortName;", {
      buildCopy: (en, german) => (de ? german : en),
    });
    for (const key of ["tam:active_91", "tam:curated_b2_4", "tam:curated_unbracketed"]) {
      const label = fn(key);
      assert.notEqual(label, key, `raw key leaked for ${key}`);
      assert.doesNotMatch(label, /^tam:/, `raw tam: prefix leaked for ${key}`);
    }
    assert.notEqual(fn("tam:active_91"), fn("tam:curated_b2_4"));
  }
});

test("app.js maxCopies allows owned-but-reserved staples when includeUnowned is true", () => {
  const src = read("app.js");
  const chunk = src.slice(src.indexOf("const COPY_WORDS ="), src.indexOf("// ---------- pool"));
  const reservedStaple = { owned: 1, available: 0, in_collection: true, basic: false, text: "" };
  const unownedCard = { owned: 0, available: 0, in_collection: false, basic: false, text: "" };

  const withoutUnowned = runInNewContext(chunk + "\nmaxCopies;", {
    state: { includeUnowned: false },
    StudioWishlist: { isUnowned: (c) => c.owned === 0 },
  });
  assert.equal(withoutUnowned(reservedStaple), 0);
  assert.equal(withoutUnowned(unownedCard), 0);

  const withUnowned = runInNewContext(chunk + "\nmaxCopies;", {
    state: { includeUnowned: true },
    StudioWishlist: { isUnowned: (c) => c.owned === 0 },
  });
  assert.equal(withUnowned(reservedStaple), 1);
  assert.equal(withUnowned(unownedCard), 1);
});

test("app.js openCard renders full rating details and Tam 5 sub-mark meters while keeping Kartenverständnis Chulane-only", async () => {
  const src = read("app.js");
  const invStart = src.indexOf("function missingInventoryNote(");
  const invEnd = src.indexOf("function wishlistBadge(", invStart);
  const modalStart = src.indexOf("function closeModal(");
  const modalEnd = src.indexOf("function _strengthStatusText(", modalStart);
  const box = makeNode("div");
  const modal = makeNode("div");
  const card = {
    card_id: "scryfall:11111111-1111-4111-8111-111111111111",
    oracle_id: "11111111-1111-4111-8111-111111111111",
    name: "The Theorist, Jace Beleren",
    type_line: "Legendary Planeswalker — Jace",
    text: "+2: Draw.",
    mana_cost: "{2}{U}",
    labels: [],
    roles: ["card_draw"],
    basic: false,
    owned: 0,
    available: 0,
    in_collection: false,
    power: null,
    rating_status: "rated",
    rating_h: 90,
    rating_h6: 90,
    rating_d4: -5,
    rating_d8: 5,
    rating_tier: "S",
    rating_role: "planeswalker",
    rating_second_role: "kartenvorteil",
    rating_parts: [4, 3.5, 4, 4, 3],
    rating_role_rank: 1,
    rating_role_total: 319,
    rating_reason: "Top planeswalker payoff for Tam.",
  };
  const state = {
    commanderIds: [],
    small: 30,
    cohort: "tam:active_91",
    ratingPlayers: 6,
    confirmedRatingPlayers: 6,
    byId: new Map([[card.card_id, card]]),
    ratingPartLabels: {
      planeswalker: [
        { en: "Turn-1 impact", de: "Wirkung sofort" },
        { en: "Self-protection", de: "Hält sich am Leben" },
        { en: "Ongoing value", de: "Nutzen je Runde" },
        { en: "Proliferate gain", de: "Gewinn durch Vermehren" },
        { en: "Cost", de: "Kosten" },
      ],
    },
  };
  const nop = () => null;
  const open = runInNewContext(
    src.slice(invStart, invEnd) + "\n" + src.slice(modalStart, modalEnd) + "\nopenCard;",
    {
      h: makeNode,
      $: (id) => (id === "modal-box" ? box : modal),
      COMMANDER: "Tam, the Possibility",
      StudioCommander: { query: "commander=Tam%2C%20the%20Possibility" },
      state,
      qty: () => 0,
      maxCopies: () => 1,
      visibleCohortEntries: () => [],
      mana: nop,
      allocationDetail: nop,
      buildSimStatus: () => "OK",
      unownedReasonsText: nop,
      tierMark: nop,
      roleName: (r) => r,
      renderSwapBox: nop,
      renderDuelBox: nop,
      renderCardTrendBox: nop,
      showStrengthBreakdown: nop,
      StudioKartenverstaendnis: { fill: nop, fillV4: nop },
      ratingForCard: (c) => state.byId.get(c.card_id),
      ratingSummaryText: () => "Card rating (model judgement) 90 (6P), #1/319",
      buildCopy: (en) => en,
      buildNum: (v) => String(v),
      buildNumSig: (v) => String(v),
      buildError: String,
      StudioUI: { num: (v) => String(v), comboNote: { en: "", de: "" } },
      api: async () => ({ observations: [] }),
    }
  );
  await open(card);
  const fullText = flatten(box);
  const meters = walk(box).filter((n) => n.tag === "meter");
  assert.match(fullText, /S · Card rating \(model judgement\) 90/);
  assert.match(fullText, /Top planeswalker payoff for Tam\./);
  assert.match(fullText, /Planeswalker/);
  assert.match(fullText, /Card advantage/);
  assert.equal(meters.length, 5);
  assert.match(fullText, /Turn-1 impact/);
  assert.match(fullText, /3\.5\/4|3,5\/4/);
});

test("app.js Chulane token tooltip is localized in EN and DE and land-advisor/engine-check forward include_unowned", () => {
  const src = read("app.js");
  // Token tooltip uses buildCopy with both EN and DE
  assert.match(src, /buildCopy\([\s\S]{0,120}Show only token types produced by at least one creature in the deck[\s\S]{0,200}Chulane/);
  // land-advisor and engine-check forward include_unowned / owned_only from state.includeUnowned
  const landBlock = src.slice(src.indexOf("function loadLandAdvisor("), src.indexOf("function renderLandAdvisor("));
  assert.match(landBlock, /include_unowned:\s*Boolean\(state\.includeUnowned\)/);
  assert.match(landBlock, /owned_only:\s*!state\.includeUnowned/);
  const engBlock = src.slice(src.indexOf("async function runEngineCheck("), src.indexOf("function renderEngineCheck("));
  assert.match(engBlock, /include_unowned:\s*Boolean\(state\.includeUnowned\)/);
  assert.match(engBlock, /owned_only:\s*!state\.includeUnowned/);
});

test("decks.js dynamically loads /api/cohorts?commander=... and opens unowned-commander deck copies in BUILD", async () => {
  const src = read("decks.js");
  const elements = {};
  for (const id of [
    "commander-select", "data-state", "db-q", "db-origin", "db-cohort", "db-label",
    "db-must-in", "db-must-out", "db-unowned", "db-apply", "db-reset", "db-summary",
    "db-decks", "db-cooccurrence", "modal", "modal-box", "toast",
  ]) {
    elements[id] = makeNode("div", { id });
  }
  elements["db-origin"].value = "source";
  elements["db-cohort"].value = "all";
  let navigated = "";
  const apiCalls = [];
  const sandbox = {
    document: {
      getElementById: (id) => elements[id] || makeNode("div", { id }),
      addEventListener() {},
    },
    location: { search: "", get href() { return navigated; }, set href(v) { navigated = v; } },
    sessionStorage: { setItem() {}, getItem: () => null },
    StudioLocale: { language: "en" },
    StudioCommander: { current: "Tam, the Possibility", fill: async () => {} },
    StudioUI: {
      h: makeNode,
      kids: (...x) => x.filter(Boolean),
      loading: (m) => makeNode("p", {}, m),
      dataState: async () => {},
      num: (v) => String(v),
      englishError: String,
      germanError: String,
      toast() {},
      api: async (url, method, body) => {
        apiCalls.push({ url, method, body });
        if (url.startsWith("/api/cohorts?")) {
          return [
            { cohort: "all", decks: 472 },
            { cohort: "tam:active_91", decks: 91 },
            { cohort: "tam:curated_b2_4", decks: 381 },
            { cohort: "tam:curated_unbracketed", decks: 12 },
          ];
        }
        if (url === "/api/deck-browser/copy") {
          return {
            deck_id: "tam-copy",
            name: "Copy: Tam",
            branch: "main",
            revision_id: "tam-copy@1234",
            commanders: ["Tam, the Possibility"],
            commander_in_collection: false,
            source_total_cards: 100,
            copied_total_cards: 100,
            owned_cards: 30,
            unowned_cards: 70,
            unresolved_cards: [],
          };
        }
        if (url.startsWith("/api/deck-browser/source")) {
          return { id: "source:tam-1", origin: "source", name: "Tam Deck", platform: "moxfield", url: "", cards: [] };
        }
        return { total_decks: 0, decks: [], cooccurrence: [], origin_counts: { source: 0, saved: 0 } };
      },
    },
    URLSearchParams,
  };
  runInNewContext(src.replace(/^start\(\);$/m, ""), sandbox);
  await sandbox.start();

  // Dynamic cohorts fetched for Tam
  assert.ok(apiCalls.some((c) => c.url === "/api/cohorts?commander=Tam%2C%20the%20Possibility"));
  const optionValues = elements["db-cohort"].children.map((opt) => opt.value);
  assert.deepEqual(optionValues, ["all", "tam:active_91", "tam:curated_b2_4", "tam:curated_unbracketed"]);
  // Labels must not leak raw tam: keys
  for (const opt of elements["db-cohort"].children) {
    assert.doesNotMatch(flatten(opt), /^tam:/);
  }

  // Opening a copied deck in BUILD works even when !commander_in_collection
  await sandbox.openDeckDetail({ id: "source:tam-1", name: "Tam Deck" });
  const copyBtn = walk(elements["modal-box"]).find((n) => n.id === "deck-detail-copy-builder");
  assert.ok(copyBtn);
  await copyBtn.listeners.click[0]();
  assert.equal(navigated, "index.html?commander=Tam%2C%20the%20Possibility&deck=tam-copy&branch=main");
});

test("corpusaudit.js is parameterized by commander and never returns Chulane data for Tam", async () => {
  const src = read("corpusaudit.js");
  const calledUrls = [];
  const makeSlot = () => ({
    nodes: null,
    replaceChildren(...n) { this.nodes = n; },
    text() { return this.nodes === null ? null : flatten({ children: this.nodes }); },
  });
  const ctx = {
    StudioLocale: { language: "en" },
    StudioUI: { num: (v) => String(v) },
  };
  runInNewContext(src, ctx);
  const slotTam = makeSlot();
  await ctx.mountCorpusAudit(slotTam, {
    h: makeNode,
    cohortName: (k) => (k === "tam:active_91" ? "Tam active reference (91)" : k),
    commander: "Tam, the Possibility",
    api: async (url) => {
      calledUrls.push(url);
      return {
        schema: "studio-corpus-audit-1",
        status: { befund: 1, unbekannt: 0, ohne_befund: 2, of: 3 },
        binding: { commander: "Tam, the Possibility", bound_decks: 3, other_commander_decks: 10, unbound_decks: 0, of: 13 },
        by_reason: {
          card_count_not_100: { count: 1, of: 3, not_measurable: 0 },
          commander_missing: { count: 0, of: 3, not_measurable: 0 },
          card_not_legal: { count: 0, of: 3, not_measurable: 0 },
          outside_identity: { count: 0, of: 3, not_measurable: 0 },
        },
        by_cohort_dimension: {
          tam: {
            active_91: { decks: 2, befund: 1, unbekannt: 0, ohne_befund: 1 },
            curated_b2_4: { decks: 1, befund: 0, unbekannt: 0, ohne_befund: 1 },
          },
        },
        card_facts_snapshot_date: "2026-12-20",
        card_facts_age_days: 10,
      };
    },
  });
  assert.deepEqual(calledUrls, ["/api/corpus-audit?commander=Tam%2C%20the%20Possibility"]);
  const tamText = slotTam.text();
  assert.match(tamText, /Of 3 counted source decks bound to Tam/);
  assert.match(tamText, /Tam missing from the commander section/);
  assert.match(tamText, /Tam active reference \(91\)/);
  assert.doesNotMatch(tamText, /Chulane/);
});

test("bewertungen.js persists studio-commander, updates guide note for Tam, and links unowned cards", async () => {
  const src = read("bewertungen.js");
  const html = read("bewertungen.html");
  assert.match(html, /id="how-guide"/);

  const storageWrites = [];
  const elements = {};
  for (const id of ["decks", "usage", "seats", "owner", "kind", "role", "find", "reset", "count", "how-guide", "coverage", "loading", "tiers", "detail"]) {
    elements[id] = makeNode("div", { id });
  }
  const tamCard = {
    oracle_id: "11111111-1111-4111-8111-111111111111",
    name: "The Theorist, Jace Beleren",
    type_line: "Legendary Planeswalker — Jace",
    mana_cost: "{2}{U}",
    status: "rated",
    tier: "S",
    h: 90,
    h6: 90,
    d4: -5,
    d8: 5,
    role: "planeswalker",
    second_role: "kartenvorteil",
    parts: [4, 4, 4, 4, 3],
    role_rank: 1,
    role_total: 319,
    confidence: "s",
    reason: "Best walker.",
    date: "2026-12-20",
    card_id: null,
    owned: false,
    free: 0,
    land: false,
    usage: {},
  };
  const sandbox = {
    document: {
      getElementById: (id) => elements[id],
      querySelectorAll: () => [],
    },
    location: { search: "?commander=Tam%2C%20the%20Possibility", hash: "" },
    localStorage: {
      setItem: (k, v) => storageWrites.push([k, v]),
      getItem: () => null,
    },
    StudioCommander: { current: "Tam, the Possibility" },
    StudioLocale: { language: "en", text: (en) => en },
    StudioUI: {
      h: makeNode,
      num: (v) => String(v),
      kids: (...x) => x.filter(Boolean),
      recall: () => "6",
      remember() {},
      request: async () => ({
        deck: "tam",
        commander: "Tam, the Possibility",
        players: 6,
        roles: { planeswalker: "Planeswalker", kartenvorteil: "Kartenvorteil" },
        roles_en: { planeswalker: "Planeswalker", kartenvorteil: "Card advantage" },
        by_task: true,
        part_labels: {
          planeswalker: [
            { en: "Turn-1 impact", de: "Wirkung sofort" },
            { en: "Self-protection", de: "Hält sich am Leben" },
            { en: "Ongoing value", de: "Nutzen je Runde" },
            { en: "Proliferate gain", de: "Gewinn durch Vermehren" },
            { en: "Cost", de: "Kosten" },
          ],
        },
        updated: "2026-12-20",
        counts: { rated: 1, sorted_out: 0, open: 0, owned: 0, owned_rated: 0 },
        cards: [tamCard],
      }),
    },
    URLSearchParams,
    encodeURIComponent,
  };
  runInNewContext(src, sandbox);
  await new Promise((r) => setTimeout(r, 10));

  // Guide note updated for Tam (35 points, 319 Planeswalkers, five sub-marks)
  assert.match(elements["how-guide"].textContent, /35/);
  assert.match(elements["how-guide"].textContent, /319/);

  // Clicking commander chip persists studio-commander in localStorage
  const chips = walk(elements["decks"]).filter((n) => n.tag === "a");
  const tamChip = chips.find((c) => flatten(c).includes("Tam"));
  assert.ok(tamChip && tamChip.listeners.click && tamChip.listeners.click.length > 0);
  tamChip.listeners.click[0]();
  assert.ok(storageWrites.some(([k, v]) => k === "studio-commander" && v === "Tam, the Possibility"));

  // Clicking the unowned tile opens detail with "Add to deck →" link using scryfall:<oracle_id>
  const tileBtn = walk(elements["tiers"]).find((n) => n.props && n.props.class === "tile");
  assert.ok(tileBtn);
  tileBtn.listeners.click[0]();
  const detailLinks = walk(elements["detail"]).filter((n) => n.tag === "a");
  const addLink = detailLinks.find((a) => flatten(a).includes("Add to deck"));
  assert.ok(addLink, "expected Add to deck link for unowned Tam card");
  assert.match(addLink.href, /index\.html\?commander=Tam%2C%20the%20Possibility&unowned=1&open=scryfall%3A11111111-1111-4111-8111-111111111111/);
  // English role labels shown in English mode
  assert.match(flatten(elements["detail"]), /Card advantage/);
  assert.doesNotMatch(flatten(elements["detail"]), /Kartenvorteil/);
});

test("wishlist.js formatEur returns English 'unknown' in EN mode and 'unbekannt' in DE mode", () => {
  const src = read("wishlist.js");
  const enW = runInNewContext(src + "\nStudioWishlist;", {
    StudioUI: { workspaceText: (en) => en },
  });
  const deW = runInNewContext(src + "\nStudioWishlist;", {
    StudioUI: { workspaceText: (_en, de) => de },
  });
  assert.equal(enW.formatEur(null), "unknown");
  assert.equal(deW.formatEur(null), "unbekannt");
});

test("app.js paste modal forwards include_unowned and accepts unowned scryfall:<oid> cards when includeUnowned is true", async () => {
  const src = read("app.js");
  const part = (from, to) => src.slice(src.indexOf(from), src.indexOf(to, src.indexOf(from)));
  const code = [
    part("const deckTotal =", "function maxCopies("),
    part("function useCards(", "let discardingStaleDraft"),
    part("function openInputModal(", "function editDeckLabels("),
    part("function importIssueReason(", "// The universe source"),
    "openImportDecklistModal();",
  ].join("\n");
  const modal = {}, box = makeNode("div", {});
  const state = {
    deckId: "d", branch: "main", baseRevision: "r", changeSeq: 0, includeUnowned: true,
    commanderIds: ["scryfall:tam"], list: new Map(), byId: new Map(),
  };
  let postedBody = null;
  runInNewContext(code, {
    h: makeNode, state, Map, Set, COMMANDER: "Tam, the Possibility", kids: (...n) => n.filter(Boolean),
    loadSeq: 1, loadFailed: false, branchLoading: 0, committing: false, discardingStaleDraft: false,
    buildCopy: (en) => en, StudioUI: { num: String },
    $: (id) => (id === "modal" ? modal : box), closeModal: () => { modal.hidden = true; },
    changed: () => ++state.changeSeq, toast: () => {}, fail: (e) => { throw e; },
    api: async (_url, _method, body) => {
      postedBody = body;
      return {
        detected_format: "plain",
        matched: [{ card_id: "scryfall:33333333-3333-4333-8333-333333333333", name: "Rhystic Study", quantity: 1, available: 0, in_collection: false }],
        in_collection: [],
        not_in_collection: [], outside_color_identity: [], ambiguous: [], unrecognized_lines: [], ignored_annotations: [],
        summary: { in_collection_cards: 0, matched_cards: 1, unowned_matched_cards: 1, not_in_collection_cards: 0, outside_color_identity_cards: 0, unrecognized_lines: 0, sideboard_lines_skipped: 0 },
      };
    },
  });
  const [, , input, preview, actions] = box.children;
  input.value = "1 Rhystic Study";
  await actions.children[0].props.onclick();
  assert.equal(postedBody.include_unowned, true);
  const previewText = JSON.stringify(preview);
  assert.ok(previewText.includes("not in collection (purchase candidate)"), `expected honest unowned label, got: ${previewText}`);
  assert.ok(!previewText.includes("0 confirmed available"), `must not mislabel unowned as 0 confirmed available: ${previewText}`);
  const applyBtn = preview.children.find((n) => n.props && n.props.class === "actions")?.children[0];
  assert.ok(applyBtn, "expected apply button for unowned paste match");
  applyBtn.props.onclick();
  const oid = "scryfall:33333333-3333-4333-8333-333333333333";
  assert.equal(state.list.get(oid), 1);
  const stub = state.byId.get(oid);
  assert.equal(stub.decks_known, false);
  assert.equal(stub.group, "Other");
  assert.equal(stub.power, null);
  assert.equal(stub.toughness, null);
  assert.equal(stub.note, "");
  assert.equal(stub.mana_value, null);
  assert.equal(stub.favorite, false);
  assert.equal(stub.excluded, false);
  assert.equal(state.changeSeq, 1);
});

test("bewertungen.js includes open_name and app.js applyOpenCardUrlParam toasts when ?open= card is outside the loaded pool", () => {
  const bew = read("bewertungen.js");
  assert.match(bew, /open_name=\$\{encodeURIComponent\(card\.name\)\}/);
  const app = read("app.js");
  const start = app.indexOf("function applyOpenCardUrlParam()");
  const end = app.indexOf("function startupFailure(", start);
  const snippet = app.slice(start, end) + "\napplyOpenCardUrlParam();";
  const toasts = [];
  const replaced = [];
  let opened = null;
  runInNewContext(snippet, {
    location: {
      pathname: "/index.html",
      search: "?commander=Tam%2C%20the%20Possibility&unowned=1&open=scryfall%3A99999999-9999-4999-8999-999999999999&open_name=Niche%20Relic",
    },
    URLSearchParams,
    history: { replaceState: (_s, _t, url) => replaced.push(url) },
    state: { byId: new Map(), includeUnowned: true },
    findCardByNameOrId: () => null,
    openCard: (c) => { opened = c; },
    buildCopy: (en) => en,
    toast: (msg) => toasts.push(msg),
  });
  assert.equal(opened, null);
  assert.equal(toasts.length, 1);
  assert.match(toasts[0], /Niche Relic is not in the current card pool/);
  assert.match(toasts[0], /Import text list/);
  assert.deepEqual(replaced, ["/index.html?commander=Tam%2C+the+Possibility"]);
});
