import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_draft_roles.js", import.meta.url), "utf8");
const {mount} = vm.runInNewContext(code + "\nStudioTamDraftRoles", {URLSearchParams});
const base = {deck_id: "Tam scope", branch: "main", revision_id: "a1", draft_stamp: "", epoch: 0};
const ids = ["land", "planeswalker", "tam_color_source", "color_fixing", "walker_restricted_mana",
  "ramp", "card_draw", "card_selection", "value_engine", "attack_protection", "removal_response",
  "recovery", "spot_interaction", "stack_interaction", "board_control", "loyalty_support",
  "finite_finisher"];

function h(tag, props, ...children) {
  return {tag, props, children, isConnected: true, textContent: "",
    replaceChildren(...children) { this.children = children; },
    append(...children) { this.children.push(...children); }};
}
const strings = node => typeof node === "string" ? node
  : node.textContent + " " + node.children.map(strings).join(" ");
const walk = node => typeof node === "string" ? [] : [node, ...node.children.flatMap(walk)];

function payload(scope, total = 3) {
  const {epoch, ...echo} = scope;
  return {scope: echo, basis: scope.draft_stamp ? "working_draft" : "saved_revision", main_copies: total,
    role_overlap_copies: 0, roles: ids.map(role => ({role, direct: role === "land" ? total : 0,
      conditional: 0, assessed_absent: 0, unassessed: role === "land" ? 0 : total})),
    walker_subtypes: {fixed: [], face_dependent: total ? ["Jace"] : []}};
}

function setup(german = false) {
  let scope = {...base}, active = false;
  const calls = [];
  const widget = mount({h, copy: (en, de) => german ? de : en, scope: () => scope, live: () => active,
    api: (...args) => new Promise((resolve, reject) => calls.push({args, resolve, reject}))});
  return {widget, calls, set: value => { scope = value; }, active: value => { active = value; }};
}

test("only entering Deck prüfen fetches a scope; not checked is distinct from a measured zero", async () => {
  const {widget, calls, active} = setup(true);
  await widget.recheck();
  assert.equal(calls.length, 0);
  active(true);
  const loaded = widget.recheck();
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0].args, [
    "/api/tam/draft-roles?deck_id=Tam+scope&branch=main&revision_id=a1&draft_stamp="
  ]);
  calls[0].resolve(payload(base));
  await loaded;
  assert.match(strings(widget.panel), /Gespeicherte Fassung · 3 Kartenkopien/);
  assert.match(strings(widget.panel), /Abhängig von der Kartenseite: Jace/);
  assert.match(strings(widget.panel), /Nicht geprüft/);
  const noDraw = walk(widget.panel).find(el => el.tag === "tr" && strings(el).includes("Kartenziehen"));
  assert.deepEqual(noDraw.children.slice(1).map(el => el.children[0]), ["–", "–", "0", "3"]);
  await widget.recheck();
  assert.equal(calls.length, 1);
});

test("old success and error cannot reappear across A -> B -> A and view exit", async () => {
  const {widget, active, set, calls} = setup();
  active(true);
  const first = widget.recheck();
  const b = {...base, branch: "B", draft_stamp: "stamp", epoch: 1};
  set(b);
  const second = widget.recheck();
  const returned = {...base, epoch: 2};
  set(returned);
  const third = widget.recheck();
  calls[0].resolve(payload(base, 99));
  calls[1].reject({status: 409});
  await Promise.all([first, second]);
  assert.match(strings(widget.panel), /Checking this deck/);
  assert.doesNotMatch(strings(widget.panel), /variant changed|99 card/);
  active(false);
  await widget.recheck();
  calls[2].resolve(payload(returned, 0));
  await third;
  assert.doesNotMatch(strings(widget.panel), /Only Tam|Checking this deck/);
});

test("scope mismatches fail closed, retry is explicit, and a valid empty draft is not an error", async () => {
  const {widget, calls, active, set} = setup();
  active(true);
  const draft = {...base, draft_stamp: "stamp", epoch: 1};
  set(draft);
  const loaded = widget.recheck();
  calls[0].resolve(payload(base));
  await loaded;
  assert.match(strings(widget.panel), /unavailable/);
  const retry = walk(widget.panel).find(node => node.tag === "button");
  retry.props.onclick();
  calls[1].resolve(payload(draft, 0));
  await new Promise(setImmediate);
  assert.match(strings(widget.panel), /Current draft · 0 card copies/);
  assert.match(strings(widget.panel), /Only Tam is in this list/);
});


test("the collapsed, cited nine-row guide stays separate from every draft count", async () => {
  const {widget, calls, active, set} = setup(true);
  const reference = walk(widget.panel).find(el => el.props?.class === "tam-guide-reference");
  assert.equal(reference.tag, "details");
  assert.equal(reference.props.open, undefined);
  assert.equal(reference.props["data-reference-version"], "shielded-lotus-tam-shape-v1");
  const values = walk(reference);
  const terms = values.filter(el => el.tag === "dt").map(el => el.children[0]);
  const ranges = values.filter(el => el.tag === "dd").map(el => el.children[0]);
  assert.deepEqual(terms, ["Länder", "Ramp und Farbfixing", "Planeswalker",
    "Kartenziehen und Kartenvorteil", "Removal und Interaktion", "Boardwipes", "Schutz",
    "Wuchern und Marken-Synergien", "Siegwege und besondere Engines"]);
  assert.deepEqual(ranges, ["36–38", "12–14", "18–25", "8–10", "8–10", "3–5", "5–8", "6–10", "3–5"]);
  const source = values.find(el => el.tag === "a");
  assert.equal(source.props.href, "https://shielded-lotus.com/blogs/news/tam-the-possibility-commander-guide-deep-dive");
  assert.equal(source.props.rel, "noopener noreferrer");
  assert.equal(values.find(el => el.tag === "time").props.datetime, "2026-12-12");
  assert.match(strings(reference), /keine Ist-Zahlen.*keine Empfehlung für 6–8 Sitze/);
  assert.match(strings(reference), /nicht addieren/);

  active(true);
  const loaded = widget.recheck();
  calls[0].resolve(payload(base));
  await loaded;
  reference.open = true;
  const liveCounts = widget.panel.children[1];
  const land = walk(liveCounts).find(el => el.tag === "tr" && el.children[0].children[0] === "Länder");
  assert.deepEqual(land.children.slice(1).map(el => el.children[0]), ["3", "0", "0", "0"]);
  assert.doesNotMatch(strings(liveCounts), /36–38/);
  assert.equal(calls.length, 1);

  active(false);
  await widget.recheck();
  assert.equal(reference.open, false);
  active(true);
  const savedEmpty = {...base, epoch: 1};
  set(savedEmpty);
  const emptyLoad = widget.recheck();
  calls[1].resolve(payload(savedEmpty, 0));
  await emptyLoad;
  assert.match(strings(liveCounts), /nur Tam/);
  assert.match(strings(reference), /36–38/);
});
