"""Tests for #1949 (MP-24): public threat telemetry board and board & resource
leader wreath.

The pure aggregation lives in StudioBoardUX.buildThreatBoard (board_ux.js) and is
driven here through the same Node harness pattern as the other PLAY packages.
The three published dimensions (board power, hand count, nonland permanents) must
match the board's own counting (same isLand/isCreature classification partie.js
uses for the seat panels). The fourth report dimension, mana open/total, needs
producible colours per land, which the bridge never serialises (Bridge-Schema-
Audit #1933 Q7) — it must stay unknown (null) and must never be estimated from
lands, the floating mana pool, or card text.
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


def _board_js() -> str:
    return (STATIC / "board_ux.js").read_text(encoding="utf-8")


# Predicates mirroring partie.js isLand/isCreature over a small facts table, so the
# aggregation is counted exactly the way the seat panels classify the same cards.
_PREDICATES = """
const FACTS = {
  "Llanowar Elves": "Creature — Elf Druid",
  "Grizzly Bears": "Creature — Bear",
  "Big Bear": "Creature — Bear",
  "Dryad Arbor": "Land Creature — Dryad",
  "Sol Ring": "Artifact",
  "Forest": "Basic Land — Forest"
};
const isLandName = (name) => {
  const t = FACTS[name];
  return Boolean(t && t.split("//")[0].includes("Land"));
};
const isCreatureCard = (name, card) => {
  const t = FACTS[name];
  if (t) return t.includes("Creature") || t.includes("Vehicle");
  return Boolean(card && (card.power || card.toughness));
};
const seatName = (s) => `Sitz ${s + 1}`;
const OPTS = { seatNameFn: seatName, isLandName, isCreatureCard };
"""


def test_threat_board_aggregation_matches_board_counting() -> None:
    board_js = _board_js()
    out = _run_node(
        f"""
{board_js}
{_PREDICATES}
const frame = {{
  turn: 5,
  players: [
    {{ seat: 0, lost: false, hand_count: 5, battlefield: [
      {{ name: "Llanowar Elves", power: 1, toughness: 1 }},
      {{ name: "Grizzly Bears", power: 2, toughness: 2 }},
      {{ name: "Dryad Arbor", power: 1, toughness: 1 }},
      {{ name: "Sol Ring", power: null, toughness: null }},
      {{ name: "Forest", power: null, toughness: null }},
      {{ name: "Forest", power: null, toughness: null }}
    ] }},
    {{ seat: 1, lost: false, hand_count: null, hand: ["A", "B", "C"], battlefield: [
      {{ name: "Grizzly Bears", power: 2, toughness: 2 }},
      {{ name: "Grizzly Bears", power: 2, toughness: 2 }},
      {{ name: "(verdeckt)", power: 2, toughness: 2, face_down: true }}
    ] }},
    {{ seat: 2, lost: false, hand_count: null, battlefield: [] }},
    {{ seat: 3, lost: true, hand_count: 7, battlefield: [
      {{ name: "Grizzly Bears", power: 2, toughness: 2 }}
    ] }}
  ]
}};
const board = StudioBoardUX.buildThreatBoard(frame, OPTS);
console.log(JSON.stringify(board));
"""
    )

    rows = {row["seat"]: row for row in out["rows"]}
    # Seat 0: power = Elves 1 + Bears 2 + Dryad Arbor 1 (a land creature counts its
    # published power); nonland = Elves + Bears + Sol Ring (Dryad Arbor is a land).
    assert rows[0]["values"] == {
        "boardPower": 4,
        "handCount": 5,
        "nonlandPermanents": 3,
        "mana": None,
    }
    # Seat 1: hand falls back to the visible hand array length; the face-down 2/2
    # counts via its published power/toughness (public state, no hidden information).
    assert rows[1]["values"]["boardPower"] == 6
    assert rows[1]["values"]["handCount"] == 3
    assert rows[1]["values"]["nonlandPermanents"] == 3
    # Seat 2: no published hand count and no hand array -> unknown, never 0.
    assert rows[2]["values"]["handCount"] is None
    assert rows[2]["values"]["boardPower"] == 0
    assert rows[2]["barWidths"]["handCount"] is None
    # Seat 3 is eliminated: values are still listed, flagged lost.
    assert rows[3]["lost"] is True
    assert rows[3]["values"]["handCount"] == 7
    # Bar scales are relative to the table maximum of the same dimension.
    assert out["maxima"] == {"boardPower": 6, "handCount": 7, "nonlandPermanents": 3}
    assert rows[1]["barWidths"]["boardPower"] == 100
    assert rows[0]["barWidths"]["boardPower"] == 67
    assert rows[2]["barWidths"]["boardPower"] == 0


def test_threat_board_leadership_and_wreath_rules() -> None:
    board_js = _board_js()
    out = _run_node(
        f"""
{board_js}
{_PREDICATES}
const bears = (n, p) => Array.from({{ length: n }}, () => ({{ name: "Big Bear", power: p, toughness: p }}));
function mkFrame(turn, players) {{ return {{ turn, players }}; }}
// Seat 0 leads board power (10) and nonland permanents (5), seat 1 leads hand (9).
const base = [
  {{ seat: 0, lost: false, hand_count: 3, battlefield: bears(5, 2) }},
  {{ seat: 1, lost: false, hand_count: 9, battlefield: bears(3, 2) }},
  {{ seat: 2, lost: false, hand_count: 4, battlefield: bears(3, 2) }},
  {{ seat: 3, lost: false, hand_count: 4, battlefield: bears(1, 2) }}
];
const turn4 = StudioBoardUX.buildThreatBoard(mkFrame(4, base), OPTS);
const turn3 = StudioBoardUX.buildThreatBoard(mkFrame(3, base), OPTS);
const turnUnknown = StudioBoardUX.buildThreatBoard(mkFrame(null, base), OPTS);
// Tie at the top of board power: seat 2 also reaches 10 -> no clear lead there,
// so seat 0 keeps only the nonland lead and loses the wreath.
const tied = JSON.parse(JSON.stringify(base));
tied[2].battlefield = bears(5, 2);
const tieFrame = StudioBoardUX.buildThreatBoard(mkFrame(4, tied), OPTS);
// An eliminated seat holding the highest values everywhere leads nothing and does
// not block the active seats' leads.
const withLost = JSON.parse(JSON.stringify(base));
withLost[3] = {{ seat: 3, lost: true, hand_count: 12, battlefield: bears(9, 2) }};
const lostFrame = StudioBoardUX.buildThreatBoard(mkFrame(6, withLost), OPTS);
// Nobody publishes a hand count -> no hand leader.
const noHands = base.map((p) => ({{ ...p, hand_count: null }}));
const noHandFrame = StudioBoardUX.buildThreatBoard(mkFrame(4, noHands), OPTS);
console.log(JSON.stringify({{ turn4, turn3, turnUnknown, tieFrame, lostFrame, noHandFrame }}));
"""
    )

    def wreaths(board: dict) -> dict[int, bool]:
        return {row["seat"]: row["wreath"] for row in board["rows"]}

    t4 = out["turn4"]
    assert t4["leaders"] == {"boardPower": 0, "handCount": 1, "nonlandPermanents": 0}
    assert wreaths(t4) == {0: True, 1: False, 2: False, 3: False}
    rows4 = {row["seat"]: row for row in t4["rows"]}
    assert rows4[0]["leadsDimensions"] == ["boardPower", "nonlandPermanents"]
    # The wreath starts at turn 4: same table one turn earlier (or with an unknown
    # turn) earns none.
    assert wreaths(out["turn3"]) == {0: False, 1: False, 2: False, 3: False}
    assert wreaths(out["turnUnknown"]) == {0: False, 1: False, 2: False, 3: False}
    # A tie at the top is not a clear lead.
    assert out["tieFrame"]["leaders"]["boardPower"] is None
    assert wreaths(out["tieFrame"])[0] is False
    # The eliminated seat leads nothing; seat 0 still earns the wreath.
    assert out["lostFrame"]["leaders"] == {
        "boardPower": 0,
        "handCount": 1,
        "nonlandPermanents": 0,
    }
    assert wreaths(out["lostFrame"]) == {0: True, 1: False, 2: False, 3: False}
    # Unknown hand counts cannot produce a hand leader.
    assert out["noHandFrame"]["leaders"]["handCount"] is None


def test_threat_board_lead_needs_a_comparison_value() -> None:
    """A dimension lead counts only when at least one other seat still in the
    game has a known value in that dimension. A seat whose value is the only
    one published (e.g. the sole hand count, even 0) must not lead "by
    default" and must not feed the wreath with that dimension."""
    board_js = _board_js()
    out = _run_node(
        f"""
{board_js}
{_PREDICATES}
const bears = (n, p) => Array.from({{ length: n }}, () => ({{ name: "Big Bear", power: p, toughness: p }}));
const rings = (n) => Array.from({{ length: n }}, () => ({{ name: "Sol Ring", power: null, toughness: null }}));
// Seat 0 is the only seat with a published hand count (0); it leads board
// power alone, seat 1 leads nonland permanents alone. Without a comparison
// value the hand dimension must not become a second "lead" for seat 0.
const soleHand = [
  {{ seat: 0, lost: false, hand_count: 0, battlefield: [{{ name: "Big Bear", power: 10, toughness: 10 }}] }},
  {{ seat: 1, lost: false, hand_count: null, battlefield: rings(5) }},
  {{ seat: 2, lost: false, hand_count: null, battlefield: [] }}
];
const soleHandFrame = StudioBoardUX.buildThreatBoard({{ turn: 4, players: soleHand }}, OPTS);
// Two published hand counts: the higher one leads as before.
const twoHands = [
  {{ seat: 0, lost: false, hand_count: 5, battlefield: [] }},
  {{ seat: 1, lost: false, hand_count: 3, battlefield: [] }},
  {{ seat: 2, lost: false, hand_count: null, battlefield: [] }}
];
const twoHandsFrame = StudioBoardUX.buildThreatBoard({{ turn: 4, players: twoHands }}, OPTS);
// Only one seat still in the game: its power/nonland values have no active
// comparison either (the eliminated seats' values do not count), so it
// leads nothing at all.
const alone = [
  {{ seat: 0, lost: false, hand_count: 7, battlefield: bears(5, 2) }},
  {{ seat: 1, lost: true, hand_count: 12, battlefield: bears(9, 2) }},
  {{ seat: 2, lost: true, hand_count: 9, battlefield: bears(7, 2) }}
];
const aloneFrame = StudioBoardUX.buildThreatBoard({{ turn: 6, players: alone }}, OPTS);
console.log(JSON.stringify({{ soleHandFrame, twoHandsFrame, aloneFrame }}));
"""
    )

    sole = out["soleHandFrame"]
    # The raw value stays visible; only the leadership valuation changes.
    assert sole["rows"][0]["values"]["handCount"] == 0
    assert sole["leaders"] == {
        "boardPower": 0,
        "handCount": None,
        "nonlandPermanents": 1,
    }
    rows = {row["seat"]: row for row in sole["rows"]}
    assert rows[0]["leadsDimensions"] == ["boardPower"]
    # One real lead plus the defaulted hand value is not a wreath.
    assert all(row["wreath"] is False for row in sole["rows"])
    # With a second published hand count the lead works exactly as before.
    assert out["twoHandsFrame"]["leaders"]["handCount"] == 0
    # A lone surviving seat leads nothing: no active comparison values.
    assert out["aloneFrame"]["leaders"] == {
        "boardPower": None,
        "handCount": None,
        "nonlandPermanents": None,
    }
    assert all(row["wreath"] is False for row in out["aloneFrame"]["rows"])


