import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(
  new URL("../../src/commander_lab/studio/static/tam_protection.js", import.meta.url), "utf8");

function setup(answer, api = async () => answer, copy = en => en) {
  const source = vm.runInNewContext(code + "\nStudioTamProtection", {URL, URLSearchParams});
  const h = (tag, props, ...children) => ({
    tag, props, children: children.filter(v => v !== null && v !== undefined),
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    addEventListener(name, fn) { this["on" + name] = fn; },
  });
  const contents = node => !node?.tag ? String(node)
    : (node.textContent ?? node.children.map(contents).join(" "));
  let scope = {deck_id: "tam", branch: "main", revision_id: "R", draft_stamp: "", epoch: 0};
  let reads = 0;
  const ui = source.mount({h, copy, scope: () => { reads++; return scope; }, live: () => true,
    api});
  return {ui, body: () => contents(ui.tray), set: v => { scope = v; }, scopeReads: () => reads};
}

const row = (id, positive, assessed, total, cards = []) => ({
  row: id, positive_copies: positive, assessed_copies: assessed, total_copies: total,
  unassessed_copies: total - assessed, complete: assessed === total && total > 0, cards});

test("three rows with separate assessed coverage, unknown never zero", async () => {
  const {ui, body} = setup({status: "available", total_copies: 7, positive_union_copies: 5,
    commander_note_en: "Tam recast note", commander_note_de: "x",
    rows: [row("attacks", 2, 3, 7, [{name: "Crawlspace", quantity: 1,
      status: "assessed_negative", facts: [], negative_en: "Player only", negative_de: "x"}]),
      row("removal", 0, 2, 7), row("recovery", 2, 2, 7)]});
  ui.tray.open = true;
  ui.tray.ontoggle(); await new Promise(r=>setTimeout(r,0));
  const text = body();
  assert.match(text, /Attacks on planeswalkers · 2 documented options · 3\/7 assessed/);
  assert.match(text, /4 unassessed/);
  assert.match(text, /No documented answer; coverage incomplete/);
  assert.match(text, /Player only/);
  assert.match(text, /mechanical examples, not measured/);
});

test("scope change invalidates the loaded answer", async () => {
  const {ui, body, set} = setup({status: "empty_draft", total_copies: 0,
    positive_union_copies: 0, rows: [], commander_note_en: "", commander_note_de: ""});
  ui.tray.open = true;
  ui.tray.ontoggle(); await new Promise(r=>setTimeout(r,0));
  assert.match(body(), /no noncommander cards/);
  set({deck_id: "tam", branch: "other", revision_id: "R", draft_stamp: "", epoch: 1});
  ui.recheck();
  assert.equal(ui.tray.open, false);
  assert.doesNotMatch(body(), /no noncommander cards/);
});

test("only expansion reads protection and a delayed response cannot refill a closed scope", async () => {
  const pending = [];
  const {ui, body, set} = setup(null, url => new Promise(resolve => pending.push({url, resolve})));
  ui.recheck();
  assert.equal(pending.length, 0);
  ui.tray.open = true; ui.tray.ontoggle();
  assert.equal(pending.length, 1);
  assert.match(pending[0].url, /branch=main/);
  ui.tray.open = false; ui.tray.ontoggle();
  pending[0].resolve({status: "empty_draft"});
  await new Promise(setImmediate);
  assert.doesNotMatch(body(), /no noncommander cards|Loading documented/);

  ui.tray.open = true; ui.tray.ontoggle();
  assert.equal(pending.length, 2);
  set({deck_id: "tam", branch: "other", revision_id: "R", draft_stamp: "", epoch: 1});
  ui.recheck();
  set({deck_id: "tam", branch: "main", revision_id: "R", draft_stamp: "", epoch: 2});
  ui.tray.open = true; ui.tray.ontoggle();
  assert.equal(pending.length, 3);
  pending[1].resolve({status: "empty_draft"});
  await new Promise(setImmediate);
  assert.match(body(), /Loading documented protection/);
  pending[2].resolve({status: "available", rows: [row("recovery", 1, 1, 1)],
    commander_note_en: "Current list", commander_note_de: "x"});
  await new Promise(setImmediate);
  assert.match(body(), /Current list/);
  assert.doesNotMatch(body(), /no noncommander cards/);
});

