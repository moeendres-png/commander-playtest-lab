"use strict";

const deckfactsGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Deck facts tab of the builder (#1404 options 1 and 10): the bracket check and the data gaps
// of the current list. Counts with names and their origin, never a verdict; unknown stays
// "unbekannt", never 0. Rendered by app.js through renderDeckFacts(body, deps).

const DECK_FACTS_LIMIT_TEXT = { passt: (deckfactsGerman ? "passt" : "within limit"), "über der Grenze": (deckfactsGerman ? "über der Grenze" : "over the limit"), unbekannt: (deckfactsGerman ? "unbekannt (Game-Changer-Feld fehlt)" : "unknown (missing Game Changer field)") };


const DECK_FACTS_METHODS = {
  game_changers: "Card data field: game_changer (Scryfall), including the commander",
  extra_turns: "“Extra turn” rules-text pattern (candidates, not a rules ruling)",
  mass_land_denial: "Rules-text pattern (candidates, not a rules ruling)",
  tutors: "Public “tutor” role (Scryfall Tagger). Tagger includes land tutors, which are also tagged land_ramp and listed separately",
  two_card_combos: "Exactly two cards from the commander's stored combo list, both in this deck",
};
const DECK_FACTS_NOTES = {
  extra_turns: "The official pages give no extra-turn limit per bracket.",
  mass_land_denial: "The official pages give no mass land denial limit per bracket.",
  tutors: "The October 21, 2025 update removed the tutor limit; the strongest tutors are Game Changers.",
  two_card_combos: "The October 21, 2025 update rules out game-ending combos in lower brackets. The expected game length for each bracket informs which combos fit.",
};
const DECK_FACTS_RULE_TEXT = {
  "zerstört/verbannt alle Länder": "destroys or exiles all lands",
  "schickt alle Länder zurück": "returns all lands",
  "jeder opfert mehrere Länder": "each player sacrifices several lands",
  "Länder enttappen nicht": "lands don't untap",
  "begrenzt das Enttappen": "restricts untapping",
  "macht nichtbasische Länder zu Standardländern": "turns nonbasic lands into basic land types",
};
const DECK_FACTS_GAPS = {
  no_card_data: "no public card data (collection file only)",
  mana_value_unknown: "mana value unknown",
  no_role: "no Tagger role",
  land_colours_unknown: "land colors unknown",
  no_source_deck: "no source deck for this commander lists the card (usage unknown)",
  no_edhrec: "no EDHREC observation for this commander",
  thin_in_cohort: "small sample (under 30 source decks in this group list this card)",
};

function deckFactsGapLabel(key, labels) {
  const reported = labels && labels[key];
  if (deckfactsGerman) return reported || key;
  if (key === "no_edhrec" && typeof reported === "string" && reported.startsWith("EDHREC listet")) {
    return "EDHREC commander card lists include only cards above a minimum share (audit dated 2026-11-12). No row for this card.";
  }
  return DECK_FACTS_GAPS[key] || reported || key;
}

function deckFactsNames(h, items, open) {
  if (!items || !items.length) return h("span", { class: "muted" }, "–");
  return h("span", {}, ...items.flatMap((item, index) => [
    index ? ", " : "",
    h("a", { href: "#", class: "nm", onclick: (event) => { event.preventDefault(); open(item.card_id); } },
      item.name + (item.quantity > 1 ? ` (${StudioUI.num(item.quantity, 0)}×)` : "") + (item.rule ? ` – ${deckfactsGerman ? item.rule : (DECK_FACTS_RULE_TEXT[item.rule] || item.rule)}` : "")),
  ]));
}

function renderBracketFacts(h, bracket, open) {
  const gc = bracket.game_changers;
  const tut = bracket.tutors;
  const combos = bracket.two_card_combos;
  const gcCount = (deckfactsGerman ? `${StudioUI.num(gc.count, 0)} von ${StudioUI.num(gc.of, 0)} Karten` : `${StudioUI.num(gc.count, 0)} of ${StudioUI.num(gc.of, 0)} cards`) + (gc.unknown ? (deckfactsGerman ? ` (dazu ${StudioUI.num(gc.unknown, 0)} unbekannt)` : ` (plus ${StudioUI.num(gc.unknown, 0)} unknown)`) : "");
  const tutCount = (deckfactsGerman ? `${StudioUI.num(tut.count, 0)} von ${StudioUI.num(tut.of, 0)} Nicht-Land-Karten` : `${StudioUI.num(tut.count, 0)} of ${StudioUI.num(tut.of, 0)} nonland cards`) + (tut.land_search ? (deckfactsGerman ? ` (davon ${StudioUI.num(tut.land_search, 0)} Land-Suche)` : ` (including ${StudioUI.num(tut.land_search, 0)} land tutors)`) : "");
  const textCount = (group) => (deckfactsGerman ? `${StudioUI.num(group.count, 0)} von ${StudioUI.num(group.of, 0)} Karten mit Kartentext` : `${StudioUI.num(group.count, 0)} of ${StudioUI.num(group.of, 0)} cards with rules text`) + (group.text_unknown ? (deckfactsGerman ? ` (${StudioUI.num(group.text_unknown, 0)} ohne Kartentext: unbekannt)` : ` (${StudioUI.num(group.text_unknown, 0)} without rules text: unknown)`) : "");
  const gcNames = gc.unknown_cards && gc.unknown_cards.length
    ? h("span", {}, deckFactsNames(h, gc.cards, open), h("br"), h("span", { class: "muted" }, (deckfactsGerman ? "unbekannt: " : "unknown: ")), deckFactsNames(h, gc.unknown_cards, open))
    : deckFactsNames(h, gc.cards, open);
  const comboCount = combos.count === null ? (deckfactsGerman ? "unbekannt (keine Kombo-Liste gespeichert)" : "unknown (no stored combo list)") : (deckfactsGerman ? `${StudioUI.num(combos.count, 0)} von ${StudioUI.num(combos.listed, 0)} gelisteten Kombos` : `${StudioUI.num(combos.count, 0)} of ${StudioUI.num(combos.listed, 0)} listed combos`);
  const comboNames = combos.combos && combos.combos.length
    ? h("span", {}, combos.combos.map((item) => item.cards.join(" + ")).join(" · "))
    : h("span", { class: "muted" }, "–");
  const row = (label, count, names, method, note) => [
    h("tr", { class: "facts-row" }, h("td", {}, h("b", {}, label)), h("td", { class: "num" }, count), h("td", {}, names)),
    h("tr", { class: "facts-basis" }, h("td", { colspan: 3, class: "note" }, (deckfactsGerman ? "Grundlage: " : "Basis: ") + method + (note ? ` · ${note}` : ""))),
  ];
  const table = h("div", { class: "table-wrap" }, h("table", { id: "bracket-facts" },
    h("thead", {}, h("tr", {}, h("th", {}, (deckfactsGerman ? "Gruppe" : "Group")), h("th", { class: "num" }, (deckfactsGerman ? "Anzahl" : "Count")), h("th", {}, (deckfactsGerman ? "Karten" : "Cards")))),
    h("tbody", {},
      ...row("Game Changer", gcCount, gcNames, deckfactsGerman ? gc.method : DECK_FACTS_METHODS.game_changers, ""),
      ...row((deckfactsGerman ? "Extrazüge" : "Extra turns"), textCount(bracket.extra_turns), deckFactsNames(h, bracket.extra_turns.cards, open), deckfactsGerman ? bracket.extra_turns.method : DECK_FACTS_METHODS.extra_turns, deckfactsGerman ? bracket.extra_turns.note : DECK_FACTS_NOTES.extra_turns),
      ...row((deckfactsGerman ? "Massen-Landzerstörung" : "Mass land denial"), textCount(bracket.mass_land_denial), deckFactsNames(h, bracket.mass_land_denial.cards, open), deckfactsGerman ? bracket.mass_land_denial.method : DECK_FACTS_METHODS.mass_land_denial, deckfactsGerman ? bracket.mass_land_denial.note : DECK_FACTS_NOTES.mass_land_denial),
      ...row((deckfactsGerman ? "Tutoren" : "Tutors"), tutCount, deckFactsNames(h, tut.cards, open), `${deckfactsGerman ? tut.method : DECK_FACTS_METHODS.tutors}; role data available for ${StudioUI.num(tut.role_data.with_roles, 0)} of ${StudioUI.num(tut.role_data.of, 0)} nonland cards (without a role: unknown)`, deckfactsGerman ? tut.note : DECK_FACTS_NOTES.tutors),
      ...row((deckfactsGerman ? "2-Karten-Kombos" : "Two-card combos"), comboCount, comboNames, deckfactsGerman ? combos.method : DECK_FACTS_METHODS.two_card_combos, deckfactsGerman ? combos.note : DECK_FACTS_NOTES.two_card_combos))));
  const limits = h("div", { class: "table-wrap" }, h("table", { id: "bracket-limits" },
    h("thead", {}, h("tr", {}, h("th", {}, "Bracket"), h("th", { class: "num" }, (deckfactsGerman ? "Game Changer erlaubt" : "Game Changers allowed")), h("th", {}, (deckfactsGerman ? "Dein Deck" : "Your deck")))),
    h("tbody", {}, gc.limits.map((item) => h("tr", {},
      h("td", {}, item.bracket), h("td", { class: "num" }, item.limit === null ? (deckfactsGerman ? "ohne Grenze" : "no limit") : (deckfactsGerman ? `höchstens ${StudioUI.num(item.limit, 0)}` : `at most ${StudioUI.num(item.limit, 0)}`)),
      h("td", { class: item.status === "über der Grenze" ? "warn" : "" }, DECK_FACTS_LIMIT_TEXT[item.status] || item.status))))));
  const sources = h("p", { class: "note" }, (deckfactsGerman ? "Quellen: " : "Sources: "), ...bracket.sources.flatMap((source, index) => [
    index ? " · " : "", h("a", { href: source.url, target: "_blank", rel: "noreferrer noopener", referrerpolicy: "no-referrer" }, deckfactsGerman ? source.title : source.title.replace("21. Oktober 2025", "October 21, 2025").replace("9. Februar 2026", "February 9, 2026"))]));
  return [
    h("h3", {}, (deckfactsGerman ? "Bracket-Fakten" : "Bracket facts")),
    h("p", { class: "note" }, (deckfactsGerman ? "Zählungen mit Kartennamen, keine Bracket-Zuordnung. Nur für Game Changer gibt es veröffentlichte Anzahlen je Bracket." : "These are counts with card names, not a bracket assignment. Only Game Changers have a published count per bracket.")),
    table,
    h("h4", {}, (deckfactsGerman ? "Veröffentlichte Game-Changer-Grenzen" : "Published Game Changer limits")),
    limits,
    sources,
  ];
}

const DECK_FACTS_COHORT_TEXT = {
  tuned: (deckfactsGerman ? "Bracket 4 und 5" : "Brackets 4 and 5"),
  all: (deckfactsGerman ? "alle Quelldecks" : "all source decks"),
  "tam:active_91": (deckfactsGerman ? "Tam Aktiv-Referenz (91)" : "Tam active reference (91)"),
  "tam:curated_b2_4": (deckfactsGerman ? "Tam kuratiert Bracket 2–4" : "Tam curated Brackets 2–4"),
  "tam:curated_unbracketed": (deckfactsGerman ? "Tam kuratiert ohne Bracket" : "Tam curated unbracketed"),
};

function thinText(thin) {
  return (deckfactsGerman ? "dünn belegt (" : "small sample (") + thin.map((t) => (deckfactsGerman ? `${StudioUI.num(t.n, 0)} von ${StudioUI.num(t.of, 0)} in Gruppe ${DECK_FACTS_COHORT_TEXT[t.cohort] || t.cohort}` : `${StudioUI.num(t.n, 0)} of ${StudioUI.num(t.of, 0)} in group ${DECK_FACTS_COHORT_TEXT[t.cohort] || t.cohort}`)).join("; ") + ")";
}

function renderDataGaps(h, gaps, open) {
  const labels = gaps.reason_labels;
  const reasonRows = Object.entries(gaps.by_reason).map(([key, value]) => h("tr", {},
    h("td", {}, deckFactsGapLabel(key, labels)), h("td", { class: "num" }, `${StudioUI.num(value.count, 0)} / ${StudioUI.num(value.of, 0)}`)));
  const thinCount = gaps.cards_with_thin ? (deckfactsGerman ? ` Dazu ${StudioUI.num(gaps.cards_with_thin, 0)} Karten dünn belegt (Hinweis auf die Stichprobe, keine fehlende Angabe).` : ` Another ${StudioUI.num(gaps.cards_with_thin, 0)} cards have a small sample (sample-size note, not missing data).`) : "";
  const missing = (gaps.sources_missing || []).map((key) => h("li", {}, `${deckFactsGapLabel(key, labels)}: there is no such source for this commander in the store, so the value is unknown for every card.`));
  const list = gaps.gaps.length
    ? h("div", { class: "table-wrap" }, h("table", { id: "data-gaps-list" },
      h("thead", {}, h("tr", {}, h("th", {}, (deckfactsGerman ? "Karte" : "Card")), h("th", {}, (deckfactsGerman ? "Was fehlt" : "Missing data")))),
      h("tbody", {}, gaps.gaps.map((item) => h("tr", {},
        h("td", {}, h("a", { href: "#", class: "nm", onclick: (event) => { event.preventDefault(); open(item.card_id); } }, item.name)),
        h("td", {}, item.reasons.map((key) => deckFactsGapLabel(key, labels)).concat(item.thin && item.thin.length ? [thinText(item.thin)] : []).join(" · ")))))))
    : h("p", { class: "muted", id: "data-gaps-none" }, (deckfactsGerman ? "Zu keiner Karte fehlen geprüfte Daten." : "No checked data is missing from any card."));
  return [
    h("h3", {}, (deckfactsGerman ? "Datenlücken" : "Data gaps")),
    h("p", { id: "data-gaps-summary" }, (deckfactsGerman ? `${StudioUI.num(gaps.cards_with_gaps, 0)} von ${StudioUI.num(gaps.cards_checked, 0)} Karten (ohne Commander) mit mindestens einer Lücke.` : `${StudioUI.num(gaps.cards_with_gaps, 0)} of ${StudioUI.num(gaps.cards_checked, 0)} cards (excluding the commander) with at least one gap.`) + thinCount),
    h("div", { class: "table-wrap" }, h("table", { id: "data-gaps-reasons" }, h("thead", {}, h("tr", {}, h("th", {}, (deckfactsGerman ? "Grund" : "Reason")), h("th", { class: "num" }, (deckfactsGerman ? "Karten / geprüft" : "Cards / checked")))), h("tbody", {}, reasonRows))),
    missing.length ? h("ul", { class: "note" }, missing) : "",
    list,
    h("p", { class: "note" }, "Missing data is unknown, not zero. Counts exclude the commander. Each denominator is the number of cards checked for that reason: role and mana value checks cover nonlands only; source-deck and EDHREC checks exclude basic lands. A small sample is a sampling note (n of N source decks per group, groups never added), not missing data."),
  ];
}

// deps: { h, api, entries, open(card_id), token(), isCurrent(token) }
async function renderDeckFacts(body, deps) {
  const { h } = deps;
  const box = h("div", { id: "deck-facts" }, h("p", { class: "muted" }, (deckfactsGerman ? "Wird berechnet …" : "Calculating …")));
  body.append(box);
  const token = deps.token();
  try {
    const facts = await deps.api("/api/deck-facts", "POST", { cards: deps.entries() });
    if (!deps.isCurrent(token)) return;
    box.replaceChildren(...renderBracketFacts(h, facts.bracket, deps.open), ...renderDataGaps(h, facts.data_gaps, deps.open));
  } catch (error) {
    if (!deps.isCurrent(token)) return;
    box.replaceChildren(h("p", { class: "warn" }, (deckfactsGerman ? "Die Deck-Fakten konnten nicht berechnet werden." : "Could not calculate deck facts.")));
    deps.fail(error);
  }
}
