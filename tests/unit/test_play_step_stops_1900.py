"""Unit tests for #1900 (follow-up to #1823): per-step stops for auto-pass,
split by turn scope (own turn vs. opponents' turns), layered on the three
response profiles of turn_bar.js.

The stop matrix defaults are derived from the profiles' coarse halt toggles,
so behaviour without an explicit per-step configuration must reproduce the
pre-#1900 halt rules exactly. The "nothing real to do" decision keeps coming
exclusively from the engine's legal_options: a pass is only ever the pass
option the engine itself offered, never a client-side invention.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"
TURN_BAR_JS = STATIC_DIR / "turn_bar.js"

ALL_STEPS = [
    "untap",
    "upkeep",
    "draw",
    "precombat_main",
    "begin_combat",
    "declare_attackers",
    "declare_blockers",
    "first_combat_damage",
    "combat_damage",
    "end_combat",
    "postcombat_main",
    "end_turn",
    "cleanup",
]
COMBAT_HALT_STEPS = [
    "begin_combat",
    "declare_attackers",
    "declare_blockers",
    "first_combat_damage",
    "combat_damage",
]


def _run_node(script: str) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    src = "\n".join([TURN_BAR_JS.read_text(encoding="utf-8"), script])
    proc = subprocess.run([node, "-e", src], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else {}


_PENDING_JS = """
const players = [
  { seat: 0, player_id: "p0" },
  { seat: 1, player_id: "p1" }
];
// seat 0 is always the seat being asked; activeId "p0" = own turn, "p1" = opponent's turn
const prio = (step, activeId, extraOpts = [], stack = []) => ({
  decision_id: "d_prio",
  seat: 0,
  decision_class: "priority",
  legal_options: [
    { option_id: "opt_pass", option_type: "pass_priority", label: "Pass Priority" },
    ...extraOpts
  ],
  pilot_state: { active_player_id: activeId, step, players, stack }
});
"""


def test_step_stop_defaults_reproduce_profile_halts() -> None:
    """The derived step x scope matrix matches the legacy coarse halt rules
    for every profile: combat steps halt on any turn, main steps only on the
    own turn, the end step only on opponents' turns, nothing else — notably
    end_combat never halted by step alone and must stay off."""
    data = _run_node(
        "const ALL = "
        + json.dumps(ALL_STEPS)
        + ";\nconst COMBAT = "
        + json.dumps(COMBAT_HALT_STEPS)
        + ";\n"
        + """
