"use strict";

const allocationGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Card allocation (#1419): copies bound by saved decks, overbooking and storage locations.
// Display only; nothing is locked. Loaded by app.js (loadAllocation) and shown on the pool
// tiles (allocationTileNote) and in the card window (allocationDetail).

const StudioAllocation = { data: null, failed: false };

async function loadAllocation(api) {
  try {
    StudioAllocation.data = await api("/api/allocation");
    StudioAllocation.failed = false;
  } catch (error) {
    StudioAllocation.data = null;
    StudioAllocation.failed = true; // bound copies are unknown then, never counted as free
  }
}

function allocationOf(cardId) {
  return StudioAllocation.data && StudioAllocation.data.cards ? StudioAllocation.data.cards[cardId] || null : null;
}

// Copies left for one more deck: free for own decks minus those in saved decks, never below 0.
function unallocatedCopies(card) {
  if (StudioAllocation.failed) return allocationGerman ? "unbekannt" : "unknown";
  const entry = allocationOf(card.card_id);
  return entry && entry.available !== null ? Math.max(0, entry.available - entry.bound) : card.available;
}

function allocationTileNote(h, card) {
  const entry = allocationOf(card.card_id);
  if (!entry || !entry.decks.length) return "";
  const text = (allocationGerman ? ` · in ${StudioUI.num(entry.decks.length, 0)} ${entry.decks.length === 1 ? "Deck" : "Decks"} (${StudioUI.num(entry.bound, 0)} gebunden)` : ` · in ${StudioUI.num(entry.decks.length, 0)} ${entry.decks.length === 1 ? "deck" : "decks"} (${StudioUI.num(entry.bound, 0)} allocated)`);
  return entry.overbooked
    ? h("span", { class: "warn overbooked", title: (allocationGerman ? `Gebunden ${StudioUI.num(entry.bound, 0)}, frei ${StudioUI.num(entry.available, 0)}: überbucht (Daten-Hinweis, keine Sperre)` : `Allocated: ${StudioUI.num(entry.bound, 0)}, available: ${StudioUI.num(entry.available, 0)} (overbooked; information only, no lock)`) }, text + (allocationGerman ? " · überbucht" : " · overbooked"))
    : h("span", { title: entry.decks.map((item) => `${item.deck_name} (${item.branch}): ${StudioUI.num(item.quantity, 0)}`).join("\n") }, text);
}

function allocationDetail(h, card) {
  const data = StudioAllocation.data;
  if (StudioAllocation.failed) return h("p", { class: "note", id: "allocation-unknown" }, (allocationGerman ? "Die Belegung ist unbekannt: sie konnte nicht gelesen werden." : "Copy allocation is unknown: it could not be read."));
  if (!data) return "";
  const entry = allocationOf(card.card_id);
  const parts = [h("h3", {}, (allocationGerman ? "Belegung" : "Copy allocation"))];
  if (!entry || !entry.decks.length) {
    parts.push(h("p", { id: "allocation-free" }, (allocationGerman ? `In keinem gespeicherten Deck gebunden (${StudioUI.num(card.available, 0)} frei).` : `Not allocated to any saved deck (${StudioUI.num(card.available, 0)} available).`)));
  } else {
    parts.push(h("p", { id: "allocation-summary", class: entry.overbooked ? "warn" : "" },
      (allocationGerman ? `${StudioUI.num(entry.bound, 0)} gebunden von ${entry.available === null ? "unbekannt" : StudioUI.num(entry.available, 0)} freien Exemplaren` : `${StudioUI.num(entry.bound, 0)} allocated out of ${entry.available === null ? "unknown" : StudioUI.num(entry.available, 0)} available copies`) + (entry.overbooked ? (allocationGerman ? " – überbucht (Daten-Hinweis, kein Deck wird geändert)." : " – overbooked (information only; no deck is changed).") : ".")));
    parts.push(h("ul", { id: "allocation-decks" }, entry.decks.map((item) => h("li", {}, (allocationGerman ? `${StudioUI.num(item.quantity, 0)}× in „${item.deck_name}“ (Variante ${item.branch}, Stand ${item.revision_id})` : `${StudioUI.num(item.quantity, 0)}× in “${item.deck_name}” (variant ${item.branch}, revision ${item.revision_id})`)))));
  }
  if (entry && entry.other_variants.length) {
    parts.push(h("p", { class: "note" }, (allocationGerman ? "Auch in weiteren Varianten (Alternativen, binden nichts): " : "Also in other variants (alternatives only; no copies allocated): ") + entry.other_variants.map((item) => (allocationGerman ? `„${item.deck_name}“ ${item.branch} (${StudioUI.num(item.quantity, 0)}×)` : `“${item.deck_name}” ${item.branch} (${StudioUI.num(item.quantity, 0)}×)`)).join(", ")));
  }
  if (card.reserved) parts.push(h("p", { class: "note" }, (allocationGerman ? `${StudioUI.num(card.reserved, 0)} Exemplar(e) sind für Gegner-Decks reserviert und zählen nicht zu den freien.` : `${StudioUI.num(card.reserved, 0)} copies are reserved for opponent decks and excluded from available copies.`)));
  if (entry && entry.locations) {
    const located = entry.locations.reduce((sum, item) => sum + item.quantity, 0);
    const allExact = entry.locations.every((item) => item.exact && !item.unknown_lots);
    const text = (item) => (item.exact ? `${StudioUI.num(item.quantity, 0)}×` : (allocationGerman ? `mindestens ${StudioUI.num(item.quantity, 0)}×` : `at least ${StudioUI.num(item.quantity, 0)}×`)) + ` ${item.name}` + (item.unknown_lots ? (allocationGerman ? ` (+ ${StudioUI.num(item.unknown_lots, 0)} Posten ohne Anzahl)` : ` (+ ${StudioUI.num(item.unknown_lots, 0)} lots without counts)`) : "");
    parts.push(h("p", { id: "allocation-locations" }, (allocationGerman ? `Standort laut Sammlungsdatei (${allExact ? "" : "mindestens "}${StudioUI.num(located, 0)} von ${StudioUI.num(card.owned, 0)} Exemplaren zugeordnet): ` : `Location from the collection file (${allExact ? "" : "at least "}${StudioUI.num(located, 0)} of ${StudioUI.num(card.owned, 0)} copies located): `) + entry.locations.map(text).join(", ")));
  }
  parts.push(h("p", { class: "note" }, "A saved deck allocates copies from its main variant (or its most recently saved variant if there is no main). Other variants and drafts do not allocate copies. A card is overbooked when allocated copies exceed available copies."));
  return h("div", { class: "allocation" }, ...parts);
}
