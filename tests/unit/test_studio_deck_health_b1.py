"""Unit and static-contract tests for the Bold-UX B1 deck health strip in deckhud.js.

The strip condenses figures the Numbers, Build plan and Facts tabs already
publish. The pure view functions are checked against the backend definitions they mirror
(builder.deck_shape for pips/sources, deck_roles for role tags, deck_facts for Game Changers):
front cost only, hybrid symbols count for each of their colours, sources are filtered to
the commander's colour identity with colourless always counted, and the game_changer
flag is counted as the payload publishes it: 1/true count, 0/false are a published "no",
null (the card data publishes no flag) is unknown, never "no Game Changer".
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static"


def _node_json(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run(
        [node, "-e", script],
        capture_output=True,
        text=True,
        check=True,
        cwd=STATIC,
    )
    return json.loads(done.stdout)


FIXTURE = """
const H = require('./deckhud.js');
const commander = { card_id: 'cmd', name: 'Cmdr', group: 'Creature', mana_value: 4,
  mana_cost: '{2}{G}{U}', colors: 'GU', produced_mana: '', game_changer: true, roles: [] };
const cards = [
  { card_id: 'forest', name: 'Forest', group: 'Land', mana_value: 0, mana_cost: '',
    produced_mana: 'G', game_changer: false, roles: [] },
  { card_id: 'elf', name: 'Elf', group: 'Creature', mana_value: 1, mana_cost: '{G}',
    produced_mana: 'G', game_changer: false, roles: ['ramp', 'mana_dork'] },
  { card_id: 'rock', name: 'Rock', group: 'Artifact', mana_value: 2, mana_cost: '{2}',
    produced_mana: 'C', game_changer: true, roles: ['ramp', 'mana_rock'] },
  { card_id: 'off', name: 'Off Producer', group: 'Creature', mana_value: 3,
    mana_cost: '{1}{R}{R}', produced_mana: 'R', game_changer: false, roles: ['removal'] },
  { card_id: 'dfc', name: 'Dfc', group: 'Sorcery', mana_value: 2,
    mana_cost: '{G/U}{W/P} // {3}{B}', produced_mana: '', game_changer: false,
    roles: ['card_draw'] },
  { card_id: 'mystery', name: 'Mystery', group: 'Instant', mana_value: 1, mana_cost: '{U}',
    produced_mana: '', game_changer: null, roles: ['counterspell'] },
  { card_id: 'gone', name: 'Not In Deck', group: 'Creature', mana_value: 5,
    mana_cost: '{5}', produced_mana: '', game_changer: true, roles: ['board_wipe'] },
];
const qty = { forest: 10, elf: 4, rock: 1, off: 2, dfc: 1, mystery: 1, gone: 0 };
const qtyOf = (id) => qty[id] || 0;
"""


def test_health_summary_mirrors_backend_counts() -> None:
    script = (
        FIXTURE
        + """
const hs = H.healthSummary(cards, qtyOf, ['G', 'U'], [commander]);
const plain = H.summarize(cards, qtyOf);
console.log(JSON.stringify({ hs, plain }));
"""
    )
    data = _node_json(script)
    assert isinstance(data, dict)
    hs = data["hs"]
    assert hs["total"] == 19
    assert hs["lands"] == 10
    assert hs["nonLands"] == 9
    # Curve and average agree with the cockpit summary of the same list.
    assert hs["curve"] == data["plain"]["curve"] == [0, 5, 2, 2, 0, 0, 0, 0]
    assert hs["avgMv"] == pytest.approx(data["plain"]["avgMv"])
    # Demand pips: non-lands, front cost only (the DFC back face {B} never counts),
    # a hybrid symbol counts for each of its colours, {2} counts nothing.
    assert hs["pips"] == {"W": 1, "U": 2, "B": 0, "R": 4, "G": 5}
    assert {k: data["plain"]["pips"][k] for k in hs["pips"]} == hs["pips"]
    # Sources: every main card (lands and other producers), filtered to the commander
    # identity GU; the red producer is out of identity, colourless always counts.
    assert hs["sources"] == {"W": 0, "U": 0, "B": 0, "R": 0, "G": 14, "C": 1}
    # Role tags count every main card carrying them (deck_roles semantics); the
    # zero-quantity card contributes nothing.
    assert hs["roles"]["ramp"] == 5
    assert hs["roles"]["removal"] == 2
    assert hs["roles"]["card_draw"] == 1
    assert "board_wipe" not in hs["roles"]
    # Game Changers include the commander; a null flag (the payload form of a card
    # the public data does not mark) is unknown, never "no".
    assert hs["gameChangers"] == {"count": 2, "unknown": 1, "of": 20}


def test_summarize_and_health_summary_agree_on_dfc_front_face_and_land_pips() -> None:
    """R4-20: summarize and healthSummary share one pip calculation (front face only, non-lands)."""
    script = """
