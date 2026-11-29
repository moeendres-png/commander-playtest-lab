"""Tests for #1938 (MP-13): the Forge badge grammar for groups of identical permanents.

Tile click = one copy, badge click = all copies, right-click = an exact number K, and a
temporary fan of single copies at multi-target / distribution prompts. The pure layer
(badge_ux.js) only ever maps gestures onto object ids and option ids the engine published for
the pending decision; the attack plan (attack with exactly K copies) sends only the option the
current decision offers for the creature the engine asks about and ends fail-closed otherwise.

Membership (the member ids of a group) arrives with the aggregation package #1935: on a build
without it, grouped() entries carry no objectIds and the grammar honestly degrades — the tile
click still addresses the first offered copy, but all / exact K / fan / plan stay off rather
than guessing ids. These tests pin both shapes.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"
PARTIE_JS = STATIC / "partie.js"
BADGE_UX_JS = STATIC / "badge_ux.js"
BOARDCLICK_JS = STATIC / "boardclick.js"
PARTIE_HTML = STATIC / "partie.html"
PARTIE_CSS = STATIC / "partie.css"


def _slice(src: str, start_marker: str, end_marker: str) -> str:
    start = src.index(start_marker)
    end = src.index(end_marker, start)
    return src[start:end]


def _run_node(script: str) -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node binary unavailable")
    proc = subprocess.run(
        [node, "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1])


def _pure_harness(extra: str) -> dict:
    badge = BADGE_UX_JS.read_text(encoding="utf-8")
    boardclick = BOARDCLICK_JS.read_text(encoding="utf-8")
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
    return _run_node(script)


def test_attack_plan_acceptance_12_of_30_tokens() -> None:
    out = _pure_harness(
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


def test_distribution_fan_and_selection_grammar() -> None:
    out = _pure_harness(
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
        "primaryId": "b1",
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


def test_degradation_without_full_membership() -> None:
    out = _pure_harness(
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


def test_primary_id_asked_precedence_pure_layer() -> None:
    # The precedence rule itself, pinned on the pure layer with a hand-built model in which
    # TWO copies are offered at once. The end-to-end tests cannot reach this branch: in a real
    # attacker/blocker decision the click model carries only the asked copy, so "the asked
    # copy wins" there degenerates to "the only offered copy". Here both copies carry an
    # entry, so removing the precedence line in primaryId must turn this test red.
    badge = BADGE_UX_JS.read_text(encoding="utf-8")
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
    out = _run_node(script)
    # the asked copy wins over member order, in both directions
    assert out["askedSecond"] == "t2"
    assert out["askedFirst"] == "t1"
    # without an asked copy the first offered copy is addressed
    assert out["noAsked"] == "t1"
    # an asked id outside the group, or one the decision does not offer, never wins
    assert out["askedOutside"] == "t1"
    assert out["askedNotOffered"] == "t1"
    # nothing offered: no primary copy, never a guessed id
    assert out["noneOffered"] is None
    # the group view carries the same precedence
    assert out["viewAsked"] == "t2"


def test_count_choices_respect_the_selection_limit() -> None:
    # The right-click menu must not offer counts the decision's selection limit forbids
    # (display = execution): a staged choice with maximum_selections 1 offers only K = 1,
    # even though five copies are on offer and the minimum is 0.
    out = _pure_harness(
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
const choicesFor = (maxSel) => StudioBadgeUX.countChoices(
  five, StudioBoardClick.build(choosePending(0, maxSel, fiveIds)), [], maxSel);
console.log(JSON.stringify({
  capOne: choicesFor(1), capThree: choicesFor(3), capNine: choicesFor(9), capZero: choicesFor(0),
}));
"""
    )

    assert out["capOne"] == {"kind": "select", "counts": [1], "offeredCount": 5}
    assert out["capThree"] == {"kind": "select", "counts": [1, 2, 3], "offeredCount": 5}
    # a limit above the copies on offer changes nothing, and neither does no published
    # limit (maximum_selections 0): every offered count is on the menu
    assert out["capNine"] == {"kind": "select", "counts": [1, 2, 3, 4, 5], "offeredCount": 5}
    assert out["capZero"] == {"kind": "select", "counts": [1, 2, 3, 4, 5], "offeredCount": 5}


def test_grouped_keeps_offered_twins_in_the_group() -> None:
    js = PARTIE_JS.read_text(encoding="utf-8")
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
    out = _run_node(script)
    assert out["withClick"] == [12]
    assert out["plain"] == [12]
    assert out["withPreview"] == [1, 11]


_DOM_STUB = """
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
    fire(type) {
      for (const fn of this._listeners[type] || []) {
        fn({ target: this, currentTarget: this, preventDefault() {}, stopPropagation() {} });
      }
    },
  };
  return el;
}
const document = {
  createElement: (tag) => makeEl(tag),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
};
"""


