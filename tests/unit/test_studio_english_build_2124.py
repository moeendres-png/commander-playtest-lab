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


def test_card_modal_keeps_usage_observations_separate_in_both_languages() -> None:
    result = _node_result(
        r"""
const assert = require("node:assert/strict");
const app = require("node:fs").readFileSync("app.js", "utf8");
const h = (tag, props, ...children) => ({
  tag, props, children: children.flat().filter(x => x != null),
  append(...items) {this.children.push(...items);},
  replaceChildren(...items) {this.children = items;},
});
const text = el => el?.tag ? el.children.map(text).join(" ") : String(el);
const find = (el, tag) => !el?.tag ? [] :
  [...(el.tag === tag ? [el] : []), ...el.children.flatMap(child => find(child, tag))];
const nop = () => null;
const qty = () => 0, maxCopies = () => 1, visibleCohortEntries = () => [];
const mana = nop, allocationDetail = nop, buildSimStatus = nop, unownedReasonsText = nop;
const tierMark = nop, renderCardTrendBox = nop, buildError = String;
const StudioKartenverstaendnis = {fill: nop, fillV4: nop};
const card = {card_id:"C1", name:"Test", labels:[], roles:[], basic:true, owned:0, available:0, power:null};
async function run(de) {
  const COMMANDER = de ? "Tam, the Possibility" : "Chulane, Teller of Tales";
  const StudioCommander = {query:"commander=" + encodeURIComponent(COMMANDER)};
  const rated = {...card, rating_status:"single", rating_h:60, rating_h_base:60};
  const state = {commanderIds:[], small:30, cohort:"all", ratingPlayers:6,
    ratingPoolContext:{players:6, live:false}, byId:new Map([[card.card_id,rated]])};
  const document = {documentElement:{lang:de ? "de" : "en", dataset:{}}, addEventListener:nop};
  const location = {pathname:"/index.html"};
  const ui = eval(require("node:fs").readFileSync("ui.js", "utf8") + "\nStudioUI");
  const {workspaceText:buildCopy, num:buildNum, numSig:buildNumSig} = ui;
  const box = h("div"), modal = h("div");
  const $ = id => id === "modal-box" ? box : modal;
  const showStrengthBreakdown = into => into.append("Independent marker");
  const base = {cohort:"shared", source_id:"src:abcdef0123456789", snapshot:"2026-03-01",
    data_class:"OBSERVED_THEME", role:"draw", bracket_reported:"3", condition:"at end step"};
  const observations = [
    {...base, metric:"inclusion_pct", numerator:0, denominator:40, value:0},
    {...base, metric:"synergy_pct", value:-3.2, role:"mana", condition:"cast"},
    {...base, metric:"lift", value:1.75, source_id:"src:1234567890abcdef", snapshot:"2026-03-02"},
    {...base, metric:"lift", value:2.5, bracket_reported:"4"},
    {cohort:"edhrec:overall", metric:"inclusion_pct", numerator:null, denominator:30,
      value:null, url:"https://example.invalid/never-show", data_class:"UNKNOWN"},
    {cohort:"legacy", metric:"inclusion_pct", numerator:1, denominator:10, value:null},
    {cohort:"bad", metric:"inclusion_pct", numerator:2, denominator:0, value:0},
    {...base, cohort:"tiny", metric:"inclusion_pct", numerator:1, denominator:10000, value:0.01},
    {...base, metric:"inclusion_pct", data_class:"SIMULATED_RESULT", value:9998},
    {cohort:"other", metric:"guide_mention", value:9999},
  ];
  const atlas = {live_inclusion_pct:0, times_brought:20, decks_running:3, created_at:"2099-01-02",
    attribution:"Playgroup.gg, CC BY 4.0", retrieved_at_utc:null};
  let detail = {observations, playgroup:atlas};
  const api = async path => {
    assert.equal(path, "/api/cards/C1?" + StudioCommander.query + "&cohort=all");
    return detail;
  };
  const start = app.indexOf("function missingInventoryNote(");
  const end = app.indexOf("function wishlistBadge(", start);
  assert.ok(start >= 0 && end > start);
  const readRating = app.slice(app.indexOf("const RATING_ANCHOR"), app.indexOf("const GROUPS"));
  const showRating = app.slice(app.indexOf("function matchesPoolRatingContext("),
    app.indexOf("function tierMark("));
  const open = eval(readRating + showRating + app.slice(start, end) + app.slice(
    app.indexOf("function closeModal("), app.indexOf("function _strengthStatusText("))
    + "\nratingContextByRow.set(rated, state.ratingPoolContext);\nopenCard");
  await open({...card, in_collection:false, wishlist_candidate:true});
  assert.match(text(box), de ? /Kein passender Sammlungseintrag\. Besitz unbekannt\./
                             : /No matching collection entry\. Ownership unknown\./);
  assert.doesNotMatch(text(box), /0 owned|0 im Besitz/);
  await open(card);
  const unknown = de ? "unbekannt" : "unknown";
  const summary = text(box);
  assert.match(summary, de ? /Sammlung: 0 im Besitz, 0 frei/ : /Collection: 0 owned, 0 available/);
  assert.match(summary, de ? /Nutzung nach Quelle/ : /Usage by source/);
  assert.match(summary, de ? /Arbeitswert H 60 \(6P\)/ : /Working H 60 \(6P\)/);
  assert.match(summary, /Independent marker/);
  assert.match(summary, de ? /Mitgebracht 20 Decks mit Karte 3/ : /Times brought 20 Decks running this card 3/);
  assert.doesNotMatch(summary.split("Independent marker")[1], /20 *\/ *3|Grade|Index|Wertung/);
  assert.doesNotMatch(summary, /EDHREC pages|EDHREC-Seiten|src:|never-show|2099|9999|9998|NaN|undefined/);
  const rows = find(box, "tr").filter(row => find(row, "td").length);
  assert.match(text(rows.find(row => text(row).includes("tiny"))), /0[.,]01 %/);
  const usages = rows.filter(row => /shared|edhrec:overall|legacy|bad/.test(text(row)));
  assert.equal(usages.length, 7);
  const values = usages.map(row => find(row, "td").map(text));
  assert.deepEqual(values[0].slice(-2), ["0/40", de ? "0,0 %" : "0.0 %"]);
  assert.match(text(usages[0]), /2026-03-01.*3.*draw.*at end step/);
  assert.doesNotMatch(text(usages[0]), /1[.,]75|2[.,]50|3[.,]2|cast/);
  assert.match(text(usages[1]), /mana.*cast.*\u22123[.,]2 %/);
  assert.match(text(usages[2]), /2026-03-02.*1[.,]75/);
  assert.match(text(usages[3]), /2026-03-01.*4.*2[.,]50/);
  assert.deepEqual(values[4].slice(-2), [unknown + "/30", unknown]);
  assert.deepEqual(values[5].slice(-2), ["1/10", unknown]);
  assert.deepEqual(values[6].slice(-2), [unknown, unknown]);
  assert.match(summary, de ? /Playgroup.*Abruf: unbekannt.*Aufnahme in realen Partien 0,0 %/
                           : /Playgroup.*Retrieved: unknown.*Live inclusion 0.0 %/);
  detail = {observations:[], playgroup:{...atlas, live_inclusion_pct:null, retrieved_at_utc:"2026-03-03"}};
  await open(card);
  assert.match(text(box), de ? /Abruf: 2026-03-03.*Aufnahme in realen Partien unbekannt/
                            : /Retrieved: 2026-03-03.*Live inclusion unknown/);
  detail = {observations:null, playgroup:{...atlas, live_inclusion_pct:0.01,
    drawn_to_played_pct:0.01, winrate_when_cast_pct:0.01, winrate_when_cast_n:10000,
    winrate_when_in_library_pct:0.02, winrate_when_in_library_n:10000,
    observed_winrate_gap_pp:-0.01, ci_95_lower_pp:-0.03, ci_95_upper_pp:0.01}};
  await open(card);
  assert.match(text(box), de ? /Aufnahme in realen Partien 0,01 %/ : /Live inclusion 0.01 %/);
  const atlasValues = () => {
    const rows = new Map(find(box, "tr").map(row => find(row, "td").map(text)));
    return [
      buildCopy("Median cast turn", "Median der Cast-Runde"),
      buildCopy("Drawn to played", "Gezogen bis gespielt"),
      buildCopy("Win rate when cast", "Siegrate beim Cast"),
      buildCopy("Win rate when in library", "Siegrate in der Bibliothek"),
      buildCopy("Observed win rate difference", "Beobachteter Unterschied der Siegrate"),
      buildCopy("95% confidence interval", "95-%-Konfidenzintervall"),
    ].map(label => rows.get(label));
  };
  assert.deepEqual(atlasValues(), de ? [
    unknown, "0,01 %", "0,01 % (n=10.000)", "0,02 % (n=10.000)", "\u22120,01 pp", "[\u22120,03 pp; +0,01 pp]",
  ] : [
    unknown, "0.01 %", "0.01 % (n=10,000)", "0.02 % (n=10,000)", "\u22120.01 pp", "[\u22120.03 pp; +0.01 pp]",
  ]);
  detail = {observations:null, playgroup:{...atlas, observed_winrate_gap_pp:-0,
    ci_95_lower_pp:-0, ci_95_upper_pp:0}};
  await open(card);
  const zero = de ? "0,0 pp" : "0.0 pp";
  assert.deepEqual(atlasValues().slice(-2), [zero, "[" + zero + "; " + zero + "]"]);
  detail = {observations:null, playgroup:{...atlas, observed_winrate_gap_pp:0.01, ci_95_lower_pp:-0.03}};
  await open(card);
  assert.deepEqual(atlasValues().slice(-2), [de ? "+0,01 pp" : "+0.01 pp", unknown]);
  for (const [invalid, median, gap, low, high] of [
    [-0.01, -1, -101, 2, 1], [100.01, NaN, 101, -5, Infinity], ["0", "0", "0", null, 2],
  ]) {
    detail = {playgroup:{median_cast_turn:median, drawn_to_played_pct:invalid,
      winrate_when_cast_pct:invalid, winrate_when_in_library_pct:invalid,
      observed_winrate_gap_pp:gap, ci_95_lower_pp:low, ci_95_upper_pp:high}};
    await open(card);
    assert.deepEqual(atlasValues(), Array(6).fill(unknown));
  }
  detail = {playgroup:{median_cast_turn:0, drawn_to_played_pct:100, winrate_when_cast_pct:0,
    winrate_when_cast_n:1, winrate_when_in_library_pct:100, winrate_when_in_library_n:1,
    observed_winrate_gap_pp:-100, ci_95_lower_pp:-100, ci_95_upper_pp:100}};
  await open(card);
  assert.deepEqual(atlasValues(), de ? [
    "T0,0", "100,0 %", "0,0 % (n=1)", "100,0 % (n=1)", "\u2212100,0 pp", "[\u2212100,0 pp; +100,0 pp]",
  ] : [
    "T0.0", "100.0 %", "0.0 % (n=1)", "100.0 % (n=1)", "\u2212100.0 pp", "[\u2212100.0 pp; +100.0 pp]",
  ]);
  detail = {playgroup:{winrate_when_cast_pct:10, winrate_when_cast_n:-1,
    winrate_when_in_library_pct:0, winrate_when_in_library_n:2.5}};
  await open(card);
  assert.deepEqual(atlasValues().slice(2, 4), [unknown, unknown]);
  detail = {playgroup:{winrate_when_cast_pct:0, winrate_when_cast_n:0}};
  await open(card);
  assert.equal(atlasValues()[2], unknown + " (n=0)");
  detail = {observations:[]};
  await open(card);
  assert.doesNotMatch(text(box), /shared|Playgroup|0\/40|EDHREC/);
  assert.match(text(box), de ? /unbekannt, nicht 0/ : /unknown, not zero/);
}
(async () => {await run(false); await run(true); console.log(JSON.stringify({locales:2}));})();
"""
    )
    assert result == {"locales": 2}


