"use strict";
// Commander Studio deck builder. All text from data is set as text, never as HTML.

const COMMANDER = StudioCommander.current;
const GROUPS = ["Creature", "Planeswalker", "Battle", "Artifact", "Enchantment", "Instant", "Sorcery", "Land", "Other"];
const GROUP_NAMES = { Creature: buildCopy("Creatures", "Kreaturen"), Planeswalker: "Planeswalker", Battle: buildCopy("Battles", "Schlachten"), Artifact: buildCopy("Artifacts", "Artefakte"), Enchantment: buildCopy("Enchantments", "Verzauberungen"), Instant: buildCopy("Instants", "Spontanzauber"), Sorcery: buildCopy("Sorceries", "Hexereien"), Land: buildCopy("Lands", "Länder"), Other: buildCopy("Other", "Sonstige") };
const COHORT_NAMES = {
  all: buildCopy("All source decks", "alle Quelldecks"),
  tuned: "B4+5 (Tuned)",
  community: "Community",
  turnier_cedh: buildCopy("Tournament cEDH", "Turnier cEDH"),
  community_cedh: "Community cEDH",
  unklassifiziert: buildCopy("Unclassified", "unklassifiziert"),
  c087_945: buildCopy("C087 baseline (945)", "C087-Basis (945)"),
  new_2026_11_10: buildCopy("New 2026-11-10", "Neu 10.11.2026"),
  koma_in_99: buildCopy("With Koma in the 99", "mit Koma im 99er"),
  no_koma_in_99: buildCopy("Without Koma in the 99", "ohne Koma im 99er"),
  koma_31: "Koma-C084 (31)",
  "tam:active_91": buildCopy("Tam active reference (91)", "Tam Aktiv-Referenz (91)"),
  "tam:curated_b2_4": buildCopy("Tam curated Brackets 2–4", "Tam kuratiert Bracket 2–4"),
  "tam:curated_unbracketed": buildCopy("Tam curated unbracketed", "Tam kuratiert ohne Bracket"),
};
const ROLE_NAMES = {
  ramp: "Ramp", mana_rock: buildCopy("Mana rock", "Manastein"), mana_dork: buildCopy("Mana creature", "Mana-Kreatur"), land_ramp: buildCopy("Land ramp", "Land-Ramp"),
  card_draw: buildCopy("Card draw", "Karten ziehen"), card_advantage: buildCopy("Card advantage", "Kartenvorteil"), cantrip: "Cantrip",
  card_selection: buildCopy("Card selection", "Kartenauswahl"), tutor: "Tutor", removal: buildCopy("Removal", "Entfernung"),
  board_wipe: buildCopy("Mass removal", "Massenentfernung"), counterspell: buildCopy("Counterspell", "Konter"), bounce: "Bounce", flicker: "Blink",
  recursion: buildCopy("Recursion", "Rückholen"), protection: buildCopy("Protection", "Schutz"), graveyard_hate: buildCopy("Graveyard hate", "Friedhofshass"),
  lifegain: buildCopy("Life gain", "Lebensgewinn"), evasion: buildCopy("Evasion", "Umgehung (Evasion)"), hate: buildCopy("Disruption", "Störung (Hate)"),
  tax: buildCopy("Tax / stax", "Steuer / Bremse (Tax)"), combat_trick: buildCopy("Combat trick", "Kampftrick"), counters: "+1/+1-Marken",
  token_production: buildCopy("Tokens", "Spielsteine"), utility_land: buildCopy("Utility land", "Funktionsland"), mana_sink: buildCopy("Mana sink", "Mana-Senke"),
  mill: buildCopy("Mill", "Millen"), tapper: buildCopy("Tap", "Tappen"), untapper: buildCopy("Untap", "Enttappen"), sacrifice_outlet: buildCopy("Sacrifice outlet", "Opferquelle"),
  anthem: buildCopy("Anthem", "Gruppenstärkung (Anthem)"), landfall: "Landfall", copy: buildCopy("Copy", "Kopie"),
  cost_reduction: buildCopy("Cost reduction", "Kostenreduktion"),
};
const roleName = (key) => ROLE_NAMES[key] || key;
const ISSUE_NAMES = { deck_size: buildCopy("Deck size", "Deckgröße"), commander_count: "Commander", commander_type: buildCopy("Commander type", "Commander-Typ"), color_identity: buildCopy("Color identity", "Farbidentität"), singleton: buildCopy("Duplicate", "Mehrfach"), legality_unknown: buildCopy("Legality unknown", "Legalität unbekannt"), not_legal: buildCopy("Not legal", "Nicht legal"), not_owned: buildCopy("Not in collection", "Nicht in der Sammlung"), not_available: buildCopy("Unavailable", "Nicht frei") };

const state = {
  pool: [], byId: new Map(), cohorts: {}, small: 30, commanderIds: [],
  universe: "", universeInfo: null, countedUniverse: null, gcBand: "", gcBandData: null,
  decks: [], deckId: null, branch: "main", baseRevision: null, tamAbilityDeck: null,
  list: new Map(), dirty: false, draftUpdatedAt: "", draftConflict: false, baseStale: false, needsDraftPut: false, issues: [], shape: null, deckRoles: {}, combos: null, roles: [], shapes: [],
  simulations: [], diffBaseRev: null, deckFacts: null, castability: null, activeBatch: null, batchPollTimer: null, batchTableSize: 4,
  activePaired: null, pairedPollTimer: null, pairedHistory: [], pairedPreset: null, readinessAudit: null,
  view: "grid", tab: "list", shown: 120, sortKey: "rating_h", sortDir: -1, cohort: "all",
  subset: null, subsetNames: [], subsetWanted: null, strength: null, showTier: true, modalCardId: null, changeSeq: 0, savedSeq: 0, layers: null,
  includeUnowned: false, relevantPool: false, ratingPlayers: 6, confirmedRatingPlayers: null, ratingPartLabels: {}, unownedSelection: null, superfriendsFilter: "", autoDeck: null,
  cardTrend: null, cardTrendDays: 180, cardTrendBracket: "", cardTrendSource: "edhrec", cardTrendReq: null,
  playNotes: [], replaceCardHint: null, primerDrafts: new Map(),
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
  const tx = (english, german) => (typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english);
  let end = tx("cancelled", "abgebrochen");
  if (g.running) {
    end = tx("running", "läuft");
  } else if (res.status === "finished") {
    const winners = ((res.winner_seats || []).map((s) => s + 1)).join(", ");
    end = tx(`Winner seat ${winners || "none"}`, `Sieger Sitz ${winners || "keiner"}`);
  } else if (res.failure_class || (res.failure_message && res.failure_message !== "abgebrochen")) {
    const label = StudioUI.mapFailureReason ? StudioUI.mapFailureReason(res.failure_class || res.failure_message) : tx("Error", "Fehler");
    end = tx(`failed (${label})`, `fehlgeschlagen (${label})`);
  }
  const jarShort = hdr.bridge_jar_sha256 ? String(hdr.bridge_jar_sha256).slice(0, 12) : "–";
  const jarTitle = [hdr.bridge_jar_sha256 ? `SHA-256: ${hdr.bridge_jar_sha256}` : null, hdr.bridge_qualification_state ? tx("State: ", "Stand: ") + hdr.bridge_qualification_state : null].filter(Boolean).join(" · ");
  // The cohort comes from the server (game log header); a game a human played, or one whose
  // origin is unknown, carries its mark and is never listed as a simulation (#1662).
  const cohortMark = StudioCohort.mark(g, tx("en", "de"));
  return h("tr", {},
    h("td", {}, h("code", {}, g.game_id), cohortMark && " ", cohortMark && h("span", { class: cohortMark.cohort === StudioCohort.PLAYED ? "pill good" : "pill warn", title: cohortMark.title }, cohortMark.text)),
    h("td", { class: "num" }, hdr.seed == null ? "–" : StudioUI.num(hdr.seed, 0)),
    h("td", { class: "num" }, StudioUI.num(g.frames ?? 0, 0)),
    h("td", {}, h("code", { title: jarTitle }, jarShort)),
    h("td", {}, end),
    h("td", {}, h("a", { href: `partie.html?partie=${encodeURIComponent(g.game_id)}` }, tx("View →", "Ansehen →"))));
}
const api = StudioUI.request;
const toast = (text) => StudioUI.toast(text);
function buildCopy(english, german) {
  return typeof StudioLocale === "undefined" ? english : StudioLocale.text(english, german);
}
const buildError = (error) =>
  buildCopy(StudioUI.englishError, StudioUI.germanError)(error);
const buildNum = (...args) => StudioUI.withWorkspacePresentation(() => StudioUI.num(...args));
const buildPct = (...args) => StudioUI.withWorkspacePresentation(() => StudioUI.pct(...args));
const buildNumFlex = (...args) => StudioUI.withWorkspacePresentation(() => StudioUI.numFlex(...args));
const buildNumSig = (...args) => StudioUI.withWorkspacePresentation(() => StudioUI.numSig(...args));
const buildSimStatus = status =>
  StudioUI.withWorkspacePresentation(() => StudioUI.simStatusLabel(status));
const fail = (error, asText = false) => {
  const msg = buildError(error);
  if (asText) return msg;
  StudioUI.fail(msg);
  return msg;
};
// Cohort keys of the corpus ("bracket:3", "source:edhrec", "variant:cedh") in plain words.
const COHORT_PREFIX = { bracket: "Bracket", source: buildCopy("Source", "Quelle"), variant: buildCopy("Variant", "Variante"), commander: "Commander", theme: buildCopy("Theme", "Thema"), tag: buildCopy("Label", "Marke"), tam: "Tam" };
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
const countedName = () => state.countedUniverse ? `${buildCopy("Usage (counted): ", "Verbreitung (gezählt): ")}${state.countedUniverse.short_label}` : "";
function displayFreqText(card) {
  const f = displayFreq(card);
  if (f.filter) return buildCopy("Filter card", "Filterkarte");
  if (f.hits === null) return buildCopy("unknown", "unbekannt");
  return f.total ? `${StudioUI.num(f.hits, 0)}/${StudioUI.num(f.total, 0)} · ${StudioUI.num(100 * f.share, 0)} %` : buildCopy("unknown", "unbekannt");
}

const qty = (id) => state.list.get(id) || 0;
const deckTotal = () => state.commanderIds.length + [...state.list.values()].reduce((a, b) => a + b, 0);
// Same reading as decks.copy_limit: basic lands and "any number" cards, "up to N" cards, else one.
const COPY_WORDS = { two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
function copyLimit(card) {
  if (card.basic || /A deck can have any number of cards named/.test(card.text)) return Infinity;
  const upTo = /A deck can have up to (\w+) cards named/.exec(card.text || "");
  return (upTo && COPY_WORDS[upTo[1]]) || 1;
}
function maxCopies(card) {
  if (state.includeUnowned) {
    return Math.min(99, copyLimit(card));
  }
  return Math.min(copyLimit(card), Math.max(card.available, 0));
}

// ---------- pool ----------
const sortValue = (card, key) => {
  if (key === "freq") return displayFreq(card).hits;
  if (key === "edhrec") return card.edhrec && card.edhrec.pct !== null && card.edhrec.pct !== undefined ? card.edhrec.pct : null;
  if (key === "edhrec_rank") return card.edhrec_rank === null || card.edhrec_rank === undefined ? null : card.edhrec_rank;
  if (key === "playgroup") return card.playgroup && card.playgroup.live_inclusion_pct !== null ? card.playgroup.live_inclusion_pct : null;
  if (key === "synergy") return card.signals && card.signals.synergy ? card.signals.synergy.value : null;
  if (key === "strength") return usageIndex(state.strength && state.strength.map.get(card.card_id));
  if (key === "rating_h") return ratingForCard(card)?.rating_h ?? null;
  if (key === "trend") return cardTrendSortValue(state.cardTrend, card.card_id);
  const value = card[key];
  return value === undefined ? null : value;
};
function filtered({ includeUnavailable = false } = {}) {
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
    if (free && !includeUnavailable && card.available < 1) return false;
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
    if (x === y) {
      if (key === "rating_h") {
        const da = ratingShift(a[1]), db = ratingShift(b[1]);
        if (db !== da) return (da > db ? 1 : -1) * dir;
      }
      return a[1].name.localeCompare(b[1].name);
    }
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
  img.addEventListener("error", () => img.replaceWith(h("span", { class: "muted", title: buildCopy("Image not loaded (offline)", "Kein Bild geladen (offline)") }, card.name)), { once: true });
  return img;
}
// The colour identity of a card as letters (WUBRG order as stored), no letter for colourless.
function identityLetters(card) {
  return [...new Set([...(card.colors || "")])].filter((letter) => "WUBRG".includes(letter));
}
function identityLabel(card) {
  return buildCopy("Color identity ", "Farbidentität ") + (identityLetters(card).join("") || buildCopy("colorless", "farblos"));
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
  const fallback = () => h("div", { class: "fallback " + identityClass(card), title: buildCopy("No image available · ", "Kein Bild verfügbar · ") + identityLabel(card), onclick }, mana(card.mana_cost), h("span", { class: "fallback-type" }, card.type_line), h("span", { class: "fallback-text" }, card.text));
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
  corpus: buildCopy("Deck corpus", "Korpus"),
  edhrec: "EDHREC",
  planeswalker: "Planeswalker",
  proliferate: "Proliferate",
  in_saved_deck: buildCopy("In saved deck", "Im gespeicherten Deck"),
  relevant_pool: buildCopy("Relevant pool (#2108)", "Relevanter Pool (#2108)"),
  playstyle: buildCopy("Recommendations", "Empfehlungen"),
};
function unownedReasonsText(card) {
  if (!card || !Array.isArray(card.selected_by) || !card.selected_by.length) return "";
  return card.selected_by.map((key) => UNOWNED_REASON_LABELS[key] || key).join(", ");
}
// Catalog rows have synthetic zero counts so the pool can plan purchases.
// They do not establish that the user owns zero copies.
function missingInventoryNote(card) {
  return card.in_collection === false
    ? buildCopy("No matching collection entry. Ownership unknown.", "Kein passender Sammlungseintrag. Besitz unbekannt.")
    : "";
}
function collectionNote(card) {
  return missingInventoryNote(card) || buildCopy(`Collection: ${buildNum(card.owned, 0)} owned, ${buildNum(card.available, 0)} available`, `Sammlung: ${buildNum(card.owned, 0)} im Besitz, ${buildNum(card.available, 0)} frei`) + (card.reserved ? buildCopy(`, ${buildNum(card.reserved, 0)} reserved`, `, ${buildNum(card.reserved, 0)} reserviert`) : "");
}
function wishlistBadge(card) {
  if (typeof StudioWishlist === "undefined" || !StudioWishlist.isUnowned(card)) return null;
  const reasons = unownedReasonsText(card);
  const missing = missingInventoryNote(card);
  const label = missing
    ? buildCopy("Purchase candidate · ownership unknown", "Zukauf · Besitz unbekannt")
    : buildCopy("Purchase candidate (0 owned)", "Zukauf (0 im Besitz)");
  const title = missing || buildCopy("Not owned (purchase candidate)", "Nicht im Besitz (Zukauf-Kandidat)");
  return h("span", { class: "pill warn", title: reasons ? `${title} · ${reasons}` : title },
    reasons ? `${label} · ${reasons}` : label);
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
      count ? h("span", { class: "qty-badge", title: `${count}${buildCopy("× in deck", "× im Deck")}` }, `${count}×`) : null,
      tierMark(card, " corner"),
      h("div", { class: "tile-overlay" },
        h("button", { type: "button", class: "tile-name", title: card.name, onclick: () => openCard(card) }, card.favorite ? h("span", { class: "star", title: buildCopy("Favorite", "Favorit") }, "★ ") : null, card.name),
        h("div", { class: "tile-row" },
          h("span", { class: "freq" + (lowSample ? " low" : ""), title: (activeScope() ? `${activeScope().label}: decks with this card` : state.countedUniverse ? `${countedName()}: decks with this card` : "Decks in this cohort with this card") + subsetTitle + (lowSample ? buildCopy(" · small sample", " · kleine Stichprobe") : "") },
            f.filter ? buildCopy("Filter card", "Filterkarte") : f.hits === null ? buildCopy("Decks: not counted", "Decks: nicht gezählt") : f.total ? `${StudioUI.num(f.hits, 0)}/${StudioUI.num(f.total, 0)}` : "–",
            lowSample ? h("span", { class: "visually-hidden" }, buildCopy(" (small sample)", " (kleine Stichprobe)")) : null),
          h("span", { class: "tile-actions" },
            h("button", { class: "small", type: "button", title: buildCopy("Remove from deck", "aus dem Deck"), "aria-label": `${buildCopy("Remove ", "")}${card.name}${buildCopy(" from deck", " aus dem Deck")}`, disabled: !count, onclick: () => remove(card) }, "−"),
            h("b", { class: "count", title: buildCopy("Copies in deck", "Kopien im Deck") }, count ? count + "×" : "0×"),
            h("button", { class: "small", type: "button", title: buildCopy("Add to deck", "ins Deck"), "aria-label": `${buildCopy("Add ", "")}${card.name}${buildCopy(" to deck", " ins Deck")}`, disabled: count >= maxCopies(card), onclick: () => add(card) }, "+"))))),
    unownedBadge
      ? h("div", { class: "own tile-own" }, unownedBadge, ratingMark(card) ? " " : null, ratingMark(card))
      : h("div", { class: "own tile-own" }, buildCopy("Owned ", "Besitz "), h("b", {}, card.owned), buildCopy(" · available ", " · noch frei "), h("b", { title: buildCopy("Not reserved and not in a saved deck", "Nicht reserviert und in keinem gespeicherten Deck") }, unallocatedCopies(card)), card.reserved ? `${buildCopy(" · reserved ", " · reserviert ")}${card.reserved}` : "", allocationTileNote(h, card), ratingMark(card) ? " " : null, ratingMark(card)));
}
const COLUMNS = [
  ["img", buildCopy("Image", "Bild"), null], ["name", buildCopy("Card", "Karte"), "name"], ["mana_cost", buildCopy("Cost", "Kosten"), "mana_value"], ["mana_value", buildCopy("Mana value", "Manawert"), "mana_value"],
  ["type_line", buildCopy("Type", "Typ"), "type_line"], ["text", "Text", null], ["pt", buildCopy("P/T", "S/W"), null], ["available", buildCopy("Available", "frei"), "available"], ["owned", buildCopy("Owned", "Besitz"), "owned"],
  ["reserved", buildCopy("Reserved", "reserviert"), "reserved"], ["freq", buildCopy("Source decks", "Quelldecks"), "freq"], ["trend", buildCopy("Trend (recent vs. older)", "Trend (jung vs. alt)"), "trend"], ["edhrec", "EDHREC", "edhrec"], ["edhrec_rank", buildCopy("EDHREC rank", "EDHREC-Rang"), "edhrec_rank"], ["synergy", buildCopy("Synergy", "Synergie"), "synergy"], ["rating_h", buildCopy("Card rating", "Kartenbewertung"), "rating_h"], ["strength", buildCopy("Usage index", "Nutzungsindex"), "strength"],
  ["playgroup", "Playgroup", "playgroup"],
  ["roles", buildCopy("Roles", "Rollen"), null], ["labels", buildCopy("Archetype labels", "Archetyp-Marken"), null], ["produced_mana", buildCopy("Produces mana", "erzeugt Mana"), null], ["sim_status", "Simulator", "sim_status"], ["note", buildCopy("Note", "Notiz"), null],
];
// Keep the legacy request, column and preference keys. This summary describes
// usage, never the independent card judgement. No grade or tier colour.
function usageIndex(item) {
  return item && ["S", "A", "B", "C", "D"].includes(item.tier)
    && Number.isFinite(item.index) && item.index >= 0 && item.index <= 100 ? item.index : null;
}
function usageLabel(item) {
  if (item && item.tier === "N") return buildCopy("Not indexed", "Nicht im Index");
  if (item && item.tier === "U") return buildCopy("Insufficient data", "Zu wenig Daten");
  const index = usageIndex(item);
  return index === null ? buildCopy("unknown", "unbekannt") : buildNum(index, 1);
}
function ratingForCard(card) {
  if (state.confirmedRatingPlayers !== state.ratingPlayers) return null;
  // Card dialogs can hold objects from older requests across async mark/label saves.
  return state.byId?.get(card.card_id) ?? null;
}
// Distance of the value at the chosen table size from the six-player reading.
function ratingShift(card) {
  return Number.isInteger(card.rating_h) && Number.isInteger(card.rating_h6) ? card.rating_h - card.rating_h6 : 0;
}
function ratingShiftText(shift) {
  return shift > 0 ? "+" + shift : "−" + Math.abs(shift);
}
function ratingSummaryText(card) {
  card = ratingForCard(card);
  if (!card || card.rating_h == null) return "";
  const p = [4, 5, 6, 7, 8].includes(state.ratingPlayers) ? state.ratingPlayers : 6;
  const shift = ratingShift(card);
  const deltaText = shift ? ` (${p}P Δ${ratingShiftText(shift)})` : ` (${p}P)`;
  const rankText = card.rating_role_rank && card.rating_role_total ? `, #${card.rating_role_rank}/${card.rating_role_total}` : "";
  return `${buildCopy("Card rating (model judgement)", "Kartenbewertung (Modellurteil)")} ${card.rating_h}${deltaText}${rankText}`;
}
function ratingMark(card) {
  card = ratingForCard(card);
  if (!card || card.rating_h == null) return null;
  const shift = ratingShift(card);
  return h("span", { class: "pill", title: ratingSummaryText(card) }, `${card.rating_tier} ${card.rating_h}` + (shift ? ` (${ratingShiftText(shift)})` : ""));
}
function tierMark(card, extra = "") {
  if (!state.showTier || !state.strength) return null;
  const item = state.strength.map.get(card.card_id);
  if (!item) return null;
  const label = usageLabel(item);
  const title = buildCopy("Usage index (not a card rating): ", "Nutzungsindex (kein Kartenurteil): ") + label;
  return h("span", { class: "usage-mark" + extra, title, "aria-label": title },
    buildCopy("Usage ", "Nutzung ") + (usageIndex(item) === null ? "–" : label));
}
function cell(card, key) {
  if (card.in_collection === false && ["owned", "available", "reserved"].includes(key)) {
    return h("td", { class: "num muted", title: missingInventoryNote(card) }, buildCopy("unknown", "unbekannt"));
  }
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
    if (!e || e.pct === null || e.pct === undefined) return h("td", { class: "num muted" }, buildCopy("unknown", "unbekannt"));
    const count = e.denominator ? `${StudioUI.num(e.numerator, 0)}/${StudioUI.num(e.denominator, 0)} · ` : "";
    return h("td", { class: "num" + (e.denominator !== null && e.denominator < state.small ? " low" : ""), title: (e.origin === "signal" ? "Stored signal (import-signals): " : "EDHREC page: ") + e.page + (e.denominator ? "" : buildCopy(". Denominator unknown", ". Nenner unbekannt")) }, `${count}${StudioUI.num(e.pct, 0)} %`);
  }
  if (key === "synergy") {
    const v = sortValue(card, "synergy");
    return h("td", { class: "num" + (v === null ? " muted" : ""), title: buildCopy("This commander’s EDHREC synergy (stored signal)", "EDHREC-Synergie dieses Commanders (gespeichertes Signal)") }, v === null ? buildCopy("unknown", "unbekannt") : `${v > 0 ? "+" : ""}${StudioUI.num(100 * v, 0)} %`);
  }
  if (key === "rating_h") {
    const rating = ratingForCard(card);
    if (!rating || rating.rating_h == null) return h("td", { class: "num muted" }, "–");
    return h("td", { class: "num", title: ratingSummaryText(card) }, rating.rating_tier ? `${rating.rating_tier} · ${rating.rating_h}` : ratingSummaryText(card));
  }
  if (key === "strength") {
    if (!state.strength) return h("td", { class: "num muted", title: buildCopy("Sort by usage index to load it", "Zum Laden nach Nutzungsindex sortieren") }, "–");
    const item = state.strength.map.get(card.card_id);
    return h("td", { class: usageIndex(item) === null ? "num muted" : "num", title: buildCopy("Usage data, not a card rating", "Nutzungsdaten, kein Kartenurteil") }, usageLabel(item));
  }
  if (key === "playgroup") {
    if (!card.playgroup) return h("td", { class: "num muted" }, buildCopy("unknown", "unbekannt"));
    const p = card.playgroup;
    const gap = p.observed_winrate_gap_pp !== null ? `${p.observed_winrate_gap_pp > 0 ? "+" : ""}${StudioUI.num(p.observed_winrate_gap_pp, 1)} pp` : "–";
    const turn = p.median_cast_turn !== null ? `T${StudioUI.num(p.median_cast_turn, 1)}` : "–";
    return h("td", { class: "num" + (p.insufficient_sample ? " low" : ""), title: `${buildCopy("Playgroup Live: cast turn ", "Playgroup Live: Cast-Turn ")}${turn}, Winrate-Gap ${gap}` }, `${p.live_inclusion_pct !== null ? StudioUI.num(p.live_inclusion_pct, 0) + " %" : "–"} · ${turn} · ${gap}`);
  }
  const value = card[key];
  return h("td", { class: typeof value === "number" ? "num" : "" }, value === null || value === undefined ? "" : typeof value === "number" ? StudioUI.numFlex(value, 2) : value);
}
// Count every active filter group so #filter-count always reflects the true filter state (#1833).
const FILTER_OPEN_KEY = "studio.builder.filters-open";
function activeFilters() {
  const active = [];
  if (state.colors && state.colors.size) active.push(`${buildCopy("Color (", "Farbe (")}${[...state.colors].join("")})`);
  if ($("q") && $("q").value.trim() !== "") active.push(buildCopy("Search", "Suche"));
  if ($("type-filter") && $("type-filter").value !== "") active.push(buildCopy("Type", "Typ"));
  if ($("role-filter") && $("role-filter").value !== "") active.push(buildCopy("Role", "Rolle"));
  if ($("label-filter") && $("label-filter").value !== "") active.push(buildCopy("Label", "Marke"));
  if (($("mv-min") && $("mv-min").value !== "") || ($("mv-max") && $("mv-max").value !== "")) {
    active.push(buildCopy("Mana value", "Manawert"));
  }
  if ($("f-free") && !$("f-free").checked) active.push(buildCopy("Include reserved copies", "auch belegte"));
  for (const [id, label] of [
    ["f-notin", buildCopy("Not in deck", "nicht im Deck")],
    ["f-fav", buildCopy("Favorites", "Favoriten")],
    ["f-excl", buildCopy("Excluded", "Ausgeschlossene")],
    ["f-sim", buildCopy("Simulation-ready", "Simulator-bereit")],
    ["f-unowned", buildCopy("Purchase pool", "Zukauf-Pool")],
  ]) {
    if ($(id) && $(id).checked) active.push(label);
  }
  if (state.finder?.label()) active.push(state.finder.label());
  if (state.superfriendsFilter) active.push(`${buildCopy("Quick filter (", "Schnellfilter (")}${state.superfriendsFilter})`);
  // Choosing a stored #universe disables #cohort and #bracket-bar in pool filtering via activeScope().
  if (state.cohort && state.cohort !== "all" && !state.universe) active.push(`${buildCopy("Cohort (", "Kohorte (")}${cohortName(state.cohort)})`);
  if (state.gcBand) active.push(buildCopy("Game Changer band", "Game-Changer-Band"));
  if (state.universe) active.push(`${buildCopy("Deck universe (", "Universum (")}${state.universe})`);
  if (state.subset) active.push(buildCopy("Subset", "Teilmenge"));
  return { count: active.length, labels: active };
}
function updateFilterChip() {
  const chip = $("filter-count");
  if (!chip) return;
  const { count, labels } = activeFilters();
  chip.hidden = count === 0;
  chip.textContent = `${StudioUI.num(count)}${buildCopy(" active", " aktiv")}`;
  chip.title = count ? `${buildCopy("Active filters (", "Aktive Filter (")}${StudioUI.num(count)}): ${labels.join(", ")}` : buildCopy("No active filters", "Keine Filter aktiv");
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
const filterHooks = { presets: null, reset: null, scope: null };
const SUPERFRIENDS_LABELS = { planeswalker: "Planeswalker", proliferate: "Proliferate", counters: "Counter/Loyalty", boardwipe: "Boardwipes", fixing5c: buildCopy("Five-color fixing", "5C-Fixierung"), missing: buildCopy("Purchase candidates only (missing)", "Nur Zukauf (fehlt)") };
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
    specs.push({ label: `${buildCopy("Color ", "Farbe ")}${letter === "C" ? buildCopy("colorless", "farblos") : letter}`, clear: () => {
      state.colors.delete(letter);
      for (const btn of $("color-filter").querySelectorAll("button")) btn.classList.toggle("on", state.colors.has(btn.textContent));
      state.shown = 120; renderPool();
    } });
  }
  if (text("q").trim() !== "") specs.push({ label: `${buildCopy("Search: “", "Suche: „")}${text("q").trim().slice(0, 24)}${buildCopy("”", "“")}`, clear: fire("q", "") });
  if (text("type-filter") !== "") specs.push({ label: `${buildCopy("Type: ", "Typ: ")}${option("type-filter")}`, clear: fire("type-filter", "") });
  if (text("role-filter") !== "") specs.push({ label: `${buildCopy("Role: ", "Rolle: ")}${option("role-filter")}`, clear: fire("role-filter", "") });
  if (text("label-filter") !== "") specs.push({ label: `${buildCopy("Label: ", "Marke: ")}${option("label-filter")}`, clear: fire("label-filter", "") });
  if (text("mv-min") !== "" || text("mv-max") !== "") {
    specs.push({ label: `${buildCopy("Mana value ", "Manawert ")}${text("mv-min") || "–"}${buildCopy(" to ", " bis ")}${text("mv-max") || "–"}`, clear: () => { $("mv-min").value = ""; $("mv-max").value = ""; state.shown = 120; renderPool(); } });
  }
  if ($("f-free") && !$("f-free").checked) specs.push({ label: buildCopy("Include reserved copies", "auch belegte"), clear: fire("f-free", true) });
  for (const [id, label] of [["f-notin", buildCopy("Not in deck", "nicht im Deck")], ["f-fav", buildCopy("Favorites", "Favoriten")], ["f-excl", buildCopy("Excluded", "Ausgeschlossene")], ["f-sim", buildCopy("Simulation-ready", "Simulator-bereit")]]) {
    if ($(id) && $(id).checked) specs.push({ label, clear: fire(id, false) });
  }
  if ($("f-unowned") && $("f-unowned").checked) specs.push({ label: buildCopy("Purchase pool", "Zukauf-Pool"), clear: fire("f-unowned", false, "change") });
  if (state.finder?.label()) specs.push({ label: state.finder.label(), clear: state.finder.clear });
  if (state.superfriendsFilter) {
    specs.push({ label: `${buildCopy("Quick filter: ", "Schnellfilter: ")}${SUPERFRIENDS_LABELS[state.superfriendsFilter] || state.superfriendsFilter}`, clear: () => {
      state.superfriendsFilter = ""; state.shown = 120;
      if (filterHooks.presets) filterHooks.presets();
      renderPool();
    } });
  }
  if (state.cohort && state.cohort !== "all" && !state.universe) specs.push({ label: `${buildCopy("Cohort: ", "Kohorte: ")}${cohortName(state.cohort)}`, clear: fire("cohort", "all", "change") });
  if (state.gcBand) specs.push({ label: buildCopy("Game Changer band", "Game-Changer-Band"), clear: fire("cohort", "all", "change") });
  if (state.universe) specs.push({ label: `${buildCopy("Deck universe: ", "Universum: ")}${state.universe}`, clear: fire("universe", "", "change") });
  if (state.subset) specs.push({ label: `${buildCopy("Subset: ", "Teilmenge: ")}${state.subset.info.label}`, clear: () => { applySubset([]); } });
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
    h("button", { type: "button", class: "chip-x", title: buildCopy("Remove filter", "Filter entfernen"), "aria-label": `${buildCopy("Remove filter: ", "Filter entfernen: ")}${spec.label}`, onclick: () => {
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
// Hydration may need the purchase pool for existing draft rows. That does not
// authorize relaxing the user's availability filter, even for an exact match.
function hiddenPurchaseMatch() {
  const query = $("q").value.trim();
  if (!query || !state.includeUnowned || !$("f-unowned")?.checked || !$("f-free").checked) return false;
  return filtered({ includeUnavailable: true }).some((card) =>
    (!state.finder || state.finder.matches(card)) && StudioWishlist.isUnowned(card) && StudioSearch.baseRank(card, query) === 0);
}
function renderPool() {
  // Allocation and usage reads can finish after deck loading has failed.
  // Leave the error (and Retry) intact until a real deck is available.
  if (!state.baseRevision && $("build-load-error")) return;
  if (typeof StudioUI.withWorkspacePresentation === "function") return StudioUI.withWorkspacePresentation(renderPoolContent);
  return renderPoolContent();
}
function renderPoolContent() {
  updateFilterChip();
  renderActiveChips();
  const pool = filtered();
  const rows = state.finder ? state.finder.apply(pool, state.searchErrors?.length) : pool;
  $("pool-count").textContent = `${StudioUI.num(rows.length, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(state.pool.length - state.commanderIds.length, 0)}${buildCopy(" cards", " Karten")}` + ($("q").value.trim() ? buildCopy(" · sorted by relevance", " · nach Relevanz sortiert") : "") + ($("q").value.trim() && state.germanNames === false ? buildCopy(" · German card names unavailable", " · deutsche Kartennamen nicht verfügbar") : "") + (state.subset ? ` · ${state.subset.info.label}` : "");
  const body = $("pool-body"); body.replaceChildren();
  if (state.searchErrors && state.searchErrors.length) {
    body.append(h("div", { id: "search-syntax-error", class: "empty" },
      h("b", {}, buildCopy("Search syntax note:", "Hinweis zur Suchanfrage:")),
      ...state.searchErrors.map((msg) => h("p", {}, msg)),
      h("p", { class: "muted" }, buildCopy("Examples: ", "Beispiele: ") + "t:creature · subtype:elf · super:legendary · kw:flying · otag:ramp · mv<=2 · sol ring or mana crypt · -(t:land or mv>=4) · \"draw a card\"")));
    return;
  }
  if (!rows.length) {
    if (hiddenPurchaseMatch()) {
      body.append(h("div", { class: "empty" },
        h("p", { role: "status" }, buildCopy("This purchase candidate is hidden by “Available copies only”.", "Der Filter „nur freie“ blendet diesen Zukauf aus.")),
        h("button", { id: "show-purchase-match", type: "button", class: "chip", onclick: (event) => {
          if (!body.contains(event.currentTarget) || !hiddenPurchaseMatch()) return;
          $("f-free").checked = false;
          $("f-free").dispatchEvent(new Event("input"));
          $("q").focus();
        } }, buildCopy("Include purchases and reserved copies", "Zukäufe und belegte Karten einblenden"))));
    } else {
      const searching = Boolean($("q").value.trim());
      const clearText = () => {
        $("q").value = "";
        $("q").dispatchEvent(new Event("input"));
        $("q").focus();
      };
      body.append(h("div", { class: "empty", id: "finder-empty" },
        h("p", { role: "status" }, h("b", {}, buildCopy("No cards match these filters.", "Keine Karte passt zu diesen Filtern."))),
        h("p", { class: "muted" }, searching
          ? buildCopy("Clear the search and keep your other filters.", "Lösche den Suchtext. Deine anderen Filter bleiben erhalten.")
          : buildCopy("Try another role or check the filters for available copies and favorites.", "Probiere eine andere Rolle oder prüfe die Filter für freie Karten und Favoriten.")),
        searching ? h("button", { id: "finder-clear-text", type: "button", onclick: clearText },
          buildCopy("Clear search", "Suchtext löschen")) : null));
    }
    return;
  }
  const part = rows.slice(0, state.shown);
  if (state.view === "grid") {
    body.append(h("div", { class: "grid" }, part.map(tile)));
  } else {
    const columns = COLUMNS.filter(([key]) => state.columns.has(key));
    const head = h("tr", {}, h("th", {}, ""), columns.map(([key, label, sortKey]) => h("th", {
      class: ["available", "owned", "reserved", "freq", "trend", "edhrec", "edhrec_rank", "mana_value", "synergy", "rating_h", "strength"].includes(key) ? "num" : "",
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
    body.append(h("p", {}, h("button", { type: "button", onclick: () => { state.shown += 240; renderPool(); } }, `${buildCopy("Show more", "Mehr anzeigen")} (${StudioUI.num(rows.length - part.length, 0)})`)));
  }
}

// ---------- deck ----------
function add(card) {
  const count = qty(card.card_id);
  if (count >= maxCopies(card)) { toast(card.available < 1 ? buildCopy("No available copy in the collection.", "Keine freie Kopie in der Sammlung.") : buildCopy("Already in the deck.", "Schon im Deck.")); return; }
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
let committing = false; // a revision save is in the air (commitRevision, #2312)
function renderSaveState() {
  if (typeof StudioDraftReview !== "undefined") StudioDraftReview.render({
    h, state, entries, copy:buildCopy, num:buildNum, openCard, blocked:branchLoading > 0 || loadFailed,
    goToView:StudioWorkbench.goToView,
  });
  // Register only while this tab has unacknowledged edits, not for a saved draft
  // awaiting a revision. The browser owns the warning text and may suppress it.
  if (typeof window !== "undefined") {
    const listen = state.needsDraftPut ? "addEventListener" : "removeEventListener";
    window[listen]("beforeunload", warnUnsavedDraft);
    window[listen]("studio-before-commander-switch", confirmCommanderSwitch);
  }
  recheckTamAbilityScope();
  if (typeof StudioChulaneDiagnostics !== "undefined") clearInexactChulaneDiagnostics();
  const box = $("save-state");
  box.title = "";
  if (branchLoading > 0) { box.textContent = buildCopy("Loading variant …", "Variante lädt …"); return; }
  // #1727: a failed load blocks saving and discarding until a load succeeds; while a load runs
  // the editor still shows the previous variant, so its notices are hidden
  if (loadFailed) {
    box.replaceChildren(
      h("span", { class: "pill bad" }, buildCopy("Load failed; nothing was saved by this load. Save revision and Discard draft are locked until a variant loads.", "Laden fehlgeschlagen: Durch diesen Ladevorgang wurde nichts gespeichert. „Als Stand speichern“ und „Entwurf verwerfen“ sind bis zum erfolgreichen Laden gesperrt.")),
      state.needsDraftPut ? buildCopy(" Draft not saved yet. ", " Entwurf noch nicht gesichert. ") : " ",
      h("button", { type: "button", class: "small", onclick: () => retryLoad().catch((error) => fail(error)) }, buildCopy("Retry loading", "Erneut laden")),
      failedTarget?.brokenDraft ? " " : "",
      failedTarget?.brokenDraft
        ? h("button", { type: "button", class: "small", onclick: () => discardBrokenDraft().catch((error) => fail(error)) }, buildCopy("Discard the damaged draft and open the saved revision", "Beschädigten Entwurf verwerfen und gespeicherten Stand öffnen"))
        : "",
    );
    return;
  }
  // #1739: a draft conflict (409 from PUT or conditional DELETE) must stay visible and
  // actionable even when baseStale is also set; when baseStale is set, rescue to a new variant
  // stays offered alongside "Aktuellen Stand laden".
  if (state.draftConflict) {
    const items = [h("span", { class: "pill bad" }, buildCopy("Conflict: the draft changed in another tab", "Konflikt: Entwurf in anderem Tab geändert"))];
    if (state.savedSeq !== state.changeSeq) {
      items.push(" ", h("span", { class: "muted" }, buildCopy("You can’t switch decks or variants until you load the latest revision.", "Jeder Deck- und Variantenwechsel bleibt bis „Aktuellen Stand laden“ gesperrt.")));
    }
    // the list in the editor is this tab's work: rescuing it as a new variant stays
    // offered for every draft conflict, not only a stale base (#2312)
    items.push(" ", h("button", { type: "button", class: "small", onclick: () => openNewBranchModal() }, buildCopy("Save as new variant", "Als neue Variante speichern")));
    items.push(
      " ",
      h("button", { type: "button", class: "small", onclick: () => {
        if (committing) { toast(buildCopy("A save is already in progress. Please wait.", "Speichern läuft schon, bitte warten.")); return; } // a load now would be dropped by the save
        // the conflict is resolved by taking the stored draft: the local list is given up on purpose
        loadDecks().then(() => loadBranch({ discardLocal: true })).catch((error) => fail(error));
      } }, buildCopy("Load latest revision", "Aktuellen Stand laden")),
    );
    box.replaceChildren(...items);
    return;
  }
  // B2b (#1658), #1727: the saved state under this draft moved (an adoption, another tab):
  // saving into this variant is refused; the work can be kept as a new variant, or the draft is
  // discarded and the current state loaded. The notice stays until one of the two is done.
  if (state.baseStale) {
    box.replaceChildren(
      h("span", { class: "pill bad" }, buildCopy("Draft is out of date: its underlying revision changed. Save it as a new variant to keep your work, or discard the draft and reload to lose it", "Entwurf ist veraltet: der Stand darunter wurde inzwischen geändert. Als neue Variante speichern behält die Arbeit; Verwerfen und neu laden löscht sie")),
      " ",
      h("button", { type: "button", class: "small", onclick: () => openNewBranchModal() }, buildCopy("Save as new variant", "Als neue Variante speichern")),
      " ",
      h("button", { type: "button", class: "small", onclick: () => discardStaleDraft().catch((error) => fail(error)) }, buildCopy("Discard draft and load latest revision", "Entwurf verwerfen und aktuellen Stand laden")),
    );
    return;
  }
  // Dirty also means "saved as draft but not as revision". Only an
  // acknowledged PUT of this exact edit clears needsDraftPut.
  if (state.needsDraftPut) {
    box.textContent = buildCopy("Draft not saved yet", "Entwurf noch nicht gesichert");
    return;
  }
  // the top bar has room for a short notice; the title keeps what is still missing
  box.title = state.dirty ? buildCopy("Draft saved, not yet saved as a revision", "Entwurf gesichert, noch nicht als Stand gespeichert") : "";
  box.textContent = state.dirty ? buildCopy("Draft saved", "Entwurf gesichert") : buildCopy("saved", "gespeichert");
}
function confirmCommanderSwitch(event) {
  if (!state.needsDraftPut) return;
  if (!window.confirm(buildCopy("The latest edit has not been saved. Switch commanders anyway and risk losing it?",
    "Die letzte Änderung ist nicht gesichert. Commander trotzdem wechseln und den Verlust riskieren?"))) {
    event.preventDefault();
    return;
  }
  // The switch was explicitly confirmed. Do not ask again at beforeunload.
  window.removeEventListener("beforeunload", warnUnsavedDraft);
}
function warnUnsavedPrimer(event) {
  if (state.primerDrafts.size === 0) return;
  event.preventDefault();
  event.returnValue = true;
}
function warnUnsavedDraft(event) {
  if (!state.needsDraftPut) return;
  event.preventDefault();
  event.returnValue = true;
}
// A module or a compiled list replaces the main cards. The deck keeps its commander: a draft with
// another one, or with none, could not be loaded again.
function replaceWorkingList(cards) {
  const main = (cards || []).filter((card) => !card.is_commander && card.zone !== "commander");
  if (main.some((card) => !state.byId.has(card.card_id))) {
    toast(buildCopy("Some cards are outside the loaded pool. Nothing was changed.", "Einige Karten sind nicht im geladenen Pool. Nichts geändert."));
    return false;
  }
  state.list = new Map(main.map((card) => [card.card_id, Number(card.qty ?? card.quantity ?? 1)]));
  changed();
  return true;
}
function changed() {
  // A refused first load has no editable base. Filter changes can still
  // redraw the pool; do not turn an isolated click into a replacement draft.
  if (!state.baseRevision) {
    state.list.clear();
    toast(buildCopy("Load a variant before editing.", "Lade zuerst eine Variante, bevor du Karten bearbeitest."));
    return;
  }
  state.dirty = true; state.needsDraftPut = true; state.changeSeq += 1;
  renderSaveState(); renderAll();
  clearTimeout(saveTimer);
  // while a revision save is in the air no draft PUT may advance the stamp the save names
  // (#2312); the save re-syncs the dirty list on the new base when it lands
  if (!committing) saveTimer = setTimeout(syncDraft, 500);
}
// One save after the other: two saves in the air could reach the server in the wrong order
// and leave the older list stored.
let syncQueue = Promise.resolve();
function syncDraft(forcePut = false) {
  const run = () => syncDraftNow(forcePut);
  syncQueue = syncQueue.then(run, run); // a failed save never blocks the next one
  return syncQueue;
}
async function syncDraftNow(forcePut = false) {
  return validateDraftSnapshot(forcePut, false);
}
function retryDataCheck() {
  // Serialize with autosave but do not perform or acknowledge a write. If the
  // editor changed while the retry was waiting, its own check takes precedence.
  const {deckId, branch, baseRevision, changeSeq, includeUnowned} = state;
  const epoch = loadSeq;
  const run = () => {
    if (branchLoading || epoch !== loadSeq || deckId !== state.deckId || branch !== state.branch ||
        baseRevision !== state.baseRevision || changeSeq !== state.changeSeq || includeUnowned !== state.includeUnowned) return;
    return validateDraftSnapshot(false, true);
  };
  syncQueue = syncQueue.then(run, run);
  return syncQueue;
}
async function validateDraftSnapshot(forcePut, checkOnly) {
  const seq = state.changeSeq; // the list as of this change is what this call saves
  const { deckId, branch, baseRevision, draftUpdatedAt } = state;
  const epoch = loadSeq;
  const current = () => epoch === loadSeq && deckId === state.deckId
    && branch === state.branch && baseRevision === state.baseRevision
    && draftUpdatedAt === state.draftUpdatedAt;
  const diagnosticsRoute = typeof StudioChulaneDiagnostics !== "undefined"
    ? chulaneDiagnosticsRoute() : null;
  try {
    const cards = entries();
    const pending = state.needsDraftPut && state.dirty;
    // never while a load runs: the list may be replaced (#1727); never while a revision
    // save is in the air, except the save's own flush before it names the stamp (#2312)
    const shouldPut = Boolean(baseRevision) && !checkOnly && pending && branchLoading === 0 && (forcePut || !committing);
    // Validation is not a storage receipt. Observe both failures, but advance
    // CAS immediately after a valid PUT even when the check is slow or fails.
    const includeUnowned = state.includeUnowned;
    const check = api("/api/check", "POST", { cards, owned_only: !includeUnowned })
      .then(result => ({result}), error => ({error}));
    const putRes = shouldPut
        ? await api(`/api/decks/${encodeURIComponent(state.deckId)}/branches/${encodeURIComponent(state.branch)}/draft`, "PUT", {
            cards,
            base_revision_id: state.baseRevision,
            expected_updated_at: state.draftUpdatedAt || null,
            expected_base_revision_id: state.baseRevision,
            check_conflict: true,
          })
        : null;
    if (!current()) return;
    // A successful HTTP status alone does not acknowledge the submitted list.
    // Keep the previous CAS stamp and unsent edit on a malformed/stale receipt.
    if (shouldPut && (putRes?.saved !== true || typeof putRes.updated_at !== "string"
        || !putRes.updated_at.trim() || putRes.updated_at.trim() !== putRes.updated_at
        || putRes.updated_at === draftUpdatedAt)) {
      throw new Error(buildCopy("Draft save not confirmed. Keep this tab open.",
        "Entwurfsspeicherung nicht bestätigt. Diesen Tab offen lassen."));
    }
    if (putRes) {
      state.draftUpdatedAt = putRes.updated_at;
      if (state.changeSeq === seq) {
        state.needsDraftPut = false;
        if (diagnosticsRoute !== null && diagnosticsRoute === chulaneDiagnosticsRoute()) {
          bindChulaneDiagnosticsList(cards);
        }
      }
      state.draftConflict = false;
    }
    if (!checkOnly && (!pending || putRes)) state.savedSeq = Math.max(state.savedSeq, seq); // only a save that reached the server counts
    // The old PUT still supplies the stamp for a newer local edit, not its checks.
    if (state.changeSeq !== seq) return;
    if (putRes) renderSaveState();
    const {result, error} = await check;
    if (epoch !== loadSeq || deckId !== state.deckId || branch !== state.branch ||
        baseRevision !== state.baseRevision || (putRes?.updated_at ?? draftUpdatedAt) !== state.draftUpdatedAt ||
        state.changeSeq !== seq || includeUnowned !== state.includeUnowned) return;
    const count = n => Number.isSafeInteger(n) && n >= 0;
    const counts = data => data && typeof data === "object" && !Array.isArray(data) && Object.values(data).every(count);
    const shape = result?.shape;
    if (!Array.isArray(result?.issues) || !result.issues.every(i => i && typeof i.code === "string"
        && typeof i.message === "string" && typeof i.severity === "string")
        || !count(shape?.lands) || !count(shape?.creatures)
        || ![result.roles, shape.types, shape.pips, shape.mana_sources, shape.curve].every(counts)
        || ![0, 1, 2, 3, 4, 5, 6, 7].every(k => count(shape.curve[k]))) {
      const unavailable = buildCopy("Data check unavailable. Check this list again.", "Datenprüfung nicht verfügbar. Liste erneut prüfen.");
      state.issues = [{code: buildCopy("Data check", "Datenprüfung"), checkUnavailable: true, severity: "warning", message: unavailable}];
      state.shape = null; state.deckRoles = {}; state.combos = null;
      renderSaveState(); renderHeader(); renderDeck();
      fail(error || new Error(unavailable));
      return;
    }
    state.issues = result.issues; state.shape = result.shape; state.deckRoles = result.roles || {}; state.combos = result.combos || null;
    renderSaveState();
    renderHeader(); renderDeck();
  } catch (error) {
    if (!current()) return;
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
  const {deckId, branch, baseRevision} = state;
  const token = loadSeq;
  if (committing || document.hidden || !state.deckId || state.savedSeq !== seq) return;
  const readSeq = state.foreignDraftReadSeq = (state.foreignDraftReadSeq ?? 0) + 1;
  const read = state.foreignDraftPending = { epoch: token, readSeq };
  const current = () => !committing && token === loadSeq && state.changeSeq === seq
    && state.foreignDraftReadSeq === readSeq
    && state.deckId === deckId && state.branch === branch && state.baseRevision === baseRevision;
  const diagnostics = typeof StudioChulaneDiagnostics !== "undefined";
  const refuse = () => {
    state.draftConflict = true;
    bindTamAbilityDeck([]);
    if (diagnostics) renderSaveState();
  };
  const key = (rows) => JSON.stringify(rows.map((card) => [card.card_id, card.zone, card.quantity]).sort());
  try {
    const found = await api(`/api/decks/${encodeURIComponent(deckId)}/branches/${encodeURIComponent(branch)}/draft`);
    if (!found.draft || !current()) return;
    const cards = withCollectionIds(found.draft.cards);
    const updatedAt = found.draft.updated_at;
    // An opening purchase read must not follow a draft adopted from another page.
    if (state.tamPurchaseIntent && updatedAt !== state.draftUpdatedAt) state.tamPurchaseIntent += 1;
    const incomingValid = Array.isArray(cards) && cards.every((card) => card
      && typeof card.card_id === "string" && card.card_id.length > 0
      && (card.zone === "main" || card.zone === "commander")
      && Number.isSafeInteger(card.quantity) && card.quantity > 0)
      && new Set(cards.map((card) => JSON.stringify([card.zone, card.card_id]))).size === cards.length;
    const commanderRows = (rows) => rows.filter((card) => card.zone === "commander");
    if (typeof updatedAt !== "string" || !updatedAt.trim()
        || found.draft.base_revision_id !== baseRevision || !incomingValid
        || key(commanderRows(cards)) !== key(commanderRows(entries()))) {
      refuse();
      return;
    }
    const pending = state.tamDraftApply?.load === token ? state.tamDraftApply : null;
    if (key(cards) === key(entries())) {
      const wasVisible = activeTamAbilityDeck();
      // The visible list already matches all entries (not just the main deck).
      state.draftUpdatedAt = updatedAt;
      if (state.draftConflict) {
        state.draftConflict = false;
        if (diagnostics) renderSaveState();
      }
      if (pending) {
        pending.requested = pending.applied = updatedAt;
        if (!pending.active) state.tamDraftApply = null;
      }
      bindTamAbilityDeck(cards);
      if (diagnostics && state.dirty) {
        bindChulaneDiagnosticsList(cards);
        if (isChulaneDiagnosticsOverview()) renderDeck();
      }
      if (state.tab === "list" && wasVisible !== activeTamAbilityDeck()) renderDeck();
      return;
    }
    // The new CAS receipt is usable only after the full list can be projected.
    const applying = pending || { load: token, active: 0, applied: null };
    state.tamDraftApply = applying;
    applying.active += 1;
    applying.requested = updatedAt;
    if (diagnostics) clearInexactChulaneDiagnostics();
    try {
      // Commander rows already match the editor's exact IDs and quantities; the
      // owned projection can omit a virtual commander while still listing its ID.
      const missingMain = () => cards.some((card) => card.zone === "main" && !state.byId.has(card.card_id));
      if (missingMain()) {
        // A visibilitychange followed by focus can see the checkbox already set
        // while its pool is still loading. Join that load only if we still need it.
        const hydration = state.includeUnowned && applying.hydration
          ? applying.hydration : ensureUnownedLoadedFor(cards);
        applying.hydration = hydration;
        try {
          await hydration;
        } finally {
          if (applying.hydration === hydration) applying.hydration = null;
        }
      }
      if (!current() || applying.requested !== updatedAt) return;
      if (missingMain()) {
        refuse();
        return;
      }
      useCards(cards);
      state.draftUpdatedAt = updatedAt;
      state.draftConflict = false;
      state.needsDraftPut = false;
      state.dirty = true;
      applying.applied = updatedAt;
      if (diagnostics) bindChulaneDiagnosticsList(cards);
      bindTamAbilityDeck(cards);
      renderAll();
    } catch (error) {
      if (current() && applying.requested === updatedAt) {
        refuse();
      }
      return;
    } finally {
      applying.active -= 1;
      if (state.tamDraftApply === applying && !applying.active
          && (!current() || applying.applied === applying.requested)) {
        state.tamDraftApply = null;
        if (diagnostics && isChulaneDiagnosticsOverview() && chulaneDiagnosticsScope()) renderDeck();
      }
    }
    await syncDraft();
    if (current()) toast(buildCopy("The deck changed on another page (for example, on the Usage data page). The list here is up to date.", "Das Deck wurde auf einer anderen Seite geändert (zum Beispiel auf der Seite Nutzungsdaten). Die Liste hier ist jetzt aktuell."));
  } catch (error) { /* the next look at the tab tries again */ }
  finally {
    if (state.foreignDraftPending === read) state.foreignDraftPending = null;
  }
}
// A planned purchase is stored as scryfall:<oracle id>. Once the card is in the collection the pool
// offers it under its collection id: the editor then shows that same card.
function withCollectionIds(cards) {
  if (!Array.isArray(cards) || !cards.some((card) => card?.card_id?.startsWith?.("scryfall:") && !state.byId.has(card.card_id))) return cards;
  const owned = new Map();
  for (const card of state.byId.values()) if (card.oracle_id && card.in_collection !== false) owned.set(card.oracle_id, card.card_id);
  const merged = new Map();
  const renamed = new Set();
  for (const card of cards) {
    const id = card?.card_id;
    const mapped = card?.zone === "main" && id?.startsWith?.("scryfall:") && !state.byId.has(id) ? owned.get(id.slice(9)) : null;
    const row = mapped ? { ...card, card_id: mapped } : card;
    const key = JSON.stringify([row?.zone, row?.card_id]);
    const same = merged.get(key);
    // both keys of one card in the list: one entry, so no copy is lost and the check names it
    if (mapped) renamed.add(key);
    if (same && renamed.has(key)) same.quantity += row.quantity;
    else if (same) merged.set(Symbol(key), row);
    else merged.set(key, { ...row });
  }
  return [...merged.values()];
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
  pill.textContent = state.issues.some(issue => issue.checkUnavailable) ? buildCopy("Data check unavailable", "Datenprüfung nicht verfügbar") : errors ? `${errors}${buildCopy(errors === 1 ? " error" : " errors", " Fehler")}` : warnings ? `${warnings}${buildCopy(warnings === 1 ? " notice" : " notices", " Hinweise")}` : buildCopy("No issues found in the data check", "Keine Auffälligkeiten in der Datenprüfung");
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
    h("span", {}, `${buildCopy("Studio created this deck automatically. No deck existed for ", "Automatisch angelegt, nicht von dir: Für ")}${StudioCommander.shortName(COMMANDER)}${buildCopy(", so “", " gab es noch kein Deck, darum ist „")}${deck.name}${buildCopy("” was saved with only the commander (", "“ jetzt gespeichert (nur der Commander, ")}${StudioUI.num(deckTotal(), 0)} / 100).`),
    h("button", { type: "button", class: "ghost", onclick: () => { state.autoDeck = null; renderAutoDeckNote(); } }, buildCopy("Dismiss", "Verstanden")));
}
// The Partien page takes the saved revision, never the draft: an unsaved draft says so on the
// button instead of silently playing an older state.
function playAddress(revisionId) {
  return `spielen.html?revision=${encodeURIComponent(revisionId)}`;
}
function renderPlayButton() {
  const button = $("play-state");
  const unsaved = state.dirty || !state.baseRevision;
  button.textContent = unsaved ? buildCopy("Save a revision before playing", "Erst als Stand speichern, dann spielen") : buildCopy("Play with this revision", "Mit diesem Stand eine Partie spielen");
  button.classList.toggle("warn", unsaved);
  button.disabled = false;
}
function deckCards() {
  return [...state.list.keys()].map((id) => state.byId.get(id)).filter(Boolean);
}
function copyWishlist(ownership) {
  if (typeof StudioWishlist === "undefined" || !ownership || !ownership.missingCards.length) return;
  const text = StudioWishlist.formatWishlistText(ownership.missingCards);
  if (!text) return;
  const openFallbackModal = () => {
    const box = $("modal-box"); box.className = "plain";
    const area = h("textarea", { rows: 12, readonly: true, "aria-label": buildCopy("Purchase list", "Zukauf-Liste") }, text);
    box.replaceChildren(
      h("h2", {}, `${buildCopy("Purchase list (", "Zukauf-Liste (")}${StudioUI.num(ownership.missing - ownership.unnamed, 0)}${buildCopy(" missing cards)", " fehlende Karten)")}`),
      h("p", { class: "note" }, buildCopy("Card list only (missing cards from this deck).", "Reine Kartenliste (nur fehlende Karten aus diesem Deck).")),
      area,
      h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, buildCopy("Close", "Schließen")))
    );
    $("modal").hidden = false;
    area.select();
  };
  if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
    navigator.clipboard.writeText(text).then(
      () => toast(`${buildCopy("Purchase list (", "Zukauf-Liste (")}${StudioUI.num(ownership.missing - ownership.unnamed, 0)}${buildCopy(" cards) copied.", " Karten) kopiert.")}`),
      openFallbackModal
    );
  } else {
    openFallbackModal();
  }
}
// TAM only (#1637): the purchase list with its values; every wording and rule of it lives in
// wishlist.js. Other commanders and the Zukauf mode off never ask the server; the server checks
// the stored commander of the deck itself.
async function openTamPurchase() {
  if (typeof StudioWishlist === "undefined" || !StudioWishlist.tamPricesAllowed(COMMANDER, state.includeUnowned)) return;
  const { deckId, branch, baseRevision, changeSeq, tab } = state;
  if (!deckId || branchLoading) return;
  const requestLoad = loadSeq;
  const draftApplying = () => state.tamDraftApply?.load === requestLoad;
  if (draftApplying()) {
    toast(buildCopy("The purchase list is waiting for the current draft. Reload the variant if this persists.",
      "Die Zukauf-Liste wartet auf den aktuellen Entwurf. Lade die Variante erneut, falls das anhält."));
    return;
  }
  const ownership = StudioWishlist.summarizeDeckOwnership(entries(), state.byId);
  if (!ownership.missingCards.length) return;
  let draftStamp = state.draftUpdatedAt;
  const intent = (state.tamPurchaseIntent || 0) + 1;
  state.tamPurchaseIntent = intent;
  const box = $("modal-box");
  const previous = box.firstElementChild;
  const stillOpen = () => state.tamPurchaseIntent === intent && loadSeq === requestLoad && !branchLoading && !draftApplying()
    && state.includeUnowned && state.deckId === deckId && state.branch === branch
    && state.baseRevision === baseRevision && state.changeSeq === changeSeq
    && state.tab === tab && box.firstElementChild === previous;
  const draftReady = () => !state.needsDraftPut && !state.draftConflict;
  const stillCurrent = () => stillOpen() && draftReady() && state.draftUpdatedAt === draftStamp;
  const cardIds = ownership.missingCards.map((card) => card.card_id);
  const ask = () => api("/api/tam/zukauf-richtwerte", "POST", { deck_id: deckId, branch, commander: COMMANDER, card_ids: cardIds });
  let answer;
  try {
    // the server reads the deck's own commander and list: the working list is stored first
    if (state.dirty && state.needsDraftPut) {
      await syncDraft();
      // A successful sync for this same opening may advance the draft stamp.
      if (!stillOpen() || !draftReady()) return;
      draftStamp = state.draftUpdatedAt;
    }
    await StudioWishlist.settleTamSaves();
    if (!stillCurrent()) return;
    answer = await ask();
  } catch (error) { if (stillCurrent()) fail(error); return; }
  if (!stillCurrent()) return;
  let filters = null;
  try { filters = JSON.parse(localStorage.getItem("studio.tam.cardmarket.filters") || "null"); } catch (error) { /* view setting only */ }
  const view = {
    sort: "name", budget: "", filters,
    activeElement: () => document.activeElement,
    onFilters: (chosen) => { try { localStorage.setItem("studio.tam.cardmarket.filters", JSON.stringify(chosen)); } catch (error) { /* view setting only */ } },
    onSave: async (cardId, eurText, enteredOn, filterCode) => {
      await api("/api/tam/cardmarket-eintrag", "POST", { deck_id: deckId, branch, commander: COMMANDER, card_id: cardId, eur_text: eurText, entered_on: enteredOn || null, filter_code: filterCode });
      try { return await ask(); }
      catch (error) {
        throw Object.assign(new Error("TAM purchase list refresh failed", { cause: error }), { tamRefreshFailed: true });
      }
    },
  };
  box.className = "plain";
  box.replaceChildren(
    StudioWishlist.tamPurchaseView(h, answer, ownership.missingCards, view),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, buildCopy("Close", "Schließen")))
  );
  $("modal").hidden = false;
}
async function openChulaneBudgetZukauf() {
  if (typeof StudioWishlist === "undefined" || !StudioWishlist.chulaneBudgetAllowed(COMMANDER, state.includeUnowned)) return;
  const { deckId, branch, baseRevision, changeSeq, tab } = state;
  if (!deckId || branchLoading) return;
  const requestLoad = loadSeq;
  const ownership = StudioWishlist.summarizeDeckOwnership(entries(), state.byId);
  if (!ownership.missingCards.length) return;
  let draftStamp = state.draftUpdatedAt;
  const intent = (state.chulaneBudgetIntent || 0) + 1;
  state.chulaneBudgetIntent = intent;
  const box = $("modal-box");
  const previous = box.firstElementChild;
  const stillOpen = () => state.chulaneBudgetIntent === intent && loadSeq === requestLoad && !branchLoading
    && state.includeUnowned && state.deckId === deckId && state.branch === branch
    && state.baseRevision === baseRevision && state.changeSeq === changeSeq
    && state.tab === tab && box.firstElementChild === previous;
  const draftReady = () => !state.needsDraftPut && !state.draftConflict;
  const stillCurrent = () => stillOpen() && draftReady() && state.draftUpdatedAt === draftStamp;
  const cardIds = ownership.missingCards.map((card) => card.card_id);
  let answer;
  try {
    if (state.dirty && state.needsDraftPut) {
      await syncDraft();
      if (!stillOpen() || !draftReady()) return;
      draftStamp = state.draftUpdatedAt;
    }
    if (!stillCurrent()) return;
    answer = await api("/api/chulane/zukauf-richtwerte", "POST", { deck_id: deckId, branch, commander: COMMANDER, card_ids: cardIds });
  } catch (error) { if (stillCurrent()) fail(error); return; }
  if (!stillCurrent()) return;
  box.className = "plain";
  box.replaceChildren(
    StudioWishlist.chulanePurchaseView(h, answer, ownership.missingCards, { capOnly: true }),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, buildCopy("Close", "Schließen")))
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
      h("span", {}, `${buildCopy("Replace card (postgame report): ", "Karte ersetzen (Nachspiel-Blatt): ")}${hint.cardName}`),
      h("button", { type: "button", class: "small", onclick: () => { state.replaceCardHint = null; renderDeck(); } }, buildCopy("Close", "Schließen"))),
    hint.revision ? h("p", { class: "note" }, `${buildCopy("Revision played: ", "Stand aus der Partie: ")}${hint.revision}`) : null,
    hint.card
      ? h("div", { class: "actions" },
          h("button", { type: "button", class: "primary small", onclick: () => openCard(hint.card, "replace") }, buildCopy("Open card and swap helper", "Karte & Tausch-Helfer öffnen")))
      : h("p", { class: "muted" }, buildCopy("This card was not found in the current deck or pool.", "Diese Karte wurde im aktuellen Deck oder Pool nicht gefunden.")));
}
function renderPlayNotesBox() {
  if (!state.playNotes || !state.playNotes.length) return null;
  return h("div", { class: "card-box play-notes-box", id: "play-notes-box" },
    h("h4", {},
      h("span", {}, buildCopy("Notes from played games (PLAYED_GAME)", "Notizen aus gespielten Partien (PLAYED_GAME)")),
      h("span", { class: "pill good" }, `${StudioUI.num(state.playNotes.length, 0)}${buildCopy(" note", " Notiz")}${state.playNotes.length === 1 ? "" : buildCopy("s", "en")}`)),
    h("p", { class: "note" }, buildCopy("Your observations from played games (PLAYED_GAME), kept separate from tier lists, ratings, and simulation figures.", "Eigene Beobachtungen aus gespielten Partien (PLAYED_GAME) — strikt getrennt von Tierliste, Bewertung und Simulationszahlen.")),
    h("ul", { class: "play-notes-list" }, state.playNotes.map((note) => {
      const cardName = note.card_name || buildCopy("General", "Allgemein");
      const cardObj = note.card_name ? findCardByNameOrId(note.card_name) : null;
      const hintText = note.action_hint ? `${buildCopy("Note: ", "Hinweis: ")}${note.action_hint}` : buildCopy("Note: –", "Hinweis: –");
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
function recheckTamAbilityScope() {
  if (typeof StudioTamAbilities !== "undefined") StudioTamAbilities.recheckScope();
}

// Pool commander IDs are initialized from the workspace. The deck index also
// lists the union across branches. Neither establishes the active list's commander.
function bindTamAbilityDeck(cards) {
  const commanderRows = cards.filter(entry => entry.zone === "commander");
  const sole = commanderRows.length === 1 && commanderRows[0].quantity === 1 ? commanderRows[0] : null;
  const {deckId, branch, baseRevision} = state;
  state.tamAbilityDeck = sole ? {deckId, branch, baseRevision, cardId: sole.card_id} : null;
  recheckTamAbilityScope();
}
function activeTamAbilityDeck() {
  const source = state.tamAbilityDeck;
  return typeof StudioTamAbilities !== "undefined" && !loadFailed && !state.baseStale && !state.draftConflict &&
    Boolean(state.deckId && state.baseRevision) && source?.deckId === state.deckId &&
    source.branch === state.branch && source.baseRevision === state.baseRevision &&
    state.commanderIds.length === 1 && state.commanderIds[0] === source.cardId &&
    StudioTamAbilities.eligible(COMMANDER, [state.byId.get(source.cardId)?.name]);
}

function renderList(body) {
  const problems = new Set(state.issues.map((issue) => issue.card_id).filter(Boolean));
  for (const id of state.commanderIds) {
    const card = state.byId.get(id);
    if (!card) continue;
    body.append(h("div", { class: "commander" }, card.has_image ? image(card, "") : null,
      h("div", {}, h("b", {}, card.name), h("div", { class: "muted" }, "Commander"), h("div", {}, mana(card.mana_cost)),
        h("div", { class: "note" }, `${buildCopy("Color identity ", "Farbidentität ")}${card.colors || buildCopy("colorless", "farblos")}`))));
  }
  if (typeof StudioWishlist !== "undefined") {
    const ownership = StudioWishlist.summarizeDeckOwnership(entries(), state.byId);
    if (ownership.missing > 0 || ownership.unknown > 0) {
      body.append(h("div", { class: "actions", id: "wishlist-summary" },
        h("span", { class: "pill warn", title: buildCopy("Copies in this deck list, including the commander (a Commander deck has 100): owned according to the collection (lower bound), purchase = missing copies", "Kopien dieser Deckliste samt Commander (ein Commander-Deck hat 100): im Besitz laut Sammlung (Untergrenze), Zukauf = fehlende Kopien") }, (ownership.unknown ? buildCopy("Confirmed · ", "Bestätigt · ") : "") + `${buildCopy("Owned: ", "Im Besitz: ")}${StudioUI.num(ownership.owned, 0)}${buildCopy("/100 · To purchase: ", "/100 · Zukauf: ")}${StudioUI.num(ownership.missing, 0)}/100`),
        ownership.unknown ? h("span", { class: "note" },
          buildCopy("Ownership unknown: ", "Besitz unbekannt: ") + StudioUI.num(ownership.unknown, 0)
          + buildCopy(" (excluded from purchase list).", " (nicht auf der Zukauf-Liste).")) : null,
        ownership.unnamed ? h("span", { class: "note" },
          buildCopy("Missing copies without a verified name: ", "Fehlende Kopien ohne bestätigten Namen: ") + StudioUI.num(ownership.unnamed, 0)
          + buildCopy(" (excluded from purchase list).", " (nicht auf der Zukauf-Liste).")) : null,
        ownership.missingCards.length ? h("button", { type: "button", class: "small", id: "copy-wishlist", onclick: () => copyWishlist(ownership) }, buildCopy("Copy purchase list", "Zukauf-Liste kopieren")) : null,
        ownership.missingCards.length && StudioWishlist.tamPricesAllowed(COMMANDER, state.includeUnowned)
          ? h("button", { type: "button", class: "small", id: "tam-zukauf-open", onclick: openTamPurchase }, buildCopy("Purchase list with guide values (TAM)", "Zukauf-Liste mit Richtwerten (TAM)"))
          : null,
        ownership.missingCards.length && StudioWishlist.chulaneBudgetAllowed(COMMANDER, state.includeUnowned)
          ? h("button", { type: "button", class: "small", id: "chulane-zukauf-open", onclick: openChulaneBudgetZukauf }, buildCopy("Purchase budget (Chulane)", "Zukauf-Budget (Chulane)"))
          : null));
    }
  }
  const replaceHintBox = renderReplaceCardHint();
  if (replaceHintBox) body.append(replaceHintBox);
  if (activeTamAbilityDeck()) {
    const evidenceScope = () => branchLoading === 0 && state.tab === "list" && activeTamAbilityDeck()
      && !committing && state.tamDraftApply?.load !== loadSeq ? {
        deck_id: state.deckId, branch: state.branch, revision_id: state.baseRevision,
        draft_stamp: state.draftUpdatedAt || "", epoch: loadSeq,
      } : null;
    const shortlistScope = () => state.needsDraftPut ? null : evidenceScope();
    body.append(StudioTamAbilities.control({
      h, api, modal: $("modal"), box: $("modal-box"), closeModal,
      canOpen: () => branchLoading === 0 && state.tab === "list" && activeTamAbilityDeck(),
      evidenceScope, shortlistScope,
      addToDraft: (before, oracle) => StudioTamShortlist.addDraftCard({
        api, scope: () => !discardingStaleDraft && state.savedSeq === state.changeSeq ? shortlistScope() : null,
        hasCard: (id, selected) => state.byId.get(id)?.oracle_id === selected && qty(id) === 0,
        count: deckTotal,
        apply: (id, stamp) => {
          const focus = document.activeElement;
          state.list.set(id, 1);
          state.draftUpdatedAt = stamp;
          state.dirty = true;
          state.savedSeq = ++state.changeSeq; // Retire any older draft read; the server already wrote this edit.
          renderAll(); renderSaveState();
          if (!focus?.isConnected && ["tam-ability-finder-open", "tam-discovery-open"].includes(focus?.id)) $(focus.id)?.focus();
          syncDraft(); // Revalidate the editor, without rewriting the draft.
        },
      }, before, oracle),
      focusAfterRevocation: () => $("branch-select")?.focus(),
    }));
  }
  const playNotesBox = renderPlayNotesBox();
  if (playNotesBox) body.append(playNotesBox);
  const listModes = [["list", buildCopy("List", "Liste")], ["stack", buildCopy("Stacks", "Stapel")], ["curve", buildCopy("Curve", "Kurve")]];
  const storedMode = StudioUI.recall("studio.builder.list-view", "stack");
  const activeMode = listModes.some(([k]) => k === storedMode) ? storedMode : "stack";
  body.append(h("div", { id: "list-view-toggle", class: "chips", role: "group", "aria-label": buildCopy("Deck view", "Deck-Ansicht") },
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
  if (!cards.length) body.append(h("p", { class: "muted" }, buildCopy("No cards yet. Choose cards from your collection on the left.", "Noch keine Karten. Wähle links Karten aus deiner Sammlung aus.")));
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
        !card.basic && card.roles && card.roles.length ? h("button", { class: "small", type: "button", title: buildCopy("Swap helper: cards with the same role", "Tausch-Helfer: Karten mit gleicher Rolle"), onclick: () => openCard(card, "replace") }, "⇄") : null,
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
    const input = h("input", { id: "df-card", list: "df-card-list", placeholder: buildCopy("Card from the pool …", "Karte aus dem Pool …"), autocomplete: "off", "aria-label": buildCopy("Card for the deck filter", "Karte für den Deckfilter") });
    const add = () => {
      const value = input.value.trim();
      if (!value) return;
      const name = deckFilterNode.names.get(value.toLowerCase());
      if (!name) { toast(`„${value}${buildCopy("” is not in this commander’s card pool. Choose a card from the suggestions.", "“ steht nicht im Kartenpool dieses Commanders. Wähle eine Karte aus der Vorschlagsliste.")}`); return; }
      input.value = "";
      const chosen = wantedNames();
      if (!chosen.includes(name)) applySubset([...chosen, name]);
    };
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); add(); } });
    input.addEventListener("change", () => { if (deckFilterNode.names.has(input.value.trim().toLowerCase())) add(); });
    const chips = h("span", { class: "chips", id: "df-chips" });
    const list = h("datalist", { id: "df-card-list" });
    const clear = h("button", { type: "button", id: "df-clear", onclick: () => applySubset([]) }, buildCopy("Clear filter", "Filter löschen"));
    const label = h("p", { class: "note", id: "df-label" });
    const root = h("div", { class: "sim-box", id: "deck-filter" },
      h("b", {}, buildCopy("Only decks with these cards", "Nur Decks mit diesen Karten")),
      h("div", { class: "actions" }, input, list, h("button", { type: "button", id: "df-add", onclick: add }, buildCopy("add", "hinzufügen")), clear),
      chips, label);
    deckFilterNode = { root, chips, list, clear, label, names };
  }
  const node = deckFilterNode;
  node.names = names;
  const chosen = state.subsetNames;
  node.list.replaceChildren(...[...names.values()].map((name) => h("option", { value: name })));
  node.chips.replaceChildren(...chosen.map((name) => h("button", { type: "button", class: "chip on", title: `${name}${buildCopy(": remove from filter", " aus dem Filter nehmen")}`, onclick: () => applySubset(wantedNames().filter((item) => item !== name)) }, `${name} ✕`)));
  node.clear.disabled = !chosen.length;
  node.label.textContent = state.subset
    ? `${state.subset.info.label}${buildCopy(". The figures below count only these decks. The selected cards are marked “Filter card” and are not ranked.", ". Die Zahlen unten zählen nur diese Decks. Die gewählten Karten sind „Filterkarte“ und werden nicht gerankt.")}`
    : buildCopy("No filter: counts include all source decks for this commander. Only cards from the pool can be selected.", "Kein Filter: die Zahlen zählen alle Quelldecks dieses Commanders. Nur Karten aus dem Pool sind wählbar.");
  return node.root;
}
function layerCommand(key) {
  const layer = state.layers && state.layers.layers.find((item) => item.key === key);
  return layer ? layer.command : null;
}
// No ranking for the current selection; card-level observations are independent.
function emptyDecks(what) {
  const command = layerCommand("decklists");
  return h("div", { class: "empty", id: "no-decks" }, h("b", {}, `${what}${buildCopy(": no comparison available", ": kein Vergleich möglich")}`),
    `${StudioCommander.shortName(COMMANDER)}: ${buildCopy("No deck lists to count for this selection. This does not mean a card is never played. Check “Usage by source” in the card details for separate observations, if available.", "Für diese Auswahl sind keine Decklisten auswertbar. Das heißt nicht, dass eine Karte nie gespielt wird. Einzelne Belege findest du, falls vorhanden, im Kartendetail unter „Nutzung nach Quelle“.")}`,
    command ? h("div", {}, h("code", { class: "cmd" }, command)) : null);
}
function sourceDecks() {
  if (state.subset) return state.subset.info.decks;
  if (activeScope()) return state.universeInfo ? state.universeInfo.denominator : 0;
  if (state.countedUniverse && !(state.cohorts[state.cohort] || 0)) return state.countedUniverse.denominator;
  return state.cohorts[state.cohort] || 0;
}
function similarCacheKey() {
  return `${state.deckId || ""}|${state.branch || ""}|${state.changeSeq}|${state.listGen || 0}|${state.cohort}|${Boolean(state.similarIncludeUnowned)}`;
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
    if (state.similarDecksBusy !== key) return; // a newer request is out
    state.similarDecksBusy = null;
    state.similarDecks = { key, data };
    if (state.tab === "similar" || state.tab === "numbers") renderDeck();
  }, (error) => { if (state.similarDecksBusy !== key) return; state.similarDecksBusy = null; fail(error); });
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
  const simSummary = !simData ? buildCopy("calculating …", "wird berechnet …")
    : !simData.decks_considered ? buildCopy("no source decks in this cohort", "keine Quelldecks in dieser Gruppe")
    : simData.nearest && simData.nearest.length
      ? `${buildCopy("Closest source deck: ", "Nächstes Quelldeck: ")}${StudioUI.num(100 * simData.nearest[0].similarity, 1)}${buildCopy("% overlap (", " % Übereinstimmung (")}${StudioUI.num(simData.nearest[0].shared, 0)}${buildCopy(" shared cards) · Median across ", " gemeinsame Karten) · Median über ")}${StudioUI.num(simData.decks_considered, 0)}${buildCopy(" decks: ", " Decks: ")}${simData.median_similarity_all !== null ? StudioUI.pct(simData.median_similarity_all, 1) : buildCopy("unknown", "unbekannt")}`
      : buildCopy("no overlap", "keine Übereinstimmung");
  const combos = state.combos;
  const comboSummary = combos && combos.listed
    ? `${StudioUI.num(combos.complete.length, 0)}${buildCopy(" complete in deck · ", " vollständig im Deck · ")}${StudioUI.num(combos.one_missing.length, 0)}${buildCopy(" one card short (out of ", " mit genau einer fehlenden Karte (von ")}${StudioUI.num(combos.listed, 0)}${buildCopy(" listed combos)", " gelisteten Kombos)")}`
    : buildCopy("no stored combo list", "keine Kombo-Liste gespeichert");
  const landMed = reference.lands ? `Median ${span(reference.lands)}${buildCopy(" in “", " in „")}${cohortName(state.cohort)}${buildCopy("” (", "“ (")}${StudioUI.num(reference.decks_counted || 0, 0)}${buildCopy(" decks)", " Decks)")}` : buildCopy("no comparison data", "keine Vergleichsdaten");
  const roleMed = reference.role_coverage_median !== undefined && reference.role_coverage_median !== null
    ? `Median ${StudioUI.numFlex(reference.role_coverage_median, 1)}${buildCopy(" in “", " in „")}${cohortName(state.cohort)}${buildCopy("”", "“")}`
    : buildCopy("no comparison data", "keine Vergleichsdaten");
  body.append(h("div", { class: "sim-box", id: "deck-status-box" },
    h("div", { class: "sim-monitor-head" },
      h("b", {}, buildCopy("Deck status (observation, not an overall rating)", "Deck-Zustand (Beobachtung, keine Gesamtnote)")),
      h("button", { type: "button", class: "small", onclick: () => { state.tab = "state"; renderDeck(); } }, buildCopy("Deck status on one page →", "Zustand auf 1 Seite →"))),
    h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {},
      h("tr", {}, h("td", {}, buildCopy("Cards and lands", "Karten & Länder")), h("td", {}, `${StudioUI.num(deckTotal(), 0)}${buildCopy(" / 100 cards · ", " / 100 Karten · ")}${Number.isSafeInteger(shape?.lands) && shape.lands >= 0 ? StudioUI.num(shape.lands, 0) : buildCopy("unknown", "unbekannt")}${buildCopy(" lands (", " Länder (")}${landMed})`)),
      h("tr", {}, h("td", {}, buildCopy("Role coverage", "Rollen-Abdeckung")), h("td", {}, `${StudioUI.num(ownWithRole, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(ownNonlandTotal, 0)}${buildCopy(" nonland cards with a role (", " Nicht-Land-Karten mit Rolle (")}${roleMed})`)),
      h("tr", {}, h("td", {}, buildCopy("Similarity to source decks", "Ähnlichkeit zu Quelldecks")), h("td", {}, simSummary)),
      h("tr", {}, h("td", {}, buildCopy("Combos (Spellbook)", "Kombos (Spellbook)")), h("td", {}, comboSummary)))))));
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
        h("td", {}, c.in_collection ? (c.available > 0 ? `${buildCopy("in pool (", "im Pool (")}${StudioUI.num(c.available, 0)}${buildCopy(" available)", " frei)")}` : buildCopy("in pool (0 available)", "im Pool (0 frei)")) : buildCopy("not in collection", "nicht in Sammlung")),
        h("td", {}, poolCard && poolCard.available > 0 && !qty(poolCard.card_id) ? h("button", { class: "small", type: "button", onclick: () => add(poolCard) }, "+") : null));
    };
    box.replaceChildren(...kids(
      h("h2", {}, detail.name || `${buildCopy("Source deck ", "Quelldeck ")}${deckId}`),
      h("p", { class: "note" }, `${buildCopy("Platform: ", "Plattform: ")}${detail.platform || "–"}${buildCopy(" · Cohort: ", " · Kohorte: ")}${cohortName(detail.cohort || "all")}${buildCopy(" · Cards: ", " · Karten: ")}${StudioUI.num(cards.length, 0)} (${StudioUI.num(ownedRows.length, 0)}${buildCopy(" in your collection, ", " in deiner Sammlung, ")}${StudioUI.num(unownedRows.length, 0)}${buildCopy(" outside your collection)", " außerhalb)")}`),
      detail.url ? h("p", {}, h("a", { href: detail.url, target: "_blank", rel: "noopener noreferrer" }, buildCopy("Open source deck externally ↗", "Quelldeck extern öffnen ↗"))) : null,
      h("h3", {}, `${buildCopy("Cards in your collection (", "Karten in deiner Sammlung (")}${StudioUI.num(ownedRows.length, 0)})`),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { class: "num" }, buildCopy("Qty", "Anz.")), h("th", {}, buildCopy("Card", "Karte")), h("th", {}, buildCopy("Section", "Sektion")), h("th", {}, buildCopy("Collection", "Sammlung")), h("th", {}, ""))),
        h("tbody", {}, ownedRows.map(makeRow)))),
      incUnowned && unownedRows.length ? h("details", {},
        h("summary", {}, `${buildCopy("Cards outside your collection (", "Karten außerhalb deiner Sammlung (")}${StudioUI.num(unownedRows.length, 0)})`),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", { class: "num" }, buildCopy("Qty", "Anz.")), h("th", {}, buildCopy("Card", "Karte")), h("th", {}, buildCopy("Section", "Sektion")), h("th", {}, buildCopy("Collection", "Sammlung")), h("th", {}, ""))),
          h("tbody", {}, unownedRows.map(makeRow))))) : null,
      h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, buildCopy("Close", "Schließen")))
    ));
    $("modal").hidden = false;
  } catch (error) { fail(error); }
}
function renderSimilarDecks(body) {
  renderDeckStatusBox(body);
  body.append(h("h3", {}, `${buildCopy("Similar source decks (", "Ähnliche Quelldecks (")}${cohortName(state.cohort)})`));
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
    h("p", { class: "note", id: "similar-disclosure" }, buildCopy("Similarity means shared cards (Jaccard overlap, excluding basic lands and commanders), not success. It shows which source decks are closest to your current list.", "Ähnlich heißt gleiche Karten (ohne Standardländer und Commander, Jaccard-Übereinstimmung), nicht erfolgreich. Zeigt, welche Quelldecks deiner aktuellen Liste am nächsten liegen.")),
    h("div", { class: "actions" },
      h("label", {}, toggleInput, buildCopy(" Also show cards outside your collection (view only)", " Auch Karten außerhalb deiner Sammlung zeigen (nur Ansicht)")),
      h("a", { class: "nav", href: "decks.html" }, buildCopy("Open Deck browser →", "Deck-Browser öffnen →"))));
  const key = similarCacheKey();
  const found = state.similarDecks && state.similarDecks.key === key ? state.similarDecks.data : null;
  if (!found) {
    body.append(h("p", { class: "muted", id: "similar-wait" }, buildCopy("Calculating …", "Wird berechnet …")));
    return;
  }
  if (found.empty_reason || !found.decks_considered) {
    body.append(h("p", { class: "muted", id: "similar-empty" }, found.empty_reason || buildCopy("No source decks in this comparison cohort.", "Keine Quelldecks in dieser Vergleichsgruppe.")));
    return;
  }
  if (found.decks_considered < (state.small || 30)) {
    body.append(h("p", { class: "pill warn", id: "similar-small" }, `${buildCopy("Small sample: only ", "Kleine Stichprobe: nur ")}${StudioUI.num(found.decks_considered, 0)}${buildCopy(" source decks in “", " Quelldecks in „")}${cohortName(state.cohort)}${buildCopy("” (under ", "“ (unter ")}${StudioUI.num(state.small || 30, 0)}).`));
  }
  const simDecks = found.nearest || [];
  if (simDecks.length) {
    body.append(h("div", { class: "table-wrap" }, h("table", { id: "similar-decks-table" },
      h("thead", {}, h("tr", {},
        h("th", {}, buildCopy("Source deck", "Quelldeck")),
        h("th", {}, buildCopy("Cohort", "Kohorte")),
        h("th", { class: "num" }, buildCopy("Overlap", "Übereinstimmung")),
        h("th", { class: "num" }, buildCopy("Shared cards", "Gemeinsam")),
        h("th", { class: "num" }, buildCopy("Cards (excluding basic lands)", "Karten (ohne Standardländer)")),
        h("th", {}, ""))),
      h("tbody", {}, simDecks.map((d) => h("tr", {},
        h("td", {}, h("b", {}, d.deck_id), h("span", { class: "muted" }, ` (${d.platform || buildCopy("Deck corpus", "Korpus")})`)),
        h("td", {}, cohortName(d.bracket || d.cohort)),
        h("td", { class: "num" }, `${StudioUI.num(100 * d.similarity, 1)} %`),
        h("td", { class: "num" }, StudioUI.num(d.shared, 0)),
        h("td", { class: "num" }, StudioUI.num(d.size, 0)),
        h("td", {}, h("button", { class: "small", type: "button", onclick: () => openSourceDeckModal(d.deck_id) }, buildCopy("View", "Ansehen")))))))));
  }
  const theyPlay = found.they_play_you_dont || [];
  body.append(h("h4", {}, `${buildCopy("Often played in these ", "In diesen ")}${StudioUI.num(simDecks.length, 0)}${buildCopy(" similar decks, missing from your deck", " ähnlichen Decks oft gespielt, fehlt in deinem Deck")}`));
  if (theyPlay.length) {
    body.append(h("div", { class: "table-wrap" }, h("table", { id: "similar-they-play" },
      h("thead", {}, h("tr", {},
        h("th", {}, buildCopy("Card", "Karte")),
        h("th", { class: "num" }, buildCopy("In similar decks (n/N)", "In ähnlichen Decks (n/N)")),
        h("th", { class: "num" }, buildCopy("Share", "Anteil")),
        h("th", {}, buildCopy("Collection", "Sammlung")),
        h("th", {}, ""))),
      h("tbody", {}, theyPlay.map((item) => {
        const poolCard = item.card_id ? state.byId.get(item.card_id) : null;
        const nameEl = h("span", { class: poolCard ? "nm" : "", onclick: () => { if (poolCard) openCard(poolCard); } }, item.name);
        if (poolCard) hoverPreview(nameEl, poolCard);
        return h("tr", {},
          h("td", {}, nameEl),
          h("td", { class: "num" }, `${StudioUI.num(item.hits, 0)}/${StudioUI.num(item.of, 0)}`),
          h("td", { class: "num" }, `${StudioUI.num(100 * item.share, 0)} %`),
          h("td", {}, item.in_pool ? (item.available > 0 ? `${buildCopy("available (", "frei (")}${StudioUI.num(item.available, 0)})` : buildCopy("0 available", "0 frei")) : buildCopy("not in collection", "nicht in Sammlung")),
          h("td", {}, poolCard && poolCard.available > 0 && !qty(poolCard.card_id) ? h("button", { class: "small", type: "button", onclick: () => add(poolCard) }, "+") : null));
      })))));
  } else {
    body.append(h("p", { class: "muted" }, buildCopy("No additional cards in the similar decks.", "Keine weiteren Karten in den ähnlichen Decks.")));
  }
  const youPlay = found.you_play_they_dont || [];
  body.append(h("h4", {}, `${buildCopy("In your deck but rarely played in these ", "In deinem Deck, aber selten in diesen ")}${StudioUI.num(simDecks.length, 0)}${buildCopy(" similar decks", " ähnlichen Decks")}`));
  if (youPlay.length) {
    body.append(h("div", { class: "table-wrap" }, h("table", { id: "similar-you-play" },
      h("thead", {}, h("tr", {},
        h("th", {}, buildCopy("Card", "Karte")),
        h("th", { class: "num" }, buildCopy("In similar decks (n/N)", "In ähnlichen Decks (n/N)")),
        h("th", { class: "num" }, buildCopy("Share", "Anteil")),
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
    body.append(h("p", { class: "muted" }, buildCopy("No differences shown.", "Keine Abweichungen angezeigt.")));
  }
}
function renderNumbers(body) {
  renderDeckStatusBox(body);
  body.append(deckFilterControl());
  const shape = state.shape;
  if (!shape && state.issues.some(issue => issue.checkUnavailable)) {
    body.append(h("p", {role: "status"}, buildCopy("Deck metrics unavailable. Retry the data check.", "Deck-Kennzahlen nicht verfügbar. Datenprüfung wiederholen.")),
      h("button", {type: "button", onclick: retryDataCheck}, buildCopy("Retry check", "Erneut prüfen")));
    return;
  }
  if (!shape) {
    body.append(StudioUI.createBusyView({
      title: buildCopy("Calculating deck metrics …", "Deck-Kennzahlen werden berechnet …"),
      stages: [
        { afterSec: 0, text: buildCopy("Analyzing mana curve, color distribution, and roles …", "Manakurve, Farbverteilung und Rollen werden ausgewertet …") },
        { afterSec: 3, text: buildCopy("Loading reference cohorts and land probabilities …", "Referenzkohorten und Land-Wahrscheinlichkeiten werden geladen …") },
      ],
      lines: 3,
    }).el);
    return;
  }
  body.append(h("h3", {}, buildCopy("Mana curve (excluding lands)", "Manakurve (ohne Länder)")), ...bars([0, 1, 2, 3, 4, 5, 6, 7].map((key) => shape.curve[String(key)] || 0), ["0", "1", "2", "3", "4", "5", "6", "7+"]),
    h("p", {}, `${buildCopy("Average mana value of nonland cards: ", "Durchschnittlicher Manawert der Nichtland-Karten: ")}${StudioUI.num(shape.mana_value, 2)}${shape.mana_value_unknown ? buildCopy(` (${StudioUI.num(shape.mana_value_unknown, 0)} nonland cards without a mana value: unknown, not counted as 0; curve and known mean cover ${StudioUI.num(shape.mana_value_known_count, 0)} cards, known mean ${StudioUI.num(shape.mana_value_known, 2)})`, ` (${StudioUI.num(shape.mana_value_unknown, 0)} Nichtland-Karten ohne Manawert: unbekannt, nicht als 0 gezählt; Kurve und Mittel der bekannten Werte umfassen ${StudioUI.num(shape.mana_value_known_count, 0)} Karten, Mittel der bekannten Werte ${StudioUI.num(shape.mana_value_known, 2)})`) : ""}`));
  const types = h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {}, GROUPS.filter((group) => shape.types[group]).map((group) => h("tr", {}, h("td", {}, GROUP_NAMES[group]), h("td", { class: "num" }, StudioUI.num(shape.types[group], 0)))))));
  body.append(h("h3", {}, buildCopy("Card types", "Kartentypen")), types);
  const colors = h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Color", "Farbe")), h("th", { class: "num" }, buildCopy("Color symbols in costs", "Farbsymbole in Kosten")), h("th", { class: "num" }, buildCopy("Cards that produce this color", "Karten, die die Farbe erzeugen")))),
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
      ? `Median ${StudioUI.numFlex(reference.role_coverage_median, 1)}${buildCopy(" nonland cards with a known role per source deck (", " Nicht-Land-Karten mit bekannter Rolle pro Quelldeck (")}${StudioUI.num(reference.decks_counted || 0, 0)}${buildCopy(" decks counted)", " gezählte Decks)")}`
      : buildCopy("no comparison data", "keine Vergleichsdaten");
    const poolRoleCounts = {};
    for (const c of state.pool) {
      for (const r of (c.roles || [])) poolRoleCounts[r] = (poolRoleCounts[r] || 0) + 1;
    }
    const poolTotalN = state.pool.length;
    body.append(h("h3", {}, buildCopy("Roles", "Rollen")),
      h("p", { class: "note", id: "roles-coverage-note" }, `${buildCopy("Role coverage: ", "Rollen-Abdeckung: In deinem Deck tragen ")}${StudioUI.num(ownWithRole, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(ownNonlandTotal, 0)}${buildCopy(" nonland cards in your deck have at least one role · Cohort “", " Nicht-Land-Karten mindestens eine Rolle · Vergleichsgruppe „")}${cohortName(state.cohort)}${buildCopy("”: ", "“: ")}${refMed}${buildCopy(" · Total card pool: ", " · Kartenpool gesamt: ")}${StudioUI.num(poolWithRole, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(poolTotalN, 0)}${buildCopy(" cards (", " Karten (")}${poolPct} %).`),
      h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Role", "Rolle")), h("th", { class: "num" }, buildCopy("Your deck", "Dein Deck")), h("th", { class: "num" }, cohortName(state.cohort)), h("th", { class: "num" }, buildCopy("Tagged in the pool (n/N)", "Im Pool belegt (n/N)")))),
        h("tbody", {}, state.roles.map((role) => h("tr", {}, h("td", {}, roleName(role)), h("td", { class: "num" }, StudioUI.num(state.deckRoles[role] || 0, 0)), h("td", { class: "num" }, span(spans[role])), h("td", { class: "num" }, `${StudioUI.num(poolRoleCounts[role] || 0, 0)}/${StudioUI.num(poolTotalN, 0)}`)))))),
      h("p", { class: "note" }, buildCopy("Roles are public Scryfall community tags (Tagger). A card can have multiple roles, and not every card has a tag. Comparison: median and middle half of the selected cohort.", "Rollen sind öffentliche Marken der Scryfall-Gemeinschaft (Tagger). Eine Karte kann mehrere Rollen haben, und nicht jede Karte ist markiert. Vergleich: Median und mittlere Hälfte der gewählten Vergleichsgruppe.")));
  }
  body.append(h("h3", {}, buildCopy("Colors", "Farben")), colors, h("p", { class: "note" }, buildCopy("Counted from card data: symbols in mana costs and cards that can produce mana of this color. This is a count, not a rating.", "Gezählt aus den Kartendaten: Symbole in den Manakosten und Karten, die Mana dieser Farbe erzeugen können. Das ist eine Zählung, keine Bewertung.")));
  const dp = shape.draw_probabilities;
  if (dp && dp.opening_7) {
    const pct = (v) => (v === null || v === undefined ? buildCopy("unknown", "unbekannt") : StudioUI.pct(v, 1));
    const probTable = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Draw window", "Ziehfenster")), h("th", { class: "num" }, buildCopy("Cards (n)", "Karten (n)")), h("th", { class: "num" }, buildCopy("≥ 2 lands", "≥ 2 Länder")), h("th", { class: "num" }, buildCopy("3–4 lands", "3–4 Länder")), h("th", { class: "num" }, buildCopy("≥ 3 lands", "≥ 3 Länder")), h("th", { class: "num" }, buildCopy("≥ 4 lands", "≥ 4 Länder")))),
      h("tbody", {},
        h("tr", {}, h("td", {}, buildCopy("Opening hand", "Starthand")), h("td", { class: "num" }, StudioUI.num(dp.opening_7.draws, 0)), h("td", { class: "num" }, pct(dp.opening_7.at_least_2_lands)), h("td", { class: "num" }, pct(dp.opening_7.between_3_and_4_lands)), h("td", { class: "num" }, pct(dp.opening_7.at_least_3_lands)), h("td", { class: "num" }, pct(dp.opening_7.at_least_4_lands))),
        h("tr", {}, h("td", {}, buildCopy("By turn 3", "Bis Zug 3")), h("td", { class: "num" }, StudioUI.num(dp.turn_3_draw_10?.draws, 0)), h("td", { class: "num" }, "–"), h("td", { class: "num" }, "–"), h("td", { class: "num" }, pct(dp.turn_3_draw_10?.at_least_3_lands)), h("td", { class: "num" }, pct(dp.turn_3_draw_10?.at_least_4_lands))),
        h("tr", {}, h("td", {}, buildCopy("By turn 4", "Bis Zug 4")), h("td", { class: "num" }, StudioUI.num(dp.turn_4_draw_11?.draws, 0)), h("td", { class: "num" }, "–"), h("td", { class: "num" }, "–"), h("td", { class: "num" }, pct(dp.turn_4_draw_11?.at_least_3_lands)), h("td", { class: "num" }, pct(dp.turn_4_draw_11?.at_least_4_lands))))));
    body.append(h("h3", {}, `${buildCopy("Land draw probabilities (", "Land-Ziehwahrscheinlichkeiten (")}${StudioUI.num(dp.lands, 0)}${buildCopy(" lands in ", " Länder in ")}${StudioUI.num(dp.main_cards, 0)}${buildCopy(" main-deck cards)", " Maindeck-Karten)")}`), probTable,
      h("p", { class: "note" }, buildCopy("Exact hypergeometric calculations without a mulligan heuristic. Multiplayer free-for-all: every player draws on turn 1, so 7 + turn cards are seen by turn T. Only the starting player of a two-player game sees one fewer card (6 + turn) at the same land threshold.", "Exakte hypergeometrische Kombinatorik ohne Mulligan-Heuristik. Mehrspieler (Free-for-all): jeder zieht in Zug 1, bis Zug T sind 7 + Zug Karten gesehen. Nur der Startspieler im 2-Spieler-Spiel sieht eine Karte weniger (6 + Zug) bei gleicher Land-Schwelle.")));
  }
  renderCastability(body, deckDeps("numbers"));
  renderLandAdvisor(body);
  renderCombos(body);
}
// Land advisor: an observation of the mana base against the coloured symbols, next to the
// figures of the chosen comparison group. It never says what to add or cut.
function loadLandAdvisor() {
  const key = `${state.deckId || ""}|${state.branch || ""}|${state.changeSeq}|${state.listGen || 0}|${state.cohort}|${state.includeUnowned ? 1 : 0}`;
  if (state.landAdvisor && state.landAdvisor.key === key) return;
  if (state.landAdvisorBusy === key) return;
  state.landAdvisorBusy = key;
  api("/api/land-advisor", "POST", { cards: entries(), owned_only: !state.includeUnowned, include_unowned: Boolean(state.includeUnowned), cohort: state.cohort, min_share: 0.20 }).then((data) => {
    if (state.landAdvisorBusy !== key) return; // a newer request is out
    state.landAdvisorBusy = null;
    state.landAdvisor = { key, seq: state.changeSeq, cohort: state.cohort, data };
    if (state.tab === "numbers") renderDeck();
  }, (error) => {
    if (state.landAdvisorBusy !== key) return;
    state.landAdvisorBusy = null;
    const waitEl = $("land-advisor-wait");
    if (waitEl) waitEl.replaceWith(h("p", { class: "warn", id: "land-advisor-wait" }, buildCopy("Could not load land comparison.", "Ländervergleich konnte nicht geladen werden.")));
    fail(error);
  });
}
function renderLandAdvisor(body) {
  body.append(h("h3", {}, buildCopy("Lands compared with color symbols", "Länder im Vergleich zu den Farbsymbolen")));
  loadLandAdvisor();
  const key = `${state.deckId || ""}|${state.branch || ""}|${state.changeSeq}|${state.listGen || 0}|${state.cohort}|${state.includeUnowned ? 1 : 0}`;
  const found = state.landAdvisor && state.landAdvisor.key === key ? state.landAdvisor : null;
  if (!found) {
    body.append(StudioUI.createBusyView({
      id: "land-advisor-wait",
      title: buildCopy("Comparing lands and color symbols …", "Länder & Farbsymbole werden verglichen …"),
      stages: [
        { afterSec: 0, text: buildCopy("Counting mana sources and color symbols in the deck …", "Manaquellen und Farbsymbole im Deck werden gezählt …") },
        { afterSec: 3, text: buildCopy("Loading cohort comparison figures …", "Vergleichswerte der Gruppe werden geladen …") },
      ],
      lines: 2,
      compact: true,
    }).el);
    return;
  }
  const deck = found.data.deck;
  const group = found.data.groups.find((item) => item.cohort === state.cohort);
  const spanText = (entry, digits = 1) => entry ? `${StudioUI.num(entry.median, digits)} (${StudioUI.num(entry.p25, digits)}–${StudioUI.num(entry.p75, digits)})` : buildCopy("unknown", "unbekannt");
  const percent = (value) => value === null || value === undefined ? buildCopy("no symbols", "keine Symbole") : `${StudioUI.num(100 * value, 0)} %`;
  const shareSpan = (entry) => entry ? `${StudioUI.num(100 * entry.median, 0)} % (${StudioUI.num(100 * entry.p25, 0)}–${StudioUI.num(100 * entry.p75, 0)})` : buildCopy("unknown", "unbekannt");
  const groupName = cohortName(state.cohort);
  const swatch = (entry) => h("td", {}, h("span", { class: "ms ms-" + entry.colour }, entry.colour), entry.in_identity ? "" : h("span", { class: "muted", title: buildCopy("This color is outside the commander’s color identity", "Diese Farbe liegt außerhalb der Farbidentität des Commanders") }, buildCopy(" outside identity", " außerhalb")));
  const own = h("div", { class: "table-wrap" }, h("table", { id: "land-advisor" }, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Color", "Farbe")), h("th", { class: "num", title: buildCopy("Color symbols in the costs of nonland cards", "Farbsymbole in den Kosten der Nicht-Land-Karten") }, buildCopy("Symbols", "Symbole")), h("th", { class: "num", title: buildCopy("Share of all color symbols", "Anteil an allen Farbsymbolen") }, buildCopy("Share", "Anteil")),
    h("th", { class: "num", title: buildCopy("Lands that can produce this color directly", "Länder, die diese Farbe selbst erzeugen können") }, buildCopy("Direct from lands", "Länder direkt")), h("th", { class: "num", title: buildCopy("Fetch lands that can find a land of this color in the deck (calculation assumption, see below)", "Suchländer, die ein Land dieser Farbe im Deck finden können (Rechenannahme, siehe unten)") }, buildCopy("Via fetch lands", "über Suchland")), h("th", { class: "num", title: buildCopy("Nonland sources", "Quellen, die keine Länder sind") }, buildCopy("Other", "andere")))),
    h("tbody", {}, deck.colours.map((entry) => h("tr", {}, swatch(entry), h("td", { class: "num" }, StudioUI.num(entry.pips, 0)), h("td", { class: "num" }, percent(entry.pip_share)),
      h("td", { class: "num" }, StudioUI.num(entry.land_sources, 0)), h("td", { class: "num" }, entry.search_sources === undefined ? buildCopy("unknown", "unbekannt") : `+${StudioUI.num(entry.search_sources, 0)}`), h("td", { class: "num" }, StudioUI.num(entry.other_sources, 0) + (entry.modal_sources ? ` (+${StudioUI.num(entry.modal_sources, 0)}${buildCopy(" with a land face)", " mit Landseite)")}` : "")))))));
  const compare = group ? h("div", { class: "table-wrap" }, h("table", { id: "land-advisor-group" }, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Color", "Farbe")), h("th", { class: "num" }, buildCopy("Symbols", "Symbole")), h("th", { class: "num" }, buildCopy("Share", "Anteil")), h("th", { class: "num" }, buildCopy("Lands", "Länder")))),
    h("tbody", {}, deck.colours.map((entry) => {
      const figures = group.colours[entry.colour];
      return h("tr", {}, swatch(entry), h("td", { class: "num" }, figures ? spanText(figures.pips) : "0"),
        h("td", { class: "num" }, figures ? shareSpan(figures.pip_share) : (Object.keys(group.colours).length ? "0 %" : buildCopy("unknown", "unbekannt"))),
        h("td", { class: "num" }, figures ? spanText(figures.land_sources) : "0"));
    })))) : null;
  const landLine = group && group.lands ? `${StudioUI.num(deck.lands, 0)}${buildCopy(" lands in the deck. Comparison “", " Länder im Deck. Vergleich „")}${groupName}${buildCopy("”: median ", "“: Median ")}${spanText(group.lands)}${buildCopy(" (middle half in parentheses), counted in ", " (in Klammern die mittlere Hälfte), gezählt in ")}${StudioUI.num(group.decks_counted, 0)}${buildCopy(" decks.", " Decks.")}` : `${StudioUI.num(deck.lands, 0)}${buildCopy(" lands in the deck. No comparison figures are available for “", " Länder im Deck. Für „")}${groupName}${buildCopy("”.", "“ liegen keine Vergleichszahlen vor.")}`;
  body.append(h("p", { id: "land-advisor-lands" }, landLine));
  if (group && group.small) body.append(h("p", { class: "pill warn", id: "land-advisor-small" }, `${buildCopy("Only ", "Nur ")}${StudioUI.num(group.decks_counted, 0)}${buildCopy(" decks in this cohort (under ", " Decks in dieser Gruppe (unter ")}${StudioUI.num(found.data.small_group, 0)}${buildCopy("): comparison figures are uncertain.", "): die Vergleichszahlen sind unsicher.")}`));
  body.append(own);
  if (compare) body.append(h("p", { class: "note", id: "land-advisor-group-title" }, `${buildCopy("Comparison cohort: ", "Vergleichsgruppe: ")}${groupName}${buildCopy(" (median, middle half in parentheses)", " (Median, mittlere Hälfte in Klammern)")}`), compare);
  const commanderPips = Object.entries(deck.commander_pips || {});
  body.append(h("p", { id: "land-advisor-commander" }, commanderPips.length ? `${buildCopy("Color symbols in the commander’s mana cost: ", "Farbsymbole der Kosten des Commanders: ")}${commanderPips.map(([colour, count]) => `${colour} ${StudioUI.num(count, 0)}`).join(", ")}${buildCopy(" (excluded from the deck figures).", " (nicht in den Zahlen des Decks).")}` : buildCopy("The commander has no color symbols in its mana cost (excluded from the deck figures).", "Der Commander hat keine Farbsymbole in seinen Kosten (nicht in den Zahlen des Decks).")));
  if (deck.lands_no_mana) body.append(h("p", { class: "note", id: "land-advisor-nomana" }, `${buildCopy("Lands that do not produce mana themselves: ", "Länder, die selbst kein Mana erzeugen: ")}${StudioUI.num(deck.lands_no_mana, 0)}${buildCopy(" (according to card data, e.g. fetch lands). These do not count as direct land sources for any color.", " (laut Kartendaten, zum Beispiel Fetchländer). Sie stehen bei keiner Farbe unter „Länder direkt“.")}`));
  if (deck.lands_search) body.append(h("p", { class: "note", id: "land-advisor-search" }, `Fetch lands: ${StudioUI.num(deck.lands_search, 0)} (identified from rules text), counted once per reachable color under “Via fetch lands.” ${buildServerText(deck.search_assumption)} The cohort comparison counts only direct sources.`));
  if (deck.lands_search_unknown) body.append(h("p", { class: "note warn", id: "land-advisor-search-unknown" }, `${buildCopy("Lands with search text whose fetchability cannot be determined: ", "Länder mit Suchtext, dessen Suchbarkeit nicht ableitbar ist: ")}${StudioUI.num(deck.lands_search_unknown, 0)}${buildCopy(" (unknown, not counted as zero or as a source).", " – unbekannt, nicht als 0 und nicht als Quelle gezählt.")}`));
  if (deck.lands_unknown_colours) body.append(h("p", { class: "note", id: "land-advisor-unknown" }, `${buildCopy("Lands without data: ", "Länder ohne Angabe: ")}${StudioUI.num(deck.lands_unknown_colours, 0)}${buildCopy(" (no card data about mana produced). Unknown, not counted as zero.", " (keine Kartendaten zum erzeugten Mana). Unbekannt, nicht als null gezählt.")}`));
  if (deck.unknown_type) body.append(h("p", { class: "note", id: "land-advisor-unknown-type" }, `${buildCopy("Cards without a type line: ", "Karten ohne Typzeile: ")}${StudioUI.num(deck.unknown_type, 0)}${buildCopy(" (unknown type: neither land nor nonland; their cost symbols and produced mana are not counted above). Unknown, not counted as zero.", " (Typ unbekannt: weder Land noch Nichtland; ihre Kostensymbole und ihr erzeugtes Mana sind oben nicht mitgezählt). Unbekannt, nicht als null gezählt.")}`));
  const landCands = found.data.land_candidates || [];
  body.append(h("h4", {}, `${state.includeUnowned ? buildCopy("Nonbasic lands in pool (≥ 20% in “", "Nicht-Standardländer im Pool (≥ 20 % in „") : buildCopy("Available nonbasic lands in your collection (≥ 20% in “", "Freie Nicht-Standardländer in deiner Sammlung (≥ 20 % in „")}${groupName}${buildCopy("”, not in your deck)", "“, nicht im Deck)")}`));
  if (landCands.length) {
    const candTable = h("div", { class: "table-wrap" }, h("table", { id: "land-advisor-candidates" },
      h("thead", {}, h("tr", {}, h("th", {}, "Land"), h("th", {}, buildCopy("Colors produced", "Erzeugte Farben")), h("th", { class: "num" }, buildCopy("Source decks (n/N)", "Quelldecks (n/N)")), h("th", { class: "num" }, buildCopy("Share", "Anteil")), h("th", { class: "num" }, buildCopy("Available", "frei")), h("th", {}, ""))),
      h("tbody", {}, landCands.map((cand) => {
        const poolCard = state.byId.get(cand.card_id);
        const nameEl = h("span", { class: "nm", onclick: () => { if (poolCard) openCard(poolCard); } }, cand.name);
        if (poolCard) hoverPreview(nameEl, poolCard);
        const colCell = cand.colours === null ? h("span", { class: "muted" }, buildCopy("unknown", "unbekannt"))
          : cand.colours.length ? cand.colours.map((c) => h("span", { class: "ms ms-" + c }, c))
          : h("span", { class: "muted" }, buildCopy("colorless / none", "farblos / keine"));
        return h("tr", { class: cand.small_group ? "low" : "" },
          h("td", {}, nameEl),
          h("td", {}, colCell),
          h("td", { class: "num" }, cand.decks === null ? buildCopy("unknown", "unbekannt") : `${StudioUI.num(cand.decks, 0)}/${StudioUI.num(cand.of, 0)}`),
          h("td", { class: "num" }, cand.share === null ? buildCopy("unknown", "unbekannt") : `${StudioUI.num(100 * cand.share, 0)} %`),
          h("td", { class: "num" }, StudioUI.num(cand.available, 0)),
          h("td", {}, poolCard ? h("button", { class: "small", type: "button", onclick: () => add(poolCard) }, "+") : null));
      }))));
    body.append(candTable);
  } else {
    body.append(h("p", { class: "muted", id: "land-advisor-candidates-empty" }, buildCopy("No other available nonbasic lands reach 20% in this cohort.", "Keine weiteren freien Nicht-Standardländer ab 20 % in dieser Vergleichsgruppe.")));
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
  body.append(h("p", { class: "note" }, buildCopy("Observation, not a recommendation. Symbols are counted in nonland mana costs. Hybrid counts for both colors, generic and X are excluded, and both halves of a split card count. The commander’s cost is excluded. Each land counts for each color it produces. Nonland sources (mana rocks, creatures) are shown separately. Comparison: median and middle half of the selected cohort’s source decks.", "Beobachtung, keine Vorschrift. Farbsymbole stehen in den Manakosten der Nicht-Land-Karten; ein Hybrid-Symbol zählt für beide Farben, Generisches und X zählen nicht, eine geteilte Karte zählt beide Hälften. Die Kosten des Commanders zählen nicht mit. Ein Land zählt für jede Farbe, die es erzeugt. Quellen, die keine Länder sind (Manasteine, Kreaturen), stehen getrennt. Vergleich: Median und mittlere Hälfte der Quelldecks der gewählten Vergleichsgruppe.")));
}
// Listed combos of the commander against the deck: complete, or one card short. A count
// over the source's list, never a rating; without a stored list the section says so.
function comboLine(combo) {
  return combo.cards.map((name) => name === combo.missing ? `[missing: ${name}]` : name).join(" + ");
}
function renderCombos(body) {
  const combos = state.combos;
  body.append(h("h3", {}, buildCopy("Combos in deck", "Kombos im Deck")));
  if (combos && !(combos.commanders || []).length) {
    body.append(h("p", { class: "muted", id: "combos-empty" }, buildCopy("Choose a commander. The combo list belongs to a specific commander.", "Kein Commander gewählt. Die Kombo-Liste gehört zu einem Commander.")));
    return;
  }
  const poolShells = (combos && combos.pool_shells) || [];
  const tplSlots = (combos && combos.template_slots) || [];
  if (!combos || (!combos.listed && !poolShells.length && !tplSlots.length)) {
    body.append(h("p", { class: "muted", id: "combos-empty" }, buildCopy("No combo list is stored for this commander. This does not mean the deck has no combos.", "Für diesen Commander ist keine Kombo-Liste gespeichert. Das heißt nicht, dass das Deck keine Kombos hat.")));
    return;
  }
  const names = poolNames();
  const row = (combo) => {
    const known = combo.missing ? names.has(combo.missing.toLowerCase()) : null;
    const card = known ? state.pool.find((item) => item.name.toLowerCase() === combo.missing.toLowerCase()) : null;
    const where = combo.missing === undefined ? null
      : !known ? buildCopy("not in your collection", "nicht in deiner Sammlung")
      : card && card.available > 0 ? buildCopy("in pool, available", "im Pool, frei") : buildCopy("in pool, no available copy", "im Pool, keine freie Kopie");
    return h("tr", {},
      h("td", {}, comboLine(combo), where === null ? null : h("div", { class: "muted" }, `${buildCopy("Missing card: ", "Fehlende Karte: ")}${where}`)),
      h("td", { class: "num" }, StudioUI.num(combo.num_decks, 0)),
      h("td", {}, card && card.available > 0 && !qty(card.card_id) ? h("button", { class: "small", type: "button", title: `${card.name}${buildCopy(": add to deck", " ins Deck nehmen")}`, onclick: () => add(card) }, "+") : null));
  };
  const compCands = (combos && combos.completion_candidates) || [];
  if (compCands.length) {
    body.append(
      h("h4", {}, `${buildCopy("Combo completion (", "Kombo-Vervollständiger (")}${StudioUI.num(compCands.length, 0)}${buildCopy(" free pool cards fill one-card gaps)", " freie Pool-Karten ergänzen 1-Karten-Lücken)")}`),
      h("div", { class: "table-wrap" }, h("table", { id: "combos-completion-assistant" },
        h("thead", {}, h("tr", {},
          h("th", {}, buildCopy("Available pool card", "Freie Pool-Karte")),
          h("th", { class: "num" }, buildCopy("Combos completed", "Ergänzte Kombos")),
          h("th", { class: "num" }, buildCopy("Shells completed", "Ergänzte Shells")),
          h("th", { class: "num" }, buildCopy("Max. Spellbook decks", "Max. Spellbook-Decks")),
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
    body.append(h("h4", {}, `${buildCopy("Spellbook pool shells (", "Spellbook Pool-Shells (")}${StudioUI.num(poolShells.length, 0)}${buildCopy(" complete in the legal pool)", " vollständig im legalen Pool)")}`),
      h("div", { class: "table-wrap" }, h("table", { id: "combos-pool-shells" },
        h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Shell / cards", "Shell / Karten")), h("th", {}, buildCopy("Deck status", "Status im Deck")), h("th", {}, buildCopy("Result", "Ergebnis")))),
        h("tbody", {}, poolShells.map((sh) => h("tr", {},
          h("td", {}, `#${sh.shell_id}: ${(sh.uses || []).join(" + ")}`),
          h("td", {}, sh.complete_in_deck ? h("span", { class: "pill good" }, buildCopy("complete", "vollständig"))
            : (sh.missing_from_deck || []).map((name) => {
              const info = (sh.available_missing || {})[name];
              const card = info && info.card_id ? state.byId.get(info.card_id) : null;
              return h("span", { class: "inline-item mr-2" }, `${buildCopy("missing: ", "fehlt: ")}${name}`, card && info.available > 0 && !qty(card.card_id) ? h("button", { type: "button", class: "small ml-1", onclick: () => add(card) }, "+") : null);
            })),
          h("td", {}, (sh.produces || []).slice(0, 3).join("; ") || "–")))))));
  }
  if (tplSlots.length) {
    const shownTpl = tplSlots.slice(0, 30);
    const formatN = (obj) => obj && obj.hits !== null && obj.hits !== undefined ? `${StudioUI.num(obj.hits, 0)}/${StudioUI.num(obj.total, 0)}` : `${buildCopy("unknown (N=", "unbekannt (N=")}${obj && obj.total !== undefined ? StudioUI.num(obj.total, 0) : "?"})`;
    const tplRows = [];
    for (const sh of shownTpl) {
      for (const slot of sh.slots || []) {
        const concrete = (sh.uses || []).map((u) => (sh.in_deck || []).includes(u) ? u : `[missing: ${u}]`).join(" + ");
        const statusEl = slot.status === "UNKNOWN"
          ? h("span", { class: "pill warn", title: slot.reason || buildCopy("Query cannot be evaluated offline", "Query offline nicht auswertbar") }, buildCopy("Fulfillment unknown", "Erfüllung unbekannt"))
          : slot.fulfilled_in_deck ? h("span", { class: "pill good", title: slot.partially_checked ? buildCopy("Commander or zone condition not checked", "Commander-/Zonen-Bedingung nicht geprüft") : "" }, slot.partially_checked ? buildCopy("Met in deck (only the text query was checked)", "im Deck erfüllt (nur Kartentext-Abfrage geprüft)") : buildCopy("Met in deck", "im Deck erfüllt"))
          : h("span", { class: "pill" }, `${buildCopy("In deck < ", "im Deck < ")}${StudioUI.num(slot.quantity, 0)}`);
        const matchesEl = slot.status === "OK" && slot.matches_in_pool && slot.matches_in_pool.length
          ? h("details", {}, h("summary", {}, `${StudioUI.num(slot.matches_in_pool_total, 0)}${buildCopy(" pool matches", " Treffer im Pool")}`),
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
    body.append(h("h4", {}, `${buildCopy("Combo template slots (#1417 · ", "Kombo-Template-Slots (#1417 · ")}${StudioUI.num(tplSlots.length, 0)}${buildCopy(" shells in the pool)", " Shells im Pool)")}`),
      h("div", { class: "table-wrap" }, h("table", { id: "combos-template-slots" },
        h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Shell and template slot", "Shell & Template-Slot")), h("th", {}, buildCopy("Status and matches", "Status & Treffer")), h("th", { class: "num" }, "Deck (n/N)"), h("th", { class: "num" }, "Pool (n/N)"), h("th", { class: "num" }, buildCopy("Collection (n/N)", "Sammlung (n/N)")))),
        h("tbody", {}, tplRows))),
      h("p", { class: "note" }, buildCopy("Template queries are evaluated offline against stored card data. Missing or unsupported query operators are shown as “Fulfillment unknown,” never as zero.", "Offline-Auswertung der Template-Queries gegen gespeicherte Kartendaten. Fehlende oder nicht unterstützte Query-Operatoren werden ausdrücklich als „Erfüllung unbekannt“ ausgewiesen (nie als 0).")));
  }
}
// Display-only translations of the BUILD API's legacy copy. Keep the structured
// statuses, diagnostics, deck names, card names, and stored user text unchanged.
const BUILD_SERVER_COPY = {
  "Stand gespeichert; ein neuerer oder nicht beobachteter Entwurf wurde behalten und nicht verworfen. Lade den aktuellen Stand, um ihn zu sehen.": "Revision saved; a newer or unobserved draft was kept, not discarded. Load the latest revision to see it.",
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

const ENGINE_STATUS = { PASS: ["good", buildCopy("passed", "bestanden")], FAIL: ["bad", buildCopy("failed", "nicht bestanden")], UNKNOWN: ["warn", buildCopy("not checked", "nicht geprüft")] };
async function runEngineCheck() {
  const seq = state.changeSeq, gen = state.listGen;
  const busy = state.engineCheck = { busy: true };
  renderDeck();
  try {
    const result = await api("/api/engine-check", "POST", { cards: entries(), owned_only: !state.includeUnowned, include_unowned: Boolean(state.includeUnowned) });
    if (state.engineCheck !== busy) return; // another variant was loaded meanwhile
    state.engineCheck = { result, seq, gen };
  } catch (error) { if (state.engineCheck !== busy) return; state.engineCheck = null; fail(error); }
  renderDeck();
}
function renderEngineCheck(body) {
  const check = state.engineCheck;
  const box = h("section", { id: "engine-check" }, h("h3", {}, buildCopy("Engine check", "Prüfung durch die Engine")));
  body.append(box);
  box.append(h("button", { type: "button", id: "engine-check-run", disabled: !!(check && check.busy), onclick: runEngineCheck }, check && check.busy ? buildCopy("Checking …", "Wird geprüft ...") : buildCopy("Check against engine card list", "Gegen die Engine-Kartenliste prüfen")));
  if (!check || check.busy) {
    box.append(h("p", { class: "note" }, buildCopy("Checks the same deck requirements as the game launcher, compares the deck with the stored engine card list, and checks for Java and the bridge file. It does not query the live engine or start a game. The engine imports the deck only when a game starts.", "Prüft vor einer Partie, was der Spielstarter prüft, und gleicht das Deck mit der gespeicherten Kartenliste der Engine ab (keine Live-Abfrage der Engine; Java und Bridge-Datei werden auf Vorhandensein geprüft). Den Deck-Import selbst macht die Engine erst beim Spielstart. Es wird keine Partie gestartet.")));
    return;
  }
  const result = check.result;
  const [tone, word] = ENGINE_STATUS[result.status] || ["warn", buildCopy("not checked", "nicht geprüft")];
  box.append(h("p", { class: "pill " + tone, id: "engine-check-status" }, result.status === "UNKNOWN" ? buildServerText(result.headline) : `${word}: ${buildServerText(result.headline)}`));
  if (check.seq !== state.changeSeq || check.gen !== state.listGen) box.append(h("p", { class: "note", id: "engine-check-stale" }, buildCopy("The deck changed after this check. Run it again.", "Das Deck wurde seit dieser Prüfung geändert. Bitte noch einmal prüfen.")));
  if (!result.engine_ready) box.append(h("p", { class: "note" }, `The engine is not set up on this computer. A deck without reported issues has not been verified. ${buildServerText(result.engine_reason)}`));
  const construction = result.construction;
  if (result.precondition_failures.length) box.append(h("div", { class: "issue error", id: "engine-check-preconditions" }, h("b", {}, "Prerequisite not met"), h("div", {}, result.precondition_failures.map(buildServerText).join(" ")), h("div", {}, "The game launcher cannot check this deck until this is resolved.")));
  if (construction.status === "FAIL") box.append(h("div", { class: "issue error" }, h("b", {}, "Deck construction"), h("div", {}, buildServerText(construction.text))));
  else if (construction.status === "NOT_CHECKED") { if (!result.precondition_failures.length) box.append(h("div", { class: "issue warning" }, h("b", {}, "Deck construction not checked"), h("div", {}, buildServerText(construction.text)))); }
  else box.append(h("p", {}, "Deck construction (checksum, singleton, color identity): no issues found."));
  if (!result.cards_consulted) box.append(h("div", { class: "issue warning" }, h("b", {}, buildCopy("Engine card list unavailable", "Kartenliste der Engine nicht lesbar")), h("div", {}, buildCopy("It is unknown which cards the engine cannot load.", "Welche Karten die Engine nicht laden kann, ist unbekannt."))));
  if (result.unsupported_by_engine.length) box.append(h("div", { class: "issue error" }, h("b", {}, buildCopy("The engine cannot load these cards", "Die Engine kann diese Karten nicht laden")), h("div", {}, result.unsupported_by_engine.join(", "))));
  if (result.unknown_to_pilots.length) box.append(h("div", { class: "issue error" }, h("b", {}, buildCopy("The AI pilot’s card knowledge is missing these cards", "Dem Kartenwissen der Spieler-KI fehlen diese Karten")), h("div", {}, result.unknown_to_pilots.join(", "))));
  box.append(h("p", { class: "note" }, buildServerText(result.meaning)));
}
function renderCheck(body) {
  body.append(h("h3", {}, buildCopy("Data check (stored facts)", "Datenprüfung (gespeicherte Fakten)")));
  if (!state.issues.length) { body.append(h("p", {}, buildCopy("No issues found in the data check.", "Die Datenprüfung findet nichts."))); }
  for (const issue of state.issues) {
    body.append(h("div", { class: "issue " + issue.severity }, h("b", {}, ISSUE_NAMES[issue.code] || issue.code), h("div", {}, buildIssueText(issue))));
  }
  body.append(h("p", { class: "note" }, buildCopy("This check uses stored card data: 100 cards, commander, color identity, singleton rule, legality, ownership, and available copies. Only the rules engine’s check is authoritative for play.", "Diese Prüfung liest gespeicherte Kartendaten: 100 Karten, Commander, Farbidentität, Einzelkarten-Regel, Legalität, Besitz und freie Kopien. Verbindlich für das Spiel ist erst die Prüfung durch die Regel-Engine.")));
  renderEngineCheck(body);
  // deckCards() intentionally omits unresolved IDs for card displays,
  // but readiness must account for every distinct ID in the draft.
  const currentCards = [...new Set([...state.commanderIds, ...state.list.keys()])].map((id) =>
    state.byId.get(id) || { name: buildCopy("Unresolved card", "Nicht zugeordnete Karte") });
  // Unknown/missing status is not simulator-ready: only an explicit OK
  // counts, unknown is never silently ready (and never zero).
  const notReady = currentCards.filter((card) => card.sim_status !== "OK");
  body.append(h("h3", {}, buildCopy("Simulation readiness", "Simulator-Bereitschaft")));
  if (currentCards.length && !notReady.length) {
    body.append(h("p", {}, `${buildCopy("All ", "Alle ")}${StudioUI.num(currentCards.length, 0)}${buildCopy(" unique cards in the current deck have XMage card facts and pilot knowledge (OK).", " eindeutigen Karten im aktuellen Deck haben XMage-Card-Facts und Pilot-Wissen (OK).")}`));
  } else if (!currentCards.length) {
    body.append(h("p", {}, buildCopy("No cards in the current deck yet: simulation readiness is unknown.", "Noch keine Karten im aktuellen Deck: Simulator-Bereitschaft unbekannt.")));
  } else {
    body.append(h("p", {}, `${StudioUI.num(notReady.length, 0)}${buildCopy(" cards in the current deck are not fully covered by the simulator prefilter:", " Karte(n) im aktuellen Deck sind im Simulator-Vorfilter noch nicht vollständig hinterlegt:")}`),
      h("div", {}, notReady.map((card) => h("div", { class: "issue warning" },
        h("b", { title: card.sim_status || "UNKNOWN" }, StudioUI.simStatusLabel(card.sim_status || "UNKNOWN")),
        h("div", {}, `${card.name}: ${StudioUI.simStatusLabel(card.sim_status || "UNKNOWN")}.`)))));
  }
}
function span(entry) { return entry ? `${StudioUI.numFlex(entry.median)} (${StudioUI.numFlex(entry.p25)}${buildCopy(" to ", " bis ")}${StudioUI.numFlex(entry.p75)})` : buildCopy("unknown", "unbekannt"); }
function renderCompare(body) {
  body.append(deckFilterControl());
  const shape = state.shape || {};
  const visibleShapes = state.shapes.filter((row) => !isRedundantCohort(row.cohort));
  const table = h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Cohort", "Gruppe")), h("th", { class: "num" }, "Decks"), h("th", { class: "num" }, buildCopy("Lands", "Länder")), h("th", { class: "num" }, buildCopy("Creatures", "Kreaturen")), h("th", { class: "num" }, buildCopy("Avg. mana value", "Ø Manawert")))),
    h("tbody", {}, h("tr", {}, h("td", {}, h("b", {}, buildCopy("Your deck", "Dein Deck"))), h("td", {}), h("td", { class: "num" }, shape.lands == null ? "" : StudioUI.num(shape.lands, 0)), h("td", { class: "num" }, shape.creatures == null ? "" : StudioUI.num(shape.creatures, 0)), h("td", { class: "num" }, shape.mana_value == null ? "" : StudioUI.num(shape.mana_value, 2))),
      visibleShapes.map((row) => h("tr", { class: row.decks < state.small ? "low" : "" }, h("td", {}, cohortName(row.cohort)), h("td", { class: "num" }, row.decks_counted === row.decks ? StudioUI.num(row.decks, 0) : `${StudioUI.num(row.decks_counted, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(row.decks, 0)}`),
        h("td", { class: "num" }, span(row.lands)), h("td", { class: "num" }, span(row.creatures)), h("td", { class: "num" }, span(row.mana_value)))))));
  body.append(h("h3", {}, buildCopy("Deck composition compared", "Aufbau im Vergleich")), table, h("p", { class: "note" }, buildCopy("Median and middle half of the source decks. Yellow: fewer than 30 decks, high uncertainty. Lands are counted by front face.", "Median und mittlere Hälfte der Quelldecks. Gelb: Gruppe mit weniger als 30 Decks, sehr unsicher. Länder nach Vorderseite gezählt.")));
  const auditSlot = h("div", { id: "corpus-audit-slot" });
  body.append(auditSlot);
  if (typeof mountCorpusAudit === "function") mountCorpusAudit(auditSlot, { h, api, cohortName, commander: StudioCommander.current });
  const scope = activeScope();
  const counted = !scope && !state.subset && state.countedUniverse && !(state.cohorts[state.cohort] || 0);
  const name = (scope ? scope.label : counted ? countedName() : cohortName(state.cohort)) + (state.subset ? `, ${state.subset.info.label}` : "");
  if (!sourceDecks()) { body.append(emptyDecks(buildCopy("Often and rarely played", "Oft gespielt und selten gespielt"))); return; }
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
    if (current && current.parent_revision_id) options.push({ rev: current.parent_revision_id, label: `${buildCopy("Previous revision of variant ", "Vorheriger Stand der Variante ")}${state.branch}` });
  } catch (error) { /* without history only the variants are offered */ }
  try {
    const baseResp = await api(`/api/diff-baselines?${StudioCommander.query}`);
    for (const item of baseResp.baselines || []) {
      options.push({ rev: item.revision_id, label: buildCopy(StudioUI.englishError?.(item.label) || item.label, item.label) });
    }
  } catch (error) { /* optional repo baselines */ }
  const main = branches.find((item) => item.branch === "main");
  if (state.branch !== "main" && main) options.push({ rev: main.revision_id, label: buildCopy("Latest revision of the main variant", "Neuester Stand der Variante main") });
  for (const item of branches) if (item.revision_id !== state.baseRevision || state.dirty) options.push({ rev: item.revision_id, label: `${buildCopy("Variant ", "Variante ")}${item.branch}${buildCopy(" (current saved revision)", " (aktuell gespeichert)")}` });
  if (historyRows) {
    for (const row of historyRows) {
      const note = row.note ? (StudioUI.displayDeckNote?.(row.note) || row.note) : "";
      options.push({ rev: row.revision_id, label: `${buildCopy("Saved revision ", "Gespeicherter Stand ")}${row.created_at ? row.created_at.slice(0, 16).replace("T", " ") : ""}${note ? " – " + note : ""}` });
    }
  }
  for (const other of state.decks) {
    if (other.deck_id === state.deckId) continue;
    for (const item of other.branches || []) options.push({ rev: item.revision_id, label: `${buildCopy("Other deck: ", "Anderes Deck: ")}${other.name || other.deck_id} (${item.branch})` });
  }
  const seen = new Set();
  return options.filter((item) => !seen.has(item.rev) && seen.add(item.rev) && (item.rev !== state.baseRevision || state.dirty));
}
async function renderDiff(body) {
  const token = state.renderToken;
  const options = await diffCandidates();
  if (token !== state.renderToken) return;
  if (!options.length) {
    body.append(h("div", { class: "empty", id: "no-diff" }, h("b", {}, buildCopy("Nothing to compare", "Es gibt nichts zu vergleichen")),
      buildCopy("This variant has no earlier revision and no other variants exist. Save a revision or choose “New variant” to create a second one.", "Diese Variante hat noch keinen früheren Stand, und es gibt keine andere Variante. Speichere einen Stand oder lege mit „Neue Variante“ eine zweite an.")));
    return;
  }
  if (!options.some((item) => item.rev === state.diffBaseRev)) state.diffBaseRev = options[0].rev;
  const select = h("select", {
    id: "diff-base",
    onchange: async (event) => {
      state.diffBaseRev = event.target.value;
      renderDeck();
    },
  }, ...options.map((item) => h("option", { value: item.rev, selected: item.rev === state.diffBaseRev }, `${item.label} (${item.rev.slice(0, 20)})`)));
  const testVariantDisabled = state.dirty || !state.baseRevision || !state.diffBaseRev || state.diffBaseRev === state.baseRevision;
  const testVariantBtn = h("button", {
    type: "button",
    class: "small needs-engine",
    disabled: testVariantDisabled,
    title: state.dirty
      ? buildCopy("Save the draft as a revision first", "Entwurf erst als Stand speichern")
      : (state.diffBaseRev === state.baseRevision ? buildCopy("Base and variant must be different revisions", "Basis und Variante müssen zwei verschiedene Stände sein") : buildCopy("Use this comparison to prefill the paired comparison dialog", "Diesen Vergleich im gepaarten Vergleichsdialog vorfüllen")),
    onclick: () => openPairedWithPreset(state.diffBaseRev, state.baseRevision),
  }, buildCopy("Test as variant", "Als Variante testen"));
  body.append(h("div", { class: "actions" }, h("label", {}, buildCopy("Baseline: ", "Vergleichsbasis: "), select), testVariantBtn));
  const box = h("div", {}, h("p", { class: "muted" }, buildCopy("Calculating differences …", "Berechnet Differenz...")));
  body.append(box);
  try {
    const diff = await api("/api/diff", "POST", { base_revision_id: state.diffBaseRev, cards: entries(), cohort: state.cohort });
    box.replaceChildren();
    box.append(h("p", {}, `Added: +${StudioUI.num(diff.added_slots, 0)} Slots (${StudioUI.num(diff.added.length, 0)} cards) · Removed: −${StudioUI.num(diff.removed_slots, 0)} Slots (${StudioUI.num(diff.removed.length, 0)} cards)`));
    const bs = diff.base_shape || {}, ts = diff.target_shape || {};
    const shapeTable = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Metric"), h("th", { class: "num" }, "Baseline"), h("th", { class: "num" }, "Current"), h("th", { class: "num" }, "Delta"))),
      h("tbody", {},
        [["Lands", bs.lands, ts.lands], ["Creatures", bs.creatures, ts.creatures], ["Nonlands", bs.nonland, ts.nonland]].map(([label, bVal, tVal]) =>
          h("tr", {}, h("td", {}, label), h("td", { class: "num" }, bVal == null ? "–" : StudioUI.num(bVal, 0)), h("td", { class: "num" }, tVal == null ? "–" : StudioUI.num(tVal, 0)), h("td", { class: "num" }, bVal == null || tVal == null ? "–" : (tVal - bVal > 0 ? "+" : "") + StudioUI.num(tVal - bVal, 0)))),
        h("tr", {}, h("td", {}, "Avg. mana value"), h("td", { class: "num" }, bs.mana_value == null ? "–" : StudioUI.num(bs.mana_value, 2)), h("td", { class: "num" }, ts.mana_value == null ? "–" : StudioUI.num(ts.mana_value, 2)),
          h("td", { class: "num" }, bs.mana_value != null && ts.mana_value != null ? ((ts.mana_value - bs.mana_value >= 0 ? "+" : "") + StudioUI.num(ts.mana_value - bs.mana_value, 2)) : "–")))));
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
           ["By turn 4: ≥ 4 lands (11, multiplayer free-for-all)", bdp.turn_4_draw_11?.at_least_4_lands, tdp.turn_4_draw_11?.at_least_4_lands]].map(([label, bV, tV]) =>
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
    box.append(deckSeriesDiffEvidence(h, seriesData, state.diffBaseRev, state.dirty ? null : state.baseRevision));
  } catch (error) {
    box.replaceChildren(h("p", { class: "muted" }, "Could not read differences: " + StudioUI.englishError(error)));
  }
}
// BEGIN batch-interim (#1828): pure text and rate helpers, no DOM; the tests slice this block.
// The interim of a running or stopped series is descriptive: the figures come from the server
// (games finished so far, Wilson interval of the shared aggregation); nothing here is a decision.
// German unless the page's locale says English; every page that loads this file has one.
function batchCopy(english, german) {
  return typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english;
}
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
  return b && b.status === "cancelled" ? batchCopy("Partial result of the series (cancelled)", "Teilergebnis der Serie (abgebrochen)") : batchCopy("Result of the series", "Ergebnis der Serie");
}
function batchDurationText(seconds) {
  if (!batchKnown(seconds)) return batchCopy("unknown", "unbekannt");
  const minutes = Math.round(Number(seconds) / 60);
  if (minutes < 1) return batchCopy("less than 1 minute", "weniger als 1 Minute");
  if (minutes < 60) return batchCopy(`about ${StudioUI.num(minutes, 0)} min`, `etwa ${StudioUI.num(minutes, 0)} Min.`);
  return batchCopy(`about ${StudioUI.num(Math.floor(minutes / 60), 0)} h ${StudioUI.num(minutes % 60, 0)} min`, `etwa ${StudioUI.num(Math.floor(minutes / 60), 0)} Std. ${StudioUI.num(minutes % 60, 0)} Min.`);
}
function batchRateText(rate) {
  return batchKnown(rate) ? `${StudioUI.num(100 * Number(rate), 1)} %` : batchCopy("unknown", "unbekannt");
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
  const of = planned === null ? batchCopy("an unknown number of", "unbekannt vielen") : StudioUI.num(planned, 0);
  const ci = part.confidence_interval_95 || {};
  const hasRate = n !== null && n > 0 && batchKnown(part.win_rate) && batchKnown(ci.lower_percent) && batchKnown(ci.upper_percent);
  const title = stopped
    ? batchCopy(`Partial result: ${completed === null ? "unknown" : StudioUI.num(completed, 0)} of ${of} games`, `Teilergebnis: ${completed === null ? "unbekannt" : StudioUI.num(completed, 0)} von ${of} Partien`)
    : batchCopy("Interim state (descriptive, no decision)", "Zwischenstand (beschreibend, kein Entscheid)");
  const headline = hasRate
    ? batchCopy(`Win rate seat 1: ${StudioUI.num(part.win_rate_percent, 1)}% (${StudioUI.numFlex(part.wins_fractional, 2)} / ${StudioUI.num(n, 0)} ${drawn > 0 ? "decided" : "completed"} games of ${of} planned) · 95% Wilson interval [${StudioUI.num(ci.lower_percent, 1)}%, ${StudioUI.num(ci.upper_percent, 1)}%]`, `Siegrate Sitz 1: ${StudioUI.num(part.win_rate_percent, 1)} % (${StudioUI.numFlex(part.wins_fractional, 2)} / ${StudioUI.num(n, 0)} ${drawn > 0 ? "entschiedene" : "abgeschlossene"} Partien von ${of} geplant) · 95 %-Wilson-Intervall [${StudioUI.num(ci.lower_percent, 1)} %, ${StudioUI.num(ci.upper_percent, 1)} %]`)
    : (completed !== null && completed > 0 && !(n > 0)
      ? batchCopy(`Win rate seat 1: unknown (no decided game: ${StudioUI.num(drawn, 0)} draws of ${StudioUI.num(completed, 0)} completed, of ${of} planned), no interval.`, `Siegrate Sitz 1: unbekannt (keine entschiedene Partie: ${StudioUI.num(drawn, 0)} Unentschieden von ${StudioUI.num(completed, 0)} abgeschlossenen, von ${of} geplant), kein Intervall.`)
      : batchCopy(`Win rate seat 1: unknown (no game completed yet: 0 of ${of} planned), no interval.`, `Siegrate Sitz 1: unbekannt (noch keine Partie abgeschlossen: 0 von ${of} geplant), kein Intervall.`));
  const caveat = stopped
    ? batchCopy("This was an unplanned stop: no stop rule was fixed in advance. The interval is wider because of the smaller number of games, describes only these games and is no decision. As a partial state it is not saved as a simulation run and does not count for maturity or the tier list.", "Das war ein ungeplanter Stopp: eine Abbruchregel wurde vorab nicht festgelegt. Das Intervall ist wegen der kleineren Partienzahl breiter, beschreibt nur diese Partien und ist kein Entscheid. Als Teilstand nicht als Simulationslauf gespeichert, zählt nicht für Reife oder Tierliste.")
    : batchCopy("Strictly, the interval holds only at the number of games N fixed in advance; at k < N it is only descriptive. Stopping the series because of this interim state means that no stop rule was fixed in advance (unplanned stop).", "Das Intervall gilt streng nur bei der vorab festgelegten Partienzahl N; bei k < N ist es nur beschreibend. Wer die Serie wegen dieses Zwischenstands anhält, hat keine Stoppregel vorab festgelegt (ungeplanter Stopp).");
  let tempo = null;
  if (!stopped) {
    const pace = batchPaceEta(b);
    tempo = pace.perHour === null
      ? batchCopy("Pace: unknown (too few games played yet or no time recorded) · Time left: unknown", "Tempo: unbekannt (noch zu wenige gespielte Partien oder keine Zeitangabe) · Restzeit: unbekannt")
      : batchCopy(`Pace: ${StudioUI.num(pace.perHour, 1)} games/hour (${StudioUI.num(pace.done, 0)} games played in ${StudioUI.num(pace.seconds, 0)} s of this run) · Time left: ${batchDurationText(pace.etaSeconds)} (estimate)`, `Tempo: ${StudioUI.num(pace.perHour, 1)} Partien/Stunde (${StudioUI.num(pace.done, 0)} gespielte Partien in ${StudioUI.num(pace.seconds, 0)} s dieses Laufs) · Restzeit: ${batchDurationText(pace.etaSeconds)} (Schätzung)`);
  }
  const perProcess = b.execution && batchKnown(b.execution.games_per_jvm) ? Number(b.execution.games_per_jvm) : null;
  const chunk = perProcess === null
    ? batchCopy("Updates: unknown (the number of games per engine process was not reported).", "Aktualisierung: unbekannt (die Partien je Engine-Prozess wurden nicht gemeldet).")
    : perProcess > 1
      ? batchCopy(`One engine process plays up to ${StudioUI.num(perProcess, 0)} games in a row: the interim state changes only at the end of such a chunk, not after every game.`, `Ein Engine-Prozess spielt bis zu ${StudioUI.num(perProcess, 0)} Partien hintereinander: der Zwischenstand ändert sich erst am Ende eines solchen Abschnitts (Chunk), nicht nach jeder Partie.`)
      : batchCopy("One engine process per game: the interim state changes as soon as a game is completed.", "Ein Engine-Prozess je Partie: der Zwischenstand ändert sich, sobald eine Partie abgeschlossen ist.");
  const origin = part.origin || {};
  const unknown = batchCopy("unknown", "unbekannt");
  const originText = batchCopy(`Source: simulation result (SIMULATED_RESULT) of this one series “${origin.pod || unknown}” (${origin.batch_id || unknown}) only, deck ${origin.deck_id || unknown}, revision ${origin.revision_id || unknown}; not added to other series or deck revisions.`, `Herkunft: Simulationsergebnis (SIMULATED_RESULT) nur dieser einen Serie „${origin.pod || unknown}“ (${origin.batch_id || unknown}), Deck ${origin.deck_id || unknown}, Stand ${origin.revision_id || unknown}; nicht mit anderen Serien oder Deck-Ständen zusammengezählt.`);
  const cancelled = Number(part.games_cancelled) || 0;
  const failed = Number(part.games_failed) || 0;
  const rest = cancelled || failed
    ? batchCopy(`Without a result: ${StudioUI.num(cancelled, 0)} cancelled, ${StudioUI.num(failed, 0)} failed (of ${of} planned).`, `Ohne Ergebnis: ${StudioUI.num(cancelled, 0)} abgebrochen, ${StudioUI.num(failed, 0)} fehlgeschlagen (von ${of} geplant).`)
    : null;
  // a draw is neither a win nor a loss and not in the rate base; shown as its own class (#1852)
  const drawsText = drawn > 0 ? batchCopy(`Draws (no winner): ${StudioUI.num(drawn, 0)} / ${StudioUI.num(completed ?? 0, 0)}, not counted as losses and not part of the win rate.`, `Unentschieden (ohne Sieger): ${StudioUI.num(drawn, 0)} / ${StudioUI.num(completed ?? 0, 0)}, nicht als Niederlage gezählt und nicht in der Siegrate.`) : null;
  const placements = part.placements_modeled || null;
  const seats = (Array.isArray(part.by_seat) ? part.by_seat : []).map((seat) => ({
    seat: batchCopy(`Seat ${StudioUI.num(seat.seat, 0)}${seat.label ? ` (${seat.label})` : ""}`, `Sitz ${StudioUI.num(seat.seat, 0)}${seat.label ? ` (${seat.label})` : ""}`),
    count: batchKnown(seat.games) && Number(seat.games) > 0 && batchKnown(seat.wins) ? `${StudioUI.numFlex(seat.wins, 2)}/${StudioUI.num(seat.games, 0)}` : batchCopy("unknown", "unbekannt"),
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
  if (kind === "won") return batchCopy("Win seat 1", "Sieg Sitz 1");
  if (kind === "lost") return batchCopy(`Loss (winner: seat ${g.winner_seats.map((x) => x + 1).join(", ")})`, `Niederlage (Sieger: Sitz ${g.winner_seats.map((x) => x + 1).join(", ")})`);
  if (kind === "draw") return batchCopy("Draw", "Unentschieden");
  if (kind === "cancelled") return batchCopy("Cancelled", "Abgebrochen");
  return kind === "failed" ? batchCopy("Failed", "Fehlgeschlagen") : batchCopy("unknown", "unbekannt");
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
      const key = g.failure_class || batchCopy("Unknown", "Unbekannt");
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
    drawn: batchCopy(`Draws: ${drawn === null ? "unknown" : StudioUI.num(drawn, 0)}`, `Unentschieden: ${drawn === null ? "unbekannt" : StudioUI.num(drawn, 0)}`),
    aborted: c.cancelled ? batchCopy(`cancelled: ${StudioUI.num(c.cancelled, 0)}`, `abgebrochen: ${StudioUI.num(c.cancelled, 0)}`) : null,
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
// The pod matrix figure of a group of runs (#1856): wins over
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
// The row a run belongs to: one per pod, opponent set and table size (#1688). Two tables under one
// pod name are two rows, and a run without a stored opponent set never joins a known one.
function podRowKey(run) {
  return JSON.stringify([String(run.pod || "unbekannt"), run.opponent_set_hash || null, run.table_size ?? null]);
}
// Which of pilot, engine pin and bridge JAR differ between the runs of one row. A run that did not
// store a field differs from one that did: a mixed row is named, never silently one figure.
function runsProvenanceMix(runs) {
  return [["pilot_fingerprint", "Pilot"], ["engine_pin", "Engine-Pin"], ["bridge_jar_sha256", "Bridge-JAR"]]
    .filter(([field]) => new Set(runs.map((run) => run[field] || null)).size > 1)
    .map(([, label]) => (label === "Engine-Pin" ? batchCopy("engine pin", label) : label === "Bridge-JAR" ? batchCopy("bridge JAR", label) : label));
}
// The base next to a rate, only where it differs from the games column: "(5/10 entschiedene,
// 2 Unentschieden)" for a run or pod with stored draws, "(5/12 abgeschlossene)" for a pod whose
// base had to fall back to all finished games although a run stored draws.
function runWinBaseText(run) {
  if (!runDrawsKnown(run)) return "";
  const decided = Number(run.games_decided);
  const drawn = Number(run.games_drawn);
  if (!(decided !== Number(run.games_completed))) return "";
  return batchCopy(` (${StudioUI.numFlex(Number(run.wins_fractional || 0), 1)}/${StudioUI.num(decided, 0)} decided, ${StudioUI.num(drawn, 0)} draws)`, ` (${StudioUI.numFlex(Number(run.wins_fractional || 0), 1)}/${StudioUI.num(decided, 0)} entschiedene, ${StudioUI.num(drawn, 0)} Unentschieden)`);
}
function podWinBaseText(fig, completed) {
  if (fig.baseKind === "decided") {
    if (fig.base === completed) return "";
    return batchCopy(` (${StudioUI.numFlex(fig.wins, 1)}/${StudioUI.num(fig.base, 0)} decided, ${StudioUI.num(completed - fig.base, 0)} draws)`, ` (${StudioUI.numFlex(fig.wins, 1)}/${StudioUI.num(fig.base, 0)} entschiedene, ${StudioUI.num(completed - fig.base, 0)} Unentschieden)`);
  }
  return fig.drawsHidden ? batchCopy(` (${StudioUI.numFlex(fig.wins, 1)}/${StudioUI.num(fig.base, 0)} completed)`, ` (${StudioUI.numFlex(fig.wins, 1)}/${StudioUI.num(fig.base, 0)} abgeschlossene)`) : "";
}
const RUN_DRAWS_NOTE_POD = batchCopy("* Mixed pod: at least one run has no saved draw count (before schema 22). So all runs count wins / all completed games here; a draw is in the denominator and acts like a loss (#1856).", "* Gemischter Pod: mindestens ein Lauf hat keine gespeicherte Unentschieden-Zahl (vor Schema 22). Deshalb zählt hier für alle Läufe Siege / alle abgeschlossenen Partien; ein Unentschieden steht im Nenner und wirkt wie eine Niederlage (#1856).");
const RUN_DRAWS_NOTE_RUN = batchCopy("* Run with draws and without a saved draw count (before schema 22): the win rate counts only games with a winner, the “Games” column all completed games (#1856).", "* Lauf mit Unentschieden und ohne gespeicherte Unentschieden-Zahl (vor Schema 22): die Siegrate zählt nur Partien mit Sieger, die Spalte „Spiele“ alle abgeschlossenen Partien (#1856).");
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
    const attempts = batchKnown(entry.attempts) ? StudioUI.num(entry.attempts, 0) : batchCopy("unknown", "unbekannt");
    reasons.push(batchCopy(`${entry.game_id || "unknown"}: last error: ${entry.last_error_class || "Unknown"}, attempts: ${attempts}`, `${entry.game_id || "unbekannt"}: letzter Fehler: ${entry.last_error_class || "Unbekannt"}, Versuche: ${attempts}`));
  }
  if (!failed && !stopped) return null;
  const parts = [];
  // while the series still runs the games are not played again yet: no claim that it is done
  const running = Boolean(b) && (b.status === "running" || b.status === "pending");
  const games = (n) => `${StudioUI.num(n, 0)} ${n === 1 ? batchCopy("game", "Partie") : batchCopy("games", "Partien")}`;
  if (failed) parts.push(batchCopy(`${games(failed)} ${running ? (failed === 1 ? "is" : "are") + " being replayed" : "replayed"} after a failure (timeouts among them: ${StudioUI.num(timeouts, 0)})`, `${games(failed)} nach Fehlschlag ${running ? (failed === 1 ? "wird" : "werden") + " wiederholt" : "wiederholt"} (davon Timeout: ${StudioUI.num(timeouts, 0)})`));
  if (stopped) parts.push(batchCopy(`${games(stopped)} ${running ? (stopped === 1 ? "is" : "are") + " being continued" : "continued"} after a cancellation`, `${games(stopped)} nach Abbruch ${running ? (stopped === 1 ? "wird" : "werden") + " fortgesetzt" : "fortgesetzt"}`));
  return { failed, timeouts, stopped, text: parts.join(" · "), cls: failed ? "warn" : "", title: reasons.join(", ") };
}
// The status word of a finished series: an unknown failure count stays text, and a series whose
// final rows have no failure but that replayed failed games says so (never a bare "0 Fehlschläge").
function batchCompletedStatus(b, classes) {
  const replay = batchReplayInfo(b);
  if (classes.failed === null) return batchCopy("Completed (failures: unknown)", "Abgeschlossen (Fehlschläge: unbekannt)");
  if (classes.failed > 0) return batchCopy(`Completed (${StudioUI.num(classes.failed, 0)} failed)`, `Abgeschlossen (${StudioUI.num(classes.failed, 0)} fehlgeschlagen)`);
  if (!(replay && replay.failed > 0)) return batchCopy("Completed", "Abgeschlossen");
  return batchCopy(`Completed (0 failures in the final results; ${StudioUI.num(replay.failed, 0)} ${replay.failed === 1 ? "game" : "games"} only after replaying a failure)`, `Abgeschlossen (0 Fehlschläge in den Endergebnissen; ${StudioUI.num(replay.failed, 0)} ${replay.failed === 1 ? "Partie" : "Partien"} erst nach Fehlschlag wiederholt)`);
}
// END batch-interim
// Only ordinary-batch output changes on its poll. The sibling paired replay section
// stays mounted, including an open native seat or result picker.
function refreshBatchSimulations({ refreshOutcomes = false } = {}) {
  const slot = $("batch-simulations-slot");
  if (!slot) { renderDeck(); return; }
  const updated = document.createDocumentFragment();
  renderBatchSimulations(updated);
  slot.replaceChildren(updated);
  if (refreshOutcomes) refreshCardOutcomes();
}
function pollBatch(batchId, delayMs = 1200) {
  if (state.batchPollTimer) clearTimeout(state.batchPollTimer);
  const timer = setTimeout(async () => {
    if (state.batchPollTimer !== timer) return;
    state.batchPollTimer = null;
    try {
      const batch = await api("/api/simulations/batch/" + encodeURIComponent(batchId));
      if (state.activeBatch && state.activeBatch.batch_id && state.activeBatch.batch_id !== batchId) return;
      state.activeBatch = batch;
      if (state.activeBatch && state.activeBatch.batch_id === batchId) delete state.activeBatch.pollError;
      if (batch.status === "completed" || batch.status === "cancelled" || batch.status === "failed" || batch.status === "interrupted") {
        const [sims, recordedGames] = await Promise.all([
          api("/api/simulations?" + StudioCommander.query).catch(() => []),
          api("/api/games").catch(() => []),
        ]);
        state.simulations = sims || [];
        state.recordedGames = recordedGames || [];
        if (state.tab === "sim") refreshBatchSimulations({ refreshOutcomes: true });
      } else {
        pollBatch(batchId, 1200);
        if (state.tab === "sim") refreshBatchSimulations();
      }
    } catch (err) {
      if (state.activeBatch && state.activeBatch.batch_id === batchId) {
        state.activeBatch.pollError = fail(err, true) || (typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? "Verbindung unterbrochen" : "Connection lost");
        const isRunningBatch = state.activeBatch.status === "running" || state.activeBatch.status === "pending";
        const isClientError = Boolean(err && Number(err.status) >= 400 && Number(err.status) < 500);
        if (isRunningBatch && !isClientError) {
          const nextDelay = Math.min(15000, Math.max(2400, delayMs * 2));
          pollBatch(batchId, nextDelay);
        }
        if (state.tab === "sim") refreshBatchSimulations();
      }
    }
  }, delayMs);
  state.batchPollTimer = timer;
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
  const timer = state.pairedPollTimer = setTimeout(async () => {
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
      // try again, unless a newer poll is armed or the series no longer exists
      if (state.pairedPollTimer !== timer || err?.status === 404 || state.activePaired?.series_id !== seriesId) return;
      state.activePaired.pollError = true;
      pollPaired(seriesId);
      if (state.tab === "sim") refreshPairedSlots(pairedDeps());
    }
  }, 1200);
}
// BEGIN batch-table (#1858): pure table-size options and duration note helpers, no DOM; tests slice this block.
// German unless the page's locale says English; every page that loads this file has one.
function batchTableCopy(english, german) {
  return typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english;
}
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
      label: batchTableCopy(`${seats} seats${seats > BATCH_RELEASED_SEATS ? " (not released)" : ""}`, `${seats} Sitze${seats > BATCH_RELEASED_SEATS ? " (nicht freigegeben)" : ""}`),
    });
  }
  return sizes;
}

function batchSingleGameReferenceText(tableSeats) {
  const ref = BATCH_SINGLE_GAME_REFERENCE_7_8[Number(tableSeats)];
  if (ref === undefined) return "";
  const [wall, low, high, rss, rssMax, decisions, games, planned, secondWall, secondMax, secondGames, secondPlanned, batchA, batchB] = ref;
  return batchTableCopy(` Note for ${StudioUI.num(tableSeats, 0)} seats: one game took a median of ${StudioUI.num(wall, 1)} s (${StudioUI.num(low, 1)} to ${StudioUI.num(high, 1)} s) at about ${StudioUI.num(decisions, 0)} decisions; peak engine memory (RSS) median ${StudioUI.num(rss, 0)} MiB, at most ${StudioUI.num(rssMax, 0)} MiB (n = ${StudioUI.num(games, 0)}/${StudioUI.num(planned, 0)} games; feasibility run #1672 in a cloud container, one JVM per game, SIMULATED_RESULT, not an Owner PC value). Second measurement (gates #1672, two tables in parallel, other load): median ${StudioUI.num(secondWall, 1)} s, up to ${StudioUI.num(secondMax, 1)} s (n = ${StudioUI.num(secondGames, 0)}/${StudioUI.num(secondPlanned, 0)} games); peak memory of a JVM with 8 games ${StudioUI.num(batchA, 0)} and ${StudioUI.num(batchB, 0)} MiB (2 runs). At 16 games per JVM (Studio default) memory is unknown (n = 0): choose few workers and check free memory (one JVM per worker with up to 3 GB heap).`, ` Hinweis ${StudioUI.num(tableSeats, 0)} Sitze: eine Partie dauerte im Median ${StudioUI.num(wall, 1)} s (${StudioUI.num(low, 1)} bis ${StudioUI.num(high, 1)} s) bei etwa ${StudioUI.num(decisions, 0)} Entscheidungen, Spitzen-Speicher der Engine (RSS) im Median ${StudioUI.num(rss, 0)} MiB, höchstens ${StudioUI.num(rssMax, 0)} MiB (n = ${StudioUI.num(games, 0)}/${StudioUI.num(planned, 0)} Partien; Machbarkeitsversuch #1672 im Cloud-Container, eine JVM je Partie, SIMULATED_RESULT, kein Owner-PC-Wert). Zweite Messung (Gates #1672, zwei Tische parallel, Fremdlast): Median ${StudioUI.num(secondWall, 1)} s, bis ${StudioUI.num(secondMax, 1)} s (n = ${StudioUI.num(secondGames, 0)}/${StudioUI.num(secondPlanned, 0)} Partien); Spitzen-Speicher einer JVM mit 8 Partien ${StudioUI.num(batchA, 0)} und ${StudioUI.num(batchB, 0)} MiB (2 Läufe). Bei 16 Partien je JVM (Studio-Standard) ist der Speicher unbekannt (n = 0): wenige Worker wählen und den freien Arbeitsspeicher prüfen (je Worker eine JVM mit bis zu 3 GB Heap).`);
}

function batchDurationNote(gamesCount, tableSize) {
  const seats = Number(tableSize);
  const games = Math.max(0, Number(gamesCount) || 0);
  if (seats === 4) {
    const estimate = games > 0
      ? batchTableCopy(`at least ~${StudioUI.num(Math.round(games * (3600.0 / BATCH_MEASURED_GAMES_PER_HOUR)) / 60.0, 1)} min for ${StudioUI.num(games, 0)} games`, `mindestens ~${StudioUI.num(Math.round(games * (3600.0 / BATCH_MEASURED_GAMES_PER_HOUR)) / 60.0, 1)} min für ${StudioUI.num(games, 0)} Partien`)
      : batchTableCopy("unknown (n = 0 games)", "unbekannt (n = 0 Partien)");
    return batchTableCopy(`Duration: ${estimate} (measured four-seat batch series: 541 games/h with 6 workers and 8 games per JVM, #1251; SIMULATED_RESULT). The playgroup reference applies to 4 seats only.`, `Dauer: ${estimate} (gemessene 4-Sitze-Batch-Serie: 541 Partien/h mit 6 Workern und 8 Partien je JVM, #1251; SIMULATED_RESULT). Die Playgroup-Referenz gilt nur für 4 Sitze.`);
  }
  const seatText = Number.isFinite(seats) ? StudioUI.num(seats, 0) : batchTableCopy("unknown", "unbekannt");
  return batchTableCopy(`Duration: unknown (n = 0 games). No batch throughput is measured for a table with ${seatText} seats (SIMULATED_RESULT); the measured 541 games/h (#1251) and the playgroup reference apply to 4 seats only.${batchSingleGameReferenceText(seats)}`, `Dauer: unbekannt (n = 0 Partien). Für einen Tisch mit ${seatText} Sitzen ist kein Batch-Durchsatz gemessen (SIMULATED_RESULT); die gemessenen 541 Partien/h (#1251) und die Playgroup-Referenz gelten nur für 4 Sitze.${batchSingleGameReferenceText(seats)}`);
}
// END batch-table

function cardOutcomesDeps() {
  return {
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
        toast(typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? `„${name}“ ist im aktuellen Deck-Katalog nicht geladen.` : `“${name}” is not loaded in the current deck catalog.`);
      }
    },
  };
}

const pendingCardOutcomes = new WeakMap();
async function refreshCardOutcomes() {
  const slot = $("card-outcomes-slot");
  if (!slot || !state.deckId || typeof renderCardOutcomes !== "function") return;
  // Stage independently: the old results stay visible on a failed read, and a
  // superseded request can't write into either the old or the newly mounted view.
  const next = h("div", { id: slot.id });
  const deps = cardOutcomesDeps();
  pendingCardOutcomes.set(slot, next);
  let loaded = false;
  try {
    loaded = await renderCardOutcomes(next, deps);
  } finally {
    if (pendingCardOutcomes.get(slot) === next) {
      pendingCardOutcomes.delete(slot);
      if (loaded && slot === $("card-outcomes-slot") && state.tab === "sim" &&
          deps.deckId === state.deckId && deps.baseRevision === state.baseRevision && deps.dirty === state.dirty) {
        slot.replaceWith(next);
      }
    }
  }
}

// Advisory only: this checks the shared XMage command, not the deck or a real run.
// Keep it outside the polled batch slot so monitoring never triggers extra checks.
function renderBatchEngineHint(body) {
  const status = h("span", { role: "status" });
  let latest = 0;
  const tx = (english, german) => (typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english);
  async function check() {
    if (!status.isConnected || state.tab !== "sim") return;
    const token = ++latest;
    status.textContent = tx("Checking XMage …", "XMage wird geprüft …");
    let ready;
    try {
      ready = (await api("/api/table"))?.engine?.ready;
    } catch {
      // A failed read is not proof of a missing engine.
    }
    if (!status.isConnected || state.tab !== "sim" || token !== latest) return;
    status.textContent = ready === false
      ? tx("XMage is missing or not set up: no series can be started. Check the local engine setup.", "XMage fehlt oder ist nicht eingerichtet: kein Serienstart möglich. Lokale Engine-Einrichtung prüfen.")
      : ready === true
        ? tx("XMage configuration found. Runtime not checked.", "XMage-Konfiguration erkannt. Laufzeit nicht geprüft.")
        : tx("XMage status unknown. The server checks the engine at start.", "XMage-Status unbekannt. Beim Start prüft der Server die Engine.");
  }
  body.append(h("div", { id: "batch-engine-hint", class: "actions" }, status,
    h("button", { type: "button", onclick: check }, tx("Check XMage again", "XMage erneut prüfen"))));
  check();
}

function renderSimulations(body) {
  const tx = (english, german) => (typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english);
  body.append(h("div", { class: "actions" }, h("a", { class: "nav", href: "simulieren.html" }, tx("Start and watch series at the table →", "Serien am Tisch starten und ansehen →")), h("a", { class: "nav", href: "spielen.html" }, tx("Play a single game →", "Einzelpartie spielen →"))));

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
    renderCardOutcomes(outcomesSlot, cardOutcomesDeps());
  }

  renderBatchEngineHint(body);
  const batchSlot = h("div", { id: "batch-simulations-slot" });
  body.append(batchSlot);
  renderBatchSimulations(batchSlot);
}

function renderBatchSimulations(body) {
// German unless the page's locale says English
const tx = (english, german) => (typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english);
const txServer = (text) => (text && tx(true, false) && StudioUI.englishError ? StudioUI.englishError(text) : text);
  // Batch simulation launcher & live monitor
  const bBox = h("div", { class: "sim-box" },
    h("h3", { class: "mt-0" }, tx("Start a new simulation series", "Neue Simulationsserie starten")),
    h("p", { class: "note" }, tx("Plays several complete games (2 to 8 seats, SIMULATED_RESULT) one after another in process-isolated runs with deterministic seeds. Computes the win rate with its denominator and a 95% Wilson confidence interval.", "Spielt mehrere vollständige Partien (2 bis 8 Sitze, SIMULATED_RESULT) nacheinander in prozessisolierten Durchläufen mit deterministischen Seeds. Berechnet Siegrate mit Nenner und 95%-Wilson-Konfidenzintervall."))
  );

  const curRev = state.baseRevision || (state.deckId ? `rev@${state.deckId}/main/current` : "rev@deck/main/current");
  const revInput = h("input", { type: "text", value: curRev, class: "rev-input", title: tx("Deck revision", "Deck-Revision") });
  const podSelect = h("select", {},
    h("option", { value: "precon" }, tx("Precon (opponents depend on table size)", "Precon (Gegner je nach Tischgröße)")),
    h("option", { value: "mixed" }, tx("Mixed (opponents depend on table size)", "Mixed (Gegner je nach Tischgröße)")),
    h("option", { value: "optimized" }, tx("Optimized (opponents depend on table size)", "Optimized (Gegner je nach Tischgröße)"))
  );
  const initialSeats = state.batchTableSize || BATCH_DEFAULT_SEATS;
  const tableSelect = h("select", { id: "batch-table-size-select" },
    batchTableOptions().map((opt) => h("option", { value: String(opt.seats), selected: opt.seats === initialSeats }, opt.label))
  );
  tableSelect.value = String(initialSeats);
  const countSelect = h("select", {},
    h("option", { value: "5" }, tx("5 games", "5 Partien")),
    h("option", { value: "10", selected: true }, tx("10 games", "10 Partien")),
    h("option", { value: "20" }, tx("20 games", "20 Partien")),
    h("option", { value: "30" }, tx("30 games", "30 Partien")),
    h("option", { value: "50" }, tx("50 games", "50 Partien"))
  );
  const seedInput = h("input", { type: "number", value: "1000", class: "seed-input" });

  const startBtn = h("button", { type: "submit", class: "primary" }, tx("Start series", "Serie starten"));
  const currentSeats = () => Math.max(BATCH_MIN_SEATS, Math.min(BATCH_MAX_SEATS, parseInt(tableSelect.value, 10) || BATCH_DEFAULT_SEATS));
  const lockNote = h("p", { class: "note note-compact", id: "batch-table-lock-note" });
  const durationNote = h("p", { class: "note", id: "batch-duration-note" });
  const syncBatchFormState = () => {
    const seats = currentSeats();
    const games = parseInt(countSelect.value, 10) || 10;
    const locked = seats > BATCH_RELEASED_SEATS;
    startBtn.disabled = locked;
    lockNote.textContent = locked
      ? tx(`${StudioUI.num(seats, 0)} seats are not released for SIMULATE (released up to ${StudioUI.num(BATCH_RELEASED_SEATS, 0)} seats): the server refuses the start.`, `${StudioUI.num(seats, 0)} Sitze sind für SIMULATE nicht freigegeben (Freigabe bis ${StudioUI.num(BATCH_RELEASED_SEATS, 0)} Sitze): der Server lehnt den Start ab.`)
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
    h("label", {}, tx("Opponent table (pod)", "Gegnertisch (Pod)"), podSelect),
    h("label", {}, tx("Table size", "Tischgröße"), tableSelect),
    h("label", {}, tx("Count", "Anzahl"), countSelect),
    h("label", {}, tx("Base seed", "Basis-Seed"), seedInput),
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
    // declared again here: the tests slice this block on its own
    const tx = (english, german) => (typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english);
    const txServer = (text) => (text && tx(true, false) && StudioUI.englishError ? StudioUI.englishError(text) : text);
    const b = state.activeBatch;
    const isRunning = b.status === "running" || b.status === "pending";
    const completed = Number(b.games_completed) || 0;
    const classes = batchResultClasses(b);
    const failedCount = classes.failed || 0;
    const classLines = batchClassLines(b);
    const allFailed = !isRunning && b.status !== "cancelled" && b.status !== "interrupted" && completed === 0 && (failedCount > 0 || b.status === "failed");
    const statusText = isRunning
      ? tx("Running...", "Läuft...")
      : allFailed
        ? tx("Failed", "Fehlgeschlagen")
        : b.status === "completed"
          ? batchCompletedStatus(b, classes)
          : b.status === "cancelled"
            ? (completed > 0 ? tx("Stopped (partial result)", "Gestoppt (Teilergebnis)") : tx("Cancelled", "Abgebrochen"))
            : b.status === "interrupted"
              ? (completed > 0
                ? buildCopy("Interrupted (partial result)", "Unterbrochen (Teilergebnis)")
                : buildCopy("Interrupted", "Unterbrochen"))
              : tx("Failed", "Fehlgeschlagen");
    const badgeCls = isRunning ? "warn" : (b.status === "completed" && !allFailed) ? ((batchReplayInfo(b) || {}).failed > 0 ? "warn" : "good") : b.status === "cancelled" || b.status === "interrupted" ? "warn" : "bad";
    const pct = b.games_planned > 0 ? Math.round((b.games_completed / b.games_planned) * 100) : 0;

    const batchSeats = b.table_size !== null && b.table_size !== undefined && Number.isInteger(Number(b.table_size)) ? Number(b.table_size) : null;
    const outsideSeats = b.outside_qualified_seat_range === true
      || (b.summary && b.summary.outside_qualified_seat_range === true)
      || (b.bridge_qualification && b.bridge_qualification.outside_qualified_seat_range === true)
      || (batchSeats !== null && batchSeats >= 2 && batchSeats !== 4);

    const monitor = h("div", { class: "sim-monitor" },
      h("div", { class: "sim-monitor-head" },
        h("b", {}, tx(`Series “${b.pod}”: ${StudioUI.num(b.games_completed, 0)} of ${StudioUI.num(b.games_planned, 0)} games completed (${StudioUI.num(pct, 0)}%)`, `Serie „${b.pod}“: ${StudioUI.num(b.games_completed, 0)} von ${StudioUI.num(b.games_planned, 0)} Partien abgeschlossen (${StudioUI.num(pct, 0)} %)`)),
        h("span", { class: `pill ${badgeCls}` }, statusText),
        h("span", { class: "pill" }, "SIMULATED_RESULT"),
        outsideSeats
          ? h("span", { class: "pill warn" }, tx(`${batchSeats !== null ? `${StudioUI.num(batchSeats, 0)}-seat table` : "Non-4-seat table"} · outside 4-seat sealed qualification`, `${batchSeats !== null ? `${StudioUI.num(batchSeats, 0)}-Sitz-Tisch` : "Kein 4-Sitz-Tisch"} · außerhalb der 4-Sitz-Qualifikation`))
          : null
      ),
      // the bar follows the games the engine has played (plus failed ones); the headline counts finished results
      h("progress", { value: b.games_played !== null && b.games_played !== undefined && Number.isFinite(Number(b.games_played)) ? Math.min(b.games_planned, Number(b.games_played) + Number(b.games_failed || 0) + Number(b.games_cancelled || 0)) : b.games_completed, max: b.games_planned, title: tx("Progress bar: games played plus failed games", "Fortschrittsbalken: gespielte plus gescheiterte Partien") }),
      h("p", { class: "note note-compact" }, seriesPlayedText(b.games_played, b.games_planned, b.games_completed, false, isRunning))
    );
    const replayInfo = batchReplayInfo(b);
    if (replayInfo) {
      monitor.append(h("p", { class: "note note-compact", id: "sim-replayed" },
        h("span", { class: `pill pill-inline ${replayInfo.cls}`.trim(), title: replayInfo.title }, replayInfo.text)));
    }

    const renderPlacementsBlock = (pm) => {
      if (!pm || !Array.isArray(pm.by_seat) || !pm.by_seat.length) return null;
      const plTx = (en, de) => (typeof StudioLocale !== "undefined" && StudioLocale.language === "de" ? de : en);
      const rankCols = Object.keys(pm.by_seat[0].ranks || {}).sort((a, b) => Number(a) - Number(b));
      const provenance = pm.provenance === "abgeleitet aus Spielverlauf (winner_seats + players[].lost), keine Engine-Platzierungsmeldung"
        ? plTx("derived from the game log (winner_seats + players[].lost), not engine-reported placement", "abgeleitet aus Spielverlauf (winner_seats + players[].lost), keine Engine-Platzierungsmeldung")
        : pm.provenance || "MODELED";
      return h("div", { class: "placements-block mt-2", "data-data-class": pm.data_class || "MODELED" },
        h("h5", {}, plTx("Placement distribution (", "Platzierungsverteilung ("), h("span", { class: "pill warn" }, plTx("MODELED · derived from the game log", "MODELED · aus dem Spielverlauf abgeleitet")), ")"),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {},
            h("th", {}, plTx("Seat", "Sitz")),
            ...rankCols.map((rk) => h("th", { class: "num" }, plTx(`Rank ${rk}`, `Platz ${rk}`))),
            h("th", { class: "num" }, plTx("Unknown", "Unbekannt")),
            h("th", { class: "num" }, plTx("Average placement", "Mittlere Platzierung")))),
          h("tbody", {}, pm.by_seat.map((seatRow) => {
            const ranksMap = seatRow.ranks || {};
            const nGames = seatRow.games;
            const countCell = (count, showPercentage) => {
              if (!Number.isInteger(count) || count < 0 || !Number.isInteger(nGames) || nGames < 0) return "–";
              const pct = showPercentage && nGames > 0 ? ` (${StudioUI.num((100 * count) / nGames, 0)} %)` : "";
              return `${StudioUI.num(count, 0)}/${StudioUI.num(nGames, 0)}${pct}`;
            };
            return h("tr", {},
              h("td", {}, `${plTx("Seat", "Sitz")} ${StudioUI.num(seatRow.seat, 0)}${seatRow.label ? ` (${seatRow.label})` : ""}`),
              ...rankCols.map((rk) => h("td", { class: "num" }, countCell(ranksMap[rk], true))),
              h("td", { class: "num" }, countCell(seatRow.unknown, false)),
              h("td", { class: "num" }, seatRow.mean_placement !== null && seatRow.mean_placement !== undefined ? StudioUI.num(seatRow.mean_placement, 2) : "–"));
          })))),
        h("p", { class: "note note-compact" }, plTx(`Source: ${provenance} (not used in the Tier List).`, `Quelle: ${provenance} (nicht in der Tierliste verwendet).`)));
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
              h("thead", {}, h("tr", {}, h("th", {}, tx("Seat", "Sitz")), h("th", { class: "num" }, tx("Wins / games", "Siege / Partien")), h("th", { class: "num" }, tx("Win rate", "Siegrate")))),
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
      monitor.append(h("div", { class: "mt-2" }, h("span", { class: "pill warn pill-inline", title: [tx("Raw code: BRIDGE_AHEAD_OF_QUALIFICATION", "Rohcode: BRIDGE_AHEAD_OF_QUALIFICATION"), txServer(b.bridge_qualification.reason)].filter(Boolean).join(" · ") }, tx("Bridge: engine state not qualified yet · not covered by the sealed epoch", "Bridge: Engine-Stand noch nicht qualifiziert · nicht durch versiegelte Epoche abgedeckt"))));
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
            cancelBtn.disabled = false;
            fail(err);
          }
        }
      }, tx("Cancel series", "Serie abbrechen"));
      monitor.append(cancelBtn);
    }

    const rawFailures = batchFailureRows(b);
    const failCountNonCancelled = rawFailures.reduce((n, f) => n + f.count, 0);
    const failText = rawFailures.length
      ? rawFailures.map((f) => `${StudioUI.num(f.count, 0)} × ${StudioUI.mapFailureReason(f.reason)}`).join(", ")
      : (failedCount > 0 && b.status !== "cancelled" ? tx(`${StudioUI.num(failedCount, 0)} failed`, `${StudioUI.num(failedCount, 0)} fehlgeschlagen`) : "");
    const rawFailTitle = rawFailures.map((f) => `${f.count} × ${f.reason}`).join(", ");

    if (b.summary) {
      const s = b.summary;
      const ci = s.confidence_interval_95 || {};
      const decidedN = batchDecided(s);
      const hasCi = decidedN !== null && decidedN > 0 && ci.lower_percent !== null && ci.lower_percent !== undefined && ci.upper_percent !== null && ci.upper_percent !== undefined;
      const qualStates = s.bridge_qualification_states || (b.bridge_qualification && b.bridge_qualification.status ? [b.bridge_qualification.status] : []);
      const nonAlignedStates = qualStates.filter((st) => st && st !== "ALIGNED_WITH_SEALED_EPOCH");
      const bridgeSuffix = nonAlignedStates.length ? ` · ${nonAlignedStates.join(", ")}` : "";
      const bridgeSha = s.bridge_jar_sha256 || b.bridge_jar_sha256 || null;
      const epochLabel = (s.covered_by_sealed_epoch && !outsideSeats)
        ? tx("sealed", "versiegelt")
        : outsideSeats
          ? tx(
              `not sealed (outside 4-seat qualification${batchSeats !== null ? ` · ${StudioUI.num(batchSeats, 0)} seats` : ""}${bridgeSuffix})`,
              `nicht versiegelt (außerhalb der 4-Sitz-Qualifikation${batchSeats !== null ? ` · ${StudioUI.num(batchSeats, 0)} Sitze` : ""}${bridgeSuffix})`,
            )
          : (qualStates.join(", ") || tx("not sealed", "nicht versiegelt"));
      const sumBox = h("div", { class: "sim-summary" },
        h("div", { class: "sim-monitor-head" },
          h("h4", {}, batchSummaryTitle(b)),
          h("span", { class: "pill" }, "SIMULATED_RESULT")),
        b.status === "cancelled" && !b.interim_summary
          ? h("p", { class: "note note-compact", id: "sim-stopped-saved-note" },
              tx(`Partial result: ${StudioUI.num(s.games_completed ?? 0, 0)} of ${StudioUI.num(b.games_planned ?? s.games_planned ?? 0, 0)} games (unplanned stop · wider CI, not saved as a completed run).`, `Teilergebnis: ${StudioUI.num(s.games_completed ?? 0, 0)} von ${StudioUI.num(b.games_planned ?? s.games_planned ?? 0, 0)} Partien (ungeplanter Stopp · breiteres CI, nicht als abgeschlossener Lauf gespeichert).`))
          : null,
        h("div", { class: "sim-grid" },
          h("div", {}, h("span", { class: "muted" }, tx("Wins: ", "Siege: ")), h("b", {}, decidedN === null ? tx("unknown", "unbekannt") : decidedN === 0 ? tx("– (0 with a winner)", "– (0 mit Sieger)") : `${StudioUI.numFlex(s.wins_fractional, 1)} / ${StudioUI.num(decidedN, 0)}`)),
          !(interim && interim.drawsText) ? h("div", { id: "sim-drawn" }, classLines.drawn) : null,
          h("div", {}, h("span", { class: "muted" }, tx("Win rate: ", "Siegrate: ")), h("b", {}, s.win_rate !== null && decidedN !== null && decidedN > 0 ? `${StudioUI.num(s.win_rate_percent, 1)} %` : "–")),
          h("div", {}, h("span", { class: "muted" }, tx("95% CI (Wilson): ", "95 %-CI (Wilson): ")), h("b", {}, hasCi ? `[${StudioUI.num(ci.lower_percent, 1)} %, ${StudioUI.num(ci.upper_percent, 1)} %]` : "–")),
          h("div", {}, h("span", { class: "muted" }, tx("Avg. rounds: ", "Ø Runden: ")), h("b", {}, s.mean_rounds == null ? "–" : StudioUI.numFlex(s.mean_rounds, 1))),
          h("div", {}, h("span", { class: "muted" }, "Bridge-JAR: "), h("code", { title: bridgeSha || "" }, bridgeSha ? String(bridgeSha).slice(0, 12) : "–")),
          h("div", {}, h("span", { class: "muted" }, tx("Epoch: ", "Epoche: ")), h("b", {}, epochLabel))
        ),
        renderPlacementsBlock(s.placements_modeled),
        (failCountNonCancelled > 0 || (failedCount > 0 && b.status !== "cancelled"))
          ? h("div", { class: "sim-failures", title: rawFailTitle },
              h("strong", {}, tx(`${StudioUI.num(failCountNonCancelled || failedCount, 0)} failed: `, `${StudioUI.num(failCountNonCancelled || failedCount, 0)} fehlgeschlagen: `)),
              h("span", {}, failText))
          : null,
        !(interim && interim.rest) && classLines.aborted ? h("p", { class: "note note-compact", id: "sim-aborted" }, classLines.aborted) : null,
        b.run_id ? h("p", { class: "note note-compact" }, tx(`Saved permanently in the store under ID: `, `Dauerhaft im Store hinterlegt unter ID: `), h("code", {}, b.run_id)) : null
      );
      monitor.append(sumBox);
    }

    if (allFailed || b.status === "failed" || b.pollError) {
      const errInput = b.pollError
        ? { error: b.pollError }
        : {
            failure_class: rawFailures[0] ? rawFailures[0].reason : (b.error ? "" : "BRIDGE_TIMEOUT"),
            error: txServer(b.error) || failText,
            stdout: rawFailTitle ? tx("Failure classes: ", "Fehlerklassen: ") + `${rawFailTitle}${b.error ? `\n${b.error}` : ""}` : (b.error || ""),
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
        h("thead", {}, h("tr", {}, h("th", {}, tx("Game", "Partie")), h("th", { class: "num" }, "Seed"), h("th", { class: "num" }, tx("Rounds", "Runden")), h("th", {}, tx("Result", "Ergebnis")), h("th", {}, ""))),
        h("tbody", {}, latestGames.map((g) => {
          const outcome = batchGameOutcome(g);
          return h("tr", {},
            h("td", {}, h("code", {}, g.game_id)),
            h("td", { class: "num" }, StudioUI.num(g.seed, 0)),
            h("td", { class: "num" }, g.rounds ? StudioUI.num(g.rounds, 0) : "–"),
            h("td", {}, outcome),
            h("td", {}, h("a", { href: `partie.html?partie=${encodeURIComponent(g.game_id)}` }, tx("Open replay →", "Replay öffnen →")))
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
      h("thead", {}, h("tr", {}, h("th", {}, tx("Game", "Partie")), h("th", { class: "num" }, "Seed"), h("th", { class: "num" }, tx("Decisions", "Entscheidungen")), h("th", {}, "Bridge-JAR"), h("th", {}, tx("Status / winner", "Status / Sieger")), h("th", {}, ""))),
      h("tbody", {}, state.recordedGames.slice(0, 15).map(recordedGameRow))));
    body.append(h("h3", {}, tx("Recorded single games", "Aufgezeichnete Einzelpartien")), gTable);
  }
  if (!state.simulations || !state.simulations.length) {
    body.append(h("p", { class: "muted" }, tx("No batch simulation runs saved in the store.", "Keine Batch-Simulationsläufe im Store hinterlegt.")));
    return;
  }
  const byPod = new Map();
  for (const run of state.simulations) {
    const pod = String(run.pod || tx("unknown", "unbekannt"));
    const pKey = podRowKey(run);
    const table = run.opponent_set_hash ? `${(run.opponent_ids || []).join(", ")} · ${run.table_size ?? "?"} ${tx("seats", "Sitze")}` : null;
    if (!byPod.has(pKey)) byPod.set(pKey, { pod, table, known: Boolean(run.opponent_set_hash), runs: 0, planned: 0, completed: 0, runList: [], roundsNum: 0, roundsDen: 0, allSealed: true, anyOutsideSeats: false, states: new Set(), drawsHidden: false });
    const agg = byPod.get(pKey);
    agg.runs += 1;
    agg.planned += Number(run.games_planned || 0);
    const gc = Number(run.games_completed || 0);
    agg.completed += gc;
    agg.runList.push(run);
    if (run.mean_rounds != null && gc > 0) { agg.roundsNum += Number(run.mean_rounds) * gc; agg.roundsDen += gc; }
    const runSeats = run.table_size !== null && run.table_size !== undefined && Number.isInteger(Number(run.table_size)) ? Number(run.table_size) : null;
    const runOutsideSeats = run.outside_qualified_seat_range === true || (runSeats !== null && runSeats >= 2 && runSeats !== 4);
    if (runOutsideSeats) agg.anyOutsideSeats = true;
    if (!run.covered_by_sealed_epoch || runOutsideSeats) agg.allSealed = false;
    agg.states.add(String(run.bridge_qualification_state || "UNKNOWN"));
  }
  const podRows = [...byPod.values()].sort((a, b) => a.pod.localeCompare(b.pod, "de") || Number(b.known) - Number(a.known) || String(a.table || "").localeCompare(String(b.table || ""), "de")).map((agg) => {
    const fig = podWinFigure(agg.runList);
    agg.wins = fig.wins;
    agg.drawsHidden = fig.drawsHidden;
    const wr = fig.base > 0 ? `${StudioUI.num((100 * fig.wins) / fig.base, 1)} %${agg.drawsHidden ? " *" : ""}${podWinBaseText(fig, agg.completed)}` : tx("unknown", "unbekannt");
    const mr = agg.roundsDen > 0 ? StudioUI.numFlex(agg.roundsNum / agg.roundsDen, 1) : tx("unknown", "unbekannt");
    const nonAlignedPodStates = [...agg.states].filter((st) => st && st !== "ALIGNED_WITH_SEALED_EPOCH");
    const podBridgeSuffix = nonAlignedPodStates.length ? ` · ${nonAlignedPodStates.join(", ")}` : "";
    const ep = agg.allSealed
      ? tx("sealed", "versiegelt")
      : agg.anyOutsideSeats
        ? tx(`not sealed (outside 4-seat qualification${podBridgeSuffix})`, `nicht versiegelt (außerhalb 4-Sitz-Qualifikation${podBridgeSuffix})`)
        : (agg.states.has("BRIDGE_AHEAD_OF_QUALIFICATION") ? tx("engine state not qualified yet (BRIDGE_AHEAD_OF_QUALIFICATION)", "Engine-Stand noch nicht qualifiziert (BRIDGE_AHEAD_OF_QUALIFICATION)") : [...agg.states].join(", "));
    const mix = runsProvenanceMix(agg.runList);
    return h("tr", {},
      h("td", {}, h("b", {}, agg.pod), " · ", agg.known ? agg.table : unknownOpponentsCaveat(agg.runs),
        mix.length ? h("div", { class: "pill warn" }, tx(`Mixed provenance: ${mix.join(", ")} not the same in all runs`, `Gemischte Herkunft: ${mix.join(", ")} nicht in allen Läufen gleich`)) : null),
      h("td", { class: "num" }, StudioUI.num(agg.runs, 0)),
      h("td", { class: "num" }, `${StudioUI.num(agg.completed, 0)} / ${StudioUI.num(agg.planned, 0)}`),
      h("td", { class: "num" }, StudioUI.numFlex(agg.wins, 1)),
      h("td", { class: "num" }, wr),
      h("td", { class: "num" }, mr),
      h("td", {}, ep));
  });
  const podMatrixTable = h("div", { class: "table-wrap" }, h("table", { id: "pod-matchup-matrix" },
    h("thead", {}, h("tr", {}, h("th", {}, tx("Pod / table", "Pod / Tisch")), h("th", { class: "num" }, tx("Runs", "Läufe")), h("th", { class: "num" }, tx("Games (n / N)", "Spiele (n / N)")), h("th", { class: "num" }, tx("Wins", "Siege")), h("th", { class: "num" }, tx("Win rate", "Siegrate")), h("th", { class: "num" }, tx("Avg. rounds", "Ø Runden")), h("th", {}, tx("Epoch state", "Epochen-Stand")))),
    h("tbody", {}, podRows)));
  body.append(...kids(h("h3", {}, tx("Pod matchup overview (aggregated per table)", "Pod-Matchup-Übersicht (aggregiert je Tisch)")), podMatrixTable,
    [...byPod.values()].some((agg) => agg.drawsHidden) ? h("p", { class: "note", id: "pod-draws-note" }, RUN_DRAWS_NOTE_POD) : null,
    h("p", { class: "note" }, tx("One row per pod, opponent set and table size: runs against different tables are never added together. Runs without a saved opponent set (before #1688) are in a row of their own, “Opponent set unknown”: this is not a cohort, those runs may have played against different opponents; runs before #1658 may have played against a substitute table.", "Eine Zeile je Pod, Gegnersatz und Tischgröße: Läufe gegen verschiedene Tische werden nie zusammengezählt. Läufe ohne gespeicherten Gegnersatz (vor #1688) stehen in einer eigenen Zeile „Gegnersatz unbekannt“: das ist keine Kohorte, ihre Läufe können gegen verschiedene Gegner gespielt haben; Läufe vor #1658 spielten möglicherweise gegen einen Ersatz-Tisch."))));
  const runTable = h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, h("th", {}, "Pod"), h("th", {}, tx("Engine pin", "Engine-Pin")), h("th", {}, "Bridge-JAR"), h("th", {}, tx("Epoch", "Epoche")), h("th", {}, "Pilot"), h("th", { class: "num" }, tx("Games", "Spiele")), h("th", { class: "num" }, tx("Wins", "Siege")), h("th", { class: "num" }, tx("Win rate", "Siegrate")), h("th", { class: "num" }, tx("Avg. rounds", "Ø Runden")))),
    h("tbody", {}, state.simulations.map((run) => {
      const runSeats = run.table_size !== null && run.table_size !== undefined && Number.isInteger(Number(run.table_size)) ? Number(run.table_size) : null;
      const runOutsideSeats = run.outside_qualified_seat_range === true || (runSeats !== null && runSeats >= 2 && runSeats !== 4);
      const runBridgeState = run.bridge_qualification_state && run.bridge_qualification_state !== "ALIGNED_WITH_SEALED_EPOCH"
        ? ` · ${run.bridge_qualification_state}`
        : "";
      const runEpoch = (run.covered_by_sealed_epoch && !runOutsideSeats)
        ? tx("sealed", "versiegelt")
        : runOutsideSeats
          ? tx(
              `not sealed (outside 4-seat qualification${runSeats !== null ? ` · ${StudioUI.num(runSeats, 0)} seats` : ""}${runBridgeState})`,
              `nicht versiegelt (außerhalb 4-Sitz-Qualifikation${runSeats !== null ? ` · ${StudioUI.num(runSeats, 0)} Sitze` : ""}${runBridgeState})`,
            )
          : (run.bridge_qualification_state || tx("unknown", "unbekannt"));
      return h("tr", {},
        h("td", {}, h("b", {}, run.pod)),
        h("td", {}, h("code", {}, run.engine_pin)),
        h("td", {}, h("code", { title: run.bridge_jar_sha256 || "" }, run.bridge_jar_sha256 ? String(run.bridge_jar_sha256).slice(0, 12) : "–")),
        h("td", {}, runEpoch),
        h("td", {}, run.pilot_policy),
        h("td", { class: "num" }, `${StudioUI.num(run.games_completed, 0)}/${StudioUI.num(run.games_planned, 0)}`),
        h("td", { class: "num" }, StudioUI.numFlex(run.wins_fractional, 1)),
        h("td", { class: "num" }, run.win_rate === null ? tx("unknown", "unbekannt") : `${StudioUI.num(100 * run.win_rate, 1)} %${runHasHiddenDraws(run) ? " *" : ""}${runWinBaseText(run)}`),
        h("td", { class: "num" }, run.mean_rounds == null ? tx("unknown", "unbekannt") : StudioUI.numFlex(run.mean_rounds, 1)));
    }))));
  body.append(...kids(h("h3", {}, tx("Simulation runs (saved)", "Simulationsläufe (gespeichert)")), runTable,
    state.simulations.some(runHasHiddenDraws) ? h("p", { class: "note", id: "run-draws-note" }, RUN_DRAWS_NOTE_RUN) : null,
    h("p", { class: "note" }, tx("Results of real XMage rules core games, bound to deck, engine pin, bridge JAR, pilot policy and seeds. Runs with BRIDGE_AHEAD_OF_QUALIFICATION or UNKNOWN are not covered by the sealed epoch. No evidence of win rates at a real table. Exact time a card stayed in hand: unknown (not measured).", "Ergebnisse aus echten XMage-Regelkern-Spielen, gebunden an Deck, Engine-Pin, Bridge-JAR, Pilot-Policy und Seeds. Läufe mit BRIDGE_AHEAD_OF_QUALIFICATION oder UNKNOWN sind nicht von der versiegelten Epoche abgedeckt. Kein Beleg für reale Tisch-Siegraten. Exakte Handverweildauer: unbekannt (nicht gemessen)."))));
  for (const run of state.simulations) {
    const inDeckCards = (run.cards || []).filter((c) => !c.card_id || qty(c.card_id) > 0 || state.commanderIds.includes(c.card_id));
    if (!inDeckCards.length) continue;
    const cTable = h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, tx("Card", "Karte")), h("th", { class: "num" }, tx("Games offered", "Spiele angeboten")), h("th", { class: "num" }, tx("Games cast", "Spiele gewirkt")), h("th", { class: "num" }, tx("stayed unplayed", "ungespielt geblieben")), h("th", { class: "num" }, tx("1st cast round (censored, n/N)", "1. Wirk-Runde (zensiert, n/N)")))),
      h("tbody", {}, inDeckCards.slice(0, 25).map((c) => h("tr", {},
        h("td", { class: "name", onclick: () => { const card = c.card_id ? state.byId.get(c.card_id) : null; if (card) openCard(card); } }, c.card_name),
        h("td", { class: "num" }, `${StudioUI.num(c.games_offered, 0)}/${StudioUI.num(c.games_completed, 0)}`),
        h("td", { class: "num" }, `${StudioUI.num(c.games_cast_after_offer, 0)}/${StudioUI.num(c.games_offered, 0)}`),
        h("td", { class: "num" }, StudioUI.num(c.games_rotted, 0)),
        h("td", { class: "num" }, formatCensoredFirstCastRound(c)))))));
    body.append(h("h3", {}, tx(`Card offers in pod “${run.pod}” (${StudioUI.num(run.games_completed, 0)} games)`, `Karten-Angebote im Pod „${run.pod}“ (${StudioUI.num(run.games_completed, 0)} Spiele)`)), cTable);
  }
}
function formatCensoredFirstCastRound(c, english = typeof StudioLocale !== "undefined" && StudioLocale.language !== "de") {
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
  const german = typeof StudioLocale === "undefined" || StudioLocale.language === "de";
  if (runs === 1) return german ? "Gegnersatz unbekannt: ein Lauf, Gegner nicht gespeichert" : "Opponent set unknown: one run, opponents not saved";
  return german ? "Gegnersatz unbekannt: mehrere Läufe, möglicherweise verschiedene Gegner" : "Opponent set unknown: several runs, possibly different opponents";
}
function renderDeck() {
  recheckTamAbilityScope();
  // SIMULATE shares the BUILD HTML entry point, but is outside the workspace
  // localization scope. Mark its pane before rendering any shared UI copy.
  if (document.documentElement?.dataset) {
    document.documentElement.dataset.studioPane = state.tab === "sim" ? "simulate" : "build";
  }
  state.renderToken = (state.renderToken || 0) + 1;
  const tabs = [
    ["list", buildCopy("List", "Liste")],
    ["state", buildCopy("Overview", "Zustand")],
    ["numbers", buildCopy("Metrics", "Zahlen")],
    ["evidence", buildCopy("Evidence", "Belege")],
    ["plan", buildCopy("Build plan", "Bauplan")],
    ["packages", buildCopy("Packages & upgrades", "Pakete & Upgrade")],
    ["recommend", buildCopy("Recommendations", "Empfehlungen")],
    ["check", buildCopy("Check", "Prüfung")],
    ["facts", buildCopy("Bracket & gaps", "Bracket & Lücken")],
    ["tokens", "Tokens"],
    ["compare", buildCopy("Compare", "Vergleich")],
    ["similar", buildCopy("Similar decks", "Ähnliche Decks")],
    ["diff", buildCopy("Variant comparison", "Varianten-Diff")],
    ["modules", "Module"],
    ["primer", "Primer"],
    ["cut", buildCopy("Cuts", "Kürzen")],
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
    return h("select", { class: "tab-select" + (here ? " on" : " tab-secondary"), "aria-label": name, title: `${name}${buildCopy(": choose view", ": Ansicht wählen")}`, onchange: (event) => {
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
    h("div", { class: "tab-selects" }, tabSelect(buildCopy("Analyze", "Analyse"), analyseTabs), tabSelect(buildCopy("Build", "Arbeiten"), workTabItems)),
    tabGroup(buildCopy("Analyze", "Analyse"), analyseTabs),
    tabGroup(buildCopy("Build", "Arbeiten"), workTabItems));
  if (typeof StudioWorkbench !== "undefined") StudioWorkbench.decorateTabs($("deck-tabs"));
  const body = $("deck-body");
  if (state.tab === "sim" && (typeof StudioLocale === "undefined" || StudioLocale.language === "de")) body.setAttribute("lang", "de");
  else body.removeAttribute("lang");
  const restoreStack = state.tab === "list" && typeof StudioDeckHud !== "undefined"
    ? StudioDeckHud.captureStackFocus?.(body, state) : null;
  body.replaceChildren();
  const planPkgDeps = (tabKey) => ({
    h, api, entries, fail, roleName, openCard, add, remove, cohortName,
    poolCardById: (id) => state.byId.get(id),
    cohort: () => state.cohort,
    commander: COMMANDER,
    token: () => state.renderToken,
    isCurrent: (tok) => tok === state.renderToken && state.tab === tabKey,
  });
  const recommendDeps = () => {
    const key = () => `${state.deckId}::${state.branch}`; // read live: undo and cut settings belong to one variant
    return {
      h, api, entries, fail, toast, openCard, add, remove, qty, maxCopies, hoverPreview,
      commander: COMMANDER,
      card: (id) => state.byId.get(id),
      deckKey: key,
      players: () => state.ratingPlayers,
      cutOrder: () => recommendCutOrder(key()),
      unownedShown: () => Boolean(state.includeUnowned),
      showUnowned: () => setUnownedPool(true),
      openTamNote,
      canTest: () => Boolean(state.dirty && state.baseRevision),
      saveAndTest,
      token: () => state.renderToken,
      isCurrent: (tok) => tok === state.renderToken && state.tab === "recommend",
    };
  };
  ({
    list: renderList,
    state: renderOverview,
    numbers: renderNumbers,
    plan: (b) => renderBuildPlanTab(b, planPkgDeps("plan")),
    packages: (b) => renderPackagesUpgradeTab(b, planPkgDeps("packages")),
    recommend: (b) => StudioRecommend.render(b, recommendDeps()),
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
  restoreStack?.();
}
function renderTokens(body) {
  const tok = state.renderToken;
  const wrap = h("div", { class: "section" });
  body.append(wrap);
  const currentCards = entries();
  if (!currentCards.length) {
    wrap.replaceChildren(
      h("h3", {}, buildCopy("Token overview (local Scryfall snapshot)", "Token-Übersicht (lokaler Scryfall-Snapshot)")),
      h("p", { class: "muted" }, buildCopy("No cards in the current deck.", "Keine Karten im aktuellen Deck."))
    );
    return;
  }
  wrap.replaceChildren(
    h("h3", {}, buildCopy("Token overview (local Scryfall snapshot)", "Token-Übersicht (lokaler Scryfall-Snapshot)")),
    StudioUI.loading(buildCopy("Loading token links …", "Token-Verknüpfungen laden …"))
  );
  api("/api/tokens", "POST", { cards: currentCards }).then((res) => {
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
          title: buildCopy(
            "Show only token types produced by at least one creature in the deck (relevant to creature spell triggers such as Chulane)",
            "Nur Spielsteintypen anzeigen, die von mindestens einer Kreatur im Deck erzeugt werden (relevant für Kreaturenzauber-Auslöser wie Chulane)"
          ),
          onclick: () => {
            onlyCreatureCreators = !onlyCreatureCreators;
            state.tokenCreatureOnly = onlyCreatureCreators;
            drawTokensBody();
          },
        }, buildCopy("Creature producers only", "Nur Kreaturen-Erzeuger")),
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
  if (!clean) return [h("p", { class: "muted" }, buildCopy("No primer text yet.", "Noch kein Primer-Text eingetragen."))];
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
    body.append(h("p", { class: "muted" }, buildCopy("Choose or create a deck before editing its primer.", "Wähle oder erstelle zuerst ein Deck, um den Primer zu bearbeiten.")));
    return;
  }
  const tok = state.renderToken, deckId = state.deckId;
  const wrap = h("div", { class: "section" });
  body.append(wrap);
  wrap.replaceChildren(h("h3", {}, buildCopy("Deck primer (game plan and notes)", "Deck-Primer (Spielplan und Notizen)")), StudioUI.loading(buildCopy("Loading primer …", "Primer lädt …")));
  api(`/api/decks/${encodeURIComponent(deckId)}/primer`).then((res) => {
    if (tok !== state.renderToken || state.tab !== "primer") return;
    state.primerText = res.content || "";
    if (state.primerDrafts.get(deckId) === state.primerText) state.primerDrafts.delete(deckId);
    // Unsaved text of this deck wins over the stored text until it is saved.
    const draft = state.primerDrafts.get(deckId);
    const shown = draft ?? state.primerText;
    const previewBox = h("div", { class: "card-box" }, ...renderMarkdownSafe(shown));
    const area = h("textarea", {
      id: "primer-editor",
      rows: 10,
      placeholder: `# Game plan\n- Develop mana early\n- ${StudioCommander.shortName(COMMANDER)}: protect and keep cards flowing`,
      "aria-label": buildCopy("Deck primer (Markdown)", "Deck-Primer (Markdown)"),
      oninput: () => {
        if (area.value === state.primerText) state.primerDrafts.delete(deckId);
        else state.primerDrafts.set(deckId, area.value);
        window.addEventListener("beforeunload", warnUnsavedPrimer);
        previewBox.replaceChildren(...renderMarkdownSafe(area.value));
      },
    }, shown);
    const metaSpan = h("span", { class: "muted" }, res.updated_at ? `${buildCopy("Last saved: ", "Zuletzt gespeichert: ")}${res.updated_at}` : buildCopy("Not saved yet", "Noch nicht gespeichert"));
    const draftNote = draft === undefined ? null
      : h("p", { class: "note" }, buildCopy("Unsaved text is shown.", "Ungespeicherter Text wird angezeigt."));
    const saveBtn = h("button", { type: "button", class: "primary", onclick: async () => {
      try {
        const sent = area.value;
        const saved = await api(`/api/decks/${encodeURIComponent(deckId)}/primer`, "PUT", { content: sent });
        const content = saved.content || "";
        if (state.primerDrafts.get(deckId) === sent) {
          state.primerDrafts.delete(deckId);
          draftNote?.remove();
        }
        if (state.deckId === deckId) state.primerText = content;
        metaSpan.textContent = `${buildCopy("Last saved: ", "Zuletzt gespeichert: ")}${saved.updated_at} (${buildNum(content.length, 0)} ${buildCopy("characters", "Zeichen")})`;
        toast(buildCopy("Primer saved.", "Primer gespeichert."));
      } catch (err) { fail(err); }
    } }, buildCopy("Save primer", "Primer speichern"));
    wrap.replaceChildren(...kids(
      h("h3", {}, buildCopy("Deck primer (game plan and notes)", "Deck-Primer (Spielplan und Notizen)")),
      h("p", { class: "muted" }, buildCopy("The primer belongs to the deck and is shared by all revisions and variants. It does not affect the Tier list or usage index. You can include it at the top of an export as a // comment block.", "Der Primer gehört zum Deck und gilt für alle Stände und Varianten. Er beeinflusst weder die Tierliste noch den Nutzungsindex. Beim Export kannst du ihn als //-Kommentar voranstellen.")),
      area,
      draftNote,
      h("div", { class: "actions" }, saveBtn, metaSpan),
      h("h4", {}, buildCopy("Preview (Markdown)", "Vorschau (Markdown)")),
      previewBox
    ));
  }).catch((err) => {
    wrap.replaceChildren(h("p", { class: "bad" }, StudioUI.englishError(err)));
  });
}
function renderModules(body) {
  if (!state.deckId) {
    body.append(h("p", { class: "muted" }, buildCopy("Choose or create a deck before managing its modules.", "Wähle oder erstelle zuerst ein Deck, um Deck-Module zu verwalten.")));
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
        if (!replaceWorkingList(comp.cards)) return;
        if (state.baseRevision) state.diffBaseRev = state.baseRevision;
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
                  if (!replaceWorkingList(m.cards)) return;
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
// The saved list may contain cards that were not projected into the editor.
let chulaneSavedList = null;
function chulaneDiagnosticsRoute() {
  return JSON.stringify([state.deckId, state.branch, state.baseRevision]);
}
function chulaneDiagnosticsReceipt() {
  if (!state.dirty) return { kind: "revision", stamp: null };
  return typeof state.draftUpdatedAt === "string" && state.draftUpdatedAt.trim()
    ? { kind: "draft", stamp: state.draftUpdatedAt } : null;
}
function bindChulaneDiagnosticsList(cards) {
  if (COMMANDER !== "Chulane, Teller of Tales") return;
  const receipt = chulaneDiagnosticsReceipt();
  chulaneSavedList = Array.isArray(cards) && receipt
    ? { route: chulaneDiagnosticsRoute(), key: cardsKey(cards), ...receipt } : null;
}
function isChulaneDiagnosticsOverview() {
  return COMMANDER === "Chulane, Teller of Tales" && state.tab === "state"
    && typeof StudioChulaneDiagnostics !== "undefined";
}
function chulaneDiagnosticsCommanderMatches() {
  if (state.commanderIds.length !== 1) return false;
  const commander = state.byId.get(state.commanderIds[0]);
  return (commander?.oracle_name || commander?.name) === COMMANDER;
}
function chulaneDiagnosticsScope() {
  const receipt = chulaneDiagnosticsReceipt();
  if (!state.deckId || !state.baseRevision || branchLoading > 0 || loadFailed
      || (state.tamDraftApply?.load === loadSeq && state.tamDraftApply.active > 0
        && state.tamDraftApply.requested !== state.tamDraftApply.applied)
      || state.needsDraftPut || state.draftConflict || state.baseStale
      || state.savedSeq !== state.changeSeq || !receipt || !chulaneSavedList
      || chulaneSavedList.route !== chulaneDiagnosticsRoute()
      || chulaneSavedList.kind !== receipt.kind || chulaneSavedList.stamp !== receipt.stamp
      || chulaneSavedList.key !== cardsKey(entries()) || !chulaneDiagnosticsCommanderMatches()) return null;
  return {
    kind: receipt.kind, deck_id: state.deckId, branch: state.branch,
    revision_id: state.baseRevision, draft_stamp: receipt.stamp, expected_hash: null,
  };
}
function clearInexactChulaneDiagnostics() {
  if (!isChulaneDiagnosticsOverview() || chulaneDiagnosticsScope()) return;
  const section = $("chulane-diagnostics");
  if (section) StudioChulaneDiagnostics.invalidate(section, {
    h, german: typeof StudioLocale !== "undefined" && StudioLocale.language === "de",
  });
}
function renderOverview(body) {
  if (typeof renderDeckOverview !== "function") {
    body.append(h("p", { class: "muted" }, buildCopy("Could not load overview.", "Übersicht nicht geladen.")));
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
    listGen: state.listGen,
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
    rerender: () => renderDeck(),
  });
  // Chulane diagnostics (Refs #2310): Overview mount only, exact scope, no new tab.
  if (isChulaneDiagnosticsOverview() && state.deckId) {
    const tok = state.renderToken;
    StudioChulaneDiagnostics.mount(body, {
      h, api,
      german: typeof StudioLocale !== "undefined" && StudioLocale.language === "de",
      isCurrent: () => tok === state.renderToken && state.tab === "state",
      scope: chulaneDiagnosticsScope,
    });
  }
}
function renderCut(body) {
  renderCutLab(body, {
    h, api, entries, fail, roleName, openCard, add, remove, qty, deckCards,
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
// The settings of the "Cuts" page, so that the recommendations take over the same order (#2630).
function recommendCutOrder(deckKey) {
  if (typeof cutLabLoad !== "function") return { cohort: state.cohort };
  cutLabLoad(deckKey);
  const role_minimums = CutLab.minimums || cutLabMinimumsDefault({ reference: () => (state.shapes || []).find((row) => row.cohort === state.cohort) });
  return { locked: [...CutLab.locked], rejected: [...CutLab.rejected], deferred: [...CutLab.deferred], role_minimums, cohort: state.cohort };
}
// The one switch of the purchase pool, for its checkbox and for a recommended card (#2630). False
// when a later choice superseded this load: that one renders.
async function setUnownedPool(on) {
  state.includeUnowned = on;
  if ($("f-unowned")) $("f-unowned").checked = on;
  if (on) {
    if ($("f-free")) $("f-free").checked = false;
  } else if (state.superfriendsFilter === "missing") {
    state.superfriendsFilter = "";
    if (filterHooks.presets) filterHooks.presets();
  }
  state.shown = 120;
  if (!(await loadPool())) return false;
  if (filterHooks.scope) filterHooks.scope();
  return true;
}
// The Tam guide pack already writes about this card: open its note in the Tam card search.
function openTamNote(name) {
  state.tab = "list";
  renderDeck();
  const launch = $("tam-discovery-open");
  if (launch) launch.click();
  const query = launch ? $("tam-discovery-query") : null;
  if (!query) {
    toast(buildCopy(`Open "Discover cards for Tam" on the list tab and search for ${name}.`, `Öffne „Karten für Tam entdecken“ im Reiter Liste und suche nach ${name}.`));
    return;
  }
  query.value = name;
  query.form?.requestSubmit();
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
        include_unowned: Boolean(state.includeUnowned),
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
      const fmtDe = buildNum;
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
      const pageSize = 10;
      const rows = h("tbody", {});
      const showPage = (offset) => {
        rows.replaceChildren(...res.candidates.slice(offset, offset + pageSize).map((cand) => {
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
              actionBtn = h("button", { type: "button", class: "small", onclick: () => { if (keepTypedNote(other.card_id)) return; remove(card); add(other); openCard(other, "replace"); } }, "Swap");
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
            h("td", {}, deckSeriesCardEvidence(h)),
            h("td", {}, actionBtn));
        }));
      };
      showPage(0);
      const pages = res.candidates.length > pageSize ? h("select", {
        "aria-label": buildCopy("Candidates by position", "Kandidaten nach Position"),
        onchange: (event) => showPage(Number(event.target.value)),
      }, Array.from({ length: Math.ceil(res.candidates.length / pageSize) }, (_, index) => {
        const first = index * pageSize;
        const last = Math.min(first + pageSize, res.candidates.length);
        return h("option", { value: String(first) }, buildCopy(
          `Candidates ${first + 1}–${last} of ${res.candidates.length}`,
          `Kandidaten ${first + 1}–${last} von ${res.candidates.length}`));
      })) : null;
      const tbl = h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {},
          h("th", {}, mode === "replace" ? (state.includeUnowned ? "Replacement candidate (legal pool)" : "Replacement candidate (available in pool)") : "Candidate in the deck (to cut)"),
          h("th", {}, `Shared roles (k of ${fmtInt(res.target_role_count || (res.roles || []).length)})`),
          ...(compare.length ? compare.map((g) => h("th", { class: "num" }, `Decks ${g.key === "all" || g.key === "tuned" ? g.key : cohortName(g.key)} n/N (N=${g.decks ? fmtInt(g.decks) : "unknown"})`)) : []),
          ...(!compare.length || showOwnGroup ? [h("th", { class: "num" }, `Decks ${cohortName(res.source_label)} n/N`)] : []),
          h("th", { class: "num" }, `Share (${cohortName(res.source_label)})`),
          h("th", { class: "num" }, `Lift (${cohortName(res.source_label)}, n ≥ ${fmtInt(res.lift_min_n)})`),
          h("th", {}, "Simulation (simulated, evidence maturity)"),
          h("th", {}, ""))),
        rows));
      into.replaceChildren(h("h3", {}, "Swap helper (same role)"), modeSwitch, ...[headerNote, orderNote, pages, tbl].filter(Boolean));
    } catch (error) {
      into.replaceChildren(h("h3", {}, "Swap helper (same role)"), h("p", { class: "muted" }, "Could not read swap candidates: " + StudioUI.englishError(error)));
    }
  };
  await load();
}

// ---------- card window ----------
function closeModal() {
  if (keepTypedNote()) return;
  state.tamPurchaseIntent = (state.tamPurchaseIntent || 0) + 1;
  state.modalCardId = null; $("modal").hidden = true;
  if (typeof StudioTamAbilities !== "undefined") StudioTamAbilities.closed();
}
// True when the card window holds a typed note that should stay: ask before it is thrown away.
function keepTypedNote(nextId) {
  const open = state.cardFields;
  if (!open || open.id === nextId || $("modal").hidden || !open.note.isConnected) return false;
  // typed text that is neither stored nor on its way there
  const unsaved = (field, was, pending) => field.value !== was && field.value !== pending;
  if (!unsaved(open.note, open.noteWas, open.card.noteSaving) && !unsaved(open.labelInput, open.labelsWas, open.card.labelsSaving)) return false;
  if (!window.confirm(buildCopy("The note or labels are not saved. Discard them?", "Notiz oder Marken sind nicht gespeichert. Verwerfen?"))) return true;
  state.cardFields = null;
  return false;
}
// Do not round a small reported measurement to an observed zero.
function usageValue(value, digits = 1) {
  return value !== 0 && Math.abs(value) < 10 ** -digits ? buildNumSig(value, 4) : buildNum(value, digits);
}
// A cohort is a label, not a join key. Even two matching snapshots can differ by
// provider, bracket, role or condition. Never borrow counts or a metric from a peer.
function usageObservations(observations) {
  const unknown = buildCopy("unknown", "unbekannt");
  const field = value => typeof value === "string" && value.trim() ? value : unknown;
  const labels = {inclusion_pct: buildCopy("Inclusion", "Anteil"), lift: "Lift",
    synergy_pct: buildCopy("Synergy", "Synergie")};
  const sources = {
    ORIGINAL_SOURCE: buildCopy("Original", "Original"),
    NORMALIZED_SOURCE: buildCopy("Normalized", "Normalisiert"),
    DERIVED_DESCRIPTIVE: buildCopy("Derived", "Abgeleitet"),
    OBSERVED_THEME: buildCopy("Observed", "Beobachtet"),
    UNKNOWN: unknown,
  };
  const rows = (Array.isArray(observations) ? observations : []).filter(row =>
    typeof row?.metric === "string" && Object.hasOwn(labels, row.metric) &&
    (row.data_class == null || (typeof row.data_class === "string" && Object.hasOwn(sources, row.data_class))));
  if (!rows.length) return h("p", { class: "muted" },
    buildCopy("No usage observation: unknown, not zero.", "Keine Nutzungsdaten: unbekannt, nicht 0."));
  const render = row => {
    const {numerator: n, denominator: total, value, metric} = row;
    const valid = (n == null || (Number.isSafeInteger(n) && n >= 0)) &&
      (total == null || (Number.isSafeInteger(total) && total > 0)) &&
      (n == null || total == null || n <= total);
    const counts = valid && (n != null || total != null)
      ? [n, total].map(v => v == null ? unknown : buildNum(v, 0)).join("/") : unknown;
    const measured = valid && row.data_class !== "UNKNOWN" && Number.isFinite(value) &&
      (metric !== "inclusion_pct" || (value >= 0 && value <= 100));
    const reported = !measured ? unknown : metric === "lift" ? usageValue(value, 2) : usageValue(value) + " %";
    const context = [
      row.bracket_reported != null ? "Bracket: " +
        (/^[1-5](,[1-5])*$/.test(field(row.bracket_reported)) ? row.bracket_reported : unknown) : "",
      row.role != null ? buildCopy("Role: ", "Rolle: ") + field(row.role) : "",
      row.condition != null ? buildCopy("Condition: ", "Bedingung: ") + field(row.condition) : "",
    ].filter(Boolean);
    return h("tr", { class: valid && total != null && total < state.small ? "low" : "" },
      h("td", {}, field(row.cohort), h("div", { class: "note" },
        buildCopy("Snapshot: ", "Stand: ") + field(row.snapshot) + " · " + (sources[row.data_class] || unknown)),
      context.length ? h("div", { class: "note" }, context.join(" · ")) : null),
      h("td", {}, labels[metric]), h("td", { class: "num" }, counts), h("td", { class: "num" }, reported));
  };
  return h("div", { class: "table-wrap" },
    h("p", { class: "note" }, buildCopy(
      "Separate observations, not card strength. The provider is not named separately. Do not add rows.",
      "Einzelne Beobachtungen, keine Kartenstärke. Anbieter nicht separat ausgewiesen. Zeilen nicht addieren.")),
    h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Cohort", "Kohorte")),
      h("th", {}, buildCopy("Metric", "Kennzahl")), h("th", { class: "num" }, "n/N"),
      h("th", { class: "num" }, buildCopy("Reported value", "Gemeldeter Wert")))),
    h("tbody", {}, rows.map(render))));
}
let markQueue = Promise.resolve(); // one mark after the other: each sends what the store holds
async function openCard(card) {
  if (keepTypedNote(card.card_id)) return;
  state.modalCardId = card.card_id;
  const initialSwapMode = arguments.length > 1 ? arguments[1] : null;
  // a re-render of the open card keeps what was typed and not saved
  const kept = state.cardFields?.id === card.card_id && state.cardFields.note.isConnected && !$("modal").hidden ? state.cardFields : null;
  const box = $("modal-box"); box.className = ""; box.replaceChildren();
  let face = "front";
  const picture = card.has_image ? image(card, "big") : h("div", { class: "muted" }, buildCopy("No image in the card data.", "Kein Bild in den Kartendaten."));
  const left = h("div", {}, picture, card.has_back ? h("div", { class: "actions" }, h("button", { type: "button", onclick: () => { face = face === "front" ? "back" : "front"; picture.src = cardImageUrl(card, face); } }, buildCopy("Back / front", "Rückseite / Vorderseite"))) : null);
  const note = h("textarea", { placeholder: buildCopy("Your note for this card", "Deine Notiz zur Karte") }); note.value = card.note;
  const saveMark = (change) => markQueue = markQueue.then(async () => {
    const mark = { favorite: card.favorite, excluded: card.excluded, note: card.note, ...change };
    try { await api(`/api/cards/${encodeURIComponent(card.card_id)}/mark`, "PUT", mark); Object.assign(card, mark); renderPool(); if (state.modalCardId === card.card_id) openCard(card, initialSwapMode); }
    catch (error) { StudioUI.fail(buildError(error)); }
    finally { if (card.noteSaving === change.note) delete card.noteSaving; }
  });
  const saveNote = () => { card.noteSaving = note.value; saveMark({ note: note.value }); };
  const labelInput = h("input", { type: "text", id: "card-labels", placeholder: buildCopy("Archetype labels, separated by commas", "Archetyp-Marken, mit Komma getrennt"), maxlength: "400" }); labelInput.value = card.labels.join(", ");
  const saveLabels = async () => {
    const typed = card.labelsSaving = labelInput.value;
    try {
      const done = await api(`/api/cards/${encodeURIComponent(card.card_id)}/labels`, "PUT", { labels: labelList(labelInput.value) });
      card.labels = done.labels; labelInput.value = done.labels.join(", "); renderLabelFilter(); renderPool(); if (state.modalCardId === card.card_id) openCard(card, initialSwapMode);
    } catch (error) { StudioUI.fail(buildError(error)); }
    finally { if (card.labelsSaving === typed) delete card.labelsSaving; }
  };
  if (kept && kept.note.value !== kept.noteWas) note.value = kept.note.value;
  if (kept && kept.labelInput.value !== kept.labelsWas) labelInput.value = kept.labelInput.value;
  state.cardFields = { id: card.card_id, card, note, noteWas: card.note, labelInput, labelsWas: card.labels.join(", ") };
  const count = qty(card.card_id);
  const frequencies = h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Source decks", "Quelldecks")), h("th", { class: "num" }, buildCopy("with card", "mit Karte")), h("th", { class: "num" }, "Decks"), h("th", { class: "num" }, buildCopy("Share", "Anteil")))),
    h("tbody", {}, visibleCohortEntries(state.cohorts).map(([key]) => { const f = freq(card, key); return h("tr", { class: f.total < state.small ? "low" : "" }, h("td", {}, cohortName(key)), h("td", { class: "num" }, f.hits === null ? buildCopy("unknown", "unbekannt") : buildNum(f.hits, 0)), h("td", { class: "num" }, buildNum(f.total, 0)), h("td", { class: "num" }, f.hits !== null && f.total ? buildPct(f.share, 1) : buildCopy("unknown", "unbekannt"))); }))));
  const ratingDetailBox = (() => {
    const rated = typeof ratingForCard === "function" ? ratingForCard(card) : card;
    const summary = typeof ratingSummaryText === "function" ? ratingSummaryText(card) : "";
    if (!rated || rated.rating_h == null) {
      return summary ? h("p", { class: "note" }, summary) : null;
    }
    const roleMap = {
      ramp: buildCopy("Ramp", "Beschleunigung"),
      fixing: buildCopy("Color fixing", "Farbquelle"),
      land: "Land",
      kartenvorteil: buildCopy("Card advantage", "Kartenvorteil"),
      suche: buildCopy("Tutor", "Suche"),
      entfernung: buildCopy("Removal", "Entfernung"),
      massenentfernung: buildCopy("Board wipe", "Massenentfernung"),
      konter: buildCopy("Counterspell", "Konter"),
      schutz: buildCopy("Protection", "Schutz"),
      bounce: buildCopy("Bounce", "Zurück auf die Hand"),
      landfall: "Landfall",
      planeswalker: "Planeswalker",
      motor: buildCopy("Engine", "Motor"),
      token: buildCopy("Tokens", "Spielsteine"),
      abschluss: buildCopy("Finisher", "Abschluss"),
      rueckholung: buildCopy("Recursion", "Rückholung"),
      stoerung: buildCopy("Disruption", "Störung"),
      koerper: buildCopy("Body without role", "Kreatur ohne Aufgabe"),
      sonstiges: buildCopy("Other", "Sonstiges"),
    };
    const roleText = (key) => (key ? (roleMap[key] || key) : "");
    const header = `${rated.rating_tier ? rated.rating_tier + " · " : ""}${summary || (buildCopy("Card rating (model judgement)", "Kartenbewertung (Modellurteil)") + " " + rated.rating_h)}`;
    const roleLine = rated.rating_role
      ? `${buildCopy("Role", "Aufgabe")}: ${roleText(rated.rating_role)}${rated.rating_second_role ? ` · ${buildCopy("Second role", "Zweitaufgabe")}: ${roleText(rated.rating_second_role)}` : ""}`
      : "";
    let partsNode = null;
    if (Array.isArray(rated.rating_parts) && rated.rating_parts.length === 5) {
      const labels = state.ratingPartLabels && state.ratingPartLabels[rated.rating_role];
      partsNode = h("div", { class: "parts" },
        h("div", { class: "note" }, buildCopy("Sub-marks (0–4)", "Teilnoten (0 bis 4)")),
        ...rated.rating_parts.map((mark, index) => {
          const label = labels && labels[index] ? buildCopy(labels[index].en, labels[index].de) : `T${index + 1}`;
          const formatted = buildNum(mark, mark % 1 ? 1 : 0);
          return h("div", { class: "part-row" },
            h("span", { class: "part-label" }, label),
            h("meter", { class: "part-meter", min: "0", max: "4", value: String(mark), "aria-label": `${label}: ${formatted} / 4` }),
            h("span", { class: "part-val" }, `${formatted}/4`));
        }));
    }
    return h("div", { class: "card-rating-detail", id: "card-rating-detail" },
      h("p", { class: "note" }, h("b", {}, header)),
      roleLine ? h("p", { class: "note" }, roleLine) : null,
      rated.rating_reason ? h("p", { class: "note" }, rated.rating_reason) : null,
      partsNode);
  })();
  const swapBox = h("div", { id: "swap-helper-box" });
  const duelBox = h("div", { id: "card-duel-box" });
  const trendBox = h("div", { id: "card-trend-box" });
  const strengthBox = h("div", { id: "card-strength-box" });
  // WP-6 (T2): "Kartenverständnis (Modellurteil)" with the single ratings; the server shows it only for Chulane
  const understandingBox = h("div", { id: "card-understanding-box" });
  const understandingV4Box = h("div", { id: "card-understanding-v4-box" });
  const extra = h("div", {}, h("p", { class: "muted" }, buildCopy("Loading usage data.", "Lädt Nutzungsdaten.")));
  const right = h("div", {},
    h("h2", {}, card.name, " ", tierMark(card)), h("div", {}, mana(card.mana_cost), " ", h("span", { class: "muted" }, card.type_line), card.power !== null ? ` · ${card.power}/${card.toughness}` : ""),
    h("p", { class: "pre-line" }, card.text),
    card.roles.length ? h("p", {}, card.roles.map((role) => h("span", { class: "chip chip-static mr-1" }, roleName(role)))) : null,
    h("p", { class: "note" }, collectionNote(card) + `${buildCopy(" · Card data: ", " · Kartendaten: ")}${card.fact_source === "scryfall" ? "Scryfall" : buildCopy("your spreadsheet", "deine Tabelle")}` + (card.edhrec_rank ? `${buildCopy(" · EDHREC rank ", " · EDHREC-Rang ")}${buildNum(card.edhrec_rank, 0)}` : "") + (card.game_changer ? " · Game Changer" : "") + ` · Simulator: ${buildSimStatus(card.sim_status)}`),
    ratingDetailBox,
    unownedReasonsText(card) ? h("p", { class: "note" }, buildCopy("Purchase selection: ", "Zukauf-Auswahl: "), card.selected_by.map((key) => h("span", { class: "chip chip-static mr-1" }, UNOWNED_REASON_LABELS[key] || key))) : null,
    allocationDetail(h, card),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "primary", disabled: count >= maxCopies(card), onclick: () => { add(card); openCard(card); } }, buildCopy("Add to deck", "Ins Deck aufnehmen")),
      count ? h("button", { type: "button", onclick: () => { remove(card); openCard(card); } }, buildCopy(`Remove from deck (${buildNum(count, 0)})`, `Aus dem Deck entfernen (${buildNum(count, 0)})`)) : null,
      h("button", { type: "button", onclick: () => saveMark({ favorite: !card.favorite }) }, card.favorite ? buildCopy("★ Favorite", "★ Favorit") : buildCopy("☆ Favorite", "☆ Favorit")),
      h("button", { type: "button", onclick: () => saveMark({ excluded: !card.excluded }) }, card.excluded ? buildCopy("Remove exclusion", "Ausschluss aufheben") : buildCopy("Exclude", "Ausschließen")),
      h("button", { type: "button", onclick: closeModal }, buildCopy("Close", "Schließen"))),
    note, h("div", { class: "actions" }, h("button", { type: "button", onclick: saveNote }, buildCopy("Save note", "Notiz speichern"))),
    swapBox,
    duelBox,
    h("h3", {}, buildCopy("Archetype labels", "Archetyp-Marken")),
    card.labels.length ? h("p", { id: "card-label-chips" }, card.labels.map((name) => h("span", { class: "chip chip-static mr-1" }, name))) : h("p", { class: "muted" }, buildCopy("No labels. Labels organize your cards and never count as a rating.", "Keine Marken. Sie ordnen deine Karten und zählen nicht als Wertung.")),
    h("div", { class: "actions" }, labelInput, h("button", { type: "button", id: "card-labels-save", onclick: saveLabels }, buildCopy("Save labels", "Marken speichern"))),
    h("h3", {}, buildCopy("Usage in source decks", "Verwendung in Quelldecks")), frequencies, h("p", { class: "note" }, buildCopy("Yellow: cohort with fewer than 30 decks.", "Gelb: Kohorte mit weniger als 30 Decks.")),
    h("p", {}, h("a", { href: `decks.html?commander=${encodeURIComponent(COMMANDER)}&must=${encodeURIComponent(card.name)}`, class: "chip" }, buildCopy("Open source decks with this card in the Deck browser →", "Quelldecks mit dieser Karte im Deck-Browser öffnen →"))),
    trendBox,
    card.universe && activeScope() ? h("p", { class: "note" }, `In ${activeScope().label}: ${card.universe.filter_card ? "Universe filter card (included by definition in every deck of the subset, without a count)" : card.universe.matched ? `${buildNum(card.universe.hits, 0)}/${buildNum(card.universe.denominator, 0)} decks (usage count, not strength)` : card.universe.reason === "UNIVERSE_EMPTY" ? "unknown (the deck universe is empty)" : "unknown (no deck in the universe names this card under a known name)"}`) : null,
    card.universe && state.universeInfo && state.universeInfo.subset_note ? h("p", { class: "note" }, buildServerText(state.universeInfo.subset_note)) : null, strengthBox, understandingV4Box, understandingBox, extra);
  box.append(left, right); $("modal").hidden = false;
  if (!state.commanderIds.includes(card.card_id) && !card.basic) renderSwapBox(swapBox, card, initialSwapMode);
  if (!state.commanderIds.includes(card.card_id) && !card.basic) renderDuelBox(duelBox, card, {
    h, api, fail: error => StudioUI.fail(buildError(error)), roleName, commander: COMMANDER,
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
      parts.push(h("h3", {}, buildCopy("Used in saved variants", "In gespeicherten Varianten verwendet")),
        h("p", {}, detail.used_in.map((u) => `${u.name} (${u.branch})`).join(" · ")));
    }
    if (state.universe || state.subset) {
      try {
        const co = await api(`/api/cards/${encodeURIComponent(card.card_id)}/cooccurrence?limit=25&commander=${encodeURIComponent(COMMANDER)}` + (state.universe ? `&profile=${encodeURIComponent(state.universe)}` : "") + state.subsetNames.map((name) => `&must_contain=${encodeURIComponent(name)}`).join(""));
        if (co.decks_with_card === null) {
          parts.push(h("h3", {}, `Played together in deck universe ${co.profile || buildCopy("all decks", "alle Decks")}`), h("p", { class: "muted" }, "unknown: the card does not appear in the deck universe"));
        } else {
          const smallCo = co.decks_with_card < state.small;
          parts.push(h("h3", {}, `Played together in deck universe ${co.profile || buildCopy("all decks", "alle Decks")} (denominator: ${buildNum(co.decks_with_card, 0)} decks with this card, ${co.subset_note ? "Subset" : "Deck universe"}: ${buildNum(co.denominator, 0)} decks) `, smallCo ? h("span", { class: "pill low" }, `Small sample (< ${buildNum(state.small, 0)} decks)`) : null),
            h("div", { class: "table-wrap" }, h("table", {},
              h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Card", "Karte")), h("th", { class: "num" }, buildCopy("together / with card", "gemeinsam / mit Karte")), h("th", { class: "num" }, buildCopy("Share", "Anteil")), h("th", { class: "num" }, "Lift"), h("th", {}, buildCopy("Combo partner", "Kombopartner")))),
              h("tbody", {}, co.pairs.map((pair) => h("tr", { class: smallCo ? "low" : "" },
                h("td", {}, pair.card_name),
                h("td", { class: "num" }, `${buildNum(pair.decks_together, 0)}/${buildNum(co.decks_with_card, 0)}`),
                h("td", { class: "num" }, `${buildNum(100 * pair.decks_together / co.decks_with_card, 1)} %`),
                h("td", { class: "num" }, pair.lift === null ? buildCopy("unknown", "unbekannt") : buildNum(pair.lift, 2)),
                h("td", {}, pair.combo_partner ? buildCopy("yes (Spellbook combo)", "ja (Spellbook-Kombo)") : "–")))))),
            h("p", { class: "note" }, "Counts only, within the selected deck universe. Lift is the share among decks with this card divided by the share across the entire universe. Above 1 means they are played together disproportionately often. Combo partners are both listed in the same Spellbook combo. " + buildCopy(StudioUI.comboNote.en, StudioUI.comboNote.de) + (co.excluded_no_date ? ` ${buildNum(co.excluded_no_date, 0)} Decks without timestamps are excluded by the date filter.` : "")),
            ...(co.subset_note ? [h("p", { class: "note" }, `${buildServerText(co.subset_note)}. The denominator ${buildNum(co.denominator, 0)} is this subset, not all decks for the commander.${co.filter_card ? " This is a filter card: it appears in every deck of the subset." : ""}`)] : []));
        }
      } catch (error) { parts.push(h("p", { class: "muted" }, buildCopy("Could not read deck-universe co-occurrence: ", "Gemeinsames Vorkommen im Deck-Universum konnte nicht gelesen werden: ") + buildError(error))); }
    }
    if (!state.universe && !state.subset && detail.cooccurrence && detail.cooccurrence.cards && detail.cooccurrence.cards.length) {
      const co = detail.cooccurrence;
      const smallCo = co.card_decks < state.small;
      const coRows = co.cards.filter((item) => {
        const other = state.byId.get(item.card_id);
        return !state.commanderIds.includes(item.card_id) && (!other || !other.basic);
      });
      parts.push(h("h3", {}, `Played together in source decks (${cohortName(co.cohort)}, denominator: ${buildNum(co.card_decks, 0)} decks with this card) `, smallCo ? h("span", { class: "pill low" }, `Small sample (< ${buildNum(state.small, 0)} decks)`) : null),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Card in your collection (excluding basic lands)", "Karte aus deiner Sammlung (ohne Standardländer)")), h("th", { class: "num" }, buildCopy("together / denominator", "gemeinsam / Nenner")), h("th", { class: "num" }, buildCopy("Share", "Anteil")), h("th", { class: "num" }, "Lift"), h("th", {}, buildCopy("Combo partner", "Kombopartner")), h("th", {}, ""))),
          h("tbody", {}, coRows.map((item) => {
            const other = state.byId.get(item.card_id);
            const liftVal = item.lift === null || item.lift === undefined ? buildCopy("unknown", "unbekannt") : buildNum(item.lift, 2);
            return h("tr", { class: smallCo ? "low" : "" },
              h("td", { class: "name", onclick: () => { if (other) openCard(other); } }, item.name),
              h("td", { class: "num" }, `${buildNum(item.both_hits, 0)}/${buildNum(item.card_decks, 0)}`),
              h("td", { class: "num" }, `${buildNum(100 * item.share, 1)} %`),
              h("td", { class: "num" }, liftVal),
              h("td", {}, item.combo_partner ? buildCopy("yes (Spellbook)", "ja (Spellbook)") : "–"),
              h("td", {}, other && !qty(other.card_id) && maxCopies(other) > 0 ? h("button", { class: "small", type: "button", onclick: () => { add(other); openCard(card); } }, "+") : null));
          })))),
        h("p", { class: "note" }, "Counts only, within the source decks in this cohort. Lift is the share with this card divided by the cohort share. Combo partners are from the Spellbook list. " + buildCopy(StudioUI.comboNote.en, StudioUI.comboNote.de)));
    }
    if (detail.neutral_boards && detail.neutral_boards.sections && detail.neutral_boards.sections.length) {
      const nb = detail.neutral_boards;
      parts.push(h("h3", {}, buildCopy("Neutral non-mainboard sections (batch sources)", "Neutrale Bereiche außerhalb des Hauptdecks (Batch-Quellen)")),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Section", "Bereich")), h("th", { class: "num" }, buildCopy("Sources with card / sources with section", "Quellen mit Karte / Quellen mit Bereich")), h("th", { class: "num" }, buildCopy("Batch total", "Gesamt im Batch")), h("th", { class: "num" }, buildCopy("Share within section", "Anteil im Bereich")))),
          h("tbody", {}, nb.sections.map((sec) => h("tr", {},
            h("td", {}, sec.section),
            h("td", { class: "num" }, `${buildNum(sec.hits, 0)}/${buildNum(sec.section_sources, 0)}`),
            h("td", { class: "num" }, buildNum(sec.batch_sources, 0)),
            h("td", { class: "num" }, `${buildNum(100 * sec.share_of_section, 1)} %`)))))),
        h("p", { class: "note" }, "Neutral categories supplied by deck authors (maybeboard = under consideration, cuts = set aside by the author). They are not a negative rating and never mix with mainboard frequencies."));
    }
    if (detail.simulations && detail.simulations.length) {
      parts.push(h("h3", {}, buildCopy("Simulation results", "Simulationsergebnisse")),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Pod (Pin)"), h("th", { class: "num" }, buildCopy("Games offered", "Partien mit der Karte")), h("th", { class: "num" }, buildCopy("Games cast", "Partien mit Cast")), h("th", { class: "num" }, buildCopy("uncast", "nicht gecastet")), h("th", { class: "num" }, buildCopy("First cast round (censored, n/N)", "Erste Cast-Runde (zensiert, n/N)")), h("th", {}, buildCopy("Time in hand", "Zeit auf der Hand")))),
          h("tbody", {}, detail.simulations.map((s) => h("tr", {},
            h("td", {}, `${s.pod} (${s.engine_pin})`),
            h("td", { class: "num" }, `${buildNum(s.games_offered, 0)}/${buildNum(s.games_completed, 0)}`),
            h("td", { class: "num" }, `${buildNum(s.games_cast_after_offer, 0)}/${buildNum(s.games_offered, 0)}`),
            h("td", { class: "num" }, buildNum(s.games_rotted, 0)),
            h("td", { class: "num" }, StudioUI.withWorkspacePresentation(() => formatCensoredFirstCastRound(s, buildCopy(true, false)))),
            h("td", { class: "muted" }, s.hand_dwell_status === "UNKNOWN" ? buildCopy("unknown (not measured)", "unbekannt (nicht gemessen)") : s.hand_dwell_status)))))));
    }
    parts.push(h("h3", {}, buildCopy("Usage by source", "Nutzung nach Quelle")),
      usageObservations(detail.observations));
    if (detail.playgroup) {
      const pg = detail.playgroup;
      const retrieved = typeof pg.retrieved_at_utc === "string" && pg.retrieved_at_utc.trim()
        ? pg.retrieved_at_utc : buildCopy("unknown", "unbekannt");
      const disclosure = pg.disclosure && pg.disclosure !== "Live-Korrelation (Playgroup.gg), keine kausale Kartenstärke."
        ? pg.disclosure : buildCopy("Observed association, not causal card strength.",
          "Beobachteter Zusammenhang, keine kausale Kartenstärke.");
      const unknown = buildCopy("unknown", "unbekannt");
      const validRate = value => Number.isFinite(value) && value >= 0 && value <= 100;
      const rate = value => validRate(value) ? usageValue(value) + " %" : unknown;
      const sampledRate = (value, n) => {
        if (n === 0) return unknown + " (n=0)";
        if (!validRate(value) || (n != null && (!Number.isSafeInteger(n) || n < 0))) return unknown;
        return `${rate(value)} (n=${n == null ? "?" : buildNum(n, 0)})`;
      };
      const pp = value => `${value > 0 ? "+" : ""}${usageValue(value === 0 ? 0 : value)} pp`;
      const {observed_winrate_gap_pp: gap, ci_95_lower_pp: low, ci_95_upper_pp: high} = pg;
      const interval = Number.isFinite(low) && Number.isFinite(high) && low <= high
        ? `[${pp(low)}; ${pp(high)}]` : unknown;
      const pgRows = [];
      pgRows.push(
        h("tr", {}, h("td", {}, buildCopy("Live inclusion", "Aufnahme in realen Partien")), h("td", { class: "num" }, rate(pg.live_inclusion_pct))),
        h("tr", {}, h("td", {}, buildCopy("Times brought", "Mitgebracht")), h("td", { class: "num" }, Number.isSafeInteger(pg.times_brought) && pg.times_brought >= 0 ? buildNum(pg.times_brought, 0) : buildCopy("unknown", "unbekannt"))),
        h("tr", {}, h("td", {}, buildCopy("Decks running this card", "Decks mit Karte")), h("td", { class: "num" }, Number.isSafeInteger(pg.decks_running) && pg.decks_running >= 0 ? buildNum(pg.decks_running, 0) : buildCopy("unknown", "unbekannt"))),
        h("tr", {}, h("td", {}, buildCopy("Median cast turn", "Median der Cast-Runde")), h("td", { class: "num" }, Number.isFinite(pg.median_cast_turn) && pg.median_cast_turn >= 0 ? `T${usageValue(pg.median_cast_turn)}` : unknown)),
        h("tr", {}, h("td", {}, buildCopy("Drawn to played", "Gezogen bis gespielt")), h("td", { class: "num" }, rate(pg.drawn_to_played_pct))),
        h("tr", {}, h("td", {}, buildCopy("Win rate when cast", "Siegrate beim Cast")), h("td", { class: "num" }, sampledRate(pg.winrate_when_cast_pct, pg.winrate_when_cast_n))),
        h("tr", {}, h("td", {}, buildCopy("Win rate when in library", "Siegrate in der Bibliothek")), h("td", { class: "num" }, sampledRate(pg.winrate_when_in_library_pct, pg.winrate_when_in_library_n))),
        h("tr", {}, h("td", {}, buildCopy("Observed win rate difference", "Beobachteter Unterschied der Siegrate")), h("td", { class: "num" }, Number.isFinite(gap) && Math.abs(gap) <= 100 ? pp(gap) : unknown)),
        h("tr", {}, h("td", {}, buildCopy("95% confidence interval", "95-%-Konfidenzintervall")), h("td", { class: "num" }, interval)),
        h("tr", {}, h("td", {}, buildCopy("Conservative estimate", "Konservative Schätzung")), h("td", { class: "num" }, pg.conservative_ranking_indicator || buildCopy("unknown", "unbekannt"))),
      );
      if (pg.quality_warnings && pg.quality_warnings.length) {
        pgRows.push(h("tr", { class: "low" }, h("td", {}, buildCopy("Quality notes", "Qualitätshinweise")), h("td", { class: "num" }, pg.quality_warnings.map(playgroupWarningText).join(" · "))));
      }
      parts.push(
        h("h3", {}, `Playgroup Card Atlas (${pg.attribution || "Playgroup.gg, CC BY 4.0"})`),
        h("p", { class: "note" }, buildCopy("Multiplayer · Retrieved: ", "Mehrspieler · Abruf: ") + retrieved),
        h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {}, pgRows))),
        h("p", { class: "note" }, disclosure)
      );
    }
    extra.replaceChildren(...parts);
  } catch (error) { extra.replaceChildren(h("p", { class: "muted" }, buildCopy("Could not read additional data: ", "Zusätzliche Daten konnten nicht gelesen werden: ") + buildError(error))); }
}
function _strengthStatusText(c) {
  if (c.status === "PRESENT") return buildCopy("available", "vorhanden");
  if (c.status === "ZERO_COUNT") return buildCopy("counted 0 of N (ZERO_COUNT)", "gezählt 0 von N (ZERO_COUNT)");
  if (c.status === "NOT_COLLECTED") return buildCopy("not collected", "nicht erhoben");
  if (c.status === "NOT_RANKED") return buildCopy("Not indexed", "Nicht im Index");
  if (c.status === "FILTER_CARD") return buildCopy("Filter card", "Filterkarte");
  if (c.status === "NO_VALUE") return c.reason ? `${buildCopy("no value (", "kein Wert (")}${c.reason})` : buildCopy("no value", "kein Wert");
  return c.status || buildCopy("unknown", "unbekannt");
}
// Only built-in component labels are localized. Unknown source wording remains evidence, not UI copy.
const BUILD_STRENGTH_LABELS = {
  commander_inclusion: "Commander inclusion (EDHREC)",
  bracket_inclusion: "Bracket inclusion (EDHREC)",
  deck_universe: "Decklist universe (counted)",
  corpus_tuned: "Tuned corpus (Brackets 4 and 5, counted)",
  corpus_log_lift: "Corpus lift over all decks (damped)",
  corpus_bracket_slope: "Corpus bracket trend (4–5 vs. 2, damped)",
  synergy: "Synergy (EDHREC)",
  tournament: "Tournament (EDHTop16 and corpus Bracket 5)",
  tournament_lists: "Commander tournament lists (TopDeck)",
  edhrec_theme_reach: "EDHREC theme reach (maximum)",
  global_inclusion: "Overall inclusion (EDHREC)",
  combos: "Combos (EDHREC, for this commander)",
  playgroup_observed: "Observed win-rate association (Playgroup)",
};
async function showStrengthBreakdown(into, card) {
  const isStale = (strengthRef) =>
    !into.isConnected
    || ($("modal") && $("modal").hidden)
    || state.modalCardId !== card.card_id
    || (strengthRef && state.strength !== strengthRef);
  if (!state.strength) {
    into.replaceChildren(h("h3", {}, buildCopy("Usage index (v3)", "Nutzungsindex (v3)")), h("p", { class: "muted" }, buildCopy("Loading signals …", "Lädt Signale …")));
    await loadStrength();
    if (isStale(null)) return;
  }
  const strengthRef = state.strength;
  let st = strengthRef && strengthRef.map ? strengthRef.map.get(card.card_id) : null;
  if (st && !Array.isArray(st.components)) {
    into.replaceChildren(h("h3", {}, buildCopy("Usage index (v3)", "Nutzungsindex (v3)")), h("p", { class: "muted" }, buildCopy("Loading signals …", "Lädt Signale …")));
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
      into.replaceChildren(h("h3", {}, buildCopy("Usage index (v3)", "Nutzungsindex (v3)")), h("p", { class: "muted" }, buildCopy("Could not read signals: ", "Signale konnten nicht geladen werden: ") + buildError(error)));
      return;
    }
    if (isStale(strengthRef)) return;
  }
  if (!st) {
    into.replaceChildren(h("h3", {}, buildCopy("Usage index (v3)", "Nutzungsindex (v3)")), h("p", { class: "muted" }, buildCopy("No usage index loaded for this card.", "Kein Nutzungsindex für diese Karte geladen.")));
    return;
  }
  const nodes = [h("h3", {}, buildCopy("Usage index (v3 · not a card rating)", "Nutzungsindex (v3 · kein Kartenurteil)"))];
  const idxText = usageLabel(st);
  const covText = st.coverage !== null && st.coverage !== undefined ? `${buildNum(100 * st.coverage, 0)} %` : "–";
  const confText = st.confidence !== null && st.confidence !== undefined ? `${st.confidence_level || ""} (${buildNum(st.confidence, 2)})` : "–";
  nodes.push(h("p", {},
    `Index: ${idxText}${buildCopy(" · Coverage ", " · Datenlage ")}${covText}${buildCopy(" · Confidence ", " · Konfidenz ")}${confText}`));
  const rankEntries = st.role_ranks ? Object.entries(st.role_ranks) : [];
  if (rankEntries.length) {
    nodes.push(h("p", {}, buildCopy("Usage rank within role: ", "Nutzungsrang in der Funktion: "),
      ...rankEntries.map(([r, info]) => h("span", { class: "chip chip-static mr-1" }, `${roleName(r)}: #${buildNum(info.rank, 0)}/${buildNum(info.total, 0)}`))));
  }
  const comps = st.components || [];
  if (comps.length) {
    nodes.push(h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Signal"), h("th", { class: "num" }, buildCopy("Numerator / denominator", "Zähler/Nenner")), h("th", { class: "num" }, buildCopy("Raw value", "Rohwert")), h("th", { class: "num" }, buildCopy("Scaled signal (0–100)", "Skaliertes Signal (0–100)")), h("th", { class: "num" }, buildCopy("Weight (effective)", "Gewicht (wirksam)")), h("th", {}, "Status"))),
      h("tbody", {}, comps.map((c) => {
        const countStr = c.denominator ? (c.numerator === null || c.numerator === undefined ? `n = ${buildNum(c.denominator, 0)}` : `${buildNum(c.numerator, 0)}/${buildNum(c.denominator, 0)}`) : "–";
        const rawStr = c.value === null || c.value === undefined ? buildCopy("unknown", "unbekannt") : buildNumSig(c.value, 4);
        const scoreStr = c.percentile === null || c.percentile === undefined ? "–" : `${buildNum(100 * c.percentile, 1)}`;
        return h("tr", {},
          h("td", { title: c.signal || "" }, buildCopy(Object.hasOwn(BUILD_STRENGTH_LABELS, c.component) ? BUILD_STRENGTH_LABELS[c.component] : c.label || c.component, c.label || c.component)),
          h("td", { class: "num" }, countStr),
          h("td", { class: "num" }, rawStr),
          h("td", { class: "num" }, scoreStr),
          h("td", { class: "num" }, c.weight == null ? "–" : buildNumFlex(c.weight)),
          h("td", {}, _strengthStatusText(c)));
      })))));
  }
  nodes.push(h("p", { class: "note" }, buildCopy("Estimate from usage signals, not a win rate. Your marks (favorites, exclusions, notes) and simulations have zero weight.", "Schätzung aus Nutzungssignalen (keine Siegrate). Eigene Markierungen (Favorit/Ausschluss/Notiz) und Simulationen zählen mit Gewicht 0 / gar nicht.")));
  into.replaceChildren(...nodes);
}

// ---------- Nutzungsindex for the sort (the tier page's function, never a copy of its scoring) ----------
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
      if (state.sortKey === "strength") toast(buildCopy("Usage index loaded (not a card rating).", "Nutzungsindex geladen (kein Kartenurteil)."));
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
  const ticket = state.cardTrendTicket = (state.cardTrendTicket || 0) + 1;
  state.cardTrendReq = (async () => {
    try {
      const result = await api("/api/card-trend?" + query);
      if (ticket !== state.cardTrendTicket) return state.cardTrendReq || state.cardTrend; // newer settings
      state.cardTrend = { ...result, map: new Map((result.cards || []).map((item) => [item.card_id, item])) };
      renderPool();
      return state.cardTrend;
    } finally {
      if (ticket === state.cardTrendTicket) {
        state.cardTrendReq = null;
        if (typeof StudioUI.setControlsBusy === "function") StudioUI.setControlsBusy([$("sort")], false);
      }
    }
  })();
  return state.cardTrendReq;
}
function poolReadiness(info, extra, includeUnowned) {
  function valid(row) {
    return row?.available === true && Number.isSafeInteger(row.total) && row.total >= 0
      && Number.isSafeInteger(row.ready) && row.ready >= 0 && row.ready <= row.total;
  }
  // An empty collection proves nothing. An optional, readable empty
  // extension adds no cards, but a requested extension may not be omitted.
  if (!valid(info) || info.total === 0) return "unknown";
  if ((extra != null || includeUnowned) && !valid(extra)) return "unknown";
  return info.ready === info.total && (!extra || extra.ready === extra.total) ? "ready" : "partial";
}
function renderSimReadiness() {
  const info = state.simReadiness, extra = state.simReadinessUnowned;
  const box = $("f-sim"), text = $("f-sim-text"), label = $("f-sim-label");
  if (!box || !text || !label) return;
  const verdict = poolReadiness(info, extra, state.includeUnowned);
  box.disabled = verdict === "unknown";
  if (box.disabled) {
    box.checked = false;
    text.textContent = buildCopy("Simulation-ready (unknown)", "Simulator-bereit (unbekannt)");
    label.title = buildCopy("Pool data is missing, empty or incomplete: simulation readiness is unknown.", "Pool-Daten fehlen, sind leer oder unvollständig: Simulator-Bereitschaft unbekannt.");
    return;
  }
  // Collection and Zukauf cards are counted separately (never one mixed figure, #1648).
  text.textContent = extra
    ? `${buildCopy("Simulation-ready (collection ", "Simulator-bereit (Sammlung ")}${StudioUI.num(info.ready, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(info.total, 0)}${buildCopy(" · outside collection ", " · außerhalb ")}${StudioUI.num(extra.ready, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(extra.total, 0)})`
    : `${buildCopy("Simulation-ready (", "Simulator-bereit (")}${StudioUI.num(info.ready, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(info.total, 0)})`;
  label.title = verdict === "ready"
    ? buildCopy("All cards in the pool are simulation-ready. This filter changes nothing.", "Alle Karten des Pools sind für den Simulator bereit: der Filter ändert nichts.")
    : buildCopy("Some cards do not have complete simulator card data (status from deck_readiness).", "Einige Karten haben keine vollständigen Simulator-Kartendaten (Status laut deck_readiness).");
}
function formatUnownedSelection(sel) {
  if (!sel || typeof sel !== "object") return "";
  const counts = sel.counts || {};
  const parts = [];
  for (const key of ["corpus", "edhrec", "planeswalker", "proliferate", "in_saved_deck", "playstyle"]) {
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
  const head = `${buildCopy("Purchase selection: ", "Zukauf-Auswahl: ")}${StudioUI.num(sel.total || 0, 0)}${buildCopy(" cards", " Karten")}`;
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
    tips.push(`${buildCopy("Deck corpus threshold: at least ", "Korpus-Schwelle: mindestens ")}${StudioUI.num(sel.min_corpus_decks, 0)}/${StudioUI.num(sel.corpus_denominator, 0)}${buildCopy(" decks (", " Decks (")}${StudioUI.num(sel.min_corpus_pct, 0)} %)`);
  }
  if (sel.min_edhrec_denominator) {
    tips.push(`${buildCopy("EDHREC: at least ", "EDHREC: mindestens ")}${StudioUI.num(sel.min_edhrec_denominator, 0)}${buildCopy(" decks", " Decks")}`);
  }
  info.textContent = text;
  info.title = tips.join(" · ");
  info.hidden = !text;
}
// Every card of the pool, collection and Zukauf cards, is ready for the simulator.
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
  const parts = [`${buildCopy("Deck universe ", "Universum ")}${u.profile}${buildCopy(" (version ", " (Version ")}${u.version}): ${StudioUI.num(u.denominator, 0)}${buildCopy(" decks (denominator), as of ", " Decks (Nenner), Stand ")}${u.snapshot_id}`];
  if (u.subset_note) parts.push(buildServerText(u.subset_note));
  if (u.excluded_no_date) parts.push(`${StudioUI.num(u.excluded_no_date, 0)}${buildCopy(" excluded without a timestamp", " ohne Zeitstempel ausgeschlossen")}`);
  if (u.below_min_universe) parts.push(`${buildCopy("below the minimum universe size of ", "unter dem Mindest-Universum ")}${StudioUI.num(u.min_universe, 0)}${buildCopy(": all tiers U", ": alle Stufen U")}`);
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
    ["all", buildCopy("All", "Alle")],
    ["bracket:1", "B1"],
    ["bracket:2", "B2"],
    ["bracket:3", "B3"],
    ["bracket:4", "B4"],
    [b5Key, "B5 (cEDH)"],
    ["tuned", "B4+5 (Tuned)"],
  ];
  bar.replaceChildren(
    h("span", { class: "muted", title: originTip || buildCopy("Declared brackets (self-reported by source decks)", "Erklärte Brackets (Selbstauskunft der Quelldecks)") }, "Bracket:"),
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
  state.confirmedRatingPlayers = pool.rating_players === (state.ratingPlayers || 6)
    ? pool.rating_players : null;
  state.ratingPartLabels = pool.rating_part_labels || {};
  const ratingNotice = $("rating-notice");
  if (ratingNotice) {
    ratingNotice.hidden = !pool.rating_unavailable;
    ratingNotice.textContent = pool.rating_unavailable
      ? buildCopy("Card ratings unavailable: the rating data is missing or damaged. The deck builder works without them.", "Kartenbewertungen nicht verfügbar: Die Daten fehlen oder sind beschädigt. Der Deckbau läuft ohne sie.")
      : "";
  }
  const previous = state.byId || new Map();
  const nextById = new Map(pool.cards.map((card) => [card.card_id, card]));
  for (const id of state.list.keys()) {
    if (!nextById.has(id) && previous.has(id)) {
      // Preserve a draft card that dropped out of the pool, not its obsolete rating.
      nextById.set(id, Object.fromEntries(
        Object.entries(previous.get(id)).filter(([key]) => !key.startsWith("rating_"))
      ));
    }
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
  select.replaceChildren(h("option", { value: "" }, buildCopy("All labels", "alle Marken")), ...names.map((name) => h("option", { value: name }, name)), h("option", { value: "-" }, buildCopy("No label", "ohne Marke")));
  select.value = names.some((name) => name === wanted) || wanted === "-" ? wanted : "";
}
function renderDeckLabels() {
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  const names = deck && deck.labels ? deck.labels : [];
  $("deck-labels").textContent = names.length ? `${buildCopy("Labels: ", "Marken: ")}${names.join(", ")}` : buildCopy("Labels: none", "Marken: keine");
}
// Keep Playgroup quality notes and their counts separate from the card metrics.
// Normalize known sentences for display; unknown notes are shown as recorded.
function playgroupWarningText(text) {
  const brought = /^Brought count discrepancy: Times Brought = (\d+) vs Funnel Brought = (\d+)$/.exec(text);
  if (brought) return `${buildCopy("The source counts differ: “Times Brought” = ", "Abweichende Zählung der Quelle: „Times Brought“ = ")}${StudioUI.num(Number(brought[1]), 0)}${buildCopy(", “Funnel Brought” = ", ", „Funnel Brought“ = ")}${StudioUI.num(Number(brought[2]), 0)}`;
  const curve = /^On-curve calculation discrepancy: reported ([\d.]+)% but (\d+)\/(\d+) = ([\d.]+)%$/.exec(text);
  if (curve) return `${buildCopy("“On-curve” differs: source reports ", "Abweichung bei „On-curve“: Quelle meldet ")}${StudioUI.numFlex(Number(curve[1]), 2)}${buildCopy("%, recalculated as ", " %, nachgerechnet ")}${StudioUI.num(Number(curve[2]), 0)}/${StudioUI.num(Number(curve[3]), 0)} = ${StudioUI.numFlex(Number(curve[4]), 2)} %`;
  return text;
}
function openInputModal({ title, description, placeholder, initialValue = "", multiline = false, submitText = buildCopy("Save", "Speichern"), onSubmit }) {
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
      h("button", { type: "button", onclick: closeModal }, buildCopy("Cancel", "Abbrechen")))
  ));
  $("modal").hidden = false;
  input.focus();
  return { input, statusBox };
}
function editDeckLabels() {
  const deck = state.decks.find((item) => item.deck_id === state.deckId);
  if (!deck) return;
  openInputModal({
    title: buildCopy("Deck archetype labels", "Archetyp-Marken des Decks"),
    description: buildCopy("Separate labels with commas (leave empty to clear them). Labels organize your decks and never count as a rating.", "Mit Komma getrennt (leer löscht sie). Marken ordnen deine Decks und zählen nirgends als Wertung."),
    placeholder: buildCopy("e.g. Combo, Blink, Tokens", "z. B. Combo, Blink, Tokens"),
    initialValue: (deck.labels || []).join(", "),
    submitText: buildCopy("Save labels", "Marken speichern"),
    onSubmit: async (text) => {
      const done = await api(`/api/decks/${encodeURIComponent(deck.deck_id)}/labels`, "PUT", { labels: labelList(text) });
      deck.labels = done.labels; renderDeckLabels(); closeModal();
    },
  });
}
function openNewDeckModal() {
  openInputModal({
    title: buildCopy("Create a new deck", "Neues Deck anlegen"),
    description: `${buildCopy("Creates an empty deck for ", "Legt ein neues leeres Deck für ")}${COMMANDER}${buildCopy(".", " an.")}`,
    placeholder: buildCopy("Name of the new deck", "Name des neuen Decks"),
    initialValue: `${StudioCommander.shortName(COMMANDER)}${buildCopy(" New", " Neu")}`,
    submitText: buildCopy("Create deck", "Deck anlegen"),
    onSubmit: async (name) => {
      const trimmed = (name || "").trim();
      if (!trimmed) { toast(buildCopy("Enter a deck name.", "Bitte einen Decknamen eingeben.")); return; }
      const created = await api("/api/decks", "POST", { name: trimmed.slice(0, 80), commander_card_ids: state.commanderIds });
      closeModal();
      try {
        await loadDecks();
        const target = { deckId: created.deck_id, branch: "main" };
        const opened = await loadBranch(target);
        if (opened) toast(`${buildCopy("Deck “", "Deck „")}${trimmed}${buildCopy("” created.", "“ angelegt.")}`);
        else if (target.dropReason !== "edited") toast(`${buildCopy("Deck “", "Deck „")}${trimmed}${buildCopy("” was created but not opened because another switch took precedence.", "“ angelegt, aber nicht geöffnet — ein anderer Wechsel hatte Vorrang.")}`);
      } catch (error) { fail(error); }
    },
  });
}
function importIssueReason(reason) {
  if (reason === "nicht Commander-legal") return buildCopy("Commander legality not confirmed", "Commander-Legalität nicht bestätigt");
  if (buildCopy(false, true)) return reason;
  if (reason === "nicht in Farbidentität") return "outside color identity";
  if (reason === "ungültige Anzahl") return "invalid quantity";
  if (reason === "leerer Kartenname") return "empty card name";
  if (reason === "Format nicht erkannt") return "unrecognized format";
  if (reason === "als Gruppe gelesen, Anzahl passt nicht") return "read as a group, but the count does not fit";
  const length = /^zu lang \(über (\d+) Zeichen\)$/.exec(reason);
  if (length) return `too long (over ${length[1]} characters)`;
  const quantity = /^ungültige Anzahl \(erlaubt: 1 bis (\d+)\)$/.exec(reason);
  if (quantity) return `invalid quantity (allowed: 1 to ${quantity[1]})`;
  return reason;
}

function openImportDecklistModal() {
  let generation = 0;
  const num = n => StudioUI.num(n, 0);
  const line = n => buildCopy("Line ", "Zeile ") + num(n);
  const { input, statusBox: preview } = openInputModal({
    title: buildCopy("Paste deck list", "Deckliste einfügen"),
    description: buildCopy(
      "Paste text or CSV from Arena, MTGO, Moxfield, Archidekt or Deckstats. Check the list against your collection and your commander’s color identity before replacing the draft.",
      "Füge Text oder CSV aus Arena, MTGO, Moxfield, Archidekt oder Deckstats ein. Prüfe die Liste anhand deiner Sammlung und der Farbidentität deines Commanders, bevor du den Entwurf ersetzt."),
    placeholder: "1 Sol Ring\n1x Eternal Witness (2X2) 145\n...",
    multiline: true,
    submitText: buildCopy("Check list", "Liste prüfen"),
    onSubmit: async (text, statusBox) => {
      const request = ++generation;
      statusBox.replaceChildren();
      if (!text.trim()) { toast(buildCopy("Paste a deck list first.", "Füge zuerst eine Deckliste ein.")); return; }
      const { deckId, branch, baseRevision, changeSeq, draftUpdatedAt, foreignDraftReadSeq } = state;
      const commanders = [...state.commanderIds];
      const epoch = loadSeq;
      const current = () => input.isConnected && !$("modal").hidden && request === generation && input.value === text;
      const draftReady = () => deckId && deckId === state.deckId && branch === state.branch
        && baseRevision !== null && commanders.length > 0 && commanders.length === state.commanderIds.length
        && commanders.every((id, i) => id === state.commanderIds[i])
        && epoch === loadSeq && changeSeq === state.changeSeq && baseRevision === state.baseRevision
        && draftUpdatedAt === state.draftUpdatedAt && !state.needsDraftPut && !state.draftConflict
        && !state.baseStale && !loadFailed && !branchLoading && !committing && !discardingStaleDraft
        && state.tamDraftApply?.load !== epoch && state.foreignDraftPending?.epoch !== epoch
        && foreignDraftReadSeq === state.foreignDraftReadSeq;
      const recheck = () => {
        resetPreview();
        statusBox.replaceChildren(h("p", { role: "alert" },
          buildCopy("Draft changed or not ready. Check the list again once your draft is saved.",
            "Der Entwurf hat sich geändert oder ist noch nicht bereit. Prüfe die Liste erneut, sobald der Entwurf gespeichert ist.")));
      };
      if (!draftReady()) return recheck();
      const parseBody = state.includeUnowned ? { commander: COMMANDER, text, include_unowned: true } : { commander: COMMANDER, text };
      const parsed = await api("/api/decklist-parse", "POST", parseBody)
        .catch(error => { if (current()) throw error; });
      if (!current()) return;
      if (!draftReady()) return recheck();
      const rows = (state.includeUnowned && Array.isArray(parsed?.matched))
        ? parsed.matched
        : parsed?.in_collection;
      const count = (state.includeUnowned && parsed?.summary?.matched_cards !== undefined)
        ? parsed.summary.matched_cards
        : parsed?.summary?.in_collection_cards;
      const side = parsed?.summary?.sideboard_lines_skipped;
      const issues = [parsed?.not_in_collection, parsed?.outside_color_identity, parsed?.unrecognized_lines, parsed?.ambiguous];
      const [missing = [], illegal = [], badLines = [], unclear = []] = issues;
      const agrees = (group, total) => total === undefined || (group.every(m => Number.isSafeInteger(m?.quantity) && m.quantity > 0)
        && group.reduce((sum, m) => sum + m.quantity, 0) === total);
      // useCards replaces the main deck and drops out-of-pool IDs. Never apply a partial or empty receipt.
      const isAllowedUnowned = (row) => Boolean(state.includeUnowned) && row.in_collection === false
        && row.card_id.startsWith("scryfall:") && !state.byId.has(row.card_id);
      const matchesPool = () => Array.isArray(rows) && rows.every(row =>
        typeof row?.card_id === "string" && row.card_id.trim() && !state.commanderIds.includes(row.card_id)
        && typeof row.name === "string" && row.name
        && (state.byId.get(row.card_id)?.name === row.name || isAllowedUnowned(row))
        && Number.isSafeInteger(row.quantity) && row.quantity > 0)
        && new Set(rows.map(row => row.card_id)).size === rows.length
        && Number.isSafeInteger(count) && count === rows.reduce((sum, row) => sum + row.quantity, 0);
      if (!matchesPool() || !Number.isSafeInteger(count + commanders.length)
          || issues.some(group => group !== undefined && !Array.isArray(group))
          || !agrees(missing, parsed.summary.not_in_collection_cards) || !agrees(illegal, parsed.summary.outside_color_identity_cards)
          || (parsed.summary.unrecognized_lines !== undefined && parsed.summary.unrecognized_lines !== badLines.length)
          || (side !== undefined && (!Number.isSafeInteger(side) || side < 0))) {
        statusBox.replaceChildren(h("p", { role: "alert" }, buildCopy(
          "Could not verify the list against the card pool. Draft unchanged.",
          "Die Liste ließ sich nicht mit dem Kartenpool abgleichen. Der Entwurf bleibt unverändert.")));
        return;
      }
      // Parsing combines repeated names, but the draft API accepts at most 99 per card.
      const overflow = rows.find(row => row.quantity > 99);
      if (overflow) {
        statusBox.replaceChildren(h("p", { role: "alert" }, `${overflow.name}: ${num(overflow.quantity)}. `, buildCopy(
          "A draft can store at most 99 copies per card. Draft unchanged.",
          "Ein Entwurf kann höchstens 99 Exemplare pro Karte speichern. Der Entwurf bleibt unverändert.")));
        return;
      }
      // One entry per rejected row, even when it requested several copies.
      // An ignored annotation on a matched row does not make it a skipped row.
      const skipped = side !== undefined && issues.every(Array.isArray)
        ? issues.reduce((total, group) => total + group.length, side) : null;
      const before = state.list ? deckTotal() : null;
      const after = count + commanders.length;
      const format = parsed.detected_format === "plain" ? buildCopy("Plain text", "Text")
        : parsed.detected_format?.toUpperCase() || buildCopy("Unknown format", "Format unbekannt");
      // Inventory reports a lower bound, not an exact ownership count.
      const copyWarnings = [];
      for (const {name, quantity, available, in_collection} of rows) {
        const requested = `${name}: ${num(quantity)}${buildCopy(" requested", " angefordert")}`;
        if (in_collection === false) {
          copyWarnings.push(requested + buildCopy("; not in collection (purchase candidate).", "; nicht in der Sammlung (Zukauf)."));
        } else if (!Number.isSafeInteger(available) || available < 0) {
          copyWarnings.push(requested + buildCopy("; available copies unknown.", "; Verfügbarkeit unbekannt."));
        } else if (available < quantity) {
          copyWarnings.push(`${requested}; ${num(available)}${buildCopy(" confirmed available, ", " nachweislich frei, ")}${num(quantity - available)}${buildCopy(" unconfirmed.", " unbestätigt.")}`);
        }
      }
      const applyImport = () => {
        if (!current()) return;
        if (!draftReady() || !matchesPool() || !count) return recheck();
        ++generation;
        if (state.includeUnowned) {
          for (const row of rows) {
            if (isAllowedUnowned(row)) {
              state.byId.set(row.card_id, {
                card_id: row.card_id, oracle_id: row.card_id.slice(9), name: row.name,
                group: "Other", type_line: "", mana_cost: "", mana_value: null,
                power: null, toughness: null,
                owned: 0, available: 0, reserved: 0, in_collection: false, basic: false,
                decks_known: false, note: "", favorite: false, excluded: false,
                fact_source: "scryfall", text: "", labels: [], roles: [], decks: {}, signals: {},
              });
            }
          }
        }
        useCards(rows.map(({ card_id, quantity }) => ({ card_id, quantity, zone: "main" })));
        changed();
        closeModal();
        toast(buildCopy("Draft replaced. Including commander: ", "Entwurf ersetzt. Inkl. Commander: ") + num(after) + " / 100");
      };
      const summary = h("div", {role: "status", tabIndex: -1, class: skipped !== 0 || after !== 100 ? "issue warning" : ""},
        h("b", {}, count
          ? buildCopy("Deck size incl. commander: ", "Deckgröße inkl. Commander: ") + num(before) + " / 100 → " + num(after) + " / 100"
          : buildCopy("No matches. Draft unchanged.", "Keine Treffer. Der Entwurf bleibt unverändert.")),
        h("div", {}, format, buildCopy(" · Copies matched by name: ", " · Zugeordnete Exemplare: "), num(count),
          buildCopy(" · Skipped rows: ", " · Übersprungene Zeilen: "), num(skipped)),
        side ? h("div", {}, buildCopy("Of those, sideboard or other excluded sections: ", "Davon Sideboard oder andere ausgeschlossene Bereiche: "), num(side)) : null,
        count ? h("div", {}, buildCopy("The matches will replace your entire main deck. Your commander stays.",
          "Die Treffer ersetzen dein gesamtes Hauptdeck. Dein Commander bleibt.")) : null);
      statusBox.replaceChildren(...kids(
        summary,
        parsed.german_names_available === false ? h("p", { class: "note" }, buildCopy(
          "German names are unavailable. Use English card names.", "Deutsche Namen sind nicht verfügbar. Verwende englische Kartennamen.")) : null,
        copyWarnings.length ? h("div", {class: "issue warning"},
          h("b", {}, buildCopy("Check availability. Requested quantities will be kept.", "Prüfe die Verfügbarkeit. Die angeforderten Mengen bleiben erhalten.")),
          h("ul", {}, copyWarnings.map(message => h("li", {}, message)))) : null,
        count ? h("details", {},
          h("summary", {}, buildCopy("Matched cards", "Zugeordnete Karten")),
          h("ul", {}, rows.map(m => h("li", {}, `${num(m.quantity)}× ${m.name}`)))) : null,
        illegal.length ? h("details", {},
          h("summary", {}, buildCopy("Color identity or legality", "Farbidentität oder Legalität"), ` (${num(illegal.length)})`),
          h("ul", {}, illegal.map(m => h("li", {}, `${num(m.quantity)}× ${m.name}${m.reason ? " · " + importIssueReason(m.reason) : ""}`)))) : null,
        missing.length ? h("details", {},
          h("summary", {}, buildCopy("No match in your collection", "Kein Treffer in der Sammlung"), ` (${num(missing.length)})`),
          h("ul", {}, missing.map(m => h("li", {}, `${num(m.quantity)}× ${m.name}`
            + (m.status === "Karte unbekannt" ? buildCopy(" · unknown card", " · Karte unbekannt") : ""))))) : null,
        unclear.length ? h("details", {},
          h("summary", {}, buildCopy("Ambiguous names", "Mehrdeutige Namen"), ` (${num(unclear.length)})`),
          h("ul", {}, unclear.map(m => h("li", {}, `${line(m.line)}: ${num(m.quantity)}× ${m.name} · ${m.candidates.map(c => c.name).join(" / ")}`)))) : null,
        badLines.length ? h("details", {},
          h("summary", {}, buildCopy("Unrecognized rows", "Nicht erkannte Zeilen"), ` (${num(badLines.length)})`),
          badLines.length > 15 ? h("p", {class: "note"}, buildCopy("Showing the first 15.", "Hier siehst du die ersten 15.")) : null,
          h("ul", {}, badLines.slice(0, 15).map(b => h("li", {}, `${line(b.line)}: ${b.raw} (${importIssueReason(b.reason)})`)))) : null,
        count ? h("div", { class: "actions" },
          h("button", { type: "button", class: "primary", onclick: applyImport },
            buildCopy("Replace draft with matches only", "Entwurf durch Treffer ersetzen")),
          h("button", { type: "button", onclick: () => { resetPreview(); input.focus(); } }, buildCopy("Edit list", "Liste bearbeiten")),
          h("button", { type: "button", onclick: closeModal }, buildCopy("Cancel", "Abbrechen"))) : null
      ));
      if (count) checkActions?.remove();
      summary.focus();
    },
  });
  // Keep the shared input dialog's Check/Cancel row out of the confirmation step.
  const checkActions = preview.nextElementSibling;
  function resetPreview() {
    ++generation;
    preview.replaceChildren();
    if (checkActions && !checkActions.isConnected) preview.after(checkActions);
  }
  input.addEventListener("input", resetPreview);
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
  const withUnowned = state.includeUnowned || state.relevantPool;
  const playersNum = [4, 5, 6, 7, 8].includes(state.ratingPlayers) ? state.ratingPlayers : 6;
  const query = StudioCommander.query + strengthQuery() + StudioGcBand.scopeQuery(state)
    + (withUnowned ? "&include_unowned=true" : "")
    + (state.relevantPool ? "&relevant_pool=true" : "")
    + (playersNum !== 6 || state.relevantPool ? `&players=${playersNum}` : "");
  // A later click (especially Reset) owns the scope, even when its GET
  // finishes first. Ignore obsolete failures as well as late successes.
  const ticket = state.poolRead = {};
  let pool;
  try { pool = await api("/api/pool?" + query); }
  catch (error) {
    if (ticket !== state.poolRead) return false;
    throw error;
  }
  if (ticket !== state.poolRead) return false;
  applyPool(pool);
  try { localStorage.setItem("studio.universe.profile", state.universe); } catch (error) { /* view setting only */ }
  if ($("cohort")) $("cohort").disabled = Boolean(state.universe) || Boolean(state.gcBand) || (Boolean(state.countedUniverse) && !(state.cohorts.all || 0));
  renderBracketBar();
  renderGcBandBar();
  return true;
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
  state.listGen = (state.listGen || 0) + 1; // a new list, with or without an edit: figures are read again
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
  if (dropped) toast(`${StudioUI.num(dropped, 0)}${buildCopy(" of ", " von ")}${StudioUI.num(mainEntries, 0)}${buildCopy(" cards are outside the pool (collection or purchase selection) and were not added.", " Karten sind nicht im Pool (Sammlung oder Zukauf-Auswahl) und wurden nicht übernommen.")}`);
}
let discardingStaleDraft = false;
function draftDeleteUrl(deckId, branch, expectedUpdatedAt) {
  const base = `/api/decks/${encodeURIComponent(deckId)}/branches/${encodeURIComponent(branch)}/draft`;
  return expectedUpdatedAt ? `${base}?expected_updated_at=${encodeURIComponent(expectedUpdatedAt)}` : base;
}
// The way out when the stored draft itself cannot be loaded: only that draft goes, named by its
// stamp, after a question; the saved revision stays.
async function discardBrokenDraft() {
  const broken = failedTarget?.brokenDraft;
  if (!broken || discardingStaleDraft || committing || branchLoading > 0) return;
  if (!window.confirm(buildCopy("Discard this draft for good? The saved revision stays.", "Diesen Entwurf endgültig verwerfen? Der gespeicherte Stand bleibt."))) return;
  discardingStaleDraft = true;
  try {
    await api(draftDeleteUrl(broken.deckId, broken.branch, broken.updatedAt), "DELETE");
    await loadDecks();
    await loadBranch({ deckId: broken.deckId, branch: broken.branch });
  } finally {
    discardingStaleDraft = false;
  }
}
async function discardStaleDraft() {
  if (discardingStaleDraft) return; // one DELETE per click series
  if (committing) { toast(buildCopy("A save is already in progress. Please wait.", "Speichern läuft schon, bitte warten.")); return; } // the save decides first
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
const UNSENT_TEXT = buildCopy("Unsaved changes could not be saved as a draft. Nothing was switched, so the changes are not lost.", "Ungesicherte Änderungen konnten nicht als Entwurf gesichert werden: nichts gewechselt, damit sie nicht verloren gehen.");
const DEFERRED_TEXT = buildCopy("Loading is still in progress. Your changes will be saved as a draft immediately afterward. Nothing was switched.", "Ladevorgang läuft noch — Änderungen werden direkt danach als Entwurf gesichert; nichts gewechselt.");
const CONFLICT_SWITCH_TEXT = buildCopy("Draft conflict: changes were not saved as a draft. Switching decks or variants is locked until you load the latest revision.", "Entwurfs-Konflikt: Änderungen wurden nicht als Entwurf gesichert. Jeder Deck- und Variantenwechsel bleibt bis „Aktuellen Stand laden“ gesperrt.");
// "Erneut laden": first the open variant's changes are saved as its draft, then the load that
// failed is tried again; with changes that cannot be saved nothing is reloaded.
async function retryLoad() {
  if (committing) { toast(buildCopy("A save is already in progress. Please wait.", "Speichern läuft schon, bitte warten.")); return; }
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
  if (branchLoading === 0 && typeof StudioChulaneDiagnostics !== "undefined"
      && isChulaneDiagnosticsOverview() && chulaneDiagnosticsScope()) renderDeck();
}
function loadRefused(what) {
  if (loadFailed) { toast(`${buildCopy("Load failed. Nothing was ", "Laden fehlgeschlagen: nichts ")}${what}${buildCopy(". Retry loading the variant.", ". Bitte die Variante erneut laden.")}`); return true; }
  if (branchLoading > 0) { toast(`${buildCopy("The variant is still loading. Nothing was ", "Die Variante lädt noch: nichts ")}${what}${buildCopy(". Please wait.", ", bitte kurz warten.")}`); return true; }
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
    loadFailed = true; failedTarget = { deckId, branch: branchName, brokenDraft: error?.brokenDraft || null };
    throw error;
  } finally {
    loadEnded(); // the editor may still be the previous variant: its changes go to its draft
  }
  if (!applied && token === loadSeq) {
    target.dropReason = "edited";
    renderDeckSelects(); // the selects show the variant that stays open
    toast(buildCopy("The list changed while loading. Nothing was switched, and your changes remain in the open variant.", "Während des Ladens wurde die Liste geändert: nicht gewechselt, die Änderungen bleiben in der offenen Variante."));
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
  if (!deck || !deck.branches.length) throw Object.assign(new Error(buildCopy("unknown deck", "unbekanntes Deck")), { detail: buildCopy("Deck or variant not found", "Deck oder Variante nicht gefunden") });
  const branch = deck.branches.find((item) => item.branch === branchName) || deck.branches[0];
  const [revision, draft] = await Promise.all([
    api(`/api/revisions/${encodeURIComponent(branch.revision_id)}`),
    api(`/api/decks/${encodeURIComponent(deckId)}/branches/${encodeURIComponent(branch.branch)}/draft`),
  ]);
  if (token !== loadSeq) return false;
  let cards = draft.draft ? draft.draft.cards : revision.cards;
  const missingMain = () => Array.isArray(cards)
    && cards.some((card) => card?.zone === "main" && !state.byId.has(card.card_id));
  // An explicit retry also loads the purchase pool if an earlier load failed
  // after setting the toggle. That flag describes the selection, not the result.
  if (state.includeUnowned && missingMain()) await loadPool();
  else await ensureUnownedLoadedFor(cards);
  if (token !== loadSeq) return false;
  if (state.changeSeq !== seqAtStart) return false; // edited while loading: those edits are kept
  const baseCards = withCollectionIds(revision.cards);
  cards = withCollectionIds(cards);
  try {
    requireEditableList(cards, baseCards, Boolean(draft.draft));
  } catch (error) {
    // Only a draft that can never load, over a sound revision, may be given up. A card that is
    // merely missing from the loaded pool may be back with the next read: that draft stays.
    if (error.unreadable && draft.draft?.updated_at) {
      try {
        requireEditableList(baseCards, baseCards, false);
        error.brokenDraft = { deckId, branch: branch.branch, updatedAt: draft.draft.updated_at };
      } catch { /* the revision does not load either */ }
    }
    throw error;
  }
  // one step: deck, variant, base and list of the new variant together
  if (state.deckId !== deckId) state.pairedPreset = null;
  state.deckId = deckId;
  state.branch = branch.branch;
  state.engineCheck = null; // a check holds for the list it was run on, never for the one loaded now
  state.baseRevision = branch.revision_id;
  if (typeof StudioDraftReview !== "undefined") StudioDraftReview.bind(state, revision.revision_id, baseCards);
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
    useCards(cards); state.dirty = true;
  } else {
    state.draftUpdatedAt = "";
    useCards(cards); state.dirty = false; state.issues = revision.issues; state.shape = revision.shape; state.deckRoles = revision.roles || {}; state.combos = revision.combos || null;
  }
  bindTamAbilityDeck(draft.draft && draft.draft.base_revision_id !== branch.revision_id ? [] : cards);
  if (typeof StudioChulaneDiagnostics !== "undefined") bindChulaneDiagnosticsList(cards);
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
function requireEditableList(cards, baseCards, isDraft) {
  // Saved revisions and drafts must both round-trip through entries(). A
  // catalog alias is not permission to change the stored local card key.
  const commanderRows = (rows) => (Array.isArray(rows) ? rows : []).filter((card) => card?.zone === "commander");
  const valid = Array.isArray(cards) && cards.every((card) => card
    && typeof card.card_id === "string" && card.card_id.length > 0
    && (card.zone === "main" || card.zone === "commander")
    && Number.isSafeInteger(card.quantity) && card.quantity > 0)
    && new Set(cards.map((card) => JSON.stringify([card.zone, card.card_id]))).size === cards.length;
  const editorCommanders = state.commanderIds.map((card_id) => ({ card_id, zone: "commander", quantity: 1 }));
  const unreadable = !valid || cardsKey(commanderRows(cards)) !== cardsKey(commanderRows(baseCards));
  if (unreadable || !editorCommanders.length || cards.some(card => card.zone === "main" && !state.byId.has(card.card_id))
      || cardsKey(commanderRows(cards)) !== cardsKey(editorCommanders)) {
    const detail = isDraft
      ? buildCopy("The saved draft cannot be loaded without losing cards. Nothing changed in the editor or in the saved draft.", "Der gespeicherte Entwurf lässt sich nicht ohne Kartenverlust laden. Im Editor und im gespeicherten Entwurf wurde nichts geändert.")
      : buildCopy("This revision cannot load without losing cards or changing the commander. Check the card pool and commander, then retry or select another variant. The revision was not changed.", "Dieser Stand lässt sich nicht ohne Kartenverlust oder Commander-Wechsel laden. Prüfe Kartenpool und Commander und lade erneut oder wähle eine andere Variante. Der Stand blieb unverändert.");
    throw Object.assign(new Error(detail), { detail, unsafeList: true, unreadable });
  }
}
// The saved state of `branch` now, from the server; null when the branch does not exist yet.
async function currentBranchRevision(branch, deckId = state.deckId) {
  const fresh = await api("/api/decks");
  const deck = fresh.find((item) => item.deck_id === deckId);
  const row = deck && (deck.branches || []).find((item) => item.branch === branch);
  return row ? row.revision_id : null;
}
const STALE_DRAFT_TEXT = buildCopy("Draft is out of date: its underlying revision changed. Nothing was saved. Save a new variant to keep your work, or reload to discard it.", "Entwurf ist veraltet: der Stand darunter wurde inzwischen geändert. Nichts gespeichert. „Neue Variante“ behält die Arbeit; Neu laden verwirft sie.");
const cardsKey = (cards) => JSON.stringify(cards.map((card) => [card.card_id, card.zone, card.quantity]).sort());
const DRAFT_CHANGED_TEXT = buildCopy("The draft changed in another tab. Nothing was saved. Save a new variant to keep your work, or load the latest revision to take over the stored draft.", "Der Entwurf wurde in einem anderen Tab geändert. Nichts gespeichert. „Neue Variante“ behält die Arbeit; „Aktuellen Stand laden“ übernimmt den gespeicherten Entwurf.");
// While a save is in the air the deck and variant selectors stay locked, so the editor keeps
// showing the list that is being saved.
function setSwitchLocked(locked) {
  for (const id of ["deck-select", "branch-select"]) { const box = $(id); if (box) box.disabled = locked; }
}
// #1727: every save names the head it expects (`expected_parent`): the base of this draft for
// the own variant, null for a new variant (with the base as `parent_revision_id`). #2312: a
// same-variant save also names the exact draft stamp this tab observed
// (`expected_draft_updated_at`, explicit null when it held no draft), so a newer draft from
// another tab is never deleted by this save; the server refuses with 409 and writes nothing,
// or preserves and reports the draft on an idempotent retry. A new variant names no stamp
// for the target branch and drops the old draft only conditionally (#1739). A 409 from the
// server means the variant or its draft moved: nothing is retried, and the work can still be
// saved as a new variant. The target branch is read fresh from the server, never from
// `state.decks`. The deck and variant of the click are kept: when another one is open once
// an answer arrives, that editor state is left as it is and only the list refreshes.
async function commitRevision(branch = state.branch, note = "") {
  if (committing) { toast(buildCopy("A save is already in progress. Please wait.", "Speichern läuft schon, bitte warten.")); return; } // one POST per click series
  if (loadRefused("saved")) return;
  committing = true;
  setSwitchLocked(true);
  let seq = state.changeSeq;
  const deckId = state.deckId;
  const fromBranch = state.branch;
  const base = state.baseRevision;
  let fromDraftUpdatedAt = state.draftUpdatedAt;
  const isNew = branch !== fromBranch;
  let cards = entries(); // the list of the click, before the first await
  const stillHere = () => state.deckId === deckId && state.branch === fromBranch;
  const left = async (text) => { await loadDecks(); toast(`${text}${buildCopy(" The view stays on the variant you selected in the meantime.", " Die Ansicht bleibt bei der inzwischen gewählten Variante.")}`); };
  try {
    // settle this tab's own draft autosave first, so the stamp named below is the stored
    // one and not an older stamp this tab itself already advanced (#2312). Edits made
    // while flushing are taken into the save; edits after it stay dirty on the new base.
    clearTimeout(saveTimer);
    for (let flushes = 0; ; flushes += 1) {
      let queued;
      do { queued = syncQueue; await queued; } while (queued !== syncQueue);
      if (!stillHere()) break;
      if (state.needsDraftPut && state.dirty) await syncDraft(true);
      if (!stillHere()) break;
      if (state.changeSeq === seq || flushes >= 20) {
        // after 20 flushes the latest list is saved as the revision and any edit beyond
        // it stays dirty; the named stamp is still the stored draft's
        seq = state.changeSeq; cards = entries(); fromDraftUpdatedAt = state.draftUpdatedAt;
        break;
      }
      seq = state.changeSeq; cards = entries(); clearTimeout(saveTimer);
    }
    if (!isNew && stillHere() && state.draftConflict) {
      renderSaveState();
      toast(DRAFT_CHANGED_TEXT);
      return;
    }
    const current = await currentBranchRevision(branch, deckId);
    let result = null;
    let already = false;
    if (current !== null && (isNew || current !== base)) {
      // the branch holds another state than expected: if it holds exactly this list, an earlier
      // save went through; that is reported as saved, not as stale or as a taken name
      const head = await api(`/api/revisions/${encodeURIComponent(current)}`);
      if (head?.revision_id === current && Array.isArray(head.cards) && cardsKey(head.cards) === cardsKey(cards)) {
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
          expected_draft_updated_at: isNew ? undefined : (fromDraftUpdatedAt || null),
        });
      } catch (error) {
        if (error && error.status === 409) {
          if (isNew) { toast(StudioUI.englishError(error)); return; }
          if (!stillHere()) { await left(`Variant “${fromBranch}” changed. Nothing was saved.`); return; }
          // the head still is the base: the draft changed under this tab (#2312), which is
          // a draft conflict, not a stale base; both keep the editor list rescuable
          const headNow = await currentBranchRevision(branch, deckId).catch(() => undefined);
          if (headNow === base) {
            state.draftConflict = true;
            renderSaveState();
            toast(DRAFT_CHANGED_TEXT);
            return;
          }
          state.baseStale = true;
          renderSaveState();
          toast(STALE_DRAFT_TEXT);
          return;
        }
        throw error;
      }
    }
    // A malformed success body must never clear the draft or delete its source.
    // Already-saved recovery above has independently compared the current head.
    const id = result?.revision_id;
    const validId = typeof id === "string" && id.trim() && id.trim() === id
      && (id === base || (id.startsWith(deckId + "@") && /^[0-9a-f]{16}$/.test(id.slice(deckId.length + 1))));
    if (!already && (!validId || !["none", "dropped", "preserved"].includes(result.draft_status)
        || result.expected_parent_missing || result.expected_draft_updated_at_missing
        || (result.draft_status === "preserved" && result.draft_dropped !== false))) {
      throw new Error(buildCopy("Revision save not confirmed. Keep this tab open and retry.",
        "Stand nicht bestätigt. Diesen Tab offen lassen und erneut versuchen."));
    }
    // A valid but replayed response may refer to another list or variant.
    // Confirm both the immutable revision content and the current branch before
    // discarding the only recoverable source draft or announcing success.
    const confirmed = already ? null : await api(`/api/revisions/${encodeURIComponent(id)}`);
    const exactRows = already || (confirmed?.revision_id === id && Array.isArray(confirmed.cards)
      && cardsKey(confirmed.cards) === cardsKey(cards));
    if (!exactRows || await currentBranchRevision(branch, deckId) !== id) {
      throw new Error(buildCopy("Revision save not confirmed. Keep this tab open and retry.",
        "Stand nicht bestätigt. Diesen Tab offen lassen und erneut versuchen."));
    }
    const hints = [];
    if (note && confirmed && typeof confirmed.note === "string" && confirmed.note !== note) {
      hints.push(buildCopy("This exact list was saved before; it keeps its earlier note.", "Genau diese Liste war schon gespeichert; ihre frühere Notiz bleibt."));
    }
    let keepConflict = false;
    if (result.hinweis) hints.push(buildServerText(result.hinweis));
    if (result.draft_status === "preserved") {
      // a newer or unobserved draft was kept (#2312): never claim it was dropped, and do
      // not delete it in the same-content cleanup below
      keepConflict = true;
      if (!result.hinweis) hints.push(`A newer draft in “${branch}” was kept.`);
    }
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
    } else if ((already || result.revision_id === base) && result.draft_status !== "preserved") {
      // the same content as the head: the server keeps a draft on that head (#1733), and after
      // a lost answer a draft of this list may still name the old base; this tab's own draft
      // (exact stamp, #2312) is that content, so it goes, otherwise it would block
      // "Ja, übernehmen" or read as stale. A draft with another stamp is newer work and stays.
      try {
        const found = await api(`/api/decks/${encodeURIComponent(deckId)}/branches/${encodeURIComponent(branch)}/draft`);
        if (found.draft && found.draft.updated_at === fromDraftUpdatedAt && found.draft.base_revision_id === base && cardsKey(found.draft.cards) === cardsKey(cards)) {
          await api(draftDeleteUrl(deckId, branch, found.draft.updated_at), "DELETE");
        } else if (found.draft && found.draft.updated_at !== fromDraftUpdatedAt) {
          keepConflict = true;
          hints.push("The draft was edited in another tab and kept.");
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
    if (typeof StudioDraftReview !== "undefined") StudioDraftReview.bind(state, result.revision_id, cards);
    // the list now in the editor may differ from the one saved (an edit made while the save was
    // on its way, or a list loaded meanwhile): that is an unsaved draft on the NEW base, never saved
    state.dirty = state.changeSeq !== seq || cardsKey(entries()) !== cardsKey(cards);
    state.draftUpdatedAt = ""; state.draftConflict = keepConflict; state.needsDraftPut = state.dirty;
    bindTamAbilityDeck(cards);
    if (typeof StudioChulaneDiagnostics !== "undefined") bindChulaneDiagnosticsList(cards);
    rememberVariant();
    await loadDecks(); renderHeader(); renderSaveState(); toast([done, ...hints].join(" "));
    if (typeof StudioChulaneDiagnostics !== "undefined" && isChulaneDiagnosticsOverview()) renderDeck();
    if (state.dirty) syncDraft();
  } catch (error) { fail(error); } finally { committing = false; setSwitchLocked(false); }
}
function saveRevision(branch = state.branch, saved = null) {
  openInputModal({
    title: buildCopy("Save revision", "Als Stand speichern"),
    description: `${buildCopy("Saves the current draft to variant “", "Speichert den aktuellen Entwurf in Variante „")}${branch}${buildCopy("”.", "“.")}`,
    placeholder: buildCopy("Short note for this revision (optional)", "Kurze Notiz zu diesem Stand (darf leer sein)"),
    initialValue: "",
    submitText: buildCopy("Save revision", "Stand speichern"),
    onSubmit: async (note) => {
      closeModal();
      await commitRevision(branch, note || "");
      saved?.();
    },
  });
}
// The edited list against the revision it started from, in paired games; saving comes first,
// because games run on saved revisions only.
function saveAndTest() {
  const { deckId, branch, baseRevision } = state;
  saveRevision(branch, () => {
    if (state.deckId === deckId && state.branch === branch && !state.dirty) openPairedWithPreset(baseRevision, state.baseRevision);
  });
}
function openNewBranchModal() {
  openInputModal({
    title: buildCopy("Create a new variant", "Neue Variante anlegen"),
    description: buildCopy("Saves the current list as a separate variant of this deck.", "Speichert die aktuelle Liste als eigenen Varianten-Zweig dieses Decks."),
    placeholder: buildCopy("Name of the new variant", "Name der neuen Variante"),
    initialValue: "",
    submitText: buildCopy("Save variant", "Variante speichern"),
    onSubmit: async (name) => {
      const trimmed = (name || "").trim().slice(0, 60);
      if (!trimmed) { toast(buildCopy("Enter a name for the variant.", "Bitte einen Namen für die Variante eingeben.")); return; }
      closeModal();
      await commitRevision(trimmed, "");
    },
  });
}
async function showHistory() {
  const { deckId, branch, baseRevision, changeSeq, draftUpdatedAt } = state;
  const epoch = loadSeq;
  const stillCurrent = () => epoch === loadSeq && deckId === state.deckId && branch === state.branch
    && baseRevision && baseRevision === state.baseRevision && changeSeq === state.changeSeq
    && draftUpdatedAt === state.draftUpdatedAt && !loadFailed && !branchLoading && !committing;
  const rows = await api(`/api/decks/${encodeURIComponent(deckId)}/history`);
  if (epoch !== loadSeq || deckId !== state.deckId || branch !== state.branch) return;
  const openRevision = async (row, button) => {
    const allowed = () => stillCurrent() && button.isConnected && !$("modal").hidden;
    const stale = () => toast(buildCopy("The editor changed. Reopen history to load a revision.", "Der Editor hat sich geändert. Öffne den Verlauf erneut, um einen Stand zu laden."));
    if (!allowed()) return stale();
    try {
      const revision = await api(`/api/revisions/${encodeURIComponent(row.revision_id)}`);
      if (!allowed()) return stale();
      if (revision.revision_id !== row.revision_id) return stale();
      const missing = Array.isArray(revision.cards) && revision.cards.some(card => card?.zone === "main" && !state.byId.has(card.card_id));
      if (state.includeUnowned && missing) await loadPool();
      else await ensureUnownedLoadedFor(revision.cards);
      if (!allowed()) return stale();
      const cards = withCollectionIds(revision.cards);
      requireEditableList(cards, cards, false);
      bindTamAbilityDeck(cards);
      useCards(cards);
      closeModal();
      changed();
      toast(buildCopy("Earlier revision loaded. Save it to make it the current revision.", "Alter Stand geladen. Er wird erst mit Speichern zum aktuellen Stand."));
    } catch (error) {
      if (allowed()) fail(error);
    }
  };
  const mainRow = rows.find((item) => item.branch === "main");
  const historyBaseRev = (mainRow && mainRow.revision_id) || state.baseRevision;
  const box = $("modal-box"); box.className = "plain"; box.replaceChildren(h("h2", {}, buildCopy("History", "Verlauf")),
    h("div", { class: "table-wrap" }, h("table", {}, h("thead", {}, h("tr", {}, h("th", {}, buildCopy("Saved", "Gespeichert")), h("th", {}, buildCopy("Variant", "Variante")), h("th", { class: "num" }, buildCopy("Cards", "Karten")), h("th", {}, buildCopy("Note", "Notiz")), h("th", {}, ""))),
      h("tbody", {}, rows.map((row) => h("tr", {},
        h("td", {}, row.created_at.replace("T", " ").replace("Z", "")),
        h("td", {}, row.branch || "–"),
        h("td", { class: "num" }, StudioUI.num(row.cards, 0)),
        h("td", {}, StudioUI.displayDeckNote?.(row.note) || row.note),
        h("td", {}, h("div", { class: "actions" },
          h("button", { type: "button", class: "small", onclick: event => openRevision(row, event.currentTarget) }, buildCopy("Load", "Laden")),
          h("button", { type: "button", class: "small", onclick: () => { state.diffBaseRev = row.revision_id; state.tab = "diff"; closeModal(); renderDeck(); } }, buildCopy("Compare", "Vergleichen")),
          h("button", {
            type: "button",
            class: "small",
            disabled: !historyBaseRev || row.revision_id === historyBaseRev,
            title: !historyBaseRev || row.revision_id === historyBaseRev ? buildCopy("Base and variant must be different revisions", "Basis und Variante müssen zwei verschiedene Stände sein") : buildCopy("Prefill the paired comparison dialog with this revision as the variant", "Diesen Stand im gepaarten Vergleichsdialog als Variante vorfüllen"),
            onclick: () => { closeModal(); openPairedWithPreset(historyBaseRev, row.revision_id); },
          }, buildCopy("Test as variant", "Als Variante testen"))))))))),
    h("div", { id: "deck-series-slot" }),
    h("div", { id: "experiment-slot" }),
    h("div", { class: "actions" }, h("button", { type: "button", onclick: closeModal }, buildCopy("Close", "Schließen"))));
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
// B2b (#1658): after an explicit decision the view reads everything again. An adoption, or
// taking one back, moves main on the server; a clean editor on main loads it, a draft is kept
// and named as outdated.
async function afterExperimentDecision(decision) {
  const done = { adopted: "Variante übernommen: main zeigt jetzt diesen Stand.", "adoption-undone": "Übernahme zurückgenommen: main zeigt wieder den vorherigen Stand." }[decision];
  if (!done) { await showHistory(); return; }
  await loadDecks(); // while the dialog is open: a failure is shown there
  closeModal();
  if (state.branch !== "main") { toast(done); return; }
  if (state.dirty) { state.baseStale = true; renderSaveState(); return; }
  await loadBranch();
  toast(done);
}
async function openSeriesFromHistory(seriesId) {
  try { state.activePaired = await api(`/api/simulations/paired/${encodeURIComponent(seriesId)}`); }
  catch (error) { fail(error); return; }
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
      h("p", { class: "note" }, buildCopy("Current draft (not yet saved as a revision). Download it directly as text or JSON.", "Aktueller Entwurf (noch nicht als Stand gespeichert) — kann direkt als Textdatei oder JSON heruntergeladen werden.")),
      h("div", { class: "actions" },
        h("button", { type: "button", class: "primary", onclick: () => _downloadBlob(`${slug}-entwurf.txt`, _draftExportText(), "text/plain;charset=utf-8") }, buildCopy("Draft as text (.txt)", "Entwurf als Text (.txt)")),
        h("button", { type: "button", onclick: () => _downloadBlob(`${slug}-entwurf.json`, _draftExportSnapshot(), "application/json;charset=utf-8") }, buildCopy("Draft as Lab file (.json)", "Entwurf als Lab-Datei (.json)")))
    );
  }
  if (state.baseRevision) {
    const base = `/api/revisions/${encodeURIComponent(state.baseRevision)}/export`;
    const dossierUrl = `/api/revisions/${encodeURIComponent(state.baseRevision)}/dossier`;
    nodes.push(
      h("p", {}, state.dirty ? buildCopy("Latest saved revision ", "Zuletzt gespeicherter Stand ") : buildCopy("Saved revision ", "Gespeicherter Stand "), h("code", {}, state.baseRevision), ":"),
      h("div", { class: "actions" },
        h("a", { href: base + "?format=txt", target: "_blank", rel: "noopener" }, buildCopy("Saved revision as text", "Gespeicherter Stand als Text")),
        h("a", { href: base + "?format=json", target: "_blank", rel: "noopener" }, buildCopy("Saved revision as Lab file (JSON)", "Gespeicherter Stand als Lab-Datei (JSON)")),
        h("a", { id: "export-dossier-link", href: dossierUrl, target: "_blank", rel: "noopener" }, buildCopy("Deck dossier (.md)", "Deck-Dossier (.md)")),
        h("button", { type: "button", id: "export-dossier-download", onclick: async () => {
          try {
            const resp = await fetch(dossierUrl);
            if (!resp.ok) throw new Error(String(resp.status));
            const md = await resp.text();
            _downloadBlob(`${slug}-dossier.md`, md, "text/markdown;charset=utf-8");
          } catch (_) { toast(buildCopy("Could not load dossier.", "Dossier konnte nicht geladen werden."), "error"); }
        } }, buildCopy("Download dossier (.md)", "Dossier herunterladen (.md)")))
    );
  }
  nodes.push(...exportFormatsSection({ h, state, toast, slug, download: _downloadBlob }));
  nodes.push(h("div", { class: "actions" }, h("button", { type: "button", id: "buildlist-open", title: buildCopy("Cards in this list grouped by storage location", "Karten dieser Liste nach Lagerort gruppiert"), onclick: () => showBuildList({ h, api, state, entries, closeModal, toast, fail }) }, buildCopy("Build list by location", "Bauliste nach Standort")), h("button", { type: "button", onclick: closeModal }, buildCopy("Close", "Schließen"))));
  box.replaceChildren(...nodes);
  $("modal").hidden = false;
}

// ---------- start ----------
function setupControls() {
  $("color-filter").replaceChildren(...["W", "U", "B", "R", "G", "C"].map((letter) => h("button", { type: "button", class: "chip", title: letter === "C" ? buildCopy("colorless", "farblos") : letter, onclick: (event) => {
    if (state.colors.has(letter)) state.colors.delete(letter); else state.colors.add(letter);
    event.currentTarget.classList.toggle("on"); state.shown = 120; renderPool();
  } }, letter)));
  $("type-filter").replaceChildren(h("option", { value: "" }, buildCopy("All types", "alle Typen")), ...GROUPS.map((group) => h("option", { value: group }, GROUP_NAMES[group])));
  $("role-filter").replaceChildren(h("option", { value: "" }, buildCopy("All roles", "alle Rollen")), ...state.roles.map((role) => h("option", { value: role }, roleName(role))), h("option", { value: "-" }, buildCopy("No role tag", "ohne Rollenmarke")));
  $("cohort").replaceChildren(...visibleCohortEntries(state.cohorts).map(([key, size]) => h("option", { value: key }, `${cohortName(key)} (${StudioUI.num(size, 0)})`)));
  $("universe").replaceChildren(h("option", { value: "" }, buildCopy("No deck universe", "kein Universum")), ...(state.universeProfiles || []).map((p) => h("option", { value: p.name, selected: p.name === state.universe }, p.name)));
  $("universe").addEventListener("change", async () => {
    Object.assign(state, pickView(StudioGcBand.select(state, "universe", $("universe").value)));
    try { await loadPool(); if (state.subsetNames.length) await applySubset(state.subsetNames); else renderAll(); } catch (error) { fail(error); }
  });
  $("cohort").disabled = Boolean(state.universe) || Boolean(state.gcBand) || (Boolean(state.countedUniverse) && !(state.cohorts.all || 0));
  renderBracketBar();
  renderGcBandBar();
  const sorts = [["rating_h:-1", buildCopy("Card rating (4–8 players)", "Kartenbewertung (4 bis 8 Spieler)")], ["freq:-1", buildCopy("Usage in source decks", "Häufigkeit in Quelldecks")], ["name:1", "Name"], ["mana_value:1", buildCopy("Mana value", "Manawert")], ["edhrec:-1", buildCopy("EDHREC inclusion", "EDHREC-Anteil")], ["synergy:-1", buildCopy("Synergy", "Synergie")], ["strength:-1", buildCopy("Usage index", "Nutzungsindex")], ["edhrec_rank:1", buildCopy("EDHREC rank", "EDHREC-Rang")], ["available:-1", buildCopy("Available copies", "freie Kopien")]];
  $("sort").replaceChildren(...sorts.map(([value, label]) => h("option", { value }, label)), h("option", { value: "" }, buildCopy("Column header", "Spaltenkopf")));
  const savedSort = StudioUI.recall("studio.builder.sort", "");
  if (savedSort && sorts.some((item) => item[0] === savedSort)) { const [key, dir] = savedSort.split(":"); state.sortKey = key; state.sortDir = Number(dir); $("sort").value = savedSort; if (key === "strength") loadStrength(); }
  $("sort").addEventListener("change", () => { if (!$("sort").value) return; const [key, dir] = $("sort").value.split(":"); state.sortKey = key; state.sortDir = Number(dir); StudioUI.remember("studio.builder.sort", $("sort").value); if (key === "strength") loadStrength(); renderPool(); });
  if ($("pool-players")) {
    $("pool-players").value = String(state.ratingPlayers || 6);
    $("pool-players").addEventListener("change", async () => {
      const nextPlayers = Number($("pool-players").value);
      if (![4, 5, 6, 7, 8].includes(nextPlayers) || nextPlayers === state.ratingPlayers) return;
      state.ratingPlayers = nextPlayers;
      state.confirmedRatingPlayers = null;
      renderAll();
      try { if (await loadPool()) renderAll(); } catch (error) { fail(error); }
    });
  }
  if ($("f-relevant-pool")) {
    $("f-relevant-pool").checked = Boolean(state.relevantPool);
    $("f-relevant-pool").addEventListener("change", async () => {
      state.relevantPool = Boolean($("f-relevant-pool").checked);
      if (state.relevantPool && !state.includeUnowned) {
        state.includeUnowned = true;
        if ($("f-unowned")) $("f-unowned").checked = true;
      }
      try { await loadPool(); renderAll(); } catch (error) { fail(error); }
    });
  }
  $("cohort").addEventListener("change", () => {
    const hadBand = Boolean(state.gcBand);
    Object.assign(state, pickView(StudioGcBand.select(state, "cohort", $("cohort").value)));
    if (hadBand) { loadPool().then(renderAll).catch(fail); return; }
    renderBracketBar(); renderUniverseInfo(); renderPool(); renderDeck(); });
  for (const id of ["q", "type-filter", "role-filter", "label-filter", "mv-min", "mv-max", "f-free", "f-notin", "f-fav", "f-excl", "f-sim"]) if ($(id)) $(id).addEventListener("input", () => { state.shown = 120; renderPool(); });
  if (typeof StudioSearch !== "undefined" && StudioSearch.attachSyntaxHelper && $("q")) {
    StudioSearch.attachSyntaxHelper($("q"), () => { state.shown = 120; renderPool(); });
  }
  // Usage index on each card (view setting, on unless switched off).
  state.showTier = StudioUI.recall("studio.builder.show-tier", "1") !== "0";
  $("f-tier").checked = state.showTier;
  if (state.showTier) loadStrength();
  $("f-tier").addEventListener("change", () => {
    state.showTier = $("f-tier").checked; StudioUI.remember("studio.builder.show-tier", state.showTier ? "1" : "0");
    if (state.showTier) loadStrength();
    renderPool(); renderDeck();
  });
  const views = [["grid", buildCopy("Images", "Bilder")], ["table", buildCopy("Table", "Tabelle")]];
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
    state.finder?.restore(cfg.focus);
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
      try { if (await loadPool()) refreshFilterScope(); } catch (error) { fail(error); }
      return;
    }
    renderBracketBar();
    renderGcBandBar();
    renderUniverseInfo();
    renderPool();
    if (state.tab !== "primer" && state.tab !== "modules") renderDeck();
  };
  const refreshFilterScope = () => {
    renderHeader();
    renderPool();
    // Pool changes affect deck diagnostics, not the independent editors.
    // Rebuilding these tabs would replace even a deliberately cleared note.
    if (state.tab !== "primer" && state.tab !== "modules") renderDeck();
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
          try { if (await loadPool()) refreshFilterScope(); } catch (error) { fail(error); }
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
        focus: state.finder?.key(),
        superfriends: state.superfriendsFilter,
        colors: [...state.colors],
      };
      StudioUI.remember("studio.builder.savedPreset", JSON.stringify(snapshot));
      toast(buildCopy("Filter view saved.", "Filteransicht gespeichert."));
    };
    const recallView = async () => {
      try {
        const raw = StudioUI.recall("studio.builder.savedPreset", "");
        if (!raw) { toast(buildCopy("No filter view saved yet.", "Noch keine Filteransicht gespeichert.")); return; }
        await applyBuilderFilterPreset(JSON.parse(raw));
        renderQuickFilterPresets();
      } catch (_) { toast(buildCopy("Could not load the saved filter view.", "Gespeicherte Filteransicht konnte nicht geladen werden.")); }
    };
    const host = $("quick-filter-presets");
    // The "Ansichten" button sits in front of the menu (the host), created once; setupDeckbauChrome wires the menu.
    if (host.parentNode && !$("views-open")) {
      host.parentNode.insertBefore(h("button", { type: "button", id: "views-open", class: "ghost views-trigger", "aria-haspopup": "menu", "aria-expanded": "false", "aria-controls": "quick-filter-presets", title: buildCopy("Saved and preset filter views", "Gespeicherte und vorgefertigte Filteransichten") }, buildCopy("Views", "Ansichten"), h("span", { class: "caret", "aria-hidden": "true" }, "▾")), host);
    }
    if ($("views-open")) $("views-open").classList.toggle("on", Boolean(state.superfriendsFilter));
    host.replaceChildren(
      viewItem(buildCopy("Default filters", "Standardfilter"), { free: true, resetAll: true }),
      viewItem(buildCopy("Available and not in deck", "Frei & nicht im Deck"), { free: true, notin: true }),
      viewItem(buildCopy("Early plays (MV ≤ 2)", "Frühe Aktionen (MV ≤ 2)"), { free: true, mvMax: "2" }),
      viewItem(buildCopy("Creatures (available)", "Kreaturen (frei)"), { free: true, type: "Creature" }),
      viewItem(buildCopy("No role tag", "Ohne Rollenmarke"), { free: true, role: "-" }),
      h("hr", { class: "menu-sep", role: "separator" }),
      sfChip("planeswalker", "Planeswalker", buildCopy("Filters by “Planeswalker” in the type line.", "Filtert wörtlich nach Typzeile „Planeswalker“.")),
      sfChip("proliferate", "Proliferate", buildCopy("Filters by the word “Proliferate” in Oracle text.", "Filtert wörtlich nach „Proliferate“ im Oracle-Text.")),
      sfChip("counters", "Counter/Loyalty", buildCopy("Filters by “counter(s)” as a tag (not the phrase “counter target spell”) or “loyalty” in Oracle text.", "Filtert wörtlich nach „counter(s)“ als Marke (nicht das Kartenwort „counter target spell“) oder „loyalty“ im Oracle-Text.")),
      sfChip("boardwipe", "Boardwipes", buildCopy("Filters by the public Scryfall Tagger role “board_wipe,” which has incomplete coverage. Cards without role data are unknown and do not appear here.", "Filtert nach der Tagger-Rolle „board_wipe“ (öffentliche Scryfall-Tagger-Marke, nicht vollständig). Karten ohne Rollendaten sind unbekannt und erscheinen hier nicht.")),
      sfChip("fixing5c", buildCopy("Five-color fixing", "5C-Fixierung"), buildCopy("Filters to cards whose produced mana (Scryfall “produced_mana”) includes all five colors: W, U, B, R, and G.", "Filtert nach Karten, deren erzeugtes Mana (Scryfall „produced_mana“) alle fünf Farben W, U, B, R und G enthält.")),
      sfChip("missing", buildCopy("Purchase candidates only (missing)", "Nur Zukauf (fehlt)"), buildCopy("Shows only cards missing from your collection (enables the purchase pool).", "Zeigt nur fehlende Karten außerhalb deiner Sammlung (aktiviert den Zukauf-Pool).")),
      h("hr", { class: "menu-sep", role: "separator" }),
      h("button", { type: "button", role: "menuitem", class: "menu-item", onclick: saveView }, buildCopy("Save view", "Ansicht merken")),
      h("button", { type: "button", role: "menuitem", class: "menu-item", onclick: recallView }, buildCopy("Saved view", "Gemerkte Ansicht")));
  };
  renderQuickFilterPresets();
  filterHooks.presets = renderQuickFilterPresets;
  filterHooks.scope = refreshFilterScope;
  filterHooks.reset = async () => { await applyBuilderFilterPreset({ free: true, resetAll: true }); renderQuickFilterPresets(); };
  if ($("f-unowned")) {
    $("f-unowned").checked = Boolean(state.includeUnowned);
    $("f-unowned").addEventListener("change", async () => {
      try { await setUnownedPool($("f-unowned").checked); } catch (error) { fail(error); }
    });
  }
  setupFilterToggle();
  setupDeckbauChrome();
  if (typeof StudioFinderFocus !== "undefined" && $("finder-focus")) {
    // Removing “include reserved” or ticking the sidebar control must not
    // leave a contradictory available-only + missing-only combination.
    $("f-free").addEventListener("input", () => {
      if ($("f-free").checked && state.superfriendsFilter === "missing") {
        state.superfriendsFilter = "";
        renderQuickFilterPresets();
      }
    }, true);
    state.finder = StudioFinderFocus.mount({
      host: $("finder-focus"), commander: COMMANDER, copy: buildCopy, h,
      refresh: () => { state.shown = 120; renderPool(); $("pool-body").scrollTop = 0; },
      scope: () => ({ free: $("f-free").checked, missing: state.superfriendsFilter === "missing" }),
      switchScope: async (target) => {
        const free = $("f-free"), previousFree = free.checked;
        const previousFilter = state.superfriendsFilter;
        const onlyMissing = target === "missing";
        const needsPool = onlyMissing && !state.includeUnowned;
        // Set intent synchronously: later user edits to the sidebar win.
        free.checked = target === "free";
        if (onlyMissing || previousFilter === "missing") state.superfriendsFilter = onlyMissing ? "missing" : "";
        state.shown = 120;
        if (needsPool) {
          state.includeUnowned = true;
          $("f-unowned").checked = true;
          try {
            if (!await loadPool()) return;
          } catch (error) {
            state.includeUnowned = false;
            $("f-unowned").checked = false;
            if (state.superfriendsFilter === "missing") {
              state.superfriendsFilter = previousFilter;
              free.checked = previousFree;
            }
            renderQuickFilterPresets();
            renderPool(); fail(error); return;
          }
        }
        renderQuickFilterPresets();
        if (needsPool) refreshFilterScope();
        else renderPool();
        $("pool-body").scrollTop = 0;
      },
    });
  }
  $("columns").addEventListener("click", () => { $("column-menu").hidden = !$("column-menu").hidden; });
  $("column-menu").replaceChildren(...COLUMNS.map(([key, label]) => h("label", {}, h("input", { type: "checkbox", checked: state.columns.has(key), onchange: (event) => {
    if (event.target.checked) state.columns.add(key); else state.columns.delete(key);
    try { localStorage.setItem("studio-columns", JSON.stringify([...state.columns])); } catch (error) { /* view setting only */ }
    if (key === "trend" && event.target.checked) loadCardTrend().catch(() => {});
    state.view = "table"; drawViews(); renderPool();
  } }), " " + label)));
  $("f-sim").addEventListener("change", () => {
    if ($("f-sim").checked && poolReadiness(state.simReadiness, state.simReadinessUnowned, state.includeUnowned) === "ready") {
      toast($("f-sim-label").title);
    }
  });
  $("play-state").addEventListener("click", () => {
    if (state.dirty || !state.baseRevision) { toast(buildCopy("The draft is not yet a saved revision. Choose “Save revision” first. Games always use the saved revision.", "Der Entwurf ist noch nicht als Stand gespeichert. Speichere ihn zuerst mit „Als Stand speichern“; gespielt wird immer der gespeicherte Stand.")); return; }
    location.href = playAddress(state.baseRevision);
  });
  $("save").addEventListener("click", () => saveRevision());
  $("history").addEventListener("click", () => showHistory().catch(fail));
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
// index.html?tab=sim opens the simulation tab: the page "Simulate" links to the paired comparison there.
function applyTabUrlParam() {
  if (typeof location === "undefined" || new URLSearchParams(location.search).get("tab") !== "sim") return;
  state.tab = "sim";
  renderDeck();
}
// index.html?unowned=1&open=scryfall:<oracle_id> opens a card from the tier list directly in BUILD.
function applyOpenCardUrlParam() {
  if (typeof location === "undefined") return;
  const urlParams = new URLSearchParams(location.search);
  const openId = (urlParams.get("open") || "").trim();
  if (!openId) return;
  const openName = (urlParams.get("open_name") || "").trim();
  const card = state.byId.get(openId) || findCardByNameOrId(openId) || (openName ? findCardByNameOrId(openName) : null);
  if (typeof history !== "undefined" && typeof history.replaceState === "function") {
    urlParams.delete("open");
    urlParams.delete("open_name");
    urlParams.delete("unowned");
    const rest = urlParams.toString();
    history.replaceState(null, "", location.pathname + (rest ? "?" + rest : ""));
  }
  if (card) {
    openCard(card);
    return;
  }
  const label = openName || openId;
  const hint = !state.includeUnowned && openId.startsWith("scryfall:")
    ? buildCopy(
      "Enable “Include unowned cards” or use “Import text list” to add it.",
      "Aktiviere „Karten außerhalb der Sammlung“ oder nutze „Textliste importieren“."
    )
    : buildCopy(
      "Use “Import text list” to add it to a deck.",
      "Nutze „Textliste importieren“, um die Karte ins Deck aufzunehmen."
    );
  toast(buildCopy(
    `${label} is not in the current card pool. ${hint}`,
    `${label} ist nicht im aktuellen Kartenpool. ${hint}`
  ));
}
function startupFailure(error) {
  const absent = error?.status === 404 && /^commander not in the collection\b/i.test(error.detail || "");
  // Never suggest a re-import just because a transport or server error occurred.
  const reason = error?.status >= 500
    ? buildCopy("Studio is temporarily unavailable", "Studio ist gerade nicht erreichbar") + " (HTTP " + error.status + ")."
    : buildCopy("Studio could not load the data: ", "Studio konnte die Daten nicht laden: ") + buildError(error);
  const retry = !state.baseRevision && !error?.unsafeList ? h("button", {
    id:"build-retry", type:"button", class:"primary",
    onclick:() => {
      if (state.baseRevision || hasUncommittedWorkspaceEdit(state, $("modal"), $("primer-editor"), branchLoading > 0, committing)) {
        toast(buildCopy("Check the open draft before reloading.", "Prüfe vor dem Neuladen den offenen Entwurf."));
        return;
      }
      location.reload();
    },
  }, buildCopy("Try again", "Erneut versuchen")) : null;
  return h("div", {id:"build-load-error", class:"empty"},
    h("p", {role:"alert"}, h("b", {}, reason)),
    absent ? h("p", {class:"muted"}, buildCopy(
      `Selected commander: ${COMMANDER}. Choose a commander in your collection or check the collection import.`,
      `Ausgewählter Commander: ${COMMANDER}. Wähle einen Commander aus deiner Sammlung oder prüfe den Sammlungsimport.`
    )) : null, retry);
}

async function start() {
  const startBusy = StudioUI.createBusyView({
    title: buildCopy("Loading the card pool and deck data …", "Kartenpool und Deckdaten werden geladen …"),
    stages: [
      { afterSec: 0, text: buildCopy("Loading commander choices and collection …", "Commander-Auswahl und Sammlung werden geladen …") },
      { afterSec: 3, text: buildCopy("Preparing comparison data, deck lists, and simulations …", "Vergleichsdaten, Decklisten und Simulationen werden vorbereitet …") },
    ],
    lines: 4,
  });
  $("pool-body").replaceChildren(startBusy.el);
  const startCtrls = [$("commander-select"), $("universe"), $("sort")];
  StudioUI.setControlsBusy(startCtrls, true);
  try {
    await StudioCommander.fill($("commander-select"));
    const startParams = typeof location !== "undefined" ? new URLSearchParams(location.search) : null;
    if (startParams && (startParams.get("unowned") === "1" || startParams.get("include_unowned") === "true")) {
      state.includeUnowned = true;
      if ($("f-unowned")) $("f-unowned").checked = true;
    }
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
    const unownedFlag = state.includeUnowned ? "&include_unowned=true" : "";
    const poolQuery = StudioCommander.query + strengthQuery() + (state.universe ? `&profile=${encodeURIComponent(state.universe)}` : "") + unownedFlag;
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
      return api("/api/pool?" + StudioCommander.query + unownedFlag);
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
    await loadDecks(); await loadBranch(); applyReplaceUrlParams(); applyTabUrlParam(); applyOpenCardUrlParam();
    try {
      const pendingToast = sessionStorage.getItem("studio.pendingToast");
      if (pendingToast) {
        sessionStorage.removeItem("studio.pendingToast");
        toast(pendingToast);
      }
    } catch (error) { /* private mode: no session storage */ }
  } catch (error) {
    if (error?.unsafeList && !state.baseRevision) {
      $("counter").textContent = "— / 100";
      $("check-pill").textContent = buildCopy("Not checked", "Nicht geprüft");
    }
    $("pool-body").replaceChildren(startupFailure(error));
  } finally {
    startBusy.stop();
    StudioUI.setControlsBusy(startCtrls, false);
  }
}
function hasUncommittedWorkspaceEdit(current, modal, primer, branchIsLoading, saving) {
  const savedPrimer = (current.primerText || "").replace(/\r\n?/g, "\n");
  return Boolean(current.dirty || current.draftConflict || current.needsDraftPut ||
    branchIsLoading || saving || (modal && !modal.hidden) ||
    current.primerDrafts?.size > 0 || (primer && primer.value !== savedPrimer));
}

if (typeof StudioLocale !== "undefined") {
  document.addEventListener("studio-workspace-language-change", event => {
    if (hasUncommittedWorkspaceEdit(state, $("modal"), $("primer-editor"), branchLoading > 0, committing)) {
      event.preventDefault();
    }
  });
}
start();
