import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const code = readFileSync(new URL("../../src/commander_lab/studio/static/tam_shortlist.js", import.meta.url), "utf8");
const {panel} = vm.runInNewContext(code + "\nStudioTamShortlist", {URLSearchParams});
const card = {oracle_id: "00000000-0000-0000-0000-000000000001", name: "Sample"};
const scope = () => ({deck_id: "tam", branch: "main", revision_id: "r", draft_stamp: "", epoch: 1});
function h(tag, props, ...children) {
  return {
    ...props, tag, isConnected: true, childNodes: children,
    setAttribute(k, v) { this[k] = v; },
    append(...items) { this.childNodes.push(...items); },
    replaceChildren(...items) { this.childNodes = items; },
    focus() {},
  };
}
for (const lang of ["en", "de"]) {
  test("Draft requirement is visible before a marker; buying never adds a card · " + lang, async () => {
    let drafts = 0;
    const calls = [];
    const api = async (path, method, params) => {
      calls.push(method || "GET");
      if (method === "PUT") return {marker: params.marker, enabled: params.enabled, generation: 1};
      return {card, states: ["interesting", "test", "consider_buying"].map(marker =>
        ({marker, enabled: false, generation: 0}))};
    };
    const finder = panel({h, api, copy: (en, de) => lang === "en" ? en : de,
      scope, live: () => true, addToDraft: () => { drafts++; }});
    await finder.openCard(card, null);
    const [, hint, controls] = finder.section.childNodes.at(-1).childNodes;
    assert.ok(hint.childNodes[0].includes(lang === "en" ? "available copy" : "freies Exemplar"));
    const [, , buy, add] = controls.childNodes;
    assert.ok(hint.id);
    assert.equal(add["aria-describedby"], hint.id);
    assert.equal(add.hidden, true);
    await buy.onclick();
    assert.equal(add.hidden, false);
    assert.equal(drafts, 0);
    assert.deepEqual(calls, ["GET", "PUT"]);
  });
}
