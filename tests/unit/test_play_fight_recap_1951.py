"""Tests for #1951 (MP-26): PLAY clash recap chip in the right rail.

The recap is a pure snapshot-difference projection (StudioBoardUX.observeRecapFrame):
one chip per qualified clash, emitted exactly once when the stack stands empty outside
combat — combat damage observed in the combat window >= 15, a single-transition
battlefield loss >= 4 (wipe), a stack that reached >= 3 with at least one spell cast,
or an elimination. The cast count comes from the one shared classification
(classifyLogEntry, the same call the log tiles use), so a deep stack of pure triggers
never claims to be a stack war. The chip names trigger kinds and published numbers
only: it never names a key card, because the frames publish stack entries as bare
names without event types (bridge audit #1933, Q8).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> str:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    proc = subprocess.run(
        ["node", "-"],
        input=board_js + "\n" + script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return proc.stdout


_PREAMBLE = r"""
const seatName = (s) => `Sitz ${s + 1}`;
const perms = (n, damage = 0) => Array.from({ length: n }, () => ({ name: "Creature", damage }));
const P = (seat, life, bf, lost = false) => ({ seat, life, lost, battlefield: bf });
const F = (over) => Object.assign({
  turn: 3, phase: "precombat_main", step: null, seat: 0,
  decision_class: "priority", chosen: [], stack: [], players: [],
}, over);
function drive(frames, infos) {
  const tracker = StudioBoardUX.createRecapTracker();
  const recaps = [];
  frames.forEach((frame, i) => {
    const recap = StudioBoardUX.observeRecapFrame(tracker, frame, infos ? infos[i] : null);
    if (recap) recaps.push(recap);
  });
  return recaps;
}
"""


def test_recap_wipe_acceptance_exactly_one_chip() -> None:
    out = _run_node(
        _PREAMBLE
        + r"""
const frames = [
  F({ stack: ["Wrath of God"], players: [P(0, 40, perms(4)), P(1, 40, perms(3)), P(2, 40, perms(3)), P(3, 40, perms(0))] }),
  F({ stack: [], players: [P(0, 40, perms(0)), P(1, 40, perms(0)), P(2, 40, perms(0)), P(3, 40, perms(0))] }),
  F({ stack: [], players: [P(0, 40, perms(1)), P(1, 40, perms(0)), P(2, 40, perms(0)), P(3, 40, perms(0))] }),
  F({ stack: [], players: [P(0, 40, perms(1)), P(1, 40, perms(1)), P(2, 40, perms(0)), P(3, 40, perms(0))] }),
];
const recaps = drive(frames, null);
const view = recaps.length === 1 ? StudioBoardUX.buildRecapView(recaps[0], seatName) : null;
console.log(JSON.stringify({ recaps, view }));
"""
    )

    data = json.loads(out)
    recaps = data["recaps"]
    # Acceptance: a 10-permanent wipe yields exactly one recap chip.
    assert len(recaps) == 1, recaps
    recap = recaps[0]
    assert recap["triggers"] == [{"kind": "wipe", "dropped": 10}], recap
    assert recap["netPermanents"] == [
        {"seat": 0, "delta": -4},
        {"seat": 1, "delta": -3},
        {"seat": 2, "delta": -3},
    ], recap
    assert recap["lifeDeltas"] == [], recap
    assert recap["eliminatedSeats"] == [], recap
    view = data["view"]
    assert view is not None
    assert "Board wipe · 10 permanents lost" in view["lines"], view
    assert "Permanents · Sitz 1 \u22124 · Sitz 2 \u22123 · Sitz 3 \u22123" in view["lines"], view
    # The chip never names a key card — the wipe spell's name stays unpublished as a cause.
    assert "Wrath of God" not in " ".join(view["lines"]), view


def test_recap_combat_threshold_and_emission_timing() -> None:
    out = _run_node(
        _PREAMBLE
        + r"""
