(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.StudioCombatPreviewUX = api;
})(typeof globalThis !== "undefined" ? globalThis : window, function () {
  "use strict";

  const PRE_DAMAGE_COMBAT_STEPS = new Set([
    "begin_combat",
    "declare_attackers",
    "declare_blockers"
  ]);

  const POST_DAMAGE_COMBAT_STEPS = new Set([
    "first_combat_damage",
    "combat_damage"
  ]);

  const COMPLEX_COMBAT_PATTERNS = [
    { re: /\bprevent\b[^.\n]{0,80}\bdamage\b/i, reason: "Damage prevention in the card text" },
    { re: /\bverhinder[nt]?\b[^.\n]{0,80}\bschad/i, reason: "Damage prevention in the card text" },
    { re: /\bassigns? no combat damage\b/i, reason: "Modified combat damage assignment" },
    { re: /\b(?:instead\b[^.\n]{0,80}\bdamage|damage\b[^.\n]{0,120}\binstead)\b/i, reason: "Replacement effect for combat damage" },
    { re: /\b(?:double|twice|triple)\b[^.\n]{0,50}\bdamage\b/i, reason: "Damage multiplier in the card text" },
    { re: /\bwhenever\b[^.\n]{0,100}\b(?:attacks?|blocks?|becomes? blocked|deals? combat damage)\b/i, reason: "Combat trigger in the card text" },
    { re: /\bimmer wenn\b[^.\n]{0,100}\b(?:angreift|blockt|geblockt wird|kampfschaden)\b/i, reason: "Combat trigger in the card text" },
    { re: /\bprotection from\b|\bschutz vor\b/i, reason: "Protection ability in the card text" },
    { re: /\b(?:infect|wither|toxic\s+\d+|poisonous\s+\d+|annihilator\s+\d+|bushido\s+\d+|flanking|exalted|dethrone|melee|myriad|prowess|afflict\s+\d+|regenerate)\b/i, reason: "Special combat ability (e.g. infect/wither/trigger)" },
    { re: /\b(?:damage can't be prevented|combat damage can't be prevented)\b/i, reason: "Special damage rule in the card text" },
    // Assign-by-toughness (and any other "rather than" damage assignment), aligned with the
    // ticker's TICKER_COMPLEX_COMBAT_RES (#1943, #2000): the damage a creature deals is then
    // not its published power, so the projection cannot certify it.
    { re: /\bassigns? combat damage\b[^.\n]{0,80}\brather than\b/i, reason: "Deviating combat damage formula" },
    { re: /\bassign combat damage as though\b/i, reason: "Deviating combat damage formula" }
  ];

  const NON_SELF_KEYWORD_LINE_RE = /\b(?:other creatures|other \w+ you control|creatures blocking|creatures blocked by|blocking creatures|loses|lose|without|can't have|cannot have)\b/i;

  const MUST_BE_BLOCKED_RE = /\bmust be blocked\b|\bmuss geblockt werden\b/i;

  function asText(value) {
    return typeof value === "string" ? value.trim() : "";
  }

  function isFaceDownCard(card) {
    return Boolean(card && (card.face_down || card.name === "(verdeckt)"));
  }

  function cardRulesText(card) {
    if (!card || typeof card !== "object" || isFaceDownCard(card)) return "";
    const parts = [];
    for (const key of ["oracle_text", "rules_text", "text", "rules", "abilities"]) {
      const val = card[key];
      if (typeof val === "string" && val.trim()) parts.push(val.trim());
      else if (Array.isArray(val) && val.length) {
        parts.push(
          val
            .map((item) => (typeof item === "string" ? item : (item && typeof item.text === "string" ? item.text : "")))
            .filter(Boolean)
            .join("\n")
        );
      }
    }
    if (Array.isArray(card.keywords) && card.keywords.length) {
      parts.push(card.keywords.filter((item) => typeof item === "string").join(", "));
    }
    return parts.join("\n");
  }

  function selfKeywordText(card) {
    if (!card || typeof card !== "object" || isFaceDownCard(card)) return "";
    const lines = [];
    if (Array.isArray(card.keywords) && card.keywords.length) {
      lines.push(card.keywords.filter((item) => typeof item === "string").join(", "));
    }
    if (Array.isArray(card.abilities) && card.abilities.length) {
      for (const ab of card.abilities) {
        const txt = typeof ab === "string" ? ab : (ab && typeof ab.text === "string" ? ab.text : "");
        if (txt && !NON_SELF_KEYWORD_LINE_RE.test(txt)) lines.push(txt);
      }
    }
    for (const key of ["oracle_text", "rules_text", "text", "rules"]) {
      const val = card[key];
      const raw = typeof val === "string"
        ? val
        : (Array.isArray(val) ? val.filter((x) => typeof x === "string").join("\n") : "");
      if (!raw) continue;
      for (const line of raw.split(/\r?\n/)) {
        const trimmed = line.trim();
        if (!trimmed || NON_SELF_KEYWORD_LINE_RE.test(trimmed)) continue;
        lines.push(trimmed);
      }
    }
    return lines.join("\n").toLowerCase();
  }

  function buildPilotStateCardMap(pendingDecision) {
    const map = new Map();
    const psPlayers = pendingDecision && pendingDecision.pilot_state && Array.isArray(pendingDecision.pilot_state.players)
      ? pendingDecision.pilot_state.players
      : [];
    for (const player of psPlayers) {
      if (!player || !Array.isArray(player.battlefield)) continue;
      for (const card of player.battlefield) {
        if (card && typeof card.object_id === "string" && card.object_id) {
          map.set(card.object_id, card);
        }
      }
    }
    return map;
  }

  function enrichCard(card, psCardById, facts) {
    if (!card || typeof card !== "object") return card;
    const psCard = card.object_id && psCardById ? psCardById.get(card.object_id) : null;
    if (isFaceDownCard(card) || isFaceDownCard(psCard)) {
      return Object.assign({}, card, { face_down: true });
    }
    const merged = Object.assign({}, card);
    if (psCard) {
      for (const key of ["oracle_text", "rules_text", "text", "rules", "abilities", "keywords", "types", "type_line", "is_land", "face_down"]) {
        if (merged[key] === undefined && psCard[key] !== undefined) {
          merged[key] = psCard[key];
        }
      }
    }
    const name = asText(merged.name);
    const fact = name && facts && typeof facts === "object" ? facts[name] : null;
    if (fact && typeof fact === "object") {
      if (merged.oracle_text === undefined && typeof fact.oracle_text === "string") {
        merged.oracle_text = fact.oracle_text;
      }
      if (merged.type_line === undefined && typeof fact.type_line === "string") {
        merged.type_line = fact.type_line;
      }
      if (merged.keywords === undefined && Array.isArray(fact.keywords)) {
        merged.keywords = fact.keywords;
      }
    }
    return merged;
  }

  /**
   * Extrahiert Standard-Kampfschlüsselwörter ausschließlich aus offenen Feldern.
   */
  function extractKeywords(card) {
    const empty = {
      firstStrike: false,
      doubleStrike: false,
      deathtouch: false,
      trample: false,
      lifelink: false,
      indestructible: false,
      flying: false,
      menace: false,
      reach: false
    };
    if (!card || typeof card !== "object" || isFaceDownCard(card)) return empty;
    const raw = selfKeywordText(card);
    if (!raw) return empty;
    return {
      firstStrike: /\bfirst strike\b|\berstschlag\b/.test(raw),
      doubleStrike: /\bdouble strike\b|\bdoppelschlag\b/.test(raw),
      deathtouch: /\bdeathtouch\b|\btodesberührung\b/.test(raw),
      trample: /\btrample\b|\btrampelschaden\b/.test(raw),
      lifelink: /\blifelink\b|\blebensverknüpfung\b/.test(raw),
      indestructible: /\bindestructible\b|\bunzerstörbar\b/.test(raw),
      flying: /\bflying\b|\bfliegend\b/.test(raw),
      menace: /\bmenace\b|\bbedrohlich\b/.test(raw),
      reach: /\breach\b|\breichweite\b/.test(raw)
    };
  }

  /**
   * Prüft auf Kampffähigkeiten/Trigger/Prävention, die reine P/T-Arithmetik unsicher machen.
   */
  function detectComplexCombatText(card) {
    if (!card || typeof card !== "object") return { complex: true, reasons: ["Creature data missing"] };
    if (isFaceDownCard(card)) return { complex: true, reasons: ["Face-down creature (values unknown)"] };
    const power = Number(card.power);
    const toughness = Number(card.toughness);
    if (!Number.isFinite(power) || !Number.isFinite(toughness)) {
      return { complex: true, reasons: [`Variable or unknown power/toughness (${card.name || "?"})`] };
    }
    const rules = cardRulesText(card);
    if (!rules) return { complex: false, reasons: [] };
    const reasons = [];
    for (const rule of COMPLEX_COMBAT_PATTERNS) {
      if (rule.re.test(rules) && !reasons.includes(rule.reason)) {
        reasons.push(rule.reason);
      }
    }
    return { complex: reasons.length > 0, reasons };
  }

  function countOpenManaSources(player, isLandFn, psCardById, facts) {
    if (!player || typeof player !== "object") return 0;
    const battlefield = Array.isArray(player.battlefield) ? player.battlefield : [];
    let count = 0;
    for (const rawCard of battlefield) {
      const card = enrichCard(rawCard, psCardById, facts);
      if (!card || card.tapped || isFaceDownCard(card)) continue;
      const name = asText(card.name);
      const isLandCard = Boolean(
        card.is_land ||
        (Array.isArray(card.types) && card.types.some((t) => /land/i.test(String(t)))) ||
        (typeof card.type_line === "string" && /\bLand\b/i.test(card.type_line)) ||
        (typeof isLandFn === "function" && isLandFn(name, card))
      );
      if (isLandCard) {
        count += 1;
        continue;
      }
      const txt = cardRulesText(card);
      if (txt && /(?:\{T\}|\btap\b)[^.\n]{0,60}:\s*(?:add\b|erzeuge\b)/i.test(txt)) {
        count += 1;
      }
    }
    if (player.mana_pool && typeof player.mana_pool === "object") {
      for (const amt of Object.values(player.mana_pool)) {
        const n = Number(amt);
        if (Number.isFinite(n) && n > 0) count += n;
      }
    }
    return count;
  }

  /**
   * Bewertet, ob offene Handkarten + ungetapptes Mana eines Mitspielers einen
   * Combat-Trick oder Flash-Blocker wahrscheinlich machen.
   */
  function detectHiddenCombatTrickRisk(frame, actorSeat, options) {
    const players = Array.isArray(frame && frame.players) ? frame.players : [];
    const opts = options && typeof options === "object" ? options : {};
    const seatNameFn = typeof opts.seatName === "function" ? opts.seatName : (s) => `Seat ${s + 1}`;
    const isLandFn = typeof opts.isLand === "function" ? opts.isLand : null;
    const psCardById = opts.psCardById || null;
    const facts = opts.facts || null;
    const focusSeats = Array.isArray(opts.relevantSeats) && opts.relevantSeats.length ? new Set(opts.relevantSeats) : null;
    const risks = [];

    for (const player of players) {
      if (!player || player.lost || player.seat === actorSeat) continue;
      if (focusSeats && !focusSeats.has(player.seat)) continue;
      const handCount = (typeof player.hand_count === "number" && Number.isFinite(player.hand_count))
        ? player.hand_count
        : (Array.isArray(player.hand) ? player.hand.length : 0);
      if (handCount <= 0) continue;
      const openMana = countOpenManaSources(player, isLandFn, psCardById, facts);
      if (openMana > 0) {
        risks.push({
          seat: player.seat,
          handCount,
          openMana,
          label: `${seatNameFn(player.seat)}: ${handCount} ${handCount === 1 ? "hand card" : "hand cards"} + ${openMana} open mana`
        });
      }
    }
    return {
      risk: risks.length > 0,
      seats: risks.map((r) => r.seat),
      items: risks,
      reasons: risks.map((r) => `Possible hidden tricks/responses (${r.label})`)
    };
  }

  function extractAttackLabelTarget(labelText, attackerName) {
    const label = asText(labelText);
    if (!label) return "";
    const cleanAtk = asText(attackerName);
    if (cleanAtk && label.startsWith(`${cleanAtk} attacks `)) {
      return label.slice(cleanAtk.length + " attacks ".length).trim();
    }
    const match = label.match(/\battacks\s+(.+)$/i);
    return match ? match[1].trim() : "";
  }

  function matchSeatFromPlayers(ref, players, seatNameFn, psPlayers) {
    if (ref === null || ref === undefined) return null;
    if (typeof ref === "number" && Number.isInteger(ref)) return ref;
    const raw = String(ref).trim();
    if (!raw) return null;
    const candidates = Array.isArray(psPlayers) && psPlayers.length ? [...players, ...psPlayers] : players;
    for (const player of candidates) {
      if (!player || !Number.isInteger(player.seat)) continue;
      const s = player.seat;
      if (
        (player.player_id && raw === String(player.player_id)) ||
        raw === `p${s}` ||
        raw === `Full Game Seat ${s + 1}` ||
        raw === `Seat ${s + 1}` ||
        raw === `Seat ${s}` ||
        raw === seatNameFn(s)
      ) {
        return s;
      }
    }
    return null;
  }

  function resolveDefenderTarget(defenderRef, labelText, attackerName, frame, players, seatNameFn, psPlayers, psCardById, facts) {
    const directSeat = matchSeatFromPlayers(defenderRef, players, seatNameFn, psPlayers);
    if (directSeat !== null) {
      return { seat: directSeat, objectId: null, label: seatNameFn(directSeat), isPlaneswalker: false };
    }
    const labelTarget = extractAttackLabelTarget(labelText, attackerName);
    if (labelTarget) {
      const labelSeat = matchSeatFromPlayers(labelTarget, players, seatNameFn, psPlayers);
      if (labelSeat !== null) {
        return { seat: labelSeat, objectId: null, label: seatNameFn(labelSeat), isPlaneswalker: false };
      }
    }
    const rawRef = defenderRef ? String(defenderRef).trim() : "";
    const fallbackName = labelTarget || (rawRef && !/^[0-9a-f-]{36}$/i.test(rawRef) ? rawRef : null);
    const pwFound = findCardAcrossBoard(frame, rawRef || null, fallbackName, psCardById, facts);
    if (pwFound) {
      return {
        seat: null,
        ownerSeat: pwFound.seat,
        objectId: pwFound.card.object_id || rawRef || null,
        label: pwFound.card.name || fallbackName || "Planeswalker",
        isPlaneswalker: true
      };
    }
    return {
      seat: null,
      objectId: null,
      label: fallbackName || "Defender",
      isPlaneswalker: false
    };
  }

  function findCardAcrossBoard(frame, objectId, fallbackName, psCardById, facts, preferredSeat, excludeSeat) {
    const players = Array.isArray(frame && frame.players) ? frame.players : [];
    for (const player of players) {
      if (!player) continue;
      for (const card of (player.battlefield || [])) {
        if (card && objectId && card.object_id === objectId) {
          return { card: enrichCard(card, psCardById, facts), seat: player.seat };
        }
      }
    }
    if (fallbackName) {
      const ordered = [...players].sort((a, b) => {
        const aPref = a && Number.isInteger(preferredSeat) && a.seat === preferredSeat ? -2 : (a && a.seat === excludeSeat ? 1 : 0);
        const bPref = b && Number.isInteger(preferredSeat) && b.seat === preferredSeat ? -2 : (b && b.seat === excludeSeat ? 1 : 0);
        return aPref - bPref;
      });
      for (const player of ordered) {
        if (!player) continue;
        for (const card of (player.battlefield || [])) {
          if (card && card.name === fallbackName) {
            return { card: enrichCard(card, psCardById, facts), seat: player.seat };
          }
        }
      }
    }
    return null;
  }

  function isLethalDamage(damageDealt, sawDeathtouchDamage, remainingToughness, isIndestructible) {
    if (isIndestructible || damageDealt <= 0) return false;
    if (sawDeathtouchDamage) return true;
    return damageDealt >= Math.max(0, remainingToughness);
  }

  function simulateOneVsOne(attCard, blkCard) {
    const attKw = extractKeywords(attCard);
    const blkKw = extractKeywords(blkCard);
    const attP = Math.max(0, Number(attCard.power));
    const attT = Number(attCard.toughness);
    const attPrevDmg = Number(attCard.damage) || 0;
    const blkP = Math.max(0, Number(blkCard.power));
    const blkT = Number(blkCard.toughness);
    const blkPrevDmg = Number(blkCard.damage) || 0;

    let attTaken = attPrevDmg;
    let blkTaken = blkPrevDmg;
    let attDies = false;
    let blkDies = false;
    let attDealtTotal = 0;
    let blkDealtTotal = 0;
    let trampleDamage = 0;
    let blkTookDeathtouch = false;
    let attTookDeathtouch = false;

    const attHitsFirst = attKw.firstStrike || attKw.doubleStrike;
    const attHitsSecond = !attKw.firstStrike || attKw.doubleStrike;
    const blkHitsFirst = blkKw.firstStrike || blkKw.doubleStrike;
    const blkHitsSecond = !blkKw.firstStrike || blkKw.doubleStrike;

    function assignAttackerHit() {
      if (attP <= 0) return;
      if (blkDies) {
        if (attKw.trample) {
          trampleDamage += attP;
          attDealtTotal += attP;
        }
        return;
      }
      const blkRemaining = Math.max(0, blkT - blkTaken);
      const lethalNeed = attKw.deathtouch ? 1 : blkRemaining;
      const toBlocker = attKw.trample ? Math.min(attP, lethalNeed) : attP;
      const overflow = attKw.trample ? Math.max(0, attP - lethalNeed) : 0;
      blkTaken += toBlocker;
      attDealtTotal += toBlocker + overflow;
      trampleDamage += overflow;
      if (toBlocker > 0 && attKw.deathtouch) blkTookDeathtouch = true;
    }

    function assignBlockerHit() {
      if (blkP <= 0) return;
      attTaken += blkP;
      blkDealtTotal += blkP;
      if (blkKw.deathtouch) attTookDeathtouch = true;
    }

    function runDamageStep(attStrikes, blkStrikes) {
      const attActs = attStrikes && !attDies;
      const blkActs = blkStrikes && !blkDies;
      if (attActs) assignAttackerHit();
      if (blkActs) assignBlockerHit();
      // State-based actions apply simultaneously after the damage step.
      if (isLethalDamage(blkTaken, blkTookDeathtouch, blkT, blkKw.indestructible)) {
        blkDies = true;
      }
      if (isLethalDamage(attTaken, attTookDeathtouch, attT, attKw.indestructible)) {
        attDies = true;
      }
    }

    if (attHitsFirst || blkHitsFirst) {
      runDamageStep(attHitsFirst, blkHitsFirst);
    }
    if (attHitsSecond || blkHitsSecond) {
      runDamageStep(attHitsSecond, blkHitsSecond);
    }

    return {
      attackerDies: attDies,
      blockerDies: blkDies,
      trampleDamage,
      attackerLifelinkGain: attKw.lifelink ? attDealtTotal : 0,
      blockerLifelinkGain: blkKw.lifelink ? blkDealtTotal : 0,
      damageToBlocker: Math.max(0, blkTaken - blkPrevDmg),
      damageToAttacker: Math.max(0, attTaken - attPrevDmg),
      attKw,
      blkKw
    };
  }

  function makeCreatureOutcome(card, dies, uncertain, dmgDealt, note) {
    if (uncertain) {
      return { outcome: "uncertain", icon: "?", text: note || "Uncertain" };
    }
    if (dies) {
      return { outcome: "dies", icon: "💀", text: note || "Dies" };
    }
    return { outcome: "survives", icon: "🛡️", text: note || (dmgDealt > 0 ? `Survives (${dmgDealt} damage)` : "Survives") };
  }

  function addHoverTargetIfNeeded(attacks, blocks, pending, hoveredTarget, drag, frame, players, seatNameFn, psPlayers, psCardById, facts) {
    if (!pending || !hoveredTarget) return;
    const cls = pending.decision_class;
    if (cls === "declare_attacker" && drag && drag.kind === "attacker") {
      if (hoveredTarget.type === "seat") {
        const exists = attacks.some((a) => a.attackerId && a.attackerId === drag.objectId);
        if (!exists) {
          const found = findCardAcrossBoard(frame, drag.objectId, drag.name, psCardById, facts, pending.seat);
          attacks.push({
            attackerId: drag.objectId,
            attackerName: (found && found.card.name) || drag.name || "Attacker",
            attackerSeat: found ? found.seat : pending.seat,
            defenderSeat: hoveredTarget.seat,
            defenderLabel: seatNameFn(hoveredTarget.seat),
            isPlaneswalker: false,
            staged: true,
            hovered: true
          });
        }
      } else if (hoveredTarget.type === "object" && hoveredTarget.id) {
        const pwOpt = (pending.legal_options || []).find((o) => {
          const m = o && o.metadata;
          return o.option_type !== "hold_attacker" && m && m.object_id === drag.objectId && m.defender_id === hoveredTarget.id;
        });
        if (pwOpt && !attacks.some((a) => a.attackerId && a.attackerId === drag.objectId)) {
          const found = findCardAcrossBoard(frame, drag.objectId, drag.name, psCardById, facts, pending.seat);
          const def = resolveDefenderTarget(hoveredTarget.id, pwOpt.label, drag.name, frame, players, seatNameFn, psPlayers, psCardById, facts);
          attacks.push({
            attackerId: drag.objectId,
            attackerName: (found && found.card.name) || drag.name || "Attacker",
            attackerSeat: found ? found.seat : pending.seat,
            defenderSeat: def.seat,
            defenderLabel: def.label,
            isPlaneswalker: def.isPlaneswalker,
            staged: true,
            hovered: true
          });
        }
      }
    } else if (cls === "declare_blocker" && drag && drag.kind === "blocker" && hoveredTarget.type === "object") {
      const attackerFound = findCardAcrossBoard(frame, hoveredTarget.id, null, psCardById, facts);
      const blockerFound = findCardAcrossBoard(frame, drag.objectId, drag.name, psCardById, facts, pending.seat);
      if (attackerFound && blockerFound) {
        const dup = blocks.some((b) => b.blockerId === drag.objectId && b.attackerId === hoveredTarget.id);
        if (!dup) {
          if (Number(pending.maximum_selections ?? 1) <= 1) {
            for (let i = blocks.length - 1; i >= 0; i -= 1) {
              if (blocks[i].staged && blocks[i].blockerId === drag.objectId) blocks.splice(i, 1);
            }
          }
          blocks.push({
            attackerId: hoveredTarget.id,
            attackerName: attackerFound.card.name,
            blockerId: drag.objectId,
            blockerName: blockerFound.card.name,
            blockerSeat: blockerFound.seat,
            staged: true,
            hovered: true
          });
        }
      }
    }
  }

  /**
   * Berechnet eine schreibgeschützte Kampf-Vorschau ausschließlich aus offenen
   * Brettinformationen und der noch nicht abgeschickten Auswahl des Menschen.
   */
  function evaluateCombatPreview(frame, pendingDecision, options) {
    const empty = {
      visible: false,
      certainty: "certain",
      uncertaintyReasons: [],
      trickRisk: { risk: false, seats: [], items: [], reasons: [] },
      clashes: [],
      creatureOutcomes: {},
      seatEffects: {}
    };
    if (!frame || typeof frame !== "object") return empty;
    const players = Array.isArray(frame.players) ? frame.players : [];
    const opts = options && typeof options === "object" ? options : {};
    const seatNameFn = typeof opts.seatName === "function" ? opts.seatName : (s) => `Seat ${s + 1}`;
    const selectedOptions = Array.isArray(opts.selectedOptions) ? opts.selectedOptions : [];
    const ownCombat = opts.ownCombat && Array.isArray(opts.ownCombat.entries) ? opts.ownCombat : null;
    const psPlayers = pendingDecision && pendingDecision.pilot_state && Array.isArray(pendingDecision.pilot_state.players)
      ? pendingDecision.pilot_state.players
      : [];
    const psCardById = buildPilotStateCardMap(pendingDecision);
    const facts = opts.facts && typeof opts.facts === "object" ? opts.facts : null;
    const step = asText(frame.step);
    const isActiveCombatDecision = Boolean(
      pendingDecision && (pendingDecision.decision_class === "declare_attacker" || pendingDecision.decision_class === "declare_blocker")
    );
    const isPostDamageStep = POST_DAMAGE_COMBAT_STEPS.has(step) && !isActiveCombatDecision;
    const inCombatStep = PRE_DAMAGE_COMBAT_STEPS.has(step) || POST_DAMAGE_COMBAT_STEPS.has(step) || isActiveCombatDecision;

    const frameHasCombat = Boolean(frame.combat && ((frame.combat.attacks || []).length || (frame.combat.blocks || []).length));
    const fallbackCombat = opts.fallbackCombat && ((opts.fallbackCombat.attacks || []).length || (opts.fallbackCombat.blocks || []).length)
      ? opts.fallbackCombat
      : null;
    const psCombat = pendingDecision && pendingDecision.pilot_state && pendingDecision.pilot_state.combat
      ? pendingDecision.pilot_state.combat
      : null;
    const combatSrc = frameHasCombat ? frame.combat : (fallbackCombat || psCombat);
    const committedAttacks = combatSrc && Array.isArray(combatSrc.attacks) ? combatSrc.attacks : [];
    const committedBlocks = combatSrc && Array.isArray(combatSrc.blocks) ? combatSrc.blocks : [];

    if (!inCombatStep && !committedAttacks.length) return empty;

    const attacks = [];
    const blocks = [];

    for (const atk of committedAttacks) {
      if (!atk) continue;
      const found = findCardAcrossBoard(frame, atk.attacker_id || null, atk.attacker, psCardById, facts, frame.active_seat);
      const def = resolveDefenderTarget(atk.target_id || atk.target, null, atk.attacker, frame, players, seatNameFn, psPlayers, psCardById, facts);
      attacks.push({
        attackerId: atk.attacker_id || (found && found.card.object_id) || null,
        attackerName: atk.attacker || (found && found.card.name) || "Attacker",
        attackerSeat: found ? found.seat : (Number.isInteger(frame.active_seat) ? frame.active_seat : frame.seat),
        defenderSeat: def.seat,
        defenderLabel: def.label,
        isPlaneswalker: def.isPlaneswalker,
        staged: false
      });
    }

    for (const blk of committedBlocks) {
      if (!blk) continue;
      const blkFound = findCardAcrossBoard(frame, blk.blocker_id || null, blk.blocker, psCardById, facts, null, frame.active_seat);
      const atkFound = findCardAcrossBoard(frame, blk.attacker_id || null, blk.attacker, psCardById, facts, frame.active_seat);
      blocks.push({
        attackerId: blk.attacker_id || (atkFound && atkFound.card.object_id) || null,
        attackerName: blk.attacker || (atkFound && atkFound.card.name) || "Attacker",
        blockerId: blk.blocker_id || (blkFound && blkFound.card.object_id) || null,
        blockerName: blk.blocker || (blkFound && blkFound.card.name) || "Blocker",
        blockerSeat: blkFound ? blkFound.seat : null,
        staged: false
      });
    }

    if (ownCombat && inCombatStep) {
      for (const entry of ownCombat.entries) {
        if (!entry) continue;
        if (entry.kind === "attacker" && entry.objectId) {
          const dup = attacks.some((a) => a.attackerId === entry.objectId);
          if (!dup) {
            const found = findCardAcrossBoard(frame, entry.objectId, null, psCardById, facts, frame.active_seat);
            const atkName = (found && found.card.name) || null;
            const def = resolveDefenderTarget(entry.defenderId, entry.defenderLabel || entry.text, atkName, frame, players, seatNameFn, psPlayers, psCardById, facts);
            attacks.push({
              attackerId: entry.objectId,
              attackerName: atkName || entry.text || "Attacker",
              attackerSeat: found ? found.seat : frame.active_seat,
              defenderSeat: def.seat,
              defenderLabel: def.label,
              isPlaneswalker: def.isPlaneswalker,
              staged: false
            });
          }
        } else if (entry.kind === "blocker" && entry.attackerId && entry.blockerId) {
          const dup = blocks.some((b) => b.blockerId === entry.blockerId && b.attackerId === entry.attackerId);
          if (!dup) {
            const blkFound = findCardAcrossBoard(frame, entry.blockerId, null, psCardById, facts, null, frame.active_seat);
            const atkFound = findCardAcrossBoard(frame, entry.attackerId, null, psCardById, facts, frame.active_seat);
            blocks.push({
              attackerId: entry.attackerId,
              attackerName: (atkFound && atkFound.card.name) || "Attacker",
              blockerId: entry.blockerId,
              blockerName: (blkFound && blkFound.card.name) || entry.text || "Blocker",
              blockerSeat: blkFound ? blkFound.seat : null,
              staged: false
            });
          }
        }
      }
    }

    if (pendingDecision && Array.isArray(pendingDecision.legal_options)) {
      const byId = new Map(pendingDecision.legal_options.map((o) => [o.option_id, o]));
      if (pendingDecision.decision_class === "declare_attacker") {
        for (const optId of selectedOptions) {
          const opt = byId.get(optId);
          if (!opt || opt.option_type === "hold_attacker") continue;
          const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
          const objId = meta.object_id || null;
          if (objId && attacks.some((a) => a.attackerId === objId)) continue;
          const found = findCardAcrossBoard(frame, objId, meta.name, psCardById, facts, pendingDecision.seat);
          const atkName = (found && found.card.name) || meta.name || opt.label || "Attacker";
          const def = resolveDefenderTarget(meta.defender_id, opt.label, meta.name || atkName, frame, players, seatNameFn, psPlayers, psCardById, facts);
          attacks.push({
            attackerId: objId,
            attackerName: atkName,
            attackerSeat: found ? found.seat : pendingDecision.seat,
            defenderSeat: def.seat,
            defenderLabel: def.label,
            isPlaneswalker: def.isPlaneswalker,
            staged: true
          });
        }
      } else if (pendingDecision.decision_class === "declare_blocker") {
        const blkMeta = pendingDecision.metadata && typeof pendingDecision.metadata === "object" ? pendingDecision.metadata : {};
        for (const optId of selectedOptions) {
          const opt = byId.get(optId);
          if (!opt) continue;
          const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
          const attackerId = meta.attacker_id || opt.option_id || null;
          const blockerId = meta.blocker_id || blkMeta.blocker_id || null;
          const atkFound = findCardAcrossBoard(frame, attackerId, null, psCardById, facts, frame.active_seat);
          const blkFound = findCardAcrossBoard(frame, blockerId, null, psCardById, facts, pendingDecision.seat);
          const dup = blocks.some((b) =>
            (blockerId && b.blockerId === blockerId && attackerId && b.attackerId === attackerId) ||
            (!blockerId && b.attackerName === (atkFound && atkFound.card.name))
          );
          if (!dup) {
            blocks.push({
              attackerId,
              attackerName: (atkFound && atkFound.card.name) || opt.label || "Attacker",
              blockerId,
              blockerName: (blkFound && blkFound.card.name) || "Chosen blocker",
              blockerSeat: blkFound ? blkFound.seat : pendingDecision.seat,
              staged: true
            });
          }
        }
      }
    }

    addHoverTargetIfNeeded(attacks, blocks, pendingDecision, opts.hoveredTarget, opts.drag, frame, players, seatNameFn, psPlayers, psCardById, facts);

    // If XMage declare_blocker payload lacked combat.attacks on frame/fallbackCombat, reconstruct incoming attackers from legal_options and staged/hovered blocks.
    if (pendingDecision && pendingDecision.decision_class === "declare_blocker" && !attacks.length) {
      const defSeat = Number.isInteger(pendingDecision.seat) ? pendingDecision.seat : null;
      const defPlayer = defSeat !== null ? players.find((p) => p && p.seat === defSeat) : null;
      const defenderControlsPlaneswalker = Boolean(
        defPlayer && Array.isArray(defPlayer.battlefield) && defPlayer.battlefield.some((rawCard) => {
          const card = enrichCard(rawCard, psCardById, facts);
          if (!card || isFaceDownCard(card)) return false;
          const typeLine = typeof card.type_line === "string" ? card.type_line : "";
          const typesArr = Array.isArray(card.types) ? card.types.map(String) : [];
          return /\bPlaneswalker\b/i.test(typeLine) || typesArr.some((t) => /planeswalker/i.test(t));
        })
      );
      const seenAtk = new Set();
      const pushReconstructedAtk = (attackerId, fallbackLabel) => {
        if (!attackerId || seenAtk.has(attackerId)) return;
        seenAtk.add(attackerId);
        const atkFound = findCardAcrossBoard(frame, attackerId, fallbackLabel, psCardById, facts, frame.active_seat);
        attacks.push({
          attackerId,
          attackerName: (atkFound && atkFound.card.name) || fallbackLabel || "Attacker",
          attackerSeat: atkFound ? atkFound.seat : frame.active_seat,
          defenderSeat: defSeat,
          defenderLabel: defSeat !== null ? seatNameFn(defSeat) : "Defender",
          isPlaneswalker: false,
          reconstructedTargetUncertain: defenderControlsPlaneswalker,
          staged: false
        });
      };
      for (const opt of (Array.isArray(pendingDecision.legal_options) ? pendingDecision.legal_options : [])) {
        const meta = opt && opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
        const attackerId = meta.attacker_id || opt.option_id || null;
        if (attackerId) pushReconstructedAtk(attackerId, null);
      }
      for (const b of blocks) {
        if (b.attackerId) pushReconstructedAtk(b.attackerId, b.attackerName);
      }
    }

    if (!attacks.length) return empty;

    const perspectiveSeat = pendingDecision && Number.isInteger(pendingDecision.seat)
      ? pendingDecision.seat
      : (Number.isInteger(attacks[0].attackerSeat) ? attacks[0].attackerSeat : (Number.isInteger(frame.active_seat) ? frame.active_seat : frame.seat));

    const combatSeats = new Set();
    for (const a of attacks) {
      if (Number.isInteger(a.attackerSeat) && a.attackerSeat !== perspectiveSeat) combatSeats.add(a.attackerSeat);
      if (Number.isInteger(a.defenderSeat) && a.defenderSeat !== perspectiveSeat) combatSeats.add(a.defenderSeat);
    }
    const trickRisk = detectHiddenCombatTrickRisk(frame, perspectiveSeat, {
      seatName: seatNameFn,
      isLand: opts.isLand,
      relevantSeats: combatSeats.size ? [...combatSeats] : null,
      psCardById,
      facts
    });

    const clashes = [];
    const creatureOutcomes = {};
    const seatEffects = {};
    const globalReasons = new Set(trickRisk.reasons);
    if (isPostDamageStep) {
      globalReasons.add("Combat damage of this step may already be recorded in the log");
    }

    function ensureSeatEffect(seat) {
      if (!Number.isInteger(seat)) return null;
      if (!seatEffects[seat]) {
        const pl = players.find((p) => p && p.seat === seat);
        seatEffects[seat] = {
          seat,
          label: seatNameFn(seat),
          currentLife: pl && typeof pl.life === "number" ? pl.life : null,
          delta: 0,
          incomingDamage: 0,
          lifelinkGain: 0,
          newLife: pl && typeof pl.life === "number" ? pl.life : null,
          lethal: false,
          certain: !isPostDamageStep
        };
      }
      return seatEffects[seat];
    }

    for (const atk of attacks) {
      const atkFound = findCardAcrossBoard(frame, atk.attackerId, atk.attackerName, psCardById, facts, atk.attackerSeat);
      const atkCard = atkFound ? atkFound.card : null;
      const matchedBlocks = blocks.filter((b) =>
        (atk.attackerId && b.attackerId && b.attackerId === atk.attackerId) ||
        (!b.attackerId && b.attackerName === atk.attackerName)
      );

      const atkCheck = detectComplexCombatText(atkCard);
      const blkChecks = matchedBlocks.map((b) => {
        const blkFound = findCardAcrossBoard(frame, b.blockerId, b.blockerName, psCardById, facts, b.blockerSeat);
        return {
          block: b,
          card: blkFound ? blkFound.card : null,
          check: detectComplexCombatText(blkFound ? blkFound.card : null)
        };
      });

      const clashReasons = [];
      if (atkCheck.complex) atkCheck.reasons.forEach((r) => clashReasons.push(r));
      for (const bc of blkChecks) {
        if (bc.check.complex) bc.check.reasons.forEach((r) => clashReasons.push(r));
      }
      if (blkChecks.length > 1) {
        clashReasons.push(`Multiple blockers (${blkChecks.length} blockers): damage assignment open`);
      }
      if (atk.isPlaneswalker) {
        clashReasons.push(`Attack target planeswalker (${atk.defenderLabel}): no player life damage`);
      }
      if (atk.reconstructedTargetUncertain) {
        clashReasons.push("Attack target (player or planeswalker) open in the live payload");
      }
      if (trickRisk.risk) {
        trickRisk.reasons.forEach((r) => clashReasons.push(r));
      }
      const uniqueClashReasons = [...new Set(clashReasons)];
      uniqueClashReasons.forEach((r) => globalReasons.add(r));

      const hasKnownStats = !atkCheck.complex && blkChecks.every((bc) => !bc.check.complex);
      const isDeterministicPair = hasKnownStats && blkChecks.length <= 1;
      const isCertain = isDeterministicPair && !trickRisk.risk && !isPostDamageStep && !atk.isPlaneswalker && !atk.reconstructedTargetUncertain;

      let clashData;
      if (!isDeterministicPair) {
        if (atk.attackerId) {
          creatureOutcomes[atk.attackerId] = makeCreatureOutcome(atkCard, false, true, 0, "Uncertain");
        }
        for (const bc of blkChecks) {
          if (bc.block.blockerId) {
            creatureOutcomes[bc.block.blockerId] = makeCreatureOutcome(bc.card, false, true, 0, "Uncertain");
          }
        }
        if (Number.isInteger(atk.defenderSeat) && !atk.isPlaneswalker) {
          const eff = ensureSeatEffect(atk.defenderSeat);
          if (eff) eff.certain = false;
        }
        if (Number.isInteger(atk.attackerSeat)) {
          const eff = ensureSeatEffect(atk.attackerSeat);
          if (eff) eff.certain = false;
        }
        clashData = {
          attackerId: atk.attackerId,
          attackerName: atk.attackerName,
          attackerPt: atkCard && Number.isFinite(Number(atkCard.power)) ? `${atkCard.power}/${atkCard.toughness}` : "?/?",
          attackerSeat: atk.attackerSeat,
          defenderSeat: atk.defenderSeat,
          defenderLabel: atk.defenderLabel,
          blockers: blkChecks.map((bc) => ({
            blockerId: bc.block.blockerId,
            blockerName: bc.block.blockerName,
            pt: bc.card && Number.isFinite(Number(bc.card.power)) ? `${bc.card.power}/${bc.card.toughness}` : "?/?",
            dies: null,
            outcome: makeCreatureOutcome(bc.card, false, true, 0, "Uncertain")
          })),
          unblocked: blkChecks.length === 0,
          staged: Boolean(atk.staged || blkChecks.some((bc) => bc.block.staged)),
          certainty: "uncertain",
          reasons: uniqueClashReasons,
          playerDamage: null,
          attackerOutcome: makeCreatureOutcome(atkCard, false, true, 0, "Uncertain"),
          summaryText: blkChecks.length > 1
            ? `${atk.attackerName} vs. ${blkChecks.length} blockers → uncertain (multiple blockers)`
            : `${atk.attackerName} → ${atk.defenderLabel} (uncertain)`
        };
      } else if (blkChecks.length === 0) {
        const kw = extractKeywords(atkCard);
        const hits = kw.doubleStrike ? 2 : 1;
        const dmg = Math.max(0, Number(atkCard.power)) * hits;
        const playerDmg = atk.isPlaneswalker ? 0 : dmg;
        const lifelinkGain = kw.lifelink ? dmg : 0;

        if (!isPostDamageStep && playerDmg > 0 && Number.isInteger(atk.defenderSeat)) {
          const defEff = ensureSeatEffect(atk.defenderSeat);
          if (defEff) {
            defEff.incomingDamage += playerDmg;
            defEff.delta -= playerDmg;
            if (!isCertain) defEff.certain = false;
          }
        }
        if (!isPostDamageStep && lifelinkGain > 0 && Number.isInteger(atk.attackerSeat)) {
          const atkEff = ensureSeatEffect(atk.attackerSeat);
          if (atkEff) {
            atkEff.lifelinkGain += lifelinkGain;
            atkEff.delta += lifelinkGain;
            if (!isCertain) atkEff.certain = false;
          }
        }
        const atkOut = makeCreatureOutcome(atkCard, false, !isCertain, 0, isCertain ? "Survives" : "Survives? (open uncertainty)");
        if (atk.attackerId) creatureOutcomes[atk.attackerId] = atkOut;
        const dmgPrefix = isCertain ? "" : "≈ ";
        clashData = {
          attackerId: atk.attackerId,
          attackerName: atk.attackerName,
          attackerPt: `${atkCard.power}/${atkCard.toughness}`,
          attackerSeat: atk.attackerSeat,
          defenderSeat: atk.defenderSeat,
          defenderLabel: atk.defenderLabel,
          blockers: [],
          unblocked: true,
          staged: Boolean(atk.staged),
          certainty: isCertain ? "certain" : "uncertain",
          reasons: uniqueClashReasons,
          playerDamage: playerDmg,
          attackerOutcome: atkOut,
          summaryText: atk.isPlaneswalker
            ? `${atk.attackerName} (${atkCard.power}/${atkCard.toughness}) unblocked → ${dmgPrefix}${dmg} loyalty damage to ${atk.defenderLabel}`
            : `${atk.attackerName} (${atkCard.power}/${atkCard.toughness}) unblocked → ${dmgPrefix}${playerDmg} damage to ${atk.defenderLabel}`
        };
      } else {
        const blk = blkChecks[0];
        const sim = simulateOneVsOne(atkCard, blk.card);
        const trampleToSeat = atk.isPlaneswalker ? 0 : sim.trampleDamage;
        if (!isPostDamageStep && trampleToSeat > 0 && Number.isInteger(atk.defenderSeat)) {
          const defEff = ensureSeatEffect(atk.defenderSeat);
          if (defEff) {
            defEff.incomingDamage += trampleToSeat;
            defEff.delta -= trampleToSeat;
            if (!isCertain) defEff.certain = false;
          }
        }
        if (!isPostDamageStep && sim.attackerLifelinkGain > 0 && Number.isInteger(atk.attackerSeat)) {
          const atkEff = ensureSeatEffect(atk.attackerSeat);
          if (atkEff) {
            atkEff.lifelinkGain += sim.attackerLifelinkGain;
            atkEff.delta += sim.attackerLifelinkGain;
            if (!isCertain) atkEff.certain = false;
          }
        }
        if (!isPostDamageStep && sim.blockerLifelinkGain > 0 && Number.isInteger(blk.block.blockerSeat)) {
          const blkEff = ensureSeatEffect(blk.block.blockerSeat);
          if (blkEff) {
            blkEff.lifelinkGain += sim.blockerLifelinkGain;
            blkEff.delta += sim.blockerLifelinkGain;
            if (!isCertain) blkEff.certain = false;
          }
        }
        const bothDie = sim.attackerDies && sim.blockerDies;
        const atkNote = sim.attackerDies
          ? (bothDie ? "Dies (trade)" : "Dies")
          : (sim.damageToAttacker > 0 ? `Survives (${sim.damageToAttacker} damage)` : "Survives");
        const blkNote = sim.blockerDies
          ? (bothDie ? "Dies (trade)" : "Dies")
          : (sim.damageToBlocker > 0 ? `Survives (${sim.damageToBlocker} damage)` : "Survives");
        const atkOut = makeCreatureOutcome(
          atkCard,
          sim.attackerDies,
          !isCertain,
          sim.damageToAttacker,
          isCertain ? atkNote : `${atkNote}? (open uncertainty)`
        );
        const blkOut = makeCreatureOutcome(
          blk.card,
          sim.blockerDies,
          !isCertain,
          sim.damageToBlocker,
          isCertain ? blkNote : `${blkNote}? (open uncertainty)`
        );
        if (atk.attackerId) creatureOutcomes[atk.attackerId] = atkOut;
        if (blk.block.blockerId) creatureOutcomes[blk.block.blockerId] = blkOut;

        const outcomeText = bothDie
          ? "Trade (both die)"
          : (sim.blockerDies && !sim.attackerDies
            ? `${blk.block.blockerName} dies, ${atk.attackerName} survives`
            : (sim.attackerDies && !sim.blockerDies
              ? `${atk.attackerName} dies, ${blk.block.blockerName} survives`
              : "Both survive"));
        const trampleTxt = trampleToSeat > 0 ? ` + ${trampleToSeat} trample to ${atk.defenderLabel}` : "";
        clashData = {
          attackerId: atk.attackerId,
          attackerName: atk.attackerName,
          attackerPt: `${atkCard.power}/${atkCard.toughness}`,
          attackerSeat: atk.attackerSeat,
          defenderSeat: atk.defenderSeat,
          defenderLabel: atk.defenderLabel,
          blockers: [{
            blockerId: blk.block.blockerId,
            blockerName: blk.block.blockerName,
            pt: `${blk.card.power}/${blk.card.toughness}`,
            dies: sim.blockerDies,
            outcome: blkOut
          }],
          unblocked: false,
          staged: Boolean(atk.staged || blk.block.staged),
          certainty: isCertain ? "certain" : "uncertain",
          reasons: uniqueClashReasons,
          playerDamage: trampleToSeat,
          attackerOutcome: atkOut,
          summaryText: `${atk.attackerName} (${atkCard.power}/${atkCard.toughness}) vs. ${blk.block.blockerName} (${blk.card.power}/${blk.card.toughness}) → ${outcomeText}${trampleTxt}`
        };
      }
      clashes.push(clashData);
    }

    for (const eff of Object.values(seatEffects)) {
      if (eff.currentLife !== null) {
        eff.newLife = eff.currentLife + eff.delta;
        eff.lethal = !isPostDamageStep && eff.newLife <= 0;
      }
    }

    const overallCertainty = clashes.some((c) => c.certainty === "uncertain") || trickRisk.risk || isPostDamageStep ? "uncertain" : "certain";
    return {
      visible: clashes.length > 0,
      certainty: overallCertainty,
      uncertaintyReasons: [...globalReasons],
      trickRisk,
      clashes,
      creatureOutcomes,
      seatEffects
    };
  }

  /**
   * Liest einen Counter-Wert (z. B. "loyalty", "defense") aus einer Frame-Karte.
   * Das Frame liefert Counter als Map {typ: anzahl} (pilotStateToFrame/games.py);
   * Roh-Pilot-State-Karten tragen eine Liste [{type, count}] — beide Formen lesen.
   * Nur Frame-Werte, nichts abgeleitet: fehlt der Counter, kommt null zurück.
   */
  function counterValue(card, counterType) {
    if (!card || typeof card !== "object") return null;
    const raw = card.counters;
    if (!raw) return null;
    if (Array.isArray(raw)) {
      for (const entry of raw) {
        if (entry && typeof entry.type === "string" && entry.type.toLowerCase() === counterType) {
          const n = Number(entry.count);
          if (Number.isFinite(n)) return n;
        }
      }
      return null;
    }
    if (typeof raw === "object") {
      for (const key of Object.keys(raw)) {
        if (String(key).toLowerCase() === counterType) {
          const n = Number(raw[key]);
          if (Number.isFinite(n)) return n;
        }
      }
    }
    return null;
  }

  /**
   * Kartenart eines Verteidiger-Permanents aus offenen Frame-Feldern
   * (type_line/types aus Pilot-State/Facts, sonst Defense-/Loyalty-Counter).
   */
  function defenderCardKind(card) {
    if (!card || typeof card !== "object") return null;
    const typeLine = typeof card.type_line === "string" ? card.type_line : "";
    const types = Array.isArray(card.types) ? card.types.map((t) => String(t)) : [];
    if (/\bBattle\b/i.test(typeLine) || types.some((t) => /^battle$/i.test(t))) return "battle";
    if (/\bPlaneswalker\b/i.test(typeLine) || types.some((t) => /planeswalker/i.test(t))) return "planeswalker";
    if (counterValue(card, "defense") !== null) return "battle";
    if (counterValue(card, "loyalty") !== null) return "planeswalker";
    return "permanent";
  }

  /**
   * Löst eine defender_id einer Angriffs-Option auf die Anzeige-Daten des
   * DefenderPickers auf — ausschließlich aus dem Frame: Leben aus
   * frame.players[].life, Loyalty/Defense aus den Countern der Karte,
   * Controller = Sitz, auf dessen Battlefield die Karte im Frame liegt.
   */
  function resolveDefenderChoice(defenderRef, labelText, attackerName, frame, players, seatNameFn, psPlayers, psCardById, facts) {
    const directSeat = matchSeatFromPlayers(defenderRef, players, seatNameFn, psPlayers);
    let seat = directSeat;
    if (seat === null) {
      const labelTarget = extractAttackLabelTarget(labelText, attackerName);
      if (labelTarget) seat = matchSeatFromPlayers(labelTarget, players, seatNameFn, psPlayers);
    }
    if (seat !== null) {
      const player = players.find((p) => p && p.seat === seat) || null;
      const life = player && typeof player.life === "number" && Number.isFinite(player.life) ? player.life : null;
      return {
        defenderRef: defenderRef !== undefined ? defenderRef : null,
        kind: "player",
        label: seatNameFn(seat),
        seat,
        objectId: null,
        controllerSeat: seat,
        controllerLabel: seatNameFn(seat),
        life,
        loyalty: null,
        defense: null,
        valueLabel: life !== null ? `Life: ${life}` : null
      };
    }
    const labelTarget = extractAttackLabelTarget(labelText, attackerName);
    const rawRef = defenderRef ? String(defenderRef).trim() : "";
    const fallbackName = labelTarget || (rawRef && !/^[0-9a-f-]{36}$/i.test(rawRef) ? rawRef : null);
    const found = findCardAcrossBoard(frame, rawRef || null, fallbackName, psCardById, facts);
    if (found) {
      const kind = defenderCardKind(found.card);
      const loyalty = counterValue(found.card, "loyalty");
      const defense = counterValue(found.card, "defense");
      return {
        defenderRef: defenderRef !== undefined ? defenderRef : null,
        kind,
        label: found.card.name || fallbackName || "Permanent",
        seat: null,
        objectId: found.card.object_id || rawRef || null,
        controllerSeat: Number.isInteger(found.seat) ? found.seat : null,
        controllerLabel: Number.isInteger(found.seat) ? seatNameFn(found.seat) : null,
        life: null,
        loyalty: kind === "planeswalker" ? loyalty : null,
        defense: kind === "battle" ? defense : null,
        valueLabel: kind === "planeswalker" && loyalty !== null
          ? `Loyalty: ${loyalty}`
          : (kind === "battle" && defense !== null ? `Defense: ${defense}` : null)
      };
    }
    return {
      defenderRef: defenderRef !== undefined ? defenderRef : null,
      kind: "unknown",
      label: fallbackName || "Verteidiger",
      seat: null,
      objectId: null,
      controllerSeat: null,
      controllerLabel: null,
      life: null,
      loyalty: null,
      defense: null,
      valueLabel: null
    };
  }

  /**
   * Ungeblocktes Schadenspotenzial eines Angreifers nur aus offenen Werten
   * (Stärke ×2 bei Doppelschlag, wie in der Kampf-Vorschau). Bei komplexem
   * oder unbekanntem Kartenzustand null — dann gibt es keine Warn-Aussage.
   */
  function attackerPotentialDamage(atkCard) {
    if (!atkCard || typeof atkCard !== "object") return null;
    if (detectComplexCombatText(atkCard).complex) return null;
    const power = Number(atkCard.power);
    if (!Number.isFinite(power)) return null;
    const kw = extractKeywords(atkCard);
    return Math.max(0, power) * (kw.doubleStrike ? 2 : 1);
  }

  function buildChoiceWarnings(choice, potentialDamage, attackerName) {
    const warnings = [];
    if (choice.kind === "player") {
      if (choice.life === null) {
        warnings.push({ code: "value_unknown", text: `Life total of ${choice.label} is not in the frame` });
      } else if (potentialDamage !== null && potentialDamage > 0 && potentialDamage >= choice.life) {
        warnings.push({
          code: "lethal",
          text: `Lethal damage possible: ${attackerName} can deal ${potentialDamage} damage unblocked (life: ${choice.life})`
        });
      }
    } else if (choice.kind === "planeswalker") {
      if (choice.loyalty === null) {
        warnings.push({ code: "value_unknown", text: `Loyalty of ${choice.label} is not in the frame` });
      } else if (potentialDamage !== null && potentialDamage > 0 && potentialDamage >= choice.loyalty) {
        warnings.push({
          code: "destroys_planeswalker",
          text: `Can destroy ${choice.label} unblocked: ${potentialDamage} damage (loyalty: ${choice.loyalty})`
        });
      }
    } else if (choice.kind === "battle") {
      if (choice.defense === null) {
        warnings.push({ code: "value_unknown", text: `Defense of ${choice.label} is not in the frame` });
      } else if (potentialDamage !== null && potentialDamage > 0 && potentialDamage >= choice.defense) {
        warnings.push({
          code: "defeats_battle",
          text: `Can defeat ${choice.label} unblocked: ${potentialDamage} damage (defense: ${choice.defense})`
        });
      }
    } else if (choice.kind === "permanent") {
      warnings.push({ code: "value_unknown", text: `Defender value of ${choice.label} is not in the frame` });
    } else if (choice.kind === "unknown") {
      warnings.push({ code: "value_unknown", text: `Defender data for ${choice.label} is not in the frame` });
    }
    return warnings;
  }

  /**
   * DefenderPicker-Modell für die Angriffs-Deklaration (#1903, Folgepaket zu
   * #1827): Gruppiert die legal_options einer declare_attacker-Entscheidung je
   * Angreifer nach Verteidiger und reichert jede echte Auswahl mit den Werten
   * an, die das Frame offen zeigt (Leben / Loyalty / Defense / Controller).
   * needed ist nur wahr, wenn mindestens ein Angreifer mehr als einen legalen
   * Verteidiger hat — bei genau einem legalen Ziel gibt es keinen Dialog.
   * Angriffs-Steuern stehen nicht im Frame und werden hier bewusst nicht
   * geschätzt oder angezeigt.
   */
  function buildDefenderPicker(frame, pendingDecision, options) {
    const empty = { needed: false, attackers: [], warnings: [] };
    if (!frame || typeof frame !== "object") return empty;
    if (!pendingDecision || pendingDecision.decision_class !== "declare_attacker") return empty;
    const legal = Array.isArray(pendingDecision.legal_options) ? pendingDecision.legal_options : [];
    if (!legal.length) return empty;
    const players = Array.isArray(frame.players) ? frame.players : [];
    const opts = options && typeof options === "object" ? options : {};
    const seatNameFn = typeof opts.seatName === "function" ? opts.seatName : (s) => `Seat ${s + 1}`;
    const facts = opts.facts && typeof opts.facts === "object" ? opts.facts : null;
    const psPlayers = Array.isArray(pendingDecision.pilot_state && pendingDecision.pilot_state.players)
      ? pendingDecision.pilot_state.players
      : [];
    const psCardById = buildPilotStateCardMap(pendingDecision);

    const byAttacker = new Map();
    for (const opt of legal) {
      if (!opt || opt.option_type === "hold_attacker") continue;
      const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
      const attackerId = meta.object_id || null;
      if (!attackerId) continue;
      if (!byAttacker.has(attackerId)) byAttacker.set(attackerId, []);
      byAttacker.get(attackerId).push(opt);
    }
    if (!byAttacker.size) return empty;

    const attackers = [];
    const warningTexts = [];
    const pushWarningText = (text) => {
      if (text && !warningTexts.includes(text)) warningTexts.push(text);
    };

    for (const [attackerId, atkOptions] of byAttacker) {
      const found = findCardAcrossBoard(frame, attackerId, null, psCardById, facts, pendingDecision.seat);
      const atkCard = found ? found.card : null;
      const firstMeta = atkOptions[0].metadata && typeof atkOptions[0].metadata === "object" ? atkOptions[0].metadata : {};
      const attackerName = (atkCard && atkCard.name) || firstMeta.name || "Attacker";
      const potentialDamage = attackerPotentialDamage(atkCard);

      const attackerWarnings = [];
      if (atkCard && MUST_BE_BLOCKED_RE.test(selfKeywordText(atkCard))) {
        attackerWarnings.push({
          code: "must_be_blocked",
          text: `${attackerName} must be blocked if able (card text)`
        });
      }

      const choiceMap = new Map();
      for (const opt of atkOptions) {
        const meta = opt.metadata && typeof opt.metadata === "object" ? opt.metadata : {};
        const choice = resolveDefenderChoice(meta.defender_id, opt.label, attackerName, frame, players, seatNameFn, psPlayers, psCardById, facts);
        const key = choice.kind === "player" && Number.isInteger(choice.seat)
          ? `seat:${choice.seat}`
          : (choice.objectId ? `object:${choice.objectId}` : `label:${choice.label}`);
        if (!choiceMap.has(key)) {
          choice.optionIds = [];
          choice.warnings = buildChoiceWarnings(choice, potentialDamage, attackerName);
          choiceMap.set(key, choice);
        }
        if (opt.option_id) choiceMap.get(key).optionIds.push(opt.option_id);
      }
      const choices = [...choiceMap.values()];

      attackerWarnings.forEach((w) => pushWarningText(w.text));
      for (const choice of choices) choice.warnings.forEach((w) => pushWarningText(w.text));

      attackers.push({
        attackerId,
        attackerName,
        attackerPt: atkCard && Number.isFinite(Number(atkCard.power)) && Number.isFinite(Number(atkCard.toughness))
          ? `${atkCard.power}/${atkCard.toughness}`
          : null,
        potentialDamage,
        needsChoice: choices.length > 1,
        warnings: attackerWarnings,
        choices
      });
    }

    return {
      needed: attackers.some((a) => a.needsChoice),
      attackers,
      warnings: warningTexts
    };
  }

  return {
    COMBAT_STEPS: new Set([...PRE_DAMAGE_COMBAT_STEPS, ...POST_DAMAGE_COMBAT_STEPS]),
    extractKeywords,
    detectComplexCombatText,
    detectHiddenCombatTrickRisk,
    buildDefenderPicker,
    evaluateCombatPreview,
    simulateOneVsOne
  };
});
