"""Tests for #1950 (MP-25): public grievance & grudge web.

The pair aggregation lives in StudioBoardUX.buildGrudgeWeb (board_ux.js) and is
driven here through the same Node harness pattern as the other PLAY packages.
Its only source is the engine-published commander status, projected by
partie.js (commanderRows) into frame.commanders: commander damage per ordered
seat pair, grouped per single commander (partner commanders stay separate),
plus the casts of the damaging commander (Bridge-Schema-Audit #1933 Q9).

The remaining report counters (removals, destroyed/exiled permanents per pair,
wipe attribution) are deliberately NOT built: no published source attributes
them to a causer, and plain-text log parsing is forbidden by the issue. The
honesty pins below fail if a derived counter ever reads battlefield, graveyard,
exile or answer text for the grudge web.

Pin scope, stated honestly (hardened after the fresh-eye review of b561fc778
found the original token pin section-local and bypassable): the load-bearing
guard is behavioural — fixtures that carry BOTH the full commander map AND
filled zones assert the exact edge set, so a zone-derived counter fails no
matter where its code lives or how it is named. The token scans are the
second layer, with deliberately scoped coverage: zone tokens are banned in
all of board_ux.js (no section of that module reads zone contents today; the
shared classifier's tokens classifyLogEntry/ansText stay section-scoped
because classifyLogEntry is legitimately defined in board_ux.js itself), and
all eight tokens are banned in partie.js's drawGrudgeLinks slice. The second
render call site sits inside seatPanel, which legitimately renders the zone
buttons, so no token scan can cover it — the behavioural pins (model level
and DOM level, both on zone-carrying frames) are its guard.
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


def _run_node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed, the board_ux/partie harness did not run")
    # Script via stdin ("node -"), not -e: the full harness exceeds ARG_MAX.
    result = subprocess.run([node, "-"], input=script, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def _board_js() -> str:
    return (STATIC / "board_ux.js").read_text(encoding="utf-8")


def _model_script(body: str) -> dict:
    # board_ux.js declares `const StudioBoardUX` at script level (not on window),
    # so the harness concatenates the source into the same scope, like #1947.
    return _run_node(_board_js() + "\nconst UX = StudioBoardUX;\n" + body)


# The projected frame.commanders shape, exactly as partie.js commanderRows
# builds it from pilot_state.commander_status: per seat the owned commanders
# (casts from the command zone, null when the engine published none) and the
# damage this seat received, one row per single commander.
_FRAME = """
const FRAME = { commanders: {
  0: { commanders: [{ name: "A1", casts: 2 }],
       received: [{ fromSeat: 2, fromName: "C1", total: 21 }] },
  1: { commanders: [{ name: "B1", casts: 3 }, { name: "B2", casts: null }],
       received: [{ fromSeat: 0, fromName: "A1", total: 12 }] },
  2: { commanders: [{ name: "C1", casts: 1 }],
       received: [
         { fromSeat: 0, fromName: "A1", total: 12 },
         { fromSeat: 1, fromName: "B1", total: 9 },
         { fromSeat: 1, fromName: "B2", total: 6 },
         { fromSeat: 3, fromName: "D1", total: 3 },
         { fromSeat: 2, fromName: "C1", total: 5 }
       ] },
  3: { commanders: [{ name: "D1", casts: 0 }],
       received: [
         { fromSeat: 0, fromName: "A1", total: 0 },
         { fromSeat: 1, fromName: "B-Ghost", total: 4 }
       ] }
} };
const seatName = (s) => `Seat ${s + 1}`;
"""


def test_grudge_web_pair_counters_are_exact_per_commander() -> None:
    out = _model_script(
        _FRAME
        + """
