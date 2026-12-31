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


def _node_stdin(script: str) -> object:
    # full-page harnesses exceed the argv limit of `node -e`; feed the script on stdin instead
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node binary unavailable")
    proc = subprocess.run([node, "-"], input=script, check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f"node failed:\n{proc.stderr}"
    return json.loads(proc.stdout)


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
    assert selectors
    assert len(selectors) == 8
    assert len(selectors) == 8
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
    assert markers and themes
    assert len(markers) == 4 and set(themes) == {"dark", "light"}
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
    # #1938: a copy the decision offers stays inside its group (the badge grammar addresses it);
    # only a combat-preview outcome (a per-copy badge, not a click) still splits a copy off.
    # Every offered copy stays reachable through the member ids; test_badge_* pin the gestures.
    cards = ",".join(
        f"{{object_id: 'o{i}', name: 'Spirit', tapped: false, power: 1, toughness: 1}}"
        for i in range(6)
    )
    out = _grouped(
        f"[{cards}]",
        "{clickActive: true, click: {objects: {o1: {role: 'asked'}, o4: {role: 'asked'}}}, combatPreview: {creatureOutcomes: {o5: {outcome: 'dies'}}}}",
    )
    singles = sorted(row[2] for row in out if row[1] == 1)
    assert singles == ["o5"]  # only the preview target splits off
    assert sum(row[1] for row in out) == 6
    assert [row for row in out if row[1] > 1] == [["Spirit", 5, "o0"]]  # o1 and o4 stay members
    js = _text("partie.js")
    tile = js.split("function permanentTile(", 1)[1].split("\n}\n", 1)[0]
    assert (
        "objectId: count === 1 ? card.object_id : null" in tile
    )  # only a single tile carries an object id


def test_stack_rows_keep_their_own_object_id_for_clicks() -> None:
    js = _text("partie.js")
    rail = js.split("function renderStackRail(", 1)[1].split("\nfunction render()", 1)[0]
    assert "objectId: item.objectId" in rail and "data-stack-object-id" in rail


# ---- module-load failure degrades instead of breaking the board render -----------------------


def test_grouped_falls_back_when_permanent_state_module_is_missing() -> None:
    js = _text("partie.js")
    fn = (
        "function grouped("
        + js.split("function grouped(", 1)[1].split("\nfunction permanentTile(", 1)[0]
    )
    cards = """[
        {object_id: 'a', name: '(verdeckt)', face_down: true, tapped: false, power: 2, toughness: 2},
        {object_id: 'b', name: '(verdeckt)', face_down: true, tapped: false, power: 2, toughness: 2},
        {object_id: 'c', name: 'Spirit', tapped: false, power: 1, toughness: 1},
        {object_id: 'd', name: 'Spirit', tapped: false, power: 1, toughness: 1}]"""
    out = _node(
        "const state = {clickActive: false, click: {objects: {}}, combatPreview: null}; "
        f"{fn}\n"
        f"const out = grouped({cards}).map((g) => [g.card.name, g.count]); "
        "console.log(JSON.stringify(out));"
    )
    # no StudioPermanentState in scope: face-down cards still never stack, twins still group
    assert out == [["(verdeckt)", 1], ["(verdeckt)", 1], ["Spirit", 2]]


def test_board_renders_degraded_without_seat_plate_and_permanent_state() -> None:
    modules = (
        "prompts.js",
        "hand_ux.js",
        "turn_bar.js",
        "board_ux.js",
        "vorspulen.js",
        "boardclick.js",
        "replay.js",
        "play_p1a.js",
        "follow.js",
        "snapshot_store.js",
        "cohort.js",
    )
    joined = "\n".join(_text(name) for name in modules)
    partie_js = _text("partie.js")
    matrix_mount = re.search(
        r'<dialog\b[^>]*\bid="(commander-matrix-modal)"[^>]*>', _text("partie.html")
    )
    assert matrix_mount is not None
    script = (
        """
const elements = new Map();
function makeEl(tag, id) {
  const listeners = new Map();
  const el = {
    nodeType: 1,
    tagName: String(tag || "div").toUpperCase(),
    id: id || "",
    className: "",
    dataset: {},
    children: [],
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    options: [],
    title: "",
    style: {},
    parentNode: null,
    _text: "",
    classList: {
      _set: new Set(),
      add(...cs) { cs.forEach(c => this._set.add(c)); el.className = [...this._set].join(" "); },
      remove(...cs) { cs.forEach(c => this._set.delete(c)); el.className = [...this._set].join(" "); },
      toggle(c, f) { if (f === undefined ? !this._set.has(c) : f) this._set.add(c); else this._set.delete(c); el.className = [...this._set].join(" "); },
      contains(c) { return this._set.has(c); }
    },
    get textContent() { return this._text + this.children.map(c => c.textContent || "").join(" "); },
    set textContent(v) { this._text = String(v ?? ""); this.children = []; },
    setAttribute(k, v) { this[k] = String(v); },
    getAttribute(k) { return this[k] ?? null; },
    append(...kids) {
      for (const k of kids.flat()) {
        if (k === null || k === undefined || k === false) continue;
        if (typeof k === "string" || typeof k === "number") { this._text += String(k); }
        else { k.parentNode = this; this.children.push(k); }
      }
    },
    replaceChildren(...kids) { this._text = ""; this.children = []; this.append(...kids); },
    replaceWith(other) {
      if (!this.parentNode) return;
      const idx = this.parentNode.children.indexOf(this);
      if (idx >= 0) { other.parentNode = this.parentNode; this.parentNode.children[idx] = other; }
    },
    remove() {
      if (!this.parentNode) return;
      this.parentNode.children = this.parentNode.children.filter(c => c !== this);
    },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    dispatch(type, ev) {
      for (const fn of listeners.get(type) || []) fn(ev || { target: this, currentTarget: this, stopPropagation() {}, preventDefault() {} });
    },
    click() { this.dispatch("click"); },
    closest() { return null; },
    scrollIntoView() {},
    focus() {},
    querySelectorAll(sel) {
      const out = [];
      const walk = (node) => {
        for (const c of node.children || []) {
          if (c.tagName === sel.toUpperCase()) out.push(c);
          if (sel === "button:not([disabled])" && c.tagName === "BUTTON" && !c.disabled) out.push(c);
          if (sel === "input:not([disabled]), button:not([disabled])" && (c.tagName === "INPUT" || c.tagName === "BUTTON") && !c.disabled) out.push(c);
          walk(c);
        }
      };
      walk(this);
      return out;
    },
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  };
  return el;
}
for (const id of [
  "brand", "top", "game-select", "sim-pill", "game-info", "concede-btn", "delete-game", "new-game",
  "bridge-status", "conn-status", "sr-announce", "controls", "replay-controls", "first", "prev-turn",
  "back", "play", "next", "next-turn", "turn-jump", "skip", "position", "replay-note", "speed",
  "hold-confirm-wrap", "hold-confirm-toggle",
  "pass-element", "pass-once", "pass-continue", "pass-to-my-turn", "pass-rule", "where", "ff-status",
  "phase-bar", "table-mode-bar", "board-bar", "table", "spectator-status", "human-decision", "now",
  "own-combat", "stack", "stack-count", "log-search", "log", "decision-bar", "hand-dock", "mana-stage-bar",
  "hand-title", "hand-summary", "hand", "preview", "preview-info", "board-menu", "board-links", "modal",
  "modal-box", "toast"
]) elements.set(id, makeEl(id === "log-search" ? "input" : "div", id));
elements.get("hold-confirm-toggle").checked = true;
elements.get("skip").checked = false;
"""
        + f"\nconst matrix = makeEl('dialog', {json.dumps(matrix_mount[1])});\n"
        + """
matrix.open = false;
matrix.showModal = () => { matrix.open = true; };
matrix.close = () => { matrix.open = false; matrix.onclose?.(); };
elements.set(matrix.id, matrix);

const document = {
  getElementById: (id) => elements.get(id) || null,
  createElement: (tag) => makeEl(tag, ""),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
  addEventListener() {},
  querySelectorAll() { return []; },
  querySelector() { return null; },
  activeElement: null
};
const window = { addEventListener() {}, location: { search: "" }, innerWidth: 1280 };
const location = window.location;
const history = { replaceState() {} };
const sessionStorage = { getItem() { return null; }, removeItem() {} };
const StudioUI = {
  germanError: (e) => String(e),
  classifyError: () => ({ title: "F", sentence: "S", actions: [] }),
  renderErrorCard: () => makeEl("div"),
  sanitizeTechnicalText: (s) => s,
  kids: (...a) => a.flat().filter(Boolean),
  setControlsBusy() {},
  createBusyView: () => null
};

const players2 = [0, 1].map((s) => ({
  seat: s,
  life: 40,
  poison: 0,
  hand_count: 3,
  library_count: 70,
  lost: false,
  won: false,
  battlefield: s === 0 ? [
    { object_id: "m1", name: "Mystic Snake", tapped: false, power: 2, toughness: 2, damage: 1, counters: { "+1/+1": 1 } },
    { object_id: "f1", name: "(verdeckt)", face_down: true, tapped: false },
    { object_id: "l1", name: "Forest", tapped: false }
  ] : [],
  graveyard: [],
  command: ["Chulane, Teller of Tales"],
  command_ids: [`cmd-${s}`],
  exile_count: 0,
  exile: []
}));
const frame0 = {
  n: 1, turn: 1, phase: "precombat_main", step: "precombat_main",
  active_seat: 0, seat: 0, decision_class: "priority",
  prompt: "Priority: choose an action", options: 2, chosen: [], source: "Mystic Snake",
  players: players2, stack: [],
  commanders: { 0: { commanders: [{ name: "Chulane, Teller of Tales", casts: 1 }], received: [{ fromSeat: 1, fromName: "Krenko", total: 5 }] } }
};
const seatsHead = players2.map((_, i) => ({ seat: i, deck_id: `d${i}`, commanders: [`Cmd ${i + 1}`] }));
const fetch = async (path) => {
  const ok = (payload) => ({ ok: true, status: 200, statusText: "OK", json: async () => payload });
  if (path === "/api/games") return ok([{ game_id: "g2", running: false, frames: 1, header: { seats: seatsHead } }]);
  if (path.startsWith("/api/games/g2?")) return ok({
    start: 0, total: 1, running: false, interactive: false, cohort: "played",
    header: { seed: 42, engine_commit: "abc", seats: seatsHead },
    result: { status: "finished", winner_seats: [0] },
    frames: [frame0]
  });
  if (path === "/api/public-cards") return ok({ "Mystic Snake": { type_line: "Creature — Snake" }, "Forest": { type_line: "Basic Land — Forest" } });
  return ok({});
};
"""
        + joined
        + "\n"
        + partie_js.replace("start();", "window.__bootPromise = start();")
        + """
(async () => {
  await window.__bootPromise;
  go(0);
  const tableEl = elements.get("table");
  const seatPanels = tableEl.children.filter(c => (c.className || "").includes("seat"));
  const seat0Text = seatPanels.length ? seatPanels[0].textContent : "";
  let permTiles = 0;
  const walk = (node) => {
    for (const c of node.children || []) {
      if ((c.className || "").split(" ").includes("perm")) permTiles += 1;
      walk(c);
    }
  };
  walk(tableEl);
  // There is no seat-plate launcher when its module is missing; call the defensive path.
  showCommanderMatrix(frame0, elements.get("new-game"), 0);
  const matrixText = matrix.textContent;
  const matrixOpened = matrix.open;
  matrix.querySelector("button").click();
  console.log(JSON.stringify({
    seatCount: seatPanels.length,
    seat0HasLife: seat0Text.includes("40"),
    seat0HasHand: seat0Text.includes("Hand 3"),
    seat0HasLibrary: seat0Text.includes("Library 70"),
    permTiles,
    matrixUnavailable: matrixText.includes("unavailable"),
    matrixOpened,
    matrixClosed: !matrix.open,
    toastText: elements.get("toast").textContent
  }));
  process.exit(0); // the notice toast keeps a long timer alive
})();
"""
    )
    out = _node_stdin(script)
    # seat_plate.js and permanent_state.js are deliberately NOT loaded above: the board must
    # still render (life, hand/library counts, permanent tiles) and the matrix must degrade
    # to its unavailable note instead of throwing
    assert out["seatCount"] == 2
    assert out["seat0HasLife"] is True
    assert out["seat0HasHand"] is True
    assert out["seat0HasLibrary"] is True
    assert out["permTiles"] >= 4
    assert out["matrixUnavailable"] is True
    assert out["matrixOpened"] is True
    assert out["matrixClosed"] is True
    # a missing script is a fault, not a silent degrade: the page says so
    assert "did not load" in out["toastText"] and "seat_plate.js" in out["toastText"]


# ---- review fixes: own hand untouched, pulse only on a rise, alerts, status title, no dead lethal text ----


def test_opponent_hand_backs_are_scoped_and_the_own_hand_geometry_is_untouched() -> None:
    css = _text("partie.css")
    selectors = [sel for sels, _ in _css_rules(css) for sel in sels]
    assert ".hand-fan" not in selectors  # the bare class also matches the own #hand.cards.hand-fan
    assert ".opp-hand-backs" in selectors
    own = _merged(css, ".cards.hand-fan")
    assert own.get("min-height") == "158px"
    for selector in (".cards.hand-fan", ".hand-dock", ".hand-card"):
        rule = _merged(css, selector)
        assert rule, selector
        assert "height" not in rule or selector == ".hand-card", (selector, rule)
    out = _plate(
        "const n = M.buildStats(h, {own: false, handCount: 3, libraryCount: 9}); return find(n, (x) => hasClass(x, 'opp-hand-backs')).length;"
    )
    assert out == 1


def test_the_pulse_runs_only_when_a_commander_damage_value_rises() -> None:
    out = _plate(
        """
        const a = (total) => M.markRises(M.damageChips([{fromSeat: 1, fromName: 'Krag', total}]), 0)[0];
        const first = a(16);   // first sight: no pulse
        const same = a(16);    // unchanged: no pulse on a redraw
        const rise = a(17);    // rises: pulse
        const redraw = a(17);
        const other = M.markRises(M.damageChips([{fromSeat: 1, fromName: 'Krag', total: 16}]), 2)[0]; // another victim: first sight
        M.resetPulses();
        const afterReset = a(18);
        const low = M.markRises(M.damageChips([{fromSeat: 3, fromName: 'X', total: 7}]), 0);
        const low2 = M.markRises(M.damageChips([{fromSeat: 3, fromName: 'X', total: 8}]), 0)[0];
        return {flags: [first, same, rise, redraw, other, afterReset].map((c) => c.rising), hot: [first.pulse, rise.pulse], low: low2.rising, low0: low[0].rising};
        """
    )
    assert out["flags"] == [False, False, True, False, False, False]
    assert out["hot"] == [True, True]
    assert out["low"] is True  # a rise below 15 is still a change; it pulses only if it is hot
    css = _text("partie.css").replace(" ", "")
    assert re.search(r"\.cmd-chip\.hot\.rising\{[^}]*animation:cmd-pulse", css)
    assert not re.search(r"\.cmd-chip\.hot\{[^}]*animation:", css)
    assert "resetPulses" in _text("partie.js")


def test_pill_alert_also_fires_for_hidden_offered_and_picked_tiles() -> None:
    out = _run(
        "table_layout.js",
        "return [M.pillAlert([{clickable: true}]), M.pillAlert([{picked: true}]), M.pillAlert([{attacking: false, clickable: false, picked: false}]), M.pillAlert([])];",
    )
    assert out == [True, True, False, False]
    js = _text("table_layout.js")
    assert "data-click-key" in js and '"picked"' in js


def test_status_pills_dropped_from_the_plate_stay_in_its_title() -> None:
    js = _text("partie.js")
    assert "droppedStatus" in js and "`Also: ${droppedStatus.join" in js
    head = js.split("const statusCandidates = [", 1)[1].split("].filter(Boolean);", 1)[0]
    for label in ("attacked (target)", "active turn", "eliminated", "Winner"):
        assert label in head, label


def test_board_ux_keeps_no_dead_lethal_badge_for_commander_damage() -> None:
    assert "21+ Lethal" not in _text("board_ux.js")
    assert "buildCommanderMatrix" not in _text("board_ux.js")


# ---- #1935 (MP-05 partial form): exact-state aggregation with member ids and row logic -------
# Folded into this file on purpose: a new test file would break the unweighted-file limit of
# tests/unit/test_pytest_shards.py.


def _slice(src: str, start_marker: str, end_marker: str) -> str:
    start = src.index(start_marker)
    return src[start : src.index(end_marker, start)]


def _aggregation_harness(extra: str) -> object:
    js = _text("partie.js")
    helpers = _slice(js, "function isLand(name)", "function isCreature(name")
    grouped_src = _slice(js, "function grouped(cards) {", "function permanentTile(")
    tile_src = _slice(js, "function permanentTile(", "// ---- table")
    perm = json.dumps(str(STATIC / "permanent_state.js"))
    return _node_stdin(
        f"""
const StudioPermanentState = require({perm});
let state = {{ clickActive: false, click: {{ objects: {{}} }}, combatPreview: null, facts: {{}} }};
{helpers}
{grouped_src}
function isCreature(name, card) {{ return Boolean(card && (card.power || card.toughness)); }}
const captured = [];
function cardTile(name, options) {{ captured.push({{ name, options }}); return {{ classList: {{ add() {{}} }}, options }}; }}
function noteMissingModule() {{}}
{tile_src}
{extra}
"""
    )


def test_aggregation_key_splits_on_state_and_carries_member_ids() -> None:
    out = _aggregation_harness(
        """
const mk = (id, over = {}) => Object.assign(
  { object_id: id, name: "Soldier", tapped: false, power: 1, toughness: 1, damage: 0 }, over);
// acceptance shape of the issue: 30 identical 1/1 tokens in 3 states collapse to x12 / x10 / x8
const batch = [
  ...Array.from({ length: 12 }, (_, i) => mk(`t${i + 1}`)),
  ...Array.from({ length: 10 }, (_, i) => mk(`t${i + 13}`, { tapped: true })),
  ...Array.from({ length: 8 }, (_, i) => mk(`t${i + 23}`, { damage: 1 })),
];
const acc = grouped(batch);
// counters split a group; the same counters in another literal order do not
const ct = grouped([
  mk("c1", { counters: { "+1/+1": 1, charge: 2 } }),
  mk("c2", { counters: { charge: 2, "+1/+1": 1 } }),
  mk("c3", { counters: { "+1/+1": 2 } }),
  mk("c4"),
]);
// a stolen copy (owner differs from controller) never shares a tile with the own copies
const seats = grouped([
  mk("s1", { owner_seat: 0, controller_seat: 0 }),
  mk("s2", { owner_seat: 0, controller_seat: 0 }),
  mk("s3", { owner_seat: 1, controller_seat: 0 }),
  mk("s4", { owner_seat: 0, controller_seat: 2 }),
]);
// fields the frame does not publish are absent on every member: they split nothing, and no
// value is invented for them; id-less copies record null
const absent = grouped([
  mk("g1", { unpublished_flag: true }),
  mk("g2", { unpublished_flag: false }),
  { name: "Goblin", tapped: false, power: 1, toughness: 1, damage: 0 },
  { name: "Goblin", tapped: false, power: 1, toughness: 1, damage: 0 },
]);
// a copy the decision offers stays in its group (the badge grammar addresses it); a combat
// preview target and every face-down copy keep their own tile and their object id
state.clickActive = true;
state.click = { objects: { t5: {} } };
state.combatPreview = { creatureOutcomes: { t7: {} } };
const own = grouped(batch.slice(0, 12));
const faceDown = grouped([
  mk("f1", { name: "(verdeckt)", face_down: true }),
  mk("f2", { name: "(verdeckt)", face_down: true }),
]);
console.log(JSON.stringify({
  accCounts: acc.map((g) => g.count),
  accIdsOk: acc.every((g) => g.objectIds.length === g.count),
  accUnion: acc.flatMap((g) => g.objectIds).sort(),
  accExpected: batch.map((c) => c.object_id).sort(),
  ctCounts: ct.map((g) => g.count).sort(),
  seatCounts: seats.map((g) => g.count).sort(),
  absentCounts: absent.map((g) => g.count),
  absentKeys: Object.keys(absent[0]).sort(),
  absentIds: absent.map((g) => g.objectIds),
  ownSingles: own.filter((g) => g.count === 1).map((g) => g.objectIds[0]).sort(),
  ownGroupIds: own.filter((g) => g.count > 1).flatMap((g) => g.objectIds).sort(),
  ownTotal: own.reduce((sum, g) => sum + g.count, 0),
  faceDown: faceDown.map((g) => [g.count, g.objectIds]),
}));
"""
    )
    assert out["accCounts"] == [12, 10, 8]
    assert out["accIdsOk"] is True
    assert out["accUnion"] == out["accExpected"]
    assert out["ctCounts"] == [1, 1, 2]
    assert out["seatCounts"] == [1, 1, 2]
    assert out["absentCounts"] == [2, 2]
    assert out["absentKeys"] == ["card", "count", "objectIds"]
    assert out["absentIds"] == [["g1", "g2"], [None, None]]
    assert out["ownSingles"] == ["t7"]
    assert "t5" in out["ownGroupIds"] and len(out["ownGroupIds"]) == 11
    assert out["ownTotal"] == 12
    assert out["faceDown"] == [[1, ["f1"]], [1, ["f2"]]]


def test_group_tile_names_members_but_is_not_a_click_target() -> None:
    out = _aggregation_harness(
        """
const ids = Array.from({ length: 12 }, (_, i) => `t${i + 1}`);
const card = { object_id: "t1", name: "Soldier", tapped: false, power: 1, toughness: 1, damage: 0 };
const group = permanentTile({ card, count: 12, objectIds: ids }, null).options;
const single = permanentTile({ card, count: 1, objectIds: ["t1"] }, null).options;
console.log(JSON.stringify({
  group: { count: group.count, objectId: group.objectId, memberIds: group.memberIds },
  single: { objectId: single.objectId, memberIds: single.memberIds },
}));
"""
    )
    assert out["group"] == {
        "count": 12,
        "objectId": None,
        "memberIds": [f"t{i + 1}" for i in range(12)],
    }
    assert out["single"] == {"objectId": "t1", "memberIds": None}
    js = _text("partie.js")
    tile = _slice(js, "function cardTile(name, options = {}) {", "function grouped(cards) {")
    # member ids ride on data-member-ids, never on data-object-id (the motion pipeline and every
    # click lookup address data-object-id: a group tile must not be one of them)
    assert 'props["data-member-ids"]' in tile
    assert tile.count('props["data-object-id"] = options.objectId') == 1


def test_land_creature_is_promoted_to_the_creature_row() -> None:
    out = _aggregation_harness(
        """
state.facts = {
  "Dryad Arbor": { type_line: "Land Creature — Forest Dryad" },
  "Forest": { type_line: "Basic Land — Forest" },
  "Creeping Tar Pit": { type_line: "Land" },
  "Soldier": { type_line: "Token Creature — Soldier" },
};
const names = ["Dryad Arbor", "Forest", "Creeping Tar Pit", "Soldier", "Unknown Card"];
console.log(JSON.stringify({
  lands: names.filter((n) => isLand(n) && !isLandCreature(n)),
  others: names.filter((n) => !isLand(n) || isLandCreature(n)),
}));
"""
    )
    # a printed-"Land" manland stays in the land row: the frame publishes no live card types
    assert out["lands"] == ["Forest", "Creeping Tar Pit"]
    assert out["others"] == ["Dryad Arbor", "Soldier", "Unknown Card"]
    seat = _slice(_text("partie.js"), "function seatPanel(", "function seatAria(")
    assert "isLand(card.name) && !isLandCreature(card.name)" in seat
    assert "!isLand(card.name) || isLandCreature(card.name)" in seat


# ---- #1938 (MP-13): the badge grammar for groups of identical permanents ---------------------
# Tile click = one copy when the engine names it (or offers just one), a fan of single copies when
# it offers several, count badge = all copies, right-click on the badge or G = exact number K, and
# at multi-target prompts the group fans out by itself. The pure layer (badge_ux.js) only maps
# gestures onto object ids and option ids the engine published; the attack plan (attack with
# exactly K copies) answers one declare-attacker decision at a time with the one option that
# decision offers and ends fail-closed otherwise. Folded into this file on purpose (shard limit).

_BADGE_PARTIE_JS = STATIC / "partie.js"
_BADGE_UX_JS = STATIC / "badge_ux.js"
_BADGE_BOARDCLICK_JS = STATIC / "boardclick.js"
_BADGE_PARTIE_HTML = STATIC / "partie.html"
_BADGE_PARTIE_CSS = STATIC / "partie.css"


def _badge_run_node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node binary unavailable")
    proc = subprocess.run([node, "-"], input=script, capture_output=True, text=True, check=False)
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1])


