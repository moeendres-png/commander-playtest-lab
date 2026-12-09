"use strict";
// Commander Studio deck builder. All text from data is set as text, never as HTML.

const COMMANDER = StudioCommander.current;
const GROUPS = ["Creature", "Planeswalker", "Battle", "Artifact", "Enchantment", "Instant", "Sorcery", "Land", "Other"];
const GROUP_NAMES = { Creature: "Creatures", Planeswalker: "Planeswalker", Battle: "Battles", Artifact: "Artifacts", Enchantment: "Enchantments", Instant: "Instants", Sorcery: "Sorceries", Land: "Lands", Other: "Other" };
const COHORT_NAMES = {
  all: "All source decks",
  tuned: "B4+5 (Tuned)",
  community: "Community",
  turnier_cedh: "Tournament cEDH",
  community_cedh: "Community cEDH",
  unklassifiziert: "Unclassified",
  c087_945: "C087 baseline (945)",
  new_2026_11_10: "New 2026-11-10",
  koma_in_99: "With Koma in the 99",
  no_koma_in_99: "Without Koma in the 99",
  koma_31: "Koma-C084 (31)",
};
const ROLE_NAMES = {
  ramp: "Ramp", mana_rock: "Mana rock", mana_dork: "Mana creature", land_ramp: "Land ramp",
  card_draw: "Card draw", card_advantage: "Card advantage", cantrip: "Cantrip",
  card_selection: "Card selection", tutor: "Tutor", removal: "Removal",
  board_wipe: "Mass removal", counterspell: "Counterspell", bounce: "Bounce", flicker: "Blink",
  recursion: "Recursion", protection: "Protection", graveyard_hate: "Graveyard hate",
  lifegain: "Life gain", evasion: "Evasion", hate: "Disruption",
  tax: "Tax / stax", combat_trick: "Combat trick", counters: "+1/+1-Marken",
  token_production: "Tokens", utility_land: "Utility land", mana_sink: "Mana sink",
  mill: "Mill", tapper: "Tap", untapper: "Untap", sacrifice_outlet: "Sacrifice outlet",
  anthem: "Anthem", landfall: "Landfall", copy: "Copy",
  cost_reduction: "Cost reduction",
};
const roleName = (key) => ROLE_NAMES[key] || key;
const ISSUE_NAMES = { deck_size: "Deck size", commander_count: "Commander", commander_type: "Commander type", color_identity: "Color identity", singleton: "Duplicate", legality_unknown: "Legality unknown", not_legal: "Not legal", not_owned: "Not in collection", not_available: "Unavailable" };

const state = {
  pool: [], byId: new Map(), cohorts: {}, small: 30, commanderIds: [],
  universe: "", universeInfo: null, countedUniverse: null, gcBand: "", gcBandData: null,
  decks: [], deckId: null, branch: "main", baseRevision: null,
  list: new Map(), dirty: false, draftUpdatedAt: "", draftConflict: false, baseStale: false, needsDraftPut: false, issues: [], shape: null, deckRoles: {}, combos: null, roles: [], shapes: [],
  simulations: [], diffBaseRev: null, diffData: null, deckFacts: null, castability: null, activeBatch: null, batchPollTimer: null, batchTableSize: 4,
  activePaired: null, pairedPollTimer: null, pairedHistory: [], pairedPreset: null, readinessAudit: null,
  view: "grid", tab: "list", shown: 120, sortKey: "freq", sortDir: -1, cohort: "all",
  subset: null, subsetNames: [], subsetWanted: null, strength: null, showTier: true, modalCardId: null, changeSeq: 0, savedSeq: 0, layers: null, diffDefault: null,
  includeUnowned: false, unownedSelection: null, superfriendsFilter: "", autoDeck: null,
  cardTrend: null, cardTrendDays: 180, cardTrendBracket: "", cardTrendSource: "edhrec", cardTrendReq: null,
  playNotes: [], replaceCardHint: null,
  colors: new Set(), columns: new Set(["img", "name", "mana_cost", "type_line", "available", "freq", "edhrec"]),
};

const $ = (id) => document.getElementById(id);
// replaceChildren shows a null argument as the text "null": StudioUI.kids drops empty children.
const kids = StudioUI.kids;
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "dataset") Object.assign(el.dataset, value);
    else if (key in el && key !== "list") el[key] = value;
    else el.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return el;
}
// One row of "Aufgezeichnete Einzelpartien" (SIMULATE).
function recordedGameRow(g) {
  const hdr = g.header || {};
  const res = g.result || {};
  let end = "abgebrochen";
  if (g.running) {
    end = "läuft";
  } else if (res.status === "finished") {
    end = `Sieger Sitz ${((res.winner_seats || []).map((s) => s + 1)).join(", ") || "keiner"}`;
  } else if (res.failure_class || (res.failure_message && res.failure_message !== "abgebrochen")) {
    const label = StudioUI.mapFailureReason ? StudioUI.mapFailureReason(res.failure_class || res.failure_message) : "Fehler";
    end = `fehlgeschlagen (${label})`;
  }
  const jarShort = hdr.bridge_jar_sha256 ? String(hdr.bridge_jar_sha256).slice(0, 12) : "–";
  const jarTitle = [hdr.bridge_jar_sha256 ? `SHA-256: ${hdr.bridge_jar_sha256}` : null, hdr.bridge_qualification_state ? `Stand: ${hdr.bridge_qualification_state}` : null].filter(Boolean).join(" · ");
  // The cohort comes from the server (game log header); a game a human played, or one whose
  // origin is unknown, carries its mark and is never listed as a simulation (#1662).
  const cohortMark = StudioCohort.mark(g);
  return h("tr", {},
    h("td", {}, h("code", {}, g.game_id), cohortMark && " ", cohortMark && h("span", { class: cohortMark.cohort === StudioCohort.PLAYED ? "pill good" : "pill warn", title: cohortMark.title }, cohortMark.text)),
    h("td", { class: "num" }, hdr.seed == null ? "–" : StudioUI.num(hdr.seed, 0)),
    h("td", { class: "num" }, StudioUI.num(g.frames ?? 0, 0)),
    h("td", {}, h("code", { title: jarTitle }, jarShort)),
    h("td", {}, end),
    h("td", {}, h("a", { href: `partie.html?partie=${encodeURIComponent(g.game_id)}` }, "Ansehen →")));
}
const api = StudioUI.request;
const toast = (text) => StudioUI.toast(text);
const fail = (error, asText = false) => {
  const msg = state.tab === "sim" ? StudioUI.germanError(error) : StudioUI.englishError(error);
  if (asText) return msg;
  StudioUI.fail(msg);
  return msg;
};
// Cohort keys of the corpus ("bracket:3", "source:edhrec", "variant:cedh") in plain words.
const COHORT_PREFIX = { bracket: "Bracket", source: "Source", variant: "Variant", commander: "Commander", theme: "Theme", tag: "Label" };
const COHORT_VALUES = { cedh: "cEDH", core: "Core", upgraded: "Upgraded", optimized: "Optimized", exhibition: "Exhibition", edhrec: "EDHREC", archidekt: "Archidekt", moxfield: "Moxfield", topdeck: "TopDeck" };
const cohortName = (key) => {
  if (COHORT_NAMES[key]) return COHORT_NAMES[key];
  const at = String(key).indexOf(":");
  if (at < 0 || !COHORT_PREFIX[key.slice(0, at)]) return key;
  const value = key.slice(at + 1);
  return `${COHORT_PREFIX[key.slice(0, at)]} ${COHORT_VALUES[value] || value.charAt(0).toUpperCase() + value.slice(1)}`;
};
function mana(cost) {
  const span = h("span", {});
  for (const match of String(cost || "").matchAll(/\{([^}]+)\}|(\/\/)/g)) {
    if (match[2]) { span.append(" // "); continue; }
    const symbol = match[1];
    const color = ["W", "U", "B", "R", "G"].find((letter) => symbol.split("/").includes(letter));
    span.append(h("span", { class: "ms" + (color ? " ms-" + color : "") }, symbol));
  }
  return span;
}
function freq(card, cohort = state.cohort) {
  const total = state.cohorts[cohort] || 0;
  if (card.decks_known === false) return { hits: null, total, share: null };
  const hits = (card.decks && card.decks[cohort]) || 0;
  return { hits, total, share: total ? hits / total : null };
}
function freqText(card, cohort = state.cohort) {
  const f = freq(card, cohort);
  if (f.hits === null) return "unknown";
  return f.total ? `${StudioUI.num(f.hits, 0)}/${StudioUI.num(f.total, 0)} · ${StudioUI.num(100 * f.share, 0)} %` : "unknown";
}
function isRedundantCohort(key) {
  if (key === "all") return false;
  const allSize = state.cohorts.all || 0;
  if (!allSize) return false;
  if (String(key).startsWith("commander:") && state.cohorts[key] === allSize) return true;
  if (key === "community" && state.cohorts.community === allSize) return true;
  return false;
}
function visibleCohortEntries() {
  return Object.entries(state.cohorts).filter(([key]) => !isRedundantCohort(key));
}
// The active counted scope (universe profile or Game-Changer-Band), decided in one place
// (gcband.js); null means the legacy cohort figures of state.cohort.
const activeScope = () => StudioGcBand.activeScope(state);
// With a universe profile or a Game-Changer-Band chosen, the pool shows that scope's counted
// spread (same snapshot as the tier list) instead of the legacy cohort figures. A card the
// scope does not name is "unbekannt" (hits null), never 0.
function displayFreq(card) {
  if (state.subset) {
    // Only the decks that contain every chosen card: the denominator is the subset. A chosen
    // card is in all of them by definition (Filterkarte, no count); no deck listing a card
    // means unknown, never 0.
    const item = state.subset.map.get(card.card_id);
    if (item) return { hits: item.filter_card ? null : item.hits, total: item.denominator, share: item.share, filter: Boolean(item.filter_card) };
  }
  // A card the universe's card filter requires is in every deck of the subset by
  // definition: it has no count to show, only the label "Filterkarte".
  const scoped = StudioGcBand.scopedFreq(card, activeScope(), state.universeInfo ? state.universeInfo.denominator : 0);
  if (scoped) return scoped;
  // No local deck lists and no chosen universe: the counted deck-list universe the server picked
  // automatically (the same choice as the tier list). A card without a row is a counted zero.
  if (state.countedUniverse && card.counted && !(state.cohorts[state.cohort] || 0)) {
    return { hits: card.counted.hits, total: card.counted.denominator, share: card.counted.share, filter: false };
  }
  return freq(card);
}
const countedName = () => state.countedUniverse ? `Usage (counted): ${state.countedUniverse.short_label}` : "";
function displayFreqText(card) {
  const f = displayFreq(card);
  if (f.filter) return "Filter card";
  if (f.hits === null) return "unknown";
  return f.total ? `${StudioUI.num(f.hits, 0)}/${StudioUI.num(f.total, 0)} · ${StudioUI.num(100 * f.share, 0)} %` : "unknown";
}

const qty = (id) => state.list.get(id) || 0;
const deckTotal = () => state.commanderIds.length + [...state.list.values()].reduce((a, b) => a + b, 0);
function maxCopies(card) {
  if (state.includeUnowned && typeof StudioWishlist !== "undefined" && StudioWishlist.isUnowned(card)) {
    if (card.basic || /A deck can have any number of cards named/.test(card.text)) return 99;
    return 1;
  }
  if (card.basic || /A deck can have any number of cards named/.test(card.text)) return Math.max(card.available, 0);
  return Math.min(1, Math.max(card.available, 0));
}

// ---------- pool ----------
const sortValue = (card, key) => {
  if (key === "freq") return displayFreq(card).hits;
  if (key === "edhrec") return card.edhrec && card.edhrec.pct !== null && card.edhrec.pct !== undefined ? card.edhrec.pct : null;
  if (key === "edhrec_rank") return card.edhrec_rank === null || card.edhrec_rank === undefined ? null : card.edhrec_rank;
  if (key === "playgroup") return card.playgroup && card.playgroup.live_inclusion_pct !== null ? card.playgroup.live_inclusion_pct : null;
  if (key === "synergy") return card.signals && card.signals.synergy ? card.signals.synergy.value : null;
  if (key === "strength") { const item = state.strength && state.strength.map.get(card.card_id); return item && item.tier !== "U" && item.tier !== "N" ? item.index : null; }
  if (key === "trend") return cardTrendSortValue(state.cardTrend, card.card_id);
  const value = card[key];
  return value === undefined ? null : value;
};
function filtered() {
  const query = $("q").value.trim();
  const parsed = StudioSearch.parseQuery(query);
  state.searchErrors = parsed.errors || [];
  if (state.searchErrors.length) return [];
  const type = $("type-filter").value;
  const role = $("role-filter").value;
  const label = $("label-filter").value;
  const min = $("mv-min").value === "" ? null : Number($("mv-min").value);
  const max = $("mv-max").value === "" ? null : Number($("mv-max").value);
  const free = $("f-free").checked, notIn = $("f-notin").checked, fav = $("f-fav").checked, showExcluded = $("f-excl").checked;
  const simReady = $("f-sim") && $("f-sim").checked;
  const rows = state.pool.filter((card) => {
    if (state.commanderIds.includes(card.card_id)) return false;
    if (free && card.available < 1) return false;
    if (notIn && qty(card.card_id)) return false;
    if (fav && !card.favorite) return false;
    if (!showExcluded && card.excluded) return false;
    if (simReady && card.sim_status !== "OK") return false;
    if (state.superfriendsFilter && typeof StudioWishlist !== "undefined" && !StudioWishlist.matchesSuperfriendsFilter(card, state.superfriendsFilter)) return false;
    if (type && card.group !== type) return false;
    if (label === "-" ? card.labels.length > 0 : label && !card.labels.some((item) => item.toLowerCase() === label.toLowerCase())) return false;
    if (role === "-" ? card.roles.length > 0 : role && !card.roles.includes(role)) return false;
    if (min !== null && !(card.mana_value >= min)) return false;
    if (max !== null && !(card.mana_value <= max)) return false;
    if (state.colors.size) {
      const colorless = card.colors === "";
      if (!(colorless ? state.colors.has("C") : [...card.colors].some((letter) => state.colors.has(letter)))) return false;
    }
    return !query || StudioSearch.rank(card, parsed) !== null;
  });
  // A search with freetext terms ranks by how well the name fits; pure field filters or empty search use the chosen sort.
  if (query && parsed.textQuery) return StudioSearch.sortByRank(rows, parsed);
  const key = state.sortKey, dir = state.sortDir;
  const keyed = rows.map((card) => [sortValue(card, key), card]);
  keyed.sort((a, b) => {
    const x = a[0], y = b[0]; // unknown values sort last in both directions
    if (x === null && y === null) return a[1].name.localeCompare(b[1].name);
    if (x === null) return 1;
    if (y === null) return -1;
    if (x === y) return a[1].name.localeCompare(b[1].name);
    return (x > y ? 1 : -1) * dir;
  });
  return keyed.map((item) => item[1]);
}
function cardImageUrl(card, face = "front") {
  if (face === "back") return card.image_url_back || `/img/${encodeURIComponent(card.card_id)}?face=back`;
  return card.image_url_front || `/img/${encodeURIComponent(card.card_id)}?face=front`;
}
function image(card, cls, face = "front") {
  const img = h("img", { class: cls, loading: "lazy", referrerpolicy: "no-referrer", alt: card.name, src: cardImageUrl(card, face) });
  img.addEventListener("error", () => img.replaceWith(h("span", { class: "muted", title: "Image not loaded (offline)" }, card.name)), { once: true });
  return img;
}
// The colour identity of a card as letters (WUBRG order as stored), no letter for colourless.
function identityLetters(card) {
  return [...new Set([...(card.colors || "")])].filter((letter) => "WUBRG".includes(letter));
}
function identityLabel(card) {
  return "Color identity " + (identityLetters(card).join("") || "colorless");
}
// The tint of a card without a picture: its colour identity as two classes (CSS: .tile .fallback.ci-*);
// one colour, two colours (from first to last) or the neutral multicolour tint for three or more.
function identityClass(card) {
  const letters = identityLetters(card);
  if (!letters.length) return "ci-C ci-to-C";
  if (letters.length > 2) return "ci-M ci-to-M";
  return `ci-${letters[0]} ci-to-${letters[letters.length - 1]}`;
}
// The card picture, or its colour-identity tint with cost, type line and text when there is no image or it cannot be loaded.
function cardFace(card, onclick) {
  const fallback = () => h("div", { class: "fallback " + identityClass(card), title: "No image available · " + identityLabel(card), onclick }, mana(card.mana_cost), h("span", { class: "fallback-type" }, card.type_line), h("span", { class: "fallback-text" }, card.text));
  if (!card.has_image) return fallback();
  const picture = h("img", { class: "", loading: "lazy", referrerpolicy: "no-referrer", alt: card.name, src: cardImageUrl(card, "front") });
  picture.addEventListener("click", onclick);
  picture.addEventListener("error", () => picture.replaceWith(fallback()), { once: true });
  return picture;
}
function hoverPreview(el, card) {
  if (!card.has_image) return;
  el.addEventListener("mouseenter", (event) => {
    const box = $("preview");
    const img = box.firstChild;
    img.referrerPolicy = "no-referrer";
    img.onerror = () => { box.hidden = true; };
    img.src = cardImageUrl(card, "front");
    box.hidden = false;
    movePreview(event);
  });
  el.addEventListener("mousemove", movePreview);
  el.addEventListener("mouseleave", () => { $("preview").hidden = true; });
}
function movePreview(event) {
  const box = $("preview");
  const left = event.clientX + 290 > innerWidth ? event.clientX - 280 : event.clientX + 20;
  box.style.left = left + "px"; box.style.top = Math.min(event.clientY - 40, innerHeight - 380) + "px";
}
const UNOWNED_REASON_LABELS = {
  corpus: "Deck corpus",
  edhrec: "EDHREC",
  planeswalker: "Planeswalker",
  proliferate: "Proliferate",
  in_saved_deck: "In saved deck",
};
function unownedReasonsText(card) {
  if (!card || !Array.isArray(card.selected_by) || !card.selected_by.length) return "";
  return card.selected_by.map((key) => UNOWNED_REASON_LABELS[key] || key).join(", ");
}
function wishlistBadge(card) {
  if (typeof StudioWishlist === "undefined" || !StudioWishlist.isUnowned(card)) return null;
  const reasons = unownedReasonsText(card);
  return h(
    "span",
    {
      class: "pill warn",
      title: reasons ? `Purchase selection: ${reasons}` : "Not owned (purchase candidate)",
    },
    reasons ? `Purchase candidate (0 owned) · ${reasons}` : "Purchase candidate (0 owned)"
  );
}
function hudDeps() {
  return { h, state, qty, deckCards, deckTotal, maxCopies, add, remove, openCard, cardImageUrl, mana, hoverPreview, GROUPS, GROUP_NAMES, toast };
}
function tile(card) {
  const count = qty(card.card_id);
  const face = cardFace(card, () => openCard(card));
  const f = displayFreq(card);
  const subsetTitle = state.subset ? ` (${state.subset.info.label})` : "";
  const lowSample = Boolean(f.total && f.total < state.small);
  const unownedBadge = wishlistBadge(card);
  return h("div", {
    class: "tile" + (count ? " in" : "") + (card.available < 1 ? " none" : ""),
    draggable: "true",
    dataset: { cardId: card.card_id },
    ondragstart: (event) => {
      if (typeof StudioDeckHud !== "undefined") {
        StudioDeckHud.setDraggingSource("pool");
        if (event.dataTransfer) {
          event.dataTransfer.setData(StudioDeckHud.MIME, card.card_id);
          event.dataTransfer.effectAllowed = "move";
        }
      }
    },
    ondragend: () => {
      if (typeof StudioDeckHud !== "undefined") StudioDeckHud.setDraggingSource("");
    },
  },
    h("div", { class: "tile-media" },
      face,
      count ? h("span", { class: "qty-badge", title: `${count}× in deck` }, `${count}×`) : null,
      tierMark(card, " corner"),
      h("div", { class: "tile-overlay" },
        h("b", { class: "tile-name", title: card.name, onclick: () => openCard(card) }, card.favorite ? h("span", { class: "star", title: "Favorite" }, "★ ") : null, card.name),
        h("div", { class: "tile-row" },
          h("span", { class: "freq" + (lowSample ? " low" : ""), title: (activeScope() ? `${activeScope().label}: decks with this card` : state.countedUniverse ? `${countedName()}: decks with this card` : "Decks in this cohort with this card") + subsetTitle + (lowSample ? " · small sample" : "") },
            f.filter ? "Filter card" : f.hits === null ? "unknown" : f.total ? `${StudioUI.num(f.hits, 0)}/${StudioUI.num(f.total, 0)}` : "–",
            lowSample ? h("span", { class: "visually-hidden" }, " (small sample)") : null),
          h("span", { class: "tile-actions" },
            h("button", { class: "small", type: "button", title: "Remove from deck", "aria-label": `Remove ${card.name} from deck`, disabled: !count, onclick: () => remove(card) }, "−"),
            h("b", { class: "count", title: "Copies in deck" }, count ? count + "×" : "0×"),
            h("button", { class: "small", type: "button", title: "Add to deck", "aria-label": `Add ${card.name} to deck`, disabled: count >= maxCopies(card), onclick: () => add(card) }, "+"))))),
    unownedBadge
      ? h("div", { class: "own tile-own" }, unownedBadge)
      : h("div", { class: "own tile-own" }, "Owned ", h("b", {}, card.owned), " · available ", h("b", {}, card.available), card.reserved ? ` · reserved ${card.reserved}` : "", allocationTileNote(h, card)));
}
const COLUMNS = [
  ["img", "Image", null], ["name", "Card", "name"], ["mana_cost", "Cost", "mana_value"], ["mana_value", "Mana value", "mana_value"],
  ["type_line", "Type", "type_line"], ["text", "Text", null], ["pt", "P/T", null], ["available", "Available", "available"], ["owned", "Owned", "owned"],
  ["reserved", "Reserved", "reserved"], ["freq", "Source decks", "freq"], ["trend", "Trend (recent vs. older)", "trend"], ["edhrec", "EDHREC", "edhrec"], ["edhrec_rank", "EDHREC rank", "edhrec_rank"], ["synergy", "Synergy", "synergy"], ["strength", "Strength index", "strength"],
  ["playgroup", "Playgroup", "playgroup"],
  ["roles", "Roles", null], ["labels", "Archetype labels", null], ["produced_mana", "Produces mana", null], ["sim_status", "Simulator", "sim_status"], ["note", "Note", null],
];
// The current tier of a card as a small mark (tiles, deck list, card window). Shown only
// while "Stufe zeigen" is on and the index is loaded; U and N are named, never hidden as a low tier.
const TIER_WORDS = { U: "Insufficient data for a tier", N: "Not rated (commander or basic land)" };
function tierMark(card, extra = "") {
  if (!state.showTier || !state.strength) return null;
  const item = state.strength.map.get(card.card_id);
  if (!item) return null;
  const known = !TIER_WORDS[item.tier];
  return h("span", { class: `tier-mark t-${item.tier}${extra}`, title: known ? `Tier ${item.tier}, strength index ${StudioUI.num(item.index, 1)} (estimate from usage data, not a win rate)` : TIER_WORDS[item.tier] }, known ? item.tier : "–");
}
function tierBadge(tier, text) {
  return h("span", { class: `tier-badge t-${tier}`, title: `Tier ${tier}: estimate from usage data` }, h("span", { class: "letter" }, tier), text);
}
function cell(card, key) {
  if (key === "img") return h("td", {}, card.has_image ? image(card, "thumb") : null);
  if (key === "name") {
    const badge = wishlistBadge(card);
    const td = h("td", { class: "name", onclick: () => openCard(card) }, (card.favorite ? "★ " : "") + card.name, badge ? " " : null, badge);
    hoverPreview(td, card);
    return td;
  }
  if (key === "mana_cost") return h("td", {}, mana(card.mana_cost));
  if (key === "text") return h("td", { class: "text" }, card.text);
  if (key === "roles") return h("td", {}, card.roles.map(roleName).join(", "));
  if (key === "labels") return h("td", { class: "labels" }, card.labels.join(", "));
  if (key === "sim_status") return h("td", { title: card.sim_status || "" }, StudioUI.simStatusLabel(card.sim_status));
  if (key === "pt") return h("td", {}, card.power !== null ? `${card.power}/${card.toughness}` : "");
  if (key === "freq") { const f = displayFreq(card); return h("td", { class: "num" + (f.total && f.total < state.small ? " low" : "") }, displayFreqText(card)); }
  if (key === "trend") return cardTrendCell(h, state.cardTrend, card.card_id);
  if (key === "edhrec") {
    const e = card.edhrec;
    if (!e || e.pct === null || e.pct === undefined) return h("td", { class: "num muted" }, "unknown");
    const count = e.denominator ? `${StudioUI.num(e.numerator, 0)}/${StudioUI.num(e.denominator, 0)} · ` : "";
    return h("td", { class: "num" + (e.denominator !== null && e.denominator < state.small ? " low" : ""), title: (e.origin === "signal" ? "Stored signal (import-signals): " : "EDHREC page: ") + e.page + (e.denominator ? "" : ". Denominator unknown") }, `${count}${StudioUI.num(e.pct, 0)} %`);
  }
  if (key === "synergy") {
    const v = sortValue(card, "synergy");
    return h("td", { class: "num" + (v === null ? " muted" : ""), title: "This commander’s EDHREC synergy (stored signal)" }, v === null ? "unknown" : `${v > 0 ? "+" : ""}${StudioUI.num(100 * v, 0)} %`);
  }
  if (key === "strength") {
    if (!state.strength) return h("td", { class: "num muted", title: "Sort by “Strength index” or load it with the button below the pool" }, "–");
    const item = state.strength.map.get(card.card_id);
    if (!item || item.tier === "N") return h("td", { class: "num muted" }, "Not rated");
    if (item.tier === "U") return h("td", { class: "num muted" }, "Insufficient data");
    return h("td", { class: "num", title: "Estimate from usage data, not a win rate" }, tierBadge(item.tier, StudioUI.num(item.index, 1)));
  }
  if (key === "playgroup") {
    if (!card.playgroup) return h("td", { class: "num muted" }, "unknown");
    const p = card.playgroup;
    const gap = p.observed_winrate_gap_pp !== null ? `${p.observed_winrate_gap_pp > 0 ? "+" : ""}${StudioUI.num(p.observed_winrate_gap_pp, 1)} pp` : "–";
    const turn = p.median_cast_turn !== null ? `T${StudioUI.num(p.median_cast_turn, 1)}` : "–";
    return h("td", { class: "num" + (p.insufficient_sample ? " low" : ""), title: `Playgroup Live: cast turn ${turn}, Winrate-Gap ${gap}` }, `${p.live_inclusion_pct !== null ? StudioUI.num(p.live_inclusion_pct, 0) + " %" : "–"} · ${turn} · ${gap}`);
  }
  const value = card[key];
  return h("td", { class: typeof value === "number" ? "num" : "" }, value === null || value === undefined ? "" : typeof value === "number" ? StudioUI.numFlex(value, 2) : value);
}
// Count every active filter group so #filter-count always reflects the true filter state (#1833).
const FILTER_OPEN_KEY = "studio.builder.filters-open";
function activeFilters() {
  const active = [];
  if (state.colors && state.colors.size) active.push(`Color (${[...state.colors].join("")})`);
  if ($("q") && $("q").value.trim() !== "") active.push("Search");
  if ($("type-filter") && $("type-filter").value !== "") active.push("Type");
  if ($("role-filter") && $("role-filter").value !== "") active.push("Role");
  if ($("label-filter") && $("label-filter").value !== "") active.push("Label");
  if (($("mv-min") && $("mv-min").value !== "") || ($("mv-max") && $("mv-max").value !== "")) {
    active.push("Mana value");
  }
  if ($("f-free") && !$("f-free").checked) active.push("Include reserved copies");
  for (const [id, label] of [
    ["f-notin", "Not in deck"],
    ["f-fav", "Favorites"],
    ["f-excl", "Excluded"],
    ["f-sim", "Simulation-ready"],
    ["f-unowned", "Purchase pool"],
  ]) {
    if ($(id) && $(id).checked) active.push(label);
  }
  if (state.superfriendsFilter) active.push(`Quick filter (${state.superfriendsFilter})`);
  // Choosing a stored #universe disables #cohort and #bracket-bar in pool filtering via activeScope().
  if (state.cohort && state.cohort !== "all" && !state.universe) active.push(`Cohort (${cohortName(state.cohort)})`);
  if (state.gcBand) active.push("Game Changer band");
  if (state.universe) active.push(`Deck universe (${state.universe})`);
  if (state.subset) active.push("Subset");
  return { count: active.length, labels: active };
}
function updateFilterChip() {
  const chip = $("filter-count");
  if (!chip) return;
  const { count, labels } = activeFilters();
  chip.hidden = count === 0;
  chip.textContent = `${StudioUI.num(count)} active`;
  chip.title = count ? `Active filters (${StudioUI.num(count)}): ${labels.join(", ")}` : "No active filters";
}
function setFiltersOpen(open) {
  $("filters-more").hidden = !open;
  $("filter-toggle").setAttribute("aria-expanded", open ? "true" : "false");
  if ($("pool")) $("pool").classList.toggle("filters-collapsed", !open);
}
function setupFilterToggle() {
  const small = window.matchMedia && window.matchMedia("(max-height: 800px), (max-width: 1400px)").matches;
  const stored = StudioUI.recall(FILTER_OPEN_KEY, "");
  setFiltersOpen(stored === "1" || stored === "0" ? stored === "1" : !small);
  $("filter-toggle").addEventListener("click", () => {
    const open = $("filters-more").hidden;
    setFiltersOpen(open); StudioUI.remember(FILTER_OPEN_KEY, open ? "1" : "0");
  });
}
// A dropdown on a button (the overflow menu, the "Ansichten" menu): Escape and a click outside close it, the
// arrow keys move between its items, a chosen item closes it. The document listeners live only while it is open.
function setupOverflowMenu(trigger, panel) {
  const items = () => [...panel.querySelectorAll('[role^="menuitem"]:not(:disabled)')];
  const onDown = (event) => { if (!panel.contains(event.target) && !trigger.contains(event.target)) setOpen(false); };
  const onKey = (event) => {
    const list = items(), at = list.indexOf(document.activeElement);
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); setOpen(false); trigger.focus(); }
    else if (event.key === "Tab") setOpen(false);
    else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key) && list.length) {
      event.preventDefault();
      const next = event.key === "Home" ? 0 : event.key === "End" ? list.length - 1 : (at + (event.key === "ArrowDown" ? 1 : -1) + list.length) % list.length;
      list[next].focus();
    }
  };
  function setOpen(open) {
    panel.hidden = !open;
    trigger.setAttribute("aria-expanded", open ? "true" : "false");
    const act = open ? "addEventListener" : "removeEventListener";
    document[act]("mousedown", onDown, true);
    document[act]("keydown", onKey, true);
  }
  trigger.addEventListener("click", () => {
    setOpen(panel.hidden);
    if (!panel.hidden && items()[0]) items()[0].focus();
  });
  trigger.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown" && panel.hidden) { event.preventDefault(); trigger.click(); }
  });
  panel.addEventListener("click", (event) => {
    if (!event.target.closest('[role^="menuitem"]')) return;
    setOpen(false);
    // back on the button, unless the item opened something that took the focus (a dialog)
    if (panel.contains(document.activeElement) || document.activeElement === document.body) trigger.focus();
  });
  return setOpen;
}
// Hooks the "Ansichten" menu and the reset link share with setupControls (which owns the filter presets).
const filterHooks = { presets: null, reset: null };
const SUPERFRIENDS_LABELS = { planeswalker: "Planeswalker", proliferate: "Proliferate", counters: "Counter/Loyalty", boardwipe: "Boardwipes", fixing5c: "Five-color fixing", missing: "Purchase candidates only (missing)" };
// Every active filter as a removable chip above the pool, with the way to take that one filter off again.
function activeFilterSpecs() {
  const specs = [];
  const fire = (id, value, kind = "input") => () => {
    const el = $(id);
    if (typeof value === "boolean") el.checked = value; else el.value = value;
    el.dispatchEvent(new Event(kind));
  };
  const text = (id) => ($(id) ? $(id).value : "");
  const option = (id) => ($(id) && $(id).selectedOptions[0] ? $(id).selectedOptions[0].textContent : "");
  for (const letter of state.colors || []) {
    specs.push({ label: `Color ${letter === "C" ? "colorless" : letter}`, clear: () => {
      state.colors.delete(letter);
      for (const btn of $("color-filter").querySelectorAll("button")) btn.classList.toggle("on", state.colors.has(btn.textContent));
      state.shown = 120; renderPool();
    } });
  }
  if (text("q").trim() !== "") specs.push({ label: `Search: “${text("q").trim().slice(0, 24)}”`, clear: fire("q", "") });
  if (text("type-filter") !== "") specs.push({ label: `Type: ${option("type-filter")}`, clear: fire("type-filter", "") });
  if (text("role-filter") !== "") specs.push({ label: `Role: ${option("role-filter")}`, clear: fire("role-filter", "") });
  if (text("label-filter") !== "") specs.push({ label: `Label: ${option("label-filter")}`, clear: fire("label-filter", "") });
  if (text("mv-min") !== "" || text("mv-max") !== "") {
    specs.push({ label: `Mana value ${text("mv-min") || "–"} to ${text("mv-max") || "–"}`, clear: () => { $("mv-min").value = ""; $("mv-max").value = ""; state.shown = 120; renderPool(); } });
  }
  if ($("f-free") && !$("f-free").checked) specs.push({ label: "Include reserved copies", clear: fire("f-free", true) });
  for (const [id, label] of [["f-notin", "Not in deck"], ["f-fav", "Favorites"], ["f-excl", "Excluded"], ["f-sim", "Simulation-ready"]]) {
    if ($(id) && $(id).checked) specs.push({ label, clear: fire(id, false) });
  }
  if ($("f-unowned") && $("f-unowned").checked) specs.push({ label: "Purchase pool", clear: fire("f-unowned", false, "change") });
  if (state.superfriendsFilter) {
    specs.push({ label: `Quick filter: ${SUPERFRIENDS_LABELS[state.superfriendsFilter] || state.superfriendsFilter}`, clear: () => {
      state.superfriendsFilter = ""; state.shown = 120;
      if (filterHooks.presets) filterHooks.presets();
      renderPool();
    } });
  }
  if (state.cohort && state.cohort !== "all" && !state.universe) specs.push({ label: `Cohort: ${cohortName(state.cohort)}`, clear: fire("cohort", "all", "change") });
  if (state.gcBand) specs.push({ label: "Game Changer band", clear: fire("cohort", "all", "change") });
  if (state.universe) specs.push({ label: `Deck universe: ${state.universe}`, clear: fire("universe", "", "change") });
  if (state.subset) specs.push({ label: `Subset: ${state.subset.info.label}`, clear: () => { applySubset([]); } });
  return specs;
}
let chipFocus = null; // where the focus goes after a chip was taken off: { index, until }
function renderActiveChips() {
  const box = $("active-filters");
  if (!box) return;
  const specs = activeFilterSpecs();
  box.hidden = specs.length === 0;
  const holder = $("active-chips");
  holder.replaceChildren(...specs.map((spec, index) => h("span", { class: "filter-chip", role: "listitem" },
    spec.label,
    h("button", { type: "button", class: "chip-x", title: "Remove filter", "aria-label": `Remove filter: ${spec.label}`, onclick: () => {
      chipFocus = { index, until: Date.now() + 5000 };
      spec.clear();
    } }, "×"))));
  if (chipFocus && chipFocus.until > Date.now()) {
    // the next chip, else the one before it, else the sidebar search (or its toggle while the sidebar is collapsed)
    const rest = [...holder.querySelectorAll(".chip-x")];
    const search = $("q") && $("q").offsetParent !== null ? $("q") : $("filter-toggle");
    const target = rest[Math.min(chipFocus.index, rest.length - 1)] || search;
    if (target) target.focus();
  }
  chipFocus = null;
}
// Wires what the redesigned page adds: the overflow menu, "Alle zurücksetzen" and the remembered state of the filter sections.
function setupDeckbauChrome() {
  if ($("overflow-open") && $("overflow-menu")) setupOverflowMenu($("overflow-open"), $("overflow-menu"));
  if ($("views-open")) setupOverflowMenu($("views-open"), $("quick-filter-presets"));
  if ($("filters-reset")) $("filters-reset").addEventListener("click", () => { if (filterHooks.reset) filterHooks.reset(); });
  if (typeof StudioDeckbauUx !== "undefined") StudioDeckbauUx.rememberSections(document.querySelectorAll("#filters details.fs-section"), StudioUI);
}
function renderPool() {
  if (typeof StudioUI.withWorkspacePresentation === "function") return StudioUI.withWorkspacePresentation(renderPoolContent);
  return renderPoolContent();
}
function renderPoolContent() {
  updateFilterChip();
  renderActiveChips();
  const rows = filtered();
  $("pool-count").textContent = `${StudioUI.num(rows.length, 0)} of ${StudioUI.num(state.pool.length - state.commanderIds.length, 0)} cards` + ($("q").value.trim() ? " · sorted by relevance" : "") + ($("q").value.trim() && state.germanNames === false ? " · German card names unavailable" : "") + (state.subset ? ` · ${state.subset.info.label}` : "");
  const body = $("pool-body"); body.replaceChildren();
  if (state.searchErrors && state.searchErrors.length) {
    body.append(h("div", { id: "search-syntax-error", class: "empty" },
      h("b", {}, "Search syntax note:"),
      ...state.searchErrors.map((msg) => h("p", {}, msg)),
      h("p", { class: "muted" }, "Examples: t:creature · subtype:elf · super:legendary · kw:flying · otag:ramp · mv<=2 · sol ring or mana crypt · -(t:land or mv>=4) · \"draw a card\"")));
    return;
  }
  if (!rows.length) {
    body.append(h("div", { class: "empty" }, h("b", {}, "No cards match these filters."), "Relax a filter or clear the search."));
    return;
  }
  const part = rows.slice(0, state.shown);
  if (state.view === "grid") {
    body.append(h("div", { class: "grid" }, part.map(tile)));
  } else {
    const columns = COLUMNS.filter(([key]) => state.columns.has(key));
    const head = h("tr", {}, h("th", {}, ""), columns.map(([key, label, sortKey]) => h("th", {
      class: ["available", "owned", "reserved", "freq", "trend", "edhrec", "edhrec_rank", "mana_value", "synergy", "strength"].includes(key) ? "num" : "",
      onclick: sortKey ? () => { state.sortDir = state.sortKey === sortKey ? -state.sortDir : (["name", "type_line", "edhrec_rank", "mana_value"].includes(sortKey) ? 1 : -1); state.sortKey = sortKey; $("sort").value = ""; if (sortKey === "strength") loadStrength(); if (sortKey === "trend") loadCardTrend(); renderPool(); } : null,
    }, (key === "trend" ? cardTrendHeaderLabel(state.cardTrend, state.cardTrendSource, state.cardTrendBracket) : key === "freq" && state.subset ? label + " (subset)" : key === "freq" && state.countedUniverse && !activeScope() ? "Usage (counted)" : label) + (state.sortKey === sortKey && sortKey ? (state.sortDir > 0 ? " ▲" : " ▼") : ""))));
    const lines = part.map((card) => {
      const count = qty(card.card_id);
      return h("tr", { class: count ? "in" : "" },
        h("td", {}, count
          ? h("button", { class: "small", type: "button", onclick: () => remove(card) }, "−")
          : h("button", { class: "small", type: "button", disabled: maxCopies(card) < 1, onclick: () => add(card) }, "+")),
        columns.map(([key]) => cell(card, key)));
    });
    body.append(h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, head), h("tbody", {}, lines))));
  }
  if (rows.length > part.length) {
    body.append(h("p", {}, h("button", { type: "button", onclick: () => { state.shown += 240; renderPool(); } }, `Show more (${StudioUI.num(rows.length - part.length, 0)})`)));
  }
}

// ---------- deck ----------
function add(card) {
  const count = qty(card.card_id);
  if (count >= maxCopies(card)) { toast(card.available < 1 ? "No available copy in the collection." : "Already in the deck."); return; }
  state.list.set(card.card_id, count + 1); changed();
}
function remove(card) {
  const count = qty(card.card_id);
  if (count <= 1) state.list.delete(card.card_id); else state.list.set(card.card_id, count - 1);
  changed();
}
function entries() {
  const cards = state.commanderIds.map((id) => ({ card_id: id, quantity: 1, zone: "commander" }));
  for (const [id, quantity] of state.list) cards.push({ card_id: id, quantity, zone: "main" });
  return cards;
}
let saveTimer = 0;
function renderSaveState() {
  const box = $("save-state");
  if (branchLoading > 0) { box.textContent = "Loading variant …"; return; }
  // #1727: a failed load blocks saving and discarding until a load succeeds; while a load runs
  // the editor still shows the previous variant, so its notices are hidden
  if (loadFailed) {
    box.replaceChildren(
      h("span", { class: "pill bad" }, "Load failed; nothing was saved. Save revision and Discard draft are locked until a variant loads. Changes are still saved as a draft for the open variant"),
      " ",
      h("button", { type: "button", class: "small", onclick: () => retryLoad().catch((error) => fail(error)) }, "Retry loading"),
    );
    return;
  }
  // #1739: a draft conflict (409 from PUT or conditional DELETE) must stay visible and
  // actionable even when baseStale is also set; when baseStale is set, rescue to a new variant
  // stays offered alongside "Aktuellen Stand laden".
  if (state.draftConflict) {
    const items = [h("span", { class: "pill bad" }, "Conflict: the draft changed in another tab")];
    if (state.savedSeq !== state.changeSeq) {
      items.push(" ", h("span", { class: "muted" }, "You can’t switch decks or variants until you load the latest revision."));
    }
    if (state.baseStale) {
      items.push(" ", h("button", { type: "button", class: "small", onclick: () => openNewBranchModal() }, "Save as new variant"));
    }
    items.push(
      " ",
      h("button", { type: "button", class: "small", onclick: () => {
        if (committing) { toast("A save is already in progress. Please wait."); return; } // a load now would be dropped by the save
        // the conflict is resolved by taking the stored draft: the local list is given up on purpose
        loadDecks().then(() => loadBranch({ discardLocal: true })).catch((error) => fail(error));
      } }, "Load latest revision"),
    );
    box.replaceChildren(...items);
    return;
  }
  // B2b (#1658), #1727: the saved state under this draft moved (an adoption, another tab):
  // saving into this variant is refused; the work can be kept as a new variant, or the draft is
  // discarded and the current state loaded. The notice stays until one of the two is done.
  if (state.baseStale) {
    box.replaceChildren(
      h("span", { class: "pill bad" }, "Draft is out of date: its underlying revision changed. Save it as a new variant to keep your work, or discard the draft and reload to lose it"),
      " ",
      h("button", { type: "button", class: "small", onclick: () => openNewBranchModal() }, "Save as new variant"),
      " ",
      h("button", { type: "button", class: "small", onclick: () => discardStaleDraft().catch((error) => fail(error)) }, "Discard draft and load latest revision"),
    );
    return;
  }
  box.textContent = state.dirty ? "Draft saved, not yet saved as a revision" : "saved";
}
function changed() {
  state.dirty = true; state.needsDraftPut = true; state.changeSeq += 1; renderAll();
  clearTimeout(saveTimer); saveTimer = setTimeout(syncDraft, 500);
}
// One save after the other: two saves in the air could reach the server in the wrong order
// and leave the older list stored.
let syncQueue = Promise.resolve();
function syncDraft() {
  syncQueue = syncQueue.then(syncDraftNow, syncDraftNow); // a failed save never blocks the next one
  return syncQueue;
}
async function syncDraftNow() {
  const seq = state.changeSeq; // the list as of this change is what this call saves
  try {
    const cards = entries();
    const pending = state.needsDraftPut && state.dirty;
    const shouldPut = pending && branchLoading === 0; // never while a load runs: the list may be replaced (#1727)
    const [result, putRes] = await Promise.all([
      api("/api/check", "POST", { cards, owned_only: !state.includeUnowned }),
      shouldPut
        ? api(`/api/decks/${encodeURIComponent(state.deckId)}/branches/${encodeURIComponent(state.branch)}/draft`, "PUT", {
            cards,
            base_revision_id: state.baseRevision,
            expected_updated_at: state.draftUpdatedAt || null,
            expected_base_revision_id: state.baseRevision,
            check_conflict: true,
          })
        : null,
    ]);
    if (putRes) {
      state.draftUpdatedAt = putRes.updated_at || "";
      if (state.changeSeq === seq) state.needsDraftPut = false;
      state.draftConflict = false;
    }
    if (!pending || putRes) state.savedSeq = Math.max(state.savedSeq, seq); // only a save that reached the server counts
    state.issues = result.issues; state.shape = result.shape; state.deckRoles = result.roles || {}; state.combos = result.combos || null;
    renderSaveState();
    renderHeader(); renderDeck();
  } catch (error) {
    if (error && error.status === 409) {
      state.draftConflict = true;
      renderSaveState();
      toast(`${StudioUI.englishError(error)}. You can’t switch decks or variants until you load the latest revision.`, "error");
      return;
    }
    fail(error);
  }
}
// Another page (the tier list's "+ Deck") may have changed the working list while this tab
// was in the background: when the tab is looked at again, the stored draft wins over the list
// held here, unless a change of this tab has not reached the server (still waiting, being
// sent, or failed): changes are counted, and only a tab whose every change is saved adopts.
async function adoptForeignDraft() {
  const seq = state.changeSeq;
  if (committing) return; // a save is in the air; it drops the server draft, so nothing is adopted now
  if (document.hidden || !state.deckId || state.savedSeq !== seq) return; // an edit of this tab is unsent (or its save failed)
  try {
    const found = await api(`/api/decks/${encodeURIComponent(state.deckId)}/branches/${encodeURIComponent(state.branch)}/draft`);
    if (!found.draft || state.changeSeq !== seq) return; // edited while the question was on its way
    const key = (cards) => JSON.stringify(cards.filter((card) => card.zone === "main").map((card) => [card.card_id, card.quantity]).sort());
    if (key(found.draft.cards) === key(entries())) {
      state.draftUpdatedAt = found.draft.updated_at || "";
      return;
    }
    state.draftUpdatedAt = found.draft.updated_at || "";
    state.draftConflict = false;
    state.needsDraftPut = false;
    await ensureUnownedLoadedFor(found.draft.cards);
    useCards(found.draft.cards); state.dirty = true; renderAll(); await syncDraft();
    toast("The deck changed on another page (for example, in the Tier list). The list here is up to date.");
  } catch (error) { /* the next look at the tab tries again */ }
}
document.addEventListener("visibilitychange", adoptForeignDraft);
window.addEventListener("focus", adoptForeignDraft);
function renderHeader() {
  if (typeof StudioUI.withWorkspacePresentation === "function") return StudioUI.withWorkspacePresentation(renderHeaderContent);
  return renderHeaderContent();
}
function renderHeaderContent() {
  const total = deckTotal();
  const counter = $("counter"); counter.textContent = `${total} / 100`;
  counter.className = "pill " + (total === 100 ? "good" : total > 100 ? "bad" : "warn");
  const errors = state.issues.filter((issue) => issue.severity === "error").length;
  const warnings = state.issues.length - errors;
  const pill = $("check-pill");
  pill.textContent = errors ? `${errors} errors` : warnings ? `${warnings} notices` : "No issues found in the data check";
  pill.className = "pill " + (errors ? "bad" : warnings ? "warn" : "good");
  $("save").disabled = !state.dirty;
  renderPlayButton();
  renderAutoDeckNote();
  if (typeof StudioDeckHud !== "undefined") StudioDeckHud.render(hudDeps());
  if (typeof StudioWorkbench !== "undefined") StudioWorkbench.applyIdentity(state.commanderIds.map((id) => state.byId.get(id)));
}
// Choosing a commander without a deck creates a saved deck of just the commander (the deck list,
// the variants and the draft all need a deck to belong to). That is not an action the person
// took, so the page says it, until a card is added, another deck is chosen or it is dismissed.
function renderAutoDeckNote() {
  const box = $("auto-deck-note");
  if (!box) return;
  const auto = state.autoDeck;
  const deck = auto ? state.decks.find((item) => item.deck_id === auto.deckId) : null;
  if (!deck || state.deckId !== auto.deckId || deckTotal() > state.commanderIds.length) {
    box.hidden = true; box.replaceChildren();
    return;
  }
  box.hidden = false;
  box.replaceChildren(
    h("span", {}, `Studio created this deck automatically. No deck existed for ${StudioCommander.shortName(COMMANDER)}, so “${deck.name}” was saved with only the commander (${StudioUI.num(deckTotal(), 0)} / 100).`),
    h("button", { type: "button", class: "ghost", onclick: () => { state.autoDeck = null; renderAutoDeckNote(); } }, "Dismiss"));
}
// The Partien page takes the saved revision, never the draft: an unsaved draft says so on the
// button instead of silently playing an older state.
function playAddress(revisionId) {
  return `partie.html?neu=1&revision=${encodeURIComponent(revisionId)}`;
}
function renderPlayButton() {
  const button = $("play-state");
  const unsaved = state.dirty || !state.baseRevision;
  button.textContent = unsaved ? "Save a revision before playing" : "Play with this revision";
  button.classList.toggle("warn", unsaved);
  button.disabled = false;
}
function deckCards() {
  return [...state.list.keys()].map((id) => state.byId.get(id)).filter(Boolean);
}
function copyWishlist(ownership) {
  if (typeof StudioWishlist === "undefined" || !ownership || !ownership.missing) return;
  const text = StudioWishlist.formatWishlistText(ownership.missingCards);
  if (!text) return;
  const openFallbackModal = () => {
    const box = $("modal-box"); box.className = "plain";
    const area = h("textarea", { rows: 12, readonly: true, "aria-label": "Purchase list" }, text);
    box.replaceChildren(
      h("h2", {}, `Purchase list (${StudioUI.num(ownership.missing, 0)} missing cards)`),
      h("p", { class: "note" }, "Card list only (missing cards from this deck)."),
      area,
      h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, "Close"))
    );
    $("modal").hidden = false;
    area.select();
  };
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    navigator.clipboard.writeText(text).then(
      () => toast(`Purchase list (${StudioUI.num(ownership.missing, 0)} cards) copied.`),
      openFallbackModal
    );
  } else {
    openFallbackModal();
  }
}
// TAM only (#1637): the purchase list with its values; every wording and rule of it lives in
// wishlist.js. Other commanders and the Zukauf mode off never ask the server; the server checks
// the stored commander of the deck itself.
async function openTamPurchase(ownership) {
  if (typeof StudioWishlist === "undefined" || !StudioWishlist.tamPricesAllowed(COMMANDER, state.includeUnowned)) return;
  if (!state.deckId) return;
  const ask = () => api("/api/tam/zukauf-richtwerte", "POST", { deck_id: state.deckId, branch: state.branch, commander: COMMANDER, card_ids: ownership.missingCards.map((card) => card.card_id) });
  let answer;
  try {
    // the server reads the deck's own commander and list: the working list is stored first
    if (state.dirty && state.needsDraftPut) await syncDraft();
    answer = await ask();
  } catch (error) { fail(error); return; }
  let filters = null;
  try { filters = JSON.parse(localStorage.getItem("studio.tam.cardmarket.filters") || "null"); } catch (error) { /* view setting only */ }
  const view = {
    sort: "name", budget: "", filters,
    onFilters: (chosen) => { try { localStorage.setItem("studio.tam.cardmarket.filters", JSON.stringify(chosen)); } catch (error) { /* view setting only */ } },
    onSave: async (cardId, eurText, enteredOn, filterCode) => {
      await api("/api/tam/cardmarket-eintrag", "POST", { deck_id: state.deckId, branch: state.branch, commander: COMMANDER, card_id: cardId, eur_text: eurText, entered_on: enteredOn || null, filter_code: filterCode });
      return ask();
    },
  };
  const box = $("modal-box"); box.className = "plain";
  box.replaceChildren(
    StudioWishlist.tamPurchaseView(h, answer, ownership.missingCards, view),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, "Close"))
  );
  $("modal").hidden = false;
}
function findCardByNameOrId(nameOrId) {
  const query = String(nameOrId || "").trim().toLowerCase();
  if (!query || !state.byId) return null;
  for (const id of [...state.list.keys(), ...(state.commanderIds || [])]) {
    const card = state.byId.get(id);
    if (card && (String(card.card_id || "").toLowerCase() === query || String(card.name || "").toLowerCase() === query)) return card;
  }
  for (const card of state.byId.values()) {
    if (card && (String(card.card_id || "").toLowerCase() === query || String(card.name || "").toLowerCase() === query)) return card;
  }
  return null;
}
function renderReplaceCardHint() {
  const hint = state.replaceCardHint;
  if (!hint) return null;
  return h("div", { class: "card-box replace-hint-box", id: "replace-card-hint" },
    h("h4", {},
      h("span", {}, `Replace card (postgame report): ${hint.cardName}`),
      h("button", { type: "button", class: "small", onclick: () => { state.replaceCardHint = null; renderDeck(); } }, "Close")),
    hint.revision ? h("p", { class: "note" }, `Revision played: ${hint.revision}`) : null,
    hint.card
      ? h("div", { class: "actions" },
          h("button", { type: "button", class: "primary small", onclick: () => openCard(hint.card, "replace") }, "Open card and swap helper"))
      : h("p", { class: "muted" }, "This card was not found in the current deck or pool."));
}
function renderPlayNotesBox() {
  if (!state.playNotes || !state.playNotes.length) return null;
  return h("div", { class: "card-box play-notes-box", id: "play-notes-box" },
    h("h4", {},
      h("span", {}, "Notes from played games (PLAYED_GAME)"),
      h("span", { class: "pill good" }, `${StudioUI.num(state.playNotes.length, 0)} note${state.playNotes.length === 1 ? "" : "s"}`)),
    h("p", { class: "note" }, "Your observations from played games (PLAYED_GAME), kept separate from tier lists, ratings, and simulation figures."),
    h("ul", { class: "play-notes-list" }, state.playNotes.map((note) => {
      const cardName = note.card_name || "General";
      const cardObj = note.card_name ? findCardByNameOrId(note.card_name) : null;
      const hintText = note.action_hint ? `Note: ${note.action_hint}` : "Note: –";
      const ts = note.created_at ? String(note.created_at).slice(0, 16).replace("T", " ") : "–";
      return h("li", { class: "play-note-item" },
        h("div", { class: "play-note-head" },
          cardObj
            ? h("button", { type: "button", class: "small", onclick: () => openCard(cardObj, "replace") }, cardName)
            : h("b", {}, cardName),
          " ",
          h("span", { class: "pill" }, hintText),
          " ",
          h("span", { class: "muted" }, ts)),
        h("div", { class: "play-note-text" }, note.note_text || ""));
    })));
}
function renderList(body) {
  const problems = new Set(state.issues.map((issue) => issue.card_id).filter(Boolean));
  for (const id of state.commanderIds) {
    const card = state.byId.get(id);
    if (!card) continue;
    body.append(h("div", { class: "commander" }, card.has_image ? image(card, "") : null,
      h("div", {}, h("b", {}, card.name), h("div", { class: "muted" }, "Commander"), h("div", {}, mana(card.mana_cost)),
        h("div", { class: "note" }, `Color identity ${card.colors || "colorless"}`))));
  }
  if (typeof StudioWishlist !== "undefined") {
    const ownership = StudioWishlist.summarizeDeckOwnership(entries(), state.byId);
    if (ownership.missing > 0) {
      body.append(h("div", { class: "actions", id: "wishlist-summary" },
        h("span", { class: "pill warn", title: "Copies in this deck list, including the commander (a Commander deck has 100): owned according to the collection (lower bound), purchase = missing copies" }, `Owned: ${StudioUI.num(ownership.owned, 0)}/100 · To purchase: ${StudioUI.num(ownership.missing, 0)}/100`),
        h("button", { type: "button", class: "small", id: "copy-wishlist", onclick: () => copyWishlist(ownership) }, "Copy purchase list"),
        StudioWishlist.tamPricesAllowed(COMMANDER, state.includeUnowned)
          ? h("button", { type: "button", class: "small", id: "tam-zukauf-open", onclick: () => openTamPurchase(ownership) }, "Purchase list with guide values (TAM)")
          : null));
    }
  }
  const replaceHintBox = renderReplaceCardHint();
  if (replaceHintBox) body.append(replaceHintBox);
  const playNotesBox = renderPlayNotesBox();
  if (playNotesBox) body.append(playNotesBox);
  const listModes = [["list", "List"], ["stack", "Stacks"], ["curve", "Curve"]];
  const storedMode = StudioUI.recall("studio.builder.list-view", "stack");
  const activeMode = listModes.some(([k]) => k === storedMode) ? storedMode : "stack";
  body.append(h("div", { id: "list-view-toggle", class: "chips", role: "group", "aria-label": "Deck view" },
    listModes.map(([key, label]) => h("button", {
      type: "button",
      class: "chip" + (activeMode === key ? " on" : ""),
      "aria-pressed": activeMode === key,
      onclick: () => { StudioUI.remember("studio.builder.list-view", key); renderDeck(); },
    }, label))));
  if (activeMode !== "list" && typeof StudioDeckHud !== "undefined") {
    StudioDeckHud.renderStacks(body, hudDeps(), activeMode);
    return;
  }
  const cards = deckCards();
  if (!cards.length) body.append(h("p", { class: "muted" }, "No cards yet. Choose cards from your collection on the left."));
  for (const group of GROUPS) {
    const members = cards.filter((card) => card.group === group).sort((a, b) => a.mana_value - b.mana_value || a.name.localeCompare(b.name));
    if (!members.length) continue;
    const count = members.reduce((sum, card) => sum + qty(card.card_id), 0);
    const box = h("div", { class: "group" }, h("h3", {}, `${GROUP_NAMES[group]} (${count})`));
    for (const card of members) {
      const name = h("span", { class: "nm", onclick: () => openCard(card) }, card.name);
      hoverPreview(name, card);
      box.append(h("div", { class: "row" + (problems.has(card.card_id) ? " problem" : "") },
        h("span", { class: "qty" }, qty(card.card_id)), tierMark(card), name, wishlistBadge(card), mana(card.mana_cost),
        !card.basic && card.roles && card.roles.length ? h("button", { class: "small", type: "button", title: "Swap helper: cards with the same role", onclick: () => openCard(card, "replace") }, "⇄") : null,
        card.basic ? h("button", { class: "small", type: "button", disabled: qty(card.card_id) >= maxCopies(card), onclick: () => add(card) }, "+") : null,
        h("button", { class: "small", type: "button", onclick: () => remove(card) }, "−")));
    }
    body.append(box);
  }
}
function bars(values, labels) {
  const top = Math.max(1, ...values);
  return [h("div", { class: "bars" }, values.map((value) => {
    const pct = Math.max(0, Math.min(100, Math.round((100 * value) / top)));
    return h("div", { class: `bh-${pct}` }, h("span", {}, value));
  })),
  h("div", { class: "axis" }, labels.map((label) => h("span", {}, label)))];
}
// ---------- deck filter: only source decks that contain all chosen cards ----------
const poolNames = () => new Map(state.pool.filter((card) => !state.commanderIds.includes(card.card_id)).map((card) => [card.name.toLowerCase(), card.name]));
// The list the filter is heading for: two quick adds both count, even before the first answer is in.
const wantedNames = () => (state.subsetWanted || state.subsetNames);
let subsetTicket = 0;
async function applySubset(names) {
  const ticket = ++subsetTicket;
  state.subsetWanted = [...names];
  if (!names.length) { state.subset = null; state.subsetNames = []; state.subsetWanted = null; renderAll(); return; }
  const query = `commander=${encodeURIComponent(COMMANDER)}` + names.map((name) => `&card=${encodeURIComponent(name)}`).join("") + (state.universe ? `&profile=${encodeURIComponent(state.universe)}` : "");
  try {
    if (state.gcBand) {
      // The deck filter counts over all decks (or a universe), not inside a band: clear the
      // band explicitly instead of showing the band's label over other numbers.
      Object.assign(state, pickView(StudioGcBand.select(state, "subset", names)));
      await loadPool();
      if (ticket !== subsetTicket) return;
    }
    const info = await api("/api/deck-filter?" + query);
    if (ticket !== subsetTicket) return;
    state.subset = { info, map: new Map(info.cards.map((item) => [item.card_id, item])) };
    state.subsetNames = [...names];
    state.subsetWanted = null;
    renderAll();
  } catch (error) { if (ticket === subsetTicket) state.subsetWanted = null; fail(error); } // the last valid filter stays
}
// The filter control is built once and refreshed in place, so text typed into it survives a redraw.
let deckFilterNode = null;
function deckFilterControl() {
  const names = poolNames();
  if (!deckFilterNode) {
    const input = h("input", { id: "df-card", list: "df-card-list", placeholder: "Card from the pool …", autocomplete: "off", "aria-label": "Card for the deck filter" });
    const add = () => {
      const value = input.value.trim();
      if (!value) return;
      const name = deckFilterNode.names.get(value.toLowerCase());
      if (!name) { toast(`„${value}” is not in this commander’s card pool. Choose a card from the suggestions.`); return; }
      input.value = "";
      const chosen = wantedNames();
      if (!chosen.includes(name)) applySubset([...chosen, name]);
    };
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); add(); } });
    input.addEventListener("change", () => { if (deckFilterNode.names.has(input.value.trim().toLowerCase())) add(); });
    const chips = h("span", { class: "chips", id: "df-chips" });
    const list = h("datalist", { id: "df-card-list" });
    const clear = h("button", { type: "button", id: "df-clear", onclick: () => applySubset([]) }, "Clear filter");
    const label = h("p", { class: "note", id: "df-label" });
    const root = h("div", { class: "sim-box", id: "deck-filter" },
      h("b", {}, "Only decks with these cards"),
      h("div", { class: "actions" }, input, list, h("button", { type: "button", id: "df-add", onclick: add }, "add"), clear),
      chips, label);
    deckFilterNode = { root, chips, list, clear, label, names };
  }
  const node = deckFilterNode;
  node.names = names;
  const chosen = state.subsetNames;
  node.list.replaceChildren(...[...names.values()].map((name) => h("option", { value: name })));
  node.chips.replaceChildren(...chosen.map((name) => h("button", { type: "button", class: "chip on", title: `${name}: remove from filter`, onclick: () => applySubset(wantedNames().filter((item) => item !== name)) }, `${name} ✕`)));
  node.clear.disabled = !chosen.length;
  node.label.textContent = state.subset
    ? `${state.subset.info.label}. The figures below count only these decks. The selected cards are marked “Filter card” and are not ranked.`
    : "No filter: counts include all source decks for this commander. Only cards from the pool can be selected.";
  return node.root;
}
function layerCommand(key) {
  const layer = state.layers && state.layers.layers.find((item) => item.key === key);
  return layer ? layer.command : null;
}
// Without source decks there is no frequency, so no list may look like a ranking.
function emptyDecks(what) {
  const command = layerCommand("decklists");
  return h("div", { class: "empty", id: "no-decks" }, h("b", {}, `${what}: no source decks available`),
    `No source decks are saved for ${StudioCommander.shortName(COMMANDER)}. Without deck lists there are no usage counts, and sorting names would not be a ranking.`,
    command ? h("div", {}, h("code", { class: "cmd" }, command)) : null);
}
function sourceDecks() {
  if (state.subset) return state.subset.info.decks;
  if (activeScope()) return state.universeInfo ? state.universeInfo.denominator : 0;
  if (state.countedUniverse && !(state.cohorts[state.cohort] || 0)) return state.countedUniverse.denominator;
  return state.cohorts[state.cohort] || 0;
}
function similarCacheKey() {
  return `${state.deckId || ""}|${state.branch || ""}|${state.changeSeq}|${state.cohort}|${Boolean(state.similarIncludeUnowned)}`;
}
function loadSimilarDecks() {
  const incUnowned = Boolean(state.similarIncludeUnowned);
  const key = similarCacheKey();
  if (state.similarDecks && state.similarDecks.key === key) return;
  if (state.similarDecksBusy === key) return;
  state.similarDecksBusy = key;
  api("/api/similar-decks", "POST", {
    commander: COMMANDER,
    deck_card_ids: [...state.list.keys()],
    cohort: state.cohort,
    n: 20,
    include_unowned: incUnowned,
  }).then((data) => {
    state.similarDecks = { key, data };
    if (state.tab === "similar" || state.tab === "numbers") renderDeck();
  }, (error) => { state.similarDecksBusy = null; fail(error); });
}
function renderDeckStatusBox(body) {
  loadSimilarDecks();
  const shape = state.shape;
  const reference = (state.shapes || []).find((row) => row.cohort === state.cohort) || {};
  const ownNonlandCards = deckCards().filter((card) => card.group !== "Land");
  const ownNonlandTotal = ownNonlandCards.reduce((sum, card) => sum + qty(card.card_id), 0);
  const ownWithRole = ownNonlandCards.filter((card) => card.roles && card.roles.length).reduce((sum, card) => sum + qty(card.card_id), 0);
  const simKey = similarCacheKey();
  const simData = state.similarDecks && state.similarDecks.key === simKey ? state.similarDecks.data : null;
  const simSummary = !simData ? "calculating …"
    : !simData.decks_considered ? "no source decks in this cohort"
    : simData.nearest && simData.nearest.length
      ? `Closest source deck: ${StudioUI.num(100 * simData.nearest[0].similarity, 1)}% overlap (${StudioUI.num(simData.nearest[0].shared, 0)} shared cards) · Median across ${StudioUI.num(simData.decks_considered, 0)} decks: ${simData.median_similarity_all !== null ? StudioUI.pct(simData.median_similarity_all, 1) : "unknown"}`
      : "no overlap";
  const combos = state.combos;
  const comboSummary = combos && combos.listed
    ? `${StudioUI.num(combos.complete.length, 0)} complete in deck · ${StudioUI.num(combos.one_missing.length, 0)} one card short (out of ${StudioUI.num(combos.listed, 0)} listed combos)`
    : "no stored combo list";
  const landMed = reference.lands ? `Median ${span(reference.lands)} in “${cohortName(state.cohort)}” (${StudioUI.num(reference.decks_counted || 0, 0)} decks)` : "no comparison data";
  const roleMed = reference.role_coverage_median !== undefined && reference.role_coverage_median !== null
    ? `Median ${StudioUI.numFlex(reference.role_coverage_median, 1)} in “${cohortName(state.cohort)}”`
    : "no comparison data";
  body.append(h("div", { class: "sim-box", id: "deck-status-box" },
    h("div", { class: "sim-monitor-head" },
      h("b", {}, "Deck status (observation, not an overall rating)"),
      h("button", { type: "button", class: "small", onclick: () => { state.tab = "state"; renderDeck(); } }, "Deck status on one page →")),
    h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {},
      h("tr", {}, h("td", {}, "Cards and lands"), h("td", {}, `${StudioUI.num(deckTotal(), 0)} / 100 cards · ${StudioUI.num(shape ? shape.lands : 0, 0)} lands (${landMed})`)),
      h("tr", {}, h("td", {}, "Role coverage"), h("td", {}, `${StudioUI.num(ownWithRole, 0)} of ${StudioUI.num(ownNonlandTotal, 0)} nonland cards with a role (${roleMed})`)),
      h("tr", {}, h("td", {}, "Similarity to source decks"), h("td", {}, simSummary)),
      h("tr", {}, h("td", {}, "Combos (Spellbook)"), h("td", {}, comboSummary)))))));
}
async function openSourceDeckModal(deckId) {
  try {
    const incUnowned = Boolean(state.similarIncludeUnowned);
    const detail = await api(`/api/deck-browser/source:${encodeURIComponent(deckId)}`);
    const box = $("modal-box"); box.className = "plain";
    const cards = detail.cards || [];
    const ownedRows = cards.filter((c) => c.in_collection);
    const unownedRows = cards.filter((c) => !c.in_collection);
    const makeRow = (c) => {
      const poolCard = c.card_id ? state.byId.get(c.card_id) : null;
      return h("tr", {},
        h("td", { class: "num" }, StudioUI.num(c.quantity || 1, 0)),
        h("td", {}, c.name),
        h("td", {}, c.section || "main"),
        h("td", {}, c.in_collection ? (c.available > 0 ? `in pool (${StudioUI.num(c.available, 0)} available)` : "in pool (0 available)") : "not in collection"),
        h("td", {}, poolCard && poolCard.available > 0 && !qty(poolCard.card_id) ? h("button", { class: "small", type: "button", onclick: () => add(poolCard) }, "+") : null));
    };
    box.replaceChildren(...kids(
      h("h2", {}, detail.name || `Source deck ${deckId}`),
      h("p", { class: "note" }, `Platform: ${detail.platform || "–"} · Cohort: ${cohortName(detail.cohort || "all")} · Cards: ${StudioUI.num(cards.length, 0)} (${StudioUI.num(ownedRows.length, 0)} in your collection, ${StudioUI.num(unownedRows.length, 0)} outside your collection)`),
      detail.url ? h("p", {}, h("a", { href: detail.url, target: "_blank", rel: "noopener noreferrer" }, "Open source deck externally ↗")) : null,
      h("h3", {}, `Cards in your collection (${StudioUI.num(ownedRows.length, 0)})`),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { class: "num" }, "Qty"), h("th", {}, "Card"), h("th", {}, "Section"), h("th", {}, "Collection"), h("th", {}, ""))),
        h("tbody", {}, ownedRows.map(makeRow)))),
      incUnowned && unownedRows.length ? h("details", {},
        h("summary", {}, `Cards outside your collection (${StudioUI.num(unownedRows.length, 0)})`),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", { class: "num" }, "Qty"), h("th", {}, "Card"), h("th", {}, "Section"), h("th", {}, "Collection"), h("th", {}, ""))),
          h("tbody", {}, unownedRows.map(makeRow))))) : null,
      h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, "Close"))
    ));
    $("modal").hidden = false;
  } catch (error) { fail(error); }
}
function renderSimilarDecks(body) {
  renderDeckStatusBox(body);
  body.append(h("h3", {}, `Similar source decks (${cohortName(state.cohort)})`));
  loadSimilarDecks();
  const incUnowned = Boolean(state.similarIncludeUnowned);
  const toggleInput = h("input", {
    type: "checkbox",
    id: "similar-include-unowned",
    checked: incUnowned,
    onchange: (event) => {
      state.similarIncludeUnowned = event.target.checked;
      renderDeck();
    },
  });
  body.append(
    h("p", { class: "note", id: "similar-disclosure" }, "Similarity means shared cards (Jaccard overlap, excluding basic lands and commanders), not success. It shows which source decks are closest to your current list."),
    h("div", { class: "actions" },
      h("label", {}, toggleInput, " Also show cards outside your collection (view only)"),
      h("a", { class: "nav", href: "decks.html" }, "Open Deck browser →")));
  const key = similarCacheKey();
  const found = state.similarDecks && state.similarDecks.key === key ? state.similarDecks.data : null;
  if (!found) {
    body.append(h("p", { class: "muted", id: "similar-wait" }, "Calculating …"));
    return;
  }
  if (found.empty_reason || !found.decks_considered) {
    body.append(h("p", { class: "muted", id: "similar-empty" }, found.empty_reason || "No source decks in this comparison cohort."));
    return;
  }
  if (found.decks_considered < (state.small || 30)) {
    body.append(h("p", { class: "pill warn", id: "similar-small" }, `Small sample: only ${StudioUI.num(found.decks_considered, 0)} source decks in “${cohortName(state.cohort)}” (under ${StudioUI.num(state.small || 30, 0)}).`));
  }
  const simDecks = found.nearest || [];
  if (simDecks.length) {
    body.append(h("div", { class: "table-wrap" }, h("table", { id: "similar-decks-table" },
      h("thead", {}, h("tr", {},
        h("th", {}, "Source deck"),
        h("th", {}, "Cohort"),
        h("th", { class: "num" }, "Overlap"),
        h("th", { class: "num" }, "Shared cards"),
        h("th", { class: "num" }, "Cards (excluding basic lands)"),
        h("th", {}, ""))),
      h("tbody", {}, simDecks.map((d) => h("tr", {},
        h("td", {}, h("b", {}, d.deck_id), h("span", { class: "muted" }, ` (${d.platform || "Deck corpus"})`)),
        h("td", {}, cohortName(d.bracket || d.cohort)),
        h("td", { class: "num" }, `${StudioUI.num(100 * d.similarity, 1)} %`),
        h("td", { class: "num" }, StudioUI.num(d.shared, 0)),
        h("td", { class: "num" }, StudioUI.num(d.size, 0)),
        h("td", {}, h("button", { class: "small", type: "button", onclick: () => openSourceDeckModal(d.deck_id) }, "View"))))))));
  }
  const theyPlay = found.they_play_you_dont || [];
  body.append(h("h4", {}, `Often played in these ${StudioUI.num(simDecks.length, 0)} similar decks, missing from your deck`));
  if (theyPlay.length) {
    body.append(h("div", { class: "table-wrap" }, h("table", { id: "similar-they-play" },
      h("thead", {}, h("tr", {},
        h("th", {}, "Card"),
        h("th", { class: "num" }, "In similar decks (n/N)"),
        h("th", { class: "num" }, "Share"),
        h("th", {}, "Collection"),
        h("th", {}, ""))),
      h("tbody", {}, theyPlay.map((item) => {
        const poolCard = item.card_id ? state.byId.get(item.card_id) : null;
        const nameEl = h("span", { class: poolCard ? "nm" : "", onclick: () => { if (poolCard) openCard(poolCard); } }, item.name);
        if (poolCard) hoverPreview(nameEl, poolCard);
        return h("tr", {},
          h("td", {}, nameEl),
          h("td", { class: "num" }, `${StudioUI.num(item.hits, 0)}/${StudioUI.num(item.of, 0)}`),
          h("td", { class: "num" }, `${StudioUI.num(100 * item.share, 0)} %`),
          h("td", {}, item.in_pool ? (item.available > 0 ? `available (${StudioUI.num(item.available, 0)})` : "0 available") : "not in collection"),
          h("td", {}, poolCard && poolCard.available > 0 && !qty(poolCard.card_id) ? h("button", { class: "small", type: "button", onclick: () => add(poolCard) }, "+") : null));
      })))));
  } else {
    body.append(h("p", { class: "muted" }, "No additional cards in the similar decks."));
  }
  const youPlay = found.you_play_they_dont || [];
  body.append(h("h4", {}, `In your deck but rarely played in these ${StudioUI.num(simDecks.length, 0)} similar decks`));
  if (youPlay.length) {
    body.append(h("div", { class: "table-wrap" }, h("table", { id: "similar-you-play" },
      h("thead", {}, h("tr", {},
        h("th", {}, "Card"),
        h("th", { class: "num" }, "In similar decks (n/N)"),
        h("th", { class: "num" }, "Share"),
        h("th", {}, ""))),
      h("tbody", {}, youPlay.map((item) => {
        const poolCard = item.card_id ? state.byId.get(item.card_id) : null;
        const nameEl = h("span", { class: poolCard ? "nm" : "", onclick: () => { if (poolCard) openCard(poolCard); } }, item.name);
        if (poolCard) hoverPreview(nameEl, poolCard);
        return h("tr", {},
          h("td", {}, nameEl),
          h("td", { class: "num" }, `${StudioUI.num(item.hits, 0)}/${StudioUI.num(item.of, 0)}`),
          h("td", { class: "num" }, `${StudioUI.num(100 * item.share, 0)} %`),
          h("td", {}, poolCard ? h("button", { class: "small", type: "button", onclick: () => remove(poolCard) }, "−") : null));
      })))));
  } else {
    body.append(h("p", { class: "muted" }, "No differences shown."));
  }
}
function renderNumbers(body) {
  renderDeckStatusBox(body);
  body.append(deckFilterControl());
  const shape = state.shape;
  if (!shape) {
    body.append(StudioUI.createBusyView({
      title: "Calculating deck metrics …",
      stages: [
        { afterSec: 0, text: "Analyzing mana curve, color distribution, and roles …" },
        { afterSec: 3, text: "Loading reference cohorts and land probabilities …" },
      ],
      lines: 3,
    }).el);
    return;
  }
  body.append(h("h3", {}, "Mana curve (excluding lands)"), ...bars([0, 1, 2, 3, 4, 5, 6, 7].map((key) => shape.curve[String(key)] || 0), ["0", "1", "2", "3", "4", "5", "6", "7+"]),
    h("p", {}, `Average mana value of nonland cards: ${StudioUI.num(shape.mana_value, 2)}`));
  const types = h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {}, GROUPS.filter((group) => shape.types[group]).map((group) => h("tr", {}, h("td", {}, GROUP_NAMES[group]), h("td", { class: "num" }, StudioUI.num(shape.types[group], 0)))))));
  body.append(h("h3", {}, "Card types"), types);
  const colors = h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Color"), h("th", { class: "num" }, "Color symbols in costs"), h("th", { class: "num" }, "Cards that produce this color"))),
    h("tbody", {}, ["W", "U", "B", "R", "G", "C"].filter((letter) => shape.pips[letter] || shape.mana_sources[letter]).map((letter) =>
      h("tr", {}, h("td", {}, h("span", { class: "ms ms-" + letter }, letter)), h("td", { class: "num" }, StudioUI.num(shape.pips[letter] || 0, 0)), h("td", { class: "num" }, StudioUI.num(shape.mana_sources[letter] || 0, 0)))))));
  if (state.roles.length) {
    const reference = state.shapes.find((row) => row.cohort === state.cohort) || {};
    const spans = reference.roles || {};
    const ownNonlandCards = deckCards().filter((card) => card.group !== "Land");
    const ownNonlandTotal = ownNonlandCards.reduce((sum, card) => sum + qty(card.card_id), 0);
    const ownWithRole = ownNonlandCards.filter((card) => card.roles && card.roles.length).reduce((sum, card) => sum + qty(card.card_id), 0);
    const poolWithRole = state.pool.filter((card) => card.roles && card.roles.length).length;
    const poolPct = state.pool.length ? StudioUI.num(100 * poolWithRole / state.pool.length, 1) : "0,0";
    const refMed = reference.role_coverage_median !== undefined && reference.role_coverage_median !== null
      ? `Median ${StudioUI.numFlex(reference.role_coverage_median, 1)} nonland cards with a known role per source deck (${StudioUI.num(reference.decks_counted || 0, 0)} decks counted)`
      : "no comparison data";
    const poolRoleCounts = {};
    for (const c of state.pool) {
      for (const r of (c.roles || [])) poolRoleCounts[r] = (poolRoleCounts[r] || 0) + 1;
    }
    const poolTotalN = state.pool.length;
    body.append(h("h3", {}, "Roles"),
      h("p", { class: "note", id: "roles-coverage-note" }, `Role coverage: ${StudioUI.num(ownWithRole, 0)} of ${StudioUI.num(ownNonlandTotal, 0)} nonland cards in your deck have at least one role · Cohort “${cohortName(state.cohort)}”: ${refMed} · Total card pool: ${StudioUI.num(poolWithRole, 0)} of ${StudioUI.num(poolTotalN, 0)} cards (${poolPct} %).`),
      h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Role"), h("th", { class: "num" }, "Your deck"), h("th", { class: "num" }, cohortName(state.cohort)), h("th", { class: "num" }, "Tagged in the pool (n/N)"))),
        h("tbody", {}, state.roles.map((role) => h("tr", {}, h("td", {}, roleName(role)), h("td", { class: "num" }, StudioUI.num(state.deckRoles[role] || 0, 0)), h("td", { class: "num" }, span(spans[role])), h("td", { class: "num" }, `${StudioUI.num(poolRoleCounts[role] || 0, 0)}/${StudioUI.num(poolTotalN, 0)}`)))))),
      h("p", { class: "note" }, "Roles are public Scryfall community tags (Tagger). A card can have multiple roles, and not every card has a tag. Comparison: median and middle half of the selected cohort."));
  }
  body.append(h("h3", {}, "Colors"), colors, h("p", { class: "note" }, "Counted from card data: symbols in mana costs and cards that can produce mana of this color. This is a count, not a rating."));
  const dp = shape.draw_probabilities;
  if (dp && dp.opening_7) {
    const pct = (v) => (v === null || v === undefined ? "unknown" : StudioUI.pct(v, 1));
    const probTable = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Draw window"), h("th", { class: "num" }, "Cards (n)"), h("th", { class: "num" }, "≥ 2 lands"), h("th", { class: "num" }, "3–4 lands"), h("th", { class: "num" }, "≥ 3 lands"), h("th", { class: "num" }, "≥ 4 lands"))),
      h("tbody", {},
        h("tr", {}, h("td", {}, "Opening hand"), h("td", { class: "num" }, StudioUI.num(dp.opening_7.draws, 0)), h("td", { class: "num" }, pct(dp.opening_7.at_least_2_lands)), h("td", { class: "num" }, pct(dp.opening_7.between_3_and_4_lands)), h("td", { class: "num" }, pct(dp.opening_7.at_least_3_lands)), h("td", { class: "num" }, pct(dp.opening_7.at_least_4_lands))),
        h("tr", {}, h("td", {}, "By turn 3"), h("td", { class: "num" }, StudioUI.num(dp.turn_3_draw_9.draws, 0)), h("td", { class: "num" }, "–"), h("td", { class: "num" }, "–"), h("td", { class: "num" }, pct(dp.turn_3_draw_9.at_least_3_lands)), h("td", { class: "num" }, pct(dp.turn_3_draw_9.at_least_4_lands))),
        h("tr", {}, h("td", {}, "By turn 4"), h("td", { class: "num" }, StudioUI.num(dp.turn_4_draw_10.draws, 0)), h("td", { class: "num" }, "–"), h("td", { class: "num" }, "–"), h("td", { class: "num" }, pct(dp.turn_4_draw_10.at_least_3_lands)), h("td", { class: "num" }, pct(dp.turn_4_draw_10.at_least_4_lands))))));
    body.append(h("h3", {}, `Land draw probabilities (${StudioUI.num(dp.lands, 0)} lands in ${StudioUI.num(dp.main_cards, 0)} main-deck cards)`), probTable,
      h("p", { class: "note" }, "Exact hypergeometric calculations without a mulligan heuristic."));
  }
  renderCastability(body, deckDeps("numbers"));
  renderLandAdvisor(body);
  renderCombos(body);
}
// Land advisor: an observation of the mana base against the coloured symbols, next to the
// figures of the chosen comparison group. It never says what to add or cut.
function loadLandAdvisor() {
  const key = `${state.deckId || ""}|${state.branch || ""}|${state.changeSeq}|${state.cohort}`;
  if (state.landAdvisor && state.landAdvisor.key === key) return;
  if (state.landAdvisorBusy === key) return;
  state.landAdvisorBusy = key;
  api("/api/land-advisor", "POST", { cards: entries(), owned_only: true, cohort: state.cohort, min_share: 0.20 }).then((data) => {
    state.landAdvisor = { key, seq: state.changeSeq, cohort: state.cohort, data };
    if (state.tab === "numbers") renderDeck();
  }, (error) => {
    state.landAdvisorBusy = null;
    const waitEl = $("land-advisor-wait");
    if (waitEl) waitEl.replaceWith(h("p", { class: "warn", id: "land-advisor-wait" }, "Could not load land comparison."));
    fail(error);
  });
}
function renderLandAdvisor(body) {
  body.append(h("h3", {}, "Lands compared with color symbols"));
  loadLandAdvisor();
  const key = `${state.deckId || ""}|${state.branch || ""}|${state.changeSeq}|${state.cohort}`;
  const found = state.landAdvisor && state.landAdvisor.key === key ? state.landAdvisor : null;
  if (!found) {
    body.append(StudioUI.createBusyView({
      id: "land-advisor-wait",
      title: "Comparing lands and color symbols …",
      stages: [
        { afterSec: 0, text: "Counting mana sources and color symbols in the deck …" },
        { afterSec: 3, text: "Loading cohort comparison figures …" },
      ],
      lines: 2,
      compact: true,
    }).el);
    return;
  }
  const deck = found.data.deck;
  const group = found.data.groups.find((item) => item.cohort === state.cohort);
  const spanText = (entry, digits = 1) => entry ? `${StudioUI.num(entry.median, digits)} (${StudioUI.num(entry.p25, digits)}–${StudioUI.num(entry.p75, digits)})` : "unknown";
  const percent = (value) => value === null || value === undefined ? "no symbols" : `${StudioUI.num(100 * value, 0)} %`;
  const shareSpan = (entry) => entry ? `${StudioUI.num(100 * entry.median, 0)} % (${StudioUI.num(100 * entry.p25, 0)}–${StudioUI.num(100 * entry.p75, 0)})` : "unknown";
  const groupName = cohortName(state.cohort);
  const swatch = (entry) => h("td", {}, h("span", { class: "ms ms-" + entry.colour }, entry.colour), entry.in_identity ? "" : h("span", { class: "muted", title: "This color is outside the commander’s color identity" }, " outside identity"));
  const own = h("div", { class: "table-wrap" }, h("table", { id: "land-advisor" }, h("thead", {}, h("tr", {}, h("th", {}, "Color"), h("th", { class: "num", title: "Color symbols in the costs of nonland cards" }, "Symbols"), h("th", { class: "num", title: "Share of all color symbols" }, "Share"),
    h("th", { class: "num", title: "Lands that can produce this color directly" }, "Direct from lands"), h("th", { class: "num", title: "Fetch lands that can find a land of this color in the deck (calculation assumption, see below)" }, "Via fetch lands"), h("th", { class: "num", title: "Nonland sources" }, "Other"))),
    h("tbody", {}, deck.colours.map((entry) => h("tr", {}, swatch(entry), h("td", { class: "num" }, StudioUI.num(entry.pips, 0)), h("td", { class: "num" }, percent(entry.pip_share)),
      h("td", { class: "num" }, StudioUI.num(entry.land_sources, 0)), h("td", { class: "num" }, entry.search_sources === undefined ? "unknown" : `+${StudioUI.num(entry.search_sources, 0)}`), h("td", { class: "num" }, StudioUI.num(entry.other_sources, 0) + (entry.modal_sources ? ` (+${StudioUI.num(entry.modal_sources, 0)} with a land face)` : "")))))));
  const compare = group ? h("div", { class: "table-wrap" }, h("table", { id: "land-advisor-group" }, h("thead", {}, h("tr", {}, h("th", {}, "Color"), h("th", { class: "num" }, "Symbols"), h("th", { class: "num" }, "Share"), h("th", { class: "num" }, "Lands"))),
    h("tbody", {}, deck.colours.map((entry) => {
      const figures = group.colours[entry.colour];
      return h("tr", {}, swatch(entry), h("td", { class: "num" }, figures ? spanText(figures.pips) : "0"),
        h("td", { class: "num" }, figures ? shareSpan(figures.pip_share) : (Object.keys(group.colours).length ? "0 %" : "unknown")),
        h("td", { class: "num" }, figures ? spanText(figures.land_sources) : "0"));
    })))) : null;
  const landLine = group && group.lands ? `${StudioUI.num(deck.lands, 0)} lands in the deck. Comparison “${groupName}”: median ${spanText(group.lands)} (middle half in parentheses), counted in ${StudioUI.num(group.decks_counted, 0)} decks.` : `${StudioUI.num(deck.lands, 0)} lands in the deck. No comparison figures are available for “${groupName}”.`;
  body.append(h("p", { id: "land-advisor-lands" }, landLine));
  if (group && group.small) body.append(h("p", { class: "pill warn", id: "land-advisor-small" }, `Only ${StudioUI.num(group.decks_counted, 0)} decks in this cohort (under ${StudioUI.num(found.data.small_group, 0)}): comparison figures are uncertain.`));
  body.append(own);
  if (compare) body.append(h("p", { class: "note", id: "land-advisor-group-title" }, `Comparison cohort: ${groupName} (median, middle half in parentheses)`), compare);
  const commanderPips = Object.entries(deck.commander_pips || {});
  body.append(h("p", { id: "land-advisor-commander" }, commanderPips.length ? `Color symbols in the commander’s mana cost: ${commanderPips.map(([colour, count]) => `${colour} ${StudioUI.num(count, 0)}`).join(", ")} (excluded from the deck figures).` : "The commander has no color symbols in its mana cost (excluded from the deck figures)."));
  if (deck.lands_no_mana) body.append(h("p", { class: "note", id: "land-advisor-nomana" }, `Lands that do not produce mana themselves: ${StudioUI.num(deck.lands_no_mana, 0)} (according to card data, e.g. fetch lands). These do not count as direct land sources for any color.`));
  if (deck.lands_search) body.append(h("p", { class: "note", id: "land-advisor-search" }, `Fetch lands: ${StudioUI.num(deck.lands_search, 0)} (identified from rules text), counted once per reachable color under “Via fetch lands.” ${buildServerText(deck.search_assumption)} The cohort comparison counts only direct sources.`));
  if (deck.lands_search_unknown) body.append(h("p", { class: "note warn", id: "land-advisor-search-unknown" }, `Lands with search text whose fetchability cannot be determined: ${StudioUI.num(deck.lands_search_unknown, 0)} (unknown, not counted as zero or as a source).`));
  if (deck.lands_unknown_colours) body.append(h("p", { class: "note", id: "land-advisor-unknown" }, `Lands without data: ${StudioUI.num(deck.lands_unknown_colours, 0)} (no card data about mana produced). Unknown, not counted as zero.`));
  const landCands = found.data.land_candidates || [];
  body.append(h("h4", {}, `Available nonbasic lands in your collection (≥ 20% in “${groupName}”, not in your deck)`));
  if (landCands.length) {
    const candTable = h("div", { class: "table-wrap" }, h("table", { id: "land-advisor-candidates" },
      h("thead", {}, h("tr", {}, h("th", {}, "Land"), h("th", {}, "Colors produced"), h("th", { class: "num" }, "Source decks (n/N)"), h("th", { class: "num" }, "Share"), h("th", { class: "num" }, "Available"), h("th", {}, ""))),
      h("tbody", {}, landCands.map((cand) => {
        const poolCard = state.byId.get(cand.card_id);
        const nameEl = h("span", { class: "nm", onclick: () => { if (poolCard) openCard(poolCard); } }, cand.name);
        if (poolCard) hoverPreview(nameEl, poolCard);
        const colCell = cand.colours === null ? h("span", { class: "muted" }, "unknown")
          : cand.colours.length ? cand.colours.map((c) => h("span", { class: "ms ms-" + c }, c))
          : h("span", { class: "muted" }, "colorless / none");
        return h("tr", { class: cand.small_group ? "low" : "" },
          h("td", {}, nameEl),
          h("td", {}, colCell),
          h("td", { class: "num" }, cand.decks === null ? "unknown" : `${StudioUI.num(cand.decks, 0)}/${StudioUI.num(cand.of, 0)}`),
          h("td", { class: "num" }, cand.share === null ? "unknown" : `${StudioUI.num(100 * cand.share, 0)} %`),
          h("td", { class: "num" }, StudioUI.num(cand.available, 0)),
          h("td", {}, poolCard ? h("button", { class: "small", type: "button", onclick: () => add(poolCard) }, "+") : null));
      }))));
    body.append(candTable);
  } else {
    body.append(h("p", { class: "muted", id: "land-advisor-candidates-empty" }, "No other available nonbasic lands reach 20% in this cohort."));
  }
  const lc = found.data.land_cycles;
  if (lc && Array.isArray(lc.cycles)) {
    body.append(
      h("h4", {}, "Land cycles in color identity (deck and pool)"),
      h("p", { class: "note", id: "land-advisor-cycles-summary" }, `Cycle lands within color identity: ${StudioUI.num(lc.in_deck_total, 0)} / ${StudioUI.num(lc.legal_lands_total, 0)} in deck · ${StudioUI.num(lc.in_pool_extra_total, 0)} / ${StudioUI.num(lc.legal_lands_total, 0)} more available in pool (${StudioUI.num(lc.in_pool_total, 0)} / ${StudioUI.num(lc.legal_lands_total, 0)} in collection). Descriptive inventory counts across ${StudioUI.num(lc.cycles_total, 0)} pinned cycles.`));
    const cycleRows = lc.cycles.map((cycle) => {
      const cardNodes = (cycle.cards || []).map((c) => {
        const poolCard = c.card_id ? state.byId.get(c.card_id) : null;
        const nameEl = h("span", { class: poolCard ? "nm" : "", onclick: () => { if (poolCard) openCard(poolCard); } }, c.name);
        if (poolCard) hoverPreview(nameEl, poolCard);
        const colSpans = (c.colours || []).map((col) => h("span", { class: "ms ms-" + col }, col));
        const pillClass = c.in_deck ? "pill good" : c.in_pool_extra ? "pill" : c.in_pool ? "pill warn" : "pill muted";
        const addBtn = c.in_pool_extra && poolCard && !qty(poolCard.card_id)
          ? h("button", { class: "small", type: "button", onclick: () => add(poolCard) }, "+")
          : null;
        return h("span", { class: "cycle-card-item" }, ...colSpans, " ", nameEl, " ", h("span", { class: pillClass }, buildServerText(c.status)), addBtn ? " " : null, addBtn);
      });
      return h("tr", {},
        h("td", {}, h("b", {}, buildServerText(cycle.label)), h("div", { class: "muted" }, buildServerText(cycle.description))),
        h("td", { class: "num" }, `${StudioUI.num(cycle.in_deck, 0)} / ${StudioUI.num(cycle.total, 0)}`),
        h("td", { class: "num" }, `${StudioUI.num(cycle.in_pool_extra, 0)} / ${StudioUI.num(cycle.total, 0)}`),
        h("td", { class: "num" }, `${StudioUI.num(cycle.in_pool_total, 0)} / ${StudioUI.num(cycle.total, 0)}`),
        h("td", {}, cardNodes.length ? h("div", { class: "chips" }, ...cardNodes) : h("span", { class: "muted" }, "0 / 0 in color identity")));
    });
    body.append(h("div", { class: "table-wrap" }, h("table", { id: "land-advisor-cycles" },
      h("thead", {}, h("tr", {},
        h("th", {}, "Cycle"),
        h("th", { class: "num" }, "In deck (n/N)"),
        h("th", { class: "num" }, "More available in pool (n/N)"),
        h("th", { class: "num" }, "In collection (n/N)"),
        h("th", {}, "Cards in color identity"))),
      h("tbody", {}, cycleRows))));
  }
  body.append(h("p", { class: "note" }, "Observation, not a recommendation. Symbols are counted in nonland mana costs. Hybrid counts for both colors, generic and X are excluded, and both halves of a split card count. The commander’s cost is excluded. Each land counts for each color it produces. Nonland sources (mana rocks, creatures) are shown separately. Comparison: median and middle half of the selected cohort’s source decks."));
}
// Listed combos of the commander against the deck: complete, or one card short. A count
// over the source's list, never a rating; without a stored list the section says so.
function comboLine(combo) {
  return combo.cards.map((name) => name === combo.missing ? `[missing: ${name}]` : name).join(" + ");
}
function renderCombos(body) {
  const combos = state.combos;
  body.append(h("h3", {}, "Combos in deck"));
  if (combos && !(combos.commanders || []).length) {
    body.append(h("p", { class: "muted", id: "combos-empty" }, "Choose a commander. The combo list belongs to a specific commander."));
    return;
  }
  const poolShells = (combos && combos.pool_shells) || [];
  const tplSlots = (combos && combos.template_slots) || [];
  if (!combos || (!combos.listed && !poolShells.length && !tplSlots.length)) {
    body.append(h("p", { class: "muted", id: "combos-empty" }, "No combo list is stored for this commander. This does not mean the deck has no combos."));
    return;
  }
  const names = poolNames();
  const row = (combo) => {
    const known = combo.missing ? names.has(combo.missing.toLowerCase()) : null;
    const card = known ? state.pool.find((item) => item.name.toLowerCase() === combo.missing.toLowerCase()) : null;
    const where = combo.missing === undefined ? null
      : !known ? "not in your collection"
      : card && card.available > 0 ? "in pool, available" : "in pool, no available copy";
    return h("tr", {},
      h("td", {}, comboLine(combo), where === null ? null : h("div", { class: "muted" }, `Missing card: ${where}`)),
      h("td", { class: "num" }, StudioUI.num(combo.num_decks, 0)),
      h("td", {}, card && card.available > 0 && !qty(card.card_id) ? h("button", { class: "small", type: "button", title: `${card.name}: add to deck`, onclick: () => add(card) }, "+") : null));
  };
  const compCands = (combos && combos.completion_candidates) || [];
  if (compCands.length) {
    body.append(
      h("h4", {}, `Combo completion (${StudioUI.num(compCands.length, 0)} free pool cards fill one-card gaps)`),
      h("div", { class: "table-wrap" }, h("table", { id: "combos-completion-assistant" },
        h("thead", {}, h("tr", {},
          h("th", {}, "Available pool card"),
          h("th", { class: "num" }, "Combos completed"),
          h("th", { class: "num" }, "Shells completed"),
          h("th", { class: "num" }, "Max. Spellbook decks"),
          h("th", {}, ""))),
        h("tbody", {}, compCands.slice(0, 15).map((cand) => {
          const pCard = state.byId.get(cand.card_id);
          return h("tr", {},
            h("td", { class: pCard ? "name" : "", onclick: () => { if (pCard) openCard(pCard); } }, cand.name),
            h("td", { class: "num" }, StudioUI.num(cand.completed_combos_count, 0)),
            h("td", { class: "num" }, StudioUI.num(cand.completed_shells_count, 0)),
            h("td", { class: "num" }, StudioUI.num(cand.max_num_decks, 0)),
            h("td", {}, pCard && pCard.available > 0 && !qty(pCard.card_id) ? h("button", { type: "button", class: "small", onclick: () => add(pCard) }, "+") : null));
        }))))
    );
  }
  if (combos.listed) {
    body.append(h("p", {}, `${StudioUI.num(combos.complete.length, 0)} of ${StudioUI.num(combos.listed, 0)} listed combos are complete in the deck, and ${StudioUI.num(combos.one_missing.length, 0)} are missing exactly one card.`));
    if (combos.complete.length) {
      body.append(h("div", { class: "table-wrap" }, h("table", { id: "combos-complete" }, h("thead", {}, h("tr", {}, h("th", {}, "Complete in deck"), h("th", { class: "num" }, "Commander Spellbook global (all commanders)"), h("th", {}, ""))), h("tbody", {}, combos.complete.map(row)))));
    }
    if (combos.one_missing.length) {
      const inPool = [];
      const outsidePool = [];
      for (const combo of combos.one_missing) {
        const known = combo.missing ? names.has(combo.missing.toLowerCase()) : false;
        if (known) inPool.push(combo); else outsidePool.push(combo);
      }
      inPool.sort((a, b) => {
        const ca = state.pool.find((item) => item.name.toLowerCase() === a.missing.toLowerCase());
        const cb = state.pool.find((item) => item.name.toLowerCase() === b.missing.toLowerCase());
        const fa = ca && ca.available > 0 ? 0 : 1;
        const fb = cb && cb.available > 0 ? 0 : 1;
        return fa - fb || b.num_decks - a.num_decks;
      });
      if (inPool.length) {
        body.append(h("div", { class: "table-wrap" }, h("table", { id: "combos-missing" }, h("thead", {}, h("tr", {}, h("th", {}, "Exactly one card missing (in your collection)"), h("th", { class: "num" }, "Commander Spellbook global (all commanders)"), h("th", {}, ""))), h("tbody", {}, inPool.map(row)))));
      }
      if (outsidePool.length) {
        body.append(h("details", { id: "combos-missing-unowned" },
          h("summary", {}, `Missing card is not in your collection (${StudioUI.num(outsidePool.length, 0)} combos)`),
          h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Exactly one card missing (not in your collection)"), h("th", { class: "num" }, "Commander Spellbook global (all commanders)"), h("th", {}, ""))), h("tbody", {}, outsidePool.map(row))))));
      }
    }
    const sources = combos.sources || [];
    body.append(h("p", { class: "note", id: "combos-source" }, sources.length ? `Combo list source: ${sources.map((item) => item.title + (item.snapshot_date ? ` (as of ${item.snapshot_date})` : ` (imported ${item.imported_at.slice(0, 10)})`)).join("; ")}.` : "Combo list source: unknown."));
    body.append(h("p", { class: "note" }, buildServerText(combos.meaning)));
  }
  if (poolShells.length) {
    body.append(h("h4", {}, `Spellbook pool shells (${StudioUI.num(poolShells.length, 0)} complete in the legal pool)`),
      h("div", { class: "table-wrap" }, h("table", { id: "combos-pool-shells" },
        h("thead", {}, h("tr", {}, h("th", {}, "Shell / cards"), h("th", {}, "Deck status"), h("th", {}, "Result"))),
        h("tbody", {}, poolShells.map((sh) => h("tr", {},
          h("td", {}, `#${sh.shell_id}: ${(sh.uses || []).join(" + ")}`),
          h("td", {}, sh.complete_in_deck ? h("span", { class: "pill good" }, "complete")
            : (sh.missing_from_deck || []).map((name) => {
              const info = (sh.available_missing || {})[name];
              const card = info && info.card_id ? state.byId.get(info.card_id) : null;
              return h("span", { class: "inline-item mr-2" }, `missing: ${name}`, card && info.available > 0 && !qty(card.card_id) ? h("button", { type: "button", class: "small ml-1", onclick: () => add(card) }, "+") : null);
            })),
          h("td", {}, (sh.produces || []).slice(0, 3).join("; ") || "–")))))));
  }
  if (tplSlots.length) {
    const shownTpl = tplSlots.slice(0, 30);
    const formatN = (obj) => obj && obj.hits !== null && obj.hits !== undefined ? `${StudioUI.num(obj.hits, 0)}/${StudioUI.num(obj.total, 0)}` : `unknown (N=${obj && obj.total !== undefined ? StudioUI.num(obj.total, 0) : "?"})`;
    const tplRows = [];
    for (const sh of shownTpl) {
      for (const slot of sh.slots || []) {
        const concrete = (sh.uses || []).map((u) => (sh.in_deck || []).includes(u) ? u : `[missing: ${u}]`).join(" + ");
        const statusEl = slot.status === "UNKNOWN"
          ? h("span", { class: "pill warn", title: slot.reason || "Query cannot be evaluated offline" }, "Fulfillment unknown")
          : slot.fulfilled_in_deck ? h("span", { class: "pill good", title: slot.partially_checked ? "Commander or zone condition not checked" : "" }, slot.partially_checked ? "Met in deck (only the text query was checked)" : "Met in deck")
          : h("span", { class: "pill" }, `In deck < ${StudioUI.num(slot.quantity, 0)}`);
        const matchesEl = slot.status === "OK" && slot.matches_in_pool && slot.matches_in_pool.length
          ? h("details", {}, h("summary", {}, `${StudioUI.num(slot.matches_in_pool_total, 0)} pool matches`),
            h("div", {}, slot.matches_in_pool.slice(0, 10).map((m) => {
              const card = state.byId.get(m.card_id);
              return h("span", { class: "inline-item mr-2" },
                m.name,
                card && !m.in_deck && m.available > 0 && !qty(card.card_id)
                  ? h("button", { type: "button", class: "small ml-1", onclick: () => add(card) }, "+") : null);
            })))
          : null;
        tplRows.push(h("tr", {},
          h("td", {}, `#${sh.shell_id}: ${concrete}`, h("div", { class: "muted" }, `${slot.name} (×${StudioUI.num(slot.quantity, 0)})`)),
          h("td", {}, statusEl, slot.scryfall_query ? h("div", { class: "muted" }, slot.scryfall_query) : null, matchesEl),
          h("td", { class: "num" }, formatN(slot.deck)),
          h("td", { class: "num" }, formatN(slot.pool)),
          h("td", { class: "num" }, formatN(slot.collection))));
      }
    }
    body.append(h("h4", {}, `Combo template slots (#1417 · ${StudioUI.num(tplSlots.length, 0)} shells in the pool)`),
      h("div", { class: "table-wrap" }, h("table", { id: "combos-template-slots" },
        h("thead", {}, h("tr", {}, h("th", {}, "Shell and template slot"), h("th", {}, "Status and matches"), h("th", { class: "num" }, "Deck (n/N)"), h("th", { class: "num" }, "Pool (n/N)"), h("th", { class: "num" }, "Collection (n/N)"))),
        h("tbody", {}, tplRows))),
      h("p", { class: "note" }, "Template queries are evaluated offline against stored card data. Missing or unsupported query operators are shown as “Fulfillment unknown,” never as zero."));
  }
}
// Display-only translations of the BUILD API's legacy copy. Keep the structured
// statuses, diagnostics, deck names, card names, and stored user text unchanged.
const BUILD_SERVER_COPY = {
  "Stand gespeichert; der Entwurf konnte nicht verworfen werden. Verwirf ihn bitte von Hand oder lade neu.": "Revision saved, but the draft could not be discarded. Discard it manually or reload.",
  "Die Engine würde dieses Deck nicht annehmen": "The engine would not accept this deck",
  "nicht geprüft: Voraussetzung nicht erfüllt": "Not checked: prerequisite not met",
  "nicht geprüft: Deck-Aufbau nicht prüfbar": "Not checked: deck construction could not be checked",
  "nicht geprüft: Engine nicht bereitgestellt": "Not checked: engine not set up",
  "nicht geprüft: Kartenliste der Engine nicht lesbar": "Not checked: engine card list unavailable",
  "Die Prüfung der Engine findet nichts": "No issues found in the engine check",
  "Das Deck hat keinen Commander.": "The deck has no commander.",
  "Das Deck hat mehr als zwei Commander.": "The deck has more than two commanders.",
  "Der Startbefehl der Engine ist nicht lesbar.": "The engine launch command cannot be read.",
  "Java ist nicht installiert (Java 17 oder neuer).": "Java is not installed (Java 17 or newer).",
  "Die Java-Version ist nicht lesbar.": "The Java version cannot be read.",
  "Die Prüfsumme passt nicht zum Inhalt.": "The checksum does not match the deck contents.",
  "Eine Karte außer Standardländern ist mehrfach im Deck.": "A card other than a basic land appears more than once in the deck.",
  "Mindestens eine Karte liegt außerhalb der Farbidentität des Commanders.": "At least one card is outside the commander’s color identity.",
  "Für mindestens eine Karte kennt der Spielstarter keine Farbidentität.": "The game launcher has no color identity for at least one card.",
  "Das Deck hat nicht genau 100 Karten; die Prüfung des Starters ist nicht möglich.": "The deck does not have exactly 100 cards, so the launcher cannot check it.",
  "Der Spielstarter lehnt das Deck ab.": "The game launcher rejects the deck.",
  "Geprüft wird, was der Spielstarter vor einer Partie prüft: Prüfsumme, Einzelkarten-Regel und Farbidentität sowie die Karten, die die Engine nicht laden kann. Es wird keine Partie gestartet. Den Deck-Import selbst macht XMage erst beim Spielstart. „Bestanden“ gilt nur, wenn alle drei Teile wirklich gelaufen sind und nichts fanden: der Deck-Aufbau, die Kartenliste und eine vorhandene Engine.": "This checks what the game launcher checks before a game: the checksum, singleton rule, color identity, and cards the engine cannot load. No game starts. XMage imports the deck only when a game starts. A pass requires all three checks to run without issues: deck construction, the card list, and whether an engine is set up.",
  "1 oder 2 Commander sind erforderlich": "One or two commanders are required",
  "Mindestens 1 Strategie-Paket ist erforderlich": "At least one strategy package is required",
  "gespeichertes Universum": "saved deck universe",
  "im Deck": "In deck",
  "im Pool (frei)": "In pool (available)",
  "im Pool (0 frei)": "In pool (0 available)",
  "nicht in Sammlung": "Not in collection",
  "Fetchländer": "Fetch lands",
  "Zweifarbige Suchländer für Standardland-Typen": "Two-color fetch lands that search for basic land types",
  "Shockländer": "Shock lands",
  "Zweifarbige Länder mit zwei Standardland-Typen (2 Lebenspunkte für ungetappt)": "Two-color lands with two basic land types (pay 2 life to enter untapped)",
  "ABUR-Dualländer": "ABUR dual lands",
  "Klassische zweifarbige Länder mit zwei Standardland-Typen ohne Nachteil": "Classic two-color lands with two basic land types and no drawback",
  "Battlebond-/Zuschauerländer": "Battlebond lands",
  "Zweifarbige Länder, die ab zwei oder mehr Gegnern ungetappt ins Spiel kommen": "Two-color lands that enter untapped with two or more opponents",
  "Slowländer": "Slow lands",
  "Zweifarbige Länder, die ab zwei anderen Ländern ungetappt ins Spiel kommen": "Two-color lands that enter untapped with two or more other lands",
  "Fastländer": "Fast lands",
  "Zweifarbige Länder, die bei höchstens zwei anderen Ländern ungetappt ins Spiel kommen": "Two-color lands that enter untapped with no more than two other lands",
  "Painländer": "Pain lands",
  "Zweifarbige Länder für farbloses Mana oder farbiges Mana gegen 1 Lebenspunkt": "Two-color lands that produce colorless mana or colored mana for 1 life",
  "Checkländer": "Check lands",
  "Zweifarbige Länder, die bei passendem Standardland-Typ ungetappt ins Spiel kommen": "Two-color lands that enter untapped with a matching basic land type",
  "Filterländer (Shadowmoor/Eventide)": "Filter lands (Shadowmoor/Eventide)",
  "Zweifarbige Hybrid-Filterländer": "Two-color hybrid filter lands",
  "Pathway-Länder (MDFC)": "Pathways (MDFCs)",
  "Modale doppelseitige Einzelfarbländer": "Modal double-faced lands with one color per face",
  "Horizon-Länder": "Horizon lands",
  "Zweifarbige Länder mit Lebenspunkt-Bezahlung und Kartenzieh-Opferfähigkeit": "Two-color lands with a life payment and an ability to sacrifice the land to draw a card",
  "Surveil-Länder": "Surveil lands",
  "Zweifarbige Länder mit zwei Standardland-Typen und Überwachen 1 beim Eintritt": "Two-color lands with two basic land types and surveil 1 on entry",
  "Triome / Dreifarbländer": "Triomes / three-color lands",
  "Dreifarbige Länder mit drei Standardland-Typen und Umwandlung (Ikoria & New Capenna)": "Three-color lands with three basic land types and cycling (Ikoria and New Capenna)",
  "Verge-Länder": "Verge lands",
  "Zweifarbige Länder mit einer Grundfarbe und bedingter Zweitfarbe über Standardland-Typen": "Two-color lands with one unconditional color and a second color conditional on a basic land type",
  "Rechenannahme, kein Regelurteil: ein Suchland zählt in „mit Suchland“ als Quelle jeder Farbe, die ein zu seiner Suche passendes Land im Deck direkt erzeugt (passend nach Typzeile: Standard-Obertyp und Standardland-Typen, nie nach Namen), und im gemeinsamen Ereignis wie ein mehrfarbiges Land als ein Land. Angenommen wird, dass ein passendes Land noch in der Bibliothek liegt. Nicht abgebildet: getappter Eintritt, Lebenspunkte (Fetchländer), Aktivierungskosten (etwa {1} der Panoramen) und dass manche Suchländer zwei Länder holen. Ländersuche durch Zauber (Rampe) ist nicht Teil der Zählung.": "Calculation assumption, not a rules ruling: under “Via fetch lands,” a fetch land counts as a source for each color a matching land can directly produce and counts as one land in the combined calculation. Matches use the type line (basic supertype and basic land types), not names. A matching land is assumed to remain in the library. Entering tapped, life payments, activation costs (such as {1} for Panoramas), and searches for two lands are not modeled. Land-search spells (ramp) are not counted.",
  "Vergleich mit der Kombo-Liste der Quelle für diesen Commander. Gezählt wird nur, was die Quelle listet; eine nicht gelistete Kombo ist hier unbekannt. Die Deckzahl ist die Zahl der Decks, in denen die Quelle die Kombo gezählt hat. Keine Bewertung.": "Comparison with the source’s combo list for this commander. Only listed combos are counted; an unlisted combo is unknown here. The deck count is the number of decks in which the source counted the combo. This is not a rating.",
  "Karte nicht im lokalen Store gefunden": "Card not found in the local store",
  "Kein Oracle-Text im lokalen Scryfall-Snapshot hinterlegt": "No Oracle text stored in the local Scryfall snapshot",
  "Oracle-Text erwähnt Token-Erzeugung, aber keine Token-Verknüpfung (all_parts) im lokalen Scryfall-Snapshot": "Oracle text mentions token creation, but the local Scryfall snapshot has no token link (all_parts)",
  "Häufigkeit unbekannt": "Usage unknown",
  "globaler Anteil unbekannt": "Global share unknown",
};
const BUILD_SERVER_PATTERNS = [
  [/^Das Deck hat (\d+) statt 100 Karten\.$/, "The deck has $1 cards instead of 100."],
  [/^Das Startprogramm der Engine ist nicht vorhanden: (.+)$/, "Engine launcher not found: $1"],
  [/^Die Engine-Datei (?:fehlt|ist nicht vorhanden): (.+)$/, "Engine file not found: $1"],
  [/^Java ist zu alt: Version (\d+), nötig ist (\d+)\.$/, "Java $1 is installed; Java $2 or newer is required."],
  [/^Teilmenge: nur Decks mit (.+) \((\d+) Decks durch den Kartenfilter ausgeschlossen\)$/, "Subset: only decks with $1 ($2 decks excluded by the card filter)"],
  [/^(\d+) lokale Decklisten \(mindestens (\d+) nötig\)$/, "$1 local deck lists (at least $2 required)"],
  [/^gezählte Decklisten passend zum Bracket-Signal \((.+)\), größter Nenner$/, "counted deck lists matching the bracket signal ($1), with the largest denominator"],
  [/^gezählte Decklisten mit dem größten Nenner \(kein Universum zum Bracket-Signal\)$/, "counted deck lists with the largest denominator (no universe matches the bracket signal)"],
  [/^zu dünn: (\d+) von (\d+) Decks \(Minimum (\d+)\)$/, "Small sample: $1 of $2 decks (minimum $3)"],
  [/^Deterministisch, in dieser Reihenfolge: \(1\) bekannter Wert vor unbekanntem; \(2\) (Lift|Anzahl Quelldecks) in der gewählten Gruppe, (absteigend|aufsteigend); \(3\) mehr gemeinsame Rollen; \(4\) kleinerer Mana-Wert-Abstand zur Zielkarte; \(5\) Name; \(6\) Karten-ID\. Markierungen, die Spalten all\/tuned und frühere Revisionen ändern die Reihenfolge nicht\.$/,
    (match, metric, direction) => `Sort order: (1) known values before unknown; (2) ${metric === "Lift" ? "lift" : "source deck count"} in the selected cohort, ${direction === "absteigend" ? "descending" : "ascending"}; (3) more shared roles; (4) mana value closer to the target card; (5) name; (6) card ID. Marks, the all/tuned columns, and prior revisions do not affect the order.`],
];
function buildServerText(text) {
  if (!text) return "";
  if (Object.hasOwn(BUILD_SERVER_COPY, text)) return BUILD_SERVER_COPY[text];
  for (const [pattern, english] of BUILD_SERVER_PATTERNS) {
    if (pattern.test(text)) return text.replace(pattern, english);
  }
  return text;
}
const BUILD_ISSUE_PATTERNS = {
  deck_size: [/^(\d+) Karten \(ein Commander-Deck hat (\d+)\)$/, "$1 cards (a Commander deck has $2)"],
  commander_type: [/^(.+): Typzeile ist nicht legendär; die Commander-Eignung entscheidet der Regelkern$/, "$1: type line is not legendary; the rules engine decides commander eligibility"],
  color_identity: [/^(.+): außerhalb der Farbidentität des Commanders$/, "$1: outside the commander’s color identity"],
  singleton: [/^(.+): (\d+) Kopien im Deck$/, "$1: $2 copies in the deck"],
  legality_unknown: [/^(.+): Commander-Legalität unbekannt$/, "$1: Commander legality unknown"],
  not_legal: [/^(.+): in Commander nicht legal$/, "$1: not legal in Commander"],
  not_owned: [/^(.+): nicht in deiner Sammlung$/, "$1: not in your collection"],
  not_available: [/^(.+): (\d+) benötigt, (\d+) frei(?: \((\d+) reserviert\))?$/, (match, name, needed, available, reserved) => `${name}: ${needed} needed, ${available} available${reserved ? ` (${reserved} reserved)` : ""}`],
  core_module_count: [/^(\d+) Kern-Module gewählt \(genau 1 Kern-Modul ist erforderlich\)$/, "$1 core modules selected (exactly one is required)"],
  duplicate_across_modules: [/^(.+): mehrfach in Modulen \((.+)\) — Kollision wird nicht still zusammengeführt$/, "$1: appears in multiple modules ($2) — overlapping cards are not merged silently"],
};
function buildIssueText(issue) {
  const match = /^(.*) \[Modul: (.*)\]$/s.exec(issue.message);
  const main = match ? match[1] : issue.message;
  const entry = Object.hasOwn(BUILD_ISSUE_PATTERNS, issue.code) ? BUILD_ISSUE_PATTERNS[issue.code] : null;
  const sentence = entry && entry[0].test(main) ? main.replace(...entry) : buildServerText(main);
  return match ? `${sentence} [Module: ${match[2]}]` : sentence;
}

const ENGINE_STATUS = { PASS: ["good", "passed"], FAIL: ["bad", "failed"], UNKNOWN: ["warn", "not checked"] };
async function runEngineCheck() {
  const seq = state.changeSeq;
  state.engineCheck = { busy: true };
  renderDeck();
  try {
    const result = await api("/api/engine-check", "POST", { cards: entries(), owned_only: true });
    state.engineCheck = { result, seq };
  } catch (error) { state.engineCheck = null; fail(error); }
  renderDeck();
}
function renderEngineCheck(body) {
  const check = state.engineCheck;
  const box = h("section", { id: "engine-check" }, h("h3", {}, "Engine check"));
  body.append(box);
  box.append(h("button", { type: "button", id: "engine-check-run", disabled: !!(check && check.busy), onclick: runEngineCheck }, check && check.busy ? "Checking …" : "Check against engine card list"));
  if (!check || check.busy) {
    box.append(h("p", { class: "note" }, "Checks the same deck requirements as the game launcher, compares the deck with the stored engine card list, and checks for Java and the bridge file. It does not query the live engine or start a game. The engine imports the deck only when a game starts."));
    return;
  }
  const result = check.result;
  const [tone, word] = ENGINE_STATUS[result.status] || ["warn", "not checked"];
  box.append(h("p", { class: "pill " + tone, id: "engine-check-status" }, result.status === "UNKNOWN" ? buildServerText(result.headline) : `${word}: ${buildServerText(result.headline)}`));
  if (check.seq !== state.changeSeq) box.append(h("p", { class: "note", id: "engine-check-stale" }, "The deck changed after this check. Run it again."));
  if (!result.engine_ready) box.append(h("p", { class: "note" }, `The engine is not set up on this computer. A deck without reported issues has not been verified. ${buildServerText(result.engine_reason)}`));
  const construction = result.construction;
  if (result.precondition_failures.length) box.append(h("div", { class: "issue error", id: "engine-check-preconditions" }, h("b", {}, "Prerequisite not met"), h("div", {}, result.precondition_failures.map(buildServerText).join(" ")), h("div", {}, "The game launcher cannot check this deck until this is resolved.")));
  if (construction.status === "FAIL") box.append(h("div", { class: "issue error" }, h("b", {}, "Deck construction"), h("div", {}, buildServerText(construction.text))));
  else if (construction.status === "NOT_CHECKED") { if (!result.precondition_failures.length) box.append(h("div", { class: "issue warning" }, h("b", {}, "Deck construction not checked"), h("div", {}, buildServerText(construction.text)))); }
  else box.append(h("p", {}, "Deck construction (checksum, singleton, color identity): no issues found."));
  if (!result.cards_consulted) box.append(h("div", { class: "issue warning" }, h("b", {}, "Engine card list unavailable"), h("div", {}, "It is unknown which cards the engine cannot load.")));
  if (result.unsupported_by_engine.length) box.append(h("div", { class: "issue error" }, h("b", {}, "The engine cannot load these cards"), h("div", {}, result.unsupported_by_engine.join(", "))));
  if (result.unknown_to_pilots.length) box.append(h("div", { class: "issue error" }, h("b", {}, "The AI pilot’s card knowledge is missing these cards"), h("div", {}, result.unknown_to_pilots.join(", "))));
  box.append(h("p", { class: "note" }, buildServerText(result.meaning)));
}
function renderCheck(body) {
  body.append(h("h3", {}, "Data check (stored facts)"));
  if (!state.issues.length) { body.append(h("p", {}, "No issues found in the data check.")); }
  for (const issue of state.issues) {
    body.append(h("div", { class: "issue " + issue.severity }, h("b", {}, ISSUE_NAMES[issue.code] || issue.code), h("div", {}, buildIssueText(issue))));
  }
  body.append(h("p", { class: "note" }, "This check uses stored card data: 100 cards, commander, color identity, singleton rule, legality, ownership, and available copies. Only the rules engine’s check is authoritative for play."));
  renderEngineCheck(body);
  const currentCards = [...state.commanderIds.map((id) => state.byId.get(id)), ...deckCards()].filter(Boolean);
  const notReady = currentCards.filter((card) => card.sim_status && card.sim_status !== "OK");
  body.append(h("h3", {}, "Simulation readiness"));
  if (!notReady.length) {
    body.append(h("p", {}, `All ${StudioUI.num(currentCards.length, 0)} unique cards in the current deck have XMage card facts and pilot knowledge (OK).`));
  } else {
    body.append(h("p", {}, `${StudioUI.num(notReady.length, 0)} cards in the current deck are not fully covered by the simulator prefilter:`),
      h("div", {}, notReady.map((card) => h("div", { class: "issue warning" },
        h("b", { title: card.sim_status }, StudioUI.simStatusLabel(card.sim_status)),
        h("div", {}, `${card.name}: ${StudioUI.simStatusLabel(card.sim_status)}.`)))));
  }
}
function span(entry) { return entry ? `${StudioUI.numFlex(entry.median)} (${StudioUI.numFlex(entry.p25)} to ${StudioUI.numFlex(entry.p75)})` : "unknown"; }
function renderCompare(body) {
  body.append(deckFilterControl());
  const shape = state.shape || {};
  const visibleShapes = state.shapes.filter((row) => !isRedundantCohort(row.cohort));
  const table = h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Cohort"), h("th", { class: "num" }, "Decks"), h("th", { class: "num" }, "Lands"), h("th", { class: "num" }, "Creatures"), h("th", { class: "num" }, "Avg. mana value"))),
    h("tbody", {}, h("tr", {}, h("td", {}, h("b", {}, "Your deck")), h("td", {}), h("td", { class: "num" }, shape.lands == null ? "" : StudioUI.num(shape.lands, 0)), h("td", { class: "num" }, shape.creatures == null ? "" : StudioUI.num(shape.creatures, 0)), h("td", { class: "num" }, shape.mana_value == null ? "" : StudioUI.num(shape.mana_value, 2))),
      visibleShapes.map((row) => h("tr", { class: row.decks < state.small ? "low" : "" }, h("td", {}, cohortName(row.cohort)), h("td", { class: "num" }, row.decks_counted === row.decks ? StudioUI.num(row.decks, 0) : `${StudioUI.num(row.decks_counted, 0)} of ${StudioUI.num(row.decks, 0)}`),
        h("td", { class: "num" }, span(row.lands)), h("td", { class: "num" }, span(row.creatures)), h("td", { class: "num" }, span(row.mana_value)))))));
  body.append(h("h3", {}, "Deck composition compared"), table, h("p", { class: "note" }, "Median and middle half of the source decks. Yellow: fewer than 30 decks, high uncertainty. Lands are counted by front face."));
  const auditSlot = h("div", { id: "corpus-audit-slot" });
  body.append(auditSlot);
  if (typeof mountCorpusAudit === "function") mountCorpusAudit(auditSlot, { h, api, cohortName, commander: StudioCommander.current });
  const scope = activeScope();
  const counted = !scope && !state.subset && state.countedUniverse && !(state.cohorts[state.cohort] || 0);
  const name = (scope ? scope.label : counted ? countedName() : cohortName(state.cohort)) + (state.subset ? `, ${state.subset.info.label}` : "");
  if (!sourceDecks()) { body.append(emptyDecks("Often and rarely played")); return; }
  // Only cards with a known count are ranked; a card without a count is not "rarely played".
  const candidates = state.pool.filter((card) => !qty(card.card_id) && !state.commanderIds.includes(card.card_id) && card.available > 0 && !card.excluded && !card.basic && displayFreq(card).hits !== null && displayFreq(card).hits > 0)
    .sort((a, b) => displayFreq(b).hits - displayFreq(a).hits || a.name.localeCompare(b.name)).slice(0, 20);
  // Ascending by hits, but a card with unknown hits (no count, or a filter card) is not "rarely
  // played": it sorts last and is labelled unknown by displayFreqText.
  const byRarity = (a, b) => {
    const x = displayFreq(a).hits, y = displayFreq(b).hits;
    if (x === null && y === null) return a.name.localeCompare(b.name);
    if (x === null) return 1;
    if (y === null) return -1;
    return x - y;
  };
  const rare = deckCards().filter((card) => !card.basic).sort(byRarity).slice(0, 20);
  const listing = (cards, withAdd) => h("div", {}, cards.map((card) => {
    const label = h("span", { class: "nm", onclick: () => openCard(card) }, card.name); hoverPreview(label, card);
    return h("div", { class: "row" }, label, h("span", { class: "muted" }, displayFreqText(card)),
      withAdd ? h("button", { class: "small", type: "button", onclick: () => add(card) }, "+") : h("button", { class: "small", type: "button", onclick: () => remove(card) }, "−"));
  }));
  body.append(h("h3", {}, `Often played (${name}), available in your collection, not in the deck`), candidates.length ? listing(candidates, true) : h("p", { class: "muted" }, "No available cards with known usage."),
    h("h3", {}, `In deck, rarely played (${name})`), listing(rare, false),
    h("p", { class: "note" }, "Usage shows what others play, not what is stronger. Unknown values appear at the end of “Rarely played”; unknown does not mean rare."),
    ...(state.universeInfo && state.universeInfo.subset_note ? [h("p", { class: "note" }, buildServerText(state.universeInfo.subset_note))] : []));
}
// The base of the variant diff: the previous revision of this variant, else the latest
// revision of the main variant. Never the revision that is open itself.
async function diffCandidates() {
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  const branches = deck ? deck.branches : [];
  const options = [];
  let historyRows = null;
  try {
    const rows = await api(`/api/decks/${encodeURIComponent(state.deckId)}/history`);
    historyRows = rows;
    const current = rows.find((row) => row.revision_id === state.baseRevision);
    if (current && current.parent_revision_id) options.push({ rev: current.parent_revision_id, label: `Previous revision of variant ${state.branch}` });
  } catch (error) { /* without history only the variants are offered */ }
  try {
    const baseResp = await api(`/api/diff-baselines?${StudioCommander.query}`);
    for (const item of baseResp.baselines || []) {
      options.push({ rev: item.revision_id, label: item.label });
    }
  } catch (error) { /* optional repo baselines */ }
  const main = branches.find((item) => item.branch === "main");
  if (state.branch !== "main" && main) options.push({ rev: main.revision_id, label: "Latest revision of the main variant" });
  for (const item of branches) if (item.revision_id !== state.baseRevision || state.dirty) options.push({ rev: item.revision_id, label: `Variant ${item.branch} (current saved revision)` });
  if (historyRows) {
    for (const row of historyRows) options.push({ rev: row.revision_id, label: `Saved revision ${row.created_at ? row.created_at.slice(0, 16).replace("T", " ") : ""}${row.note ? " – " + row.note : ""}` });
  }
  for (const other of state.decks) {
    if (other.deck_id === state.deckId) continue;
    for (const item of other.branches || []) options.push({ rev: item.revision_id, label: `Other deck: ${other.name || other.deck_id} (${item.branch})` });
  }
  const seen = new Set();
  return options.filter((item) => !seen.has(item.rev) && seen.add(item.rev) && (item.rev !== state.baseRevision || state.dirty));
}
async function renderDiff(body) {
  const token = state.renderToken;
  const options = await diffCandidates();
  if (token !== state.renderToken) return;
  if (!options.length) {
    body.append(h("div", { class: "empty", id: "no-diff" }, h("b", {}, "Nothing to compare"),
      "This variant has no earlier revision and no other variants exist. Save a revision or choose “New variant” to create a second one."));
    return;
  }
  if (!options.some((item) => item.rev === state.diffBaseRev)) state.diffBaseRev = options[0].rev;
  const select = h("select", {
    id: "diff-base",
    onchange: async (event) => {
      state.diffBaseRev = event.target.value;
      state.diffData = null;
      renderDeck();
    },
  }, ...options.map((item) => h("option", { value: item.rev, selected: item.rev === state.diffBaseRev }, `${item.label} (${item.rev.slice(0, 20)})`)));
  const testVariantDisabled = state.dirty || !state.baseRevision || !state.diffBaseRev || state.diffBaseRev === state.baseRevision;
  const testVariantBtn = h("button", {
    type: "button",
    class: "small",
    disabled: testVariantDisabled,
    title: state.dirty
      ? "Save the draft as a revision first"
      : (state.diffBaseRev === state.baseRevision ? "Base and variant must be different revisions" : "Use this comparison to prefill the paired comparison dialog"),
    onclick: () => openPairedWithPreset(state.diffBaseRev, state.baseRevision),
  }, "Test as variant");
  body.append(h("div", { class: "actions" }, h("label", {}, "Baseline: ", select), testVariantBtn));
  const box = h("div", {}, h("p", { class: "muted" }, "Calculating differences …"));
  body.append(box);
  try {
    const diff = await api("/api/diff", "POST", { base_revision_id: state.diffBaseRev, cards: entries(), cohort: state.cohort });
    box.replaceChildren();
    box.append(h("p", {}, `Added: +${StudioUI.num(diff.added_slots, 0)} Slots (${StudioUI.num(diff.added.length, 0)} cards) · Removed: −${StudioUI.num(diff.removed_slots, 0)} Slots (${StudioUI.num(diff.removed.length, 0)} cards)`));
    const bs = diff.base_shape || {}, ts = diff.target_shape || {};
    const shapeTable = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Metric"), h("th", { class: "num" }, "Baseline"), h("th", { class: "num" }, "Current"), h("th", { class: "num" }, "Delta"))),
      h("tbody", {},
        [["Lands", bs.lands ?? 0, ts.lands ?? 0], ["Creatures", bs.creatures ?? 0, ts.creatures ?? 0], ["Nonlands", bs.nonland ?? 0, ts.nonland ?? 0]].map(([label, bVal, tVal]) =>
          h("tr", {}, h("td", {}, label), h("td", { class: "num" }, StudioUI.num(bVal, 0)), h("td", { class: "num" }, StudioUI.num(tVal, 0)), h("td", { class: "num" }, (tVal - bVal > 0 ? "+" : "") + StudioUI.num(tVal - bVal, 0)))),
        h("tr", {}, h("td", {}, "Avg. mana value"), h("td", { class: "num" }, bs.mana_value == null ? "–" : StudioUI.num(bs.mana_value, 2)), h("td", { class: "num" }, ts.mana_value == null ? "–" : StudioUI.num(ts.mana_value, 2)),
          h("td", { class: "num" }, bs.mana_value !== null && ts.mana_value !== null ? ((ts.mana_value - bs.mana_value >= 0 ? "+" : "") + StudioUI.num(ts.mana_value - bs.mana_value, 2)) : "–")))));
    box.append(h("h3", {}, "Composition change"), shapeTable);
    const bdp = bs.draw_probabilities && bs.draw_probabilities.opening_7 ? bs.draw_probabilities : null;
    const tdp = ts.draw_probabilities && ts.draw_probabilities.opening_7 ? ts.draw_probabilities : null;
    if (bdp && tdp) {
      const pct = (v) => (v === null || v === undefined ? "–" : StudioUI.pct(v, 1));
      const dpDelta = (bVal, tVal) => (bVal === null || tVal === null || bVal === undefined || tVal === undefined ? "–" : ((tVal - bVal >= 0 ? "+" : "") + StudioUI.pct(tVal - bVal, 1)));
      const probDiffTable = h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Land draw window"), h("th", { class: "num" }, "Baseline"), h("th", { class: "num" }, "Current"), h("th", { class: "num" }, "Delta"))),
        h("tbody", {},
          [["Opening hand: ≥ 3 lands (7)", bdp.opening_7.at_least_3_lands, tdp.opening_7.at_least_3_lands],
           ["Opening hand: 3–4 lands (7)", bdp.opening_7.between_3_and_4_lands, tdp.opening_7.between_3_and_4_lands],
           ["By turn 4: ≥ 4 lands (10)", bdp.turn_4_draw_10.at_least_4_lands, tdp.turn_4_draw_10.at_least_4_lands]].map(([label, bV, tV]) =>
            h("tr", {}, h("td", {}, label), h("td", { class: "num" }, pct(bV)), h("td", { class: "num" }, pct(tV)), h("td", { class: "num" }, dpDelta(bV, tV)))))));
      box.append(h("h3", {}, "Change in land draw probabilities"), probDiffTable);
    }
    if (diff.role_deltas && Object.keys(diff.role_deltas).length) {
      const roleRows = Object.entries(diff.role_deltas).sort((a, b) => roleName(a[0]).localeCompare(roleName(b[0])));
      const roleDiffTable = h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Role (Tagger)"), h("th", { class: "num" }, "Baseline"), h("th", { class: "num" }, "Current"), h("th", { class: "num" }, "Delta"))),
        h("tbody", {}, roleRows.map(([rKey, vals]) => h("tr", {},
          h("td", {}, roleName(rKey)),
          h("td", { class: "num" }, StudioUI.num(vals.base, 0)),
          h("td", { class: "num" }, StudioUI.num(vals.target, 0)),
          h("td", { class: "num" }, (vals.delta > 0 ? "+" : "") + StudioUI.num(vals.delta, 0)))))));
      box.append(h("h3", {}, "Role changes"), roleDiffTable);
    }
    box.append(...diffImpactNodes(h, diff, {
      cohortLabel: cohortName(state.cohort), roleName,
      open: (cardId) => { const c = state.byId.get(cardId); if (c) openCard(c); },
    }));
    const seriesData = await deckSeriesLoad(api, state.deckId);
    if (token !== state.renderToken) return;
    box.append(deckSeriesDiffEvidence(buildSeriesH, seriesData, state.diffBaseRev, state.dirty ? null : state.baseRevision));
  } catch (error) {
    box.replaceChildren(h("p", { class: "muted" }, "Could not read differences: " + StudioUI.englishError(error)));
  }
}
// BEGIN batch-interim (#1828): pure text and rate helpers, no DOM; the tests slice this block.
// The interim of a running or stopped series is descriptive: the figures come from the server
// (games finished so far, Wilson interval of the shared aggregation); nothing here is a decision.
const BATCH_PACE_MIN_SECONDS = 10; // a start time of one second resolution says nothing below this
function batchKnown(v) {
  return v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
}
// Games per hour and the time left, over the games this run played since its own start. Anything
// that is missing, not yet measurable or not plausible is null (shown as "unbekannt"), never 0.
function batchPaceEta(b) {
  const none = { perHour: null, etaSeconds: null, done: null, seconds: null };
  if (!b || !b.run_started_at || !b.observed_at) return none;
  if (!batchKnown(b.games_played) || !batchKnown(b.games_played_at_run_start) || !batchKnown(b.games_planned)) return none;
  const seconds = (Date.parse(b.observed_at) - Date.parse(b.run_started_at)) / 1000;
  const done = Number(b.games_played) - Number(b.games_played_at_run_start);
  if (!Number.isFinite(seconds) || seconds < BATCH_PACE_MIN_SECONDS || !(done >= 1)) return none;
  const perSecond = done / seconds;
  // games that failed are not played again in this run: they are no games left.
  // When run_seeds_planned is present (#1828 resumed ETA), count against this run's scheduled seeds
  // so previously-failed re-queued seeds are never subtracted from remaining work.
  const failedRaw = b.interim_summary && batchKnown(b.interim_summary.games_failed) ? b.interim_summary.games_failed : b.games_failed;
  if (!batchKnown(failedRaw)) return none;
  const left = batchKnown(b.run_seeds_planned)
    ? Math.max(0, Number(b.run_seeds_planned) - done - Number(failedRaw))
    : Math.max(0, Number(b.games_planned) - Number(b.games_played) - Number(failedRaw));
  return { perHour: perSecond * 3600, etaSeconds: left / perSecond, done, seconds };
}
// The heading of the result box: a stopped series is a partial result, also when the page reads its
// saved record after a restart (that record has no live-only keys, so the status decides).
function batchSummaryTitle(b) {
  return b && b.status === "cancelled" ? "Teilergebnis der Serie (abgebrochen)" : "Ergebnis der Serie";
}
function batchDurationText(seconds) {
  if (!batchKnown(seconds)) return "unbekannt";
  const minutes = Math.round(Number(seconds) / 60);
  if (minutes < 1) return "weniger als 1 Minute";
  if (minutes < 60) return `etwa ${StudioUI.num(minutes, 0)} Min.`;
  return `etwa ${StudioUI.num(Math.floor(minutes / 60), 0)} Std. ${StudioUI.num(minutes % 60, 0)} Min.`;
}
function batchRateText(rate) {
  return batchKnown(rate) ? `${StudioUI.num(100 * Number(rate), 1)} %` : "unbekannt";
}
// The words of the interim block; null when the server sent no interim (older server, failed run).
function batchInterimTexts(b) {
  const part = b && b.interim_summary;
  if (!part || typeof part !== "object") return null;
  const stopped = b.status === "cancelled";
  const planned = batchKnown(part.games_planned) ? Number(part.games_planned) : null;
  const completed = batchKnown(part.games_completed) ? Number(part.games_completed) : null;
  // the rate counts the games that have a winner; a draw is its own class, never a loss (#1852)
  const n = batchKnown(part.games_decided) ? Number(part.games_decided) : completed;
  const drawn = batchKnown(part.games_drawn) ? Number(part.games_drawn) : 0;
  const of = planned === null ? "unbekannt vielen" : StudioUI.num(planned, 0);
  const ci = part.confidence_interval_95 || {};
  const hasRate = n !== null && n > 0 && batchKnown(part.win_rate) && batchKnown(ci.lower_percent) && batchKnown(ci.upper_percent);
  const title = stopped
    ? `Teilergebnis: ${completed === null ? "unbekannt" : StudioUI.num(completed, 0)} von ${of} Partien`
    : "Zwischenstand (beschreibend, kein Entscheid)";
  const headline = hasRate
    ? `Siegrate Sitz 1: ${StudioUI.num(part.win_rate_percent, 1)} % (${StudioUI.numFlex(part.wins_fractional, 2)} / ${StudioUI.num(n, 0)} ${drawn > 0 ? "entschiedene" : "abgeschlossene"} Partien von ${of} geplant) · 95 %-Wilson-Intervall [${StudioUI.num(ci.lower_percent, 1)} %, ${StudioUI.num(ci.upper_percent, 1)} %]`
    : (completed !== null && completed > 0 && !(n > 0)
      ? `Siegrate Sitz 1: unbekannt (keine entschiedene Partie: ${StudioUI.num(drawn, 0)} Unentschieden von ${StudioUI.num(completed, 0)} abgeschlossenen, von ${of} geplant), kein Intervall.`
      : `Siegrate Sitz 1: unbekannt (noch keine Partie abgeschlossen: 0 von ${of} geplant), kein Intervall.`);
  const caveat = stopped
    ? "Das war ein ungeplanter Stopp: eine Abbruchregel wurde vorab nicht festgelegt. Das Intervall ist wegen der kleineren Partienzahl breiter, beschreibt nur diese Partien und ist kein Entscheid. Als Teilstand nicht als Simulationslauf gespeichert, zählt nicht für Reife oder Tierliste."
    : "Das Intervall gilt streng nur bei der vorab festgelegten Partienzahl N; bei k < N ist es nur beschreibend. Wer die Serie wegen dieses Zwischenstands anhält, hat keine Stoppregel vorab festgelegt (ungeplanter Stopp).";
  let tempo = null;
  if (!stopped) {
    const pace = batchPaceEta(b);
    tempo = pace.perHour === null
      ? "Tempo: unbekannt (noch zu wenige gespielte Partien oder keine Zeitangabe) · Restzeit: unbekannt"
      : `Tempo: ${StudioUI.num(pace.perHour, 1)} Partien/Stunde (${StudioUI.num(pace.done, 0)} gespielte Partien in ${StudioUI.num(pace.seconds, 0)} s dieses Laufs) · Restzeit: ${batchDurationText(pace.etaSeconds)} (Schätzung)`;
  }
  const perProcess = b.execution && batchKnown(b.execution.games_per_jvm) ? Number(b.execution.games_per_jvm) : null;
  const chunk = perProcess === null
    ? "Aktualisierung: unbekannt (die Partien je Engine-Prozess wurden nicht gemeldet)."
    : perProcess > 1
      ? `Ein Engine-Prozess spielt bis zu ${StudioUI.num(perProcess, 0)} Partien hintereinander: der Zwischenstand ändert sich erst am Ende eines solchen Abschnitts (Chunk), nicht nach jeder Partie.`
      : "Ein Engine-Prozess je Partie: der Zwischenstand ändert sich, sobald eine Partie abgeschlossen ist.";
  const origin = part.origin || {};
  const originText = `Herkunft: Simulationsergebnis (SIMULATED_RESULT) nur dieser einen Serie „${origin.pod || "unbekannt"}“ (${origin.batch_id || "unbekannt"}), Deck ${origin.deck_id || "unbekannt"}, Stand ${origin.revision_id || "unbekannt"}; nicht mit anderen Serien oder Deck-Ständen zusammengezählt.`;
  const cancelled = Number(part.games_cancelled) || 0;
  const failed = Number(part.games_failed) || 0;
  const rest = cancelled || failed
    ? `Ohne Ergebnis: ${StudioUI.num(cancelled, 0)} abgebrochen, ${StudioUI.num(failed, 0)} fehlgeschlagen (von ${of} geplant).`
    : null;
  // a draw is neither a win nor a loss and not in the rate base; shown as its own class (#1852)
  const drawsText = drawn > 0 ? `Unentschieden (ohne Sieger): ${StudioUI.num(drawn, 0)} / ${StudioUI.num(completed ?? 0, 0)}, nicht als Niederlage gezählt und nicht in der Siegrate.` : null;
  const placements = part.placements_modeled || null;
  const seats = (Array.isArray(part.by_seat) ? part.by_seat : []).map((seat) => ({
    seat: `Sitz ${StudioUI.num(seat.seat, 0)}${seat.label ? ` (${seat.label})` : ""}`,
    count: batchKnown(seat.games) && Number(seat.games) > 0 && batchKnown(seat.wins) ? `${StudioUI.numFlex(seat.wins, 2)}/${StudioUI.num(seat.games, 0)}` : "unbekannt",
    rate: batchRateText(batchKnown(seat.games) && Number(seat.games) > 0 ? seat.win_rate : null),
  }));
  return { title, headline, caveat, tempo, chunk, originText, rest, drawsText, placements, seats };
}
// The classes of a batch's games, each apart from the others (G-SIM point 2, #1852): a failed game,
// an aborted one (stopped by the user) and a draw (finished without a winner) are never one number,
// and a draw is never a loss. What is not known stays null, never 0.
function batchGameClass(g) {
  if (!g || typeof g !== "object") return null;
  if (g.status !== "finished") return g.failure_class === "Cancelled" ? "cancelled" : "failed";
  if (g.candidate_won) return "won";
  return Array.isArray(g.winner_seats) && g.winner_seats.length ? "lost" : "draw";
}
function batchGameOutcome(g) {
  const kind = batchGameClass(g);
  if (kind === "won") return "Sieg Sitz 1";
  if (kind === "lost") return `Niederlage (Sieger: Sitz ${g.winner_seats.map((x) => x + 1).join(", ")})`;
  if (kind === "draw") return "Unentschieden";
  if (kind === "cancelled") return "Abgebrochen";
  return kind === "failed" ? "Fehlgeschlagen" : "unbekannt";
}
function batchLatestGames(games) {
  if (!Array.isArray(games)) return [];
  const latest = new Map();
  for (const g of games) {
    const id = g && typeof g === "object" ? g.game_id : null;
    const key = id !== undefined && id !== null && id !== "" ? String(id) : Symbol();
    latest.set(key, g);
  }
  return [...latest.values()];
}
function batchResultClasses(b) {
  if (b && batchKnown(b.games_failed) && batchKnown(b.games_cancelled) && batchKnown(b.games_drawn)) {
    return { failed: Number(b.games_failed), cancelled: Number(b.games_cancelled), drawn: Number(b.games_drawn) };
  }
  // a saved record from before #1852 counts an aborted game as failed: its rows tell the classes
  if (!b || !Array.isArray(b.games)) return { failed: null, cancelled: null, drawn: null };
  const games = batchLatestGames(b.games);
  const count = (kind) => games.filter((g) => batchGameClass(g) === kind).length;
  return { failed: count("failed"), cancelled: count("cancelled"), drawn: count("draw") };
}
function batchFailureRows(b) {
  const sums = b && b.summary && Array.isArray(b.summary.failure_summary) ? b.summary.failure_summary.filter((f) => f && f.reason !== "Cancelled") : [];
  if (sums.length) return sums;
  const acc = {};
  for (const g of batchLatestGames(b && b.games)) {
    if (batchGameClass(g) === "failed") {
      const key = g.failure_class || "Unbekannt";
      acc[key] = (acc[key] || 0) + 1;
    }
  }
  return Object.entries(acc).map(([reason, count]) => ({ reason, count }));
}
// The lines of the result box for the classes apart from the rate: "Unentschieden: n" and, only when
// games were stopped, "abgebrochen: k".
function batchClassLines(b) {
  const c = batchResultClasses(b);
  const drawn = batchKnown(b && b.summary && b.summary.games_drawn) ? Number(b.summary.games_drawn) : c.drawn;
  return {
    drawn: `Unentschieden: ${drawn === null ? "unbekannt" : StudioUI.num(drawn, 0)}`,
    aborted: c.cancelled ? `abgebrochen: ${StudioUI.num(c.cancelled, 0)}` : null,
  };
}
// Schema 22a (#1856): a stored run carries games_drawn / games_decided (NULL = unknown, runs from
// before the column). Its win rate is wins / games with a winner. A run with the classes known has
// no hidden draws. For a run without them, where wins / all finished games differs from the stored
// rate beyond rounding the run had draws (a draw next to only lost games shows no difference and
// cannot be told apart here).
function runDrawsKnown(run) {
  return Boolean(run) && batchKnown(run.games_decided) && batchKnown(run.games_drawn);
}
function runHasHiddenDraws(run) {
  if (runDrawsKnown(run)) return false;
  if (!run || !batchKnown(run.win_rate) || !batchKnown(run.games_completed) || !batchKnown(run.wins_fractional)) return false;
  const n = Number(run.games_completed);
  if (!(n > 0)) return false;
  return Math.abs(Number(run.win_rate) - Number(run.wins_fractional) / n) > 0.005 / n + 0.0001;
}
// The pod matrix figure of a group of runs (the same rule as the server's pod matrix): wins over
// the games with a winner only when every run stored both draw numbers, otherwise over all
// finished games for every run (never a mix); "baseKind" says which one it is.
function podWinFigure(runs) {
  let wins = 0;
  let completed = 0;
  let decided = 0;
  let drawsHidden = false;
  let knownDraws = 0;
  const allKnown = runs.length > 0 && runs.every(runDrawsKnown);
  for (const run of runs) {
    wins += Number(run.wins_fractional || 0);
    completed += Number(run.games_completed || 0);
    if (runDrawsKnown(run)) {
      decided += Number(run.games_decided);
      knownDraws += Number(run.games_drawn);
    }
    if (runHasHiddenDraws(run)) drawsHidden = true;
  }
  const baseKind = allKnown ? "decided" : "completed";
  // a stored draw inside an all-finished-games base counts like a loss: flag it like a hidden one
  if (!allKnown && knownDraws > 0) drawsHidden = true;
  return { wins, base: allKnown ? decided : completed, baseKind, drawsHidden };
}
// The base next to a rate, only where it differs from the games column: "(5/10 entschiedene,
// 2 Unentschieden)" for a run or pod with stored draws, "(5/12 abgeschlossene)" for a pod whose
// base had to fall back to all finished games although a run stored draws.
function runWinBaseText(run) {
  if (!runDrawsKnown(run)) return "";
  const decided = Number(run.games_decided);
  const drawn = Number(run.games_drawn);
  if (!(decided !== Number(run.games_completed))) return "";
  return ` (${StudioUI.numFlex(Number(run.wins_fractional || 0), 1)}/${StudioUI.num(decided, 0)} entschiedene, ${StudioUI.num(drawn, 0)} Unentschieden)`;
}
function podWinBaseText(fig, completed) {
  if (fig.baseKind === "decided") {
    if (fig.base === completed) return "";
    return ` (${StudioUI.numFlex(fig.wins, 1)}/${StudioUI.num(fig.base, 0)} entschiedene, ${StudioUI.num(completed - fig.base, 0)} Unentschieden)`;
  }
  return fig.drawsHidden ? ` (${StudioUI.numFlex(fig.wins, 1)}/${StudioUI.num(fig.base, 0)} abgeschlossene)` : "";
}
const RUN_DRAWS_NOTE_POD = "* Gemischter Pod: mindestens ein Lauf hat keine gespeicherte Unentschieden-Zahl (vor Schema 22). Deshalb zählt hier für alle Läufe Siege / alle abgeschlossenen Partien; ein Unentschieden steht im Nenner und wirkt wie eine Niederlage (#1856).";
const RUN_DRAWS_NOTE_RUN = "* Lauf mit Unentschieden und ohne gespeicherte Unentschieden-Zahl (vor Schema 22): die Siegrate zählt nur Partien mit Sieger, die Spalte „Spiele“ alle abgeschlossenen Partien (#1856).";
// The games the win rate is based on: those with a winner (older records: all finished ones).
function batchDecided(summary) {
  if (!summary) return null;
  if (batchKnown(summary.games_decided)) return Number(summary.games_decided);
  return batchKnown(summary.games_completed) ? Number(summary.games_completed) : null;
}
// #1857: games a resume played again after a failed or stopped row (the record's replayed_failures).
// The figures count only the latest row of a game; this is what they do not show. A record without
// the key (older) shows nothing, never 0. A game stopped by the user is not a failure: apart.
function batchReplayInfo(b) {
  const list = b && Array.isArray(b.replayed_failures) ? b.replayed_failures : null;
  if (!list) return null;
  let failed = 0;
  let timeouts = 0;
  let stopped = 0;
  const reasons = [];
  for (const entry of list) {
    if (!entry || typeof entry !== "object") continue;
    if (entry.class === "cancelled") stopped += 1;
    else {
      failed += 1;
      if (entry.class === "timeout") timeouts += 1;
    }
    reasons.push(`${entry.game_id || "unbekannt"}: letzter Fehler: ${entry.last_error_class || "Unbekannt"}, Versuche: ${batchKnown(entry.attempts) ? StudioUI.num(entry.attempts, 0) : "unbekannt"}`);
  }
  if (!failed && !stopped) return null;
  const parts = [];
  // while the series still runs the games are not played again yet: no claim that it is done
  const running = Boolean(b) && (b.status === "running" || b.status === "pending");
  const games = (n) => `${StudioUI.num(n, 0)} ${n === 1 ? "Partie" : "Partien"}`;
  if (failed) parts.push(`${games(failed)} nach Fehlschlag ${running ? (failed === 1 ? "wird" : "werden") + " wiederholt" : "wiederholt"} (davon Timeout: ${StudioUI.num(timeouts, 0)})`);
  if (stopped) parts.push(`${games(stopped)} nach Abbruch ${running ? (stopped === 1 ? "wird" : "werden") + " fortgesetzt" : "fortgesetzt"}`);
  return { failed, timeouts, stopped, text: parts.join(" · "), cls: failed ? "warn" : "", title: reasons.join(", ") };
}
// The status word of a finished series: an unknown failure count stays text, and a series whose
// final rows have no failure but that replayed failed games says so (never a bare "0 Fehlschläge").
function batchCompletedStatus(b, classes) {
  const replay = batchReplayInfo(b);
  return classes.failed === null ? "Abgeschlossen (Fehlschläge: unbekannt)" : classes.failed > 0 ? `Abgeschlossen (${StudioUI.num(classes.failed, 0)} fehlgeschlagen)` : replay && replay.failed > 0 ? `Abgeschlossen (0 Fehlschläge in den Endergebnissen; ${StudioUI.num(replay.failed, 0)} ${replay.failed === 1 ? "Partie" : "Partien"} erst nach Fehlschlag wiederholt)` : "Abgeschlossen";
}
// END batch-interim
function pollBatch(batchId) {
  if (state.batchPollTimer) clearTimeout(state.batchPollTimer);
  state.batchPollTimer = setTimeout(async () => {
    try {
      const batch = await api("/api/simulations/batch/" + encodeURIComponent(batchId));
      state.activeBatch = batch;
      if (state.activeBatch && state.activeBatch.batch_id === batchId) delete state.activeBatch.pollError;
      if (batch.status === "completed" || batch.status === "cancelled" || batch.status === "failed") {
        const [sims, recordedGames] = await Promise.all([
          api("/api/simulations?" + StudioCommander.query).catch(() => []),
          api("/api/games").catch(() => []),
        ]);
        state.simulations = sims || [];
        state.recordedGames = recordedGames || [];
        if (state.tab === "sim") renderDeck();
      } else {
        pollBatch(batchId);
        if (state.tab === "sim") renderDeck();
      }
    } catch (err) {
      if (state.activeBatch && state.activeBatch.batch_id === batchId) {
        state.activeBatch.pollError = fail(err, true) || "Verbindung unterbrochen";
        if (state.tab === "sim") renderDeck();
      }
    }
  }, 1200);
}
function openPairedWithPreset(baseRef, variantRef) {
  if (!baseRef || !variantRef || baseRef === variantRef) return;
  state.pairedPreset = { baseRef, variantRef };
  state.tab = "sim";
  renderDeck();
}
function pairedDeps() {
  return {
    h,
    api,
    entries,
    fail,
    toast,
    openCard,
    goBuild: () => { state.tab = "list"; renderDeck(); },
    poolCardById: (id) => state.byId.get(id),
    commander: COMMANDER,
    commanderQuery: StudioCommander.query,
    decks: () => state.decks,
    currentDeckId: () => state.deckId,
    currentRevision: () => state.baseRevision,
    pairedPreset: () => state.pairedPreset,
    clearPairedPreset: () => { state.pairedPreset = null; },
    activePaired: () => state.activePaired,
    setActivePaired: (v) => { state.activePaired = v; },
    pairedHistory: () => state.pairedHistory,
    readinessAudit: () => state.readinessAudit,
    setReadinessAudit: (v) => { state.readinessAudit = v; },
    pollPaired,
    rerender: () => { if (state.tab === "sim") renderDeck(); },
    token: () => state.renderToken,
    isCurrent: (tok) => tok === state.renderToken && state.tab === "sim",
  };
}
function pollPaired(seriesId) {
  if (state.pairedPollTimer) clearTimeout(state.pairedPollTimer);
  state.pairedPollTimer = setTimeout(async () => {
    try {
      const job = await api("/api/simulations/paired/" + encodeURIComponent(seriesId));
      state.activePaired = job;
      if (job.status === "completed" || job.status === "cancelled" || job.status === "failed") {
        const [pairedList, recordedGames] = await Promise.all([
          api("/api/simulations/paired").catch(() => []),
          api("/api/games").catch(() => []),
        ]);
        state.pairedHistory = pairedList || [];
        state.recordedGames = recordedGames || [];
        if (state.tab === "sim") {
          if (typeof refreshPairedSlots === "function" && document.getElementById("paired-monitor-slot")) {
            refreshPairedSlots(pairedDeps());
          } else {
            renderDeck();
          }
        }
      } else {
        pollPaired(seriesId);
        if (state.tab === "sim") {
          if (typeof refreshPairedSlots === "function" && document.getElementById("paired-monitor-slot")) {
            refreshPairedSlots(pairedDeps());
          } else {
            renderDeck();
          }
        }
      }
    } catch (err) {
      console.warn("Poll paired error:", err);
    }
  }, 1200);
}
// BEGIN batch-table (#1858): pure table-size options and duration note helpers, no DOM; tests slice this block.
const BATCH_MIN_SEATS = 2;
const BATCH_MAX_SEATS = 8;
const BATCH_RELEASED_SEATS = 8;
const BATCH_DEFAULT_SEATS = 4;
const BATCH_MEASURED_GAMES_PER_HOUR = 541.2;
const BATCH_SINGLE_GAME_REFERENCE_7_8 = {
  7: [87.0, 46.1, 102.3, 955, 1343, 9760, 6, 6, 114.4, 140.9, 8, 8, 1231, 883],
  8: [98.8, 65.7, 121.9, 945, 1006, 10314, 6, 6, 143.8, 189.0, 8, 8, 1255, 1255],
};

function batchTableOptions() {
  const sizes = [];
  for (let seats = BATCH_MIN_SEATS; seats <= BATCH_MAX_SEATS; seats += 1) {
    sizes.push({
      seats,
      locked: seats > BATCH_RELEASED_SEATS,
      label: `${seats} Sitze${seats > BATCH_RELEASED_SEATS ? " (nicht freigegeben)" : ""}`,
    });
  }
  return sizes;
}

function batchSingleGameReferenceText(tableSeats) {
  const ref = BATCH_SINGLE_GAME_REFERENCE_7_8[Number(tableSeats)];
  if (ref === undefined) return "";
  const [wall, low, high, rss, rssMax, decisions, games, planned, secondWall, secondMax, secondGames, secondPlanned, batchA, batchB] = ref;
  return ` Hinweis ${StudioUI.num(tableSeats, 0)} Sitze: eine Partie dauerte im Median ${StudioUI.num(wall, 1)} s (${StudioUI.num(low, 1)} bis ${StudioUI.num(high, 1)} s) bei etwa ${StudioUI.num(decisions, 0)} Entscheidungen, Spitzen-Speicher der Engine (RSS) im Median ${StudioUI.num(rss, 0)} MiB, höchstens ${StudioUI.num(rssMax, 0)} MiB (n = ${StudioUI.num(games, 0)}/${StudioUI.num(planned, 0)} Partien; Machbarkeitsversuch #1672 im Cloud-Container, eine JVM je Partie, SIMULATED_RESULT, kein Owner-PC-Wert). Zweite Messung (Gates #1672, zwei Tische parallel, Fremdlast): Median ${StudioUI.num(secondWall, 1)} s, bis ${StudioUI.num(secondMax, 1)} s (n = ${StudioUI.num(secondGames, 0)}/${StudioUI.num(secondPlanned, 0)} Partien); Spitzen-Speicher einer JVM mit 8 Partien ${StudioUI.num(batchA, 0)} und ${StudioUI.num(batchB, 0)} MiB (2 Läufe). Bei 16 Partien je JVM (Studio-Standard) ist der Speicher unbekannt (n = 0): wenige Worker wählen und den freien Arbeitsspeicher prüfen (je Worker eine JVM mit bis zu 3 GB Heap).`;
}

function batchDurationNote(gamesCount, tableSize) {
  const seats = Number(tableSize);
  const games = Math.max(0, Number(gamesCount) || 0);
  if (seats === 4) {
    const estimate = games > 0
      ? `mindestens ~${StudioUI.num(Math.round(games * (3600.0 / BATCH_MEASURED_GAMES_PER_HOUR)) / 60.0, 1)} min für ${StudioUI.num(games, 0)} Partien`
      : "unbekannt (n = 0 Partien)";
    return `Dauer: ${estimate} (gemessene 4-Sitze-Batch-Serie: 541 Partien/h mit 6 Workern und 8 Partien je JVM, #1251; SIMULATED_RESULT). Die Playgroup-Referenz gilt nur für 4 Sitze.`;
  }
  const seatText = Number.isFinite(seats) ? StudioUI.num(seats, 0) : "unbekannt";
  return `Dauer: unbekannt (n = 0 Partien). Für einen Tisch mit ${seatText} Sitzen ist kein Batch-Durchsatz gemessen (SIMULATED_RESULT); die gemessenen 541 Partien/h (#1251) und die Playgroup-Referenz gelten nur für 4 Sitze.${batchSingleGameReferenceText(seats)}`;
}
// END batch-table

function renderSimulations(body) {
  body.append(h("div", { class: "actions" }, h("a", { class: "nav", href: "partie.html" }, "Partien-Ansicht & Neue Einzelpartie →")));

  // Mission Control (Bold-UX S1): the stage for every series running right now; it polls
  // on its own while this view is mounted and stops when the view is left.
  const missionSlot = h("div", { id: "mission-control-slot" });
  body.append(missionSlot);
  if (typeof renderMissionControl === "function") {
    renderMissionControl(missionSlot, { h, api, fail, toast });
  }

  if (typeof renderPairedComparisonSection === "function") {
    renderPairedComparisonSection(body, pairedDeps());
  }

  const outcomesSlot = h("div", { id: "card-outcomes-slot" });
  body.append(outcomesSlot);
  if (typeof renderCardOutcomes === "function") {
    renderCardOutcomes(outcomesSlot, {
      h,
      api,
      deckId: state.deckId,
      baseRevision: state.baseRevision,
      dirty: state.dirty,
      openCard: (name) => {
        const card = Array.from(state.byId.values()).find((c) => c.name === name);
        if (card) {
          openCard(card);
        } else {
          toast(`„${name}“ ist im aktuellen Deck-Katalog nicht geladen.`);
        }
      },
    });
  }

  // Batch simulation launcher & live monitor
  const bBox = h("div", { class: "sim-box" },
    h("h3", { class: "mt-0" }, "Neue Simulationsserie starten"),
    h("p", { class: "note" }, "Spielt mehrere vollständige Partien (2 bis 8 Sitze, SIMULATED_RESULT) nacheinander in prozessisolierten Durchläufen mit deterministischen Seeds. Berechnet Siegrate mit Nenner und 95%-Wilson-Konfidenzintervall.")
  );

  const curRev = state.baseRevision || (state.deckId ? `rev@${state.deckId}/main/current` : "rev@deck/main/current");
  const revInput = h("input", { type: "text", value: curRev, class: "rev-input", title: "Deck-Revision" });
  const podSelect = h("select", {},
    h("option", { value: "precon" }, "Precon (Gegner je nach Tischgröße)"),
    h("option", { value: "mixed" }, "Mixed (Gegner je nach Tischgröße)"),
    h("option", { value: "optimized" }, "Optimized (Gegner je nach Tischgröße)")
  );
  const initialSeats = state.batchTableSize || BATCH_DEFAULT_SEATS;
  const tableSelect = h("select", { id: "batch-table-size-select" },
    batchTableOptions().map((opt) => h("option", { value: String(opt.seats), selected: opt.seats === initialSeats }, opt.label))
  );
  tableSelect.value = String(initialSeats);
  const countSelect = h("select", {},
    h("option", { value: "5" }, "5 Partien"),
    h("option", { value: "10", selected: true }, "10 Partien"),
    h("option", { value: "20" }, "20 Partien"),
    h("option", { value: "30" }, "30 Partien"),
    h("option", { value: "50" }, "50 Partien")
  );
  const seedInput = h("input", { type: "number", value: "1000", class: "seed-input" });

  const startBtn = h("button", { type: "submit", class: "primary" }, "Serie starten");
  const currentSeats = () => Math.max(BATCH_MIN_SEATS, Math.min(BATCH_MAX_SEATS, parseInt(tableSelect.value, 10) || BATCH_DEFAULT_SEATS));
  const lockNote = h("p", { class: "note note-compact", id: "batch-table-lock-note" });
  const durationNote = h("p", { class: "note", id: "batch-duration-note" });
  const syncBatchFormState = () => {
    const seats = currentSeats();
    const games = parseInt(countSelect.value, 10) || 10;
    const locked = seats > BATCH_RELEASED_SEATS;
    startBtn.disabled = locked;
    lockNote.textContent = locked
      ? `${StudioUI.num(seats, 0)} Sitze sind für SIMULATE nicht freigegeben (Freigabe bis ${StudioUI.num(BATCH_RELEASED_SEATS, 0)} Sitze): der Server lehnt den Start ab.`
      : "";
    lockNote.hidden = !locked;
    durationNote.textContent = batchDurationNote(games, seats);
  };
  tableSelect.addEventListener("change", () => {
    state.batchTableSize = currentSeats();
    syncBatchFormState();
  });
  countSelect.addEventListener("change", syncBatchFormState);
  syncBatchFormState();

  const form = h("form", {
    class: "sim-form",
    onsubmit: async (e) => {
      e.preventDefault();
      const selectedSeats = currentSeats();
      if (selectedSeats > BATCH_RELEASED_SEATS) {
        syncBatchFormState();
        return;
      }
      state.batchStartError = null;
      startBtn.disabled = true;
      try {
        const res = await api("/api/simulations/batch", "POST", {
          revision_id: revInput.value.trim(),
          pod: podSelect.value,
          table_size: selectedSeats,
          games_count: parseInt(countSelect.value, 10),
          base_seed: parseInt(seedInput.value, 10),
        });
        state.activeBatch = {
          batch_id: res.batch_id,
          status: res.status,
          pod: podSelect.value,
          table_size: selectedSeats,
          games_planned: parseInt(countSelect.value, 10),
          games_completed: 0,
          games_failed: 0,
          games: [],
        };
        pollBatch(res.batch_id);
        renderDeck();
      } catch (err) {
        state.batchStartError = err;
        fail(err);
        syncBatchFormState();
        renderDeck();
      }
    }
  },
    h("label", {}, "Revision", revInput),
    h("label", {}, "Gegnertisch (Pod)", podSelect),
    h("label", {}, "Tischgröße", tableSelect),
    h("label", {}, "Anzahl", countSelect),
    h("label", {}, "Basis-Seed", seedInput),
    startBtn
  );
  bBox.append(form, lockNote, durationNote);
  if (state.batchStartError) {
    bBox.append(StudioUI.renderErrorCard(
      StudioUI.classifyError(state.batchStartError, { context: "batch" }),
      { retry: () => startBtn.click(), build: () => { state.tab = "list"; renderDeck(); } }
    ));
  }

  if (state.activeBatch) {
    const b = state.activeBatch;
    const isRunning = b.status === "running" || b.status === "pending";
    const completed = Number(b.games_completed) || 0;
    const classes = batchResultClasses(b);
    const failedCount = classes.failed || 0;
    const classLines = batchClassLines(b);
    const allFailed = !isRunning && b.status !== "cancelled" && completed === 0 && (failedCount > 0 || b.status === "failed");
    const statusText = isRunning
      ? "Läuft..."
      : allFailed
        ? "Fehlgeschlagen"
        : b.status === "completed"
          ? batchCompletedStatus(b, classes)
          : b.status === "cancelled"
            ? (completed > 0 ? "Gestoppt (Teilergebnis)" : "Abgebrochen")
            : "Fehlgeschlagen";
    const badgeCls = isRunning ? "warn" : (b.status === "completed" && !allFailed) ? ((batchReplayInfo(b) || {}).failed > 0 ? "warn" : "good") : b.status === "cancelled" ? "warn" : "bad";
    const pct = b.games_planned > 0 ? Math.round((b.games_completed / b.games_planned) * 100) : 0;

    const monitor = h("div", { class: "sim-monitor" },
      h("div", { class: "sim-monitor-head" },
        h("b", {}, `Serie „${b.pod}“: ${StudioUI.num(b.games_completed, 0)} von ${StudioUI.num(b.games_planned, 0)} Partien abgeschlossen (${StudioUI.num(pct, 0)} %)`),
        h("span", { class: `pill ${badgeCls}` }, statusText)
      ),
      // the bar follows the games the engine has played (plus failed ones); the headline counts finished results
      h("progress", { value: b.games_played !== null && b.games_played !== undefined && Number.isFinite(Number(b.games_played)) ? Math.min(b.games_planned, Number(b.games_played) + Number(b.games_failed || 0) + Number(b.games_cancelled || 0)) : b.games_completed, max: b.games_planned, title: "Fortschrittsbalken: gespielte plus gescheiterte Partien" }),
      h("p", { class: "note note-compact" }, seriesPlayedText(b.games_played, b.games_planned, b.games_completed, false, isRunning))
    );
    const replayInfo = batchReplayInfo(b);
    if (replayInfo) {
      monitor.append(h("p", { class: "note note-compact", id: "sim-replayed" },
        h("span", { class: `pill pill-inline ${replayInfo.cls}`.trim(), title: replayInfo.title }, replayInfo.text)));
    }

    const renderPlacementsBlock = (pm) => {
      if (!pm || !Array.isArray(pm.by_seat) || !pm.by_seat.length) return null;
      const rankCols = Object.keys(pm.by_seat[0].ranks || {}).sort((a, b) => Number(a) - Number(b));
      const provenance = pm.provenance === "abgeleitet aus Spielverlauf (winner_seats + players[].lost), keine Engine-Platzierungsmeldung"
        ? "derived from the game log (winner_seats + players[].lost), not engine-reported placement"
        : pm.provenance || "MODELED";
      return h("div", { class: "placements-block mt-2", "data-data-class": pm.data_class || "MODELED" },
        h("h5", {}, "Placement distribution (", h("span", { class: "pill warn" }, "MODELED · derived from the game log"), ")"),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {},
            h("th", {}, "Seat"),
            ...rankCols.map((rk) => h("th", { class: "num" }, `Rank ${rk}`)),
            h("th", { class: "num" }, "Unknown"),
            h("th", { class: "num" }, "Average placement"))),
          h("tbody", {}, pm.by_seat.map((seatRow) => {
            const ranksMap = seatRow.ranks || {};
            const nGames = seatRow.games;
            const countCell = (count, showPercentage) => {
              if (!Number.isInteger(count) || count < 0 || !Number.isInteger(nGames) || nGames < 0) return "–";
              const pct = showPercentage && nGames > 0 ? ` (${StudioUI.num((100 * count) / nGames, 0)} %)` : "";
              return `${StudioUI.num(count, 0)}/${StudioUI.num(nGames, 0)}${pct}`;
            };
            return h("tr", {},
              h("td", {}, `Seat ${StudioUI.num(seatRow.seat, 0)}${seatRow.label ? ` (${seatRow.label})` : ""}`),
              ...rankCols.map((rk) => h("td", { class: "num" }, countCell(ranksMap[rk], true))),
              h("td", { class: "num" }, countCell(seatRow.unknown, false)),
              h("td", { class: "num" }, seatRow.mean_placement !== null && seatRow.mean_placement !== undefined ? StudioUI.num(seatRow.mean_placement, 2) : "–"));
          })))),
        h("p", { class: "note note-compact" }, `Source: ${provenance} (not used in the Tier List).`));
    };

    // #1828: interim of the finished games while the series runs, the partial result after a stop
    const interim = batchInterimTexts(b);
    if (interim) {
      monitor.append(h("div", { class: "sim-summary sim-interim", id: "sim-interim" },
        h("h4", {}, interim.title),
        h("p", { id: "sim-interim-rate" }, interim.headline),
        interim.drawsText ? h("p", { class: "note note-compact", id: "sim-interim-draws" }, interim.drawsText) : null,
        interim.rest ? h("p", { class: "note note-compact" }, interim.rest) : null,
        interim.seats.length
          ? h("div", { class: "table-wrap" }, h("table", { class: "mt-2" },
              h("thead", {}, h("tr", {}, h("th", {}, "Sitz"), h("th", { class: "num" }, "Siege / Partien"), h("th", { class: "num" }, "Siegrate"))),
              h("tbody", {}, interim.seats.map((seat) => h("tr", {}, h("td", {}, seat.seat), h("td", { class: "num" }, seat.count), h("td", { class: "num" }, seat.rate))))))
          : null,
        !b.summary ? renderPlacementsBlock(interim.placements) : null,
        interim.tempo ? h("p", { class: "note note-compact", id: "sim-interim-pace" }, interim.tempo) : null,
        h("p", { class: "note note-compact", id: "sim-interim-chunk" }, interim.chunk),
        h("p", { class: "note note-compact", id: "sim-interim-caveat" }, interim.caveat),
        h("p", { class: "note note-compact", id: "sim-interim-origin" }, interim.originText)
      ));
    }

    if (b.bridge_qualification && b.bridge_qualification.status === "BRIDGE_AHEAD_OF_QUALIFICATION") {
      monitor.append(h("div", { class: "mt-2" }, h("span", { class: "pill warn pill-inline", title: ["Rohcode: BRIDGE_AHEAD_OF_QUALIFICATION", b.bridge_qualification.reason].filter(Boolean).join(" · ") }, "Bridge: Engine-Stand noch nicht qualifiziert · nicht durch versiegelte Epoche abgedeckt")));
    }

    if (isRunning) {
      const cancelBtn = h("button", {
        type: "button",
        class: "danger mt-2",
        onclick: async () => {
          cancelBtn.disabled = true;
          try {
            await api("/api/simulations/batch/" + encodeURIComponent(b.batch_id) + "/cancel", "POST");
            pollBatch(b.batch_id);
          } catch (err) {
            console.warn(err);
          }
        }
      }, "Serie abbrechen");
      monitor.append(cancelBtn);
    }

    const rawFailures = batchFailureRows(b);
    const failCountNonCancelled = rawFailures.reduce((n, f) => n + f.count, 0);
    const failText = rawFailures.length
      ? rawFailures.map((f) => `${StudioUI.num(f.count, 0)} × ${StudioUI.mapFailureReason(f.reason)}`).join(", ")
      : (failedCount > 0 && b.status !== "cancelled" ? `${StudioUI.num(failedCount, 0)} fehlgeschlagen` : "");
    const rawFailTitle = rawFailures.map((f) => `${f.count} × ${f.reason}`).join(", ");

    if (b.summary) {
      const s = b.summary;
      const ci = s.confidence_interval_95 || {};
      const decidedN = batchDecided(s);
      const hasCi = decidedN !== null && decidedN > 0 && ci.lower_percent !== null && ci.lower_percent !== undefined && ci.upper_percent !== null && ci.upper_percent !== undefined;
      const qualStates = s.bridge_qualification_states || (b.bridge_qualification && b.bridge_qualification.status ? [b.bridge_qualification.status] : []);
      const bridgeSha = s.bridge_jar_sha256 || b.bridge_jar_sha256 || null;
      const epochLabel = s.covered_by_sealed_epoch ? "versiegelt" : (qualStates.join(", ") || "nicht versiegelt");
      const sumBox = h("div", { class: "sim-summary" },
        h("h4", {}, batchSummaryTitle(b)),
        b.status === "cancelled" && !b.interim_summary
          ? h("p", { class: "note note-compact", id: "sim-stopped-saved-note" },
              `Teilergebnis: ${StudioUI.num(s.games_completed ?? 0, 0)} von ${StudioUI.num(b.games_planned ?? s.games_planned ?? 0, 0)} Partien (ungeplanter Stopp · breiteres CI, nicht als abgeschlossener Lauf gespeichert).`)
          : null,
        h("div", { class: "sim-grid" },
          h("div", {}, h("span", { class: "muted" }, "Siege: "), h("b", {}, decidedN === null ? "unbekannt" : decidedN === 0 ? "– (0 mit Sieger)" : `${StudioUI.numFlex(s.wins_fractional, 1)} / ${StudioUI.num(decidedN, 0)}`)),
          !(interim && interim.drawsText) ? h("div", { id: "sim-drawn" }, classLines.drawn) : null,
          h("div", {}, h("span", { class: "muted" }, "Siegrate: "), h("b", {}, s.win_rate !== null && decidedN !== null && decidedN > 0 ? `${StudioUI.num(s.win_rate_percent, 1)} %` : "–")),
          h("div", {}, h("span", { class: "muted" }, "95 %-CI (Wilson): "), h("b", {}, hasCi ? `[${StudioUI.num(ci.lower_percent, 1)} %, ${StudioUI.num(ci.upper_percent, 1)} %]` : "–")),
          h("div", {}, h("span", { class: "muted" }, "Ø Runden: "), h("b", {}, s.mean_rounds == null ? "–" : StudioUI.numFlex(s.mean_rounds, 1))),
          h("div", {}, h("span", { class: "muted" }, "Bridge-JAR: "), h("code", { title: bridgeSha || "" }, bridgeSha ? String(bridgeSha).slice(0, 12) : "–")),
          h("div", {}, h("span", { class: "muted" }, "Epoche: "), h("b", {}, epochLabel))
        ),
        renderPlacementsBlock(s.placements_modeled),
        (failCountNonCancelled > 0 || (failedCount > 0 && b.status !== "cancelled"))
          ? h("div", { class: "sim-failures", title: rawFailTitle },
              h("strong", {}, `${StudioUI.num(failCountNonCancelled || failedCount, 0)} fehlgeschlagen: `),
              h("span", {}, failText))
          : null,
        !(interim && interim.rest) && classLines.aborted ? h("p", { class: "note note-compact", id: "sim-aborted" }, classLines.aborted) : null,
        b.run_id ? h("p", { class: "note note-compact" }, `Dauerhaft im Store hinterlegt unter ID: `, h("code", {}, b.run_id)) : null
      );
      monitor.append(sumBox);
    }

    if (allFailed || b.status === "failed" || b.pollError) {
      const errInput = b.pollError
        ? { error: b.pollError }
        : {
            failure_class: rawFailures[0] ? rawFailures[0].reason : (b.error ? "" : "BRIDGE_TIMEOUT"),
            error: b.error || failText,
            stdout: rawFailTitle ? `Fehlerklassen: ${rawFailTitle}${b.error ? `\n${b.error}` : ""}` : (b.error || ""),
          };
      monitor.append(StudioUI.renderErrorCard(
        StudioUI.classifyError(errInput, { context: b.pollError ? "network" : "batch" }),
        {
          retry: () => (b.pollError ? pollBatch(b.batch_id) : startBtn.click()),
          build: () => { state.tab = "list"; renderDeck(); },
        }
      ));
    }

    const latestGames = batchLatestGames(b.games);
    if (latestGames.length) {
      const bTable = h("div", { class: "table-wrap" }, h("table", { class: "mt-2" },
        h("thead", {}, h("tr", {}, h("th", {}, "Partie"), h("th", { class: "num" }, "Seed"), h("th", { class: "num" }, "Runden"), h("th", {}, "Ergebnis"), h("th", {}, ""))),
        h("tbody", {}, latestGames.map((g) => {
          const outcome = batchGameOutcome(g);
          return h("tr", {},
            h("td", {}, h("code", {}, g.game_id)),
            h("td", { class: "num" }, StudioUI.num(g.seed, 0)),
            h("td", { class: "num" }, g.rounds ? StudioUI.num(g.rounds, 0) : "–"),
            h("td", {}, outcome),
            h("td", {}, h("a", { href: `partie.html?partie=${encodeURIComponent(g.game_id)}` }, "Replay öffnen →"))
          );
        }))
      ));
      monitor.append(bTable);
    }

    bBox.append(monitor);
  }

  body.append(bBox);
  if (state.recordedGames && state.recordedGames.length) {
    const gTable = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Partie"), h("th", { class: "num" }, "Seed"), h("th", { class: "num" }, "Entscheidungen"), h("th", {}, "Bridge-JAR"), h("th", {}, "Status / Sieger"), h("th", {}, ""))),
      h("tbody", {}, state.recordedGames.slice(0, 15).map(recordedGameRow))));
    body.append(h("h3", {}, "Aufgezeichnete Einzelpartien"), gTable);
  }
  if (!state.simulations || !state.simulations.length) {
    body.append(h("p", { class: "muted" }, "Keine Batch-Simulationsläufe im Store hinterlegt."));
    return;
  }
  const byPod = new Map();
  for (const run of state.simulations) {
    // one row per pod, opponent set and table size (#1688): two tables under one pod name are two rows
    const pod = String(run.pod || "unbekannt");
    const pKey = JSON.stringify([pod, run.opponent_set_hash || null, run.table_size ?? null]);
    const table = run.opponent_set_hash ? `${(run.opponent_ids || []).join(", ")} · ${run.table_size ?? "?"} Sitze` : null;
    if (!byPod.has(pKey)) byPod.set(pKey, { pod, table, known: Boolean(run.opponent_set_hash), runs: 0, planned: 0, completed: 0, runList: [], roundsNum: 0, roundsDen: 0, allSealed: true, states: new Set(), drawsHidden: false });
    const agg = byPod.get(pKey);
    agg.runs += 1;
    agg.planned += Number(run.games_planned || 0);
    const gc = Number(run.games_completed || 0);
    agg.completed += gc;
    agg.runList.push(run);
    if (run.mean_rounds != null && gc > 0) { agg.roundsNum += Number(run.mean_rounds) * gc; agg.roundsDen += gc; }
    if (!run.covered_by_sealed_epoch) agg.allSealed = false;
    agg.states.add(String(run.bridge_qualification_state || "UNKNOWN"));
  }
  const podRows = [...byPod.values()].sort((a, b) => a.pod.localeCompare(b.pod, "de") || Number(b.known) - Number(a.known) || String(a.table || "").localeCompare(String(b.table || ""), "de")).map((agg) => {
    const fig = podWinFigure(agg.runList);
    agg.wins = fig.wins;
    agg.drawsHidden = fig.drawsHidden;
    const wr = fig.base > 0 ? `${StudioUI.num((100 * fig.wins) / fig.base, 1)} %${agg.drawsHidden ? " *" : ""}${podWinBaseText(fig, agg.completed)}` : "unbekannt";
    const mr = agg.roundsDen > 0 ? StudioUI.numFlex(agg.roundsNum / agg.roundsDen, 1) : "unbekannt";
    const ep = agg.allSealed ? "versiegelt" : (agg.states.has("BRIDGE_AHEAD_OF_QUALIFICATION") ? "Engine-Stand noch nicht qualifiziert" : [...agg.states].join(", "));
    return h("tr", {},
      h("td", {}, h("b", {}, agg.pod), " · ", agg.known ? agg.table : unknownOpponentsCaveat(agg.runs)),
      h("td", { class: "num" }, StudioUI.num(agg.runs, 0)),
      h("td", { class: "num" }, `${StudioUI.num(agg.completed, 0)} / ${StudioUI.num(agg.planned, 0)}`),
      h("td", { class: "num" }, StudioUI.numFlex(agg.wins, 1)),
      h("td", { class: "num" }, wr),
      h("td", { class: "num" }, mr),
      h("td", {}, ep));
  });
  const podMatrixTable = h("div", { class: "table-wrap" }, h("table", { id: "pod-matchup-matrix" },
    h("thead", {}, h("tr", {}, h("th", {}, "Pod / Tisch"), h("th", { class: "num" }, "Läufe"), h("th", { class: "num" }, "Spiele (n / N)"), h("th", { class: "num" }, "Siege"), h("th", { class: "num" }, "Siegrate"), h("th", { class: "num" }, "Ø Runden"), h("th", {}, "Epochen-Stand"))),
    h("tbody", {}, podRows)));
  body.append(...kids(h("h3", {}, "Pod-Matchup-Übersicht (aggregiert je Tisch)"), podMatrixTable,
    [...byPod.values()].some((agg) => agg.drawsHidden) ? h("p", { class: "note", id: "pod-draws-note" }, RUN_DRAWS_NOTE_POD) : null,
    h("p", { class: "note" }, "Eine Zeile je Pod, Gegnersatz und Tischgröße: Läufe gegen verschiedene Tische werden nie zusammengezählt. Läufe ohne gespeicherten Gegnersatz (vor #1688) stehen in einer eigenen Zeile „Gegnersatz unbekannt“: das ist keine Kohorte, ihre Läufe können gegen verschiedene Gegner gespielt haben; Läufe vor #1658 spielten möglicherweise gegen einen Ersatz-Tisch.")));
  const runTable = h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Pod"), h("th", {}, "Engine-Pin"), h("th", {}, "Bridge-JAR"), h("th", {}, "Epoche"), h("th", {}, "Pilot"), h("th", { class: "num" }, "Spiele"), h("th", { class: "num" }, "Siege"), h("th", { class: "num" }, "Siegrate"), h("th", { class: "num" }, "Ø Runden"))),
    h("tbody", {}, state.simulations.map((run) => h("tr", {},
      h("td", {}, h("b", {}, run.pod)),
      h("td", {}, h("code", {}, run.engine_pin)),
      h("td", {}, h("code", { title: run.bridge_jar_sha256 || "" }, run.bridge_jar_sha256 ? String(run.bridge_jar_sha256).slice(0, 12) : "–")),
      h("td", {}, run.covered_by_sealed_epoch ? "versiegelt" : (run.bridge_qualification_state || "unbekannt")),
      h("td", {}, run.pilot_policy),
      h("td", { class: "num" }, `${StudioUI.num(run.games_completed, 0)}/${StudioUI.num(run.games_planned, 0)}`),
      h("td", { class: "num" }, StudioUI.numFlex(run.wins_fractional, 1)),
      h("td", { class: "num" }, run.win_rate === null ? "unbekannt" : `${StudioUI.num(100 * run.win_rate, 1)} %${runHasHiddenDraws(run) ? " *" : ""}${runWinBaseText(run)}`),
      h("td", { class: "num" }, run.mean_rounds == null ? "unbekannt" : StudioUI.numFlex(run.mean_rounds, 1)))))));
  body.append(...kids(h("h3", {}, "Simulationsläufe (gespeichert)"), runTable,
    state.simulations.some(runHasHiddenDraws) ? h("p", { class: "note", id: "run-draws-note" }, RUN_DRAWS_NOTE_RUN) : null,
    h("p", { class: "note" }, "Ergebnisse aus echten XMage-Regelkern-Spielen, gebunden an Deck, Engine-Pin, Bridge-JAR, Pilot-Policy und Seeds. Läufe mit BRIDGE_AHEAD_OF_QUALIFICATION oder UNKNOWN sind nicht von der versiegelten Epoche abgedeckt. Kein Beleg für reale Tisch-Siegraten. Exakte Handverweildauer: unbekannt (nicht gemessen).")));
  for (const run of state.simulations) {
    const inDeckCards = (run.cards || []).filter((c) => !c.card_id || qty(c.card_id) > 0 || state.commanderIds.includes(c.card_id));
    if (!inDeckCards.length) continue;
    const cTable = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Karte"), h("th", { class: "num" }, "Spiele angeboten"), h("th", { class: "num" }, "Spiele gewirkt"), h("th", { class: "num" }, "ungespielt geblieben"), h("th", { class: "num" }, "1. Wirk-Runde (zensiert, n/N)"))),
      h("tbody", {}, inDeckCards.slice(0, 25).map((c) => h("tr", {},
        h("td", { class: "name", onclick: () => { const card = c.card_id ? state.byId.get(c.card_id) : null; if (card) openCard(card); } }, c.card_name),
        h("td", { class: "num" }, `${StudioUI.num(c.games_offered, 0)}/${StudioUI.num(c.games_completed, 0)}`),
        h("td", { class: "num" }, `${StudioUI.num(c.games_cast_after_offer, 0)}/${StudioUI.num(c.games_offered, 0)}`),
        h("td", { class: "num" }, StudioUI.num(c.games_rotted, 0)),
        h("td", { class: "num" }, formatCensoredFirstCastRound(c)))))));
    body.append(h("h3", {}, `Karten-Angebote im Pod „${run.pod}“ (${StudioUI.num(run.games_completed, 0)} Spiele)`), cTable);
  }
}
function formatCensoredFirstCastRound(c, english = false) {
  const unknown = english ? "unknown" : "unbekannt";
  if (!c) return unknown;
  const reached = c.first_cast_round_games_reached;
  const total = c.games_completed;
  if (reached !== null && reached !== undefined && total !== null && total !== undefined && total > 0) {
    const notReached = c.first_cast_round_games_not_reached !== null && c.first_cast_round_games_not_reached !== undefined
      ? c.first_cast_round_games_not_reached
      : Math.max(0, total - reached);
    const q = c.first_cast_round_quartiles || {
      q1: c.first_cast_round_q1,
      median: c.first_cast_round_median,
      q3: c.first_cast_round_q3,
    };
    const fmtQ = (val) => (val !== null && val !== undefined
      ? `${english ? "Round" : "Runde"} ${StudioUI.num(val, 0)}` : english ? "not reached" : "nicht erreicht");
    return `Med: ${fmtQ(q.median)} (Q1: ${fmtQ(q.q1)}, Q3: ${fmtQ(q.q3)}; ${StudioUI.num(reached, 0)}/${StudioUI.num(total, 0)} ${english ? "reached" : "erreicht"}, ${StudioUI.num(notReached, 0)} ${english ? "not reached" : "nicht erreicht"})`;
  }
  if (c.mean_first_cast_round !== null && c.mean_first_cast_round !== undefined) {
    return english
      ? `Legacy data (reached only, n/N unknown): avg. round ${StudioUI.num(c.mean_first_cast_round, 1)}`
      : `Altbestand (nur erreichte, n/N unbekannt): Ø Runde ${StudioUI.num(c.mean_first_cast_round, 1)}`;
  }
  return unknown;
}
// the reservation of a row of runs without a stored opponent set (#1688; builder.unknown_opponents_caveat)
function unknownOpponentsCaveat(runs) {
  return runs === 1 ? "Gegnersatz unbekannt: ein Lauf, Gegner nicht gespeichert" : "Gegnersatz unbekannt: mehrere Läufe, möglicherweise verschiedene Gegner";
}
function renderDeck() {
  // SIMULATE shares the BUILD HTML entry point, but is outside the workspace
  // localization scope. Mark its pane before rendering any shared UI copy.
  if (document.documentElement?.dataset) {
    document.documentElement.dataset.studioPane = state.tab === "sim" ? "simulate" : "build";
  }
  state.renderToken = (state.renderToken || 0) + 1;
  const tabs = [
    ["list", "List"],
    ["state", "Overview"],
    ["numbers", "Metrics"],
    ["evidence", "Evidence"],
    ["plan", "Build plan"],
    ["packages", "Packages & upgrades"],
    ["check", "Check"],
    ["facts", "Bracket & gaps"],
    ["tokens", "Tokens"],
    ["compare", "Compare"],
    ["similar", "Similar decks"],
    ["diff", "Variant comparison"],
    ["modules", "Module"],
    ["primer", "Primer"],
    ["cut", "Cuts"],
    ["sim", "Simulation"],
  ];
  // Two groups keep tabs readable: looking at the deck (Analyse) and working on it (Arbeiten).
  const workTabs = new Set(["compare", "similar", "diff", "modules", "primer", "cut", "sim"]);
  const tabButton = ([key, label]) => h("button", { type: "button", class: "chip" + (state.tab === key ? " on" : ""), "aria-pressed": state.tab === key, dataset: { tab: key }, onclick: () => { state.tab = key; renderDeck(); } }, label);
  const tabGroup = (name, items) => h("div", { class: "tab-group", role: "group", "aria-label": name }, h("span", { class: "tab-group-label" }, name), ...items.map(tabButton));
  // The calm form: one select per group (the group holding the open view shows it, the other waits as a secondary select).
  // The buttons above stay for the Analysieren rail, the [ ] keys and the command mode.
  const tabSelect = (name, items) => {
    const here = items.some(([key]) => key === state.tab);
    return h("select", { class: "tab-select" + (here ? " on" : " tab-secondary"), "aria-label": name, title: `${name}: choose view`, onchange: (event) => {
      if (!event.target.value) return;
      state.tab = event.target.value; renderDeck();
      const again = $("deck-tabs").querySelector(`select[aria-label="${name}"]`);
      if (again) again.focus();
    } },
    here ? null : h("option", { value: "", selected: true }, `${name} …`),
    ...items.map(([key, label]) => h("option", { value: key, selected: state.tab === key }, label)));
  };
  const analyseTabs = tabs.filter(([key]) => !workTabs.has(key));
  const workTabItems = tabs.filter(([key]) => workTabs.has(key));
  $("deck-tabs").replaceChildren(
    h("div", { class: "tab-selects" }, tabSelect("Analyze", analyseTabs), tabSelect("Build", workTabItems)),
    tabGroup("Analyze", analyseTabs),
    tabGroup("Build", workTabItems));
  if (typeof StudioWorkbench !== "undefined") StudioWorkbench.decorateTabs($("deck-tabs"));
  const body = $("deck-body"); body.replaceChildren();
  const planPkgDeps = (tabKey) => ({
    h, api, entries, fail, roleName, openCard, add, remove, cohortName,
    poolCardById: (id) => state.byId.get(id),
    cohort: () => state.cohort,
    commander: COMMANDER,
    token: () => state.renderToken,
    isCurrent: (tok) => tok === state.renderToken && state.tab === tabKey,
  });
  ({
    list: renderList,
    state: renderOverview,
    numbers: renderNumbers,
    plan: (b) => renderBuildPlanTab(b, planPkgDeps("plan")),
    packages: (b) => renderPackagesUpgradeTab(b, planPkgDeps("packages")),
    check: renderCheck,
    facts: renderFacts,
    tokens: renderTokens,
    evidence: renderEvidence,
    compare: renderCompare,
    similar: renderSimilarDecks,
    diff: renderDiff,
    modules: renderModules,
    primer: renderPrimer,
    cut: renderCut,
    sim: renderSimulations,
  })[state.tab](body);
}
function renderTokens(body) {
  const tok = state.renderToken;
  const wrap = h("div", { class: "section" });
  body.append(wrap);
  const currentCards = entries();
  if (!currentCards.length) {
    wrap.replaceChildren(
      h("h3", {}, "Token overview (local Scryfall snapshot)"),
      h("p", { class: "muted" }, "No cards in the current deck.")
    );
    return;
  }
  wrap.replaceChildren(
    h("h3", {}, "Token overview (local Scryfall snapshot)"),
    StudioUI.loading("Loading token links …")
  );
  api("/api/tokens", "POST", { cards: currentCards, owned_only: state.ownedOnly }).then((res) => {
    if (tok !== state.renderToken || state.tab !== "tokens") return;
    const c = res.counts || {};
    const oracleCnt = c.deck_cards_with_oracle || { numerator: 0, denominator: 0 };
    const creatorCnt = c.resolved_creator_cards || { numerator: 0, denominator: 0 };
    const tokenList = res.tokens || [];
    const unresolved = res.unresolved_creators || [];

    const summaryBar = h("div", { class: "summary-bar" },
      h("span", {}, `Cards with Oracle data: ${StudioUI.num(oracleCnt.numerator, 0)} / ${StudioUI.num(oracleCnt.denominator, 0)}`),
      h("span", {}, `Resolved token producers: ${StudioUI.num(creatorCnt.numerator, 0)} / ${StudioUI.num(creatorCnt.denominator, 0)}`),
      h("span", {}, `Token types produced: ${StudioUI.num(c.distinct_tokens || 0, 0)}`),
      h("span", {}, `Unresolved producers (unknown): ${StudioUI.num(c.unresolved_creator_cards || 0, 0)}`)
    );

    let onlyCreatureCreators = Boolean(state.tokenCreatureOnly);
    const bodyHost = h("div", {});

    const drawTokensBody = () => {
      const shownTokens = onlyCreatureCreators
        ? tokenList.filter((t) => Boolean(t.has_creature_creator))
        : tokenList;

      const filterBar = h("div", { class: "chips", role: "group", "aria-label": "Filter token producers" },
        h("button", {
          type: "button",
          class: "chip" + (onlyCreatureCreators ? " on" : ""),
          "aria-pressed": String(onlyCreatureCreators),
          title: "Show only token types produced by at least one creature in the deck (relevant to creature spell triggers such as Chulane)",
          onclick: () => {
            onlyCreatureCreators = !onlyCreatureCreators;
            state.tokenCreatureOnly = onlyCreatureCreators;
            drawTokensBody();
          },
        }, "Creature producers only"),
        onlyCreatureCreators
          ? h("span", { class: "muted" }, `${StudioUI.num(shownTokens.length, 0)} of ${StudioUI.num(tokenList.length, 0)} token types`)
          : null
      );

      const tokenSection = shownTokens.length
        ? h("div", { class: "table-wrap" }, h("table", {},
            h("thead", {}, h("tr", {},
              h("th", {}, "Token"),
              h("th", {}, "Type"),
              h("th", { class: "num" }, "P/T"),
              h("th", {}, "Colors"),
              h("th", {}, "Rules text"),
              h("th", {}, "Trigger"),
              h("th", {}, "Cards in the deck that produce it")
            )),
            h("tbody", {}, ...shownTokens.map((t) => {
              const totalCreators = Number(t.creator_count || (t.creating_cards || []).length || 0);
              const creatureCreators = Number(t.creature_creator_count || 0);
              const triggerText = creatureCreators > 0
                ? `Creature (${StudioUI.num(creatureCreators, 0)}/${StudioUI.num(totalCreators, 0)})`
                : `Noncreature (0/${StudioUI.num(totalCreators, 0)})`;
              return h("tr", {},
                h("td", {}, h("b", {}, t.name)),
                h("td", {}, t.type_line || "–"),
                h("td", { class: "num" }, t.pt || "–"),
                h("td", {}, t.colors || "colorless"),
                h("td", { class: "muted" }, t.oracle_text || (t.detail_status === "PARTIAL_ALL_PARTS" ? "Details unavailable in the local token inventory" : "–")),
                h("td", { title: creatureCreators > 0 ? "At least one producer is a creature spell" : "No producer is a creature spell" },
                  h("span", { class: "badge" + (creatureCreators > 0 ? "" : " dim") }, triggerText)
                ),
                h("td", {}, ...(t.creating_cards || []).map((cr, idx) => {
                  const cardObj = state.byId.get(cr.card_id);
                  const label = `${cr.name}${cr.quantity > 1 ? ` (${StudioUI.num(cr.quantity, 0)}x)` : ""}${cr.is_creature ? " [creature]" : ""}`;
                  const link = h("button", {
                    type: "button",
                    class: "link",
                    title: cr.is_creature ? "Creature spell" : "Not a creature spell",
                    onclick: () => { if (cardObj) openCard(cardObj); },
                  }, label);
                  return idx > 0 ? h("span", {}, ", ", link) : link;
                }))
              );
            }))
          ))
        : h("p", { class: "muted" }, onlyCreatureCreators
            ? "No token links from a creature card in the current deck."
            : "No resolved token links for the current deck in the local Scryfall snapshot.");

      const unresolvedSection = unresolved.length
        ? h("div", { class: "section" },
            h("h4", {}, `Unresolved token producers (${StudioUI.num(unresolved.length, 0)} cards — status: unknown)`),
            h("div", { class: "table-wrap" }, h("table", {},
              h("thead", {}, h("tr", {},
                h("th", {}, "Card"),
                h("th", { class: "num" }, "Quantity"),
                h("th", {}, "Status"),
                h("th", {}, "Reason")
              )),
              h("tbody", {}, ...unresolved.map((u) => {
                const cardObj = state.byId.get(u.card_id);
                return h("tr", {},
                  h("td", { class: "name", onclick: () => { if (cardObj) openCard(cardObj); } }, u.name),
                  h("td", { class: "num" }, StudioUI.num(u.quantity, 0)),
                  h("td", {}, "unknown"),
                  h("td", { class: "muted" }, buildServerText(u.reason))
                );
              }))
            ))
          )
        : h("p", { class: "muted" }, "No unresolved token producers in the current deck (0 cards with unknown status).");

      bodyHost.replaceChildren(filterBar, tokenSection, unresolvedSection);
    };

    drawTokensBody();
    wrap.replaceChildren(
      h("h3", {}, "Token overview (local Scryfall snapshot)"),
      h("p", { class: "muted" }, "Derived from the local Scryfall snapshot’s all_parts token links and token records (offline, no network requests). Cards without a derivable link are shown as unknown and never guessed."),
      summaryBar,
      bodyHost
    );
  }).catch((err) => {
    wrap.replaceChildren(h("p", { class: "bad" }, StudioUI.englishError(err)));
  });
}
function renderMarkdownSafe(text) {
  const clean = String(text || "").replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim();
  if (!clean) return [h("p", { class: "muted" }, "No primer text yet.")];
  const nodes = [];
  let listItems = [];
  let codeLines = null;
  const flushList = () => {
    if (listItems.length) {
      nodes.push(h("ul", {}, ...listItems.map((it) => h("li", {}, it))));
      listItems = [];
    }
  };
  for (const rawLine of clean.split("\n")) {
    const trimmed = rawLine.trim();
    if (trimmed.startsWith("```")) {
      flushList();
      if (codeLines === null) codeLines = [];
      else {
        nodes.push(h("pre", {}, h("code", {}, codeLines.join("\n"))));
        codeLines = null;
      }
      continue;
    }
    if (codeLines !== null) {
      codeLines.push(rawLine);
      continue;
    }
    if (!trimmed) {
      flushList();
      continue;
    }
    if (trimmed.startsWith("### ")) {
      flushList();
      nodes.push(h("h5", {}, trimmed.slice(4)));
    } else if (trimmed.startsWith("## ")) {
      flushList();
      nodes.push(h("h4", {}, trimmed.slice(3)));
    } else if (trimmed.startsWith("# ")) {
      flushList();
      nodes.push(h("h3", {}, trimmed.slice(2)));
    } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      listItems.push(trimmed.slice(2));
    } else {
      flushList();
      nodes.push(h("p", {}, rawLine));
    }
  }
  flushList();
  if (codeLines !== null && codeLines.length) {
    nodes.push(h("pre", {}, h("code", {}, codeLines.join("\n"))));
  }
  return nodes;
}
function renderPrimer(body) {
  if (!state.deckId) {
    body.append(h("p", { class: "muted" }, "Choose or create a deck before editing its primer."));
    return;
  }
  const tok = state.renderToken;
  const wrap = h("div", { class: "section" });
  body.append(wrap);
  wrap.replaceChildren(h("h3", {}, "Deck primer (game plan and notes)"), StudioUI.loading("Loading primer …"));
  api(`/api/decks/${encodeURIComponent(state.deckId)}/primer`).then((res) => {
    if (tok !== state.renderToken || state.tab !== "primer") return;
    state.primerText = res.content || "";
    const previewBox = h("div", { class: "card-box" }, ...renderMarkdownSafe(state.primerText));
    const area = h("textarea", {
      id: "primer-editor",
      rows: 10,
      placeholder: `# Game plan\n- Develop mana early\n- ${StudioCommander.shortName(COMMANDER)}: protect and keep cards flowing`,
      "aria-label": "Deck primer (Markdown)",
      oninput: () => {
        previewBox.replaceChildren(...renderMarkdownSafe(area.value));
      },
    }, state.primerText);
    const metaSpan = h("span", { class: "muted" }, res.updated_at ? `Last saved: ${res.updated_at}` : "Not saved yet");
    const saveBtn = h("button", { type: "button", class: "primary", onclick: async () => {
      try {
        const saved = await api(`/api/decks/${encodeURIComponent(state.deckId)}/primer`, "PUT", { content: area.value });
        state.primerText = saved.content || "";
        metaSpan.textContent = `Last saved: ${saved.updated_at} (${StudioUI.num(state.primerText.length, 0)} characters)`;
        toast("Primer saved.");
      } catch (err) { fail(err); }
    } }, "Save primer");
    wrap.replaceChildren(
      h("h3", {}, "Deck primer (game plan and notes)"),
      h("p", { class: "muted" }, "The primer belongs to the deck and is shared by all revisions and variants. It does not affect the Tier list or strength index. You can include it at the top of an export as a // comment block."),
      area,
      h("div", { class: "actions" }, saveBtn, metaSpan),
      h("h4", {}, "Preview (Markdown)"),
      previewBox
    );
  }).catch((err) => {
    wrap.replaceChildren(h("p", { class: "bad" }, StudioUI.englishError(err)));
  });
}
function renderModules(body) {
  if (!state.deckId) {
    body.append(h("p", { class: "muted" }, "Choose or create a deck before managing its modules."));
    return;
  }
  const tok = state.renderToken;
  const wrap = h("div", { class: "section" });
  body.append(wrap);
  const reload = async () => {
    wrap.replaceChildren(h("h3", {}, "Deck modules (core and strategy packages)"), StudioUI.loading("Loading modules …"));
    try {
      const res = await api(`/api/decks/${encodeURIComponent(state.deckId)}/modules`);
      if (tok !== state.renderToken || state.tab !== "modules") return;
      const mods = res.modules || [];
      if (!state.selectedModuleIds) {
        const firstCore = mods.find((m) => m.role === "core");
        const firstPkg = mods.find((m) => m.role === "package");
        state.selectedModuleIds = new Set([firstCore && firstCore.module_id, firstPkg && firstPkg.module_id].filter(Boolean));
      } else {
        const validIds = new Set(mods.map((m) => m.module_id));
        state.selectedModuleIds = new Set([...state.selectedModuleIds].filter((id) => validIds.has(id)));
      }
      const nameInput = h("input", { type: "text", placeholder: "Module name (e.g. Core or Package A)", "aria-label": "Module name" });
      const roleSelect = h("select", { "aria-label": "Module role" },
        h("option", { value: "core" }, "Core module (core)"),
        h("option", { value: "package" }, "Strategy package (package)"));
      const saveBtn = h("button", { type: "button", class: "chip", onclick: async () => {
        const name = nameInput.value.trim();
        if (!name) { toast("Enter a module name."); return; }
        try {
          const saved = await api(`/api/decks/${encodeURIComponent(state.deckId)}/modules`, "POST", {
            name,
            role: roleSelect.value,
            cards: entries(),
          });
          if (saved.module && saved.module.module_id) state.selectedModuleIds.add(saved.module.module_id);
          toast(`Module “${name}” saved (${StudioUI.num(deckTotal(), 0)} cards).`);
          reload();
        } catch (err) { fail(err); }
      } }, "Save working list as a module");
      const seedBtn = h("button", { type: "button", class: "chip", onclick: async () => {
        try {
          const seeded = await api(`/api/decks/${encodeURIComponent(state.deckId)}/modules/seed`, "POST", {
            cards: entries(),
            core_name: "Core",
            package_name: "Package A",
          });
          state.selectedModuleIds = new Set((seeded.modules || []).map((m) => m.module_id));
          toast("Split the working list into “Core” (commander and lands) and “Package A” (nonlands).");
          reload();
        } catch (err) { fail(err); }
      } }, "Split working list into Core and Package A");

      const loadCompiledIntoDiff = (comp) => {
        if (!comp || !Array.isArray(comp.cards) || !comp.cards.length) {
          toast("The compiled list is empty.");
          return;
        }
        state.list.clear();
        state.commanderIds = [];
        for (const c of comp.cards) {
          if (c.zone === "commander") state.commanderIds.push(c.card_id);
          else state.list.set(c.card_id, Number(c.quantity || 1));
        }
        if (state.baseRevision) state.diffBaseRev = state.baseRevision;
        markDirty();
        state.tab = "diff";
        renderAll();
        toast(`Compiled list (${StudioUI.num(comp.total_cards, 0)} cards) loaded into the variant comparison.`);
      };

      const compileOut = h("div", { class: "section" });
      const runCompile = async (saveRev, openInDiff = false) => {
        const chosen = [...state.selectedModuleIds];
        if (!chosen.length) { toast("Select at least one core module and one package."); return; }
        compileOut.replaceChildren(StudioUI.loading("Compiling modules …"));
        try {
          const comp = await api(`/api/decks/${encodeURIComponent(state.deckId)}/modules/compile`, "POST", {
            module_ids: chosen,
            owned_only: $("f-free") ? $("f-free").checked : true,
            save: Boolean(saveRev),
          });
          if (openInDiff) {
            loadCompiledIntoDiff(comp);
            return;
          }
          const statusCls = comp.valid ? "ok" : "bad";
          const statusTxt = comp.valid
            ? `Valid 100-card deck (${StudioUI.num(comp.total_cards, 0)} / ${StudioUI.num(comp.target_cards, 0)} cards)`
            : `Check failed (${StudioUI.num(comp.total_cards, 0)} / ${StudioUI.num(comp.target_cards, 0)} cards)`;
          const issueNodes = (comp.issues || []).map((iss) =>
            h("li", { class: iss.severity === "error" ? "bad" : "warn" }, buildIssueText(iss)));
          const exportArea = h("textarea", { rows: 6, readonly: true, "aria-label": "Compiled deck list" }, comp.export ? comp.export.moxfield : "");
          compileOut.replaceChildren(
            h("h4", {}, "Compilation result"),
            h("p", {},
              h("span", { class: "pill " + statusCls }, statusTxt),
              " ",
              h("span", { class: "muted" }, `Target variant: ${comp.branch}`),
              comp.saved && comp.revision_id ? h("span", { class: "pill ok ml-1" }, `Saved: ${comp.revision_id}`) : ""),
            issueNodes.length ? h("ul", {}, ...issueNodes) : h("p", { class: "muted" }, "No construction errors or card conflicts found."),
            h("div", { class: "actions" },
              h("button", { type: "button", class: "chip", onclick: () => loadCompiledIntoDiff(comp) }, "Compare with current revision")
            ),
            h("label", {}, "Text export (Moxfield / Studio import):", exportArea)
          );
          if (comp.saved) {
            toast(`Compiled deck saved as variant “${comp.branch}”.`);
            await loadDecks();
          }
        } catch (err) {
          compileOut.replaceChildren();
          fail(err);
        }
      };

      const modTable = mods.length
        ? h("div", { class: "table-wrap" }, h("table", {},
            h("thead", {}, h("tr", {},
              h("th", {}, "Select"),
              h("th", {}, "Module"),
              h("th", {}, "Role"),
              h("th", { class: "num" }, "Cards"),
              h("th", {}, "Actions"))),
            h("tbody", {}, ...mods.map((m) => h("tr", {},
              h("td", {}, h("input", {
                type: "checkbox",
                checked: state.selectedModuleIds.has(m.module_id),
                "aria-label": `Module ${m.name}: select`,
                onchange: (ev) => {
                  if (ev.target.checked) state.selectedModuleIds.add(m.module_id);
                  else state.selectedModuleIds.delete(m.module_id);
                },
              })),
              h("td", { class: "name" }, m.name),
              h("td", {}, h("span", { class: "pill " + (m.role === "core" ? "ok" : "") }, m.role === "core" ? "Core" : "Package")),
              h("td", { class: "num" }, `${StudioUI.num(m.total_cards, 0)} (${StudioUI.num(m.commander_cards, 0)} Cmd)`),
              h("td", { class: "actions" },
                h("button", { type: "button", class: "chip", onclick: () => {
                  state.list.clear();
                  state.commanderIds = [];
                  for (const c of m.cards || []) {
                    if (c.is_commander) state.commanderIds.push(c.card_id);
                    else state.list.set(c.card_id, c.qty);
                  }
                  if (!state.commanderIds.length && state.decks) {
                    const curDeck = state.decks.find((d) => d.deck_id === state.deckId);
                    if (curDeck && curDeck.commanders) {
                      for (const cmdName of curDeck.commanders) {
                        const found = state.pool.find((p) => p.oracle_name === cmdName);
                        if (found) state.commanderIds.push(found.card_id);
                      }
                    }
                  }
                  markDirty();
                  renderAll();
                  toast(`Module “${m.name}” loaded into the working list.`);
                } }, "Load into list"),
                h("button", { type: "button", class: "chip", onclick: async () => {
                  try {
                    await api(`/api/decks/${encodeURIComponent(state.deckId)}/modules`, "POST", {
                      module_id: m.module_id,
                      name: m.name,
                      role: m.role,
                      sort_order: m.sort_order,
                      cards: entries(),
                    });
                    toast(`Module “${m.name}” updated.`);
                    reload();
                  } catch (err) { fail(err); }
                } }, "Overwrite"),
                h("button", { type: "button", class: "chip", onclick: async () => {
                  try {
                    await api(`/api/decks/${encodeURIComponent(state.deckId)}/modules/${encodeURIComponent(m.module_id)}`, "DELETE");
                    state.selectedModuleIds.delete(m.module_id);
                    toast(`Module “${m.name}” deleted.`);
                    reload();
                  } catch (err) { fail(err); }
                } }, "Delete")))))))
        : h("p", { class: "muted" }, "No modules saved for this deck. Split the current working list or save it as a module.");

      wrap.replaceChildren(
        h("h3", {}, "Deck modules (core and strategy packages)"),
        h("p", { class: "muted" }, "A deck has exactly one shared core module (e.g. commander, lands, and staples) and at least one interchangeable strategy package. Duplicate nonbasic cards are reported as conflicts, never silently merged."),
        h("div", { class: "actions" }, nameInput, roleSelect, saveBtn, seedBtn),
        modTable,
        mods.length ? h("div", { class: "actions" },
          h("button", { type: "button", class: "chip", onclick: () => runCompile(false) }, "Check and compile selected modules"),
          h("button", { type: "button", class: "chip", onclick: () => runCompile(false, true) }, "Compare with current revision"),
          h("button", { type: "button", class: "primary", onclick: () => runCompile(true) }, "Compile to 100 cards and save as variant")) : "",
        compileOut
      );
    } catch (err) {
      wrap.replaceChildren(h("p", { class: "bad" }, StudioUI.englishError(err)));
    }
  };
  reload();
}
function renderOverview(body) {
  if (typeof renderDeckOverview !== "function") {
    body.append(h("p", { class: "muted" }, "Could not load overview."));
    return;
  }
  const reference = (state.shapes || []).find((row) => row.cohort === state.cohort) || {};
  renderDeckOverview(body, {
    h, api, entries, fail, cohortName, roleName, bars, qty, deckTotal, add,
    poolCardById: (id) => state.byId.get(id),
    openCard: (cardId) => { const card = typeof cardId === "string" ? state.byId.get(cardId) : cardId; if (card) openCard(card); },
    deckCards,
    commanderCards: () => state.commanderIds.map((id) => state.byId.get(id)).filter(Boolean),
    shape: state.shape,
    reference,
    deckRoles: state.deckRoles,
    pool: state.pool,
    includeUnowned: Boolean(state.includeUnowned),
    small: state.small,
    cohort: state.cohort,
    combos: state.combos,
    issues: state.issues,
    dirty: state.dirty,
    deckId: state.deckId,
    branch: state.branch,
    changeSeq: state.changeSeq,
    commander: COMMANDER,
    getLandAdvisor: () => state.landAdvisor,
    setLandAdvisor: (v) => { state.landAdvisor = v; },
    getCastability: () => state.castability,
    setCastability: (v) => { state.castability = v; },
    getDeckFacts: () => state.deckFacts,
    setDeckFacts: (v) => { state.deckFacts = v; },
    getDeckDoctor: () => state.deckDoctor,
    setDeckDoctor: (v) => { state.deckDoctor = v; },
    getLayers: () => state.layers,
    setLayers: (v) => { state.layers = v; },
    token: () => state.renderToken,
    isCurrent: (tok) => tok === state.renderToken && state.tab === "state",
  });
}
// BUILD-only presentation adapter; the active SIMULATE workstream owns
// deckseries.js. Preserve its evidence, renderer structure and source notes.
const BUILD_SERIES_COPY = new Map([
  ["Simulation zu diesem Vergleich (SIMULIERT)", "Simulation for this comparison (SIMULATED)"],
  ["SIMULATED_RESULT: gespeicherte Serie genau dieser beiden Stände, nicht Teil der Tierliste und nie mit anderen Zahlen summiert.", "SIMULATED_RESULT: the saved series for these exact revisions. Not part of the Tier list and never added to other figures."],
  ["kein Befund: Serien konnten nicht gelesen werden (unbekannt, nicht 0).", "No finding: series could not be read (unknown, not zero)."],
  ["kein Befund: der geöffnete Stand ist nicht gespeichert (unbekannt, nicht 0).", "No finding: the open revision is not saved (unknown, not zero)."],
  ["kein Befund: die Antwort enthält keine Serienliste (unbekannt, nicht 0).", "No finding: no series list was returned (unknown, not zero)."],
  ["kein Befund (keine Serie je Karte gespeichert; unbekannt, nicht 0)", "No finding (no per-card series is stored; unknown, not zero)"],
  ["Stand-Bezug des Befunds darunter: gemessen an main bzw. dessen direktem Vorgänger, unabhängig davon, welcher Stand geöffnet ist.", "The finding below is tied to main or its direct predecessor, regardless of which revision is open."],
  ["Reifegrad: kein Reifegrad (kein Befund)", "Evidence maturity: unavailable (no finding)"],
  ["kein Reifegrad (Beleg fehlt)", "Evidence maturity unavailable (evidence missing)"],
  ["R0 (Kontrolle, keine Bestätigung)", "R0 (control, not confirmation)"],
  ["empfehlungsfähig", "eligible for recommendation"],
  ["Befund zum aktuellen Stand", "Finding for the current revision"],
  ["Befund zum direkten Vorgänger", "Finding for the direct predecessor"],
  ["Befund zu einem anderen Stand (nicht der aktuelle)", "Finding for another revision (not the current one)"],
]);
function buildSeriesText(text) {
  if (typeof text !== "string") return text;
  if (BUILD_SERIES_COPY.has(text)) return BUILD_SERIES_COPY.get(text);
  if (text.startsWith("kein Befund: keine gespeicherte Serie für genau diese beiden Stände")) {
    const caveat = text.includes("ältere Serien nicht geprüft") ? " (older series were not checked)" : "";
    return `No finding: no saved series for these exact revisions${caveat} (unknown, not zero).`;
  }
  if (text.startsWith("Serie vom ") || text.startsWith("Ergebnis (simuliert): ")) {
    return text.replace(/^Serie vom /, "Series dated ").replace(/^Ergebnis \(simuliert\): /, "Result (simulated): ")
      .replace(/ · Tisch /, " · Table ").replace(/Tisch mit (\d+) Sitzen/g, "$1-seat table")
      .replace("Tischgröße unbekannt", "Table size unknown")
      .replace("Paare unbekannt", "Pair count unknown")
      .replace("Vergleichsbasis", "base revision").replace("geöffneter Stand", "open revision")
      .replace("belegt besser (B gegenüber A)", "evidence favors B over A")
      .replace("belegt schlechter (B gegenüber A)", "evidence favors A over B")
      .replace("Hinweis besser (nicht belegt, unbestätigt; B gegenüber A)", "unconfirmed hint in favor of B over A")
      .replace("Hinweis schlechter (nicht belegt, unbestätigt; B gegenüber A)", "unconfirmed hint in favor of A over B")
      .replace("Zufallsbasis", "chance baseline");
  }
  return text.replace(/^nicht empfehlungsfähig: /, "not eligible for recommendation: ");
}
const buildSeriesH = (tag, attrs, ...items) => h(tag, attrs, ...items.map(buildSeriesText));
function renderCut(body) {
  renderCutLab(body, {
    h, evidenceH: buildSeriesH, api, entries, fail, roleName, openCard, add, remove, qty, deckCards,
    token: () => state.renderToken,
    isCurrent: (token) => token === state.renderToken && state.tab === "cut",
    deckId: () => `${state.deckId}::${state.branch}`, // the cut state belongs to one variant
    commanderIds: () => state.commanderIds,
    total: deckTotal,
    card: (cardId) => state.byId.get(cardId),
    pool: () => state.pool,
    inDeck: (cardId) => qty(cardId) > 0,
    cohort: () => state.cohort,
    reference: () => (state.shapes || []).find((row) => row.cohort === state.cohort),
    saveRevision: () => saveRevision(),
    rerender: () => renderDeck(),
    swap: (cutId, addId) => { const out = state.byId.get(cutId); const into = state.byId.get(addId); if (out && into) { remove(out); add(into); } },
  });
}
// Shared hooks for the deck tabs kept in their own files (deckfacts.js, castability.js).
function deckDeps(tab) {
  return {
    h, api, entries, fail, roleName,
    card: (cardId) => state.byId.get(cardId),
    cardImageUrl,
    open: (cardId) => { const card = state.byId.get(cardId); if (card) openCard(card); },
    token: () => state.renderToken,
    isCurrent: (token) => token === state.renderToken && state.tab === tab,
  };
}
function renderFacts(body) { renderDeckFacts(body, deckDeps("facts")); }
function renderEvidence(body) { renderDeckEvidence(body, { ...deckDeps("evidence"), cohort: state.cohort, cohortName }); }
function renderAll() { renderHeader(); renderPool(); renderDeck(); }

async function renderSwapBox(into, card, initialMode = null) {
  const inDeck = qty(card.card_id) > 0;
  let mode = initialMode || (inDeck ? "replace" : "cut");
  let sortBy = "hits";
  const load = async () => {
    into.replaceChildren(h("h3", {}, "Swap helper (same role)"), h("p", { class: "muted" }, "Loading candidates …"));
    try {
      const res = await api("/api/swap", "POST", {
        commander: COMMANDER,
        deck_card_ids: [...state.list.keys()],
        card_id: card.card_id,
        mode,
        cohort: state.cohort,
        universe: state.universe || null,
        exclude_marked: true,
        sort_by: sortBy,
        ...(state.deckId ? { deck_id: state.deckId, branch: state.branch || "main" } : {}),
      });
      const modeSwitch = h("div", { class: "actions" },
        h("button", { type: "button", class: "chip" + (mode === "replace" ? " on" : ""), onclick: () => { mode = "replace"; load(); } }, inDeck ? "Find a replacement in the pool" : "Other pool cards in this role"),
        h("button", { type: "button", class: "chip" + (mode === "cut" ? " on" : ""), onclick: () => { mode = "cut"; load(); } }, inDeck ? "Cut candidates in the deck" : "Which card could you cut?"),
        h("button", { type: "button", class: "chip" + (sortBy === "hits" ? " on" : ""), onclick: () => { sortBy = "hits"; load(); } }, "Sort: usage"),
        h("button", { type: "button", class: "chip" + (sortBy === "lift" ? " on" : ""), onclick: () => { sortBy = "lift"; load(); } }, "Sort: lift"));
      if (!res.roles || !res.roles.length) {
        into.replaceChildren(h("h3", {}, "Swap helper (same role)"), modeSwitch, h("p", { class: "muted" }, res.note || "No role is stored for this card."));
        return;
      }
      const roleBadges = res.roles.map((r) => roleName(r)).join(", ");
      const fmtDe = StudioUI.num;
      const fmtInt = (v) => StudioUI.num(Number(v), 0);
      const headerNote = h("p", { class: "note" },
        `Roles: ${roleBadges} · Sorted by ${sortBy === "lift" ? "Lift (against global EDHREC usage)" : "Usage"} in “${cohortName(res.source_label)}” (denominator: ${fmtInt(res.of)} decks). `,
        res.small_sample ? h("span", { class: "pill low" }, `Small sample (< ${fmtInt(state.small)} decks)`) : null,
        res.unknown_count ? ` · ${fmtInt(res.unknown_count)} cards with an unknown value appear at the end (unknown never means rarely played).` : "",
        ` Lift is shown only when at least ${fmtInt(res.lift_min_n)} source decks in the cohort include this card and its global share is known.`,
        res.history && res.history.truncated ? ` Prior revisions: only the last ${fmtInt(res.history.revisions_checked)} were checked.` : "");
      const orderNote = res.order_rule ? h("p", { class: "muted" }, buildServerText(res.order_rule)) : null;
      const compare = res.compare_groups || [];
      const compareKeys = compare.map((g) => g.key);
      const showOwnGroup = compare.length > 0 && !compareKeys.includes(res.source_label);
      const fmtGroup = (fig) => (fig && fig.decks !== null && fig.decks !== undefined && fig.of ? `${fmtInt(fig.decks)}/${fmtInt(fig.of)}` : "unknown");
      if (!res.candidates || !res.candidates.length) {
        into.replaceChildren(h("h3", {}, "Swap helper (same role)"), modeSwitch, ...[headerNote, orderNote].filter(Boolean), h("p", { class: "muted" }, "No eligible cards with the same role found."));
        return;
      }
      const shown = res.candidates.slice(0, 10);
      const tbl = h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {},
          h("th", {}, mode === "replace" ? "Replacement candidate (available in pool)" : "Candidate in the deck (to cut)"),
          h("th", {}, `Shared roles (k of ${fmtInt(res.target_role_count || (res.roles || []).length)})`),
          ...(compare.length ? compare.map((g) => h("th", { class: "num" }, `Decks ${g.key} n/N (N=${g.decks ? fmtInt(g.decks) : "unknown"})`)) : []),
          ...(!compare.length || showOwnGroup ? [h("th", { class: "num" }, `Decks ${cohortName(res.source_label)} n/N`)] : []),
          h("th", { class: "num" }, `Share (${cohortName(res.source_label)})`),
          h("th", { class: "num" }, `Lift (${cohortName(res.source_label)}, n ≥ ${fmtInt(res.lift_min_n)})`),
          h("th", {}, "Simulation (simulated, evidence maturity)"),
          h("th", {}, ""))),
        h("tbody", {}, shown.map((cand) => {
          const other = state.byId.get(cand.card_id);
          const freqText = cand.decks_known && cand.decks !== null && cand.of ? `${fmtInt(cand.decks)}/${fmtInt(cand.of)}` : "unknown";
          const pctText = cand.decks_known && cand.share !== null ? `${fmtDe(100 * cand.share, 1)} %` : "unknown";
          const liftThin = cand.decks_known && cand.decks !== null && cand.decks < res.lift_min_n;
          const liftText = cand.lift === null || cand.lift === undefined
            ? (liftThin ? `unknown (${fmtInt(cand.decks)} of ${fmtInt(cand.of)} < ${fmtInt(res.lift_min_n)})` : "unknown")
            : fmtDe(cand.lift, 2);
          const removed = cand.removed_before
            ? h("div", { class: "muted" }, `last included in revision ${cand.removed_before.revision_id}${cand.removed_before.created_at ? " (" + cand.removed_before.created_at.slice(0, 16).replace("T", " ") + ")" : ""}`)
            : null;
          let actionBtn = null;
          if (mode === "replace" && other) {
            if (inDeck && maxCopies(other) > 0) {
              actionBtn = h("button", { type: "button", class: "small", onclick: () => { remove(card); add(other); openCard(other, "replace"); } }, "Swap");
            } else if (!inDeck && maxCopies(other) > 0) {
              actionBtn = h("button", { type: "button", class: "small", onclick: () => { add(other); openCard(card, mode); } }, "+");
            }
          } else if (mode === "cut" && other) {
            if (!inDeck && maxCopies(card) > 0) {
              actionBtn = h("button", { type: "button", class: "small", onclick: () => { remove(other); add(card); openCard(card, "replace"); } }, "Swap for this card");
            } else if (inDeck) {
              actionBtn = h("button", { type: "button", class: "small", onclick: () => { remove(other); openCard(card, "cut"); } }, "Cut");
            }
          }
          return h("tr", { class: res.small_sample ? "low" : "" },
            h("td", { class: "name", onclick: () => { if (other) openCard(other); } }, cand.name, removed),
            h("td", {}, `${fmtInt(cand.shared_role_count)} of ${fmtInt(cand.target_role_count)}: ` + (cand.shared_roles || []).map((r) => roleName(r)).join(", ")),
            ...(compare.length ? compare.map((g) => h("td", { class: "num" }, fmtGroup(cand.groups && cand.groups[g.key]))) : []),
            ...(!compare.length || showOwnGroup ? [h("td", { class: "num" }, freqText)] : []),
            h("td", { class: "num" }, pctText),
            h("td", { class: "num", title: buildServerText(cand.lift_unknown_reason) }, liftText,
              !liftThin && cand.lift_unknown_reason && (cand.lift === null || cand.lift === undefined)
                ? h("div", { class: "note note-compact" }, buildServerText(cand.lift_unknown_reason)) : null),
            h("td", {}, deckSeriesCardEvidence(buildSeriesH)),
            h("td", {}, actionBtn));
        }))));
      into.replaceChildren(h("h3", {}, "Swap helper (same role)"), modeSwitch, ...[headerNote, orderNote, tbl].filter(Boolean));
    } catch (error) {
      into.replaceChildren(h("h3", {}, "Swap helper (same role)"), h("p", { class: "muted" }, "Could not read swap candidates: " + StudioUI.englishError(error)));
    }
  };
  await load();
}

// ---------- card window ----------
function closeModal() { state.modalCardId = null; $("modal").hidden = true; }
async function openCard(card) {
  state.modalCardId = card.card_id;
  const initialSwapMode = arguments.length > 1 ? arguments[1] : null;
  const box = $("modal-box"); box.className = ""; box.replaceChildren();
  let face = "front";
  const picture = card.has_image ? image(card, "big") : h("div", { class: "muted" }, "No image in the card data.");
  const left = h("div", {}, picture, card.has_back ? h("div", { class: "actions" }, h("button", { type: "button", onclick: () => { face = face === "front" ? "back" : "front"; picture.src = cardImageUrl(card, face); } }, "Back / front")) : null);
  const note = h("textarea", { placeholder: "Your note for this card" }); note.value = card.note;
  const saveMark = async (change) => {
    Object.assign(card, change);
    try { await api(`/api/cards/${encodeURIComponent(card.card_id)}/mark`, "PUT", { favorite: card.favorite, excluded: card.excluded, note: card.note }); renderPool(); openCard(card, initialSwapMode); }
    catch (error) { fail(error); }
  };
  const labelInput = h("input", { type: "text", id: "card-labels", placeholder: "Archetype labels, separated by commas", maxlength: "400" }); labelInput.value = card.labels.join(", ");
  const saveLabels = async () => {
    try {
      const done = await api(`/api/cards/${encodeURIComponent(card.card_id)}/labels`, "PUT", { labels: labelList(labelInput.value) });
      card.labels = done.labels; renderLabelFilter(); renderPool(); openCard(card, initialSwapMode);
    } catch (error) { fail(error); }
  };
  const count = qty(card.card_id);
  const frequencies = h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Source decks"), h("th", { class: "num" }, "with card"), h("th", { class: "num" }, "Decks"), h("th", { class: "num" }, "Share"))),
    h("tbody", {}, visibleCohortEntries(state.cohorts).map(([key]) => { const f = freq(card, key); return h("tr", { class: f.total < state.small ? "low" : "" }, h("td", {}, cohortName(key)), h("td", { class: "num" }, f.hits === null ? "unknown" : StudioUI.num(f.hits, 0)), h("td", { class: "num" }, StudioUI.num(f.total, 0)), h("td", { class: "num" }, f.hits !== null && f.total ? StudioUI.pct(f.share, 1) : "unknown")); }))));
  const swapBox = h("div", { id: "swap-helper-box" });
  const duelBox = h("div", { id: "card-duel-box" });
  const trendBox = h("div", { id: "card-trend-box" });
  const strengthBox = h("div", { id: "card-strength-box" });
  // WP-6 (T2): "Kartenverständnis (Modellurteil)" with the single ratings; the server shows it only for Chulane
  const understandingBox = h("div", { id: "card-understanding-box" });
  const understandingV4Box = h("div", { id: "card-understanding-v4-box" });
  const extra = h("div", {}, h("p", { class: "muted" }, "Loading EDHREC rows."));
  const right = h("div", {},
    h("h2", {}, card.name, " ", tierMark(card)), h("div", {}, mana(card.mana_cost), " ", h("span", { class: "muted" }, card.type_line), card.power !== null ? ` · ${card.power}/${card.toughness}` : ""),
    h("p", { class: "pre-line" }, card.text),
    card.roles.length ? h("p", {}, card.roles.map((role) => h("span", { class: "chip chip-static mr-1" }, roleName(role)))) : null,
    h("p", { class: "note" }, `Collection: ${StudioUI.num(card.owned, 0)} owned, ${StudioUI.num(card.available, 0)} available` + (card.reserved ? `, ${StudioUI.num(card.reserved, 0)} reserved` : "") + ` · Card data: ${card.fact_source === "scryfall" ? "Scryfall" : "your spreadsheet"}` + (card.edhrec_rank ? ` · EDHREC rank ${StudioUI.num(card.edhrec_rank, 0)}` : "") + (card.game_changer ? " · Game Changer" : "") + ` · Simulator: ${StudioUI.simStatusLabel(card.sim_status)}`),
    unownedReasonsText(card) ? h("p", { class: "note" }, "Purchase selection: ", card.selected_by.map((key) => h("span", { class: "chip chip-static mr-1" }, UNOWNED_REASON_LABELS[key] || key))) : null,
    allocationDetail(h, card),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "primary", disabled: count >= maxCopies(card), onclick: () => { add(card); openCard(card); } }, "Add to deck"),
      count ? h("button", { type: "button", onclick: () => { remove(card); openCard(card); } }, `Remove from deck (${StudioUI.num(count, 0)})`) : null,
      h("button", { type: "button", onclick: () => saveMark({ favorite: !card.favorite }) }, card.favorite ? "★ Favorite" : "☆ Favorite"),
      h("button", { type: "button", onclick: () => saveMark({ excluded: !card.excluded }) }, card.excluded ? "Remove exclusion" : "Exclude"),
      h("button", { type: "button", onclick: closeModal }, "Close")),
    note, h("div", { class: "actions" }, h("button", { type: "button", onclick: () => saveMark({ note: note.value }) }, "Save note")),
    swapBox,
    duelBox,
    h("h3", {}, "Archetype labels"),
    card.labels.length ? h("p", { id: "card-label-chips" }, card.labels.map((name) => h("span", { class: "chip chip-static mr-1" }, name))) : h("p", { class: "muted" }, "No labels. Labels organize your cards and never count as a rating."),
    h("div", { class: "actions" }, labelInput, h("button", { type: "button", id: "card-labels-save", onclick: saveLabels }, "Save labels")),
    h("h3", {}, "Usage in source decks"), frequencies, h("p", { class: "note" }, "Yellow: cohort with fewer than 30 decks."),
    h("p", {}, h("a", { href: `decks.html?commander=${encodeURIComponent(COMMANDER)}&must=${encodeURIComponent(card.name)}`, class: "chip" }, "Open source decks with this card in the Deck browser →")),
    trendBox,
    card.universe && activeScope() ? h("p", { class: "note" }, `In ${activeScope().label}: ${card.universe.filter_card ? "Universe filter card (included by definition in every deck of the subset, without a count)" : card.universe.matched ? `${StudioUI.num(card.universe.hits, 0)}/${StudioUI.num(card.universe.denominator, 0)} decks (usage count, not strength)` : card.universe.reason === "UNIVERSE_EMPTY" ? "unknown (the deck universe is empty)" : "unknown (no deck in the universe names this card under a known name)"}`) : null,
    card.universe && state.universeInfo && state.universeInfo.subset_note ? h("p", { class: "note" }, buildServerText(state.universeInfo.subset_note)) : null, strengthBox, understandingV4Box, understandingBox, extra);
  box.append(left, right); $("modal").hidden = false;
  if (!state.commanderIds.includes(card.card_id) && !card.basic) renderSwapBox(swapBox, card, initialSwapMode);
  if (!state.commanderIds.includes(card.card_id) && !card.basic) renderDuelBox(duelBox, card, {
    h, api, fail, roleName, commander: COMMANDER,
    groupName: (group) => GROUP_NAMES[group] || group,
    pool: () => state.pool,
    deckCardIds: () => [...state.commanderIds, ...state.list.keys()],
    cohort: () => state.cohort,
    cohortLabel: () => cohortName(state.cohort),
  });
  renderCardTrendBox(trendBox, card, {
    h,
    loadTrend: () => loadCardTrend(),
    onSettingsChange: (days, bracket, source) => {
      state.cardTrendDays = days;
      state.cardTrendBracket = bracket;
      state.cardTrendSource = source;
      state.cardTrend = null;
      state.cardTrendReq = null;
      loadCardTrend();
    },
  });
  showStrengthBreakdown(strengthBox, card);
  StudioKartenverstaendnis.fillV4(understandingV4Box, h, api, card.card_id, COMMANDER);
  StudioKartenverstaendnis.fill(understandingBox, h, api, card.card_id, COMMANDER);
  try {
    const detail = await api(`/api/cards/${encodeURIComponent(card.card_id)}?${StudioCommander.query}&cohort=${encodeURIComponent(state.cohort)}`);
    const parts = [];
    if (detail.used_in && detail.used_in.length) {
      parts.push(h("h3", {}, "Used in saved variants"),
        h("p", {}, detail.used_in.map((u) => `${u.name} (${u.branch})`).join(" · ")));
    }
    if (state.universe || state.subset) {
      try {
        const co = await api(`/api/cards/${encodeURIComponent(card.card_id)}/cooccurrence?limit=25&commander=${encodeURIComponent(COMMANDER)}` + (state.universe ? `&profile=${encodeURIComponent(state.universe)}` : "") + state.subsetNames.map((name) => `&must_contain=${encodeURIComponent(name)}`).join(""));
        if (co.decks_with_card === null) {
          parts.push(h("h3", {}, `Played together in deck universe ${co.profile || "all decks"}`), h("p", { class: "muted" }, "unknown: the card does not appear in the deck universe"));
        } else {
          const smallCo = co.decks_with_card < state.small;
          parts.push(h("h3", {}, `Played together in deck universe ${co.profile || "all decks"} (denominator: ${StudioUI.num(co.decks_with_card, 0)} decks with this card, ${co.subset_note ? "Subset" : "Deck universe"}: ${StudioUI.num(co.denominator, 0)} decks) `, smallCo ? h("span", { class: "pill low" }, `Small sample (< ${StudioUI.num(state.small, 0)} decks)`) : null),
            h("div", { class: "table-wrap" }, h("table", {},
              h("thead", {}, h("tr", {}, h("th", {}, "Card"), h("th", { class: "num" }, "together / with card"), h("th", { class: "num" }, "Share"), h("th", { class: "num" }, "Lift"), h("th", {}, "Combo partner"))),
              h("tbody", {}, co.pairs.map((pair) => h("tr", { class: smallCo ? "low" : "" },
                h("td", {}, pair.card_name),
                h("td", { class: "num" }, `${StudioUI.num(pair.decks_together, 0)}/${StudioUI.num(co.decks_with_card, 0)}`),
                h("td", { class: "num" }, `${StudioUI.num(100 * pair.decks_together / co.decks_with_card, 1)} %`),
                h("td", { class: "num" }, pair.lift === null ? "unknown" : StudioUI.num(pair.lift, 2)),
                h("td", {}, pair.combo_partner ? "yes (Spellbook combo)" : "–")))))),
            h("p", { class: "note" }, "Counts only, within the selected deck universe. Lift is the share among decks with this card divided by the share across the entire universe. Above 1 means they are played together disproportionately often. Combo partners are both listed in a verified Spellbook combo for this commander." + (co.excluded_no_date ? ` ${StudioUI.num(co.excluded_no_date, 0)} Decks without timestamps are excluded by the date filter.` : "")),
            ...(co.subset_note ? [h("p", { class: "note" }, `${buildServerText(co.subset_note)}. The denominator ${StudioUI.num(co.denominator, 0)} is this subset, not all decks for the commander.${co.filter_card ? " This is a filter card: it appears in every deck of the subset." : ""}`)] : []));
        }
      } catch (error) { parts.push(h("p", { class: "muted" }, "Could not read deck-universe co-occurrence: " + StudioUI.englishError(error))); }
    }
    if (!state.universe && !state.subset && detail.cooccurrence && detail.cooccurrence.cards && detail.cooccurrence.cards.length) {
      const co = detail.cooccurrence;
      const smallCo = co.card_decks < state.small;
      const coRows = co.cards.filter((item) => {
        const other = state.byId.get(item.card_id);
        return !state.commanderIds.includes(item.card_id) && (!other || !other.basic);
      });
      parts.push(h("h3", {}, `Played together in source decks (${cohortName(co.cohort)}, denominator: ${StudioUI.num(co.card_decks, 0)} decks with this card) `, smallCo ? h("span", { class: "pill low" }, `Small sample (< ${StudioUI.num(state.small, 0)} decks)`) : null),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Card in your collection (excluding basic lands)"), h("th", { class: "num" }, "together / denominator"), h("th", { class: "num" }, "Share"), h("th", { class: "num" }, "Lift"), h("th", {}, "Combo partner"), h("th", {}, ""))),
          h("tbody", {}, coRows.map((item) => {
            const other = state.byId.get(item.card_id);
            const liftVal = item.lift === null || item.lift === undefined ? "unknown" : StudioUI.num(item.lift, 2);
            return h("tr", { class: smallCo ? "low" : "" },
              h("td", { class: "name", onclick: () => { if (other) openCard(other); } }, item.name),
              h("td", { class: "num" }, `${StudioUI.num(item.both_hits, 0)}/${StudioUI.num(item.card_decks, 0)}`),
              h("td", { class: "num" }, `${StudioUI.num(100 * item.share, 1)} %`),
              h("td", { class: "num" }, liftVal),
              h("td", {}, item.combo_partner ? "yes (Spellbook)" : "–"),
              h("td", {}, other && !qty(other.card_id) && maxCopies(other) > 0 ? h("button", { class: "small", type: "button", onclick: () => { add(other); openCard(card); } }, "+") : null));
          })))),
        h("p", { class: "note" }, "Counts only, within the source decks in this cohort. Lift is the share with this card divided by the cohort share. Combo partners are from the verified Spellbook list."));
    }
    if (detail.neutral_boards && detail.neutral_boards.sections && detail.neutral_boards.sections.length) {
      const nb = detail.neutral_boards;
      parts.push(h("h3", {}, "Neutral non-mainboard sections (batch sources)"),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Section"), h("th", { class: "num" }, "Sources with card / sources with section"), h("th", { class: "num" }, "Batch total"), h("th", { class: "num" }, "Share within section"))),
          h("tbody", {}, nb.sections.map((sec) => h("tr", {},
            h("td", {}, sec.section),
            h("td", { class: "num" }, `${StudioUI.num(sec.hits, 0)}/${StudioUI.num(sec.section_sources, 0)}`),
            h("td", { class: "num" }, StudioUI.num(sec.batch_sources, 0)),
            h("td", { class: "num" }, `${StudioUI.num(100 * sec.share_of_section, 1)} %`)))))),
        h("p", { class: "note" }, "Neutral categories supplied by deck authors (maybeboard = under consideration, cuts = set aside by the author). They are not a negative rating and never mix with mainboard frequencies."));
    }
    if (detail.simulations && detail.simulations.length) {
      parts.push(h("h3", {}, "Simulation results"),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Pod (Pin)"), h("th", { class: "num" }, "Games offered"), h("th", { class: "num" }, "Games cast"), h("th", { class: "num" }, "uncast"), h("th", { class: "num" }, "First cast round (censored, n/N)"), h("th", {}, "Time in hand"))),
          h("tbody", {}, detail.simulations.map((s) => h("tr", {},
            h("td", {}, `${s.pod} (${s.engine_pin})`),
            h("td", { class: "num" }, `${StudioUI.num(s.games_offered, 0)}/${StudioUI.num(s.games_completed, 0)}`),
            h("td", { class: "num" }, `${StudioUI.num(s.games_cast_after_offer, 0)}/${StudioUI.num(s.games_offered, 0)}`),
            h("td", { class: "num" }, StudioUI.num(s.games_rotted, 0)),
            h("td", { class: "num" }, formatCensoredFirstCastRound(s, true)),
            h("td", { class: "muted" }, s.hand_dwell_status === "UNKNOWN" ? "unknown (not measured)" : s.hand_dwell_status)))))));
    }
    const rows = detail.observations.filter((row) => row.metric === "inclusion_pct");
    const lift = new Map(detail.observations.filter((row) => row.metric === "lift").map((row) => [row.cohort, row.value]));
    const synergy = new Map(detail.observations.filter((row) => row.metric === "synergy_pct").map((row) => [row.cohort, row.value]));
    parts.push(h("h3", {}, "EDHREC pages (separate cohorts, not additive)"),
      rows.length ? h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Cohort / page"), h("th", { class: "num" }, "Numerator / denominator"), h("th", { class: "num" }, "Share"), h("th", { class: "num" }, "Lift"), h("th", { class: "num" }, "Synergy %"))),
        h("tbody", {}, rows.map((row) => h("tr", { class: row.denominator !== null && row.denominator < state.small ? "low" : "" },
          h("td", { title: row.snapshot || "" }, row.cohort.replace(/^edhrec:/, "")),
          h("td", { class: "num" }, row.denominator !== null ? `${StudioUI.num(row.numerator, 0)}/${StudioUI.num(row.denominator, 0)}` : `${row.numerator != null ? StudioUI.num(row.numerator, 0) : "?"}/unknown`),
          h("td", { class: "num" }, row.value === null ? "unknown" : StudioUI.num(row.value, 1) + " %"),
          h("td", { class: "num" }, lift.get(row.cohort) === null || lift.get(row.cohort) === undefined ? "unknown" : StudioUI.num(lift.get(row.cohort), 2)),
          h("td", { class: "num" }, synergy.get(row.cohort) === null || synergy.get(row.cohort) === undefined ? "unknown" : StudioUI.num(synergy.get(row.cohort), 1) + " %"))))))
        : h("p", { class: "muted" }, "No stored EDHREC row: unknown, not zero."));
    if (detail.playgroup) {
      const pg = detail.playgroup;
      const pgRows = [];
      pgRows.push(
        h("tr", {}, h("td", {}, "Live inclusion"), h("td", { class: "num" }, pg.live_inclusion_pct !== null ? `${StudioUI.num(pg.live_inclusion_pct, 1)} %` : "unknown")),
        h("tr", {}, h("td", {}, "Times brought / decks running"), h("td", { class: "num" }, `${pg.times_brought != null ? StudioUI.num(pg.times_brought, 0) : "?"} / ${pg.decks_running != null ? StudioUI.num(pg.decks_running, 0) : "?"}`)),
        h("tr", {}, h("td", {}, "Median cast turn"), h("td", { class: "num" }, pg.median_cast_turn !== null ? `T${StudioUI.num(pg.median_cast_turn, 1)}` : "unknown")),
        h("tr", {}, h("td", {}, "Drawn to played"), h("td", { class: "num" }, pg.drawn_to_played_pct !== null ? `${StudioUI.num(pg.drawn_to_played_pct, 1)} %` : "unknown")),
        h("tr", {}, h("td", {}, "Win rate when cast"), h("td", { class: "num" }, pg.winrate_when_cast_pct !== null ? `${StudioUI.num(pg.winrate_when_cast_pct, 1)} % (n=${pg.winrate_when_cast_n != null ? StudioUI.num(pg.winrate_when_cast_n, 0) : "?"})` : "unknown")),
        h("tr", {}, h("td", {}, "Win rate when in library"), h("td", { class: "num" }, pg.winrate_when_in_library_pct !== null ? `${StudioUI.num(pg.winrate_when_in_library_pct, 1)} % (n=${pg.winrate_when_in_library_n != null ? StudioUI.num(pg.winrate_when_in_library_n, 0) : "?"})` : "unknown")),
        h("tr", {}, h("td", {}, "Observed win rate difference"), h("td", { class: "num" }, pg.observed_winrate_gap_pp !== null ? `${pg.observed_winrate_gap_pp > 0 ? "+" : ""}${StudioUI.num(pg.observed_winrate_gap_pp, 1)} pp` : "unknown")),
        h("tr", {}, h("td", {}, "95% confidence interval"), h("td", { class: "num" }, pg.ci_95_lower_pp !== null && pg.ci_95_upper_pp !== null ? `[${pg.ci_95_lower_pp > 0 ? "+" : ""}${StudioUI.num(pg.ci_95_lower_pp, 1)} pp; ${pg.ci_95_upper_pp > 0 ? "+" : ""}${StudioUI.num(pg.ci_95_upper_pp, 1)} pp]` : "unknown")),
        h("tr", {}, h("td", {}, "Conservative estimate"), h("td", { class: "num" }, pg.conservative_ranking_indicator || "unknown")),
      );
      if (pg.quality_warnings && pg.quality_warnings.length) {
        pgRows.push(h("tr", { class: "low" }, h("td", {}, "Quality notes"), h("td", { class: "num" }, pg.quality_warnings.map(playgroupWarningText).join(" · "))));
      }
      parts.push(
        h("h3", {}, `Playgroup Card Atlas (${pg.attribution || "Playgroup.gg, CC BY 4.0"})`),
        h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {}, pgRows))),
        h("p", { class: "note" }, pg.disclosure || "Live correlation (Playgroup.gg), not causal card strength.")
      );
    }
    extra.replaceChildren(...parts);
  } catch (error) { extra.replaceChildren(h("p", { class: "muted" }, "Could not read additional data: " + StudioUI.englishError(error))); }
}
function _strengthStatusText(c) {
  if (c.status === "PRESENT") return "available";
  if (c.status === "ZERO_COUNT") return "counted 0 of N (ZERO_COUNT)";
  if (c.status === "NOT_COLLECTED") return "not collected";
  if (c.status === "NOT_RANKED") return "Not rated";
  if (c.status === "FILTER_CARD") return "Filter card";
  if (c.status === "NO_VALUE") return c.reason ? `no value (${c.reason})` : "no value";
  return c.status || "unknown";
}
async function showStrengthBreakdown(into, card) {
  const isStale = (strengthRef) =>
    !into.isConnected
    || ($("modal") && $("modal").hidden)
    || state.modalCardId !== card.card_id
    || (strengthRef && state.strength !== strengthRef);
  if (!state.strength) {
    into.replaceChildren(h("h3", {}, "Strength index breakdown (v3)"), h("p", { class: "muted" }, "Loading signals …"));
    await loadStrength();
    if (isStale(null)) return;
  }
  const strengthRef = state.strength;
  let st = strengthRef && strengthRef.map ? strengthRef.map.get(card.card_id) : null;
  if (st && !Array.isArray(st.components)) {
    into.replaceChildren(h("h3", {}, "Strength index breakdown (v3)"), h("p", { class: "muted" }, "Loading signals …"));
    try {
      const base = strengthRef.payload || strengthBasePayload();
      const detail = await api("/api/strength", "POST", { ...base, detail: "full", card_id: card.card_id });
      const fullCard = detail && Array.isArray(detail.cards) ? detail.cards.find((item) => item.card_id === card.card_id) : null;
      if (fullCard && state.strength === strengthRef && strengthRef.map) {
        strengthRef.map.set(card.card_id, fullCard);
      }
      st = fullCard;
    } catch (error) {
      if (isStale(strengthRef)) return;
      into.replaceChildren(h("h3", {}, "Strength index breakdown (v3)"), h("p", { class: "muted" }, "Could not read signals: " + StudioUI.englishError(error)));
      return;
    }
    if (isStale(strengthRef)) return;
  }
  if (!st) {
    into.replaceChildren(h("h3", {}, "Strength index breakdown (v3)"), h("p", { class: "muted" }, "No strength index loaded for this card."));
    return;
  }
  const nodes = [h("h3", {}, "Strength index breakdown (v3 · usage-based estimate)")];
  const idxText = st.index !== null && st.index !== undefined ? StudioUI.num(st.index, 1) : "unknown";
  const covText = st.coverage !== null && st.coverage !== undefined ? `${StudioUI.num(100 * st.coverage, 0)} %` : "–";
  const confText = st.confidence !== null && st.confidence !== undefined ? `${st.confidence_level || ""} (${StudioUI.num(st.confidence, 2)})` : "–";
  nodes.push(h("p", {},
    `Tier ${st.tier} · Index ${idxText} · Coverage ${covText} · Confidence ${confText}`,
    st.borderline ? h("span", { class: "pill warn ml-1" }, `borderline (${StudioUI.num(st.cut_distance, 1)} points from ${StudioUI.numFlex(st.borderline_cut, 1)})`) : null));
  const rankEntries = st.role_ranks ? Object.entries(st.role_ranks) : [];
  if (rankEntries.length) {
    nodes.push(h("p", {}, "Rank within role: ",
      ...rankEntries.map(([r, info]) => h("span", { class: "chip chip-static mr-1" }, `${roleName(r)}: #${StudioUI.num(info.rank, 0)}/${StudioUI.num(info.total, 0)}`))));
  }
  const comps = st.components || [];
  if (comps.length) {
    nodes.push(h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Signal"), h("th", { class: "num" }, "Numerator / denominator"), h("th", { class: "num" }, "Raw value"), h("th", { class: "num" }, "Score 0–100"), h("th", { class: "num" }, "Weight (effective)"), h("th", {}, "Status"))),
      h("tbody", {}, comps.map((c) => {
        const countStr = c.denominator ? (c.numerator === null || c.numerator === undefined ? `n = ${StudioUI.num(c.denominator, 0)}` : `${StudioUI.num(c.numerator, 0)}/${StudioUI.num(c.denominator, 0)}`) : "–";
        const rawStr = c.value === null || c.value === undefined ? "unknown" : StudioUI.numSig(c.value, 4);
        const scoreStr = c.percentile === null || c.percentile === undefined ? "–" : `${StudioUI.num(100 * c.percentile, 1)}`;
        return h("tr", {},
          h("td", { title: c.signal || "" }, c.label || c.component),
          h("td", { class: "num" }, countStr),
          h("td", { class: "num" }, rawStr),
          h("td", { class: "num" }, scoreStr),
          h("td", { class: "num" }, c.weight == null ? "–" : StudioUI.numFlex(c.weight)),
          h("td", {}, _strengthStatusText(c)));
      })))));
  }
  nodes.push(h("p", { class: "note" }, "Estimate from usage signals, not a win rate. Your marks (favorites, exclusions, notes) and simulations have zero weight."));
  into.replaceChildren(...nodes);
}

// ---------- Stärke-Index for the sort (the tier page's function, never a copy of its scoring) ----------
function strengthBasePayload() {
  let settings = null;
  try { settings = JSON.parse(StudioUI.recall("studio.strength.settings", "null")); } catch (error) { settings = null; }
  return settings ? { commander: COMMANDER, settings } : { commander: COMMANDER };
}
function strengthRequest() {
  return api("/api/strength", "POST", { ...strengthBasePayload(), detail: "summary" });
}
async function loadStrength() {
  if (state.strength) return state.strength;
  if (state.strengthPromise) return state.strengthPromise;
  state.strengthLoading = true;
  if (typeof StudioUI.setControlsBusy === "function") StudioUI.setControlsBusy([$("sort")], true);
  state.strengthPromise = (async () => {
    try {
      const early = state.strengthPrefetch; // started by start() beside the pool request
      state.strengthPrefetch = null;
      let result;
      let activePayload = strengthBasePayload();
      try { result = await (early || api("/api/strength", "POST", { ...activePayload, detail: "summary" })); }
      catch (error) {
        activePayload = { commander: COMMANDER };
        result = await api("/api/strength", "POST", { ...activePayload, detail: "summary" });
      } // remembered settings may be outdated
      state.strength = { result, payload: activePayload, map: new Map(result.cards.map((item) => [item.card_id, item])) };
      if (state.sortKey === "strength") toast("Strength index loaded (usage-based estimate, configured in the Tier list).");
      renderPool(); if (state.deckId) renderDeck();
      return state.strength;
    } catch (error) { fail(error); return null; }
    finally {
      state.strengthLoading = false;
      state.strengthPromise = null;
      if (typeof StudioUI.setControlsBusy === "function") StudioUI.setControlsBusy([$("sort")], false);
    }
  })();
  return state.strengthPromise;
}
async function loadCardTrend() {
  if (state.cardTrend) return state.cardTrend;
  if (state.cardTrendReq) return state.cardTrendReq;
  const query = `${StudioCommander.query}&recent_days=${encodeURIComponent(state.cardTrendDays)}`
    + `&source=${encodeURIComponent(state.cardTrendSource)}`
    + (state.cardTrendBracket ? `&bracket=${encodeURIComponent(state.cardTrendBracket)}` : "");
  if (typeof StudioUI.setControlsBusy === "function") StudioUI.setControlsBusy([$("sort")], true);
  state.cardTrendReq = (async () => {
    try {
      const result = await api("/api/card-trend?" + query);
      state.cardTrend = { ...result, map: new Map((result.cards || []).map((item) => [item.card_id, item])) };
      renderPool();
      return state.cardTrend;
    } finally {
      state.cardTrendReq = null;
      if (typeof StudioUI.setControlsBusy === "function") StudioUI.setControlsBusy([$("sort")], false);
    }
  })();
  return state.cardTrendReq;
}
function renderSimReadiness() {
  const info = state.simReadiness, box = $("f-sim"), text = $("f-sim-text");
  if (!info || !box) return;
  if (!info.available) {
    box.disabled = true; box.checked = false;
    text.textContent = "Simulation-ready (unavailable)";
    $("f-sim-label").title = "The simulator’s card data (xmage_card_facts.json, pilot_card_knowledge.json) cannot be read here, so readiness is unknown.";
    return;
  }
  // Collection and Zukauf cards are counted separately (never one mixed figure, #1648).
  const extra = state.simReadinessUnowned;
  text.textContent = extra
    ? `Simulation-ready (collection ${StudioUI.num(info.ready, 0)} of ${StudioUI.num(info.total, 0)} · outside collection ${StudioUI.num(extra.ready, 0)} of ${StudioUI.num(extra.total, 0)})`
    : `Simulation-ready (${StudioUI.num(info.ready, 0)} of ${StudioUI.num(info.total, 0)})`;
  const missing = info.total - info.ready + (extra ? extra.total - extra.ready : 0);
  $("f-sim-label").title = !missing
    ? "All cards in the pool are simulation-ready. This filter changes nothing."
    : `${StudioUI.num(missing, 0)} cards do not have complete simulator card data (status from deck_readiness).`;
}
function formatUnownedSelection(sel) {
  if (!sel || typeof sel !== "object") return "";
  const counts = sel.counts || {};
  const parts = [];
  for (const key of ["corpus", "edhrec", "planeswalker", "proliferate", "in_saved_deck"]) {
    const n = counts[key] || 0;
    if (!n) continue;
    const label = UNOWNED_REASON_LABELS[key] || key;
    if (key === "corpus" && sel.min_corpus_decks && sel.corpus_denominator) {
      parts.push(`${label} ${StudioUI.num(n, 0)} (≥${StudioUI.num(sel.min_corpus_decks, 0)}/${StudioUI.num(sel.corpus_denominator, 0)})`);
    } else if (key === "edhrec" && sel.min_edhrec_denominator) {
      parts.push(`${label} ${StudioUI.num(n, 0)} (N≥${StudioUI.num(sel.min_edhrec_denominator, 0)})`);
    } else {
      parts.push(`${label} ${StudioUI.num(n, 0)}`);
    }
  }
  const head = `Purchase selection: ${StudioUI.num(sel.total || 0, 0)} cards`;
  return parts.length ? `${head} · ${parts.join(" · ")}` : head;
}
function renderUnownedSelection() {
  const box = $("f-unowned");
  const label = box && box.parentElement;
  if (!label) return;
  let info = $("unowned-selection-info");
  if (!state.includeUnowned || !state.unownedSelection) {
    if (info) {
      info.textContent = "";
      info.hidden = true;
    }
    return;
  }
  if (!info) {
    info = h("span", { id: "unowned-selection-info", class: "muted" });
    label.insertAdjacentElement("afterend", info);
  }
  const sel = state.unownedSelection;
  const text = formatUnownedSelection(sel);
  const tips = [];
  if (sel.min_corpus_decks && sel.corpus_denominator) {
    tips.push(`Deck corpus threshold: at least ${StudioUI.num(sel.min_corpus_decks, 0)}/${StudioUI.num(sel.corpus_denominator, 0)} decks (${StudioUI.num(sel.min_corpus_pct, 0)} %)`);
  }
  if (sel.min_edhrec_denominator) {
    tips.push(`EDHREC: at least ${StudioUI.num(sel.min_edhrec_denominator, 0)} decks`);
  }
  info.textContent = text;
  info.title = tips.join(" · ");
  info.hidden = !text;
}
// Every card of the pool, collection and Zukauf cards, is ready for the simulator.
function simAllReady() {
  const info = state.simReadiness, extra = state.simReadinessUnowned;
  return Boolean(info && info.available && info.ready === info.total && (!extra || extra.ready === extra.total));
}

// ---------- pool loading (with the chosen universe profile) ----------
function renderUniverseInfo() {
  const box = $("universe-info");
  if (!box) return;
  const u = state.universeInfo;
  const c = state.countedUniverse;
  if (!u && c && !state.universe) {
    if ((state.cohorts.all || 0) > 0) {
      box.textContent = `Active source-deck cohort: ${cohortName(state.cohort)} (${StudioUI.num(state.cohorts[state.cohort] ?? 0, 0)} decks) · additional counted universe: ${countedName()} (as of ${c.snapshot_id}).`;
    } else {
      box.textContent = `${countedName()} · As of ${c.snapshot_id} · Selected automatically because no source decks are stored (${buildServerText(c.reason.replace(/^automatisch gewählt: /, ""))}). A card with no row appears in none of the decks (counted zero).`;
    }
    return;
  }
  if (!u) { box.textContent = ""; return; }
  if (u.gc_band) {
    box.textContent = StudioGcBand.infoText(u);
    return;
  }
  const parts = [`Deck universe ${u.profile} (version ${u.version}): ${StudioUI.num(u.denominator, 0)} decks (denominator), as of ${u.snapshot_id}`];
  if (u.subset_note) parts.push(buildServerText(u.subset_note));
  if (u.excluded_no_date) parts.push(`${StudioUI.num(u.excluded_no_date, 0)} excluded without a timestamp`);
  if (u.below_min_universe) parts.push(`below the minimum universe size of ${StudioUI.num(u.min_universe, 0)}: all tiers U`);
  box.textContent = parts.join(" · ");
}
// Only the view fields of a StudioGcBand.select result go into state.
const pickView = (next) => ({ universe: next.universe, gcBand: next.gcBand, cohort: next.cohort });
function renderGcBandBar() {
  const disabled = Boolean(state.universe);
  StudioGcBand.renderBar($("gc-band-bar"), state.gcBandData, state.gcBand, disabled, async (band) => {
    const next = StudioGcBand.select(state, "gc_band", band);
    Object.assign(state, pickView(next));
    if ($("cohort")) $("cohort").value = state.cohort;
    if (next.clearSubset && (state.subset || state.subsetNames.length)) { subsetTicket++; state.subset = null; state.subsetNames = []; state.subsetWanted = null; }
    try { await loadPool(); renderAll(); } catch (error) { fail(error); }
  });
}
function renderBracketBar() {
  const bar = $("bracket-bar");
  if (!bar) return;
  const disabled = Boolean(state.universe) || (Boolean(state.countedUniverse) && !(state.cohorts.all || 0));
  const b5Key = state.cohorts["bracket:5"] !== undefined ? "bracket:5" : (state.cohorts.cedh !== undefined ? "cedh" : "bracket:5");
  const originTip = StudioGcBand.bracketOriginText(state.gcBandData);
  const items = [
    ["all", "All"],
    ["bracket:1", "B1"],
    ["bracket:2", "B2"],
    ["bracket:3", "B3"],
    ["bracket:4", "B4"],
    [b5Key, "B5 (cEDH)"],
    ["tuned", "B4+5 (Tuned)"],
  ];
  bar.replaceChildren(
    h("span", { class: "muted", title: originTip || "Declared brackets (self-reported by source decks)" }, "Bracket:"),
    ...items.map(([key, label]) => {
      const count = state.cohorts[key] ?? 0;
      const isLow = count > 0 && count < state.small;
      const active = !disabled && !state.gcBand && state.cohort === key;
      return h("button", {
        type: "button",
        class: "chip" + (active ? " on" : "") + (isLow ? " low" : ""),
        disabled: disabled || (key !== "all" && count === 0),
        title: (isLow ? `Small sample (${StudioUI.num(count, 0)} Decks < ${StudioUI.num(state.small, 0)})` : `${cohortName(key)}: ${StudioUI.num(count, 0)} decks`) + (originTip ? ` · ${originTip}` : ""),
        onclick: async () => {
          const hadBand = Boolean(state.gcBand);
          Object.assign(state, pickView(StudioGcBand.select(state, "cohort", key)));
          if ($("cohort")) $("cohort").value = state.cohort;
          if (hadBand) {
            try { await loadPool(); renderAll(); } catch (error) { fail(error); }
            return;
          }
          renderBracketBar(); renderUniverseInfo(); renderPool(); renderDeck();
        },
      }, `${label} (${StudioUI.num(count, 0)})`);
    })
  );
}
function applyPool(pool) {
  const previous = state.byId || new Map();
  const nextById = new Map(pool.cards.map((card) => [card.card_id, card]));
  for (const id of state.list.keys()) {
    if (!nextById.has(id) && previous.has(id)) nextById.set(id, previous.get(id));
  }
  state.pool = pool.cards; state.byId = nextById;
  state.roles = (pool.roles || []).sort((x, y) => roleName(x).localeCompare(roleName(y)));
  state.cohorts = pool.cohorts; state.small = pool.small_denominator; state.commanderIds = pool.commander_ids;
  state.universeInfo = pool.universe || null;
  state.germanNames = pool.german_names_available !== false;
  state.countedUniverse = pool.counted_universe || null;
  state.simReadiness = pool.sim_readiness || null;
  state.simReadinessUnowned = pool.sim_readiness_unowned || null;
  state.unownedSelection = state.includeUnowned && pool.unowned_selection ? pool.unowned_selection : null;
  renderUniverseInfo(); renderBracketBar(); renderGcBandBar(); renderSimReadiness(); renderUnownedSelection(); renderLabelFilter();
}
// Archetype labels are the Owner's own words for ordering cards and decks: a filter and a
// display, never a rating.
const labelList = (text) => text.split(",").map((item) => item.trim()).filter(Boolean);
function renderLabelFilter() {
  const select = $("label-filter"), wanted = select.value;
  const seen = new Map();
  for (const card of state.pool) for (const item of card.labels) seen.set(item.toLowerCase(), item);
  const names = [...seen.values()].sort((x, y) => x.localeCompare(y));
  select.replaceChildren(h("option", { value: "" }, "All labels"), ...names.map((name) => h("option", { value: name }, name)), h("option", { value: "-" }, "No label"));
  select.value = names.some((name) => name === wanted) || wanted === "-" ? wanted : "";
}
function renderDeckLabels() {
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  const names = deck && deck.labels ? deck.labels : [];
  $("deck-labels").textContent = names.length ? `Labels: ${names.join(", ")}` : "Labels: none";
}
// Keep Playgroup quality notes and their counts separate from the card metrics.
// Normalize known sentences for display; unknown notes are shown as recorded.
function playgroupWarningText(text) {
  const brought = /^Brought count discrepancy: Times Brought = (\d+) vs Funnel Brought = (\d+)$/.exec(text);
  if (brought) return `The source counts differ: “Times Brought” = ${StudioUI.num(Number(brought[1]), 0)}, “Funnel Brought” = ${StudioUI.num(Number(brought[2]), 0)}`;
  const curve = /^On-curve calculation discrepancy: reported ([\d.]+)% but (\d+)\/(\d+) = ([\d.]+)%$/.exec(text);
  if (curve) return `“On-curve” differs: source reports ${StudioUI.numFlex(Number(curve[1]), 2)}%, recalculated as ${StudioUI.num(Number(curve[2]), 0)}/${StudioUI.num(Number(curve[3]), 0)} = ${StudioUI.numFlex(Number(curve[4]), 2)} %`;
  return text;
}
function openInputModal({ title, description, placeholder, initialValue = "", multiline = false, submitText = "Save", onSubmit }) {
  const box = $("modal-box"); box.className = "plain";
  const input = multiline
    ? h("textarea", { placeholder, rows: "10", "aria-label": title })
    : h("input", { type: "text", placeholder, maxlength: "240", "aria-label": title });
  input.value = initialValue;
  const statusBox = h("div", {});
  const runSubmit = async () => {
    try { await onSubmit(input.value, statusBox); } catch (error) { fail(error); }
  };
  box.replaceChildren(...kids(
    h("h2", {}, title),
    description ? h("p", { class: "note" }, description) : null,
    input,
    statusBox,
    h("div", { class: "actions" },
      h("button", { type: "button", class: "primary", onclick: runSubmit }, submitText),
      h("button", { type: "button", onclick: closeModal }, "Cancel"))
  ));
  $("modal").hidden = false;
  input.focus();
}
function editDeckLabels() {
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  if (!deck) return;
  openInputModal({
    title: "Deck archetype labels",
    description: "Separate labels with commas (leave empty to clear them). Labels organize your decks and never count as a rating.",
    placeholder: "e.g. Combo, Blink, Tokens",
    initialValue: (deck.labels || []).join(", "),
    submitText: "Save labels",
    onSubmit: async (text) => {
      const done = await api(`/api/decks/${encodeURIComponent(deck.deck_id)}/labels`, "PUT", { labels: labelList(text) });
      deck.labels = done.labels; renderDeckLabels(); closeModal();
    },
  });
}
function openNewDeckModal() {
  openInputModal({
    title: "Create a new deck",
    description: `Creates an empty deck for ${COMMANDER}.`,
    placeholder: "Name of the new deck",
    initialValue: `${StudioCommander.shortName(COMMANDER)} New`,
    submitText: "Create deck",
    onSubmit: async (name) => {
      const trimmed = (name || "").trim();
      if (!trimmed) { toast("Enter a deck name."); return; }
      const created = await api("/api/decks", "POST", { name: trimmed.slice(0, 80), commander_card_ids: state.commanderIds });
      closeModal();
      try {
        await loadDecks();
        const target = { deckId: created.deck_id, branch: "main" };
        const opened = await loadBranch(target);
        if (opened) toast(`Deck “${trimmed}” created.`);
        else if (target.dropReason !== "edited") toast(`Deck “${trimmed}” was created but not opened because another switch took precedence.`);
      } catch (error) { fail(error); }
    },
  });
}
function openImportDecklistModal() {
  openInputModal({
    title: "Paste deck list",
    description: "Paste a text or CSV deck list (plain text, Arena, MTGO, Moxfield, Archidekt, Deckstats, or CSV). First we check it against your collection and color identity. Your draft is replaced only after you confirm.",
    placeholder: "1 Sol Ring\n1x Eternal Witness (2X2) 145\n...",
    multiline: true,
    submitText: "Check list",
    onSubmit: async (text, statusBox) => {
      if (!(text || "").trim()) { toast("Paste a deck list."); return; }
      const parsed = await api("/api/decklist-parse", "POST", { commander: COMMANDER, text });
      const cards = (parsed.in_collection || []).map((row) => ({ card_id: row.card_id, quantity: row.quantity, zone: "main" }));
      const missing = parsed.not_in_collection || [];
      const illegal = parsed.outside_color_identity || [];
      const badLines = parsed.unrecognized_lines || [];
      const unclear = parsed.ambiguous || [];
      const noGerman = parsed.german_names_available === false;
      const applyImport = () => {
        useCards(cards);
        changed();
        closeModal();
        toast(`${StudioUI.num(parsed.summary.in_collection_cards, 0)} cards added to the draft.`);
      };
      statusBox.replaceChildren(...kids(
        h("p", {}, h("b", {}, `Detected format: ${parsed.detected_format || "plain"}`), ` · ${StudioUI.num(parsed.summary.in_collection_cards, 0)} cards found in your collection`),
        h("div", { class: "actions" },
          h("button", { type: "button", class: "primary", onclick: applyImport }, `Add to draft (${StudioUI.num(parsed.summary.in_collection_cards, 0)} cards)`),
          h("button", { type: "button", onclick: closeModal }, "Discard")),
        illegal.length ? h("div", {},
          h("h3", {}, `Outside color identity or not legal (${StudioUI.num(illegal.length, 0)})`),
          h("ul", {}, illegal.map((m) => h("li", {}, `${StudioUI.num(m.quantity, 0)}x ${m.name}${m.reason ? ` — ${m.reason}` : ""}`)))) : null,
        missing.length ? h("div", {},
          h("h3", {}, `Not in your collection (${StudioUI.num(missing.length, 0)})`),
          h("ul", {}, missing.map((m) => h("li", {}, `${StudioUI.num(m.quantity, 0)}x ${m.name} — not in your collection`)))) : null,
        noGerman ? h("p", { class: "muted" }, "German names are unavailable; only English names are recognized.") : null,
        unclear.length ? h("div", {},
          h("h3", {}, `Ambiguous names, not added (${StudioUI.num(unclear.length, 0)})`),
          h("ul", {}, unclear.map((m) => h("li", {}, `Line ${StudioUI.num(m.line, 0)}: ${StudioUI.num(m.quantity, 0)}x ${m.name} — matches multiple cards: ${m.candidates.map((c) => c.name).join(" / ")}`)))) : null,
        badLines.length ? h("div", {},
          h("h3", {}, `Unrecognized lines (${StudioUI.num(badLines.length, 0)})`),
          h("ul", {}, badLines.slice(0, 15).map((b) => h("li", {}, `Line ${StudioUI.num(b.line, 0)}: ${b.raw} (${b.reason})`)))) : null
      ));
    },
  });
}
// The universe source and bracket the tier list remembers: the builder asks for the same counted universe.
function strengthQuery() {
  try {
    const raw = localStorage.getItem("studio.strength.settings");
    const settings = raw ? JSON.parse(raw) : null;
    if (!settings || typeof settings !== "object") return "";
    const parts = [];
    if (typeof settings.universe_source === "string" && settings.universe_source) parts.push(`strength_universe=${encodeURIComponent(settings.universe_source)}`);
    if (typeof settings.bracket === "string" && settings.bracket) parts.push(`strength_bracket=${encodeURIComponent(settings.bracket)}`);
    return parts.length ? "&" + parts.join("&") : "";
  } catch (error) { return ""; }
}
async function loadPool() {
  const query = StudioCommander.query + strengthQuery() + StudioGcBand.scopeQuery(state) + (state.includeUnowned ? "&include_unowned=true" : "");
  applyPool(await api("/api/pool?" + query));
  try { localStorage.setItem("studio.universe.profile", state.universe); } catch (error) { /* view setting only */ }
  if ($("cohort")) $("cohort").disabled = Boolean(state.universe) || Boolean(state.gcBand) || (Boolean(state.countedUniverse) && !(state.cohorts.all || 0));
  renderBracketBar();
  renderGcBandBar();
}

// ---------- decks, variants, saving ----------
const variantKey = (part) => `studio.builder.${COMMANDER}.${part}`;
function rememberVariant() {
  StudioUI.remember(variantKey("deck"), state.deckId || "");
  StudioUI.remember(variantKey("branch"), state.branch || "");
}
async function loadDecks() {
  loadAllocation(api).then(() => renderPool()); // saved decks may have changed: bindings follow
  // Only the decks of the chosen commander; a deck never changes its commander here.
  const mine = (decks) => decks.filter((deck) => (deck.commanders || []).includes(COMMANDER));
  state.decks = mine(await api("/api/decks"));
  if (!state.decks.length) {
    const created = await api("/api/decks", "POST", { name: StudioCommander.shortName(COMMANDER), commander_card_ids: state.commanderIds });
    state.deckId = created.deck_id; state.decks = mine(await api("/api/decks"));
    state.autoDeck = { deckId: created.deck_id }; // not asked for by the person: renderAutoDeckNote says so
  }
  if (!state.deckId) { // first load after opening the page: honor explicit ?deck= or ?revision= link, else reopen last variant
    const urlParams = typeof location !== "undefined" ? new URLSearchParams(location.search) : null;
    const urlDeck = urlParams ? urlParams.get("deck") : null;
    const urlBranch = urlParams ? urlParams.get("branch") : null;
    const urlRevision = urlParams ? urlParams.get("revision") : null;
    if (urlDeck && state.decks.some((deck) => deck.deck_id === urlDeck)) {
      state.deckId = urlDeck;
      const wanted = state.decks.find((deck) => deck.deck_id === urlDeck);
      if (urlBranch && wanted.branches.some((item) => item.branch === urlBranch)) state.branch = urlBranch;
      if (typeof history !== "undefined" && typeof history.replaceState === "function") {
        urlParams.delete("deck");
        urlParams.delete("branch");
        const rest = urlParams.toString();
        history.replaceState(null, "", location.pathname + (rest ? "?" + rest : ""));
      }
    } else if (urlRevision && state.decks.some((deck) => (deck.branches || []).some((b) => b.revision_id === urlRevision))) {
      const matchedDeck = state.decks.find((deck) => (deck.branches || []).some((b) => b.revision_id === urlRevision));
      const matchedBranch = matchedDeck.branches.find((b) => b.revision_id === urlRevision);
      state.deckId = matchedDeck.deck_id;
      state.branch = matchedBranch.branch;
    } else {
      const wantedDeck = StudioUI.recall(variantKey("deck"), "");
      if (state.decks.some((deck) => deck.deck_id === wantedDeck)) {
        state.deckId = wantedDeck;
        const wantedBranch = StudioUI.recall(variantKey("branch"), "");
        const wanted = state.decks.find((deck) => deck.deck_id === wantedDeck);
        if (wanted.branches.some((item) => item.branch === wantedBranch)) state.branch = wantedBranch;
      }
    }
  }
  if (!state.decks.some((deck) => deck.deck_id === state.deckId)) state.deckId = state.decks[0].deck_id;
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  if (!deck.branches.some((item) => item.branch === state.branch)) state.branch = deck.branches[0].branch;
  renderDeckSelects();
}
function renderDeckSelects() {
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  if (!deck) return;
  renderDeckLabels();
  $("deck-select").replaceChildren(...state.decks.map((item) => h("option", { value: item.deck_id, selected: item.deck_id === state.deckId }, item.name)));
  $("branch-select").replaceChildren(...deck.branches.map((item) => h("option", { value: item.branch, selected: item.branch === state.branch }, `${item.branch} (${StudioUI.num(item.cards, 0)})${item.has_draft ? " *" : ""}`)));
}
async function ensureUnownedLoadedFor(cards) {
  if (state.includeUnowned || !Array.isArray(cards)) return;
  const hasMissing = cards.some((entry) => entry && entry.zone === "main" && !state.byId.has(entry.card_id));
  if (!hasMissing) return;
  state.includeUnowned = true;
  if ($("f-unowned")) $("f-unowned").checked = true;
  await loadPool();
}
function useCards(cards) {
  state.list = new Map();
  let mainEntries = 0;
  let dropped = 0;
  for (const entry of cards) {
    if (entry.zone !== "main") continue;
    mainEntries += 1;
    if (state.byId.has(entry.card_id)) state.list.set(entry.card_id, entry.quantity);
    else dropped += 1;
  }
  // A card outside the pool (not owned and below the Zukauf selection) is not taken over; say so
  // instead of dropping it silently (#1648).
  if (dropped) toast(`${StudioUI.num(dropped, 0)} of ${StudioUI.num(mainEntries, 0)} cards are outside the pool (collection or purchase selection) and were not added.`);
}
let discardingStaleDraft = false;
function draftDeleteUrl(deckId, branch, expectedUpdatedAt) {
  const base = `/api/decks/${encodeURIComponent(deckId)}/branches/${encodeURIComponent(branch)}/draft`;
  return expectedUpdatedAt ? `${base}?expected_updated_at=${encodeURIComponent(expectedUpdatedAt)}` : base;
}
async function discardStaleDraft() {
  if (discardingStaleDraft) return; // one DELETE per click series
  if (committing) { toast("A save is already in progress. Please wait."); return; } // the save decides first
  if (loadRefused("discarded")) return;
  discardingStaleDraft = true;
  try {
    if (state.draftUpdatedAt) {
      try {
        await api(draftDeleteUrl(state.deckId, state.branch, state.draftUpdatedAt), "DELETE");
      } catch (error) {
        if (error && error.status === 409) {
          state.draftConflict = true;
          renderSaveState();
          toast(StudioUI.englishError(error), "error");
          return;
        }
        throw error;
      }
    }
    await loadDecks();
    await loadBranch({ discardLocal: true }); // discarding the draft is the point of this click
  } finally {
    discardingStaleDraft = false;
  }
}
// #1727: switching deck or variant is a transaction. The new deck, variant, base and list are
// set together, only after their GETs answered, and only by the latest load (a late answer of
// an earlier switch is dropped). A failed load changes nothing and blocks saving and discarding
// until a load succeeds; while any load runs both refuse as well.
let branchLoading = 0;
let loadSeq = 0;
let loadFailed = false;
let failedTarget = null; // what the failed load wanted to open; "Erneut laden" tries it again
const UNSENT_TEXT = "Unsaved changes could not be saved as a draft. Nothing was switched, so the changes are not lost.";
const DEFERRED_TEXT = "Loading is still in progress. Your changes will be saved as a draft immediately afterward. Nothing was switched.";
const CONFLICT_SWITCH_TEXT = "Draft conflict: changes were not saved as a draft. Switching decks or variants is locked until you load the latest revision.";
// "Erneut laden": first the open variant's changes are saved as its draft, then the load that
// failed is tried again; with changes that cannot be saved nothing is reloaded.
async function retryLoad() {
  if (committing) { toast("A save is already in progress. Please wait."); return; }
  await loadDecks();
  await loadBranch(failedTarget || {});
}
// Before a load replaces the list, the open variant's unsent changes are saved as its draft;
// throws (nothing switched) when they cannot be saved.
async function flushLocal() {
  if (!state.deckId || state.savedSeq === state.changeSeq) return;
  if (branchLoading > 0) {
    throw Object.assign(new Error("unsent"), { detail: state.draftConflict ? CONFLICT_SWITCH_TEXT : DEFERRED_TEXT });
  }
  await syncDraft();
  if (state.savedSeq !== state.changeSeq) {
    const detail = state.draftConflict ? CONFLICT_SWITCH_TEXT : branchLoading > 0 ? DEFERRED_TEXT : UNSENT_TEXT;
    throw Object.assign(new Error("unsent"), { detail });
  }
}
// A load ended: when no load runs any more, changes made meanwhile (their draft save was held
// back) are saved now, as the draft of the variant that is open.
function loadEnded() {
  branchLoading -= 1;
  renderSaveState();
  if (branchLoading === 0 && state.savedSeq !== state.changeSeq) syncDraft();
}
function loadRefused(what) {
  if (loadFailed) { toast(`Load failed. Nothing was ${what}. Retry loading the variant.`); return true; }
  if (branchLoading > 0) { toast(`The variant is still loading. Nothing was ${what}. Please wait.`); return true; }
  return false;
}
async function onDeckSelect() {
  const deckId = $("deck-select").value;
  if (state.savedSeq !== state.changeSeq) { // unsent changes are saved before the switch starts
    try { await flushLocal(); } catch (error) { $("deck-select").value = state.deckId; fail(error); return; }
  }
  branchLoading += 1; // the deck list is read first: that counts as loading too
  try {
    await loadDecks();
    await loadBranch({ deckId, branch: state.branch }); // the variant of the same name, else the first
  } catch (error) {
    $("deck-select").value = state.deckId;
    fail(error);
  } finally {
    loadEnded();
  }
}
async function onBranchSelect() {
  const branch = $("branch-select").value;
  try {
    await loadBranch({ deckId: state.deckId, branch });
  } catch (error) {
    $("branch-select").value = state.branch;
    fail(error);
  }
}
// Loads `target` (default: the open deck and variant); throws when a GET fails.
// Returns true when `target` was applied, false when dropped (local edit or newer load).
async function loadBranch(target = {}) {
  // the open variant's unsent changes are saved as its draft before anything is replaced;
  // only a click that gives the local list up on purpose skips this
  // (awaited only when needed, so a plain switch counts as loading from the click on)
  if (!target.discardLocal && state.savedSeq !== state.changeSeq) await flushLocal();
  const token = (loadSeq += 1);
  const seqAtStart = state.changeSeq;
  branchLoading += 1;
  renderSaveState();
  let applied = false;
  const deckId = target.deckId || state.deckId;
  const branchName = target.branch === undefined ? state.branch : target.branch;
  try {
    applied = await loadBranchNow(token, deckId, branchName, seqAtStart);
  } catch (error) {
    if (token !== loadSeq) { target.dropReason = "superseded"; return false; } // a later load decides; this failure is not shown
    loadFailed = true; failedTarget = { deckId, branch: branchName };
    throw error;
  } finally {
    loadEnded(); // the editor may still be the previous variant: its changes go to its draft
  }
  if (!applied && token === loadSeq) {
    target.dropReason = "edited";
    renderDeckSelects(); // the selects show the variant that stays open
    toast("The list changed while loading. Nothing was switched, and your changes remain in the open variant.");
    return false;
  }
  if (applied && token === loadSeq) {
    await syncDraft();
    return true;
  }
  target.dropReason = "superseded";
  return false;
}
// The GETs of one load; the editor's state changes only at the end and only for the latest
// load. Returns whether this load was applied.
async function loadBranchNow(token, deckId, branchName, seqAtStart) {
  const deck = state.decks.find((item) => item.deck_id === deckId);
  if (!deck || !deck.branches.length) throw Object.assign(new Error("unknown deck"), { detail: "Deck or variant not found" });
  const branch = deck.branches.find((item) => item.branch === branchName) || deck.branches[0];
  const [revision, draft] = await Promise.all([
    api(`/api/revisions/${encodeURIComponent(branch.revision_id)}`),
    api(`/api/decks/${encodeURIComponent(deckId)}/branches/${encodeURIComponent(branch.branch)}/draft`),
  ]);
  if (token !== loadSeq) return false;
  const cards = draft.draft ? draft.draft.cards : revision.cards;
  await ensureUnownedLoadedFor(cards);
  if (token !== loadSeq) return false;
  if (state.changeSeq !== seqAtStart) return false; // edited while loading: those edits are kept
  // one step: deck, variant, base and list of the new variant together
  if (state.deckId !== deckId) state.pairedPreset = null;
  state.deckId = deckId;
  state.branch = branch.branch;
  state.baseRevision = branch.revision_id;
  state.baseStale = false;
  state.diffBaseRev = null;
  state.savedSeq = state.changeSeq; // the list comes from the server: nothing of this tab is unsent
  state.draftConflict = false;
  state.needsDraftPut = false;
  if (draft.draft) {
    // a draft written on another saved state (main moved by an adoption) keeps its own base:
    // saving it would put that old base back, so it is named stale and saving is refused
    if (draft.draft.base_revision_id && draft.draft.base_revision_id !== branch.revision_id) {
      state.baseRevision = draft.draft.base_revision_id;
      state.baseStale = true;
    }
    state.draftUpdatedAt = draft.draft.updated_at || "";
    useCards(draft.draft.cards); state.dirty = true;
  } else {
    state.draftUpdatedAt = "";
    useCards(revision.cards); state.dirty = false; state.issues = revision.issues; state.shape = revision.shape; state.deckRoles = revision.roles || {}; state.combos = revision.combos || null;
  }
  loadFailed = false; failedTarget = null;
  const playNotesRaw = await api("/api/decks/" + encodeURIComponent(state.deckId) + "/play-notes?revision_id=" + encodeURIComponent(state.baseRevision || "")).catch(() => []);
  if (token !== loadSeq) return false;
  state.playNotes = Array.isArray(playNotesRaw)
    ? playNotesRaw
    : (playNotesRaw && Array.isArray(playNotesRaw.notes) ? playNotesRaw.notes : []);
  rememberVariant();
  renderDeckSelects();
  renderSaveState();
  renderAll();
  return true;
}
// The saved state of `branch` now, from the server; null when the branch does not exist yet.
async function currentBranchRevision(branch, deckId = state.deckId) {
  const fresh = await api("/api/decks");
  const deck = fresh.find((item) => item.deck_id === deckId);
  const row = deck && (deck.branches || []).find((item) => item.branch === branch);
  return row ? row.revision_id : null;
}
const STALE_DRAFT_TEXT = "Draft is out of date: its underlying revision changed. Nothing was saved. Save a new variant to keep your work, or reload to discard it.";
const cardsKey = (cards) => JSON.stringify(cards.map((card) => [card.card_id, card.zone, card.quantity]).sort());
let committing = false;
// While a save is in the air the deck and variant selectors stay locked, so the editor keeps
// showing the list that is being saved.
function setSwitchLocked(locked) {
  for (const id of ["deck-select", "branch-select"]) { const box = $(id); if (box) box.disabled = locked; }
}
// #1727: every save names the head it expects (`expected_parent`): the base of this draft for
// the own variant, null for a new variant (with the base as `parent_revision_id`). A 409 from
// the server means the variant moved: nothing is retried, the draft is named stale, and the
// work can still be saved as a new variant. The target branch is read fresh from the server,
// never from `state.decks`. The deck and variant of the click are kept: when another one is
// open once an answer arrives, that editor state is left as it is and only the list refreshes.
async function commitRevision(branch = state.branch, note = "") {
  if (committing) { toast("A save is already in progress. Please wait."); return; } // one POST per click series
  if (loadRefused("saved")) return;
  committing = true;
  setSwitchLocked(true);
  const seq = state.changeSeq;
  const deckId = state.deckId;
  const fromBranch = state.branch;
  const base = state.baseRevision;
  const fromDraftUpdatedAt = state.draftUpdatedAt;
  const isNew = branch !== fromBranch;
  const cards = entries(); // the list of the click, before the first await
  const stillHere = () => state.deckId === deckId && state.branch === fromBranch;
  const left = async (text) => { await loadDecks(); toast(`${text} The view stays on the variant you selected in the meantime.`); };
  try {
    const current = await currentBranchRevision(branch, deckId);
    let result = null;
    let already = false;
    if (current !== null && (isNew || current !== base)) {
      // the branch holds another state than expected: if it holds exactly this list, an earlier
      // save went through; that is reported as saved, not as stale or as a taken name
      const head = await api(`/api/revisions/${encodeURIComponent(current)}`);
      if (cardsKey(head.cards || []) === cardsKey(cards)) {
        result = { revision_id: current }; already = true;
      } else if (isNew) {
        toast(`Variant “${branch}” already exists. Nothing was saved; choose another name.`);
        return;
      } else {
        if (!stillHere()) { await left(`Variant “${fromBranch}” changed. Nothing was saved.`); return; }
        state.baseStale = true;
        renderSaveState();
        toast(STALE_DRAFT_TEXT);
        return;
      }
    }
    if (!result) {
      try {
        result = await api(`/api/decks/${encodeURIComponent(deckId)}/revisions`, "POST", {
          cards, branch, note, parent_revision_id: base, expected_parent: isNew ? null : base,
        });
      } catch (error) {
        if (error && error.status === 409) {
          if (isNew) { toast(StudioUI.englishError(error)); return; }
          if (!stillHere()) { await left(`Variant “${fromBranch}” changed. Nothing was saved.`); return; }
          state.baseStale = true;
          renderSaveState();
          toast(STALE_DRAFT_TEXT);
          return;
        }
        throw error;
      }
    }
    const hints = [];
    let keepConflict = false;
    if (result.hinweis) hints.push(buildServerText(result.hinweis));
    if (isNew) {
      // the work moved to the new variant; drop the old draft only if this tab held one (#1739)
      if (fromDraftUpdatedAt) {
        try {
          await api(draftDeleteUrl(deckId, fromBranch, fromDraftUpdatedAt), "DELETE");
        } catch (error) {
          if (error && error.status === 409) {
            hints.push(`The draft in “${fromBranch}” was edited in another tab and kept.`);
          } else {
            hints.push(`The old draft in “${fromBranch}” could not be discarded (${StudioUI.englishError(error)}). Discard it there instead of saving it again.`);
          }
        }
      }
    } else if (already || result.revision_id === base) {
      // the same content as the head: the server keeps a draft on that head (#1733), and after
      // a lost answer a draft of this list may still name the old base; this tab's draft is
      // that content, so it goes, otherwise it would block "Ja, übernehmen" or read as stale
      try {
        const found = await api(`/api/decks/${encodeURIComponent(deckId)}/branches/${encodeURIComponent(branch)}/draft`);
        if (found.draft && found.draft.base_revision_id === base && cardsKey(found.draft.cards) === cardsKey(cards)) {
          await api(draftDeleteUrl(deckId, branch, found.draft.updated_at), "DELETE");
        }
      } catch (error) {
        if (error && error.status === 409) {
          keepConflict = true;
          hints.push("The draft was edited in another tab and kept.");
        } else {
          hints.push(`The unchanged draft could not be discarded (${StudioUI.englishError(error)}).`);
        }
      }
    }
    const where = ` in variant “${branch}”`;
    const done = already ? `This revision was already saved${where}.` : "Revision saved.";
    if (!stillHere()) { await left([already ? done : `Revision saved${where}.`, ...hints].join(" ")); return; }
    state.branch = branch; state.baseRevision = result.revision_id; state.baseStale = false; state.savedSeq = Math.max(state.savedSeq, seq);
    // the list now in the editor may differ from the one saved (an edit made while the save was
    // on its way, or a list loaded meanwhile): that is an unsaved draft on the NEW base, never saved
    state.dirty = state.changeSeq !== seq || cardsKey(entries()) !== cardsKey(cards);
    state.draftUpdatedAt = ""; state.draftConflict = keepConflict; state.needsDraftPut = state.dirty;
    rememberVariant();
    await loadDecks(); renderHeader(); renderSaveState(); toast([done, ...hints].join(" "));
    if (state.dirty) syncDraft();
  } catch (error) { fail(error); } finally { committing = false; setSwitchLocked(false); }
}
function saveRevision(branch = state.branch) {
  openInputModal({
    title: "Save revision",
    description: `Saves the current draft to variant “${branch}”.`,
    placeholder: "Short note for this revision (optional)",
    initialValue: "",
    submitText: "Save revision",
    onSubmit: async (note) => {
      closeModal();
      await commitRevision(branch, note || "");
    },
  });
}
function openNewBranchModal() {
  openInputModal({
    title: "Create a new variant",
    description: "Saves the current list as a separate variant of this deck.",
    placeholder: "Name of the new variant",
    initialValue: "",
    submitText: "Save variant",
    onSubmit: async (name) => {
      const trimmed = (name || "").trim().slice(0, 60);
      if (!trimmed) { toast("Enter a name for the variant."); return; }
      closeModal();
      await commitRevision(trimmed, "");
    },
  });
}
async function showHistory() {
  const rows = await api(`/api/decks/${encodeURIComponent(state.deckId)}/history`);
  const mainRow = rows.find((item) => item.branch === "main");
  const historyBaseRev = (mainRow && mainRow.revision_id) || state.baseRevision;
  const box = $("modal-box"); box.className = "plain"; box.replaceChildren(h("h2", {}, "History"),
    h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, "Saved"), h("th", {}, "Variant"), h("th", { class: "num" }, "Cards"), h("th", {}, "Note"), h("th", {}, ""))),
      h("tbody", {}, rows.map((row) => h("tr", {},
        h("td", {}, row.created_at.replace("T", " ").replace("Z", "")),
        h("td", {}, row.branch || "–"),
        h("td", { class: "num" }, StudioUI.num(row.cards, 0)),
        h("td", {}, row.note),
        h("td", {}, h("div", { class: "actions" },
          h("button", { type: "button", class: "small", onclick: async () => { const revision = await api(`/api/revisions/${encodeURIComponent(row.revision_id)}`); await ensureUnownedLoadedFor(revision.cards); useCards(revision.cards); closeModal(); changed(); toast("Earlier revision loaded. Save it to make it the current revision."); } }, "Load"),
          h("button", { type: "button", class: "small", onclick: () => { state.diffBaseRev = row.revision_id; state.tab = "diff"; closeModal(); renderDeck(); } }, "Compare"),
          h("button", {
            type: "button",
            class: "small",
            disabled: !historyBaseRev || row.revision_id === historyBaseRev,
            title: !historyBaseRev || row.revision_id === historyBaseRev ? "Base and variant must be different revisions" : "Prefill the paired comparison dialog with this revision as the variant",
            onclick: () => { closeModal(); openPairedWithPreset(historyBaseRev, row.revision_id); },
          }, "Test as variant")))))))),
    h("div", { id: "deck-series-slot" }),
    h("div", { id: "experiment-slot" }),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, "Close")));
  $("modal").hidden = false;
  if (typeof renderDeckSeries === "function") {
    box.className = "plain wide";
    renderDeckSeries($("deck-series-slot"), rows, { h, api, deckId: state.deckId, open: openSeriesFromHistory });
  }
  if (typeof renderExperiments === "function") {
    renderExperiments($("experiment-slot"), rows, {
      h, api, deckId: state.deckId, onDecided: afterExperimentDecision,
      localMainDraft: () => state.branch === "main" && (state.dirty || state.baseStale),
      // Bold-UX S2: the one-click follow-up of a finished experiment — the paired start
      // form prefilled with the series' two arms, like "Als Variante testen" above.
      openPaired: (baseRef, variantRef) => { closeModal(); openPairedWithPreset(baseRef, variantRef); },
    });
  }
}
// B2b (#1658): after an explicit decision the view reads everything again. An adoption moves
// main on the server; a clean editor on main loads it, a draft is kept and named as outdated.
async function afterExperimentDecision(decision) {
  if (decision !== "adopted") { await showHistory(); return; }
  await loadDecks(); // while the dialog is open: a failure is shown there
  closeModal();
  if (state.branch !== "main") { toast("Variant adopted: main now shows that revision."); return; }
  if (state.dirty) { state.baseStale = true; renderSaveState(); return; }
  await loadBranch();
  toast("Variant adopted: main now shows that revision.");
}
async function openSeriesFromHistory(seriesId) {
  state.activePaired = await api(`/api/simulations/paired/${encodeURIComponent(seriesId)}`);
  state.tab = "sim"; closeModal(); renderDeck();
}
function _draftExportText() {
  const lines = ["Commander"];
  for (const cid of state.commanderIds || []) {
    const card = state.byId.get(cid);
    if (card) lines.push(`1 ${card.name}`);
  }
  lines.push("", "Deck");
  const sorted = deckCards().slice().sort((a, b) => a.name.localeCompare(b.name));
  for (const card of sorted) {
    lines.push(`${state.list.get(card.card_id) || 1} ${card.name}`);
  }
  return lines.join("\n") + "\n";
}
function _draftExportSnapshot() {
  const commanders = (state.commanderIds || []).map((cid) => (state.byId.get(cid) || {}).name || cid);
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  const cards = (state.commanderIds || []).map((cid) => ({ oracle_name: (state.byId.get(cid) || {}).name || cid, quantity: 1, zone: "commander" }));
  for (const card of deckCards().slice().sort((a, b) => a.name.localeCompare(b.name))) {
    cards.push({ oracle_name: card.name, quantity: state.list.get(card.card_id) || 1, zone: "main" });
  }
  return JSON.stringify({
    deck_id: state.deckId || "draft",
    name: `${(deck && deck.name) || state.deckId || "Draft"} (draft)`,
    studio_revision_id: state.baseRevision || null,
    commander: { commanders, uses_partner: commanders.length > 1, commander_identity_override: null },
    cards,
  }, null, 2) + "\n";
}
function _downloadBlob(filename, content, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const link = h("a", { href: url, download: filename });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function showExport() {
  const box = $("modal-box"); box.className = "plain";
  const slug = (state.deckId || "deck").replace(/[^a-zA-Z0-9_-]+/g, "_");
  const nodes = [h("h2", {}, "Export")];
  if (state.dirty || !state.baseRevision) {
    nodes.push(
      h("p", { class: "note" }, "Current draft (not yet saved as a revision). Download it directly as text or JSON."),
      h("div", { class: "actions" },
        h("button", { type: "button", class: "primary", onclick: () => _downloadBlob(`${slug}-entwurf.txt`, _draftExportText(), "text/plain;charset=utf-8") }, "Draft as text (.txt)"),
        h("button", { type: "button", onclick: () => _downloadBlob(`${slug}-entwurf.json`, _draftExportSnapshot(), "application/json;charset=utf-8") }, "Draft as Lab file (.json)"))
    );
  }
  if (state.baseRevision) {
    const base = `/api/revisions/${encodeURIComponent(state.baseRevision)}/export`;
    const dossierUrl = `/api/revisions/${encodeURIComponent(state.baseRevision)}/dossier`;
    nodes.push(
      h("p", {}, state.dirty ? "Latest saved revision " : "Saved revision ", h("code", {}, state.baseRevision), ":"),
      h("div", { class: "actions" },
        h("a", { href: base + "?format=txt", target: "_blank", rel: "noopener" }, "Saved revision as text"),
        h("a", { href: base + "?format=json", target: "_blank", rel: "noopener" }, "Saved revision as Lab file (JSON)"),
        h("a", { id: "export-dossier-link", href: dossierUrl, target: "_blank", rel: "noopener" }, "Deck dossier (.md)"),
        h("button", { type: "button", id: "export-dossier-download", onclick: async () => {
          try {
            const resp = await fetch(dossierUrl);
            if (!resp.ok) throw new Error(String(resp.status));
            const md = await resp.text();
            _downloadBlob(`${slug}-dossier.md`, md, "text/markdown;charset=utf-8");
          } catch (_) { toast("Could not load dossier.", "error"); }
        } }, "Download dossier (.md)"))
    );
  }
  nodes.push(...exportFormatsSection({ h, state, toast, slug, download: _downloadBlob }));
  nodes.push(h("div", { class: "actions" }, h("button", { type: "button", id: "buildlist-open", title: "Cards in this list grouped by storage location", onclick: () => showBuildList({ h, api, state, entries, closeModal, toast, fail }) }, "Build list by location"), h("button", { type: "button", onclick: closeModal }, "Close")));
  box.replaceChildren(...nodes);
  $("modal").hidden = false;
}

// ---------- start ----------
function setupControls() {
  $("color-filter").replaceChildren(...["W", "U", "B", "R", "G", "C"].map((letter) => h("button", { type: "button", class: "chip", title: letter === "C" ? "colorless" : letter, onclick: (event) => {
    if (state.colors.has(letter)) state.colors.delete(letter); else state.colors.add(letter);
    event.currentTarget.classList.toggle("on"); state.shown = 120; renderPool();
  } }, letter)));
  $("type-filter").replaceChildren(h("option", { value: "" }, "All types"), ...GROUPS.map((group) => h("option", { value: group }, GROUP_NAMES[group])));
  $("role-filter").replaceChildren(h("option", { value: "" }, "All roles"), ...state.roles.map((role) => h("option", { value: role }, roleName(role))), h("option", { value: "-" }, "No role tag"));
  $("cohort").replaceChildren(...visibleCohortEntries(state.cohorts).map(([key, size]) => h("option", { value: key }, `${cohortName(key)} (${StudioUI.num(size, 0)})`)));
  $("universe").replaceChildren(h("option", { value: "" }, "No deck universe"), ...(state.universeProfiles || []).map((p) => h("option", { value: p.name, selected: p.name === state.universe }, p.name)));
  $("universe").addEventListener("change", async () => {
    Object.assign(state, pickView(StudioGcBand.select(state, "universe", $("universe").value)));
    try { await loadPool(); if (state.subsetNames.length) await applySubset(state.subsetNames); else renderAll(); } catch (error) { fail(error); }
  });
  $("cohort").disabled = Boolean(state.universe) || Boolean(state.gcBand) || (Boolean(state.countedUniverse) && !(state.cohorts.all || 0));
  renderBracketBar();
  renderGcBandBar();
  const sorts = [["freq:-1", "Usage in source decks"], ["name:1", "Name"], ["mana_value:1", "Mana value"], ["edhrec:-1", "EDHREC inclusion"], ["synergy:-1", "Synergy"], ["strength:-1", "Strength index"], ["edhrec_rank:1", "EDHREC rank"], ["available:-1", "Available copies"]];
  $("sort").replaceChildren(...sorts.map(([value, label]) => h("option", { value }, label)), h("option", { value: "" }, "Column header"));
  const savedSort = StudioUI.recall("studio.builder.sort", "");
  if (savedSort && sorts.some((item) => item[0] === savedSort)) { const [key, dir] = savedSort.split(":"); state.sortKey = key; state.sortDir = Number(dir); $("sort").value = savedSort; if (key === "strength") loadStrength(); }
  $("sort").addEventListener("change", () => { if (!$("sort").value) return; const [key, dir] = $("sort").value.split(":"); state.sortKey = key; state.sortDir = Number(dir); StudioUI.remember("studio.builder.sort", $("sort").value); if (key === "strength") loadStrength(); renderPool(); });
  $("cohort").addEventListener("change", () => {
    const hadBand = Boolean(state.gcBand);
    Object.assign(state, pickView(StudioGcBand.select(state, "cohort", $("cohort").value)));
    if (hadBand) { loadPool().then(renderAll).catch(fail); return; }
    renderBracketBar(); renderUniverseInfo(); renderPool(); renderDeck(); });
  for (const id of ["q", "type-filter", "role-filter", "label-filter", "mv-min", "mv-max", "f-free", "f-notin", "f-fav", "f-excl", "f-sim"]) if ($(id)) $(id).addEventListener("input", () => { state.shown = 120; renderPool(); });
  if (typeof StudioSearch !== "undefined" && StudioSearch.attachSyntaxHelper && $("q")) {
    StudioSearch.attachSyntaxHelper($("q"), () => { state.shown = 120; renderPool(); });
  }
  // "Stufe zeigen": the current tier on every card (view setting, on unless switched off).
  state.showTier = StudioUI.recall("studio.builder.show-tier", "1") !== "0";
  $("f-tier").checked = state.showTier;
  if (state.showTier) loadStrength();
  $("f-tier").addEventListener("change", () => {
    state.showTier = $("f-tier").checked; StudioUI.remember("studio.builder.show-tier", state.showTier ? "1" : "0");
    if (state.showTier) loadStrength();
    renderPool(); renderDeck();
  });
  const views = [["grid", "Images"], ["table", "Table"]];
  const drawViews = () => $("view-toggle").replaceChildren(...views.map(([key, label]) => h("button", { type: "button", class: "chip" + (state.view === key ? " on" : ""), "aria-pressed": state.view === key, onclick: () => { state.view = key; drawViews(); renderPool(); } }, label)));
  drawViews();
  const applyBuilderFilterPreset = async (cfg) => {
    $("q").value = cfg.q || "";
    $("type-filter").value = cfg.type || "";
    $("role-filter").value = cfg.role || "";
    if ($("label-filter")) $("label-filter").value = cfg.label || "";
    $("mv-min").value = cfg.mvMin || "";
    $("mv-max").value = cfg.mvMax || "";
    $("f-free").checked = cfg.free !== false;
    $("f-notin").checked = Boolean(cfg.notin);
    $("f-fav").checked = Boolean(cfg.fav);
    $("f-excl").checked = Boolean(cfg.excl);
    if ($("f-sim")) $("f-sim").checked = !$("f-sim").disabled && Boolean(cfg.sim);
    state.superfriendsFilter = cfg.superfriends || "";
    state.colors = new Set(Array.isArray(cfg.colors) ? cfg.colors : []);
    for (const btn of $("color-filter").querySelectorAll("button")) btn.classList.toggle("on", state.colors.has(btn.textContent));
    let needsReload = false;
    if (cfg.resetAll) {
      if (state.subset || (state.subsetNames && state.subsetNames.length)) {
        subsetTicket++;
        state.subset = null;
        state.subsetNames = [];
        state.subsetWanted = null;
      }
      if (state.universe || state.gcBand) needsReload = true;
      state.cohort = "all";
      state.gcBand = "";
      state.universe = "";
      if ($("cohort")) $("cohort").value = "all";
      if ($("universe")) $("universe").value = "";
      if (state.includeUnowned) {
        state.includeUnowned = false;
        if ($("f-unowned")) $("f-unowned").checked = false;
        needsReload = true;
      }
    }
    state.shown = 120;
    if (state.superfriendsFilter === "missing") {
      $("f-free").checked = false;
      if (!state.includeUnowned) {
        state.includeUnowned = true;
        if ($("f-unowned")) $("f-unowned").checked = true;
        needsReload = true;
      }
    }
    if (needsReload) {
      try { await loadPool(); renderAll(); } catch (error) { fail(error); }
      return;
    }
    renderBracketBar();
    renderGcBandBar();
    renderUniverseInfo();
    renderPool();
    renderDeck();
  };
  const renderQuickFilterPresets = () => {
    if (!$("quick-filter-presets")) return;
    const toggleSuperfriends = async (kind) => {
      const next = state.superfriendsFilter === kind ? "" : kind;
      state.superfriendsFilter = next;
      if (next === "missing") {
        $("f-free").checked = false;
        if (!state.includeUnowned) {
          state.includeUnowned = true;
          if ($("f-unowned")) $("f-unowned").checked = true;
          state.shown = 120;
          renderQuickFilterPresets();
          try { await loadPool(); renderAll(); } catch (error) { fail(error); }
          return;
        }
      }
      state.shown = 120;
      renderQuickFilterPresets();
      renderPool();
    };
    const viewItem = (label, cfg, title) => h("button", { type: "button", role: "menuitem", class: "menu-item", title, onclick: async () => { await applyBuilderFilterPreset(cfg); renderQuickFilterPresets(); } }, label);
    const sfChip = (kind, label, title) => h("button", {
      type: "button",
      role: "menuitemcheckbox",
      class: "menu-item" + (state.superfriendsFilter === kind ? " on" : ""),
      "aria-checked": state.superfriendsFilter === kind ? "true" : "false",
      title,
      onclick: () => toggleSuperfriends(kind),
    }, label);
    const saveView = () => {
      const snapshot = {
        q: $("q").value,
        type: $("type-filter").value,
        role: $("role-filter").value,
        label: $("label-filter") ? $("label-filter").value : "",
        mvMin: $("mv-min").value,
        mvMax: $("mv-max").value,
        free: $("f-free").checked,
        notin: $("f-notin").checked,
        fav: $("f-fav").checked,
        excl: $("f-excl").checked,
        sim: $("f-sim") ? $("f-sim").checked : false,
        superfriends: state.superfriendsFilter,
        colors: [...state.colors],
      };
      StudioUI.remember("studio.builder.savedPreset", JSON.stringify(snapshot));
      toast("Filter view saved.");
    };
    const recallView = async () => {
      try {
        const raw = StudioUI.recall("studio.builder.savedPreset", "");
        if (!raw) { toast("No filter view saved yet."); return; }
        await applyBuilderFilterPreset(JSON.parse(raw));
        renderQuickFilterPresets();
      } catch (_) { toast("Could not load the saved filter view."); }
    };
    const host = $("quick-filter-presets");
    // The "Ansichten" button sits in front of the menu (the host), created once; setupDeckbauChrome wires the menu.
    if (host.parentNode && !$("views-open")) {
      host.parentNode.insertBefore(h("button", { type: "button", id: "views-open", class: "ghost views-trigger", "aria-haspopup": "menu", "aria-expanded": "false", "aria-controls": "quick-filter-presets", title: "Saved and preset filter views" }, "Views", h("span", { class: "caret", "aria-hidden": "true" }, "▾")), host);
    }
    if ($("views-open")) $("views-open").classList.toggle("on", Boolean(state.superfriendsFilter));
    host.replaceChildren(
      viewItem("Default filters", { free: true, resetAll: true }),
      viewItem("Available and not in deck", { free: true, notin: true }),
      viewItem("Early plays (MV ≤ 2)", { free: true, mvMax: "2" }),
      viewItem("Creatures (available)", { free: true, type: "Creature" }),
      viewItem("No role tag", { free: true, role: "-" }),
      h("hr", { class: "menu-sep", role: "separator" }),
      sfChip("planeswalker", "Planeswalker", "Filters by “Planeswalker” in the type line."),
      sfChip("proliferate", "Proliferate", "Filters by the word “Proliferate” in Oracle text."),
      sfChip("counters", "Counter/Loyalty", "Filters by “counter(s)” as a tag (not the phrase “counter target spell”) or “loyalty” in Oracle text."),
      sfChip("boardwipe", "Boardwipes", "Filters by the public Scryfall Tagger role “board_wipe,” which has incomplete coverage. Cards without role data are unknown and do not appear here."),
      sfChip("fixing5c", "Five-color fixing", "Filters to cards whose produced mana (Scryfall “produced_mana”) includes all five colors: W, U, B, R, and G."),
      sfChip("missing", "Purchase candidates only (missing)", "Shows only cards missing from your collection (enables the purchase pool)."),
      h("hr", { class: "menu-sep", role: "separator" }),
      h("button", { type: "button", role: "menuitem", class: "menu-item", onclick: saveView }, "Save view"),
      h("button", { type: "button", role: "menuitem", class: "menu-item", onclick: recallView }, "Saved view"));
  };
  renderQuickFilterPresets();
  filterHooks.presets = renderQuickFilterPresets;
  filterHooks.reset = async () => { await applyBuilderFilterPreset({ free: true, resetAll: true }); renderQuickFilterPresets(); };
  if ($("f-unowned")) {
    $("f-unowned").checked = Boolean(state.includeUnowned);
    $("f-unowned").addEventListener("change", async () => {
      state.includeUnowned = $("f-unowned").checked;
      if (state.includeUnowned) {
        $("f-free").checked = false;
      } else if (state.superfriendsFilter === "missing") {
        state.superfriendsFilter = "";
        renderQuickFilterPresets();
      }
      state.shown = 120;
      try { await loadPool(); renderAll(); } catch (error) { fail(error); }
    });
  }
  setupFilterToggle();
  setupDeckbauChrome();
  $("columns").addEventListener("click", () => { $("column-menu").hidden = !$("column-menu").hidden; });
  $("column-menu").replaceChildren(...COLUMNS.map(([key, label]) => h("label", {}, h("input", { type: "checkbox", checked: state.columns.has(key), onchange: (event) => {
    if (event.target.checked) state.columns.add(key); else state.columns.delete(key);
    try { localStorage.setItem("studio-columns", JSON.stringify([...state.columns])); } catch (error) { /* view setting only */ }
    if (key === "trend" && event.target.checked) loadCardTrend().catch(() => {});
    state.view = "table"; drawViews(); renderPool();
  } }), " " + label)));
  $("f-sim").addEventListener("change", () => {
    const info = state.simReadiness;
    if ($("f-sim").checked && simAllReady()) toast(`All ${StudioUI.num(info.total + (state.simReadinessUnowned ? state.simReadinessUnowned.total : 0), 0)} pool cards are simulation-ready. This filter changes nothing.`);
  });
  $("play-state").addEventListener("click", () => {
    if (state.dirty || !state.baseRevision) { toast("The draft is not yet a saved revision. Choose “Save revision” first. Games always use the saved revision."); return; }
    location.href = playAddress(state.baseRevision);
  });
  $("save").addEventListener("click", () => saveRevision());
  $("history").addEventListener("click", showHistory);
  $("export").addEventListener("click", showExport);
  $("deck-labels").addEventListener("click", editDeckLabels);
  if ($("new-deck")) $("new-deck").addEventListener("click", openNewDeckModal);
  if ($("import-text")) $("import-text").addEventListener("click", openImportDecklistModal);
  $("new-branch").addEventListener("click", openNewBranchModal);
  $("deck-select").addEventListener("change", () => onDeckSelect().catch((error) => fail(error)));
  $("branch-select").addEventListener("change", () => onBranchSelect().catch((error) => fail(error)));
  $("modal").addEventListener("click", (event) => { if (event.target === $("modal")) closeModal(); });
  document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeModal(); });
}
function applyReplaceUrlParams() {
  if (typeof location === "undefined") return;
  const urlParams = new URLSearchParams(location.search);
  const replaceName = (urlParams.get("replace") || "").trim();
  const revParam = (urlParams.get("revision") || "").trim();
  if (!replaceName) return;
  const card = findCardByNameOrId(replaceName);
  state.replaceCardHint = {
    cardName: card ? card.name : replaceName,
    revision: revParam || state.baseRevision || "",
    card: card || null,
  };
  if (typeof history !== "undefined" && typeof history.replaceState === "function") {
    urlParams.delete("replace");
    urlParams.delete("revision");
    const rest = urlParams.toString();
    history.replaceState(null, "", location.pathname + (rest ? "?" + rest : ""));
  }
  renderDeck();
  if (card) openCard(card, "replace");
}
async function start() {
  const startBusy = StudioUI.createBusyView({
    title: "Loading the card pool and deck data …",
    stages: [
      { afterSec: 0, text: "Loading commander choices and collection …" },
      { afterSec: 3, text: "Preparing comparison data, deck lists, and simulations …" },
    ],
    lines: 4,
  });
  $("pool-body").replaceChildren(startBusy.el);
  const startCtrls = [$("commander-select"), $("universe"), $("sort")];
  StudioUI.setControlsBusy(startCtrls, true);
  try {
    await StudioCommander.fill($("commander-select"));
    // The layer figures and the data-state box ask side by side (the server computes them once and
    // shares the answer), not one after the other.
    api(`/api/layers?commander=${encodeURIComponent(COMMANDER)}`).then((layers) => { state.layers = layers; if (state.tab === "compare") renderDeck(); }).catch(() => {});
    StudioUI.dataState($("data-state"), COMMANDER).catch(() => {});
    try {
      const stored = JSON.parse(localStorage.getItem("studio-columns") || "null");
      if (Array.isArray(stored)) state.columns = new Set(stored);
    } catch (error) { /* view setting only */ }
    if (state.columns.has("trend")) loadCardTrend().catch(() => {});
    let remembered = "";
    try { remembered = localStorage.getItem("studio.universe.profile") || ""; } catch (error) { /* view setting only */ }
    state.universeProfiles = await api("/api/universe/profiles").catch(() => []);
    state.universe = state.universeProfiles.some((p) => p.name === remembered) ? remembered : "";
    const poolQuery = StudioCommander.query + strengthQuery() + (state.universe ? `&profile=${encodeURIComponent(state.universe)}` : "");
    // The requests do not depend on each other, so they run side by side: the pool (the first
    // thing the page shows), the cohort figures, the simulations, the recorded games and the tier
    // list. What is applied, and in which order, is unchanged below.
    if (StudioUI.recall("studio.builder.show-tier", "1") !== "0" || StudioUI.recall("studio.builder.sort", "").startsWith("strength:")) {
      state.strengthPrefetch = strengthRequest();
      state.strengthPrefetch.catch(() => {}); // loadStrength reads the outcome (and retries without remembered settings)
    }
    const poolRequest = api("/api/pool?" + poolQuery).catch(async (error) => {
      if (!state.universe) throw error; // a remembered profile of another commander must not block the builder
      state.universe = "";
      return api("/api/pool?" + StudioCommander.query);
    });
    const otherRequests = Promise.all([api("/api/cohorts?" + StudioCommander.query), api("/api/simulations?" + StudioCommander.query), api("/api/games").catch(() => []), api("/api/simulations/paired").catch(() => []), api("/api/universe/gc-bands?" + StudioCommander.query).catch(() => null)]);
    otherRequests.catch(() => {}); // awaited after the pool: the pool's own error is shown first
    const pool = await poolRequest;
    const [shapes, sims, recordedGames, pairedList, gcBandData] = await otherRequests;
    state.gcBandData = gcBandData;
    applyPool(pool);
    state.shapes = shapes; state.simulations = sims || []; state.recordedGames = recordedGames || [];
    state.pairedHistory = pairedList || [];
    const runningPaired = state.pairedHistory.find((j) => j.status === "running" || j.status === "pending");
    if (runningPaired) { state.activePaired = runningPaired; pollPaired(runningPaired.series_id); }
    setupControls();
    if (typeof StudioDeckHud !== "undefined") StudioDeckHud.setup(hudDeps());
    if (typeof StudioWorkbench !== "undefined") StudioWorkbench.setup({ h, toast, currentTab: () => state.tab, setTab: (key) => { state.tab = key; renderDeck(); } });
    await loadDecks(); await loadBranch(); applyReplaceUrlParams();
    try {
      const pendingToast = sessionStorage.getItem("studio.pendingToast");
      if (pendingToast) {
        sessionStorage.removeItem("studio.pendingToast");
        toast(pendingToast);
      }
    } catch (error) { /* private mode: no session storage */ }
  } catch (error) {
    $("pool-body").replaceChildren(h("p", {}, "Studio could not load the data: " + StudioUI.englishError(error)), h("p", { class: "muted" }, `Selected commander: ${COMMANDER}. The commander must be in your collection. If not, choose another commander above. Have you imported your collection and card data?`));
  } finally {
    startBusy.stop();
    StudioUI.setControlsBusy(startCtrls, false);
  }
}
start();
