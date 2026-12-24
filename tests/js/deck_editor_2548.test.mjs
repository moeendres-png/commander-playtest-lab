// The deck editor's list: loading a module, purchases that joined the collection, copy limits.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const src = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const part = (from, to) => src.slice(src.indexOf(from), src.indexOf(to, src.indexOf(from)));
const plain = (value) => JSON.parse(JSON.stringify(value));

function editor(cards) {
  const context = {
    state: { byId: new Map(cards.map((card) => [card.card_id, card])), list: new Map([["old", 1]]), commanderIds: ["cmd"] },
    saved: 0, toasts: [], buildCopy: (en) => en,
  };
  runInNewContext(`${part("function replaceWorkingList(", "function changed()")}
    ${part("function withCollectionIds(", 'document.addEventListener("visibilitychange"')}
    ${part("const COPY_WORDS", "function maxCopies(")}
    function changed() { saved += 1; } function toast(text) { toasts.push(text); }
    Object.assign(globalThis, { replaceWorkingList, withCollectionIds, copyLimit });`, context);
  return context;
}

test("every helper the page calls to mark an edit exists", () => {
  assert.doesNotMatch(src, /markDirty/);
});

test("a module replaces the main cards, keeps the commander and is saved as a draft", () => {
  const page = editor([{ card_id: "a" }, { card_id: "b" }]);
  assert.equal(page.replaceWorkingList([{ card_id: "x", is_commander: true, qty: 1 }, { card_id: "a", qty: 2 }]), true);
  assert.deepEqual(plain([...page.state.list]), [["a", 2]]);
  assert.deepEqual(plain(page.state.commanderIds), ["cmd"]);
  assert.equal(page.saved, 1);
  page.replaceWorkingList([{ card_id: "x", zone: "commander", quantity: 1 }, { card_id: "b", zone: "main", quantity: 3 }]);
  assert.deepEqual(plain([...page.state.list]), [["b", 3]]);
});

test("a module with a card outside the pool changes nothing", () => {
  const page = editor([{ card_id: "a" }]);
  assert.equal(page.replaceWorkingList([{ card_id: "a", qty: 1 }, { card_id: "gone", qty: 1 }]), false);
  assert.deepEqual(plain([...page.state.list]), [["old", 1]]);
  assert.equal(page.saved, 0);
  assert.equal(page.toasts.length, 1);
});

test("a planned purchase opens under its collection id once the card is owned", () => {
  const page = editor([{ card_id: "card:1", oracle_id: "o1" }, { card_id: "scryfall:o2", oracle_id: "o2", in_collection: false }]);
  const row = (card_id, quantity = 1, zone = "main") => ({ card_id, quantity, zone });
  assert.deepEqual(plain(page.withCollectionIds([row("cmd", 1, "commander"), row("scryfall:o1"), row("scryfall:o2")])),
    [row("cmd", 1, "commander"), row("card:1"), row("scryfall:o2")]);
  // the list held both ids of one card: no copy disappears
  assert.deepEqual(plain(page.withCollectionIds([row("card:1"), row("scryfall:o1")])), [row("card:1", 2)]);
  assert.deepEqual(plain(page.withCollectionIds([row("scryfall:o1"), row("card:1")])), [row("card:1", 2)]);
  // an id nobody knows stays, so the load still refuses it
  assert.deepEqual(plain(page.withCollectionIds([row("scryfall:o9")])), [row("scryfall:o9")]);
  // a repeated row is not repaired silently
  assert.equal(page.withCollectionIds([row("card:1"), row("card:1"), row("scryfall:o9")]).length, 3);
});

test("copy limits follow the card text", () => {
  const { copyLimit } = editor([]);
  assert.equal(copyLimit({ text: "Flying" }), 1);
  assert.equal(copyLimit({ basic: true, text: "" }), Infinity);
  assert.equal(copyLimit({ text: "A deck can have any number of cards named Rat Colony." }), Infinity);
  assert.equal(copyLimit({ text: "A deck can have up to nine cards named Nazgûl." }), 9);
});
