import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const shortlist = readFileSync(
  new URL("../../src/commander_lab/studio/static/tam_shortlist.js", import.meta.url),
  "utf8",
);
const begin = shortlist.indexOf("  function selectedGuide(");
const end = shortlist.indexOf("  function selectedCardAction(", begin);
assert.ok(begin >= 0 && end > begin);
const quote = vm.runInNewContext(shortlist.slice(begin, end) + "\nselectedGuide");
const h = (tag, attrs, text) => ({tag, attrs, text: text.replace(/\s+/g, " ")});
const date = "2026-12-10";
const trend = {
  source: "cardmarket_guide", basis: "trend", currency: "EUR", eur_cents: 234, as_of: date, finish: null,
};
const estimate = {
  source: "scryfall_finder_estimate", basis: "estimate", currency: "EUR", eur_cents: 425,
  as_of: date, finish: "nonfoil",
};
const en = (data) => quote(h, (english) => english, data);
const de = (data) => quote(h, (_english, german) => german, data);

test("explicit card shows a dated Cardmarket EUR trend, not a LOW or foil assertion", () => {
  assert.match(en(trend).text, /Cardmarket EUR Trend · 2\.34 EUR · As of 2026-12-10/);
  assert.match(de(trend).text, /Cardmarket EUR Trend · 2,34 EUR · Stand 2026-12-10/);
  assert.equal(en(trend).attrs["data-tam-finder-price"], "cardmarket_guide");
  assert.doesNotMatch(en(trend).text, /low|foil|shipping|condition/i);
});

test("Scryfall EUR estimate is distinct and foil fallback is labelled only when reported", () => {
  assert.match(en(estimate).text, /Scryfall price estimate · 4\.25 EUR · As of 2026-12-10/);
  assert.match(de(estimate).text, /Scryfall-Richtpreis \(Näherung\) · 4,25 EUR · Stand 2026-12-10/);
  assert.equal(en(estimate).attrs["data-tam-finder-price"], "scryfall_finder_estimate");
  assert.doesNotMatch(en(estimate).text, /Cardmarket|foil/);
  assert.match(en({...estimate, finish: "foil_fallback"}).text, /Foil \(no nonfoil estimate\)/);
  assert.match(de({...estimate, finish: "foil_fallback"}).text, /Foil \(kein Nicht-Foil-Richtwert\)/);
});

test("unknown, mixed provenance, invalid amount, or legacy LOW never appears as a price", () => {
  const refusals = [
    null, {...trend, basis: "low", finish: "nonfoil"}, {...trend, finish: "foil"},
    {...trend, currency: "USD"}, {...trend, eur_cents: 0}, {...trend, eur_cents: 1.25},
    {...trend, as_of: null}, {...trend, as_of: "2026-02-31"}, {...estimate, source: "manual"}, {...estimate, finish: null},
    {...estimate, basis: "trend"},
  ];
  for (const data of refusals) {
    assert.equal(en(data).text, "Reference price unknown.");
    assert.equal(de(data).text, "Richtpreis unbekannt.");
    assert.equal(en(data).attrs["data-tam-finder-price"], "unknown");
  }
});
