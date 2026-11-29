"""Bold-UX S2 (result story): verdict sentence, seat-curve graphic, forest plot.

Under node, with fixture payloads in the shapes the routes really send:
- the story sentence of a finished series repeats the stored texts verbatim
  (reifegrad.urteil_text, experiment.decision_text) and shows the difference only
  as the number-contract figure (zahl.js) — a guard pins that no verdict word and
  no raw result figure is written by the story itself;
- "What would decide it?" renders the existing plan computation's lines
  (planPairedLines) for the series' own plan and offers the follow-up with the
  series' two arms;
- the seat curve graphic carries exactly the figures of its text line (bar =
  win rate, whisker = Wilson interval, tick = reference; unknown stays no bar);
- the forest plot's data points are the card deltas of the outcomes aggregate,
  unchanged and in the table's order; an unmeasured card gets no point.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def _sources() -> str:
    parts = []
    for name in ("zahl.js", "paired.js", "experiments.js", "deckseries.js", "kartenauswertung.js"):
        parts.append((STATIC / name).read_text(encoding="utf-8"))
    return "\n".join(parts)


_PREAMBLE = r"""
const StudioUI = {
  num: (v, d = 0) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)))
    ? "unbekannt" : Number(v).toLocaleString("de-DE", {minimumFractionDigits: d, maximumFractionDigits: d}),
  numFlex: (v, d = 2) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)))
    ? "unbekannt" : Number(v).toLocaleString("de-DE", {maximumFractionDigits: d}),
  pct: (v, d = 1) => (v === null || v === undefined || !Number.isFinite(Number(v)))
    ? "unbekannt" : `${Number(v * 100).toLocaleString("de-DE", {minimumFractionDigits: d, maximumFractionDigits: d})} %`,
  germanError: (e) => `Fehler (${e && e.detail ? e.detail : "?"})`,
  kids: (...items) => items.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false)
};
const makeNode = (tag, props, ...kids) => {
  const n = { tag, props: props || {}, children: [], _text: "",
    setAttribute(k, v) { this.props[k] = String(v); },
    append(...more) { this.children.push(...more.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false)); },
    replaceChildren(...next) { this.children = next.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false); } };
  Object.defineProperty(n, "textContent", {
    get() { return this._text + this.children.map(c => typeof c === "string" || typeof c === "number" ? String(c) : c.textContent).join(" "); },
    set(v) { this._text = String(v); this.children = []; }
  });
  n.append(...kids);
  return n;
};
const document = { createElementNS: (_ns, tag) => makeNode(tag, {}), getElementById: () => null };
const walk = (node, out = []) => {
  if (!node || typeof node !== "object") return out;
  out.push(node);
  for (const c of node.children || []) walk(c, out);
  return out;
};
const buttons = (root) => walk(root).filter((x) => x.tag === "button");
const ZAHL = { id: "series.paired-1.difference_pp", bezeichnung: "Differenz", wert: 4.1,
  einheit: "pp", n: 200, N: 240, bezug: "Paare (abgeschlossen / geplant)", intervall: [1.2, 7.0],
  klasse: "SIMULIERT", quelle: "Serie", stand_hash: "a".repeat(64), basis_hash: "b".repeat(64),
  pilot: "Konstante", data_class: "SIMULATED_RESULT" };
const BEFUND = { stufe: null, stufe_text: "kein Reifegrad (Beleg fehlt)",
  urteil_text: "Hinweis besser (Erkundung, unbestätigt)", n: 200, N: 240,
  bezug: "Paare (abgeschlossen / geplant)", stand: { bezug: "aktuell", text: "Befund zum aktuellen Stand" },
  empfehlungsfaehig: false, empfehlungsfaehig_gruende: ["Reifegrad unter R2"], hinweise: [] };
const DETAIL = { experiment_id: "exp-1", deck_id: "chulane", question: "38 statt 40 Wälder",
  purpose: "exploration", plan_state: "intact",
  plan: { question_kind: "axis", budget_pairs: 240, look_every_pairs: 60, threshold_pp: 0,
          significance_level: 0.05, stop_rule: "obf_looks" },
  table: { seats: 4, seat_policy: "rotate" }, table_hash: "t".repeat(64),
  tested_seats: [0, 1, 2, 3], seeds: { first: 100, last: 339, count: 240, rule: "consecutive" },
  arms: [{ role: "base", revision_id: "deck@b", deck_hash: "a".repeat(64) },
         { role: "variant", revision_id: "deck@v", deck_hash: "b".repeat(64) }],
  provenance: {}, experiment: { experiment_id: "exp-1", decision: "open", decision_text: "offen" },
  current_main_revision_id: "deck@b",
  result: { series_id: "paired-1", counts_as_result: true, status_text: "abgeschlossen",
            pairs_completed: 200, pairs_planned: 240, pairs_attempted: 200, table_size: 4 },
  reifegrad: BEFUND, reifegrad_hinweis: null,
  sources: { plan: "p", result: "r", index: "i" } };
