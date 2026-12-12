"""Unit and Node.js rendering tests for the Tierliste Rating v4.1 overhaul (Refs #2108)."""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from commander_lab.studio import (
    card_understanding_v4,
    number_contract,
    understanding_field_v4,
)

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _full_store() -> SimpleNamespace:
    rows = card_understanding_v4.load_cached()
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE card (card_id TEXT PRIMARY KEY, oracle_id TEXT, oracle_name TEXT, type_line TEXT)"
    )
    conn.executemany(
        "INSERT INTO card VALUES (?, ?, ?, ?)",
        [
            (f"c_{i:04d}", oid, r["card"], r["type_line"])
            for i, (oid, r) in enumerate(sorted(rows.items()))
        ],
    )
    return SimpleNamespace(connection=conn)


def _node(script: str, *, language: str = "en") -> dict[str, object]:
    source = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    locale_src = source[source.index("const tierIsGerman") : source.index("const COMMANDER")]
    prelude = f"""
const StudioZahl = require({json.dumps(str(STATIC / "zahl.js"))});
global.StudioZahl = StudioZahl;
global.StudioLocale = {{language: {json.dumps(language)}}};
{locale_src}
global.StudioUI = {{
  num: (v, d = 0) => Number(v).toFixed(d).replace('.', ','),
  numFlex: (v, d = 1) => Number(v).toFixed(d).replace(/(\\.\\d*?)0+$/, '$1').replace(/\\.$/, '').replace('.', ','),
  germanError: (e) => String(e),
}};
const V4 = require({json.dumps(str(STATIC / "tierliste_v4.js"))});
const h = (tag, props = {{}}, ...kids) => ({{
  tag, props: props || {{}}, kids: kids.flat().filter((x) => x !== null && x !== undefined),
  append(...more) {{ this.kids.push(...more.flat().filter((x) => x !== null && x !== undefined)); }},
}});
const text = (n) => !n ? '' : typeof n === 'string' || typeof n === 'number' ? String(n) : (n.kids || []).map(text).join('');
const hasCls = (n, cls) => !n || typeof n !== 'object' ? false :
  String(n.props.class || '').split(/\\s+/).includes(cls) || (n.kids || []).some((k) => hasCls(k, cls));
const findAll = (n, pred, out = []) => {{
  if (n && typeof n === 'object') {{
    if (pred(n)) out.push(n);
    (n.kids || []).forEach((k) => findAll(k, pred, out));
  }}
  return out;
}};
"""
    raw = subprocess.check_output(["node", "-e", prelude + script], text=True)
    data = json.loads(raw)
    assert isinstance(data, dict)
    return data


def test_stage2_overview_backend_loads_all_12_buckets_and_23_context_cards() -> None:
    store = _full_store()
    # Non-Chulane commander stays strictly hidden
    other = understanding_field_v4.stage2_overview_v4(
        store,
        "Tam, Observant Sequencer // Deep Sight",  # type: ignore[arg-type]
    )
    assert other["anzeigen"] is False and other["verfuegbar"] is False

    ov = understanding_field_v4.stage2_overview_v4(
        store,
        "Chulane, Teller of Tales",  # type: ignore[arg-type]
    )
    assert ov["anzeigen"] is True and ov["verfuegbar"] is True
    assert ov["klasse"] == number_contract.URTEIL
    assert "UNKNOWN" in str(ov["isolation_hinweis"])
    bws = ov["bws"]
    assert isinstance(bws, dict)
    assert bws["verfuegbar"] is True
    assert bws["n_buckets"] == 12
    assert bws["n_cards"] == 178
    assert bws["n_passes"] == 24
    assert bws["n_tuples"] == 354
    assert bws["n_implied_pairs"] == 1762
    assert bws["n_buckets_mit_split_half"] == 11
    assert 0.90 <= float(bws["mean_split_half_spearman"]) <= 1.0  # type: ignore[arg-type]

    # Every BWS card resolved to its store card_id
    for b in bws["buckets"]:  # type: ignore[union-attr]
        assert b["label"]
        for c in b["cards"]:
            assert str(c["card_id"]).startswith("c_")

    ctx = ov["context_addon"]
    assert isinstance(ctx, dict)
    assert ctx["verfuegbar"] is True
    assert ctx["n_cards"] == 23
    assert ctx["n_passes"] == 3
    cards_ctx = ctx["cards"]
    assert isinstance(cards_ctx, list)
    # Sorted by delta desc: Shimmer Dragon (+60) is first
    assert cards_ctx[0]["card"] == "Shimmer Dragon"
    assert cards_ctx[0]["delta_H_ctx_vs_standalone"] == 60.0
    assert str(cards_ctx[0]["card_id"]).startswith("c_")


