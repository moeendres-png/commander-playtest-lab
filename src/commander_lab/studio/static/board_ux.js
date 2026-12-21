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

  function formatSeatName(seat, seatNameFn) {
    if (typeof seatNameFn === "function") return seatNameFn(seat);
    return Number.isInteger(seat) ? `Seat ${seat + 1}` : "?";
  }

  // MP-24 (#1949): public threat telemetry over engine-published frame values only.
  // Published dimensions: board power (sum of the published effective power of the
  // permanents the board itself classifies as creatures), hand size (the published
  // count only, never card identities), and nonland permanents (the board's own land
  // separation). The fourth report dimension, mana open/total, would need the colours
  // a seat can produce; those are never serialised per land (Bridge-Schema-Audit #1933
  // Q7: ManaOptions stay JVM-internal), so the dimension is reported as null (unknown)
  // and is never estimated from lands, the floating mana pool, or card text.
  // Leadership = the sole highest value among seats still in the game (a tie at the top
  // is not a clear lead), and it counts only when at least one other seat still in the
  // game has a known value in the same dimension: a seat whose value is the only one
  // published (e.g. the sole published hand count, even 0) leads nothing by default.
  // The leader wreath needs a clear lead in at least two of the
  // published dimensions from turn 4 on; it marks a board & resource lead only, never
  // a win chance (the combo blind spot is deliberate, per the package definition).
  const THREAT_DIMENSIONS = [
    { key: "boardPower", label: "Board power" },
    { key: "handCount", label: "Hand cards" },
    { key: "nonlandPermanents", label: "Nonland permanents" },
  ];
  const THREAT_WREATH_FROM_TURN = 4;
  const THREAT_WREATH_MIN_DIMENSIONS = 2;

  function buildThreatBoard(frame, options) {
    const opts = options && typeof options === "object" ? options : {};
    const seatNameFn = typeof opts.seatNameFn === "function" ? opts.seatNameFn : null;
    const isLandName = typeof opts.isLandName === "function" ? opts.isLandName : () => false;
    const isCreatureCard = typeof opts.isCreatureCard === "function" ? opts.isCreatureCard : () => false;
    const players = frame && Array.isArray(frame.players) ? frame.players : [];
    const turn = frame && Number.isInteger(frame.turn) ? frame.turn : null;
    const rows = players.map((player, index) => {
      const p = player && typeof player === "object" ? player : {};
      const seat = Number.isInteger(p.seat) ? p.seat : index;
      const battlefield = Array.isArray(p.battlefield) ? p.battlefield : [];
      let boardPower = 0;
      let nonlandPermanents = 0;
      for (const card of battlefield) {
        if (!card || typeof card !== "object") continue;
        if (!isLandName(card.name)) nonlandPermanents += 1;
        if (isCreatureCard(card.name, card)) {
          const power = Number(card.power);
          if (Number.isFinite(power)) boardPower += power;
        }
      }
      const handCount = Number.isInteger(p.hand_count)
        ? p.hand_count
        : (Array.isArray(p.hand) ? p.hand.length : null);
      return {
        seat,
        seatLabel: formatSeatName(seat, seatNameFn),
        lost: Boolean(p.lost),
        values: { boardPower, handCount, nonlandPermanents, mana: null },
        leadsDimensions: [],
        wreath: false,
      };
    });
    const maxima = {};
    for (const dim of THREAT_DIMENSIONS) {
      maxima[dim.key] = rows.reduce((max, row) => {
        const v = row.values[dim.key];
        return typeof v === "number" && v > max ? v : max;
      }, 0);
    }
    const leaders = {};
    for (const dim of THREAT_DIMENSIONS) {
      let bestSeat = null;
      let bestValue = null;
      let tied = false;
      let knownCount = 0;
      for (const row of rows) {
        if (row.lost) continue;
        const v = row.values[dim.key];
        if (typeof v !== "number") continue;
        knownCount += 1;
        if (bestValue === null || v > bestValue) {
          bestValue = v;
          bestSeat = row.seat;
          tied = false;
        } else if (v === bestValue) {
          tied = true;
        }
      }
      // A lead needs a comparison: with fewer than two known values among the
      // seats still in the game there is nobody to lead against.
      leaders[dim.key] = bestSeat !== null && !tied && knownCount >= 2 ? bestSeat : null;
    }
    for (const row of rows) {
      row.barWidths = {};
      for (const dim of THREAT_DIMENSIONS) {
        const v = row.values[dim.key];
        const max = maxima[dim.key];
        row.barWidths[dim.key] = typeof v === "number" && max > 0 ? Math.max(0, Math.round((v / max) * 100)) : (v === 0 ? 0 : null);
      }
      row.leadsDimensions = THREAT_DIMENSIONS
        .filter((dim) => leaders[dim.key] === row.seat)
        .map((dim) => dim.key);
      row.wreath = Boolean(
        !row.lost &&
        turn !== null &&
        turn >= THREAT_WREATH_FROM_TURN &&
        row.leadsDimensions.length >= THREAT_WREATH_MIN_DIMENSIONS
      );
    }
    return {
      turn,
      dimensions: THREAT_DIMENSIONS.map((dim) => ({ key: dim.key, label: dim.label })),
      maxima,
      leaders,
      rows,
    };
  }

  // MP-25 (#1950): the public grievance & grudge web. The only counters are the
  // engine-published commander facts of pilot_state.commander_status, projected
  // into frame.commanders by partie.js (commanderRows): commander damage per
  // ordered seat pair, grouped per single commander (partner commanders stay
  // separate; damage is never summed across commanders into a displayed value),
  // plus the casts of the very commander that dealt the damage. The remaining
  // report counters are deliberately NOT built: removals/counterspells,
  // destroyed/exiled permanents per pair and wipe attribution have no published
  // source that names the causer (snapshot differences show a permanent is
  // gone, never who caused it), and reading them out of the answer text is
  // forbidden by the issue. They stay an open point until the bridge publishes
  // structured events (actorSeatId, targetSeatId, eventType).
  const GRUDGE_ARC_LIMIT = 3;

  function grudgePartLabel(part) {
    const castsText = part.casts === null ? "casts unknown" : `${part.casts}× cast from the command zone`;
    return `${part.name}: ${part.damage} commander damage (${castsText})`;
  }

  const RADAR_MIN_DAMAGE = 15;
  const COMMANDER_LETHAL_THRESHOLD = 21;
  const POISON_LETHAL_THRESHOLD = 10;

  // Pairwise commander-damage lethal radar (#2029 C2): lists only engine-published pairs at >= 15,
  // never sums across different commanders, and never predicts elimination (XMage decides).
  function buildLethalRadar(frame, seatNameFn) {
    const commandersMap = frame && frame.commanders && typeof frame.commanders === "object"
      ? frame.commanders
      : null;
    if (!commandersMap) return [];
    const pairs = [];
    for (const [victimKey, info] of Object.entries(commandersMap)) {
      const victimSeat = Number(victimKey);
      if (!Number.isInteger(victimSeat) || !info || typeof info !== "object") continue;
      const received = Array.isArray(info.received) ? info.received : [];
      for (const hit of received) {
        const fromSeat = hit && Number.isInteger(hit.fromSeat) ? hit.fromSeat : null;
        const total = hit && typeof hit.total === "number" && Number.isFinite(hit.total) ? hit.total : 0;
        if (fromSeat === null || total < RADAR_MIN_DAMAGE) continue;
        const fromName = typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?";
        const level = total >= COMMANDER_LETHAL_THRESHOLD ? "critical" : (total >= 18 ? "high" : "warn");
        pairs.push({
          fromSeat,
          fromName,
          fromLabel: formatSeatName(fromSeat, seatNameFn),
          victimSeat,
          victimLabel: formatSeatName(victimSeat, seatNameFn),
          total,
          remaining: Math.max(0, COMMANDER_LETHAL_THRESHOLD - total),
          level,
        });
      }
    }
    pairs.sort((a, b) => b.total - a.total || a.fromSeat - b.fromSeat || a.victimSeat - b.victimSeat || a.fromName.localeCompare(b.fromName));
    return pairs;
  }

  // Pairwise outgoing commander damage derived strictly from others' received entries (#2029 C2).
  // Never sums across different commanders or victims into one aggregate number.
  function buildCommanderOutgoing(frame) {
    const commandersMap = frame && frame.commanders && typeof frame.commanders === "object"
      ? frame.commanders
      : null;
    if (!commandersMap) return {};
    const bySource = {};
    for (const [victimKey, info] of Object.entries(commandersMap)) {
      const victimSeat = Number(victimKey);
      if (!Number.isInteger(victimSeat) || !info || typeof info !== "object") continue;
      const received = Array.isArray(info.received) ? info.received : [];
      for (const hit of received) {
        const fromSeat = hit && Number.isInteger(hit.fromSeat) ? hit.fromSeat : null;
        const total = hit && typeof hit.total === "number" && Number.isFinite(hit.total) ? hit.total : 0;
        if (fromSeat === null || total <= 0) continue;
        const fromName = typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?";
        if (!bySource[fromSeat]) bySource[fromSeat] = [];
        let cmd = bySource[fromSeat].find((entry) => entry.fromName === fromName);
        if (!cmd) {
          cmd = { fromName, targets: [] };
          bySource[fromSeat].push(cmd);
        }
        cmd.targets.push({ victimSeat, total });
      }
    }
    for (const entries of Object.values(bySource)) {
      entries.sort((a, b) => a.fromName.localeCompare(b.fromName));
      for (const cmd of entries) {
        cmd.targets.sort((a, b) => b.total - a.total || a.victimSeat - b.victimSeat);
      }
    }
    return bySource;
  }

  function buildGrudgeWeb(frame, seatNameFn) {
    const commandersMap = frame && frame.commanders && typeof frame.commanders === "object"
      ? frame.commanders
      : null;
    if (!commandersMap) return null;
    const edgesByKey = new Map();
    for (const [targetKey, info] of Object.entries(commandersMap)) {
      const to = Number(targetKey);
      if (!Number.isInteger(to) || !info || typeof info !== "object") continue;
      const received = Array.isArray(info.received) ? info.received : [];
      for (const hit of received) {
        const from = hit && Number.isInteger(hit.fromSeat) ? hit.fromSeat : null;
        const damage = hit && Number.isFinite(hit.total) ? Number(hit.total) : 0;
        if (from === null || from === to || damage <= 0) continue;
        const name = typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?";
        const key = `${from}->${to}`;
        let edge = edgesByKey.get(key);
        if (!edge) {
          edge = {
            from,
            to,
            fromLabel: formatSeatName(from, seatNameFn),
            toLabel: formatSeatName(to, seatNameFn),
            parts: [],
            totalDamage: 0,
          };
          edgesByKey.set(key, edge);
        }
        const sourceInfo = commandersMap[from];
        const owned = sourceInfo && Array.isArray(sourceInfo.commanders) ? sourceInfo.commanders : [];
        const ownEntry = owned.find((entry) => entry && entry.name === name);
        const casts = ownEntry && Number.isInteger(ownEntry.casts) ? ownEntry.casts : null;
        edge.parts.push({ name, damage, casts });
        edge.totalDamage += damage;
      }
    }
    const edges = [...edgesByKey.values()];
    for (const edge of edges) {
      edge.parts.sort((a, b) => b.damage - a.damage || a.name.localeCompare(b.name));
      edge.label = edge.parts.map(grudgePartLabel).join("; ");
    }
    edges.sort((a, b) => b.totalDamage - a.totalDamage || a.from - b.from || a.to - b.to);
    return { edges };
  }

  // The strongest directed conflict arcs touching one seat (dealt or taken),
  // strongest first. totalDamage only ranks a pair's arc against the others;
  // the label always lists each commander's own published damage and casts.
  function grudgeArcsForSeat(web, seat, limit) {
    if (!web || !Array.isArray(web.edges) || !Number.isInteger(seat)) return [];
    const cap = Number.isInteger(limit) && limit > 0 ? limit : GRUDGE_ARC_LIMIT;
    return web.edges.filter((edge) => edge.from === seat || edge.to === seat).slice(0, cap);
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

  function formatSeatName(seat, seatNameFn) {
    if (typeof seatNameFn === "function") return seatNameFn(seat);
    return Number.isInteger(seat) ? `Seat ${seat + 1}` : "?";
  }

  // ---- MP-26 (#1951): clash recap from snapshot differences --------------------------------
  // After a big clash the right rail shows one recap chip per clash, once the stack stands
  // empty: net permanents and life deltas per seat between the snapshot before the clash and
  // the snapshot that closed it. A clash qualifies through published frame values only:
  // combat damage observed during the combat window (life lost plus damage newly marked on
  // permanents) >= 15, a single-transition battlefield loss >= 4 (a wipe), a stack that
  // reached >= 3 while at least one spell was cast, or an elimination. Everything here is a
  // pure projection of engine-published values — no rule is computed, nothing is guessed.
  //
  // What the recap deliberately never does: name a "key card". The frames publish stack
  // entries as bare names without event types (bridge audit #1933, Q8: a stack entry carries
  // only object_id / name / controller_id), so no card can be safely identified as the one
  // that decided the clash. The chip names the trigger kind and the published numbers only;
  // a safe key-card naming needs a structured bridge event type that does not exist yet.
  //
  // Event kinds come from the one shared classification (classifyLogEntry above): the
  // tracker counts the frames that classification calls a cast, so a deep stack of pure
  // triggered/activated abilities never claims to be a stack war of spells. This section
  // grows no second classifier, and the diff triggers classify nothing from text.
  const RECAP_COMBAT_DAMAGE_MIN = 15;
  const RECAP_WIPE_DROP_MIN = 4;
  const RECAP_STACK_WAR_MIN = 3;

  function recapSnapshot(frame) {
    const f = frame && typeof frame === "object" ? frame : {};
    const players = Array.isArray(f.players) ? f.players : [];
    const seats = [];
    let markedDamage = 0;
    for (const p of players) {
      if (!p || !Number.isInteger(p.seat)) continue;
      const bf = Array.isArray(p.battlefield) ? p.battlefield : [];
      for (const c of bf) {
        if (c && Number.isFinite(c.damage)) markedDamage += c.damage;
      }
      seats.push({
        seat: p.seat,
        life: Number.isFinite(p.life) ? p.life : null,
        lost: Boolean(p.lost),
        permanents: bf.length,
      });
    }
    seats.sort((a, b) => a.seat - b.seat);
    return {
      turn: Number.isInteger(f.turn) ? f.turn : null,
      stackDepth: Array.isArray(f.stack) ? f.stack.length : 0,
      combat: recapIsCombatFrame(f),
      seats,
      markedDamage,
    };
  }

  function recapIsCombatFrame(frame) {
    if (!frame || typeof frame !== "object") return false;
    if (frame.phase === "combat") return true;
    const c = frame.combat;
    return Boolean(
      c &&
        ((Array.isArray(c.attacks) && c.attacks.length > 0) ||
          (Array.isArray(c.blocks) && c.blocks.length > 0))
    );
  }

  function recapSeatMap(snap) {
    const map = new Map();
    for (const s of (snap && snap.seats) || []) map.set(s.seat, s);
    return map;
  }

  // Life as the table shows it: an eliminated seat displays 0, never a negative total
  // (the same display rule as lifeStatus above). Combat damage below uses the raw
  // published loss instead — it measures damage dealt, not the displayed change.
  function recapDisplayLife(seatSnap) {
    if (!seatSnap || seatSnap.life === null) return null;
    return seatSnap.lost ? 0 : seatSnap.life;
  }

  function createRecapTracker() {
    return { last: null, episode: null, castsSinceStackEmpty: 0 };
  }

  // Feeds one recorded frame (in stream order) plus the shared classification of that
  // frame's answer into the tracker. Returns the finished recap exactly once — at the
  // first frame that closes a qualified clash (stack empty outside combat) — or null.
  function observeRecapFrame(tracker, frame, info) {
    const t = tracker && typeof tracker === "object" ? tracker : createRecapTracker();
    const snap = recapSnapshot(frame);
    const prev = t.last;
    const isCast = Boolean(info && info.kind === "cast");
    if (isCast) t.castsSinceStackEmpty += 1;
    if (!prev) {
      t.last = snap;
      return null;
    }

    // Transition facts, published values only.
    const prevSeats = recapSeatMap(prev);
    let grossLoss = 0;
    const eliminatedNow = [];
    for (const s of snap.seats) {
      const before = prevSeats.get(s.seat);
      if (!before) continue;
      if (s.permanents < before.permanents) grossLoss += before.permanents - s.permanents;
      if (s.lost && !before.lost) eliminatedNow.push(s.seat);
    }
    let combatDamageDelta = 0;
    if (prev.combat || snap.combat) {
      for (const s of snap.seats) {
        const before = prevSeats.get(s.seat);
        if (!before) continue;
        if (before.life !== null && s.life !== null && s.life < before.life) {
          combatDamageDelta += before.life - s.life;
        }
      }
      if (snap.markedDamage > prev.markedDamage) {
        combatDamageDelta += snap.markedDamage - prev.markedDamage;
      }
    }

    let ep = t.episode;
    let openedHere = false;
    if (!ep) {
      const opens =
        snap.stackDepth >= RECAP_STACK_WAR_MIN ||
        grossLoss >= RECAP_WIPE_DROP_MIN ||
        eliminatedNow.length > 0 ||
        snap.combat;
      if (opens) {
        ep = t.episode = {
          start: prev,
          combatDamage: 0,
          peakStack: prev.stackDepth,
          maxDrop: 0,
          eliminated: [],
          spellsCast: t.castsSinceStackEmpty,
        };
        openedHere = true;
      }
    }
    if (ep) {
      ep.combatDamage += combatDamageDelta;
      if (snap.stackDepth > ep.peakStack) ep.peakStack = snap.stackDepth;
      if (grossLoss > ep.maxDrop) ep.maxDrop = grossLoss;
      for (const seat of eliminatedNow) {
        if (!ep.eliminated.includes(seat)) ep.eliminated.push(seat);
      }
      if (isCast && !openedHere) ep.spellsCast += 1;
    }

    let recap = null;
    if (ep && snap.stackDepth === 0 && !snap.combat) {
      // The clash is over once the stack stands empty outside combat. (During combat
      // the stack stands empty between steps, so a combat clash closes only after it.)
      const triggers = [];
      if (ep.combatDamage >= RECAP_COMBAT_DAMAGE_MIN) {
        triggers.push({ kind: "combat", damage: ep.combatDamage });
      }
      if (ep.maxDrop >= RECAP_WIPE_DROP_MIN) {
        triggers.push({ kind: "wipe", dropped: ep.maxDrop });
      }
      if (ep.peakStack >= RECAP_STACK_WAR_MIN && ep.spellsCast >= 1) {
        triggers.push({ kind: "stack", peak: ep.peakStack, spells: ep.spellsCast });
      }
      if (ep.eliminated.length) {
        triggers.push({ kind: "elimination", seats: [...ep.eliminated] });
      }
      if (triggers.length) recap = buildRecap(ep, snap, triggers);
      t.episode = null;
    }
    if (!t.episode && snap.stackDepth === 0 && !isCast) t.castsSinceStackEmpty = 0;
    t.last = snap;
    return recap;
  }

  function buildRecap(ep, endSnap, triggers) {
    const startSeats = recapSeatMap(ep.start);
    const netPermanents = [];
    const lifeDeltas = [];
    for (const s of endSnap.seats) {
      const before = startSeats.get(s.seat);
      if (!before) continue;
      const pd = s.permanents - before.permanents;
      if (pd !== 0) netPermanents.push({ seat: s.seat, delta: pd });
      const l0 = recapDisplayLife(before);
      const l1 = recapDisplayLife(s);
      if (l0 !== null && l1 !== null && l1 !== l0) {
        lifeDeltas.push({ seat: s.seat, delta: l1 - l0 });
      }
    }
    return {
      turnStart: ep.start.turn,
      turnEnd: endSnap.turn,
      triggers,
      netPermanents,
      lifeDeltas,
      eliminatedSeats: [...ep.eliminated],
    };
  }

  function recapSigned(n) {
    return n < 0 ? `−${Math.abs(n)}` : `+${n}`;
  }

  function buildRecapView(recap, seatNameFn) {
    if (!recap || typeof recap !== "object") return null;
    const label = (seat) => formatSeatName(seat, seatNameFn);
    const lines = [];
    for (const tr of recap.triggers || []) {
      if (tr.kind === "combat") {
        lines.push(`Combat · ${tr.damage} damage`);
      } else if (tr.kind === "wipe") {
        lines.push(`Board wipe · ${tr.dropped} permanents lost`);
      } else if (tr.kind === "stack") {
        lines.push(
          `Stack war · ${tr.peak} on the stack · ${tr.spells} ${tr.spells === 1 ? "spell" : "spells"} cast`
        );
      } else if (tr.kind === "elimination") {
        lines.push(
          `${tr.seats.length > 1 ? "Eliminations" : "Elimination"} · ${tr.seats.map(label).join(", ")}`
        );
      }
    }
    if ((recap.netPermanents || []).length) {
      lines.push(
        `Permanents · ${recap.netPermanents.map((d) => `${label(d.seat)} ${recapSigned(d.delta)}`).join(" · ")}`
      );
    }
    if ((recap.lifeDeltas || []).length) {
      lines.push(
        `Life · ${recap.lifeDeltas.map((d) => `${label(d.seat)} ${recapSigned(d.delta)}`).join(" · ")}`
      );
    }
    const turn = recap.turnEnd !== null && recap.turnEnd !== undefined ? recap.turnEnd : recap.turnStart;
    const title = turn !== null && turn !== undefined ? `Clash recap · Turn ${turn}` : "Clash recap";
    return { title, lines };
  }

  function detectConflictRecap(events) {
    const list = Array.isArray(events) ? events : [];
    let totalDamage = 0;
    let wipeCount = 0;
    let stackSpells = 0;
    let elimination = null;
    for (const ev of list) {
      if (!ev || typeof ev !== "object") continue;
      if (Number.isFinite(Number(ev.damage))) totalDamage += Number(ev.damage);
      if (ev.kind === "wipe" || ev.wipeCount) wipeCount += Number(ev.wipeCount || 1);
      if (ev.kind === "cast" || ev.onStack) stackSpells += 1;
      if (ev.kind === "death" || ev.eliminated) elimination = ev;
    }
    if (elimination) return { trigger: "elimination", headline: `Elimination recap (Seat ${(elimination.seat ?? 0) + 1})`, totalDamage, wipeCount, stackSpells };
    if (totalDamage >= RECAP_COMBAT_DAMAGE_MIN) return { trigger: "combat", headline: `Combat clash: ${totalDamage} damage`, totalDamage, wipeCount, stackSpells };
    if (wipeCount >= RECAP_WIPE_DROP_MIN) return { trigger: "wipe", headline: `Board wipe: ${wipeCount} permanents`, totalDamage, wipeCount, stackSpells };
    if (stackSpells >= RECAP_STACK_WAR_MIN) return { trigger: "stack_war", headline: `Stack war: ${stackSpells} spells`, totalDamage, wipeCount, stackSpells };
    return null;
  }

  function renderConflictRecap(h, recap) {
    if (!recap) return null;
    return h("div", { class: "fight-recap-card", "data-recap-trigger": recap.trigger },
      h("strong", {}, recap.headline),
      h("span", { class: "muted" }, `Damage ${recap.totalDamage} · Cleared ${recap.wipeCount} · Stack ${recap.stackSpells}`));
  }

  // ---- MP-18 (#1943): broadcast ticker classification + lethal tension framing ------------------
  // One shared event classification: the ticker reads classifyLogEntry (the same classification
  // the log tiles use), so the log, this ticker, the recap (#1951) and the post-game views never
  // grow parallel classifiers. The lethal framing is a pure projection of engine-published frame
  // values (declared attacks/blocks, current power/toughness, life, poison, pairwise commander
  // damage): it never decides a rule. Where the published numbers do not determine the outcome
  // (multi-block damage division, prevention/replacement/multiplier text, combat triggers,
  // unknown cards), the projection stays silent instead of guessing — the same certainty grammar
  // as the combat preview (#1827). Only the certain part of the damage is ever summed, so a
  // lethal signal is certified only when the certain part alone already reaches the threshold.
  const TICKER_COMMANDER_DAMAGE_LETHAL = 21; // format display threshold, as in commanderDamageLevel
  const TICKER_POISON_LETHAL = 10; // format display threshold for poison counters
  const TICKER_POST_DAMAGE_STEPS = new Set(["first_combat_damage", "combat_damage", "end_combat"]);
  const TICKER_NON_SELF_KEYWORD_RE = /\b(?:other creatures|other \w+ you control|creatures you control|blocking creatures|creatures blocked by|loses|lose|without)\b/i;
  const TICKER_COMPLEX_COMBAT_RES = [
    /\bprevent\b[^.\n]{0,80}\bdamage\b/i,
    /\bassigns? no combat damage\b/i,
    // Assign-by-toughness (and any other "rather than" damage assignment): the damage a
    // creature deals is then not its published power, so the projection cannot certify it.
    /\bassigns? combat damage\b[^.\n]{0,80}\brather than\b/i,
    /\bdamage\b[^.\n]{0,120}\binstead\b/i,
    /\b(?:double|twice|triple)\b[^.\n]{0,50}\bdamage\b/i,
    /\bwhenever\b[^.\n]{0,100}\b(?:attacks?|blocks?|becomes? blocked|deals? combat damage)\b/i,
    /\bprotection from\b/i,
    /\btoxic\s+\d+\b|\bpoisonous\s+\d+\b|\bwither\b|\bexalted\b|\bdethrone\b|\bmelee\b|\bmyriad\b|\bafflict\s+\d+\b|\bannihilator\s+\d+\b|\bbushido\s+\d+\b|\bflanking\b|\bprowess\b/i,
  ];

  // Ticker-worthy kinds only: spells, commander casts, attacks, eliminations.
  // Lands, draws, mana, blocks, targets and mulligans never reach the ticker.
  function tickerKindFor(info, frame) {
    if (!info || typeof info !== "object") return null;
    if (info.kind === "attack") return "attack";
    if (info.kind === "cast") {
      const seat = frame && Number.isInteger(frame.seat) ? frame.seat : null;
      if (seat !== null && info.cardName) {
        const owned = frame.commanders && frame.commanders[seat] && Array.isArray(frame.commanders[seat].commanders)
          ? frame.commanders[seat].commanders.map((c) => c && c.name)
          : [];
        const player = frame.players && Array.isArray(frame.players)
          ? frame.players.find((p) => p && p.seat === seat)
          : null;
        const inCommandZone = player && Array.isArray(player.command) ? player.command : [];
        if (owned.includes(info.cardName) || inCommandZone.includes(info.cardName)) return "commander";
      }
      return "cast";
    }
    return null;
  }

  function buildTickerEvent(frame, ansText, knownFacts, seatNameFn) {
    if (!frame || typeof frame !== "object") return null;
    const info = classifyLogEntry(frame, ansText, knownFacts);
    const kind = tickerKindFor(info, frame);
    if (!kind) return null;
    const seat = Number.isInteger(frame.seat) ? frame.seat : null;
    return {
      kind,
      icon: info.icon,
      text: info.shortText,
      fullText: info.fullText,
      cardName: info.cardName,
      seat,
      seatLabel: seat === null ? "" : formatSeatName(seat, seatNameFn),
    };
  }

  function detectTickerEliminations(prevFrame, frame, seatNameFn) {
    if (!frame || !Array.isArray(frame.players)) return [];
    const before = prevFrame && Array.isArray(prevFrame.players) ? prevFrame.players : [];
    const out = [];
    for (const player of frame.players) {
      if (!player || !player.lost || !Number.isInteger(player.seat)) continue;
      const old = before.find((entry) => entry && entry.seat === player.seat);
      if (old && !old.lost) {
        const label = formatSeatName(player.seat, seatNameFn);
        out.push({
          kind: "elimination",
          icon: "☠",
          text: `${label} is eliminated`,
          fullText: `${label} is eliminated`,
          cardName: null,
          seat: player.seat,
          seatLabel: label,
        });
      }
    }
    return out;
  }

  function tickerCardText(name, card, knownFacts) {
    const parts = [];
    const collect = (src) => {
      if (!src || typeof src !== "object") return;
      for (const key of ["oracle_text", "rules_text", "text", "rules"]) {
        if (typeof src[key] === "string" && src[key].trim()) parts.push(src[key]);
      }
      if (Array.isArray(src.keywords)) {
        parts.push(src.keywords.filter((k) => typeof k === "string").join(", "));
      }
      if (Array.isArray(src.abilities)) {
        parts.push(
          src.abilities
            .map((a) => (typeof a === "string" ? a : (a && typeof a.text === "string" ? a.text : "")))
            .filter(Boolean)
            .join("\n")
        );
      }
    };
    collect(card);
    if (name && knownFacts && typeof knownFacts === "object") collect(knownFacts[name]);
    return parts.join("\n");
  }

  function tickerSelfLines(text) {
    return String(text || "")
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line && !TICKER_NON_SELF_KEYWORD_RE.test(line));
  }

  function tickerKeywords(text) {
    const self = tickerSelfLines(text).join("\n").toLowerCase();
    return {
      trample: /\btrample\b/.test(self),
      firstStrike: /\bfirst strike\b/.test(self),
      doubleStrike: /\bdouble strike\b/.test(self),
      deathtouch: /\bdeathtouch\b/.test(self),
      infect: /\binfect\b/.test(self),
    };
  }

  function tickerHasComplexCombatText(text) {
    const self = tickerSelfLines(text).join("\n");
    return TICKER_COMPLEX_COMBAT_RES.some((re) => re.test(self));
  }

  function findTickerCard(frame, id, name, seatHint) {
    const players = frame && Array.isArray(frame.players) ? frame.players : [];
    const matches = (c) => Boolean(c && ((id && c.object_id === id) || (name && c.name === name)));
    const ordered = [];
    if (Number.isInteger(seatHint)) {
      const hinted = players.find((p) => p && p.seat === seatHint);
      if (hinted) ordered.push(hinted);
    }
    for (const p of players) if (p && !ordered.includes(p)) ordered.push(p);
    for (const p of ordered) {
      for (const c of Array.isArray(p.battlefield) ? p.battlefield : []) {
        if (matches(c)) return { card: c, seat: p.seat };
      }
    }
    return null;
  }

  // The engine names a defending player "Full Game Seat N" (N = seat + 1) in attack targets;
  // the same spellings the seat panel accepts. Anything else (a planeswalker's card name,
  // an unknown string) is not a player target and is skipped, never guessed.
  function resolveTickerTargetSeat(atk, frame) {
    if (!atk || typeof atk !== "object") return null;
    const players = frame && Array.isArray(frame.players) ? frame.players : [];
    if (atk.target_id) {
      const byId = players.find((p) => p && p.player_id === atk.target_id);
      if (byId && Number.isInteger(byId.seat)) return byId.seat;
    }
    const target = typeof atk.target === "string" ? atk.target.trim() : "";
    if (!target) return null;
    for (const p of players) {
      if (!p || !Number.isInteger(p.seat)) continue;
      if (
        target === `Full Game Seat ${p.seat + 1}` ||
        target === `Sitz ${p.seat + 1}` ||
        target === `Seat ${p.seat + 1}` ||
        target === `p${p.seat}`
      ) return p.seat;
    }
    for (const p of players) {
      if (p && Number.isInteger(p.seat) && target === `Seat ${p.seat}`) return p.seat;
    }
    return null;
  }

  function tickerBlockMatchesAttack(block, atk, atkCard) {
    if (!block || typeof block !== "object") return false;
    if (block.attacker_id && atk.attacker_id && block.attacker_id === atk.attacker_id) return true;
    if (block.attacker_id && atkCard && block.attacker_id === atkCard.object_id) return true;
    if (block.attacker && atk.attacker && block.attacker === atk.attacker) return true;
    if (block.attacker && atkCard && block.attacker === atkCard.name) return true;
    return false;
  }

  // Per-seat lethal projection over the declared combat of one frame. Recomputed from the
  // current frame on every render, so a blocker declaration in a later frame changes the
  // result immediately (no cached state). Commander damage is only projected where the frame
  // publishes it (frame.commanders, built from pilot_state.commander_status); on frames
  // without it the commander track stays unknown and cannot certify a lethal signal.
  // Known limitation of the commander track: it joins attackers to commanders by card NAME,
  // because the frame publishes commander names but no commander object id. A same-name copy
  // or token of a commander (commanderness itself is not copied) therefore contributes its
  // projected incoming damage to that commander's threat. The engine-published `already`
  // total stays exact — only the projected incoming share of a same-name copy can deviate.
  // An exact join needs the bridge to publish the commander object id.
  function evaluateTickerLethal(frame, knownFacts, seatNameFn) {
    const f = frame && typeof frame === "object" ? frame : {};
    const players = Array.isArray(f.players) ? f.players : [];
    const bySeat = new Map(
      players.filter((p) => p && Number.isInteger(p.seat)).map((p) => [p.seat, p])
    );
    const attacks = f.combat && Array.isArray(f.combat.attacks) ? f.combat.attacks : [];
    if (!attacks.length) return [];
    if (typeof f.step === "string" && TICKER_POST_DAMAGE_STEPS.has(f.step)) return [];
    const blocks = f.combat && Array.isArray(f.combat.blocks) ? f.combat.blocks : [];
    const results = new Map();
    const ensure = (seat) => {
      if (!results.has(seat)) {
        const player = bySeat.get(seat);
        results.set(seat, {
          seat,
          label: formatSeatName(seat, seatNameFn),
          life: player && typeof player.life === "number" && Number.isFinite(player.life) ? player.life : null,
          poison: player && Number.isFinite(Number(player.poison)) ? Number(player.poison) : 0,
          incomingLife: 0,
          incomingPoison: 0,
          projectedLife: null,
          projectedPoison: 0,
          commanderKnown: Boolean(f.commanders && typeof f.commanders === "object" && f.commanders[seat]),
          commanderThreats: [],
          hasUnblocked: false,
          hasTrampleThrough: false,
          uncertain: false,
          lethal: false,
          lethalKinds: [],
          sumText: "",
          lethalText: "",
        });
      }
      return results.get(seat);
    };

    for (const atk of attacks) {
      const defenderSeat = resolveTickerTargetSeat(atk, f);
      if (defenderSeat === null) continue;
      const defender = bySeat.get(defenderSeat);
      if (!defender || defender.lost) continue;
      const res = ensure(defenderSeat);
      const atkFound = findTickerCard(f, atk.attacker_id || null, atk.attacker || null, Number.isInteger(f.active_seat) ? f.active_seat : null);
      if (!atkFound || !Number.isFinite(Number(atkFound.card.power))) {
        res.uncertain = true;
        continue;
      }
      const atkCard = atkFound.card;
      const power = Math.max(0, Number(atkCard.power));
      const atkText = tickerCardText(atkCard.name, atkCard, knownFacts);
      const kw = tickerKeywords(atkText);
      let certain = !tickerHasComplexCombatText(atkText);
      const matchedBlocks = blocks.filter((b) => tickerBlockMatchesAttack(b, atk, atkCard));
      let lifeDmg = 0;
      let poisonDmg = 0;
      let viaUnblocked = false;
      let viaTrample = false;
      if (matchedBlocks.length === 0) {
        const total = power * (kw.doubleStrike ? 2 : 1);
        if (kw.infect) poisonDmg = total; else lifeDmg = total;
        viaUnblocked = total > 0;
      } else if (matchedBlocks.length === 1) {
        const blk = matchedBlocks[0];
        const blkFound = findTickerCard(f, blk.blocker_id || null, blk.blocker || null, defenderSeat);
        if (!blkFound || !Number.isFinite(Number(blkFound.card.toughness))) {
          certain = false;
        } else {
          const blkText = tickerCardText(blkFound.card.name, blkFound.card, knownFacts);
          if (tickerHasComplexCombatText(blkText)) {
            certain = false;
          } else if (kw.doubleStrike) {
            // Damage assignment across both strikes against a blocker is not projected.
            certain = false;
          } else {
            // Strike order: a blocker with first/double strike deals its damage in the first
            // combat damage step, before an attacker without either strike. If that damage
            // certainly kills the attacker, the attacker deals no damage at all — the through
            // damage is certainly zero, not merely reduced. Survival is certain when the
            // blocker's effective power does not reach the attacker's remaining toughness
            // (toughness minus damage already marked); a deathtouch blocker kills with any
            // power of 1 or more. Where survival cannot be decided from the published values
            // (blocker power or attacker toughness not published), the projection stays
            // silent instead of certifying either way.
            const blkKw = tickerKeywords(blkText);
            let attackerDeals = true;
            if ((blkKw.firstStrike || blkKw.doubleStrike) && !kw.firstStrike && !kw.doubleStrike) {
              const blkPower = Number(blkFound.card.power);
              const atkToughness = Number(atkCard.toughness);
              if (!Number.isFinite(blkPower) || !Number.isFinite(atkToughness)) {
                certain = false;
              } else {
                const remaining = atkToughness - Math.max(0, Number(atkCard.damage) || 0);
                const blockerKills = blkKw.deathtouch ? blkPower >= 1 : blkPower >= remaining;
                if (blockerKills) attackerDeals = false;
              }
            }
            if (certain && attackerDeals && kw.trample) {
              const effToughness = Math.max(
                0,
                Number(blkFound.card.toughness) - Math.max(0, Number(blkFound.card.damage) || 0)
              );
              const needed = kw.deathtouch ? Math.min(1, effToughness) : effToughness;
              const through = Math.max(0, power - needed);
              if (kw.infect) poisonDmg = through; else lifeDmg = through;
              viaTrample = through > 0;
            }
          }
        }
        // Blocked without trample (or the attacker dies in the first-strike step):
        // no damage reaches the defending player.
      } else {
        // Multi-block: how the attacker divides its damage is its own choice, not published.
        certain = false;
      }
      if (!certain) {
        res.uncertain = true;
        continue;
      }
      res.incomingLife += lifeDmg;
      res.incomingPoison += poisonDmg;
      if (viaUnblocked) res.hasUnblocked = true;
      if (viaTrample) res.hasTrampleThrough = true;
      if (lifeDmg > 0 && res.commanderKnown) {
        const owned = f.commanders[atkFound.seat] && Array.isArray(f.commanders[atkFound.seat].commanders)
          ? f.commanders[atkFound.seat].commanders
          : [];
        if (owned.some((c) => c && c.name === atkCard.name)) {
          const received = Array.isArray(f.commanders[defenderSeat].received)
            ? f.commanders[defenderSeat].received
            : [];
          const hit = received.find((r) => r && r.fromSeat === atkFound.seat && r.fromName === atkCard.name);
          const already = hit && Number.isFinite(hit.total) ? Number(hit.total) : 0;
          let threat = res.commanderThreats.find((t) => t.fromSeat === atkFound.seat && t.fromName === atkCard.name);
          if (!threat) {
            threat = { fromSeat: atkFound.seat, fromName: atkCard.name, already, incoming: 0, projected: already, lethal: false };
            res.commanderThreats.push(threat);
          }
          threat.incoming += lifeDmg;
        }
      }
    }

    const out = [];
    for (const res of results.values()) {
      res.projectedLife = res.life === null ? null : res.life - res.incomingLife;
      res.projectedPoison = res.poison + res.incomingPoison;
      for (const threat of res.commanderThreats) {
        threat.projected = threat.already + threat.incoming;
        threat.lethal = threat.projected >= TICKER_COMMANDER_DAMAGE_LETHAL;
      }
      const kinds = [];
      if (res.projectedLife !== null && res.incomingLife > 0 && res.projectedLife <= 0) kinds.push("life");
      if (res.commanderThreats.some((t) => t.lethal)) kinds.push("commander");
      if (res.incomingPoison > 0 && res.projectedPoison >= TICKER_POISON_LETHAL) kinds.push("poison");
      res.lethalKinds = kinds;
      res.lethal = kinds.length > 0;
      const parts = [];
      if (res.incomingLife > 0) parts.push(`${res.incomingLife} damage`);
      if (res.incomingPoison > 0) parts.push(`${res.incomingPoison} poison`);
      res.sumText = parts.join(" + ");
      if (res.lethal) {
        res.lethalText = res.hasUnblocked
          ? `Unblocked: Lethal! ${res.sumText} to ${res.label}`
          : `Lethal! ${res.sumText} to ${res.label} gets through`;
      }
      if (res.incomingLife > 0 || res.incomingPoison > 0 || res.uncertain) out.push(res);
    }
    return out.sort((a, b) => a.seat - b.seat);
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

  // ---- Match report (#2031, Bold-UX C4 / P3): the post-game full view -------------------
  // Pure projections of the recorded frames plus the commander end state the client froze
  // from the last live frame. frame.commanders exists only on live frames (folded in from
  // pilot_state by commanderRows in partie.js); the recorded public frames never carry it,
  // so a game loaded from the list has no commander end state and its commander columns
  // stay unknown ("not recorded" in the view) — no value is invented for them here.
  //
  // Moments reuse the one shared classification: the caller passes the classifyLogEntry
  // result of every frame (the same call appendLog makes), and the clash moments are the
  // #1951 recap tracker's own output — this section grows no second classifier and no
  // second trigger set, and like the recap it never names a key card (bridge audit #1933,
  // Q8). Placements and loss reasons stay unpublished (A-22, #1905): the balance shows
  // the elimination ORDER the frames prove (lost flips, the flip rule of
  // seatEliminationInfo). Terminal loss events can confirm an exit without an order.
  // Commander damage stays
  // pairwise: taken/dealt list every published pair, and the arch-enemy is the single
  // highest published pair — never a sum across commanders.

  function matchPlayerRow(frame, seat) {
    const players = frame && Array.isArray(frame.players) ? frame.players : [];
    return players.find((p) => p && p.seat === seat) || null;
  }

  // The elimination order the loaded frames prove, per seat: a flip is the first frame
  // that shows the seat lost after its previous sighting showed it in the game. A seat
  // whose first loaded sighting is already lost (or whose load is truncated before the
  // flip) has no proven order. The terminal event log may record a later exit.
  function matchEliminationOrder(frames) {
    const list = Array.isArray(frames) ? frames : [];
    const flips = new Map();
    const lastSeen = new Map();
    let order = 0;
    for (let i = 0; i < list.length; i += 1) {
      const frame = list[i];
      const players = frame && Array.isArray(frame.players) ? frame.players : [];
      for (const p of players) {
        if (!p || !Number.isInteger(p.seat)) continue;
        const prev = lastSeen.get(p.seat);
        if (p.lost && prev && !prev.lost && !flips.has(p.seat)) {
          order += 1;
          flips.set(p.seat, {
            order,
            index: i,
            turn: frame && Number.isInteger(frame.turn) ? frame.turn : null,
          });
        }
        lastSeen.set(p.seat, { lost: Boolean(p.lost) });
      }
    }
    return { flips, lastSeen };
  }

  // One balance row per seat: end life (the last published life, display rule of
  // lifeStatus), the pairwise commander damage taken and dealt from the frozen end
  // state (null = not recorded, when no end state was frozen), and the elimination
  // state the frames prove.
  function matchEndBalance(frames, commandersEnd, recordedLostSeats) {
    const list = Array.isArray(frames) ? frames : [];
    const end = commandersEnd && typeof commandersEnd === "object" ? commandersEnd : null;
    const { flips, lastSeen } = matchEliminationOrder(list);
    const recordedLosses = new Set(Array.isArray(recordedLostSeats) ? recordedLostSeats : []);
    const seats = new Set();
    for (const frame of list) {
      const players = frame && Array.isArray(frame.players) ? frame.players : [];
      for (const p of players) {
        if (p && Number.isInteger(p.seat)) seats.add(p.seat);
      }
    }
    if (end) {
      for (const key of Object.keys(end)) {
        const seat = Number(key);
        if (Number.isInteger(seat)) seats.add(seat);
      }
    }
    const rows = [];
    for (const seat of [...seats].sort((a, b) => a - b)) {
      let life = null;
      for (let i = list.length - 1; i >= 0; i -= 1) {
        const player = matchPlayerRow(list[i], seat);
        if (!player) continue;
        const status = lifeStatus(player);
        if (typeof status.displayLife === "number") {
          life = status.displayLife;
          break;
        }
      }
      let taken = null;
      let dealt = null;
      if (end) {
        const info = end[seat];
        taken = (info && Array.isArray(info.received) ? info.received : [])
          .filter((hit) => hit && Number.isInteger(hit.fromSeat) && Number.isFinite(hit.total))
          .map((hit) => ({
            fromSeat: hit.fromSeat,
            fromName: typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?",
            total: Number(hit.total),
          }))
          .sort((a, b) => b.total - a.total || a.fromSeat - b.fromSeat);
        dealt = [];
        for (const [targetKey, targetInfo] of Object.entries(end)) {
          const toSeat = Number(targetKey);
          if (!Number.isInteger(toSeat)) continue;
          const received = targetInfo && Array.isArray(targetInfo.received) ? targetInfo.received : [];
          for (const hit of received) {
            if (hit && hit.fromSeat === seat && Number.isFinite(hit.total)) {
              dealt.push({
                toSeat,
                fromName: typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?",
                total: Number(hit.total),
              });
            }
          }
        }
        dealt.sort((a, b) => b.total - a.total || a.toSeat - b.toSeat);
      }
      const seen = lastSeen.get(seat);
      let elimination;
      if (flips.has(seat)) {
        const flip = flips.get(seat);
        elimination = { state: "out", order: flip.order, index: flip.index, turn: flip.turn };
      } else if (recordedLosses.has(seat)) {
        elimination = { state: "out_unordered" };
      } else if (!seen || seen.lost) {
        elimination = { state: "not_recorded" };
      } else {
        elimination = { state: "in_at_end" };
      }
      rows.push({ seat, life, taken, dealt, elimination });
    }
    return rows;
  }

  // The arch-enemy of the game: the single pair with the highest dealt commander damage,
  // exact from the published matrix (ties break to the lowest dealer seat, then the
  // lowest target seat, so the line is deterministic). No pair above zero — or no
  // frozen end state — means no arch-enemy line at all.
  function matchArchEnemy(commandersEnd) {
    const end = commandersEnd && typeof commandersEnd === "object" ? commandersEnd : null;
    if (!end) return null;
    let best = null;
    for (const [targetKey, info] of Object.entries(end)) {
      const toSeat = Number(targetKey);
      if (!Number.isInteger(toSeat)) continue;
      const received = info && Array.isArray(info.received) ? info.received : [];
      for (const hit of received) {
        if (!hit || !Number.isInteger(hit.fromSeat) || !Number.isFinite(hit.total)) continue;
        const total = Number(hit.total);
        if (total <= 0) continue;
        if (
          !best ||
          total > best.total ||
          (total === best.total &&
            (hit.fromSeat < best.fromSeat ||
              (hit.fromSeat === best.fromSeat && toSeat < best.toSeat)))
        ) {
          best = {
            fromSeat: hit.fromSeat,
            toSeat,
            fromName: typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?",
            total,
          };
        }
      }
    }
    return best;
  }

  const MATCH_MOMENT_LIMIT = 8;

  // The key moments of a finished game, each a replay jump target (frame index):
  // the first commander cast (the shared classification calls it a cast and the card
  // is one of the acting seat's commanders), every observed elimination, and the
  // #1951 tracker's clashes — of which the one with the highest published stack peak
  // is flagged as the largest stack and a clash pairing a combat trigger with an
  // elimination as the lethal moment. A clash still open at the last frame never
  // closed, so the tracker never emitted it: it is not a moment.
  function buildMatchMoments(frames, infos, commanderNamesBySeat, seatNameFn) {
    const list = Array.isArray(frames) ? frames : [];
    const infoList = Array.isArray(infos) ? infos : [];
    const label = (seat) => formatSeatName(seat, seatNameFn);
    const turnOf = (i) => (list[i] && Number.isInteger(list[i].turn) ? list[i].turn : null);
    const moments = [];

    const namesBySeat =
      commanderNamesBySeat && typeof commanderNamesBySeat === "object" ? commanderNamesBySeat : {};
    for (let i = 0; i < list.length; i += 1) {
      const info = infoList[i];
      const frame = list[i];
      if (!info || info.kind !== "cast" || !info.cardName) continue;
      if (!frame || !Number.isInteger(frame.seat)) continue;
      const names = Array.isArray(namesBySeat[frame.seat]) ? namesBySeat[frame.seat] : [];
      if (!names.includes(info.cardName)) continue;
      moments.push({
        kind: "commander_cast",
        index: i,
        turn: turnOf(i),
        seat: frame.seat,
        cardName: info.cardName,
        label: `First commander cast · ${info.cardName} (${label(frame.seat)})`,
      });
      break;
    }

    const { flips } = matchEliminationOrder(list);
    const flipRows = [...flips.entries()]
      .map(([seat, flip]) => ({ seat, order: flip.order, index: flip.index, turn: flip.turn }))
      .sort((a, b) => a.index - b.index);
    for (const flip of flipRows) {
      moments.push({
        kind: "elimination",
        index: flip.index,
        turn: flip.turn,
        seat: flip.seat,
        label: `Elimination · ${label(flip.seat)}`,
      });
    }

    const tracker = createRecapTracker();
    const clashes = [];
    for (let i = 0; i < list.length; i += 1) {
      const recap = observeRecapFrame(tracker, list[i], infoList[i] || null);
      if (recap) clashes.push({ recap, index: i });
    }
    let largestStack = null;
    for (const clash of clashes) {
      for (const trigger of clash.recap.triggers || []) {
        if (trigger.kind === "stack" && (!largestStack || trigger.peak > largestStack.peak)) {
          largestStack = { peak: trigger.peak, index: clash.index };
        }
      }
    }
    for (const clash of clashes) {
      const kinds = (clash.recap.triggers || []).map((trigger) => trigger.kind);
      const view = buildRecapView(clash.recap, seatNameFn);
      moments.push({
        kind: "clash",
        index: clash.index,
        turn: turnOf(clash.index),
        triggers: clash.recap.triggers || [],
        lines: view ? view.lines : [],
        largestStack: Boolean(
          largestStack && largestStack.index === clash.index && kinds.includes("stack")
        ),
        lethal: kinds.includes("combat") && kinds.includes("elimination"),
        label: view ? view.title : "Clash",
      });
    }

    moments.sort((a, b) => a.index - b.index);
    if (moments.length <= MATCH_MOMENT_LIMIT) return moments;
    const keep = new Set();
    for (const moment of moments) {
      if (
        moment.kind === "commander_cast" ||
        moment.kind === "elimination" ||
        moment.largestStack ||
        moment.lethal
      ) {
        keep.add(moment);
      }
    }
    for (const moment of moments) {
      if (keep.size >= MATCH_MOMENT_LIMIT) break;
      keep.add(moment);
    }
    return moments.filter((moment) => keep.has(moment));
  }

  // The whole match report model: end balance, key moments and the arch-enemy line,
  // from the recorded frames and the frozen commander end state (null when the game
  // was never watched live — commanderKnown then reads false and the view shows
  // "not recorded" for the commander columns).
  function buildMatchReport(frames, infos, commandersEnd, commanderNamesBySeat, seatNameFn, recordedLostSeats) {
    return {
      commanderKnown: Boolean(commandersEnd && typeof commandersEnd === "object"),
      balance: matchEndBalance(frames, commandersEnd, recordedLostSeats),
      moments: buildMatchMoments(frames, infos, commanderNamesBySeat, seatNameFn),
      archEnemy: matchArchEnemy(commandersEnd),
    };
  }

  function createTriggerAutoOrder() {
    const rules = new Map();
    return {
      setRule(name, position) {
        if (typeof name === "string" && name.trim() && (position === "first" || position === "last")) {
          rules.set(name.trim(), position);
        }
      },
      getRule(name) {
        return rules.get(name) || null;
      },
      sortTriggers(triggers) {
        const list = Array.isArray(triggers) ? triggers.slice() : [];
        return list.sort((a, b) => {
          const na = (a && a.name) || String(a || "");
          const nb = (b && b.name) || String(b || "");
          const ra = rules.get(na) || "mid";
          const rb = rules.get(nb) || "mid";
          const rank = { first: 0, mid: 1, last: 2 };
          return (rank[ra] ?? 1) - (rank[rb] ?? 1);
        });
      },
    };
  }

  function classifyStructuredLogEvent(ev) {
    const e = ev || {};
    const text = String(e.label || e.text || e.summary || "");
    const low = text.toLowerCase();
    let kind = e.kind || "other";
    if (!e.kind) {
      if (low.includes("cast") || low.includes("play")) kind = "cast";
      else if (low.includes("attack") || low.includes("block") || low.includes("combat")) kind = "combat";
      else if (low.includes("trigger")) kind = "trigger";
      else if (low.includes("damage")) kind = "damage";
      else if (low.includes("eliminat") || low.includes("lost")) kind = "death";
    }
    return {
      kind,
      turn: Number.isInteger(e.turn) ? e.turn : null,
      seat: Number.isInteger(e.seat) ? e.seat : null,
      summary: text,
    };
  }

  function directorChairState(frame, humanSeat, speed = 1) {
    const f = frame || {};
    const players = Array.isArray(f.players) ? f.players : [];
    const seatObj = players.find((p) => p && p.seat === humanSeat) || null;
    const eliminated = Boolean(seatObj && seatObj.lost);
    const aliveCount = players.filter((p) => p && !p.lost).length;
    const lostCount = players.filter((p) => p && p.lost).length;
    // alive + 1 is the viewer's place only while nobody else has lost: later losses move
    // aliveCount while the viewer's place stays, and the engine publishes no loss order, so with
    // two or more lost seats the placement is unknown (null), never a guess.
    return {
      eliminated,
      placement: eliminated && lostCount === 1 ? aliveCount + 1 : null,
      lossReason: (seatObj && seatObj.loss_reason) || "eliminated",
      autoContinueAi: eliminated,
      speed: Number.isFinite(Number(speed)) ? Number(speed) : 1,
    };
  }

  function renderDirectorChairPanel(h, chairState, opts) {
    const s = chairState || {};
    const cfg = opts || {};
    const speeds = [0.5, 1, 2, 4];
    return h("div", { class: "director-chair-panel" },
      h("h4", { class: "mt-0" }, `Placement #${s.placement ?? "?"} (${s.lossReason || "eliminated"})`),
      h("div", { class: "director-chair-actions" },
        h("button", { type: "button", class: "btn-sm", onclick: () => { if (typeof cfg.onNewGame === "function") cfg.onNewGame(); } }, "New game"),
        h("button", { type: "button", class: "btn-sm", onclick: () => { if (typeof cfg.onWatchAi === "function") cfg.onWatchAi(); } }, "Director mode")),
      h("div", { class: "director-chair-speeds" }, speeds.map((sp) => h("button", {
        type: "button",
        class: `btn-sm${s.speed === sp ? " active" : ""}`,
        "data-speed": String(sp),
        onclick: () => { if (typeof cfg.onSpeed === "function") cfg.onSpeed(sp); },
      }, `${sp}x`))));
  }

  function selectPlayOfTheGameKeyframes(frames, maxFrames = 500) {
    const list = Array.isArray(frames) ? frames : [];
    const cap = Math.max(1, Math.min(500, Number(maxFrames) || 500));
    const bounded = list.slice(-cap);
    const scored = [];
    for (let i = 0; i < bounded.length; i += 1) {
      const f = bounded[i];
      if (!f || typeof f !== "object") continue;
      let score = 0;
      const players = Array.isArray(f.players) ? f.players : [];
      const prev = i > 0 ? bounded[i - 1] : null;
      const prevPlayers = prev && Array.isArray(prev.players) ? prev.players : [];
      for (const p of players) {
        if (!p) continue;
        const old = prevPlayers.find((op) => op && op.seat === p.seat);
        if (p.lost && old && !old.lost) score += 100;
        if (old && Number.isFinite(old.life) && Number.isFinite(p.life)) {
          const drop = old.life - p.life;
          if (drop >= 10) score += drop * 2;
        }
      }
      if (f.decision_class === "commander" || (f.stack && f.stack.length >= 3)) score += 25;
      if (score > 0) scored.push({ index: i, turn: f.turn ?? null, score });
    }
    return scored.sort((a, b) => b.score - a.score || a.index - b.index).slice(0, 10);
  }

  function formatPostGameSummary(frame, opts) {
    const f = frame || {};
    const o = opts || {};
    const players = Array.isArray(f.players) ? f.players : [];
    const reasonLabels = {
      life: "Life <= 0",
      poison: "Poison >= 10",
      decked: "Empty deck",
      empty_library: "Empty deck",
      commander_damage: "Commander damage 21",
      effect_or_concede: "Conceded or effect",
    };
    // The bridge stamps every lost seat with "alive + 1" of the frame it builds, so with two or more
    // lost seats the numbers repeat and do not give the finishing order. They count only when
    // they are all numbers and pairwise different; otherwise a lost seat's placement is null
    // ("order unknown", sorted after the winner by seat), never a guessed rank.
    const lostNumbers = players.filter((p) => p.has_lost).map((p) => p.placement);
    const placementsTrusted = lostNumbers.every((n) => typeof n === "number")
      && new Set(lostNumbers).size === lostNumbers.length;
    const rows = players.map((p, idx) => {
      const seat = typeof p.seat === "number" ? p.seat : idx;
      const lost = Boolean(p.has_lost);
      const placement = lost ? (placementsTrusted ? p.placement : null) : 1;
      const rawReason = p.loss_reason ? String(p.loss_reason) : null;
      const lossLabel = lost ? (reasonLabels[rawReason] || "Eliminated") : "Winner";
      return {
        seat,
        playerId: p.player_id || `seat-${seat}`,
        placement,
        hasLost: lost,
        lossReason: rawReason,
        lossLabel,
      };
    });
    rows.sort((a, b) => (a.placement ?? Infinity) - (b.placement ?? Infinity) || a.seat - b.seat);
    const winner = rows.find((r) => !r.hasLost) || rows[0] || null;
    const winnerSeat = o.winnerSeat !== undefined ? o.winnerSeat : (winner ? winner.seat : null);
    return {
      turn: Number.isFinite(Number(f.turn)) ? Number(f.turn) : 0,
      winnerSeat,
      placements: rows,
    };
  }

  return {
    TRIGGER_COLLAPSE_THRESHOLD,
    THREAT_DIMENSIONS,
    THREAT_WREATH_FROM_TURN,
    THREAT_WREATH_MIN_DIMENSIONS,
    gridModeClass,
    tableContractionModel,
    contractionGridClasses,
    sortedSeatList,
    nextSeatInTurn,
    turnDirectionInfo,
    compassPoint,
    torchModel,
    lifeStatus,
    buildThreatBoard,
    GRUDGE_ARC_LIMIT,
    RADAR_MIN_DAMAGE,
    POISON_LETHAL_THRESHOLD,
    buildLethalRadar,
    buildCommanderOutgoing,
    buildGrudgeWeb,
    grudgeArcsForSeat,
    extractCardFromStackName,
    detectCastingSeat,
    annotateStackRail,
    shortenRuleProse,
    classifyLogEntry,
    RECAP_COMBAT_DAMAGE_MIN,
    RECAP_WIPE_DROP_MIN,
    RECAP_STACK_WAR_MIN,
    recapSnapshot,
    createRecapTracker,
    observeRecapFrame,
    buildRecapView,
    tickerKindFor,
    buildTickerEvent,
    detectTickerEliminations,
    evaluateTickerLethal,
    nextKnockoutIndex,
    lifeHistorySeries,
    seatEliminationInfo,
    matchEliminationOrder,
    matchEndBalance,
    matchArchEnemy,
    buildMatchMoments,
    buildMatchReport,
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
    createTriggerAutoOrder,
    classifyStructuredLogEvent,
    detectConflictRecap,
    renderConflictRecap,
    directorChairState,
    renderDirectorChairPanel,
    selectPlayOfTheGameKeyframes,
    formatPostGameSummary,
  };
})();
if (typeof module !== "undefined") module.exports = StudioBoardUX;
