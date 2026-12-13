import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const shortlist = readFileSync(
  new URL("../../src/commander_lab/studio/static/tam_shortlist.js", import.meta.url),
  "utf8",
);
const begin = shortlist.indexOf("  function datedPrice(");
const end = shortlist.indexOf("  function selectedCardAction(", begin);
assert.ok(begin >= 0 && end > begin);
const ID = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
const validCard = card => typeof card?.oracle_id === "string" && ID.test(card.oracle_id) && typeof card.name === "string";
const {quote, alternative} = vm.runInNewContext(shortlist.slice(begin, end) +
  "\n({quote: selectedGuide, alternative: selectedBudget})", {validCard, ID});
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
  assert.match(en(trend).text, /unknown finish/i);
});

test("Scryfall EUR estimate is distinct and foil fallback is labelled only when reported", () => {
  assert.match(en(estimate).text, /Scryfall price estimate · 4\.25 EUR · As of 2026-12-10/);
  assert.match(de(estimate).text, /Scryfall-Richtpreis \(Näherung\) · 4,25 EUR · Stand 2026-12-10/);
  assert.equal(en(estimate).attrs["data-tam-finder-price"], "scryfall_finder_estimate");
  assert.doesNotMatch(en(estimate).text, /Cardmarket|Foil \(/);
  assert.match(en(estimate).text, / · Nonfoil$/);
  assert.match(de(estimate).text, / · Nicht-Foil$/);
  assert.match(en({...estimate, finish: "foil_fallback"}).text, /Foil \(no nonfoil estimate\)/);
  assert.match(de({...estimate, finish: "foil_fallback"}).text, /Foil \(kein Nicht-Foil-Richtwert\)/);
});

test("unknown, mixed provenance, invalid amount, or legacy LOW never appears as a price", () => {
  const refusals = [
    null, {...trend, basis: "low", finish: "nonfoil"},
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

const reference = "a75445d3-1303-4bb5-89ad-26ea93fecd48";
const peer = "1bd3e453-aa21-4ee6-95c2-d6d920ee8e7a";
const option = {
  kind:"cheaper", name:"Terramorphic Expanse", oracle_id:peer,
  source:"scryfall_finder_estimate", currency:"EUR", finish:"nonfoil",
  reference_eur_cents:425, eur_cents:125, as_of:date,
};
const enBudget = row => alternative(h, english => english, reference, {oracle_id:reference, alternative:row});
const deBudget = row => alternative(h, (_english, german) => german, reference, {oracle_id:reference, alternative:row});

test("same job estimate compares dated nonfoil values without claiming a seller quote", () => {
  assert.match(enBudget(option).text, /Scryfall estimates · Nonfoil · As of 2026-12-10 · Selected card: 4\.25 EUR · Terramorphic Expanse: 1\.25 EUR/);
  assert.match(deBudget(option).text, /Scryfall-Schätzwerte · Nicht-Foil · Stand 2026-12-10 · Gewählte Karte: 4,25 EUR · Terramorphic Expanse: 1,25 EUR/);
  assert.doesNotMatch(deBudget(option).text, /günstiger|statt|Cardmarket/i);
  assert.equal(enBudget(option).attrs["data-tam-budget-result"], "cheaper");
});

test("owned alternative is rendered as plain ownership, even if erroneous fields claim a price", () => {
  const owned = {...option, kind:"owned", in_draft:true};
  assert.equal(deBudget(owned).text, "Schon vorhanden: Terramorphic Expanse · Bereits in dieser Liste");
  assert.match(enBudget(owned).text, /Already owned: Terramorphic Expanse/);
  assert.doesNotMatch(deBudget(owned).text, /EUR|Richtpreis|günstiger|\d/);
});

test("different source, finish, currency, price, date or selected identity is not a valid saving", () => {
  for (const bad of [
    null, {...option, source:"cardmarket_guide"}, {...option, finish:"foil_fallback"},
    {...option, currency:"USD"}, {...option, eur_cents:425}, {...option, eur_cents:0},
    {...option, eur_cents:1.25}, {...option, reference_eur_cents:100000001},
    {...option, as_of:"2026-02-31"}, {...option, oracle_id:reference},
  ]) assert.equal(enBudget(bad).attrs["data-tam-budget-result"], "unknown");
  const wrong = alternative(h, english=>english, peer, {oracle_id:reference, alternative:option});
  assert.equal(wrong.attrs["data-tam-budget-result"], "unknown");
});


test("exact guide trend shows its finish and verified printing", () => {
  const exact = {...trend, finish:"foil", printing:{product_id:502,
    scryfall_id:"00000000-0000-0000-0000-000000000202", set_code:"xyz", collector_number:"8"}};
  assert.match(en(exact).text, /foil/i);
  assert.match(en(exact).text, /502/);
  assert.match(en(exact).text, /xyz/i);
  assert.match(en(exact).text, /8/);
  assert.match(de(exact).text, /foil/i);
  assert.match(de(exact).text, /502/);
});

test("an exact trend or collection basis needs coherent first-party printing proof", () => {
  const printing = {product_id:502, scryfall_id:peer, set_code:"xyz", collector_number:"8"};
  for (const payload of [
    {...trend, finish:"foil", printing:{...printing, scryfall_id:"wrong"}},
    {...trend, finish:"foil", printing:{...printing, set_code:"  "}},
    {...trend, finish:"foil", printing:{...printing, collector_number:" "}},
    {...trend, collection_basis:"exact"},
    {...estimate, collection_basis:"approximate"},
    {...estimate, printing},
  ]) assert.equal(en(payload).attrs["data-tam-finder-price"], "unknown");
  assert.match(en({...trend, finish:"foil", printing, collection_basis:"exact"}).text, /Owned printing/);
});
