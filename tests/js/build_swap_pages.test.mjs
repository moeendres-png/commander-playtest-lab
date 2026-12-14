import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const app = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const start = app.indexOf("async function renderSwapBox(");
const end = app.indexOf("// ---------- card window", start);
assert.ok(start >= 0 && end > start);

test("manual same-role pages preserve server order without a new query or deck change", async () => {
  for (const de of [true, false]) for (const n of [0, 10, 11, 88]) {
    const h = (tag, props, ...children) => ({
      tag, props, children: children.flat().filter(Boolean),
      replaceChildren(...items) { this.children = items; },
    });
    const all = (root, tag) => !root?.tag ? [] :
      [...(root.tag === tag ? [root] : []), ...root.children.flatMap(item => all(item, tag))];
    const into = h("div", {});
    let calls = 0;
    const candidates = Array.from({ length: n }, (_, i) => ({
      card_id: String(i), name: "Card " + i, shared_roles: ["ramp"], shared_role_count: 1, target_role_count: 1,
    }));
    const render = runInNewContext(app.slice(start, end) + "\nrenderSwapBox", {
      h, qty: () => 1, maxCopies: () => 1, COMMANDER: "Chulane",
      state: { list: new Map(), byId: new Map(candidates.map(card => [card.card_id, card])) },
      api: async () => { calls++; return { roles: ["ramp"], candidates, of: 12 }; },
      buildCopy: (en, german) => de ? german : en, roleName: String, buildNum: String, buildServerText: String,
      StudioUI: { num: String, englishError: String }, cohortName: String, deckSeriesCardEvidence: () => null, buildSeriesH: {},
    });
    await render(into, { card_id: "target" });
    const pages = all(into, "select");
    assert.equal(pages.length, Number(n > 10));
    const names = () => all(into, "tbody").flatMap(body => body.children.map(row => row.children[0].children[0]));
    assert.deepEqual(names(), candidates.slice(0, 10).map(card => card.name));
    if (pages.length) {
      const picker = pages[0];
      assert.equal(picker.children.length, Math.ceil(n / 10));
      assert.ok(picker.props["aria-label"].includes(de ? "Kandidaten" : "Candidates"));
      const seen = [];
      for (const option of picker.children) {
        picker.props.onchange({ target: { value: option.props.value } });
        seen.push(...names());
      }
      assert.deepEqual(seen, candidates.map(card => card.name));
      picker.props.onchange({ target: { value: "0" } });
      assert.deepEqual(names(), seen.slice(0, 10));
    }
    assert.equal(calls, 1);
  }
});