const web = UX.buildGrudgeWeb(FRAME, seatName);
console.log(JSON.stringify({
  edges: web.edges.map((e) => ({ from: e.from, to: e.to, totalDamage: e.totalDamage, label: e.label,
    parts: e.parts.map((p) => ({ name: p.name, damage: p.damage, casts: p.casts })) })),
  noMap: UX.buildGrudgeWeb({}, seatName),
  emptyMap: UX.buildGrudgeWeb({ commanders: {} }, seatName),
  arcLimit: UX.GRUDGE_ARC_LIMIT
}));
"""
    )
    assert out["arcLimit"] == 3
    assert out["noMap"] is None
    assert out["emptyMap"] == {"edges": []}
    edges = {(e["from"], e["to"]): e for e in out["edges"]}
    # The self-hit (C1 into its own seat) and the 0-damage row never become arcs.
    assert set(edges) == {(2, 0), (1, 2), (0, 1), (0, 2), (3, 2), (1, 3)}
    # Partner commanders stay separate parts of the pair arc; their damage is
    # listed per commander, and the casts join hits the damaging commander
    # itself (B2's casts are unpublished -> "casts unknown", never invented).
    pair = edges[(1, 2)]
    assert pair["parts"] == [
        {"name": "B1", "damage": 9, "casts": 3},
        {"name": "B2", "damage": 6, "casts": None},
    ]
    assert pair["totalDamage"] == 15
    assert pair["label"] == (
        "B1: 9 commander damage (3\u00d7 cast from the command zone); "
        "B2: 6 commander damage (casts unknown)"
    )
    # A received row whose commander is not in the owner's list keeps casts
    # unknown instead of borrowing another commander's number.
    assert edges[(1, 3)]["parts"] == [{"name": "B-Ghost", "damage": 4, "casts": None}]
    assert edges[(2, 0)]["label"] == "C1: 21 commander damage (1\u00d7 cast from the command zone)"
    # Ranking is strongest first; equal pair totals order by from/to seat.
    assert [(e["from"], e["to"]) for e in out["edges"]] == [
        (2, 0),
        (1, 2),
        (0, 1),
        (0, 2),
        (1, 3),
        (3, 2),
    ]


def test_grudge_arcs_for_seat_are_the_top3_strongest() -> None:
    out = _model_script(
        _FRAME
        + """
const web = UX.buildGrudgeWeb(FRAME, seatName);
const keys = (arcs) => arcs.map((e) => `${e.from}->${e.to}:${e.totalDamage}`);
console.log(JSON.stringify({
  seat2: keys(UX.grudgeArcsForSeat(web, 2)),
  seat3: keys(UX.grudgeArcsForSeat(web, 3)),
  seat0: keys(UX.grudgeArcsForSeat(web, 0)),
  unknownSeat: UX.grudgeArcsForSeat(web, 99),
  noWeb: UX.grudgeArcsForSeat(null, 2),
  limit2: keys(UX.grudgeArcsForSeat(web, 2, 2))
}));
"""
    )
    # Seat 2 touches four pair arcs; only the three strongest are shown,
    # strongest first (the 3-damage arc from seat 3 is cut).
    assert out["seat2"] == ["2->0:21", "1->2:15", "0->2:12"]
    assert out["seat3"] == ["1->3:4", "3->2:3"]
    assert out["seat0"] == ["2->0:21", "0->1:12", "0->2:12"]
    assert out["unknownSeat"] == []
    assert out["noWeb"] == []
    assert out["limit2"] == ["2->0:21", "1->2:15"]


def test_grudge_web_invents_nothing_without_commander_data() -> None:
    # A frame full of battlefield/graveyard/exile content (permanents visibly
    # gone) but without the published commander map yields no web at all:
    # removals are not a grudge source.
    out = _model_script(
        """
const frame = { players: [
  { seat: 0, battlefield: [], graveyard: ["Wrath of God", "Swords to Plowshares"], exile: [] },
  { seat: 1, battlefield: [{ name: "Bear" }], graveyard: [], exile: ["Swords to Plowshares"] }
] };
console.log(JSON.stringify({
  web: UX.buildGrudgeWeb(frame, (s) => `Seat ${s + 1}`),
  arcs: UX.grudgeArcsForSeat(UX.buildGrudgeWeb(frame, (s) => `Seat ${s + 1}`), 0)
}));
"""
    )
    assert out["web"] is None
    assert out["arcs"] == []


def test_grudge_web_ignores_zone_contents_when_commander_map_present() -> None:
    # The load-bearing honesty pin (the section-local token scan alone was
    # bypassable, fresh-eye review of b561fc778): one realistic frame carrying
    # BOTH the full published commander map AND filled zones — the aftermath
    # of a board wipe, with removal spells and vanished creatures in the
    # graveyards and permanents in exile. A zone-derived counter (however it
    # is named, wherever its helper lives) would invent pair edges out of
    # exactly this material, e.g. seat 0's Wrath of God plus the three
    # creatures in seat 1's graveyard as "0 removed 3 of 1's permanents".
    # The web must stay exactly the commander edges: same pairs, same parts,
    # same labels, no extra edge and no extra counter anywhere.
    out = _model_script(
        """
