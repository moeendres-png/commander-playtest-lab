"use strict";

const overviewGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Single-page deck state overview (#1404 option 9): curve vs cohort, lands & sources vs
// colour pips & castability (with the tapped land classes, WP-4), role coverage on both sides, bracket check, data gaps,
// data freshness, and simulator readiness — strictly descriptive counts with denominators
// and provenance, zero total score, zero verdict, CSP-safe DOM creation via h().

function _ovPct(value) {
  return value === null || value === undefined ? (overviewGerman ? "unbekannt" : "unknown") : `${StudioUI.num(100 * value, 1)} %`;
}

function _ovSpan(entry, digits = 1) {
  if (!entry || entry.median === undefined || entry.median === null) return (overviewGerman ? "unbekannt" : "unknown");
  return `${StudioUI.num(entry.median, digits)} (${StudioUI.num(entry.p25, digits)}–${StudioUI.num(entry.p75, digits)})`;
}

const OVERVIEW_LAYER_LABELS = {
  inventory: "Collection (inventory)",
  scryfall: "Card facts (Scryfall)",
  roles: "Roles",
  rulings: "Card rulings",
  corpus: "Corpus (all decks)",
  observations: "EDHREC observations (themes)",
  playgroup: "Playgroup atlas",
  decklists: "Source deck lists",
  marks: "Card marks",
};

function overviewLayerLabel(layer) {
  return !overviewGerman && Object.hasOwn(OVERVIEW_LAYER_LABELS, layer.key) ? OVERVIEW_LAYER_LABELS[layer.key] : layer.layer || layer.key;
}

function _buildOverviewNodes(data, deps, options = {}) {
  const { h, cohortName, roleName, openCard, openModalWide } = deps;
  const {
    shape, reference, deckCards, commanderCards, deckRoles, pool, small, cohort,
    combos, issues, dirty, landData, castData, factsData, layersData, deckTotal, qty, bars,
  } = data;
  // a request that failed is named as such, with a retry; it is not "still loading"
  const failed = data.failed || {};
  const failedNote = () => h("p", { class: "muted" }, (overviewGerman ? "Nicht verfügbar: die Abfrage ist fehlgeschlagen. " : "Not available: the request failed. "),
    h("button", { type: "button", class: "small", onclick: () => deps.rerender() }, (overviewGerman ? "Erneut versuchen" : "Try again")));

  const isWide = Boolean(options.wide);
  const unknown = overviewGerman ? "unbekannt" : "unknown";
  const count = value => Number.isSafeInteger(value) && value >= 0 ? StudioUI.num(value, 0) : unknown;
  const deckCounted = reference?.decks_counted;
  const smallCohort = deckCounted > 0 && deckCounted < small;

  const headerCard = h("div", { class: "card-box overview-head" },
    h("h4", {},
      h("span", {}, (overviewGerman ? `Deck-Zustand auf einer Seite · ${cohortName(cohort)}` : `Deck overview · ${cohortName(cohort)}`)),
      h("span", { class: "chips" },
        h("span", { class: "pill " + (deckTotal === 100 ? "good" : deckTotal > 100 ? "bad" : "warn") }, (overviewGerman ? `${StudioUI.num(deckTotal, 0)} / 100 Karten` : `${StudioUI.num(deckTotal, 0)} / 100 cards`)),
        dirty ? h("span", { class: "pill warn" }, (overviewGerman ? "Arbeitsentwurf · kein gespeicherter Stand" : "Working draft · not a saved revision")) : h("span", { class: "pill good" }, (overviewGerman ? "Stand gespeichert" : "saved revision")),
        smallCohort ? h("span", { class: "pill warn" }, (overviewGerman ? `kleine Gruppe (${count(deckCounted)} < ${StudioUI.num(small, 0)})` : `small group (${count(deckCounted)} < ${StudioUI.num(small, 0)})`)) : null,
        !isWide && openModalWide ? h("button", { type: "button", class: "small", onclick: () => openModalWide(data) }, (overviewGerman ? "Großansicht" : "Expand view")) : null)),
    h("p", { class: "note" }, (overviewGerman ? "Alle Angaben sind gemessene Zählungen und Wahrscheinlichkeiten mit Nenner und Herkunft — keine Gesamtnote, keine Wertung." : "All figures are measured counts and probabilities with their denominators and sources. No overall score or rating.")));

  // A: Grundstruktur & Manakurve vs. Vergleichsgruppe
  const kpiRow = h("div", { class: "kpi-row" },
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, (overviewGerman ? "Länder" : "Lands")),
      h("div", { class: "kpi-value" }, count(shape?.lands)),
      h("div", { class: "kpi-sub" }, (overviewGerman ? `Vergleich: ${_ovSpan(reference && reference.lands, 1)}` : `Comparison: ${_ovSpan(reference && reference.lands, 1)}`))),
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, (overviewGerman ? "Kreaturen" : "Creatures")),
      h("div", { class: "kpi-value" }, count(shape?.creatures)),
      h("div", { class: "kpi-sub" }, (overviewGerman ? `Vergleich: ${_ovSpan(reference && reference.creatures, 1)}` : `Comparison: ${_ovSpan(reference && reference.creatures, 1)}`))),
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, (overviewGerman ? "Ø Manawert (ohne Länder)" : "Average mana value (excluding lands)")),
      h("div", { class: "kpi-value" }, shape && shape.mana_value !== null && shape.mana_value !== undefined ? StudioUI.num(shape.mana_value, 2) : (overviewGerman ? "unbekannt" : "unknown")),
      h("div", { class: "kpi-sub" }, (overviewGerman ? `Vergleich: ${_ovSpan(reference && reference.mana_value, 2)}` : `Comparison: ${_ovSpan(reference && reference.mana_value, 2)}`))),
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, (overviewGerman ? "Quelldecks (Nenner)" : "Source decks (denominator)")),
      h("div", { class: "kpi-value" }, count(deckCounted)),
      h("div", { class: "kpi-sub" }, reference && reference.decks ? (overviewGerman ? `von ${StudioUI.num(reference.decks, 0)} in Gruppe` : `of ${StudioUI.num(reference.decks, 0)} in the group`) : (overviewGerman ? "keine Vergleichsdaten" : "no comparison data"))));

  const curveVals = Array.from({length: 8}, (_, k) => shape?.curve?.[k]);
  const dp = shape && shape.draw_probabilities && shape.draw_probabilities.opening_7 ? shape.draw_probabilities : null;
  const drawNote = dp
    ? (overviewGerman ? `Starthand (7 Karten, ohne Mulligan): ≥ 2 Länder ${_ovPct(dp.opening_7.at_least_2_lands)} · 3–4 Länder ${_ovPct(dp.opening_7.between_3_and_4_lands)} · Zug 3 ≥ 3 Länder (10 Karten, Mehrspieler: jeder zieht in Zug 1) ${_ovPct(dp.turn_3_draw_10 && dp.turn_3_draw_10.at_least_3_lands)}` : `Opening hand (7 cards, no mulligan): ≥ 2 lands ${_ovPct(dp.opening_7.at_least_2_lands)} · 3–4 lands ${_ovPct(dp.opening_7.between_3_and_4_lands)} · turn 3 ≥ 3 lands (10 cards, multiplayer: every player draws on turn 1) ${_ovPct(dp.turn_3_draw_10 && dp.turn_3_draw_10.at_least_3_lands)}`)
    : (overviewGerman ? "Land-Ziehwahrscheinlichkeiten werden erst bei gültigem Maindeck berechnet." : "Land-draw probabilities are calculated once the main deck is valid.");

  const secCurve = h("div", { class: "card-box" },
    h("h4", {}, h("span", {}, (overviewGerman ? "1. Kurve & Grundgerüst" : "1. Curve and deck structure")), h("span", { class: "muted" }, (overviewGerman ? "Deck vs. Median (p25–p75)" : "Deck vs. median (p25–p75)"))),
    kpiRow,
    ...(curveVals.every(v => Number.isSafeInteger(v) && v >= 0)
      ? bars(curveVals, ["0", "1", "2", "3", "4", "5", "6", "7+"])
      : [h("p", {class: "note"}, overviewGerman ? "Manakurve unbekannt." : "Mana curve unknown.")]),
    h("p", { class: "note" }, drawNote));

  // B: Länder + Quellen vs. Farbsymbole & Farbwahrscheinlichkeit auf Kurve
  const manaChildren = [h("h4", {}, h("span", {}, (overviewGerman ? "2. Manabasis & Farben auf Kurve" : "2. Mana base and on-curve colors")), h("span", { class: "muted" }, (overviewGerman ? "Länder / Quellen / Karsten 2022" : "Lands / sources / Karsten 2022")))];
  if (landData && landData.deck) {
    const group = (landData.groups || []).find((g) => g.cohort === cohort);
    const colourRows = (landData.deck.colours || []).map((entry) => {
      const grpCol = group && group.colours ? group.colours[entry.colour] : null;
      const pipCmp = grpCol ? (overviewGerman ? `${StudioUI.num(entry.pips, 0)} (Vgl. ${StudioUI.num(grpCol.pips.median, 1)})` : `${StudioUI.num(entry.pips, 0)} (comparison: ${StudioUI.num(grpCol.pips.median, 1)})`) : StudioUI.num(entry.pips, 0);
      const viaSearch = entry.search_sources ? (overviewGerman ? ` +${StudioUI.num(entry.search_sources, 0)} Suchland` : ` +${StudioUI.num(entry.search_sources, 0)} fetch lands`) : "";
      const landCmp = (grpCol ? (overviewGerman ? `${StudioUI.num(entry.land_sources, 0)} (Vgl. ${StudioUI.num(grpCol.land_sources.median, 1)})` : `${StudioUI.num(entry.land_sources, 0)} (comparison: ${StudioUI.num(grpCol.land_sources.median, 1)})`) : StudioUI.num(entry.land_sources, 0)) + viaSearch;
      return h("tr", {},
        h("td", {}, h("span", { class: `ms ms-${entry.colour}` }, entry.colour)),
        h("td", { class: "num" }, pipCmp),
        h("td", { class: "num" }, landCmp),
        h("td", { class: "num" }, StudioUI.num(entry.other_sources, 0) + (entry.modal_sources ? ` (+${StudioUI.num(entry.modal_sources, 0)})` : "")));
    });
    if (colourRows.length) {
      manaChildren.push(h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, (overviewGerman ? "Farbe" : "Color")), h("th", { class: "num" }, (overviewGerman ? "Symbole" : "Symbols")), h("th", { class: "num", title: (overviewGerman ? "Länder mit eigener Farbe (Vergleich: gleiche Zählung in der Gruppe); +n: Suchländer, die die Farbe im Deck finden (Rechenannahme, nicht im Vergleich)" : "Lands that produce the color themselves (same count in the comparison group). +n: fetch lands that can find that color in the deck, a calculation assumption not used in the comparison.") }, (overviewGerman ? "Länder" : "Lands")), h("th", { class: "num" }, (overviewGerman ? "Andere" : "Other")))),
          h("tbody", {}, colourRows))));
      if (landData.deck.lands_search) manaChildren.push(h("p", { class: "note" }, (overviewGerman ? `+n Suchland: ${StudioUI.num(landData.deck.lands_search, 0)} Suchländer, als Quelle jeder Farbe gezählt, die ein passendes Land im Deck erzeugt (Rechenannahme, kein Regelurteil; der Gruppenvergleich zählt nur direkte Quellen).` : `+n fetch lands: ${StudioUI.num(landData.deck.lands_search, 0)} fetch lands count as sources for each color a matching land in the deck can produce (calculation assumption, not a rules ruling; comparison counts direct sources only).`)));
    } else {
      manaChildren.push(h("p", { class: "muted" }, (overviewGerman ? "Keine Farbsymbole oder Farbquellen gezählt." : "No colored symbols or sources were counted.")));
    }
    if (landData.deck.lands_unknown_colours) {
      manaChildren.push(h("p", { class: "note" }, (overviewGerman ? `${StudioUI.num(landData.deck.lands_unknown_colours, 0)} Länder ohne Farbdaten (unbekannt, nie als 0 gezählt).` : `${StudioUI.num(landData.deck.lands_unknown_colours, 0)} lands without color data (unknown, never counted as zero).`)));
    }
  } else {
    manaChildren.push(failed.land ? failedNote() : h("p", { class: "muted" }, (overviewGerman ? "Land-Analyse wird geladen oder ist nicht verfügbar …" : "Land analysis is loading or unavailable …")));
  }

  if (failed.cast) manaChildren.push(failedNote());
  if (castData && castData.opening_hand) {
    const hand = castData.opening_hand;
    manaChildren.push(h("p", { class: "note" }, `Keepable opening hand (${typeof castHandRuleText === "function" ? castHandRuleText(hand.rule) : hand.rule}): ${_ovPct(hand.p_keepable)} (${StudioUI.num(hand.lands, 0)} lands, ${StudioUI.num(hand.early_actions, 0)} early plays).`));
    (castData.commander || []).forEach((cmd) => {
      manaChildren.push(h("p", { class: "note overview-commander-curve" }, cmd.known
        ? (overviewGerman ? `Commander ${cmd.name} (${cmd.mana_cost}) auf Kurve Zug ${StudioUI.num(cmd.turn, 0)}: ${_ovPct(cmd.p_on_curve)} direkt (Land-Drops ${_ovPct(cmd.p_land_drops)} × Farben ${_ovPct(cmd.p_colours_given_lands)}), mit Suchland ${_ovPct(cmd.with_search && cmd.with_search.p_on_curve)}; aus der Kommandozone, ohne Commander-Steuer.` : `Commander ${cmd.name} (${cmd.mana_cost}) on curve, turn ${StudioUI.num(cmd.turn, 0)}: ${_ovPct(cmd.p_on_curve)} with direct sources (land drops ${_ovPct(cmd.p_land_drops)} × colors ${_ovPct(cmd.p_colours_given_lands)}), with fetch lands ${_ovPct(cmd.with_search && cmd.with_search.p_on_curve)}; from the command zone, without commander tax.`)
        : `Commander ${cmd.name}: on-curve chance unknown (${typeof castReasonText === "function" ? castReasonText(cmd.reason) : cmd.reason}).`));
    });
    if (castData.tapped && castData.tapped.of) {
      const tc = castData.tapped.counts || {};
      const of = StudioUI.num(castData.tapped.of, 0);
      manaChildren.push(h("p", { class: "note overview-tapped" }, (overviewGerman ? `Getappte Länder (laut Regeltext): immer ${StudioUI.num(tc.immer_getappt || 0, 0)} von ${of}, bedingt ${StudioUI.num(tc.bedingt_getappt || 0, 0)} von ${of}, Klasse unbekannt ${StudioUI.num(tc.unbekannt || 0, 0)} von ${of}; Zitate und Farbzugriff Zug 1/2 im Tab Zahlen.` : `Lands entering tapped (from rules text): always ${StudioUI.num(tc.immer_getappt || 0, 0)} of ${of}, conditional ${StudioUI.num(tc.bedingt_getappt || 0, 0)} of ${of}, class unknown: ${StudioUI.num(tc.unbekannt || 0, 0)} of ${of}. Quotes and turn 1–2 color access are in the Metrics tab.`)));
    }
    const reqs = (castData.requirements || []).slice(0, 8);
    if (reqs.length) {
      manaChildren.push(h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, (overviewGerman ? "Kosten" : "Cost")), h("th", { class: "num" }, (overviewGerman ? "Quellen" : "Sources")), h("th", { class: "num" }, (overviewGerman ? "Land-Drops" : "Land drops")), h("th", { class: "num" }, (overviewGerman ? "Farben direkt*" : "Direct colors*")), h("th", { class: "num", title: (overviewGerman ? "Suchländer als Quelle (Rechenannahme, siehe Tab Zahlen)" : "Fetch lands counted as sources (calculation assumption; see Metrics tab)") }, (overviewGerman ? "mit Suchland*" : "With fetch lands*")))),
          h("tbody", {}, reqs.map((item) => h("tr", {},
            h("td", { class: "nowrap" }, item.label, (overviewGerman ? ` Z${item.turn}` : ` T${item.turn}`)),
            h("td", { class: "num" }, Object.entries(item.sources || {}).map(([c, n]) => `${c} ${StudioUI.num(n, 0)}`).join(" · ")),
            h("td", { class: "num" }, _ovPct(item.p_land_drops)),
            h("td", { class: "num" }, _ovPct(item.p_colours_given_lands)),
            h("td", { class: "num" }, _ovPct(item.with_search && item.with_search.p_colours_given_lands))))))));
    }
    if (castData.cards_unknown_mana_value || castData.lands_unknown_colours) {
      manaChildren.push(h("p", { class: "note" }, (overviewGerman ? `Unbekannte Eingaben: ${StudioUI.num(castData.cards_unknown_mana_value || 0, 0)} Karten ohne Manawert, ${StudioUI.num(castData.lands_unknown_colours || 0, 0)} Länder ohne Farbdaten.` : `Unknown inputs: ${StudioUI.num(castData.cards_unknown_mana_value || 0, 0)} cards with no mana value, ${StudioUI.num(castData.lands_unknown_colours || 0, 0)} lands without color data.`)));
    }
  }
  const secMana = h("div", { class: "card-box" }, ...manaChildren);

  // C: Rollen-Abdeckung auf beiden Seiten (Deck + Vergleich + Pool)
  const ownNonlandCards = deckCards.filter((card) => card.group !== "Land");
  const ownNonlandTotal = ownNonlandCards.reduce((sum, card) => sum + qty(card.card_id), 0);
  const ownWithRole = ownNonlandCards.filter((card) => card.roles && card.roles.length).reduce((sum, card) => sum + qty(card.card_id), 0);
  // The Bauplan counts the collection only; this view counts what the pool shows, so it names it.
  const poolBasis = deps.includeUnowned ? (overviewGerman ? "Pool (Sammlung + fehlende Karten, Schalter an)" : "Pool (collection and unowned cards, toggle on)") : (overviewGerman ? "Pool (Sammlung)" : "Pool (collection)");
  const poolWithRole = pool.filter((card) => card.roles && card.roles.length).length;
  const poolTotal = pool.length;
  const poolRoleCounts = {};
  for (const card of pool) {
    for (const r of (card.roles || [])) poolRoleCounts[r] = (poolRoleCounts[r] || 0) + 1;
  }
  const refRoles = (reference && reference.roles) || {};
  const coreOrder = ["ramp", "mana_dork", "mana_rock", "land_ramp", "card_draw", "card_advantage", "tutor", "removal", "board_wipe", "counterspell", "protection", "recursion"];
  const allRoleKeys = Array.from(new Set([...coreOrder, ...Object.keys(deckRoles || {}), ...Object.keys(refRoles)])).filter(
    (r) => (deckRoles[r] || 0) > 0 || (refRoles[r] && refRoles[r].median > 0) || coreOrder.includes(r)
  );
  allRoleKeys.sort((a, b) => {
    const da = (refRoles[a] && refRoles[a].median) || 0;
    const db = (refRoles[b] && refRoles[b].median) || 0;
    if (db !== da) return db - da;
    return (deckRoles[b] || 0) - (deckRoles[a] || 0) || roleName(a).localeCompare(roleName(b));
  });
  const topRoles = allRoleKeys.slice(0, 14);
  const roleChildren = [
    h("h4", {}, h("span", {}, (overviewGerman ? "3. Rollen-Abdeckung (beide Seiten)" : "3. Role coverage (both sides)")), h("span", { class: "muted" }, (overviewGerman ? "Deck vs. Gruppe & Pool" : "Deck vs. group and pool"))),
    h("p", { class: "note" }, (overviewGerman ? `Deck: ${StudioUI.num(ownWithRole, 0)} / ${StudioUI.num(ownNonlandTotal, 0)} Nicht-Land-Karten mit Tagger-Rolle · Gruppe: Median ${reference && reference.role_coverage_median !== undefined && reference.role_coverage_median !== null ? StudioUI.numFlex(reference.role_coverage_median, 1) : "unbekannt"} · ${poolBasis}: ${StudioUI.num(poolWithRole, 0)} / ${StudioUI.num(poolTotal, 0)} Karten mit Rolle belegt.` : `Deck: ${StudioUI.num(ownWithRole, 0)} / ${StudioUI.num(ownNonlandTotal, 0)} nonland cards with a Tagger role · Group median: ${reference && reference.role_coverage_median !== undefined && reference.role_coverage_median !== null ? StudioUI.numFlex(reference.role_coverage_median, 1) : "unknown"} · ${poolBasis}: ${StudioUI.num(poolWithRole, 0)} / ${StudioUI.num(poolTotal, 0)} cards with known roles.`)),
  ];
  if (topRoles.length) {
    roleChildren.push(h("div", { class: "table-wrap" },
      h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, (overviewGerman ? "Rolle" : "Role")), h("th", { class: "num" }, "Deck"), h("th", { class: "num" }, (overviewGerman ? "Vergleich" : "Comparison")), h("th", { class: "num" }, "Pool (n/N)"))),
        h("tbody", {}, topRoles.map((role) => h("tr", {},
          h("td", {}, roleName(role)),
          h("td", { class: "num" }, shape ? count(Object.hasOwn(deckRoles, role) ? deckRoles[role] : 0) : unknown),
          h("td", { class: "num" }, _ovSpan(refRoles[role], 1)),
          h("td", { class: "num" }, `${StudioUI.num(poolRoleCounts[role] || 0, 0)}/${StudioUI.num(poolTotal, 0)}`)))))));
  } else {
    roleChildren.push(h("p", { class: "muted" }, (overviewGerman ? "Keine Rollen-Daten geladen." : "No role data loaded.")));
  }
  const secRoles = h("div", { class: "card-box" }, ...roleChildren);

  // D: Bracket-Check & Kombos
  const bracketChildren = [h("h4", {}, h("span", {}, (overviewGerman ? "4. Bracket-Check & Kombos" : "4. Bracket check and combos")), h("span", { class: "muted" }, (overviewGerman ? "Fakten, keine Einstufung" : "Facts, not a bracket assignment")))];
  if (factsData && factsData.bracket) {
    const br = factsData.bracket;
    const gc = br.game_changers;
    const tut = br.tutors;
    const two = br.two_card_combos;
    const limitBadges = (gc.limits || []).map((item) => {
      const cls = item.status === "passt" ? "badge good" : item.status === "über der Grenze" ? "badge status-MISSING" : "badge warn";
      const label = { passt: "within limit", "über der Grenze": "over the limit", unbekannt: "unknown" }[item.status] || item.status;
      return h("span", { class: cls, title: `Bracket ${item.bracket}: ${label}` }, `B${item.bracket}: ${label}`);
    });
    const twoText = two.count === null ? (overviewGerman ? "unbekannt (keine Liste)" : "unknown (no list)") : `${StudioUI.num(two.count, 0)} / ${StudioUI.num(two.listed, 0)}`;
    bracketChildren.push(
      h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, (overviewGerman ? "Merkmal" : "Feature")), h("th", { class: "num" }, (overviewGerman ? "Anzahl (n/N)" : "Count (n/N)")), h("th", {}, (overviewGerman ? "Hinweis / Namen" : "Notes / names")))),
          h("tbody", {},
            h("tr", {},
              h("td", {}, "Game Changer"),
              h("td", { class: "num" }, `${StudioUI.num(gc.count, 0)} / ${StudioUI.num(gc.of, 0)}` + (gc.unknown ? ` (+${StudioUI.num(gc.unknown, 0)} ?)` : "")),
              h("td", {}, (gc.cards || []).map((c) => c.name).join(", ") || "–")),
            h("tr", {},
              h("td", {}, (overviewGerman ? "Extrazüge" : "Extra turns")),
              h("td", { class: "num" }, `${StudioUI.num(br.extra_turns.count, 0)} / ${StudioUI.num(br.extra_turns.of, 0)}`),
              h("td", {}, (br.extra_turns.cards || []).map((c) => c.name).join(", ") || "–")),
            h("tr", {},
              h("td", {}, (overviewGerman ? "Massen-Landzerstörung" : "Mass land denial")),
              h("td", { class: "num" }, `${StudioUI.num(br.mass_land_denial.count, 0)} / ${StudioUI.num(br.mass_land_denial.of, 0)}`),
              h("td", {}, (br.mass_land_denial.cards || []).map((c) => c.name).join(", ") || "–")),
            h("tr", {},
              h("td", {}, (overviewGerman ? "Tutoren (Tagger)" : "Tutors (Tagger)")),
              h("td", { class: "num" }, `${StudioUI.num(tut.count, 0)} / ${StudioUI.num(tut.of, 0)}`),
              h("td", {}, tut.land_search ? (overviewGerman ? `davon ${StudioUI.num(tut.land_search, 0)} Land-Suche` : `including ${StudioUI.num(tut.land_search, 0)} land tutors`) : "–")),
            h("tr", {},
              h("td", {}, (overviewGerman ? "2-Karten-Kombos" : "Two-card combos")),
              h("td", { class: "num" }, twoText),
              h("td", {}, (two.combos || []).map((c) => (c.cards || []).join(" + ")).join(" · ") || "–"))))),
      h("p", { class: "chips mt-2" }, ...limitBadges));
  } else {
    bracketChildren.push(failed.facts ? failedNote() : h("p", { class: "muted" }, (overviewGerman ? "Bracket-Fakten werden geladen …" : "Loading bracket facts …")));
  }
  if (combos && combos.listed) {
    const shellsDe = combos.template_status === "OK" ? StudioUI.num((combos.pool_shells || []).length, 0) : "nicht erfasst";
    const shellsEn = combos.template_status === "OK" ? StudioUI.num((combos.pool_shells || []).length, 0) : "not collected";
    bracketChildren.push(h("p", { class: "note" },
      (overviewGerman ? `Alle Commander-Spellbook-Kombos: ${StudioUI.num((combos.complete || []).length, 0)} von ${StudioUI.num(combos.listed, 0)} vollständig im Deck · ${StudioUI.num((combos.one_missing || []).length, 0)} mit genau 1 fehlenden Karte · Pool-Shells: ${shellsDe}. ${StudioUI.comboNote.de}` : `Commander Spellbook combos: ${StudioUI.num((combos.complete || []).length, 0)} of ${StudioUI.num(combos.listed, 0)} complete in the deck · ${StudioUI.num((combos.one_missing || []).length, 0)} missing exactly one card · Pool shells: ${shellsEn}. ${StudioUI.comboNote.en}`)));
  }
  const secBracket = h("div", { class: "card-box" }, ...bracketChildren);

  // E: Datenlücken, Datenfrische & Simulator-Bereitschaft
  const allUnique = [...commanderCards, ...deckCards];
  const simUnknown = allUnique.filter((c) => c.sim_status && c.sim_status !== "OK");
  const simUnknownExplicit = allUnique.filter((c) => !c.sim_status);
  const simReadyCount = allUnique.length - simUnknown.length - simUnknownExplicit.length;

  const gapsChildren = [h("h4", {}, h("span", {}, (overviewGerman ? "5. Datenlücken, Frische & Simulator" : "5. Data gaps, freshness, and simulator")), h("span", { class: "muted" }, (overviewGerman ? "unbekannt ≠ 0" : "unknown ≠ 0")))];
  if (factsData && factsData.data_gaps) {
    const dg = factsData.data_gaps;
    const labels = dg.reason_labels || {};
    const nonzeroReasons = Object.entries(dg.by_reason || {}).filter(([, val]) => val && val.count > 0);
    gapsChildren.push(h("p", { class: "note" }, (overviewGerman ? `Datenlücken (ohne Commander): ${StudioUI.num(dg.cards_with_gaps, 0)} von ${StudioUI.num(dg.cards_checked, 0)} Karten mit mindestens einer Lücke.` : `Data gaps (excluding the commander): ${StudioUI.num(dg.cards_with_gaps, 0)} of ${StudioUI.num(dg.cards_checked, 0)} cards have at least one gap.`)));
    if (nonzeroReasons.length) {
      gapsChildren.push(h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, (overviewGerman ? "Fehlende Angabe" : "Missing data")), h("th", { class: "num" }, (overviewGerman ? "Karten (n/N)" : "Cards (n/N)")))),
          h("tbody", {}, nonzeroReasons.map(([key, val]) => h("tr", {}, h("td", {}, typeof deckFactsGapLabel === "function" ? deckFactsGapLabel(key, labels) : labels[key] || key), h("td", { class: "num" }, `${StudioUI.num(val.count, 0)} / ${StudioUI.num(val.of, 0)}`)))))));
    }
  } else {
    gapsChildren.push(failed.facts ? failedNote() : h("p", { class: "muted" }, (overviewGerman ? "Datenlücken werden geladen …" : "Loading data gaps …")));
  }

  const simPillClass = simUnknown.length === 0 && simUnknownExplicit.length === 0 ? "pill good" : "pill warn";
  gapsChildren.push(h("p", { class: "mt-2" },
    h("span", { class: simPillClass }, (overviewGerman ? `Simulator-Bereitschaft: ${StudioUI.num(simReadyCount, 0)} / ${StudioUI.num(allUnique.length, 0)} eindeutige Karten OK` : `Simulator readiness: ${StudioUI.num(simReadyCount, 0)} / ${StudioUI.num(allUnique.length, 0)} unique cards supported`)),
    simUnknown.length ? (overviewGerman ? ` · nicht bereit: ${simUnknown.slice(0, 5).map((c) => `${c.name} (${StudioUI.simStatusLabel(c.sim_status)})`).join(", ")}${simUnknown.length > 5 ? " …" : ""}` : ` · not ready: ${simUnknown.slice(0, 5).map((c) => `${c.name} (${StudioUI.simStatusLabel(c.sim_status)})`).join(", ")}${simUnknown.length > 5 ? " …" : ""}`) : null));

  if (issues && issues.length) {
    gapsChildren.push(h("p", { class: "note" }, (overviewGerman ? `Datenprüfung: ${StudioUI.num(issues.length, 0)} Befund(e) — siehe Tab „Prüfung“.` : `Data check: ${StudioUI.num(issues.length, 0)} findings. See the Check tab.`)));
  }
  if (layersData && Array.isArray(layersData.layers)) {
    const missingLayers = layersData.layers.filter((l) => l.status === "MISSING");
    const presentCount = layersData.layers.filter((l) => l.status !== "MISSING" && l.status !== "NOT_PROVIDED").length;
    gapsChildren.push(h("p", { class: "note" },
      (overviewGerman ? `Datenebenen im Store: ${StudioUI.num(presentCount, 0)} von ${StudioUI.num(layersData.layers.length, 0)} vorhanden` : `Data layers in the store: ${StudioUI.num(presentCount, 0)} of ${StudioUI.num(layersData.layers.length, 0)} present`) +
      (missingLayers.length ? ` (missing: ${missingLayers.slice(0, 6).map(overviewLayerLabel).join(", ")}${missingLayers.length > 6 ? " …" : ""})` : (overviewGerman ? " (keine Pflichtschicht leer)." : " (no required layer empty)."))));
  }
  if (combos && combos.sources && combos.sources.length) {
    const src = combos.sources[0];
    gapsChildren.push(h("p", { class: "note" }, (overviewGerman ? `Kombo-Snapshot: ${src.snapshot_date || (src.imported_at || "").slice(0, 10)} (${src.title}).` : `Combo snapshot: ${src.snapshot_date || (src.imported_at || "").slice(0, 10)} (${src.title}).`)));
  }

  // Clickable names hint for cards with gaps if in wide view
  if (isWide && factsData && factsData.data_gaps && factsData.data_gaps.gaps && factsData.data_gaps.gaps.length) {
    const dg = factsData.data_gaps;
    const labels = dg.reason_labels || {};
    gapsChildren.push(h("details", { class: "mt-2" },
      h("summary", {}, (overviewGerman ? `Karten mit Datenlücken (${StudioUI.num(dg.gaps.length, 0)})` : `Cards with data gaps (${StudioUI.num(dg.gaps.length, 0)})`)),
      h("ul", { class: "note" }, dg.gaps.slice(0, 20).map((item) => h("li", {},
        h("a", { href: "#", class: "nm", onclick: (ev) => { ev.preventDefault(); openCard(item.card_id); } }, item.name),
        ": ", (item.reasons || []).map((k) => typeof deckFactsGapLabel === "function" ? deckFactsGapLabel(k, labels) : labels[k] || k).join(" · "))))));
  }
  const secGaps = h("div", { class: "card-box" }, ...gapsChildren);

  // F: Lücken-Ausgleich (unter p25 / über p75) aus freiem Pool
  const doctorData = data.doctorData;
  const docChildren = [h("h4", {}, h("span", {}, (overviewGerman ? "6. Lücken-Ausgleich (p25–p75)" : "6. Addressing gaps (p25–p75)")), h("span", { class: "muted" }, (overviewGerman ? "Freier Pool · n/N" : "Available pool · n/N")))];
  if (!doctorData) {
    docChildren.push(failed.doctor ? failedNote() : h("p", { class: "muted" }, (overviewGerman ? "Abweichungen werden geprüft …" : "Checking for differences …")));
  } else if (!doctorData.remedies || !doctorData.remedies.length) {
    docChildren.push(h("p", { class: "note" }, (overviewGerman ? "Keine geprüfte Kennzahl liegt unter p25 oder über p75 der Vergleichsgruppe." : "No checked metric falls below the comparison group's p25 or above its p75.")));
  } else {
    docChildren.push(h("p", { class: "note" }, "Findings below p25 or above p75 of the comparison group, with available cards from the legal collection pool. Candidates are sorted by source-deck usage (n/N), unknown last. Personal marks are ignored; there is no rating."));
    for (const rem of doctorData.remedies) {
      const remedyLabels = {
        lands_below_p25: "Lands below p25",
        colour_sources_below_p25: `Color sources ${rem.colour} (lands) below p25`,
        role_below_p25: rem.role ? `Role ${roleName(rem.role)} below p25` : "Role below p25",
        mana_value_above_p75: "Average mana value (excluding lands) above p75",
      };
      const remTitle = remedyLabels[rem.kind] || rem.label;
      const valDigits = rem.kind === "mana_value_above_p75" ? 2 : 0;
      const spanDigits = rem.kind === "mana_value_above_p75" ? 2 : 1;
      const cands = rem.candidates || [];
      docChildren.push(
        h("div", { class: "mt-2" },
          h("strong", {}, remTitle),
          h("span", { class: "muted ml-1" }, (overviewGerman ? `Deck: ${StudioUI.num(rem.deck_value, valDigits)} · Vergleich: ${_ovSpan(rem.span, spanDigits)}` : `Deck: ${StudioUI.num(rem.deck_value, valDigits)} · Comparison: ${_ovSpan(rem.span, spanDigits)}`)),
          cands.length
            ? h("div", { class: "table-wrap" },
              h("table", {},
                h("thead", {}, h("tr", {}, h("th", {}, (overviewGerman ? "Freie Pool-Karte" : "Available pool card")), h("th", { class: "num" }, (overviewGerman ? "MW" : "MV")), h("th", { class: "num" }, (overviewGerman ? "Quelldecks (n/N)" : "Source decks (n/N)")), h("th", {}, ""))),
                h("tbody", {}, cands.map((cand) => {
                  const pCard = deps.poolCardById ? deps.poolCardById(cand.card_id) : null;
                  return h("tr", {},
                    h("td", { class: pCard ? "name" : "", onclick: () => openCard(cand.card_id) }, cand.name),
                    h("td", { class: "num" }, cand.mana_value === null || cand.mana_value === undefined ? "–" : StudioUI.numFlex(cand.mana_value, 2)),
                    h("td", { class: "num" }, cand.decks !== null && cand.of ? `${StudioUI.num(cand.decks, 0)}/${StudioUI.num(cand.of, 0)}` : (overviewGerman ? "unbekannt" : "unknown")),
                    h("td", {}, pCard && deps.add ? h("button", { type: "button", class: "small", onclick: () => deps.add(pCard) }, "+") : null));
                }))))
            : h("p", { class: "muted" }, (overviewGerman ? "Keine passende freie Karte im Pool." : "No suitable available card in the pool.")))
      );
    }
  }
  const secDoctor = h("div", { class: "card-box" }, ...docChildren);

  const grid = h("div", { class: isWide ? "overview-grid wide" : "overview-grid" }, secCurve, secMana, secRoles, secBracket, secGaps, secDoctor);
  return [headerCard, grid];
}