def _badge_pure(extra: str) -> dict:
    badge = _BADGE_UX_JS.read_text(encoding="utf-8")
    boardclick = _BADGE_BOARDCLICK_JS.read_text(encoding="utf-8")
    script = f"""
{boardclick}
{badge}
// A table with four seats; seat 0 is the human. 30 identical Soldier tokens on seat 0.
const tokens = Array.from({{ length: 30 }}, (_, i) => ({{ object_id: `t${{i + 1}}`, name: "Soldier" }}));
const pilotState = {{
  players: [
    {{ seat: 0, battlefield: tokens, hand: [], command: [], graveyard: [], exile: [] }},
    {{ seat: 1, battlefield: [], hand: [], command: [], graveyard: [], exile: [] }},
    {{ seat: 2, battlefield: [], hand: [], command: [], graveyard: [], exile: [] }},
    {{ seat: 3, battlefield: [], hand: [], command: [], graveyard: [], exile: [] }},
  ],
  stack: [],
}};
function attackerPending(askedId) {{
  const options = [];
  for (const s of [1, 2, 3]) {{
    options.push({{
      option_id: `atk-${{askedId}}-p${{s}}`, option_type: "declare_attacker",
      label: `Soldier attacks Full Game Seat ${{s + 1}}`,
      metadata: {{ object_id: askedId, defender_id: `p${{s}}`, name: "Soldier" }},
    }});
  }}
  options.push({{
    option_id: `hold-${{askedId}}`, option_type: "hold_attacker",
    label: "Soldier does not attack",
    metadata: {{ object_id: askedId, name: "Soldier" }},
  }});
  return {{
    decision_id: `da-${{askedId}}`, decision_class: "declare_attacker", seat: 0, actor_id: "p0",
    minimum_selections: 1, maximum_selections: 1, context: {{}},
    legal_options: options, pilot_state: pilotState,
  }};
}}
const group30 = {{
  name: "Soldier", count: 30, firstId: "t1",
  memberIds: tokens.map((t) => t.object_id),
}};
{extra}
"""
    return _badge_run_node(script)


