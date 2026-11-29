"""Tests for #1935 (MP-05 partial form): exact-state aggregation of identical permanents.

The grouping key in partie.js covers exactly the per-copy state the bridge publishes in the
frame (#1933 audit Q6): name, tapped, power, toughness, damage, counters and face-down.
Fields the bridge does not publish (summoning sickness, attachments, owner, phased-out,
combat group) cannot split a group — the full 12-field key of the issue needs a bridge
extension, and these tests pin that limitation instead of papering over it. Each group also
carries its member object ids (objectIds), the membership interface #1938 builds on.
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


def _harness(extra: str) -> dict:
    js = PARTIE_JS.read_text(encoding="utf-8")
    badge = BADGE_UX_JS.read_text(encoding="utf-8")
    helpers = _slice(js, "function isLand(name)", "function isCreature(name")
    grouped_src = _slice(js, "function grouped(cards) {", "function permanentTile(")
    tile_src = _slice(js, "function permanentTile(", "// ---- table")
    frame_src = _slice(js, "function pilotStateToFrame(pending) {", "// opts.autoPassReason")
    script = f"""
let state = {{ frames: [], clickActive: false, click: {{ objects: {{}} }}, combatPreview: null, facts: {{}} }};
{helpers}
{grouped_src}
const commanderRows = () => null;
function isCreature(name, card) {{ return Boolean(card && (card.power || card.toughness)); }}
const captured = [];
function cardTile(name, options) {{ captured.push({{ name, options }}); return options; }}
{tile_src}
{frame_src}
{badge}
{extra}
"""
    return _run_node(script)


def test_grouped_partial_key_and_membership() -> None:
    out = _harness(
        """
const mk = (id, over = {}) => Object.assign(
  { object_id: id, name: "Soldier", tapped: false, power: 1, toughness: 1, damage: 0 }, over);

// Acceptance shape of the issue, on the frame-covered partial key: 30 identical 1/1 tokens
// in 3 states collapse to exactly x12 / x10 / x8 (3 tiles instead of 30).
const batch = [
  ...Array.from({ length: 12 }, (_, i) => mk(`t${i + 1}`)),
  ...Array.from({ length: 10 }, (_, i) => mk(`t${i + 13}`, { tapped: true })),
  ...Array.from({ length: 8 }, (_, i) => mk(`t${i + 23}`, { damage: 1 })),
];
const acc = grouped(batch);
const accCounts = acc.map((g) => g.count);
const accTotal = acc.reduce((sum, g) => sum + g.count, 0);
const accIdsOk = acc.every((g) => g.objectIds.length === g.count);
const accUnion = acc.flatMap((g) => g.objectIds).sort();
const accExpected = batch.map((c) => c.object_id).sort();

// Face-down is part of the key: a face-up and a face-down copy of the same name split,
// two face-down 2/2 morphs (frame name "(verdeckt)") share one tile.
const fd = grouped([
  mk("b1", { name: "Grizzly Bears", power: 2, toughness: 2 }),
  mk("b2", { name: "Grizzly Bears", power: 2, toughness: 2, face_down: true }),
  mk("m1", { name: "(verdeckt)", power: 2, toughness: 2, face_down: true }),
  mk("m2", { name: "(verdeckt)", power: 2, toughness: 2, face_down: true }),
  mk("m3", { name: "(verdeckt)", power: 2, toughness: 2, face_down: true, damage: 1 }),
]);

// Counters split groups; the same counter content in a different literal order does not.
const ct = grouped([
  mk("c1", { counters: { "+1/+1": 1, charge: 2 } }),
  mk("c2", { counters: { charge: 2, "+1/+1": 1 } }),
  mk("c3", { counters: { "+1/+1": 2 } }),
  mk("c4", {}),
]);

// A copy the current decision points at stays in its group (#1938, MP-13 — re-hosted
// from the #1935 own-split assertions when the serial merge #1935 -> #1938 replaced the
// split): the twelve identical copies stay one group of 12 even while t5 is the asked
// copy, and the badge grammar addresses t5 as the copy a tile click means
// (StudioBadgeUX.primaryId: the asked copy wins over member order).
state.clickActive = true;
state.click = { objects: { t5: {} } };
const own = grouped(batch.slice(0, 12));
state.clickActive = false;
state.click = { objects: {} };
const ownSizes = own.map((g) => g.count).sort((a, b) => a - b);
const ownGroup = own[0];
const ownDescriptor = ownGroup
  ? { name: ownGroup.card.name, count: ownGroup.count, firstId: ownGroup.card.object_id || null, memberIds: ownGroup.objectIds }
  : null;
