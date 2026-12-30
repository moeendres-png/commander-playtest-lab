"use strict";
// "Karten-Auswertung aus Partien" (#1526): per-card win share with the card in the first dealt
// hand versus without, read-only from GET /api/outcomes. Cohort SIMULATED_RESULT only; never
// mixed with usage/tournament figures and never part of the tier list (weight 0).
// DOM only through h() and text nodes; numbers only through StudioUI.num / StudioUI.pct.
// Rendered by app.js (Simulation tab) through renderCardOutcomes(slot, deps).
// Per deck state (#1657): the answer names its known stands (deck_hash) and "Stand unbekannt"
// apart; several stands are only shown stratified (strata = number of stands), never added.
// Per table size (#1683): a stratum is (deck state, table size); every stratum names its table
// size, strata of another table size are never combined, and logs without a table size stand
// apart as "Tischgröße unbekannt" with their own n/N (unknown_strata).
// Per table size (#1694): the answer carries one table per table size (cohorts); the deck states
// of one table size are combined stratified in their own section, two table sizes never share
// one. Every stratum is shown once, inside the section of its table size.
// Per pilot fingerprint (#1687): a stratum is (deck state, table size, pilot fingerprint); a
// change of the pilot gives separate strata (no 409), each naming its fingerprint (short hash);
// logs without one stand apart as "Pilot unbekannt". Sections are per table size and pilot
// fingerprint. The axes come from OUTCOMES_AXES, pinned to card_outcomes.STRATUM_AXES by a test.
// Games with a human seat (#1662, PLAYED_GAME) are their own cohort: counted in no figure here,
// named apart with their own n and origin (played_cohort); a missing count reads "unbekannt".

function outcomesCopy(english, german) {
  return typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english;
}
// A sentence the server wrote, in the page language (ui.js holds the map).
function outcomesServer(text) {
  if (!text || !outcomesCopy(true, false) || typeof StudioUI === "undefined" || !StudioUI.englishError) return text;
  // the unknown values of a stratum stand inside English warnings
  const axes = { Stand: "revision", Tischgröße: "table size", Pilot: "pilot" };
  return StudioUI.englishError(String(text)).replace(/(Stand|Tischgröße|Pilot) unbekannt/g, (_, axis) => `${axes[axis]} unknown`);
}

const OUTCOMES_CARD_ORDER = { MEASURED: 0, INSUFFICIENT_SAMPLE: 1 };
const OUTCOMES_DIM_THRESHOLD = 30;
const OUTCOMES_BIAS_WARNING = outcomesCopy(
  "Rates for drawn cards are biased by exposure (won games are longer); "
  + "rates for played cards overstate finishers. What counts is the difference with its CI, not the raw rate.",
  "Gezogen-Raten sind expositionsverzerrt (gewonnene Partien sind länger); "
  + "Gespielt-Raten überzeichnen Finisher. Entscheidend ist die Differenz mit CI, nicht die Roh-Rate.");

const OUTCOMES_QUAL_LABELS = {
  QUALIFIED: outcomesCopy("QUALIFIED", "QUALIFIED (qualifiziert)"),
  BRIDGE_AHEAD_OF_QUALIFICATION: outcomesCopy("BRIDGE_AHEAD_OF_QUALIFICATION (bridge newer than the qualification)", "BRIDGE_AHEAD_OF_QUALIFICATION (Bridge neuer als Qualifizierung)"),
};

const outcomesDeckHash = (revisionId) => {
  if (!revisionId || typeof revisionId !== "string") return outcomesCopy("unknown", "unbekannt");
  const at = revisionId.indexOf("@");
  return at >= 0 && at + 1 < revisionId.length ? revisionId.slice(at + 1) : revisionId;
};

const outcomesPp = (value) =>
  value === null || value === undefined ? outcomesCopy("too little data", "zu wenig Daten") : `${value >= 0 ? "+" : ""}${StudioUI.num(value, 1)} pp`;

const outcomesPpInterval = (ci) =>
  Array.isArray(ci) && ci.length === 2 ? `[${outcomesPp(ci[0])}; ${outcomesPp(ci[1])}]` : outcomesCopy("too little data", "zu wenig Daten");

const outcomesPctInterval = (rate, ci) => {
  if (rate === null || rate === undefined) return outcomesCopy("too little data", "zu wenig Daten");
  const pct = StudioUI.pct(rate);
  if (!Array.isArray(ci) || ci.length !== 2) return pct;
  return `${pct} [${StudioUI.pct(ci[0])}; ${StudioUI.pct(ci[1])}]`;
};

const outcomesRatio = (wins, games) => {
  if (games === null || games === undefined || games <= 0) return outcomesCopy("unknown", "unbekannt");
  const w = Number.isInteger(wins) ? StudioUI.num(wins, 0) : StudioUI.num(wins, 1);
  return `${w} / ${StudioUI.num(games, 0)}`;
};

const outcomesInt = (value) => (typeof value === "number" ? StudioUI.num(value, 0) : outcomesCopy("unknown", "unbekannt"));

const outcomesShortHash = (value) =>
  typeof value === "string" && value ? (value.length > 12 ? `${value.slice(0, 12)}…` : value) : outcomesCopy("unknown", "unbekannt");

// The table size of a stratum (#1683): read from the log header, never guessed.
const outcomesTableSize = (value) =>
  Number.isInteger(value) && value > 0
    ? outcomesCopy(`Table size: ${StudioUI.num(value, 0)} ${value === 1 ? "seat" : "seats"}`, `Tischgröße: ${StudioUI.num(value, 0)} ${value === 1 ? "Sitz" : "Sitze"}`)
    : outcomesCopy("Table size unknown", "Tischgröße unbekannt");

// The strata axes of card_outcomes.STRATUM_AXES in its order (#1687; a test pins field, order,
// pooled and the unknown label to it). `text` names a known value, `detail` explains an unknown one.
const outcomesKnownText = (value) => typeof value === "string" && value !== "";
const OUTCOMES_AXES = [
  {
    field: "deck_hash", name: outcomesCopy("deck revision", "Deck-Stand"), unknown: outcomesCopy("Revision unknown", "Stand unbekannt"), pooled: true,
    detail: outcomesCopy("games without a deck hash in the log", "Partien ohne Deck-Hash im Protokoll"),
    known: outcomesKnownText, text: (v) => outcomesCopy(`Deck revision ${outcomesShortHash(v)}`, `Deck-Stand ${outcomesShortHash(v)}`),
  },
  {
    field: "table_size", name: outcomesCopy("table size", "Tischgröße"), unknown: outcomesCopy("Table size unknown", "Tischgröße unbekannt"), pooled: false,
    detail: outcomesCopy("log header without a complete seat list", "Protokollkopf ohne vollständige Sitzliste"),
    known: (v) => Number.isInteger(v) && v > 0, text: (v) => outcomesTableSize(v),
  },
  {
    field: "pilot_fingerprint", name: outcomesCopy("pilot fingerprint", "Pilot-Fingerabdruck"), unknown: outcomesCopy("Pilot unknown", "Pilot unbekannt"), pooled: false,
    detail: outcomesCopy("log header without a pilot fingerprint, from before the fingerprint existed", "Protokollkopf ohne Pilot-Fingerabdruck, aus der Zeit vor dem Fingerabdruck"),
    known: outcomesKnownText, text: (v) => outcomesCopy(`Pilot fingerprint ${outcomesShortHash(v)}`, `Pilot-Fingerabdruck ${outcomesShortHash(v)}`),
  },
];
const OUTCOMES_CELL_AXES = OUTCOMES_AXES.filter((axis) => !axis.pooled);

