import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const tierSource = readFileSync(new URL("../../src/commander_lab/studio/static/tierliste.js", import.meta.url), "utf8");

function between(first, last) {
  const start = tierSource.indexOf(first);
  const end = tierSource.indexOf(last, start);
  assert.ok(start !== -1 && end > start, `missing production code: ${first}`);
  return tierSource.slice(start, end);
}
function row(status, numerator, denominator, value, extra = {}) {
  return { component: "deck_universe", signal: "deck_list_share", status, numerator, denominator, value, ...extra };
}
function context(choice = {}, universe = {}, view = "commander") {
  return { view, universe, strength: { status: "ready", result: { universe_choice: {
    kind: "local", denominator: 127, snapshot_id: "universe:case:127", ...choice,
  } } } };
}
function ui(state = context()) {
  const counts = between("function signalCountDenominator(", "// Source/cohort/date");
  const detail = between("function usageDetail(", "async function alternativesBox");
  return new Function("state", `
    const h = (tag, props, ...children) => ({ tag, props, children });
    const table = (heads, rows) => ({heads, rows});
    const tierCopy = (en) => en, nf = String, strengthItem = (card) => card;
    const usageSourceText = () => "one source";
    ${counts}${detail}
    return { usageCounts, activeUsageKind, usageDetail };
  `)(state);
}

test("all counted surfaces use the resolved source, exact denominator and consistent ratio", () => {
  const { usageCounts, activeUsageKind } = ui();
  const okay = row("PRESENT", 65, 127, 65 / 127);
  assert.deepEqual(usageCounts({ components: [okay] }), { n: 65, N: 127 });
  assert.equal(activeUsageKind({ components: [okay] }), "counted");
  const zero = row("ZERO_COUNT", 0, 127, 0);
  assert.deepEqual(usageCounts({ components: [zero] }), { n: 0, N: 127 });
  for (const bad of [
    row("PRESENT", 5, 8, .25), row("PRESENT", 5, 127, .25), row("PRESENT", 0, 127, 0),
    row("ZERO_COUNT", 0, 127, .05), row("PRESENT", 128, 127, 1),
    row("MISSING_AS_LOWEST", 0, 127, 0), row("NOT_RANKED", 0, 127, 0),
    row("FILTER_CARD", 127, 127, 1), { ...okay, signal: "corpus_share:bracket:4+5" },
  ]) assert.equal(activeUsageKind({ components: [bad] }), "unknown");
  assert.equal(usageCounts({ components: [okay, okay] }), null);
});

test("global, invalid profile, failed result and unavailable source do not expose reused counts", () => {
  const item = { components: [row("PRESENT", 65, 127, 65 / 127)] };
  assert.equal(ui(context({}, {}, "global")).usageCounts(item), null);
  const failed = context(); failed.strength.status = "error";
  assert.equal(ui(failed).usageCounts(item), null);
  assert.equal(ui(context({kind: "none"})).usageCounts(item), null);
  assert.equal(ui(context({kind: "local"}, {name: "saved"})).usageCounts(item), null);
  const selected = context({kind: "profile", profile: "same"}, { name: "same", summary: {
    snapshot_id: "universe:case:127", denominator: 127, spec: { cohorts: ["bracket:4"] },
  } });
  assert.equal(ui(selected).activeUsageKind(item), "counted");
  assert.equal(ui(selected).activeUsageKind({components:[row("FILTER_CARD", 127, 127, 1)]}), "filter");
  selected.universe.summary.snapshot_id = "future";
  assert.equal(ui(selected).usageCounts(item), null);
  selected.universe.summary.snapshot_id = "universe:case:127";
  selected.universe.summary.spec.cohorts.push("bracket:5");
  assert.equal(ui(selected).usageCounts(item), null);
});

test("counted source table never uses pooled, blended or derived rows, or free-form notes", () => {
  const { usageDetail } = ui();
  const good = row("PRESENT", 65, 127, 65 / 127, { note: "raw legacy index note" });
  const unrelated = ["corpus_tuned", "corpus_log_lift", "corpus_bracket_slope", "tournament",
    "synergy", "playgroup_observed"].map(component => row("PRESENT", 17, 127, 17 / 127, { component }));
  const shown = JSON.stringify(usageDetail({ tier:"S", components: [good, ...unrelated] }));
  assert.match(shown, /65\/127/);
  assert.doesNotMatch(shown, /17\/127|legacy|tournament|corpus_tuned|tier S/);
  assert.match(JSON.stringify(usageDetail({components: unrelated})), /No verified source count/);
});

test("a same-name universe edit clears old usage, including after a failed refresh", async () => {
  const sources = between("async function universeChanged()", "async function initUniverse()");
  const refresh = between("async function refreshStrength()", "// Translate the current server");
  const old = { cards: [{ card_id: "c1", components: [row("PRESENT", 3, 5, .6)] }] };
  const strength = { ticket: 1, settings: { universe_profile: "same", universe_source: "profile" },
    result: old, map: new Map([["c1", old.cards[0]]]), status: "ready" };
  const state = { universe: { name: "same" }, strength };
  const noop = () => {}, errors = [], renders = [];
  const $ = () => ({ querySelectorAll: () => [], classList: { add: noop, remove: noop } });
  const api = async () => { throw Error("offline"); };
  const invoke = new Function("state", "$", "StudioUI", "api", "fail", "render", "renderStrengthPanel",
    "renderStrengthSummary", "syncRanking", "refreshUnderstandingV4", "const COMMANDER = 'Synthetic';" + sources + refresh + ";return universeChanged;");
  const run = invoke(state, $, { setControlsBusy: noop }, api, e => errors.push(e.message),
    () => renders.push([strength.status, strength.result, strength.map]), noop, noop, noop, noop);
  await run();
  assert.deepEqual(errors, ["offline"]);
  assert.deepEqual(renders, [["loading", null, null], ["error", null, null]]);
  assert.equal(strength.settings.universe_profile, "same");
});
