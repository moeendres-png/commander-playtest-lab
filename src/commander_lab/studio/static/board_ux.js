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
    tickerKindFor,
    buildTickerEvent,
    detectTickerEliminations,
    evaluateTickerLethal,
  };
})();
