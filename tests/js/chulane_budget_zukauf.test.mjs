import test from "node:test";
import assert from "node:assert/strict";
import StudioWishlist from "../../src/commander_lab/studio/static/wishlist.js";

test("chulaneBudgetAllowed allows only Chulane with includeUnowned === true", () => {
  assert.equal(StudioWishlist.chulaneBudgetAllowed("Chulane, Teller of Tales", true), true);
  assert.equal(StudioWishlist.chulaneBudgetAllowed("Chulane, Teller of Tales", false), false);
  assert.equal(StudioWishlist.chulaneBudgetAllowed("Tam, the Possibility", true), false);
  assert.equal(StudioWishlist.chulaneBudgetAllowed("Chulane, Teller of Tales", "true"), false);
  assert.equal(StudioWishlist.tamPricesAllowed("Chulane, Teller of Tales", true), false);
});

test("chulaneBudgetCapCents enforces 5 EUR creatures and 2 EUR non-creatures on front face only, unknown -> null", () => {
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Creature — Elf Scout"), 500);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Artifact Creature — Construct"), 500);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Creature — Elf // Land"), 500);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Sorcery"), 200);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Land"), 200);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Enchantment — Saga // Enchantment Creature — Goblin Shaman"), 200);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Land // Legendary Creature — Demon"), 200);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("Battle — Siege // Creature — Dinosaur"), 200);
  assert.equal(StudioWishlist.chulaneBudgetCapCents("// Creature — Elf"), null);
  assert.equal(StudioWishlist.chulaneBudgetCapCents(""), null);
  assert.equal(StudioWishlist.chulaneBudgetCapCents(null), null);
});

test("filterChulaneBudget hides over-cap, unknown, stale, owned and absent rows separately", () => {
  const missing = [
    { card_id: "c_ok", name: "Elf", missing: 1 },
    { card_id: "c_over", name: "Big Elf", missing: 1 },
    { card_id: "s_ok", name: "Ramp", missing: 1 },
    { card_id: "s_over", name: "Pricey Instant", missing: 1 },
    { card_id: "unk", name: "Unknown Card", missing: 1 },
    { card_id: "owned", name: "Owned Card", missing: 1 },
  ];
  const freshAnswer = {
    snapshot: { bulk_date: "2026-12-10", stale: false },
    guide_snapshot: null,
    cards: [
      { card_id: "c_ok", status: "value", eur_cents: 500, finish: "nonfoil", printing: "MH2 1", type_line: "Creature — Elf", budget_cap_cents: 500 },
      { card_id: "c_over", status: "value", eur_cents: 501, finish: "nonfoil", printing: "MH2 2", type_line: "Creature — Elf", budget_cap_cents: 500 },
      { card_id: "s_ok", status: "value", eur_cents: 200, finish: "nonfoil", printing: "CMR 1", type_line: "Sorcery", budget_cap_cents: 200 },
      { card_id: "s_over", status: "value", eur_cents: 201, finish: "foil", printing: "CMR 2", type_line: "Instant", budget_cap_cents: 200 },
      { card_id: "unk", status: "unknown", type_line: "Creature — Beast", budget_cap_cents: 500 },
      { card_id: "owned", status: "owned" },
    ],
  };
  const rows = StudioWishlist.chulanePurchaseRows(missing, freshAnswer);
  const filtered = StudioWishlist.filterChulaneBudget(rows, true);
  assert.deepEqual(filtered.rows.map((r) => r.card_id), ["c_ok", "s_ok"]);
  assert.equal(filtered.hiddenOver, 2);
  assert.equal(filtered.hiddenUnknown, 1);
  assert.equal(filtered.hiddenOwned, 1);
  assert.equal(filtered.hiddenAbsent, 0);

  // Stale Scryfall snapshot (> 14 days) hides approximations as unknown, never free
  const staleRows = StudioWishlist.chulanePurchaseRows(missing, {
    ...freshAnswer,
    snapshot: { bulk_date: "2026-11-01", stale: true },
  });
  const staleFiltered = StudioWishlist.filterChulaneBudget(staleRows, true);
  assert.equal(staleFiltered.rows.length, 0);
  assert.equal(staleFiltered.hiddenUnknown, 5);
  assert.equal(staleFiltered.hiddenOwned, 1);

  // Omitted snapshot.stale fails closed (never treats unverified freshness as fresh)
  const omittedStaleRows = StudioWishlist.chulanePurchaseRows(missing, {
    ...freshAnswer,
    snapshot: { bulk_date: "2026-12-10" },
  });
  const omittedStaleFiltered = StudioWishlist.filterChulaneBudget(omittedStaleRows, true);
  assert.equal(omittedStaleFiltered.rows.length, 0);
  assert.equal(omittedStaleFiltered.hiddenUnknown, 5);
  assert.equal(omittedStaleFiltered.hiddenOwned, 1);
});

test("chulanePurchaseView formats trend_winner printing object cleanly without [object Object]", () => {
  const h = (tag, props = {}, ...children) => ({
    tag,
    props,
    children: children.flat(),
    replaceChildren(...next) { this.children = next.flat(); },
  });
  const textOf = (node) => {
    if (node == null || typeof node === "boolean") return "";
    if (typeof node === "string" || typeof node === "number") return String(node);
    return (node.children || []).map(textOf).join(" ");
  };
  const missing = [{ card_id: "tw", name: "Tireless Provisioner", missing: 1 }];
  const answer = {
    snapshot: null,
    guide_snapshot: { guide_date: "2026-12-12", stale: false },
    cards: [{
      card_id: "tw",
      status: "unknown",
      type_line: "Creature — Elf Scout",
      budget_cap_cents: 500,
      guide: {
        low_cents: 120,
        trend_cents: 150,
        trend_basis: "exact_printing",
        trend_winner: {
          eur_cents: 150,
          finish: "nonfoil",
          printing: { product_id: 501, set_code: "mh2", collector_number: "180" },
        },
      },
    }],
  };
  const view = StudioWishlist.chulanePurchaseView(h, answer, missing, { capOnly: true });
  const rendered = textOf(view);
  assert.ok(rendered.includes("MH2 180"), rendered);
  assert.ok(rendered.includes("nonfoil"), rendered);
  assert.ok(!rendered.includes("[object Object]"), rendered);
});

test("chulanePurchaseView marks a price left out for age as stale, not just unknown", () => {
  const h = (tag, props = {}, ...children) => ({
    children: children.flat(),
    replaceChildren(...next) { this.children = next.flat(); },
  });
  const textOf = (node) => (node && typeof node === "object"
    ? (node.children || []).map(textOf).join(" ")
    : typeof node === "string" ? node : "");
  const missing = [{ card_id: "s", name: "Synthetic", missing: 1 }];
  const render = (snapshot, card) => textOf(StudioWishlist.chulanePurchaseView(
    h, { snapshot, guide_snapshot: null, cards: [{ card_id: "s", ...card }] }, missing, { capOnly: false },
  ));
  const old = { bulk_date: "2026-11-01", stale: true };
  const stale = /unknown \(stale\)|unbekannt \(veraltet\)/;
  assert.match(render(old, { status: "value", eur_cents: 100 }), stale);
  assert.doesNotMatch(render(old, { status: "unknown" }), stale);
});
