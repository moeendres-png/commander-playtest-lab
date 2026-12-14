"""Unit and static-contract tests for the BUILD-Studio Deck-Cockpit redesign."""

from __future__ import annotations

import json
import re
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


def test_index_html_loads_cockpit_assets_and_markers() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<body class="build-studio">' in html
    assert 'id="deck-hud"' in html
    assert 'id="quick-add-open"' in html
    assert html.index('href="app.css"') < html.index('href="build.css"')
    assert html.index('<script src="deckhud.js"></script>') < html.index(
        '<script src="app.js"></script>'
    )


def test_build_css_is_strictly_scoped_to_build_studio() -> None:
    css = (STATIC / "build.css").read_text(encoding="utf-8")
    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    # Remove @keyframes blocks and unwrap @media blocks so every selector can be checked.
    stripped = re.sub(r"@keyframes\s+[^{]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", stripped)
    stripped = re.sub(r"@media[^{]+\{", "", stripped)
    selectors = re.findall(r"([^{}]+)\{[^{}]*\}", stripped)
    assert selectors, "expected CSS rules in build.css"
    for raw in selectors:
        for part in raw.split(","):
            sel = part.strip()
            if not sel:
                continue
            assert sel.startswith("body.build-studio"), f"unscoped selector in build.css: {sel}"


def test_short_desktop_keeps_metadata_and_moves_badges_off_fallback_mana() -> None:
    css = (STATIC / "build.css").read_text(encoding="utf-8")
    # Explicit #pool-body beats later workbench padding; do not move or crop real art.
    assert "body.build-studio #pool-body .tile .fallback {" in css
    assert "padding-top: calc(var(--sp-6) + var(--sp-1))" in css
    compact = css.split("@media (min-width: 1050px) and (max-height: 900px) {", 1)[1]
    assert ".wb-mode-build #deck-hud .hud-banner" in compact
    assert ".wb-mode-build #deck-body > .commander img" in compact
    assert "display: none" not in compact and "visibility: hidden" not in compact


def test_deckhud_summarize_curve_pips_and_lands() -> None:
    script = """
const H = require('./deckhud.js');
const cards = [
  { card_id: 'a', name: 'Forest', group: 'Land', mana_value: 0, mana_cost: '' },
  { card_id: 'b', name: 'Llanowar Elves', group: 'Creature', mana_value: 1, mana_cost: '{G}' },
  { card_id: 'c', name: 'Coiling Oracle', group: 'Creature', mana_value: 2, mana_cost: '{G}{U}' },
  { card_id: 'd', name: 'Hybrid Bear', group: 'Creature', mana_value: 2, mana_cost: '{G/U}{W/P}' },
  { card_id: 'e', name: 'Apex Devastator', group: 'Creature', mana_value: 10, mana_cost: '{8}{G}{G}' },
];
const qty = { a: 4, b: 2, c: 1, d: 1, e: 1 };
const out = H.summarize(cards, (id) => qty[id] || 0);
const empty = H.summarize([{ card_id: 'a', group: 'Land', mana_value: 0, mana_cost: '' }], () => 3);
console.log(JSON.stringify({ out, empty }));
"""
    data = _node_json(script)
    assert isinstance(data, dict)
    out = data["out"]
    assert out["total"] == 9
    assert out["lands"] == 4
    assert out["nonLands"] == 5
    # 2x MV1, 2x MV2, 1x MV10 (bucket 7+)
    assert out["curve"] == [0, 2, 2, 0, 0, 0, 0, 1]
    assert out["avgMv"] == pytest.approx(16 / 5)
    assert out["types"] == {"Land": 4, "Creature": 5}
    assert out["pips"] == {"W": 1, "U": 2, "B": 0, "R": 0, "G": 6, "C": 0}
    assert data["empty"]["avgMv"] is None


def test_deckhud_rank_matches_ordering_limit_and_exclusions() -> None:
    script = """
const H = require('./deckhud.js');
const pool = [
  { card_id: 'cmd', name: 'Sol Commander' },
  { card_id: 'sub', name: 'Absorb' },
  { card_id: 'word', name: 'Dark Solitude' },
  { card_id: 'pref1', name: 'Sol Ring' },
  { card_id: 'pref2', name: 'Sol Talisman' },
  { card_id: 'other', name: 'Llanowar Elves' },
];
const res = H.rankMatches(pool, 'sol', 3, ['cmd']);
console.log(JSON.stringify(res.map((c) => c.card_id)));
"""
    ids = _node_json(script)
    assert ids == ["pref1", "pref2", "word"]


