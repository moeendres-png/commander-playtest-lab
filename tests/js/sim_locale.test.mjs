// The simulation views are English by default and German on request (StudioLocale).
// Renders paired.js, plancost.js, kartenauswertung.js, experiments.js, deckseries.js,
// run_compare.js, zahl.js and the simulation parts of app.js with synthetic data and reads every text and tooltip a person would see.
// SIM_STATIC and SIM_DUMP let a developer render another copy of the files and print the texts.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const STATIC = process.env.SIM_STATIC
  || fileURLToPath(new URL("../../src/commander_lab/studio/static/", import.meta.url));
const source = (name) => readFileSync(path.join(STATIC, name), "utf8");
const between = (text, begin, end) => text.slice(text.indexOf(begin), text.indexOf(end));

function makeDom() {
  const roots = [];
  const h = (tag, props, ...children) => {
    const node = {
      tag, props: {}, children: [], isConnected: true, dataset: {}, disabled: false, hidden: false,
      listeners: {},
      classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
      style: { setProperty() {} },
      append(...more) { this.children.push(...more.flat(9).filter((c) => c !== null && c !== undefined && c !== false)); },
      appendChild(child) { this.append(child); return child; },
      prepend(...more) { this.children.unshift(...more); },
      replaceChildren(...more) { this.children = []; this.append(...more); },
      replaceWith(next) { this.children = [next]; },
      addEventListener(type, fn) { this.listeners[type] = fn; },
      setAttribute(key, value) { this.props[key] = String(value); },
      removeAttribute(key) { delete this.props[key]; },
      getAttribute(key) { return this.props[key] ?? null; },
      hasAttribute(key) { return key in this.props; },
      querySelector: () => null,
      querySelectorAll: () => [],
      focus() {},
      set textContent(value) { this.children = [String(value)]; },
      get textContent() { return this.children.map((c) => (typeof c === "object" ? c.textContent : String(c))).join(""); },
      set className(value) { this.props.class = value; },
    };
    for (const [key, value] of Object.entries(props || {})) {
      node.props[key] = value;
      if (key === "value") node.value = value;
      if (key === "id") roots.push(node);
    }
    node.append(...children);
    return node;
  };
  return { h, byId: (id) => [...roots].reverse().find((n) => n.props.id === id) || null };
}

const SHOWN = ["title", "aria-label", "placeholder", "data-title", "label", "alt"];
function texts(node, out = []) {
  if (node === null || node === undefined || node === false) return out;
  if (Array.isArray(node)) { for (const child of node) texts(child, out); return out; }
  if (typeof node !== "object") { out.push(String(node)); return out; }
  for (const key of SHOWN) if (typeof node.props?.[key] === "string" && node.props[key]) out.push(node.props[key]);
  if (node.tag === "textarea" || node.tag === "input") return texts(node.children, out);
  return texts(node.children, out);
}

function load(language) {
  const dom = makeDom();
  const documentStub = {
    documentElement: { lang: language, dataset: { studioPane: "simulate" } },
    addEventListener() {},
    removeEventListener() {},
    getElementById: (id) => dom.byId(id),
    createElement: (tag) => dom.h(tag),
    createElementNS: (_ns, tag) => dom.h(tag),
    createTextNode: (text) => String(text),
    createDocumentFragment: () => dom.h("fragment"),
    querySelector: () => null,
    querySelectorAll: () => [],
    body: dom.h("body"),
  };
  const context = {
    console, URLSearchParams, setTimeout: () => 0, clearTimeout() {},
    document: documentStub,
    location: { pathname: "/index.html", search: "" },
    localStorage: { getItem: () => null, setItem() {} },
    navigator: { language },
    StudioLocale: { language, text: (en, de) => (language === "de" ? de : en) },
  };
  context.window = context;
  context.globalThis = context;
  vm.createContext(context);
  const run = (code) => vm.runInContext(code, context);
  for (const name of ["ui.js", "zahl.js", "cohort.js", "run_compare.js", "plancost.js", "paired.js", "experiments.js", "deckseries.js", "kartenauswertung.js"]) run(source(name));
  const app = source("app.js");
  run(between(app, "// BEGIN batch-interim", "// END batch-interim"));
  run(between(app, "// BEGIN batch-table", "// END batch-table"));
  run(between(app, "function renderBatchEngineHint(", "function renderDeck("));
  run(`${between(app, "function recordedGameRow(", "const api = StudioUI.request;")}`);
  run(`function buildCopy(english, german) { return StudioLocale.text(english, german); }`);
  context.h = dom.h;
  return { context, dom, run };
}

