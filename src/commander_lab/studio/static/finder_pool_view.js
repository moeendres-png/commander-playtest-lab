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

  function qualifiedSeatH(row, players) {
    if (!isValidH(row.h)) return false;
    if (players === ANCHOR_PLAYERS) return row.h_base === undefined || row.h_base === row.h;
    const d = row.scaling_delta;
    return row.scaling_status === "qualified" && isValidH(row.h_base) &&
      Number.isInteger(d) && d >= -15 && d <= 15 && d % 5 === 0 &&
      row.h === Math.min(100, Math.max(0, row.h_base + d));
  }

  function hRange(row) {
    return isValidH(row?.h) ? String(15 * Math.floor(row.h / 15)) : "none";
  }

  function tierFromH(h, releaseGate, isLand = false) {
    if (!releaseGate || releaseGate.live_sf_tiers_enabled !== true) return null;
    if (isLand &&
        (releaseGate.land_sf_tiers_enabled !== true ||
         releaseGate.qualification_scope === "nonland_only_l3" ||
         releaseGate.release_status === "RELEASED_NONLAND_L3_LAND_HOLD")) return null;
    if (!isLand && releaseGate.nonland_sf_tiers_enabled !== true) return null;
    if (!isValidH(h)) return null;
    const found = SF_BANDS.find(([lo, hi]) => h >= lo && h <= hi);
    return found ? found[2] : null;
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
    const rows = raw.rows.map(row => {
      if (!row || typeof row !== "object" || typeof row.oracle_id !== "string" || typeof row.name !== "string") {
        throw Error("row: invalid entry");
      }
      if (!liveSf && row.tier !== null && row.tier !== undefined) {
        throw Error("tier_leak: live tier present while release gate is STOP");
      }
      if (deck === "chulane" && row.oracle_id === CARPET_OF_FLOWERS_OID && !liveSf) {
        if (row.h !== null || row.status !== "hold") {
          throw Error("hold_violation: Carpet of Flowers must stay HOLD");
        }
      }
      const isLand = row.land === true;
      const publishedTier = row.tier ?? null;
      const allowedTier = row.qualification_status === "qualified"
        && row.status === "reviewed" && typeof row.land === "boolean"
        && row.eligibility_status === "verified" && qualifiedSeatH(row, players)
        ? tierFromH(row.h, raw.release_gate, isLand)
        : null;
      if (publishedTier !== null && publishedTier !== allowedTier) {
        throw Error("tier_leak: tier not backed by a qualified row and lane");
      }
      return {
        ...row,
        id: row.oracle_id,
        tier: publishedTier,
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
        if (!liveSf) return false;
        if (
          row.qualification_status !== "qualified" ||
          row.status !== "reviewed" ||
          typeof row.land !== "boolean" ||
          row.eligibility_status !== "verified" ||
          !qualifiedSeatH(row, players) ||
          row.tier !== tier ||
          tierFromH(row.h, releaseGate, row.land === true) !== tier
        ) return false;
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
        if (players !== ANCHOR_PLAYERS) {
          const aa = isValidH(a.h) && Number.isInteger(a.scaling_delta) ? 1 : 0;
          const ab = isValidH(b.h) && Number.isInteger(b.scaling_delta) ? 1 : 0;
          if (aa !== ab) return ab - aa;
        }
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