// "a", "a und b", "a, b und c"
const outcomesAnd = (items) =>
  items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")} ${outcomesCopy("and", "und")} ${items[items.length - 1]}`;
const outcomesAxisNames = (axes = OUTCOMES_AXES) => outcomesAnd(axes.map((axis) => axis.name));
const outcomesAxisKnown = (axis, stratum) => axis.known(stratum[axis.field]);
const outcomesAxisText = (axis, stratum, detail = false) => {
  if (outcomesAxisKnown(axis, stratum)) return axis.text(stratum[axis.field]);
  return detail ? `${axis.unknown} (${axis.detail})` : axis.unknown;
};
// The cell of a table (#1687): its value of every axis that is never pooled.
const outcomesCellName = (table) => OUTCOMES_CELL_AXES.map((axis) => outcomesAxisText(axis, table)).join(" · ");

const OUTCOMES_APART_SENTENCE = outcomesCopy("Every stratum is listed below on its own with n/N and provenance.", "Jede Schicht steht unten einzeln mit n/N und Herkunft.");
const OUTCOMES_CELL_SENTENCE = outcomesCopy(`Deck revisions with the same combination of ${outcomesAxisNames(OUTCOMES_CELL_AXES)} are combined stratified below in a section of their own.`, `Deck-Stände derselben Kombination aus ${outcomesAxisNames(OUTCOMES_CELL_AXES)} werden unten in einem eigenen Abschnitt geschichtet zusammengeführt.`);

// Why strata of several table sizes stay apart (#1683): the base win rate differs.
function outcomesTableSizeReason(values) {
  const sizes = Array.isArray(values) ? values.filter((v) => Number.isInteger(v) && v > 0) : [];
  const list = sizes.map((v) => StudioUI.num(v, 0)).join(", ");
  const bases = sizes.map((v) => outcomesCopy(`with ${StudioUI.num(v, 0)} seats 1/${StudioUI.num(v, 0)}`, `bei ${StudioUI.num(v, 0)} Sitzen 1/${StudioUI.num(v, 0)}`)).join(", ");
  return outcomesCopy(
    `Not combined: the games come from different table sizes (${list || "unknown"} seats). `
    + `Each table size has a different base win rate${bases ? ` (${bases})` : ""}, so they are never pooled.`,
    `Nicht zusammengeführt: Die Partien stammen von verschiedenen Tischgrößen (${list || outcomesCopy("unknown", "unbekannt")} Sitze). `
    + `Jede Tischgröße hat eine andere Basis-Siegrate${bases ? ` (${bases})` : ""}, deshalb werden sie nie zusammengefasst.`);
}

// Why strata of several pilot fingerprints stay apart (#1687): the pilot changed.
function outcomesPilotReason(values) {
  const prints = Array.isArray(values) ? values.filter(outcomesKnownText) : [];
  const list = prints.map((v) => outcomesShortHash(v)).join(", ");
  return outcomesCopy(
    `Not combined: the pilot fingerprint changed (${list || "unknown"}). `
    + "The games come from different versions of the pilot (after a change to its code or its data). "
    + "The pilot helps decide the result, so games of different pilots are never counted together; "
    + "instead of refusing the analysis, each pilot fingerprint stands as a stratum of its own.",
    `Nicht zusammengeführt: Der Pilot-Fingerabdruck wechselte (${list || outcomesCopy("unknown", "unbekannt")}). `
    + "Die Partien stammen von verschiedenen Ständen des Piloten (nach einer Änderung an seinem Code oder seinen Daten). "
    + "Der Pilot bestimmt das Ergebnis mit, deshalb werden Partien verschiedener Piloten nie zusammengezählt; "
    + "statt die Auswertung abzulehnen, steht jeder Pilot-Fingerabdruck als eigene Schicht da.");
}

const OUTCOMES_AXIS_REASONS = { table_size: outcomesTableSizeReason, pilot_fingerprint: outcomesPilotReason };

// Why strata were not combined (#1687 review P3-3): the reasons card_outcomes gives in English
// for pods, provenance and unknown axes, and their German wording; an unforeseen reason is shown
// as it is.
const OUTCOMES_REASONS_DE = [
  [/^the deck states were played against different pod sets/,
    () => "Die Deck-Stände wurden gegen verschiedene Gegner-Tische (Pods) gespielt; andere Gegner ergeben andere Siegraten, deshalb nicht zusammengeführt."],
  [/^the deck states differ in (.+?) \(or mix it\)/,
    (m) => `Die Deck-Stände unterscheiden sich in der Herkunft (${m[1]}) oder mischen sie; deshalb nicht zusammengeführt.`],
  [/^a deck state has unknown provenance \((.+)\)/,
    (m) => `Ein Deck-Stand hat unbekannte Herkunft (${m[1]}); unbekannt ist nicht gleich, deshalb nicht zusammengeführt.`],
  [/^a stratum has (.+): unknown is not equal/,
    (m) => `Eine Schicht hat eine unbekannte Achse (${m[1]}); unbekannt ist nicht gleich, deshalb nicht zusammengeführt.`],
  [/^no game names /,
    () => `Keine Partie nennt ${outcomesAxisNames()} zugleich; es gibt keine Schicht mit bekannten Achsen, alle Partien stehen unten getrennt.`],
];
function outcomesReasonText(reason) {
  const text = String(reason);
  if (outcomesCopy(true, false)) return `Not combined: ${outcomesServer(text)}`;
  for (const [pattern, german] of OUTCOMES_REASONS_DE) {
    const match = text.match(pattern);
    if (match) return `Nicht zusammengeführt: ${german(match)}`;
  }
  return `Nicht zusammengeführt: ${text}`;
}