def _card_tile_harness(extra: str) -> dict:
    js = PARTIE_JS.read_text(encoding="utf-8")
    badge = BADGE_UX_JS.read_text(encoding="utf-8")
    boardclick = BOARDCLICK_JS.read_text(encoding="utf-8")
    h_src = _slice(js, "function h(tag, props, ...children) {", "async function api(")
    helpers = _slice(js, "const SELECTING_KINDS", "function focusClickKey")
    staged_src = _slice(js, "function isStagedManaSource(objectId) {", "function cardTile(")
    tile_src = _slice(js, "function cardTile(name, options = {}) {", "function grouped(cards) {")
    script = f"""
{_DOM_STUB}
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
function hover() {{}}
function bindCardZoom() {{}}
function cardFace(name) {{ return h("div", {{ class: "nocard" }}, name); }}
{tile_src}
{extra}
"""
    return _run_node(script)


def test_card_tile_member_ids_projection_and_group_clicks() -> None:
    out = _card_tile_harness(
        """
// Staged choice over two identical Bears (distribution target step).
const pending = {
  decision_id: "c1", decision_class: "choose_object", seat: 0, actor_id: "p0",
  minimum_selections: 2, maximum_selections: 2, context: {},
  legal_options: ["b1", "b2"].map((id) => ({
    option_id: id, option_type: "choose_object", label: `Choose ${id}`, metadata: { object_id: id },
  })),
  pilot_state: { players: [{ seat: 0, battlefield: [
    { object_id: "b1", name: "Bear" }, { object_id: "b2", name: "Bear" },
  ], hand: [], command: [], graveyard: [], exile: [] }], stack: [] },
};
state.pendingDecision = pending;
state.click = StudioBoardClick.build(pending);
const group = { name: "Bear", count: 2, firstId: "b1", memberIds: ["b1", "b2"] };
const tile = cardTile("Bear", { count: 2, memberIds: ["b1", "b2"], group });
const badge = tile.children.find((c) => (c.className || "").includes("badge-all"));
const tileDataIds = tile.getAttribute("data-member-ids");
const badgeClass = badge ? badge.className : null;
tile.fire("click");
const afterTileClick = boardClickCalls.map((c) => c.id);
if (badge) badge.fire("click");
const gestures = gestureCalls.map((g) => `${g.kind}:${g.action || ""}`);

// Lossy projection, pinned: a member slot without a published id is dropped from the
// attribute, never invented — and without full membership the badge stays a plain count.
const holey = cardTile("Bear", { count: 2, memberIds: ["b1", null],
  group: { name: "Bear", count: 2, firstId: "b1", memberIds: ["b1", null] } });
const holeyBadge = holey.children.find((c) => (c.className || "").includes("badge"));
const holeyDataIds = holey.getAttribute("data-member-ids");
const holeyBadgeAll = holeyBadge ? holeyBadge.className.includes("badge-all") : null;

// Without membership (the pre-#1935 shape) there is no data attribute at all.
const bare = cardTile("Bear", { count: 2, memberIds: null,
  group: { name: "Bear", count: 2, firstId: "b1", memberIds: null } });
const bareDataIds = bare.getAttribute("data-member-ids");

console.log(JSON.stringify({
  tileTag: tile.tagName, tileDataIds, badgeClass, afterTileClick, gestures,
  holeyDataIds, holeyBadgeAll, bareDataIds,
}));
"""
    )

    assert out["tileTag"] == "BUTTON"
    assert out["tileDataIds"] == "b1,b2"
    assert out["badgeClass"] is not None and "badge-all" in out["badgeClass"]
    # the tile click addresses the first offered copy through the existing click layer
    assert out["afterTileClick"] == ["b1"]
    assert out["gestures"] == ["badge:all"]

    assert out["holeyDataIds"] == "b1"
    assert out["holeyBadgeAll"] is False
    assert out["bareDataIds"] is None


def test_card_tile_asked_copy_wins_the_tile_click() -> None:
    out = _card_tile_harness(
        """
// Attacker question about the second of three tokens: the tile click must address the asked
// copy (t2), and the badge offers the exact-K attack flow. (The click model carries only
// t2 here; the precedence with two offered copies is pinned on the pure layer in
// test_primary_id_asked_precedence_pure_layer.)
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
console.log(JSON.stringify({
  clicks,
  badgeAction: gestureCalls.map((g) => g.action),
  aria: tile.getAttribute("aria-label"),
}));
"""
    )

    assert out["clicks"] == ["t2"]
    assert out["badgeAction"] == ["choose"]
    assert "group of 3 copies" in out["aria"]


def test_wiring_static_guards() -> None:
    js = PARTIE_JS.read_text(encoding="utf-8")
    html = PARTIE_HTML.read_text(encoding="utf-8")
    css = PARTIE_CSS.read_text(encoding="utf-8")
    badge = BADGE_UX_JS.read_text(encoding="utf-8")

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

    grouped_src = _slice(js, "function grouped(cards) {", "function permanentTile(")
    assert "state.click.objects" not in grouped_src  # the click split is superseded by the grammar
    assert "previewOwn" in grouped_src  # the combat-preview split stays

    assert ".badge.count.badge-all" in css
    assert ".fan-cluster" in css
    assert ".attack-plan-pill" in css

    # the human-seat guard of #1169 forbids the substring anywhere in partie.js; keep it that way
    assert "undo" not in js.lower()