def test_deckhud_and_build_css_have_no_forbidden_wording() -> None:
    forbidden = re.compile(r"\b(zuk[aä]u[fe]\w*|preis\w*|kaufen|price\w*|buy)\b|€", re.IGNORECASE)
    for name in ("deckhud.js", "build.css"):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert not forbidden.search(text), name


def test_stack_card_activation_leaves_copy_buttons_to_the_browser() -> None:
    result = _node_json(
        """
const H = require('./deckhud.js');
const card = {card_id:'a', name:'Test A', group:'Land', mana_value:0};
const events = [];
const h = (tag, attrs, ...children) => {
  if (attrs.class === 'stack-card') stack = attrs;
  if (tag === 'button') buttons.push(attrs);
  return {tag,attrs,children};
};
let stack, buttons, quantity;
for (const mode of ['stack','curve']) {
  for (const key of ['Enter',' ']) {
    quantity = 1;
    const render = () => {
      buttons = [];
      H.renderStacks({append(){}}, {h, deckCards:()=>[card], qty:()=>quantity,
        GROUPS:['Land'], GROUP_NAMES:{}, mana:()=>'', hoverPreview(){}, maxCopies:()=>2,
        openCard(){events.push('open');}, add(){quantity++;}, remove(){quantity--;},
      },mode);
    };
    const activate = (target, repeat = false) => {
      let prevented = false;
      stack.onkeydown({target,currentTarget:stack,key,repeat,preventDefault(){prevented=true;}});
      // Native button activation only fires a click if the key was not cancelled.
      if (!prevented && !target.disabled) target.onclick({stopPropagation(){}});
      events.push([quantity,prevented]);
      render();
    };
    render();
    activate(buttons[0]);
    events.push(buttons[0].disabled);
    if (key === 'Enter') {
      // The held Add key now repeats on the Remove fallback.
      activate(buttons[1], true);
      // Removing a row can also move focus to a neighbouring card.
      activate(stack, true);
    }
    activate(buttons[1]);
    activate(stack);
  }
}
process.stdout.write(JSON.stringify(events));
"""
    )
    add_at_limit = [[2, False], True]
    after_repeat = [[1, False], "open", [1, True]]
    enter = [*add_at_limit, [2, True], [2, True], *after_repeat]
    space = add_at_limit + after_repeat
    assert result == (enter + space) * 2


def test_stack_focus_retains_key_and_action_and_falls_back_safely() -> None:
    result = _node_json(
        """
const H = require('./deckhud.js');
const state = {deckId:'d',branch:'main',baseRevision:'r'};
const seen = [];
const docBody = {};
global.document = {body:docBody, activeElement:docBody};
const btn = action => ({dataset:{copyAction:action},focus(){seen.push(action);}});
const row = id => ({dataset:{cardId:id},focus(){seen.push(id);},querySelectorAll:()=>enabled});
const original = row('x'), other = row('y'), current = row('x');
let enabled = [btn('add'),btn('remove')], rows = [other,current];
const board = {dataset:{scope:JSON.stringify(['d','main','r']),mode:'stack'},querySelectorAll:()=>[original,other]};
let next = {dataset:{...board.dataset},querySelectorAll:()=>rows};
original.closest = () => board;
const active = {...btn('remove'),closest:()=>original};
const toggle = {
  focus(){seen.push('toggle');},
  addEventListener(type, handler){
    if (type !== 'keydown') throw Error(type);
    for (const repeat of [true,false]) {
      handler({key:'Enter',repeat,preventDefault(){seen.push('repeat blocked');}});
    }
  },
};
const body = {querySelector:s=>s==='.stack-board'?next:s.startsWith('#list-view-toggle')?toggle:active};
const restore = () => H.captureStackFocus(body,state)();
restore();
enabled = [btn('add')]; restore();
enabled = []; restore();
rows = [other]; restore();
document.activeElement = {}; restore();
document.activeElement = docBody; next.dataset.mode='curve'; restore();
next = null; restore();
state.branch='other';
console.log(JSON.stringify([seen,H.captureStackFocus(body,state)]));
"""
    )
    assert result == [["remove", "add", "x", "y", "repeat blocked", "toggle"], None]