// Logs without a pilot fingerprint (#1687 review P2-1): what happened, why not combining them is
// more honest than before, and what to do.
const OUTCOMES_PILOT_UNKNOWN_TEXT = outcomesCopy(
  "Pilot unknown: these games were recorded before the pilot fingerprint existed. Which version of the pilot played them "
  + "is not documented: the old pilot version always stayed “1.0.0”, even when the pilot changed. "
  + "Unknown is not equal: their figures stay visible below for each revision (own n/N), but they are never added to a known "
  + "pilot and not combined into one row across several deck revisions, because different pilots could have been "
  + "mixed. What to do: play again with the current pilot; then the games carry a pilot fingerprint and "
  + "the stratified row appears again.",
  "Pilot unbekannt: Diese Partien wurden vor dem Pilot-Fingerabdruck aufgezeichnet. Welcher Stand des Piloten sie gespielt hat, "
  + "ist nicht belegt: Die alte Pilot-Version blieb immer „1.0.0“, auch wenn sich der Pilot änderte. "
  + "Unbekannt ist nicht gleich: Ihre Zahlen bleiben je Stand unten sichtbar (eigene n/N), sie werden aber nie zu einem bekannten "
  + "Piloten addiert und nicht zu einer Zeile über mehrere Deck-Stände zusammengefasst, weil dabei verschiedene Piloten gemischt "
  + "worden sein könnten. Was tun: mit dem aktuellen Piloten neu spielen; dann tragen die Partien einen Pilot-Fingerabdruck und "
  + "die geschichtete Zeile erscheint wieder.");

// The reasons of a not-pooled answer whose cell axes differ, or [] (then the raw reason).
function outcomesDifferingReasons(pooling) {
  const listed = Array.isArray(pooling.differing_axes) ? pooling.differing_axes : [];
  const axes = listed.length || !pooling.differing_axis
    ? listed
    : [{ field: pooling.differing_axis, values: pooling.differing_values }];
  const texts = axes
    .filter((axis) => axis && OUTCOMES_AXIS_REASONS[axis.field])
    .map((axis) => OUTCOMES_AXIS_REASONS[axis.field](axis.values));
  return texts.length && texts.length === axes.length ? [...texts, OUTCOMES_APART_SENTENCE, OUTCOMES_CELL_SENTENCE] : [];
}

const outcomesCohorts = (data) => (Array.isArray(data.cohorts) ? data.cohorts : []);

// The base win rate of a table size in words (#1694): 1/n with n seats.
const outcomesBaseRate = (size) =>
  Number.isInteger(size) && size > 0
    ? outcomesCopy(`Base win rate with ${StudioUI.num(size, 0)} ${size === 1 ? "seat" : "seats"}: 1/${StudioUI.num(size, 0)}`, `Basis-Siegrate bei ${StudioUI.num(size, 0)} ${size === 1 ? "Sitz" : "Sitzen"}: 1/${StudioUI.num(size, 0)}`)
    : outcomesCopy("Base win rate unknown", "Basis-Siegrate unbekannt");

// What a cell's figures were counted for (#1661): "Gezählt für 5 Sitze"; an unknown size is named.
const outcomesCountedFor = (size) =>
  Number.isInteger(size) && size > 0
    ? outcomesCopy(`Counted for ${StudioUI.num(size, 0)} ${size === 1 ? "seat" : "seats"}`, `Gezählt für ${StudioUI.num(size, 0)} ${size === 1 ? "Sitz" : "Sitze"}`)
    : outcomesCopy("Counted for an unknown table size", "Gezählt für unbekannte Tischgröße");

// One cell (table size and pilot fingerprint, #1694/#1687) as its own section: its own strata
// only, combined stratified when they may be, never together with another cell. Every stratum of
// the cell keeps its own section with n/N and provenance; a single stratum is not shown twice.
function outcomesCohortSection(h, cohort, deps) {
  const stands = Array.isArray(cohort.stands) ? cohort.stands : [];
  const pooling = cohort.pooling || {};
  const pooled = pooling.status === "POOLED";
  const count = StudioUI.num(stands.length, 0);
  const what = pooled
    ? outcomesCopy(`${count} deck revisions stratified (own difference per revision, combined with weights)`, `${count} Deck-Stände geschichtet (je Stand eigene Differenz, gewichtet zusammengeführt)`)
    : stands.length === 1
      ? outcomesCopy("1 deck revision", "1 Deck-Stand")
      : outcomesCopy(`${count} deck revisions not combined`, `${count} Deck-Stände nicht zusammengeführt`);
  const sizeLabel = outcomesCellName(cohort);
  const parts = [
    outcomesCountedFor(cohort.table_size),
    outcomesCopy(`Strata in this section: ${outcomesInt(cohort.strata)}`, `Schichten dieses Abschnitts: ${outcomesInt(cohort.strata)}`),
    outcomesCopy(`Games: ${outcomesInt(cohort.games_total)}`, `Partien: ${outcomesInt(cohort.games_total)}`),
    outcomesCopy(`${outcomesBaseRate(cohort.table_size)}, never mixed with another table size or another pilot fingerprint`, `${outcomesBaseRate(cohort.table_size)}, nie mit einer anderen Tischgröße oder einem anderen Pilot-Fingerabdruck gemischt`),
  ];
  if (pooling.reason) parts.push(outcomesReasonText(pooling.reason));
  if (pooling.method) parts.push(outcomesCopy(`Method: ${pooling.method}`, `Verfahren: ${pooling.method}`));
  const cards = Array.isArray(cohort.cards) ? cohort.cards : [];
  return h("section", {},
    h("h4", {}, `${sizeLabel} · ${what}`),
    h("p", { class: "muted" }, parts.join(" · ")),
    ...(pooled ? outcomesMetadataNodes(h, cohort, `${sizeLabel} · ${what}`, { skipped: false }) : []),
    ...(pooled && cards.length
      ? [outcomesForestPlot(h, cards), outcomesCardTable(h, cards, deps, outcomesCopy(`Card outcomes stratified for ${sizeLabel}`, `Karten-Auswertung geschichtet für ${sizeLabel}`))]
      : []),
    ...stands.map((stand) => outcomesStandSection(h, stand, deps)));
}

const outcomesUnknownStrata = (data) => (Array.isArray(data.unknown_strata) ? data.unknown_strata : []);

// The name of a stratum: one part per axis (deck state, table size, pilot fingerprint), an
// unknown value by its label ("Stand unbekannt", "Tischgröße unbekannt", "Pilot unbekannt").
const outcomesStratumName = (stratum) => OUTCOMES_AXES.map((axis) => outcomesAxisText(axis, stratum)).join(" · ");