def test_threat_board_never_estimates_mana() -> None:
    """Honesty pin: even with a floating mana pool and five untapped lands in the
    frame, the mana dimension stays null and no colour/estimate field appears.
    If anyone wires an estimate into the aggregation, this test goes red."""
    board_js = _board_js()
    out = _run_node(
        f"""
{board_js}
{_PREDICATES}
const frame = {{
  turn: 6,
  players: [
    {{ seat: 0, lost: false, hand_count: 4, mana_pool: {{ W: 3, U: 2 }}, battlefield: [
      {{ name: "Forest", power: null, toughness: null, tapped: false }},
      {{ name: "Forest", power: null, toughness: null, tapped: false }},
      {{ name: "Forest", power: null, toughness: null, tapped: false }},
      {{ name: "Forest", power: null, toughness: null, tapped: false }},
      {{ name: "Forest", power: null, toughness: null, tapped: false }},
      {{ name: "Llanowar Elves", power: 1, toughness: 1, tapped: false }}
    ] }}
  ]
}};
const board = StudioBoardUX.buildThreatBoard(frame, OPTS);
console.log(JSON.stringify(board));
"""
    )
    (row,) = out["rows"]
    assert set(row["values"].keys()) == {
        "boardPower",
        "handCount",
        "nonlandPermanents",
        "mana",
    }
    assert row["values"]["mana"] is None
    # The untapped lands show up only as lands: not in nonland permanents, and the
    # mana-producing creature adds its power but no mana figure anywhere.
    assert row["values"]["nonlandPermanents"] == 1
    assert "manaColors" not in json.dumps(out)
    assert "estimate" not in json.dumps(out).lower()


