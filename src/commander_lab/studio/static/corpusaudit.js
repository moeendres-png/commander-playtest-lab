"use strict";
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
  ["card_count_not_100", "deck does not have 100 cards"],
  ["commander_not_chulane", "Chulane missing from the commander section"],
  ["card_not_legal", "card not legal (including token entries)"],
  ["outside_identity", "card outside color identity"],
];
const CORPUS_AUDIT_DIMENSIONS = [
  ["source", "By source"],
  ["bracket", "By bracket"],
  ["variant", "By variant"],
];

// The audit answer of this page load (and the load in flight, so two renders ask once); a failed
// load is not kept, so the next render retries.
let corpusAuditAnswer = null;
let corpusAuditLoading = null;

const corpusAuditCount = (value) => (typeof value === "number" ? StudioUI.num(value, 0) : "unknown");
// n of N; without a denominator (missing or 0 decks) the share is "unbekannt", never "0 von 0".
const corpusAuditShare = (count, of) => (typeof of === "number" && of > 0 ? `${corpusAuditCount(count)} of ${corpusAuditCount(of)}` : "unknown");

function corpusAuditFacts(data) {
  const date = typeof data.card_facts_snapshot_date === "string" ? data.card_facts_snapshot_date : "unknown";
  if (date === "unknown" || date === "unbekannt") return "Card facts as of: unknown.";
  const age = typeof data.card_facts_age_days === "number" ? ` (${StudioUI.num(data.card_facts_age_days, 0)} days old)` : "";
  return `Card facts as of latest fetch: ${date}${age}.`;
}

// Counted decks outside the audit, as their own figures (never added to the audit N).
function corpusAuditBinding(h, data) {
  const binding = data.binding;
  if (!binding || typeof binding !== "object") return [];
  return [h("p", { class: "note", id: "corpus-audit-binding" },
    `Not included: ${corpusAuditCount(binding.other_commander_decks)} source decks bound to another commander or commander pair (including pairs with Chulane), and ${corpusAuditCount(binding.unbound_decks)} unbound (of ${corpusAuditCount(binding.of)} counted source decks in the store).`)];
}

function corpusAuditSummary(h, data) {
  const status = data.status || {};
  const reasons = CORPUS_AUDIT_REASONS.map(([key, label]) => {
    const row = (data.by_reason || {})[key] || {};
    const open = typeof row.not_measurable === "number" && row.not_measurable > 0 ? `, ${StudioUI.num(row.not_measurable, 0)} not measurable` : "";
    return h("li", {}, `${label}: ${corpusAuditShare(row.count, row.of)}${open}`);
  });
  const counted = typeof status.of === "number" && status.of > 0;
  return [
    h("p", { id: "corpus-audit-total" }, !counted
      ? "Formal findings for counted Chulane source decks: unknown (no counted source decks)."
      : `Of ${corpusAuditCount(status.of)} counted source decks bound to Chulane: ${corpusAuditCount(status.befund)} with a finding, ${corpusAuditCount(status.unbekannt)} not fully measurable (unknown), and ${corpusAuditCount(status.ohne_befund)} without a finding.`),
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
      const atLeast = typeof row.unbekannt === "number" && row.unbekannt === 0 ? "" : "at least ";
      rows.push(h("tr", {},
        h("td", {}, value === "unbekannt" ? "not specified (unknown)" : cohortName(`${dimension}:${value}`)),
        h("td", { class: "num" }, corpusAuditCount(row.decks)),
        h("td", { class: "num" }, `of which ${atLeast}${corpusAuditShare(row.befund, row.decks)} with a finding`),
        h("td", { class: "num" }, corpusAuditCount(row.unbekannt))));
    }
  }
  if (!rows.length) return h("p", { class: "muted" }, "No groups: unknown.");
  return h("div", { class: "table-wrap" }, h("table", { id: "corpus-audit-table" },
    h("thead", {}, h("tr", {}, h("th", {}, "Group"), h("th", { class: "num" }, "Source decks"), h("th", { class: "num" }, "Findings"), h("th", { class: "num" }, "Unknown"))),
    h("tbody", {}, rows)));
}

// Returns false when the answer cannot be read (the caller then forgets it and loads again).
function renderCorpusAudit(slot, data, deps) {
  const { h, cohortName } = deps;
  if (!data || data.schema !== CORPUS_AUDIT_SCHEMA || !data.status) {
    slot.replaceChildren(h("p", { class: "muted" }, "Formal audit of source decks: unknown (unreadable response)."));
    return false;
  }
  slot.replaceChildren(
    h("h3", {}, "Formal audit of source decks"),
    ...corpusAuditSummary(h, data),
    corpusAuditTable(h, data, cohortName),
    h("p", { class: "note" }, "For information only: decks with findings remain included in all counts above. A deck can belong to several groups within one breakdown, so rows are not added. The source, bracket, and variant breakdowns are never combined."));
  return true;
}

function corpusAuditForget() {
  corpusAuditAnswer = null;
  corpusAuditLoading = null;
}

const corpusAuditFailed = (h) => h("p", { class: "muted" }, "Formal audit of source decks: unknown (could not load). Reopen to retry.");

// Loads the answer once and fills the slot. Only for Chulane: the audit counts the Chulane
// corpus, so for another commander the slot stays empty (no number is shown against it).
// A broken answer (wrong schema or a structure that cannot be drawn) is not kept either.
async function mountCorpusAudit(slot, deps) {
  if (deps.commander !== CORPUS_AUDIT_COMMANDER) return;
  if (!corpusAuditAnswer) {
    slot.replaceChildren(deps.h("p", { class: "muted" }, "Loading the formal audit of source decks …"));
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
