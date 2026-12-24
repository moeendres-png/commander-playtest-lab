import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const src = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const part = (start, end) => {
  const offset = src.indexOf(start), limit = src.indexOf(end, offset);
  assert.ok(offset > 0 && limit > offset);
  return src.slice(offset, limit);
};

function fixture() {
  const saved = {a: "stored A", b: "stored B"};
  const state = {tab: "primer", deckId: "a", renderToken: 0, primerDrafts: new Map()};
  const h = (tag, props, ...children) => {
    const node = {tag, props: props || {}, children: children.flat().filter(Boolean),
      append(...added) { node.children.push(...added); },
      // like the DOM: a null argument shows up as text
      replaceChildren(...added) { node.children = added.map(child => child ?? "null"); }};
    if (tag === "textarea") node.value = node.children.join("");
    return node;
  };
  const find = (node, tag) => typeof node !== "object" ? null
    : node.tag === tag ? node : node.children.map(child => find(child, tag)).find(Boolean);
  const text = node => typeof node === "string" ? node : node.children.map(text).join(" ");
  let held = null;
  const api = async (url, method, body) => {
    const deck = url.split("/")[3];
    if (method === "PUT") {
      if (held) await held;
      saved[deck] = body.content;
    }
    return {content: saved[deck], updated_at: "2026-12-24"};
  };
  const listeners = new Map();
  const leave = () => {
    const event = {asked: false, preventDefault() { event.asked = true; }};
    listeners.get("beforeunload")?.(event);
    return event.asked;
  };
  const scope = runInNewContext([
    part("function warnUnsavedPrimer(event)", "function warnUnsavedDraft"),
    part("function renderPrimer(body)", "function renderModules(body)"),
    part("function hasUncommittedWorkspaceEdit", "if (typeof StudioLocale"),
    "({renderPrimer, hasUncommittedWorkspaceEdit})",
  ].join("\n"), {
    window: {addEventListener: (name, run) => listeners.set(name, run)},
    state, h, api, Map, COMMANDER: "Commander", kids: (...nodes) => nodes.filter(Boolean), StudioCommander: {shortName: name => name},
    StudioUI: {englishError: String, loading: () => h("p", {})},
    buildCopy: en => en, buildNum: String, toast() {}, fail: error => { throw error; },
    renderMarkdownSafe: value => [value],
  });
  const open = async (deck) => {
    state.deckId = deck;
    state.renderToken += 1;
    const body = h("div", {});
    scope.renderPrimer(body);
    await new Promise(resolve => setImmediate(resolve));
    const area = find(body, "textarea");
    const type = value => { area.value = value; area.props.oninput(); };
    return {area, type, body, save: () => find(body, "button").props.onclick(), text: () => text(body)};
  };
  const hold = () => { let release; held = new Promise(resolve => { release = resolve; }); return release; };
  return {state, saved, open, hold, leave, pending: () => scope.hasUncommittedWorkspaceEdit(state, null, null, false, false)};
}

test("unsaved primer text survives a re-render and a deck change, per deck", async () => {
  const ui = fixture();
  (await ui.open("a")).type("draft A");
  const other = await ui.open("b");
  assert.equal(other.area.value, "stored B");
  assert.equal(ui.pending(), true);
  const back = await ui.open("a");
  assert.equal(back.area.value, "draft A");
  assert.match(back.text(), /draft A/);
  assert.match(back.text(), /Unsaved text/);
});

test("saving or restoring the stored text ends the draft", async () => {
  const ui = fixture();
  const page = await ui.open("a");
  page.type("draft A");
  await page.save();
  assert.equal(ui.saved.a, "draft A");
  assert.equal(ui.state.primerDrafts.size, 0);
  assert.equal(ui.pending(), false);
  assert.doesNotMatch((await ui.open("a")).text(), /Unsaved text|null/);
  const again = await ui.open("a");
  again.type("changed");
  again.type("draft A");
  assert.equal(ui.state.primerDrafts.size, 0);
});

test("text typed while a save is running stays a draft of its own deck", async () => {
  const ui = fixture();
  const page = await ui.open("a");
  page.type("first");
  const release = ui.hold();
  const saving = page.save();
  page.type("first and more");
  await ui.open("b");
  release();
  await saving;
  assert.equal(ui.saved.a, "first");
  assert.equal(ui.state.primerText, "stored B");
  assert.equal((await ui.open("a")).area.value, "first and more");
});

test("the browser asks before unsaved primer text is lost, and only then", async () => {
  const ui = fixture();
  const page = await ui.open("a");
  assert.equal(ui.leave(), false);
  page.type("draft A");
  assert.equal(ui.leave(), true);
  await page.save();
  assert.equal(ui.leave(), false);
});
