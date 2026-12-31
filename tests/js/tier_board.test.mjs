import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";

const T = createRequire(import.meta.url)("../../src/commander_lab/studio/static/bewertungen.js");
const card = (name, extra) => ({ name, type_line: "Creature — Elf", reason: "", role: "ramp", land: false, owned: false, free: 0,
  pool_status: "budget_unknown", tier: "A", h: 80, status: "rated", ...extra });

test("groups by tier, best first, then by name", () => {
  const rows = T.group([card("B", { h: 75 }), card("A", { h: 75 }), card("C", { h: 85 }), card("D", { tier: null, h: null, status: "open" })]);
  assert.deepEqual(rows.A.map((c) => c.name), ["C", "A", "B"]);
  assert.equal(T.TIERS.flatMap((t) => rows[t]).length, 3);
});

test("filters by ownership, type, role and text without inventing values", () => {
  const cards = [card("Mine", { owned: true, free: 0 }), card("Forest", { land: true, type_line: "Basic Land" }),
    card("Cheap", { role: "konter", reason: "Konter" })];
  const names = (options) => T.filter(cards, options).map((c) => c.name);
  assert.deepEqual(names({ owner: "mine" }), ["Mine"]);
  assert.deepEqual(names({ owner: "free" }), []);
  assert.deepEqual(names({ kind: "Land" }), ["Forest"]);
  assert.deepEqual(names({ kind: "Creature" }), ["Mine", "Cheap"]);
  assert.deepEqual(names({ role: "konter", query: "KONT" }), ["Cheap"]);
  assert.deepEqual(T.unrated([card("X", { status: "sorted_out" })], "sorted_out").length, 1);
});

test("a studio without own rated cards starts with all cards, not with an empty board", () => {
  assert.equal(T.firstOwner({ collection_available: true, counts: { owned_rated: 0 } }), "");
  assert.equal(T.firstOwner({ collection_available: true, counts: { owned_rated: 3 } }), "mine");
});

test("without card data the type filter is off instead of guessing", () => {
  assert.equal(T.hasTypes([card("A", { type_line: "", land: null })]), false);
  assert.equal(T.hasTypes([card("A", { type_line: "", land: null }), card("Forest", { type_line: "Basic Land", land: true })]), true);
});

test("StudioUI.displayDeckNote localizes Repo-Startdeck notes in EN mode only", async () => {
  const fs = await import("node:fs");
  const vm = await import("node:vm");
  const source = fs.readFileSync(new URL("../../src/commander_lab/studio/static/ui.js", import.meta.url), "utf8");
  const run = (lang) => {
    const context = {
      document: { documentElement: { lang, dataset: {} }, getElementById: () => null, addEventListener: () => {} },
      window: { matchMedia: () => ({ matches: false }) },
      location: { pathname: "/index.html" },
      localStorage: { getItem: () => null, setItem: () => {} },
      console,
      setTimeout,
      clearTimeout,
    };
    vm.createContext(context);
    return vm.runInContext(`${source}; StudioUI.displayDeckNote`, context);
  };
  const en = run("en");
  assert.equal(en("Repo-Startdeck aus chulane_current.txt"), "Starter deck from chulane_current.txt");
  assert.equal(en("My custom note"), "My custom note");
  assert.equal(en(""), "");
  const de = run("de");
  assert.equal(de("Repo-Startdeck aus chulane_current.txt"), "Repo-Startdeck aus chulane_current.txt");
});