def test_badge_attack_plan_acceptance_12_of_30_tokens() -> None:
    out = _badge_pure(
        """
// The grammar on the first attacker question (the engine asks about t1):
const first = attackerPending("t1");
const model1 = StudioBoardClick.build(first);
const view1 = StudioBadgeUX.describeGroup(group30, model1, [], 1);
const choices = StudioBadgeUX.countChoices(group30, model1, [], 1);
const defenders = StudioBadgeUX.attackDefenderOptions(first);
// Asked precedence, end to end: on the t7 question the tile click addresses t7, not t1.
// (The attacker model carries only the asked copy, so this pins the wiring; the precedence
// rule itself — two offered copies, the asked one wins — is pinned on the pure layer in
// test_primary_id_asked_precedence_pure_layer.)
const model7 = StudioBoardClick.build(attackerPending("t7"));
const primary7 = StudioBadgeUX.primaryId(group30, model7);

// Acceptance: attack seat 3 (defender p2) with exactly 12 of the 30 tokens. The plan answers
// the per-creature questions as the engine asks them, then ends complete.
const plan = { name: "Soldier", memberIds: group30.memberIds, defenderId: "p2",
               defenderLabel: "Sitz 3", seat: 0, total: 12, remaining: 12, answered: 0 };
const sent = [];
let endReason = null;
for (let i = 1; i <= 30; i += 1) {
  const step = StudioBadgeUX.attackPlanStep(plan, attackerPending(`t${i}`));
  if (step.action === "send") { sent.push(step.optionId); plan.remaining = step.remainingAfter; plan.answered += 1; }
  else { endReason = step.reason; break; }
}
// Fail-closed shapes:
const alien = attackerPending("t1");
alien.legal_options = alien.legal_options.map((o) => ({ ...o, metadata: { ...o.metadata, object_id: "bear9" } }));
const alienStep = StudioBadgeUX.attackPlanStep(
  { ...plan, remaining: 3 }, alien);
const noDef = attackerPending("t5");
noDef.legal_options = noDef.legal_options.filter((o) => o.option_type === "hold_attacker" ||
  (o.metadata && o.metadata.defender_id !== "p2"));
const noDefStep = StudioBadgeUX.attackPlanStep({ ...plan, remaining: 3 }, noDef);
const wrongClass = StudioBadgeUX.attackPlanStep({ ...plan, remaining: 3 },
  { decision_id: "x", decision_class: "priority", seat: 0, legal_options: [] });
const wrongSeat = StudioBadgeUX.attackPlanStep({ ...plan, remaining: 3 },
  { ...attackerPending("t5"), seat: 1 });

console.log(JSON.stringify({
  modelKind: model1.kind, modelAsked: model1.asked,
  badgeAction: view1.badgeAction, menu: view1.menu, offeredCount: view1.offeredCount,
  choicesKind: choices.kind, choicesCount: choices.counts.length, choicesMax: Math.max(...choices.counts),
  defenders: defenders.map((d) => d.defenderId),
  primary7,
  sent, answered: plan.answered, endReason,
  alienStep, noDefStep, wrongClass, wrongSeat,
}));
"""
    )

    assert out["modelKind"] == "attacker"
    assert out["modelAsked"] == "t1"
    assert out["badgeAction"] == "choose"
    assert out["menu"] is True
    # only the asked copy carries an entry in an attacker decision; the plan spans the rest
    assert out["offeredCount"] == 1
    assert out["choicesKind"] == "attack"
    assert out["choicesCount"] == 30 and out["choicesMax"] == 30
    assert out["defenders"] == ["p1", "p2", "p3"]
    assert out["primary7"] == "t7"

    assert out["sent"] == [f"atk-t{i}-p2" for i in range(1, 13)]
    assert out["answered"] == 12
    assert out["endReason"] == "complete"

    assert out["alienStep"] == {"action": "end", "reason": "asked-not-in-group"}
    assert out["noDefStep"] == {"action": "end", "reason": "defender-not-offered"}
    assert out["wrongClass"] == {"action": "end", "reason": "decision-class"}
    assert out["wrongSeat"] == {"action": "end", "reason": "seat"}


