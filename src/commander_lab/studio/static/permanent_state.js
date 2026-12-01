"use strict";
// What a permanent tile prints (#1933). Display only, from the fields the frame carries: the power and
// toughness stay exactly as the engine sent them (marked damage is a separate pill, never subtracted),
// counters are one pill each, a face-down permanent is never stacked, and the controller/owner marker
// appears only when the frame names both seats (nothing is inferred).

const StudioPermanentState = (() => {
  const FACE_DOWN_NAME = "(verdeckt)"; // the sentinel the page and the log writer use for a hidden face

  function isFaceDown(card) {
    return Boolean(card) && (card.face_down === true || card.name === FACE_DOWN_NAME);
  }

  function counterPills(counters) {
    if (!counters || typeof counters !== "object") return [];
    return Object.entries(counters)
      .filter(([, amount]) => Number.isFinite(Number(amount)) && Number(amount) > 0)
      .map(([type, amount]) => ({ type, amount: Number(amount), text: `${type} ×${Number(amount)}` }));
  }

  function ownerMarker(card) {
    const owner = card && card.owner_seat;
    const controller = card && card.controller_seat;
    if (!Number.isInteger(owner) || !Number.isInteger(controller) || owner === controller) return null;
    return { ownerSeat: owner, controllerSeat: controller, text: `⇄ S${owner + 1}` };
  }

  function exactStateKey(card) {
    const c = card || {};
    const countersKey = c.counters ? Object.keys(c.counters).sort().map((t) => [t, c.counters[t]]) : null;
    const attKey = Array.isArray(c.attachments)
      ? c.attachments.map((a) => (a && (a.name || a.object_id)) || "").sort()
      : null;
    const seatKey = (s) => (Number.isInteger(s) ? s : null);
    return JSON.stringify([
      c.name,
      Boolean(c.tapped),
      c.power,
      c.toughness,
      c.damage,
      countersKey,
      isFaceDown(c) ? (c.object_id || "face-down") : null,
      seatKey(c.owner_seat),
      seatKey(c.controller_seat),
      Boolean(c.summoning_sick),
      Boolean(c.is_token),
      Boolean(c.phased_out),
      attKey,
    ]);
  }

  function extractZoneCastables(options, commanderTax) {
    const list = Array.isArray(options) ? options : [];
    const tax = Number.isFinite(Number(commanderTax)) ? Number(commanderTax) : 0;
    const out = { EXILE: [], GRAVEYARD: [], COMMAND: [] };
    for (const opt of list) {
      if (!opt || typeof opt !== "object") continue;
      const rawZone = opt.source_zone || (opt.metadata && opt.metadata.source_zone) || "";
      const zone = String(rawZone).toUpperCase();
      if (zone !== "EXILE" && zone !== "GRAVEYARD" && zone !== "COMMAND") continue;
      out[zone].push({
        label: opt.label || opt.name || "Cast",
        zone,
        actionId: opt.action_id || opt.option_id || null,
        taxLabel: zone === "COMMAND" && tax > 0 ? `+${tax} tax` : null,
      });
    }
    return out;
  }

  // card: a frame permanent; creature: whether the page treats it as a creature (type line from the card data)
  function tileModel(card, creature) {
    const c = card || {};
    const hasPt = creature && c.power !== undefined && c.power !== null && c.toughness !== undefined && c.toughness !== null;
    const damage = Number.isFinite(c.damage) && c.damage > 0 ? c.damage : 0;
    return {
      pt: hasPt ? `${c.power}/${c.toughness}` : null,
      damage: damage > 0 ? `-${damage}` : null,
      damageAmount: damage > 0 ? damage : null,
      counters: counterPills(c.counters),
      faceDown: isFaceDown(c),
      ownerMarker: ownerMarker(c),
      summoningSick: Boolean(c.summoning_sick),
      isToken: Boolean(c.is_token),
      phasedOut: Boolean(c.phased_out),
      attachments: Array.isArray(c.attachments) ? c.attachments : [],
    };
  }

  return { FACE_DOWN_NAME, isFaceDown, counterPills, ownerMarker, exactStateKey, extractZoneCastables, tileModel };
})();
if (typeof globalThis !== "undefined") globalThis.StudioPermanentState = StudioPermanentState;
if (typeof module !== "undefined") module.exports = StudioPermanentState;
