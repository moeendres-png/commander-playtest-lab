"""BUILD renderer copy uses English without changing source facts or saved names."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"
HARNESS = """
const fs = require("node:fs");
const vm = require("node:vm");
const h = (tag, attrs, ...children) => ({ tag, attrs, children });
const text = (node) => Array.isArray(node) ? node.map(text).join(" ") :
  node && typeof node === "object" ? text(node.children) : (node ?? "");
const StudioUI = { num: (v) => String(v), pct: (v) => String(v), h };
const context = vm.createContext({h, text, StudioUI});
if (LANGUAGE !== null) context.StudioLocale = { language: LANGUAGE };
for (const file of FILES) vm.runInContext(fs.readFileSync(file, "utf8"), context);
const result = vm.runInContext(SOURCE, context);
process.stdout.write(JSON.stringify(result));
"""


def _render(files: list[str], source: str, *, language: str | None = None) -> object:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    run = subprocess.run(
        [
            node,
            "-e",
            f"const FILES = {json.dumps(files)}, SOURCE = {json.dumps(source)}, LANGUAGE = {json.dumps(language)};{HARNESS}",
        ],
        cwd=STATIC,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(run.stdout)


def test_build_list_export_localizes_generated_copy_not_saved_names() -> None:
    rendered = _render(
        ["buildlist.js"],
        """
        buildListText({
          commander: [],
          groups: [
            { location_id: "drawer", name: "Schublade Blau", count: 1,
              cards: [{ name: "River Guide", quantity: 1, note: "in Mein Deck gebunden (2)" }] },
            { location_id: null, name: "Standort unbekannt", count: 1,
              cards: [{ name: "Sky Scout", quantity: 1 }] },
          ],
          basic_lands: { cards: [] },
          totals: { list_size: 2, counted: 2 },
        }, "Mein Entwurf")
        """,
    )
    assert isinstance(rendered, str)
    assert "Build list: Mein Entwurf (2 cards)" in rendered
    assert "Schublade Blau (1 card)" in rendered
    assert "Allocated to Mein Deck (2)" in rendered
    assert "Location unknown (1 card)" in rendered
    assert "Total: 2 of 2 cards" in rendered
    assert "Standort unbekannt" not in rendered


def test_castability_and_deck_fact_renderers_localize_unknowns_without_zeroes() -> None:
    rendered = _render(
        ["castability.js", "deckfacts.js"],
        """
        text(landClassNodes(h, {
          of: 2, classified: 1, counts: { direkt: 1, unbekannt: 1 },
          unknown: [{ name: "Mystery Land", reason: "kein Regeltext in den Kartendaten" }],
        })) + " " + text(renderDataGaps(h, {
          by_reason: { mana_value_unknown: { count: 1, of: 4 } },
          reason_labels: { mana_value_unknown: "Manawert unbekannt" },
          gaps: [], sources_missing: [], cards_with_gaps: 1, cards_checked: 4,
        }, () => {}))
        """,
    )
    assert isinstance(rendered, str)
    assert "unknown 1. Class identified for 1 of 2 lands" in rendered
    assert "Mystery Land \u2013 no rules text in card data" in rendered
    assert "mana value unknown 1 / 4" in rendered
    assert "1 of 4 cards (excluding the commander)" in rendered


def test_game_changer_band_preserves_unknown_and_provenance() -> None:
    nodes = _render(
        ["gcband.js"],
        """
        const host = { replaceChildren: (...nodes) => host.nodes = nodes };
        StudioGcBand.renderBar(host, {
          total_decks: 3, list_date: "2026-01-30", marking_status: "partial",
          provenance: "regelabgeleitet aus Deckliste und Game-Changer-Liste",
          rows: { "gc_band:0": { total: 2 }, "gc_band:unknown": { total: 1 } },
        }, "gc_band:0", false, () => {});
        host.nodes
        """,
    )
    assert isinstance(nodes, list)
    zero = next(node for node in nodes if node["children"] == ["0 GC (2)"])
    assert zero["attrs"]["aria-pressed"] is True
    assert "2/3 decks" in zero["attrs"]["title"]
    unknown = next(node for node in nodes if node["children"] == ["unknown (1)"])
    assert unknown["tag"] == "span"
    assert "Never counted as zero" in unknown["attrs"]["title"]
    assert any(node["children"] == ["Marked on 2026-01-30"] for node in nodes)


def test_declared_bracket_origins_keep_platform_scope_and_counts() -> None:
    rendered = _render(
        ["gcband.js"],
        """
        StudioGcBand.bracketOriginText({
          declared_bracket_origins: {
            EDHREC: {
              platform: "EDHREC", decks_with_bracket: 3, decks_total: 5,
              origin: "EDHREC (übernommene Plattform-Einstufung / Selbstauskunft)",
            },
            Custom: {
              platform: "Meine Gruppe", decks_with_bracket: 1, decks_total: 4,
              origin: "Meine Gruppe (erklärtes Bracket laut Plattform)",
            },
          },
        })
        """,
    )
    assert isinstance(rendered, str)
    assert "EDHREC (platform classification or self-reported): 3/5 with a bracket" in rendered
    assert "Meine Gruppe (bracket declared by the platform): 1/4 with a bracket" in rendered


def test_variant_diff_still_reads_native_tapped_class_keys() -> None:
    rendered = _render(
        ["diffimpact.js"],
        """
        const nodes = diffManabaseNodes(h, { assumptions: { delta: "Änderung" }, tapped: {
          base: { immer_getappt: 1, bedingt_getappt: 0, ungetappt: 2, unbekannt: 1 },
          target: { immer_getappt: 1, bedingt_getappt: 0, ungetappt: 1, unbekannt: 2 },
          delta: { immer_getappt: 0, bedingt_getappt: 0, ungetappt: -1, unbekannt: 1 },
          base_of: 4, target_of: 4,
        }});
        text(nodes.find((node) => node.attrs?.class === "table-wrap"))
        """,
    )
    assert isinstance(rendered, str)
    assert "unknown 1 of 4 2 of 4 +1" in rendered
    assert "undefined" not in rendered


def test_evidence_keeps_partner_signal_absence_distinct_from_no_row() -> None:
    column = _render(
        ["deckevidence.js"],
        """
        evidenceDisplayColumn({
          key: "edhrec", label: "EDHREC-Anteil",
          missing: "keine Zeile; Signal-Import für Partner-Decks nicht gelesen",
          of: [100],
        }, "Partner A + Partner B")
        """,
    )
    assert isinstance(column, dict)
    assert column["label"] == "EDHREC share"
    assert column["key"] == "edhrec" and column["of"] == [100]
    assert column["missing"] == "no row; signal import not read for partner decks"
    assert "Partner A + Partner B" in column["basis"]


def test_de_build_component_copy_preserves_saved_language_and_export_format() -> None:
    rendered = _render(
        [
            "allocation.js",
            "buildlist.js",
            "castability.js",
            "deckfacts.js",
            "exportformats.js",
            "gcband.js",
        ],
        """
        StudioAllocation.data = {cards: {}};
        [
          text(allocationDetail(h, {card_id: "fixture", available: 2})),
          buildListGroupTitle({}, {location_id: "sleeved", name: "Blue sleeves", count: 1}),
          castReasonText("kein Regeltext in den Kartendaten"),
          deckFactsGapLabel("mana_value_unknown", {mana_value_unknown: "Manawert unbekannt"}),
          StudioGcBand.infoText({gc_band: "gc_band:0", denominator: 2, gc_band_meta: {marking_status: "missing"}}),
          exportFormatText("moxfield", [{name: "My Commander", quantity: 1}], [{name: "Meine Karte", quantity: 3}]),
        ]
        """,
        language="de",
    )
    assert isinstance(rendered, list)
    assert "In keinem gespeicherten Deck gebunden (2 frei)." in rendered[0]
    assert rendered[1] == "Blue sleeves (1 Karte)"
    assert rendered[2:4] == ["kein Regeltext in den Kartendaten", "Manawert unbekannt"]
    assert "2 Decks (Nenner)" in rendered[4]
    assert "keine Game-Changer-Markierung gespeichert, Band unbekannt" in rendered[4]
    assert rendered[5] == "Commander\n1 My Commander\n\nDeck\n3 Meine Karte\n"