def test_badge_distribution_fan_and_selection_grammar() -> None:
    out = _badge_pure(
        """
// A staged choice over two identical Bears and a Wolf (the target step of a distribution:
// the two identical creatures must be selectable individually).
const bearState = {
  players: [
    { seat: 0, battlefield: [
      { object_id: "b1", name: "Bear" }, { object_id: "b2", name: "Bear" }, { object_id: "w1", name: "Wolf" },
    ], hand: [], command: [], graveyard: [], exile: [] },
  ],
  stack: [],
};
function choosePending(minSel, maxSel, ids) {
  return {
    decision_id: "c1", decision_class: "choose_object", seat: 0, actor_id: "p0",
    minimum_selections: minSel, maximum_selections: maxSel, context: {},
    legal_options: ids.map((id) => ({
      option_id: id, option_type: "choose_object", label: `Choose ${id}`, metadata: { object_id: id },
    })),
    pilot_state: bearState,
  };
}
const staged = choosePending(2, 2, ["b1", "b2", "w1"]);
const stagedModel = StudioBoardClick.build(staged);
const bears = { name: "Bear", count: 2, firstId: "b1", memberIds: ["b1", "b2"] };
const view = StudioBadgeUX.describeGroup(bears, stagedModel, [], 2);
const fan = StudioBadgeUX.fanState(bears, stagedModel, { open: [], collapsed: [] }, [], 2);
const fanCollapsed = StudioBadgeUX.fanState(bears, stagedModel,
  { open: [], collapsed: [StudioBadgeUX.groupKey(bears)] }, [], 2);
const badgeEmpty = StudioBadgeUX.badgeSelection(bears, stagedModel, [], 2);
const badgeFull = StudioBadgeUX.badgeSelection(bears, stagedModel, ["b1", "b2"], 2);
const exactOne = StudioBadgeUX.exactKSelection(bears, stagedModel, ["b2"], 2, 1);
const resolveB2 = StudioBoardClick.resolve(staged, stagedModel, { type: "object", id: "b2" });

// Selection limit: five offered copies, at most three selections.
const fiveIds = ["t1", "t2", "t3", "t4", "t5"];
const fiveState = { players: [{ seat: 0, battlefield: fiveIds.map((id) => ({ object_id: id, name: "Soldier" })),
  hand: [], command: [], graveyard: [], exile: [] }], stack: [] };
const fivePending = { ...choosePending(0, 3, fiveIds), pilot_state: fiveState };
const fiveModel = StudioBoardClick.build(fivePending);
const five = { name: "Soldier", count: 5, firstId: "t1", memberIds: fiveIds };
const badgeFive = StudioBadgeUX.badgeSelection(five, fiveModel, [], 3);
const exactFive = StudioBadgeUX.exactKSelection(five, fiveModel, [], 3, 5);

// Single-choice prompt: no "all" — the fan is the grammar's answer.
const single = choosePending(1, 1, ["b1", "b2", "w1"]);
const singleModel = StudioBoardClick.build(single);
const singleView = StudioBadgeUX.describeGroup(bears, singleModel, [], 1);
const singleBadge = StudioBadgeUX.badgeSelection(bears, singleModel, [], 1);
const singleChoices = StudioBadgeUX.countChoices(bears, singleModel, [], 1);

console.log(JSON.stringify({
  stagedMode: stagedModel.mode, stagedKind: stagedModel.kind,
  view: { badgeAction: view.badgeAction, fanAuto: view.fanAuto, primaryId: view.primaryId, offeredCount: view.offeredCount },
  fan: fan.fan, fanCollapsed: fanCollapsed.fan,
  badgeEmpty, badgeFull, exactOne, resolveB2,
  badgeFive, exactFive,
  singleView: { badgeAction: singleView.badgeAction, fanAuto: singleView.fanAuto },
  singleBadge, singleChoicesKind: singleChoices.kind,
}));
"""
    )

    assert out["stagedMode"] == "staged"
    assert out["stagedKind"] == "target"
    assert out["view"] == {
        "badgeAction": "all",
        "fanAuto": True,
        "primaryId": None,  # two copies offered, none named: no copy is picked for the human
        "offeredCount": 2,
    }
    # the fan opens on its own at the multi-target prompt and collapses back on demand
    assert out["fan"] is True
    assert out["fanCollapsed"] is False

    assert out["badgeEmpty"] == {
        "add": ["b1", "b2"],
        "remove": [],
        "shortfall": 0,
        "offeredCount": 2,
    }
    assert out["badgeFull"] == {
        "add": [],
        "remove": ["b1", "b2"],
        "shortfall": 0,
        "offeredCount": 2,
    }
    assert out["exactOne"] == {
        "add": ["b1"],
        "remove": ["b2"],
        "chosen": 1,
        "shortfall": 0,
        "offeredCount": 2,
    }
    # in the fan each copy stays individually addressable through the existing click layer
    assert out["resolveB2"] == {"action": "toggle", "optionId": "b2"}

    assert out["badgeFive"]["add"] == ["t1", "t2", "t3"]
    assert out["badgeFive"]["shortfall"] == 2
    assert out["exactFive"]["chosen"] == 3
    assert out["exactFive"]["shortfall"] == 2

    assert out["singleView"] == {"badgeAction": "fan", "fanAuto": False}
    assert out["singleBadge"]["add"] == []
    assert out["singleChoicesKind"] == "none"