function combatRun(damageLife, marked) {
  const base = [P(0, 40, perms(3)), P(1, 40, perms(2)), P(2, 40, perms(0)), P(3, 40, perms(0))];
  const hurt = [P(0, 40, perms(3)), P(1, 40 - damageLife, [{ name: "Creature", damage: marked }, { name: "Creature", damage: 0 }]), P(2, 40, perms(0)), P(3, 40, perms(0))];
  const frames = [
    F({ phase: "precombat_main", players: base }),
    F({ phase: "combat", step: "begin_combat", players: base }),
    F({ phase: "combat", step: "declare_attackers", decision_class: "declare_attacker",
        combat: { attacks: [{ attacker: "Creature", target: "Sitz 2" }, { attacker: "Creature", target: "Sitz 2" }] }, players: base }),
    F({ phase: "combat", step: "declare_blockers", decision_class: "declare_blocker",
        combat: { blocks: [{ blocker: "Creature", attacker: "Creature" }] }, players: base }),
    F({ phase: "combat", step: "end_combat", players: hurt }),
    F({ phase: "postcombat_main", players: [P(0, 40, perms(3)), P(1, 40 - damageLife, perms(2)), P(2, 40, perms(0)), P(3, 40, perms(0))] }),
  ];
  const tracker = StudioBoardUX.createRecapTracker();
  const counts = [];
  const recaps = [];
  for (const frame of frames) {
    const recap = StudioBoardUX.observeRecapFrame(tracker, frame, null);
    if (recap) recaps.push(recap);
    counts.push(recaps.length);
  }
  return { counts, recaps };
}
const big = combatRun(17, 5);      // 17 life lost + 5 marked = 22 combat damage
const small = combatRun(8, 0);     // 8 < 15: silent
const edge = combatRun(15, 0);     // exactly 15: qualifies
console.log(JSON.stringify({ big, small, edge }));
"""
    )

    data = json.loads(out)
    big = data["big"]
    # No chip while the combat is still running (frame 5 is end_combat); the chip
    # lands on the first frame after the combat, with the stack empty.
    assert big["counts"] == [0, 0, 0, 0, 0, 1], big
    assert len(big["recaps"]) == 1
    recap = big["recaps"][0]
    assert recap["triggers"] == [{"kind": "combat", "damage": 22}], recap
    assert recap["lifeDeltas"] == [{"seat": 1, "delta": -17}], recap
    assert recap["netPermanents"] == [], recap
    assert data["small"]["recaps"] == [], data["small"]
    assert len(data["edge"]["recaps"]) == 1, data["edge"]
    assert data["edge"]["recaps"][0]["triggers"] == [{"kind": "combat", "damage": 15}]


def test_recap_stack_war_needs_a_classified_spell() -> None:
    out = _run_node(
        _PREAMBLE
        + r"""