// The label of an answer that carries strata (schema 2+): which stratum or strata the top table is.
function outcomesStandLabel(data, baseRevision) {
  const stands = Array.isArray(data.stands) ? data.stands : [];
  const current = (stand) => Array.isArray(stand.revision_ids) && baseRevision && stand.revision_ids.includes(baseRevision);
  if (!stands.length) return outcomesCopy(`no stratum in which ${outcomesAxisNames()} are known (all games apart below)`, `keine Schicht, in der ${outcomesAxisNames()} bekannt sind (alle Partien getrennt unten)`);
  if (stands.length === 1) {
    return outcomesCopy(`Deck revision (hash): ${outcomesShortHash(stands[0].deck_hash)}${current(stands[0]) ? " (selected revision)" : ""} · ${outcomesCellName(stands[0])}`, `Deck-Stand (Hash): ${outcomesShortHash(stands[0].deck_hash)}${current(stands[0]) ? " (gewählter Stand)" : ""} · ${outcomesCellName(stands[0])}`);
  }
  const pooled = data.pooling && data.pooling.status === "POOLED";
  return pooled
    ? outcomesCopy(`${StudioUI.num(stands.length, 0)} deck revisions stratified (own difference per revision, combined with weights) · ${outcomesCellName(data)}`, `${StudioUI.num(stands.length, 0)} Deck-Stände geschichtet (je Stand eigene Differenz, gewichtet zusammengeführt) · ${outcomesCellName(data)}`)
    : outcomesCopy(`${StudioUI.num(stands.length, 0)} strata (${outcomesAxisNames()}) not combined`, `${StudioUI.num(stands.length, 0)} Schichten (${outcomesAxisNames()}) nicht zusammengeführt`);
}

function outcomesStandNote(h, data) {
  const unknown = outcomesUnknownStrata(data);
  const unknownTexts = unknown.length
    ? unknown.map((t) => outcomesCopy(`${outcomesStratumName(t)}: ${outcomesInt(t.games_total)} games (counted apart, never added)`, `${outcomesStratumName(t)}: ${outcomesInt(t.games_total)} Partien (getrennt gezählt, nie addiert)`))
    : [outcomesCopy(`${outcomesAnd(OUTCOMES_AXES.map((axis) => axis.unknown))}: no games`, `${outcomesAnd(OUTCOMES_AXES.map((axis) => axis.unknown))}: keine Partien`)];
  const pooling = data.pooling || {};
  const parts = [outcomesCopy(`Strata (${outcomesAxisNames()}): ${outcomesInt(data.strata)}`, `Schichten (${outcomesAxisNames()}): ${outcomesInt(data.strata)}`), ...unknownTexts];
  const pilotAxis = OUTCOMES_AXES.find((axis) => axis.field === "pilot_fingerprint");
  if (unknown.some((t) => !outcomesAxisKnown(pilotAxis, t))) {
    parts.push(OUTCOMES_PILOT_UNKNOWN_TEXT);
  }
  const reasons = outcomesDifferingReasons(pooling);
  if (reasons.length) parts.push(...reasons);
  else if (pooling.reason) parts.push(outcomesReasonText(pooling.reason));
  if (pooling.method) parts.push(outcomesCopy(`Method: ${pooling.method}`, `Verfahren: ${pooling.method}`));
  return h("p", { class: "muted" }, parts.join(" · "));
}

// #1662: the games with a human seat, apart; never one number with the simulated games above.
function outcomesPlayedNote(h, data) {
  const played = data && data.played_cohort;
  if (!played || typeof played !== "object") {
    return h("p", { class: "muted" },
      outcomesCopy("Games with a human seat (PLAYED_GAME): unknown (answer without cohort information) · included in no figure above", "Mensch-Partien (PLAYED_GAME): unbekannt (Antwort ohne Kohortenangabe) · in keiner Zahl oben enthalten"));
  }
  const unknown = typeof played.games_cohort_unknown === "number" && played.games_cohort_unknown > 0
    ? outcomesCopy(` · games with an unreadable cohort: ${outcomesInt(played.games_cohort_unknown)} (counted in no cohort)`, ` · Partien mit unlesbarer Kohorte: ${outcomesInt(played.games_cohort_unknown)} (in keiner Kohorte gezählt)`)
    : played.games_cohort_unknown === null || played.games_cohort_unknown === undefined
      ? outcomesCopy(" · games with an unreadable cohort: unknown", " · Partien mit unlesbarer Kohorte: unbekannt")
      : "";
  // n counts each game once by its game id, any status; the ended ones are named apart
  const status = typeof played.games === "number"
    ? outcomesCopy(` (finished ${outcomesInt(played.games_finished)}, not finished ${typeof played.games_finished === "number" ? outcomesInt(played.games - played.games_finished) : "unknown"})`, ` (beendet ${outcomesInt(played.games_finished)}, nicht beendet ${typeof played.games_finished === "number" ? outcomesInt(played.games - played.games_finished) : "unbekannt"})`)
    : "";
  return h("p", { class: "muted" },
    outcomesCopy(`Games with a human seat (${played.data_class || "PLAYED_GAME"}, per game ID, every status): n = ${outcomesInt(played.games)}${status} · origin: ${outcomesServer(played.source) || "unknown"} · separate cohort, included in no figure above${unknown}`, `Mensch-Partien (${played.data_class || "PLAYED_GAME"}, je Spiel-ID, jeder Status): n = ${outcomesInt(played.games)}${status} · Herkunft: ${played.source || "unbekannt"} · eigene Kohorte, in keiner Zahl oben enthalten${unknown}`));
}

const outcomesQueryLabel = (queryId, baseRevision, revHash) =>
  baseRevision && queryId === baseRevision
    ? outcomesCopy(`Deck revision (hash): ${revHash}`, `Deck-Stand (Hash): ${revHash}`)
    : outcomesCopy(`via deck ID ${queryId || "unknown"}, deck revision of the games unknown`, `über Deck-ID ${queryId || "unbekannt"}, Deck-Stand der Partien unbekannt`);

function outcomesSortCards(cards) {
  const list = Array.isArray(cards) ? cards.slice() : [];
  return list.sort((a, b) => {
    const oa = OUTCOMES_CARD_ORDER[a.status] ?? 9;
    const ob = OUTCOMES_CARD_ORDER[b.status] ?? 9;
    if (oa !== ob) return oa - ob;
    const ciLow = (row) => {
      if (Array.isArray(row.difference_ci95_pp) && row.difference_ci95_pp.length === 2) return Number(row.difference_ci95_pp[0]);
      const opening = row.splits && typeof row.splits === "object" ? row.splits.opening_hand : null;
      if (opening && typeof opening.ci_low === "number") return opening.ci_low * 100;
      return null;
    };
    const ciA = ciLow(a);
    const ciB = ciLow(b);
    if (ciA !== null && ciB !== null && ciA !== ciB) return ciB - ciA;
    if (ciA !== null && ciB === null) return -1;
    if (ciA === null && ciB !== null) return 1;
    return String(a.card).localeCompare(String(b.card));
  });
}

