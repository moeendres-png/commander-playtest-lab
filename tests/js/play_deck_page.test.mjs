import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

// The pure parts of the page "Play decks". The page itself runs in tests/js/browser/play_deck_page.js.
const Deck = createRequire(import.meta.url)("../../src/commander_lab/studio/static/spieldeck.js");

const card = (name, type_line, mana_cost = "", mana_value = 0, more = {}) => ({ name, type_line, mana_cost, mana_value, oracle_text: "", ...more });
const spell = (cost, qty = 1) => ({ card: card(`Spell ${cost}`, "Instant", cost, 2), qty });
const sum = (plan) => Object.values(plan).reduce((all, count) => all + count, 0);

test("missing basics follow the coloured mana symbols", () => {
  assert.deepEqual(Deck.fillBasics([spell("{G}{G}{G}"), spell("{1}{W}")], "WG", 42), { Plains: 10, Forest: 30 });
  assert.deepEqual(Deck.fillBasics([spell("{G/W}")], "WG", 11), { Plains: 5, Forest: 5 });
});

test("basics that are there already count and none is taken away", () => {
  const forest = { card: card("Forest", "Basic Land — Forest"), qty: 20 };
  assert.deepEqual(Deck.fillBasics([forest, spell("{G}"), spell("{W}")], "WG", 32), { Plains: 10 });
  const snow = { card: card("Snow-Covered Forest", "Basic Snow Land — Forest"), qty: 5 };
  assert.deepEqual(Deck.fillBasics([snow, spell("{G}{W}")], "WG", 16), { Plains: 8, Forest: 2 });
});

test("the deck is filled exactly, whatever the mix", () => {
  for (const identity of ["W", "WU", "WUB", "WUBR", "WUBRG"]) {
    for (let size = 2; size <= 100; size += 7) assert.equal(sum(Deck.fillBasics([spell("{W}")], identity, size)), size - 1, `${identity} ${size}`);
  }
  assert.deepEqual(Deck.fillBasics([], "", 7), { Wastes: 7 });
  assert.equal(sum(Deck.fillBasics([], "UR", 9)), 9, "without any symbol the colours share");
  assert.deepEqual(Deck.fillBasics([spell("{G}", 100)], "G"), {});
  assert.deepEqual(Deck.fillBasics([spell("{G}", 105)], "G"), {});
});

test("cards are grouped by what they are on the front", () => {
  const rows = [
    card("Bear", "Creature — Bear", "{1}{G}", 2), card("Golem", "Artifact Creature — Golem", "{3}", 3), card("Dryad Arbor", "Land Creature — Forest Dryad"),
    card("Ring", "Artifact", "{1}", 1), card("Forest", "Basic Land — Forest"), card("Recovery // Sanctuary", "Sorcery // Land", "{2}{G}", 3), card("Thing", "Conspiracy"),
  ].map((item) => ({ card: item, qty: 1 }));
  assert.deepEqual(Deck.grouped(rows).map((part) => [part.group, part.count]), [["creature", 3], ["sorcery", 1], ["artifact", 1], ["land", 1], ["other", 1]]);
  assert.deepEqual(Deck.curve(rows), [2, 1, 1, 2, 0, 0, 0, 0]);
});

test("only basics and cards that say so come in several copies", () => {
  assert.equal(Deck.many(card("Forest", "Basic Land — Forest")), true);
  assert.equal(Deck.many(card("Rats", "Creature", "", 3, { oracle_text: "A deck can have any number of cards named Rats." })), true);
  assert.equal(Deck.many(card("Dwarves", "Creature", "", 3, { oracle_text: "A deck can have up to seven cards named Dwarves." })), true);
  assert.equal(Deck.many(card("Ring", "Artifact")), false);
});

test("the text keeps the lines nobody could read, each in its part", () => {
  const text = Deck.deckText([card("Ann", "Legendary Creature")], [{ card: card("Forest", "Basic Land"), qty: 2 }], [{ text: "1 Annn", commander: true }, { text: "1 Forrest", commander: false }]);
  assert.equal(text, "Commander\n1 Ann\n1 Annn\n\nDeck\n2 Forest\n1 Forrest\n");
});

test("the way back leads only to a page of this folder", () => {
  assert.equal(Deck.returnPage("?return=lobby.html"), "lobby.html");
  for (const bad of ["", "?return=https://evil.example/a.html", "?return=//evil.html", "?return=../a.html", "?return=a.html%0A", "?return=javascript:a.html", "?return=A.html"]) assert.equal(Deck.returnPage(bad), null, bad);
});
