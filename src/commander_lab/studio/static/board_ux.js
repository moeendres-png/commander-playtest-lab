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

  // ---- MP-22 (#1947): passing-torch seat geometry --------------------------------
  // Pure projections of engine-published frame values (active seat, lost flags, the seat
  // ring). The torch compass nodes and the seat ring order are the shared seat-geometry
  // vocabulary later overlays (e.g. the #1950 conflict arcs) anchor on. Nothing here computes
  // a rule: the "next seat" is a display projection (the next still-alive seat in the
  // clockwise or, when corroborated, the observed direction); the engine owns the turn order.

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

  // Direction credited to one active-seat step: +1 / -1 only when the two seats are ADJACENT on the
  // ring of seats still in the game at that frame (eliminated seats are skipped), null otherwise
  // (a jump over a live seat, an eliminated seat on either end, or only two seats left, where both
  // directions look the same). Extra turns and skipped turns therefore carry no direction.
  function stepDirection(prevSeat, nextSeat, seatCount, lostSeats) {
    const n = Number(seatCount);
    if (!Number.isInteger(prevSeat) || !Number.isInteger(nextSeat) || prevSeat === nextSeat) return null;
    if (!Number.isFinite(n) || n < 3) return null;
    const lost = new Set(Array.isArray(lostSeats) ? lostSeats : []);
    const alive = [];
    for (let seat = 0; seat < n; seat++) if (!lost.has(seat)) alive.push(seat);
    const from = alive.indexOf(prevSeat);
    const to = alive.indexOf(nextSeat);
    if (from < 0 || to < 0 || alive.length < 3) return null;
    if ((from + 1) % alive.length === to) return 1;
    if ((from - 1 + alive.length) % alive.length === to) return -1;
    return null;
  }

  // Turn-direction display info from the published active seats, oldest first (a plain seat number,
  // or {seat, lost: [seats out of the game at that frame]}), ending at the current seat. A direction
  // counts as observed only when the TWO most recent seat changes are both adjacent steps in the same
  // direction on the ring of seats still in the game; one step, a jump, an extra turn or an
  // eliminated seat in between leaves it a clockwise projection (observed: false). Even when observed
  // the next seat stays a display projection: the engine alone owns the real turn order.
  function turnDirectionInfo(history, currentSeat, seatCount) {
    const fallback = { direction: 1, observed: false };
    if (!Number.isInteger(currentSeat)) return fallback;
    const entries = (Array.isArray(history) ? history : [])
      .map((e) => (e && typeof e === "object" ? { seat: e.seat, lost: e.lost } : { seat: e, lost: [] }))
      .filter((e) => Number.isInteger(e.seat));
    const steps = [];
    for (let i = 1; i < entries.length; i++) {
      if (entries[i].seat !== entries[i - 1].seat) {
        steps.push(stepDirection(entries[i - 1].seat, entries[i].seat, seatCount, entries[i].lost));
      }
    }
    if (!entries.length || entries[entries.length - 1].seat !== currentSeat || steps.length < 2) return fallback;
    const [before, last] = steps.slice(-2);
    return last !== null && before === last ? { direction: last, observed: true } : fallback;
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

  // ---- MP-17 (#1942): table contraction on elimination --------------------------------
  // Pure projections of the engine-published lost flags in a frame: the table grid
  // contracts to the seats still in the game, an eliminated seat's panel becomes a
  // slim memorial plaque, and at two survivors the table is the final duel.
  // What this layer must never produce: the A-22 stamp data. Placement (including
  // ties), the engine's loss reason and the causer are NOT published by the bridge
  // (#1905), so the plaque names all three as unknown — a placement is never
  // derived from the observed elimination order, and no rule is computed here.

  // The contraction state of one frame: which seats are still in the game and
  // which are out, in clockwise seat order (the seat ring never reorders).
  function tableContractionModel(players) {
    const list = Array.isArray(players) ? players : [];
    const seats = sortedSeatList(list);
    const lost = new Set(
      list.filter((p) => p && p.lost && Number.isInteger(p.seat)).map((p) => p.seat)
    );
    const aliveSeats = seats.filter((s) => !lost.has(s));
    const lostSeats = seats.filter((s) => lost.has(s));
    return {
      seats,
      aliveSeats,
      lostSeats,
      total: seats.length,
      survivors: aliveSeats.length,
      contracted: lostSeats.length > 0,
      // the final duel needs an ELIMINATION: a game that starts with two seats is no duel
      duel: lostSeats.length > 0 && aliveSeats.length === 2,
    };
  }

  // Grid classes for a contraction model: the base grid keeps following the TOTAL seat count (every
  // seat stays a grid cell, a plaque included, so the table never needs more rows than before), plus
  // the contraction/duel markers. A focus seat is a seat number, so it is validated against the
  // SURVIVING seats: a focus on an eliminated seat (a plaque, not a board) must not switch the table.
  function contractionGridClasses(model, focusSeat) {
    const m = model && typeof model === "object" ? model : tableContractionModel([]);
    const classes = gridModeClass(m.total, null);
    if (Number.isInteger(focusSeat) && Array.isArray(m.aliveSeats) && m.aliveSeats.includes(focusSeat)) {
      classes.push("focus-mode");
    }
    if (m.contracted) classes.push("contracted");
    if (m.duel) classes.push("duel");
    return classes;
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

  // The first frame after fromIndex that publishes an elimination no frame up
  // to it published: a seat whose lost flag flips between frame i-1 and frame
  // i. A seat already lost at fromIndex does not count — its flip lies in the
  // past — and a seat that only appears mid-stream with lost already set has
  // no published flip either. Pure projection of the recorded frames (the
  // director-mode halt, #1953); the caller decides what holding there means.
  function nextKnockoutIndex(frames, fromIndex) {
    const list = Array.isArray(frames) ? frames : [];
    const start = Number.isInteger(fromIndex) ? fromIndex : 0;
    const lostBefore = new Set();
    const playersAt = (i) => {
      const frame = list[i];
      return frame && Array.isArray(frame.players) ? frame.players : [];
    };
    for (let i = 0; i <= Math.min(start, list.length - 1); i += 1) {
      for (const player of playersAt(i)) {
        if (player && player.lost) lostBefore.add(player.seat);
      }
    }
    for (let i = Math.max(1, start + 1); i < list.length; i += 1) {
      const flipped = [];
      for (const player of playersAt(i)) {
        if (!player || !player.lost || lostBefore.has(player.seat)) continue;
        const wasIn = playersAt(i - 1).some((p) => p && p.seat === player.seat);
        if (wasIn) flipped.push(player.seat);
      }
      if (flipped.length) {
        flipped.sort((a, b) => a - b);
        const frame = list[i];
        return {
          index: i,
          seats: flipped,
          turn: frame && Number.isInteger(frame.turn) ? frame.turn : null,
        };
      }
      for (const player of playersAt(i)) {
        if (player && player.lost) lostBefore.add(player.seat);
      }
    }
    return null;
  }

  // Life totals over the recorded frames, per seat, exactly as the table
  // shows them (lifeStatus: an eliminated seat reads 0). A frame that
  // publishes no life for a seat leaves a gap — no interpolation, no
  // smoothing: one point per published value, in frame order.
  function lifeHistorySeries(frames) {
    const list = Array.isArray(frames) ? frames : [];
    const bySeat = new Map();
    for (let i = 0; i < list.length; i += 1) {
      const frame = list[i];
      const players = frame && Array.isArray(frame.players) ? frame.players : [];
      for (const player of players) {
        if (!player || !Number.isInteger(player.seat)) continue;
        if (!bySeat.has(player.seat)) {
          bySeat.set(player.seat, { seat: player.seat, points: [], currentLife: null, lost: false });
        }
        const entry = bySeat.get(player.seat);
        const status = lifeStatus(player);
        if (typeof status.displayLife === "number") {
          entry.points.push({
            index: i,
            turn: frame && Number.isInteger(frame.turn) ? frame.turn : null,
            life: status.displayLife,
          });
          entry.currentLife = status.displayLife;
        }
        if (player.lost) entry.lost = true;
      }
    }
    return [...bySeat.values()].sort((a, b) => a.seat - b.seat);
  }

  // What the recorded frames publish about one seat's own elimination: the
  // frame and turn of its first lost flag, the life the table showed just
  // before it, and the first life it ever showed. The placement and the
  // engine's loss reason are not in the frames (bridge audit #1933, A-22 /
  // #1905) and are never derived here — no order-based placement either.
  function seatEliminationInfo(frames, seat) {
    const list = Array.isArray(frames) ? frames : [];
    if (!Number.isInteger(seat)) return null;
    let startLife = null;
    let lifeBefore = null;
    for (let i = 0; i < list.length; i += 1) {
      const frame = list[i];
      const players = frame && Array.isArray(frame.players) ? frame.players : [];
      const player = players.find((p) => p && p.seat === seat);
      if (!player) continue;
      if (player.lost) {
        return {
          seat,
          index: i,
          turn: frame && Number.isInteger(frame.turn) ? frame.turn : null,
          startLife,
          lifeBefore,
        };
      }
      const status = lifeStatus(player);
      if (typeof status.displayLife === "number") {
        if (startLife === null) startLife = status.displayLife;
        lifeBefore = status.displayLife;
      }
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

  // ---- Scale Theatre (MP-27, #1952) ---------------------------------------------------
  // Pure projections of engine-published frame values only: stack counts come from the
  // exact-state aggregation (grouped()), stack depth/controllers from the published rail,
  // commander casts from frame.commanders, life totals from frame.players. No rules state
  // is derived here; in particular the commander tax is NOT computed (the engine publishes
  // no tax and the page does not derive it — the milestone plaque shows the published cast
  // count with notches, in the issue's colour steps at the 6/8 cast-count thresholds).

  // Weight class of one aggregated stack tile: 2-4 pill, 5-14 bronze, 15-39 banner, 40+ swarm.
  function stackWeight(count) {
    const n = Number(count);
    if (!Number.isInteger(n) || n < 2) return null;
    if (n <= 4) return { tier: 1, className: "scale-w1" };
    if (n <= 14) return { tier: 2, className: "scale-w2" };
    if (n <= 39) return { tier: 3, className: "scale-w3" };
    return { tier: 4, className: "scale-w4" };
  }

  // Summed power/toughness of an aggregated creature stack, from the published per-card
  // values only; null for non-creatures or unpublished values. Creature-ness comes from the
  // published type line (front face), the same test the pre-commit guard uses: power and
  // toughness cannot testify, the bridge publishes 0/0 for lands, Treasure and Clue too. A
  // face-down card has no published type: it is never guessed.
  function stackSumPT(card, count, typeLine) {
    if (!card || !Number.isInteger(count) || count < 2) return null;
    const front = typeof typeLine === "string" ? typeLine.split("//")[0] : "";
    if (!/\bCreature\b/.test(front)) return null;
    if (!Number.isInteger(card.power) || !Number.isInteger(card.toughness)) return null;
    return `Σ ${card.power * count}/${card.toughness * count}`;
  }

  // The mega-hit shockwave ring for one seat panel (its client rect: left, top, width, height):
  // centre and the largest radius that keeps the ring, with its stroke (at most 4 px, half of
  // it outside the path) and a 1 px margin, inside the panel. null without a usable rect.
  function shockwaveRing(rect) {
    if (!rect || !(rect.width > 0) || !(rect.height > 0)) return null;
    return {
      cx: rect.left + rect.width / 2,
      cy: rect.top + rect.height / 2,
      maxR: Math.max(1, Math.min(rect.width, rect.height) / 2 - 3),
    };
  }

  // STACK WAR: published stack depth >= 4 with objects from >= 2 distinct seats.
  // The resolution ladder is capped at 5 steps.
  function stackWarState(rail) {
    const items = Array.isArray(rail) ? rail : [];
    const seats = new Set();
    for (const item of items) {
      if (item && Number.isInteger(item.controllerSeat)) seats.add(item.controllerSeat);
    }
    const depth = items.length;
    return {
      active: depth >= 4 && seats.size >= 2,
      depth,
      seatCount: seats.size,
      ladder: Math.min(depth, 5),
    };
  }

  // Commander milestone plaque: from 3 casts amber, from 4 casts crimson-gold
  // (the milestone thresholds of issue #1952); notches = the published cast
  // count. No tax amount is computed or shown — the engine does not publish
  // one and the commander tax stays unknown (#1169 doctrine).
  function commanderMilestonePlaque(casts) {
    if (!Number.isInteger(casts) || casts < 3) return null;
    return { level: casts >= 4 ? "crimson" : "amber", notches: casts };
  }

  // Fortress line for very high life totals: shown from 80 life, full at 200;
  // the width between the two anchors is logarithmic, never linear.
  function fortressLine(life) {
    if (typeof life !== "number" || !Number.isFinite(life) || life < 80) return null;
    if (life >= 200) return { tier: 2, widthPct: 100 };
    const pct = 10 + (90 * (Math.log(life) - Math.log(80))) / (Math.log(200) - Math.log(80));
    return { tier: 1, widthPct: Math.max(10, Math.min(100, Math.round(pct))) };
  }

  // Mega-hit detection between two consecutive published frames: a seat lost >= 15 life
  // (display values, eliminated seats clamp at 0 like the event log) or gained >= 10
  // permanents on the battlefield. Pure snapshot difference of published values.
  function detectMegaHit(beforePlayers, afterPlayers) {
    const before = new Map(
      (Array.isArray(beforePlayers) ? beforePlayers : []).map((p) => [p && p.seat, p]),
    );
    const hits = [];
    for (const player of Array.isArray(afterPlayers) ? afterPlayers : []) {
      if (!player || !before.has(player.seat)) continue;
      const old = before.get(player.seat);
      if (typeof old.life === "number" && typeof player.life === "number") {
        const shownOld = old.lost && old.life < 0 ? 0 : old.life;
        const shownNew = player.lost && player.life < 0 ? 0 : player.life;
        if (shownOld - shownNew >= 15) {
          hits.push({ seat: player.seat, kind: "damage", amount: shownOld - shownNew });
        }
      }
      const oldBf = Array.isArray(old.battlefield) ? old.battlefield.length : null;
      const newBf = Array.isArray(player.battlefield) ? player.battlefield.length : null;
      if (oldBf !== null && newBf !== null && newBf - oldBf >= 10) {
        hits.push({ seat: player.seat, kind: "permanents", amount: newBf - oldBf });
      }
    }
    return hits;
  }

  // ---- MP-23 (#1948): AI-seat playmat identity + public style tags -------------------------
  // Everything here is a projection of engine-published frame values only: the commander a
  // seat owns, the lands on its battlefield and the commander damage its commanders dealt
  // (commander_status, audit #1933 Q9). Total damage per seat is not published, so no tag
  // claims it; nothing about a pilot's intent or plan is derived or invented.

  // The MP-23 identity block (playmat, emblem, style tags) is for AI seats only. The game
  // header names each seat's pilot; a seat is an AI seat when that name is a non-empty
  // string other than the human marker "Mensch". A pilot the header does not name
  // (missing, empty or not a string) is not an AI seat — never a guess.
  function isAiSeatPilot(pilot) {
    return typeof pilot === "string" && pilot !== "" && pilot !== "Mensch";
  }

  // Geometric seat emblems: identity by shape, never by colour alone (colour-blind safe).
  // PLAY seats are 0..5; the list runs to 8 so every seat the table can show has a shape.
  const SEAT_EMBLEM_SHAPES = [
    "circle",
    "triangle",
    "square",
    "diamond",
    "pentagon",
    "hexagon",
    "cross",
    "octagon",
  ];

  function seatEmblem(seat) {
    if (!Number.isInteger(seat) || seat < 0) return null;
    const shape = SEAT_EMBLEM_SHAPES[seat % SEAT_EMBLEM_SHAPES.length];
    return { shape, label: `Seat ${seat + 1} emblem: ${shape}` };
  }

  // First usable commander name for the playmat art: skips hidden/placeholder entries.
  // Candidates are tried in the caller's order (header deck commanders, frame commanders,
  // command-zone names); returns null when no public name exists.
  function playmatArtName(candidates) {
    for (const name of Array.isArray(candidates) ? candidates : []) {
      if (typeof name === "string" && name && name !== "(verdeckt)" && name !== "?") return name;
    }
    return null;
  }

  // Commander damage each seat DEALT, totalled over its commanders and targets from the
  // engine-published received rows (frame.commanders, built from commander_status).
  // This is an attack-volume descriptor for the style tag only: lethal commander damage is
  // tracked per single commander on the receiving side (the commander damage matrix) and is never
  // summed there; nothing here feeds a rules or lethal statement.
  // Returns null when the frame publishes no commander data at all (unknown, not zero).
  function commanderDamageDealtBySeat(frame) {
    const map = frame && frame.commanders && typeof frame.commanders === "object"
      ? frame.commanders
      : null;
    if (!map) return null;
    const dealt = {};
    for (const info of Object.values(map)) {
      const received = info && Array.isArray(info.received) ? info.received : [];
      for (const hit of received) {
        if (hit && Number.isInteger(hit.fromSeat) && Number.isFinite(hit.total)) {
          dealt[hit.fromSeat] = (dealt[hit.fromSeat] || 0) + Number(hit.total);
        }
      }
    }
    return dealt;
  }

  const STYLE_TAG_MIN_TURN = 3;
  const STYLE_TAG_RAMP_MIN_LANDS = 5;
  const STYLE_TAG_AGGRESSOR_MIN_DAMAGE = 7;

  // The seat that alone holds the highest value, or null on a tie / no values:
  // a style tag names what a seat leads the table in; a tie leads nowhere.
  function uniqueLeaderSeat(values) {
    let leader = null;
    let best = null;
    let tied = false;
    for (const [seat, value] of values) {
      if (best === null || value > best) {
        leader = seat;
        best = value;
        tied = false;
      } else if (value === best) {
        tied = true;
      }
    }
    return tied ? null : leader;
  }

  // Up to two style tags for one seat, from turn 3 on, purely from public counters:
  // "Most lands" for the unique land leader (>= 5 lands), "Most commander damage" for the
  // unique leader in commander damage dealt (>= 7). Facts only: no tag names an intent, a plan
  // or a personality (#1977 item 15). isLandFn(name) is the caller's battlefield land test
  // (the page's fact-based isLand); without it the land counter is unknown and no lands tag
  // is shown. Unknown inputs yield fewer tags, never guessed ones.
  function seatStyleTags(frame, seat, isLandFn) {
    if (!frame || !Number.isInteger(seat)) return [];
    if (!Number.isInteger(frame.turn) || frame.turn < STYLE_TAG_MIN_TURN) return [];
    const players = (Array.isArray(frame.players) ? frame.players : [])
      .filter((p) => p && Number.isInteger(p.seat));
    if (!players.some((p) => p.seat === seat)) return [];
    const tags = [];
    // isLandFn(name) is three-state: true (a land), false (known not a land), null/undefined
    // (the card facts are not loaded: unknown). A face-down permanent has no land type (CR 708.2a)
    // and is never counted. One unknown face-up card anywhere on the table makes every count
    // uncertain, so no lands tag is shown then (never a guessed leader).
    if (typeof isLandFn === "function") {
      let unknown = false;
      const landCounts = players.map((p) => {
        let lands = 0;
        for (const card of Array.isArray(p.battlefield) ? p.battlefield : []) {
          if (!card || card.face_down === true || card.name === "(verdeckt)") continue;
          const verdict = isLandFn(card.name);
          if (verdict === true) lands += 1;
          else if (verdict !== false) unknown = true;
        }
        return [p.seat, lands];
      });
      const mine = landCounts.find(([s]) => s === seat)[1];
      if (!unknown && uniqueLeaderSeat(landCounts) === seat && mine >= STYLE_TAG_RAMP_MIN_LANDS) {
        tags.push({
          kind: "most-lands",
          value: mine,
          label: `Most lands: ${mine}`,
          short: `Lands ${mine}`,
          title: "Public counter: face-up lands on this seat's battlefield, from printed card types (type-changing effects are not seen) — the most at the table",
        });
      }
    }
    const dealt = commanderDamageDealtBySeat(frame);
    if (dealt) {
      const dealtRows = players.map((p) => [p.seat, dealt[p.seat] || 0]);
      const mine = dealt[seat] || 0;
      if (uniqueLeaderSeat(dealtRows) === seat && mine >= STYLE_TAG_AGGRESSOR_MIN_DAMAGE) {
        tags.push({
          kind: "most-commander-damage",
          value: mine,
          label: `Most commander damage: ${mine}`,
          short: `Dmg ${mine}`,
          title: "Public counter, as published by the engine: commander damage this seat's commanders have dealt, the most at the table",
        });
      }
    }
    return tags;
  }

  return {
    TRIGGER_COLLAPSE_THRESHOLD,
    gridModeClass,
    tableContractionModel,
    contractionGridClasses,
    sortedSeatList,
    nextSeatInTurn,
    turnDirectionInfo,
    compassPoint,
    torchModel,
    lifeStatus,
    extractCardFromStackName,
    detectCastingSeat,
    annotateStackRail,
    shortenRuleProse,
    classifyLogEntry,
    nextKnockoutIndex,
    lifeHistorySeries,
    seatEliminationInfo,
    stackWeight,
    stackSumPT,
    shockwaveRing,
    stackWarState,
    commanderMilestonePlaque,
    fortressLine,
    detectMegaHit,
    isAiSeatPilot,
    seatEmblem,
    playmatArtName,
    commanderDamageDealtBySeat,
    seatStyleTags,
  };
})();