const facts = {
  "Lightning Bolt": { type_line: "Instant" },
  "Counterspell": { type_line: "Instant" },
  "Giant Growth": { type_line: "Instant" },
  "Shock": { type_line: "Instant" },
  "Opt": { type_line: "Instant" },
  "Rhystic Study": { type_line: "Enchantment" }
};
const quiet = [P(0, 40, perms(2)), P(1, 40, perms(2))];
function run(entries) {
  const tracker = StudioBoardUX.createRecapTracker();
  const kinds = [];
  const recaps = [];
  for (const { frame, text } of entries) {
    const info = StudioBoardUX.classifyLogEntry(frame, text, facts);
    kinds.push(info.kind);
    const recap = StudioBoardUX.observeRecapFrame(tracker, frame, info);
    if (recap) recaps.push(recap);
  }
  return { kinds, recaps };
}
const war = run([
  { frame: F({ stack: [], players: quiet }), text: "passes" },
  { frame: F({ stack: [], chosen: ["Lightning Bolt — Seat 2"], players: quiet }), text: "Cast Lightning Bolt" },
  { frame: F({ stack: ["Lightning Bolt"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt"], chosen: ["Counterspell — Lightning Bolt"], players: quiet }), text: "Cast Counterspell" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell"], chosen: ["Giant Growth — Creature"], players: quiet }), text: "Cast Giant Growth" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell", "Giant Growth"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt"], players: quiet }), text: "passes" },
  { frame: F({ stack: [], players: quiet }), text: "passes" },
]);
const triggersOnly = run([
  { frame: F({ stack: [], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Rhystic Study"], decision_class: "trigger_order", players: quiet }), text: "Trigger: Rhystic Study" },
  { frame: F({ stack: ["Rhystic Study", "Rhystic Study"], decision_class: "trigger_order", players: quiet }), text: "Trigger: Rhystic Study" },
  { frame: F({ stack: ["Rhystic Study", "Rhystic Study", "Rhystic Study"], decision_class: "trigger_order", players: quiet }), text: "Trigger: Rhystic Study" },
  { frame: F({ stack: [], players: quiet }), text: "passes" },
]);
function runCounted(entries) {
  const tracker = StudioBoardUX.createRecapTracker();
  const counts = [];
  const recaps = [];
  for (const { frame, text } of entries) {
    const info = StudioBoardUX.classifyLogEntry(frame, text, facts);
    const recap = StudioBoardUX.observeRecapFrame(tracker, frame, info);
    if (recap) recaps.push(recap);
    counts.push(recaps.length);
  }
  return { counts, recaps };
}
const growth = runCounted([
  { frame: F({ stack: [], players: quiet }), text: "passes" },
  { frame: F({ stack: [], chosen: ["Lightning Bolt — Seat 2"], players: quiet }), text: "Cast Lightning Bolt" },
  { frame: F({ stack: ["Lightning Bolt"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt"], chosen: ["Counterspell — Lightning Bolt"], players: quiet }), text: "Cast Counterspell" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell"], chosen: ["Giant Growth — Creature"], players: quiet }), text: "Cast Giant Growth" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell", "Giant Growth"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell", "Giant Growth"], chosen: ["Shock — Seat 2"], players: quiet }), text: "Cast Shock" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell", "Giant Growth", "Shock"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell", "Giant Growth", "Shock"], chosen: ["Opt — Seat 1"], players: quiet }), text: "Cast Opt" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell", "Giant Growth", "Shock", "Opt"], players: quiet }), text: "passes" },
  { frame: F({ stack: ["Lightning Bolt", "Counterspell", "Giant Growth", "Shock"], players: quiet }), text: "passes" },
  { frame: F({ stack: [], players: quiet }), text: "passes" },
]);
console.log(JSON.stringify({ war, triggersOnly, growth }));
"""
    )

    data = json.loads(out)
    war = data["war"]
    # The shared classification drives the cast count (same classifyLogEntry as the log).
    assert war["kinds"].count("cast") == 3, war
    assert len(war["recaps"]) == 1, war
    assert war["recaps"][0]["triggers"] == [{"kind": "stack", "peak": 3, "spells": 3}], war
    # A stack of three pure triggers is deep, but it is not a stack war of spells.
    assert data["triggersOnly"]["kinds"].count("trigger") == 3, data["triggersOnly"]
    assert data["triggersOnly"]["recaps"] == [], data["triggersOnly"]
    growth = data["growth"]
    # A war that keeps growing (3 -> 5 deep) emits nothing while the stack stands —
    # a chip mid-war would interrupt the very decisions it reports on. The single
    # recap lands on the frame that empties the stack and carries the full peak.
    assert growth["counts"] == [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1], growth
    assert len(growth["recaps"]) == 1, growth
    assert growth["recaps"][0]["triggers"] == [{"kind": "stack", "peak": 5, "spells": 5}], growth


def test_recap_elimination_then_a_second_clash() -> None:
    out = _run_node(
        _PREAMBLE
        + r"""