def test_tierliste_v4_table_cells_hint_and_no_second_tier_scale() -> None:
    store = _full_store()
    all_ids = [
        str(r[0]) for r in store.connection.execute("SELECT card_id FROM card ORDER BY card_id")
    ]
    pool = understanding_field_v4.pool_understanding_v4(
        store,
        all_ids,
        "Chulane, Teller of Tales",  # type: ignore[arg-type]
    )
    assert pool is not None and pool["verfuegbar"] is True
    assert pool["n_bewertet"] == 922
    s2 = pool["schicht2_status"]
    assert isinstance(s2, dict)
    assert s2["bws_verfuegbar"] is True and s2["bws_n"] == 178 and s2["bws_n_buckets"] == 12
    assert s2["context_addon_verfuegbar"] is True and s2["context_addon_n"] == 23
    assert isinstance(s2["bws_mean_split_half_spearman"], float)

    by_name = {
        str(r[1]): str(r[0])
        for r in store.connection.execute("SELECT card_id, oracle_name FROM card")
    }
    pick_ids = {
        "offer": by_name["An Offer You Can't Refuse"],
        "shimmer": by_name["Shimmer Dragon"],
        "mantle": by_name["Spirit Mantle"],
        "farewell": by_name["Farewell"],
    }
    mini_field = {
        **pool,
        "zahlen": [
            z for z in pool["zahlen"] if any(z["id"].endswith(cid) for cid in pick_ids.values())
        ],  # type: ignore[union-attr]
        "karten": {cid: pool["karten"][cid] for cid in pick_ids.values()},  # type: ignore[index]
    }
    script = f"""
const field = {json.dumps(mini_field, ensure_ascii=False)};
const ids = {json.dumps(pick_ids)};
const figMap = StudioZahl.index(field.zahlen);
const lookup = (c) => figMap.get(V4.ID_PREFIX + c.card_id) || null;
const detailCols = V4.columns(h, field, lookup, {{ compact: false }});
const compactCols = V4.columns(h, field, lookup, {{ compact: true }});
const renderRow = (cid, cols) => cols.map((col) => text(col.cell({{ card_id: cid }})));
const hasTierBadge = (cid) => detailCols.some((col) => hasCls(col.cell({{ card_id: cid }}), 'tier-badge'));
const hint = V4.hintBanner(h, field, 'v4', () => {{}}, () => {{}});
const unrated = text(V4.cellPrimary(h, {{ card_id: 'missing' }}, field, null, {{ compact: false }}));
const prev = text(V4.previewLine(h, {{ card_id: ids.shimmer }}, field));
console.log(JSON.stringify({{
  nDetailCols: detailCols.length,
  nCompactCols: compactCols.length,
  detailHeads: detailCols.map((c) => text(c.head())),
  anySortBtn: detailCols.some((c) => hasCls(c.head(), 'th-sort')),
  offerDetail: renderRow(ids.offer, detailCols),
  offerCompact: renderRow(ids.offer, compactCols),
  shimmerDetail: renderRow(ids.shimmer, detailCols),
  mantleDetail: renderRow(ids.mantle, detailCols),
  farewellDetail: renderRow(ids.farewell, detailCols),
  anySecondTierBadge: Object.values(ids).some(hasTierBadge),
  hintTag: hint[0].tag,
  hintId: hint[0].props.id,
  hintText: text(hint[0]),
  unrated,
  prev,
  filterCtx: V4.matchesFilter({{}}, field.karten[ids.shimmer], 'has_context_addon', true),
  filterBenchOffer: V4.matchesFilter({{}}, field.karten[ids.offer], 'bws_bench', false),
  filterBenchInDeck: V4.matchesFilter({{}}, field.karten[ids.offer], 'bws_bench', true),
  filterWipe: V4.matchesFilter({{}}, field.karten[ids.farewell], 'board_wipe', true),
  filterFlagged: V4.matchesFilter({{}}, field.karten[ids.mantle], 'flagged', false),
  filterHighRisk: V4.matchesFilter({{}}, field.karten[ids.farewell], 'high_risk', true),
}}));
"""
    res = _node(script)
    assert res["nDetailCols"] == 3 and res["nCompactCols"] == 1
    assert res["anySortBtn"] is False  # NEVER sortable!
    assert res["anySecondTierBadge"] is False  # E15 Q1: NO second lettered tier scale!
    assert "80" in res["offerDetail"][0] and "±8" in res["offerDetail"][0]  # type: ignore[index]
    assert "Counterspells #1/11" in res["offerDetail"][2]  # type: ignore[index]
    assert "Slot #1/11" in res["offerCompact"][0]  # type: ignore[index]
    assert "Clue 75 (+60)" in res["shimmerDetail"][2]  # type: ignore[index]
    assert "Arbitration: 2/3" in res["mantleDetail"][0]  # type: ignore[index]
    assert "Board wipes" in res["farewellDetail"][0]  # type: ignore[index]
    assert "65 · High" in res["farewellDetail"][1]  # type: ignore[index]
    assert res["hintTag"] == "details" and res["hintId"] == "understanding-v4-hint"
    assert "Noise threshold 10 pts." in str(res["hintText"])
    assert "UNKNOWN" in str(res["hintText"])
    assert "922 of 922" in str(res["hintText"])
    assert "Bracket 3 · 4 players (raters' assumption)" in str(res["hintText"])
    assert "unbekannt" in str(res["unrated"]) and "0" not in str(res["unrated"])
    assert "Clue package 75 (+60)" in str(res["prev"])
    assert res["filterCtx"] is True
    assert res["filterBenchOffer"] is True and res["filterBenchInDeck"] is False
    assert (
        res["filterWipe"] is True and res["filterFlagged"] is True and res["filterHighRisk"] is True
    )