const FRAME = {
  commanders: {
    0: { commanders: [{ name: "Kaalia", casts: 2 }],
         received: [{ fromSeat: 1, fromName: "Yuriko", total: 7 }] },
    1: { commanders: [{ name: "Yuriko", casts: 4 }, { name: "Satoru", casts: 1 }],
         received: [{ fromSeat: 2, fromName: "Edgar", total: 11 }] },
    2: { commanders: [{ name: "Edgar", casts: 3 }],
         received: [
           { fromSeat: 1, fromName: "Yuriko", total: 5 },
           { fromSeat: 1, fromName: "Satoru", total: 2 },
           { fromSeat: 0, fromName: "Kaalia", total: 6 }
         ] },
    3: { commanders: [{ name: "Mizzix", casts: null }],
         received: [{ fromSeat: 2, fromName: "Edgar", total: 4 }] }
  },
  players: [
    { seat: 0, battlefield: [{ name: "Plains" }],
      graveyard: ["Wrath of God", "Swords to Plowshares"], exile: [] },
    { seat: 1, battlefield: [{ name: "Island" }],
      graveyard: ["Ninja of the Deep Hours", "Ornithopter", "Memnite"], exile: ["Sol Ring"] },
    { seat: 2, battlefield: [], graveyard: ["Vampire Nighthawk"], exile: ["Edgar Markov"] },
    { seat: 3, battlefield: [{ name: "Mountain" }, { name: "Goblin Guide" }],
      graveyard: [], exile: ["Path to Exile"] }
  ]
};
const seatName = (s) => `Seat ${s + 1}`;
const web = UX.buildGrudgeWeb(FRAME, seatName);
console.log(JSON.stringify({
  edges: web.edges.map((e) => ({ from: e.from, to: e.to, totalDamage: e.totalDamage, label: e.label,
    parts: e.parts.map((p) => ({ name: p.name, damage: p.damage, casts: p.casts })) })),
  seat1: UX.grudgeArcsForSeat(web, 1).map((e) => `${e.from}->${e.to}:${e.totalDamage}`)
}));
"""
    )
    # Exactly the five commander edges, strongest first — the zone contents
    # (a wipe spell, three dead creatures, an exiled commander) add nothing.
    assert out["edges"] == [
        {
            "from": 2,
            "to": 1,
            "totalDamage": 11,
            "label": "Edgar: 11 commander damage (3\u00d7 cast from the command zone)",
            "parts": [{"name": "Edgar", "damage": 11, "casts": 3}],
        },
        {
            "from": 1,
            "to": 0,
            "totalDamage": 7,
            "label": "Yuriko: 7 commander damage (4\u00d7 cast from the command zone)",
            "parts": [{"name": "Yuriko", "damage": 7, "casts": 4}],
        },
        {
            "from": 1,
            "to": 2,
            "totalDamage": 7,
            "label": (
                "Yuriko: 5 commander damage (4\u00d7 cast from the command zone); "
                "Satoru: 2 commander damage (1\u00d7 cast from the command zone)"
            ),
            "parts": [
                {"name": "Yuriko", "damage": 5, "casts": 4},
                {"name": "Satoru", "damage": 2, "casts": 1},
            ],
        },
        {
            "from": 0,
            "to": 2,
            "totalDamage": 6,
            "label": "Kaalia: 6 commander damage (2\u00d7 cast from the command zone)",
            "parts": [{"name": "Kaalia", "damage": 6, "casts": 2}],
        },
        {
            "from": 2,
            "to": 3,
            "totalDamage": 4,
            "label": "Edgar: 4 commander damage (3\u00d7 cast from the command zone)",
            "parts": [{"name": "Edgar", "damage": 4, "casts": 3}],
        },
    ]
    assert out["seat1"] == ["2->1:11", "1->0:7", "1->2:7"]


def _grudge_section(board_js: str) -> str:
    start = board_js.index("// MP-25 (#1950)")
    end = board_js.index("function stripMarkupText", start)
    return board_js[start:end]


def test_grudge_section_reads_no_derived_counter_source() -> None:
    # Honesty pin: strip the section's comments, then no derived-counter source
    # may appear in the code — no zone contents (a destroyed/exiled counter
    # would have to read them), no answer/log text (parsing is forbidden).
    section = _grudge_section(_board_js())
    code = "\n".join(line.split("//", 1)[0] for line in section.splitlines())
    for token in (
        "battlefield",
        "graveyard",
        "exile",
        "destroyed",
        "removed",
        "wipe",
        "classifyLogEntry",
        "ansText",
    ):
        assert token not in code, f"grudge section must not read {token}"
    assert "frame.commanders" in code


_ZONE_TOKENS = ("battlefield", "graveyard", "exile", "destroyed", "removed", "wipe")


def _code_without_comments(source: str) -> str:
    return "\n".join(line.split("//", 1)[0] for line in source.splitlines())


def test_grudge_honesty_scan_scope_beyond_the_section() -> None:
    # Second layer next to the behavioural pins (see the module docstring for
    # the honest scope statement). The zone tokens are banned in ALL of
    # board_ux.js, not just the grudge section: a helper parked outside the
    # section (the demonstrated bypass) trips this scan too.
    # classifyLogEntry/ansText stay section-scoped on purpose:
    # classifyLogEntry is legitimately defined in board_ux.js itself (the
    # shared event classifier), so a file-wide ban would false-positive on
    # its definition — the behavioural pins above are the guard against a
    # classifier-fed counter.
    # Re-hosted at the integration onto the current main: board_ux.js has
    # since gained zone-reading sections that are unrelated to the grudge
    # web — detectMegaHit (a snapshot difference of published battlefield
    # counts), seatStyleTags (the public land counter), findTickerCard
    # (MP-18's lookup of a declared attacker/blocker card for the lethal
    # projection) and the whole MP-26 recap section (a snapshot difference
    # of published battlefield counts and life totals). The scan removes
    # exactly those named functions and that one named section and stays
    # file-wide for everything else; none of them feeds the grudge web, and
    # the behavioural pins above run on zone-carrying frames.
    board_js = _board_js()
    for unrelated in ("detectMegaHit", "seatStyleTags", "findTickerCard"):
        board_js = board_js.replace(_slice_function(board_js, unrelated), "", 1)
    recap_start = board_js.index("// ---- MP-26 (#1951)")
    recap_end = board_js.index("// ---- MP-18 (#1943)", recap_start)
    board_js = board_js[:recap_start] + board_js[recap_end:]
    # The MP-24 threat section (public telemetry over the published
    # battlefield, like detectMegaHit a snapshot projection) is likewise
    # unrelated to the grudge web and is cut by its section markers.
    threat_start = board_js.index("// MP-24 (#1949)")
    threat_end = board_js.index("// MP-25 (#1950)", threat_start)
    board_js = board_js[:threat_start] + board_js[threat_end:]
    board_code = _code_without_comments(board_js)
    for token in _ZONE_TOKENS:
        assert token not in board_code, f"board_ux.js must not read {token} anywhere"
    # The render entry point in partie.js is scanned with all eight tokens:
    # drawGrudgeLinks only draws the web's arcs, it reads no zones and no
    # answer text. (The second call site sits inside seatPanel, which
    # legitimately renders the zone buttons — no token scan can cover it;
    # the DOM pins below run on a zone-carrying frame instead.)
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    draw_code = _code_without_comments(_slice_function(partie_js, "drawGrudgeLinks"))
    for token in (*_ZONE_TOKENS, "classifyLogEntry", "ansText"):
        assert token not in draw_code, f"drawGrudgeLinks must not read {token}"


def _slice_function(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    brace = source.index("{", start)
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[start : i + 1]
    raise AssertionError(f"function {name} not closed")


def _dom_script(body: str) -> dict:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    drag_js = (STATIC / "drag_target_ux.js").read_text(encoding="utf-8")
    # Match the page's actual script scope: the link geometry finds measured
    # clipping boundaries through the real table-layout module.
    layout_js = (STATIC / "table_layout.js").read_text(encoding="utf-8")
    sliced = "\n".join(
        _slice_function(partie_js, name)
        for name in (
            "centerOfEl",
            "overflowingSeatWellOf",
            "visibleCenterOfEl",
            "cardLinkCenter",
            "elementForBoardTarget",
            "ensureArrowMarkers",
            "appendCurvedArrow",
            "drawGrudgeLinks",
            "toggleGrudgeSeat",
        )
    )
    harness = (
        _board_js()
        + "\n"
        + drag_js
        + "\n"
        + layout_js
        + """
