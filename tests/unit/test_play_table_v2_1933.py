"""PLAY table v2 (#1933, plan packages PR-B and PR-C): geometry, side rail, seat plates, permanent truth.

Pure logic lives in plain JS modules that run under node; layout rules are pinned as CSS/HTML
guards. The page decides no rule: it draws what the frame carries (AGENTS.md section 2 and 5).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"
NEW_JS = ("table_layout.js", "stack_rail.js", "seat_plate.js", "permanent_state.js")


def _text(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _node(script: str) -> object:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node binary unavailable")
    proc = subprocess.run([node, "-e", script], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f"node failed:\n{proc.stderr}"
    return json.loads(proc.stdout)


def _run(module: str, body: str) -> object:
    src = json.dumps(str(STATIC / module))
    return _node(
        f"const M = require({src}); const out = (() => {{ {body} }})(); console.log(JSON.stringify(out));"
    )


# ---- milestone 1: geometry -------------------------------------------------------------------


def test_card_size_floors_are_css_variables() -> None:
    css = _text("partie.css")
    for token in (
        "--card-w-own:72px",
        "--card-h-own:88px",
        "--card-w-opp:60px",
        "--card-h-opp:74px",
    ):
        assert token in css.replace(" ", ""), token


def test_five_and_six_seats_use_a_three_column_grid_and_four_use_two() -> None:
    css = _text("partie.css").replace(" ", "")
    assert re.search(r"#table\.seats-5,#table\.seats-6\{[^}]*grid-template-columns:repeat\(3,", css)
    assert re.search(r"#table\.seats-4\{[^}]*grid-template-columns:repeat\(2,", css)
    out = _run("table_layout.js", "return [1,2,3,4,5,6].map((n) => M.columnsFor(n));")
    assert out == [1, 2, 2, 2, 3, 3]


def test_no_static_will_change_anywhere_in_the_table_sheet_or_new_scripts() -> None:
    for name in ("partie.css", *NEW_JS):
        path = STATIC / name
        if path.exists():
            assert "will-change" not in path.read_text(encoding="utf-8"), name


def test_overflow_window_pages_with_counts_and_never_hides_the_whole_row() -> None:
    out = _run(
        "table_layout.js",
        """
        const w = (n, x) => Array.from({length: n}, () => x);
        const fits = M.windowFor(w(4, 60), 400, 4, 40, 0);
        const over = M.windowFor(w(12, 60), 400, 4, 40, 0);
        const mid = M.windowFor(w(12, 60), 400, 4, 40, over.end);
        const past = M.windowFor(w(12, 60), 400, 4, 40, 99);
        const tiny = M.windowFor(w(5, 60), 20, 4, 40, 0);
        return {fits, over, mid, past, tiny, labels: M.pillLabels(over)};
        """,
    )
    assert out["fits"] == {"start": 0, "end": 4, "left": 0, "right": 0, "paged": False}
    over = out["over"]
    assert over["paged"] and over["left"] == 0 and over["right"] == 12 - over["end"] > 0
    assert out["mid"]["left"] == over["end"] and out["mid"]["paged"]
    assert out["past"]["end"] == 12 and out["past"]["right"] == 0 and out["past"]["left"] > 0
    assert out["tiny"]["end"] - out["tiny"]["start"] >= 1
    assert out["labels"] == {"prev": None, "next": f"+{over['right']} ▶"}


def test_off_screen_attackers_raise_the_pill_alert_with_a_text_marker() -> None:
    out = _run(
        "table_layout.js",
        "return [M.pillAlert([{attacking:false,blocking:false},{attacking:true}]), M.pillAlert([{}]), M.alertLabel('+3 ▶', true)];",
    )
    assert out == [True, False, "⚠ +3 ▶"]


def test_table_layout_shell_hooks_the_new_scripts_before_partie_js() -> None:
    html = _text("partie.html")
    order = [
        html.index(f'src="{name}"') for name in ("table_layout.js", "stack_rail.js", "partie.js")
    ]
    assert order == sorted(order)


def test_chrome_is_compacted_so_the_table_gets_the_height() -> None:
    css = _text("partie.css").replace(" ", "")
    # the game info is one ellipsised line, the control bar one row
    assert re.search(r"#top#game-info\{[^}]*white-space:nowrap", css)
    assert re.search(r"#controls\{[^}]*flex-wrap:nowrap", css)
    assert (
        re.search(r"#controls\.replay-controls\{[^}]*flex-wrap:nowrap", css)
        or "#controls.replay-controls" in css
    )


# ---- milestone 1: side rail ------------------------------------------------------------------


def test_side_rail_has_stack_and_log_tabs_with_roles() -> None:
    html = _text("partie.html")
    assert 'role="tablist"' in html
    for ident in ("side-tab-stack", "side-tab-log", "side-pane-stack", "side-pane-log"):
        assert f'id="{ident}"' in html
    assert html.count('role="tab"') == 2 and html.count('role="tabpanel"') == 2


def test_stack_rows_are_numbered_lifo_with_a_seat_colour_edge_and_no_collapse() -> None:
    out = _run(
        "stack_rail.js",
        """
        const item = (name, seat) => ({name, displayName: name, controllerSeat: seat, objectId: name + seat});
        const rows = M.rows([item('Ability: Mire', 1), item('Ability: Mire', 1), item('Ability: Mire', 1), item('Bolt', 2)]);
        return {
          n: rows.length,
          orders: rows.map((r) => r.order),
          edges: rows.map((r) => r.edgeClass),
          top: rows.map((r) => r.isTop),
          none: M.edgeClass(null),
          tab: [M.chooseTab(0, null), M.chooseTab(2, null), M.chooseTab(2, 'log'), M.chooseTab(0, 'stack')],
        };
        """,
    )
    assert (
        out["n"] == 4
    )  # three identical triggers stay three rows: the xN collapse is not built here
    assert out["orders"] == [1, 2, 3, 4]
    assert out["edges"] == ["edge-s1", "edge-s1", "edge-s1", "edge-s2"]
    assert out["top"] == [True, False, False, False]
    assert out["none"] == "edge-none"
    assert out["tab"] == ["log", "stack", "log", "stack"]


def test_stack_rail_css_has_seat_edges_for_all_six_seats() -> None:
    css = _text("partie.css").replace(" ", "")
    for seat in range(6):
        assert re.search(
            rf"\.stack-item\.edge-s{seat}\{{[^}}]*border-left[^}}]*--seat-{seat + 1}", css
        )


# ---- milestone 2: seat plates and commander damage ------------------------------------------

_FAKE_H = """
const h = (tag, props, ...kids) => ({tag, props: props || {}, kids: kids.flat(Infinity).filter((k) => k !== null && k !== undefined && k !== false)});
const textOf = (n) => (n && typeof n === 'object') ? n.kids.map(textOf).join('') : String(n === undefined ? '' : n);
const find = (n, pred, acc = []) => { if (n && typeof n === 'object') { if (pred(n)) acc.push(n); n.kids.forEach((k) => find(k, pred, acc)); } return acc; };
const hasClass = (n, c) => ((n.props && n.props.class) || '').split(' ').includes(c);
"""


def _plate(body: str) -> object:
    src = json.dumps(str(STATIC / "seat_plate.js"))
    return _node(
        f"const M = require({src}); {_FAKE_H} const out = (() => {{ {body} }})(); console.log(JSON.stringify(out));"
    )


def test_commander_damage_chip_exists_only_for_values_above_zero_and_pulses_from_15() -> None:
    out = _plate(
        """
        const chips = M.damageChips([
          {fromSeat: 1, fromName: 'A', total: 0}, {fromSeat: 2, fromName: 'B', total: 7},
          {fromSeat: 3, fromName: 'C', total: 15}, {fromSeat: 4, fromName: 'D', total: 14}, {fromSeat: 5, fromName: 'E', total: 16},
        ]);
        return {totals: chips.map((c) => c.total), pulse: chips.map((c) => c.pulse), none: M.damageChips([]).length, junk: M.damageChips([{total: -2}, {total: null}, null]).length};
        """
    )
    assert out == {
        "totals": [16, 15, 14, 7],
        "pulse": [True, True, False, False],
        "none": 0,
        "junk": 0,
    }


def test_poison_pill_only_when_non_zero_and_never_colour_alone() -> None:
    out = _plate(
        """
        const render = (poison) => {
          const plate = M.buildPlate(h, {seat: 2, own: false, lifeText: '8', danger: 'warn', name: 'Seat 3', nameTitle: 't', poison, chips: [], statusNodes: []});
          return find(plate, (n) => hasClass(n, 'poison-pill')).map((n) => textOf(n));
        };
        return {zero: render(0), none: render(undefined), four: render(4), nine: render(9)};
        """
    )
    assert out["zero"] == [] and out["none"] == []
    assert out["four"] == ["☠ 4"] and out["nine"] == ["☠ 9"]  # glyph plus number, not only a colour


def test_plate_shows_chips_for_positive_values_only_plus_a_matrix_button() -> None:
    out = _plate(
        """
        const chips = M.damageChips([{fromSeat: 1, fromName: 'Krag', total: 16}, {fromSeat: 2, fromName: 'Nyssa', total: 0}, {fromSeat: 3, fromName: 'Orrin', total: 9}, {fromSeat: 4, fromName: 'Sylwen', total: 3}]);
        const plate = M.buildPlate(h, {seat: 0, own: true, lifeText: '31', danger: 'ok', name: 'Seat 1', nameTitle: 't', poison: 0, chips, hasMatrix: true, onMatrix: () => {}, statusNodes: []});
        const shown = find(plate, (n) => hasClass(n, 'cmd-chip'));
        const more = find(plate, (n) => hasClass(n, 'cmd-chip-more')).map(textOf);
        const matrix = find(plate, (n) => hasClass(n, 'cmd-matrix-btn')).length;
        return {shown: shown.map((n) => [n.props['data-dmg'], hasClass(n, 'hot')]), more, matrix};
        """
    )
    assert out["shown"] == [["16", True], ["9", False]]
    assert out["more"] == ["+1"] and out["matrix"] == 1


def test_commander_tax_is_a_dash_with_the_engine_title_and_casts_only_when_carried() -> None:
    out = _plate(
        """
        return {tax: M.TAX_CELL, casts: [M.castsText(3), M.castsText(0), M.castsText(null), M.castsText(undefined), M.castsText('2')]};
        """
    )
    assert out["tax"] == {
        "text": "—",
        "title": "provided by the engine once the bridge supports it",
    }
    assert out["casts"] == ["cast 3", "cast 0", None, None, None]


def test_no_tax_arithmetic_in_any_play_script() -> None:
    sink = re.compile(r"\btax\w*\s*[-+*/]|[-+*/]\s*\w*tax\b|\btax\w*\s*\)\s*[-+*/]", re.IGNORECASE)
    for name in (
        "partie.js",
        "seat_plate.js",
        "board_ux.js",
        "commander.js",
        "permanent_state.js",
        "table_layout.js",
        "stack_rail.js",
    ):
        path = STATIC / name
        if not path.exists():
            continue
        code = path.read_text(encoding="utf-8")
        code = re.sub(r"/\*.*?\*/", "", code, flags=re.S)
        code = re.sub(r"//[^\n]*", "", code)
        code = re.sub(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`', '""', code)
        assert not sink.search(code), name


def test_opponent_hand_is_fanned_backs_with_the_public_count() -> None:
    out = _plate(
        """
        const stats = (own, count) => M.buildStats(h, {own, handCount: count, libraryCount: 70, yardNode: h('span', {}, 'GY 3'), exileNode: null, planNode: null});
        const backs = (n) => find(n, (x) => hasClass(x, 'hand-back')).length;
        const label = (n) => find(n, (x) => hasClass(x, 'hand-count')).map(textOf);
        return {
          opp5: [backs(stats(false, 5)), label(stats(false, 5))], opp12: [backs(stats(false, 12)), label(stats(false, 12))],
          unknown: [backs(stats(false, null)), label(stats(false, null))], own: [backs(stats(true, 7)), label(stats(true, 7))],
        };
        """
    )
    assert out["opp5"] == [5, ["Hand 5"]]
    assert out["opp12"] == [8, ["Hand 12"]]  # backs are capped, the public count is not
    assert out["unknown"] == [0, ["Hand —"]]  # unknown stays a dash, never 0
    assert out["own"] == [0, ["Hand 7"]]  # the own hand is the dock; no backs


def test_life_sizes_are_at_least_26_px_opponent_and_36_px_own() -> None:
    css = _text("partie.css").replace(" ", "")
    opp = re.findall(r"\.seat-plate\.life\{[^}]*font-size:(\d+)px", css)
    own = re.findall(r"\.seat\.own\.seat-plate\.life\{[^}]*font-size:(\d+)px", css)
    assert opp and int(opp[-1]) >= 26
    assert own and int(own[-1]) >= 36


def test_matrix_cells_are_engine_totals_or_a_dash_never_zero() -> None:
    out = _plate(
        """
        const commanders = {
          0: {commanders: [{name: 'Veyra', casts: 1}], received: [{fromSeat: 1, fromName: 'Krag', total: 16}]},
          1: {commanders: [{name: 'Krag', casts: 3}], received: []},
          2: {commanders: [{name: 'Nyssa', casts: null}], received: [{fromSeat: 1, fromName: 'Krag', total: 7}]},
        };
        const m = M.matrix(commanders, [0, 1, 2]);
        return {sources: m.sources.map((s) => [s.seat, s.name, s.cast]), rows: m.rows.map((r) => [r.seat, r.cells.map((c) => c.total)])};
        """
    )
    assert out["sources"] == [[0, "Veyra", "cast 1"], [1, "Krag", "cast 3"], [2, "Nyssa", None]]
    assert out["rows"] == [[0, [None, 16, None]], [1, [None, None, None]], [2, [None, 7, None]]]


def test_pilot_state_frame_keeps_face_down_controller_and_owner_when_the_engine_sends_them() -> (
    None
):
    js = _text("partie.js")
    body = js.split("function pilotStateToFrame(", 1)[1].split("const stack = ", 1)[0]
    for field in ("face_down", "controller_id", "owner_id"):
        assert field in body, field


# ---- milestone 3: permanent truth ------------------------------------------------------------


def test_damage_is_a_separate_pill_and_toughness_is_never_reduced() -> None:
    out = _run(
        "permanent_state.js",
        """
        const colossus = M.tileModel({name: 'Colossus', power: 5, toughness: 5, damage: 6}, true);
        const tiny = M.tileModel({name: 'Imp', power: 1, toughness: 100, damage: 99}, true);
        const clean = M.tileModel({name: 'Imp', power: 2, toughness: 2, damage: 0}, true);
        const land = M.tileModel({name: 'Forest', power: 0, toughness: 0}, false);
        return {colossus: [colossus.pt, colossus.damage], tiny: [tiny.pt, tiny.damage], clean: [clean.pt, clean.damage], land: [land.pt, land.damage]};
        """,
    )
    assert out["colossus"] == ["5/5", "-6"]  # intact 5/5 plus a damage pill, never 5/-1
    assert out["tiny"] == ["1/100", "-99"]
    assert out["clean"] == ["2/2", None]
    assert out["land"] == [None, None]


def test_partie_never_prints_damage_inside_the_toughness() -> None:
    js = _text("partie.js")
    tile = js.split("function permanentTile(", 1)[1].split("\n}\n", 1)[0]
    assert "card.damage ?" not in tile and "\u2212${" not in tile and "-${card.damage}" not in tile
    assert "StudioPermanentState.tileModel" in tile


def test_counters_become_one_pill_each_and_the_owner_marker_needs_both_seats() -> None:
    out = _run(
        "permanent_state.js",
        """
        const m = M.tileModel({name: 'X', power: 2, toughness: 2, counters: {'+1/+1': 3, charge: 2}}, true);
        const stolen = M.tileModel({name: 'Y', controller_seat: 2, owner_seat: 1}, true);
        const mine = M.tileModel({name: 'Y', controller_seat: 2, owner_seat: 2}, true);
        const noOwner = M.tileModel({name: 'Y', controller_seat: 2}, true);
        return {pills: m.counters.map((c) => c.text), stolen: stolen.ownerMarker, mine: mine.ownerMarker, noOwner: noOwner.ownerMarker};
        """,
    )
    assert out["pills"] == ["+1/+1 \u00d73", "charge \u00d72"]
    assert out["stolen"] == {"ownerSeat": 1, "controllerSeat": 2, "text": "⇄ S2"}
    assert (
        out["mine"] is None and out["noOwner"] is None
    )  # no owner in the frame: omitted, nothing inferred


def _grouped(
    cards_js: str, state_js: str = "{clickActive: false, click: {objects: {}}, combatPreview: null}"
) -> object:
    js = _text("partie.js")
    fn = (
        "function grouped("
        + js.split("function grouped(", 1)[1].split("\nfunction permanentTile(", 1)[0]
    )
    perm = json.dumps(str(STATIC / "permanent_state.js"))
    return _node(
        f"const StudioPermanentState = require({perm}); const state = {state_js}; {fn}\n"
        f"const out = grouped({cards_js}).map((g) => [g.card.name, g.count, g.card.object_id]); console.log(JSON.stringify(out));"
    )


def test_existing_groups_keep_their_key_twins_with_different_damage_split() -> None:
    out = _grouped(
        """[
        {object_id: 'a', name: 'Twin', tapped: false, power: 2, toughness: 2, damage: 0},
        {object_id: 'b', name: 'Twin', tapped: false, power: 2, toughness: 2, damage: 0},
        {object_id: 'c', name: 'Twin', tapped: false, power: 2, toughness: 2, damage: 1},
        {object_id: 'd', name: 'Twin', tapped: true, power: 2, toughness: 2, damage: 0}]"""
    )
    assert out == [["Twin", 2, "a"], ["Twin", 1, "c"], ["Twin", 1, "d"]]


def test_face_down_permanents_never_stack() -> None:
    out = _grouped(
        """[
        {object_id: 'a', name: '(verdeckt)', face_down: true, tapped: false, power: 2, toughness: 2},
        {object_id: 'b', name: '(verdeckt)', face_down: true, tapped: false, power: 2, toughness: 2},
        {object_id: null, name: '(verdeckt)', tapped: false, power: 2, toughness: 2},
        {object_id: null, name: '(verdeckt)', tapped: false, power: 2, toughness: 2}]"""
    )
    assert [row[1] for row in out] == [1, 1, 1, 1]


def test_identical_permanents_still_share_one_tile_with_a_count() -> None:
    twelve = ",".join(
        f"{{object_id: 'o{i}', name: 'Spirit', tapped: false, power: 1, toughness: 1}}"
        for i in range(12)
    )
    out = _grouped(f"[{twelve}]")
    assert out == [["Spirit", 12, "o0"]]


def test_tap_is_a_90_degree_turn_with_a_short_transition_and_upright_badges() -> None:
    css = _text("partie.css").replace(" ", "")
    assert re.search(r"\.perm-row\.card\.perm\.tappedimg[^}]*transform:rotate\(90deg\)", css)
    assert re.search(r"\.perm-row\.card\.perm\.tapped[^}]*>?[^}]*", css)
    assert re.search(r"transition:transform(1[01]\d)ms", css)
    assert "@media(prefers-reduced-motion:reduce)" in css
    # the badges are siblings of the face, so the rotation never turns the numbers
    assert (
        ".perm-row.card.perm.tapped.badge" not in css
        or "rotate" not in css.split(".perm-row.card.perm.tapped.badge", 1)[1].split("}", 1)[0]
    )
    for angle in ("rotate(15deg)", "rotate(30deg)", "rotate(45deg)"):
        assert angle not in css.split(".perm-row.card.perm.tapped", 1)[1].split("}", 1)[0]


def test_badge_zones_and_the_damage_pill_use_tokens_and_text() -> None:
    css = _text("partie.css").replace(" ", "")
    pill = re.search(r"\.badge\.damage-pill\{([^}]*)\}", css)
    assert pill and "bottom:" in pill.group(1) and "right:" in pill.group(1)
    assert re.search(r"\.badge\.count\{[^}]*left:50%", css)
    for rule in re.findall(r"\.badge\.(?:damage-pill|counter-pill|owner-mark)\{[^}]*\}", css):
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgb\(", rule), rule


# ---- follow-up: denominators, target sizes, non-text contrast, click targets in groups --------


def test_commander_damage_numbers_carry_the_21_denominator_per_commander() -> None:
    out = _plate(
        """
        const chips = M.damageChips([{fromSeat: 1, fromName: 'Krag, Mob Boss', total: 16}, {fromSeat: 1, fromName: 'Partner Two', total: 5}]);
        const plate = M.buildPlate(h, {seat: 0, own: false, lifeText: '30', danger: 'ok', name: 'Seat 1', poison: 0, chips, maxChips: 2, statusNodes: []});
        const texts = find(plate, (n) => hasClass(n, 'cmd-chip')).map((n) => textOf(n));
        const model = M.matrix({0: {commanders: [{name: 'A', casts: 0}], received: []}, 1: {commanders: [{name: 'B', casts: 0}], received: [{fromSeat: 0, fromName: 'A', total: 21}]}}, [0, 1]);
        const dialog = M.buildMatrixDialog(h, model, (s) => 'Seat ' + (s + 1), () => {});
        const cells = find({tag: 'x', props: {}, kids: dialog}, (n) => n.tag === 'td').map((n) => textOf(n));
        return {denominator: M.COMMANDER_DAMAGE_DENOMINATOR, texts, cells};
        """
    )
    assert out["denominator"] == 21
    # two commanders of one seat (partners) stay two chips, each over its own 21
    assert [t.startswith(("⚠ 16/21", "⚔ 5/21")) for t in out["texts"]] == [True, True]
    assert "⚠ 21/21" in out["cells"] and "—" in out["cells"]


def test_the_page_never_says_lethal_and_names_the_rule_of_the_21_once() -> None:
    raw = _text("seat_plate.js")
    assert raw.count("const COMMANDER_DAMAGE_DENOMINATOR = 21;") == 1
    assert "903.10a" in raw and "project display threshold" in raw
    code = re.sub(r"/\*.*?\*/", "", raw, flags=re.S)
    code = re.sub(r"//[^\n]*", "", code)
    assert "lethal" not in code.lower()
    assert "26 px" in raw and "36 px" in raw and "WCAG 2.5.8" in raw and "24x24" in raw


def _css_rules(css: str) -> list[tuple[list[str], dict[str, str]]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    rules = []
    for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", css):
        decls = {}
        for part in body.split(";"):
            if ":" in part:
                key, value = part.split(":", 1)
                decls[key.strip()] = value.strip()
        rules.append(([s.strip() for s in sel.split(",")], decls))
    return rules


def _merged(css: str, selector: str) -> dict[str, str]:
    merged: dict[str, str] = {}
    for selectors, decls in _css_rules(css):
        if selector in selectors:
            merged.update(decls)
    return merged


def test_every_added_button_pill_and_chip_keeps_a_24_px_minimum() -> None:
    css = _text("partie.css")
    selectors = (
        ".row-pill",
        ".cmd-chip",
        ".cmd-chip-more",
        ".cmd-matrix-btn",
        ".poison-pill",
        ".side-tab",
        ".seat-plate .seat-pick",
        ".seat-plate .seat-focus-btn",
    )
    for selector in selectors:
        rule = _merged(css, selector)
        for prop in ("min-width", "min-height"):
            match = re.fullmatch(r"(\d+)px", rule.get(prop, ""))
            assert match and int(match.group(1)) >= 24, (selector, prop, rule.get(prop))


def _tokens(block_start: str) -> dict[str, str]:
    base = _text("base.css")
    start = base.index(block_start)
    block = base[start : base.index("}", start)]
    return dict(re.findall(r"--([\w-]+):(#[0-9a-fA-F]{6})\b", block))


def _rgb(hex_color: str) -> tuple[float, float, float]:
    return tuple(int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _lum(rgb: tuple[float, float, float]) -> float:
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _color(expr: str, tokens: dict[str, str]) -> tuple[float, float, float]:
    expr = expr.strip()
    mix = re.fullmatch(r"color-mix\(in srgb,\s*(.+?)\s+(\d+)%,\s*(.+)\)", expr)
    if mix:
        first, pct, second = (
            _color(mix.group(1), tokens),
            int(mix.group(2)) / 100,
            _color(mix.group(3), tokens),
        )
        return tuple(f * pct + s * (1 - pct) for f, s in zip(first, second, strict=True))  # type: ignore[return-value]
    var = re.fullmatch(r"var\(--([\w-]+)\)", expr)
    assert var, expr
    return _rgb(tokens[var.group(1)])


def test_marker_borders_keep_3_to_1_non_text_contrast_in_dark_and_light() -> None:
    css = _text("partie.css")
    markers = {
        "row pill attack alert": ".row-pill.alert",
        "commander damage chip": ".cmd-chip.hot",
        "poison pill": ".poison-pill",
        "damage pill": ".badge.damage-pill",
    }
    themes = {
        "dark": _tokens(":root{color-scheme:dark;"),
        "light": _tokens(':root[data-theme="light"]{'),
    }
    for theme, tokens in themes.items():
        for label, selector in markers.items():
            rule = _merged(css, selector)
            border = re.search(r"(var\(--[\w-]+\))\s*$", rule.get("border", "")) or re.search(
                r"(var\(--[\w-]+\))", rule.get("border", "")
            )
            assert border, (label, rule)
            edge = _color(border.group(1), tokens)
            fill = _color(rule["background"], tokens)
            surface = _rgb(tokens["ink-2"])
            for what, other in (("fill", fill), ("seat surface", surface)):
                assert _ratio(edge, other) >= 3.0, (
                    theme,
                    label,
                    what,
                    round(_ratio(edge, other), 2),
                )


def test_a_group_never_swallows_the_click_targets_of_its_members() -> None:
    cards = ",".join(
        f"{{object_id: 'o{i}', name: 'Spirit', tapped: false, power: 1, toughness: 1}}"
        for i in range(6)
    )
    out = _grouped(
        f"[{cards}]",
        "{clickActive: true, click: {objects: {o1: {role: 'asked'}, o4: {role: 'asked'}}}, combatPreview: {creatureOutcomes: {o5: {outcome: 'dies'}}}}",
    )
    singles = sorted(row[2] for row in out if row[1] == 1)
    # every object the engine offers (state.click.objects) or the preview points at keeps its own tile
    assert singles == ["o1", "o4", "o5"]
    assert sum(row[1] for row in out) == 6
    assert [row for row in out if row[1] > 1] == [["Spirit", 3, "o0"]]
    js = _text("partie.js")
    tile = js.split("function permanentTile(", 1)[1].split("\n}\n", 1)[0]
    assert (
        "objectId: count === 1 ? card.object_id : null" in tile
    )  # only a single tile carries an object id


def test_stack_rows_keep_their_own_object_id_for_clicks() -> None:
    js = _text("partie.js")
    rail = js.split("function renderStackRail(", 1)[1].split("\nfunction render()", 1)[0]
    assert "objectId: item.objectId" in rail and "data-stack-object-id" in rail