def test_tierliste_v4_stage2_panel_renders_bws_and_context_tabs() -> None:
    store = _full_store()
    ov = understanding_field_v4.stage2_overview_v4(
        store,
        "Chulane, Teller of Tales",  # type: ignore[arg-type]
    )
    script = f"""
const ov = {json.dumps(ov, ensure_ascii=False)};
const bwsAll = V4.stage2Panel(h, ov, {{ subtab: 'bws', bucket: 'all', scope: 'all' }});
const bwsCounterBench = V4.stage2Panel(h, ov, {{ subtab: 'bws', bucket: 'counterspell', scope: 'bench' }});
const emptyDraft = new Map();
const emptyDeck = V4.stage2Panel(h, ov, {{ bucket: 'counterspell', scope: 'deck', deckCards: emptyDraft }});
const emptyBench = V4.stage2Panel(h, ov, {{ bucket: 'counterspell', scope: 'bench', deckCards: emptyDraft }});
const emptyContext = V4.stage2Panel(h, ov, {{ subtab: 'context', scope: 'deck', deckCards: emptyDraft }});
const ctxAll = V4.stage2Panel(h, ov, {{ subtab: 'context', scope: 'all' }});
const hidden = V4.stage2Panel(h, {{ anzeigen: false, grund: 'nur Chulane' }});
const bucketSections = findAll(bwsAll, (n) => n.tag === 'section' && n.props['data-bucket']);
const counterRows = findAll(bwsCounterBench, (n) => n.tag === 'tr').slice(1);
const ctxRows = findAll(ctxAll, (n) => n.tag === 'tr').slice(1);
console.log(JSON.stringify({{
  nSections: bucketSections.length,
  bwsText: text(bwsAll).slice(0, 800),
  counterBenchCount: counterRows.length,
  emptyDeckRows: findAll(emptyDeck, (n) => n.tag === "tr").length,
  emptyBenchRows: findAll(emptyBench, (n) => n.tag === "tr").length - 1,
  emptyContextRows: findAll(emptyContext, (n) => n.tag === "tr").length,
  counterBenchText: text(bwsCounterBench),
  ctxRowCount: ctxRows.length,
  ctxFirstRow: text(ctxRows[0]),
  hiddenText: text(hidden),
}}));
"""
    res = _node(script)
    assert res["nSections"] == 12
    assert "UNKNOWN" in str(res["bwsText"])
    assert "178" in str(res["bwsText"]) and "354" in str(res["bwsText"])
    assert res["emptyDeckRows"] == 0
    assert res["emptyBenchRows"] == 11
    assert res["emptyContextRows"] == 0
    assert int(res["counterBenchCount"]) == 8  # 11 counterspells minus 3 in active deck
    assert "An Offer You Can't Refuse" in str(res["counterBenchText"])
    assert "Split-Half \u03c1 = 0,909" in str(res["counterBenchText"])
    assert res["ctxRowCount"] == 23
    assert "Shimmer Dragon" in str(res["ctxFirstRow"]) and "+60" in str(res["ctxFirstRow"])
    assert "nur Chulane" in str(res["hiddenText"])


