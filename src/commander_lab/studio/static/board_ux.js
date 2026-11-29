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
    THREAT_DIMENSIONS,
    THREAT_WREATH_FROM_TURN,
    THREAT_WREATH_MIN_DIMENSIONS,
    gridModeClass,
    lifeStatus,
    commanderDamageLevel,
    buildCommanderMatrix,
    buildThreatBoard,
    extractCardFromStackName,
    detectCastingSeat,
    annotateStackRail,
    shortenRuleProse,
    classifyLogEntry,
  };
})();
