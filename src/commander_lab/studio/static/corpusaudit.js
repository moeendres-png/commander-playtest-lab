"use strict";

const corpusauditGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// "Formale Prüfung der Quelldecks" (#1549): a hint under the cohort comparison of the deck
// builder. Per cohort (source, bracket, variant, each listed on its own, never crossed or added
// up) how many of the counted source decks bound to Chulane have a formal finding: card count not 100,
// Chulane missing in the commander section, a card that is not legal, a card outside the colour
// identity. Decks with a finding stay in every denominator; nothing is removed from the figures
// above. Counts come from GET /api/corpus-audit (the section of the data report), with n of N
// and the date of the card facts; a missing value is "unbekannt", never 0. Decks bound to another
// commander or to none are not audited; their counts are named on their own line.
// DOM only through h() and text nodes; numbers only through StudioUI.num.
// Rendered by app.js (renderCompare) through mountCorpusAudit(slot, deps).

const CORPUS_AUDIT_COMMANDER = "Chulane, Teller of Tales";
const CORPUS_AUDIT_SCHEMA = "studio-corpus-audit-1";
const CORPUS_AUDIT_REASONS = [
  ["card_count_not_100", (corpusauditGerman ? "nicht 100 Karten" : "deck does not have 100 cards")],
  ["commander_not_chulane", (corpusauditGerman ? "Chulane nicht in der Commander-Sektion" : "Chulane missing from the commander section")],
  ["card_not_legal", (corpusauditGerman ? "Karte nicht legal (auch Spielstein-Zeilen)" : "card not legal (including token entries)")],
  ["outside_identity", (corpusauditGerman ? "Karte außerhalb der Farbidentität" : "card outside color identity")],
];
const CORPUS_AUDIT_DIMENSIONS = [
  ["source", (corpusauditGerman ? "Nach Quelle" : "By source")],
  ["bracket", (corpusauditGerman ? "Nach Bracket" : "By bracket")],
  ["variant", (corpusauditGerman ? "Nach Variante" : "By variant")],
];

// The audit answer of this page load (and the load in flight, so two renders ask once); a failed
// load is not kept, so the next render retries.
let corpusAuditAnswer = null;
let corpusAuditLoading = null;

const corpusAuditCount = (value) => (typeof value === "number" ? StudioUI.num(value, 0) : (corpusauditGerman ? "unbekannt" : "unknown"));
// n of N; without a denominator (missing or 0 decks) the share is "unbekannt", never "0 von 0".
const corpusAuditShare = (count, of) => (typeof of === "number" && of > 0 ? (corpusauditGerman ? `${corpusAuditCount(count)} von ${corpusAuditCount(of)}` : `${corpusAuditCount(count)} of ${corpusAuditCount(of)}`) : (corpusauditGerman ? "unbekannt" : "unknown"));

function corpusAuditFacts(data) {
  const date = typeof data.card_facts_snapshot_date === "string" ? data.card_facts_snapshot_date : (corpusauditGerman ? "unbekannt" : "unknown");
  if (date === "unknown" || date === "unbekannt") return (corpusauditGerman ? "Stand der Kartenfakten: unbekannt." : "Card facts as of: unknown.");
  const age = typeof data.card_facts_age_days === "number" ? (corpusauditGerman ? ` (${StudioUI.num(data.card_facts_age_days, 0)} Tage alt)` : ` (${StudioUI.num(data.card_facts_age_days, 0)} days old)`) : "";
  return (corpusauditGerman ? `Stand der Kartenfakten (jüngster Abruf): ${date}${age}.` : `Card facts as of latest fetch: ${date}${age}.`);
}

// Counted decks outside the audit, as their own figures (never added to the audit N).
function corpusAuditBinding(h, data) {
  const binding = data.binding;
  if (!binding || typeof binding !== "object") return [];
  return [h("p", { class: "note", id: "corpus-audit-binding" },
    (corpusauditGerman ? `Nicht mitgezählt: ${corpusAuditCount(binding.other_commander_decks)} Quelldecks mit anderer Bindung (anderer Commander oder Commander-Paar, auch mit Chulane), ${corpusAuditCount(binding.unbound_decks)} nicht gebunden (von ${corpusAuditCount(binding.of)} gezählten Quelldecks des Stores).` : `Not included: ${corpusAuditCount(binding.other_commander_decks)} source decks bound to another commander or commander pair (including pairs with Chulane), and ${corpusAuditCount(binding.unbound_decks)} unbound (of ${corpusAuditCount(binding.of)} counted source decks in the store).`))];
}

function corpusAuditSummary(h, data) {
  const status = data.status || {};
  const reasons = CORPUS_AUDIT_REASONS.map(([key, label]) => {
    const row = (data.by_reason || {})[key] || {};
    const open = typeof row.not_measurable === "number" && row.not_measurable > 0 ? (corpusauditGerman ? `, ${StudioUI.num(row.not_measurable, 0)} nicht messbar` : `, ${StudioUI.num(row.not_measurable, 0)} not measurable`) : "";
    return h("li", {}, `${label}: ${corpusAuditShare(row.count, row.of)}${open}`);
  });
  const counted = typeof status.of === "number" && status.of > 0;
  return [
    h("p", { id: "corpus-audit-total" }, !counted
      ? (corpusauditGerman ? "Formale Befunde der gezählten, an Chulane gebundenen Quelldecks: unbekannt (keine gezählten Quelldecks)." : "Formal findings for counted Chulane source decks: unknown (no counted source decks).")
      : (corpusauditGerman ? `Von ${corpusAuditCount(status.of)} gezählten, an Chulane gebundenen Quelldecks haben ${corpusAuditCount(status.befund)} einen Befund, ${corpusAuditCount(status.unbekannt)} sind nicht vollständig messbar (unbekannt), ${corpusAuditCount(status.ohne_befund)} ohne Befund.` : `Of ${corpusAuditCount(status.of)} counted source decks bound to Chulane: ${corpusAuditCount(status.befund)} with a finding, ${corpusAuditCount(status.unbekannt)} not fully measurable (unknown), and ${corpusAuditCount(status.ohne_befund)} without a finding.`)),
    h("ul", { class: "muted" }, reasons),
    ...corpusAuditBinding(h, data),
    h("p", { class: "note", id: "corpus-audit-facts" }, corpusAuditFacts(data)),
  ];
}