def test_usage_summary_never_passes_for_a_card_grade_or_invents_a_zero() -> None:
    result = _node_result(
        r"""
const assert = require("node:assert/strict");
const app = require("node:fs").readFileSync("app.js", "utf8");
const h = (tag, props, ...children) => ({tag, props, children});
const buildCopy = en => en, buildNum = String;
const card = {card_id:"C1"};
const state = {showTier:true, strength:{map:new Map()}};
const section = (start, end) => {
  const from = app.indexOf(start), to = app.indexOf(end, from);
  assert.ok(from >= 0 && to > from, `missing app.js section: ${start} to ${end}`);
  return app.slice(from, to);
};
const {mark, table, sort} = eval(
  section("const sortValue =", "function filtered(") +
  section("function usageIndex(", "// Count every active filter") +
  "({mark:tierMark,table:cell,sort:sortValue})"
);
for (const [tier, index, expected] of [
  ["S", 98, "98"], ["D", 0, "0"], ["U", 77, "Insufficient data"], ["N", null, "Not indexed"],
  ["A", false, "unknown"], ["A", null, "unknown"], ["A", 101, "unknown"],
  ["A", NaN, "unknown"], ["A", "45", "unknown"], ["?", 23, "unknown"]
]) {
  state.strength.map.set("C1", {tier, index});
  const valid = expected === "98" || expected === "0";
  const badge = mark(card, " corner");
  assert.equal(badge.props.class, "usage-mark corner");
  assert.equal(badge.children[0], valid ? "Usage " + expected : "Usage \u2013");
  assert.ok(badge.props.title.endsWith(": " + expected));
  assert.equal(table(card, "strength").children[0], expected);
  assert.equal(sort(card, "strength"), valid ? index : null);
}
state.showTier = false;
assert.equal(mark(card), null);
state.strength.map.clear();
assert.equal(table(card, "strength").children[0], "unknown");
console.log(JSON.stringify({ok:true}));
"""
    )
    assert result == {"ok": True}
