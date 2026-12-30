"""Tests for #2030 (Bold-UX C3, N4): keyword explanations on the board.

Three layers, matching the package's honest boundaries:

* ``images.public_card`` serves the store's existing ``keywords`` column parsed
  into a list (read-only SELECT, no schema change) — direct hits and both
  token fallback directions included.
* ``static/keywords.js`` is a static, hand-maintained English reminder table
  (reference text, not engine data). The pure-model behaviour is pinned in
  ``tests/js/keywords.test.mjs``; here the wiring is pinned: the tile shows at
  most three badges plus "+N", a badge's hover text is the very sentence the
  zoom lists for the same keyword (one table), a face-down tile shows nothing,
  and the facts fallback is the combat-preview extraction subset. Tile and
  zoom resolve through one shared function (``printedKeywordNames``): the
  zoom receives the tile's frame card object and resolves from it first, and
  a badge for a keyword outside the table carries the no-reminder note.
* Keywords granted by other cards are not published by the frame and are
  never claimed — nothing here renders them.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from commander_lab.studio import StudioStore
from commander_lab.studio.images import public_card

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"
PARTIE_JS = STATIC / "partie.js"
PARTIE_HTML = STATIC / "partie.html"
PARTIE_CSS = STATIC / "partie.css"
KEYWORDS_JS = STATIC / "keywords.js"
COMBAT_PREVIEW_JS = STATIC / "combat_preview_ux.js"
IMAGES_PY = ROOT / "src" / "commander_lab" / "studio" / "images.py"


# ---- public_card serves the keywords column ---------------------------------


def _insert_card(store: StudioStore, source_id: str, name: str, keywords: str) -> None:
    store.connection.execute(
        "INSERT INTO scryfall_card (oracle_id, scryfall_id, name, front_name, layout, "
        "mana_cost, mana_value, type_line, oracle_text, color_identity, commander_legality, "
        "keywords, produced_mana, power, toughness, source_id, image_front) "
        "VALUES (?, ?, ?, ?, 'normal', '{1}{W}', 2, 'Creature — Knight', "
        "'Flying, vigilance', 'W', 'legal', ?, '', '2', '2', ?, "
        "'https://cards.scryfall.io/knight.jpg')",
        (f"o-{name}", f"s-{name}", name, name, keywords, source_id),
    )


@pytest.fixture
def keyword_store(tmp_path: Path) -> StudioStore:
    store = StudioStore.open(tmp_path / "studio")
    store.connection.execute(
        "INSERT INTO source (source_id, data_class, title, sha256, imported_at) "
        "VALUES ('src-2030', 'SYNTHETIC', 'synthetic', 'x', '2026-11-29')"
    )
    _insert_card(store, "src-2030", "Sky Knight", '["Flying", "Vigilance"]')
    _insert_card(store, "src-2030", "Plain Bear", "[]")
    _insert_card(store, "src-2030", "Sprite", '["Flying", "Flash"]')
    _insert_card(store, "src-2030", "Golem Token", '["Trample"]')
    store.connection.commit()
    yield store
    store.close()


def test_public_card_returns_parsed_keywords(keyword_store: StudioStore) -> None:
    card = public_card(keyword_store, "Sky Knight")
    assert card is not None
    assert card["keywords"] == ["Flying", "Vigilance"]
    # the API shape: the parsed list JSON-serializes as an array, not a string
    assert json.loads(json.dumps(card))["keywords"] == ["Flying", "Vigilance"]


def test_public_card_without_keywords_returns_empty_list(keyword_store: StudioStore) -> None:
    card = public_card(keyword_store, "Plain Bear")
    assert card is not None
    assert card["keywords"] == []


def test_public_card_token_fallbacks_carry_keywords(keyword_store: StudioStore) -> None:
    # "X Token" asked, base card stored: the base card's keywords are served
    card = public_card(keyword_store, "Sprite Token")
    assert card is not None
    assert card["name"] == "Sprite"
    assert card["keywords"] == ["Flying", "Flash"]
    # base asked, only the token stored: the token's keywords are served
    card = public_card(keyword_store, "Golem")
    assert card is not None
    assert card["name"] == "Golem Token"
    assert card["keywords"] == ["Trample"]


# ---- static pins -------------------------------------------------------------


def test_partie_html_loads_keywords_module_before_partie_js() -> None:
    html = PARTIE_HTML.read_text(encoding="utf-8")
    assert '<script src="keywords.js"></script>' in html
    assert html.index('src="badge_ux.js"') < html.index('src="keywords.js"')
    assert html.index('src="keywords.js"') < html.index('src="partie.js"')


def test_images_py_selects_keywords_in_the_public_card_query() -> None:
    src = IMAGES_PY.read_text(encoding="utf-8")
    assert src.count("image_front, keywords FROM scryfall_card") == 1


def test_partie_js_wiring_is_guarded_and_shares_one_table() -> None:
    js = PARTIE_JS.read_text(encoding="utf-8")
    # every StudioKeywords use sits behind the typeof guard (1169 harness style)
    assert 'typeof StudioKeywords !== "undefined" && StudioKeywords.resolveKeywords' in js
    assert 'typeof StudioKeywords !== "undefined" && StudioKeywords.badgeModel' in js
    assert 'typeof StudioKeywords !== "undefined" && StudioKeywords.zoomModel' in js
    # the zoom marks the table as reminder text, never as the full rule
    assert "Keywords — reminder text (reference, not the full rule)" in js
    # one shared resolution for tile and zoom (review P3-1): the helper exists,
    # the tile calls it with its frame card object, the zoom calls it with the
    # object the tile carried into the zoom meta, and the tile passes that
    # object through its options into the zoom binding
    assert "function printedKeywordNames(card, name)" in js
    assert "printedKeywordNames(card, card.name)" in js
    assert "printedKeywordNames(meta && meta.frameCard ? meta.frameCard : null, name)" in js
    assert "frameCard: card," in js
    assert "options.frameCard ? () => ({ frameCard: options.frameCard }) : undefined" in js
    # an unknown keyword's badge carries the no-reminder note (review P3-2)
    assert "StudioKeywords.NO_REMINDER_NOTE" in js
    css = PARTIE_CSS.read_text(encoding="utf-8")
    for cls in (".kw-row", ".badge.kw", ".card-zoom-keywords", ".card-zoom-keyword"):
        assert cls in css


# ---- node harnesses ------------------------------------------------------------


def _slice(src: str, start_marker: str, end_marker: str) -> str:
    start = src.index(start_marker)
    end = src.index(end_marker, start)
    return src[start:end]


def _run_node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    proc = subprocess.run(
        [node, "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1])


_DOM_STUB = """
function makeEl(tag) {
  const el = {
    nodeType: 1, tagName: String(tag || "div").toUpperCase(), className: "", dataset: {},
    children: [], style: {}, hidden: false, _attrs: {}, _listeners: {},
    setAttribute(k, v) { this._attrs[k] = String(v); },
    getAttribute(k) { return k in this._attrs ? this._attrs[k] : null; },
    querySelector() { return null; },
    focus() {},
    append(...kids) {
      for (const kid of kids.flat()) {
        if (kid === null || kid === undefined || kid === false) continue;
        this.children.push(kid);
      }
    },
    addEventListener(type, fn) { (this._listeners[type] = this._listeners[type] || []).push(fn); },
    fire(type) {
      for (const fn of this._listeners[type] || []) {
        fn({ target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} });
      }
    },
  };
  el.classList = {
    add(...names) {
      const set = new Set(el.className.split(/\\s+/).filter(Boolean));
      for (const name of names) set.add(name);
      el.className = [...set].join(" ");
    },
    remove(...names) {
      el.className = el.className.split(/\\s+/).filter((c) => c && !names.includes(c)).join(" ");
    },
    contains(name) { return el.className.split(/\\s+/).includes(name); },
    toggle(name) {
      if (el.classList.contains(name)) { el.classList.remove(name); return false; }
      el.classList.add(name);
      return true;
    },
  };
  return el;
}
const document = {
  createElement: (tag) => makeEl(tag),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
};
function textOf(el) {
  if (!el) return "";
  if (el.nodeType === 3) return el.textContent || "";
  return (el.children || []).map(textOf).join("");
}
function findByClass(el, cls, out = []) {
  if (!el || el.nodeType === 3) return out;
  if ((el.className || "").split(/\\s+/).includes(cls)) out.push(el);
  for (const kid of el.children || []) findByClass(kid, cls, out);
  return out;
}
"""


def _tile_harness(extra: str) -> dict:
    js = PARTIE_JS.read_text(encoding="utf-8")
    keywords = KEYWORDS_JS.read_text(encoding="utf-8")
    combat = COMBAT_PREVIEW_JS.read_text(encoding="utf-8")
    boardclick = (STATIC / "boardclick.js").read_text(encoding="utf-8")
    badge = (STATIC / "badge_ux.js").read_text(encoding="utf-8")
    h_src = _slice(js, "function h(tag, props, ...children) {", "async function api(")
    helpers = _slice(js, "const SELECTING_KINDS", "function focusClickKey")
    staged_src = _slice(js, "function isStagedManaSource(objectId) {", "function cardTile(")
    tile_src = _slice(js, "function cardTile(name, options = {}) {", "function grouped(cards) {")
    permanent_src = _slice(js, "function permanentTile(", "// ---- group badge grammar")
    script = f"""
{_DOM_STUB}
let state = {{
  frames: [], index: 0, clickActive: false, click: null, selectedOptions: [],
  pendingDecision: null, facts: {{}}, noImage: new Set(), suppressNextClickUntil: 0,
  stagedHand: null, combatPreview: null, ff: {{ on: false }}, submitting: false,
}};
{keywords}
{combat}
{h_src}
{boardclick}
{badge}
const localizeActionText = (t) => t;
{helpers}
{staged_src}
function hover() {{}}
function noteMissingModule() {{}}
const zoomBindings = [];
function bindCardZoom(el, name, getMeta) {{
  zoomBindings.push({{ name, meta: typeof getMeta === "function" ? getMeta() : (getMeta || null) }});
}}
function cardFace(name) {{ return h("div", {{ class: "nocard" }}, name); }}
function isCreature(name, card) {{ return Boolean(card && (card.power || card.toughness)); }}
{tile_src}
{permanent_src}
{extra}
"""
    return _run_node(script)


def test_tile_shows_three_keyword_badges_plus_overflow() -> None:
    out = _tile_harness(
        """
