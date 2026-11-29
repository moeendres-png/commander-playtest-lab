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

  function fanDensityClass(count) {
    const n = Number(count) || 0;
    if (n <= 4) return "fan-sparse";
    if (n <= 7) return "fan-normal";
    if (n <= 10) return "fan-compact";
    if (n <= 13) return "fan-dense";
    return "fan-ultra";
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

  // Selects one engine-offered mana_payment option matching a single unambiguous planned source
  // or single advancing pool spend. Fails closed with null on ambiguity or no fit.
  function nextAutoPayOptionId(pendingDecision, plannedSourceIds) {
    if (!pendingDecision || pendingDecision.decision_class !== "mana_payment") return null;
    const options = Array.isArray(pendingDecision.legal_options) ? pendingDecision.legal_options : [];
    const poolOpts = options.filter((opt) => {
      if (!opt || opt.option_type !== "mana_pool") return false;
      const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
      return meta.advances_payment !== false;
    });
    if (poolOpts.length === 1 && poolOpts[0].option_id) {
      return String(poolOpts[0].option_id);
    }
    if (poolOpts.length > 1) {
      return null;
    }

    const plannedList = Array.isArray(plannedSourceIds) ? plannedSourceIds.filter(Boolean) : [];
    for (const plannedId of plannedList) {
      const forSource = options.filter((opt) => {
        if (!opt || opt.option_type === "cancel_mana_payment" || opt.option_type === "mana_pool") return false;
        return optionSourceId(opt) === plannedId;
      });
      if (forSource.length === 1 && forSource[0].option_id) {
        return String(forSource[0].option_id);
      }
      if (forSource.length > 1) {
        return null;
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

    const hasLiveOwnPriority = Boolean(
      pending &&
      pending.seat === handSeat &&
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
      const isHumanOwn = humanSeats.includes(handSeat);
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
          const primary = matched[0];
          const isLandPlay = primary.kind === "play_land";
          const isCast = primary.kind === "cast_spell";
          const preview = buildManaPreview(name, fact, playerState, pending, facts);
          return {
            name,
            objectId,
            status: isStaged ? "staged" : "playable",
            actionKind: primary.kind,
            optionIds: matched.map((m) => String(m.opt.option_id)),
            primaryOptionId: String(primary.opt.option_id),
            badgeIcon: isStaged ? "💠" : isLandPlay ? "⛰" : isCast ? "✦" : "⚡",
            badgeLabel: isStaged ? "Staged" : isLandPlay ? "Play land" : isCast ? "Playable" : "Ability",
            reasonClass: null,
            reasonText: hasLiveOwnPriority
              ? "Offered as legal by the rules engine right now."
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
  // Commander tax honesty (#1169 doctrine): the engine publishes NO commander tax and this
  // module never derives one — in particular tax is NOT computed from the cast count. Every
  // command entry therefore carries tax: null / taxKnown: false, and the page renders
  // "Commander tax unknown". A "+N tax" display becomes possible only when the engine itself
  // publishes a tax value; until then any such number would be invented.
  function buildNearHandDock(player, legalOptions, commanders) {
    const options = Array.isArray(legalOptions) ? legalOptions : [];
    const index = buildZoneIndex(player);
    const castsByName = new Map();
    for (const c of Array.isArray(commanders) ? commanders : []) {
      if (!c || typeof c.name !== "string") continue;
      if (!castsByName.has(c.name)) castsByName.set(c.name, []);
      castsByName.get(c.name).push(Number.isInteger(c.casts) ? c.casts : null);
    }
    const command = zoneEntries(player, "command").map((entry) => {
      const queue = entry.name ? castsByName.get(entry.name) : null;
      return {
        name: entry.name,
        objectId: entry.objectId,
        casts: queue && queue.length ? queue.shift() : null,
        tax: null,
        taxKnown: false,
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
        if (!entry.primaryOptionId) {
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
      if (!entry.primaryOptionId) {
        entry.primaryOptionId = String(opt.option_id);
        entry.actionKind = resolveOptionKind(opt);
      }
    }
    return { command, castables };
  }

  return {
    CANCEL_PAYMENT_LABEL: "Take back payment (Undo)",
    CANCEL_PAYMENT_HINT: "Payment taken back — the spell stays in staging; sources can be chosen again.",
    fanDensityClass,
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