def test_tierliste_html_and_css_wiring_and_no_sort_key_for_v4() -> None:
    html = (STATIC / "tierliste.html").read_text(encoding="utf-8")
    js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    v4_js = (STATIC / "tierliste_v4.js").read_text(encoding="utf-8")
    css = (STATIC / "tierliste.css").read_text(encoding="utf-8")
    assert html.index('<script src="zahl.js">') < html.index('<script src="tierliste_v4.js">')
    assert html.index('<script src="tierliste_v4.js">') < html.index('<script src="tierliste.js">')
    # E15 Q1: main tier list carries no judgement filter, sort key, or second tier letter.
    assert 'id="v4-filter-slot"' not in html
    f_start = js.index("// ---------- filters and sorting")
    f_block = js[f_start : js.index("// The filters that are on, in words", f_start)]
    assert "understanding" not in f_block
    # Preserve literal v2.1 modal guard checked by test_studio_tierliste_wp6.py.
    assert "if (understandingShown()) StudioKartenverstaendnis.fill(" in js
    # Stage-2 fetch guards "error" to prevent infinite render/retry loops.
    assert 'u.stage2Status === "error"' in js
    # Zero inline styles in tierliste_v4.js; quantized 2%-step classes present in CSS.
    assert not re.search(r"\bstyle\s*:", v4_js)
    assert ".bws-l-0{left:0%}" in css and ".bws-w-100{width:100%}" in css
    assert "#0d131d" not in css and "#182132" not in css
    sorts = js[js.index("const SORTS = [") : js.index("];", js.index("const SORTS = ["))]
    keys = re.findall(r'^\s*\["([^"]+)",', sorts, flags=re.MULTILINE)
    for k in keys:
        assert not any(
            tok in k.lower() for tok in ("v4", "bws", "h_hol", "n_risk", "understanding", "urteil")
        ), k