state.facts = {
  "Sky Knight": {
    type_line: "Creature — Knight", oracle_text: "Flying, vigilance, haste, menace, reach",
    keywords: ["Flying", "Vigilance", "Haste", "Menace", "Reach"],
  },
};
const tile = permanentTile(
  { card: { object_id: "k1", name: "Sky Knight", tapped: false, power: 2, toughness: 2, damage: 0 }, count: 1, objectIds: ["k1"] },
  null
);
const rows = findByClass(tile, "kw-row");
const badges = rows.length ? rows[0].children : [];
console.log(JSON.stringify({
  rowCount: rows.length,
  badgeCount: badges.length,
  labels: badges.map((b) => textOf(b)),
  titles: badges.map((b) => b.getAttribute("title")),
  flyingSentence: StudioKeywords.explain("Flying").text,
}));
"""
    )
    assert out["rowCount"] == 1
    assert out["badgeCount"] == 4  # 3 keyword badges + the "+2" overflow badge
    assert out["labels"][:3] == ["Flying", "Vigil.", "Haste"]
    assert out["labels"][3] == "+2"
    # hover text of the first badge is the table's sentence for that keyword
    assert out["titles"][0] == out["flyingSentence"]


def test_tile_falls_back_to_combat_extraction_subset_without_fact_keywords() -> None:
    out = _tile_harness(
        """
