"""Tests for #1948 (MP-23): AI-seat commander-art playmat identity, geometric seat
emblems and public style tags in PLAY.

The tag/emblem/art-name logic lives in board_ux.js as pure functions over the
engine-published frame (commander_status via frame.commanders, battlefield names,
turn number) and is exercised through node, like the other PLAY board tests.
The AI-seat gate itself (isAiSeatPilot) is a pure board_ux.js function too and is
behaviour-tested through node: only a named non-human header pilot is an AI seat.
The playmat CSS contract (<=14% opacity, blur(6px), playmat base token) and the
WCAG contrast bound are pinned statically for both themes: even against a
worst-case pure-white art image blended at the pinned opacity over the dark
playmat base #11141A — and a pure-black one over the light base #f3eee4 — the
seat text tokens (--text, --muted) keep >= 4.5:1 contrast.
"""

from __future__ import annotations

import json
import re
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


def _board_out() -> dict:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    return _run_node(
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


def test_board_ux_playmat_and_style_tags() -> None:
    out = _board_out()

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
    assert [(t["kind"], t["label"]) for t in out["tagsA1"]] == [("ramp", "Ramp · 9 lands")]
    assert [(t["kind"], t["label"]) for t in out["tagsA2"]] == [
        ("aggressor", "Aggressor · 28 commander damage")
    ]
    assert out["tagsA0"] == [] and out["tagsA3"] == []

    # One seat may carry both tags (at most two), Ramp first.
    assert [t["kind"] for t in out["tagsB1"]] == ["ramp", "aggressor"]

    # Turn gate: tags exist from turn 3 on, never before, never without a turn.
    assert out["tagsTurn2"] == []
    assert [t["kind"] for t in out["tagsTurn3"]] == ["ramp"]
    assert out["tagsTurnNull"] == []

    # A tie leads nowhere: no tag for either tied seat.
    assert out["tagsTieLands"] == []
    assert out["tagsTieDamage"] == []

    # Floors: a unique leader below the floor earns no tag.
    assert out["tagsBelowFloors"] == []
    assert out["tagsBelowFloorDamageLeader"] == []

    # Missing commander data removes only the Aggressor tag; a missing land test
    # removes only the Ramp tag. An unknown seat gets nothing.
    assert [t["kind"] for t in out["tagsNoCommanders"]] == ["ramp"]
    assert [t["kind"] for t in out["tagsNoLandFn"]] == ["aggressor"]
    assert out["tagsMissingSeat"] == []


def _css_rule(css: str, selector: str) -> str:
    match = re.search(re.escape(selector) + r"\{([^}]*)\}", css)
    assert match, f"missing CSS rule {selector}"
    return match.group(1)


def _luminance(hex_color: str) -> float:
    raw = hex_color.lstrip("#")
    channels = [int(raw[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _blend(fg: str, bg: str, alpha: float) -> tuple[float, float, float]:
    def rgb(h: str) -> tuple[int, int, int]:
        raw = h.lstrip("#")
        return (int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))

    f, b = rgb(fg), rgb(bg)
    return tuple(alpha * f[i] + (1 - alpha) * b[i] for i in range(3))


def _contrast(lum_a: float, lum_b: float) -> float:
    hi, lo = max(lum_a, lum_b), min(lum_a, lum_b)
    return (hi + 0.05) / (lo + 0.05)


def test_playmat_css_contract_and_contrast() -> None:
    css = (STATIC / "partie.css").read_text(encoding="utf-8")
    base = (STATIC / "base.css").read_text(encoding="utf-8")

    # The mat itself: pinned <=14% opacity and blur(6px), decorative and click-through.
    mat = _css_rule(css, ".seat-playmat")
    opacity = float(re.search(r"opacity:\s*([0-9.]+)", mat).group(1))
    assert opacity <= 0.14, opacity
    assert "blur(6px)" in mat
    assert "pointer-events:none" in mat.replace(" ", "")

    # The panel base under the art is the playmat token (dark theme: #11141A).
    panel = _css_rule(css, ".seat.has-playmat")
    assert "var(--ink-1)" in panel
    assert "--ink-1:#11141a" in base.replace(" ", "").lower()

    # Every PLAY seat (0..5) has its own emblem colour slot and the six shapes of
    # the first six seats are geometrically distinct clip/border forms.
    for seat in range(6):
        assert f'.seat[data-seat="{seat}"] .seat-emblem' in css
    shape_rules = set(re.findall(r"\.seat-emblem\.shape-([a-z]+)\{", css))
    assert {"circle", "triangle", "square", "diamond", "pentagon", "hexagon"} <= shape_rules

    # WCAG: worst case is a pure-white art image at the pinned opacity over the
    # playmat base; the seat text tokens must still reach 4.5:1 against it.
    # Tokens come from the dark :root block, the default theme that precedes the
    # light-theme media query in base.css.
    dark_block = base.split("@media (prefers-color-scheme: light)")[0]
    tokens = dict(re.findall(r"(--[a-z0-9-]+):(#[0-9a-f]{6})", dark_block))
    blended = _blend("#ffffff", tokens["--ink-1"], opacity)
    blended_lum = _luminance("".join(f"{round(c):02x}" for c in blended))
    for token in ("--text", "--muted"):
        ratio = _contrast(_luminance(tokens[token]), blended_lum)
        assert ratio >= 4.5, f"{token} contrast {ratio:.2f} < 4.5 in the worst case"

    # The same bound holds in the light theme (the light media-query block and
    # :root[data-theme="light"] define the same token values): there the worst
    # case is a pure-BLACK art image at the pinned opacity over the light
    # playmat base #f3eee4, against that theme's dark seat text tokens.
    light_block = base.split("@media (prefers-color-scheme: light)", 1)[1]
    light_tokens = dict(re.findall(r"(--[a-z0-9-]+):(#[0-9a-f]{6})", light_block))
    assert light_tokens["--ink-1"] == "#f3eee4"
    light_blended = _blend("#000000", light_tokens["--ink-1"], opacity)
    light_blended_lum = _luminance("".join(f"{round(c):02x}" for c in light_blended))
    for token in ("--text", "--muted"):
        ratio = _contrast(_luminance(light_tokens[token]), light_blended_lum)
        assert ratio >= 4.5, f"{token} contrast {ratio:.2f} < 4.5 in the light-theme worst case"


def test_seat_panel_wires_playmat_for_ai_seats_only() -> None:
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