const ownModel = ownGroup
  ? { objects: Object.fromEntries(ownGroup.objectIds.map((id) => [id, { optionIds: [] }])), asked: "t5" }
  : null;
const ownAddressedId = ownDescriptor ? StudioBadgeUX.primaryId(ownDescriptor, ownModel) : null;

// Honest gaps: fields the bridge does not publish cannot split a group, group entries
// expose exactly {card, count, objectIds}, and id-less copies (replay frames) record null.
const gaps = grouped([
  mk("g1", { summoning_sickness: true }),
  mk("g2", { summoning_sickness: false }),
  { name: "Goblin", tapped: false, power: 1, toughness: 1, damage: 0 },
  { name: "Goblin", tapped: false, power: 1, toughness: 1, damage: 0 },
]);

console.log(JSON.stringify({
  accCounts, accTotal, accIdsOk, accUnion, accExpected,
  fdCounts: fd.map((g) => [g.card.name, g.card.face_down === true, g.count]),
  ctCounts: ct.map((g) => g.count),
  ownSizes, ownAddressedId,
  gapCounts: gaps.map((g) => g.count),
  gapKeys: Object.keys(gaps[0]).sort(),
  gapIds: gaps.map((g) => g.objectIds),
}));
"""
    )

    assert out["accCounts"] == [12, 10, 8]
    assert out["accTotal"] == 30
    assert out["accIdsOk"] is True
    assert out["accUnion"] == out["accExpected"]

    fd = {}
    for name, down, count in out["fdCounts"]:
        fd.setdefault((name, down), []).append(count)
    assert fd[("Grizzly Bears", False)] == [1]
    assert fd[("Grizzly Bears", True)] == [1]
    assert sorted(fd[("(verdeckt)", True)]) == [1, 2]  # the damaged morph splits off as well
    assert len(out["fdCounts"]) == 4

    assert sorted(out["ctCounts"]) == [1, 1, 2]

    assert out["ownSizes"] == [12]
    assert out["ownAddressedId"] == "t5"

    assert out["gapCounts"] == [2, 2]
    assert out["gapKeys"] == ["card", "count", "objectIds"]
    assert out["gapIds"][0] == ["g1", "g2"]
    assert out["gapIds"][1] == [None, None]


def test_pilot_state_frame_carries_face_down_into_grouping() -> None:
    out = _harness(
        """
const pending = {
  seat: 0,
  decision_class: "priority",
  prompt: "",
  legal_options: [],
  pilot_state: {
    turn_number: 3,
    phase: "precombat_main",
    step: "begin",
    active_player_id: "p0",
    players: [{
      seat: 0, player_id: "p0", life: 40, poison_counters: 0, hand_count: 7, library_count: 80,
      has_lost: false, has_won: false,
      battlefield: [
        { object_id: "fd1", name: "Morph Creature", face_down: true, tapped: false, power: 2, toughness: 2, damage: 0, counters: [] },
        { object_id: "fd2", name: "Other Morph", face_down: true, tapped: false, power: 2, toughness: 2, damage: 0, counters: [] },
        { object_id: "sol", name: "Sol Ring", face_down: false, tapped: true, power: 0, toughness: 0, damage: 0, counters: [{ type: "charge", count: 2 }] },
      ],
      graveyard: [], command: [], exile: [],
    }],
    stack: [],
  },
};
const frame = pilotStateToFrame(pending);
const rows = frame.players[0].battlefield;
const groups = grouped(rows);
console.log(JSON.stringify({
  rowFaceDown: rows.map((r) => r.face_down),
  rowNames: rows.map((r) => r.name),
  solCounters: rows[2].counters,
  groupShape: groups.map((g) => ({ name: g.card.name, count: g.count, objectIds: g.objectIds })),
}));
"""
    )

    assert out["rowFaceDown"] == [True, True, False]
    assert out["rowNames"] == ["(verdeckt)", "(verdeckt)", "Sol Ring"]
    assert out["solCounters"] == {"charge": 2}
    shape = {(g["name"], g["count"]): g["objectIds"] for g in out["groupShape"]}
    assert shape[("(verdeckt)", 2)] == ["fd1", "fd2"]
    assert shape[("Sol Ring", 1)] == ["sol"]


def test_permanent_tile_receives_membership_and_state_badges() -> None:
    out = _harness(
        """