const SVG_NS = "http://www.w3.org/2000/svg";
function makeSvgEl(tag) {
  const el = {
    tagName: tag, attrs: {}, children: [], _text: "",
    setAttribute(k, v) { this.attrs[k] = String(v); },
    append(...kids) { for (const k of kids) if (k) this.children.push(k); },
    set textContent(v) { this._text = String(v ?? ""); if (v === "") this.children = []; },
    get textContent() { return this._text; }
  };
  return el;
}
const grudgeSvg = makeSvgEl("svg");
const seatRects = { 0: [100, 100], 1: [500, 100], 2: [900, 100], 3: [500, 500] };
const document = {
  createElementNS: (ns, tag) => makeSvgEl(tag),
  querySelector(sel) {
    const m = /data-seat="(\\d+)"/.exec(sel || "");
    if (!m || !(Number(m[1]) in seatRects)) return null;
    const [x, y] = seatRects[Number(m[1])];
    return { closest: () => null, getBoundingClientRect: () => ({ left: x, top: y, width: 200, height: 120, right: x + 200, bottom: y + 120 }) };
  },
  querySelectorAll() { return []; }
};
const window = { innerWidth: 1280, innerHeight: 800 };
const $ = (id) => (id === "grudge-links" ? grudgeSvg : null);
const seatName = (s) => `Seat ${s + 1}`;
let renderCalls = 0;
function render() { renderCalls += 1; }
function closeBoardMenu() {}
const state = { grudgeSeat: null, interactive: false, running: false, pendingDecision: null, index: 0, frames: [] };
let currentFrame = null;
function currentFrameObj() { return currentFrame; }
function collect() {
  const paths = [];
  const labels = [];
  const walk = (el) => {
    for (const c of el.children || []) {
      if (c.tagName === "path" && (c.attrs.class || "").includes("grudge")) paths.push(c.attrs.class);
      if (c.tagName === "text") labels.push(c.textContent);
      walk(c);
    }
  };
  walk(grudgeSvg);
  return { paths, labels, renderCalls };
}
"""
        + sliced
        + "\n"
        + body
    )
    return _run_node(harness)


_DOM_FRAME = """
currentFrame = { commanders: {
  0: { commanders: [{ name: "A1", casts: 2 }], received: [{ fromSeat: 2, fromName: "C1", total: 21 }] },
  1: { commanders: [{ name: "B1", casts: 3 }, { name: "B2", casts: null }],
       received: [{ fromSeat: 0, fromName: "A1", total: 12 }] },
  2: { commanders: [{ name: "C1", casts: 1 }],
       received: [
         { fromSeat: 0, fromName: "A1", total: 12 },
         { fromSeat: 1, fromName: "B1", total: 9 },
         { fromSeat: 1, fromName: "B2", total: 6 },
         { fromSeat: 3, fromName: "D1", total: 3 }
       ] },
  3: { commanders: [{ name: "D1", casts: 0 }], received: [] }
},
// Filled zones ride along on purpose: the DOM pins assert the exact rendered
// arcs and labels on a frame that also carries battlefield/graveyard/exile
// content, so a render-side derived counter would change the output and fail.
players: [
  { seat: 0, battlefield: [{ name: "Plains" }], graveyard: ["Wrath of God"], exile: [] },
  { seat: 1, battlefield: [], graveyard: ["Bear", "Elk"], exile: ["Sol Ring"] },
  { seat: 2, battlefield: [{ name: "Swamp" }], graveyard: [], exile: [] },
  { seat: 3, battlefield: [], graveyard: ["Shock"], exile: ["D1"] }
] };
"""


def test_link_geometry_clips_only_to_a_measured_overflowing_well() -> None:
    out = _dom_script(
        """