def test_stage2_panel_keyboard_a11y_and_manual_retry() -> None:
    script = """
let retried = 0;
const errPanel = V4.stage2Panel(h, { verfuegbar: false, anzeigen: true, grund: "Netzwerkfehler" }, {
  onRetry: () => { retried += 1; },
});
const retryBtns = findAll(errPanel, (n) => n.tag === "button" && text(n).includes("Retry"));
if (retryBtns.length) retryBtns[0].props.onclick();

let opened = null;
const poolMap = new Map([["c1", { card_id: "c1", name: "Sol Ring" }]]);
const okPanel = V4.stage2Panel(h, {
  verfuegbar: true,
  anzeigen: true,
  bws: {
    n_buckets: 1, n_cards: 1, n_tuples: 1, n_passes: 2, n_implied_pairs: 1,
    n_buckets_mit_split_half: 0, mean_split_half_spearman: null,
    buckets: [{
      bucket: "mana_rock", label: "Mana-Rocks", n_cards: 1, n_tuples: 1, n_implied_pairs: 1,
      split_half_spearman: null,
      cards: [{ card_id: "c1", card: "Sol Ring", slot_rank: 1, H_hol: 95, G_ref: 92, bt_anchored: 95, bt_ci95: [90, 99], bws_count_score: 1.0, best: 2, worst: 0, appearances: 2 }],
    }],
  },
  context_addon: { n_cards: 0, n_passes: 0, cards: [] },
}, {
  poolMap,
  onOpenCard: (c) => { opened = c.card_id; },
});
const nameTds = findAll(okPanel, (n) => n.tag === "td" && n.props.class === "name");
let prevented = false;
nameTds[0].props.onkeydown({ key: "Enter", preventDefault: () => { prevented = true; } });
const spans = findAll(okPanel, (n) => n.tag === "span" && String(n.props.class || "").includes("bws-ci-span"));
console.log(JSON.stringify({
  retryCount: retryBtns.length,
  retried,
  role: nameTds[0].props.role,
  opened,
  prevented,
  ciClass: spans[0].props.class,
}));
"""
    res = _node(script)
    assert res["retryCount"] == 1 and res["retried"] == 1
    assert res["role"] == "button" and res["opened"] == "c1" and res["prevented"] is True
    assert "bws-l-90" in str(res["ciClass"]) and "bws-w-" in str(res["ciClass"])


def test_stage2_overview_v4_fails_closed_on_malformed_json() -> None:
    store = _full_store()
    try:
        out = understanding_field_v4.stage2_overview_v4(
            store,  # type: ignore[arg-type]
            "Chulane, Teller of Tales",
            bws_doc={
                "schema": "rating-v4-stage2-bws-fit-1",
                "buckets": {
                    "mana_rock": {
                        "n_cards": True,  # bool rejected as int
                        "cards": [{"card": "Missing Oracle"}],
                    }
                },
            },
            ctx_doc={
                "schema": "rating-v4-stage2-context-summary-1",
                "n_passes": "bad",
                "cards": {"o1": {"delta_H_ctx_vs_standalone": "oops", "H_ctx_median": 50}},
            },
        )
        assert out["anzeigen"] is True
        assert out["verfuegbar"] is False
        bws_out = out["bws"]
        ctx_out = out["context_addon"]
        assert isinstance(bws_out, dict) and bws_out["verfuegbar"] is False and bws_out["fehler"]
        assert isinstance(ctx_out, dict) and ctx_out["verfuegbar"] is False and ctx_out["fehler"]
    finally:
        store.connection.close()


