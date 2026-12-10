"use strict";
// PLAY seat plate (#1933): life, poison pill, commander damage chips, the zone counters and the opponent's
// hand as fanned backs. Display only: every number is the engine's own (nothing is added up, nothing is
// derived), an unknown value is a dash and never 0, and the commander tax stays a dash until the engine
// publishes it. The page decides no rule here.

const StudioSeatPlate = (() => {
  // Display constants only. The page never says "lethal" and never eliminates a seat: XMage decides.
  // COMMANDER_DAMAGE_DENOMINATOR is the 21 of rule 903.10a (comprehensive rules), shown as the denominator
  // of every commander-damage number so that no count appears without it. It belongs to one commander, not
  // to a player: two partners are two chips and two cells, never one summed value.
  const COMMANDER_DAMAGE_DENOMINATOR = 21;
  // PULSE_FROM is a project display threshold (not a rule and not a published standard): from this value a
  // chip gets the warning glyph and a short pulse.
  const PULSE_FROM = 15;
  // Design thresholds of this project, not published standards: the opponent life 26 px and own life 36 px
  // (partie.css) and the card floors 72x88 own / 60x74 opponent (table_layout.js, partie.css). The one
  // published figure is WCAG 2.5.8: an interactive target is at least 24x24 CSS px, kept for every control.
  const MAX_INLINE_CHIPS = 2;
  const MAX_BACKS = 8;
  const TAX_CELL = Object.freeze({ text: "—", title: "provided by the engine once the bridge supports it" });

  const isCount = (value) => typeof value === "number" && Number.isFinite(value) && value >= 0;

  function castsText(casts) {
    return Number.isInteger(casts) && casts >= 0 ? `cast ${casts}` : null;
  }
  function shortName(name) {
    const text = typeof name === "string" && name ? name : "?";
    return text.split(",")[0].trim();
  }

  // received: [{fromSeat, fromName, total}] as the engine reported them; only values above 0 get a chip
  function damageChips(received) {
    return (Array.isArray(received) ? received : [])
      .filter((hit) => hit && typeof hit.total === "number" && Number.isFinite(hit.total) && hit.total > 0)
      .map((hit) => ({ fromSeat: Number.isInteger(hit.fromSeat) ? hit.fromSeat : null, fromName: typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?", total: hit.total, pulse: hit.total >= PULSE_FROM }))
      .sort((a, b) => b.total - a.total || (a.fromSeat ?? 99) - (b.fromSeat ?? 99));
  }

  // The pulse is an attention cue for a change, not ambient motion: it runs only when a value rises since the last
  // drawing of that victim/commander pair. The previous totals are kept here, keyed by victim seat and commander.
  const lastTotals = new Map();
  function markRises(chips, victimSeat) {
    return (Array.isArray(chips) ? chips : []).map((chip) => {
      const key = `${victimSeat}:${chip.fromSeat}:${chip.fromName}`;
      const before = lastTotals.get(key);
      lastTotals.set(key, chip.total);
      return Object.assign({}, chip, { rising: before !== undefined && chip.total > before });
    });
  }
  function resetPulses() { lastTotals.clear(); }

  // commanders: the frame's per-seat map {seat: {commanders: [{name, casts}], received: [...]}}
  function matrix(commanders, seats) {
    const map = commanders && typeof commanders === "object" ? commanders : {};
    const order = (Array.isArray(seats) ? seats : []).filter((seat) => Number.isInteger(seat));
    const sources = [];
    for (const seat of order) {
      const info = map[seat];
      for (const entry of info && Array.isArray(info.commanders) ? info.commanders : []) {
        sources.push({ seat, name: typeof entry.name === "string" && entry.name ? entry.name : "?", cast: castsText(entry.casts) });
      }
    }
    const rows = order.map((seat) => {
      const info = map[seat];
      const received = info && Array.isArray(info.received) ? info.received : [];
      return {
        seat,
        cells: sources.map((src) => {
          const hit = received.find((r) => r && r.fromSeat === src.seat && r.fromName === src.name);
          return { total: hit && typeof hit.total === "number" && Number.isFinite(hit.total) ? hit.total : null };
        }),
      };
    });
    return { sources, rows };
  }

  function chipNode(h, chip) {
    const hot = chip.pulse;
    const value = `${chip.total}/${COMMANDER_DAMAGE_DENOMINATOR}`;
    return h("span", {
      class: `cmd-chip${hot ? " hot prominent" : ""}${hot && chip.rising ? " rising" : ""}`,
      "data-dmg": String(chip.total),
      title: `${value} combat damage from the commander ${chip.fromName}, as reported by the engine (display of rule 903.10a; one commander, not summed)${hot ? ", from 15 shown with a warning" : ""}`,
    }, hot ? `⚠ ${value}` : `⚔ ${value}`, h("span", { class: `cmd-chip-from${chip.fromSeat !== null ? ` s${chip.fromSeat}` : ""}` }, shortName(chip.fromName)),
      chip.fromSeat !== null ? h("span", { class: `cmd-chip-seat s${chip.fromSeat}` }, `S${chip.fromSeat + 1}`) : null);
  }

  // Pure frame-to-frame life delta per seat (Bold-UX C1 N1b): returns {} when either frame is missing
  // or on a replay seek jump (caller passes prevFrame = null). Zero delta is omitted (no ghost).
  function lifeDeltas(prevFrame, currFrame) {
    const out = {};
    if (!prevFrame || !currFrame || !Array.isArray(prevFrame.players) || !Array.isArray(currFrame.players)) {
      return out;
    }
    const prevBySeat = new Map();
    for (const p of prevFrame.players) {
      if (p && Number.isInteger(p.seat) && typeof p.life === "number" && Number.isFinite(p.life)) {
        prevBySeat.set(p.seat, p.life);
      }
    }
    for (const p of currFrame.players) {
      if (!p || !Number.isInteger(p.seat) || typeof p.life !== "number" || !Number.isFinite(p.life)) continue;
      if (!prevBySeat.has(p.seat)) continue;
      const delta = p.life - prevBySeat.get(p.seat);
      if (delta === 0) continue;
      out[p.seat] = {
        delta,
        text: delta > 0 ? `+${delta}` : String(delta),
        sign: delta > 0 ? "gain" : "loss"
      };
    }
    return out;
  }

  // p: {seat, own, lifeText, currentLifeText, lifeDelta, danger, name, nameTitle, poison, chips, hasMatrix, onMatrix, statusNodes, extraNodes, pickNode, focusNode}
  function buildPlate(h, p) {
    const chips = Array.isArray(p.chips) ? p.chips : [];
    const limit = Number.isInteger(p.maxChips) && p.maxChips >= 0 ? p.maxChips : MAX_INLINE_CHIPS;
    const shown = chips.slice(0, limit);
    const more = chips.length - shown.length;
    const open = typeof p.onMatrix === "function" ? p.onMatrix : null;
    const delta = p.lifeDelta && p.lifeDelta.text ? p.lifeDelta : null;
    return h("div", { class: `seat-plate danger-${p.danger || "ok"}` },
      h("span", { class: `life${p.danger === "warn" ? " warn low" : p.danger === "critical" ? " critical low" : ""}${p.danger === "eliminated" ? " eliminated" : ""}${p.currentLifeText ? " projected" : ""}`, "data-danger": p.danger || "ok", title: p.currentLifeText ? `Projected life (currently ${p.currentLifeText})` : "Life total" }, String(p.lifeText)),
      p.currentLifeText ? h("span", { class: "life-current", title: "Current life total before combat" }, `now ${p.currentLifeText}`) : null,
      delta ? h("span", { class: `life-delta-ghost ${delta.sign}`, "aria-hidden": "true" }, delta.text) : null,
      h("b", { class: `seat-name s${p.seat}`, title: p.nameTitle || p.name }, p.name),
      p.label ? h("span", { class: "seat-label", title: p.label }, p.label) : null,
      ...(Array.isArray(p.statusNodes) ? p.statusNodes : []),
      isCount(p.poison) && p.poison > 0
        ? h("span", { class: `poison-pill${p.poison >= 10 ? " hot" : ""}`, title: p.poison >= 10 ? `${p.poison} poison counters (rule 104.3d; engine decides)` : `${p.poison} poison counters` }, `☠ ${p.poison}`)
        : null,
      h("span", { class: "plate-spacer" }),
      ...shown.map((chip) => chipNode(h, chip)),
      more > 0 ? h("button", { type: "button", class: "cmd-chip-more", title: "More commander damage: open the matrix", "aria-haspopup": "dialog", onclick: open }, `+${more}`) : null,
      p.hasMatrix ? h("button", { type: "button", class: "cmd-matrix-btn", title: "Commander damage matrix (all seats)", "aria-label": "Open the commander damage matrix", "aria-haspopup": "dialog", onclick: open }, "⚔", h("span", { class: "btn-text" }, " Matrix")) : null,
      ...(Array.isArray(p.extraNodes) ? p.extraNodes : []),
      p.pickNode || null,
      p.focusNode || null);
  }

  // s: {own, handCount, libraryCount, yardNode, exileNode, planNode}
  function buildStats(h, s) {
    const known = isCount(s.handCount);
    const backs = !s.own && known ? Math.min(s.handCount, MAX_BACKS) : 0;
    return h("div", { class: "zone-stats" },
      h("div", { class: "hand-line" },
        backs > 0 ? h("span", { class: "opp-hand-backs", "aria-hidden": "true" }, Array.from({ length: backs }, (_, i) => h("span", { class: `hand-back hb-${i}` }))) : null,
        h("span", { class: "hand-count stat", title: s.own ? "Cards in the own hand" : "Cards in this hand, the count is public" }, `Hand ${known ? s.handCount : "—"}`)),
      h("span", { class: "stat" }, `Library ${isCount(s.libraryCount) ? s.libraryCount : "—"}`),
      s.yardNode || null,
      s.exileNode || null,
      s.planNode || null);
  }

  // The matrix dialog: rows are the victims, columns the commanders; a cell is the engine's total or a dash.
  function buildMatrixDialog(h, model, seatName, onClose, outgoing) {
    const head = h("tr", null, h("th", { scope: "col" }, "Received by ↓ / from →"),
      ...model.sources.map((src) => h("th", { scope: "col", title: `${src.name} (${seatName(src.seat)})` },
        h("div", { class: `s${src.seat}` }, shortName(src.name)),
        h("div", { class: "muted" }, src.cast || "cast —"),
        h("div", { class: "muted", title: TAX_CELL.title }, `tax ${TAX_CELL.text}`))));
    const rows = model.rows.map((row) => h("tr", null, h("th", { scope: "row", class: `s${row.seat}` }, seatName(row.seat)),
      ...row.cells.map((cell) => {
        if (cell.total === null) return h("td", { title: "Not reported by the engine" }, "—");
        const hot = cell.total >= PULSE_FROM;
        const value = `${cell.total}/${COMMANDER_DAMAGE_DENOMINATOR}`;
        return h("td", { class: hot ? "hot" : "" }, hot ? `⚠ ${value}` : value);
      })));
    const outItems = [];
    if (outgoing && typeof outgoing === "object") {
      for (const [seatKey, list] of Object.entries(outgoing)) {
        const fromSeat = Number(seatKey);
        for (const cmd of Array.isArray(list) ? list : []) {
          const parts = (cmd.targets || []).map((t) => `${seatName(t.victimSeat)}: ${t.total}/${COMMANDER_DAMAGE_DENOMINATOR}`);
          if (parts.length) outItems.push(h("li", null, h("span", { class: `s${fromSeat}` }, `${shortName(cmd.fromName)} (${seatName(fromSeat)})`), ` → ${parts.join(", ")}`));
        }
      }
    }
    return [
      h("h2", null, "Commander damage matrix"),
      h("p", { class: "muted" }, "Combat damage dealt by each commander, exactly as the engine reports it. A dash means the engine reported nothing; totals of different commanders are never added up. The /21 is the commander-damage figure of rule 903.10a, shown as the denominator; the engine decides what follows from it."),
      h("table", { class: "cmd-matrix" }, h("thead", null, head), h("tbody", null, ...rows)),
      outItems.length ? h("div", { class: "cmd-outgoing-section" }, h("h3", null, "Outgoing by commander"), h("ul", { class: "cmd-outgoing-list" }, ...outItems)) : null,
      h("p", null, h("button", { type: "button", onclick: onClose }, "Close")),
    ].filter(Boolean);
  }

  function buildOpponentManaSummary(battlefield) {
    const perms = Array.isArray(battlefield) ? battlefield : [];
    const counts = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };
    const utilityLands = [];
    let totalOpen = 0;
    let entersTappedCount = 0;
    for (const p of perms) {
      if (!p || p.face_down) continue;
      if (p.tapped) {
        if (p.enters_tapped) entersTappedCount += 1;
        continue;
      }
      const colors = Array.isArray(p.producible_mana_colors) ? p.producible_mana_colors : [];
      if (colors.length > 0) {
        totalOpen += 1;
        for (const c of colors) {
          if (Object.prototype.hasOwnProperty.call(counts, c)) counts[c] += 1;
        }
        if (Array.isArray(p.abilities) && p.abilities.length > 1) {
          utilityLands.push(p.name || "Land");
        }
      }
    }
    return {
      counts,
      totalOpen,
      utilityLands: utilityLands.slice(0, 2),
      utilityOverflow: Math.max(0, utilityLands.length - 2),
      entersTappedCount,
    };
  }

  function buildExposureRadar(battlefield) {
    const perms = Array.isArray(battlefield) ? battlefield : [];
    const mana = buildOpponentManaSummary(perms);
    const openBlockers = perms.filter((p) => p && !p.tapped && !p.phased_out && p.power !== undefined && p.power !== null).length;
    return {
      manaShield: mana.totalOpen > 0,
      blockerShield: openBlockers > 0,
      totalOpenMana: mana.totalOpen,
      openBlockers,
    };
  }

  function renderOpponentManaBar(h, battlefield) {
    const summary = buildOpponentManaSummary(battlefield);
    const pips = Object.entries(summary.counts)
      .filter(([, n]) => n > 0)
      .map(([sym, n]) => h("span", { class: "mana-pip", "data-mana": sym }, `${sym}:${n}`));
    return h("div", { class: "opp-mana-bar" },
      h("span", { class: "muted" }, `Open mana: ${summary.totalOpen}`),
      ...pips,
      ...summary.utilityLands.map((u) => h("span", { class: "pill" }, u)),
      summary.utilityOverflow > 0 ? h("span", { class: "pill" }, `+${summary.utilityOverflow}`) : null,
      summary.entersTappedCount > 0 ? h("span", { class: "pill" }, `Tapped: ${summary.entersTappedCount}`) : null);
  }

  function renderExposureRadar(h, battlefield) {
    const radar = buildExposureRadar(battlefield);
    return h("div", { class: "exposure-radar" },
      h("span", { class: `exposure-shield${radar.manaShield ? " active" : ""}` }, `Mana shield: ${radar.totalOpenMana}`),
      h("span", { class: `exposure-shield${radar.blockerShield ? " active" : ""}` }, `Blockers: ${radar.openBlockers}`));
  }

  function normalizeTableOptions(opts) {
    const o = opts || {};
    const seats = Number.isFinite(Number(o.seats)) ? Number(o.seats) : 4;
    const rawFree = o.freeMulligans !== undefined ? o.freeMulligans : o.free_mulligans;
    const freeMulligans = Number.isFinite(Number(rawFree)) && Number(rawFree) >= 0
      ? Math.floor(Number(rawFree))
      : (seats > 2 ? 1 : 0);
    const rawRule = String(o.mulliganRule || o.mulligan_rule || "LONDON").toUpperCase();
    const mulliganRule = ["LONDON", "VANCOUVER", "PARTIAL_PARIS"].includes(rawRule) ? rawRule : "LONDON";
    const rawRange = String(o.rangeOfInfluence || o.range_of_influence || "ALL").toUpperCase();
    const rangeOfInfluence = ["ALL", "ONE", "TWO"].includes(rawRange) ? rawRange : "ALL";
    return { freeMulligans, mulliganRule, rangeOfInfluence };
  }

  function renderOutOfRangeBadge(h, seat) {
    if (!seat || seat.in_range !== false) return null;
    return h("span", { class: "pill out-of-range-badge", "data-out-of-range": "true" }, "Out of range");
  }

  const LIFE_WARN_THRESHOLD = 10;
  const LIFE_CRITICAL_THRESHOLD = 5;

  function lifeTier(life) {
    if (typeof life !== "number" || !Number.isFinite(life)) return "normal";
    if (life <= LIFE_CRITICAL_THRESHOLD) return "critical";
    if (life <= LIFE_WARN_THRESHOLD) return "warn";
    return "normal";
  }

  function commanderDamageTooltip(chip) {
    if (!chip || typeof chip.total !== "number" || !Number.isFinite(chip.total)) {
      return "Commander damage unknown";
    }
    const remaining = Math.max(0, COMMANDER_DAMAGE_DENOMINATOR - chip.total);
    const name = typeof chip.fromName === "string" && chip.fromName ? chip.fromName : "Commander";
    return remaining === 0
      ? `${name}: ${chip.total}/${COMMANDER_DAMAGE_DENOMINATOR} (rule 903.10a threshold reached)`
      : `${name}: ${chip.total}/${COMMANDER_DAMAGE_DENOMINATOR} (${remaining} more to ${COMMANDER_DAMAGE_DENOMINATOR})`;
  }

  return { COMMANDER_DAMAGE_DENOMINATOR, PULSE_FROM, LIFE_WARN_THRESHOLD, LIFE_CRITICAL_THRESHOLD, TAX_CELL, castsText, shortName, damageChips, markRises, resetPulses, lifeDeltas, lifeTier, commanderDamageTooltip, matrix, buildPlate, buildStats, buildMatrixDialog, buildOpponentManaSummary, buildExposureRadar, renderOpponentManaBar, renderExposureRadar, normalizeTableOptions, renderOutOfRangeBadge };
})();
if (typeof globalThis !== "undefined") globalThis.StudioSeatPlate = StudioSeatPlate;
if (typeof module !== "undefined") module.exports = StudioSeatPlate;
