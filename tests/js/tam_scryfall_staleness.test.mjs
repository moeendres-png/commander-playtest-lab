import assert from "node:assert/strict";
import test from "node:test";
import StudioWishlist from "../../src/commander_lab/studio/static/wishlist.js";

function h(tag, props, ...children) {
  const el = { tag, props: props || {}, children: children.flat().filter((c) => c !== null && c !== undefined && c !== false) };
  el.replaceChildren = (...kids) => { el.children = kids.flat().filter((c) => c !== null && c !== undefined && c !== false); };
  return el;
}

const textOf = (el) =>
  el === null || el === undefined || el === false
    ? ""
    : typeof el !== "object"
      ? String(el)
      : el.children.map(textOf).join(" ");

const MISSING = [
  { card_id: "c-synth-1", name: "Synthetic Walker", missing: 1 },
  { card_id: "c-synth-2", name: "Synthetic Owned", missing: 1 },
];

const BASE_ANSWER = {
  kind: "Richtwert",
  source: "Scryfall prices.eur (lokale Bulk-Datei)",
  notice: "kein Angebot.",
  rule: "niedrigster Wert",
  cards: [
    { card_id: "c-synth-1", status: "value", eur_cents: 450, finish: "nonfoil", printing: "SYN 1" },
    { card_id: "c-synth-2", status: "owned", eur_cents: 999 },
  ],
};

test("TAM purchase view counts fresh Scryfall snapshot (stale === false) and excludes owned", () => {
  const answer = {
    ...BASE_ANSWER,
    snapshot: { bulk_date: "2026-12-10", date_basis: "Dateiname", imported_at: "2026-12-14", stale: false },
  };
  const rows = StudioWishlist.tamPurchaseRows(MISSING, answer);
  assert.equal(rows[0].cents, 450);
  assert.equal(rows[0].basis, "naeherung");
  assert.equal(rows[0].approxStale, false);
  assert.equal(rows[1].status, "owned");
  assert.equal(rows[1].cents, null);
  const summary = StudioWishlist.summarizeTamRows(rows);
  assert.equal(summary.sumCents, 450);
  assert.equal(summary.priced, 1);
  assert.equal(StudioWishlist.filterTamBudget(rows, 500).rows.length, 1);
});

test("TAM purchase view fails closed when Scryfall snapshot is stale (> 14 days) or missing stale flag", () => {
  for (const snapshot of [
    { bulk_date: "2026-11-01", date_basis: "Dateiname", imported_at: "2026-11-02", stale: true },
    { bulk_date: "2026-11-01", date_basis: "Dateiname", imported_at: "2026-11-02" },
    null,
  ]) {
    const answer = { ...BASE_ANSWER, snapshot };
    const rows = StudioWishlist.tamPurchaseRows(MISSING, answer);
    assert.equal(rows[0].cents, null, "stale or unverified Scryfall snapshot must never yield a counted price");
    assert.equal(rows[0].basis, null);
    assert.equal(rows[0].approxStale, true);
    const summary = StudioWishlist.summarizeTamRows(rows);
    assert.equal(summary.sumCents, null, "stale snapshot must never default to 0 EUR");
    assert.equal(summary.priced, 0);
    assert.equal(summary.without, 1);
    const filtered = StudioWishlist.filterTamBudget(rows, 500);
    assert.equal(filtered.rows.length, 0);
    assert.equal(filtered.hiddenUnknown, 1);
    if (snapshot) {
      const rendered = textOf(StudioWishlist.tamPurchaseView(h, answer, MISSING, { sort: "price-asc", budget: "" }));
      assert.match(rendered, /veraltet.*14 Tage.*zählt nicht/);
    }
  }
});