def test_badge_degradation_without_full_membership() -> None:
    out = _badge_pure(
        """
const first = attackerPending("t1");
const model = StudioBoardClick.build(first);
// The shape on a build without #1935: the group entry knows only its first card.
const noMembers = { name: "Soldier", count: 30, firstId: "t1", memberIds: null };
const viewNo = StudioBadgeUX.describeGroup(noMembers, model, [], 1);
const fanNo = StudioBadgeUX.fanState(noMembers, model, { open: [], collapsed: [] }, [], 1);
const badgeNo = StudioBadgeUX.badgeSelection(noMembers, model, [], 1);
// A member list with an unpublished slot (id-less frame copies) is not full membership.
const holey = { name: "Soldier", count: 3, firstId: "t1", memberIds: ["t1", null, "t3"] };
const viewHoley = StudioBadgeUX.describeGroup(holey, model, [], 1);
// A member list shorter than the count is not full membership either.
const short = { name: "Soldier", count: 3, firstId: "t1", memberIds: ["t1", "t2"] };
console.log(JSON.stringify({
  knownNo: StudioBadgeUX.knownIds(noMembers),
  fullNo: StudioBadgeUX.fullMembership(noMembers),
  viewNo: { badgeAction: viewNo.badgeAction, menu: viewNo.menu, fanAuto: viewNo.fanAuto, primaryId: viewNo.primaryId },
  fanNo: fanNo.fan,
  badgeNo,
  knownHoley: StudioBadgeUX.knownIds(holey),
  fullHoley: StudioBadgeUX.fullMembership(holey),
  viewHoley: { badgeAction: viewHoley.badgeAction, primaryId: viewHoley.primaryId },
  fullShort: StudioBadgeUX.fullMembership(short),
}));
"""
    )

    assert out["knownNo"] == ["t1"]
    assert out["fullNo"] is False
    # the tile click still works on the first offered copy; everything else stays off
    assert out["viewNo"] == {
        "badgeAction": "none",
        "menu": False,
        "fanAuto": False,
        "primaryId": "t1",
    }
    assert out["fanNo"] is False
    assert out["badgeNo"]["add"] == []
    assert out["knownHoley"] == ["t1", "t3"]
    assert out["fullHoley"] is False
    assert out["viewHoley"] == {"badgeAction": "none", "primaryId": "t1"}
    assert out["fullShort"] is False