const ids = Array.from({ length: 12 }, (_, i) => `t${i + 1}`);
const groupOpts = permanentTile(
  { card: { object_id: "t1", name: "Soldier", tapped: false, power: 1, toughness: 1, damage: 0 }, count: 12, objectIds: ids },
  null
);
const singleOpts = permanentTile(
  { card: { object_id: "x1", name: "Bear", tapped: false, power: 2, toughness: 2, damage: 1, counters: { "+1/+1": 2 } }, count: 1, objectIds: ["x1"] },
  null
);
const fdOpts = permanentTile(
  { card: { object_id: "m1", name: "(verdeckt)", face_down: true, tapped: false, power: 2, toughness: 2, damage: 0 }, count: 2, objectIds: ["m1", "m2"] },
  null
);
console.log(JSON.stringify({
  group: { count: groupOpts.count, objectId: groupOpts.objectId, memberIds: groupOpts.memberIds },
  single: { pt: singleOpts.pt, counters: singleOpts.counters, objectId: singleOpts.objectId, memberIds: singleOpts.memberIds },
  fdName: captured[2].name,
  fdMemberIds: fdOpts.memberIds,
}));
"""
    )

    assert out["group"] == {
        "count": 12,
        "objectId": None,
        "memberIds": [f"t{i + 1}" for i in range(12)],
    }
    assert out["single"]["pt"] == "2/2 \u22121"  # the pt badge uses U+2212 as its damage separator
    assert out["single"]["counters"] == "2 +1/+1"
    assert out["single"]["objectId"] == "x1"
    assert out["single"]["memberIds"] is None
    assert out["fdName"] == "(verdeckt)"
    assert out["fdMemberIds"] == ["m1", "m2"]


def test_land_creature_promotion_helpers() -> None:
    out = _harness(
        """
state.facts = {
  "Dryad Arbor": { type_line: "Land Creature — Forest Dryad" },
  "Forest": { type_line: "Basic Land — Forest" },
  "Creeping Tar Pit": { type_line: "Land" },
  "Soldier": { type_line: "Token Creature — Soldier" },
  "Wurmcoil Engine": { type_line: "Artifact Creature — Phyrexian Wurm" },
};
// the same two predicates seatPanel splits the battlefield rows with
const split = (names) => ({
  lands: names.filter((n) => isLand(n) && !isLandCreature(n)),
  others: names.filter((n) => !isLand(n) || isLandCreature(n)),
});
const rows = split(["Dryad Arbor", "Forest", "Creeping Tar Pit", "Soldier", "Wurmcoil Engine", "Unknown Card"]);
console.log(JSON.stringify({
  arbor: [isLand("Dryad Arbor"), isLandCreature("Dryad Arbor")],
  tarPit: [isLand("Creeping Tar Pit"), isLandCreature("Creeping Tar Pit")],
  unknown: [isLand("Unknown Card"), isLandCreature("Unknown Card")],
  rows,
}));
"""
    )

    assert out["arbor"] == [True, True]
    assert out["tarPit"] == [
        True,
        False,
    ]  # printed "Land" only: stays a land (no live types in the frame)
    assert out["unknown"] == [False, False]
    assert out["rows"]["lands"] == ["Forest", "Creeping Tar Pit"]
    assert out["rows"]["others"] == ["Dryad Arbor", "Soldier", "Wurmcoil Engine", "Unknown Card"]


def test_wiring_static_guards() -> None:
    js = PARTIE_JS.read_text(encoding="utf-8")

    grouped_src = _slice(js, "function grouped(cards) {", "function permanentTile(")
    assert "card.face_down === true" in grouped_src
    assert "objectIds" in grouped_src

    frame_src = _slice(js, "function pilotStateToFrame(pending) {", "// opts.autoPassReason")
    assert "face_down: Boolean(c && c.face_down)" in frame_src

    seat = _slice(js, "function seatPanel(", "function seatAria(")
    assert "isLand(card.name) && !isLandCreature(card.name)" in seat
    assert "!isLand(card.name) || isLandCreature(card.name)" in seat

    tile_src = _slice(js, "function cardTile(name, options = {}) {", "function grouped(cards) {")
    assert 'props["data-member-ids"]' in tile_src
