import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const pairedSrc = readFileSync(
  new URL("../../src/commander_lab/studio/static/paired.js", import.meta.url),
  "utf8",
);
const deckseriesSrc = readFileSync(
  new URL("../../src/commander_lab/studio/static/deckseries.js", import.meta.url),
  "utf8",
);

function evalSnippet(src, startMarker, endMarker, dg) {
  const start = src.indexOf(startMarker);
  const end = src.indexOf(endMarker, start);
  assert.ok(start >= 0 && end > start, `missing snippet markers in source`);
  const expr = src.slice(start, end).trim().replace(/,$/, "");
  const h = (tag, props, ...children) => ({ tag, props, children });
  const StudioUI = { num: (v) => String(v) };
  // the views in German mode: each file's copy(english, german) helper yields the German text
  const german = (_english, text) => text;
  return new Function("res", "item", "h", "StudioUI", "pairedCopy", "dsCopy", `return (${expr});`)(
    { derived_games: dg },
    { derived_games: dg },
    h,
    StudioUI,
    german,
    german,
  );
}

function textOf(node) {
  if (!node) return "";
  if (typeof node === "string") return node;
  return (node.children || []).map(textOf).join("");
}

test("paired.js derived_games display handles verified, unchecked, null total, and refuted states", () => {
  const start = "res.derived_games && (res.derived_games.derived_count > 0 || res.derived_games.spot_checks_failed > 0)";
  const end = 'h("div", { title: pairedCopy("Pairing saves';

  const ok = evalSnippet(pairedSrc, start, end, {
    derived_count: 9,
    total_variant_games: 40,
    spot_checks_verified: 2,
    spot_checks_failed: 0,
  });
  assert.equal(
    textOf(ok),
    "Partien der Variante gespielt / abgeleitet: 31 / 9 · Stichprobe 2 nachgespielt, alle gleich",
  );

  const unchecked = evalSnippet(pairedSrc, start, end, {
    derived_count: 9,
    total_variant_games: null,
    spot_checks_verified: 0,
    spot_checks_failed: 0,
  });
  assert.match(textOf(unchecked), /– \/ 9 · Stichprobe noch nicht belegt/);
  assert.doesNotMatch(textOf(unchecked), /alle gleich|NaN/);

  const refuted = evalSnippet(pairedSrc, start, end, {
    derived_count: 0,
    total_variant_games: 40,
    spot_checks_verified: 0,
    spot_checks_failed: 1,
  });
  assert.match(textOf(refuted), /verworfen \(1 Stichprobe abwich\), alle Partien gespielt/);

  const missingLog = evalSnippet(pairedSrc, start, end, {
    derived_count: 0,
    total_variant_games: 40,
    spot_checks_verified: 0,
    spot_checks_failed: 1,
    refuted_reason: "missing_log",
  });
  assert.match(textOf(missingLog), /verworfen \(1 Stichprobe nicht prüfbar\), alle Partien gespielt/);
});

test("deckseries.js derived_games display handles verified, unchecked, null total, and refuted states", () => {
  const start = "item.derived_games && (item.derived_games.derived_count > 0 || item.derived_games.spot_checks_failed > 0)";
  const end = 'h("div", { class: "muted" }, DECK_SERIES_ALIGNMENT_TEXT';

  const ok = evalSnippet(deckseriesSrc, start, end, {
    derived_count: 9,
    total_variant_games: 40,
    spot_checks_verified: 2,
    spot_checks_failed: 0,
  });
  assert.equal(
    textOf(ok),
    "Abgeleitet, nicht gespielt: 9 / 40 Partien der Variante · Stichprobe 2 nachgespielt, alle gleich",
  );

  const unchecked = evalSnippet(deckseriesSrc, start, end, {
    derived_count: 9,
    total_variant_games: undefined,
    spot_checks_verified: 0,
    spot_checks_failed: 0,
  });
  assert.match(textOf(unchecked), /9 \/ – Partien der Variante · Stichprobe noch nicht belegt/);
  assert.doesNotMatch(textOf(unchecked), /alle gleich|NaN/);

  const refuted = evalSnippet(deckseriesSrc, start, end, {
    derived_count: 0,
    total_variant_games: 40,
    spot_checks_verified: 0,
    spot_checks_failed: 1,
  });
  assert.match(textOf(refuted), /verworfen \(1 Stichprobe abwich\), alle Partien gespielt/);

  const missingLog = evalSnippet(deckseriesSrc, start, end, {
    derived_count: 0,
    total_variant_games: 40,
    spot_checks_verified: 0,
    spot_checks_failed: 1,
    refuted_reason: "missing_log",
  });
  assert.match(textOf(missingLog), /verworfen \(1 Stichprobe nicht prüfbar\), alle Partien gespielt/);
});
