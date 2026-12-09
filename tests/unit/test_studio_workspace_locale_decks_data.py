"""Dynamic locale changes Studio copy without changing stored names."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"
NODE = r"""
const fs = require("node:fs");
const vm = require("node:vm");
const lang = process.argv[1];
const make = (tag, props, ...children) => ({
  tag, props, children, nodeType: 1,
  addEventListener() {},
  replaceChildren(...next) { this.children = next; },
});
const flatten = (node) => typeof node === "string" ? node
  : Array.isArray(node) ? node.map(flatten).join(" ")
  : node?.children ? flatten(node.children) : "";
const makeContext = () => {
  const elements = new Map();
  const element = (id) => {
    if (!elements.has(id)) elements.set(id, make("div", {id}));
    return elements.get(id);
  };
  return vm.createContext({
    StudioLocale: lang ? {language: lang} : undefined,
    document: {getElementById: element},
    StudioUI: {
      h: make, kids: (...children) => children.filter(Boolean),
      num: (value) => Intl.NumberFormat(lang || "en").format(value),
      pct: (value) => Intl.NumberFormat(lang || "en", {style: "percent", maximumFractionDigits: 1}).format(value),
      loading: (text) => make("p", {}, text),
      api: async () => ({name: "Deck: Sammlungsnotiz", origin: "saved", cards: [
        {section: "main", name: "Karte aus Bestand", quantity: 1, in_collection: false},
      ]}),
    },
    element,
  });
};
(async () => {
  const deck = makeContext();
  const data = makeContext();
  vm.runInContext(fs.readFileSync("decks.js", "utf8").replace(/^start\(\);$/m, ""), deck);
  await vm.runInContext('openDeckDetail({id: "saved:example", name: "Deck: Sammlungsnotiz"})', deck);
  vm.runInContext(fs.readFileSync("daten.js", "utf8").replace(/^init\(\)[^\n]*$/m, ""), data);
  const dataset = vm.runInContext(`
    renderCollection({collection: {identities: 1001, with_oracle_id: {count: 1, of: 8}}});
    sourceStatusNodes({source_status: {details: [
      {title: "Quellentitel (aus Bestand)", snapshot_date: "unbekannt", age_days: null},
    ]}});
  `, data);
  console.log(JSON.stringify({
    deck: flatten(deck.element("modal-box")),
    collection: flatten(data.element("data-collection")),
    inputs: flatten(dataset),
  }));
})().catch(err => { console.error(err); process.exitCode = 1; });
"""


@pytest.mark.parametrize(
    ("lang", "modal", "data", "source"),
    [
        (
            "",
            ("Open a copy in the deck builder", "Main deck", "not in your collection"),
            ("Collection cards (identities) 1,001", "1 / 8 (12.5%)", "unknown"),
            ("All sources", "unknown"),
        ),
        (
            "de",
            ("Als Kopie im Deckbau öffnen", "Hauptdeck", "nicht in deiner Sammlung"),
            ("Sammlungskarten (Identitäten) 1.001", "1 / 8 (12,5\u00a0%)", "unbekannt"),
            ("Alle Quellen", "unbekannt"),
        ),
    ],
)
def test_deck_browser_and_data_render_selected_language(
    lang: str, modal: tuple[str, ...], data: tuple[str, ...], source: tuple[str, ...]
) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required for Studio renderer tests")
    out = subprocess.run(
        [node, "-e", NODE, lang], cwd=STATIC, check=True, capture_output=True, text=True
    )
    result = json.loads(out.stdout)
    assert all(
        text in result["deck"]
        for text in (*modal, "Deck: Sammlungsnotiz", "Karte aus Bestand")
    )
    assert all(text in result["collection"] for text in data)
    assert all(
        text in result["inputs"] for text in (*source, "Quellentitel (aus Bestand)")
    )
