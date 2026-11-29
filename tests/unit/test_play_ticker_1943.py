"""Tests for #1943 (MP-18): PLAY broadcast ticker with instant prompt preemption and
lethal-tension framing.

The ticker classification is the shared StudioBoardUX.classifyLogEntry (the same one the
log tiles use) — these tests pin that both consumers agree, that only spells / commander
casts / attacks / eliminations reach the ticker (never lands or draws), and that the lethal
framing is a fail-closed projection of published frame values only: commander damage is
pairwise with the 21 threshold, poison counts only from the published counter value, a
blocker declaration recomputes the projection, the single-block branch respects strike
order (a first/double-strike blocker that certainly kills the attacker means certainly no
through damage; undecidable survival stays silent), assign-by-toughness text counts as
complex, and anything the published numbers do not determine (multi-block division,
prevention text, unknown cards) stays silent. The bar render test pins that an elimination
is never displaced by the frame's own event.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    proc = subprocess.run(
        ["node", "-"],
        input=board_js + "\n" + script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


_CLASSIFY_SCRIPT = r"""
const seatName = (s) => `Sitz ${s + 1}`;
const facts = {
  "Lightning Bolt": { type_line: "Instant", oracle_text: "Lightning Bolt deals 3 damage to any target." },
  "Chulane, Teller of Tales": { type_line: "Legendary Creature", oracle_text: "Vigilance" },
  "Grizzly Bears": { type_line: "Creature — Bear", oracle_text: "" },
  "Forest": { type_line: "Basic Land — Forest", oracle_text: "" }
};

const castFrame = { seat: 0, decision_class: "priority", chosen: ["Lightning Bolt — Sitz 2"] };
const castInfo = StudioBoardUX.classifyLogEntry(castFrame, "Wirke Lightning Bolt", facts);
const castEvent = StudioBoardUX.buildTickerEvent(castFrame, "Wirke Lightning Bolt", facts, seatName);

const cmdFrame = {
  seat: 0, decision_class: "priority", chosen: ["Chulane, Teller of Tales — Sitz 2"],
  commanders: { 0: { commanders: [{ name: "Chulane, Teller of Tales", casts: 0 }], received: [] } }
};
const cmdEvent = StudioBoardUX.buildTickerEvent(cmdFrame, "Wirke Chulane, Teller of Tales", facts, seatName);

const cmdZoneFrame = {
  seat: 0, decision_class: "priority", chosen: ["Chulane, Teller of Tales — Sitz 2"],
  players: [{ seat: 0, command: ["Chulane, Teller of Tales"] }]
};
const cmdZoneEvent = StudioBoardUX.buildTickerEvent(cmdZoneFrame, "Wirke Chulane, Teller of Tales", facts, seatName);

const attackFrame = { seat: 1, decision_class: "declare_attacker", chosen: ["Grizzly Bears"] };
const attackEvent = StudioBoardUX.buildTickerEvent(attackFrame, "Grizzly Bears greift Sitz 1 an", facts, seatName);

const landEvent = StudioBoardUX.buildTickerEvent(
  { seat: 0, decision_class: "priority", chosen: ["Forest"] }, "Land spielen: Forest", facts, seatName);
const drawEvent = StudioBoardUX.buildTickerEvent(
  { seat: 0, decision_class: "priority", chosen: [] }, "Zieht eine Karte", facts, seatName);
const blockEvent = StudioBoardUX.buildTickerEvent(
  { seat: 0, decision_class: "declare_blocker", chosen: ["Grizzly Bears"] }, "Grizzly Bears blockt", facts, seatName);
const manaEvent = StudioBoardUX.buildTickerEvent(
  { seat: 0, decision_class: "mana_payment", chosen: [] }, "Mana bezahlen", facts, seatName);