async function renderDeckOverview(body, deps) {
  const { h, api, entries, fail, token, isCurrent } = deps;
  const myToken = token();
  const root = h("div", { id: "deck-overview" });
  body.append(root);

  let wideNode = null; // the expanded view is redrawn when the answers arrive
  const openModalWide = (snapshotData) => {
    const modalBox = document.getElementById("modal-box");
    const modal = document.getElementById("modal");
    if (!modalBox || !modal) return;
    modalBox.className = "plain wide";
    const nodes = _buildOverviewNodes(snapshotData, deps, { wide: true });
    wideNode = nodes[0];
    modalBox.replaceChildren(
      ...nodes,
      h("div", { class: "actions" }, h("button", { type: "button", onclick: () => { modal.hidden = true; } }, (overviewGerman ? "Schließen" : "Close")))
    );
    modal.hidden = false;
  };

  const cacheKey = `${deps.deckId || ""}|${deps.branch || ""}|${deps.changeSeq}|${deps.listGen || 0}|${deps.cohort}`;
  const getCached = (slot) => (slot && slot.key === cacheKey ? slot.data : null);

  let landData = getCached(deps.getLandAdvisor());
  let castData = getCached(deps.getCastability());
  let factsData = getCached(deps.getDeckFacts());
  let doctorData = deps.getDeckDoctor ? getCached(deps.getDeckDoctor()) : null;
  let layersData = deps.getLayers();
  const failed = {};

  const buildSnapshot = () => ({
    shape: deps.shape,
    reference: deps.reference,
    deckCards: deps.deckCards(),
    commanderCards: deps.commanderCards(),
    deckRoles: deps.deckRoles,
    pool: deps.pool,
    small: deps.small,
    cohort: deps.cohort,
    combos: deps.combos,
    issues: deps.issues,
    dirty: deps.dirty,
    deckTotal: deps.deckTotal(),
    qty: deps.qty,
    bars: deps.bars,
    landData,
    castData,
    factsData,
    doctorData,
    layersData,
    failed,
  });

  const paint = () => {
    if (!isCurrent(myToken)) return;
    root.replaceChildren(..._buildOverviewNodes(buildSnapshot(), { ...deps, openModalWide }, { wide: false }));
  };

  paint();

  const payload = { cards: entries() };
  const tasks = [];
  if (!landData) {
    tasks.push(
      api("/api/land-advisor", "POST", { cards: payload.cards, owned_only: true, cohort: deps.cohort, min_share: 0.20 })
        .then((res) => { landData = res; deps.setLandAdvisor({ key: cacheKey, seq: deps.changeSeq, cohort: deps.cohort, data: res }); })
        .catch(() => { failed.land = true; })
    );
  }
  if (!castData) {
    tasks.push(
      api("/api/castability", "POST", payload)
        .then((res) => { castData = res; deps.setCastability({ key: cacheKey, data: res }); })
        .catch(() => { failed.cast = true; })
    );
  }
  if (!factsData) {
    tasks.push(
      api("/api/deck-facts", "POST", payload)
        .then((res) => { factsData = res; deps.setDeckFacts({ key: cacheKey, data: res }); })
        .catch((err) => { failed.facts = true; fail(err); })
    );
  }
  if (!doctorData) {
    tasks.push(
      api("/api/deck-doctor", "POST", { commander: deps.commander, cards: payload.cards, cohort: deps.cohort, limit: 5 })
        .then((res) => { doctorData = res; if (deps.setDeckDoctor) deps.setDeckDoctor({ key: cacheKey, data: res }); })
        .catch(() => { failed.doctor = true; })
    );
  }
  if (!layersData && deps.commander) {
    tasks.push(
      api(`/api/layers?commander=${encodeURIComponent(deps.commander)}`)
        .then((res) => { layersData = res; deps.setLayers(res); })
        .catch(() => null)
    );
  }
  if (tasks.length) {
    await Promise.all(tasks);
    paint();
    if (isCurrent(myToken) && wideNode?.isConnected && !document.getElementById("modal").hidden) openModalWide(buildSnapshot());
  }
}
