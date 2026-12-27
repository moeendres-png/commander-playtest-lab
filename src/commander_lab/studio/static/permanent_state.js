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

  return { FACE_DOWN_NAME, isFaceDown, counterPills, ownerMarker, tileModel };
})();
if (typeof globalThis !== "undefined") globalThis.StudioPermanentState = StudioPermanentState;
if (typeof module !== "undefined") module.exports = StudioPermanentState;