const H = require('./deckhud.js');
const cards = [
  { card_id: 'dfc', name: 'Modal DFC', group: 'Sorcery', mana_value: 2,
    mana_cost: '{G/U}{W/P} // {3}{B}{B}', produced_mana: '', roles: [] },
  { card_id: 'land_cost', name: 'Synthetic Land', group: 'Land', mana_value: 0,
    mana_cost: '{G}', produced_mana: 'G', roles: [] },
];
const plain = H.summarize(cards, () => 1);
const hs = H.healthSummary(cards, () => 1, ['W', 'U', 'G'], []);
console.log(JSON.stringify({ plainPips: plain.pips, healthPips: hs.pips }));
"""
    data = _node_json(script)
    assert isinstance(data, dict)
    assert data["healthPips"] == {"W": 1, "U": 1, "B": 0, "R": 0, "G": 1}
    assert data["plainPips"] == {"W": 1, "U": 1, "B": 0, "R": 0, "G": 1, "C": 0}


def test_health_game_changer_payload_forms() -> None:
    """Every form the payload can carry: 1 and true count, 0 and false are a published
    "no" (never unknown), null and a missing field are unknown — deck_facts semantics."""
    script = """
const H = require('./deckhud.js');
const bare = (id, flag) => ({ card_id: id, name: id, group: 'Creature',
  mana_value: 1, mana_cost: '{G}', produced_mana: '', roles: [],
  ...(flag === 'missing' ? {} : { game_changer: flag }) });
const cards = [bare('one', 1), bare('zero', 0), bare('null', null),
  bare('true', true), bare('false', false), bare('missing', 'missing')];
const hs = H.healthSummary(cards, () => 1, [], []);
console.log(JSON.stringify(hs.gameChangers));
"""
    gc = _node_json(script)
    assert gc == {"count": 2, "unknown": 2, "of": 6}


def test_health_summary_without_identity_counts_every_source() -> None:
    script = (
        FIXTURE
        + """
const hs = H.healthSummary(cards, qtyOf, [], []);
console.log(JSON.stringify(hs));
"""
    )
    hs = _node_json(script)
    assert isinstance(hs, dict)
    # No commander identity known: builder.shape applies no filter either.
    assert hs["sources"]["R"] == 2
    assert hs["sources"]["G"] == 14
    # Without commander cards the Game Changer denominator is the main list alone.
    assert hs["gameChangers"] == {"count": 1, "unknown": 1, "of": 19}


def test_health_summary_empty_list_is_zero_and_unknown_not_invented() -> None:
    script = """
const H = require('./deckhud.js');
const hs = H.healthSummary([], () => 0, ['G'], []);
console.log(JSON.stringify(hs));
"""
    hs = _node_json(script)
    assert isinstance(hs, dict)
    assert hs["total"] == 0
    assert hs["avgMv"] is None
    assert hs["curve"] == [0] * 8
    assert hs["pips"] == {"W": 0, "U": 0, "B": 0, "R": 0, "G": 0}
    assert hs["gameChangers"] == {"count": 0, "unknown": 0, "of": 0}


def test_health_bands_pick_the_active_cohort_row() -> None:
    script = """