function corpusAuditTable(h, data, cohortName) {
  const rows = [];
  for (const [dimension, title] of CORPUS_AUDIT_DIMENSIONS) {
    const values = (data.by_cohort_dimension || {})[dimension] || {};
    const names = Object.keys(values).sort((a, b) => a.localeCompare(b));
    if (!names.length) continue;
    rows.push(h("tr", {}, h("th", { colspan: "4" }, title)));
    for (const value of names) {
      const row = values[value];
      // With unmeasurable decks in the group the finding count is a lower bound.
      const atLeast = typeof row.unbekannt === "number" && row.unbekannt === 0 ? "" : (corpusauditGerman ? "mindestens " : "at least ");
      rows.push(h("tr", {},
        h("td", {}, value === "unbekannt" ? (corpusauditGerman ? "ohne Angabe (unbekannt)" : "not specified (unknown)") : cohortName(`${dimension}:${value}`)),
        h("td", { class: "num" }, corpusAuditCount(row.decks)),
        h("td", { class: "num" }, (corpusauditGerman ? `davon ${atLeast}${corpusAuditShare(row.befund, row.decks)} mit Befund` : `of which ${atLeast}${corpusAuditShare(row.befund, row.decks)} with a finding`)),
        h("td", { class: "num" }, corpusAuditCount(row.unbekannt))));
    }
  }
  if (!rows.length) return h("p", { class: "muted" }, (corpusauditGerman ? "Keine Gruppen: unbekannt." : "No groups: unknown."));
  return h("div", { class: "table-wrap" }, h("table", { id: "corpus-audit-table" },
    h("thead", {}, h("tr", {}, h("th", {}, (corpusauditGerman ? "Gruppe" : "Group")), h("th", { class: "num" }, (corpusauditGerman ? "Quelldecks" : "Source decks")), h("th", { class: "num" }, (corpusauditGerman ? "Befund" : "Findings")), h("th", { class: "num" }, (corpusauditGerman ? "unbekannt" : "Unknown")))),
    h("tbody", {}, rows)));
}

// Returns false when the answer cannot be read (the caller then forgets it and loads again).
function renderCorpusAudit(slot, data, deps) {
  const { h, cohortName } = deps;
  if (!data || data.schema !== CORPUS_AUDIT_SCHEMA || !data.status) {
    slot.replaceChildren(h("p", { class: "muted" }, (corpusauditGerman ? "Formale Prüfung der Quelldecks: unbekannt (Antwort nicht lesbar)." : "Formal audit of source decks: unknown (unreadable response).")));
    return false;
  }
  slot.replaceChildren(
    h("h3", {}, (corpusauditGerman ? "Formale Prüfung der Quelldecks (Hinweis)" : "Formal audit of source decks")),
    ...corpusAuditSummary(h, data),
    corpusAuditTable(h, data, cohortName),
    h("p", { class: "note" }, (corpusauditGerman ? "Nur ein Hinweis: Decks mit Befund bleiben in jeder Zahl oben mitgezählt. Ein Deck kann in mehreren Gruppen derselben Reihe stehen; die Zeilen werden nicht addiert. Gruppen verschiedener Reihen (Quelle, Bracket, Variante) werden nie gemischt." : "For information only: decks with findings remain included in all counts above. A deck can belong to several groups within one breakdown, so rows are not added. The source, bracket, and variant breakdowns are never combined.")));
  return true;
}

function corpusAuditForget() {
  corpusAuditAnswer = null;
  corpusAuditLoading = null;
}

const corpusAuditFailed = (h) => h("p", { class: "muted" }, (corpusauditGerman ? "Formale Prüfung der Quelldecks: unbekannt (nicht geladen). Beim nächsten Öffnen wird neu geladen." : "Formal audit of source decks: unknown (could not load). Reopen to retry."));

// Loads the answer once and fills the slot. Only for Chulane: the audit counts the Chulane
// corpus, so for another commander the slot stays empty (no number is shown against it).
// A broken answer (wrong schema or a structure that cannot be drawn) is not kept either.
async function mountCorpusAudit(slot, deps) {
  if (deps.commander !== CORPUS_AUDIT_COMMANDER) return;
  if (!corpusAuditAnswer) {
    slot.replaceChildren(deps.h("p", { class: "muted" }, (corpusauditGerman ? "Formale Prüfung der Quelldecks wird geladen …" : "Loading the formal audit of source decks …")));
    try {
      corpusAuditLoading = corpusAuditLoading || deps.api("/api/corpus-audit");
      corpusAuditAnswer = await corpusAuditLoading;
    } catch (error) {
      corpusAuditForget();
      slot.replaceChildren(corpusAuditFailed(deps.h));
      return;
    }
  }
  try {
    if (!renderCorpusAudit(slot, corpusAuditAnswer, deps)) corpusAuditForget();
  } catch (error) {
    corpusAuditForget();
    slot.replaceChildren(corpusAuditFailed(deps.h));
  }
}
