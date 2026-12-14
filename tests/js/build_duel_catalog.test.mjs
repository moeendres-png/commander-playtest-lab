import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const src = readFileSync(new URL("../../src/commander_lab/studio/static/cardduel.js", import.meta.url), "utf8");

for (const language of ["en", "de"]) {
  test(`Duel separates unavailable data from an observed zero (${language})`, () => {
    const duel = runInNewContext(src + "\nduelTable", {
      StudioLocale: { language },
      StudioUI: { num: String, pct: n => n * 100 + "%" },
    });
    const h = (tag, attrs, ...children) => ({ tag, children });
    const empty = { roles: [], mana_value: null, decks: null, share: null, fit: null, of: 12 };
    const displayed = (a, b) => duel(h, { a, b }, { groupName: String })
      .children[0].children[1].children.slice(-2).map(row => row.children.slice(1).map(cell => cell.children[0]));
    const unknown = language === "en" ? "unknown" : "unbekannt";
    const zero = { ...empty, decks: 0, share: 0 };
    assert.deepEqual(displayed(empty, zero), [[unknown + " / 12", "0 / 12 (0%)"], [unknown, unknown]]);
    const [usage, fit] = displayed({ ...empty, of: 0 }, { ...empty, decks: 2, share: 2 / 12 });
    assert.equal(usage[0], language === "en" ? "unknown (no source decks)" : "unbekannt (keine Quelldecks)");
    assert.equal(fit[1], unknown); // No other cards against which to compute fit, despite two sightings.
  });
}
