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
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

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
    U.stackSumPT({{ power: 2, toughness: 2 }}, 40, "Creature — Zombie"),
    U.stackSumPT({{ power: 1, toughness: 3 }}, 15, "Artifact Creature — Golem"),
    U.stackSumPT({{ power: 2, toughness: 2 }}, 1, "Creature — Zombie"),
    U.stackSumPT({{ power: null, toughness: 2 }}, 20, "Creature — Zombie"),
    U.stackSumPT(null, 20, "Creature — Zombie"),
    // the bridge publishes 0/0 for lands, Treasure and Clue: no "Σ 0/0" for a non-creature
    U.stackSumPT({{ name: "Mossy Glade", power: 0, toughness: 0 }}, 16, "Land — Forest"),
    U.stackSumPT({{ power: 0, toughness: 0 }}, 20, "Artifact — Treasure"),
    U.stackSumPT({{ power: 0, toughness: 0 }}, 20, "Artifact — Clue"),
    U.stackSumPT({{ power: 2, toughness: 2 }}, 20),                 // no type line known
    U.stackSumPT({{ power: 2, toughness: 2, face_down: true }}, 20), // hidden: never guessed
    U.stackSumPT({{ power: 2, toughness: 2 }}, 20, "Land // Creature — Elf"), // front face decides
    U.stackSumPT({{ power: 2, toughness: 2 }}, 20, "Creature — Elf // Land"),
  ],
  ring: [
    U.shockwaveRing({{ left: 100, top: 50, width: 400, height: 120 }}),
    U.shockwaveRing({{ left: 0, top: 0, width: 300, height: 600 }}),
    U.shockwaveRing({{ left: 0, top: 0, width: 4, height: 4 }}),
    U.shockwaveRing(null),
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
    assert out["sum"] == [
        "Σ 80/80",
        "Σ 15/45",
        None,
        None,
        None,
        None,  # 16 Mossy Glade: a land stack shows no sum
        None,
        None,
        None,
        None,
        None,
        "Σ 40/40",
    ]
    # the shockwave ring lies inside the seat rect: radius = half the short side minus the
    # stroke (<= 4 px, half of it outside the path) and a margin
    ring = out["ring"]
    assert ring[0] == {"cx": 300, "cy": 110, "maxR": 57}
    assert ring[1] == {"cx": 150, "cy": 300, "maxR": 147}
    assert ring[2] == {"cx": 2, "cy": 2, "maxR": 1}
    assert ring[3] is None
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

    # the STACK WAR banner is a status element of its own, not a child of the role="list" rail
    # (a list holds list items only), and the stack-sum is fed the published type line
    assert 'id="stack-war-banner"' in partie_html
    assert partie_html.index('id="stack-war-banner"') < partie_html.index('id="stack"')
    rail = partie_html.split('<div id="stack"', 1)[1].split("</div>", 1)[0]
    assert "stack-war-banner" not in rail
    assert 'stack.append(h("div", { class: "stack-war-banner"' not in partie_js
    assert "StudioBoardUX.stackSumPT(card, count, " in partie_js
    assert "StudioBoardUX.shockwaveRing(" in partie_js
    assert "ctx.clip()" in partie_js  # the ring is also clipped to the seat panel


# ---- browser test: the mega-hit shockwave never leaves its seat panel (real Chromium) -----------


def _node_path() -> str:
    parts = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    for candidate in (
        "/usr/local/lib/node_modules_global",
        "/usr/lib/node_modules",
        "/usr/local/lib/node_modules",
    ):
        if Path(candidate, "playwright").is_dir():
            parts.append(candidate)
    return os.pathsep.join(parts)


def _drive_shockwave(static_dir: Path) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("NOT_RUN: node is not installed")
    env = {**os.environ, "NODE_PATH": _node_path()}
    probe = subprocess.run(
        [node, "-e", "require('playwright')"], capture_output=True, text=True, env=env, check=False
    )
    if probe.returncode != 0:
        pytest.skip("NOT_RUN: the playwright package is not installed")
    browser_dir = ROOT / "tests" / "js" / "browser"
    done = subprocess.run(
        [node, str(browser_dir / "shockwave.js"), str(static_dir)],
        capture_output=True,
        text=True,
        env=env,
        cwd=browser_dir,
        timeout=180,
        check=False,
    )
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    result = json.loads(lines[-1]) if lines else {}
    if "error" in result and "xecutable" in str(result["error"]):
        pytest.skip("NOT_RUN: no Chromium build for Playwright")
    assert done.returncode == 0 and "error" not in result, done.stdout + done.stderr
    return result


def test_the_shockwave_ring_never_leaves_its_seat_panel() -> None:
    run = _drive_shockwave(STATIC)
    assert run["pointerEvents"] == "none"
    for seat in run["seats"]:
        assert seat["litSamples"] >= 1, seat  # the ring really drew
        assert seat["worstOverhangPx"] <= 0, seat  # and never past the panel rect
    assert run["afterwards"] == 0  # a one-shot: the canvas is clear again
    assert run["reducedLit"] == 0  # reduced motion draws nothing


def test_mutant_the_old_viewport_wide_ring_is_caught(tmp_path: Path) -> None:
    dest = tmp_path / "static"
    shutil.copytree(STATIC, dest)
    partie = dest / "partie.js"
    src = partie.read_text(encoding="utf-8")
    assert re.search(r"const maxR = [^\n]*;", src)
    partie.write_text(
        re.sub(
            r"const maxR = [^\n]*;",
            "const maxR = Math.max(rect.width, rect.height) * 0.75;",
            src,
            count=1,
        ),
        encoding="utf-8",
    )
    # the old radius, with the clip taken out as well
    partie.write_text(
        partie.read_text(encoding="utf-8").replace("ctx.clip();", "void 0;"), encoding="utf-8"
    )
    run = _drive_shockwave(dest)
    assert any(seat["worstOverhangPx"] > 0 for seat in run["seats"])


# ---- #1948 (MP-23): AI-seat playmat identity, geometric seat emblems, public style tags ------
# The tag/emblem/art-name logic is pure board_ux.js over the engine-published frame (commander
# damage rows, battlefield names, turn number); the playmat CSS contract (<=14% opacity, blur,
# playmat base token) and the 4.5:1 text contrast bound are pinned for both themes. Folded into
# this file on purpose: a new test file would break the unweighted-file limit of test_pytest_shards.


def _mp23_run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def _mp23_board_out() -> dict:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    return _mp23_run_node(
        f"""
{board_js}
const LANDS = new Set(["Forest", "Plains", "Island", "Swamp", "Mountain"]);
const isLand = (name) => LANDS.has(name);
const bf = (lands, others) => [
  ...Array.from({{ length: lands }}, () => ({{ name: "Forest" }})),
  ...Array.from({{ length: others }}, () => ({{ name: "Sol Ring" }})),
];

// Turn 8, four seats. Seat 1 leads on lands (9). Seat 2 dealt 21 + 7 = 28 commander
// damage (unique leader). Seat 0 dealt 4, seat 1 dealt 3: no tag for them.
const frameA = {{
  turn: 8,
  players: [
    {{ seat: 0, battlefield: bf(3, 2) }},
    {{ seat: 1, battlefield: bf(9, 4) }},
    {{ seat: 2, battlefield: bf(5, 6) }},
    {{ seat: 3, battlefield: bf(4, 1) }},
  ],
  commanders: {{
    0: {{ commanders: [{{ name: "Cmdr Zero", casts: 2 }}], received: [
      {{ fromSeat: 2, fromName: "Cmdr Two", total: 21 }},
      {{ fromSeat: 1, fromName: "Cmdr One", total: 3 }},
    ] }},
    1: {{ commanders: [{{ name: "Cmdr One", casts: 1 }}], received: [
      {{ fromSeat: 2, fromName: "Cmdr Two", total: 7 }},
    ] }},
    2: {{ commanders: [{{ name: "Cmdr Two", casts: 3 }}], received: [
      {{ fromSeat: 0, fromName: "Cmdr Zero", total: 4 }},
    ] }},
    3: {{ commanders: [{{ name: "Cmdr Three", casts: 0 }}], received: [] }},
  }},
}};

// Seat 1 leads BOTH counters here: 9 lands and 30 commander damage dealt.
const frameB = {{
  turn: 5,
  players: [
    {{ seat: 0, battlefield: bf(3, 2) }},
    {{ seat: 1, battlefield: bf(9, 4) }},
    {{ seat: 2, battlefield: bf(5, 6) }},
  ],
  commanders: {{
    0: {{ commanders: [], received: [{{ fromSeat: 1, fromName: "Cmdr One", total: 30 }}] }},
    1: {{ commanders: [], received: [] }},
    2: {{ commanders: [], received: [] }},
  }},
}};

const clone = (frame, patch) => Object.assign(JSON.parse(JSON.stringify(frame)), patch);

const out = {{
  exportsType: {{
    isAiSeatPilot: typeof StudioBoardUX.isAiSeatPilot,
    seatEmblem: typeof StudioBoardUX.seatEmblem,
    playmatArtName: typeof StudioBoardUX.playmatArtName,
    commanderDamageDealtBySeat: typeof StudioBoardUX.commanderDamageDealtBySeat,
    seatStyleTags: typeof StudioBoardUX.seatStyleTags,
  }},
  aiPilotCases: ["Mensch", "", undefined, null, "Aggressiv", 3]
    .map((p) => StudioBoardUX.isAiSeatPilot(p)),
  emblems: [0, 1, 2, 3, 4, 5, 6, 7].map((s) => StudioBoardUX.seatEmblem(s)),
  emblemWrap: StudioBoardUX.seatEmblem(8),
  emblemBad: [StudioBoardUX.seatEmblem(-1), StudioBoardUX.seatEmblem(2.5), StudioBoardUX.seatEmblem("1")],
  artName: StudioBoardUX.playmatArtName([null, "", "(verdeckt)", "?", "Atraxa, Praetors' Voice"]),
  artNameNone: StudioBoardUX.playmatArtName(["(verdeckt)", null, ""]),
  artNameNoArray: StudioBoardUX.playmatArtName(undefined),
  dealtA: StudioBoardUX.commanderDamageDealtBySeat(frameA),
  dealtNoCommanders: StudioBoardUX.commanderDamageDealtBySeat({{ turn: 8, players: [] }}),
  dealtBadRows: StudioBoardUX.commanderDamageDealtBySeat({{ commanders: {{
    0: {{ received: [{{ fromSeat: "x", total: 9 }}, {{ fromSeat: 1, total: "9" }}, {{ fromSeat: 1, total: 5 }}] }},
  }} }}),
  tagsA0: StudioBoardUX.seatStyleTags(frameA, 0, isLand),
  tagsA1: StudioBoardUX.seatStyleTags(frameA, 1, isLand),
  tagsA2: StudioBoardUX.seatStyleTags(frameA, 2, isLand),
  tagsA3: StudioBoardUX.seatStyleTags(frameA, 3, isLand),
  tagsB1: StudioBoardUX.seatStyleTags(frameB, 1, isLand),
  tagsTurn2: StudioBoardUX.seatStyleTags(clone(frameA, {{ turn: 2 }}), 1, isLand),
  tagsTurn3: StudioBoardUX.seatStyleTags(clone(frameA, {{ turn: 3 }}), 1, isLand),
  tagsTurnNull: StudioBoardUX.seatStyleTags(clone(frameA, {{ turn: null }}), 1, isLand),
  tagsTieLands: StudioBoardUX.seatStyleTags(
    clone(frameA, {{ players: [
      {{ seat: 0, battlefield: bf(3, 0) }},
      {{ seat: 1, battlefield: bf(9, 0) }},
      {{ seat: 2, battlefield: bf(5, 0) }},
      {{ seat: 3, battlefield: bf(9, 0) }},
    ] }}), 1, isLand),
  tagsTieDamage: StudioBoardUX.seatStyleTags(
    clone(frameA, {{ commanders: {{
      0: {{ commanders: [], received: [{{ fromSeat: 2, fromName: "T", total: 14 }}, {{ fromSeat: 3, fromName: "H", total: 14 }}] }},
      1: {{ commanders: [], received: [] }},
      2: {{ commanders: [], received: [] }},
      3: {{ commanders: [], received: [] }},
    }} }}), 2, isLand),
  tagsBelowFloors: StudioBoardUX.seatStyleTags(
    clone(frameA, {{
      players: [
        {{ seat: 0, battlefield: bf(4, 0) }},
        {{ seat: 1, battlefield: bf(3, 0) }},
        {{ seat: 2, battlefield: bf(2, 0) }},
      ],
      commanders: {{
        0: {{ commanders: [], received: [{{ fromSeat: 1, fromName: "O", total: 6 }}] }},
        1: {{ commanders: [], received: [] }},
        2: {{ commanders: [], received: [] }},
      }},
    }}), 0, isLand),
  tagsBelowFloorDamageLeader: StudioBoardUX.seatStyleTags(
    clone(frameA, {{
      players: [
        {{ seat: 0, battlefield: bf(4, 0) }},
        {{ seat: 1, battlefield: bf(3, 0) }},
      ],
      commanders: {{
        0: {{ commanders: [], received: [{{ fromSeat: 1, fromName: "O", total: 6 }}] }},
        1: {{ commanders: [], received: [] }},
      }},
    }}), 1, isLand),
  tagsNoCommanders: StudioBoardUX.seatStyleTags(
    {{ turn: 6, players: frameA.players }}, 1, isLand),
  tagsNoLandFn: StudioBoardUX.seatStyleTags(frameA, 2, undefined),
  tagsMissingSeat: StudioBoardUX.seatStyleTags(frameA, 9, isLand),
}};
console.log(JSON.stringify(out));
"""
    )


def test_mp23_board_ux_playmat_and_style_tags() -> None:
    out = _mp23_board_out()

    assert out["exportsType"] == {
        "isAiSeatPilot": "function",
        "seatEmblem": "function",
        "playmatArtName": "function",
        "commanderDamageDealtBySeat": "function",
        "seatStyleTags": "function",
    }

    # The AI-seat gate: only a named non-human pilot counts. "Mensch", an empty
    # name, a missing pilot (undefined), null and a non-string pilot are not AI
    # seats; a named AI pilot ("Aggressiv") is.
    assert out["aiPilotCases"] == [False, False, False, False, True, False]

    # Emblems: seats 0..5 (PLAY) all carry distinct geometric shapes; seat 8 wraps
    # deterministically; invalid seats get no emblem rather than a wrong one.
    shapes = [e["shape"] for e in out["emblems"]]
    assert len(set(shapes[:6])) == 6, shapes
    assert out["emblemWrap"]["shape"] == shapes[0]
    assert out["emblemBad"] == [None, None, None]
    assert out["emblems"][0]["label"] == "Seat 1 emblem: circle"

    # Playmat art name: first publicly usable commander name wins.
    assert out["artName"] == "Atraxa, Praetors' Voice"
    assert out["artNameNone"] is None
    assert out["artNameNoArray"] is None

    # Dealt commander damage is totalled per dealing seat from the published
    # received rows; no commander data in the frame means unknown (null), not 0.
    assert out["dealtA"] == {"0": 4, "1": 3, "2": 28}
    assert out["dealtNoCommanders"] is None
    assert out["dealtBadRows"] == {"1": 5}

    # Frame A: seat 1 leads on lands only, seat 2 on commander damage only.
    assert [(t["kind"], t["label"]) for t in out["tagsA1"]] == [("most-lands", "Most lands: 9")]
    assert [(t["kind"], t["label"]) for t in out["tagsA2"]] == [
        ("most-commander-damage", "Most commander damage: 28")
    ]
    assert out["tagsA0"] == [] and out["tagsA3"] == []

    # Facts only (#1977 item 15): a tag names a public counter and its value, never an intent,
    # a plan or a personality; the same holds for the compact text, the title and the aria-label.
    for tag in out["tagsA1"] + out["tagsA2"] + out["tagsB1"]:
        text = " ".join([tag["label"], tag["short"], tag["title"], tag["kind"]]).lower()
        for word in (
            "aggressor",
            "aggressive",
            "ramp",
            "control",
            "plan",
            "revenge",
            "grudge",
            "threat",
            "combo",
        ):
            assert word not in text, (word, tag)
        assert any(ch.isdigit() for ch in tag["short"]), tag  # the counter is on the tile
    # One seat may carry both tags (at most two), the land tag first.
    assert [t["kind"] for t in out["tagsB1"]] == ["most-lands", "most-commander-damage"]

    # Turn gate: tags exist from turn 3 on, never before, never without a turn.
    assert out["tagsTurn2"] == []
    assert [t["kind"] for t in out["tagsTurn3"]] == ["most-lands"]
    assert out["tagsTurnNull"] == []

    # A tie leads nowhere: no tag for either tied seat.
    assert out["tagsTieLands"] == []
    assert out["tagsTieDamage"] == []

    # Floors: a unique leader below the floor earns no tag.
    assert out["tagsBelowFloors"] == []
    assert out["tagsBelowFloorDamageLeader"] == []

    # Missing commander data removes only the commander-damage tag; a missing land test
    # removes only the lands tag. An unknown seat gets nothing.
    assert [t["kind"] for t in out["tagsNoCommanders"]] == ["most-lands"]
    assert [t["kind"] for t in out["tagsNoLandFn"]] == ["most-commander-damage"]
    assert out["tagsMissingSeat"] == []


def _mp23_css_rule(css: str, selector: str) -> str:
    match = re.search(re.escape(selector) + r"\{([^}]*)\}", css)
    assert match, f"missing CSS rule {selector}"
    return match.group(1)


def _mp23_luminance(hex_color: str) -> float:
    raw = hex_color.lstrip("#")
    channels = [int(raw[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _mp23_blend(fg: str, bg: str, alpha: float) -> tuple[float, float, float]:
    def rgb(h: str) -> tuple[int, int, int]:
        raw = h.lstrip("#")
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))

    f, b = rgb(fg), rgb(bg)
    return tuple(alpha * f[i] + (1 - alpha) * b[i] for i in range(3))


def _mp23_contrast(lum_a: float, lum_b: float) -> float:
    hi, lo = max(lum_a, lum_b), min(lum_a, lum_b)
    return (hi + 0.05) / (lo + 0.05)


def test_mp23_playmat_css_contract_and_contrast() -> None:
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    base = (STATIC / "base.css").read_text(encoding="utf-8")

    # The mat itself: pinned <=14% opacity and blur(6px), decorative and click-through.
    mat = _mp23_css_rule(css, ".seat-playmat")
    opacity = float(re.search(r"opacity:\s*([0-9.]+)", mat).group(1))
    assert opacity <= 0.14, opacity
    assert "blur(6px)" in mat
    assert "pointer-events:none" in mat.replace(" ", "")

    # The panel base under the art is the playmat token (dark theme: #11141A).
    panel = _mp23_css_rule(css, ".seat.has-playmat")
    assert "var(--ink-1)" in panel
    assert "--ink-1:#11141a" in base.replace(" ", "").lower()

    # The emblem is identity by shape; its fill is the text token (not a seat colour, which
    # reached only 2.5-2.8:1 on the worst art blend) and the six shapes of the first six seats
    # are geometrically distinct clip forms.
    assert "background:var(--text)" in _mp23_css_rule(css, ".seat-emblem").replace(" ", "")
    assert not re.search(r"\.seat\[data-seat=.\d.\] \.seat-emblem\{", css)
    shape_rules = set(re.findall(r"\.seat-emblem\.shape-([a-z]+)\{", css))
    assert {"circle", "triangle", "square", "diamond", "pentagon", "hexagon"} <= shape_rules

    # WCAG: worst case is a pure-white art image at the pinned opacity over the
    # playmat base; the seat text tokens must still reach 4.5:1 against it.
    # Tokens come from the dark :root block, the default theme that precedes the
    # light-theme media query in base.css.
    dark_block = base.split("@media (prefers-color-scheme: light)")[0]
    tokens = dict(re.findall(r"(--[a-z0-9-]+):(#[0-9a-f]{6})", dark_block))
    blended = _mp23_blend("#ffffff", tokens["--ink-1"], opacity)
    blended_lum = _mp23_luminance("".join(f"{round(c):02x}" for c in blended))
    for token in ("--text", "--muted"):
        ratio = _mp23_contrast(_mp23_luminance(tokens[token]), blended_lum)
        assert ratio >= 4.5, f"{token} contrast {ratio:.2f} < 4.5 in the worst case"

    # The same bound holds in the light theme (the light media-query block and
    # :root[data-theme="light"] define the same token values): there the worst
    # case is a pure-BLACK art image at the pinned opacity over the light
    # playmat base #f3eee4, against that theme's dark seat text tokens.
    light_block = base.split("@media (prefers-color-scheme: light)", 1)[1]
    light_tokens = dict(re.findall(r"(--[a-z0-9-]+):(#[0-9a-f]{6})", light_block))
    assert light_tokens["--ink-1"] == "#f3eee4"
    light_blended = _mp23_blend("#000000", light_tokens["--ink-1"], opacity)
    light_blended_lum = _mp23_luminance("".join(f"{round(c):02x}" for c in light_blended))
    for token in ("--text", "--muted"):
        ratio = _mp23_contrast(_mp23_luminance(light_tokens[token]), light_blended_lum)
        assert ratio >= 4.5, f"{token} contrast {ratio:.2f} < 4.5 in the light-theme worst case"


def test_mp23_seat_panel_wires_playmat_for_ai_seats_only() -> None:
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")

    # The MP-23 block is gated on the header pilot through the pure board_ux.js
    # gate (behaviour-tested above): a named non-human pilot.
    assert "StudioBoardUX.isAiSeatPilot(info.pilot)" in partie_js
    assert "StudioBoardUX.playmatArtName" in partie_js
    assert "StudioBoardUX.seatEmblem" in partie_js
    assert "StudioBoardUX.seatStyleTags" in partie_js
    # The art reuses the existing card image path, like cardFace does.
    assert partie_js.count("/img-name?name=") >= 2
    assert '"seat-playmat"' in partie_js
    assert '"has-playmat"' in partie_js
    assert "seat-emblem shape-" in partie_js
    assert "pill seat-tag" in partie_js
    # the tags sit in the stats column (the plate line is full at 4-6 seats: the fit check at
    # 1440x900 found the plate clipping with them inline); compact text, full label in the title
    assert 'class: "stat-tags"' in partie_js and "tag.short || tag.label" in partie_js
    # the emblem is not a plate node (inline it truncated "Seat 3" to "Sea…" at 6 seats)
    assert "emblemNode, planButton" in partie_js and "statusNodes: [seatDeltaPill" in partie_js
    assert '"aria-label": tag.label' in partie_js
    # the art is background only and public: no referrer, decorative, the commander's name
    mp23 = partie_js.split("const isAiSeat", 1)[1].split("const winners", 1)[0]
    assert 'referrerpolicy: "no-referrer"' in mp23 and "/img-name?name=" in mp23
    assert ".hand" not in mp23 and "hand_count" not in mp23  # nothing hidden feeds identity or tags


def test_mp23_lands_tag_ignores_face_down_cards_and_needs_known_card_types() -> None:
    out = _mp23_run_node(
        f"""
{(STATIC / "board_ux.js").read_text(encoding="utf-8")}
const LANDS = new Set(["Forest", "Plains"]);
const facts = new Set(["Forest", "Plains", "Sol Ring"]);
const three = (name) => (facts.has(name) ? LANDS.has(name) : null);
const row = (names, extra = {{}}) => names.map((n) => Object.assign({{ name: n }}, extra));
const lands = (n) => row(Array.from({{ length: n }}, () => "Forest"));
const kinds = (frame, seat, fn) => StudioBoardUX.seatStyleTags(frame, seat, fn).map((t) => t.kind);
// seat 0: 5 real lands; seat 1: 4 real lands + 2 FACE-DOWN cards that carry a land name
const faceDown = {{ turn: 5, players: [
  {{ seat: 0, battlefield: lands(5) }},
  {{ seat: 1, battlefield: [...lands(4), ...row(["Forest", "Forest"], {{ face_down: true }})] }},
]}};
const sentinel = {{ turn: 5, players: [
  {{ seat: 0, battlefield: lands(5) }},
  {{ seat: 1, battlefield: [...lands(4), ...row(["(verdeckt)", "(verdeckt)"])] }},
]}};
// seat A 6 lands with facts; seat B 5 lands + one card whose facts are not loaded
const unknownCard = {{ turn: 5, players: [
  {{ seat: 0, battlefield: lands(6) }},
  {{ seat: 1, battlefield: [...lands(5), ...row(["Mystery Token"])] }},
]}};
const unknownFaceDown = {{ turn: 5, players: [
  {{ seat: 0, battlefield: lands(6) }},
  {{ seat: 1, battlefield: [...lands(5), ...row(["Mystery Token"], {{ face_down: true }})] }},
]}};
console.log(JSON.stringify({{
  faceDown0: kinds(faceDown, 0, three), faceDown1: kinds(faceDown, 1, three), sentinel1: kinds(sentinel, 1, three),
  unknown0: kinds(unknownCard, 0, three), unknown1: kinds(unknownCard, 1, three),
  unknownFd0: kinds(unknownFaceDown, 0, three),
  twoState0: kinds(unknownCard, 0, (n) => LANDS.has(n)),
}}));
"""
    )
    # a face-down card with a land name has no land type (CR 708.2a): seat 1 stays at 4 lands
    assert out["faceDown0"] == ["most-lands"] and out["faceDown1"] == []
    assert out["sentinel1"] == []
    # an unknown face-up card makes every count uncertain: no lands tag for anyone
    assert out["unknown0"] == [] and out["unknown1"] == []
    # an unknown face-down card is not a face-up card: it does not block the tag
    assert out["unknownFd0"] == ["most-lands"]
    # a caller that cannot tell (two-state false) is the old behaviour, pinned for the record
    assert out["twoState0"] == ["most-lands"]
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    mp23 = js.split("const isAiSeat", 1)[1].split("const winners", 1)[0]
    assert "state.humanSeats.includes(player.seat)" in mp23  # never on a human seat
    assert "typeof fact.type_line" in mp23  # three-state land test: unloaded facts are unknown


def test_mp23_text_on_the_mat_sits_on_an_opaque_panel_chip() -> None:
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    base = (STATIC / "base.css").read_text(encoding="utf-8")
    # the plate, the stats column and the commander line are opaque panel chips on the mat: the
    # art can lower no contrast there, whatever the image (the light theme with black art
    # dropped --good text to 3.5:1 before)
    rule = re.search(r"((?:\.seat\.has-playmat [^,{]+,?)+)\{background:var\(--panel\)", css)
    assert rule, "missing the opaque chip rule for text drawn on the mat"
    for part in (".seat-plate", ".zone-stats", ".commander-line"):
        assert part in rule.group(1), part
    assert "--panel:var(--ink-2)" in base.replace(" ", "")
    light_split = "@media (prefers-color-scheme: light)"
    for name, block in (
        ("dark", base.split(light_split)[0]),
        ("light", base.split(light_split, 1)[1]),
    ):
        tokens = dict(re.findall(r"(--[a-z0-9-]+):(#[0-9a-f]{6})", block))
        panel = tokens["--ink-2"]
        for token in ("--text", "--muted", "--good", "--warn", "--bad"):
            ratio = _mp23_contrast(_mp23_luminance(tokens[token]), _mp23_luminance(panel))
            assert ratio >= 4.5, f"{name} {token} on the panel chip: {ratio:.2f}"
        # non-text: the emblem fill (--text) against the chip
        emblem = _mp23_contrast(_mp23_luminance(tokens["--text"]), _mp23_luminance(panel))
        assert emblem >= 3, f"{name} emblem {emblem:.2f}"
