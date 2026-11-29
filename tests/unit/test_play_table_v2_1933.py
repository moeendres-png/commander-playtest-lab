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
    return _node(f"const M = require({src}); const out = (() => {{ {body} }})(); console.log(JSON.stringify(out));")


# ---- milestone 1: geometry -------------------------------------------------------------------


def test_card_size_floors_are_css_variables() -> None:
    css = _text("partie.css")
    for token in ("--card-w-own:72px", "--card-h-own:88px", "--card-w-opp:60px", "--card-h-opp:74px"):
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
    order = [html.index(f'src="{name}"') for name in ("table_layout.js", "stack_rail.js", "partie.js")]
    assert order == sorted(order)


def test_chrome_is_compacted_so_the_table_gets_the_height() -> None:
    css = _text("partie.css").replace(" ", "")
    # the game info is one ellipsised line, the control bar one row
    assert re.search(r"#top#game-info\{[^}]*white-space:nowrap", css)
    assert re.search(r"#controls\{[^}]*flex-wrap:nowrap", css)
    assert re.search(r"#controls\.replay-controls\{[^}]*flex-wrap:nowrap", css) or "#controls.replay-controls" in css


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
    assert out["n"] == 4  # three identical triggers stay three rows: the xN collapse is not built here
    assert out["orders"] == [1, 2, 3, 4]
    assert out["edges"] == ["edge-s1", "edge-s1", "edge-s1", "edge-s2"]
    assert out["top"] == [True, False, False, False]
    assert out["none"] == "edge-none"
    assert out["tab"] == ["log", "stack", "log", "stack"]


def test_stack_rail_css_has_seat_edges_for_all_six_seats() -> None:
    css = _text("partie.css").replace(" ", "")
    for seat in range(6):
        assert re.search(rf"\.stack-item\.edge-s{seat}\{{[^}}]*border-left[^}}]*--seat-{seat + 1}", css)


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
    assert out == {"totals": [16, 15, 14, 7], "pulse": [True, True, False, False], "none": 0, "junk": 0}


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
    assert out["tax"] == {"text": "—", "title": "provided by the engine once the bridge supports it"}
    assert out["casts"] == ["cast 3", "cast 0", None, None, None]


def test_no_tax_arithmetic_in_any_play_script() -> None:
    sink = re.compile(r"\btax\w*\s*[-+*/]|[-+*/]\s*\w*tax\b|\btax\w*\s*\)\s*[-+*/]", re.IGNORECASE)
    for name in ("partie.js", "seat_plate.js", "board_ux.js", "commander.js", "permanent_state.js", "table_layout.js", "stack_rail.js"):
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


def test_pilot_state_frame_keeps_face_down_controller_and_owner_when_the_engine_sends_them() -> None:
    js = _text("partie.js")
    body = js.split("function pilotStateToFrame(", 1)[1].split("const stack = ", 1)[0]
    for field in ("face_down", "controller_id", "owner_id"):
        assert field in body, field
