import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = (name) => readFileSync(new URL(`../../src/commander_lab/studio/static/${name}`, import.meta.url), "utf8");
const app = read("app.js");
// One top-level function of a page script, cut at its closing brace in column 0.
function cut(source, name) {
  const at = source.search(new RegExp(`^(async )?function ${name}\\(`, "m"));
  assert.ok(at >= 0, `${name} not found`);
  return source.slice(at, source.indexOf("\n}\n", at) + 3);
}
const later = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return { promise, resolve, reject }; };
const tick = () => new Promise((resolve) => setImmediate(resolve));

test("an engine check belongs to the variant it was run for (R5-build-ui-03)", async () => {
  const answers = [];
  const state = { decks: [{ deck_id: "d", branches: [{ branch: "main", revision_id: "r1" }, { branch: "b", revision_id: "r2" }] }],
    deckId: "d", branch: "main", changeSeq: 0, savedSeq: 0, byId: new Map(), list: new Map() };
  const noop = () => {};
  const context = { state, loadSeq: 1, api: (path) => {
    if (path === "/api/engine-check") { const answer = later(); answers.push(answer); return answer.promise; }
    if (path.endsWith("/draft")) return Promise.resolve({ draft: null });
    return Promise.resolve(path.includes("play-notes") ? [] : { revision_id: "r2", cards: [] });
  }, entries: () => [], renderDeck: noop, fail: noop, ensureUnownedLoadedFor: async () => {}, loadPool: async () => {},
    withCollectionIds: (cards) => cards, requireEditableList: noop, useCards: noop, bindTamAbilityDeck: noop,
    rememberVariant: noop, renderDeckSelects: noop, renderSaveState: noop, renderAll: noop };
  const page = runInNewContext(`${cut(app, "runEngineCheck")}${cut(app, "loadBranchNow")}({ runEngineCheck, loadBranchNow })`, context);

  const first = page.runEngineCheck();
  answers[0].resolve({ status: "PASS" });
  await first;
  assert.equal(state.engineCheck.result.status, "PASS");
  await page.loadBranchNow(1, "d", "b", 0);
  assert.equal(state.engineCheck, null, "the passed result of main must not show for variant b");

  const second = page.runEngineCheck(); // on b, answers only after the switch back
  await page.loadBranchNow(1, "d", "main", 0);
  answers[1].resolve({ status: "PASS" });
  await second;
  assert.equal(state.engineCheck, null, "a late answer for another variant is dropped");
});

test("a tier list that cannot load says so and offers a retry (R5-build-ui-01)", () => {
  const tier = read("tierliste.js");
  const body = { replaceChildren(...children) { this.children = children; } };
  const toasts = [];
  let reloads = 0;
  const context = { state: {}, $: () => body, h: (tag, props, ...children) => ({ tag, props, children }),
    tierCopy: (en) => en, tierError: (error) => error.detail, fail: (error) => toasts.push(error), closeModal() {},
    COMMANDER: "Chulane", location: { reload: () => reloads++ } };
  const failed = runInNewContext(`${cut(tier, "tierInitFailed")}tierInitFailed`, context);
  failed({ status: 404, detail: "commander not in the collection: Chulane" });
  assert.equal(body.children.length, 1, "the busy card must be replaced");
  const card = body.children[0];
  assert.match(JSON.stringify(card), /collection import/);
  card.children.find((item) => item?.tag === "button").props.onclick();
  assert.equal(reloads, 1);
  assert.equal(toasts.length, 1);
  body.children = null;
  context.state.data = { cards: [] };
  failed({ status: 500, detail: "boom" });
  assert.equal(body.children, null, "a loaded table stays on screen");
  assert.match(tier, /init\(\)\.catch\(tierInitFailed\)\.finally\(endTierInitBusy\)/);
});
