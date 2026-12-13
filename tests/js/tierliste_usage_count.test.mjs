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
function ui(language) {
  const countsStart = tierSource.includes("function signalCountDenominator(")
    ? "function signalCountDenominator(" : "function deckCounts(";
  const counts = between(countsStart, "function confidenceMark(");
  const unknownCell = between("function unknownCell(", "// The deck-list count");
  const status = between("function componentStatus(", "const STRENGTH_TIERS");
  const coverage = between("function datenlageCell(", "// ---------- rank bands");
  const signal = between("function signalRow(", "const SIGNAL_HEADS");
  const h = (tag, props, ...children) => ({ tag, props, children });
  const tierCopy = (en, de) => language === "de" ? de : en;
  const num = String;
  return new Function("h", "tierCopy", "num", `
    const state = {strength: {}};
    const StudioUI = { num, numSig: num, numFlex: num };
    const nf = num, unknown = (v = "unknown") => v, signalLabel = String;
    const codeNode = String, codeLabel = String, strengthItem = (card) => card;
    const neutral = (text) => text, REASON_SHORT = {}, CONFIDENCE_TEXT = "";
    const CONF_WORDS = {high: tierCopy("Solid", "solide"), low: tierCopy("Very sparse", "sehr dünn")};
    const COMPONENT_STATUS = {ZERO_COUNT: [tierCopy("Counted 0 of N", "gezählt 0 von N"), "warn"]};
    ${counts}
    ${unknownCell}
    ${status}
    ${coverage}
    ${signal}
    return { deckCounts, signalRow, confidenceText, datenlageCell, componentStatus, unknownCell, componentNote };
  `)(h, tierCopy, num);
}

function row(status, numerator, denominator, value, extra = {}) {
  return { component: "deck_universe", status, numerator, denominator, value,
    percentile: null, weight: 0, ...extra };
}

test("counted usage does not turn an absent, malformed or contradictory count into measured zero", () => {
  for (const [locale, unknown] of [["en", "unknown"], ["de", "unbekannt"]]) {
    const { deckCounts, signalRow } = ui(locale);
    for (const record of [
      row("MISSING_AS_LOWEST", 0, 120, 0), row("FILTER_CARD", 120, 120, 1),
      row("NOT_RANKED", 0, 120, 0), row("PRESENT", 121, 120, 1), row("ZERO_COUNT", 5, 120, .25),
    ]) {
      assert.equal(deckCounts({ components: [record] }), null);
      assert.deepEqual(signalRow(record).slice(1, 3), ["unknown", `${unknown}/120`]);
    }
    const zero = row("ZERO_COUNT", 0, 120, 0);
    assert.deepEqual(deckCounts({ components: [zero] }), { n: 0, N: 120 });
    assert.deepEqual(signalRow(zero).slice(1, 3), ["0", "0/120"]);
    const positive = row("PRESENT", 20, 120, .1666);
    assert.deepEqual(deckCounts({ components: [positive] }), { n: 20, N: 120 });
    assert.deepEqual(signalRow(positive).slice(1, 3), ["0.1666", "20/120"]);
    assert.equal(deckCounts({ components: [zero, positive] }), null);
    assert.deepEqual(signalRow(row("PRESENT", null, 120, null)).slice(1, 3), ["unknown", `${unknown}/120`]);
  }
});

test("shows sourced small samples and raw synergy separately, without treating either as strength", () => {
  const { deckCounts, signalRow } = ui("en");
  const small = row("NO_VALUE", 1, 8, .125, { reason: "BELOW_MIN_DENOMINATOR" });
  assert.deepEqual(deckCounts({ components: [small] }), { n: 1, N: 8 });
  assert.deepEqual(signalRow(small).slice(1, 3), ["0.125", "1/8"]);
  const missing = row("NO_VALUE", null, 8, null, { reason: "BELOW_MIN_DENOMINATOR" });
  assert.deepEqual(signalRow(missing).slice(1, 3), ["unknown", "unknown/8"]);
  const synergy = row("NO_VALUE", null, null, -.15, { reason: "NEGATIVE_NEUTRAL", component: "synergy" });
  assert.deepEqual(signalRow(synergy).slice(1, 3), ["-0.15", "–"]);
});

test("the reported confidence and actual universe count win over a counted-zero source majority", () => {
  for (const [locale, word, absent] of [["en", "Very sparse", "confidence unknown"], ["de", "sehr dünn", "Konfidenz unbekannt"]]) {
    const {confidenceText, datenlageCell} = ui(locale);
    const universe = row("PRESENT", 3, 120, .025);
    const other = row("ZERO_COUNT", 0, 20, 0, {component: "corpus_tuned"});
    const item = {tier: "D", confidence: .06, confidence_level: "low", confidence_basis: "gezaehlte_null", components: [universe, other]};
    assert.equal(datenlageCell(item).children[0], `3/120 · ${word}`);
    assert.match(confidenceText(item), /3 (of|von) 120/);
    assert.ok(confidenceText(item).endsWith(word));
    assert.equal(confidenceText({...item, confidence: null, components: []}), absent);
    assert.equal(confidenceText({...item, confidence_level: "pretend-high", components: []}), absent);
  }
});

test("contradictory zero classification cannot yield counted absence in any usage surface", () => {
  for (const locale of ["en", "de"]) {
    const {signalRow, componentStatus, unknownCell, componentNote} = ui(locale);
    for (const invalid of [row("ZERO_COUNT", 5, 120, .25), row("ZERO_COUNT", 0, 120, .25), row("ZERO_COUNT", 0, 0, 0)]) {
      assert.equal(componentStatus(invalid)[2], "VALUE_UNKNOWN");
      assert.equal(signalRow(invalid)[1], "unknown");
      assert.match(componentNote({...invalid, reason: "ZERO_COUNT"}), /consistent|konsistent/);
      assert.doesNotMatch(unknownCell(null, {reason:"ZERO_COUNT_ONLY", components:[invalid]}).children[0], /0\//);
    }
    const zero = row("ZERO_COUNT", 0, 120, 0);
    assert.equal(componentStatus(zero)[2], "ZERO_COUNT");
    assert.match(unknownCell(null, {reason:"ZERO_COUNT_ONLY", components:[zero]}).children[0], /0\/120/);
  }
});