// ---------- fixtures: the server writes these sentences in German ----------
const BIAS = "Gezogen-Raten sind expositionsverzerrt (gewonnene Partien sind länger); Gespielt-Raten überzeichnen Finisher. Entscheidend ist die Differenz mit CI, nicht die Roh-Rate.";
const MIXED_PILOT = "Partien ohne Pilot-Fingerabdruck (aus der Zeit vor dem Fingerabdruck) nennen an einem Deck-Stand verschiedene Pilot-Versionen. Ohne Fingerabdruck lassen sie sich nicht in Schichten je Pilot trennen, und Partien verschiedener Piloten werden nie zusammengezählt. Deshalb zeigt die Auswertung für dieses Deck gar keine Zahlen, auch nicht für die Schichten mit Fingerabdruck (unbekannt, nicht 0). Ausweg: die älteren Protokolle ohne Fingerabdruck aus dem Spiele-Ordner verschieben oder mit dem aktuellen Piloten neu spielen; danach zeigt die Auswertung jeden Fingerabdruck als eigene Schicht.";
const COST = {
  budget_pairs: 40, target_pp: 5, target_pairs_needed_low: 100, target_pairs_needed_high: 200, below_detection_limit: true,
  budget_detectable_pp_low: 9.5, budget_detectable_pp_high: 12, tier_list_weight: 0,
  assumptions: { pair_sd: 0.45, seats_per_seed: 4, design_effect: 1.5, n_measurements: 0 },
  throughput: { measured: false, basis: "Paired: ungemessen" },
  rows: [{ effect_pp: 2, pairs_needed_low: 100, pairs_needed_high: 200, games_low: 200, games_high: 400, minutes_low: null, minutes_high: null }],
};
const COSTS = [COST, {
  ...COST, below_detection_limit: false, budget_detectable_pp_low: null,
  throughput: { measured: true, basis: "gemessen: 12.5 Partien/h (lokaler Store, 4 Sitze, 2 Worker, 8 Partien/JVM, Pin abcdef12, Bridge 12345678, n=80 Partien aus 2 Serien)" },
  rows: [{ effect_pp: 2.5, pairs_needed_low: 5, pairs_needed_high: 5, games_low: 10, games_high: 10, minutes_low: 3, minutes_high: 4 }],
}];
const SPLIT = { exposed: 40, win_rate: 0.3, ci_low: 0.2, ci_high: 0.4, rate_per_100_exposures: 30 };
const CARD = {
  card: "Card", status: "MEASURED", games_total: 300, games_in_first_hand: 120, wins_in_first_hand: 30, games_not_in_first_hand: 180, wins_not_in_first_hand: 40,
  rate_in: 0.25, rate_in_ci95: [0.2, 0.3], rate_not: 0.22, rate_not_ci95: [0.1, 0.3], difference_pp: 3, difference_ci95_pp: [-2, 8],
  splits: { drawn: SPLIT, played: { exposed: 0 } },
};
const THIN = { card: "Thin", status: "INSUFFICIENT_SAMPLE", games_in_first_hand: 3, games_not_in_first_hand: 0, splits: null };
const STAND = {
  deck_hash: "a".repeat(64), table_size: 4, pilot_fingerprint: "p".repeat(64), revision_ids: ["d@abc"], games_total: 12, games_skipped: 1,
  data_class: "SIMULATED_RESULT", deck_id: "d", seats_without_opening_hand: 0, seeds: 12, min_exposed: 100, comparisons: 2, expected_chance_findings: 0.1,
  pilots: [`fp:${"b".repeat(64)}`], covered_by_sealed_epoch: false, bridge_qualification_states: ["BRIDGE_AHEAD_OF_QUALIFICATION", "QUALIFIED"],
  pods: [{ opponents: ["o1"], games: 12 }], games_recorded: 14, games_repeated: 1, games_repeat_unchecked: 1, warnings: [], cards: [CARD, THIN],
};
const UNKNOWN_STAND = { games_total: 2, warnings: [], cards: [], covered_by_sealed_epoch: true, comparisons: 1 };
const POOLED = { status: "POOLED", method: "Mantel-Haenszel", reason: null };
const BASE_ANSWER = {
  ...STAND, status: "OK", strata: 2, stands: [STAND, { ...STAND, deck_hash: "c".repeat(64) }], unknown_strata: [UNKNOWN_STAND], pooling: POOLED,
  exposure_bias_warning: BIAS,
  warnings: ["2 game(s) without a deck state (Stand unbekannt) are shown apart and never added to a known deck state", "Stand unbekannt · Tischgröße unbekannt · Pilot unbekannt: only 2 games"],
  played_cohort: { games: 2, games_finished: 1, data_class: "PLAYED_GAME", source: "Studio-Spielprotokolle mit Mensch-Sitz (human_seats im Kopf)", games_cohort_unknown: 1 },
  cards: [{ ...CARD, strata: 2 }, THIN],
};
const APART = {
  status: "NOT_POOLED", reason: "the strata differ in table size", differing_axes: [{ field: "table_size", values: [4, 5] }, { field: "pilot_fingerprint", values: ["x", "y"] }],
};
const OUTCOMES = [
  BASE_ANSWER,
  { ...BASE_ANSWER, status: "NOT_POOLED", pooling: APART, played_cohort: null, cohorts: [{ ...STAND, strata: 1, stands: [STAND], pooling: { status: "SINGLE_STAND" } }, { ...STAND, table_size: null, strata: 2, stands: [STAND, STAND], pooling: POOLED }] },
  { ...BASE_ANSWER, status: "NOT_POOLED", pooling: { status: "NOT_POOLED", reason: "the deck states were played against different pod sets" }, played_cohort: { games: null } },
  { ...BASE_ANSWER, status: "NO_GAMES", cards: [], stands: [], pooling: {} },
  { status: "NO_GAMES", cards: [] },
];
const VALIDITY = {
  seat_curve: {
    seats: [{ seat: 1, n_of_N: "3/10", win_rate_pct: 30, ci95_pct: [10, 60], reference_win_rate_pct: 25 }, { seat: 2, n_of_N: "unbekannt", win_rate_pct: null }],
    reference_note: "Playgroup-Referenz gilt nur für 4 Sitze (diese Serie: 5 Sitze); kein direkter Vergleich.",
  },
  pilot_omissions: { status: "measured", display: "gemessen" },
  validity_statement: "Gilt für diese Piloten (Fingerabdruck: abc123), diese Pods (precon), diese Engine-Version (unbekannt); keine Aussage über menschliches Spiel.",
};
const CONSISTENCY = {
  origin_classes: [{ key: "exact", label: "Exakt gerechnet" }, { key: "dep", label: "Engine, pilotabhängig" }],
  rows: [
    { origin_class: "exact", metric_id: "hypergeometric_curve", label: "Hypergeometrie / Manakurve", n_of_N: "unbekannt", display: "separat aus Deckliste exakt berechnet" },
    { origin_class: "dep", metric_id: "games_completed", label: "Abgeschlossene Partien (vs. Abbrüche/Fehler)", n_of_N: "9/10", display: "9/10 abgeschlossen, 1 fehlgeschlagen, 0 abgebrochen, 0 unentschieden" },
    { origin_class: "dep", metric_id: "rounds_to_finish", label: "Partiedauer bis Abschluss (zensiert)", n_of_N: "9/10", display: "Median Runde 9 (9/10 erreicht, 1 nicht erreicht; 2 von 12 geplanten nie gestartet (fehlend, nicht zensiert))" },
  ],
  by_origin_class: {
    exact: [{ label: "Hypergeometrie / Manakurve", n_of_N: "unbekannt" }],
    dep: [{ label: "Siegrate (95 %-Wilson-CI)", n_of_N: "3/10" }],
  },
};
const LOOK = {
  look_index: 1, looks_planned: 4, look_alpha: 0.0001, decision_level_pct: 99.99, difference_pp: 5, decision_ci_pp: [1, 9],
  stops_series: false, pairs_completed: 8, pairs_budget: 40, pairs_attempted: 8, pairs_censored: 1, variant_only_wins: 3, baseline_only_wins: 1,
  tied_pairs: 4, sign_test_p_value: 0.6, threshold_pp: 0,
  seed_sign_test: { discordant: 3, completed: 8, p_value: 0.5 },
  pairs: [{ seed: 1, seat: 0, difference: 1, base_credit: 0, variant_credit: 1, base_game_id: "g1", variant_game_id: "g2" }],
};
const RESULT = {
  status: "NOT_DECIDED", stop_reason: "BUDGET_EXHAUSTED", pairs_completed: 40, pairs_censored: 0, pairs_played: 40,
  difference_pp: 2.5, difference_ci95_pp: [-5, 10], base_rate: 0.25, variant_rate: 0.275, decision_ci_pp: [-6, 11], decision_level_pct: 95,
  detectable_difference_pp: 12.5, variant_only_wins: 6, baseline_only_wins: 5, tied_pairs: 29, sign_test_p_value: 1,
  baseline_reuse: { reused_count: 4, total_base_games: 40, spot_checks_verified: 2, spot_checks_planned: 2 },
  derived_games: { derived_count: 3, total_variant_games: 40, spot_checks_verified: 2, spot_checks_failed: 0 },
  discordance: { measured: 0.3, independent_expected: 0.4 },
  warnings: ["3 von 40 Partien der Variante sind abgeleitet, nicht gespielt: Die getauschten Karten kamen im Grunddeck-Spiel nicht vor. 2 solche Partien wurden nachgespielt, alle gleich (#2523)"],
  validity_block: VALIDITY, consistency_table: CONSISTENCY,
  pairs: [{ seed: 1, seat: 0, difference: -1, base_credit: 1, variant_credit: 0, base_game_id: "g1", variant_game_id: "g2" },
    { seed: 2, seat: 0, difference: 0, base_credit: 0.5, variant_credit: 0.5, base_game_id: "g3", variant_game_id: "g4", variant_source: "derived" }],
};
const JOB = {
  series_id: "s1", pod: "precon", status: "running", budget_pairs: 40, pairs_attempted: 8, games_played: 16, games_planned_max: 80,
  games_played_at_run_start: 0, run_started_at: "2026-01-01T00:00:00Z", observed_at: "2026-01-01T00:10:00Z",
  base_ref: "rev-a", variant_ref: "rev-b", seed_plan: { run_mode: "decide", player_count: 4, first_seed: 1, last_seed: 10 }, tested_seats: [0],
  determinism_guard: { unguarded: 0, finished: 16, comparable_keys: 0 },
  bridge_qualification: { status: "BRIDGE_AHEAD_OF_QUALIFICATION", reason: "" },
  worker_health: { workers: [{ worker_id: "w1", games: 8, censored: 3, timeouts: 1, outlier: true, outlier_label: "Ausreißer", outlier_reason: "Zensurrate 37.5 % > Grenze 10.0 %" }, { worker_id: "w2", games: 8, censored: 0, timeouts: 0 }] },
  slot_alignment: { swapped_slots: 1, appended: 1, dropped: 0 },
};
const AID = {
  available: true, reading_text: "Die Daten reichen noch nicht: Der mittlere Verlust liegt bei beiden über 0,5 pp.",
  model_text: "Modell: Normalverteilung mit dem Seed-Cluster-Standardfehler der Serie; Annahme vor der Serie: wahre Differenz um 0 mit Streuung 5 pp. Gilt für diese Piloten, diesen Tisch und diese Engine-Version.",
  chance_variant_better: 0.6, loss_adopt_pp: 0.8, loss_keep_pp: 1.2, ruled_out_below_pp: -6, ruled_out_above_pp: 11, pairs: 40, seeds: 10,
};
const BEFUND = {
  stufe: "R1", stufe_text: "R1 bestätigt (frische Seeds, Holm)", urteil: "belegt_besser", urteil_text: "belegt besser (B gegenüber A)", belegt: false,
  n: 40, N: 40, bezug: "Paare (abgeschlossen / geplant)", tisch_text: "Tisch mit 4 Sitzen (Zufallsbasis 1/4)",
  stand: { bezug: "aktuell", text: "Befund zum aktuellen Stand" }, empfehlungsfaehig: false,
  empfehlungsfaehig_gruende: ["Reifegrad unter R2", "Bridge-JAR nicht aktuell oder unbekannt"],
  hinweise: ["Holm-Familie: 2 Bestätigung(en) mit derselben Basis und demselben Tisch; eine spätere Bestätigung derselben Familie kann dieses Ergebnis zurückhalten",
    "Geteilter Basis-Arm (#1589): 4 / 40 Basis-Partien wiederverwendet (Gegenprobe 2 / 2 identisch); Holm-Bonferroni bleibt ohne Unabhängigkeitsannahme gültig, Vergleiche derselben Familie sind positiv korreliert",
    "3 / 40 Partien der Variante abgeleitet, nicht gespielt (#2523): die getauschten Karten kamen im Grunddeck-Spiel nicht vor; Stichprobe 2 nachgespielt, 0 abweichend"],
};
const ITEM = {
  series_id: "s1", created_at: "2026-01-02T10:00:00Z", pod: "precon", base_ref: "rev-a", variant_ref: "rev-b", status: "completed", status_text: "abgeschlossen",
  counts_as_result: true, pairs_completed: 40, pairs_planned: 40, pairs_attempted: 40, pairs_censored: 1, difference_pp: 2.5, difference_ci95_pp: [-5, 10],
  run_mode: "decide", decision_level_pct: 95, decision_ci_pp: [-6, 11], stop_reason: "FUTILITY", seeds: [1, 2], tested_seats: [0], seats_planned: true,
  table_size: 4, table_size_check: "consistent", table_size_source: "aus Plan und gespielten Partien", bridge_jar_sha256s: ["a".repeat(64)],
  bridge_qualification_states: ["UNKNOWN"], covered_by_sealed_epoch: false, pilots: ["p1"], slot_alignment_state: "aligned",
  baseline_reuse: RESULT.baseline_reuse, derived_games: { derived_count: 3, total_variant_games: 40, spot_checks_verified: 2, spot_checks_failed: 0 },
  validity_block: VALIDITY, consistency_table: CONSISTENCY,
  experiment: { experiment_id: "e1", question: "Swap?", purpose: "confirmation", decision: "open", decision_text: "offen", status: "active" },
};
const FIGURE = {
  id: "series.s1.difference_pp", bezeichnung: "Differenz (B - A) der Paar-Serie", wert: 2.5, einheit: "pp", n: 40, N: 40, bezug: "Paare (abgeschlossen / geplant)",
  intervall: [-5, 10], klasse: "SIMULIERT", kohorte: "Tisch precon · Tisch mit 4 Sitzen", quelle: "gespeicherte Paar-Serie (gleiche Seeds, Sitze und Gegner-Tisch)",
  stand_datum: "2026-01-02", stand_hash: "h".repeat(64), basis_hash: null, pilot: "Konstante", piloten: ["p1"], data_class: "SIMULATED_RESULT",
  hinweise: ["Stopp: FUTILITY", "Ausrichtung: aligned", "Bridge-Zustand: UNKNOWN"],
};
const DETAIL = {
  experiment_id: "e1", question: "Swap?", purpose: "confirmation", legacy: false, plan_state: "intact", run_mode: "decide",
  method_declaration: { mode: "decide", badge: "ENTSCHEIDEN", summary: "Sequentiell (Schwelle + Looks, Selbst-Stopp)" },
  plan: { question_kind: "single_swap", budget_pairs: 40, look_every_pairs: 10, stop_rule: "obf", threshold_pp: 0, significance_level: 0.05 },
  tested_seats: [0], seeds: { first: 1, last: 10, count: 10 }, table_hash: "t".repeat(64), table: { seats: 4 },
  arms: [{ role: "base", revision_id: "rev-a", deck_hash: "a".repeat(64) }, { role: "variant", revision_id: "rev-b", deck_hash: "b".repeat(64) }],
  provenance: { engine_pin: "pin", bridge_state: null }, sources: { plan: "plan.json", result: "s1.json", index: "Studio-Store, Tabellen experiment/experiment_arm" },
  result: ITEM, reifegrad: BEFUND, reifegrad_hinweis: null, current_main_revision_id: "rev-a",
  withdrawable: false, withdraw_blocked_reasons: ["Serie hat bereits ein Ergebnis", "Holm-Familienmitglied e2: es wurden bereits Paare versucht"],
  experiment: { experiment_id: "e1", question: "Swap?", purpose: "confirmation", decision: "open", decision_text: "offen", status: "active", status_text: "aktiv", withdrawable: false, withdraw_blocked_reasons: ["Serie hat bereits ein Ergebnis", "Plan-Datei ist nicht intakt (mismatch)"] },
  manifest: { manifest_sha256: "m".repeat(64) },
};