console.log(JSON.stringify({
  logKind: castInfo.kind,
  castKind: castEvent && castEvent.kind,
  castTextSame: Boolean(castEvent) && castEvent.text === castInfo.shortText,
  castCard: castEvent && castEvent.cardName,
  cmdKind: cmdEvent && cmdEvent.kind,
  cmdZoneKind: cmdZoneEvent && cmdZoneEvent.kind,
  attackKind: attackEvent && attackEvent.kind,
  land: landEvent,
  draw: drawEvent,
  block: blockEvent,
  mana: manaEvent
}));
"""


def test_ticker_classification_is_the_shared_log_classification() -> None:
    out = _run_node(_CLASSIFY_SCRIPT)
    assert out["logKind"] == "cast"
    assert out["castKind"] == "cast"
    assert out["castTextSame"] is True
    assert out["castCard"] == "Lightning Bolt"
    assert out["cmdKind"] == "commander"
    assert out["cmdZoneKind"] == "commander"
    assert out["attackKind"] == "attack"
    # never lands, draws, blocks or mana payments
    assert out["land"] is None
    assert out["draw"] is None
    assert out["block"] is None
    assert out["mana"] is None


_ELIM_SCRIPT = r"""
const seatName = (s) => `Sitz ${s + 1}`;
const prev = { players: [{ seat: 0, lost: false }, { seat: 1, lost: false }, { seat: 2, lost: true }] };
const now = { players: [{ seat: 0, lost: true }, { seat: 1, lost: false }, { seat: 2, lost: true }] };
const fresh = StudioBoardUX.detectTickerEliminations(prev, now, seatName);
const again = StudioBoardUX.detectTickerEliminations(now, now, seatName);
const firstFrame = StudioBoardUX.detectTickerEliminations(null, now, seatName);
console.log(JSON.stringify({
  freshCount: fresh.length,
  freshKind: fresh.length ? fresh[0].kind : null,
  freshSeat: fresh.length ? fresh[0].seat : null,
  againCount: again.length,
  firstFrameCount: firstFrame.length
}));
"""


def test_ticker_eliminations_come_from_frame_differences() -> None:
    out = _run_node(_ELIM_SCRIPT)
    assert out["freshCount"] == 1
    assert out["freshKind"] == "elimination"
    assert out["freshSeat"] == 0
    assert out["againCount"] == 0
    assert out["firstFrameCount"] == 0


_LETHAL_SCRIPT = r"""
const seatName = (s) => `Sitz ${s + 1}`;
function frame(over) {
  const base = {
    seat: 1, active_seat: 1, step: "declare_blockers", decision_class: "declare_blocker",
    players: [
      { seat: 0, player_id: "p0", life: 40, poison: 0, lost: false, battlefield: [] },
      { seat: 1, player_id: "p1", life: 40, poison: 0, lost: false, battlefield: [
        { object_id: "a1", name: "Big Bear", power: 12, toughness: 12, tapped: true, oracle_text: "" }
      ] }
    ],
    combat: { attacks: [{ attacker_id: "a1", attacker: "Big Bear", target: "Sitz 1" }], blocks: [] }
  };
  return Object.assign(base, over || {});
}
function at(out, seat) { return out.find((r) => r.seat === seat) || null; }

// Position 1: unblocked, power >= life -> lethal by life, exact sum in the text
let f = frame(); f.players[0].life = 10;
let r = at(StudioBoardUX.evaluateTickerLethal(f, {}, seatName), 0);

// Position 2: unblocked, power < life -> pressure shown, no lethal
f = frame();
const r2 = at(StudioBoardUX.evaluateTickerLethal(f, {}, seatName), 0);

// Position 3: commander pair 17 + 4 = 21 -> lethal by commander; 17 + 3 = 20 -> not lethal
function cmdFrame(power) {
  const cf = frame();
  cf.players[1].battlefield = [{ object_id: "a1", name: "Cmdr A", power, toughness: 4, oracle_text: "" }];
  cf.combat.attacks = [{ attacker_id: "a1", attacker: "Cmdr A", target: "Sitz 1" }];
  cf.commanders = {
    0: { commanders: [], received: [{ fromSeat: 1, fromName: "Cmdr A", total: 17 }] },
    1: { commanders: [{ name: "Cmdr A", casts: 1 }], received: [] }
  };
  return cf;
}
const r3 = at(StudioBoardUX.evaluateTickerLethal(cmdFrame(4), {}, seatName), 0);
const r3b = at(StudioBoardUX.evaluateTickerLethal(cmdFrame(3), {}, seatName), 0);