def test_badge_primary_id_asked_precedence_pure_layer() -> None:
    # The precedence rule itself, pinned on the pure layer with a hand-built model in which
    # TWO copies are offered at once. The end-to-end tests cannot reach this branch: in a real
    # attacker/blocker decision the click model carries only the asked copy, so "the asked
    # copy wins" there degenerates to "the only offered copy". Here both copies carry an
    # entry, so removing the precedence line in primaryId must turn this test red.
    badge = _BADGE_UX_JS.read_text(encoding="utf-8")
    script = f"""
{badge}
const group = {{ name: "Soldier", count: 2, firstId: "t1", memberIds: ["t1", "t2"] }};
const entry = (id) => ({{ optionIds: ["opt-" + id] }});
const both = (asked) => ({{ kind: "target", mode: "staged", asked,
  objects: {{ t1: entry("t1"), t2: entry("t2") }} }});
console.log(JSON.stringify({{
  askedSecond: StudioBadgeUX.primaryId(group, both("t2")),
  askedFirst: StudioBadgeUX.primaryId(group, both("t1")),
  noAsked: StudioBadgeUX.primaryId(group, both(null)),
  askedOutside: StudioBadgeUX.primaryId(group, both("t9")),
  askedNotOffered: StudioBadgeUX.primaryId(group,
    {{ kind: "target", mode: "staged", asked: "t2", objects: {{ t1: entry("t1") }} }}),
  noneOffered: StudioBadgeUX.primaryId(group,
    {{ kind: "target", mode: "staged", asked: "t2", objects: {{}} }}),
  viewAsked: StudioBadgeUX.describeGroup(group, both("t2"), [], 2).primaryId,
}}));
"""
    out = _badge_run_node(script)
    # the asked copy wins over member order, in both directions
    assert out["askedSecond"] == "t2"
    assert out["askedFirst"] == "t1"
    # several offered copies and none named: no copy is picked (never "the first one"); the
    # human chooses in the fan
    assert out["noAsked"] is None
    # an asked id outside the group never wins; with two copies offered nothing is picked
    assert out["askedOutside"] is None
    # an asked copy the decision does not offer never wins either: the one offered copy is
    # the only unambiguous address
    assert out["askedNotOffered"] == "t1"
    # nothing offered: no primary copy, never a guessed id
    assert out["noneOffered"] is None
    # the group view carries the same precedence
    assert out["viewAsked"] == "t2"


def test_badge_count_choices_respect_the_selection_limit() -> None:
    # The right-click menu must not offer counts the decision's selection limit forbids
    # (display = execution): a staged choice with maximum_selections 1 offers only K = 1,
    # even though five copies are on offer and the minimum is 0.
    out = _badge_pure(
        """
function choosePending(minSel, maxSel, ids) {
  return {
    decision_id: "c1", decision_class: "choose_object", seat: 0, actor_id: "p0",
    minimum_selections: minSel, maximum_selections: maxSel, context: {},
    legal_options: ids.map((id) => ({
      option_id: id, option_type: "choose_object", label: `Choose ${id}`, metadata: { object_id: id },
    })),
    pilot_state: pilotState,
  };
}
const fiveIds = ["t1", "t2", "t3", "t4", "t5"];
const five = { name: "Soldier", count: 5, firstId: "t1", memberIds: fiveIds };
const buildModel = (maxSel) => StudioBoardClick.build(choosePending(0, maxSel, fiveIds));
const capOneImmediate = buildModel(1);
const stagedCapOne = { ...capOneImmediate, mode: "staged" };
const choicesFor = (maxSel) => StudioBadgeUX.countChoices(five, buildModel(maxSel), [], maxSel);
console.log(JSON.stringify({
  capOneMode: capOneImmediate.mode,
  capOneImmediate: StudioBadgeUX.countChoices(five, capOneImmediate, [], 1),
  capOneStaged: StudioBadgeUX.countChoices(five, stagedCapOne, [], 1),
  capThree: choicesFor(3), capNine: choicesFor(9), capZero: choicesFor(0),
}));
"""
    )

    # Up-to-1 (min=0, max=1) is now 1-click immediate (fan picks a single copy directly),
    # while a staged model capped at 1 still enforces cap=1 on countChoices.
    assert out["capOneMode"] == "immediate"
    assert out["capOneImmediate"] == {"kind": "none", "counts": [], "offeredCount": 5}
    assert out["capOneStaged"] == {"kind": "select", "counts": [1], "offeredCount": 5}
    assert out["capThree"] == {"kind": "select", "counts": [1, 2, 3], "offeredCount": 5}
    # a limit above the copies on offer changes nothing, and neither does no published
    # limit (maximum_selections 0): every offered count is on the menu
    assert out["capNine"] == {"kind": "select", "counts": [1, 2, 3, 4, 5], "offeredCount": 5}
    assert out["capZero"] == {"kind": "select", "counts": [1, 2, 3, 4, 5], "offeredCount": 5}


def test_badge_grouped_keeps_offered_twins_in_the_group() -> None:
    js = _BADGE_PARTIE_JS.read_text(encoding="utf-8")
    grouped_src = _slice(js, "function grouped(cards) {", "function permanentTile(")
    script = f"""
let state = {{ frames: [], clickActive: false, click: {{ objects: {{}} }}, combatPreview: null, facts: {{}} }};
{grouped_src}
const batch = Array.from({{ length: 12 }}, (_, i) => (
  {{ object_id: `t${{i + 1}}`, name: "Soldier", tapped: false, power: 1, toughness: 1, damage: 0 }}));

// The grammar premise: a copy the current decision points at stays in its group — the tile
// click addresses it deterministically instead of splitting the group into single tiles.
state.clickActive = true;
state.click = {{ objects: {{ t5: {{}} }} }};
const withClick = grouped(batch).map((g) => g.count);
state.clickActive = false;
state.click = {{ objects: {{}} }};
const plain = grouped(batch).map((g) => g.count);

// The combat-preview split stays: a copy with a per-copy preview outcome is its own tile.
state.combatPreview = {{ creatureOutcomes: {{ t5: {{ outcome: "dies", text: "" }} }} }};
const withPreview = grouped(batch).map((g) => g.count).sort((a, b) => a - b);

console.log(JSON.stringify({{ withClick, plain, withPreview }}));
"""
    out = _badge_run_node(script)
    assert out["withClick"] == [12]
    assert out["plain"] == [12]
    assert out["withPreview"] == [1, 11]


_BADGE_DOM_STUB = """
function makeEl(tag) {
  const el = {
    nodeType: 1, tagName: String(tag || "div").toUpperCase(), className: "", dataset: {},
    children: [], style: {}, hidden: false, _attrs: {}, _listeners: {},
    setAttribute(k, v) { this._attrs[k] = String(v); },
    getAttribute(k) { return k in this._attrs ? this._attrs[k] : null; },
    append(...kids) {
      for (const kid of kids.flat()) {
        if (kid === null || kid === undefined || kid === false) continue;
        this.children.push(kid);
      }
    },
    addEventListener(type, fn) { (this._listeners[type] = this._listeners[type] || []).push(fn); },
    fire(type, extra) {
      const event = Object.assign({ target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} }, extra || {});
      for (const fn of this._listeners[type] || []) fn(event);
      if (typeof this["on" + type] === "function") this["on" + type](event);
    },
  };
  return el;
}
const document = {
  createElement: (tag) => makeEl(tag),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
};
"""