const table = { getBoundingClientRect: () => ({ top: 80, bottom: 650 }) };
const well = { getBoundingClientRect: () => ({ top: 100, bottom: 250 }) };
const card = (top, overflow, focusable) => ({
  getBoundingClientRect: () => ({ left: 150, right: 200, top, bottom: top + 40, width: 50, height: 40 }),
  closest(selector) {
    if (selector === "#table") return table;
    if (selector === '.seat-well[data-overflow="true"]' && overflow) return well;
    if (selector === ".seat-well[tabindex]" && focusable) return well;
    return null;
  },
});
const point = (center) => center && [center.x, center.y];
const anchors = (node) => [point(visibleCenterOfEl(node)), point(cardLinkCenter(node))];
console.log(JSON.stringify({
  withinWell: anchors(card(120, true, false)),
  belowWellButInTable: anchors(card(320, true, false)),
  focusableWithoutOverflow: anchors(card(320, false, true)),
}));
"""
    )
    assert out == {
        "withinWell": [[175, 140], [175, 140]],
        "belowWellButInTable": [None, None],
        "focusableWithoutOverflow": [[175, 340], [175, 340]],
    }


def test_draw_grudge_links_renders_top3_arcs_with_fact_labels() -> None:
    out = _dom_script(
        _DOM_FRAME
        + """