// Position 4: trample through a blocker — 7 vs toughness 3 leaves exactly 4
function trampleFrame(life) {
  const tf = frame();
  tf.players[0].life = life;
  tf.players[0].battlefield = [{ object_id: "b1", name: "Wall", power: 0, toughness: 3, oracle_text: "" }];
  tf.players[1].battlefield = [{ object_id: "a1", name: "Trampler", power: 7, toughness: 7, oracle_text: "Trample" }];
  tf.combat = {
    attacks: [{ attacker_id: "a1", attacker: "Trampler", target: "Sitz 1" }],
    blocks: [{ blocker_id: "b1", blocker: "Wall", attacker_id: "a1", attacker: "Trampler" }]
  };
  return tf;
}
const r4 = at(StudioBoardUX.evaluateTickerLethal(trampleFrame(4), {}, seatName), 0);
const r4b = at(StudioBoardUX.evaluateTickerLethal(trampleFrame(5), {}, seatName), 0);

// Position 5: poison — infect 3 on top of the published 7 reaches 10; 6 + 3 = 9 does not
function infectFrame(poison) {
  const pf = frame();
  if (poison === null) delete pf.players[0].poison; else pf.players[0].poison = poison;
  pf.players[1].battlefield = [{ object_id: "a1", name: "Infecter", power: 3, toughness: 3, oracle_text: "Infect" }];
  pf.combat.attacks = [{ attacker_id: "a1", attacker: "Infecter", target: "Sitz 1" }];
  return pf;
}
const r5 = at(StudioBoardUX.evaluateTickerLethal(infectFrame(7), {}, seatName), 0);
const r5b = at(StudioBoardUX.evaluateTickerLethal(infectFrame(6), {}, seatName), 0);
const r5c = at(StudioBoardUX.evaluateTickerLethal(infectFrame(null), {}, seatName), 0);

console.log(JSON.stringify({
  p1: r && { lethal: r.lethal, kinds: r.lethalKinds, incoming: r.incomingLife, unblocked: r.hasUnblocked, text: r.lethalText },
  p2: r2 && { lethal: r2.lethal, incoming: r2.incomingLife, projected: r2.projectedLife },
  p3: r3 && { lethal: r3.lethal, kinds: r3.lethalKinds, threat: r3.commanderThreats[0] || null },
  p3b: r3b && { lethal: r3b.lethal, projected: r3b.commanderThreats.length ? r3b.commanderThreats[0].projected : null },
  p4: r4 && { lethal: r4.lethal, incoming: r4.incomingLife, trample: r4.hasTrampleThrough },
  p4b: r4b && { lethal: r4b.lethal, incoming: r4b.incomingLife },
  p5: r5 && { lethal: r5.lethal, kinds: r5.lethalKinds, poison: r5.incomingPoison, life: r5.incomingLife },
  p5b: r5b && { lethal: r5b.lethal, projectedPoison: r5b.projectedPoison },
  p5c: r5c && { lethal: r5c.lethal }
}));
"""


def test_ticker_lethal_five_positions_and_boundaries() -> None:
    out = _run_node(_LETHAL_SCRIPT)
    p1 = out["p1"]
    assert p1["lethal"] is True
    assert p1["kinds"] == ["life"]
    assert p1["incoming"] == 12
    assert p1["unblocked"] is True
    assert p1["text"] == "Unblocked: Lethal! 12 damage to Sitz 1"

    p2 = out["p2"]
    assert p2["lethal"] is False
    assert p2["incoming"] == 12
    assert p2["projected"] == 28

    p3 = out["p3"]
    assert p3["lethal"] is True
    assert p3["kinds"] == ["commander"]
    assert p3["threat"]["already"] == 17
    assert p3["threat"]["incoming"] == 4
    assert p3["threat"]["projected"] == 21

    # 20 commander damage is not lethal — the threshold is exactly 21
    assert out["p3b"]["lethal"] is False
    assert out["p3b"]["projected"] == 20

    p4 = out["p4"]
    assert p4["lethal"] is True
    assert p4["incoming"] == 4
    assert p4["trample"] is True
    assert out["p4b"]["lethal"] is False
    assert out["p4b"]["incoming"] == 4

    p5 = out["p5"]
    assert p5["lethal"] is True
    assert p5["kinds"] == ["poison"]
    assert p5["poison"] == 3
    assert p5["life"] == 0
    assert out["p5b"]["lethal"] is False
    assert out["p5b"]["projectedPoison"] == 9
    # no published poison value -> no poison certification from an empty field
    assert out["p5c"]["lethal"] is False


_FAIL_CLOSED_SCRIPT = r"""
const seatName = (s) => `Sitz ${s + 1}`;
function frame(over) {
  const base = {
    seat: 1, active_seat: 1, step: "declare_blockers", decision_class: "declare_blocker",
    players: [
      { seat: 0, player_id: "p0", life: 10, poison: 0, lost: false, battlefield: [
        { object_id: "b1", name: "Wall A", power: 0, toughness: 3, oracle_text: "" },
        { object_id: "b2", name: "Wall B", power: 0, toughness: 3, oracle_text: "" }
      ] },
      { seat: 1, player_id: "p1", life: 40, poison: 0, lost: false, battlefield: [
        { object_id: "a1", name: "Big Bear", power: 12, toughness: 12, tapped: true, oracle_text: "" }
      ] }
    ],
    combat: { attacks: [{ attacker_id: "a1", attacker: "Big Bear", target: "Sitz 1" }], blocks: [] }
  };
  return Object.assign(base, over || {});
}
function at(out, seat) { return out.find((r) => r.seat === seat) || null; }