const H = require('./deckhud.js');
const state = { cohort: 'all', shapes: [
  { cohort: 'tuned', decks: 5, decks_counted: 5, lands: { median: 36, p25: 35, p75: 37 } },
  { cohort: 'all', decks: 130, decks_counted: 123,
    lands: { median: 38, p25: 36, p75: 40 },
    roles: { ramp: { median: 10, p25: 8, p75: 13 }, removal: { median: 6, p25: 4 } } },
] };
const bands = H.healthBands(state);
const missing = H.healthBands({ cohort: 'nope', shapes: state.shapes });
const unloaded = H.healthBands({ cohort: 'all', shapes: null });
console.log(JSON.stringify({ bands, missing, unloaded }));
"""
    data = _node_json(script)
    assert isinstance(data, dict)
    bands = data["bands"]
    assert bands["cohort"] == "all"
    assert bands["decks"] == 130
    assert bands["decksCounted"] == 123
    assert bands["lands"] == {"median": 38, "p25": 36, "p75": 40}
    assert bands["roles"]["ramp"] == {"median": 10, "p25": 8, "p75": 13}
    # An incomplete span (no p75) is no band at all: unknown, never half-shown.
    assert bands["roles"]["removal"] is None
    assert bands["roles"]["card_draw"] is None
    assert data["missing"] is None
    assert data["unloaded"] is None


def test_health_role_rows_share_one_scale() -> None:
    script = (
        FIXTURE
        + """
const hs = H.healthSummary(cards, qtyOf, ['G', 'U'], [commander]);
const bands = { roles: { ramp: { median: 10, p25: 8, p75: 13 },
  card_draw: null, removal: null, board_wipe: null } };
const rows = H.healthRoleRows(hs, bands);
const noBands = H.healthRoleRows(hs, null);
const empty = H.healthRoleRows(H.healthSummary([], () => 0, [], []), null);
console.log(JSON.stringify({ rows, noBands, empty }));
"""
    )
    data = _node_json(script)
    assert isinstance(data, dict)
    rows = {row["role"]: row for row in data["rows"]}
    # Shared scale: the largest band edge (ramp p75 = 13) scales every row.
    assert rows["ramp"]["count"] == 5
    assert rows["ramp"]["fillPct"] == round(100 * 5 / 13)
    assert rows["ramp"]["bandLeftPct"] == round(100 * 8 / 13)
    assert rows["ramp"]["bandWidthPct"] == round(100 * 13 / 13) - round(100 * 8 / 13)
    # Without a band the row still uses the shared scale, never its own maximum.
    assert rows["card_draw"]["fillPct"] == round(100 * 1 / 13)
    assert rows["card_draw"]["bandLeftPct"] is None
    assert rows["board_wipe"]["count"] == 0
    assert rows["board_wipe"]["fillPct"] == 0
    no_bands = {row["role"]: row for row in data["noBands"]}
    assert no_bands["ramp"]["fillPct"] == 100  # scale is the largest count itself
    assert no_bands["removal"]["fillPct"] == round(100 * 2 / 5)
    empty = {row["role"]: row for row in data["empty"]}
    assert all(row["fillPct"] == 0 for row in empty.values())


def test_health_combo_facts_unknown_without_a_stored_list() -> None:
    script = """
const H = require('./deckhud.js');
const none = H.healthComboFacts({ combos: null });
const unlisted = H.healthComboFacts({ combos: { listed: 0, complete: [], one_missing: [] } });
const known = H.healthComboFacts({ combos: { listed: 12, complete: [{}, {}], one_missing: [{}] } });
console.log(JSON.stringify({ none, unlisted, known }));
"""
    data = _node_json(script)
    assert isinstance(data, dict)
    assert data["none"] is None
    assert data["unlisted"] is None
    assert data["known"] == {"listed": 12, "complete": 2, "oneMissing": 1}


def test_health_strip_renders_condensed_texts_and_unknowns() -> None:
    script = (
        FIXTURE
        + """
function fakeEl(tag, props, ...children) {
  const el = { tag, props: props || {}, children: [],
    style: { setProperty(k, v) { this[k] = v; } },
    append(...kids) { this.children.push(...kids); } };
  for (const child of children.flat(9)) {
    if (child !== null && child !== undefined && child !== false) el.children.push(child);
  }
  return el;
}
function texts(node, out) {
  if (typeof node === 'string') { out.push(node); return out; }
  if (node && Array.isArray(node.children)) for (const c of node.children) texts(c, out);
  return out;
}
const state = { commanderIds: ['cmd'], byId: new Map([['cmd', commander]]),
  cohort: 'all', combos: { listed: 12, complete: [{}, {}], one_missing: [{}] },
  shapes: [{ cohort: 'all', decks: 130, decks_counted: 123,
    lands: { median: 38, p25: 36, p75: 40 },
    roles: { ramp: { median: 10, p25: 8, p75: 13 } } }] };