state.facts = {
  "Old Bird": { type_line: "Creature — Bird", oracle_text: "Flying, trample" },
};
const tile = permanentTile(
  { card: { object_id: "b1", name: "Old Bird", tapped: false, power: 2, toughness: 2, damage: 0 }, count: 1, objectIds: ["b1"] },
  null
);
const rows = findByClass(tile, "kw-row");
const badges = rows.length ? rows[0].children : [];
console.log(JSON.stringify({
  rowCount: rows.length,
  labels: badges.map((b) => textOf(b)),
  titles: badges.map((b) => b.getAttribute("title")),
}));
"""
    )
    assert out["rowCount"] == 1
    assert out["labels"] == ["Flying", "Tramp."]
    assert all(out["titles"])


def test_face_down_tile_shows_no_keyword_badges() -> None:
    out = _tile_harness(
        """
state.facts = {
  "Morph Bear": { type_line: "Creature — Bear", oracle_text: "Flying", keywords: ["Flying"] },
};
const tile = permanentTile(
  { card: { object_id: "m1", name: "(verdeckt)", face_down: true, tapped: false, power: 2, toughness: 2, damage: 0 }, count: 1, objectIds: ["m1"] },
  null
);
console.log(JSON.stringify({ rowCount: findByClass(tile, "kw-row").length }));
"""
    )
    assert out["rowCount"] == 0


def _zoom_harness(extra: str) -> dict:
    js = PARTIE_JS.read_text(encoding="utf-8")
    keywords = KEYWORDS_JS.read_text(encoding="utf-8")
    combat = COMBAT_PREVIEW_JS.read_text(encoding="utf-8")
    h_src = _slice(js, "function h(tag, props, ...children) {", "async function api(")
    resolver_src = _slice(js, "function printedKeywordNames(", "// ---- group badge grammar")
    zoom_src = _slice(
        js, "function cardFace(name, art = false) {", "function placePreview(target) {"
    )
    script = f"""
{_DOM_STUB}
const boxes = {{}};
function $(id) {{ if (!boxes[id]) boxes[id] = makeEl("div"); return boxes[id]; }}
let state = {{ facts: {{}}, noImage: new Set() }};
{keywords}
{combat}
{h_src}
function finishConfirmModal() {{}}
{resolver_src}
{zoom_src}
{extra}
"""
    return _run_node(script)


def test_zoom_lists_keywords_with_the_same_sentences_as_the_tile_badges() -> None:
    out = _zoom_harness(
        """
