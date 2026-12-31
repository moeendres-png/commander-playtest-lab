"use strict";
// Fanned hand dock, unified card zoom helpers, engine-derived playability & block reasons,
// and mana-preview / Undo staging state (#1819, #1820).
// Read-only UI projection over engine-published pilot_state, legal_options, and public card facts:
// never computes game legality or substitutes for XMage's Rules Core.

const StudioHandUX = (() => {
  const BASIC_LAND_COLORS = {
    Plains: "W",
    Island: "U",
    Swamp: "B",
    Mountain: "R",
    Forest: "G",
    Wastes: "C"
  };
  const COLOR_ORDER = ["W", "U", "B", "R", "G", "C"];
  const POOL_KEY_TO_CODE = {
    white: "W",
    blue: "U",
    black: "B",
    red: "R",
    green: "G",
    colorless: "C"
  };

  const HAND_MIN_STRIP_PX = 56;
  const HAND_CARD_WIDTH_PX = 128;
  const HAND_HOVER_SCALE = 2;

  // Fixed-width cards share the available tray until their exposed strip reaches 56 px.
  // Below that threshold the strip stays at 56 px and the tray scrolls; cards never shrink.
  function handDensity(count, trayWidth, cardWidth = HAND_CARD_WIDTH_PX) {
    const n = Math.max(0, Math.floor(Number(count) || 0));
    const width = Math.max(1, Number(cardWidth) || HAND_CARD_WIDTH_PX);
    const tray = Math.max(0, Number(trayWidth) || 0);
    const rawStrip = n > 1 ? (tray - width) / Math.max(1, n - 1) : width;
    const strip = n > 1 ? Math.max(HAND_MIN_STRIP_PX, Math.min(width, rawStrip)) : width;
    const contentWidth = n ? width + (n - 1) * strip : 0;
    return {
      count: n,
      cardWidth: width,
      strip,
      contentWidth,
      overflow: contentWidth > tray + 0.5
    };
  }

  function handHiddenCounts(geometry, trayWidth, scrollLeft) {
    const tray = Math.max(0, Number(trayWidth) || 0);
    const scroll = Math.max(0, Number(scrollLeft) || 0);
    let left = 0;
    let right = 0;
    for (let index = 0; index < geometry.count; index += 1) {
      const cardLeft = index * geometry.strip;
      if (cardLeft + geometry.cardWidth <= scroll + 1) left += 1;
      if (cardLeft >= scroll + tray - 1) right += 1;
    }
    return { left, right, maxScroll: Math.max(0, geometry.contentWidth - tray) };
  }

  function parseManaCost(manaCost) {
    const colored = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };
    let generic = 0;
    let xCount = 0;
    const tokens = [];
    const raw = typeof manaCost === "string" ? manaCost : "";
    const pattern = /\{([^}]+)\}/g;
    let match;
    while ((match = pattern.exec(raw)) !== null) {
      const sym = String(match[1] || "").trim().toUpperCase();
      if (!sym) continue;
      tokens.push(sym);
      if (/^\d+$/.test(sym)) {
        generic += Number(sym);
      } else if (sym === "X") {
        xCount += 1;
      } else if (sym in colored) {
        colored[sym] += 1;
      } else if (sym.includes("/")) {
        // Hybrid/Phyrexian symbols require one matching payment; track generic 1 conservatively only as total
        const parts = sym.split("/").filter((p) => p !== "P");
        if (parts.length === 1 && parts[0] in colored) {
          colored[parts[0]] += 1;
        } else {
          generic += 1;
        }
      }
    }
    const totalColored = COLOR_ORDER.reduce((acc, c) => acc + colored[c], 0);
    return { generic, colored, xCount, total: generic + totalColored, tokens };
  }

  function frontTypeLine(fact) {
    const tl = fact && typeof fact.type_line === "string" ? fact.type_line : "";
    return tl.split("//")[0].trim();
  }

  function isLandFact(name, fact) {
    const front = frontTypeLine(fact);
    if (front) return /\bLand\b/i.test(front);
    return name in BASIC_LAND_COLORS;
  }

  function hasFlashOrInstant(fact) {
    const front = frontTypeLine(fact);
    if (/\bInstant\b/i.test(front)) return true;
    const text = fact && typeof fact.oracle_text === "string" ? fact.oracle_text : "";
    return /\bFlash\b/i.test(text);
  }

  function optionSourceId(opt) {
    if (!opt || typeof opt !== "object") return null;
    const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
    return opt.source_object_id || meta.source_object_id || opt.object_id || meta.object_id || null;
  }

  function resolveOptionKind(opt) {
    if (!opt || typeof opt !== "object") return "activated_ability";
    const ot = typeof opt.option_type === "string" ? opt.option_type : "";
    const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : null;
    const at = meta && typeof meta.ability_type === "string" ? meta.ability_type.toLowerCase() : "";
    if ((!ot || ot === "activated_ability") && at === "play_land") return "play_land";
    if ((!ot || ot === "activated_ability") && at === "spell") return "cast_spell";
    return ot || "activated_ability";
  }

  function cardProducedColors(name, fact) {
    const front = frontTypeLine(fact);
    const produced = new Set();
    for (const [word, code] of Object.entries(BASIC_LAND_COLORS)) {
      if (name === word || new RegExp(`\\b${word}\\b`, "i").test(front)) {
        produced.add(code);
      }
    }
    const oracle = fact && typeof fact.oracle_text === "string" ? fact.oracle_text : "";
    if (oracle) {
      if (/\bany color\b/i.test(oracle) || /\bone mana of any type\b/i.test(oracle)) {
        for (const code of ["W", "U", "B", "R", "G"]) produced.add(code);
      }
      const addMatches = oracle.match(/Add [^.\n]*/gi) || [];
      for (const line of addMatches) {
        const symRe = /\{([WUBRGC])\}/gi;
        let m;
        while ((m = symRe.exec(line)) !== null) {
          produced.add(m[1].toUpperCase());
        }
      }
    }
    if (!produced.size && /\bLand\b/i.test(front)) {
      // Unknown non-basic utility land still provides at least colorless preview credit
      produced.add("C");
    }
    return [...produced];
  }

  function isLikelyManaPermanent(card, fact) {
    if (!card || card.tapped) return false;
    const front = frontTypeLine(fact);
    if (/\bLand\b/i.test(front)) return true;
    const oracle = fact && typeof fact.oracle_text === "string" ? fact.oracle_text : "";
    if (/\{T\}\s*:\s*Add\b/i.test(oracle)) return true;
    return false;
  }

  function formatMissingTokens(missingGeneric, missingColored) {
    const parts = [];
    if (missingGeneric > 0) parts.push(`{${missingGeneric}}`);
    for (const code of COLOR_ORDER) {
      for (let i = 0; i < (missingColored[code] || 0); i += 1) {
        parts.push(`{${code}}`);
      }
    }
    return parts;
  }

  // Computes an honest, strictly read-only UI preview of untapped own mana sources + pool mana
  // needed for `cardName`. Never substitutes for engine legality.
  function buildManaPreview(cardName, cardFact, playerState, pendingDecision, factsMap) {
    const manaCostStr = cardFact && typeof cardFact.mana_cost === "string" ? cardFact.mana_cost : "";
    const parsed = parseManaCost(manaCostStr);
    const pool = playerState && playerState.mana_pool && typeof playerState.mana_pool === "object"
      ? playerState.mana_pool
      : {};
    const remainingPool = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };
    for (const [k, v] of Object.entries(pool)) {
      const code = POOL_KEY_TO_CODE[String(k).toLowerCase()] || (k in remainingPool ? k : null);
      if (code) remainingPool[code] += Math.max(0, Number(v) || 0);
    }

    const battlefield = playerState && Array.isArray(playerState.battlefield) ? playerState.battlefield : [];
    const candidates = [];
    for (const perm of battlefield) {
      if (!perm || perm.tapped || !perm.name) continue;
      const pFact = factsMap && typeof factsMap === "object" ? factsMap[perm.name] : null;
      if (!isLikelyManaPermanent(perm, pFact)) continue;
      candidates.push({
        objectId: perm.object_id || null,
        name: perm.name,
        colors: cardProducedColors(perm.name, pFact)
      });
    }

    const usedIndices = new Set();
    const plannedSources = [];
    const poolUsed = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };
    const missingColored = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };

    // Prefer mono-color sources over multi-color flexible sources when reserving colored pips
    const orderedIndices = candidates
      .map((_, idx) => idx)
      .sort((a, b) => candidates[a].colors.length - candidates[b].colors.length);

    for (const code of COLOR_ORDER) {
      let need = parsed.colored[code] || 0;
      while (need > 0 && remainingPool[code] > 0) {
        remainingPool[code] -= 1;
        poolUsed[code] += 1;
        need -= 1;
      }
      while (need > 0) {
        const pickIdx = orderedIndices.find(
          (idx) => !usedIndices.has(idx) && candidates[idx].colors.includes(code)
        );
        if (pickIdx === undefined) break;
        usedIndices.add(pickIdx);
        plannedSources.push({ ...candidates[pickIdx], assigned: code });
        need -= 1;
      }
      if (need > 0) missingColored[code] = need;
    }

    let needGeneric = parsed.generic;
    for (const code of COLOR_ORDER) {
      while (needGeneric > 0 && remainingPool[code] > 0) {
        remainingPool[code] -= 1;
        poolUsed[code] += 1;
        needGeneric -= 1;
      }
    }
    while (needGeneric > 0) {
      const pickIdx = orderedIndices.find((idx) => !usedIndices.has(idx));
      if (pickIdx === undefined) break;
      usedIndices.add(pickIdx);
      plannedSources.push({ ...candidates[pickIdx], assigned: "1" });
      needGeneric -= 1;
    }

    const missingTokens = formatMissingTokens(needGeneric, missingColored);
    const sourceObjectIds = plannedSources.map((s) => s.objectId).filter(Boolean);
    const poolChips = COLOR_ORDER.filter((c) => poolUsed[c] > 0).map((c) => `${poolUsed[c]}×{${c}}`);
    const engineCancel = findCancelManaOption(pendingDecision);

    return {
      cardName,
      manaCost: manaCostStr,
      hasCost: parsed.total > 0 || parsed.xCount > 0,
      plannedSources,
      sourceObjectIds,
      poolUsed,
      poolSummary: poolChips.join(" "),
      missingTokens,
      missingText: missingTokens.join(""),
      canCoverApprox: missingTokens.length === 0,
      cancelOptionId: engineCancel ? engineCancel.option_id : null
    };
  }

  function findCancelManaOption(pendingDecision) {
    if (!pendingDecision || pendingDecision.decision_class !== "mana_payment") return null;
    const options = Array.isArray(pendingDecision.legal_options) ? pendingDecision.legal_options : [];
    return options.find((opt) => opt && opt.option_type === "cancel_mana_payment") || null;
  }

  function normalizeManaCode(raw) {
    if (typeof raw !== "string") return null;
    const trimmed = raw.trim();
    if (!trimmed) return null;
    const upper = trimmed.toUpperCase();
    if (COLOR_ORDER.includes(upper)) return upper;
    return POOL_KEY_TO_CODE[trimmed.toLowerCase()] || null;
  }

  function optionProducedColor(opt) {
    if (!opt || typeof opt !== "object") return null;
    const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
    const direct = normalizeManaCode(meta.color || meta.mana_type);
    if (direct) return direct;
    if (Array.isArray(meta.produces) && meta.produces.length === 1) {
      const one = normalizeManaCode(meta.produces[0]);
      if (one) return one;
    }
    const label = typeof opt.label === "string" ? opt.label : "";
    if (!label || /\bany color\b/i.test(label)) return null;
    if (opt.option_type === "mana_pool") {
      const poolWord = label.match(/\bSpend\s+(white|blue|black|red|green|colorless)\s+mana\b/i);
      if (poolWord) return normalizeManaCode(poolWord[1]);
    }
    const segment = opt.option_type === "mana_pool"
      ? label
      : (label.match(/Add [^.\n]*/i) || [""])[0];
    if (!segment) return null;
    const found = new Set();
    const symRe = /\{([^}]+)\}/g;
    let m;
    while ((m = symRe.exec(segment)) !== null) {
      const code = normalizeManaCode(m[1]);
      if (!code) return null;
      found.add(code);
    }
    return found.size === 1 ? [...found][0] : null;
  }

  function singleNeededColor(pendingDecision) {
    if (!pendingDecision || typeof pendingDecision !== "object") return null;
    const ctx = pendingDecision.context && typeof pendingDecision.context === "object" ? pendingDecision.context : {};
    const direct = normalizeManaCode(ctx.needed_color || ctx.color);
    if (direct) return direct;
    const rawCost = typeof ctx.remaining_cost === "string" && ctx.remaining_cost
      ? ctx.remaining_cost
      : (typeof ctx.unpaid_mana === "string" && ctx.unpaid_mana
          ? ctx.unpaid_mana
          : (typeof pendingDecision.prompt === "string" ? pendingDecision.prompt : ""));
    if (!rawCost) return null;
    const symbols = rawCost.match(/\{[^}]+\}/g) || [];
    if (!symbols.length) return null;
    const colors = new Set();
    for (const sym of symbols) {
      const inner = sym.slice(1, -1).trim();
      const code = normalizeManaCode(inner);
      if (!code) return null;
      colors.add(code);
    }
    return colors.size === 1 ? [...colors][0] : null;
  }

  // Selects one engine-offered mana_payment option matching a single unambiguous planned source
  // or unambiguous advancing pool/color spend. Fails closed with null on ambiguity or no fit.
  function nextAutoPayOptionId(pendingDecision, plannedSourcesOrIds) {
    if (!pendingDecision || pendingDecision.decision_class !== "mana_payment") return null;
    const options = Array.isArray(pendingDecision.legal_options) ? pendingDecision.legal_options : [];
    const neededColor = singleNeededColor(pendingDecision);
    const poolOpts = options.filter((opt) => {
      if (!opt || opt.option_type !== "mana_pool") return false;
      const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
      return meta.advances_payment !== false;
    });
    if (poolOpts.length === 1 && poolOpts[0].option_id) {
      return String(poolOpts[0].option_id);
    }
    if (poolOpts.length > 1) {
      if (neededColor) {
        const matchingPool = poolOpts.filter((opt) => optionProducedColor(opt) === neededColor);
        if (matchingPool.length === 1 && matchingPool[0].option_id) {
          return String(matchingPool[0].option_id);
        }
      }
      return null;
    }

    const rawPlanned = Array.isArray(plannedSourcesOrIds) ? plannedSourcesOrIds : [];
    const plannedEntries = [];
    for (const entry of rawPlanned) {
      if (typeof entry === "string" && entry) {
        plannedEntries.push({ objectId: entry, assigned: null });
      } else if (entry && typeof entry === "object" && typeof entry.objectId === "string" && entry.objectId) {
        plannedEntries.push({ objectId: entry.objectId, assigned: normalizeManaCode(entry.assigned) });
      }
    }

    const sourceMatches = plannedEntries.map((entry) => ({
      entry,
      forSource: options.filter((opt) => {
        if (!opt || opt.option_type === "cancel_mana_payment" || opt.option_type === "mana_pool") return false;
        return optionSourceId(opt) === entry.objectId;
      })
    }));

    // Pass 1: tap any planned source with a single unambiguous engine option first.
    for (const { forSource } of sourceMatches) {
      if (forSource.length === 1 && forSource[0].option_id) {
        return String(forSource[0].option_id);
      }
    }

    // Pass 2: resolve a multi-option planned source ONLY when an explicit staged color assignment
    // or a single mono-color requirement selects exactly one advancing engine option.
    for (const { entry, forSource } of sourceMatches) {
      if (forSource.length <= 1) continue;
      const wantColor = entry.assigned || neededColor;
      if (!wantColor) continue;
      const matching = forSource.filter((opt) => {
        const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
        return meta.advances_payment !== false && optionProducedColor(opt) === wantColor;
      });
      if (matching.length === 1 && matching[0].option_id) {
        return String(matching[0].option_id);
      }
    }
    return null;
  }

  function matchOptionsForHandCard(cardName, objectId, legalOptions) {
    const out = [];
    for (const opt of legalOptions) {
      if (!opt || opt.option_type === "pass_priority") continue;
      const kind = resolveOptionKind(opt);
      const optSource = optionSourceId(opt);
      const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
      if (objectId && optSource) {
        if (optSource === objectId) out.push({ opt, kind });
        continue;
      }
      if (meta.zone && String(meta.zone).toUpperCase() !== "HAND") continue;
      if (!optSource && (kind === "play_land" || kind === "cast_spell")) {
        const label = String(opt.label || "").trim();
        if (/\bfrom\s+(?:graveyard|exile|command zone)\b/i.test(label)) continue;
        let subject = label.includes(" — ") ? label.split(" — ")[0].trim() : label;
        subject = subject.replace(/^(?:Cast|Play)\s+/i, "").replace(/\s+from\s+hand.*$/i, "").trim();
        if (subject.toLowerCase() === String(cardName || "").toLowerCase()) {
          out.push({ opt, kind });
        }
      }
    }
    return out;
  }

  function buildBlockReason(cardName, fact, playerState, frame, factsMap, handSeat) {
    const isLand = isLandFact(cardName, fact);
    const step = frame && frame.step ? String(frame.step) : "";
    const phase = frame && frame.phase ? String(frame.phase) : "";
    const isOwnTurn = Boolean(frame && handSeat !== undefined && frame.active_seat === handSeat);
    const isOwnMainPhase =
      isOwnTurn &&
      (step === "precombat_main" ||
        step === "postcombat_main" ||
        phase === "precombat_main" ||
        phase === "postcombat_main");
    const stackEmpty = !frame || !Array.isArray(frame.stack) || frame.stack.length === 0;
    const instantSpeed = !isLand && hasFlashOrInstant(fact);

    if (isLand) {
      if (!isOwnMainPhase || !stackEmpty) {
        return {
          reasonClass: "phase",
          badgeIcon: "⏳",
          badgeLabel: "Phase",
          reasonText: "Lands can only be played in your own main phase with an empty stack."
        };
      }
      return {
        reasonClass: "land_drop",
        badgeIcon: "⛰",
        badgeLabel: "Land drop",
        reasonText: "No land drop left (you have already played a land this turn)."
      };
    }

    if (!instantSpeed && (!isOwnMainPhase || !stackEmpty)) {
      return {
        reasonClass: "phase",
        badgeIcon: "⏳",
        badgeLabel: "Phase",
        reasonText: "Only in your own main phase with an empty stack (no instant/flash)."
      };
    }

    const manaPreview = buildManaPreview(cardName, fact, playerState, null, factsMap);
    if (manaPreview.hasCost && !manaPreview.canCoverApprox && manaPreview.missingText) {
      return {
        reasonClass: "mana",
        badgeIcon: "💧",
        badgeLabel: "Mana missing",
        reasonText: `Mana still missing: ${manaPreview.missingText}`,
        manaPreview
      };
    }

    return {
      reasonClass: "target_or_condition",
      badgeIcon: "🎯",
      badgeLabel: "Condition",
      reasonText: "No legal target, or a spell/activation condition is not met according to the engine.",
      manaPreview
    };
  }

  function classifyHandCards(handNames, handIds, ctx) {
    const names = Array.isArray(handNames) ? handNames : [];
    const ids = Array.isArray(handIds) ? handIds : [];
    const info = ctx && typeof ctx === "object" ? ctx : {};
    const frame = info.frame || null;
    const handSeat = info.handSeat;
    const humanSeats = Array.isArray(info.humanSeats) ? info.humanSeats : [];
    const facts = info.facts && typeof info.facts === "object" ? info.facts : {};
    const pending = info.pendingDecision || null;
    const snapshot = info.lastOwnPriority || null;
    const stagedObjectId = info.stagedObjectId || null;

    const players = frame && Array.isArray(frame.players) ? frame.players : [];
    const playerState = players.find((p) => p && p.seat === handSeat) || null;
    const activeSeat = frame ? frame.active_seat : null;
    const step = frame && frame.step ? String(frame.step) : "";
    const isOwnTurn = activeSeat === handSeat;
    const isOwnMain =
      isOwnTurn && (step === "precombat_main" || step === "postcombat_main" || frame.phase === "precombat_main" || frame.phase === "postcombat_main");

    const isControlledByHuman = Boolean(
      pending &&
      humanSeats.includes(pending.seat) &&
      Number.isInteger(pending.acting_for_seat) &&
      pending.acting_for_seat === handSeat
    );
    const hasLiveOwnPriority = Boolean(
      pending &&
      (pending.seat === handSeat || isControlledByHuman) &&
      pending.decision_class === "priority" &&
      Array.isArray(pending.legal_options)
    );
    const currentStackCount = frame && Array.isArray(frame.stack) ? frame.stack.length : 0;
    const hasSameWindowSnapshot = Boolean(
      !hasLiveOwnPriority &&
      isOwnTurn &&
      snapshot &&
      snapshot.seat === handSeat &&
      snapshot.turn === (frame ? frame.turn : null) &&
      snapshot.step === step &&
      (snapshot.stackCount ?? 0) === currentStackCount &&
      Array.isArray(snapshot.legal_options) &&
      snapshot.legal_options.length > 0
    );

    const effectiveOptions = hasLiveOwnPriority
      ? pending.legal_options
      : hasSameWindowSnapshot
        ? snapshot.legal_options
        : [];
    const engineEvaluatedHere = hasLiveOwnPriority || hasSameWindowSnapshot;

    return names.map((name, index) => {
      const objectId = ids[index] || null;
      const fact = facts[name] || null;
      const isHumanOwn = humanSeats.includes(handSeat) || isControlledByHuman;
      const isStaged = Boolean(stagedObjectId && objectId && stagedObjectId === objectId);

      if (!isHumanOwn && frame) {
        return {
          name,
          objectId,
          status: "waiting",
          actionKind: null,
          optionIds: [],
          primaryOptionId: null,
          badgeIcon: "👁",
          badgeLabel: "View",
          reasonClass: "waiting",
          reasonText: "Hand card of this seat (view only).",
          playableNow: false,
          manaPreview: buildManaPreview(name, fact, playerState, pending, facts)
        };
      }

      if (engineEvaluatedHere) {
        const matched = matchOptionsForHandCard(name, objectId, effectiveOptions);
        if (matched.length > 0) {
          const multiple = matched.length > 1;
          const primary = matched[0];
          const isLandPlay = !multiple && primary.kind === "play_land";
          const isCast = !multiple && primary.kind === "cast_spell";
          const preview = buildManaPreview(name, fact, playerState, pending, facts);
          return {
            name,
            objectId,
            status: isStaged ? "staged" : "playable",
            actionKind: multiple ? "multiple" : primary.kind,
            optionIds: matched.map((m) => String(m.opt.option_id)),
            primaryOptionId: multiple ? null : String(primary.opt.option_id),
            badgeIcon: isStaged ? "💠" : isLandPlay ? "⛰" : isCast ? "✦" : "⚡",
            badgeLabel: isStaged
              ? "Staged"
              : multiple
                ? `${matched.length} actions`
                : isLandPlay
                  ? "Play land"
                  : isCast
                    ? "Playable"
                    : "Ability",
            reasonClass: null,
            reasonText: hasLiveOwnPriority
              ? (multiple
                  ? `${matched.length} legal actions offered by the rules engine — click to choose.`
                  : "Offered as legal by the rules engine right now.")
              : "Playable in the current main-phase window according to the last engine priority.",
            playableNow: hasLiveOwnPriority,
            manaPreview: preview
          };
        }

        const block = buildBlockReason(name, fact, playerState, frame, facts, handSeat);
        return {
          name,
          objectId,
          status: isStaged ? "staged" : "blocked",
          actionKind: null,
          optionIds: [],
          primaryOptionId: null,
          badgeIcon: isStaged ? "💠" : block.badgeIcon,
          badgeLabel: isStaged ? "Staged" : block.badgeLabel,
          reasonClass: block.reasonClass,
          reasonText: isStaged ? "Spell in staging — payment is in progress or was taken back." : block.reasonText,
          playableNow: false,
          manaPreview: block.manaPreview || buildManaPreview(name, fact, playerState, pending, facts)
        };
      }

      // No live priority snapshot for this window yet: NEVER invent playability; display honest waiting/blocked hint.
      const manaPreview = buildManaPreview(name, fact, playerState, pending, facts);
      if (isOwnMain) {
        const block = buildBlockReason(name, fact, playerState, frame, facts, handSeat);
        if (block.reasonClass === "mana") {
          return {
            name,
            objectId,
            status: "blocked",
            actionKind: null,
            optionIds: [],
            primaryOptionId: null,
            badgeIcon: block.badgeIcon,
            badgeLabel: block.badgeLabel,
            reasonClass: "mana",
            reasonText: block.reasonText,
            playableNow: false,
            manaPreview
          };
        }
        return {
          name,
          objectId,
          status: isStaged ? "staged" : "waiting",
          actionKind: null,
          optionIds: [],
          primaryOptionId: null,
          badgeIcon: isStaged ? "💠" : "⏸",
          badgeLabel: isStaged ? "Staged" : "Own main phase",
          reasonClass: "waiting",
          reasonText: isStaged
            ? "Spell staged — payment or target selection is in progress."
            : "Own main phase — waiting for the engine's priority window.",
          playableNow: false,
          manaPreview
        };
      }

      return {
        name,
        objectId,
        status: isStaged ? "staged" : "waiting",
        actionKind: null,
        optionIds: [],
        primaryOptionId: null,
        badgeIcon: isStaged ? "💠" : "⏳",
        badgeLabel: isStaged ? "Staged" : (isOwnTurn ? "Other phase" : "Opponent turn"),
        reasonClass: "phase",
        reasonText: isOwnTurn
          ? "Other phase or open stack — no active main-phase priority."
          : "Opponent's turn — waiting for your own priority.",
        playableNow: false,
        manaPreview
      };
    });
  }

  // --- Near-hand dock (#1936, MP-06 partial form) ---------------------------------------------
  // The dock is a read-only projection of one frame: the command zone of the hand owner and the
  // tray of playable cards that are NOT in hand. Which zone a playable object sits in is decided
  // ONLY by a frame join: a legal option's source_object_id is looked up in the zone arrays of
  // the same frame's player row (Bridge-Schema-Audit #1933 Q4: the priority options themselves
  // carry no zone field). Option labels and option metadata.zone are deliberately ignored here —
  // the old label/regex derivation ("… from exile") is replaced by this join, so a misleading
  // label can never move a card into the wrong tray, and an option whose source joins to no
  // published zone (or to hand/battlefield) produces no tray entry at all (fail closed).
  // buildZoneIndex scans the zones in this order and the first zone publishing an
  // object_id wins. A published frame puts one object in exactly one zone, so a
  // duplicate id cannot occur; the order only pins that unreachable case, and it
  // stays fail-closed for the tray (a battlefield win produces no tray entry).
  const NEAR_DOCK_ZONES = ["battlefield", "hand", "command", "graveyard", "exile"];
  const TRAY_ZONE_LABELS = { exile: "Exile", graveyard: "Graveyard" };

  // Zone entries of one player row, normalised over both published shapes: pilot_state rows
  // carry card objects ({name, object_id}), the page frame carries name arrays with a parallel
  // `<zone>_ids` array (battlefield rows are objects there too).
  function zoneEntries(player, zone) {
    if (!player || typeof player !== "object") return [];
    const raw = Array.isArray(player[zone]) ? player[zone] : [];
    const ids = Array.isArray(player[`${zone}_ids`]) ? player[`${zone}_ids`] : [];
    return raw.map((entry, at) => {
      if (entry && typeof entry === "object") {
        return {
          name: typeof entry.name === "string" ? entry.name : null,
          objectId: typeof entry.object_id === "string" ? entry.object_id : null
        };
      }
      return {
        name: typeof entry === "string" ? entry : null,
        objectId: typeof ids[at] === "string" ? ids[at] : null
      };
    });
  }

  // object_id -> {zone, name} over every published zone array of this player in this frame.
  function buildZoneIndex(player) {
    const index = {};
    for (const zone of NEAR_DOCK_ZONES) {
      for (const entry of zoneEntries(player, zone)) {
        if (entry.objectId && !(entry.objectId in index)) {
          index[entry.objectId] = { zone, name: entry.name, objectId: entry.objectId };
        }
      }
    }
    return index;
  }

  // Builds the near-hand dock model for one seat.
  //   player:      the frame row of the hand owner (zone arrays + parallel id arrays, or
  //                pilot_state card objects).
  //   legalOptions: the engine's legal_options of the current priority decision for this seat
  //                (empty when there is no live decision: then the tray stays empty, because
  //                playability without an engine offer is unknown, never guessed).
  //   commanders:  this seat's commander rows as derived from pilot_state.commander_status
  //                ([{name, casts}] — casts is the engine-published count or null; commander
  //                data comes only from commander_status, #1933 Q9).
  // Commander tax honesty (#1169 doctrine): this module never derives a tax — in particular it
  // is NOT computed from the cast count. A command entry carries the tax only when the engine
  // published it (commander_status[].commander_tax, read from the Rules Core's own cost rule by
  // the bridge): tax is an integer and taxKnown true. Otherwise tax: null / taxKnown: false and
  // the page renders "Commander tax unknown".
  function buildNearHandDock(player, legalOptions, commanders) {
    const options = Array.isArray(legalOptions) ? legalOptions : [];
    const index = buildZoneIndex(player);
    const castsByName = new Map();
    for (const c of Array.isArray(commanders) ? commanders : []) {
      if (!c || typeof c.name !== "string") continue;
      if (!castsByName.has(c.name)) castsByName.set(c.name, []);
      castsByName.get(c.name).push({
        casts: Number.isInteger(c.casts) ? c.casts : null,
        tax: Number.isInteger(c.tax) && c.tax >= 0 ? c.tax : null,
      });
    }
    const command = zoneEntries(player, "command").map((entry) => {
      const queue = entry.name ? castsByName.get(entry.name) : null;
      const published = queue && queue.length ? queue.shift() : { casts: null, tax: null };
      return {
        name: entry.name,
        objectId: entry.objectId,
        casts: published.casts,
        tax: published.tax,
        taxKnown: published.tax !== null,
        optionIds: [],
        primaryOptionId: null,
        actionKind: null
      };
    });
    const commandById = new Map(command.filter((e) => e.objectId).map((e) => [e.objectId, e]));
    const castables = [];
    const castableById = new Map();
    for (const opt of options) {
      if (!opt || typeof opt !== "object" || opt.option_type === "pass_priority") continue;
      const sourceId = optionSourceId(opt);
      if (!sourceId) continue;
      const joined = index[sourceId];
      if (!joined) continue;
      if (joined.zone === "command") {
        const entry = commandById.get(sourceId);
        if (!entry) continue;
        entry.optionIds.push(String(opt.option_id));
        if (entry.optionIds.length > 1) {
          entry.primaryOptionId = null;
          entry.actionKind = "multiple";
        } else if (!entry.primaryOptionId) {
          entry.primaryOptionId = String(opt.option_id);
          entry.actionKind = resolveOptionKind(opt);
        }
        continue;
      }
      if (!(joined.zone in TRAY_ZONE_LABELS)) continue;
      let entry = castableById.get(sourceId);
      if (!entry) {
        entry = {
          name: joined.name,
          objectId: sourceId,
          zone: joined.zone,
          zoneLabel: TRAY_ZONE_LABELS[joined.zone],
          optionIds: [],
          primaryOptionId: null,
          actionKind: null
        };
        castableById.set(sourceId, entry);
        castables.push(entry);
      }
      entry.optionIds.push(String(opt.option_id));
      if (entry.optionIds.length > 1) {
        entry.primaryOptionId = null;
        entry.actionKind = "multiple";
      } else if (!entry.primaryOptionId) {
        entry.primaryOptionId = String(opt.option_id);
        entry.actionKind = resolveOptionKind(opt);
      }
    }
    return { command, castables };
  }
  const handScrollStates = new WeakMap();
  const handHoverStates = new WeakMap();
  const handPortalStates = new WeakMap();

  function handEnvironment(options) {
    const opts = options || {};
    const win = opts.window || (typeof window !== "undefined" ? window : null);
    const doc = opts.document || (win && win.document) || (typeof document !== "undefined" ? document : null);
    return { win, doc };
  }

  function setStyle(el, property, value) {
    if (!el || !el.style) return;
    if (typeof el.style.setProperty === "function") el.style.setProperty(property, value);
    else el.style[property] = value;
  }

  function rectOf(el) {
    if (el && typeof el.getBoundingClientRect === "function") return el.getBoundingClientRect();
    return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
  }

  function handCards(handEl) {
    if (!handEl) return [];
    if (typeof handEl.querySelectorAll === "function") {
      return Array.from(handEl.querySelectorAll(".hand-card"));
    }
    return Array.from(handEl.children || []).filter((el) => el.classList && el.classList.contains("hand-card"));
  }

  function clamp(value, minimum, maximum) {
    return Math.max(minimum, Math.min(Math.max(minimum, maximum), value));
  }

  function getHandPortal(doc) {
    if (!doc || !doc.body) return null;
    let portalState = handPortalStates.get(doc);
    if (portalState) return portalState;
    const portal = doc.createElement("div");
    portal.className = "hand-hover-portal";
    portal.hidden = true;
    portal.setAttribute("aria-hidden", "true");
    portal.setAttribute("data-hand-portal", "1");
    doc.body.append(portal);
    portalState = { portal, clone: null, owner: null };
    handPortalStates.set(doc, portalState);
    return portalState;
  }

  function hideHandPortal(explicitDocument) {
    const doc = explicitDocument || (typeof document !== "undefined" ? document : null);
    const portalState = doc ? handPortalStates.get(doc) : null;
    if (!portalState) return;
    if (portalState.owner) portalState.owner.active = null;
    portalState.owner = null;
    portalState.clone = null;
    portalState.portal.hidden = true;
    portalState.portal.classList.remove("is-visible");
    portalState.portal.replaceChildren();
  }

  function positionHandPortal(hoverState) {
    const portalState = getHandPortal(hoverState.doc);
    const entry = hoverState.active;
    if (!portalState || !entry) return;
    const rect = rectOf(entry.card);
    // The clone starts in a fixed shrink-to-fit parent and can be smaller than the real tile.
    // Always size the portal from the original, untransformed hand card instead.
    const baseWidth = rect.width || entry.card.offsetWidth || HAND_CARD_WIDTH_PX;
    const baseHeight = rect.height || entry.card.offsetHeight || 158;
    const width = baseWidth * HAND_HOVER_SCALE;
    const height = baseHeight * HAND_HOVER_SCALE;
    const viewportWidth = hoverState.win.innerWidth || 1280;
    const viewportHeight = hoverState.win.innerHeight || 720;
    const center = rect.left + rect.width / 2;
    const visualLeft = clamp(center - width / 2, 8, viewportWidth - width - 8);
    const above = rect.top - height - 12;
    const below = rect.bottom + 12;
    const preferredTop = above >= 8 ? above : below;
    const visualTop = clamp(preferredTop, 8, viewportHeight - height - 8);
    // The fixed portal scales around its centre: position its unscaled box so the transformed
    // bounds, not merely the CSS left/top values, remain inside the viewport.
    const left = visualLeft + (width - baseWidth) / 2;
    const top = visualTop + (height - baseHeight) / 2;
    setStyle(portalState.portal, "left", `${Math.round(left)}px`);
    setStyle(portalState.portal, "top", `${Math.round(top)}px`);
    setStyle(portalState.portal, "width", `${baseWidth}px`);
    setStyle(portalState.portal, "height", `${baseHeight}px`);
  }

  function showHandPortal(hoverState, entry) {
    const portalState = getHandPortal(hoverState.doc);
    if (!portalState || !entry) return;
    const changed = portalState.owner !== hoverState || hoverState.active !== entry;
    hoverState.active = entry;
    portalState.owner = hoverState;
    if (changed) {
      const clone = entry.card.cloneNode(true);
      clone.classList.add("hand-hover-clone");
      clone.setAttribute("aria-hidden", "true");
      clone.removeAttribute("id");
      clone.removeAttribute("data-object-id");
      clone.removeAttribute("data-draggable");
      clone.removeAttribute("data-zoom-name");
      for (const node of [clone, ...Array.from(clone.querySelectorAll("*"))]) {
        node.removeAttribute("id");
        node.removeAttribute("data-object-id");
        node.removeAttribute("data-draggable");
        node.removeAttribute("data-zoom-name");
        if (typeof node.tabIndex === "number" || node.tagName === "BUTTON") node.tabIndex = -1;
      }
      portalState.clone = clone;
      portalState.portal.replaceChildren(clone);
    }
    portalState.portal.hidden = false;
    positionHandPortal(hoverState);
    if (changed) {
      portalState.portal.classList.remove("is-visible");
      hoverState.requestFrame(() => {
        if (portalState.owner === hoverState && hoverState.active === entry && !portalState.portal.hidden) {
          portalState.portal.classList.add("is-visible");
        }
      });
    }
  }
  function measureHandHover(hoverState) {
    const handRect = rectOf(hoverState.handEl);
    const scrollLeft = Number(hoverState.handEl.scrollLeft) || 0;
    hoverState.handRect = handRect;
    hoverState.entries = handCards(hoverState.handEl).map((card, index) => {
      const rect = rectOf(card);
      const left = rect.left - handRect.left + scrollLeft;
      return { card, index, left, right: left + (rect.width || card.offsetWidth || HAND_CARD_WIDTH_PX) };
    });
  }

  function updateHandHover(hoverState) {
    if (hoverState.handEl.classList.contains("hand-scroll-dragging")) {
      hideHandPortal(hoverState.doc);
      return;
    }
    if (!hoverState.lastPointer) return;
    const pointer = hoverState.lastPointer;
    const rect = hoverState.handRect;
    if (pointer.clientY < rect.top || pointer.clientY > rect.bottom) {
      hideHandPortal(hoverState.doc);
      return;
    }
    const contentX = pointer.clientX - rect.left + (Number(hoverState.handEl.scrollLeft) || 0);
    let hit = null;
    for (const entry of hoverState.entries) {
      if (contentX >= entry.left && contentX < entry.right) hit = entry;
    }
    if (!hit) {
      hideHandPortal(hoverState.doc);
      return;
    }
    if (hoverState.active !== hit) showHandPortal(hoverState, hit);
    else positionHandPortal(hoverState);
  }

  function scheduleHandHover(hoverState) {
    if (hoverState.framePending || !hoverState.lastPointer) return;
    hoverState.framePending = true;
    hoverState.requestFrame(() => {
      hoverState.framePending = false;
      updateHandHover(hoverState);
    });
  }

  function refreshHandHover(handEl, remeasure = false) {
    const hoverState = handHoverStates.get(handEl);
    if (!hoverState) return;
    if (remeasure) measureHandHover(hoverState);
    if (hoverState.lastPointer) scheduleHandHover(hoverState);
    else if (hoverState.active) positionHandPortal(hoverState);
  }

  function bindHandHover(handEl, options) {
    const { win, doc } = handEnvironment(options);
    if (!handEl || !win || !doc) return () => {};
    let hoverState = handHoverStates.get(handEl);
    if (!hoverState) {
      hoverState = {
        handEl,
        win,
        doc,
        entries: [],
        handRect: rectOf(handEl),
        active: null,
        lastPointer: null,
        framePending: false,
        requestFrame: (fn) => (typeof win.requestAnimationFrame === "function" ? win.requestAnimationFrame(fn) : fn())
      };
      handHoverStates.set(handEl, hoverState);
      handEl.addEventListener("pointermove", (event) => {
        if (event.pointerType === "touch") return;
        hoverState.lastPointer = { clientX: event.clientX, clientY: event.clientY };
        scheduleHandHover(hoverState);
      });
      handEl.addEventListener("pointerleave", () => {
        hoverState.lastPointer = null;
        hideHandPortal(doc);
      });
      handEl.addEventListener("focusin", (event) => {
        const card = event.target && typeof event.target.closest === "function" ? event.target.closest(".hand-card") : null;
        const entry = hoverState.entries.find((candidate) => candidate.card === card);
        if (!entry) return;
        hoverState.lastPointer = null;
        showHandPortal(hoverState, entry);
      });
      handEl.addEventListener("focusout", (event) => {
        if (event.relatedTarget && typeof handEl.contains === "function" && handEl.contains(event.relatedTarget)) return;
        hideHandPortal(doc);
      });
    }
    hideHandPortal(doc);
    measureHandHover(hoverState);
    return () => refreshHandHover(handEl, true);
  }
  function measureHandTray(handEl, win) {
    let width = Number(handEl.clientWidth) || rectOf(handEl).width || (win && win.innerWidth) || 1280;
    if (win && typeof win.getComputedStyle === "function") {
      const computed = win.getComputedStyle(handEl);
      width -= (parseFloat(computed.paddingLeft) || 0) + (parseFloat(computed.paddingRight) || 0);
    }
    return Math.max(1, width);
  }

  function measureHandCardWidth(handEl, win) {
    const first = handCards(handEl)[0];
    const width = first && (first.offsetWidth || rectOf(first).width);
    return width || (win && win.innerWidth <= 820 ? 108 : HAND_CARD_WIDTH_PX);
  }

  function updateHandVisibility(scrollState) {
    const { handEl, geometry, controls } = scrollState;
    if (!geometry) return;
    const trayWidth = measureHandTray(handEl, scrollState.win);
    const current = Number(handEl.scrollLeft) || 0;
    let counts = handHiddenCounts(geometry, trayWidth, current);
    if (current > counts.maxScroll) handEl.scrollLeft = counts.maxScroll;
    if (!geometry.overflow && current !== 0) handEl.scrollLeft = 0;
    const actualScroll = Number(handEl.scrollLeft) || 0;
    counts = handHiddenCounts(geometry, trayWidth, actualScroll);
    if (controls) {
      controls.wrap.hidden = !geometry.overflow;
      controls.left.disabled = actualScroll <= 0;
      controls.right.disabled = actualScroll >= counts.maxScroll - 1;
      controls.counter.textContent = `${counts.left} hidden left · ${counts.right} hidden right`;
    }
    handEl.setAttribute("aria-description", geometry.overflow
      ? `${counts.left} cards hidden on the left and ${counts.right} cards hidden on the right. Scroll horizontally with the mouse wheel, dragging, or the arrow keys.`
      : `All ${geometry.count} hand cards are visible.`);
    refreshHandHover(handEl);
  }

  function scrollHandTo(scrollState, target, smooth = true) {
    const { handEl, geometry } = scrollState;
    if (!geometry || !geometry.overflow) return;
    const trayWidth = measureHandTray(handEl, scrollState.win);
    const maximum = Math.max(0, geometry.contentWidth - trayWidth);
    const left = clamp(target, 0, maximum);
    const reduced = scrollState.win.matchMedia && scrollState.win.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (typeof handEl.scrollTo === "function") {
      handEl.scrollTo({ left, behavior: smooth && !reduced ? "smooth" : "auto" });
    } else {
      handEl.scrollLeft = left;
    }
    updateHandVisibility(scrollState);
  }

  function scrollHandBy(scrollState, direction, page = false) {
    const trayWidth = measureHandTray(scrollState.handEl, scrollState.win);
    const amount = page ? trayWidth : Math.max(scrollState.geometry.cardWidth, scrollState.geometry.strip * 3);
    scrollHandTo(scrollState, (Number(scrollState.handEl.scrollLeft) || 0) + direction * amount);
  }

  function ensureHandControls(scrollState, host) {
    const { doc, handEl } = scrollState;
    if (!doc || !host) return;
    if (!scrollState.controls) {
      const wrap = doc.createElement("div");
      wrap.className = "hand-scroll-controls";
      const left = doc.createElement("button");
      left.type = "button";
      left.className = "hand-scroll-btn hand-scroll-left";
      left.textContent = "←";
      left.setAttribute("aria-label", "Scroll hand cards left");
      const counter = doc.createElement("span");
      counter.className = "hand-scroll-count";
      counter.setAttribute("role", "status");
      counter.setAttribute("aria-live", "polite");
      const right = doc.createElement("button");
      right.type = "button";
      right.className = "hand-scroll-btn hand-scroll-right";
      right.textContent = "→";
      right.setAttribute("aria-label", "Scroll hand cards right");
      left.addEventListener("click", () => scrollHandBy(scrollState, -1));
      right.addEventListener("click", () => scrollHandBy(scrollState, 1));
      wrap.append(left, counter, right);
      scrollState.controls = { wrap, left, counter, right };
    }
    host.append(scrollState.controls.wrap);
    handEl.setAttribute("aria-controls", scrollState.controls.wrap.id || "hand-scroll-controls");
    if (!scrollState.controls.wrap.id) scrollState.controls.wrap.id = "hand-scroll-controls";
  }
  function bindHandScrolling(handEl, controlsHost, count, options) {
    const { win, doc } = handEnvironment(options);
    if (!handEl || !win) return () => {};
    let scrollState = handScrollStates.get(handEl);
    if (!scrollState) {
      scrollState = {
        handEl,
        win,
        doc,
        count: 0,
        geometry: null,
        controls: null,
        drag: null,
        suppressClickUntil: 0,
        sync: null
      };
      handScrollStates.set(handEl, scrollState);
      handEl.tabIndex = 0;
      handEl.setAttribute("role", "region");
      handEl.setAttribute("aria-label", "Hand cards, horizontally scrollable");
      handEl.setAttribute("aria-keyshortcuts", "ArrowLeft ArrowRight Home End PageUp PageDown");
      handEl.addEventListener("scroll", () => updateHandVisibility(scrollState));
      handEl.addEventListener("wheel", (event) => {
        if (!scrollState.geometry || !scrollState.geometry.overflow) return;
        const delta = Math.abs(event.deltaX || 0) > Math.abs(event.deltaY || 0) ? event.deltaX : event.deltaY;
        if (!delta) return;
        const trayWidth = measureHandTray(handEl, win);
        const maximum = Math.max(0, scrollState.geometry.contentWidth - trayWidth);
        const previous = Number(handEl.scrollLeft) || 0;
        const next = clamp(previous + delta, 0, maximum);
        if (next === previous) return;
        event.preventDefault();
        handEl.scrollLeft = next;
        updateHandVisibility(scrollState);
      }, { passive: false });
      handEl.addEventListener("keydown", (event) => {
        if (!scrollState.geometry || !scrollState.geometry.overflow) return;
        if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          event.preventDefault();
          scrollHandBy(scrollState, event.key === "ArrowLeft" ? -1 : 1);
        } else if (event.key === "PageUp" || event.key === "PageDown") {
          event.preventDefault();
          scrollHandBy(scrollState, event.key === "PageUp" ? -1 : 1, true);
        } else if (event.key === "Home" || event.key === "End") {
          event.preventDefault();
          const trayWidth = measureHandTray(handEl, win);
          scrollHandTo(scrollState, event.key === "Home" ? 0 : scrollState.geometry.contentWidth - trayWidth);
        }
      });
      handEl.addEventListener("pointerdown", (event) => {
        if ((event.button !== undefined && event.button !== 0) || !scrollState.geometry || !scrollState.geometry.overflow) return;
        const target = event.target;
        if (target && typeof target.closest === "function" && target.closest(".hand-zoom-btn,.hand-scroll-controls,[data-draggable='1'],[data-no-hand-drag]")) return;
        scrollState.drag = {
          pointerId: event.pointerId,
          startX: event.clientX,
          startY: event.clientY,
          startScroll: Number(handEl.scrollLeft) || 0,
          active: false
        };
      });
      handEl.addEventListener("pointermove", (event) => {
        const drag = scrollState.drag;
        if (!drag || drag.pointerId !== event.pointerId) return;
        const dx = event.clientX - drag.startX;
        const dy = event.clientY - drag.startY;
        if (!drag.active && Math.max(Math.abs(dx), Math.abs(dy)) < 6) return;
        if (!drag.active && Math.abs(dy) > Math.abs(dx)) {
          scrollState.drag = null;
          return;
        }
        if (!drag.active && Math.abs(dx) < Math.abs(dy) * 1.2) return;
        if (!drag.active) {
          drag.active = true;
          handEl.classList.add("hand-scroll-dragging");
          if (typeof handEl.setPointerCapture === "function") handEl.setPointerCapture(event.pointerId);
          hideHandPortal(doc);
        }
        event.preventDefault();
        const trayWidth = measureHandTray(handEl, win);
        const maximum = Math.max(0, scrollState.geometry.contentWidth - trayWidth);
        handEl.scrollLeft = clamp(drag.startScroll - dx, 0, maximum);
        updateHandVisibility(scrollState);
      });
      const finishDrag = (event) => {
        const drag = scrollState.drag;
        if (!drag || (event.pointerId !== undefined && drag.pointerId !== event.pointerId)) return;
        if (drag.active) {
          scrollState.suppressClickUntil = Date.now() + 250;
          if (typeof handEl.releasePointerCapture === "function" && typeof handEl.hasPointerCapture === "function" && handEl.hasPointerCapture(drag.pointerId)) {
            handEl.releasePointerCapture(drag.pointerId);
          }
        }
        handEl.classList.remove("hand-scroll-dragging");
        scrollState.drag = null;
      };
      handEl.addEventListener("pointerup", finishDrag);
      handEl.addEventListener("pointercancel", finishDrag);
      handEl.addEventListener("lostpointercapture", finishDrag);
      handEl.addEventListener("click", (event) => {
        if (Date.now() >= scrollState.suppressClickUntil) return;
        scrollState.suppressClickUntil = 0;
        event.preventDefault();
        event.stopPropagation();
        if (typeof event.stopImmediatePropagation === "function") event.stopImmediatePropagation();
      }, true);
      win.addEventListener("resize", () => scrollState.sync());
    }
    scrollState.count = Math.max(0, Number(count) || 0);
    scrollState.sync = () => {
      scrollState.drag = null;
      handEl.classList.remove("hand-scroll-dragging");
      const trayWidth = measureHandTray(handEl, win);
      const cardWidth = measureHandCardWidth(handEl, win);
      scrollState.geometry = handDensity(scrollState.count, trayWidth, cardWidth);
      setStyle(handEl, "--hand-card-width", `${cardWidth}px`);
      setStyle(handEl, "--hand-strip", `${scrollState.geometry.strip}px`);
      handEl.dataset.handCount = String(scrollState.count);
      handEl.dataset.handStrip = String(Math.round(scrollState.geometry.strip * 100) / 100);
      handEl.dataset.handOverflow = scrollState.geometry.overflow ? "1" : "0";
      handEl.classList.toggle("hand-overflow", scrollState.geometry.overflow);
      updateHandVisibility(scrollState);
      refreshHandHover(handEl, true);
    };
    ensureHandControls(scrollState, controlsHost);
    scrollState.sync();
    return scrollState.sync;
  }

  return {
    CANCEL_PAYMENT_LABEL: "Take back payment (Undo)",
    CANCEL_PAYMENT_HINT: "Payment taken back — the spell stays in staging; sources can be chosen again.",
    HAND_MIN_STRIP_PX,
    HAND_CARD_WIDTH_PX,
    HAND_HOVER_SCALE,
    handDensity,
    handHiddenCounts,
    bindHandScrolling,
    bindHandHover,
    hideHandPortal,
    parseManaCost,
    buildManaPreview,
    findCancelManaOption,
    nextAutoPayOptionId,
    classifyHandCards,
    buildZoneIndex,
    buildNearHandDock
  };
})();
if (typeof globalThis !== "undefined") globalThis.StudioHandUX = StudioHandUX;
if (typeof module !== "undefined") module.exports = StudioHandUX;