function outcomesSplitCell(h, split) {
  if (!split || typeof split !== "object") {
    return h("td", { class: "low-n-dim" }, h("span", { class: "muted" }, outcomesCopy("n=0 · too little data", "n=0 · zu wenig Daten")));
  }
  const n = typeof split.exposed === "number" ? split.exposed : 0;
  const dimmed = Boolean(split.dimmed || n < OUTCOMES_DIM_THRESHOLD);
  const ci = split.ci_low !== null && split.ci_low !== undefined && split.ci_high !== null && split.ci_high !== undefined
    ? [split.ci_low, split.ci_high]
    : null;
  const per100 = split.rate_per_100_exposures !== null && split.rate_per_100_exposures !== undefined
    ? outcomesCopy(`${StudioUI.num(split.rate_per_100_exposures, 1)} / 100 exp.`, `${StudioUI.num(split.rate_per_100_exposures, 1)} / 100 Exp.`)
    : outcomesCopy("too little data", "zu wenig Daten");
  return h("td", { class: dimmed ? "low-n-dim" : "" },
    h("div", {}, n > 0 ? outcomesPctInterval(split.win_rate, ci) : outcomesCopy("too little data", "zu wenig Daten")),
    h("div", { class: "muted" }, `n=${StudioUI.num(n, 0)} · ${per100}`));
}

function outcomesCardRow(h, card, deps) {
  const isMeasured = card && card.status === "MEASURED";
  const reasonText = card && card.status === "INSUFFICIENT_SAMPLE"
    ? (card.reason || outcomesCopy("too little data", "zu wenig Daten"))
    : outcomesCopy("unknown status (too little data)", "unbekannter Status (zu wenig Daten)");
  // A row over several deck states (#1657): counts are sums, rates exist only per stand.
  const pooledRow = card && typeof card.strata === "number";

  let diffCell;
  if (!isMeasured) {
    diffCell = h("span", { class: "muted" }, reasonText);
  } else {
    const ci = card.difference_ci95_pp;
    const includesZero = Array.isArray(ci) && ci.length === 2 && ci[0] <= 0 && ci[1] >= 0;
    const totalN = typeof card.games_total === "number"
      ? card.games_total
      : (card.games_in_first_hand || 0) + (card.games_not_in_first_hand || 0);
    diffCell = h("div", {},
      h("div", {}, outcomesPp(card.difference_pp)),
      h("div", { class: "muted" }, outcomesCopy(`95 % interval: ${outcomesPpInterval(ci)}`, `95 %-Intervall: ${outcomesPpInterval(ci)}`)),
      pooledRow ? h("div", { class: "muted" }, outcomesCopy(`stratified over ${StudioUI.num(card.strata, 0)} deck revisions`, `geschichtet über ${StudioUI.num(card.strata, 0)} Deck-Stände`)) : null,
      includesZero ? h("div", { class: "muted" }, outcomesCopy(`no difference detectable at n=${StudioUI.num(totalN, 0)}`, `kein Unterschied nachweisbar bei n=${StudioUI.num(totalN, 0)}`)) : null);
  }

  const rateNote = (rate, ci) => {
    if (!isMeasured) return outcomesCopy("too little data", "zu wenig Daten");
    if (pooledRow) return outcomesCopy("share only per deck revision", "Anteil nur je Deck-Stand");
    return outcomesPctInterval(rate, ci);
  };
  const inCell = h("div", {},
    h("div", {}, outcomesRatio(card.wins_in_first_hand, card.games_in_first_hand)),
    h("div", { class: "muted" }, rateNote(card.rate_in, card.rate_in_ci95)));
  const notCell = h("div", {},
    h("div", {}, outcomesRatio(card.wins_not_in_first_hand, card.games_not_in_first_hand)),
    h("div", { class: "muted" }, rateNote(card.rate_not, card.rate_not_ci95)));

  const nameNode = deps.openCard
    ? h("button", { type: "button", class: "ghost", onclick: () => deps.openCard(card.card) }, card.card)
    : card.card;
  const splits = card && typeof card.splits === "object" && card.splits ? card.splits : null;
  const expN = typeof card.games_in_first_hand === "number" ? card.games_in_first_hand : 0;

  return h("tr", {},
    h("td", {}, nameNode),
    h("td", { class: expN < OUTCOMES_DIM_THRESHOLD ? "low-n-dim" : "" }, `n=${StudioUI.num(expN, 0)}`),
    h("td", { class: expN < OUTCOMES_DIM_THRESHOLD ? "low-n-dim" : "" }, inCell),
    h("td", {}, notCell),
    splits ? outcomesSplitCell(h, splits.drawn) : h("td", { class: "low-n-dim" }, "—"),
    splits ? outcomesSplitCell(h, splits.played) : h("td", { class: "low-n-dim" }, "—"),
    h("td", {}, diffCell));
}

function outcomesCardTable(h, cards, deps, caption) {
  const sorted = outcomesSortCards(cards);
  return h("div", { class: "table-wrap deck-series-scroll" }, h("table", {},
    h("caption", { class: "visually-hidden" }, caption),
    h("thead", {}, h("tr", {},
      h("th", { scope: "col" }, outcomesCopy("Card", "Karte")),
      h("th", { scope: "col" }, outcomesCopy("Exposures n", "Expositionen n")),
      h("th", { scope: "col" }, outcomesCopy("Opening hand (wins incl. draws / n)", "Starthand (Siege inkl. Remis / n)")),
      h("th", { scope: "col" }, outcomesCopy("Not in opening hand (wins incl. draws / n)", "Nicht in Starthand (Siege inkl. Remis / n)")),
      h("th", { scope: "col" }, outcomesCopy("Drawn (WR ± CI, /100)", "Gezogen (WR ± CI, /100)")),
      h("th", { scope: "col" }, outcomesCopy("Played (WR ± CI, /100)", "Gespielt (WR ± CI, /100)")),
      h("th", { scope: "col" }, outcomesCopy("Difference & 95 % interval", "Differenz & 95 %-Intervall")))),
    h("tbody", {}, sorted.map((card) => outcomesCardRow(h, card, deps)))));
}

