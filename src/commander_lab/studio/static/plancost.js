"use strict";
// Cost table of the SIMULATE paired plan form, before the start (#1920, SIMULATE B2).
// Formats what the backend plan returns as `cost_table` (paired_series.planned_with_cost_table,
// plan_cost.py); it computes no pair count and no time itself. Planning arithmetic, a plan and not a
// measurement: a "Planungsband" (design-effect band of the plan box), never a median or a quantile.
// The warning is display only: it never changes the start button or the submit path.
// DOM creation uses only h() and textContent: no HTML strings, no eval, no inline styles.

function planCostCopy(english, german) {
  return typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english;
}

// A sentence the server wrote, in the page language (ui.js holds the map).
function planCostServer(text) {
  return text && planCostCopy(true, false) && StudioUI.englishError ? StudioUI.englishError(String(text)) : text;
}

function planCostNum(value, digits) {
  return StudioUI.num(value, digits);
}

function planCostRange(low, high, digits) {
  return low === high ? planCostNum(low, digits) : `${planCostNum(low, digits)} ${planCostCopy("to", "bis")} ${planCostNum(high, digits)}`;
}

// A missing value is "unknown" ("unbekannt"), never 0 (StudioUI.num(null) would print 0).
function planCostKnown(value) {
  return value !== null && value !== undefined;
}

function planCostPp(value) {
  return `${planCostNum(value, Number.isInteger(value) ? 0 : 1)} pp`;
}

function planCostTime(row) {
  if (!planCostKnown(row.minutes_low) || !planCostKnown(row.minutes_high)) return planCostCopy("unknown", "unbekannt");
  return `${planCostRange(row.minutes_low, row.minutes_high, 1)} min`;
}

function planCostView(cost) {
  const a = cost.assumptions || {};
  const throughput = cost.throughput || {};
  const budget = planCostNum(cost.budget_pairs, 0);
  const detectable = planCostKnown(cost.budget_detectable_pp_low) && planCostKnown(cost.budget_detectable_pp_high)
    ? planCostCopy(`Detectable with ${budget} pairs: only from about ${planCostRange(cost.budget_detectable_pp_low, cost.budget_detectable_pp_high, 1)} pp (95 %, power 80 %).`, `Nachweisbar mit ${budget} Paaren: erst ab etwa ${planCostRange(cost.budget_detectable_pp_low, cost.budget_detectable_pp_high, 1)} pp (95 %, Power 80 %).`)
    : planCostCopy(`Detectable with ${budget} pairs: unknown (only one seed: no spread between seeds).`, `Nachweisbar mit ${budget} Paaren: unbekannt (nur ein Seed: keine Streuung zwischen Seeds).`);
  const rows = (cost.rows || []).map((row) => [
    planCostPp(row.effect_pp),
    planCostRange(row.pairs_needed_low, row.pairs_needed_high, 0),
    planCostRange(row.games_low, row.games_high, 0),
    planCostTime(row),
  ]);
  const notes = [
    planCostCopy(`Computed with the same assumptions as above (pair spread ${planCostNum(a.pair_sd, 2)}, Student t${a.seats_per_seed > 1 ? `, design effect ${planCostNum(a.design_effect, 2)}` : ""}; based on ${planCostNum(a.n_measurements || 0, 0)} measurements), without interim looks or early stopping. A plan, not a measurement (SIMULATED_RESULT): simulation results never feed the tier list (weight ${planCostNum(cost.tier_list_weight, 0)}).`, `Gerechnet mit denselben Annahmen wie oben (Paar-Streuung ${planCostNum(a.pair_sd, 2)}, Student-t${a.seats_per_seed > 1 ? `, Design-Effekt ${planCostNum(a.design_effect, 2)}` : ""}; ${planCostNum(a.n_measurements || 0, 0)} Messungen als Grundlage), ohne Zwischenblicke und frühes Stoppen. Ein Plan, keine Messung (SIMULATED_RESULT): Simulationsergebnisse fließen nie in die Tierliste ein (Gewicht ${planCostNum(cost.tier_list_weight, 0)}).`),
  ];
  if (!throughput.measured) {
    notes.push(planCostCopy("The time stays unknown as long as the throughput of paired series is not measured; no value is assumed.", "Die Zeit bleibt unbekannt, solange der Durchsatz gepaarter Serien nicht gemessen ist; kein Wert wird angenommen."));
  }
  const warning = cost.below_detection_limit
    ? planCostCopy(`Budget below the detection limit for ${planCostPp(cost.target_pp)}: ${budget} pairs, about ${planCostRange(cost.target_pairs_needed_low, cost.target_pairs_needed_high, 0)} pairs are needed; the result would probably be NOT_DECIDED. Starting is still possible, this is only a hint.`, `Budget unter der Nachweisgrenze für ${planCostPp(cost.target_pp)}: ${budget} Paare, nötig sind etwa ${planCostRange(cost.target_pairs_needed_low, cost.target_pairs_needed_high, 0)} Paare; das Ergebnis wäre voraussichtlich NOT_DECIDED. Der Start bleibt möglich, dies ist nur ein Hinweis.`)
    : null;
  return {
    heading: planCostCopy("Cost table (plan): true effect → pairs needed", "Kostentabelle (Plan): wahrer Effekt → nötige Paare"),
    header: planCostCopy(["True effect", "Pairs (planning band, not a median)", "Games", "Time"], ["Wahrer Effekt", "Paare (Planungsband, kein Median)", "Partien", "Zeit"]),
    rows,
    basis: `${planCostCopy("Throughput", "Durchsatz")}: ${planCostServer(throughput.basis)}`,
    detectable,
    notes,
    warning,
  };
}

function renderPlanCost(h, cost) {
  const view = planCostView(cost);
  const table = h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, view.header.map((label, i) => h("th", { class: i === 0 ? "" : "num" }, label)))),
    h("tbody", {}, view.rows.map((row) => h("tr", {}, row.map((cell, i) => h(i === 0 ? "th" : "td", { class: i === 0 ? "" : "num" }, cell)))))));
  return h("div", { class: "note", id: "paired-plan-cost" },
    h("p", { class: "note note-compact" }, view.heading),
    table,
    h("p", { class: "note note-compact" }, view.basis),
    h("p", { class: "note note-compact" }, view.detectable),
    ...view.notes.map((line) => h("p", { class: "note note-compact" }, line)),
    ...(view.warning ? [h("p", { class: "issue warning", id: "paired-plan-warning" }, view.warning)] : []));
}
