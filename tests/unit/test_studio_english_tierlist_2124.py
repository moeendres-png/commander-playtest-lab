"""English Tier list UI (Refs #2124); German source fields and deck names stay intact."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_tier_list_declares_english_and_has_accessible_static_copy() -> None:
    html = (STATIC / "tierliste.html").read_text(encoding="utf-8")
    assert '<html lang="en">' in html
    assert (
        '<title data-de-text="Commander Studio: Tierliste">Commander Studio: Tier List</title>'
        in html
    )
    assert 'aria-label="Search cards"' in html
    assert 'placeholder="Search names and types"' in html
    assert 'aria-label="Inclusion"' in html and 'aria-label="Filter by tier"' not in html
    assert '<option value="lands" data-de-text="nur Länder">Lands only</option>' in html
    assert '<option value="spells" data-de-text="nur Zauber">Spells only</option>' in html
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    assert '{ class: "toggle-label" }, tierCopy("Tier:", "Stufe:"))' not in js


def test_usage_evidence_renders_english_without_rewriting_incoming_data() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    tier_js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    # Exercise actual display helpers without firing the page's network startup.
    body = tier_js[: tier_js.rindex("init().catch(")]
    probe = (
        """
const StudioCommander = { current: "Chulane, Teller of Tales", shortName: () => "Chulane" };
const StudioUI = { num: (v) => String(v), numFlex: (v) => String(v) };
"""
        + body
        + """