// The forest plot of the card deltas (Bold-UX S2): the same published figures as the table
// below it — difference and 95 % interval per card, from the same aggregate — as points and
// whiskers on one shared pp axis (symmetric around zero, wide enough for every interval),
// in the table's own order. A card without a measured difference gets no point and no
// whisker, only its "zu wenig Daten" note — never a point at zero.
function outcomesForestRows(cards) {
  const sorted = outcomesSortCards((Array.isArray(cards) ? cards : []).filter((c) => c && typeof c === "object"));
  let domain = 5;
  const rows = sorted.map((c) => {
    const ci = Array.isArray(c.difference_ci95_pp) && c.difference_ci95_pp.length === 2
      ? c.difference_ci95_pp
      : null;
    const measured = c.status === "MEASURED"
      && c.difference_pp !== null && c.difference_pp !== undefined && Number.isFinite(Number(c.difference_pp))
      && ci !== null && Number.isFinite(Number(ci[0])) && Number.isFinite(Number(ci[1]));
    if (measured) domain = Math.max(domain, Math.abs(Number(ci[0])), Math.abs(Number(ci[1])));
    return {
      card: String(c.card || ""),
      measured: Boolean(measured),
      differencePp: measured ? Number(c.difference_pp) : null,
      ci95Pp: measured ? [Number(ci[0]), Number(ci[1])] : null,
    };
  });
  return { domainPp: domain, rows };
}

const OUTCOMES_SVG_NS = "http://www.w3.org/2000/svg";
function outcomesForestPlot(h, cards) {
  const model = outcomesForestRows(cards);
  if (!model.rows.length) return null;
  if (typeof document === "undefined" || typeof document.createElementNS !== "function") return null;
  const mk = (tag, attrs, text) => {
    const node = document.createElementNS(OUTCOMES_SVG_NS, tag);
    for (const [key, value] of Object.entries(attrs || {})) node.setAttribute(key, String(value));
    if (text !== undefined) node.textContent = String(text);
    return node;
  };
  const plotX = 180;
  const plotW = 290;
  const valueX = 478;
  const rowH = 16;
  const height = model.rows.length * rowH + 18;
  const x = (v) => plotX + ((v + model.domainPp) / (2 * model.domainPp)) * plotW;
  const svg = mk("svg", {
    class: "forest-plot",
    viewBox: `0 0 640 ${height}`,
    role: "img",
    "aria-label": outcomesCopy("Forest plot of the card differences: the point is the difference, the line the 95 % interval", "Forest-Plot der Karten-Differenzen: Punkt ist die Differenz, Linie das 95 %-Intervall"),
  });
  svg.append(mk("line", { class: "forest-zero", x1: x(0), y1: 2, x2: x(0), y2: height - 14 }));
  model.rows.forEach((row, i) => {
    const cy = 8 + i * rowH;
    svg.append(mk("text", { class: "forest-name", x: 0, y: cy + 3.5, "font-size": 11 }, row.card));
    if (row.measured) {
      const lo = x(row.ci95Pp[0]);
      const hi = x(row.ci95Pp[1]);
      svg.append(mk("line", { class: "forest-whisker", x1: lo, y1: cy, x2: hi, y2: cy }));
      svg.append(mk("line", { class: "forest-whisker", x1: lo, y1: cy - 3, x2: lo, y2: cy + 3 }));
      svg.append(mk("line", { class: "forest-whisker", x1: hi, y1: cy - 3, x2: hi, y2: cy + 3 }));
      svg.append(mk("circle", { class: "forest-point", cx: x(row.differencePp), cy, r: 3 }));
      svg.append(mk("text", { class: "forest-value", x: valueX, y: cy + 3.5, "font-size": 10 },
        `${outcomesPp(row.differencePp)} ${outcomesPpInterval(row.ci95Pp)}`));
    } else {
      svg.append(mk("text", { class: "forest-value", x: valueX, y: cy + 3.5, "font-size": 10 }, outcomesCopy("too little data", "zu wenig Daten")));
    }
  });
  svg.append(mk("text", { class: "forest-value", x: plotX, y: height - 2, "font-size": 9 }, `−${StudioUI.num(model.domainPp, 0)} pp`));
  svg.append(mk("text", { class: "forest-value", x: x(0) - 3, y: height - 2, "font-size": 9 }, "0"));
  svg.append(mk("text", { class: "forest-value", x: plotX + plotW - 34, y: height - 2, "font-size": 9 }, `+${StudioUI.num(model.domainPp, 0)} pp`));
  return svg;
}

// One stratum as its own section: every axis by its value or its unknown label with the reason
// ("Stand unbekannt", "Tischgröße unbekannt", "Pilot unbekannt"), its own n/N and table.
function outcomesStandSection(h, stand, deps) {
  const known = outcomesKnownText(stand.deck_hash);
  const revisions = Array.isArray(stand.revision_ids) && stand.revision_ids.length ? stand.revision_ids.join(", ") : outcomesCopy("unknown", "unbekannt");
  const axes = OUTCOMES_AXES.map((axis) => outcomesAxisText(axis, stand, true)).join(" · ");
  const head = outcomesCopy(`${axes} · ${outcomesInt(stand.games_total)} games${known ? ` · revisions in the deck builder: ${revisions}` : ""}`, `${axes} · ${outcomesInt(stand.games_total)} Partien${known ? ` · Stände im Deckbauer: ${revisions}` : ""}`);
  const apart = OUTCOMES_AXES.some((axis) => !outcomesAxisKnown(axis, stand)) ? outcomesCopy(" · never added to a known stratum", " · nie zu einer bekannten Schicht addiert") : "";
  const cards = Array.isArray(stand.cards) ? stand.cards : [];
  // Every stratum, the unknown ones included, names its own provenance, qualification and
  // warnings (BRIDGE_AHEAD among them): its numbers are never shown without them.
  const standLabel = known
    ? outcomesCopy(`Deck revision (hash): ${outcomesShortHash(stand.deck_hash)} · ${outcomesCellName(stand)}`, `Deck-Stand (Hash): ${outcomesShortHash(stand.deck_hash)} · ${outcomesCellName(stand)}`)
    : outcomesStratumName(stand);
  return h("details", {},
    h("summary", {}, head + apart),
    ...outcomesMetadataNodes(h, stand, standLabel, { skipped: false }),
    cards.length
      ? outcomesCardTable(h, cards, deps, outcomesCopy(`Card outcomes of one stratum (${outcomesStratumName(stand)})`, `Karten-Auswertung einer Schicht (${outcomesStratumName(stand)})`))
      : h("p", { class: "muted" }, outcomesCopy("No games with opening-hand data (too little data, not 0).", "Keine Partien mit Starthand-Daten (zu wenig Daten, nicht 0).")));
}

// #2567: replays of an identical game are counted once; the rest is named with its denominator.
function outcomesRepeatText(data) {
  const parts = [];
  const of = (count) => outcomesCopy(`${outcomesInt(count)} of ${outcomesInt(data.games_recorded)}`, `${outcomesInt(count)} von ${outcomesInt(data.games_recorded)}`);
  if (data.games_repeated > 0) {
    parts.push(outcomesCopy(`Repeats of identical games not counted: ${of(data.games_repeated)} recorded games`, `Wiederholungen identischer Partien nicht gezählt: ${of(data.games_repeated)} aufgezeichneten Partien`));
  }
  if (data.games_repeat_unchecked > 0 && data.games_recorded > 1) {
    parts.push(outcomesCopy(`Recorded games without a repeat check (counted): ${of(data.games_repeat_unchecked)}`, `Aufgezeichnete Partien ohne Wiederholungsprüfung (gezählt): ${of(data.games_repeat_unchecked)}`));
  }
  return parts.join(" · ");
}

