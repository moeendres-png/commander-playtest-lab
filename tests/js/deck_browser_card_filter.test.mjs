import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = name => readFileSync(new URL(`../../src/commander_lab/studio/static/${name}`, import.meta.url), "utf8");
const src = read("decks.js");

function load(search = "") {
  const fields = {}, requests = [];
  const element = id => fields[id] ??= {
    value: "", checked: false, replaceChildren() {}, addEventListener(type, cb) { this[`on${type}`] = cb; },
  };
  const context = {
    StudioUI: {h: () => ({}), api: async url => { requests.push(url); return null; },
      kids: (...nodes) => nodes, loading: () => ({}), dataState() {}, num: String},
    StudioCommander: {fill: async () => {}, current: ""},
    URLSearchParams, location: {search}, sessionStorage: {},
    document: {getElementById: element, addEventListener() {}},
  };
  runInNewContext(src.replace(/^start\(\);$/m, ""), context);
  return {context, element, requests};
}
const names = (url, key) => new URLSearchParams(url.split("?")[1]).getAll(key);

test("card names with a comma stay whole; semicolons and lines separate names", async () => {
  const {context, element, requests} = load();
  element("db-must-in").value = "Teferi, Time Raveler; Sol Ring";
  element("db-must-out").value = "Koma, Cosmos Serpent\nArcane Signet;";
  await context.loadBrowser();
  assert.deepEqual(names(requests[0], "must_contain"), ["Teferi, Time Raveler", "Sol Ring"]);
  assert.deepEqual(names(requests[0], "must_not_contain"), ["Koma, Cosmos Serpent", "Arcane Signet"]);
});

test("repeated ?must= links and one name with a comma arrive unchanged", async () => {
  const query = new URLSearchParams([["must", "Teferi, Time Raveler"], ["must", "Sol Ring"]]);
  const {context, element, requests} = load(`?${query}`);
  await context.start();
  assert.equal(element("db-must-in").value, "Teferi, Time Raveler; Sol Ring");
  assert.deepEqual(names(requests[0], "must_contain"), ["Teferi, Time Raveler", "Sol Ring"]);
});

test("the filter fields ask for semicolons in both languages", () => {
  const html = read("decks.html");
  assert.doesNotMatch(html, /comma-separated|Komma-getrennt/);
  assert.equal(html.match(/semicolon-separated/g).length, 2);
  assert.equal(html.match(/Semikolon-getrennt/g).length, 2);
});
