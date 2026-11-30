"""Tests for #1952 (MP-27 Scale Theatre): stack weight classes with summed P/T,
STACK WAR state from the published rail, commander milestone plaque, logarithmic
fortress line and mega-hit detection — all pure projections of published frame
values in board_ux.js, wired additively in partie.js/partie.css/partie.html.

Guardrails honoured (see #1977): the commander tax is never computed (the existing
"Steuer unbekannt" line stays), no static will-change, no full-screen shake (the
shockwave is a local <250 ms canvas ring at one seat panel, reduced-motion safe).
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


def test_scale_theatre_helpers() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    out = _run_node(
        f"""
{board_js}
const U = StudioBoardUX;
const rail = (seats) => seats.map((s) => ({{ controllerSeat: s }}));
const players = (rows) => rows.map(([seat, life, bf]) => ({{
  seat, life, lost: false, battlefield: Array.from({{ length: bf }}, () => ({{}}))
}}));
const result = {{
  // weight classes: 1 none, 2-4 w1, 5-14 w2, 15-39 w3, 40+ w4
  w: [1, 2, 4, 5, 14, 15, 39, 40, 500, 0, null].map((n) => {{
    const w = U.stackWeight(n);
    return w ? w.className : null;
  }}),
  sum: [
    U.stackSumPT({{ power: 2, toughness: 2 }}, 40),
    U.stackSumPT({{ power: 1, toughness: 3 }}, 15),
    U.stackSumPT({{ power: 2, toughness: 2 }}, 1),
    U.stackSumPT({{ power: null, toughness: 2 }}, 20),
    U.stackSumPT(null, 20),
  ],
  war: [
    U.stackWarState(rail([0, 1, 0, 1])),
    U.stackWarState(rail([0, 1, 0, 1, 2, 0])),   // ladder caps at 5
    U.stackWarState(rail([0, 0, 0, 0])),          // one seat only: no war
    U.stackWarState(rail([0, 1, 2])),             // depth 3: no war
    U.stackWarState([{{}}, {{}}, {{}}, {{}}]),    // no published controllers
    U.stackWarState([]),
  ],
  plaque: [2, 3, 4, 7, null].map((c) => U.commanderMilestonePlaque(c)),
  fort: [79, 80, 120, 160, 199, 200, 500, null].map((l) => U.fortressLine(l)),
  mega: [
    U.detectMegaHit(players([[0, 40, 3]]), players([[0, 24, 3]])),   // -16 life
    U.detectMegaHit(players([[0, 40, 3]]), players([[0, 26, 3]])),   // -14: none
    U.detectMegaHit(players([[0, 40, 3]]), players([[0, 40, 13]])),  // +10 permanents
    U.detectMegaHit(players([[0, 40, 3]]), players([[0, 40, 12]])),  // +9: none
    U.detectMegaHit(players([[1, 30, 0]]), players([[0, 40, 0]])),   // unknown seat pair
    U.detectMegaHit(
      [{{ seat: 0, life: 20, lost: false, battlefield: [] }}],
      [{{ seat: 0, life: -5, lost: true, battlefield: [] }}]          // shown 20 -> 0
    ),
  ],
}};
console.log(JSON.stringify(result));
"""
    )
    assert out["w"] == [
        None,
        "scale-w1",
        "scale-w1",
        "scale-w2",
        "scale-w2",
        "scale-w3",
        "scale-w3",
        "scale-w4",
        "scale-w4",
        None,
        None,
    ]
    assert out["sum"] == ["Σ 80/80", "Σ 15/45", None, None, None]
    war = out["war"]
    assert war[0] == {"active": True, "depth": 4, "seatCount": 2, "ladder": 4}
    assert war[1] == {"active": True, "depth": 6, "seatCount": 3, "ladder": 5}
    assert war[2]["active"] is False and war[2]["seatCount"] == 1
    assert war[3]["active"] is False and war[3]["depth"] == 3
    assert war[4]["active"] is False and war[4]["seatCount"] == 0
    assert war[5] == {"active": False, "depth": 0, "seatCount": 0, "ladder": 0}
    assert out["plaque"] == [
        None,
        {"level": "amber", "notches": 3},
        {"level": "crimson", "notches": 4},
        {"level": "crimson", "notches": 7},
        None,
    ]
    fort = out["fort"]
    assert fort[0] is None and fort[7] is None
    assert fort[1] == {"tier": 1, "widthPct": 10}
    assert fort[5] == {"tier": 2, "widthPct": 100}
    assert fort[6] == {"tier": 2, "widthPct": 100}
    # logarithmic: strictly increasing between the 80 and 200 anchors (80/120/160),
    # still below full at 160, and 199 rounds to (but does not exceed) the full width
    widths = [fort[i]["widthPct"] for i in (1, 2, 3)]
    assert widths == sorted(widths) and len(set(widths)) == 3 and widths[-1] < 100
    assert fort[3]["widthPct"] < fort[4]["widthPct"] <= 100
    mega = out["mega"]
    assert mega[0] == [{"seat": 0, "kind": "damage", "amount": 16}]
    assert mega[1] == []
    assert mega[2] == [{"seat": 0, "kind": "permanents", "amount": 10}]
    assert mega[3] == []
    assert mega[4] == []
    assert mega[5] == [{"seat": 0, "kind": "damage", "amount": 20}]


def test_scale_theatre_wiring_and_guardrails() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")

    # wiring: every helper is actually consumed by the renderer
    for needle in (
        "StudioBoardUX.stackWeight",
        "StudioBoardUX.stackSumPT",
        "StudioBoardUX.stackWarState",
        "StudioBoardUX.commanderMilestonePlaque",
        "StudioBoardUX.fortressLine",
        "StudioBoardUX.detectMegaHit",
        "noteScaleFrame(frame)",
        'id="fx-canvas"' in partie_html and "fx-canvas",
        "stack-war-banner",
        "tax-plaque",
        "fortress-line",
    ):
        assert needle and needle in (partie_js + partie_html), needle
    for css_needle in (
        ".card.scale-w1",
        ".card.scale-w2",
        ".card.scale-w3",
        ".card.scale-w4",
        ".badge.sumpt",
        "#stack.stack-war",
        "#game.stack-war-dim #table .seat{opacity:.85}",
        ".tax-plaque.amber",
        ".tax-plaque.crimson",
        ".fortress-line",
        "#fx-canvas",
    ):
        assert css_needle in partie_css, css_needle

    # O(1)-DOM basis intact: identical permanents still aggregate into ONE tile
    # via grouped(); the weight class rides on that single tile.
    assert "groups.set(key" in partie_js and "entry.count += 1" in partie_js
    assert "scaleClass: weight ? weight.className : null" in partie_js

    # guardrails (#1977): tax is never computed/displayed as an amount, no static
    # will-change promotion, shockwave stays a short local ring (< 250 ms).
    # (Re-hosted on the English doctrine sentence after the #2026 English pass and
    # the table-v2 rework removed the old German commander line; the plate side
    # carries the same doctrine as the TAX_CELL dash in seat_plate.js.)
    assert "the engine does not report the tax itself" in partie_js
    assert "will-change" not in board_js and "will-change" not in partie_css
    assert "const duration = 240;" in partie_js
    assert "prefers-reduced-motion: reduce" in partie_js