state.grudgeSeat = 2;
drawGrudgeLinks();
console.log(JSON.stringify(collect()));
"""
    )
    # Seat 2 touches four pair arcs; exactly the three strongest are drawn.
    assert out["paths"] == ["board-arrow grudge"] * 3
    assert out["labels"] == [
        "C1: 21 commander damage (1\u00d7 cast from the command zone)",
        "B1: 9 commander damage (3\u00d7 cast from the command zone); B2: 6 commander damage (casts unknown)",
        "A1: 12 commander damage (2\u00d7 cast from the command zone)",
    ]


def test_draw_grudge_links_stays_empty_while_the_human_prompt_is_open() -> None:
    out = _dom_script(
        _DOM_FRAME
        + """
state.grudgeSeat = 2;
state.frames = [{}, {}, {}];
state.index = 2;
state.interactive = true;
state.running = true;
state.pendingDecision = { decision_id: "d1", seat: 2 };
drawGrudgeLinks();
const duringPrompt = collect();
// The same state without the open prompt draws the arcs again.
state.pendingDecision = null;
drawGrudgeLinks();
const afterPrompt = collect();
console.log(JSON.stringify({ duringPrompt, afterPrompt }));
"""
    )
    assert out["duringPrompt"]["paths"] == []
    assert out["duringPrompt"]["labels"] == []
    assert len(out["afterPrompt"]["paths"]) == 3


def test_draw_grudge_links_without_toggle_and_toggle_behaviour() -> None:
    out = _dom_script(
        _DOM_FRAME
        + """
drawGrudgeLinks();
const untoggled = collect();
toggleGrudgeSeat(2);
const afterToggleOn = { grudgeSeat: state.grudgeSeat, renderCalls };
toggleGrudgeSeat(2);
const afterToggleOff = { grudgeSeat: state.grudgeSeat, renderCalls };
toggleGrudgeSeat(99);
drawGrudgeLinks();
const unknownSeat = collect();
console.log(JSON.stringify({ untoggled, afterToggleOn, afterToggleOff, unknownSeat }));
"""
    )
    assert out["untoggled"]["paths"] == []
    assert out["afterToggleOn"] == {"grudgeSeat": 2, "renderCalls": 1}
    assert out["afterToggleOff"] == {"grudgeSeat": None, "renderCalls": 2}
    assert out["unknownSeat"]["paths"] == []


def test_grudge_wiring_static_pins() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    # Own overlay next to the targeting layer, styled label + arc classes.
    assert 'id="grudge-links"' in partie_html
    assert ".grudge-links{" in css and ".board-arrow.grudge{" in css and ".grudge-arc-label{" in css
    # The render entry point and its prompt guard: the pending-decision check
    # must run before any arc is built (0 prompt overlay).
    body = _slice_function(partie_js, "drawGrudgeLinks")
    assert "state.pendingDecision" in body
    assert body.index("state.pendingDecision") < body.index("buildGrudgeWeb")
    # Render integration is guarded like the other late-bound render helpers,
    # and the seat head carries the toggle only for seats with conflicts.
    assert 'if (typeof drawGrudgeLinks === "function") drawGrudgeLinks();' in partie_js
    assert 'class: "seat-grudge-btn"' in partie_js
    assert "toggleGrudgeSeat(player.seat)" in partie_js
    assert 'grudgeArcs.length ? h("button"' in partie_js
    # The toggle state resets with the game (openGame assign + list reset).
    assert "grudgeSeat: null" in partie_js
    assert "state.grudgeSeat = null;" in partie_js
    # No second event classifier or answer-text access sneaks into partie.js
    # for the grudge view: the only new data source is frame.commanders.
    assert "StudioBoardUX.buildGrudgeWeb(frame, seatName)" in partie_js
    assert re.search(r"grudge", partie_js) is not None
