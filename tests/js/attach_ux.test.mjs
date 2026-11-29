// node --test tests/js/  (#1939 MP-14 Teilform: attachment tuck renderer grammar)
// The pure geometry of static/attach_ux.js over the DEFINED attachment model.
// The bridge publishes no attachments[]/owner_id today (audit #1933 Q6), so every
// fixture here is a model fixture — nothing in this file claims production data.
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import path from "node:path";

const require = createRequire(import.meta.url);
const SOURCE = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../src/commander_lab/studio/static/attach_ux.js"
);
const UX = require(SOURCE);

const VIEWPORT = { width: 1280, height: 800 };
const HOST = {
  object_id: "host-1",
  name: "Colossus Hammer Bearer",
  controller_id: "p0",
  x: 300,
  y: 200,
  width: 92,
  height: 112,
};
const att = (id, name, owner, controller) => ({
  object_id: id,
  name,
  owner_id: owner,
  controller_id: controller,
});
const FOUR = [
  att("a1", "Colossus Hammer", "p0", "p0"),
  att("a2", "Shadowspear", "p0", "p0"),
  att("a3", "Lightning Greaves", "p0", "p0"),
  att("a4", "Pacifism", "p1", "p0"),
];

test("tuck geometry: 18 px peek, up-and-left, deepest first published", () => {
  assert.equal(UX.PEEK_PX, 18);
  const m = UX.attachmentTuckModel(HOST, FOUR.slice(0, 2), VIEWPORT);
  assert.equal(m.total, 2);
  assert.equal(m.tucked.length, 2);
  // First published sits deepest: two peeks up-left of the host corner.
  assert.equal(m.tucked[0].x, HOST.x - 36);
  assert.equal(m.tucked[0].y, HOST.y - 36);
  assert.equal(m.tucked[0].offsetX, -36);
  assert.equal(m.tucked[0].offsetY, -36);
  // The card in front of it peeks exactly one PEEK beyond it on each axis.
  assert.equal(m.tucked[1].x, HOST.x - 18);
  assert.equal(m.tucked[1].y, HOST.y - 18);
  assert.equal(m.tucked[0].peekPx, 18);
  assert.equal(m.tucked[1].peekPx, 18);
  assert.equal(m.tucked[1].x - m.tucked[0].x, UX.PEEK_PX);
  assert.equal(m.tucked[1].y - m.tucked[0].y, UX.PEEK_PX);
});

test("exactly two names are visible, the rest is the +N chip", () => {
  assert.equal(UX.VISIBLE_NAMES, 2);
  const m = UX.attachmentTuckModel(HOST, FOUR, VIEWPORT);
  assert.deepEqual(m.visibleNames, ["Colossus Hammer", "Shadowspear"]);
  assert.equal(m.overflowCount, 2);
  assert.deepEqual(m.chip, { label: "+2", count: 2, x: HOST.x - 36, y: HOST.y - 36 });
  // Up to two attachments there is no chip at all.
  for (const n of [1, 2]) {
    const small = UX.attachmentTuckModel(HOST, FOUR.slice(0, n), VIEWPORT);
    assert.equal(small.chip, null);
    assert.equal(small.overflowCount, 0);
    assert.equal(small.visibleNames.length, n);
  }
  // From the third attachment on the chip counts exactly the hidden rest.
  const three = UX.attachmentTuckModel(HOST, FOUR.slice(0, 3), VIEWPORT);
  assert.equal(three.chip.label, "+1");
  assert.equal(three.chip.count, 1);
});

test("fan lists every attachment in published order with the fan step", () => {
  const m = UX.attachmentTuckModel(HOST, FOUR, VIEWPORT);
  assert.equal(m.fan.cards.length, 4);
  assert.deepEqual(
    m.fan.cards.map((c) => c.name),
    FOUR.map((a) => a.name)
  );
  assert.equal(m.fan.width, HOST.width + 3 * UX.FAN_STEP_PX);
  assert.equal(m.fan.height, HOST.height);
  assert.equal(m.fan.cards[1].x - m.fan.cards[0].x, UX.FAN_STEP_PX);
  assert.equal(m.fan.direction, "right");
  assert.equal(m.fan.fitsViewport, true);
});

test("fan at the top screen edge folds inward (acceptance shape)", () => {
  // Voltron host at the top edge: the tuck anchor sits above the viewport, so
  // the fan must fold down into the viewport instead of overflowing at the top.
  const topHost = { ...HOST, x: 300, y: 10 };
  const m = UX.attachmentTuckModel(topHost, FOUR, VIEWPORT);
  assert.equal(m.fan.foldedDown, true);
  assert.equal(m.fan.originY, 0);
  for (const card of m.fan.cards) {
    assert.ok(card.y >= 0, "fan card above the viewport");
    assert.ok(card.y + HOST.height <= VIEWPORT.height, "fan card below the viewport");
    assert.ok(card.x >= 0, "fan card left of the viewport");
    assert.ok(card.x + HOST.width <= VIEWPORT.width, "fan card right of the viewport");
  }
});

