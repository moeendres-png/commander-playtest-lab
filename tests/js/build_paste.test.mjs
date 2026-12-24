import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const source = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
function part(from, to) {
  const start = source.indexOf(from), end = source.indexOf(to, start);
  assert.ok(start >= 0 && end > start);
  return source.slice(start, end);
}
const code = [
  part("const deckTotal =", "function maxCopies("),
  part("function useCards(", "let discardingStaleDraft"),
  part("function openInputModal(", "function editDeckLabels("),
  part("function importIssueReason(", "// The universe source"),
  "openImportDecklistModal();",
].join("\n");

function open(german = false) {
  const h = (tag, props, ...children) => ({
    tag, props, children, isConnected: true, focus() {},
    addEventListener(event, callback) { this[event] = callback; },
    replaceChildren(...contents) { this.children = contents; },
  });
  const modal = {}, box = h("div", {}), notices = [];
  const state = { deckId: "d", branch: "main", baseRevision: "r", changeSeq: 0,
    commanderIds: ["cmd"], list: new Map([["old", 99]]), byId: new Map([["f", {name: "Forest"}]]) };
  const parsed = {
    detected_format: "csv", in_collection: [{card_id: "f", name: "Forest", quantity: 7, available: 2}],
    not_in_collection: [{name: "Unknown", quantity: 21}],
    outside_color_identity: [{name: "Red", quantity: 2, reason: "nicht in Farbidentität"}],
    ambiguous: [{line: 6, quantity: 2, name: "Zwang", candidates: [{name: "A"}, {name: "B"}]}],
    unrecognized_lines: [{line: 7, raw: "x,Island", reason: "ungültige Anzahl"}],
    ignored_annotations: [{line: 2, annotation: "Betragsangabe (ignoriert)"}],
    summary: {in_collection_cards: 7, not_in_collection_cards: 21, outside_color_identity_cards: 2,
      unrecognized_lines: 1, sideboard_lines_skipped: 2},
  };
  runInNewContext(code, {
    h, state, Map, COMMANDER: "Commander", kids: (...nodes) => nodes.filter(Boolean),
    loadSeq: 1, loadFailed: false, branchLoading: 0, committing: false, discardingStaleDraft: false,
    buildCopy: (en, de) => german ? de : en, StudioUI: {num: String},
    $: id => id === "modal" ? modal : box, closeModal: () => { modal.hidden = true; },
    changed: () => ++state.changeSeq, toast: message => notices.push(message), fail: e => { throw e; },
    api: async () => parsed,
  });
  const [, , input, preview, actions] = box.children;
  input.value = "Count,Name\n7,Forest";
  const text = node => typeof node === "string" ? node : node?.children.flat().map(text).join("") || "";
  const apply = () => preview.children.find(n => n.props.class === "actions")?.children[0].props.onclick;
  return {state, parsed, input, notices, apply, text: () => text(box), check: actions.children[0].props.onclick};
}

test("German paste previews copies, skipped rows and commander-inclusive size before replacing", async () => {
  const ui = open(true);
  assert.match(ui.text(), /Deckliste einfügen.*Liste prüfen/);
  await ui.check();
  assert.match(ui.text(), /100 \/ 100 → 8 \/ 100/);
  assert.match(ui.text(), /Exemplare: 7.*Übersprungene Zeilen: 6.*Sideboard/);
  assert.match(ui.text(), /Forest: 7 angefordert; 2 .*5 unbestätigt/);
  assert.match(ui.text(), /Zeile 7: x,Island \(ungültige Anzahl\)/);
  assert.doesNotMatch(ui.text(), /Check list|requested|Draft|not in your collection|Discard/);
  assert.equal(ui.state.list.get("old"), 99);
  const replace = ui.apply();
  replace(); replace();
  assert.deepEqual([...ui.state.list], [["f", 7]]);
  assert.equal(ui.state.changeSeq, 1);
  assert.match(ui.notices[0], /Entwurf ersetzt.*8 \/ 100/);
});

test("English translates reasons, not source names, and never applies after switching decks", async () => {
  const ui = open();
  ui.parsed.in_collection[0].available = null;
  await ui.check();
  assert.match(ui.text(), /Skipped rows: 6/);
  assert.match(ui.text(), /available copies unknown/);
  assert.match(ui.text(), /outside color identity.*Zwang.*x,Island \(invalid quantity\)/i);
  assert.doesNotMatch(ui.text(), /nicht in Farbidentität|not in your collection/i);
  ui.state.deckId = "other";
  ui.apply()();
  assert.equal(ui.apply(), undefined);
  assert.equal(ui.state.list.get("old"), 99);
});

test("malformed reports and zero matches offer no replacement, even after a valid check", async () => {
  for (const corrupt of [
    p => { p.summary.in_collection_cards = 1; },
    p => { p.summary.sideboard_lines_skipped = -1; },
    p => { p.not_in_collection = {}; },
    p => { p.summary.not_in_collection_cards = 0; },
    p => { p.in_collection = []; p.summary.in_collection_cards = 0; },
  ]) {
    const ui = open(true);
    await ui.check();
    const prior = ui.apply();
    corrupt(ui.parsed);
    await ui.check();
    assert.equal(ui.apply(), undefined);
    assert.match(ui.text(), /Entwurf bleibt unverändert/);
    prior();
    assert.equal(ui.state.list.get("old"), 99);
  }
});

test("repeated lines cannot replace the draft with a quantity the save endpoint rejects", async () => {
  const ui = open();
  ui.input.value = "60 Forest\n60 Forest";
  ui.parsed.in_collection[0].quantity = ui.parsed.summary.in_collection_cards = 120;
  await ui.check();
  assert.equal(ui.apply(), undefined);
  assert.match(ui.text(), /Forest.*99.*Draft unchanged/);
  assert.equal(ui.state.list.get("old"), 99);
});

test("commander slots count once each and a changed commander invalidates a preview", async () => {
  const ui = open();
  ui.state.commanderIds.push("partner");
  ui.parsed.in_collection[0].quantity = ui.parsed.in_collection[0].available = 98;
  for (const key of ["not_in_collection", "outside_color_identity", "unrecognized_lines", "ambiguous"]) {
    ui.parsed[key] = [];
  }
  ui.parsed.summary = {in_collection_cards: 98, not_in_collection_cards: 0,
    outside_color_identity_cards: 0, unrecognized_lines: 0, sideboard_lines_skipped: 0};
  await ui.check();
  assert.match(ui.text(), /101 \/ 100 → 100 \/ 100.*Skipped rows: 0/);
  assert.doesNotMatch(ui.text(), /Check availability/);
  ui.state.commanderIds[0] = "other";
  ui.apply()();
  assert.equal(ui.state.list.get("old"), 99);
  assert.match(ui.text(), /Draft changed/);
});

test("an unknown card is told apart from a card that is not in the collection", async () => {
  const ui = open(true);
  ui.parsed.not_in_collection = [
    {name: "Sol Rnig", quantity: 20, status: "Karte unbekannt"},
    {name: "Rhystic Study", quantity: 1, status: "nicht in deiner Sammlung"},
  ];
  await ui.check();
  assert.match(ui.text(), /20× Sol Rnig · Karte unbekannt/);
  assert.doesNotMatch(ui.text(), /Rhystic Study · Karte unbekannt/);
});
