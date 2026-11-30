"""Unit tests and static/authority checks for #1946 (MP-21): Z key = the engine's native
cancel_mana_payment during a mana payment, and a compact press-again confirmation for two
lossy misclick shapes (confirming 0 attackers while an attack is offered; choosing your own
creature as the target of a damage-dealing source).

The guard logic lives in precommit_ux.js as pure functions over the published decision
(legal_options + pilot_state) and public card facts; partie.js only wires it in. Nothing
here or there submits, fetches or decides a rule — a confirmed second send carries exactly
the payload the first send would have carried.

The press-again arm/confirm state machine is likewise pure logic in precommit_ux.js
(StudioPreCommitUX.createArmMachine + signatureFor, the signature binding the payload's
ordering as well as its selection); partie.js keeps one machine instance and mirrors its
current record for the guard strip. The behavioural tests below run the machine and the
real partie.js wiring (functions grabbed from the page source, the repo's Node-vm pattern)
through arm → confirm → send, every disarm path, and the review mutations B1/B2, which
must turn the suite red.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = REPO_ROOT / "src" / "commander_lab" / "studio" / "static"
PRECOMMIT_JS = STATIC_DIR / "precommit_ux.js"
PARTIE_JS = STATIC_DIR / "partie.js"
PARTIE_HTML = STATIC_DIR / "partie.html"
PARTIE_CSS = STATIC_DIR / "partie.css"


def _run_node(script: str) -> dict[str, object]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    src = "\n".join([PRECOMMIT_JS.read_text(encoding="utf-8"), script])
    proc = subprocess.run([node, "-e", src], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1]) if lines else {}


def test_cancel_option_id_only_for_mana_payment_with_native_cancel() -> None:
    """Bridge audit #1933 Q5: every mana_payment decision carries cancel_mana_payment as a
    regular option. The Z key may only ever resolve to that offered option."""
    data = _run_node(
        """
const assert = require("assert");
const manaPayment = {
  decision_id: "d_pay", seat: 0, decision_class: "mana_payment",
  legal_options: [
    { option_id: "o_cancel", option_type: "cancel_mana_payment", label: "Cancel mana payment" },
    { option_id: "o_forest", option_type: "mana_ability", label: "Forest — {T}: Add {G}." }
  ],
  pilot_state: { players: [] }
};
assert.strictEqual(StudioPreCommitUX.cancelOptionId(manaPayment), "o_cancel");

// no cancel offered -> no Z action (fail closed, never invent one)
const noCancel = { ...manaPayment, legal_options: [manaPayment.legal_options[1]] };
assert.strictEqual(StudioPreCommitUX.cancelOptionId(noCancel), null);

// the class gate: a cancel-shaped option outside a mana payment is not a payment cancel
const priority = { ...manaPayment, decision_class: "priority" };
assert.strictEqual(StudioPreCommitUX.cancelOptionId(priority), null);

