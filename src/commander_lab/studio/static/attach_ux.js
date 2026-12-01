"use strict";
// Pure renderer grammar for attachments (Auras / Equipment) on a host permanent:
// the up-and-left tuck of #1939 (MP-14) — 18 px peek at the host's top-left corner,
// two readable names, a +N chip from the third attachment on, and a hover fan with
// viewport collision protection. Foreign-controlled attachments carry a stripe flag
// plus an owner badge in this model.
//
// HONEST SCOPE (Teilform, #1939): this module is a renderer grammar over the DEFINED
// attachment model below, verified against fixtures. It is NOT wired into partie.js
// and nothing in production feeds it: the bridge frame publishes no attachment data
// today — `publicPermanent` has no `attachments[]` and no `owner_id` (bridge-schema
// audit #1933, question 6). Wiring (script tag in partie.html, styles in partie.css,
// a render call in partie.js) is a follow-up step that only becomes meaningful once
// the bridge publishes `attachments[]` + `owner_id` per permanent. Until then this
// package is deliberately without any production effect.
//
// Pure display geometry over the defined model only: never computes game rules,
// legality, or who controls what — owner/controller are read as published fields
// of the model, never derived.
//
// DEFINED MODEL (the shape the bridge would publish, per audit #1933 Q6):
//   host:        { object_id, name, controller_id, x, y, width, height }
//                (tile rectangle in viewport coordinates, CSS pixels)
//   attachments: [{ object_id, name, owner_id, controller_id }, ...]
//                in published order; the first entries sit deepest in the tuck.
//   viewport:    { width, height } in CSS pixels.

