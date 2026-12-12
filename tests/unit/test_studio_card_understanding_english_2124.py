"""Card understanding translates the view, not the underlying evidence (Refs #2124)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_card_understanding_chrome_switches_without_mutating_source_evidence() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    script = """
const KV = require('./kartenverstaendnis.js');
let english = true;
global.StudioUI = {
  workspaceEnglish: () => english,
  num: (v) => String(v),
  numFlex: (v) => String(v),
  englishError: (e) => e.message,
  germanError: (e) => e.message,
};
const classes = [];
global.StudioZahl = { zelle(h, figure, kind, props) {
  classes.push(kind);
  return h('td', props, figure?.wert ?? (english ? 'unknown' : 'unbekannt'));
}};
const h = (tag, props, ...children) => ({
  tag, props, children,
  append(...more) { this.children.push(...more); },
  replaceChildren(...more) { this.children = more; },
});
const text = (value) => typeof value === 'string' || typeof value === 'number' ? String(value)
  : Array.isArray(value) ? value.map(text).join(' ').trim()
    : value ? text(value.children) : '';
const fixture = {
  anzeigen: true, verfuegbar: true, bewertet: true,
  kohorte: 'Test Commander · Bracket 3 (Annahme der Rater)',
  hinweis: 'Modellurteil aus dem Regeltext, keine Spielstärke; keine Stufe, kein Rang, nicht Teil des Stärke-Index; nicht gegen Spielergebnisse validiert',
  herkunft: { version: 'v4.1', n_rater: 3, rubric: 'fixture' },
  kriterien: [{ kriterium: 'E', name: 'Effizienz', zahl: { wert: 42 }, notiz: 'Notiz unverändert' }],
  abdeckung: { E: { n: 1, N: 2, bezug: 'Zeilen des Datensatzes (mit Wert / gesamt)' } },
  begruendung: 'Begründung unverändert',
  unsicherheit: 'Unsicherheit unverändert',
  vertrauen: 'low',
  regelclaims: [{ quote: 'Zitat unverändert', claim: 'Regelclaim unverändert' }],
  regelclaims_hinweis: 'Beleg unverändert',
  regelclaim_befunde: [{
    index: 0, urteil: 'falsch', kurz: 'Regelclaim laut Audit D falsch',
    korrektur: 'Korrektur unverändert', quelle: 'Audit D',
  }],
};
const modernFixture = {
  ...fixture,
  kohorte: "Chulane, Teller of Tales · Bracket 3 · 4 Spieler (Annahme der Rater)",
  hinweis: 'Modellurteil aus dem Regeltext (Rubrik v4.1), keine Spielstärke; nicht sortierbar, kein Teil des Stärke-Index, keine Preis-/Nutzungs-/Simulations-Eingabe; nicht gegen Spielergebnisse validiert',
  kriterien: [{ kriterium: 'N_risk', name: 'Deck-/Tisch-Risiko', zahl: { wert: 40 } }],
  primaer: { zahl: { wert: 30 }, band: 'D', marke: 'unscharf' },
  risiko: { band: 'mittel', zahl: { wert: 40 } },
  kontext: { mode: 'paket_abhaengig' },
  kalibration_hinweis: 'Kalibrationsbeleg unverändert',
  panel_hinweis: 'Panelbeleg unverändert',
  schiedslauf: { review: { decision: 'keep_manual_flagged', rationale: 'Schiedsbegründung unverändert' } },
  schicht2_kontext: { H_ctx_median: 40, delta_H_ctx_vs_standalone: 10, K3_ctx_median: 15,
    depends_on_package: 'core_enabler', n_passes: 3 },
  schicht2_bws: { bucket: 'counterspell', rank: 2, n_bucket: 6, anchored_score: 55, bt_ci95: [30, 70] },
};
const before = JSON.stringify([fixture, modernFixture]);
(async () => {
  const legacy = text(KV.box(h, fixture));
  const modern = text(KV.boxV4(h, modernFixture));
  const unknownRisk = text(KV.boxV4(h, {...modernFixture, risiko: {band:"mittel", zahl:null}}));
  const hidden = KV.boxV4(h, { ...modernFixture, anzeigen: false });
  const unscored = text(KV.boxV4(h, { ...modernFixture, bewertet: false }));
  const unavailable = text(KV.boxV4(h, {
    verfuegbar: false, grund: 'Datensatz Kartenverständnis v4.1 nicht lesbar: PRIVATE_DIAGNOSTIC',
  }));
  const loadFailure = h('div', {});
  await KV.fill(loadFailure, h, async () => { throw new Error('test network error'); }, 'x', 'y');
  english = false;
  const fallback = text(KV.boxV4(h, modernFixture));
  const unknownRiskDe = text(KV.boxV4(h, {...modernFixture, risiko: {band:"mittel", zahl:null}}));
  console.log(JSON.stringify({ legacy, modern, unscored, unavailable, fallback, unknownRisk, unknownRiskDe, classes,
    hiddenIsNull: hidden === null, inputsUnchanged: before === JSON.stringify([fixture, modernFixture]),
    loadFailure: text(loadFailure),
  }));
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""
    answer = subprocess.run(
        [node, "-e", script], cwd=STATIC, capture_output=True, text=True, check=True
    )
    result = json.loads(answer.stdout)
    assert result["inputsUnchanged"]
    assert result["hiddenIsNull"]
    assert result["classes"] == ["URTEIL"] * 5

    for snippet in (
        "Card understanding (model judgment)",
        "E Efficiency",
        "No tier or rank, not part of the Strength Index",
        "Coverage n/N",
        "1 / 2",
        "raters' assumption",
        "Audit D: rules claim is incorrect",
        "Rater confidence (self-reported): low",
        "Notiz unverändert",
        "Korrektur unverändert",
        "Regelclaim unverändert",
        "Beleg unverändert",
    ):
        assert snippet in result["legacy"]
    for snippet in (
        "Card understanding v4.1 (model judgment)",
        "Primary score H_hol: 30",
        "based only on rules text, not usage or simulation",
        "Medium risk (25\u201345) (N_risk 40)",
        "N_risk Deck and table risk / drawback (0\u2013100, separate)",
        "Wide (spread ≥ 15)",
        "Package-dependent (rated without the package)",
        "Kept with a manual flag",
        "Layer 2: slot BWS (Counterspell)",
        "Core enabler",
        "Schiedsbegründung unverändert",
        "Unsicherheit unverändert",
        "Kalibrationsbeleg unverändert",
        "Panelbeleg unverändert",
    ):
        assert snippet in result["modern"]
    assert "Bracket 3 · 4 players (raters' assumption)" in result["modern"]
    assert "Bracket 3 · 4 Spieler (Annahme der Rater)" in result["fallback"]
    assert "N_risk unknown" in result["unknownRisk"]
    assert "N_risk unbekannt" in result["unknownRiskDe"]
    assert "N_risk 0" not in result["unknownRisk"]
    assert "N_risk 0" not in result["unknownRiskDe"]
    assert "all values are unknown, not zero" in result["unscored"]
    assert "unavailable: the rating dataset could not be read" in result["unavailable"]
    assert "PRIVATE_DIAGNOSTIC" not in result["unavailable"]
    assert result["loadFailure"] == "Could not load card understanding: test network error"
    assert "Primärwert H_hol: 30" in result["fallback"]