assert.strictEqual(StudioPreCommitUX.cancelOptionId(null), null);
assert.strictEqual(StudioPreCommitUX.cancelOptionId({}), null);
assert.strictEqual(StudioPreCommitUX.cancelOptionId({ decision_class: "mana_payment" }), null);
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_zero_attacker_guard_only_for_empty_confirm_with_attack_offered() -> None:
    """Fixture shape mirrors tests/fixtures/boardclick_payloads.json (declare_attacker):
    one hold_attacker option plus one declare_attacker option per defender."""
    data = _run_node(
        """
const assert = require("assert");
const attackerDecision = {
  decision_id: "d_att", seat: 0, decision_class: "declare_attacker",
  minimum_selections: 1, maximum_selections: 1,
  legal_options: [
    { option_id: "o_hold", option_type: "hold_attacker", label: "Do not attack with Thopter Token",
      metadata: { name: "Thopter Token", object_id: "tok1", zone: "battlefield" } },
    { option_id: "o_a1", option_type: "declare_attacker", label: "Thopter Token attacks Full Game Seat 2",
      metadata: { name: "Thopter Token", object_id: "tok1", defender_id: "p1", zone: "battlefield" } },
    { option_id: "o_a2", option_type: "declare_attacker", label: "Thopter Token attacks Full Game Seat 3",
      metadata: { name: "Thopter Token", object_id: "tok1", defender_id: "p2", zone: "battlefield" } }
  ],
  pilot_state: { players: [] }
};

// empty confirmation while attacks are offered -> guard
const guard = StudioPreCommitUX.evaluateGuard(attackerDecision, [], {});
assert.ok(guard && guard.kind === "zero_attackers");
assert.ok(guard.message.includes("0 attackers"));
assert.strictEqual(guard.confirmLabel, "Don't attack anyway");

// the explicit "do not attack" option is a labelled choice, never guarded
assert.strictEqual(StudioPreCommitUX.evaluateGuard(attackerDecision, ["o_hold"], {}), null);
// a real attack selection is never guarded
assert.strictEqual(StudioPreCommitUX.evaluateGuard(attackerDecision, ["o_a1"], {}), null);

// only the hold option on offer: an empty confirm is the only path, no friction
const onlyHold = { ...attackerDecision, legal_options: [attackerDecision.legal_options[0]] };
assert.strictEqual(StudioPreCommitUX.evaluateGuard(onlyHold, [], {}), null);

// blockers are not attackers: confirming 0 blockers is routine play, no guard
const blockers = { ...attackerDecision, decision_class: "declare_blocker" };
assert.strictEqual(StudioPreCommitUX.evaluateGuard(blockers, [], {}), null);

assert.strictEqual(StudioPreCommitUX.evaluateGuard(null, [], {}), null);
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_own_creature_damage_guard_and_its_negative_controls() -> None:
    """The guard fires only when every published fact lines up: target decision, exactly one
    selected option, option_id is the target object (board-click contract), the object is a
    creature on the deciding seat's own battlefield, and the named source's public oracle
    text deals damage. Each negative control removes exactly one of these."""
    data = _run_node(
        """
const assert = require("assert");
const facts = {
  "Lightning Bolt": { type_line: "Instant", oracle_text: "Lightning Bolt deals 3 damage to any target." },
  "Giant Growth": { type_line: "Instant", oracle_text: "Target creature gets +3/+3 until end of turn." },
  "Grizzly Bears": { type_line: "Creature — Bear", oracle_text: "" },
  "Hill Giant": { type_line: "Creature — Giant", oracle_text: "" },
  "Forest": { type_line: "Basic Land — Forest", oracle_text: "" }
};
const targetDecision = (overrides = {}) => ({
  decision_id: "d_tgt", seat: 0, decision_class: "target",
  minimum_selections: 1, maximum_selections: 1,
  source_object: { source_name: "Lightning Bolt" },
  legal_options: [
    { option_id: "c1", option_type: "target", label: "Grizzly Bears", metadata: { object_id: "c1", name: "Grizzly Bears" } },
    { option_id: "c2", option_type: "target", label: "Hill Giant", metadata: { object_id: "c2", name: "Hill Giant" } },
    { option_id: "f1", option_type: "target", label: "Forest", metadata: { object_id: "f1", name: "Forest" } }
  ],
  pilot_state: { players: [
    { seat: 0, battlefield: [
      { object_id: "c1", name: "Grizzly Bears", face_down: false },
      { object_id: "f1", name: "Forest", face_down: false },
      { object_id: "c9", name: null, face_down: true }
    ]},
    { seat: 1, battlefield: [ { object_id: "c2", name: "Hill Giant", face_down: false } ] }
  ]},
  ...overrides
});

// the slip itself: bolting your own bear
const guard = StudioPreCommitUX.evaluateGuard(targetDecision(), ["c1"], facts);
assert.ok(guard && guard.kind === "own_creature_damage");
assert.ok(guard.message.includes("Lightning Bolt"));
assert.ok(guard.message.includes("Grizzly Bears"));
assert.ok(guard.message.includes("your own creature"));
assert.strictEqual(guard.confirmLabel, "Choose this target anyway");

// face-down own permanent (published nameless) is guarded too, named honestly
const fd = StudioPreCommitUX.evaluateGuard(
  targetDecision({ legal_options: [ { option_id: "c9", option_type: "target", metadata: { object_id: "c9" } } ] }),
  ["c9"], facts);
assert.ok(fd && fd.kind === "own_creature_damage");
assert.ok(fd.message.includes("your face-down creature"));

// negative controls — one published fact removed each time
assert.strictEqual(StudioPreCommitUX.evaluateGuard(targetDecision(), ["c2"], facts), null); // opponent's creature
assert.strictEqual(StudioPreCommitUX.evaluateGuard(targetDecision(), ["f1"], facts), null); // own land, not a creature
assert.strictEqual(StudioPreCommitUX.evaluateGuard(
  targetDecision({ source_object: { source_name: "Giant Growth" } }), ["c1"], facts), null); // source deals no damage
assert.strictEqual(StudioPreCommitUX.evaluateGuard(
  targetDecision({ source_object: null }), ["c1"], facts), null); // no source published
assert.strictEqual(StudioPreCommitUX.evaluateGuard(targetDecision(), ["c1"], {}), null); // no facts cached
assert.strictEqual(StudioPreCommitUX.evaluateGuard(targetDecision(), [], facts), null); // nothing chosen yet
assert.strictEqual(StudioPreCommitUX.evaluateGuard(targetDecision(), ["c1", "c2"], facts), null); // multi-target: not this shape
assert.strictEqual(StudioPreCommitUX.evaluateGuard(
  targetDecision({ decision_class: "choose_object" }), ["c1"], facts), null); // only target decisions
assert.strictEqual(StudioPreCommitUX.evaluateGuard(
  targetDecision({ legal_options: [ { option_id: "x9", option_type: "target", metadata: { object_id: "c1" } } ] }),
  ["x9"], facts), null); // option_id is not the object: contract broken, fail closed
// the frame-shaped source key ("name" instead of "source_name") resolves as well
const namedGuard = StudioPreCommitUX.evaluateGuard(
  targetDecision({ source_object: { name: "Shock" } }), ["c1"],
  { ...facts, "Shock": { type_line: "Instant", oracle_text: "Shock deals 2 damage to any target." } });
assert.ok(namedGuard && namedGuard.kind === "own_creature_damage");
console.log(JSON.stringify({ ok: true }));
"""
    )
    assert data["ok"] is True


def test_static_wiring_and_authority_boundaries() -> None:
    """partie.html loads the module before partie.js and carries the guard strip; partie.js
    routes Z through the existing native-cancel path and evaluates the guard in the single
    submission funnel; the module itself never sends, fetches or answers anything."""
    html = PARTIE_HTML.read_text(encoding="utf-8")
    assert '<script src="precommit_ux.js"></script>' in html
    assert (
        html.index('<script src="boardclick.js"></script>')
        < html.index('<script src="precommit_ux.js"></script>')
        < html.index('<script src="partie.js"></script>')
    )
    assert 'id="precommit-guard"' in html

    css = PARTIE_CSS.read_text(encoding="utf-8")
    assert ".precommit-guard" in css

    partie = PARTIE_JS.read_text(encoding="utf-8")
    # Z key: cancel check sits inside the z/Z branch and reuses the existing cancel path
    assert "StudioPreCommitUX.cancelOptionId(state.pendingDecision)" in partie
    assert "triggerCancelManaPayment()" in partie
    # guard: evaluated in submitHumanChoice, armed state kept on the page state
    assert "StudioPreCommitUX.evaluateGuard(state.pendingDecision" in partie
    assert "precommitArm" in partie
    assert "renderPrecommitGuard" in partie
    # machine-driven fast-forward sends are exempt from arming
    assert "opts.autoPassReason" in partie

    module = PRECOMMIT_JS.read_text(encoding="utf-8")
    assert "cancel_mana_payment" in module
    # the module is a pure projection: it never talks to the server or submits an answer
    for forbidden in ("fetch(", "api(", "submitHumanChoice", "XMLHttpRequest"):
        assert forbidden not in module, forbidden

    # the arm state machine and the signature are pure logic in the module (review fix:
    # the wiring was previously only statically asserted); partie.js only calls them,
    # and the signature binds the payload's ordering, not just its selection
    assert "createArmMachine" in module
    assert "signatureFor" in module
    assert "payload.ordering" in module
    assert "StudioPreCommitUX.signatureFor(state.pendingDecision" in partie
    assert "precommitArmMachine" in partie
    assert "clearPrecommitArm" in partie
    assert "function precommitSignature" not in partie


# ---- the arm state machine: behavioural tests (pure module + real partie.js wiring) ------


def _run_node_completed(script: str) -> subprocess.CompletedProcess[str]:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    return subprocess.run([node, "-e", script], check=False, capture_output=True, text=True)


_MACHINE_SCRIPT = r"""
const assert = require("assert");
const UX = StudioPreCommitUX;
assert.strictEqual(typeof UX.createArmMachine, "function");
assert.strictEqual(typeof UX.signatureFor, "function");

// the signature: the selection is a set, the ordering is a sequence, decision + kind bind
const pending = { decision_id: "d1" };
const sig = (payload, kind) => UX.signatureFor(pending, payload, kind || "zero_attackers");
assert.strictEqual(
  sig({ selected_option_ids: ["b", "a"], ordering: [] }),
  sig({ selected_option_ids: ["a", "b"], ordering: [] }));
assert.notStrictEqual(
  sig({ selected_option_ids: [], ordering: ["a", "b"] }),
  sig({ selected_option_ids: [], ordering: ["b", "a"] }));
assert.notStrictEqual(
  sig({ selected_option_ids: [], ordering: [] }, "zero_attackers"),
  sig({ selected_option_ids: [], ordering: [] }, "own_creature_damage"));
assert.notStrictEqual(
  UX.signatureFor({ decision_id: "d2" }, { selected_option_ids: [], ordering: [] }, "zero_attackers"),
  sig({ selected_option_ids: [], ordering: [] }));
assert.strictEqual(typeof sig({}), "string"); // missing arrays are tolerated

// the transitions: arm parks, confirm on the identical attempt sends and consumes,
// anything else re-arms; clear drops the arm without sending
const m = UX.createArmMachine();
assert.strictEqual(m.current(), null);
assert.strictEqual(m.confirmSend("s1"), "rearm"); // nothing armed yet
m.arm("s1", { kind: "zero_attackers", payload: { decision_id: "d1" } });
assert.strictEqual(m.current().signature, "s1");
assert.strictEqual(m.current().kind, "zero_attackers");
assert.strictEqual(m.confirmSend("s2"), "rearm"); // a different answer never confirms
assert.strictEqual(m.current().signature, "s1"); // and leaves the arm untouched
assert.strictEqual(m.confirmSend("s1"), "send"); // the identical second attempt sends
assert.strictEqual(m.current(), null); // and consumes the arm (review mutation B2)
assert.strictEqual(m.confirmSend("s1"), "rearm"); // a third attempt arms again, never replays
m.arm("s1", { kind: "zero_attackers" });
m.arm("s2", { kind: "own_creature_damage" }); // re-arming replaces the parked answer
assert.strictEqual(m.current().signature, "s2");
m.clear();
assert.strictEqual(m.current(), null);
assert.strictEqual(m.confirmSend("s2"), "rearm");
console.log(JSON.stringify({ ok: true }));
"""


def test_arm_machine_transitions_and_signature() -> None:
    """The press-again state machine as pure logic: signature composition (selection as a
    set, ordering as a sequence) and the arm/confirm/clear transitions, including that a
    confirmation consumes the arm — the property review mutation B2 removes."""
    module = PRECOMMIT_JS.read_text(encoding="utf-8")
    proc = _run_node_completed("\n".join([module, _MACHINE_SCRIPT]))
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1])["ok"] is True


_WIRING_HARNESS = r"""
const fs = require("fs");
const assert = require("assert");
const SRC = fs.readFileSync(__PARTIE_PATH__, "utf8");
const grab = (name) => {
  const start = SRC.indexOf("function " + name + "(");
  if (start < 0) throw new Error("missing " + name);
  let depth = 0, i = SRC.indexOf("{", start);
  for (; i < SRC.length; i += 1) { if (SRC[i] === "{") depth += 1; else if (SRC[i] === "}" && --depth === 0) break; }
  const head = SRC.lastIndexOf("async ", start) === start - 6 ? "async " : "";
  return head + SRC.slice(start, i + 1);
};
const NAMES = ["precommitArmMachine", "clearPrecommitArm", "renderPrecommitGuard",
  "submitHumanChoice", "toggleOption", "adoptPendingDecision", "offeredOption",
  "renderHumanDecision"];
const attackerDecision = () => ({
  decision_id: "d_att", seat: 0, decision_class: "declare_attacker",
  minimum_selections: 1, maximum_selections: 1,
  legal_options: [
    { option_id: "o_hold", option_type: "hold_attacker", label: "Do not attack with Thopter Token",
      metadata: { name: "Thopter Token", object_id: "tok1", zone: "battlefield" } },
    { option_id: "o_a1", option_type: "declare_attacker", label: "Thopter Token attacks Full Game Seat 2",
      metadata: { name: "Thopter Token", object_id: "tok1", defender_id: "p1", zone: "battlefield" } }
  ],
  pilot_state: { players: [] }
});
function makePage(pending) {
  const calls = { sent: [], toasts: [] };
  const control = { throwOnSend: false };
  const box = { hidden: true, textContent: "", nodes: [],
    append(...nodes) { this.nodes = nodes; } };
  const panel = { hidden: true, textContent: "", dataset: {} };
  const state = {
    gameId: "g", frames: [{}, {}], index: 1,
    pendingDecision: pending, pendingDecisionId: pending.decision_id,
    selectedOptions: [], orderList: [], submitting: false, facts: {},
    humanSeats: [0], ff: { on: false }, precommitArm: null, precommitMachine: null,
    poll: 0, followGen: 0, interactive: true, running: true,
    canConcede: false, conceding: false, click: { decisionId: pending.decision_id },
    clickActive: false, hoveredTarget: null, targetModeDismissedId: null,
    targetPointer: null, autoPayPlan: null, stagedHand: null,
    keepStageOnCancel: false, lastOwnPriority: null, ownCombat: {}
  };
  const $ = (id) => (id === "precommit-guard" ? box : id === "human-decision" ? panel : null);
  const h = (tag, attrs, ...children) => ({ tag, attrs: attrs || {}, children });
  const StudioPlayP1a = {
    submitAnswer: async (deps, body) => {
      if (control.throwOnSend) { const e = new Error("stale"); e.status = 422; throw e; }
      calls.sent.push(JSON.parse(JSON.stringify(body)));
      deps.keepReply({ state: null });
    }
  };
  const body = NAMES.map(grab).join("\n");
  const make = new Function("state", "$", "h", "toast", "render", "closeBoardMenu",
    "renderSpectatorStatus", "isHumanSpectator", "renderPassElement", "renderBoardBar",
    "maybeAutoPassHuman", "announceDecision", "StudioBoardClick", "StudioPlayP1a", "api",
    "ffStatus", "abortHeldRequest", "loadMore", "go", "endFastForward", "follow",
    "appendAutoPassLog",
    body + "; return {" + NAMES.join(",") + "};");
  const fns = make(state, $, h,
    (text) => calls.toasts.push(String(text)), () => {}, () => {},
    () => {}, () => false, () => {}, () => {}, () => true, () => {},
    { build: () => ({ decisionId: pending.decision_id }) },
    StudioPlayP1a, async () => ({}), () => {}, () => {}, async () => {},
    () => {}, () => {}, () => {}, () => {});
  return { state, calls, fns, box, panel, control };
}

(async () => {
  const pending = attackerDecision();
  const page = makePage(pending);
  const { state, calls, fns, box } = page;
  const payload = { decision_id: "d_att", selected_option_ids: [], ordering: [] };
  const machine = () => state.precommitMachine && state.precommitMachine.current();
  const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

  // S1: the first send of a guarded shape arms and sends nothing; the strip shows
  await fns.submitHumanChoice({ ...payload });
  assert.strictEqual(calls.sent.length, 0);
  assert.ok(state.precommitArm && state.precommitArm.kind === "zero_attackers");
  assert.ok(machine() && machine().signature === state.precommitArm.signature);
  assert.strictEqual(box.hidden, false);

  // S2: the identical second send confirms and goes through word-for-word
  await fns.submitHumanChoice({ ...payload });
  assert.strictEqual(calls.sent.length, 1);
  assert.deepStrictEqual(calls.sent[0], { ...payload, start: 2 });
  assert.strictEqual(state.precommitArm, null);
  assert.strictEqual(machine(), null);
  assert.strictEqual(box.hidden, true);

  // S3: a third identical send re-arms — the confirmation cannot be replayed
  await fns.submitHumanChoice({ ...payload });
  assert.strictEqual(calls.sent.length, 1);
  assert.ok(state.precommitArm);

  // S4 (review mutation B1): changing the selection disarms; the parked answer no
  // longer confirms — the next identical attempt re-arms instead of sending
  fns.toggleOption("o_a1");
  assert.strictEqual(state.precommitArm, null);
  assert.strictEqual(machine(), null);
  await fns.submitHumanChoice({ ...payload });
  assert.strictEqual(calls.sent.length, 1);
  assert.ok(state.precommitArm);

  // S5: a new decision taken over from the poll disarms
  fns.adoptPendingDecision({ ...attackerDecision(), decision_id: "d_att2" });
  assert.strictEqual(state.precommitArm, null);
  assert.strictEqual(machine(), null);
  fns.adoptPendingDecision(attackerDecision());

  // S6: the same selection in a different ordering is a different answer: it re-arms
  // under the new signature, and only its own repetition confirms (review P3)
  await fns.submitHumanChoice({ ...payload });
  assert.ok(state.precommitArm);
  const reordered = { ...payload, ordering: ["o_a1"] };
  await fns.submitHumanChoice({ ...reordered });
  assert.strictEqual(calls.sent.length, 1);
  assert.ok(state.precommitArm && state.precommitArm.payload.ordering.length === 1);
  await fns.submitHumanChoice({ ...reordered });
  assert.strictEqual(calls.sent.length, 2);
  assert.deepStrictEqual(calls.sent[1], { ...reordered, start: 2 });

  // S7: an unguarded send still clears a standing arm when it resolves
  await fns.submitHumanChoice({ ...payload });
  assert.ok(state.precommitArm);
  await fns.submitHumanChoice({ decision_id: "d_att", selected_option_ids: ["o_a1"], ordering: [] });
  assert.strictEqual(calls.sent.length, 3);
  assert.strictEqual(state.precommitArm, null);
  assert.strictEqual(machine(), null);

  // S8: a refused send clears the arm — for an unguarded answer and for a confirmed one
  await fns.submitHumanChoice({ ...payload });
  assert.ok(state.precommitArm);
  page.control.throwOnSend = true;
  await fns.submitHumanChoice({ decision_id: "d_att", selected_option_ids: ["o_a1"], ordering: [] });
  assert.strictEqual(calls.sent.length, 3);
  assert.strictEqual(state.precommitArm, null);
  assert.strictEqual(machine(), null);
  await fns.submitHumanChoice({ ...payload });
  assert.ok(state.precommitArm);
  await fns.submitHumanChoice({ ...payload }); // confirm -> send -> refused
  assert.strictEqual(state.precommitArm, null);
  assert.strictEqual(machine(), null);
  page.control.throwOnSend = false;

  // S9: machine-driven sends (the fast-forward auto-pass) never arm
  await fns.submitHumanChoice({ ...payload }, { autoPassReason: "ff" });
  assert.strictEqual(calls.sent.length, 4);
  assert.strictEqual(state.precommitArm, null);

  // S10: the strip's own confirm button re-sends the parked payload word-for-word
  await fns.submitHumanChoice({ ...payload });
  assert.ok(state.precommitArm);
  assert.strictEqual(box.hidden, false);
  const confirmButton = box.nodes[1];
  assert.ok(confirmButton && typeof confirmButton.attrs.onclick === "function");
  confirmButton.attrs.onclick();
  await flush();
  assert.strictEqual(calls.sent.length, 5);
  assert.deepStrictEqual(calls.sent[4], { ...payload, start: 2 });
  assert.strictEqual(state.precommitArm, null);

  // S11: the render adopting a new decision disarms too (the second door beside
  // adoptPendingDecision; this branch previously left the arm standing)
  await fns.submitHumanChoice({ ...payload });
  assert.ok(state.precommitArm);
  state.pendingDecision = { ...attackerDecision(), decision_id: "d_att3" };
  fns.renderHumanDecision();
  assert.strictEqual(state.pendingDecisionId, "d_att3");
  assert.strictEqual(state.precommitArm, null);
  assert.strictEqual(machine(), null);

  console.log(JSON.stringify({ ok: true, sent: calls.sent.length }));
})().catch((error) => { console.error(error); process.exit(1); });
"""


def _wiring_script(module_src: str, partie_path: Path) -> str:
    harness = _WIRING_HARNESS.replace("__PARTIE_PATH__", json.dumps(partie_path.as_posix()))
    return "\n".join([module_src, harness])


def test_arm_machine_wiring_in_partie_js() -> None:
    """The real partie.js wiring over the real machine: arm → confirm → send with the
    identical payload, disarm on selection change / decision takeover / render adoption,
    clear on success and on refusal, ordering as part of the signature, auto-pass never
    arming, and the guard strip's own button as a confirmation path."""
    module = PRECOMMIT_JS.read_text(encoding="utf-8")
    proc = _run_node_completed(_wiring_script(module, PARTIE_JS))
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout.strip().splitlines()[-1])["ok"] is True


