"use strict";

const packagesGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Guided 6-step Build Plan (#1404 op. 5), Synergy/Shell Packages (#1404 op. 7),
// Role Coverage (#1413), and Descriptive Upgrade Path (B-2).
// DOM creation uses only h() and textContent; no innerHTML, no mark bias.


const BUILD_PLAN_EN = {
  commander_core: ["1. Commander and deck structure", "Deck size (target: 100), average mana value, and the core of the curve."],
  mana_base: ["2. Mana base and lands", "Land count compared with the middle half (p25–p75) of the comparison group."],
  ramp: ["3. Ramp and mana acceleration", "Mana creatures, mana rocks, land ramp, and cost reduction."],
  card_advantage: ["4. Draw and card advantage", "Card draw, cantrips, selection, and tutors."],
  interaction: ["5. Interaction and protection", "Removal, board wipes, counterspells, protection, and graveyard hate."],
  finishers_curve: ["6. Synergy, combos, and finishers", "Flicker, tokens, anthems, landfall, evasion, mana sinks, and recursion."],
};
const BUILD_PLAN_METRIC = {
  "Deckgröße": "Deck size",
  "Ø Manawert (Nicht-Länder)": "Average mana value (nonlands)",
  "Länder im Deck": "Lands in deck",
};
function buildComparisonNote(value, description) {
  if (packagesGerman && typeof value === "string") return value;
  return typeof value === "string" && value.startsWith("Kein Commander gewählt")
    ? "Choose a commander to see this comparison."
    : description;
}

async function renderBuildPlanTab(body, deps) {
  const { h, api, entries, fail, roleName, openCard, add, poolCardById, cohort, cohortName, token, isCurrent } = deps;
  const myToken = token();
  const busy = typeof StudioUI !== "undefined" && StudioUI.createBusyView
    ? StudioUI.createBusyView({
        title: (packagesGerman ? `6-Schritte-Bauplan (${cohortName(cohort())}) wird berechnet …` : `Preparing six-step build plan (${cohortName(cohort())}) …`),
        stages: [
          { afterSec: 0, text: (packagesGerman ? "Rollen und Kennzahlen des Decks werden geprüft …" : "Checking deck roles and metrics …") },
          { afterSec: 3, text: (packagesGerman ? "Vergleichsspannen und freie Pool-Kandidaten werden ermittelt …" : "Finding comparison ranges and available pool candidates …") },
        ],
        lines: 3,
      })
    : null;
  body.append(h("h3", {}, (packagesGerman ? `Bauplan (${cohortName(cohort())})` : `Build plan (${cohortName(cohort())})`)), busy ? busy.el : h("p", { class: "muted" }, (packagesGerman ? "6-Schritte-Bauplan wird berechnet …" : "Preparing six-step build plan …")));
  let data;
  try {
    data = await api("/api/build-plan", "POST", {
      commander: deps.commander,
      cards: entries(),
      cohort: cohort(),
    });
  } catch (error) {
    if (!isCurrent(myToken)) return;
    body.replaceChildren(h("p", { class: "muted" }, (packagesGerman ? "Bauplan nicht lesbar: " : "Could not load build plan: ") + fail(error, true)));
    return;
  } finally {
    if (busy) busy.stop();
  }
  if (!isCurrent(myToken)) return;
  const nodes = [
    h("h3", {}, (packagesGerman ? `Bauplan · ${cohortName(data.cohort)}` : `Build plan · ${cohortName(data.cohort)}`)),
    h("p", { class: "note" },
      (packagesGerman ? `Vergleichsgruppe: ${StudioUI.num(data.cohort_decks, 0)} Quelldecks · Pool (nur Sammlung, ohne die fehlenden Karten des Schalters) mit bekannter Tagger-Rolle: ${StudioUI.num(data.pool_tagged, 0)}/${StudioUI.num(data.pool_total, 0)}` : `Comparison group: ${StudioUI.num(data.cohort_decks, 0)} source decks · Pool cards with a known Tagger role (collection only, excluding unowned cards): ${StudioUI.num(data.pool_tagged, 0)}/${StudioUI.num(data.pool_total, 0)}`),
      data.small_sample ? h("span", { class: "pill low ml-1" }, (packagesGerman ? `Kleine Stichprobe (< ${StudioUI.num(data.small_denominator, 0)} Decks)` : `Small sample (< ${StudioUI.num(data.small_denominator, 0)} decks)`)) : null),
  ];

  const spanText = (span) => span ? `${StudioUI.num(span.median, 1)} (${StudioUI.num(span.p25, 1)}–${StudioUI.num(span.p75, 1)})` : (packagesGerman ? "unbekannt" : "unknown");
  for (const step of data.steps || []) {
    const statusLabel = step.status === "COMPLETE" ? [(packagesGerman ? "vollständig" : "complete"), "good"]
      : step.status === "IN_SPAN" ? [(packagesGerman ? "in mittlerer Hälfte" : "in middle half"), "good"]
      : step.status === "OPEN" ? [(packagesGerman ? "offen" : "open"), "warn"]
      : [(packagesGerman ? "prüfen" : "check"), "low"];
    const stepBox = h("div", { class: "plan-step card-box" },
      h("div", { class: "actions" }, h("strong", {}, packagesGerman ? step.title : (BUILD_PLAN_EN[step.key] || [step.title])[0]), h("span", { class: `pill ${statusLabel[1]}` }, statusLabel[0])),
      h("p", { class: "note" }, packagesGerman ? step.description : (BUILD_PLAN_EN[step.key] || [null, step.description])[1]));

    if (step.metrics && step.metrics.length) {
      stepBox.append(h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {},
          h("th", {}, (packagesGerman ? "Kennzahl / Rolle" : "Metric / role")),
          h("th", { class: "num" }, (packagesGerman ? "Im Deck" : "In the deck")),
          h("th", { class: "num" }, (packagesGerman ? "Vergleich (p25–p75)" : "Comparison (p25–p75)")),
          h("th", { class: "num" }, (packagesGerman ? "Im Pool belegt" : "Known in the pool")))),
        h("tbody", {}, step.metrics.map((m) => h("tr", {},
          h("td", {}, m.role ? roleName(m.role) : (packagesGerman ? m.label : BUILD_PLAN_METRIC[m.label] || m.label)),
          h("td", { class: "num" }, m.deck === null || m.deck === undefined ? (packagesGerman ? "unbekannt" : "unknown") : StudioUI.num(m.deck, Number.isInteger(m.deck) ? 0 : 2)),
          h("td", { class: "num" }, m.span ? spanText(m.span) : (m.target !== null && m.target !== undefined ? StudioUI.num(m.target, Number.isInteger(m.target) ? 0 : 2) : (packagesGerman ? "unbekannt" : "unknown"))),
          h("td", { class: "num" }, m.pool_total ? `${StudioUI.num(m.pool_tagged, 0)}/${StudioUI.num(m.pool_total, 0)}` : "–")))))));
    }
    const cands = step.free_pool_candidates || [];
    if (cands.length) {
      stepBox.append(h("details", {},
        h("summary", {}, (packagesGerman ? `Freie Pool-Kandidaten (${StudioUI.num(cands.length, 0)} gezeigt)` : `Available pool candidates (${StudioUI.num(cands.length, 0)} shown)`)),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, (packagesGerman ? "Karte" : "Card")), h("th", { class: "num" }, (packagesGerman ? "MW" : "MV")), h("th", { class: "num" }, "Decks (n/N)"), h("th", { class: "num" }, (packagesGerman ? "frei" : "Available")), h("th", {}, ""))),
          h("tbody", {}, cands.map((cand) => {
            const pCard = poolCardById(cand.card_id);
            return h("tr", {},
              h("td", { class: pCard ? "name" : "", onclick: () => { if (pCard) openCard(pCard); } }, cand.name),
              h("td", { class: "num" }, cand.mana_value === null ? "–" : StudioUI.numFlex(cand.mana_value, 2)),
              h("td", { class: "num" }, cand.decks !== null && cand.of ? `${StudioUI.num(cand.decks, 0)}/${StudioUI.num(cand.of, 0)} (${StudioUI.num(100 * cand.share, 0)} %)` : (packagesGerman ? "unbekannt" : "unknown")),
              h("td", { class: "num" }, StudioUI.num(cand.available, 0)),
              h("td", {}, pCard ? h("button", { type: "button", class: "small", onclick: () => add(pCard) }, "+") : null));
          }))))));
    }
    nodes.push(stepBox);
  }

  if (data.role_coverage && data.role_coverage.length) {
    nodes.push(h("details", {},
      h("summary", {}, (packagesGerman ? `Rollen-Belegung im Pool (nur Sammlung, ohne die fehlenden Karten des Schalters: ${StudioUI.num(data.pool_tagged, 0)}/${StudioUI.num(data.pool_total, 0)} Karten belegt)` : `Pool role coverage (collection only, excluding unowned cards: ${StudioUI.num(data.pool_tagged, 0)}/${StudioUI.num(data.pool_total, 0)} cards with known roles)`)),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, (packagesGerman ? "Rolle" : "Role")), h("th", { class: "num" }, (packagesGerman ? "Im Deck" : "In the deck")), h("th", { class: "num" }, (packagesGerman ? "Im Pool (n/N)" : "In the pool (n/N)")), h("th", { class: "num" }, (packagesGerman ? "Vergleich (p25–p75)" : "Comparison (p25–p75)")))),
        h("tbody", {}, data.role_coverage.map((row) => h("tr", {},
          h("td", {}, roleName(row.role)),
          h("td", { class: "num" }, StudioUI.num(row.deck_count, 0)),
          h("td", { class: "num" }, `${StudioUI.num(row.pool_tagged, 0)}/${StudioUI.num(row.pool_total, 0)}`),
          h("td", { class: "num" }, spanText(row.cohort_span)))))))));
  }
  nodes.push(h("p", { class: "note" }, buildComparisonNote(data.meaning, "Six-step build plan based on the comparison-group median and middle half (p25–p75), and Tagger roles in the pool. For guidance only; no required limits.")));
  body.replaceChildren(...nodes);
}

