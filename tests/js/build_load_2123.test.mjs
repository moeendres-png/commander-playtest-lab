import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const src = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const fixture = src.slice(src.indexOf("function startupFailure("), src.indexOf("async function start()"));

function display(error, de = false, state = {}) {
  let reloads = 0;
  const h = (tag, props, ...children) => ({tag, props, children});
  const ui = runInNewContext(fixture + "\nstartupFailure(error)", {
    h, state, error, buildCopy: (en, german) => de ? german : en, buildError: err => err.detail,
    COMMANDER: "Chulane", $: () => null, toast() {}, branchLoading: 0, committing: false,
    hasUncommittedWorkspaceEdit: s => s.dirty,
    location: {reload: () => reloads++},
  });
  const button = ui.children.find(item => item?.props?.id === "build-retry");
  return {text:JSON.stringify(ui), retry:button?.props.onclick, reloads:() => reloads};
}

test("a server failure is not a missing collection; user can explicitly retry only before editing", () => {
  const state = {};
  const ui = display({status:503,detail:"internal trace"}, true, state);
  assert.match(ui.text, /HTTP 503/);
  assert.match(ui.text, /Erneut versuchen/);
  assert.doesNotMatch(ui.text, /Sammlung|Commander|trace/);
  assert.equal(ui.reloads(), 0);
  ui.retry();
  assert.equal(ui.reloads(), 1);
  state.dirty = true;
  ui.retry();
  assert.equal(ui.reloads(), 1);
  assert.equal(display({status:503}, false, {baseRevision:"exists"}).retry, undefined);
  assert.equal(display({unsafeList:true, detail:"bad draft"}).retry, undefined);
});

test("only a confirmed absent commander gets collection guidance", () => {
  const ui = display({status:404,detail:"commander not in the collection: Chulane"});
  assert.match(ui.text, /Selected commander: Chulane/);
  assert.doesNotMatch(display({status:404,detail:"unknown revision"}).text, /collection/);
  assert.doesNotMatch(display({detail:"Failed to fetch"}, true).text, /Sammlung/);
});

test("late pool updates cannot dismiss a startup error before a deck has loaded", () => {
  let renders = 0;
  const state = {};
  const code = src.slice(src.indexOf("function renderPool()"), src.indexOf("function renderPoolContent()"));
  const render = runInNewContext(code + "\nrenderPool", {
    state, $: id => id === "build-load-error" ? {} : null,
    StudioUI: {}, renderPoolContent: () => { renders++; },
  });
  render();
  assert.equal(renders, 0);
  state.baseRevision = "valid";
  render();
  assert.equal(renders, 1);
});