def test_review_mutation_b1_toggle_without_disarm_is_caught(tmp_path: Path) -> None:
    """Review mutation B1: remove the disarm from toggleOption in a copy of partie.js —
    the wiring suite must turn red (the parked answer would confirm after the selection
    changed underneath it)."""
    partie = PARTIE_JS.read_text(encoding="utf-8")
    needle = (
        "  // a changed selection disarms a pending misclick guard\n"
        '  if (typeof clearPrecommitArm === "function") clearPrecommitArm();'
        " else state.precommitArm = null;\n"
    )
    assert needle in partie
    mutated = partie.replace(
        needle, "  // a changed selection disarms a pending misclick guard\n", 1
    )
    target = tmp_path / "partie.js"
    target.write_text(mutated, encoding="utf-8")
    module = PRECOMMIT_JS.read_text(encoding="utf-8")
    proc = _run_node_completed(_wiring_script(module, target))
    assert proc.returncode != 0, "mutation B1 survived the wiring suite"


def test_review_mutation_b2_confirm_without_consume_is_caught() -> None:
    """Review mutation B2, at the machine: confirm() reports "send" but keeps the arm —
    the machine suite must turn red (the arm would survive its own confirmation)."""
    module = PRECOMMIT_JS.read_text(encoding="utf-8")
    needle = '        if (arm && arm.signature === signature) {\n          arm = null;\n          return "send";\n        }'
    assert needle in module
    mutated = module.replace(
        needle,
        '        if (arm && arm.signature === signature) {\n          return "send";\n        }',
        1,
    )
    proc = _run_node_completed("\n".join([mutated, _MACHINE_SCRIPT]))
    assert proc.returncode != 0, "mutation B2 (no consume) survived the machine suite"


def test_review_mutation_b2_confirm_never_matches_is_caught(tmp_path: Path) -> None:
    """Review mutation B2, at the wiring: confirm() never matches the armed signature —
    every attempt re-arms and the answer can never be sent (the soft-lock the review
    described); the wiring suite must turn red."""
    module = PRECOMMIT_JS.read_text(encoding="utf-8")
    needle = "if (arm && arm.signature === signature) {"
    assert needle in module
    mutated = module.replace(needle, "if (arm && arm.signature !== signature) {", 1)
    proc = _run_node_completed(_wiring_script(mutated, PARTIE_JS))
    assert proc.returncode != 0, "mutation B2 (never confirms) survived the wiring suite"
