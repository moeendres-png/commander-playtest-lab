"""Presentation locale for the four workspace views; evidence inputs are unchanged."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from commander_lab.studio.decks import NEW_BRANCH_EXISTS_MESSAGE, STALE_PARENT_MESSAGE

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
const labels = {};
for (const pathname of ["/index.html", "/tierliste.html", "/decks.html", "/daten.html"]) {
  globalThis.location.pathname = pathname;
  assert.equal(StudioUI.num(1234.5, 1), "1,234.5");
  assert.equal(StudioUI.pct(0.125), "12.5%");
  labels[pathname] = StudioUI.num(null);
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
// SIMULATE follows the page language like every other view
globalThis.document.documentElement.dataset.studioPane = "simulate";
assert.equal(StudioUI.num(1234.5, 1), "1,234.5");
assert.equal(StudioUI.num(null), "unknown");
assert.equal(StudioUI.mapFailureReason("BRIDGE_TIMEOUT"), "engine time limit");
assert.match(Search.parseQuery("mv:").errors[0], /^Missing value/);
assert.equal(StudioUI.withWorkspacePresentation(()=>StudioUI.num(1234.5, 1)), "1,234.5");
assert.throws(()=>StudioUI.withWorkspacePresentation(()=>{throw Error("test");}), /test/);
globalThis.document.documentElement.lang = "de";
assert.equal(StudioUI.num(1234.5, 1), "1.234,5");
assert.equal(StudioUI.num(null), "unbekannt");
assert.equal(StudioUI.mapFailureReason("BRIDGE_TIMEOUT"), "Engine-Zeitlimit");
assert.match(Search.parseQuery("mv:").errors[0], /^Fehlender Wert/);
globalThis.document.documentElement.lang = "en";
globalThis.document.documentElement.dataset.studioPane = "build";
assert.equal(StudioUI.num(1234.5, 1), "1,234.5");
assert.equal(StudioUI.mapFailureReason("BRIDGE_TIMEOUT"), "engine time limit");
globalThis.document.documentElement.lang = "de";
labels.germanDocument = StudioUI.num(null);
console.log(JSON.stringify(labels));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC)], check=True, capture_output=True, text=True
    )
    assert json.loads(done.stdout) == {
        "/index.html": "unknown",
        "/tierliste.html": "unknown",
        "/decks.html": "unknown",
        "/daten.html": "unknown",
        "germanDocument": "unbekannt",
    }


def test_series_evidence_in_build_follows_the_page_language() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const dir = process.argv[1];
const shared = fs.readFileSync(path.join(dir, "deckseries.js"), "utf8");
const h = (tag, attrs, ...items) => ({tag, attrs, items});
const views = (language) => new Function("h", "StudioLocale", shared +
  ";return {card: deckSeriesCardEvidence(h), diff: deckSeriesDiffEvidence(h, {series: []}, 'base', 'target')}"
)(h, {language});
const german = views("de");
const built = views("en");
assert.equal(german.card.attrs.class, built.card.attrs.class);
assert.match(german.card.items[0], /^kein Befund/);
assert.match(built.card.items[0], /^no finding .*unknown, not zero/i);
console.log(built.diff.attrs.id);
const text = JSON.stringify(built.diff);
assert.match(text, /SIMULATED_RESULT/);
assert.match(text, /these exact revisions/);
assert.match(text, /no finding: no saved series/i);
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC)], check=True, capture_output=True, text=True
    )
    assert done.stdout.strip() == "diff-evidence"


def test_workspace_save_conflicts_and_card_refusals_use_english_copy() -> None:
    node = shutil.which("node")
    assert node
    cases = [
        (
            NEW_BRANCH_EXISTS_MESSAGE,
            "This variant already exists. Choose another name or load the latest revision.",
        ),
        (
            STALE_PARENT_MESSAGE,
            "The variant changed and the draft is out of date. Load the latest revision to avoid overwriting it.",
        ),
        (
            "In einem anderen Tab wurde ein neuer Stand gespeichert. Lade den aktuellen Stand, um nichts zu überschreiben.",
            "A new revision was saved in another tab. Load the latest revision to avoid overwriting it.",
        ),
        (
            "Ärger, der Drache ist nicht in deiner Sammlung.",
            "Ärger, der Drache is not in your collection.",
        ),
        (
            "Ärger, der Drache ist im Commander-Format nicht erlaubt.",
            "Ärger, der Drache is not legal in Commander.",
        ),
        (
            "Für Ärger, der Drache ist keine freie Kopie in der Sammlung.",
            "There is no available copy of Ärger, der Drache in your collection.",
        ),
        (
            "Diese Karte gehört nicht zum Kartenpool von Tam: Ärger, der Drache. Wähle eine Karte aus der Vorschlagsliste.",
            "Outside the card pool for Tam: Ärger, der Drache. Choose a card from the suggestions.",
        ),
        (
            "Diese Karte kennt das Studio nicht: Ärger, der Drache. Wähle eine Karte aus der Vorschlagsliste.",
            "The Studio does not know these card names: Ärger, der Drache. Choose a card from the suggestions.",
        ),
    ]
    source = r"""
const assert = require("node:assert/strict");
const fs = require("node:fs");
globalThis.document = { documentElement: { lang: "en", dataset: {} }, addEventListener() {} };
globalThis.location = { pathname: "/index.html" };
const UI = new Function(fs.readFileSync(process.argv[1], "utf8") + ";return StudioUI")();
const cases = JSON.parse(process.argv[2]);
const errors = cases.map(([detail]) => UI.englishError({detail}));
document.documentElement.dataset.studioPane = "simulate";
assert.equal(UI.englishError({detail:cases[0][0]}), cases[0][1]); // explicitly English BUILD error
const english = UI.mapFailureReason("BRIDGE_TIMEOUT");
document.documentElement.lang = "de";
console.log(JSON.stringify([errors, english, UI.mapFailureReason("BRIDGE_TIMEOUT")]));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC / "ui.js"), json.dumps(cases, ensure_ascii=False)],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(done.stdout) == [
        [expected for _, expected in cases],
        "engine time limit",
        "Engine-Zeitlimit",
    ]
