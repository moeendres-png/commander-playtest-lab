"""BUILD copy stays English without rewriting stored content (#2124)."""

from __future__ import annotations

import json
import shutil
import subprocess
from html.parser import HTMLParser

import pytest

from commander_lab.studio.web import STATIC


class _BuildMarkup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.language = ""
        self.filter_keys: list[str] = []
        self.labels: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        if tag == "html":
            self.language = values["lang"]
        if tag == "details" and values.get("class") == "fs-section":
            self.filter_keys.append(values["data-filter-section"])
        if values.get("id") and values.get("aria-label"):
            self.labels[values["id"]] = values["aria-label"]


def test_build_speaks_english_but_does_not_change_filter_storage_keys() -> None:
    html = _BuildMarkup()
    html.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    assert html.language == "en"
    assert html.labels["q"] == "Search cards"
    assert html.labels["overflow-open"] == "More actions"
    assert html.labels["wb-modes"] == "Work mode"
    assert html.filter_keys == [
        "Manawert",
        "Besitz und Zukauf",
        "Bracket und Vergleich",
        "Game-Changer",
        "Universum",
        "Sortierung und Anzeige",
    ]


def _node_result(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    run = subprocess.run(
        [node, "-e", script],
        cwd=STATIC,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def test_build_uses_english_copy_for_legacy_api_errors_and_keeps_stored_names() -> None:
    result = _node_result(
        """
const fs = require("node:fs");
const app = fs.readFileSync("app.js", "utf8");
const first = app.indexOf("const BUILD_SERVER_COPY =");
const last = app.indexOf("const ENGINE_STATUS =", first);
eval(app.slice(first, last) + `
  console.log(JSON.stringify([
    buildServerText("nicht geprüft: Engine nicht bereitgestellt"),
    buildServerText("Das Deck hat 97 statt 100 Karten."),
    buildServerText("Teilmenge: nur Decks mit Ärger, Sorin (14 Decks durch den Kartenfilter ausgeschlossen)"),
    buildIssueText({code: "not_available", message: "Aufstieg: 3 benötigt, 1 frei (2 reserviert) [Modul: Kern]"}),
    buildIssueText({code: "singleton", message: "Uralter Été: 2 Kopien im Deck"}),
    buildServerText("Fetchländer"),
    buildServerText("im Pool (0 frei)"),
    buildServerText("zu dünn: 2 von 90 Decks (Minimum 10)"),
    buildServerText("Kein Oracle-Text im lokalen Scryfall-Snapshot hinterlegt"),
    buildServerText("Already localized"),
  ]));
`);
"""
    )
    assert result == [
        "Not checked: engine not set up",
        "The deck has 97 cards instead of 100.",
        "Subset: only decks with Ärger, Sorin (14 decks excluded by the card filter)",
        "Aufstieg: 3 needed, 1 available (2 reserved) [Module: Kern]",
        "Uralter Été: 2 copies in the deck",
        "Fetch lands",
        "In pool (0 available)",
        "Small sample: 2 of 90 decks (minimum 10)",
        "No Oracle text stored in the local Scryfall snapshot",
        "Already localized",
    ]


def test_legacy_filter_preferences_restore_with_english_summaries() -> None:
    result = _node_result(
        """
const ux = require("./deckbau_ux.js");
let stored = '{"Manawert":true,"Universum":false}';
let toggled = null;
const section = {
  open: false, dataset: { filterSection: "Manawert" },
  querySelector() { return { textContent: "Mana value" }; },
  addEventListener(_type, callback) { toggled = callback; },
};
ux.rememberSections([section], {
  recall() { return stored; },
  remember(_key, next) { stored = next; },
});
const restored = section.open;
section.open = false;
toggled();
console.log(JSON.stringify({restored, stored: JSON.parse(stored)}));
"""
    )
    assert result == {"restored": True, "stored": {"Manawert": False}}