def _function_body(source: str, start_marker: str, end_marker: str) -> str:
    start = source.index(start_marker)
    end = source.index(end_marker, start)
    return source[start:end]


def test_threat_panel_wiring_and_english_strings() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")
    board_js = _board_js()

    # Container + render wiring.
    assert 'id="threat-panel"' in partie_html
    assert "function renderThreatPanel(frame)" in partie_js
    assert "renderThreatPanel(frame);" in partie_js
    assert "renderThreatPanel(null);" in partie_js
    assert "StudioBoardUX.buildThreatBoard(frame, {" in partie_js
    assert "buildThreatBoard," in board_js

    # New UI strings are English, including the honest mana wording and the wreath
    # name (a board & resource lead, never a win chance).
    for text in (
        "Table overview",
        "Threat board",
        "Commander damage",
        "Board & resource leader",
        "not published",
        "not a win chance",
    ):
        assert text in partie_js, text

    # Re-hosted at the integration onto the current main: the per-seat matrix
    # helper and the old commander line were removed with table v2 — the seat
    # plates carry the same published data as damage chips and the matrix
    # modal reads StudioSeatPlate.matrix. The toggle's matrix view now reads
    # the published per-seat facts (frame.commanders) directly. The ban on the
    # removed helper is scoped to the panel's own render body: main has since
    # gained a separate, typeof-guarded buildCommanderMatrix use in the MP-17
    # plaque path (#2021), which is not the panel's code.
    panel = _function_body(
        partie_js, "function renderThreatPanel", "function renderHumanDecision"
    )
    assert "StudioBoardUX.buildCommanderMatrix(" not in panel
    assert "frame.commanders" in panel
    assert "StudioSeatPlate.matrix(" in partie_js

    # Styles for the new surface exist.
    for selector in (
        ".threat-panel",
        ".threat-row",
        ".threat-bar",
        ".threat-fill",
        ".threat-wreath",
    ):
        assert selector in partie_css, selector

    # No mana estimation in the new code paths: neither the aggregation nor the
    # panel render may read the floating mana pool or tapped state to derive a
    # mana figure (that would be an estimate, not a published value).
    agg = _function_body(board_js, "function buildThreatBoard", "function stripMarkupText")
    assert "mana_pool" not in agg
    assert ".tapped" not in agg
    render = _function_body(partie_js, "function renderThreatPanel", "function renderHumanDecision")
    assert "mana_pool" not in render
    assert ".tapped" not in render
    assert "isLand(name)" in render and "isCreature(name, card)" in render