const press = async (node) => { for (const fn of [node.props.onclick, node.props.onchange]) if (fn) await fn({ preventDefault() {}, target: node }); };
const buttons = (node, out = []) => {
  if (node && typeof node === "object") {
    if (node.tag === "button") out.push(node);
    node.children.forEach((c) => buttons(c, out));
  }
  return out;
};

// Every view, one list of texts per area.
async function render(language) {
  const { context: c, dom, run } = load(language);
  const { h } = dom;
  const areas = {};
  const add = (area, ...nodes) => { (areas[area] ||= []).push(...texts(nodes)); };
  const call = (name, ...args) => {
    c.__args = args;
    return run(`${name}(...__args)`);
  };

  // paired.js: planning
  add("paired", call("pairedTableOptions").map((o) => o.label), call("pairedLockNote"));
  for (const seats of [2, 4, 7]) add("paired", call("pairedBudgetOptions", seats, true).map((o) => o.label), call("pairedBudgetOptions", seats, false).map((o) => o.label));
  const table = { table_size: 4, seeds_planned: 5, pairs_per_block: 16, games_per_arm_per_block: 16, rotate_seats: true, tested_seats: [0, 1, 2, 3], full_blocks: 1, remainder_pairs: 4, cells_missing: 3, cells_total: 16, cells_min_pairs: 1, cells_max_pairs: 2, max_games: 40, games_per_arm: 20, opponent_ids: ["a", "b", "c"], locked_text: "Tische mit 9 Sitzen sind nicht freigegeben: Das Studio startet 2 bis 8 Sitze. Die Planung zeigt, was eine Serie wäre; gestartet wird sie erst nach Qualifikation und Owner-Freigabe (E15 Q5)." };
  for (const variant of [{}, { remainder_pairs: 0 }, { tested_seats: [0], rotate_seats: false }, { tested_seats: [0], rotate_seats: false, remainder_pairs: 0 }]) add("paired", call("pairedTableLines", { ...table, ...variant }));
  for (const seats of [4, 5, 7, 8, 3]) add("paired", call("estimatePairedText", 40, 8, seats));
  const plan = {
    budget_pairs: 40, detectable_pp_low: 10, detectable_pp_high: 20, reference_effect_pp: 5, pairs_needed_low: 100, pairs_needed_high: 200,
    baseline: { table_size: 4, win_rate_pct: 25, games_needed_wilson: 800, half_width_pp: 3 },
    assumptions: { pair_sd: 0.5, pair_sd_independent_exact: 0.612, baseline_win_rate_pct: 25, degrees_of_freedom: 9, seats_per_seed: 4, design_effect: 1.5, block_correlation_assumed: 0.1 },
    measured_spread: { available: true, detectable_pp_min: 8, detectable_pp_max: 12, pairs_needed_min: 90, pairs_needed_max: 150, sd_pair_min: 0.2, sd_pair_max: 0.4, samples: [{ label: "Chulane 1-Karten-Tausch (gleicher Plan)", source: "#2492 (Kommentar 7991002340)", pairs: 100, planned: 100, clusters: 25, deff: 1.025 }, { label: "Precon 3-Karten-Tausch (4 Precons, Sitz 0)", source: "#1590 Issue-Text", pairs: 37, planned: 40, clusters: null, deff: 1 }] },
  };
  add("paired", call("planPairedReference", plan), call("planPairedLines", plan, 0), call("planPairedLines", plan, 3), call("planPairedLines", { ...plan, detectable_pp_low: null, pairs_needed_low: null, measured_spread: { available: false } }, 0));
  // paired.js: verdicts and texts
  add("paired", call("notDecidedText", RESULT), call("notDecidedText", { ...RESULT, question: { threshold_pp: 3 }, detectable_difference_pp: null }), call("fmtShare", null));
  for (const sa of [null, { swapped_slots: 2, appended: 0, dropped: 0 }, { swapped_slots: 1, appended: 1, dropped: 0 }]) add("paired", call("pairedAlignmentText", sa), call("pairedAlignmentShort", sa));
  const verdicts = [
    { status: "DECIDED", answer: "ABOVE" }, { status: "DECIDED", answer: "NOT_ABOVE" }, { status: "DECIDED", answer: "ABOVE", threshold_pp: 3 }, { status: "DECIDED", answer: "NOT_ABOVE", threshold_pp: 3 },
    { status: "NOT_DECIDED", stop_reason: "CENSORING_LIMIT" }, { status: "NOT_DECIDED", stop_reason: "FUTILITY" }, { status: "NOT_DECIDED", stop_reason: "OTHER" },
    { status: "NOT_DECIDED", stop_reason: "BUDGET_EXHAUSTED" }, { status: "NOT_DECIDED", stop_reason: "BUDGET_EXHAUSTED", threshold_pp: 3 }, { status: "NO_PAIRS" }, {},
  ];
  for (const v of verdicts) {
    const res = { ...RESULT, ...v };
    add("paired", call("pairedVerdictInfo", res, "decide")?.[1], call("pairedTruthBadge", res, false)[1], call("pairedChanceLine", res, "final"), call("pairedChanceLine", res, "partial"));
    add("paired", call("pairedChanceLine", { ...res, decision_ci_pp: [1, 9] }, "final"), call("pairedChanceLine", { ...res, decision_ci_pp: [-9, -1] }, "final"));
  }
  add("paired", call("pairedTruthBadge", { pairs_completed: 3 }, true)[1], call("pairedTruthBadge", null, true)[1]);
  add("paired", call("pairedChanceLine", LOOK, "interim"));
  add("paired", [call("renderDecisionAid", h, AID), call("renderDecisionAid", h, { available: false, reason: "nur 3 Seeds, nötig sind 6" }), call("renderDecisionAid", h, { available: false })]);
  add("paired", call("seriesPlayedText", null, 1, 1, false, false), call("seriesPlayedText", 3, null, 2, false, true), call("seriesPlayedText", 3, 8, null, true, true));
  for (const seconds of [null, 10, 600, 7500]) add("paired", call("pairedDurationText", seconds));
  for (const guard of [null, { error: "kein Ergebnis" }, { violation: true }, {}, { unguarded: 1, finished: 4, comparable_keys: null }]) add("paired", Object.values(call("pairedGuardParts", guard)));
  add("paired", call("pairedMonitorTableText", JOB), call("pairedMonitorTableText", {}));
  add("paired", call("formatConditionsLine", call("pairedConditionsMeta", { ...JOB, table_size: 4 }, RESULT, "decide")), call("formatConditionsLine", {}));

  // paired.js: monitor, audit, history, form
  const deps = {
    h, api: async (url) => (url.includes("history") ? [{ revision_id: "r1", branch: "main", created_at: "2026-01-01T00:00:00Z" }] : url.includes("diff-baselines") ? { baselines: [] } : {}),
    decks: () => [{ name: "Deck", deck_id: "d", branches: [{ branch: "main", revision_id: "r2", cards: 99 }] }], currentDeckId: () => "d", currentRevision: () => "rev-a", commanderQuery: "c=1", commander: "Chulane",
    entries: () => [], fail: (e) => String(e?.message || e), toast() {}, openCard() {}, poolCardById: () => null, pollPaired() {}, setActivePaired() {}, pairedPreset: () => ({ baseRef: "preset-a", variantRef: "preset-b" }), clearPairedPreset() {},
    activePaired: () => null, pairedHistory: () => [], readinessAudit: () => null, setReadinessAudit() {}, rerender() {}, token: () => 1, isCurrent: () => true,
  };
  add("paired", (await call("loadPairedOptions", deps)).map((o) => o.label));
  const jobs = [
    { ...JOB, interim: LOOK, pollError: true },
    { ...JOB, interim_comparison: { ...LOOK, base_rate: 0.25, variant_rate: 0.3, base_ci95_pp: [10, 40], variant_ci95_pp: [15, 45] }, seed_pairs: [{ seed: 1, seat: 1, status: "censored" }, { seed: 2, seat: 1, base_error: "Timeout", variant_credit: null }] },
    { ...JOB, status: "cancelled", result_partial: LOOK, pairs_attempted: 12 },
    { ...JOB, status: "cancelled" },
    { ...JOB, status: "interrupted", interim_comparison: LOOK, result_partial: LOOK },
    { ...JOB, status: "failed", error: "kein Ergebnis", interim_comparison: LOOK },
    { ...JOB, status: "completed", result: RESULT, decision_aid: AID },
    { ...JOB, status: "completed", result: { ...RESULT, derived_games: { spot_checks_failed: 1, refuted_reason: "missing_log", derived_count: 0, total_variant_games: 40 }, covered_by_sealed_epoch: true }, seed_plan: { run_mode: "estimate" } },
  ];
  for (const job of jobs) add("paired", call("renderPairedMonitor", h, job, deps));
  for (const audit of [null, { status: "OK", available: true, deck: { ready: 1, total: 1 }, free_top_candidates: { ready: 0, total: 0 } }, { status: "GAPS_FOUND", available: true, deck: { issues: [{ name: "X", sim_status: "x", pilot_known: false }] }, free_top_candidates: { issues: [{ name: "Y", tier: "S", pilot_known: true }] } }, { status: "UNKNOWN", available: false, reason: "XMage-/Piloten-Kartendaten sind nicht lesbar." }]) {
    add("paired", call("renderReadinessAuditBox", h, { ...deps, readinessAudit: () => audit }));
  }
  const form = h("main");
  call("renderPairedComparisonSection", form, deps);
  await new Promise((resolve) => setImmediate(resolve));
  add("paired", form);
  const slots = h("main", {}, h("div", { id: "paired-monitor-slot" }), h("div", { id: "paired-history-slot" }));
  call("refreshPairedSlots", { ...deps, activePaired: () => jobs[0], pairedHistory: () => [{ ...JOB, status: "interrupted", slot_alignment: null }, { ...JOB, series_id: "s2", status: "completed", result: RESULT, seed_plan: {} }] });
  add("paired", slots);

  // run_compare.js
  const runs = [
    { series_id: "s1", seed_plan: { run_mode: "decide", player_count: 4 }, budget_pairs: 40, result: RESULT },
    { series_id: "s2", seed_plan: {}, result: { warnings: ["some paired games carry no bridge jar sha256"] } },
  ];
  c.__runs = runs;
  add("compare", run("StudioRunCompare.renderComparePanel(h, __runs, {axes: ['seats','budget','delta_pp'], showPlot: true}, () => {})"));
  add("compare", run("StudioRunCompare.renderComparePanel(h, [__runs[0]], {axes: [], showPlot: false}, () => {})"));

  // zahl.js
  c.__figure = FIGURE;
  add("zahl", run("StudioZahl.knoten(h, __figure)"), run("StudioZahl.kompakt(h, __figure)"));

  // deckseries.js
  const history = [{ revision_id: "rev-a", created_at: "2026-01-01T00:00:00Z", branch: "main" }, { revision_id: "rev-b", created_at: "2026-01-02T00:00:00Z" }, { revision_id: "rev-c", created_at: "2026-01-03T00:00:00Z" }];
  const seriesData = {
    series: [ITEM, { ...ITEM, series_id: "s2", status: "incomplete", status_text: "nicht abgeschlossen", counts_as_result: false, table_size_check: "mismatch", table_size: null, seats_planned: false, derived_games: { spot_checks_failed: 1, refuted_reason: "x", derived_count: 0, total_variant_games: 40 }, run_mode: "estimate", pairs_planned: null }],
    by_revision: { "rev-a": [{ series_id: "s1", role: "base" }], "rev-b": [{ series_id: "s2", role: "variant" }] },
    zahlen: [FIGURE], reifegrad: { befunde: { s1: BEFUND }, tam_sperre: "TAM: kein Simulations-Abzeichen vor der Zählung der Sim-Bereitschaft je Kohorte (E15 Q3)", luecken: ["Positiv-/Negativkontrolle, Karten-Kompetenzprüfung, Pilot-Audit und Owner-Annahme „vor Qualifikation“ sind im Studio noch nicht erfasst: R2 und R3 sind nicht erreichbar."] },
    skipped: 1, truncated: true, scan_truncated: 2, scan_limit: 500,
  };
  const series = h("div");
  await call("renderDeckSeries", series, history, { h, api: async () => seriesData, deckId: "d", open() {} });
  add("series", series);
  const broken = h("div");
  await call("renderDeckSeries", broken, history, { h, api: async () => { throw new Error("x"); }, deckId: "d", open() {} });
  add("series", broken);
  add("series", call("deckSeriesDiffEvidence", h, seriesData, "rev-a", "rev-b"), call("deckSeriesDiffEvidence", h, seriesData, "rev-a", "rev-c"), call("deckSeriesDiffEvidence", h, null, "rev-a", "rev-b"), call("deckSeriesDiffEvidence", h, {}, "rev-a", "rev-b"), call("deckSeriesDiffEvidence", h, seriesData, "rev-a", null), call("deckSeriesCardEvidence", h));
  for (const check of ["mismatch", "unreadable", "unobserved", "consistent"]) add("series", call("deckSeriesTableText", 4, check, "aus den gespielten Partien"), call("deckSeriesTableText", null, check));
  add("series", call("deckSeriesVerdictText", { ...BEFUND, belegt: true }), call("deckSeriesVerdictText", { urteil: "nicht_auswertbar", urteil_text: "nicht auswertbar (keine Auswertungsbasis)" }), call("deckSeriesVerdictText", { urteil: "kein_nachweisbarer_unterschied", urteil_text: "kein nachweisbarer Unterschied ab 12.5 pp (y = nachweisbar mit 80 % Power) (Einzeltest, vor Holm)" }));

  // experiments.js
  const posts = [];
  const ctx = { labels: new Map(), zahlen: new Map([[FIGURE.id, FIGURE]]), openSeq: { n: 0 }, h, api: async (url) => { posts.push(url); return { revision_id: "rev-a", experiments: [] }; }, deckId: "d", dirty: true };
  const listData = { experiments: [], series: [ITEM, { ...ITEM, series_id: "old", experiment: null, table_size: null }], legacy_series_found: 3, legacy_series_shown: 1, scan_truncated: 2, legacy_series_found_lower_bound: true, zahlen: [] };
  add("experiments", call("experimentListTable", h, listData, () => {}), call("experimentLegacyNote", listData), call("experimentLegacyNote", { legacy_series_found: 3, legacy_series_shown: 1 }), call("experimentPairs", null), call("experimentPairs", { counts_as_result: false, pairs_attempted: 1, pairs_planned: 2 }));
  const details = [
    DETAIL,
    { ...DETAIL, experiment: { ...DETAIL.experiment, withdrawable: true, withdraw_blocked_reasons: [] }, withdrawable: true, withdraw_blocked_reasons: [] },
    { ...DETAIL, current_main_revision_id: "rev-b", experiment: { ...DETAIL.experiment, decision: "adopted", decision_text: "übernommen (ungetestet)", decision_at: "2026-01-03T00:00:00Z", decision_note: "note", decision_previous_revision_id: "rev-a" } },
    { ...DETAIL, plan_state: "legacy", legacy: true, question: "Alt-Serie ohne Plan (vor #1658)", experiment: null, plan: null, method_declaration: null, reifegrad: null, reifegrad_hinweis: "kein Befund im Deck-Verlauf (unbekannt)", result: { ...ITEM, counts_as_result: false } },
    { ...DETAIL, plan_state: "mismatch", experiment: { ...DETAIL.experiment, status: "withdrawn", status_text: "zurückgezogen" }, reifegrad: { ...BEFUND, stufe: null, stufe_text: "kein Reifegrad (Beleg fehlt)", n: null, stand: null, empfehlungsfaehig: true, hinweise: [] } },
  ];
  for (const detail of details) {
    const view = call("experimentDetailView", h, detail, { ...ctx, detail });
    add("experiments", view);
    for (const button of buttons(view)) {
      if (button.props.disabled) continue;
      await press(button);
      await new Promise((resolve) => setImmediate(resolve));
      add("experiments", view);
    }
  }
  const slot = h("div");
  await call("renderExperiments", slot, history, { h, api: async () => ({ experiments: [], series: [ITEM], zahlen: [] }), deckId: "d" });
  add("experiments", slot);
  for (const check of ["unobserved", "consistent", "mismatch"]) add("experiments", call("experimentTableText", { table_size: 4, result: { table_size: 4, table_size_check: check } }));

  // app.js: the simulation tab
  c.state = {
    tab: "sim", deckId: "d", baseRevision: "rev-a", commanderIds: [], byId: new Map(), batchTableSize: 9,
    batchStartError: null,
    activeBatch: null, recordedGames: [], simulations: [],
  };
  run("const state = globalThis.state; const qty = () => 1; const openCard = () => {}; const kids = (...n) => n.filter(Boolean); const $ = () => null; const pollBatch = () => {}; const renderDeck = () => {}; const fail = () => {};");
  const game = (status, extra = {}) => ({ game_id: "g", seed: 1, rounds: 9, status, winner_seats: [1], candidate_won: false, ...extra });
  const batch = {
    batch_id: "b1", status: "running", pod: "precon", deck_id: "d", games_planned: 20, games_completed: 5, games_played: 6, games_failed: 1, games_cancelled: 1, games_drawn: 1,
    run_started_at: "2026-01-01T00:00:00Z", observed_at: "2026-01-01T00:10:00Z", games_played_at_run_start: 0, execution: { games_per_jvm: 8 },
    games: [game("finished", { candidate_won: true }), game("finished", { game_id: "h" }), game("finished", { game_id: "i", winner_seats: [] }), game("failed", { game_id: "j", failure_class: "Cancelled" }), game("failed", { game_id: "k", failure_class: "Timeout" })],
    replayed_failures: [{ game_id: "g", class: "timeout", attempts: 2 }, { game_id: "h", class: "cancelled" }],
    bridge_qualification: { status: "BRIDGE_AHEAD_OF_QUALIFICATION" },
    interim_summary: { games_planned: 20, games_completed: 5, games_decided: 4, games_drawn: 1, games_failed: 1, games_cancelled: 1, win_rate: 0.25, win_rate_percent: 25, wins_fractional: 1, confidence_interval_95: { lower_percent: 5, upper_percent: 70 }, origin: { pod: "precon" }, by_seat: [{ seat: 1, games: 4, wins: 1, win_rate: 0.25 }, { seat: 2 }] },
  };
  const summary = { games_completed: 5, games_decided: 4, games_drawn: 1, wins_fractional: 1, win_rate: 0.25, win_rate_percent: 25, mean_rounds: 9.5, confidence_interval_95: { lower_percent: 5, upper_percent: 70 } };
  const oldRun = { pod: "precon", engine_pin: "pin", games_planned: 10, games_completed: 10, wins_fractional: 2, win_rate: 0.25, pilot_policy: "v1", cards: [{ card_name: "Card", games_offered: 3, games_completed: 10, games_cast_after_offer: 2, games_rotted: 1, first_cast_round_games_reached: 2, first_cast_round_quartiles: { median: 4 } }, { card_name: "Old", games_offered: 3, games_completed: 0, games_cast_after_offer: 2, games_rotted: 1, mean_first_cast_round: 3 }] };
  const sims = [
    oldRun,
    { ...oldRun, games_decided: 8, games_drawn: 2, cards: [], opponent_set_hash: "x", opponent_ids: ["o1"], table_size: 4, mean_rounds: 8, covered_by_sealed_epoch: false, bridge_qualification_state: "BRIDGE_AHEAD_OF_QUALIFICATION", pilot_fingerprint: "p" },
    { ...oldRun, pod: null, games_completed: 0, wins_fractional: 0, win_rate: null, cards: [], covered_by_sealed_epoch: true },
  ];
  const states = [
    { activeBatch: null, simulations: [], recordedGames: [] },
    { activeBatch: batch, simulations: sims, recordedGames: [{ game_id: "g1", header: { bridge_qualification_state: "UNKNOWN", bridge_jar_sha256: "a".repeat(64) }, result: { status: "finished", winner_seats: [0] } }, { game_id: "g2", running: true }, { game_id: "g3", result: { failure_message: "x" } }, { game_id: "g4" }] },
    { activeBatch: { ...batch, status: "completed", summary, run_id: "r1", games_failed: 1 }, simulations: [], recordedGames: [] },
    { activeBatch: { ...batch, status: "cancelled", interim_summary: null, summary }, simulations: [], recordedGames: [] },
    { activeBatch: { ...batch, status: "interrupted" }, simulations: [], recordedGames: [] },
    { activeBatch: { ...batch, status: "failed", games_completed: 0, error: "kein Ergebnis", interim_summary: { ...batch.interim_summary, games_completed: 2, games_decided: 0, games_drawn: 2 } }, simulations: [], recordedGames: [] },
    { activeBatch: { ...batch, interim_summary: { games_completed: 0 }, execution: { games_per_jvm: 1 }, run_started_at: null }, simulations: [], recordedGames: [], batchStartError: new Error("x") },
  ];
  for (const next of states) {
    Object.assign(c.state, { batchStartError: null }, next);
    const host = h("main");
    call("renderBatchSimulations", host);
    add("batch", host);
  }
  for (const ready of [true, false, undefined]) {
    c.__api = async () => ({ engine: { ready } });
    run("globalThis.api = __api;");
    const host = h("main");
    call("renderBatchEngineHint", host);
    await new Promise((resolve) => setImmediate(resolve));
    add("batch", host);
  }
  const nav = h("main");
  run("renderBatchSimulations = () => {}; var pairedDeps = () => ({}); renderPairedComparisonSection = () => {}; var cardOutcomesDeps = () => ({ h, deckId: null });");
  call("renderSimulations", nav);
  add("batch", nav);
  add("batch", call("unknownOpponentsCaveat", 1), call("unknownOpponentsCaveat", 2), call("formatCensoredFirstCastRound", null));

  // plancost.js: measured and unmeasured throughput, a warning and an unknown value
  for (const cost of COSTS) add("cost", call("renderPlanCost", h, cost));

  // kartenauswertung.js: pooled, apart, without games and refused
  const outcomes = async (payload, extra = {}) => {
    const panel = h("div");
    const api = async (url) => {
      if (url === "/api/outcomes/decks") return { decks: [] };
      if (payload instanceof Error) throw payload;
      return payload;
    };
    await call("renderCardOutcomes", panel, { h, api, deckId: "d", baseRevision: "d@abc", openCard() {}, ...extra });
    add("outcomes", panel);
  };
  for (const payload of OUTCOMES) await outcomes(payload, { dirty: true });
  await outcomes(OUTCOMES[0], { deckId: null });
  await outcomes(Object.assign(new Error("x"), { detail: MIXED_PILOT }));
  return areas;
}

