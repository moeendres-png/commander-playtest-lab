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

  return {
    TRIGGER_COLLAPSE_THRESHOLD,
    gridModeClass,
    lifeStatus,
    commanderDamageLevel,
    buildCommanderMatrix,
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
  };
})();