function outcomesMetadataNodes(h, data, queryLabel, options = {}) {
  // a fingerprint ("fp:<sha256>", #1658) by its short hash; a version string of an older log as it is
  const pilots = Array.isArray(data.pilots) && data.pilots.length
    ? data.pilots.map((p) => (String(p).startsWith("fp:") ? outcomesCopy(`Pilot fingerprint ${outcomesShortHash(String(p).slice(3))}`, `Pilot-Fingerabdruck ${outcomesShortHash(String(p).slice(3))}`) : p)).join(", ")
    : outcomesCopy("unknown", "unbekannt");
  const policies = Array.isArray(data.decision_policies) && data.decision_policies.length ? data.decision_policies.join(", ") : outcomesCopy("unknown", "unbekannt");
  const engines = Array.isArray(data.engine_commits) && data.engine_commits.length ? data.engine_commits.join(", ") : outcomesCopy("unknown", "unbekannt");
  const jars = Array.isArray(data.bridge_jar_sha256s) && data.bridge_jar_sha256s.length
    ? data.bridge_jar_sha256s.map((s) => String(s).slice(0, 12)).join(", ")
    : outcomesCopy("unknown", "unbekannt");
  const pods = Array.isArray(data.pods) && data.pods.length
    ? data.pods.map((p) => `${(p.opponents || []).join(" / ") || outcomesCopy("unknown", "unbekannt")} (${outcomesInt(p.games)})`).join("; ")
    : outcomesCopy("unknown", "unbekannt");
  const qual = Array.isArray(data.bridge_qualification_states) && data.bridge_qualification_states.length
    ? data.bridge_qualification_states.map((q) => OUTCOMES_QUAL_LABELS[q] || q).join(", ")
    : outcomesCopy("unknown", "unbekannt");
  const sealed = data.covered_by_sealed_epoch === true ? outcomesCopy("yes", "ja") : data.covered_by_sealed_epoch === false ? outcomesCopy("no", "nein") : outcomesCopy("unknown", "unbekannt");
  const chanceNote = typeof data.comparisons === "number" && data.comparisons > 0
    ? outcomesCopy(` · comparisons: ${StudioUI.num(data.comparisons, 0)} (expected chance findings at 5 %: ${typeof data.expected_chance_findings === "number" ? StudioUI.num(data.expected_chance_findings, 1) : "unknown"})`, ` · Vergleiche: ${StudioUI.num(data.comparisons, 0)} (erwartete Zufallsfunde bei 5 %: ${typeof data.expected_chance_findings === "number" ? StudioUI.num(data.expected_chance_findings, 1) : "unbekannt"})`)
    : "";

  const nodes = [
    h("p", { class: "muted" },
      outcomesCopy(`Cohort: ${data.data_class || "unknown"} · ${queryLabel} · deck ID in the log: ${data.deck_id || "unknown"} · `, `Kohorte: ${data.data_class || "unbekannt"} · ${queryLabel} · Deck-ID im Log: ${data.deck_id || "unbekannt"} · `),
      // skipped logs cannot be told apart by deck state: they are counted for the deck only
      outcomesCopy(`Games: ${outcomesInt(data.games_total)} evaluated, ${options.skipped === false ? "" : `${outcomesInt(data.games_skipped)} skipped, `}without opening hand: ${outcomesInt(data.seats_without_opening_hand)} · `, `Partien: ${outcomesInt(data.games_total)} ausgewertet, ${options.skipped === false ? "" : `${outcomesInt(data.games_skipped)} übersprungen, `}ohne Starthand: ${outcomesInt(data.seats_without_opening_hand)} · `),
      outcomesCopy(`Seeds: ${outcomesInt(data.seeds)} · minimum count per side: ${outcomesInt(data.min_exposed)}${chanceNote}`, `Seeds: ${outcomesInt(data.seeds)} · Mindestzahl je Seite: ${outcomesInt(data.min_exposed)}${chanceNote}`)),
    h("p", { class: "muted" },
      outcomesCopy(`Pilots: ${pilots} · policies: ${policies} · pods: ${pods} · engine: ${engines} · bridge JAR: ${jars} · qualification: ${qual} · sealed epoch: ${sealed}`, `Piloten: ${pilots} · Policies: ${policies} · Pods: ${pods} · Engine: ${engines} · Bridge-JAR: ${jars} · Qualifizierung: ${qual} · Siegel-Epoche: ${sealed}`)),
    h("p", { class: "muted" }, outcomesCopy(`Estimand: ${data.estimand || "unknown"}`, `Schätzgröße (Estimand): ${data.estimand || "unbekannt"}`)),
  ];

  const repeatText = outcomesRepeatText(data);
  if (repeatText) nodes.push(h("p", { class: "muted" }, repeatText));

  if (Array.isArray(data.warnings) && data.warnings.length) {
    nodes.push(h("ul", { class: "note note-compact" }, data.warnings.map((w) => h("li", {}, outcomesServer(w)))));
  }
  return nodes;
}