const GERMAN = /[äöüÄÖÜß„]|(?<![\w-])(Partie|Partien|Sitz|Sitze|Sitzen|Stand|Gegner|nicht|Paar|Paare|Paaren|Lauf|Ergebnis|Befund|und|oder|der|mit|von|kein|keine|ist|sind|wird|noch|unbekannt|Siege|Siegrate|Serie|Serien|Tisch|Karte|Karten|Runde|Runden|Basis|Variante|Entscheid|Entscheidung|zensiert|abgeschlossen|abgebrochen|fehlgeschlagen|Herkunft|Quelle|Hinweis|Dauer|Tempo|Ansehen|Frage|Daten|wenig|Differenz|Durchsatz|Zeit|Kohorte|Schicht|Schichten|Starthand|Intervall)(?![\w-])/;
const AREAS = ["paired", "compare", "zahl", "series", "experiments", "batch", "cost", "outcomes"];
const rendered = {};
const views = async (language) => (rendered[language] ||= await render(language));

if (process.env.SIM_DUMP) {
  writeFileSync(process.env.SIM_DUMP, JSON.stringify(await views(process.env.SIM_LANG || "de"), null, 1));
}

for (const area of AREAS) {
  test(`${area}: English mode shows no German text`, async () => {
    const shown = (await views("en"))[area];
    assert.ok(shown.length > 3, "the view rendered");
    const german = [...new Set(shown.filter((text) => GERMAN.test(text)))];
    assert.deepEqual(german, []);
  });
}