state.facts = {
  "Sky Knight": {
    type_line: "Creature — Knight", oracle_text: "Flying, vigilance",
    keywords: ["Flying", "Vigilance"],
  },
  "Strange Beast": {
    type_line: "Creature — Beast", oracle_text: "Landfall — whenever a land enters...",
    keywords: ["Landfall", "Banding", "Flying"],
  },
};
showCardZoom("Sky Knight", null);
const knightRows = findByClass(boxes["modal-box"], "card-zoom-keyword").map((row) => ({
  name: textOf(row.children[0]),
  text: textOf(row.children[1]),
}));
boxes["modal-box"] = makeEl("div");  // fresh box: the stub's textContent="" does not clear children
showCardZoom("Strange Beast", null);
const beastRows = findByClass(boxes["modal-box"], "card-zoom-keyword").map((row) => ({
  name: textOf(row.children[0]),
  text: textOf(row.children[1]),
}));
console.log(JSON.stringify({
  knightRows,
  beastRows,
  flyingSentence: StudioKeywords.explain("Flying").text,
  abilityNote: StudioKeywords.ABILITY_WORD_NOTE,
  noReminderNote: StudioKeywords.NO_REMINDER_NOTE,
  zoomTitle: textOf(findByClass(boxes["modal-box"], "card-zoom-keywords-title")[0] || null),
}));
"""
    )
    # the zoom's sentence for Flying is the table sentence — the same string the
    # tile badge carries as its hover text (pinned in the tile harness above)
    assert out["knightRows"][0] == {"name": "Flying", "text": out["flyingSentence"]}
    assert out["knightRows"][1]["name"] == "Vigilance"
    assert out["zoomTitle"] == "Keywords — reminder text (reference, not the full rule)"
    # ability word and unlisted keyword: visibly unexplained, never a guessed sentence
    assert out["beastRows"][0] == {"name": "Landfall", "text": out["abilityNote"]}
    assert out["beastRows"][1] == {"name": "Banding", "text": out["noReminderNote"]}
    assert out["beastRows"][2] == {"name": "Flying", "text": out["flyingSentence"]}


def test_tile_unknown_keyword_badge_carries_the_no_reminder_note() -> None:
    # Review P3-2: a keyword outside the table (Banding) and an ability word
    # (Landfall) get no sentence — on the tile their badges must carry the same
    # honest note the zoom prints, as title AND aria-label, never silence.
    out = _tile_harness(
        """
