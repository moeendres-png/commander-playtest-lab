import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(
  new URL("../../src/commander_lab/studio/static/tam_payability.js", import.meta.url), "utf8");
const {check, parseCost} = vm.runInNewContext(code + "\nStudioTamPayability", {});

const basic = (name, color, extra = {}) => ({id: `${name}-${extra.n || 1}`, name,
  modes: [{kind: "free", colors: [color], restriction: null}], ...extra});
const BASICS = [basic("Plains", "W"), basic("Island", "U"), basic("Swamp", "B"),
  basic("Mountain", "R"), basic("Forest", "G")];
const solRing = {id: "Sol Ring", name: "Sol Ring",
  modes: [{kind: "colorless", colors: [], restriction: null, amount: 2}]};

test("five basics pay the activation; one Command Tower does not", () => {
  const result = check({resources: BASICS, goal: "activation", tamState: "on_board"});
  assert.equal(result.outcome, "payable");
  assert.equal(result.witness.length, 5);
  const tower = {id: "Command Tower", name: "Command Tower",
    modes: [{kind: "conditional", colors: [], restriction: null}]};
  assert.equal(check({resources: [tower], goal: "activation", tamState: "on_board"}).outcome,
    "not_payable");
});

test("cast Tam with Forest, Island, Sol Ring leaves one colourless", () => {
  const result = check({resources: [basic("Forest", "G"), basic("Island", "U"), solRing],
    goal: "cast_tam"});
  assert.equal(result.outcome, "payable");
  assert.deepEqual([...result.remaining], ["Sol Ring C"]);
});

test("tapped Tam and tapped resources cannot pay; unknown stays unknown", () => {
  assert.equal(check({resources: BASICS, goal: "activation",
    tamState: "on_board_unable"}).outcome, "not_payable");
  assert.equal(check({resources: BASICS.map(r => ({...r, tapped: true})),
    goal: "activation", tamState: "on_board"}).outcome, "not_payable");
  const granted = {id: "Cryptolith Rite", name: "Cryptolith Rite",
    modes: [{kind: "granted", colors: [..."WUBRG"], restriction: null}]};
  assert.equal(check({resources: [granted], goal: "activation", tamState: "on_board"}).outcome,
    "unknown");
  assert.equal(check({resources: BASICS, goal: "activation", tamState: "command_zone"}).outcome,
    "unknown");
});

test("Beacon distinct colours, no self-funding; Oath substitution", () => {
  const beacon = {id: "Interplanar Beacon", name: "Interplanar Beacon",
    modes: [{kind: "paid", colors: [..."WUBRG"], restriction: "planeswalker"}]};
  assert.equal(check({resources: [beacon, solRing], goal: "cast_walker",
    walkerCost: "{W}{U}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [beacon], goal: "cast_walker",
    walkerCost: "{W}{U}", tamState: "on_board"}).outcome, "not_payable");
  const oath = {id: "Oath of Nissa", name: "Oath of Nissa",
    modes: [{kind: "substitution", colors: [..."WUBRG"], restriction: "planeswalker"}]};
  const forests = [basic("Forest", "G"), basic("Forest", "G", {n: 2})];
  assert.equal(check({resources: [oath, ...forests], goal: "cast_walker",
    walkerCost: "{1}{W}{U}", tamState: "on_board"}).outcome, "payable");
});

test("joint budget, duplicate ids, unmodelled costs", () => {
  assert.equal(check({resources: BASICS, goal: "walker_and_activation",
    walkerCost: "{1}{U}{U}", tamState: "on_board"}).outcome, "not_payable");
  const more = [...BASICS, basic("Island", "U", {n: 2}), basic("Island", "U", {n: 3})];
  assert.equal(check({resources: more, goal: "walker_and_activation",
    walkerCost: "{1}{U}{U}", tamState: "on_board"}).outcome, "payable");
  assert.equal(check({resources: [basic("Forest", "G"), basic("Forest", "G")],
    goal: "cast_tam"}).outcome, "unknown");
  assert.equal(parseCost("{X}{U}"), null);
  assert.deepEqual({...parseCost("{1}{G}{U}").pips}, {G: 1, U: 1});
});
