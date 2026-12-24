// Pool tile: "still available" leaves out reserved copies and copies in saved decks.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const source = readFileSync(
  new URL("../../src/commander_lab/studio/static/allocation.js", import.meta.url), "utf8");

function unallocated(cards, card) {
  const context = { StudioLocale: { language: "de" } };
  vm.createContext(context);
  vm.runInContext(`${source}\nglobalThis.setData = (data) => { StudioAllocation.data = data; };`, context);
  context.setData(cards && { cards });
  return context.unallocatedCopies(card);
}

const card = { card_id: "a", available: 6 };

test("copies in saved decks are no longer available", () => {
  assert.equal(unallocated({ a: { available: 6, bound: 2, decks: [{}, {}] } }, card), 4);
});

test("an overbooked card has none left, never a negative number", () => {
  assert.equal(unallocated({ a: { available: 1, bound: 3, decks: [{}] } }, card), 0);
});

test("without an allocation the inventory count stays", () => {
  assert.equal(unallocated({}, card), 6);
  assert.equal(unallocated(null, card), 6);
  assert.equal(unallocated({ a: { available: null, bound: 1, decks: [{}] } }, card), 6);
});