const PLAN = { budget_pairs: 240, detectable_pp_low: 4.0, detectable_pp_high: 8.0,
  pairs_needed_low: 260, pairs_needed_high: 320, reference_effect_pp: 5,
  assumptions: { pair_sd: 0.35, pair_sd_independent_exact: 0.354, pair_sd_win_rate_pct: 25,
                 degrees_of_freedom: 239, seats_per_seed: 4, design_effect: 1.5,
                 block_correlation_assumed: 0.1 },
  baseline: { applies_to_plan: true, table_size: 4, win_rate_pct: 25,
              games_needed_wilson: 800, half_width_pp: 5 },
  measured_spread_band: null };
"""


def test_story_repeats_the_stored_texts_and_the_contract_figure() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const zahlen = StudioZahl.index([ZAHL]);
const ctx = { h: makeNode, labels: new Map(), zahlen, api: async () => ({}),
  onDecided: () => {}, localMainDraft: () => false };
const story = experimentStory(makeNode, DETAIL, ctx);
const view = experimentDetailView(makeNode, DETAIL, ctx);
const zahlNodes = walk(view).filter((x) => String(x.props.class || "").includes("zahl-simuliert")).length;
const notCounted = experimentStory(makeNode,
  { ...DETAIL, result: { ...DETAIL.result, counts_as_result: false } }, ctx);
console.log(JSON.stringify({
  text: story.textContent,
  zahlNodes,
  notCounted: notCounted === null
}));
"""
    )
    text = out["text"]
    # the verdict and the decision are the stored texts, verbatim
    assert "Hinweis besser (Erkundung, unbestätigt)" in text
    assert "Decision: offen" in text
    # the pair count of the stored result, in the view's own pairs wording
    assert "n/N 200 / 240 Paare (abgeschlossen / geplant)" in text
    # no verdict word of our own anywhere in the sentence
    for invented in (
        "empfehle",
        "sollte übernommen",
        "recommend",
        "adopt the variant",
        "reject the variant",
    ):
        assert invented not in text, invented
    # the difference is NOT repeated in the story: the whole detail view keeps exactly
    # one number-contract figure (the finding's), never a second showing of it
    assert "+4,1 pp" not in text
    assert out["zahlNodes"] == 1
    # a series that does not count as a result has no story
    assert out["notCounted"] is True


def test_decide_block_projects_with_the_plan_lines_and_offers_the_follow_up() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const calls = [];
  const opened = [];
  const ctx = { h: makeNode, labels: new Map(), zahlen: new Map(),
    api: async (path) => { calls.push(path); return path.includes("paired-plan") ? PLAN : {}; },
    onDecided: () => {}, localMainDraft: () => false,
    openPaired: (b, v) => opened.push([b, v]) };
  const view = experimentDetailView(makeNode, DETAIL, ctx);
  const ask = buttons(view).find((b) => b.textContent === "What would decide it?");
  await ask.props.onclick();
  const follow = buttons(view).find((b) => b.textContent === "Plan follow-up series");
  if (follow) follow.props.onclick();
  const decided = experimentDecideBlock(makeNode,
    { ...DETAIL, experiment: { ...DETAIL.experiment, decision: "adopted", decision_text: "übernommen" } }, ctx);
  console.log(JSON.stringify({
    text: view.textContent, calls, opened, decidedNull: decided === null
  }));
})();
"""
    )
    # the projection asked the plan endpoint for this series' own table and budget
    assert out["calls"] == [
        "/api/simulations/paired-plan?budget_pairs=240&table_size=4&rotate_seats=true"
    ]
    # the plan box lines, verbatim from planPairedLines
    assert (
        "Nachweisbar mit 240 Paaren: erst Unterschiede ab etwa 4,0 bis 8,0 Prozentpunkten"
        in out["text"]
    )
    assert "Für 5 pp bräuchte es etwa 260 bis 320 Paare" in out["text"]
    # the additional pairs are the plan's own figures minus the completed pairs (260-200, 320-200)
    assert "about 60 to 120 more pairs than the 200 completed" in out["text"]
    # the one-click follow-up prefills the paired form with this series' two arms
    assert out["opened"] == [["deck@b", "deck@v"]]
    # once the decision is recorded the question is moot: no block
    assert out["decidedNull"] is True


def test_seat_curve_graphic_carries_the_figures_of_its_text_line() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const VB = { validity_statement: "Gültig.", pilot_omissions: { status: "measured", display: "keine" },
  seat_curve: { seats: [
    { seat: 1, n_of_N: "12/40", win_rate_pct: 30.5, ci95_pct: [20.1, 42.0], reference_win_rate_pct: 25.0 },
    { seat: 2, n_of_N: "0/40", win_rate_pct: null, ci95_pct: null, reference_win_rate_pct: 25.0 }
  ], reference_comparable: true, reference_note: "Playgroup-Referenz (4 Sitze)." } };
const rows = deckSeriesSeatCurveRows(VB);
const block = deckSeriesValidityBlock(makeNode, VB, null);
const nodes = walk(block);
const bars = nodes.filter((n) => n.props.class === "seat-bar");
const cis = nodes.filter((n) => n.props.class === "seat-ci");
const refs = nodes.filter((n) => n.props.class === "seat-ref");
console.log(JSON.stringify({
  rows, hasSvg: nodes.some((n) => n.tag === "svg"),
  barWidths: bars.map((b) => b.props.width),
  ciSpan: cis.length ? [cis[0].props.x1, cis[0].props.x2] : null,
  refX: refs.map((r) => r.props.x1),
  text: block.textContent
}));
"""
    )
    assert out["rows"][0] == {
        "seat": 1,
        "ratePct": 30.5,
        "ci95Pct": [20.1, 42.0],
        "referencePct": 25.0,
    }
    # unknown stays unknown: no rate, no interval for seat 2 (its reference is still known)
    assert out["rows"][1]["ratePct"] is None and out["rows"][1]["ci95Pct"] is None
    assert out["rows"][1]["referencePct"] == 25.0
    # the graphic: one bar (only the measured seat), whisker and reference at the same figures
    assert out["hasSvg"] is True
    assert out["barWidths"] == ["30.5"]
    assert out["ciSpan"] == ["20.1", "42"]
    assert out["refX"] == ["25", "25"]
    # the figures line itself is unchanged and stays as the graphic's legend
    assert (
        "Sitzkurve (95 %-Wilson-CI): S1: 12/40 (30,5 % [20,1–42,0 %]) (Ref 25,0 %)" in out["text"]  # noqa: RUF001 — the UI's en dash, asserted verbatim
    )
    assert "S2: 0/40 (unbekannt)" in out["text"]


