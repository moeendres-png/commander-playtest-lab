"use strict";
// Single-page deck state overview (#1404 option 9): curve vs cohort, lands & sources vs
// colour pips & castability (with the tapped land classes, WP-4), role coverage on both sides, bracket check, data gaps,
// data freshness, and simulator readiness — strictly descriptive counts with denominators
// and provenance, zero total score, zero verdict, CSP-safe DOM creation via h().

function _ovPct(value) {
  return value === null || value === undefined ? "unknown" : `${StudioUI.num(100 * value, 1)} %`;
}

function _ovSpan(entry, digits = 1) {
  if (!entry || entry.median === undefined || entry.median === null) return "unknown";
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
  return Object.hasOwn(OVERVIEW_LAYER_LABELS, layer.key) ? OVERVIEW_LAYER_LABELS[layer.key] : layer.layer || layer.key;
}

function _buildOverviewNodes(data, deps, options = {}) {
  const { h, cohortName, roleName, openCard, openModalWide } = deps;
  const {
    shape, reference, deckCards, commanderCards, deckRoles, pool, small, cohort,
    combos, issues, dirty, landData, castData, factsData, layersData, deckTotal, qty, bars,
  } = data;

  const isWide = Boolean(options.wide);
  const deckCounted = reference && reference.decks_counted ? reference.decks_counted : 0;
  const smallCohort = deckCounted > 0 && deckCounted < small;

  const headerCard = h("div", { class: "card-box overview-head" },
    h("h4", {},
      h("span", {}, `Deck overview · ${cohortName(cohort)}`),
      h("span", { class: "chips" },
        h("span", { class: "pill " + (deckTotal === 100 ? "good" : deckTotal > 100 ? "bad" : "warn") }, `${StudioUI.num(deckTotal, 0)} / 100 cards`),
        dirty ? h("span", { class: "pill warn" }, "unsaved draft") : h("span", { class: "pill good" }, "saved revision"),
        smallCohort ? h("span", { class: "pill warn" }, `small group (${StudioUI.num(deckCounted, 0)} < ${StudioUI.num(small, 0)})`) : null,
        !isWide && openModalWide ? h("button", { type: "button", class: "small", onclick: () => openModalWide(data) }, "Expand view") : null)),
    h("p", { class: "note" }, "All figures are measured counts and probabilities with their denominators and sources. No overall score or rating."));

  // A: Grundstruktur & Manakurve vs. Vergleichsgruppe
  const kpiRow = h("div", { class: "kpi-row" },
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, "Lands"),
      h("div", { class: "kpi-value" }, StudioUI.num(shape ? shape.lands : 0, 0)),
      h("div", { class: "kpi-sub" }, `Comparison: ${_ovSpan(reference && reference.lands, 1)}`)),
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, "Creatures"),
      h("div", { class: "kpi-value" }, StudioUI.num(shape && shape.types ? (shape.types.Creature || 0) : 0, 0)),
      h("div", { class: "kpi-sub" }, `Comparison: ${_ovSpan(reference && reference.creatures, 1)}`)),
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, "Average mana value (excluding lands)"),
      h("div", { class: "kpi-value" }, shape && shape.mana_value !== null && shape.mana_value !== undefined ? StudioUI.num(shape.mana_value, 2) : "unknown"),
      h("div", { class: "kpi-sub" }, `Comparison: ${_ovSpan(reference && reference.mana_value, 2)}`)),
    h("div", { class: "kpi-card" },
      h("div", { class: "kpi-label" }, "Source decks (denominator)"),
      h("div", { class: "kpi-value" }, StudioUI.num(deckCounted, 0)),
      h("div", { class: "kpi-sub" }, reference && reference.decks ? `of ${StudioUI.num(reference.decks, 0)} in the group` : "no comparison data")));

  const curveVals = shape && shape.curve ? [0, 1, 2, 3, 4, 5, 6, 7].map((k) => shape.curve[String(k)] || 0) : [0, 0, 0, 0, 0, 0, 0, 0];
  const dp = shape && shape.draw_probabilities && shape.draw_probabilities.opening_7 ? shape.draw_probabilities : null;
  const drawNote = dp
    ? `Opening hand (7 cards, no mulligan): ≥ 2 lands ${_ovPct(dp.opening_7.at_least_2_lands)} · 3–4 lands ${_ovPct(dp.opening_7.between_3_and_4_lands)} · turn 3 ≥ 3 lands ${_ovPct(dp.turn_3_draw_9 && dp.turn_3_draw_9.at_least_3_lands)}`
    : "Land-draw probabilities are calculated once the main deck is valid.";

  const secCurve = h("div", { class: "card-box" },
    h("h4", {}, h("span", {}, "1. Curve and deck structure"), h("span", { class: "muted" }, "Deck vs. median (p25–p75)")),
    kpiRow,
    ...bars(curveVals, ["0", "1", "2", "3", "4", "5", "6", "7+"]),
    h("p", { class: "note" }, drawNote));

  // B: Länder + Quellen vs. Farbsymbole & Farbwahrscheinlichkeit auf Kurve
  const manaChildren = [h("h4", {}, h("span", {}, "2. Mana base and on-curve colors"), h("span", { class: "muted" }, "Lands / sources / Karsten 2022"))];
  if (landData && landData.deck) {
    const group = (landData.groups || []).find((g) => g.cohort === cohort);
    const colourRows = (landData.deck.colours || []).map((entry) => {
      const grpCol = group && group.colours ? group.colours[entry.colour] : null;
      const pipCmp = grpCol ? `${StudioUI.num(entry.pips, 0)} (comparison: ${StudioUI.num(grpCol.pips.median, 1)})` : StudioUI.num(entry.pips, 0);
      const viaSearch = entry.search_sources ? ` +${StudioUI.num(entry.search_sources, 0)} fetch lands` : "";
      const landCmp = (grpCol ? `${StudioUI.num(entry.land_sources, 0)} (comparison: ${StudioUI.num(grpCol.land_sources.median, 1)})` : StudioUI.num(entry.land_sources, 0)) + viaSearch;
      return h("tr", {},
        h("td", {}, h("span", { class: `ms ms-${entry.colour}` }, entry.colour)),
        h("td", { class: "num" }, pipCmp),
        h("td", { class: "num" }, landCmp),
        h("td", { class: "num" }, StudioUI.num(entry.other_sources, 0) + (entry.modal_sources ? ` (+${StudioUI.num(entry.modal_sources, 0)})` : "")));
    });
    if (colourRows.length) {
      manaChildren.push(h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Color"), h("th", { class: "num" }, "Symbols"), h("th", { class: "num", title: "Lands that produce the color themselves (same count in the comparison group). +n: fetch lands that can find that color in the deck, a calculation assumption not used in the comparison." }, "Lands"), h("th", { class: "num" }, "Other"))),
          h("tbody", {}, colourRows))));
      if (landData.deck.lands_search) manaChildren.push(h("p", { class: "note" }, `+n fetch lands: ${StudioUI.num(landData.deck.lands_search, 0)} fetch lands count as sources for each color a matching land in the deck can produce (calculation assumption, not a rules ruling; comparison counts direct sources only).`));
    } else {
      manaChildren.push(h("p", { class: "muted" }, "No colored symbols or sources were counted."));
    }
    if (landData.deck.lands_unknown_colours) {
      manaChildren.push(h("p", { class: "note" }, `${StudioUI.num(landData.deck.lands_unknown_colours, 0)} lands without color data (unknown, never counted as zero).`));
    }
  } else {
    manaChildren.push(h("p", { class: "muted" }, "Land analysis is loading or unavailable …"));
  }

  if (castData && castData.opening_hand) {
    const hand = castData.opening_hand;
    manaChildren.push(h("p", { class: "note" }, `Keepable opening hand (${typeof castHandRuleText === "function" ? castHandRuleText(hand.rule) : hand.rule}): ${_ovPct(hand.p_keepable)} (${StudioUI.num(hand.lands, 0)} lands, ${StudioUI.num(hand.early_actions, 0)} early plays).`));
    (castData.commander || []).forEach((cmd) => {
      manaChildren.push(h("p", { class: "note overview-commander-curve" }, cmd.known
        ? `Commander ${cmd.name} (${cmd.mana_cost}) on curve, turn ${StudioUI.num(cmd.turn, 0)}: ${_ovPct(cmd.p_on_curve)} with direct sources (land drops ${_ovPct(cmd.p_land_drops)} × colors ${_ovPct(cmd.p_colours_given_lands)}), with fetch lands ${_ovPct(cmd.with_search && cmd.with_search.p_on_curve)}; from the command zone, without commander tax.`
        : `Commander ${cmd.name}: on-curve chance unknown (${typeof castReasonText === "function" ? castReasonText(cmd.reason) : cmd.reason}).`));
    });
    if (castData.tapped && castData.tapped.of) {
      const tc = castData.tapped.counts || {};
      const of = StudioUI.num(castData.tapped.of, 0);
      manaChildren.push(h("p", { class: "note overview-tapped" }, `Lands entering tapped (from rules text): always ${StudioUI.num(tc.immer_getappt || 0, 0)} of ${of}, conditional ${StudioUI.num(tc.bedingt_getappt || 0, 0)} of ${of}, class unknown: ${StudioUI.num(tc.unbekannt || 0, 0)} of ${of}. Quotes and turn 1–2 color access are in the Metrics tab.`));
    }
    const reqs = (castData.requirements || []).slice(0, 8);
    if (reqs.length) {
      manaChildren.push(h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Cost"), h("th", { class: "num" }, "Sources"), h("th", { class: "num" }, "Land drops"), h("th", { class: "num" }, "Direct colors*"), h("th", { class: "num", title: "Fetch lands counted as sources (calculation assumption; see Metrics tab)" }, "With fetch lands*"))),
          h("tbody", {}, reqs.map((item) => h("tr", {},
            h("td", { class: "nowrap" }, item.label, ` T${item.turn}`),
            h("td", { class: "num" }, Object.entries(item.sources || {}).map(([c, n]) => `${c} ${StudioUI.num(n, 0)}`).join(" · ")),
            h("td", { class: "num" }, _ovPct(item.p_land_drops)),
            h("td", { class: "num" }, _ovPct(item.p_colours_given_lands)),
            h("td", { class: "num" }, _ovPct(item.with_search && item.with_search.p_colours_given_lands))))))));
    }
    if (castData.cards_unknown_mana_value || castData.lands_unknown_colours) {
      manaChildren.push(h("p", { class: "note" }, `Unknown inputs: ${StudioUI.num(castData.cards_unknown_mana_value || 0, 0)} cards with no mana value, ${StudioUI.num(castData.lands_unknown_colours || 0, 0)} lands without color data.`));
    }
  }
  const secMana = h("div", { class: "card-box" }, ...manaChildren);

  // C: Rollen-Abdeckung auf beiden Seiten (Deck + Vergleich + Pool)
  const ownNonlandCards = deckCards.filter((card) => card.group !== "Land");
  const ownNonlandTotal = ownNonlandCards.reduce((sum, card) => sum + qty(card.card_id), 0);
  const ownWithRole = ownNonlandCards.filter((card) => card.roles && card.roles.length).reduce((sum, card) => sum + qty(card.card_id), 0);
  // The Bauplan counts the collection only; this view counts what the pool shows, so it names it.
  const poolBasis = deps.includeUnowned ? "Pool (collection and unowned cards, toggle on)" : "Pool (collection)";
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
    h("h4", {}, h("span", {}, "3. Role coverage (both sides)"), h("span", { class: "muted" }, "Deck vs. group and pool")),
    h("p", { class: "note" }, `Deck: ${StudioUI.num(ownWithRole, 0)} / ${StudioUI.num(ownNonlandTotal, 0)} nonland cards with a Tagger role · Group median: ${reference && reference.role_coverage_median !== undefined && reference.role_coverage_median !== null ? StudioUI.numFlex(reference.role_coverage_median, 1) : "unknown"} · ${poolBasis}: ${StudioUI.num(poolWithRole, 0)} / ${StudioUI.num(poolTotal, 0)} cards with known roles.`),
  ];
  if (topRoles.length) {
    roleChildren.push(h("div", { class: "table-wrap" },
      h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Role"), h("th", { class: "num" }, "Deck"), h("th", { class: "num" }, "Comparison"), h("th", { class: "num" }, "Pool (n/N)"))),
        h("tbody", {}, topRoles.map((role) => h("tr", {},
          h("td", {}, roleName(role)),
          h("td", { class: "num" }, StudioUI.num(deckRoles[role] || 0, 0)),
          h("td", { class: "num" }, _ovSpan(refRoles[role], 1)),
          h("td", { class: "num" }, `${StudioUI.num(poolRoleCounts[role] || 0, 0)}/${StudioUI.num(poolTotal, 0)}`)))))));
  } else {
    roleChildren.push(h("p", { class: "muted" }, "No role data loaded."));
  }
  const secRoles = h("div", { class: "card-box" }, ...roleChildren);

  // D: Bracket-Check & Kombos
  const bracketChildren = [h("h4", {}, h("span", {}, "4. Bracket check and combos"), h("span", { class: "muted" }, "Facts, not a bracket assignment"))];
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
    const twoText = two.count === null ? "unknown (no list)" : `${StudioUI.num(two.count, 0)} / ${StudioUI.num(two.listed, 0)}`;
    bracketChildren.push(
      h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Feature"), h("th", { class: "num" }, "Count (n/N)"), h("th", {}, "Notes / names"))),
          h("tbody", {},
            h("tr", {},
              h("td", {}, "Game Changer"),
              h("td", { class: "num" }, `${StudioUI.num(gc.count, 0)} / ${StudioUI.num(gc.of, 0)}` + (gc.unknown ? ` (+${StudioUI.num(gc.unknown, 0)} ?)` : "")),
              h("td", {}, (gc.cards || []).map((c) => c.name).join(", ") || "–")),
            h("tr", {},
              h("td", {}, "Extra turns"),
              h("td", { class: "num" }, `${StudioUI.num(br.extra_turns.count, 0)} / ${StudioUI.num(br.extra_turns.of, 0)}`),
              h("td", {}, (br.extra_turns.cards || []).map((c) => c.name).join(", ") || "–")),
            h("tr", {},
              h("td", {}, "Mass land denial"),
              h("td", { class: "num" }, `${StudioUI.num(br.mass_land_denial.count, 0)} / ${StudioUI.num(br.mass_land_denial.of, 0)}`),
              h("td", {}, (br.mass_land_denial.cards || []).map((c) => c.name).join(", ") || "–")),
            h("tr", {},
              h("td", {}, "Tutors (Tagger)"),
              h("td", { class: "num" }, `${StudioUI.num(tut.count, 0)} / ${StudioUI.num(tut.of, 0)}`),
              h("td", {}, tut.land_search ? `including ${StudioUI.num(tut.land_search, 0)} land tutors` : "–")),
            h("tr", {},
              h("td", {}, "Two-card combos"),
              h("td", { class: "num" }, twoText),
              h("td", {}, (two.combos || []).map((c) => (c.cards || []).join(" + ")).join(" · ") || "–"))))),
      h("p", { class: "chips mt-2" }, ...limitBadges));
  } else {
    bracketChildren.push(h("p", { class: "muted" }, "Loading bracket facts …"));
  }
  if (combos && combos.listed) {
    bracketChildren.push(h("p", { class: "note" },
      `Commander Spellbook combos: ${StudioUI.num((combos.complete || []).length, 0)} of ${StudioUI.num(combos.listed, 0)} complete in the deck · ${StudioUI.num((combos.one_missing || []).length, 0)} missing exactly one card · Pool shells: ${StudioUI.num((combos.pool_shells || []).length, 0)}.`));
  }
  const secBracket = h("div", { class: "card-box" }, ...bracketChildren);

  // E: Datenlücken, Datenfrische & Simulator-Bereitschaft
  const allUnique = [...commanderCards, ...deckCards];
  const simUnknown = allUnique.filter((c) => c.sim_status && c.sim_status !== "OK");
  const simUnknownExplicit = allUnique.filter((c) => !c.sim_status);
  const simReadyCount = allUnique.length - simUnknown.length - simUnknownExplicit.length;

  const gapsChildren = [h("h4", {}, h("span", {}, "5. Data gaps, freshness, and simulator"), h("span", { class: "muted" }, "unknown ≠ 0"))];
  if (factsData && factsData.data_gaps) {
    const dg = factsData.data_gaps;
    const labels = dg.reason_labels || {};
    const nonzeroReasons = Object.entries(dg.by_reason || {}).filter(([, val]) => val && val.count > 0);
    gapsChildren.push(h("p", { class: "note" }, `Data gaps (excluding the commander): ${StudioUI.num(dg.cards_with_gaps, 0)} of ${StudioUI.num(dg.cards_checked, 0)} cards have at least one gap.`));
    if (nonzeroReasons.length) {
      gapsChildren.push(h("div", { class: "table-wrap" },
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Missing data"), h("th", { class: "num" }, "Cards (n/N)"))),
          h("tbody", {}, nonzeroReasons.map(([key, val]) => h("tr", {}, h("td", {}, typeof deckFactsGapLabel === "function" ? deckFactsGapLabel(key, labels) : labels[key] || key), h("td", { class: "num" }, `${StudioUI.num(val.count, 0)} / ${StudioUI.num(val.of, 0)}`)))))));
    }
  } else {
    gapsChildren.push(h("p", { class: "muted" }, "Loading data gaps …"));
  }

  const simPillClass = simUnknown.length === 0 && simUnknownExplicit.length === 0 ? "pill good" : "pill warn";
  gapsChildren.push(h("p", { class: "mt-2" },
    h("span", { class: simPillClass }, `Simulator readiness: ${StudioUI.num(simReadyCount, 0)} / ${StudioUI.num(allUnique.length, 0)} unique cards supported`),
    simUnknown.length ? ` · not ready: ${simUnknown.slice(0, 5).map((c) => `${c.name} (${StudioUI.simStatusLabel(c.sim_status)})`).join(", ")}${simUnknown.length > 5 ? " …" : ""}` : null));

  if (issues && issues.length) {
    gapsChildren.push(h("p", { class: "note" }, `Data check: ${StudioUI.num(issues.length, 0)} findings. See the Check tab.`));
  }
  if (layersData && Array.isArray(layersData.layers)) {
    const missingLayers = layersData.layers.filter((l) => l.status === "MISSING");
    const presentCount = layersData.layers.filter((l) => l.status !== "MISSING" && l.status !== "NOT_PROVIDED").length;
    gapsChildren.push(h("p", { class: "note" },
      `Data layers in the store: ${StudioUI.num(presentCount, 0)} of ${StudioUI.num(layersData.layers.length, 0)} present` +
      (missingLayers.length ? ` (missing: ${missingLayers.slice(0, 6).map(overviewLayerLabel).join(", ")}${missingLayers.length > 6 ? " …" : ""})` : " (no required layer empty).")));
  }
  if (combos && combos.sources && combos.sources.length) {
    const src = combos.sources[0];
    gapsChildren.push(h("p", { class: "note" }, `Combo snapshot: ${src.snapshot_date || (src.imported_at || "").slice(0, 10)} (${src.title}).`));
  }

  // Clickable names hint for cards with gaps if in wide view
  if (isWide && factsData && factsData.data_gaps && factsData.data_gaps.gaps && factsData.data_gaps.gaps.length) {
    const dg = factsData.data_gaps;
    const labels = dg.reason_labels || {};
    gapsChildren.push(h("details", { class: "mt-2" },
      h("summary", {}, `Cards with data gaps (${StudioUI.num(dg.gaps.length, 0)})`),
      h("ul", { class: "note" }, dg.gaps.slice(0, 20).map((item) => h("li", {},
        h("a", { href: "#", class: "nm", onclick: (ev) => { ev.preventDefault(); openCard(item.card_id); } }, item.name),
        ": ", (item.reasons || []).map((k) => typeof deckFactsGapLabel === "function" ? deckFactsGapLabel(k, labels) : labels[k] || k).join(" · "))))));
  }
  const secGaps = h("div", { class: "card-box" }, ...gapsChildren);

  // F: Lücken-Ausgleich (unter p25 / über p75) aus freiem Pool
  const doctorData = data.doctorData;
  const docChildren = [h("h4", {}, h("span", {}, "6. Addressing gaps (p25–p75)"), h("span", { class: "muted" }, "Available pool · n/N"))];
  if (!doctorData) {
    docChildren.push(h("p", { class: "muted" }, "Checking for differences …"));
  } else if (!doctorData.remedies || !doctorData.remedies.length) {
    docChildren.push(h("p", { class: "note" }, "No checked metric falls below the comparison group's p25 or above its p75."));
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
          h("span", { class: "muted ml-1" }, `Deck: ${StudioUI.num(rem.deck_value, valDigits)} · Comparison: ${_ovSpan(rem.span, spanDigits)}`),
          cands.length
            ? h("div", { class: "table-wrap" },
              h("table", {},
                h("thead", {}, h("tr", {}, h("th", {}, "Available pool card"), h("th", { class: "num" }, "MV"), h("th", { class: "num" }, "Source decks (n/N)"), h("th", {}, ""))),
                h("tbody", {}, cands.map((cand) => {
                  const pCard = deps.poolCardById ? deps.poolCardById(cand.card_id) : null;
                  return h("tr", {},
                    h("td", { class: pCard ? "name" : "", onclick: () => openCard(cand.card_id) }, cand.name),
                    h("td", { class: "num" }, cand.mana_value === null || cand.mana_value === undefined ? "–" : StudioUI.numFlex(cand.mana_value, 2)),
                    h("td", { class: "num" }, cand.decks !== null && cand.of ? `${StudioUI.num(cand.decks, 0)}/${StudioUI.num(cand.of, 0)}` : "unknown"),
                    h("td", {}, pCard && deps.add ? h("button", { type: "button", class: "small", onclick: () => deps.add(pCard) }, "+") : null));
                }))))
            : h("p", { class: "muted" }, "No suitable available card in the pool."))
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

  const openModalWide = (snapshotData) => {
    const modalBox = document.getElementById("modal-box");
    const modal = document.getElementById("modal");
    if (!modalBox || !modal) return;
    modalBox.className = "plain wide";
    modalBox.replaceChildren(
      ..._buildOverviewNodes(snapshotData, deps, { wide: true }),
      h("div", { class: "actions" }, h("button", { type: "button", onclick: () => { modal.hidden = true; } }, "Close"))
    );
    modal.hidden = false;
  };

  const cacheKey = `${deps.deckId || ""}|${deps.branch || ""}|${deps.changeSeq}|${deps.cohort}`;
  const getCached = (slot) => (slot && slot.key === cacheKey ? slot.data : null);

  let landData = getCached(deps.getLandAdvisor());
  let castData = getCached(deps.getCastability());
  let factsData = getCached(deps.getDeckFacts());
  let doctorData = deps.getDeckDoctor ? getCached(deps.getDeckDoctor()) : null;
  let layersData = deps.getLayers();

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
        .catch(() => null)
    );
  }
  if (!castData) {
    tasks.push(
      api("/api/castability", "POST", payload)
        .then((res) => { castData = res; deps.setCastability({ key: cacheKey, data: res }); })
        .catch(() => null)
    );
  }
  if (!factsData) {
    tasks.push(
      api("/api/deck-facts", "POST", payload)
        .then((res) => { factsData = res; deps.setDeckFacts({ key: cacheKey, data: res }); })
        .catch((err) => { fail(err); return null; })
    );
  }
  if (!doctorData) {
    tasks.push(
      api("/api/deck-doctor", "POST", { commander: deps.commander, cards: payload.cards, cohort: deps.cohort, limit: 5 })
        .then((res) => { doctorData = res; if (deps.setDeckDoctor) deps.setDeckDoctor({ key: cacheKey, data: res }); })
        .catch(() => null)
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
  }
}
