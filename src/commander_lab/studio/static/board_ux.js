"use strict";
// Pure read-only UI projection helpers for the PLAY table, commander damage matrix,
// danger/casting states, ordered stack rail annotations, and Icon-Tile event log.
// Strictly visual projection of engine-published state: never computes game rules,
// legality, commander tax, or hidden information.

const StudioBoardUX = (() => {
  const MAX_SHORT_LOG_LEN = 68;
  const TRIGGER_COLLAPSE_THRESHOLD = 5;
  const CASTING_DECISION_CLASSES = new Set([
    "mana_payment",
    "pay_mana",
    "target",
    "mode",
    "announce_x",
    "target_amount",
    "replacement_effect",
  ]);

  function clampSeatCount(count) {
    const n = Number(count);
    if (!Number.isFinite(n) || n <= 1) return 1;
    return Math.max(2, Math.min(6, Math.trunc(n)));
  }

  function gridModeClass(seatCount, focusSeat) {
    const clamped = clampSeatCount(seatCount);
    const hasFocus =
      Number.isInteger(focusSeat) && focusSeat >= 0 && focusSeat < clamped;
    const classes = clamped === 1 ? ["one"] : [`seats-${clamped}`];
    if (hasFocus) classes.push("focus-mode");
    return classes;
  }

  // ---- MP-22 (#1947): passing-torch + arc seat geometry --------------------------------
  // Pure projections of engine-published frame values (active seat, lost flags, the seat
  // ring). These names are the shared seat-geometry vocabulary of the table: the torch
  // compass nodes, the arc roles (bay/wing/self) and the seat ring order are what later
  // overlays (e.g. the #1950 conflict arcs) anchor on. Nothing here computes a rule:
  // the "next seat" is the next still-alive seat in the observed turn direction, the
  // direction itself is read off observed active-seat transitions, never decided here.

  function sortedSeatList(players) {
    const seats = (Array.isArray(players) ? players : [])
      .map((p) => (p && Number.isInteger(p.seat) ? p.seat : null))
      .filter((s) => s !== null);
    return [...new Set(seats)].sort((a, b) => a - b);
  }

  function lostSeatSet(players) {
    return new Set(
      (Array.isArray(players) ? players : [])
        .filter((p) => p && p.lost && Number.isInteger(p.seat))
        .map((p) => p.seat)
    );
  }

  // Next seat still in the game when walking the seat ring from the active seat in
  // `direction` (+1 = clockwise seat order, -1 = reversed). Eliminated seats are
  // skipped; null when no other seat is alive (or the active seat is not published).
  function nextSeatInTurn(players, activeSeat, direction) {
    const seats = sortedSeatList(players);
    if (seats.length < 2 || !Number.isInteger(activeSeat)) return null;
    const idx = seats.indexOf(activeSeat);
    if (idx < 0) return null;
    const dir = direction === -1 ? -1 : 1;
    const lost = lostSeatSet(players);
    for (let step = 1; step < seats.length; step++) {
      const candidate = seats[(((idx + dir * step) % seats.length) + seats.length) % seats.length];
      if (!lost.has(candidate)) return candidate;
    }
    return null;
  }

  // Direction of an observed active-seat transition on the seat ring: +1 when the
  // shorter way around the ring runs clockwise, -1 counter-clockwise, null when the
  // step carries no direction information (same seat, exactly opposite seat, invalid).
  function inferTurnDirection(prevSeat, nextSeat, seatCount) {
    const n = Number(seatCount);
    if (!Number.isInteger(prevSeat) || !Number.isInteger(nextSeat) || prevSeat === nextSeat) return null;
    if (!Number.isFinite(n) || n < 2 || prevSeat < 0 || nextSeat < 0 || prevSeat >= n || nextSeat >= n) return null;
    const cw = (nextSeat - prevSeat + n) % n;
    const ccw = (prevSeat - nextSeat + n) % n;
    if (cw === ccw) return null;
    return cw < ccw ? 1 : -1;
  }

  // Turn-direction display info for a sequence of published active seats (frame
  // order, oldest first) and the seat the display is anchored on: the direction
  // the passing-torch display uses, and whether that direction was actually
  // observed in an active-seat transition. The most recent transition that
  // differs from the current seat decides; a transition to the exactly opposite
  // seat carries no direction (inferTurnDirection null), and with no transition
  // at all there is nothing observed either — in both cases the direction is
  // the clockwise display projection and `observed` is false, so the UI can
  // mark the projected next seat as projected. Display projection only — the
  // engine alone owns the real turn order.
  function turnDirectionInfo(activeSeats, currentSeat, seatCount) {
    if (!Number.isInteger(currentSeat)) return { direction: 1, observed: false };
    const seats = Array.isArray(activeSeats) ? activeSeats : [];
    for (let i = seats.length - 1; i >= 0; i--) {
      const prev = seats[i];
      if (Number.isInteger(prev) && prev !== currentSeat) {
        const dir = inferTurnDirection(prev, currentSeat, seatCount);
        return dir === null
          ? { direction: 1, observed: false }
          : { direction: dir, observed: true };
      }
    }
    return { direction: 1, observed: false };
  }

  const TORCH_VIEWBOX = 100;
  const TORCH_NODE_RADIUS = 38;
  const TORCH_ARC_RADIUS = 27;
  const TORCH_ARC_GAP_DEG = 8;

  function polarPoint(angleDeg, radius) {
    const angle = (angleDeg * Math.PI) / 180;
    return {
      x: Math.round((TORCH_VIEWBOX / 2 + radius * Math.cos(angle)) * 10) / 10,
      y: Math.round((TORCH_VIEWBOX / 2 + radius * Math.sin(angle)) * 10) / 10,
    };
  }

  // Compass position of the seat at ring position `ringIndex` (seat 0 at the top,
  // the ring running clockwise, matching clockwise turn order).
  function compassPoint(ringIndex, seatCount, radius) {
    const angle = -90 + (360 / seatCount) * ringIndex;
    return polarPoint(angle, typeof radius === "number" ? radius : TORCH_NODE_RADIUS);
  }

  // The passing-torch model for one frame: one compass node per seat (active / next /
  // out / idle), plus the arc path from the active node toward the next node in the
  // observed turn direction. Returns null without a published active seat.
  function torchModel(players, activeSeat, direction) {
    const seats = sortedSeatList(players);
    if (seats.length < 2 || !Number.isInteger(activeSeat) || !seats.includes(activeSeat)) return null;
    const dir = direction === -1 ? -1 : 1;
    const seatCount = seats.length;
    const nextSeat = nextSeatInTurn(players, activeSeat, dir);
    const lost = lostSeatSet(players);
    const nodes = seats.map((seat, ringIndex) => {
      const point = compassPoint(ringIndex, seatCount);
      const nodeState =
        seat === activeSeat ? "active" : seat === nextSeat ? "next" : lost.has(seat) ? "out" : "idle";
      return { seat, ringIndex, x: point.x, y: point.y, state: nodeState };
    });
    let arcPath = null;
    if (nextSeat !== null) {
      const stepDeg = 360 / seatCount;
      const fromIdx = seats.indexOf(activeSeat);
      const toIdx = seats.indexOf(nextSeat);
      const spanSteps = (((toIdx - fromIdx) * dir) % seatCount + seatCount) % seatCount;
      const spanDeg = spanSteps * stepDeg;
      const startAngle = -90 + fromIdx * stepDeg + dir * TORCH_ARC_GAP_DEG;
      const endAngle = -90 + toIdx * stepDeg - dir * TORCH_ARC_GAP_DEG;
      const start = polarPoint(startAngle, TORCH_ARC_RADIUS);
      const end = polarPoint(endAngle, TORCH_ARC_RADIUS);
      const largeArc = spanDeg - 2 * TORCH_ARC_GAP_DEG > 180 ? 1 : 0;
      const sweep = dir > 0 ? 1 : 0;
      arcPath = `M ${start.x} ${start.y} A ${TORCH_ARC_RADIUS} ${TORCH_ARC_RADIUS} 0 ${largeArc} ${sweep} ${end.x} ${end.y}`;
    }
    return { activeSeat, nextSeat, direction: dir, seatCount, nodes, arcPath };
  }

  const ARC_MAX_LIFT_PX = 28;

  // Horseshoe lift of a wing panel: the middle wing sits highest, the outer wings
  // drop by up to ARC_MAX_LIFT_PX (a shallow parabola over the wing row).
  function arcWingLiftPx(wingIndex, wingCount) {
    if (!Number.isInteger(wingIndex) || !Number.isInteger(wingCount) || wingCount <= 1) return 0;
    if (wingIndex < 0 || wingIndex >= wingCount) return 0;
    const t = wingIndex / (wingCount - 1);
    return Math.round(ARC_MAX_LIFT_PX * Math.pow(2 * t - 1, 2));
  }

  // Arc-focus layout: one seat in the central bay, the human seats on the near row,
  // every other seat a wing panel along the horseshoe arc. The bay is the focused
  // seat when one is chosen, else the active opponent, else the first non-human
  // seat. Pure role assignment; partie.js turns roles into classes and wing lift.
  function arcLayoutModel(players, opts) {
    const o = opts && typeof opts === "object" ? opts : {};
    if (!o.arcMode) return null;
    const seats = sortedSeatList(players);
    if (seats.length < 3) return null;
    const humanSeats = new Set(Array.isArray(o.humanSeats) ? o.humanSeats : []);
    let baySeat;
    if (Number.isInteger(o.focusSeat) && seats.includes(o.focusSeat)) {
      baySeat = o.focusSeat;
    } else if (Number.isInteger(o.activeSeat) && seats.includes(o.activeSeat) && !humanSeats.has(o.activeSeat)) {
      baySeat = o.activeSeat;
    } else {
      baySeat = seats.find((s) => !humanSeats.has(s)) ?? seats[0];
    }
    const wingSeats = seats.filter((s) => s !== baySeat && !humanSeats.has(s));
    const roles = {};
    for (const seat of seats) {
      if (seat === baySeat) {
        roles[seat] = { role: "bay", wingIndex: null, wingCount: wingSeats.length, liftPx: 0 };
      } else if (humanSeats.has(seat)) {
        roles[seat] = { role: "self", wingIndex: null, wingCount: wingSeats.length, liftPx: 0 };
      } else {
        const wingIndex = wingSeats.indexOf(seat);
        roles[seat] = {
          role: "wing",
          wingIndex,
          wingCount: wingSeats.length,
          liftPx: arcWingLiftPx(wingIndex, wingSeats.length),
        };
      }
    }
    return { baySeat, wingSeats, roles };
  }

  // Never render negative life values on eliminated seats (#1824).
  function lifeStatus(player) {
    const lost = Boolean(player && player.lost);
    const raw = player && typeof player.life === "number" && Number.isFinite(player.life) ? player.life : null;
    if (lost) {
      return {
        displayLife: 0,
        rawLife: raw,
        dangerLevel: "eliminated",
        eliminated: true,
      };
    }
    if (raw === null) {
      return {
        displayLife: "?",
        rawLife: null,
        dangerLevel: "unknown",
        eliminated: false,
      };
    }
    let dangerLevel = "ok";
    if (raw <= 5) dangerLevel = "critical";
    else if (raw <= 10) dangerLevel = "warn";
    return {
      displayLife: raw,
      rawLife: raw,
      dangerLevel,
      eliminated: false,
    };
  }

  function commanderDamageLevel(total) {
    const n = Number(total);
    if (!Number.isFinite(n) || n <= 0) return "none";
    if (n >= 21) return "lethal";
    if (n >= 15) return "warn";
    return "normal";
  }

  function formatSeatName(seat, seatNameFn) {
    if (typeof seatNameFn === "function") return seatNameFn(seat);
    return Number.isInteger(seat) ? `Seat ${seat + 1}` : "?";
  }

  // Pairwise engine-published commander damage (never summed across commanders, never derives tax).
  function buildCommanderMatrix(frame, seat, seatNameFn) {
    const commandersMap = frame && frame.commanders && typeof frame.commanders === "object"
      ? frame.commanders
      : null;
    if (!commandersMap) return null;
    const info = commandersMap[seat];
    if (!info || typeof info !== "object") return null;
    const owned = (Array.isArray(info.commanders) ? info.commanders : []).map((entry) => {
      const name = typeof entry.name === "string" && entry.name ? entry.name : "?";
      const casts = Number.isInteger(entry.casts) ? entry.casts : null;
      return {
        name,
        casts,
        castsLabel: casts === null ? "Casts unknown" : `${casts}× from the command zone`,
      };
    });
    const rows = (Array.isArray(info.received) ? info.received : [])
      .map((hit) => {
        const fromSeat = hit && Number.isInteger(hit.fromSeat) ? hit.fromSeat : null;
        const fromName = hit && typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?";
        const total = hit && Number.isFinite(hit.total) ? Number(hit.total) : 0;
        const level = commanderDamageLevel(total);
        const badgeText = level === "lethal" ? "☠ 21+ Lethal" : level === "warn" ? "⚠ 15+" : "";
        return {
          fromSeat,
          fromName,
          seatLabel: formatSeatName(fromSeat, seatNameFn),
          total,
          level,
          badgeText,
        };
      })
      .sort((a, b) => b.total - a.total || (a.fromSeat ?? 99) - (b.fromSeat ?? 99));
    return { owned, rows };
  }

  function stripMarkupText(raw) {
    return String(raw || "")
      .replace(/<[^>]*>/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function extractCardFromStackName(rawName, knownFacts) {
    const s = stripMarkupText(rawName);
    if (!s || s === "(verdeckt)" || s === "face down") return null;
    let candidate = s;
    const abilityMatch = /^(?:stack ability|Ability:?)\s*\((.+)\)$/i.exec(s);
    if (abilityMatch) {
      candidate = abilityMatch[1];
    } else if (/^Ability:\s*/i.test(s)) {
      candidate = s.replace(/^Ability:\s*/i, "");
    } else if (!/^stack ability/i.test(s)) {
      return candidate;
    }
    if (knownFacts && typeof knownFacts === "object") {
      if (Object.prototype.hasOwnProperty.call(knownFacts, candidate)) return candidate;
      let best = null;
      for (const name of Object.keys(knownFacts)) {
        if (!name || name === "(verdeckt)") continue;
        if (
          (candidate === name || candidate.startsWith(`${name}:`) || candidate.startsWith(`${name} —`) || candidate.startsWith(`${name} (`)) &&
          (!best || name.length > best.length)
        ) {
          best = name;
        }
      }
      if (best) return best;
    }
    const colonIdx = candidate.indexOf(":");
    if (colonIdx > 0) {
      const head = candidate.slice(0, colonIdx).trim();
      if (head && head.length <= 64) return head;
    }
    return candidate.length <= 64 ? candidate : null;
  }

  // Identifies which seat is currently casting or owns the resolving stack top.
  function detectCastingSeat(frame, pendingDecision) {
    if (!frame || typeof frame !== "object") return null;
    const ps = pendingDecision && pendingDecision.pilot_state && typeof pendingDecision.pilot_state === "object"
      ? pendingDecision.pilot_state
      : null;
    const stackList = Array.isArray(frame.stack) ? frame.stack : [];
    const psStack = ps && Array.isArray(ps.stack) ? ps.stack : [];
    if (psStack.length > 0 || stackList.length > 0) {
      const topObj = psStack[0] && typeof psStack[0] === "object" ? psStack[0] : null;
      let controllerSeat = null;
      if (topObj && topObj.controller_id && Array.isArray(ps.players)) {
        const match = ps.players.find((p) => p && p.player_id === topObj.controller_id);
        if (match && Number.isInteger(match.seat)) controllerSeat = match.seat;
      }
      if (controllerSeat === null && Array.isArray(frame.stack_controllers) && Number.isInteger(frame.stack_controllers[0])) {
        controllerSeat = frame.stack_controllers[0];
      }
      const rawTopName = topObj
        ? (topObj.face_down ? "(verdeckt)" : topObj.name || "")
        : (stackList[0] || "");
      const cleanTop = rawTopName === "(verdeckt)" ? "Face-down spell" : stripMarkupText(rawTopName);
      if (controllerSeat !== null) {
        return {
          seat: controllerSeat,
          kind: "stack",
          sourceName: cleanTop || "Spell/ability",
          label: cleanTop ? `✨ Casting: ${cleanTop}` : "✨ On the stack",
        };
      }
    }
    const activeDecision = pendingDecision && typeof pendingDecision === "object" ? pendingDecision : null;
    const decClass = activeDecision ? activeDecision.decision_class : frame.decision_class;
    const actorSeat = activeDecision && Number.isInteger(activeDecision.seat)
      ? activeDecision.seat
      : (Number.isInteger(frame.seat) ? frame.seat : null);
    if (actorSeat !== null && CASTING_DECISION_CLASSES.has(decClass)) {
      const src = frame.source && frame.source !== "(verdeckt)" ? stripMarkupText(frame.source) : "";
      return {
        seat: actorSeat,
        kind: "casting",
        sourceName: src || null,
        label: src ? `✨ Casting: ${src}` : "✨ Casting now",
      };
    }
    return null;
  }

  function annotateStackRail(rail, knownFacts) {
    const items = Array.isArray(rail) ? rail : [];
    return items.map((item, idx) => {
      const orderNumber = idx + 1;
      const orderLabel = idx === 0 ? "#1 · resolves first" : `#${orderNumber}`;
      const kindLabel = item.faceDown ? "Face down" : item.isAbility ? "Ability" : "Spell";
      const targetSummary =
        item.targetsPublished && Array.isArray(item.targets) && item.targets.length
          ? item.targets.join(", ")
          : "no target published";
      let zoomCardName = null;
      if (!item.faceDown) {
        if (!item.isAbility && item.name) {
          zoomCardName = extractCardFromStackName(item.name, knownFacts) || item.name;
        } else if (item.isAbility) {
          zoomCardName = extractCardFromStackName(item.name || item.displayName, knownFacts);
        }
      }
      return Object.assign({}, item, {
        orderNumber,
        orderLabel,
        kindLabel,
        targetSummary,
        zoomCardName,
      });
    });
  }

  function shortenRuleProse(raw) {
    let s = stripMarkupText(raw);
    if (!s) return "";
    // Remove verbose parenthetical reminder text
    s = s.replace(/\([^()]{20,}\)/g, "").replace(/\s+/g, " ").trim();
    // Collapse "Card — Ability prose..." or "Auslöser: Card: Ability prose..." into concise action
    const abilityMatch = /^(?:Ability:|Trigger:|stack ability)\s*\(?([^:()]+):/i.exec(s);
    if (abilityMatch) {
      return `Trigger: ${abilityMatch[1].trim()}`;
    }
    const dashParts = s.split(" — ");
    if (dashParts.length >= 2 && dashParts[1].length > 26) {
      s = `${dashParts[0].trim()} — ${dashParts[1].split(/[.;:]/)[0].trim()}`;
    }
    const colonIdx = s.indexOf(": ");
    if (colonIdx > 0 && colonIdx < 36 && s.length > MAX_SHORT_LOG_LEN) {
      const tail = s.slice(colonIdx + 2);
      if (tail.length > 36) {
        s = `${s.slice(0, colonIdx)}: ${tail.split(/[.;]/)[0].trim()}`;
      }
    }
    if (s.length > MAX_SHORT_LOG_LEN) {
      s = `${s.slice(0, MAX_SHORT_LOG_LEN - 1).trim()}…`;
    }
    return s;
  }

  function findKnownCardInText(text, knownFacts) {
    if (!text || !knownFacts || typeof knownFacts !== "object") return null;
    let best = null;
    for (const name of Object.keys(knownFacts)) {
      if (!name || name.length < 2 || name === "(verdeckt)") continue;
      if (text.includes(name) && (!best || name.length > best.length)) best = name;
    }
    return best;
  }

  function classifyLogEntry(frame, ansText, knownFacts) {
    const f = frame && typeof frame === "object" ? frame : {};
    const decClass = String(f.decision_class || "");
    const rawText = stripMarkupText(ansText || "");
    const privateHidden = Boolean(f.private_selection) || rawText.includes("(verdeckt)") || rawText.includes("in secret");
    let sourceCard = null;
    if (!privateHidden && f.source && f.source !== "(verdeckt)") {
      sourceCard = extractCardFromStackName(String(f.source), knownFacts);
    }
    if (!sourceCard && !privateHidden && Array.isArray(f.chosen) && f.chosen.length) {
      for (const ch of f.chosen) {
        const s = String(ch || "");
        const head = s.includes(" — ") ? s.split(" — ")[0].trim() : "";
        if (head && knownFacts && Object.prototype.hasOwnProperty.call(knownFacts, head)) {
          sourceCard = head;
          break;
        }
        const matched = findKnownCardInText(s, knownFacts);
        if (matched) {
          sourceCard = matched;
          break;
        }
      }
    }
    if (!sourceCard && !privateHidden) {
      sourceCard = findKnownCardInText(rawText, knownFacts);
    }

    const lower = rawText.toLowerCase();
    const isTrigger =
      decClass === "trigger_order" ||
      lower.includes("trigger") ||
      lower.includes("triggered") ||
      lower.includes("stack ability") ||
      (f.source && /^stack ability/i.test(String(f.source)));

    let icon = "📋";
    let kind = "action";
    if (isTrigger) {
      icon = "⚡";
      kind = "trigger";
    } else if (lower.includes("play land") || lower.startsWith("play ") && !lower.includes("spell")) {
      icon = "🌱";
      kind = "land";
    } else if (lower.includes("cast spell") || lower.startsWith("cast ")) {
      icon = "✨";
      kind = "cast";
    } else if (decClass === "declare_attacker" || lower.includes("attacks ") || lower.includes("does not attack")) {
      icon = "⚔️";
      kind = "attack";
    } else if (decClass === "declare_blocker" || lower.includes("blocks") || lower.includes("does not block")) {
      icon = "🛡️";
      kind = "block";
    } else if (decClass === "target" || decClass === "target_amount" || lower.startsWith("target")) {
      icon = "🎯";
      kind = "target";
    } else if (decClass === "mana_payment" || lower.includes("mana")) {
      icon = "💎";
      kind = "mana";
    } else if (decClass === "mulligan") {
      icon = "🃏";
      kind = "mulligan";
    } else if (decClass === "choose_use" || decClass === "mode" || decClass === "choice") {
      icon = "❓";
      kind = "choice";
    }

    const shortText = shortenRuleProse(rawText) || rawText;
    const hasExtraDetail = rawText.length > shortText.length + 2 || (f.prompt && stripMarkupText(f.prompt).length > 0 && !rawText.includes(stripMarkupText(f.prompt)));
    const collapseTarget = sourceCard || shortText;
    const collapseKey =
      kind === "trigger" || (kind === "mana" && decClass === "mana_payment")
        ? `s${f.seat ?? "?"}|${kind}|${collapseTarget.toLowerCase()}`
        : null;

    return {
      icon,
      kind,
      shortText,
      fullText: rawText,
      promptText: f.prompt ? stripMarkupText(f.prompt) : "",
      hasExtraDetail,
      cardName: sourceCard,
      collapseKey,
      collapseTitle: kind === "trigger"
        ? `Trigger: ${sourceCard || shortText.replace(/^Trigger:\s*/i, "")}`
        : shortText,
    };
  }

  return {
    TRIGGER_COLLAPSE_THRESHOLD,
    gridModeClass,
    nextSeatInTurn,
    inferTurnDirection,
    turnDirectionInfo,
    compassPoint,
    torchModel,
    arcWingLiftPx,
    arcLayoutModel,
    lifeStatus,
    commanderDamageLevel,
    buildCommanderMatrix,
    extractCardFromStackName,
    detectCastingSeat,
    annotateStackRail,
    shortenRuleProse,
    classifyLogEntry,
  };
})();