// Recompute after a blocker declaration: lethal unblocked, gone once blocked (no trample)
const openHit = at(StudioBoardUX.evaluateTickerLethal(frame(), {}, seatName), 0);
const blockedFrame = frame();
blockedFrame.combat.blocks = [{ blocker_id: "b1", blocker: "Wall A", attacker_id: "a1", attacker: "Big Bear" }];
const blockedHit = at(StudioBoardUX.evaluateTickerLethal(blockedFrame, {}, seatName), 0);

// Multi-block: damage division is the attacker's choice -> uncertain, never lethal
const multiFrame = frame();
multiFrame.combat.blocks = [
  { blocker_id: "b1", blocker: "Wall A", attacker_id: "a1", attacker: "Big Bear" },
  { blocker_id: "b2", blocker: "Wall B", attacker_id: "a1", attacker: "Big Bear" }
];
const multiHit = at(StudioBoardUX.evaluateTickerLethal(multiFrame, {}, seatName), 0);

// Combat trigger text on the attacker -> not projected
const triggerFrame = frame();
triggerFrame.players[1].battlefield[0].oracle_text = "Whenever this creature attacks, it deals 2 damage to any target.";
const triggerHit = at(StudioBoardUX.evaluateTickerLethal(triggerFrame, {}, seatName), 0);

// Prevention text on the blocker -> not projected
const preventFrame = frame();
preventFrame.players[0].battlefield[0].oracle_text = "Prevent all combat damage that would be dealt to this creature.";
preventFrame.players[1].battlefield[0].oracle_text = "Trample";
preventFrame.combat.blocks = [{ blocker_id: "b1", blocker: "Wall A", attacker_id: "a1", attacker: "Big Bear" }];
const preventHit = at(StudioBoardUX.evaluateTickerLethal(preventFrame, {}, seatName), 0);

// Double strike: counts twice unblocked, stays silent once blocked
const dsFrame = frame();
dsFrame.players[0].life = 10;
dsFrame.players[1].battlefield[0].power = 6;
dsFrame.players[1].battlefield[0].oracle_text = "Double strike";
const dsHit = at(StudioBoardUX.evaluateTickerLethal(dsFrame, {}, seatName), 0);
const dsBlockedFrame = frame();
dsBlockedFrame.players[1].battlefield[0].power = 6;
dsBlockedFrame.players[1].battlefield[0].oracle_text = "Double strike";
dsBlockedFrame.combat.blocks = [{ blocker_id: "b1", blocker: "Wall A", attacker_id: "a1", attacker: "Big Bear" }];
const dsBlockedHit = at(StudioBoardUX.evaluateTickerLethal(dsBlockedFrame, {}, seatName), 0);