def _badge_tile(extra: str) -> dict:
    js = _BADGE_PARTIE_JS.read_text(encoding="utf-8")
    badge = _BADGE_UX_JS.read_text(encoding="utf-8")
    boardclick = _BADGE_BOARDCLICK_JS.read_text(encoding="utf-8")
    h_src = _slice(js, "function h(tag, props, ...children) {", "async function api(")
    helpers = _slice(js, "const SELECTING_KINDS", "function focusClickKey")
    staged_src = _slice(js, "function isStagedManaSource(objectId) {", "function cardTile(")
    tile_src = _slice(js, "function cardTile(name, options = {}) {", "function grouped(cards) {")
    script = f"""
{_BADGE_DOM_STUB}
let state = {{
  frames: [], index: 0, clickActive: true, click: null, selectedOptions: [],
  pendingDecision: null, facts: {{}}, noImage: new Set(), suppressNextClickUntil: 0,
  stagedHand: null, combatPreview: null, ff: {{ on: false }}, submitting: false,
}};
{h_src}
{boardclick}
{badge}
const localizeActionText = (t) => t;
{helpers}
{staged_src}
const boardClickCalls = [];
function boardClick(target, anchor) {{ boardClickCalls.push(target); }}
const gestureCalls = [];
function groupBadgeGesture(anchor, group, action) {{ gestureCalls.push({{ kind: "badge", action }}); }}
function openGroupMenu(anchor, group) {{ gestureCalls.push({{ kind: "menu" }}); }}
const fanCalls = [];
function openFan(group) {{ fanCalls.push(StudioBadgeUX.groupKey(group)); }}
function hover() {{}}
function bindCardZoom() {{}}
function cardFace(name) {{ return h("div", {{ class: "nocard" }}, name); }}
{tile_src}
{extra}
"""
    return _badge_run_node(script)


def test_badge_group_tile_never_picks_between_offered_copies() -> None:
    out = _badge_tile(
        """
// Staged choice over two identical Bears (distribution target step): the engine offers both.
const mk = (ids) => ({
  decision_id: "c1", decision_class: "choose_object", seat: 0, actor_id: "p0",
  minimum_selections: 2, maximum_selections: 2, context: {},
  legal_options: ids.map((id) => ({
    option_id: id, option_type: "choose_object", label: `Choose ${id}`, metadata: { object_id: id },
  })),
  pilot_state: { players: [{ seat: 0, battlefield: [
    { object_id: "b1", name: "Bear" }, { object_id: "b2", name: "Bear" },
  ], hand: [], command: [], graveyard: [], exile: [] }], stack: [] },
});
const group = { name: "Bear", count: 2, firstId: "b1", memberIds: ["b1", "b2"] };
const tileFor = (pending) => {
  state.pendingDecision = pending;
  state.click = StudioBoardClick.build(pending);
  return cardTile("Bear", { count: 2, memberIds: ["b1", "b2"], group });
};

// both copies offered: the tile is a fan opener, a click picks nothing and sends nothing
const both = tileFor(mk(["b1", "b2"]));
both.fire("click");
const bothClicks = boardClickCalls.length;
const bothFans = fanCalls.slice();
const bothKey = both.getAttribute("data-click-key");
const bothAria = both.getAttribute("aria-label");
const badge = both.children.find((c) => (c.className || "").includes("badge-all"));
const bothDataIds = both.getAttribute("data-member-ids");
if (badge) badge.fire("click");
const gestures = gestureCalls.map((g) => `${g.kind}:${g.action || ""}`);

// exactly one copy offered: that copy is no choice, the tile click addresses it
boardClickCalls.length = 0;
const one = tileFor(mk(["b2"]));
one.fire("click");
const oneClicks = boardClickCalls.map((c) => c.id);

// a copy without a published id: member list not full, no fan, no badge gestures, and a group
// that still shows several offered copies stays inert instead of guessing
const holey = tileFor(mk(["b1", "b2"]));
const holeyGroup = { name: "Bear", count: 2, firstId: "b1", memberIds: ["b1", null] };
const holeyTile = cardTile("Bear", { count: 2, memberIds: ["b1", null], group: holeyGroup });
const holeyBadge = holeyTile.children.find((c) => (c.className || "").includes("badge"));
const bare = cardTile("Bear", { count: 2, memberIds: null, group: { name: "Bear", count: 2, firstId: "b1", memberIds: null } });

console.log(JSON.stringify({
  bothTag: both.tagName, bothClicks, bothFans, bothKey, bothAria, bothDataIds, gestures, oneClicks,
  holeyDataIds: holeyTile.getAttribute("data-member-ids"),
  holeyBadgeAll: holeyBadge ? holeyBadge.className.includes("badge-all") : null,
  holeyBadgeTitle: holeyBadge ? holeyBadge.getAttribute("title") : null,
  bareDataIds: bare.getAttribute("data-member-ids"),
}));
"""
    )

    assert out["bothTag"] == "BUTTON"
    assert out["bothDataIds"] == "b1,b2"
    assert out["bothClicks"] == 0  # no copy is picked for the human
    assert out["bothFans"] == ["m:b1,b2"]  # the click opens the fan of single copies
    assert out["bothKey"] == "grp:m:b1,b2"
    assert "the engine offers 2 of them" in out["bothAria"]
    assert out["gestures"] == ["badge:all"]  # the badge selects offered copies, staged only
    assert out["oneClicks"] == ["b2"]
    assert out["holeyDataIds"] == "b1"  # a slot without a published id is dropped, never invented
    assert out["holeyBadgeAll"] is False
    assert "does not publish an id" in out["holeyBadgeTitle"]  # the disabled badge says why
    assert out["bareDataIds"] is None


def test_badge_card_tile_asked_copy_wins_the_tile_click() -> None:
    out = _badge_tile(
        """
// Attacker question about the second of three tokens: the tile click must address the asked
// copy (t2), and the badge offers the exact-K attack flow.
const tokens = ["t1", "t2", "t3"].map((id) => ({ object_id: id, name: "Soldier" }));
const pending = {
  decision_id: "da-t2", decision_class: "declare_attacker", seat: 0, actor_id: "p0",
  minimum_selections: 1, maximum_selections: 1, context: {},
  legal_options: [
    { option_id: "atk-t2-p1", option_type: "declare_attacker", label: "Soldier attacks Full Game Seat 2",
      metadata: { object_id: "t2", defender_id: "p1", name: "Soldier" } },
    { option_id: "hold-t2", option_type: "hold_attacker", label: "Soldier does not attack",
      metadata: { object_id: "t2", name: "Soldier" } },
  ],
  pilot_state: { players: [
    { seat: 0, battlefield: tokens, hand: [], command: [], graveyard: [], exile: [] },
    { seat: 1, battlefield: [], hand: [], command: [], graveyard: [], exile: [] },
  ], stack: [] },
};
state.pendingDecision = pending;
state.click = StudioBoardClick.build(pending);
const group = { name: "Soldier", count: 3, firstId: "t1", memberIds: ["t1", "t2", "t3"] };
const tile = cardTile("Soldier", { count: 3, memberIds: ["t1", "t2", "t3"], group });
const badge = tile.children.find((c) => (c.className || "").includes("badge-all"));
tile.fire("click");
const clicks = boardClickCalls.map((c) => c.id);
if (badge) badge.fire("click");
// G on the focused tile opens the group menu (right-click on the tile stays the card zoom)
tile.fire("keydown", { key: "g" });
tile.fire("keydown", { key: "g", ctrlKey: true });
console.log(JSON.stringify({
  clicks,
  badgeAction: gestureCalls.filter((g) => g.kind === "badge").map((g) => g.action),
  menus: gestureCalls.filter((g) => g.kind === "menu").length,
  aria: tile.getAttribute("aria-label"),
}));
"""
    )

    assert out["clicks"] == ["t2"]
    assert out["badgeAction"] == ["choose"]
    assert out["menus"] == 1  # plain G only; G with a modifier is not ours
    assert "group of 3 copies" in out["aria"] and "press G" in out["aria"]