test("dispatch takes one scope snapshot and revalidates it on return", async () => {
  const requests = [];
  const {ui, body, set, scopeReads} = setup(null, async url => {
    requests.push({url, reads: scopeReads()});
    return {status: "empty_draft"};
  });
  ui.tray.open = true;
  const before = scopeReads();
  ui.tray.ontoggle();
  assert.equal(requests.length, 1);
  assert.equal(requests[0].reads - before, 1);
  assert.match(requests[0].url, /branch=main/);
  assert.doesNotMatch(requests[0].url, /epoch=/);
  // Change only the local epoch before the response, without calling recheck().
  set({deck_id: "tam", branch: "main", revision_id: "R", draft_stamp: "", epoch: 1});
  await new Promise(setImmediate);
  assert.doesNotMatch(body(), /no noncommander cards|unknown for the current variant/);
});

test("a delayed rejection cannot refill a newer scope", async () => {
  const pending = [];
  const {ui, body, set} = setup(null,
    url => new Promise((resolve, reject) => pending.push({url, resolve, reject})));
  ui.tray.open = true; ui.tray.ontoggle();
  assert.equal(pending.length, 1);
  set({deck_id: "tam", branch: "other", revision_id: "R", draft_stamp: "", epoch: 1});
  ui.recheck();
  ui.tray.open = true; ui.tray.ontoggle();
  assert.equal(pending.length, 2);
  assert.match(pending[1].url, /branch=other/);
  pending[0].reject(new Error("stale failure"));
  await new Promise(setImmediate);
  assert.match(body(), /Loading documented protection/);
  assert.doesNotMatch(body(), /unknown for the current variant/);
  pending[1].resolve({status: "empty_draft"});
  await new Promise(setImmediate);
  assert.match(body(), /no noncommander cards/);
});

test("row-scoped evidence omits unassessed names but preserves explicit negatives", async () => {
  const unknown = {name: "Counterspell", quantity: 1, status: "unknown", facts: [],
    negative_en: "", negative_de: ""};
  const negative = {...unknown, name: "Crawlspace", status: "assessed_negative",
    negative_en: "Player only", negative_de: "Nur Spieler"};
  for (const de of [false, true]) {
    const {ui, body} = setup({status: "available", total_copies: 2,
      rows: [row("attacks", 0, 1, 2, [unknown, negative])]},
      undefined, (en, german) => de ? german : en);
    ui.tray.open = true; ui.tray.ontoggle(); await new Promise(r=>setTimeout(r,0));
    const text = body();
    assert.doesNotMatch(text, /Counterspell/);
    assert.match(text, /Crawlspace/);
    assert.match(text, de ? /Keine Antwort für diese Rolle/ : /Not an answer for this role/);
    assert.match(text, de ? /Nur Spieler/ : /Player only/);
    assert.match(text, de ? /Rolle hier ist unbekannt/ : /role here is unknown/);
    assert.match(text, de ? /1 nicht geprüft/ : /1 unassessed/);
  }
});

test("unknown protection category is never mislabeled as attacks", async () => {
  const {ui, body} = setup({status: "available", rows: [row("future", 0, 0, 1)]});
  ui.tray.open = true; ui.tray.ontoggle(); await new Promise(r=>setTimeout(r,0));
  assert.doesNotMatch(body(), /Attacks on planeswalkers/);
  assert.match(body(), /coverage is unknown/);
});

test("option counts use singular only for one documented copy in both locales", async () => {
  const answer = {status: "available", total_copies: 4, positive_union_copies: 3,
    commander_note_en: "", commander_note_de: "",
    rows: [row("attacks", 0, 3, 4), row("removal", 2, 2, 4), row("recovery", 1, 1, 4)]};
  for (const [copy, expected] of [
    [en => en, ["0 documented options", "2 documented options", "1 documented option"]],
    [(_, de) => de, ["0 belegte Möglichkeiten", "2 belegte Möglichkeiten", "1 belegte Möglichkeit"]],
  ]) {
    const {ui, body} = setup(answer, undefined, copy);
    ui.tray.open = true;
    ui.tray.ontoggle();
    await new Promise(setImmediate);
    for (const label of expected) assert.ok(body().includes(label + " · "), label);
  }
});