// Deathtouch + trample: only 1 damage must be assigned to the blocker
const dtFrame = frame();
dtFrame.players[0].life = 4;
dtFrame.players[1].battlefield[0] = { object_id: "a1", name: "Fang", power: 5, toughness: 5, oracle_text: "Trample, deathtouch" };
dtFrame.players[0].battlefield[0].toughness = 4;
dtFrame.combat.blocks = [{ blocker_id: "b1", blocker: "Wall A", attacker_id: "a1", attacker: "Fang" }];
dtFrame.combat.attacks = [{ attacker_id: "a1", attacker: "Fang", target: "Sitz 1" }];
const dtHit = at(StudioBoardUX.evaluateTickerLethal(dtFrame, {}, seatName), 0);

// After the damage step the published life already includes the damage -> no projection
const postFrame = frame();
postFrame.step = "combat_damage";
const postOut = StudioBoardUX.evaluateTickerLethal(postFrame, {}, seatName);

// Attacks on a planeswalker are not player pressure
const pwFrame = frame();
pwFrame.combat.attacks = [{ attacker_id: "a1", attacker: "Big Bear", target: "Jace, the Mind Sculptor" }];
const pwOut = StudioBoardUX.evaluateTickerLethal(pwFrame, {}, seatName);

// Stored frames publish no commander damage: a commander hit cannot be certified there
const storedFrame = frame();
storedFrame.players[0].life = 40;
storedFrame.players[1].battlefield[0] = { object_id: "a1", name: "Cmdr A", power: 4, toughness: 4, oracle_text: "" };
storedFrame.combat.attacks = [{ attacker_id: "a1", attacker: "Cmdr A", target: "Sitz 1" }];
const storedHit = at(StudioBoardUX.evaluateTickerLethal(storedFrame, {}, seatName), 0);

// Attacker not on any published battlefield -> uncertain, never lethal
const ghostFrame = frame();
ghostFrame.combat.attacks = [{ attacker_id: "zz", attacker: "Ghost", target: "Sitz 1" }];
const ghostHit = at(StudioBoardUX.evaluateTickerLethal(ghostFrame, {}, seatName), 0);

console.log(JSON.stringify({
  open: openHit && { lethal: openHit.lethal },
  blocked: blockedHit,
  multi: multiHit && { lethal: multiHit.lethal, uncertain: multiHit.uncertain },
  trigger: triggerHit && { lethal: triggerHit.lethal, uncertain: triggerHit.uncertain },
  prevent: preventHit && { lethal: preventHit.lethal, uncertain: preventHit.uncertain },
  ds: dsHit && { lethal: dsHit.lethal, incoming: dsHit.incomingLife },
  dsBlocked: dsBlockedHit && { lethal: dsBlockedHit.lethal, uncertain: dsBlockedHit.uncertain },
  dt: dtHit && { lethal: dtHit.lethal, incoming: dtHit.incomingLife },
  postCount: postOut.length,
  pwCount: pwOut.length,
  stored: storedHit && { lethal: storedHit.lethal, known: storedHit.commanderKnown, threats: storedHit.commanderThreats.length },
  ghost: ghostHit && { lethal: ghostHit.lethal, uncertain: ghostHit.uncertain }
}));
"""


def test_ticker_lethal_recomputes_and_fails_closed() -> None:
    out = _run_node(_FAIL_CLOSED_SCRIPT)
    assert out["open"]["lethal"] is True
    # after the blocker declaration the same attack is no longer lethal — nothing is shown
    assert out["blocked"] is None
    assert out["multi"] == {"lethal": False, "uncertain": True}
    assert out["trigger"] == {"lethal": False, "uncertain": True}
    assert out["prevent"] == {"lethal": False, "uncertain": True}
    assert out["ds"]["lethal"] is True
    assert out["ds"]["incoming"] == 12
    assert out["dsBlocked"] == {"lethal": False, "uncertain": True}
    assert out["dt"]["lethal"] is True
    assert out["dt"]["incoming"] == 4
    assert out["postCount"] == 0
    assert out["pwCount"] == 0
    assert out["stored"]["lethal"] is False
    assert out["stored"]["known"] is False
    assert out["stored"]["threats"] == 0
    assert out["ghost"] == {"lethal": False, "uncertain": True}


_STRIKE_ORDER_SCRIPT = r"""
const seatName = (s) => `Sitz ${s + 1}`;
function frame(over) {
  const base = {
    seat: 1, active_seat: 1, step: "declare_blockers", decision_class: "declare_blocker",
    players: [
      { seat: 0, player_id: "p0", life: 4, poison: 0, lost: false, battlefield: [] },
      { seat: 1, player_id: "p1", life: 40, poison: 0, lost: false, battlefield: [] }
    ],
    combat: { attacks: [], blocks: [] }
  };
  return Object.assign(base, over || {});
}
function at(out, seat) { return out.find((r) => r.seat === seat) || null; }
function strikeFrame(atkCard, blkCard, life) {
  const f = frame();
  f.players[0].life = life;
  f.players[0].battlefield = [blkCard];
  f.players[1].battlefield = [atkCard];
  f.combat = {
    attacks: [{ attacker_id: atkCard.object_id, attacker: atkCard.name, target: "Sitz 1" }],
    blocks: [{ blocker_id: blkCard.object_id, blocker: blkCard.name, attacker_id: atkCard.object_id, attacker: atkCard.name }]
  };
  return f;
}
const tramper = { object_id: "a1", name: "Trampler", power: 7, toughness: 2, oracle_text: "Trample" };