def test_badge_wiring_static_guards() -> None:
    js = _BADGE_PARTIE_JS.read_text(encoding="utf-8")
    html = _BADGE_PARTIE_HTML.read_text(encoding="utf-8")
    css = _BADGE_PARTIE_CSS.read_text(encoding="utf-8")
    badge = _BADGE_UX_JS.read_text(encoding="utf-8")

    # the pure layer loads before the page script that wires it
    assert html.index('src="boardclick.js"') < html.index('src="badge_ux.js"')
    assert html.index('src="badge_ux.js"') < html.index('src="partie.js"')

    # badge_ux.js stays a pure projection module like board_ux.js / boardclick.js
    for sink in ("document.", "window.", "fetch(", "eval(", "innerHTML"):
        assert sink not in badge, f"badge_ux.js must stay pure, found {sink}"

    # the wiring is in place: grammar view on the tile, membership attribute, fan rendering in
    # the seat rows, the group menu, and the attack-plan hook behind the auto-pay hook
    assert "StudioBadgeUX.describeGroup" in js
    assert 'props["data-member-ids"]' in js
    assert "fanState" in js and "groupTiles(item, otherCards, frame)" in js
    assert "groupTiles(item, landCards, frame)" in js
    assert "openGroupMenu" in js and "attackPlanStep" in js
    hook = js.index("maybeApplyAttackPlan(pending)) return")
    autopay = js.index("maybeAutoPayMana(pending)) return")
    assert autopay < hook
    # the fan state is part of the seat render key, or collapsing a fan would not redraw
    assert "previewSig, fanSig," in js

    grouped_src = _slice(js, "function grouped(cards) {", "function permanentTile(")
    assert "state.click.objects" not in grouped_src  # the click split is superseded by the grammar
    assert "previewOwn" in grouped_src  # the combat-preview split stays
    assert "faceDownOwn" in grouped_src  # a face-down permanent is never part of a group
    # a group never answers a decision on its own: the only submit of the grammar is the attack
    # plan, which sends one option the decision offered per decision
    grammar = _slice(js, "// ---- group badge grammar (#1938", "// ---- table ---")
    assert grammar.count("submitHumanChoice(") == 1
    assert "selected_option_ids: [step.optionId]" in grammar
    for forbidden in ("legal_options[0]", "Math.random", "offered[0]"):
        assert forbidden not in grammar

    assert ".badge.count.badge-all" in css
    assert ".fan-collapse" in css
    assert ".attack-plan-pill" in css
    # #1977: no static will-change in the new rules, no layout-shifting transitions
    new_rules = "".join(
        line
        for line in css.splitlines()
        if "badge-all" in line or "fan-" in line or "group-" in line
    )
    assert "will-change" not in new_rules and "transition" not in new_rules

    # the human-seat guard of #1169 forbids the substring anywhere in partie.js; keep it that way
    assert "undo" not in js.lower()


def test_badge_a_limit_of_one_is_honoured_and_never_a_silent_no_op() -> None:
    out = _badge_pure(
        """
function choosePending(minSel, maxSel, ids) {
  return {
    decision_id: "c1", decision_class: "choose_object", seat: 0, actor_id: "p0",
    minimum_selections: minSel, maximum_selections: maxSel, context: {},
    legal_options: ids.map((id) => ({
      option_id: id, option_type: "choose_object", label: `Choose ${id}`, metadata: { object_id: id },
    })),
    pilot_state: pilotState,
  };
}
const ids = ["t1", "t2", "t3"];
const group = { name: "Soldier", count: 3, firstId: "t1", memberIds: ids };
// the decision offers the three copies and an outsider (t9) that is already selected; limit 1
const withOutsider = choosePending(0, 1, [...ids, "t9"]);
const builtModel = StudioBoardClick.build(withOutsider);
const model = { ...builtModel, mode: "staged" };
const exact = StudioBadgeUX.exactKSelection(group, model, ["t9"], 1, 2);
const all = StudioBadgeUX.badgeSelection(group, model, ["t9"], 1);
// immediate decision with a copy that has no published id: no gestures, and a reason
const immediate = StudioBoardClick.build(choosePending(1, 1, ids));
const holey = { name: "Soldier", count: 3, firstId: "t1", memberIds: ["t1", null, "t3"] };
const view = StudioBadgeUX.describeGroup(holey, immediate, [], 1);
console.log(JSON.stringify({
  builtMode: builtModel.mode,
  exact, all,
  holey: { badgeAction: view.badgeAction, menu: view.menu, reason: view.disabledReason, ambiguous: view.ambiguous },
}));
"""
    )
    assert out["builtMode"] == "immediate"
    # a second option would exceed the limit of 1: nothing is staged, the shortfall is reported
    assert out["exact"]["add"] == [] and out["exact"]["chosen"] == 0
    assert out["exact"]["shortfall"] == 2
    assert out["all"]["add"] == []
    assert out["holey"]["badgeAction"] == "none" and out["holey"]["menu"] is False
    assert "does not publish an id" in out["holey"]["reason"]


def test_badge_menu_shows_a_disabled_select_all_with_its_reason() -> None:
    js = _BADGE_PARTIE_JS.read_text(encoding="utf-8")
    menu = _slice(js, "function openGroupMenu(", "function openAttackDefenderMenu(")
    assert '"aria-disabled": "true"' in menu and "Select all copies (unavailable)" in menu
    assert 'view.badgeAction === "all" && allPossible >= 2' in menu
    assert 'allPossible === 1 ? "selection" : "selections"' in menu


def test_badge_group_tiles_keep_drop_and_arrow_lookups_through_their_members() -> None:
    js = _BADGE_PARTIE_JS.read_text(encoding="utf-8")
    # no raw data-object-id lookup is left in the targeting code: each goes through the helpers
    # that fall back to the group tile (members / primary copy)
    for raw in (
        'querySelector(`[data-object-id="${target.id}"]`)',
        'querySelector(`[data-object-id="${state.click.asked}"]`)',
        'querySelector(`[data-object-id="${optionId}"]`)',
        'node.closest("[data-object-id]")',
    ):
        assert raw not in js.replace(
            'const own = document.querySelector(`[data-object-id="${id}"]`);', ""
        ).replace('const own = node.closest("[data-object-id]");', "")
    assert 'props["data-primary-id"] = effectiveObjectId' in js
    out = _node_stdin(
        """
const els = [
  { dataset: { memberIds: "a,b,c" }, tag: "group" },
];
const document = { querySelector: () => null, querySelectorAll: () => els };
"""
        + _slice(js, "function objectElementFor(id) {", "function elementForBoardTarget(")
        + """
const node = (ownId, primary) => ({ closest: (sel) => (sel === "[data-object-id]" ? (ownId ? { dataset: { objectId: ownId } } : null) : (primary ? { dataset: { primaryId: primary } } : null)) });
console.log(JSON.stringify({
  member: objectElementFor("b") && objectElementFor("b").tag, stranger: objectElementFor("z"),
  own: boardObjectIdOf(node("x", null)), group: boardObjectIdOf(node(null, "c")), none: boardObjectIdOf(node(null, null)),
}));
"""
    )
    assert out == {"member": "group", "stranger": None, "own": "x", "group": "c", "none": None}