const subset = "Teilmenge: nur Decks mit Ärger, der Drache (42 Decks durch den Kartenfilter ausgeschlossen)";
const c = { reason: "BELOW_MIN_DENOMINATOR", note: "Nenner 20 liegt unter dem Mindest-Nenner 30 (Einstellung)" };
console.log(JSON.stringify({
  heading: INDEX_HEADING,
  subset: subsetText(subset), note: componentNote(c), pair: signalLabel("commander_inclusion"),
  none: universeLine({kind: "none", reason: "nur 13 lokale Decklisten (mindestens 30 nötig) und keine gezählten Decklisten importiert"}),
  counted: universeLine({kind: "counted", automatic: true, source: "edhrec", bracket: "3", denominator: 73, reason: "automatisch gewählt: gezählte Decklisten passend zum Bracket-Signal (Upgraded), größter Nenner"}),
  profile: universeLine({kind: "profile", profile: "Mein Deck 2026", denominator: 31, reason: "von dir gewählt"}),
  unmatched: strengthNotice("Im Decklisten-Universum „EDHREC, Bracket 3, 73 Decks“ passen 1 Zeilen zu keiner Karte im Store (z. B. Ärger, der Drache): diese Karten fehlen in der Rechnung, das Universum ist unvollständig abgeglichen."),
  raw: c.note
}));
"""
    )
    done = subprocess.run(
        [node, "-"], input=probe, check=True, capture_output=True, text=True, timeout=15
    )
    out = json.loads(done.stdout)
    assert out["heading"] == "Counted usage (descriptive, no strength)"
    assert (
        out["subset"]
        == "Subset: only decks with Ärger, der Drache (42 decks excluded by the card filter)"
    )
    assert out["note"] == "Denominator 20 is below the minimum 30; treat this as a small sample."
    assert out["pair"] == "Commander inclusion (EDHREC)"
    assert out["raw"] == "Nenner 20 liegt unter dem Mindest-Nenner 30 (Einstellung)"
    assert "only 13 local decklists (at least 30 required)" in out["none"]
    assert (
        "Automatically selected (largest denominator among counted decklists matching the bracket signal (Upgraded))"
        in out["counted"]
    )
    assert "Universe Mein Deck 2026" in out["profile"] and "chosen by you" in out["profile"]
    assert "do not match a card in the store (e.g. Ärger, der Drache)" in out["unmatched"]


def test_saved_universe_names_do_not_collide_with_english_presets() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const fs = require("node:fs");
const code = fs.readFileSync(process.argv[1], "utf8");
const locale = code.slice(code.indexOf("const tierIsGerman"), code.indexOf("const COMMANDER"));
const fill = code.slice(code.indexOf("function fillUniverseSelect"), code.indexOf("async function selectUniverse"));
const names = ["Ausgewogen", "Balanced", "constructor"];
const target = { options: [], replaceChildren(...opts) { this.options = opts; } };
const state = { universe: { profiles: names.map(name => ({name})) } };
const h = (tag, attrs, text) => [attrs.value, text];
new Function("$", "state", "h", locale + fill + "; fillUniverseSelect('constructor')")(() => target, state, h);
console.log(JSON.stringify([target.options.slice(1), target.value]));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC / "tierliste.js")],
        check=True,
        capture_output=True,
        text=True,
    )
    names = ["Ausgewogen", "Balanced", "constructor"]
    assert json.loads(done.stdout) == [[[name, name] for name in names], "constructor"]


def test_german_tier_display_keeps_protocol_values_and_user_names() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const fs = require("node:fs");
const code = fs.readFileSync(process.argv[1], "utf8");
const h = (tag, props, ...children) => ({tag, props, children});
const selections = { replaceChildren(...opts) { this.options = opts; } };
const document = { getElementById(id) { return id === "universe-select" ? selections : null; } };
const StudioLocale = { language: "de" };
const StudioCommander = { current: "Chulane, Teller of Tales", shortName: () => "Chulane" };
const StudioUI = {
  num: (v, d = 0) => new Intl.NumberFormat("de-DE", {minimumFractionDigits: d}).format(v),
  numFlex: (v) => String(v),
};
const out = new Function("StudioCommander", "StudioUI", "StudioLocale", "document", "selections",
  code.slice(0, code.lastIndexOf("init().catch(")) + `
    state.universe.profiles = [{name: "Balanced"}, {name: "Ausgewogen"}, {name: "constructor"}];
    fillUniverseSelect("constructor");
    const clean = canChangeTierLanguage();
    pendingDeckChanges = 1;
    const deckEdit = canChangeTierLanguage();
    pendingDeckChanges = 0;
    state.universe.formEdited = true;
    const universeEdit = canChangeTierLanguage();
    return {
      heading: INDEX_HEADING,
      subset: subsetText("Teilmenge: nur Decks mit Ärger, der Drache (42 Decks durch den Kartenfilter ausgeschlossen)"),
      signal: signalLabel("commander_inclusion"),
      options: selections.options.map(o => [o.props.value, o.children[0]]),
      selection: selections.value,
      guards: [clean, deckEdit, universeEdit],
    };
  `
)(StudioCommander, {...StudioUI, h}, StudioLocale, document, selections);
console.log(JSON.stringify(out));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC / "tierliste.js")],
        check=True,
        text=True,
        capture_output=True,
        timeout=15,
    )
    out = json.loads(done.stdout)
    assert out["heading"] == "Gezählte Nutzung (deskriptiv, keine Stärke)"
    assert out["subset"] == (
        "Teilmenge: nur Decks mit Ärger, der Drache (42 Decks durch den Kartenfilter ausgeschlossen)"
    )
    assert out["signal"] == "Aufnahme beim Commander (EDHREC)"
    assert out["options"] == [
        ["", "kein Universum"],
        ["Balanced", "Balanced"],
        ["Ausgewogen", "Ausgewogen"],
        ["constructor", "constructor"],
    ]
    assert out["selection"] == "constructor"
    assert out["guards"] == [True, False, False]


def test_german_rubric_copy_preserves_card_names_and_filter_keys() -> None:
    node = shutil.which("node")
    assert node
    source = r"""
const fs = require("node:fs");
const code = fs.readFileSync(process.argv[1], "utf8");
const h = (tag, props, ...children) => ({
  tag, props, children,
  append(...more) { this.children.push(...more); },
});
const rub = new Function("StudioLocale", code + ";return StudioTierlisteV4")({language: "de"});
const panel = rub.stage2Panel(h, null);
console.log(JSON.stringify({
  title: rub.NAME,
  key: rub.FILTER_OPTIONS.find(([key]) => key === "has_bws"),
  label: rub.roleLabel("core_enabler"),
  panel: panel.children[0].children[0],
}));
"""
    done = subprocess.run(
        [node, "-e", source, str(STATIC / "tierliste_v4.js")],
        check=True,
        text=True,
        capture_output=True,
        timeout=15,
    )
    out = json.loads(done.stdout)
    assert out == {
        "title": "Kartenverständnis v4.1 (Modellurteil)",
        "key": ["has_bws", "v4.1: Slot-BWS-Shortlist (178)"],
        "label": "Kern-Enabler",
        "panel": "Schicht-2-Auswertung wird geladen …",
    }