const assert = require("assert");
const expected = {
  full_control: { own: [...COMBAT, "precombat_main", "postcombat_main"], opponent: [...COMBAT, "end_turn"] },
  big_moments: { own: [...COMBAT, "precombat_main", "postcombat_main"], opponent: [...COMBAT, "end_turn"] },
  auto_pass: { own: [...COMBAT], opponent: [...COMBAT] }
};
for (const [mode, scopes] of Object.entries(expected)) {
  const matrix = StudioTurnBar.defaultStepStops(mode);
  assert.deepStrictEqual(Object.keys(matrix).sort(), ["opponent", "own"]);
  for (const [scope, onSteps] of Object.entries(scopes)) {
    assert.deepStrictEqual(Object.keys(matrix[scope]).sort(), [...ALL].sort());
    for (const step of ALL) {
      assert.strictEqual(matrix[scope][step], onSteps.includes(step), `${mode}/${scope}/${step}`);
    }
  }
}
// unknown profile falls back to big_moments, like defaultHaltConfig
assert.deepStrictEqual(StudioTurnBar.defaultStepStops("nope"), StudioTurnBar.defaultStepStops("big_moments"));
assert.deepStrictEqual(StudioTurnBar.normalizeStepStops(null, "nope"), StudioTurnBar.defaultStepStops("big_moments"));
// scope model is exactly own vs. opponents' turns
assert.deepStrictEqual(StudioTurnBar.STEP_STOP_SCOPES.map((s) => s.key), ["own", "opponent"]);
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_evaluation_parity_and_per_step_overrides() -> None:
    """Without stepStops the evaluator behaves exactly as before #1900; an
    explicit per-step choice wins over the coarse profile toggle for that
    step and scope only, and the two scopes never leak into each other."""
    data = _run_node(
        _PENDING_JS
        + """
const assert = require("assert");
const ev = StudioTurnBar.evaluateResponseProfile;

// --- parity with the pre-#1900 coarse rules (no stepStops anywhere) ---
assert.strictEqual(ev(prio("end_turn", "p1"), "big_moments").action, "stop");
assert.strictEqual(ev(prio("end_turn", "p1"), "auto_pass").action, "pass");
assert.strictEqual(ev(prio("upkeep", "p1"), "big_moments").action, "pass");
assert.strictEqual(ev(prio("precombat_main", "p0"), "big_moments").action, "stop");
assert.strictEqual(ev(prio("precombat_main", "p0"), "auto_pass").action, "pass");
assert.strictEqual(ev(prio("declare_blockers", "p1"), "auto_pass").action, "stop");
assert.strictEqual(ev(prio("end_combat", "p1"), "big_moments").action, "pass");
// coarse toggle overrides still feed the derived defaults
assert.strictEqual(ev(prio("end_turn", "p1"), "auto_pass", { haltOpponentEndStep: true }).action, "stop");
assert.strictEqual(ev(prio("declare_blockers", "p1"), "big_moments", { haltCombat: false }).action, "pass");

// --- explicit per-step choices win over the profile defaults ---
// turn a stop ON where the profile passes (opponent upkeep under auto_pass)
const on = ev(prio("upkeep", "p1"), "auto_pass", { stepStops: { opponent: { upkeep: true } } });
assert.strictEqual(on.action, "stop");
assert.ok(on.reason.includes("Versorgung") && on.reason.includes("fremder Zug"));
// turn a stop OFF where the profile halts (opponent end step under big_moments)
assert.strictEqual(
  ev(prio("end_turn", "p1"), "big_moments", { stepStops: { opponent: { end_turn: false } } }).action,
  "pass"
);
// turn a combat stop OFF for one step only; the neighbouring combat step still halts
assert.strictEqual(
  ev(prio("declare_blockers", "p1"), "big_moments", { stepStops: { opponent: { declare_blockers: false } } }).action,
  "pass"
);
assert.strictEqual(
  ev(prio("declare_attackers", "p1"), "big_moments", { stepStops: { opponent: { declare_blockers: false } } }).action,
  "stop"
);

// --- scopes are independent: an own-turn stop never fires on opponents' turns ---
assert.strictEqual(
  ev(prio("upkeep", "p1"), "auto_pass", { stepStops: { own: { upkeep: true } } }).action,
  "pass"
);
const ownStop = ev(prio("upkeep", "p0"), "auto_pass", { stepStops: { own: { upkeep: true } } });
assert.strictEqual(ownStop.action, "stop");
assert.ok(ownStop.reason.includes("eigener Zug"));
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_step_stops_fail_safe_and_legal_options_stay_the_only_source() -> None:
    """Step stops never weaken the fail-safe halts and never invent an action:
    the data-driven halts (stack, playable options from legal_options) fire
    before the step matrix, a missing engine pass option always stops, and a
    pass returns exactly the option_id the engine offered."""
    data = _run_node(
        _PENDING_JS
        + """
const assert = require("assert");
const ev = StudioTurnBar.evaluateResponseProfile;

// playable options from legal_options halt even at a step with no stop set
const playable = ev(
  prio("upkeep", "p1", [{ option_id: "opt_bolt", option_type: "cast_spell", label: "Lightning Bolt" }]),
  "auto_pass",
  { stepStops: { opponent: { upkeep: false } } }
);
assert.strictEqual(playable.action, "stop");
assert.ok(playable.reason.includes("spielbare Aktionen"));

// a non-empty stack halts even where the step stop was explicitly switched off
const stacked = ev(
  prio("upkeep", "p1", [], [{ object_id: "s1", name: "Rhystic Study Trigger", face_down: false }]),
  "auto_pass",
  { stepStops: { opponent: { upkeep: false } } }
);
assert.strictEqual(stacked.action, "stop");
assert.ok(stacked.reason.includes("Rhystic Study Trigger"));

// step stop set but the engine offered no pass option: fail-safe stop, no fabricated pass
const noPass = {
  decision_id: "d_np",
  seat: 0,
  decision_class: "priority",
  legal_options: [],
  pilot_state: { active_player_id: "p1", step: "upkeep", players, stack: [] }
};
assert.strictEqual(ev(noPass, "auto_pass", { stepStops: { opponent: { upkeep: true } } }).action, "stop");

// a pass is exactly the engine's own pass option, nothing client-invented
const passed = ev(prio("upkeep", "p1"), "auto_pass");
assert.strictEqual(passed.action, "pass");
assert.strictEqual(passed.optionId, "opt_pass");

// unknown step stays a fail-safe halt even with a full custom matrix present
assert.strictEqual(
  ev(prio("mystery_step", "p1"), "auto_pass", { stepStops: StudioTurnBar.defaultStepStops("auto_pass") }).action,
  "stop"
);
// full control still never auto-passes, step matrix or not
assert.strictEqual(
  ev(prio("upkeep", "p1"), "full_control", { stepStops: { opponent: { upkeep: false } } }).action,
  "stop"
);
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_normalize_step_stops_persistence_shape() -> None:
    """normalizeStepStops produces the complete matrix the settings layer
    persists as JSON under the studio.* localStorage key: unknown scopes,
    unknown steps and non-boolean values from stored data are dropped, and a
    stored matrix round-trips unchanged."""
    data = _run_node(
        """
const assert = require("assert");
assert.strictEqual(StudioTurnBar.STEP_STOPS_STORAGE_KEY, "studio.play.stepStops");

// garbage in -> clean defaults out
const clean = StudioTurnBar.normalizeStepStops(
  { own: { upkeep: "yes", bogus_step: true }, enemy: { upkeep: true }, extra: 1 },
  "auto_pass"
);
assert.deepStrictEqual(clean, StudioTurnBar.defaultStepStops("auto_pass"));
assert.deepStrictEqual(Object.keys(clean).sort(), ["opponent", "own"]);
assert.ok(!("bogus_step" in clean.own));

// a partial choice is completed with the profile defaults
const partial = StudioTurnBar.normalizeStepStops({ opponent: { upkeep: true } }, "big_moments");
assert.strictEqual(partial.opponent.upkeep, true);
assert.strictEqual(partial.opponent.end_turn, true);
assert.strictEqual(partial.own.upkeep, false);

// JSON round-trip (the localStorage persistence shape) is stable
const stored = JSON.parse(JSON.stringify(partial));
assert.deepStrictEqual(StudioTurnBar.normalizeStepStops(stored, "big_moments"), partial);

// and the stored matrix drives the evaluator as-is
const ev = StudioTurnBar.evaluateResponseProfile(
  {
    decision_id: "d_rt",
    seat: 0,
    decision_class: "priority",
    legal_options: [{ option_id: "opt_pass", option_type: "pass_priority", label: "Pass Priority" }],
    pilot_state: {
      active_player_id: "p1",
      step: "upkeep",
      players: [{ seat: 0, player_id: "p0" }, { seat: 1, player_id: "p1" }],
      stack: []
    }
  },
  "big_moments",
  { stepStops: stored }
);
assert.strictEqual(ev.action, "stop");
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_step_stops_static_guards() -> None:
    """The step-stop model lives in turn_bar.js only and keeps the module's
    invariants (no inline styles, read-only projection over legal_options)."""
    tb_js = TURN_BAR_JS.read_text(encoding="utf-8")
    for sym in (
        "STEP_STOP_SCOPES",
        "STEP_STOPS_STORAGE_KEY",
        "defaultStepStops",
        "normalizeStepStops",
        "resolveStepStops",
    ):
        assert sym in tb_js, sym
    assert "style=" not in tb_js
    # the pass decision still reads the engine's legal_options in this module
    assert "pending.legal_options" in tb_js