const deps = { h: fakeEl, state, deckCards: () => cards, qty: qtyOf };
const withBands = texts(H.renderHealth(deps), []).join('|');
const bareState = { commanderIds: [], byId: new Map(), cohort: 'all', combos: null, shapes: null };
const bare = texts(H.renderHealth({ ...deps, state: bareState }), []).join('|');
console.log(JSON.stringify({ withBands, bare }));
"""
    )
    data = _node_json(script)
    assert isinstance(data, dict)
    text = data["withBands"]
    assert "Deck health" in text
    assert "no score" in text
    assert "10 lands · cohort median 38 (middle half 36\u201340) · n = 123 decks counted" in text
    assert "Game Changers: 2 of 20 (+1 unknown)" in text
    assert "Combos: 2 of 12 listed complete · 1 missing one card" in text
    assert "band 8\u201313" in text
    # The role bands name their comparison group and its counted decks visibly.
    assert "Bands: cohort all \u00b7 n = 123 decks counted" in text
    bare = data["bare"]
    # Without comparison data and without a combo list the strip says so, in words.
    assert "comparison unknown" in bare
    assert "band unknown" in bare
    assert "Bands: cohort" not in bare
    assert "Combos: unknown (no combo list stored)" in bare


def test_health_strip_is_wired_into_the_hud_and_scoped() -> None:
    hud = (STATIC / "deckhud.js").read_text(encoding="utf-8")
    assert "renderHealth(deps)" in hud
    assert "healthSummary, healthBands, healthRoleRows, healthComboFacts, renderHealth" in hud
    # The workbench guard pins this export tail; it must stay contiguous.
    assert "setActionProvider, open: openPalette, close: closePalette" in hud
    build_css = (STATIC / "build.css").read_text(encoding="utf-8")
    for cls in (
        "hud-health",
        "hud-health-grid",
        "hud-health-cell",
        "hud-health-band",
        "hud-health-fill",
    ):
        assert f"body.build-studio .{cls}" in build_css, cls
    workbench_css = (STATIC / "workbench.css").read_text(encoding="utf-8")
    assert "wb-mode-analyze #deck-hud .hud-health" in workbench_css


def test_pool_payload_game_changer_keeps_the_published_flag(tmp_path: Path) -> None:
    """The pool payload carries the flag as the card data publishes it, for collection
    cards and Zukauf cards alike: marked is True, a published "no" is False, and NULL
    stays None (unknown) — a workbook-only card without public data is unknown, never
    a flattened "no". The documented PoolAnswer model describes the payload, null
    included."""
    from commander_lab.studio import builder
    from commander_lab.studio.store import StudioStore
    from tests.unit import studio_answer_models as answer_models
    from tests.unit.test_studio_builder import _fill, _insert_scryfall

    store = StudioStore.open(tmp_path / "studio")
    _fill(store, tmp_path)
    db = store.connection
    db.execute("UPDATE scryfall_card SET game_changer = 1 WHERE name = 'Forest'")
    db.execute("UPDATE scryfall_card SET game_changer = 0 WHERE name = 'Filler 01'")
    # 'Filler 02' keeps its NULL: the public file publishes no flag for it.
    # A workbook-only card: in the collection, without any public card data row.
    source_id = str(db.execute("SELECT source_id FROM card LIMIT 1").fetchone()[0])
    db.execute(
        "INSERT INTO card(card_id, oracle_name, oracle_id, color_identity, mana_cost, "
        "mana_value, type_line, oracle_text, is_basic_land, commander_legal, source_id) "
        "VALUES ('card:project:workbook-only', 'Workbook Only Card', "
        "'oracle-workbook-only', 'G', '{G}', 1.0, 'Creature — Bear', '', 0, 1, ?)",
        (source_id,),
    )
    db.execute(
        "INSERT INTO inventory(card_id, observed, owned_lower_bound, reserved, "
        "available_lower_bound, quantity_exact, source_id) "
        "VALUES ('card:project:workbook-only', 1, 1, 0, 1, 1, ?)",
        (source_id,),
    )
    # Zukauf candidates (public data only, not in the collection); planeswalkers are
    # always selected. One marked, one without a published flag (NULL).
    _insert_scryfall(
        store,
        oracle_id="oracle-gc-walker",
        name="Marked Walker",
        colors="G",
        type_line="Legendary Planeswalker — Test",
    )
    db.execute("UPDATE scryfall_card SET game_changer = 1 WHERE oracle_id = 'oracle-gc-walker'")
    _insert_scryfall(
        store,
        oracle_id="oracle-null-walker",
        name="Unmarked Walker",
        colors="G",
        type_line="Legendary Planeswalker — Test",
    )
    db.execute(
        "UPDATE scryfall_card SET game_changer = NULL WHERE oracle_id = 'oracle-null-walker'"
    )
    db.commit()

    pool = builder.pool_cards(store, ["Test Commander"], include_unowned=True)
    cards = pool["cards"]
    assert isinstance(cards, list)
    by_name = {str(card["name"]): card for card in cards}
    assert by_name["Forest"]["game_changer"] is True
    assert by_name["Filler 01"]["game_changer"] is False
    assert by_name["Filler 02"]["game_changer"] is None
    assert by_name["Workbook Only Card"]["game_changer"] is None
    assert by_name["Workbook Only Card"]["fact_source"] == "workbook"
    assert by_name["Marked Walker"]["game_changer"] is True
    assert by_name["Unmarked Walker"]["game_changer"] is None
    answer_models.PoolAnswer.model_validate(pool)


_FAKE_DOM = """
function fakeEl(tag, props, ...children) {
  const el = { tag, props: props || {}, children: [],
    style: { setProperty(k, v) { this[k] = v; } },
    append(...kids) { this.children.push(...kids); } };
  for (const child of children.flat(9)) {
    if (child !== null && child !== undefined && child !== false) el.children.push(child);
  }
  return el;
}
function texts(node, out) {
  if (typeof node === 'string') { out.push(node); return out; }
  if (node && Array.isArray(node.children)) for (const c of node.children) texts(c, out);
  return out;
}
function find(node, tag, out) {
  if (node && typeof node === 'object') {
    if (node.tag === tag) out.push(node);
    for (const c of node.children || []) find(c, tag, out);
  }
  return out;
}
const state = { commanderIds: ['cmd'], byId: new Map([['cmd', commander]]),
  cohort: 'all', combos: null,
  shapes: [{ cohort: 'all', decks: 130, decks_counted: 123,
    lands: { median: 38, p25: 36, p75: 40 },
    roles: { ramp: { median: 10, p25: 8, p75: 13 } } }] };