async function renderPackagesUpgradeTab(body, deps) {
  const { h, api, entries, fail, roleName, openCard, add, remove, poolCardById, cohort, cohortName, token, isCurrent } = deps;
  const myToken = token();
  const busy = typeof StudioUI !== "undefined" && StudioUI.createBusyView
    ? StudioUI.createBusyView({
        title: (packagesGerman ? `Pakete & Upgrade-Pfad (${cohortName(cohort())}) werden geladen …` : `Loading packages and upgrades (${cohortName(cohort())}) …`),
        stages: [
          { afterSec: 0, text: (packagesGerman ? "Synergie-Pakete im Korpus werden gesucht …" : "Finding synergy packages in the corpus …") },
          { afterSec: 3, text: (packagesGerman ? "Upgrade-Kandidaten werden gegen dein Deck bewertet …" : "Comparing upgrade candidates with your deck …") },
        ],
        lines: 3,
      })
    : null;
  body.append(h("h3", {}, (packagesGerman ? `Pakete & Upgrade-Pfad (${cohortName(cohort())})` : `Packages and upgrades (${cohortName(cohort())})`)), busy ? busy.el : h("p", { class: "muted" }, (packagesGerman ? "Lädt Synergie-Pakete und Vergleichskandidaten …" : "Loading synergy packages and alternatives …")));
  let pkgData, upgData;
  try {
    [pkgData, upgData] = await Promise.all([
      api("/api/packages", "POST", { commander: deps.commander, cards: entries(), cohort: cohort() }),
      api("/api/upgrade-path", "POST", { commander: deps.commander, cards: entries(), cohort: cohort() }),
    ]);
  } catch (error) {
    if (!isCurrent(myToken)) return;
    body.replaceChildren(h("p", { class: "muted" }, (packagesGerman ? "Pakete nicht lesbar: " : "Could not load packages: ") + fail(error, true)));
    return;
  } finally {
    if (busy) busy.stop();
  }
  if (!isCurrent(myToken)) return;

  const nodes = [
    h("h3", {}, (packagesGerman ? `Kombo- & Synergie-Pakete (${cohortName(pkgData.cohort)})` : `Combo and synergy packages (${cohortName(pkgData.cohort)})`)),
    h("p", { class: "note" }, buildComparisonNote(pkgData.meaning, "Synergy packages come from shared source decks (lift of at least 1.5 or Spellbook partners) and related Spellbook combo shells. Observations only, not a strength or win rating.")),
  ];

  const shells = pkgData.shell_packages || [];
  if (shells.length) {
    nodes.push(h("h4", {}, (packagesGerman ? `Berührte Spellbook-Shells (${StudioUI.num(shells.length, 0)})` : `Related Spellbook shells (${StudioUI.num(shells.length, 0)})`)),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "Shell"), h("th", {}, (packagesGerman ? "Im Deck" : "In the deck")), h("th", {}, (packagesGerman ? "Fehlend / frei im Pool" : "Missing / available in the pool")), h("th", {}, (packagesGerman ? "Ergebnis" : "Result")))),
        h("tbody", {}, shells.map((sh) => {
          const missNodes = (sh.missing_from_deck || []).map((name) => {
            const info = (sh.available_missing || {})[name];
            const pCard = info && info.card_id ? poolCardById(info.card_id) : null;
            return h("span", { class: "inline-item mr-2" },
              name,
              pCard && info.available > 0 ? h("button", { type: "button", class: "small ml-1", onclick: () => add(pCard) }, "+") : null);
          });
          return h("tr", {},
            h("td", {}, `#${sh.shell_id}`),
            h("td", {}, (sh.in_deck || []).join(", ")),
            h("td", {}, sh.complete_in_deck ? h("span", { class: "pill good" }, (packagesGerman ? "vollständig" : "complete")) : missNodes),
            h("td", {}, (sh.produces || []).slice(0, 3).join("; ") || "–"));
        })))));
  }

  const syn = pkgData.synergy_packages || [];
  if (syn.length) {
    nodes.push(h("h4", {}, (packagesGerman ? `Korpus-Synergie-Pakete (${StudioUI.num(syn.length, 0)} Anker im Deck, Lift ≥ 1,5)` : `Corpus synergy packages (${StudioUI.num(syn.length, 0)} deck anchors, lift ≥ 1.5)`)));
    for (const pkg of syn) {
      const anc = pkg.anchor;
      const ancCard = poolCardById(anc.card_id);
      const pBox = h("div", { class: "card-box" },
        h("p", {},
          h("strong", { class: ancCard ? "name" : "", onclick: () => { if (ancCard) openCard(ancCard); } }, anc.name),
          (packagesGerman ? ` · ${StudioUI.num(anc.decks, 0)}/${StudioUI.num(anc.of, 0)} Decks` : ` · ${StudioUI.num(anc.decks, 0)}/${StudioUI.num(anc.of, 0)} decks`),
          anc.small_sample ? h("span", { class: "pill low ml-1" }, (packagesGerman ? `< ${StudioUI.num(pkgData.small_denominator, 0)} Decks` : `< ${StudioUI.num(pkgData.small_denominator, 0)} decks`)) : null));
      if (pkg.in_deck_partners && pkg.in_deck_partners.length) {
        pBox.append(h("p", { class: "note" }, (packagesGerman ? "Bereits im Deck gekoppelt: " : "Already paired in the deck: ") + pkg.in_deck_partners.map((p) => (packagesGerman ? `${p.name} (Lift ${StudioUI.num(p.lift, 3)})` : `${p.name} (lift ${StudioUI.num(p.lift, 3)})`)).join(" · ")));
      }
      if (pkg.free_pool_partners && pkg.free_pool_partners.length) {
        pBox.append(h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, (packagesGerman ? "Freie Pool-Partner" : "Available pool partners")), h("th", { class: "num" }, (packagesGerman ? "gemeinsam (n/N)" : "together (n/N)")), h("th", { class: "num" }, "Lift"), h("th", {}, (packagesGerman ? "Kombo" : "Combo")), h("th", {}, ""))),
          h("tbody", {}, pkg.free_pool_partners.map((partner) => {
            const pCard = poolCardById(partner.card_id);
            return h("tr", {},
              h("td", { class: pCard ? "name" : "", onclick: () => { if (pCard) openCard(pCard); } }, partner.name),
              h("td", { class: "num" }, `${StudioUI.num(partner.both_hits, 0)}/${StudioUI.num(partner.anchor_decks, 0)}`),
              h("td", { class: "num" }, StudioUI.num(partner.lift, 3)),
              h("td", {}, partner.combo_partner ? (packagesGerman ? "ja" : "yes") : "–"),
              h("td", {}, pCard ? h("button", { type: "button", class: "small", onclick: () => add(pCard) }, "+") : null));
          })))));
        if (pkg.free_pool_partners.some((partner) => partner.combo_partner)) pBox.append(h("p", { class: "note" }, packagesGerman ? StudioUI.comboNote.de : StudioUI.comboNote.en));
      }
      nodes.push(pBox);
    }
  } else {
    nodes.push(h("p", { class: "muted" }, (packagesGerman ? "Keine Synergie-Pakete ab Lift 1,5 für die aktuelle Vergleichsgruppe gefunden." : "No synergy packages with lift of at least 1.5 were found in the current comparison group.")));
  }

  nodes.push(h("h3", {}, (packagesGerman ? `Upgrade-Pfad (beschreibender Rollen-Vergleich · ${cohortName(upgData.cohort)})` : `Upgrade path (descriptive role comparison · ${cohortName(upgData.cohort)})`)),
    h("p", { class: "note" }, buildComparisonNote(upgData.meaning, "Descriptive comparison using shared Tagger roles and measured usage in source decks (n/N). Personal marks and notes are ignored. Unknown usage stays separate and is never treated as zero.")));
  if (upgData.small_sample) {
    nodes.push(h("p", { class: "pill low" }, (packagesGerman ? `Kleine Stichprobe (${StudioUI.num(upgData.cohort_decks, 0)} < ${StudioUI.num(upgData.small_denominator, 0)} Decks)` : `Small sample (${StudioUI.num(upgData.cohort_decks, 0)} < ${StudioUI.num(upgData.small_denominator, 0)} decks)`)));
  }
  const swaps = upgData.swap_suggestions || [];
  if (swaps.length) {
    nodes.push(h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {},
        h("th", {}, (packagesGerman ? "Im Deck (niedrigere Quelldeck-Quote)" : "In the deck (lower source-deck share)")),
        h("th", { class: "num" }, "Decks (n/N)"),
        h("th", {}, (packagesGerman ? "Freie Pool-Alternative (gleiche Rolle, höhere Quote)" : "Available pool alternative (same role, higher share)")),
        h("th", { class: "num" }, (packagesGerman ? "Alt. (n/N)" : "Alternative (n/N)")),
        h("th", { class: "num" }, (packagesGerman ? "Δ MW" : "Δ MV")),
        h("th", {}, ""))),
      h("tbody", {}, swaps.map((entry) => {
        const cut = entry.cut;
        const alt = entry.alternatives[0];
        const cutCard = poolCardById(cut.card_id);
        const altCard = poolCardById(alt.card_id);
        const mvDelta = Number(alt.mv_delta);
        const mvDeltaStr = alt.mv_delta === null ? (packagesGerman ? "unbekannt" : "unknown") : mvDelta > 0 ? `+${StudioUI.numFlex(mvDelta, 2)}` : StudioUI.numFlex(mvDelta, 2);
        return h("tr", {},
          h("td", { class: cutCard ? "name" : "", onclick: () => { if (cutCard) openCard(cutCard); } }, cut.name),
          h("td", { class: "num" }, `${StudioUI.num(cut.decks, 0)}/${StudioUI.num(cut.of, 0)} (${StudioUI.num(100 * cut.share, 0)} %)`),
          h("td", { class: altCard ? "name" : "", onclick: () => { if (altCard) openCard(altCard); } },
            alt.name,
            h("div", { class: "muted" }, (packagesGerman ? `Rollen: ${(alt.shared_roles || []).map(roleName).join(", ")}` : `Roles: ${(alt.shared_roles || []).map(roleName).join(", ")}`))),
          h("td", { class: "num" }, `${StudioUI.num(alt.decks, 0)}/${StudioUI.num(alt.of, 0)} (${StudioUI.num(100 * alt.share, 0)} %)`),
          h("td", { class: "num" }, mvDeltaStr),
          h("td", {}, cutCard && altCard ? h("button", {
            type: "button", class: "small",
            onclick: () => { remove(cutCard); add(altCard); },
          }, (packagesGerman ? "Tauschen" : "Swap")) : null));
      })))));
  } else {
    nodes.push(h("p", { class: "muted" }, (packagesGerman ? "Keine Tauschpaare mit höherer Quelldeck-Quote im freien Pool." : "No swaps with higher source-deck share in the available pool.")));
  }

  const staples = upgData.missing_staples || [];
  if (staples.length) {
    nodes.push(h("h4", {}, (packagesGerman ? `Häufige freie Pool-Karten nicht im Deck (${StudioUI.num(staples.length, 0)})` : `Frequently used available pool cards not in the deck (${StudioUI.num(staples.length, 0)})`)),
      h("div", { class: "table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, (packagesGerman ? "Karte" : "Card")), h("th", {}, (packagesGerman ? "Rollen" : "Roles")), h("th", { class: "num" }, "Decks (n/N)"), h("th", { class: "num" }, (packagesGerman ? "frei" : "Available")), h("th", {}, ""))),
        h("tbody", {}, staples.map((st) => {
          const pCard = poolCardById(st.card_id);
          return h("tr", {},
            h("td", { class: pCard ? "name" : "", onclick: () => { if (pCard) openCard(pCard); } }, st.name),
            h("td", {}, (st.roles || []).map(roleName).join(", ") || "–"),
            h("td", { class: "num" }, `${StudioUI.num(st.decks, 0)}/${StudioUI.num(st.of, 0)} (${StudioUI.num(100 * st.share, 0)} %)`),
            h("td", { class: "num" }, StudioUI.num(st.available, 0)),
            h("td", {}, pCard ? h("button", { type: "button", class: "small", onclick: () => add(pCard) }, "+") : null));
        })))));
  }
  const unknown = upgData.unknown_corpus_cards || [];
  if (unknown.length) {
    nodes.push(h("details", {},
      h("summary", {}, (packagesGerman ? `Karten ohne Korpus-Treffer (${StudioUI.num(unknown.length, 0)} — unbekannt, nie als 0 gewertet)` : `Cards with no corpus matches (${StudioUI.num(unknown.length, 0)} — unknown, never counted as zero)`)),
      h("p", { class: "note" }, unknown.map((item) => item.name).join(", "))));
  }
  body.replaceChildren(...nodes);
}