def test_queued_tierlist_card_edits_keep_their_original_draft() -> None:
    source = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    handlers = source[source.index("let deckQueue") : source.index("function markButtons")]
    result = _node(
        handlers
        + """
let branch = 'E1';
const state = { deckCards: new Map(), deckLoaded: true, deckLoadTicket: 1 };
const $ = id => ({ value: id === 'deck-select' ? 'chulane' : branch });
const paths = [];
let unblock;
const wait = new Promise(resolve => { unblock = resolve; });
const api = async path => {
  paths.push(path);
  if (paths.length === 1) await wait;
  return { quantity: 1, deck_cards: 100 };
};
const fail = error => { throw error; };
const toast = () => {};
const render = () => {};
const nf = String;
(async () => {
  const first = changeDeck({ card_id: 'a' }, 1);
  const second = changeDeck({ card_id: 'b' }, 1);
  await Promise.resolve();
  branch = 'E2';
  state.deckLoadTicket++;
  state.deckCards = new Map([['existing', 1]]);
  unblock();
  await Promise.all([first, second]);
  console.log(JSON.stringify({ paths, cards: [...state.deckCards.keys()] }));
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    )
    assert result == {
        "paths": ["/api/decks/chulane/branches/E1/draft/card"] * 2,
        "cards": ["existing"],
    }


def test_tierlist_stale_buttons_and_refresh_do_not_redirect_or_block_writes() -> None:
    source = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    handlers = (
        source[source.index("async function loadDeck()") : source.index("// The target deck")]
        + source[source.index("let deckQueue") : source.index("function fillBranches")]
    )
    result = _node(
        "(() => {\n"
        + handlers
        + """
let branch = 'E1';
const picks = b => [{branch: b, revision_id: b}];
const state = {
  deckCards: new Map([['old', 1]]), deckLoaded: true, deckLoadTicket: 0,
  decks: [{deck_id:'chulane', branches:[...picks('E1'), ...picks('E2')]}],
  marks: new Map(), pool: new Map(),
};
for (const id of ['old','new','side']) state.pool.set(id, {});
const $ = id => ({ value: id === 'deck-select' ? 'chulane' : branch });
const h = (tag, props) => props;
const StudioUI = {remember() {}};
const COMMANDER = 'Chulane, Teller of Tales';
const calls = [];
const pending = [];
const api = (path, body) => {
  if (path.includes('/revisions/')) return Promise.resolve({cards: [], roles: {}});
  if (!body) return new Promise(resolve => pending.push(resolve));
  calls.push([path.split('/')[5], body.card_id, body.delta]);
  if (body.card_id === 'new') return new Promise(resolve => { releaseWrite = resolve; });
  return Promise.resolve({ quantity: 1, deck_cards: 99 });
};
let releaseWrite;
const fail = error => { throw error; };
const toast = () => {};
const render = () => {};
const nf = String;
const tick = () => new Promise(resolve => setImmediate(resolve));
const latest = () => pending.pop();
(async () => {
  const write = changeDeck({ card_id:'new', available:1 }, 1);
  const oldButton = markButtons({card_id:'old', available:1})[1];
  await tick();
  branch = 'E2';
  const firstB = loadDeck();
  void oldButton.onclick(); // old visible "remove" while the new deck is still loading
  latest()({draft: {cards: [{card_id:'old', quantity:1}]}});
  await firstB;
  branch = 'E1';
  const freshA = loadDeck();
  latest()({draft: {cards: []}});
  await freshA;
  releaseWrite({quantity:1, deck_cards:99});
  await tick();
  const olderRefresh = latest();
  branch = 'E2';
  const secondB = loadDeck();
  latest()({draft: {cards: [{card_id:'old', quantity:1}]}});
  await secondB;
  const side = changeDeck({ card_id:'side', available:1 }, 1);
  await tick();
  const beforeObsoleteRefresh = calls.map(entry => entry.slice());
  olderRefresh({draft: {cards: [{card_id:'new', quantity:1}]}});
  await Promise.all([write, side]);
  console.log(JSON.stringify({beforeObsoleteRefresh, calls, cards:[...state.deckCards.keys()]}));
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        + "\n})();"
    )
    expected = [["E1", "new", 1], ["E2", "side", 1]]
    assert result == {
        "beforeObsoleteRefresh": expected,
        "calls": expected,
        "cards": ["old", "side"],
    }


@pytest.mark.parametrize(("language", "label"), [("en", "✓ In deck"), ("de", "✓ im Deck")])
def test_tierlist_open_card_deck_action_refreshes_after_draft_load(
    language: str, label: str
) -> None:
    source = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    result = _node(
        "(() => {\n"
        + source[source.index("let deckQueue") : source.index("function fillBranches")]
        + source[
            source.index("function trackModalDeckAction(") : source.index(
                "// ---------- deck universe ----------"
            )
        ]
        + """
const state = {
  deckLoaded: false, deckLoadTicket: 1, modalTicket: 7, decks: [{}],
  deckCards: new Map(), marks: new Map(), pool: new Map([['a',{}]]),
};
const doc = {activeElement: null};
const document = doc;
const h = (tag, props, text) => ({
  ...props, text, isConnected: true,
  replaceWith(next) { this.isConnected = false; current = next; },
  focus() { doc.activeElement = this; },
});
const close = {focus() { doc.activeElement = close; }};
const modal = {hidden:false};
const $ = id => id === 'modal' ? modal : close;
const nf = String;
const card = {name:'Card A',card_id:'a',available:1};
let current = markButtons(card)[1];
trackModalDeckAction(card, current, 7);
const wasDisabled = current.disabled;
state.deckLoaded = true;
state.deckCards.set('a', 1);
state.refreshModalDeckAction();
const isEnabled = !current.disabled;
const text = current.text;
current.focus();
state.deckLoaded = false;
state.deckCards.clear();
state.refreshModalDeckAction();
const focusFallback = doc.activeElement === close;
const beforeObsolete = current;
state.modalTicket++;
state.refreshModalDeckAction();
console.log(JSON.stringify({wasDisabled, isEnabled, text, focusFallback, obsoleteIgnored: beforeObsolete === current}));
"""
        + "\n})();",
        language=language,
    )
    assert result == {
        "wasDisabled": True,
        "isEnabled": True,
        "text": label,
        "focusFallback": True,
        "obsoleteIgnored": True,
    }


@pytest.mark.parametrize(
    ("language", "loading", "failed", "retry"),
    [
        ("en", "Loading draft…", "Draft could not be loaded.", "Retry draft"),
        (
            "de",
            "Entwurf wird geladen…",
            "Entwurf konnte nicht geladen werden.",
            "Entwurf erneut laden",
        ),
    ],
)
def test_tierlist_draft_reload_keeps_scroll_and_does_not_report_unknown_as_empty(
    language: str, loading: str, failed: str, retry: str
) -> None:
    source = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    lifecycle = (
        source[
            source.index("const DRAFT_LOADING") : source.index("// ---------- notice ----------")
        ]
        + source[source.index("async function loadDeck()") : source.index("// The target deck")]
    )
    result = _node(
        "(() => {\n"
        + lifecycle
        + """
const state = {
  data: {}, view: 'deck', deckLoaded: true, deckLoadTicket: 0,
  deckCards: new Map([['old', 1]]),
  decks: [{deck_id:'chulane', branches:['E1','E2'].map(branch => ({branch, revision_id:branch}))}],
};
let branch = 'E1';
const attributes = new Map(), children = [];
const body = {
  style:{}, scrollTop:500, scrollLeft:45,
  replaceChildren() { children.length = 0; this.scrollTop = 0; this.scrollLeft = 0; },
  append(...els) { children.push(...els); },
  setAttribute(k,v) { attributes.set(k,v); }, removeAttribute(k) { attributes.delete(k); },
};
const count = {textContent:'2 Deckkarten'};
const defaultEl = {classList:{toggle(){}}};
const $ = id => ({'pool-body':body,count,'deck-select':{value:'chulane'},'branch-select':{value:branch}}[id] || defaultEl);
const renderNotice = () => {}, hideRowPreview = () => {}, hiddenSortNote = () => '';
const visibleCards = () => [...state.deckCards.keys()];
const countLine = n => String(n);
const emptyState = () => 'empty', activeUnderstandingHint = () => [], cardsTable = cards => cards;
const h = (tag, props, ...kids) => ({tag,props,kids});
const COMMANDER = 'Chulane, Teller of Tales', StudioUI = {remember(){}};
const pending = [];
const api = path => path.includes('/revisions/') ? Promise.resolve({cards:[], roles:{}}) :
  new Promise((resolve,reject) => pending.push({resolve,reject}));
const read = id => ({draft:{cards:[{card_id:id,quantity:1}]}});
const view = () => [body.scrollTop, body.scrollLeft, body.style.visibility, count.textContent, attributes.get('aria-busy') || null];
(async () => {
  const obsolete = loadDeck();
  branch = 'E2';
  const next = loadDeck();
  const during = view();
  pending[0].reject(new Error('obsolete draft error'));
  await obsolete;
  const afterObsolete = view();
  pending[1].resolve(read('second'));
  await next;
  const after = view();
  const fails = loadDeck().then(() => false, () => true);
  pending[2].reject(new Error('current draft error'));
  const caught = await fails;
  const failure = [view(), caught, children[0].kids[0].kids[0], state.deckLoaded];
  console.log(JSON.stringify({during, afterObsolete, after, failure}));
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
        + "\n})();",
        language=language,
    )

    pending_view = [500, 45, "hidden", loading, "true"]
    assert result == {
        "during": pending_view,
        "afterObsolete": pending_view,
        "after": [500, 45, "", "1", None],
        "failure": [[0, 0, "", failed, None], True, retry, False],
    }