def test_forest_plot_points_are_the_table_deltas_unchanged() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const CARDS = [
  { card: "Beta Card", status: "MEASURED", difference_pp: -2.5, difference_ci95_pp: [-9.0, 4.0] },
  { card: "Alpha Card", status: "MEASURED", difference_pp: 4.1, difference_ci95_pp: [1.2, 7.0] },
  { card: "Gamma Card", status: "INSUFFICIENT_SAMPLE", difference_pp: null, difference_ci95_pp: null }
];
const model = outcomesForestRows(CARDS);
const plot = outcomesForestPlot(makeNode, CARDS);
const nodes = walk(plot);
const circles = nodes.filter((n) => n.tag === "circle");
console.log(JSON.stringify({
  model,
  circleCx: circles.map((c) => Number(c.props.cx)),
  text: plot.textContent
}));
"""
    )
    model = out["model"]
    # the table's order (measured first, then name) and the deltas exactly as published
    assert [r["card"] for r in model["rows"]] == ["Alpha Card", "Beta Card", "Gamma Card"]
    assert model["rows"][0]["differencePp"] == 4.1 and model["rows"][0]["ci95Pp"] == [1.2, 7.0]
    assert model["rows"][1]["differencePp"] == -2.5 and model["rows"][1]["ci95Pp"] == [-9.0, 4.0]
    assert model["rows"][2]["measured"] is False and model["rows"][2]["differencePp"] is None
    # one shared axis, wide enough for the widest interval (9 pp), symmetric around zero
    assert model["domainPp"] == 9.0
    # two points only — the unmeasured card gets none, and none sits at zero for it
    assert len(out["circleCx"]) == 2
    alpha_x = 180 + ((4.1 + 9) / 18) * 290
    assert abs(out["circleCx"][0] - alpha_x) < 0.01
    assert "+4,1 pp [+1,2 pp; +7,0 pp]" in out["text"]
    assert "zu wenig Daten" in out["text"]


def test_story_and_wiring_static_guards() -> None:
    experiments_js = (STATIC / "experiments.js").read_text(encoding="utf-8")
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    story = experiments_js[
        experiments_js.index("function experimentStory(") : experiments_js.index(
            "function experimentDecideBlock("
        )
    ]
    # the story is built from the stored texts only; the difference stays the finding's
    # single contract figure — the story must not render or bypass it
    assert "urteil_text" in story and "decision_text" in story
    assert "StudioZahl" not in story
    assert "result.difference_pp" not in story and "result.decision_ci_pp" not in story
    # the follow-up is wired in app.js: close the dialog, prefill the paired form
    assert "openPaired:" in app_js and "openPairedWithPreset(baseRef, variantRef)" in app_js
    # the forest plot is exported for the outcomes view and built from outcomesForestRows
    auswertung = (STATIC / "kartenauswertung.js").read_text(encoding="utf-8")
    assert "outcomesForestRows" in auswertung and "outcomesForestPlot" in auswertung
