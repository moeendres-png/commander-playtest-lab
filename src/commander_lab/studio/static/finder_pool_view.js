/* #2108 · Bracket-free Finder pool projection, 4–8P player scaling, fail-closed S–F gate, and 4-card compare. */
"use strict";

const StudioFinderPoolView = (() => {
  const DECKS = Object.freeze({
    chulane: "Chulane, Teller of Tales",
    tam: "Tam, the Possibility",
  });
  const PLAYERS = Object.freeze([4, 5, 6, 7, 8]);
  const FOCUS_PLAYERS = Object.freeze([6, 7, 8]);
  const ANCHOR_PLAYERS = 6;
  const SCALING_DIRECTIONS = Object.freeze([
    "positive",
    "neutral",
    "negative",
    "conditional",
    "nonlinear",
  ]);
  const SF_TIERS = Object.freeze(["S", "A", "B", "C", "D", "F"]);
  const SF_BANDS = Object.freeze([
    [90, 100, "S"],
    [75, 85, "A"],
    [60, 70, "B"],
    [45, 55, "C"],
    [25, 40, "D"],
    [0, 20, "F"],
  ]);
  const MAX_COMPARE = 4;
  const CARPET_OF_FLOWERS_OID = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412";
  const POOL_STATUSES = Object.freeze({
    OWNED: "relevant_owned",
    WITHIN_BUDGET: "relevant_within_budget",
    OVER_BUDGET_HIDDEN: "over_budget_hidden",
    BUDGET_UNKNOWN: "budget_unknown",
    UNCLASSIFIED: "unclassified_no_local_budget",
  });

  const LANES = {
    all: () => true,
    land: r => r.land === true,
    nonland: r => r.land === false,
    mana: r => /\bmana\b|ramp|fixing|acceleration|mana source/i.test(r.role || ""),
    draw: r => /draw|card advantage|cantrip|karten(vorteil|ziehen)/i.test(r.role || ""),
    walker: r =>
      /\bplaneswalker\b/i.test(r.type_line || r.facts?.type || "") ||
      (r.keywords || r.facts?.keywords || []).includes("Proliferate") ||
      /walker|superfriends|proliferat|loyalty/i.test(r.role || ""),
    interact: r =>
      /interaction|removal|wipe|counterspell|bounce|protection|exile|sweep|board clear|disrupt/i.test(
        r.role || ""
      ),
    landfall: r =>
      (r.keywords || r.facts?.keywords || []).includes("Landfall") ||
      /landfall|extra land/i.test(r.role || ""),
  };

  function isValidH(n) {
    return Number.isInteger(n) && n >= 0 && n <= 100 && n % 5 === 0;
  }

  function hRange(row) {
    return isValidH(row?.h) ? String(15 * Math.floor(row.h / 15)) : "none";
  }

  function tierFromH(h, releaseGate, isLand = false) {
    if (!releaseGate || releaseGate.live_sf_tiers_enabled !== true) return null;
    if (isLand && releaseGate.land_sf_tiers_enabled === false) return null;
    if (!isLand && releaseGate.nonland_sf_tiers_enabled === false) return null;
    if (!isValidH(h)) return null;
    const found = SF_BANDS.find(([lo, hi]) => h >= lo && h <= hi);
    return found ? found[2] : null;
  }

  // Provisional working label: H band alone, no gate. It is never the qualified `tier`.
  function tierFromHProvisional(h) {
    if (!isValidH(h)) return null;
    const found = SF_BANDS.find(([lo, hi]) => h >= lo && h <= hi);
    return found ? found[2] : null;
  }

  function provisionalTiersActive(board) {
    return Boolean(
      board &&
      board.provisional_sf_tiers_enabled === true &&
      board.live_sf_tiers_enabled !== true &&
      board.release_gate?.live_sf_tiers_enabled !== true
    );
  }

  // The S-F label a row may show: the qualified tier when live, else the provisional label only
  // while the provisional lane is active.
  function displayTier(row, board) {
    if (board && (board.live_sf_tiers_enabled === true || board.release_gate?.live_sf_tiers_enabled === true)) {
      return row.tier || null;
    }
    return provisionalTiersActive(board) && row.provisional === true ? row.tier_provisional || null : null;
  }

  // List/value text: "S* · H 90" for a provisional tier, "H 85*" for provisional H without one.
  // `word` adds the visible "(provisional)" label used in the profile and comparison dialog.
  // " (provisional)" for a provisional row; " (provisional: scaling only)" when only the 4-8P scaling
  // is provisional and the H is an older working judgment; " (provisional: rules-verified scaling)" when
  // the scaling is the rules-verified companion fallback. Empty without a word or provisional row.
  // A corrected provisional H (#2462) adds " (provisional: corrected from H <old>)".
  function provisionalSuffix(row, word = "", scalingWord = "", companionWord = "", correctedWord = "", landWord = "") {
    if (row.provisional !== true) return "";
    // A land in the lane (#2462) adds " (provisional: land)"; shown even without the general word.
    const land = row.provisional_land === true && landWord ? ` (${landWord})` : "";
    const corrected = row.provisional_corrected === true && correctedWord && isValidH(row.h_provisional_original);
    if (!word) return land;
    if (corrected) return land + ` (${correctedWord} ${row.h_provisional_original})`;
    // A land that carries the scaling supplement keeps its land word and adds the scaling-only note.
    if (land) return row.provisional_scaling_only === true && scalingWord ? land + ` (${scalingWord})` : land;
    if (row.provisional_companion_scaling === true && companionWord) return ` (${companionWord})`;
    return row.provisional_scaling_only === true && scalingWord ? ` (${scalingWord})` : ` (${word})`;
  }

  function valueText(row, board, word = "", scalingWord = "", companionWord = "", correctedWord = "", landWord = "") {
    const suffix = provisionalSuffix(row, word, scalingWord, companionWord, correctedWord, landWord);
    if (row.tier) return `${row.tier} · H ${row.h}`;
    const prov = displayTier(row, board);
    if (prov) return `${prov}* · H ${row.h}${suffix}`;
    if (row.provisional === true && isValidH(row.h)) return `H ${row.h}*${suffix}`;
    if (isValidH(row.h)) return `H ${row.h}`;
    return row.status === "hold" ? "HOLD" : "–";
  }

  function validateContext(deck, players = ANCHOR_PLAYERS) {
    if (!Object.hasOwn(DECKS, deck)) throw Error("scope: unsupported commander");
    if (!PLAYERS.includes(players)) throw Error("scope: unsupported table size");
  }

  function projectPoolBoard(raw, deck, players = ANCHOR_PLAYERS) {
    validateContext(deck, players);
    if (
      !raw ||
      typeof raw !== "object" ||
      raw.deck !== deck ||
      raw.commander !== DECKS[deck] ||
      raw.players !== players ||
      (raw.bracket !== undefined && raw.bracket !== null) ||
      raw.bracket_scoring_removed !== true ||
      raw.h_determines_tier_alone !== true ||
      !raw.release_gate ||
      typeof raw.release_gate !== "object" ||
      !Array.isArray(raw.rows)
    ) {
      throw Error("scope: invalid finder pool payload");
    }
    const liveSf = raw.release_gate.live_sf_tiers_enabled === true;
    if (liveSf && raw.provisional_sf_tiers_enabled === true) {
      throw Error("scope: provisional tiers cannot coexist with a live qualified gate");
    }
    const provisionalOn = raw.provisional_sf_tiers_enabled === true && !liveSf;
    const rows = raw.rows.map(row => {
      if (!row || typeof row !== "object" || typeof row.oracle_id !== "string" || typeof row.name !== "string") {
        throw Error("row: invalid entry");
      }
      const fullRelease = liveSf && raw.release_gate.land_sf_tiers_enabled === true;
      if (deck === "chulane" && row.oracle_id === CARPET_OF_FLOWERS_OID && !fullRelease) {
        if (row.h !== null || row.status !== "hold") {
          throw Error("hold_violation: Carpet of Flowers must stay HOLD");
        }
      }
      const isLand = row.land === true;
      const serverTier = row.tier ?? null;
      if (serverTier !== null && (
        row.status !== "reviewed" || serverTier !== tierFromH(row.h, raw.release_gate, isLand)
      )) {
        throw Error("tier_leak: released row tier conflicts with scope, lane, or H");
      }
      // Land marker (#2462): a land in the provisional lane, never with a qualified tier. A land
      // needs no scaling delta for its provisional tier; every other row keeps the old rules.
      const landMarker = row.provisional_land === true;
      if (landMarker && (!provisionalOn || row.provisional !== true || !isLand || serverTier !== null)) {
        throw Error("tier_leak: land marker conflicts with lane, row type, or tier");
      }
      const serverProvisionalTier = row.tier_provisional ?? null;
      if (serverProvisionalTier !== null && (
        !provisionalOn ||
        row.provisional !== true ||
        (isLand && !landMarker) ||
        row.status === "hold" ||
        (!Number.isInteger(row.scaling_delta) && !landMarker) ||
        serverProvisionalTier !== tierFromHProvisional(row.h)
      )) {
        throw Error("tier_leak: provisional tier conflicts with flag, lane, scaling, or H");
      }
      // Scaling-only (#2108) also holds for an older land (#2462), but only together with the land
      // marker; a land without it, a nonland with the land marker or a HOLD row stays a leak.
      const scalingOnly = row.provisional_scaling_only === true;
      if (scalingOnly && (
        !provisionalOn || row.provisional !== true || (isLand && !landMarker) ||
        row.status === "hold" || serverTier !== null
      )) {
        throw Error("tier_leak: scaling-only marker conflicts with lane, row type, or tier");
      }
      const companion = row.provisional_companion_scaling === true;
      if (companion && (
        !provisionalOn || row.provisional !== true || isLand ||
        (row.status !== "single" && row.status !== "reviewed") ||
        row.scaling_status !== "verified_rules_companion" ||
        serverTier !== null || scalingOnly
      )) {
        throw Error("tier_leak: companion-scaling marker conflicts with lane, row type, or tier");
      }
      const corrected = row.provisional_corrected === true;
      const originalH = row.h_provisional_original ?? null;
      const baseH = row.h_base === undefined ? row.h : row.h_base;
      if (
        (corrected && (
          !provisionalOn || row.provisional !== true || (isLand && !landMarker) || row.status === "hold" ||
          serverTier !== null || scalingOnly || companion || !isValidH(originalH) || originalH === baseH
        )) ||
        (!corrected && originalH !== null)
      ) {
        throw Error("tier_leak: corrected marker conflicts with lane, row type, tier, or original H");
      }
      return {
        ...row,
        id: row.oracle_id,
        tier: serverTier,
        provisional: row.provisional === true,
        provisional_scaling_only: scalingOnly,
        provisional_companion_scaling: companion,
        provisional_corrected: corrected,
        provisional_land: landMarker,
        h_provisional_original: originalH,
        tier_provisional: serverProvisionalTier,
        h_base: row.h_base === undefined ? row.h : row.h_base,
        scaling_delta: row.scaling_delta === undefined ? (players === ANCHOR_PLAYERS ? 0 : null) : row.scaling_delta,
        scaling_direction: row.scaling_direction || "unassessed",
        scaling_mechanism: row.scaling_mechanism || "none",
        scaling_status: row.scaling_status || "unassessed",
        scaling_affected: Boolean(row.scaling_affected),
        player_scaling: row.player_scaling || null,
        facts: {
          type: row.type_line || "",
          mana: row.mana_cost || "",
          keywords: Array.isArray(row.keywords) ? row.keywords : [],
          front: row.image_url_front || null,
          back: row.image_url_back || null,
        },
        owned_info: {
          owned: row.owned === true,
          free: Number.isInteger(row.free) ? row.free : 0,
          reserved: Number.isInteger(row.reserved) ? row.reserved : 0,
          status: row.ownership_status || "nicht_besitz",
        },
      };
    });

    return {
      deck,
      commander: raw.commander,
      players,
      anchor_players: ANCHOR_PLAYERS,
      supported_players: [...PLAYERS],
      focus_players: [...FOCUS_PLAYERS],
      bracket_scoring_removed: true,
      reference_deck_metadata_only: Boolean(raw.reference_deck_metadata_only),
      context_id: raw.context_id || `${deck}_${players}p`,
      context_status: raw.context_status || "unknown",
      no_cross_context_transfer: false,
      evidence_only: !liveSf,
      live_sf_tiers_enabled: liveSf,
      provisional_sf_tiers_enabled: provisionalOn,
      provisional_row_count: Number.isInteger(raw.provisional_row_count) ? raw.provisional_row_count : 0,
      provisional_scaling_only_count: Number.isInteger(raw.provisional_scaling_only_count)
        ? raw.provisional_scaling_only_count
        : 0,
      provisional_land_count: Number.isInteger(raw.provisional_land_count) ? raw.provisional_land_count : 0,
      provisional_corrected_count: Number.isInteger(raw.provisional_corrected_count)
        ? raw.provisional_corrected_count
        : 0,
      provisional_correction_stale_count: Number.isInteger(raw.provisional_correction_stale_count)
        ? raw.provisional_correction_stale_count
        : 0,
      h_determines_tier_alone: true,
      separate_signals: Array.isArray(raw.separate_signals)
        ? raw.separate_signals
        : ["deck_fit", "usage", "budget", "ownership", "simulation"],
      release_gate: raw.release_gate,
      collection_available: Boolean(raw.collection_available),
      include_hidden: Boolean(raw.include_hidden),
      counts: raw.counts || {},
      overlay_summary: raw.overlay_summary || null,
      rows,
    };
  }

  function filterRows(rows, opts = {}) {
    const {
      query = "",
      lane = "all",
      stage = "all",
      band = "all",
      tier = "all",
      poolStatus = "all",
      scalingFilter = "all",
      sortMode = "name",
      players = ANCHOR_PLAYERS,
      includeHidden = false,
      releaseGate = null,
      provisionalTiers = false,
    } = opts;
    const laneFn = LANES[lane] || LANES.all;
    const term = String(query).trim().toLocaleLowerCase();
    const liveSf = Boolean(releaseGate && releaseGate.live_sf_tiers_enabled === true);

    const matches = rows.filter(row => {
      const pStatus = row.pool_status || POOL_STATUSES.UNCLASSIFIED;
      if (!includeHidden && pStatus === POOL_STATUSES.OVER_BUDGET_HIDDEN) return false;
      if (poolStatus === "active") {
        if (pStatus !== POOL_STATUSES.OWNED && pStatus !== POOL_STATUSES.WITHIN_BUDGET) return false;
      } else if (poolStatus !== "all" && pStatus !== poolStatus) {
        return false;
      }
      if (stage !== "all" && row.status !== stage) return false;
      if (!laneFn(row)) return false;
      if (scalingFilter === "affected") {
        if (!row.scaling_affected) return false;
      } else if (scalingFilter !== "all") {
        if ((row.scaling_direction || "unassessed") !== scalingFilter) return false;
      }
      if (band !== "all" && hRange(row) !== band) return false;
      if (tier !== "all") {
        if (liveSf) {
          if (row.tier !== tier || row.tier !== tierFromH(row.h, releaseGate, row.land === true)) return false;
        } else if (provisionalTiers === true) {
          if (
            row.provisional !== true ||
            (row.land === true && row.provisional_land !== true) ||
            row.tier_provisional !== tier ||
            row.tier_provisional !== tierFromHProvisional(row.h)
          ) return false;
        } else {
          return false;
        }
      }
      if (term) {
        const hay = [
          row.name,
          row.role,
          row.type_line,
          row.facts?.type,
          ...(row.keywords || row.facts?.keywords || []),
        ];
        if (!hay.some(s => typeof s === "string" && s.toLocaleLowerCase().includes(term))) {
          return false;
        }
      }
      return true;
    });

    return sortRows(matches, sortMode, players, term);
  }

  function sortRows(rows, sortMode = "name", players = ANCHOR_PLAYERS, term = "") {
    const out = [...rows];
    const normTerm = String(term || "").trim().toLocaleLowerCase();
    if (sortMode === "h_desc") {
      out.sort((a, b) => {
        const ha = isValidH(a.h) ? a.h : -1;
        const hb = isValidH(b.h) ? b.h : -1;
        if (hb !== ha) return hb - ha;
        const da = Number.isInteger(a.scaling_delta) ? a.scaling_delta : -99;
        const db = Number.isInteger(b.scaling_delta) ? b.scaling_delta : -99;
        if (db !== da) return db - da;
        const ba = isValidH(a.h_base) ? a.h_base : -1;
        const bb = isValidH(b.h_base) ? b.h_base : -1;
        if (bb !== ba) return bb - ba;
        return a.name.localeCompare(b.name, "en") || a.oracle_id.localeCompare(b.oracle_id);
      });
    } else if (sortMode === "scaling_desc") {
      out.sort((a, b) => {
        const aa = Number.isInteger(a.scaling_delta) ? 1 : 0;
        const ab = Number.isInteger(b.scaling_delta) ? 1 : 0;
        if (ab !== aa) return ab - aa;
        const da = Number.isInteger(a.scaling_delta) ? a.scaling_delta : -99;
        const db = Number.isInteger(b.scaling_delta) ? b.scaling_delta : -99;
        if (db !== da) return db - da;
        const ha = isValidH(a.h) ? a.h : -1;
        const hb = isValidH(b.h) ? b.h : -1;
        if (hb !== ha) return hb - ha;
        return a.name.localeCompare(b.name, "en") || a.oracle_id.localeCompare(b.oracle_id);
      });
    }
    if (normTerm) {
      const exactIdx = out.findIndex(r => r.name.toLocaleLowerCase() === normTerm);
      if (exactIdx > 0) {
        out.unshift(out.splice(exactIdx, 1)[0]);
      }
    }
    return out;
  }

  function toggleCompare(selectedIds, oracleId, maxCompare = MAX_COMPARE) {
    const list = Array.isArray(selectedIds) ? [...selectedIds] : [...(selectedIds || [])];
    const idx = list.indexOf(oracleId);
    if (idx >= 0) {
      list.splice(idx, 1);
      return list;
    }
    if (list.length >= maxCompare) {
      return list;
    }
    list.push(oracleId);
    return list;
  }

  return {
    DECKS,
    PLAYERS,
    FOCUS_PLAYERS,
    ANCHOR_PLAYERS,
    SCALING_DIRECTIONS,
    SF_TIERS,
    SF_BANDS,
    MAX_COMPARE,
    CARPET_OF_FLOWERS_OID,
    POOL_STATUSES,
    LANES,
    isValidH,
    hRange,
    tierFromH,
    tierFromHProvisional,
    provisionalTiersActive,
    displayTier,
    valueText,
    provisionalSuffix,
    validateContext,
    projectPoolBoard,
    filterRows,
    sortRows,
    toggleCompare,
  };
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = StudioFinderPoolView;
}