// (a) first-strike blocker 3/3 kills the 7/2 tramper in the first step: certainly no damage
// gets through — no result entry at all (an uncertain attacker would produce one)
const a = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(tramper,
  { object_id: "b1", name: "FS Wall", power: 3, toughness: 3, oracle_text: "First strike" }, 4), {}, seatName), 0);

// (b) weak first-strike blocker 1/1: the tramper survives, 7 - 1 = 6 gets through
const b = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(tramper,
  { object_id: "b1", name: "FS Squire", power: 1, toughness: 1, oracle_text: "First strike" }, 5), {}, seatName), 0);

// (c) first strike + deathtouch at power 1 kills the toughness-2 tramper all the same
const c = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(tramper,
  { object_id: "b1", name: "Venom Knight", power: 1, toughness: 1, oracle_text: "First strike, deathtouch" }, 4), {}, seatName), 0);

// (d) first-strike blocker without a published power: survival is undecidable -> uncertain
const noPow = { object_id: "b1", name: "FS Ghost", toughness: 3, oracle_text: "First strike" };
const bigTramper = { object_id: "a1", name: "Trampler", power: 7, toughness: 7, oracle_text: "Trample" };
const d = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(bigTramper, noPow, 4), {}, seatName), 0);

// (e) the attacker strikes first itself: a plain blocker cannot pre-kill it, 7 - 3 = 4 through
const fsTramper = { object_id: "a1", name: "Lancer", power: 7, toughness: 2, oracle_text: "Trample, first strike" };
const e = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(fsTramper,
  { object_id: "b1", name: "Wall", power: 0, toughness: 3, oracle_text: "" }, 4), {}, seatName), 0);

// (f) marked damage counts: the 7/4 tramper with 2 damage has 2 toughness left, the 2-power
// first-strike blocker kills it -> certainly nothing gets through
const hurtTramper = { object_id: "a1", name: "Trampler", power: 7, toughness: 4, damage: 2, oracle_text: "Trample" };
const f6 = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(hurtTramper,
  { object_id: "b1", name: "FS Wall", power: 2, toughness: 3, oracle_text: "First strike" }, 4), {}, seatName), 0);

// (g) a double-strike blocker also deals damage in the first step and pre-kills the tramper
const g = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(tramper,
  { object_id: "b1", name: "DS Wall", power: 3, toughness: 3, oracle_text: "Double strike" }, 4), {}, seatName), 0);

// (h) a blocker without any strike keyword deals damage simultaneously: the tramper's
// through damage stands even though the blocker would also kill it (7 - 3 = 4, lethal)
const h8 = at(StudioBoardUX.evaluateTickerLethal(strikeFrame(tramper,
  { object_id: "b1", name: "Big Wall", power: 3, toughness: 3, oracle_text: "" }, 4), {}, seatName), 0);