const bareState = { commanderIds: [], byId: new Map(), cohort: 'all', combos: null, shapes: null };
const deps = { h: fakeEl, state, deckCards: () => cards, qty: qtyOf };
"""


def test_health_strip_is_collapsed_by_default_and_remembers_the_toggle() -> None:
    script = (
        FIXTURE
        + _FAKE_DOM
        + """
const store = {};
global.localStorage = { getItem: (k) => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); } };
const first = H.renderHealth(deps);
const summaries = find(first, 'summary', []);
const defaultOpen = !!first.props.open;
first.props.ontoggle({ target: { open: true } });
const saved = store['studio.builder.health-open'];
const reopened = H.renderHealth(deps);
first.props.ontoggle({ target: { open: false } });
const cleared = store['studio.builder.health-open'];
console.log(JSON.stringify({ tag: first.tag, defaultOpen, nSummary: summaries.length,
  saved, cleared, reopenedOpen: !!reopened.props.open,
  summary: texts(summaries[0], []).join('|') }));
"""
    )
    data = _node_json(script)
    assert isinstance(data, dict)
    assert data["tag"] == "details"
    assert data["nSummary"] == 1
    assert data["defaultOpen"] is False
    assert data["saved"] == "1"
    assert data["reopenedOpen"] is True
    assert data["cleared"] == "0"
    summary = data["summary"]
    # The always-visible row keeps every denominator and unknown wording.
    assert "Game Changers 2 of 20 (+1 unknown)" in summary
    assert "Pips/src" in summary
    # Curve and lands repeat the cockpit just above; they live in the Details only.
    assert "Avg. MV" not in summary
    assert "lands" not in summary
    assert "Details" in summary


def test_health_summary_row_says_unknown_without_comparison_data() -> None:
    script = (
        FIXTURE
        + _FAKE_DOM
        + """