const frames = [
  F({ players: [P(0, 40, perms(3)), P(1, 40, perms(2)), P(2, 40, perms(2)), P(3, 40, perms(0))] }),
  F({ stack: ["Doom Blade"], players: [P(0, 40, perms(3)), P(1, 40, perms(2)), P(2, -5, perms(2), true), P(3, 40, perms(0))] }),
  F({ stack: [], players: [P(0, 40, perms(3)), P(1, 40, perms(2)), P(2, -5, perms(2), true), P(3, 40, perms(0))] }),
  F({ stack: ["Wrath of God"], players: [P(0, 40, perms(6)), P(1, 40, perms(2)), P(2, -5, perms(2), true), P(3, 40, perms(0))] }),
  F({ stack: [], players: [P(0, 40, perms(1)), P(1, 40, perms(2)), P(2, -5, perms(2), true), P(3, 40, perms(0))] }),
];
const recaps = drive(frames, null);
const views = recaps.map((r) => StudioBoardUX.buildRecapView(r, seatName));
console.log(JSON.stringify({ recaps, views }));
"""
    )

    data = json.loads(out)
    recaps = data["recaps"]
    assert len(recaps) == 2, recaps
    first, second = recaps
    assert first["triggers"] == [{"kind": "elimination", "seats": [2]}], first
    assert first["eliminatedSeats"] == [2], first
    # Display rule: an eliminated seat shows life 0, so the visible delta is 40 -> 0.
    assert first["lifeDeltas"] == [{"seat": 2, "delta": -40}], first
    assert "Elimination · Sitz 3" in data["views"][0]["lines"], data["views"]
    assert "Life · Sitz 3 \u221240" in data["views"][0]["lines"], data["views"]
    assert second["triggers"] == [{"kind": "wipe", "dropped": 5}], second
    assert second["netPermanents"] == [{"seat": 0, "delta": -5}], second


def test_recap_snapshot_and_silent_discards() -> None:
    out = _run_node(
        _PREAMBLE
        + r"""
const snap = StudioBoardUX.recapSnapshot(F({
  turn: 7, phase: "combat", stack: ["A", "B"],
  players: [P(0, null, [{ name: "Creature", damage: 2 }, { name: "Creature", damage: 3 }]), P(1, 40, perms(1))],
}));
const smallDrop = drive([
  F({ players: [P(0, 40, perms(5)), P(1, 40, perms(0))] }),
  F({ players: [P(0, 40, perms(2)), P(1, 40, perms(0))] }),
  F({ players: [P(0, 40, perms(2)), P(1, 40, perms(0))] }),
], null);
const shallowStack = drive([
  F({ stack: [], players: [P(0, 40, perms(1))] }),
  F({ stack: ["A"], players: [P(0, 40, perms(1))] }),
  F({ stack: ["A", "B"], players: [P(0, 40, perms(1))] }),
  F({ stack: [], players: [P(0, 40, perms(1))] }),
], null);
console.log(JSON.stringify({ snap, smallDrop, shallowStack }));
"""
    )

    data = json.loads(out)
    snap = data["snap"]
    assert snap["turn"] == 7 and snap["stackDepth"] == 2 and snap["combat"] is True, snap
    assert snap["markedDamage"] == 5, snap
    assert snap["seats"][0]["life"] is None, snap
    assert snap["seats"][0]["permanents"] == 2, snap
    # Below every threshold nothing is shown: a 3-permanent loss and a 2-deep stack
    # close silently instead of producing a chip.
    assert data["smallDrop"] == [], data
    assert data["shallowStack"] == [], data


def test_recap_wiring_static() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    # Pure layer is exported from the shared board module (no new script file).
    for name in ("createRecapTracker", "observeRecapFrame", "buildRecapView", "recapSnapshot"):
        assert name in board_js, name
    # No key-card concept exists in the derivation: frames publish no event type for one.
    assert "keyCard" not in board_js
    # The wiring feeds each recorded frame once, after the log pass, with the shared
    # classification of that same frame (the classifyLogEntry call appendLog makes).
    assert "appendLog(from);" in partie_js
    assert "observeRecapFrames();" in partie_js
    assert partie_js.index("appendLog(from);") < partie_js.index("observeRecapFrames();")
    assert "StudioBoardUX.classifyLogEntry(frame, answer(frame), state.facts)" in partie_js
    assert "StudioBoardUX.observeRecapFrame(state.recapTracker, frame, info)" in partie_js
    # The rail lives in the right rail (#side), next to the stack rail.
    assert 'id="recap-rail"' in partie_html
    assert partie_html.index('id="recap-rail"') < partie_html.index('id="stack"')
    # Reset paths clear the tracker with the frames.
    assert "resetRecap();" in partie_js
    # The empty game list clears the recap state with everything else, so no stale
    # chip outlives the last loaded game. (The call is typeof-guarded like the other
    # recap call sites: the node harnesses lift listGames out of this file on its own,
    # where the recap helpers do not exist.)
    list_games = partie_js[partie_js.index("async function listGames") :]
    empty_branch = list_games[: list_games.index("return false;")]
    assert "resetRecap" in empty_branch