state.facts = {
  "Old Beast": {
    type_line: "Creature — Beast", oracle_text: "Banding, landfall",
    keywords: ["Banding", "Landfall"],
  },
};
const tile = permanentTile(
  { card: { object_id: "u1", name: "Old Beast", tapped: false, power: 2, toughness: 2, damage: 0 }, count: 1, objectIds: ["u1"] },
  null
);
const rows = findByClass(tile, "kw-row");
const badges = rows.length ? rows[0].children : [];
console.log(JSON.stringify({
  labels: badges.map((b) => textOf(b)),
  titles: badges.map((b) => b.getAttribute("title")),
  ariaLabels: badges.map((b) => b.getAttribute("aria-label")),
  noReminderNote: StudioKeywords.NO_REMINDER_NOTE,
  abilityNote: StudioKeywords.ABILITY_WORD_NOTE,
}));
"""
    )
    assert out["labels"] == ["Banding", "Landfall"]
    assert out["titles"] == [out["noReminderNote"], out["abilityNote"]]
    assert out["ariaLabels"] == [
        f"Banding: {out['noReminderNote']}",
        f"Landfall: {out['abilityNote']}",
    ]


def test_tile_zoom_binding_carries_the_frame_card_object() -> None:
    # Review P3-1, tile side: the tile built from a frame card object binds the
    # zoom with that very object in its meta, so the zoom can resolve from it.
    out = _tile_harness(
        """
state.facts = {};
const tile = permanentTile(
  { card: { object_id: "k9", name: "Frame Drake", keywords: ["Flying", "Ward"], tapped: false, power: 3, toughness: 3, damage: 0 }, count: 1, objectIds: ["k9"] },
  null
);
const rows = findByClass(tile, "kw-row");
const badges = rows.length ? rows[0].children : [];
const binding = zoomBindings.length ? zoomBindings[zoomBindings.length - 1] : null;
console.log(JSON.stringify({
  labels: badges.map((b) => textOf(b)),
  bindingName: binding ? binding.name : null,
  frameKeywords: binding && binding.meta && binding.meta.frameCard ? binding.meta.frameCard.keywords : null,
  frameObjectId: binding && binding.meta && binding.meta.frameCard ? binding.meta.frameCard.object_id : null,
}));
"""
    )
    # the tile itself already resolved from the frame object (no facts entry)
    assert out["labels"] == ["Flying", "Ward"]
    assert out["bindingName"] == "Frame Drake"
    assert out["frameKeywords"] == ["Flying", "Ward"]
    assert out["frameObjectId"] == "k9"


def test_zoom_resolves_frame_card_keywords_without_a_facts_entry() -> None:
    # Review P3-1, zoom side: with NO facts entry at all, the zoom section comes
    # from the frame card object alone — before the fix the zoom read only
    # state.facts and showed no keyword section here. And where both sources
    # carry keywords, the frame object wins over the facts (tile precedence).
    out = _zoom_harness(
        """
state.facts = {
  "Fact Drake": {
    type_line: "Creature — Drake", oracle_text: "Menace",
    keywords: ["Menace"],
  },
};
showCardZoom("Frame Drake", { frameCard: { name: "Frame Drake", keywords: ["Flying", "Ward"], face_down: false } });
const frameRows = findByClass(boxes["modal-box"], "card-zoom-keyword").map((row) => ({
  name: textOf(row.children[0]),
  text: textOf(row.children[1]),
}));
boxes["modal-box"] = makeEl("div");  // fresh box: the stub's textContent="" does not clear children
showCardZoom("Fact Drake", { frameCard: { name: "Fact Drake", keywords: ["Flying"], face_down: false } });
const precedenceNames = findByClass(boxes["modal-box"], "card-zoom-keyword").map((row) => textOf(row.children[0]));
console.log(JSON.stringify({
  frameRows,
  precedenceNames,
  flyingSentence: StudioKeywords.explain("Flying").text,
  wardSentence: StudioKeywords.explain("Ward").text,
}));
"""
    )
    assert out["frameRows"] == [
        {"name": "Flying", "text": out["flyingSentence"]},
        {"name": "Ward", "text": out["wardSentence"]},
    ]
    assert out["precedenceNames"] == ["Flying"]