const StudioAttachUX = (() => {
  const PEEK_PX = 18;
  const VISIBLE_NAMES = 2;
  const FAN_STEP_PX = 48;

  function isForeignControlled(attachment) {
    // The stripe marks an attachment whose owner is not its controller.
    if (!attachment || typeof attachment !== "object") return false;
    if (Number.isInteger(attachment.owner_seat) && Number.isInteger(attachment.controller_seat)) {
      return attachment.owner_seat !== attachment.controller_seat;
    }
    const owner = attachment.owner_id;
    const controller = attachment.controller_id;
    if (typeof owner !== "string" || owner === "") return false;
    if (typeof controller !== "string" || controller === "") return false;
    return owner !== controller;
  }

  function validRect(host) {
    if (!host || typeof host !== "object") return false;
    return [host.x, host.y, host.width, host.height].every(
      (v) => typeof v === "number" && Number.isFinite(v)
    ) && host.width > 0 && host.height > 0;
  }

  function attachmentEntries(attachments) {
    if (!Array.isArray(attachments)) return [];
    return attachments.filter((a) => a && typeof a === "object");
  }

  function describeAttachment(attachment) {
    const foreign = isForeignControlled(attachment);
    return {
      objectId: typeof attachment.object_id === "string" ? attachment.object_id : null,
      name: typeof attachment.name === "string" ? attachment.name : "",
      ownerId: typeof attachment.owner_id === "string" ? attachment.owner_id : null,
      controllerId:
        typeof attachment.controller_id === "string" ? attachment.controller_id : null,
      ownerKnown: typeof attachment.owner_id === "string" && attachment.owner_id !== "",
      foreignControlled: foreign,
      // The badge names the owner of a foreign-controlled attachment; without the
      // stripe there is nothing to badge.
      ownerBadge: foreign ? attachment.owner_id : null,
    };
  }

  // The hover fan: every attachment as a card in a horizontal row, each card
  // exposing FAN_STEP_PX, the last one full width. The fan folds inward at the
  // viewport edges: it flips to the left when it would overflow on the right and
  // shifts back inside on the vertical axis. It can still end up outside when it
  // cannot be contained — the fan is larger than the viewport, or the anchor
  // card itself already sits (partly) outside it, so aligning with the anchor
  // keeps part of the fan beyond the edge. Both cases are reported through the
  // honesty fields below, never hidden.
  //
  // Honesty fields (position-based, review #1939): `fitsViewport` is true only
  // when the fan AS PLACED — final origin plus size — lies fully inside the
  // viewport; a fan smaller than the viewport does NOT fit when its anchor
  // hangs over an edge. `clampedX` / `clampedY` report that the axis needed
  // viewport attention: a flip, fold, shift or edge clamp moved the fan on
  // that axis, or the fan still overflows on that axis despite the adjustments
  // (the anchor-overflow case). A consumer may trust `fitsViewport` alone for
  // "fully visible"; the clamped flags explain why an axis was touched.
  function fanLayout(anchorX, anchorY, count, cardWidth, cardHeight, viewport) {
    const width = cardWidth + (count - 1) * FAN_STEP_PX;
    const height = cardHeight;
    const vw = viewport && typeof viewport.width === "number" ? viewport.width : 0;
    const vh = viewport && typeof viewport.height === "number" ? viewport.height : 0;
    let originX = anchorX;
    let direction = "right";
    let flipped = false;
    if (originX + width > vw) {
      // Fold inward: the fan's right edge aligns with the anchor card's right edge.
      direction = "left";
      originX = anchorX + cardWidth - width;
      flipped = originX !== anchorX;
    }
    let originY = anchorY;
    let foldedDown = false;
    if (originY < 0) {
      originY = 0;
      foldedDown = true;
    }
    let shiftedUp = false;
    if (originY + height > vh) {
      originY = vh - height;
      shiftedUp = true;
    }
    let edgedX = false;
    if (originX < 0) {
      originX = 0;
      edgedX = true;
    }
    let edgedY = false;
    if (originY < 0) {
      originY = 0;
      edgedY = true;
    }
    // After the adjustments both origins are >= 0, so an axis overflows exactly
    // when the placed fan's far edge passes the viewport's far edge.
    const overflowX = originX + width > vw;
    const overflowY = originY + height > vh;
    const clampedX = flipped || edgedX || overflowX;
    const clampedY = foldedDown || shiftedUp || edgedY || overflowY;
    const positions = [];
    for (let i = 0; i < count; i += 1) {
      positions.push({ x: originX + i * FAN_STEP_PX, y: originY });
    }
    return {
      originX,
      originY,
      width,
      height,
      direction,
      foldedDown,
      shiftedUp,
      clampedX,
      clampedY,
      fitsViewport: !overflowX && !overflowY,
      positions,
    };
  }

  // The full tuck model for one host permanent. Fail-closed: an unusable host
  // rectangle or no attachments yields the empty model, never a guessed layout.
  function attachmentTuckModel(host, attachments, viewport) {
    const entries = attachmentEntries(attachments);
    const empty = {
      hostId: host && typeof host.object_id === "string" ? host.object_id : null,
      total: 0,
      tucked: [],
      visibleNames: [],
      overflowCount: 0,
      chip: null,
      fan: null,
    };
    if (!validRect(host) || entries.length === 0) {
      empty.total = entries.length;
      return empty;
    }
    const total = entries.length;
    const described = entries.map(describeAttachment);
    const visibleCount = Math.min(VISIBLE_NAMES, total);
    // Up-and-left tuck: the first published attachment sits deepest; each card is
    // offset PEEK_PX further up and left than the card in front of it, so every
    // tucked card exposes exactly one PEEK_PX name strip at the top and the left.
    const tucked = described.slice(0, visibleCount).map((entry, i) => {
      const offset = -(visibleCount - i) * PEEK_PX;
      return {
        ...entry,
        x: host.x + offset,
        y: host.y + offset,
        offsetX: offset,
        offsetY: offset,
        peekPx: PEEK_PX,
      };
    });
    const overflowCount = total - visibleCount;
    const deepestX = host.x - visibleCount * PEEK_PX;
    const deepestY = host.y - visibleCount * PEEK_PX;
    const chip =
      overflowCount > 0
        ? { label: `+${overflowCount}`, count: overflowCount, x: deepestX, y: deepestY }
        : null;
    const fanGeom = fanLayout(
      deepestX,
      deepestY,
      total,
      host.width,
      host.height,
      viewport
    );
    const fan = {
      ...fanGeom,
      cards: described.map((entry, i) => ({
        ...entry,
        x: fanGeom.positions[i].x,
        y: fanGeom.positions[i].y,
      })),
    };
    delete fan.positions;
    return {
      hostId: typeof host.object_id === "string" ? host.object_id : null,
      total,
      tucked,
      visibleNames: tucked.map((t) => t.name),
      overflowCount,
      chip,
      fan,
    };
  }

  return {
    PEEK_PX,
    VISIBLE_NAMES,
    FAN_STEP_PX,
    isForeignControlled,
    attachmentTuckModel,
  };
})();
if (typeof globalThis !== "undefined") globalThis.StudioAttachUX = StudioAttachUX;
if (typeof module !== "undefined") module.exports = StudioAttachUX;
