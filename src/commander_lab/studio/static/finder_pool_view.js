/* #2108 · Context-isolated Finder pool projection, fail-closed S–F tier gate, and 4-card compare. */
"use strict";

const StudioFinderPoolView = (() => {
  const DECKS = Object.freeze({
    chulane: "Chulane, Teller of Tales",
    tam: "Tam, the Possibility",
  });
  const PLAYERS = Object.freeze([6, 7, 8]);
  const BRACKETS = Object.freeze([3, 4, 5]);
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
    PRICE_UNKNOWN: "price_unknown",
    UNCLASSIFIED: "unclassified_no_local_price",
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

  function tierFromH(h, releaseGate) {
    if (!releaseGate || releaseGate.live_sf_tiers_enabled !== true) return null;
    if (!isValidH(h)) return null;
    const found = SF_BANDS.find(([lo, hi]) => h >= lo && h <= hi);
    return found ? found[2] : null;
  }

  function validateContext(deck, players, bracket) {
    if (!Object.hasOwn(DECKS, deck)) throw Error("scope: unsupported commander");
    if (!PLAYERS.includes(players)) throw Error("scope: unsupported table size");
    if (!BRACKETS.includes(bracket)) throw Error("scope: unsupported bracket");
  }

  function projectPoolBoard(raw, deck, players, bracket) {
    validateContext(deck, players, bracket);
    if (
      !raw ||
      typeof raw !== "object" ||
      raw.deck !== deck ||
      raw.commander !== DECKS[deck] ||
      raw.players !== players ||
      raw.bracket !== bracket ||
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
      const computedTier = liveSf && row.status === "reviewed" ? tierFromH(row.h, raw.release_gate) : null;
      return {
        ...row,
        id: row.oracle_id,
        tier: computedTier,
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
      bracket,
      context_id: raw.context_id || `${deck}_${players}p_b${bracket}`,
      context_status: raw.context_status || "unknown",
      no_cross_context_transfer: Boolean(raw.no_cross_context_transfer),
      evidence_only: !liveSf,
      live_sf_tiers_enabled: liveSf,
      h_determines_tier_alone: true,
      separate_signals: Array.isArray(raw.separate_signals)
        ? raw.separate_signals
        : ["deck_fit", "usage", "price", "ownership", "simulation"],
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
      if (band !== "all" && hRange(row) !== band) return false;
      if (tier !== "all") {
        if (!liveSf) return false;
        const rowTier = row.tier || tierFromH(row.h, releaseGate);
        if (rowTier !== tier) return false;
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

    if (term) {
      const exactIdx = matches.findIndex(r => r.name.toLocaleLowerCase() === term);
      if (exactIdx > 0) {
        matches.unshift(matches.splice(exactIdx, 1)[0]);
      }
    }
    return matches;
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
    BRACKETS,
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
    toggleCompare,
  };
})();

if (typeof module !== "undefined" && module.exports) {
  module.exports = StudioFinderPoolView;
}