async function renderCardOutcomes(slot, deps) {
  const { h } = deps;
  const title = outcomesCopy("Card outcomes from games (SIMULATED_RESULT)", "Karten-Auswertung aus Partien (SIMULATED_RESULT)");
  const fixedNote = h("p", { class: "note note-compact" },
    outcomesCopy("SIMULATED_RESULT · provenance class: measured in the engine · exposure random (shuffle), result depends on the pilot (win share with the card in the first dealt hand versus without). ", "SIMULATED_RESULT · Herkunftsklasse: in der Engine gemessen · Exposition zufällig (Mischung), Ergebnis pilotabhängig (Sieganteil mit der Karte in der zuerst ausgeteilten Hand gegen ohne). "),
    outcomesCopy("Applies to these pilots, these pods, this engine version. No rank, no card grade and no part of the tier list (weight 0).", "Gilt für diese Piloten, diese Pods, diese Engine-Version. Kein Rang, keine Kartennote und kein Teil der Tierliste (Gewicht 0)."));
  const revHash = outcomesDeckHash(deps.baseRevision);
  slot.replaceChildren(h("h3", {}, title), fixedNote, h("p", { class: "muted" }, outcomesCopy("loading …", "lädt …")));

  if (!deps.deckId) {
    slot.replaceChildren(h("h3", {}, title), fixedNote, h("p", { class: "muted" }, outcomesCopy("No deck selected (unknown).", "Kein Deck gewählt (unbekannt).")));
    return false;
  }

  let queryId = deps.deckId;
  try {
    const decksPayload = await deps.api("/api/outcomes/decks");
    const available = new Set((decksPayload && Array.isArray(decksPayload.decks) ? decksPayload.decks : []).map((d) => d.deck_id));
    if (deps.baseRevision && available.has(deps.baseRevision)) {
      queryId = deps.baseRevision;
    }
  } catch (_err) {
    // Fall back to deps.deckId if /api/outcomes/decks is unavailable.
  }

  const queryLabel = outcomesQueryLabel(queryId, deps.baseRevision, revHash);

  let data = null;
  try {
    data = await deps.api(`/api/outcomes?deck_id=${encodeURIComponent(queryId)}`);
  } catch (error) {
    const describe = outcomesCopy(StudioUI.englishError, StudioUI.germanError);
    const detailText = error && error.detail
      ? outcomesServer(String(error.detail))
      : (typeof describe === "function" ? describe(error) : "");
    const detail = detailText ? `: ${detailText}` : "";
    slot.replaceChildren(h("h3", {}, title), fixedNote,
      h("p", { class: "muted" }, outcomesCopy(`${queryLabel} · the analysis could not be loaded (unknown, not 0)${detail}.`, `${queryLabel} · Auswertung konnte nicht geladen werden (unbekannt, nicht 0)${detail}.`)));
    return false;
  }

  const dirtyNote = deps.dirty
    ? h("p", { class: "note note-compact" }, outcomesCopy("Note: the current draft has unsaved changes; the analysis covers only the saved revision.", "Hinweis: Der aktuelle Entwurf hat ungespeicherte Änderungen; die Auswertung bezieht sich nur auf den gespeicherten Stand."))
    : null;
  // Schema 2+ (#1657, #1683) names its strata; an answer without them keeps the old label.
  const perStand = Array.isArray(data.stands);
  const label = perStand ? outcomesCopy(`via deck ID ${queryId || "unknown"} · ${outcomesStandLabel(data, deps.baseRevision)}`, `über Deck-ID ${queryId || "unbekannt"} · ${outcomesStandLabel(data, deps.baseRevision)}`) : queryLabel;
  const meta = outcomesMetadataNodes(h, data, label);
  const standNote = perStand ? outcomesStandNote(h, data) : null;
  const playedNote = outcomesPlayedNote(h, data);
  const sections = [];
  const cohorts = perStand ? outcomesCohorts(data) : [];
  if (perStand) {
    // Several cells (#1694, #1687): one section per table size and pilot fingerprint holds its
    // strata; otherwise the strata stand in one list as before.
    if (cohorts.length) cohorts.forEach((cohort) => sections.push(outcomesCohortSection(h, cohort, deps)));
    else if (data.stands.length > 1) data.stands.forEach((stand) => sections.push(outcomesStandSection(h, stand, deps)));
    outcomesUnknownStrata(data).forEach((stratum) => sections.push(outcomesStandSection(h, stratum, deps)));
  }

  if (data.status === "NOT_POOLED") {
    slot.replaceChildren(...StudioUI.kids(
      h("h3", {}, title), fixedNote, dirtyNote, ...meta, standNote, playedNote,
      h("p", { class: "muted" }, cohorts.length
        ? outcomesCopy(`Different values of ${outcomesAxisNames(OUTCOMES_CELL_AXES)} are never combined: below, each combination has a section of its own (${StudioUI.num(cohorts.length, 0)} sections) with its own table, figures and provenance.`, `Verschiedene Werte von ${outcomesAxisNames(OUTCOMES_CELL_AXES)} werden nie zusammengeführt: Unten steht je Kombination ein eigener Abschnitt (${StudioUI.num(cohorts.length, 0)} Abschnitte) mit eigener Tabelle, eigener Zahl und Herkunft.`)
        : outcomesCopy(`The strata (${outcomesAxisNames()}) are not combined (see the reason); each stratum is listed below with its own figures.`, `Die Schichten (${outcomesAxisNames()}) werden nicht zusammengeführt (siehe Grund); jede Schicht steht unten mit eigener Zahl.`)),
      ...sections));
    return true;
  }

  if (data.status === "NO_GAMES" || !Array.isArray(data.cards) || !data.cards.length) {
    slot.replaceChildren(...StudioUI.kids(
      h("h3", {}, title), fixedNote, dirtyNote, ...meta, standNote, playedNote,
      h("p", { class: "muted" }, perStand && outcomesUnknownStrata(data).length
        ? outcomesCopy(`${label}: there are no games in which ${outcomesAxisNames()} are known; the other games are listed below under ${OUTCOMES_AXES.map((axis) => `“${axis.unknown}”`).join(" or ")} (counted apart, with their own provenance).`, `Für ${label} liegen keine Partien vor, in denen ${outcomesAxisNames()} bekannt sind; die übrigen Partien stehen unten unter ${OUTCOMES_AXES.map((axis) => `„${axis.unknown}“`).join(" bzw. ")} (getrennt gezählt, mit eigener Herkunft).`)
        : outcomesCopy(`${label}: there are no finished games with opening-hand data yet (too little data, not 0).`, `Für ${label} liegen noch keine abgeschlossenen Partien mit Starthand-Daten vor (zu wenig Daten, nicht 0).`)),
      ...sections));
    return true;
  }

  const biasWarn = h("p", { class: "note note-compact outcomes-bias-warn" }, outcomesServer(data.exposure_bias_warning) || OUTCOMES_BIAS_WARNING);
  const forest = outcomesForestPlot(h, data.cards);
  const table = outcomesCardTable(h, data.cards, deps, outcomesCopy("Card outcomes from simulated games (opening hand versus not in the opening hand)", "Karten-Auswertung aus simulierten Partien (Starthand gegen nicht in Starthand)"));
  slot.replaceChildren(...StudioUI.kids(h("h3", {}, title), fixedNote, biasWarn, dirtyNote, ...meta, standNote, playedNote, forest, table, ...sections));
  return true;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    outcomesDeckHash,
    outcomesPp,
    outcomesPpInterval,
    outcomesPctInterval,
    outcomesRatio,
    outcomesShortHash,
    outcomesBaseRate,
    outcomesCountedFor,
    outcomesStandLabel,
    outcomesStratumName,
    outcomesReasonText,
    outcomesTableSize,
    outcomesPlayedNote,
    outcomesForestRows,
    outcomesForestPlot,
    OUTCOMES_AXES,
    OUTCOMES_BIAS_WARNING,
    OUTCOMES_DIM_THRESHOLD,
    outcomesSortCards,
    outcomesCardRow,
    outcomesCardTable,
    outcomesRepeatText,
    renderCardOutcomes,
  };
}