test("fan at the right screen edge flips left and stays inside", () => {
  const rightHost = { ...HOST, x: 1200, y: 200 };
  const m = UX.attachmentTuckModel(rightHost, FOUR, VIEWPORT);
  assert.equal(m.fan.direction, "left");
  assert.ok(m.fan.originX >= 0);
  assert.ok(m.fan.originX + m.fan.width <= VIEWPORT.width);
  // Published order still reads left to right after the flip.
  assert.deepEqual(
    m.fan.cards.map((c) => c.name),
    FOUR.map((a) => a.name)
  );
  assert.ok(m.fan.cards[0].x < m.fan.cards[3].x);
});

test("fan at the bottom edge shifts up and stays inside", () => {
  const bottomHost = { ...HOST, x: 300, y: 760 };
  const m = UX.attachmentTuckModel(bottomHost, FOUR, VIEWPORT);
  assert.equal(m.fan.shiftedUp, true);
  assert.equal(m.fan.originY, VIEWPORT.height - HOST.height);
  assert.ok(m.fan.originY + m.fan.height <= VIEWPORT.height);
});

test("fan honesty fields: fitsViewport is position-based, not size-only", () => {
  // Reviewer probe (#1939): the host tile itself hangs over the right edge
  // (1250 + 92 = 1342 > 1280). The flipped fan aligns its right edge with the
  // anchor card's right edge (1306), so 26 px stay outside although the fan
  // (236 px) is far smaller than the viewport. A size-only fitsViewport would
  // wrongly read true here; the position-based one must say false, and
  // clampedX must report the axis.
  const edgeHost = { ...HOST, x: 1250 };
  const edge = UX.attachmentTuckModel(edgeHost, FOUR, VIEWPORT);
  assert.equal(edge.fan.direction, "left");
  assert.equal(edge.fan.originX + edge.fan.width, 1306);
  assert.equal(edge.fan.fitsViewport, false);
  assert.equal(edge.fan.clampedX, true);
  // Fully inside: the standard fixture keeps fitsViewport true, and no axis
  // needed viewport attention.
  const inside = UX.attachmentTuckModel(HOST, FOUR, VIEWPORT);
  assert.equal(inside.fan.fitsViewport, true);
  assert.equal(inside.fan.clampedX, false);
  assert.equal(inside.fan.clampedY, false);
  // A fan larger than the viewport never fits, however it is placed.
  const tiny = UX.attachmentTuckModel(HOST, FOUR, { width: 200, height: 800 });
  assert.equal(tiny.fan.fitsViewport, false);
  assert.equal(tiny.fan.clampedX, true);
  // Same on the vertical axis: a viewport shorter than the card never fits.
  const short = UX.attachmentTuckModel(HOST, FOUR, { width: 1280, height: 100 });
  assert.equal(short.fan.fitsViewport, false);
  assert.equal(short.fan.clampedY, true);
});

test("foreign-controlled stripe: owner != controller, and only then", () => {
  // An attachment the opponent owns but I control (and vice versa) is striped
  // and badged with its owner; owner == controller is never striped.
  assert.equal(UX.isForeignControlled(att("x", "Aura", "p1", "p0")), true);
  assert.equal(UX.isForeignControlled(att("x", "Aura", "p0", "p1")), true);
  assert.equal(UX.isForeignControlled(att("x", "Aura", "p0", "p0")), false);
  // A missing owner_id (the frame reality until the bridge publishes it) never
  // guesses a stripe.
  assert.equal(UX.isForeignControlled({ object_id: "x", name: "Aura", controller_id: "p1" }), false);
  assert.equal(UX.isForeignControlled({ object_id: "x", name: "Aura", owner_id: "p1" }), false);
  assert.equal(UX.isForeignControlled(null), false);

  const mixed = [
    att("a1", "Colossus Hammer", "p0", "p0"),
    att("a2", "Imprisoned in the Moon", "p1", "p0"),
  ];
  const m = UX.attachmentTuckModel(HOST, mixed, VIEWPORT);
  assert.equal(m.tucked[0].foreignControlled, false);
  assert.equal(m.tucked[0].ownerBadge, null);
  assert.equal(m.tucked[1].foreignControlled, true);
  assert.equal(m.tucked[1].ownerBadge, "p1");
  assert.equal(m.tucked[1].ownerKnown, true);
  // The fan carries the same marking for every card, not only the visible two:
  // Pacifism in FOUR is owned by p1 but controlled by p0, so it is striped and
  // badged in the fan as well.
  const fanMarked = UX.attachmentTuckModel(HOST, FOUR, VIEWPORT).fan.cards;
  assert.equal(fanMarked[3].foreignControlled, true);
  assert.equal(fanMarked[3].ownerBadge, "p1");
  assert.equal(fanMarked[0].foreignControlled, false);
});

test("fail-closed: unusable input yields the empty model, never a guess", () => {
  assert.equal(UX.attachmentTuckModel(null, FOUR, VIEWPORT).total, 4);
  assert.equal(UX.attachmentTuckModel(null, FOUR, VIEWPORT).fan, null);
  assert.deepEqual(UX.attachmentTuckModel(HOST, [], VIEWPORT).tucked, []);
  assert.equal(UX.attachmentTuckModel(HOST, null, VIEWPORT).total, 0);
  assert.equal(UX.attachmentTuckModel(HOST, "nope", VIEWPORT).total, 0);
  const noRect = { object_id: "h", name: "No Rect", controller_id: "p0" };
  const m = UX.attachmentTuckModel(noRect, FOUR, VIEWPORT);
  assert.equal(m.fan, null);
  assert.deepEqual(m.visibleNames, []);
});