const GERMAN_MODE = {
  paired: ["Nachtlauf-Vergleichsserie (A vs. B · gleiche Seeds & Sitze)", "Entscheidungshilfe", "Kein Unterschied nachweisbar", "Verbindung unterbrochen: der Stand ist veraltet", "Playgroup-Referenz gilt nur für 4 Sitze"],
  compare: ["Lauf-Vergleich (2 Läufe, SIMULATED_RESULT)", "Parameter / Ergebnis"],
  zahl: ["Quelle: gespeicherte Paar-Serie", "Hinweise: Stopp: FUTILITY"],
  series: ["Gespeicherte Paar-Serien je Stand", "Simulation zu diesem Vergleich (SIMULIERT)", "R1 bestätigt (frische Seeds, Holm)"],
  experiments: ["Experimente dieses Decks", "Entscheidung zurücknehmen …", "Plan zurückziehen gesperrt"],
  batch: ["Neue Simulationsserie starten", "Precon (Gegner je nach Tischgröße)", "Zwischenstand (beschreibend, kein Entscheid)", "Serien am Tisch starten und ansehen →"],
  cost: ["Kostentabelle (Plan): wahrer Effekt → nötige Paare", "Ein Plan, keine Messung (SIMULATED_RESULT)", "Durchsatz: Paired: ungemessen", "NOT_DECIDED"],
  outcomes: ["Karten-Auswertung aus Partien (SIMULATED_RESULT)", "Kein Rang, keine Kartennote und kein Teil der Tierliste (Gewicht 0).", "zu wenig Daten", "Pilot unbekannt", BIAS],
};
for (const area of AREAS) {
  test(`${area}: German mode keeps the German text`, async () => {
    const all = (await views("de"))[area].join("\n");
    for (const expected of GERMAN_MODE[area]) assert.ok(all.includes(expected), `missing: ${expected}`);
  });
}

