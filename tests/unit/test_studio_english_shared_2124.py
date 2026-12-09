"""Presentation locale for the four workspace views; evidence inputs are unchanged."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_workspace_english_interprets_shared_copy_without_changing_other_views() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const dir = process.argv[1];
globalThis.document = { documentElement: { lang: "en", dataset: {} }, addEventListener() {} };
globalThis.location = { pathname: "/index.html" };
const load = (file, name) => new Function(fs.readFileSync(path.join(dir, file), "utf8") + ";return " + name)();
globalThis.StudioUI = load("ui.js", "StudioUI");
const Search = load("search.js", "StudioSearch");
const knownLayer = Object.freeze({ key: "inventory", layer: "Sammlung (Bestand)" });
const storedLayer = Object.freeze({ key: "user", layer: "Meine Daten" });
for (const pathname of ["/index.html", "/tierliste.html", "/decks.html", "/daten.html"]) {
  globalThis.location.pathname = pathname;
  assert.equal(StudioUI.num(1234.5, 1), "1,234.5");
  assert.equal(StudioUI.pct(0.125), "12.5%");
  assert.equal(StudioUI.num(null), "unknown");
  assert.equal(StudioUI.dataLayerLabel(knownLayer), "Collection inventory");
  assert.equal(StudioUI.dataLayerLabel(storedLayer), "Meine Daten");
  assert.equal(StudioUI.sourceLayerLabel("Quelldecks"), "Source decks");
  assert.equal(StudioUI.importCommandLabel("import-scryfall <Datei>"), "import-scryfall <file>");
  assert.match(Search.parseQuery("mv:").errors[0], /^Missing value/);
  assert.equal(Search.parseQuery("Manawert:2").errors.length, 0);
}
assert.equal(knownLayer.layer, "Sammlung (Bestand)");
globalThis.location.pathname = "/partie.html";
assert.equal(StudioUI.num(1234.5, 1), "1.234,5");
assert.equal(StudioUI.importCommandLabel("import-scryfall <Datei>"), "import-scryfall <Datei>");
assert.match(Search.parseQuery("mv:").errors[0], /^Fehlender Wert/);
globalThis.location.pathname = "/index.html";
globalThis.document.documentElement.lang = "de";
assert.equal(StudioUI.num(null), "unbekannt");
"""
    subprocess.run([node, "-e", source, str(STATIC)], check=True)


def test_build_localizes_series_evidence_without_changing_shared_simulate_renderer() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const dir = process.argv[1];
const app = fs.readFileSync(path.join(dir, "app.js"), "utf8");
const shared = fs.readFileSync(path.join(dir, "deckseries.js"), "utf8");
const adapter = app.slice(app.indexOf("const BUILD_SERIES_COPY"), app.indexOf("function renderCut"));
const h = (tag, attrs, ...items) => ({tag, attrs, items});
const built = new Function("h", shared + adapter +
  ";return {legacy: deckSeriesCardEvidence(h), build: deckSeriesCardEvidence(buildSeriesH), diff: deckSeriesDiffEvidence(buildSeriesH, {series: []}, 'base', 'target')}"
)(h);
assert.equal(built.legacy.attrs.class, built.build.attrs.class);
assert.match(built.legacy.items[0], /^kein Befund/);
assert.match(built.build.items[0], /^No finding .*unknown, not zero/);
assert.equal(built.diff.attrs.id, "diff-evidence");
const text = JSON.stringify(built.diff);
assert.match(text, /SIMULATED_RESULT/);
assert.match(text, /exact revisions/);
assert.match(text, /No finding: no saved series/);
"""
    subprocess.run([node, "-e", source, str(STATIC)], check=True)