const bare = H.renderHealth({ ...deps, state: bareState });
console.log(JSON.stringify({ summary: texts(find(bare, 'summary', [])[0], []).join('|') }));
"""
    )
    data = _node_json(script)
    assert isinstance(data, dict)
    summary = data["summary"]
    assert "bands unknown" in summary


def test_health_strip_body_scrolls_inside_a_capped_height() -> None:
    hud = (STATIC / "deckhud.js").read_text(encoding="utf-8")
    assert "studio.builder.health-open" in hud
    css = (STATIC / "build.css").read_text(encoding="utf-8")
    start = css.index("body.build-studio .hud-health-body")
    block = css[start : css.index("}", start)]
    # The expanded cells never grow the deck panel: a height cap and an internal scroll.
    assert "max-height" in block
    assert "overflow-y: auto" in block
    # The role bar keeps a minimum width so it never collapses to nothing.
    role = css[css.index("body.build-studio .hud-health-bar") :]
    assert "min-width" in role[: role.index("}")]


def test_health_roles_are_unknown_not_zero_without_role_tags() -> None:
    script = (
        FIXTURE
        + _FAKE_DOM
        + """
const untagged = cards.map((c) => ({ ...c, roles: undefined }));
const noRolesState = { ...state, shapes: [{ cohort: 'all', decks: 130, decks_counted: 123,
  lands: { median: 38, p25: 36, p75: 40 } }] };
const d1 = { ...deps, deckCards: () => untagged, state: noRolesState };
const tree = H.renderHealth(d1);
const pill = texts(find(tree, 'summary', [])[0], []).join('|');
const all = texts(tree, []).join('|');
// tagged deck, cohort row without roles: counts show, the band suffix is per role
const tagged = texts(find(H.renderHealth({ ...deps, state: noRolesState }), 'summary', [])[0], []).join('|');
const fullBands = { ...state, shapes: [{ cohort: 'all', decks: 1, decks_counted: 1,
  lands: { median: 38, p25: 36, p75: 40 },
  roles: { ramp: { median: 1, p25: 1, p75: 2 }, card_draw: { median: 1, p25: 1, p75: 2 },
    removal: { median: 1, p25: 1, p75: 2 }, board_wipe: { median: 1, p25: 1, p75: 2 } } }] };
const partial = { ...state, shapes: [{ ...fullBands.shapes[0], roles: { ramp: { median: 1, p25: 1, p75: 2 } } }] };
const f = texts(find(H.renderHealth({ ...deps, state: fullBands }), 'summary', [])[0], []).join('|');
const p = texts(find(H.renderHealth({ ...deps, state: partial }), 'summary', [])[0], []).join('|');
console.log(JSON.stringify({ pill, all, tagged, f, p }));
"""
    )
    data = _node_json(script)
    assert isinstance(data, dict)
    assert "Roles unknown" in data["pill"]
    assert "Ramp 0" not in data["pill"]
    assert "Card draw 0" not in data["pill"]
    assert "Ramp 0" not in data["all"]
    assert "Roles unknown" in data["all"]
    assert "Ramp 5" in data["tagged"] and "bands unknown" in data["tagged"]
    assert "bands unknown" not in data["f"]
    assert "bands unknown" in data["p"]


def test_health_escape_closes_the_drawer_and_returns_focus() -> None:
    script = (
        FIXTURE
        + _FAKE_DOM
        + """
global.localStorage = { getItem: () => '1', setItem: () => {} };
const tree = H.renderHealth(deps);
const log = [];
const summaryStub = { focus: () => log.push('focus') };
const details = { open: true, querySelector: (sel) => (sel === 'summary' ? summaryStub : null) };
tree.props.onkeydown({ key: 'Enter', currentTarget: details, stopPropagation() {} });
const afterOther = details.open;
tree.props.onkeydown({ key: 'Escape', currentTarget: details, stopPropagation: () => log.push('stop') });
console.log(JSON.stringify({ afterOther, open: details.open, log }));
"""
    )
    data = _node_json(script)
    assert isinstance(data, dict)
    assert data["afterOther"] is True
    assert data["open"] is False
    assert "focus" in data["log"]