// (i) assign-by-toughness text: the 5/1 deals its toughness, not its power -> not certified
const iFrame = frame();
iFrame.players[0].life = 5;
iFrame.players[1].battlefield = [{ object_id: "a1", name: "Doran Treefolk", power: 5, toughness: 1, oracle_text: "This creature assigns combat damage equal to its toughness rather than its power." }];
iFrame.combat = { attacks: [{ attacker_id: "a1", attacker: "Doran Treefolk", target: "Sitz 1" }], blocks: [] };
const i9 = at(StudioBoardUX.evaluateTickerLethal(iFrame, {}, seatName), 0);

console.log(JSON.stringify({
  a,
  b: b && { lethal: b.lethal, incoming: b.incomingLife, uncertain: b.uncertain },
  c,
  d: d && { lethal: d.lethal, uncertain: d.uncertain, incoming: d.incomingLife },
  e: e && { lethal: e.lethal, incoming: e.incomingLife },
  f: f6,
  g,
  h: h8 && { lethal: h8.lethal, incoming: h8.incomingLife },
  i: i9 && { lethal: i9.lethal, uncertain: i9.uncertain, incoming: i9.incomingLife }
}));
"""


def test_ticker_lethal_respects_blocker_strike_order() -> None:
    out = _run_node(_STRIKE_ORDER_SCRIPT)
    # (a) the first-strike blocker kills the tramper first: certainly zero through damage
    assert out["a"] is None
    # (b) the weak first-strike blocker does not kill it: lethal through damage stands
    assert out["b"] == {"lethal": True, "incoming": 6, "uncertain": False}
    # (c) deathtouch makes even 1 first-strike power lethal to the attacker
    assert out["c"] is None
    # (d) unpublished blocker power: survival undecidable, the projection stays silent
    assert out["d"] == {"lethal": False, "uncertain": True, "incoming": 0}
    # (e) an attacker with first strike of its own is never pre-killed by a plain blocker
    assert out["e"] == {"lethal": True, "incoming": 4}
    # (f) damage already marked on the attacker lowers the survival threshold
    assert out["f"] is None
    # (g) double strike on the blocker strikes first just the same
    assert out["g"] is None
    # (h) without a strike keyword the damage is simultaneous — no pre-kill
    assert out["h"] == {"lethal": True, "incoming": 4}
    # (i) assign-by-toughness is complex text: 5 power is not certified as 5 damage
    assert out["i"] == {"lethal": False, "uncertain": True, "incoming": 0}


def _run_node_partie(script: str) -> dict:
    full = "const PARTIE_PATH = " + json.dumps((STATIC / "partie.js").as_posix()) + ";\n" + script
    proc = subprocess.run(
        ["node", "-"],
        input=full,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


_RENDER_SCRIPT = r"""
const fs = require("fs");
const SRC = fs.readFileSync(PARTIE_PATH, "utf8");
const grab = (name) => {
  const start = SRC.indexOf("function " + name + "(");
  if (start < 0) throw new Error("missing " + name);
  let depth = 0, i = SRC.indexOf("{", start);
  for (; i < SRC.length; i += 1) { if (SRC[i] === "{") depth += 1; else if (SRC[i] === "}" && --depth === 0) break; }
  return SRC.slice(start, i + 1);
};
function makeBar() {
  const bar = { hidden: true, children: [], _text: "" };
  Object.defineProperty(bar, "textContent", {
    get() { return this._text; },
    set(v) { this._text = v; if (v === "") this.children = []; }
  });
  bar.append = (...kids) => { bar.children.push(...kids); };
  return bar;
}
let currentBar = null;
const flashes = [];
const renderTickerBar = new Function("tickerLethalNow", "$", "h", "flashTickerCard",
  grab("renderTickerBar") + "; return renderTickerBar;")(
  [],
  (id) => (id === "ticker" ? currentBar : null),
  (tag, props, ...children) => ({ tag, props, text: children.join("") }),
  (event) => { flashes.push(event ? event.cardName : null); }
);
const elim = (seat) => ({ kind: "elimination", icon: "☠", text: `Sitz ${seat + 1} is eliminated`, fullText: "", cardName: null, seat, seatLabel: `Sitz ${seat + 1}` });
const cast = { kind: "cast", icon: "⚡", text: "Wirke Lightning Bolt", fullText: "", cardName: "Lightning Bolt", seat: 0, seatLabel: "Sitz 1" };
const attack = { kind: "attack", icon: "⚔", text: "Grizzly Bears greift Sitz 1 an", fullText: "", cardName: "Grizzly Bears", seat: 1, seatLabel: "Sitz 2" };
function render(data) {
  currentBar = makeBar();
  flashes.length = 0;
  renderTickerBar(data);
  return {
    hidden: currentBar.hidden,
    kinds: currentBar.children.map((c) => c.props["data-ticker-kind"] || c.props.class),
    flashes: flashes.slice()
  };
}
console.log(JSON.stringify({
  both: render({ lethal: [], events: [elim(1), cast], humanPrompt: false }),
  ownOnly: render({ lethal: [], events: [cast], humanPrompt: false }),
  elimOnly: render({ lethal: [], events: [elim(1)], humanPrompt: false }),
  twoElims: render({ lethal: [], events: [elim(1), elim(2), attack], humanPrompt: false }),
  lethalAndBoth: render({ lethal: [{ seat: 0, lethal: true, lethalText: "Lethal! 4 damage to Sitz 1 gets through" }], events: [elim(1), cast], humanPrompt: false }),
  empty: render({ lethal: [], events: [], humanPrompt: false })
}));
"""


def test_ticker_bar_never_displaces_eliminations() -> None:
    out = _run_node_partie(_RENDER_SCRIPT)
    # a frame carrying both an elimination and its own event renders both, elimination first
    assert out["both"]["hidden"] is False
    assert out["both"]["kinds"] == ["elimination", "cast"]
    # the card flash still belongs to the frame's own event, never to the elimination
    assert out["both"]["flashes"] == ["Lightning Bolt"]
    assert out["ownOnly"]["kinds"] == ["cast"]
    assert out["ownOnly"]["flashes"] == ["Lightning Bolt"]
    # an elimination on its own renders (and has no card to flash)
    assert out["elimOnly"]["kinds"] == ["elimination"]
    assert out["elimOnly"]["flashes"] == []
    # several eliminations in one frame all render, plus the latest own event
    assert out["twoElims"]["kinds"] == ["elimination", "elimination", "attack"]
    # lethal hits keep their leading slot ahead of the events
    assert out["lethalAndBoth"]["kinds"] == ["ticker-lethal", "elimination", "cast"]
    # nothing to show -> the bar hides, as before
    assert out["empty"]["hidden"] is True
    assert out["empty"]["kinds"] == []


def test_ticker_static_wiring() -> None:
    board_js = (STATIC / "board_ux.js").read_text(encoding="utf-8")
    partie_js = (STATIC / "partie.js").read_text(encoding="utf-8")
    partie_html = (STATIC / "partie.html").read_text(encoding="utf-8")
    partie_css = (STATIC / "partie.css").read_text(encoding="utf-8")

    # the shared module exports the ticker surface
    for name in (
        "tickerKindFor",
        "buildTickerEvent",
        "detectTickerEliminations",
        "evaluateTickerLethal",
    ):
        assert name in board_js, name

    # the page has the 24px ticker bar and the opt-in slow toggle
    assert 'id="ticker"' in partie_html
    assert 'id="ticker-slow"' in partie_html
    assert ".ticker" in partie_css
    assert ".ticker-lethal" in partie_css
    assert ".ticker-flash" in partie_css

    # partie.js consumes the shared classification — it must not grow its own classifier
    assert "StudioBoardUX.buildTickerEvent" in partie_js
    assert "StudioBoardUX.evaluateTickerLethal" in partie_js
    assert "StudioBoardUX.detectTickerEliminations" in partie_js
    assert "function classifyLogEntry" not in partie_js
    # prompt preemption: a pending human decision suppresses the ticker in the same render pass
    assert "humanPrompt" in partie_js
    # the lethal signature feeds the seat-panel re-render keys, so the target-seat
    # marking can never go stale when blockers change
    assert "tickerSig" in partie_js
    assert "ticker-lethal-seat" in partie_js
    # the card flash window of the acceptance text (250-350 ms)
    assert "}, 300);" in partie_js
