"use strict";
// Card allocation (#1419): copies bound by saved decks, overbooking and storage locations.
// Display only; nothing is locked. Loaded by app.js (loadAllocation) and shown on the pool
// tiles (allocationTileNote) and in the card window (allocationDetail).

const StudioAllocation = { data: null };

async function loadAllocation(api) {
  try {
    StudioAllocation.data = await api("/api/allocation");
  } catch (error) {
    StudioAllocation.data = null; // the tiles simply show no binding then
  }
}

function allocationOf(cardId) {
  return StudioAllocation.data && StudioAllocation.data.cards ? StudioAllocation.data.cards[cardId] || null : null;
}

function allocationTileNote(h, card) {
  const entry = allocationOf(card.card_id);
  if (!entry || !entry.decks.length) return "";
  const text = ` · in ${StudioUI.num(entry.decks.length, 0)} ${entry.decks.length === 1 ? "deck" : "decks"} (${StudioUI.num(entry.bound, 0)} allocated)`;
  return entry.overbooked
    ? h("span", { class: "warn overbooked", title: `Allocated: ${StudioUI.num(entry.bound, 0)}, available: ${StudioUI.num(entry.available, 0)} (overbooked; information only, no lock)` }, text + " · overbooked")
    : h("span", { title: entry.decks.map((item) => `${item.deck_name} (${item.branch}): ${StudioUI.num(item.quantity, 0)}`).join("\n") }, text);
}

function allocationDetail(h, card) {
  const data = StudioAllocation.data;
  if (!data) return "";
  const entry = allocationOf(card.card_id);
  const parts = [h("h3", {}, "Copy allocation")];
  if (!entry || !entry.decks.length) {
    parts.push(h("p", { id: "allocation-free" }, `Not allocated to any saved deck (${StudioUI.num(card.available, 0)} available).`));
  } else {
    parts.push(h("p", { id: "allocation-summary", class: entry.overbooked ? "warn" : "" },
      `${StudioUI.num(entry.bound, 0)} allocated out of ${entry.available === null ? "unknown" : StudioUI.num(entry.available, 0)} available copies` + (entry.overbooked ? " – overbooked (information only; no deck is changed)." : ".")));
    parts.push(h("ul", { id: "allocation-decks" }, entry.decks.map((item) => h("li", {}, `${StudioUI.num(item.quantity, 0)}× in “${item.deck_name}” (variant ${item.branch}, revision ${item.revision_id})`))));
  }
  if (entry && entry.other_variants.length) {
    parts.push(h("p", { class: "note" }, "Also in other variants (alternatives only; no copies allocated): " + entry.other_variants.map((item) => `“${item.deck_name}” ${item.branch} (${StudioUI.num(item.quantity, 0)}×)`).join(", ")));
  }
  if (card.reserved) parts.push(h("p", { class: "note" }, `${StudioUI.num(card.reserved, 0)} copies are reserved for opponent decks and excluded from available copies.`));
  if (entry && entry.locations) {
    const located = entry.locations.reduce((sum, item) => sum + item.quantity, 0);
    const allExact = entry.locations.every((item) => item.exact && !item.unknown_lots);
    const text = (item) => (item.exact ? `${StudioUI.num(item.quantity, 0)}×` : `at least ${StudioUI.num(item.quantity, 0)}×`) + ` ${item.name}` + (item.unknown_lots ? ` (+ ${StudioUI.num(item.unknown_lots, 0)} lots without counts)` : "");
    parts.push(h("p", { id: "allocation-locations" }, `Location from the collection file (${allExact ? "" : "at least "}${StudioUI.num(located, 0)} of ${StudioUI.num(card.owned, 0)} copies located): ` + entry.locations.map(text).join(", ")));
  }
  parts.push(h("p", { class: "note" }, "A saved deck allocates copies from its main variant (or its most recently saved variant if there is no main). Other variants and drafts do not allocate copies. A card is overbooked when allocated copies exceed available copies."));
  return h("div", { class: "allocation" }, ...parts);
}
