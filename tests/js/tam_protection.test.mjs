import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(
  new URL("../../src/commander_lab/studio/static/tam_protection.js", import.meta.url), "utf8");

function setup(answer) {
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
  const ui = source.mount({h, copy: en => en, scope: () => scope, live: () => true,
    api: async () => answer});
  return {ui, body: () => contents(ui.tray), set: v => { scope = v; }};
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
