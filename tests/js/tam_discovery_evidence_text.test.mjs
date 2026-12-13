import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const path = new URL("../../src/commander_lab/studio/static/tam_discovery.js", import.meta.url);
const source = readFileSync(path, "utf8");
const start = source.indexOf("  function evidenceText(");
const end = source.indexOf("  function evidenceSources(");
assert.ok(start >= 0 && end > start);

for (const locale of ["en", "de"]) {
  const de = locale === "de";
  const evidenceText = vm.runInNewContext(source.slice(start, end) + "\nevidenceText;", {
    copy: (english, german) => de ? german : english,
  });
  const base = {
    available: true, winning_bracket: null, winning_source: null,
    guide_recommended: false, guide_conflict: false,
  };
  const unattested = { source: "archidekt", bracket: 3, n: null, total: null,
    reason: "unattested", selected: true };
  const zero = { ...unattested, source: "edhrec", reason: "recorded_zero", n: 0, total: 20 };

  test(`unattested evidence is unknown without a fabricated fraction (${locale})`, () => {
    const expected = de
      ? "Archidekt B3: Unbekannt (nicht attestiert; nicht für Sortierung verwendet)"
      : "Archidekt B3: Unknown (unattested; excluded from ordering)";
    assert.equal(evidenceText({ ...base, cohorts: [unattested] }), expected);
    assert.equal(evidenceText({ ...base, cohorts: [{ ...unattested, n: 4, total: 30 }] }), expected);
  });

  test(`recorded zero, qualifying source and guide remain distinct (${locale})`, () => {
    assert.equal(evidenceText({ ...base, cohorts: [zero] }), de
      ? "EDHREC B3: 0/20 Decks (erfasste Null)" : "EDHREC B3: 0/20 decks (recorded zero)");
    assert.equal(evidenceText({ ...base, cohorts: [], guide_recommended: true }), de
      ? "Keine qualifizierenden Bracket-Belege für diese Karte. · Guide: Empfehlung"
      : "No qualifying bracket evidence for this card. · Guide: recommended");
    const eligible = { ...zero, bracket: 4, reason: "eligible", n: 2, snapshot_date: "2026-12-13" };
    assert.equal(evidenceText({ ...base, cohorts: [eligible, unattested], winning_bracket: 4,
      winning_source: "edhrec", guide_recommended: true }), de
      ? "EDHREC B4: 2/20 Decks (2026-12-13) · Guide: Empfehlung"
      : "EDHREC B4: 2/20 decks (2026-12-13) · Guide: recommended");
  });
}