test("server refusals of a series are worded in English, unknown ones stay as written", async () => {
  const { context, run } = load("en");
  const english = (detail) => {
    context.__detail = detail;
    return run("StudioUI.englishError({ detail: __detail })");
  };
  assert.equal(english("pod fehlt in Serie s1 (nicht fortsetzbar)"), "pod is missing in series s1 (cannot be resumed)");
  assert.equal(english("Serie hat bereits ein Ergebnis; Plan wurde bereits zurückgezogen"), "Series already has a result; The plan has already been withdrawn");
  assert.equal(english("Unbekannter Gegnertisch (pod): 'x'"), "unknown opponent table (pod): 'x'");
  assert.equal(english("unmapped; text"), "unmapped; text");
  assert.equal(english("Mein Stand unbekannt"), "Mein Stand unbekannt");
  assert.match(english("Direkter Vergleich mit Playgroup-Referenz (4 Sitze, n = 300.240, Stand 2026-11-01; Casual, Selbstangabe, Sitz nicht randomisiert, Unentschieden ausgeschlossen)."), /n = 300,240, as of 2026-11-01;/);
  // evidence and hint stay apart, and "no detectable difference" is its own verdict
  assert.equal(english("belegt besser (B gegenüber A)"), "evidence favors B over A");
  assert.equal(english("belegt schlechter (B gegenüber A)"), "evidence favors A over B");
  assert.equal(english("kein nachweisbarer Unterschied ab 5 pp (y = nachweisbar mit 80 % Power)"), "no detectable difference of 5 pp or more (y = detectable with 80% power)");
  assert.equal(run('deckSeriesVerdictText({ belegt: false, urteil: "belegt_besser" })'), "unconfirmed hint in favor of B over A");
  assert.equal(run('deckSeriesVerdictText({ belegt: false, urteil: "belegt_schlechter" })'), "unconfirmed hint in favor of A over B");
  assert.equal(english("Basis-Deck: XMage unterstützt diese Karten noch nicht: Foo"), "Base deck: XMage does not support these cards yet: Foo");
  assert.equal(english("Varianten-Deck: Das Piloten-Kartenwissen kennt diese Karten noch nicht: Bar"), "Variant deck: Pilot card knowledge does not know these cards yet: Bar");
  const de = load("de");
  de.context.__detail = "Basis-Deck: XMage unterstützt diese Karten noch nicht: Foo";
  assert.equal(de.run("StudioUI.germanError({ detail: __detail })"), "Basis-Deck: XMage unterstützt diese Karten noch nicht: Foo");
  de.context.__detail = "Varianten-Deck: Das Piloten-Kartenwissen kennt diese Karten noch nicht: Bar";
  assert.equal(de.run("StudioUI.germanError({ detail: __detail })"), "Varianten-Deck: Das Piloten-Kartenwissen kennt diese Karten noch nicht: Bar");
});
