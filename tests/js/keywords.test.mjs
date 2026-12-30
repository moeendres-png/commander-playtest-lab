// node --test tests/js/keywords.test.mjs  (#2030, Bold-UX N4)
// The static keyword reminder table of static/keywords.js: coverage of the
// evergreen set, the ability-word distinction, the no-invented-number
// discipline, and the pure resolution/badge/zoom models both surfaces use.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const SOURCE = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../src/commander_lab/studio/static/keywords.js"
);
const KW = require(SOURCE);

const EVERGREEN = [
  "Flying", "Reach", "Vigilance", "Haste", "Flash", "Defender",
  "First strike", "Double strike", "Deathtouch", "Lifelink", "Trample",
  "Menace", "Indestructible", "Hexproof", "Ward", "Protection",
];

test("every evergreen keyword has a reminder sentence", () => {
  for (const name of EVERGREEN) {
    const text = KW.explain(name).text;
    assert.equal(typeof text, "string", name);
    assert.ok(text.length > 10, name);
    assert.equal(KW.classify(name), "reminder", name);
  }
});

test("lookup is case- and spacing-insensitive (store spelling is Scryfall's)", () => {
  assert.equal(KW.explain("first strike").text, KW.explain("First strike").text);
  assert.equal(KW.explain("  Double   Strike ").text, KW.explain("Double strike").text);
  assert.equal(KW.displayName("first strike"), "First strike");
});

test("ability words are named as ability words and get no sentence", () => {
  for (const name of ["Landfall", "Threshold", "Delirium", "Metalcraft", "Domain"]) {
    assert.equal(KW.isAbilityWord(name), true, name);
    assert.equal(KW.explain(name).text, null, name);
    assert.equal(KW.explain(name).kind, "ability-word", name);
    assert.equal(KW.explain(name).text, null, name);
  }
});

test("a keyword outside the table gets no guessed sentence", () => {
  for (const name of ["Banding", "Shadow", "Fear", "Bushido", "Treasure", "Food"]) {
    assert.equal(KW.explain(name).text, null, name);
    assert.equal(KW.explain(name).kind, "unknown", name);
    assert.equal(KW.explain(name).text, null, name);
  }
});

test("no sentence carries an invented number or cost (parameter discipline)", () => {
  // Keywords whose value is a per-card parameter never bake one in.
  for (const name of ["Ward", "Scry", "Surveil", "Mill", "Kicker", "Cycling", "Flashback", "Equip", "Toxic", "Protection"]) {
    const text = KW.explain(name).text;
    assert.ok(!/\d/.test(text), `${name}: ${text}`);
    assert.ok(!/€|\$/.test(text), `${name}: ${text}`);
  }
  // Ward in particular points at the cost printed on the card itself.
  assert.ok(KW.explain("Ward").text.includes("ward cost shown on the card"));
  // The only digits in the whole table are fixed parts of a keyword's own
  // definition, identical on every card: prowess is always +1/+1, and a Clue
  // token's printed activation cost is always {2}.
  for (const name of KW.REMINDER_NAMES) {
    if (name === "Prowess" || name === "Investigate") continue;
    assert.ok(!/\d/.test(KW.explain(name).text), `${name}: ${KW.explain(name).text}`);
  }
  assert.ok(KW.explain("Prowess").text.includes("+1/+1"));
  assert.ok(KW.explain("Investigate").text.includes("{2}"));
});

test("resolveKeywords: precedence card > facts > combat booleans, deduped", () => {
  const bools = { flying: true, trample: true, reach: false };
  assert.deepEqual(
    KW.resolveKeywords({ card: { keywords: ["Menace"] }, fact: { keywords: ["Flying"] }, combatBooleans: bools }),
    ["Menace"]
  );
  assert.deepEqual(
    KW.resolveKeywords({ card: {}, fact: { keywords: ["Flying", "flying", " Trample "] }, combatBooleans: bools }),
    ["Flying", "Trample"]
  );
  assert.deepEqual(
    KW.resolveKeywords({ card: {}, fact: { keywords: [] }, combatBooleans: bools }),
    ["Flying", "Trample"]
  );
  assert.deepEqual(KW.resolveKeywords({}), []);
  assert.deepEqual(KW.resolveKeywords(), []);
  assert.deepEqual(KW.resolveKeywords({ card: null, fact: null, combatBooleans: null }), []);
});

test("resolveKeywords: face-down cards resolve to nothing", () => {
  assert.deepEqual(
    KW.resolveKeywords({ card: { face_down: true, keywords: ["Flying"] }, fact: { keywords: ["Flying"] } }),
    []
  );
});

test("badgeModel: at most 3 visible badges, the rest is overflow", () => {
  const model = KW.badgeModel(["Flying", "Trample", "Haste", "Menace", "Reach"]);
  assert.equal(model.total, 5);
  assert.equal(model.visible.length, 3);
  assert.equal(model.overflow, 2);
  assert.deepEqual(model.visible.map((e) => e.name), ["Flying", "Trample", "Haste"]);
  // every visible entry carries the same sentence the zoom model serves
  const zoom = KW.zoomModel(["Flying", "Trample", "Haste", "Menace", "Reach"]);
  assert.equal(zoom.length, 5);
  for (const entry of model.visible) {
    assert.equal(entry.text, zoom.find((z) => z.name === entry.name).text, entry.name);
  }
});

test("badgeModel: short labels only shorten, never rename", () => {
  const model = KW.badgeModel(["Indestructible", "Flying"]);
  assert.equal(model.visible[0].name, "Indestructible");
  assert.equal(model.visible[0].short, "Indest.");
  assert.equal(model.visible[1].short, "Flying");
});

test("zoomModel: ability words and unknown keywords stay visibly unexplained", () => {
  const entries = KW.zoomModel(["Flying", "Landfall", "Banding"]);
  assert.deepEqual(entries.map((e) => e.kind), ["reminder", "ability-word", "unknown"]);
  assert.equal(entries[0].text, KW.explain("Flying").text);
  assert.equal(entries[1].text, null);
  assert.equal(entries[2].text, null);
});
