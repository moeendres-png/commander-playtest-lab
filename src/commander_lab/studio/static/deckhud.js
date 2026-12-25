/* Deck-Cockpit HUD, visual stack/curve view, drag-and-drop, and quick-add palette for BUILD. */
const StudioDeckHud = (() => {
  const deckhudGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
  const MIME = "text/x-studio-card";
  const PIP_KEYS = ["W", "U", "B", "R", "G", "C"];
  const PIP_LABELS = { W: (deckhudGerman ? "Weiß" : "White"), U: (deckhudGerman ? "Blau" : "Blue"), B: (deckhudGerman ? "Schwarz" : "Black"), R: (deckhudGerman ? "Rot" : "Red"), G: (deckhudGerman ? "Grün" : "Green"), C: (deckhudGerman ? "Farblos" : "Colorless") };

  let lastTotal = null;
  let didSetup = false;
  let draggingSource = "";
  let paletteEl = null;
  let paletteInput = null;
  let paletteList = null;
  let paletteMatches = [];
  let paletteIndex = 0;
  let paletteReturnFocus = null;
  let latestDeps = null;
  // Command mode (query starts with ">"): the Werkbank supplies the commands.
  let actionProvider = null;
  let paletteMode = "cards";

  function formatNum(value, decimals = 0) {
    if (typeof StudioUI !== "undefined" && typeof StudioUI.num === "function") {
      return StudioUI.num(value, decimals);
    }
    return String(value);
  }

  function kidsList(items) {
    return items.filter((item) => item !== null && item !== undefined && item !== false);
  }

  function parsePips(manaCost) {
    const counts = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };
    if (!manaCost) return counts;
    const matches = String(manaCost).match(/\{([^}]+)\}/g);
    if (!matches) return counts;
    for (const token of matches) {
      const inner = token.slice(1, -1).toUpperCase();
      const parts = inner.split("/");
      for (const part of parts) {
        if (part in counts) counts[part] += 1;
      }
    }
    return counts;
  }

  function knownManaValue(card) {
    const raw = card && card.mana_value;
    if (raw === null || raw === undefined || typeof raw === "boolean") {
      return null;
    }
    if (typeof raw === "string" && raw.trim() === "") {
      return null;
    }
    const mv = Number(raw);
    return Number.isFinite(mv) && mv >= 0 ? mv : null;
  }

  function summarize(cards, qtyOf) {
    const curve = [0, 0, 0, 0, 0, 0, 0, 0];
    const types = {};
    const pips = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };
    let total = 0;
    let lands = 0;
    let nonLands = 0;
    let mvSum = 0;
    let knownMvCards = 0;
    let unknownMv = 0;

    for (const card of cards || []) {
      if (!card) continue;
      const q = typeof qtyOf === "function" ? Number(qtyOf(card.card_id)) || 0 : 1;
      if (q <= 0) continue;
      total += q;
      const grp = card.group || "Other";
      types[grp] = (types[grp] || 0) + q;
      if (grp === "Land") {
        lands += q;
      } else {
        nonLands += q;
        const mv = knownManaValue(card);
        if (mv === null) {
          unknownMv += q;
        } else {
          knownMvCards += q;
          mvSum += mv * q;
          const bucket = Math.min(7, Math.floor(mv));
          curve[bucket] += q;
        }
      }
      const cardPips = parsePips(card.mana_cost);
      for (const k of PIP_KEYS) {
        pips[k] += cardPips[k] * q;
      }
    }

    return {
      total,
      lands,
      nonLands,
      curve,
      avgMv: knownMvCards > 0 ? mvSum / knownMvCards : null,
      unknownMv,
      types,
      pips,
    };
  }

  // Deck health strip (Bold-UX B1): a condensed re-presentation of figures the Numbers,
  // Build plan and Facts tabs already publish (it shows no castability probabilities). Pips,
  // sources, lands and the curve are a JS port of builder.deck_shape, mirrored by
  // test_studio_deck_health_b1.py; roles follow deck_roles and Game Changers deck_facts. All
  // are counted locally from the pool card fields, so the strip always describes the visible
  // list. No new figure is invented and no score is computed; what a source does not
  // publish stays "unknown" (a card without any role tag is unknown, never a count of 0).
  const HEALTH_ROLE_KEYS = ["ramp", "card_draw", "removal", "board_wipe"];
  const HEALTH_ROLE_LABELS = deckhudGerman
    ? { ramp: "Ramp", card_draw: "Karten ziehen", removal: "Entfernung", board_wipe: "Massenentfernung" }
    : { ramp: "Ramp", card_draw: "Card draw", removal: "Removal", board_wipe: "Board wipe" };
  const HEALTH_SOURCE_KEYS = ["W", "U", "B", "R", "G", "C"];

  function formatFlex(value) {
    if (typeof StudioUI !== "undefined" && typeof StudioUI.numFlex === "function") {
      return StudioUI.numFlex(value);
    }
    return formatNum(value, 1);
  }

  // identityLetters: the commander's colour identity (WUBRG); empty = no filter, as in
  // builder.shape. commanderCards count only toward the Game Changer line, whose published
  // count includes the commander (deck_facts: "Commander eingeschlossen").
  function healthSummary(cards, qtyOf, identityLetters, commanderCards) {
    const identity = new Set((identityLetters || []).filter((letter) => "WUBRG".includes(letter)));
    const pips = { W: 0, U: 0, B: 0, R: 0, G: 0 };
    const sources = { W: 0, U: 0, B: 0, R: 0, G: 0, C: 0 };
    const roles = {};
    const curve = [0, 0, 0, 0, 0, 0, 0, 0];
    let total = 0;
    let lands = 0;
    let nonLands = 0;
    let mvSum = 0;
    let knownMvCards = 0;
    let unknownMv = 0;
    let rolesTagged = 0;
    let gcCount = 0;
    let gcUnknown = 0;
    let gcOf = 0;
    // The payload carries the flag as the card data publishes it: true/1 count,
    // null (or a missing field) is unknown, false/0 is a published "no" — the
    // deck_facts semantics (``in (1, True)`` counts, ``is None`` is unknown).
    const countGameChanger = (card, q) => {
      gcOf += q;
      if (card.game_changer === true || card.game_changer === 1) gcCount += q;
      else if (card.game_changer === null || card.game_changer === undefined) gcUnknown += q;
    };
    for (const card of cards || []) {
      if (!card) continue;
      const q = typeof qtyOf === "function" ? Number(qtyOf(card.card_id)) || 0 : 1;
      if (q <= 0) continue;
      total += q;
      countGameChanger(card, q);
      const produced = String(card.produced_mana || "");
      for (const letter of produced) {
        if (!(letter in sources)) continue;
        if (!identity.size || identity.has(letter) || letter === "C") sources[letter] += q;
      }
      if (Array.isArray(card.roles) && card.roles.length) rolesTagged += q;
      for (const role of card.roles || []) {
        roles[role] = (roles[role] || 0) + q;
      }
      if ((card.group || "Other") === "Land") {
        lands += q;
        continue;
      }
      nonLands += q;
      const mv = knownManaValue(card);
      if (mv === null) {
        unknownMv += q;
      } else {
        knownMvCards += q;
        mvSum += mv * q;
        curve[Math.min(7, Math.floor(mv))] += q;
      }
      const front = String(card.mana_cost || "").split(" // ")[0];
      const symbols = front.match(/\{([^}]+)\}/g) || [];
      for (const token of symbols) {
        const parts = token.slice(1, -1).toUpperCase().split("/");
        for (const letter of ["W", "U", "B", "R", "G"]) {
          if (parts.includes(letter)) pips[letter] += q;
        }
      }
    }
    for (const card of commanderCards || []) {
      if (card) countGameChanger(card, 1);
    }
    return {
      total,
      lands,
      nonLands,
      curve,
      avgMv: knownMvCards > 0 ? mvSum / knownMvCards : null,
      unknownMv,
      pips,
      sources,
      roles,
      rolesTagged,
      gameChangers: { count: gcCount, unknown: gcUnknown, of: gcOf },
    };
  }

  function healthSpan(value) {
    if (!value || typeof value !== "object") return null;
    const median = Number(value.median);
    const p25 = Number(value.p25);
    const p75 = Number(value.p75);
    if (![median, p25, p75].every(Number.isFinite)) return null;
    return { median, p25, p75 };
  }

  // The comparison bands the Build plan and the Numbers tab publish: the cohort row of
  // state.shapes for the active cohort (median and middle half p25-p75 per figure).
  function healthBands(state) {
    if (!state || !Array.isArray(state.shapes)) return null;
    const row = state.shapes.find((item) => item && item.cohort === state.cohort);
    if (!row) return null;
    const roles = {};
    for (const key of HEALTH_ROLE_KEYS) roles[key] = healthSpan(row.roles ? row.roles[key] : null);
    return {
      cohort: row.cohort,
      decks: typeof row.decks === "number" ? row.decks : null,
      decksCounted: typeof row.decks_counted === "number" ? row.decks_counted : null,
      lands: healthSpan(row.lands),
      roles,
    };
  }

  // Bar geometry for the focus roles: the fill is the deck count, the band zone is the
  // cohort middle half. All four rows share one scale (the largest count or band edge in
  // the strip) so the eye compares positions across roles, not a verdict.
  function healthRoleRows(summary, bands) {
    const rows = HEALTH_ROLE_KEYS.map((role) => ({
      role,
      label: HEALTH_ROLE_LABELS[role],
      count: (summary && summary.roles && summary.roles[role]) || 0,
      span: bands ? bands.roles[role] : null,
    }));
    const max = Math.max(1, ...rows.map((row) => Math.max(row.count, row.span ? row.span.p75 : 0)));
    const pct = (value) => Math.max(0, Math.min(100, Math.round((100 * value) / max)));
    for (const row of rows) {
      row.fillPct = pct(row.count);
      row.bandLeftPct = row.span ? pct(row.span.p25) : null;
      row.bandWidthPct = row.span ? Math.max(0, pct(row.span.p75) - pct(row.span.p25)) : null;
    }
    return rows;
  }

  // The combo short form of the Facts tab, from the combo state the save round-trip
  // already published; without a stored list the count is unknown, never 0.
  function healthComboFacts(state) {
    const combos = state ? state.combos : null;
    if (!combos || !combos.listed) return null;
    return {
      listed: combos.listed,
      complete: Array.isArray(combos.complete) ? combos.complete.length : 0,
      oneMissing: Array.isArray(combos.one_missing) ? combos.one_missing.length : 0,
    };
  }

  // The Details toggle is remembered per browser; storage that is missing or blocked just
  // leaves the strip collapsed.
  const HEALTH_OPEN_KEY = "studio.builder.health-open";
  function readHealthOpen() {
    try {
      return typeof localStorage !== "undefined" && localStorage.getItem(HEALTH_OPEN_KEY) === "1";
    } catch (error) {
      return false;
    }
  }
  function writeHealthOpen(open) {
    try {
      if (typeof localStorage !== "undefined") localStorage.setItem(HEALTH_OPEN_KEY, open ? "1" : "0");
    } catch (error) {
      // storage blocked: the toggle still works for this render
    }
  }

  function renderHealth(deps) {
    const { h, state } = deps;
    const cards = deps.deckCards();
    const commanderCards = ((state && state.commanderIds) || [])
      .map((id) => state.byId.get(id))
      .filter(Boolean);
    const identity = [];
    for (const card of commanderCards) {
      for (const letter of String(card.colors || "")) {
        if ("WUBRG".includes(letter) && !identity.includes(letter)) identity.push(letter);
      }
    }
    const hs = healthSummary(cards, deps.qty, identity, commanderCards);
    const bands = healthBands(state);
    const combos = healthComboFacts(state);

    const maxCurve = Math.max(1, ...hs.curve);
    const spark = h(
      "div",
      { class: "hud-health-spark", "aria-hidden": "true" },
      hs.curve.map((val) => {
        const col = h("div", {});
        col.style.setProperty("--h", `${Math.max(0, Math.min(100, Math.round((100 * val) / maxCurve)))}%`);
        return col;
      })
    );
    const curveCell = h(
      "div",
      { class: "hud-health-cell" },
      h("span", { class: "hud-health-label" }, "Mana curve"),
      spark,
      h(
        "span",
        {},
        `Avg. MV ${hs.avgMv === null ? "–" : formatNum(hs.avgMv, 2)} · ${formatNum(hs.nonLands, 0)} non-lands${hs.unknownMv > 0 ? ` (${formatNum(hs.unknownMv, 0)} unknown MV)` : ""}`
      )
    );

    const pipRows = HEALTH_SOURCE_KEYS.filter((key) => hs.pips[key] || hs.sources[key]).map((key) =>
      h(
        "div",
        { class: "hud-health-piprow" },
        h("span", { class: `ms ms-${key}` }, key),
        h(
          "span",
          {},
          key in hs.pips
            ? `${formatNum(hs.pips[key], 0)} pips · ${formatNum(hs.sources[key], 0)} sources`
            : `${formatNum(hs.sources[key], 0)} sources`
        )
      )
    );
    const pipsCell = h(
      "div",
      {
        class: "hud-health-cell",
        title: "Coloured symbols in non-land costs vs cards that can produce the colour — the pairing of the Numbers tab; sources include lands and other producers, filtered to the commander's colour identity",
      },
      h("span", { class: "hud-health-label" }, "Pips vs sources"),
      pipRows.length ? pipRows : h("span", { class: "muted" }, "–")
    );

    const landBandText =
      bands && bands.lands
        ? `cohort median ${formatFlex(bands.lands.median)} (middle half ${formatFlex(bands.lands.p25)}–${formatFlex(bands.lands.p75)})`
        : "comparison unknown";
    const landCountText =
      bands && bands.decksCounted !== null ? ` · n = ${formatNum(bands.decksCounted, 0)} decks counted` : "";
    const landsTitle = !bands
      ? "No comparison data for the active cohort"
      : bands.decksCounted === null
        ? `Comparison group: ${bands.cohort} (decks counted unknown)`
        : `Comparison group: ${bands.cohort} (${formatNum(bands.decksCounted, 0)} of ${bands.decks === null ? "unknown" : formatNum(bands.decks, 0)} decks counted)`;
    const landsCell = h(
      "div",
      {
        class: "hud-health-cell",
        title: landsTitle,
      },
      h("span", { class: "hud-health-label" }, "Lands"),
      h("span", {}, `${formatNum(hs.lands, 0)} lands · ${landBandText}${landCountText}`)
    );

    // A deck whose cards carry no role tag at all has unknown roles, not zero of each.
    const rolesKnown = hs.rolesTagged > 0;
    const roleRows = healthRoleRows(hs, bands).map((row) => {
      const bar = h("div", { class: "hud-health-bar" });
      if (row.span) {
        const band = h("div", { class: "hud-health-band" });
        band.style.setProperty("--l", `${row.bandLeftPct}%`);
        band.style.setProperty("--w", `${row.bandWidthPct}%`);
        bar.append(band);
      }
      const fill = h("div", { class: "hud-health-fill" });
      fill.style.setProperty("--w", `${row.fillPct}%`);
      bar.append(fill);
      return h(
        "div",
        { class: "hud-health-role" },
        h("span", { class: "hud-health-role-name" }, row.label),
        bar,
        h(
          "span",
          { class: "hud-health-role-num" },
          row.span
            ? `${formatNum(row.count, 0)} · band ${formatFlex(row.span.p25)}–${formatFlex(row.span.p75)}`
            : `${formatNum(row.count, 0)} · band unknown`
        )
      );
    });
    // The bands name their comparison group and its counted decks in the visible
    // text, as the Numbers tab does — not in a tooltip only.
    const rolesCaption = !bands
      ? null
      : bands.decksCounted === null
        ? `Bands: cohort ${bands.cohort} · decks counted unknown`
        : `Bands: cohort ${bands.cohort} · n = ${formatNum(bands.decksCounted, 0)} decks counted`;
    const rolesCell = h(
      "div",
      {
        class: "hud-health-cell",
        title: "Cards carrying the public role tag (a card can carry several); the band is the comparison group's middle half (p25–p75) as published by the Build plan",
      },
      h("span", { class: "hud-health-label" }, "Roles"),
      rolesKnown ? roleRows : h("span", {}, "Roles unknown — no card in the list carries a public role tag"),
      rolesKnown && rolesCaption ? h("span", { class: "muted" }, rolesCaption) : null
    );

    const gc = hs.gameChangers;
    const factsCell = h(
      "div",
      { class: "hud-health-cell", title: "Short form of the Facts tab; limits and card names stay there" },
      h("span", { class: "hud-health-label" }, "Bracket facts"),
      h(
        "span",
        {},
        `Game Changers: ${formatNum(gc.count, 0)} of ${formatNum(gc.of, 0)}${gc.unknown ? ` (+${formatNum(gc.unknown, 0)} unknown)` : ""}`
      ),
      h(
        "span",
        {},
        combos
          ? `Combos: ${formatNum(combos.complete, 0)} of ${formatNum(combos.listed, 0)} listed complete · ${formatNum(combos.oneMissing, 0)} missing one card`
          : "Combos: unknown (no combo list stored)"
      )
    );

    // The one-row summary: the same five facts as short pills, each with its denominator and
    // its "unknown" wording. The full cells above stay behind the Details toggle.
    const pipText = HEALTH_SOURCE_KEYS.filter((key) => hs.pips[key] || hs.sources[key])
      .map((key) => (key in hs.pips ? `${key}${formatNum(hs.pips[key], 0)}/${formatNum(hs.sources[key], 0)}` : `${key}${formatNum(hs.sources[key], 0)}`))
      .join(" ");
    const roleRowsAll = healthRoleRows(hs, bands);
    const roleText = rolesKnown
      ? `${roleRowsAll.map((row) => `${row.label} ${formatNum(row.count, 0)}`).join(" · ")}${
          roleRowsAll.some((row) => !row.span) ? (deckhudGerman ? " · Vergleichsbereiche unbekannt" : " · bands unknown") : ""
        }`
      : (deckhudGerman ? "Rollen unbekannt (keine Rollenmarken im Deck)" : "Roles unknown (no role tags on the deck's cards)");
    // Curve and lands repeat the cockpit just above; their full cells stay in the Details.
    const pills = [
      [`${deckhudGerman ? "Symbole/Quellen" : "Pips/src"} ${pipText || "–"}`, deckhudGerman ? "Farbsymbole in Nichtland-Kosten / Karten, die diese Farbe erzeugen können, je Farbe" : "Coloured symbols in non-land costs / cards that can produce the colour, per colour"],
      [roleText, deckhudGerman ? "Karten mit öffentlicher Rollenmarke; Vergleichsbereiche stehen in den Details" : "Cards carrying each public role tag; the cohort bands are in the details"],
      [`Game Changers ${formatNum(gc.count, 0)}${deckhudGerman ? " von " : " of "}${formatNum(gc.of, 0)}${gc.unknown ? ` (+${formatNum(gc.unknown, 0)} ${deckhudGerman ? "unbekannt" : "unknown"})` : ""}`, deckhudGerman ? "Kurzfassung der Deckfakten" : "Short form of the Facts tab"],
    ].map(([text, title]) => h("span", { class: "hud-health-pill", title }, text));

    return h(
      "details",
      {
        class: "hud-health",
        "aria-label": deckhudGerman ? "Deckzustand, Kurzfassung" : "Deck health, condensed",
        open: readHealthOpen(),
        ontoggle: (event) => writeHealthOpen(Boolean(event && event.target && event.target.open)),
        onkeydown: (event) => {
          // Escape closes the open drawer and hands focus back to the summary.
          if (!event || event.key !== "Escape") return;
          const el = event.currentTarget;
          if (!el || !el.open) return;
          el.open = false;
          const summary = el.querySelector("summary");
          if (summary && typeof summary.focus === "function") summary.focus();
          if (typeof event.stopPropagation === "function") event.stopPropagation();
        },
      },
      h("summary", { class: "hud-health-summary" }, ...pills, h("span", { class: "hud-health-toggle" }, "Details")),
      h(
        "div",
        { class: "hud-health-body" },
        h(
          "div",
          { class: "hud-health-head" },
          h("strong", {}, "Deck health"),
          h("span", { class: "muted" }, "condensed from the Numbers, Build plan and Facts tabs — counts only, no score")
        ),
        h("div", { class: "hud-health-grid" }, curveCell, pipsCell, landsCell, rolesCell, factsCell),
        h(
          "div",
          { class: "hud-health-note muted" },
          "Counted from the deck list; bands are the comparison group's middle half (p25–p75)."
        )
      )
    );
  }

  function rankMatches(pool, query, limit = 12, excludeIds = []) {
    const excluded = excludeIds instanceof Set ? excludeIds : new Set(excludeIds || []);
    const q = String(query || "").trim().toLowerCase();
    const candidates = (pool || []).filter((card) => card && !excluded.has(card.card_id));
    if (!q) {
      return candidates
        .slice()
        .sort((a, b) => a.name.localeCompare(b.name))
        .slice(0, limit);
    }
    const scored = [];
    for (const card of candidates) {
      const name = String(card.name || "");
      const lower = name.toLowerCase();
      const idx = lower.indexOf(q);
      if (idx === -1) continue;
      let tier = 2;
      if (idx === 0) {
        tier = 0;
      } else {
        const prev = lower[idx - 1];
        if (prev === " " || prev === "-" || prev === "'" || prev === ",") {
          tier = 1;
        }
      }
      scored.push([tier, name, card]);
    }
    scored.sort((a, b) => a[0] - b[0] || a[1].localeCompare(b[1]));
    return scored.slice(0, limit).map((item) => item[2]);
  }

  function render(deps) {
    latestDeps = deps;
    const host = document.getElementById("deck-hud");
    if (!host) return;
    const { h, state, deckCards, deckTotal, cardImageUrl, GROUPS, GROUP_NAMES } = deps;
    const cards = deckCards();
    const summary = summarize(cards, deps.qty);
    const total = deckTotal();
    const fillPct = Math.min(100, Math.max(0, total));
    const ringClass = total === 100 ? "good" : total > 100 ? "bad" : "warn";

    const cmdId = state.commanderIds && state.commanderIds[0];
    const cmdCard = cmdId ? state.byId.get(cmdId) : null;
    const bannerChildren = [];
    if (cmdCard && cmdCard.has_image) {
      const img = h("img", {
        class: "hud-banner-img",
        alt: cmdCard.name,
        loading: "lazy",
        referrerpolicy: "no-referrer",
        src: cardImageUrl(cmdCard, "front"),
      });
      img.addEventListener("error", () => img.remove(), { once: true });
      bannerChildren.push(img);
    }
    bannerChildren.push(
      h("div", { class: "hud-banner-scrim" }),
      h(
        "div",
        { class: "hud-banner-meta" },
        h("span", { class: "hud-banner-role" }, "Commander"),
        h("strong", { class: "hud-banner-name" }, cmdCard ? cmdCard.name : (deckhudGerman ? "Kein Commander" : "No commander"))
      )
    );
    const banner = h("div", { class: "hud-banner" }, ...bannerChildren);

    const ring = h(
      "div",
      {
        class: `hud-ring ${ringClass}`,
        role: "status",
        title: (deckhudGerman ? `Deckgröße: ${formatNum(total, 0)} von 100 Karten` : `Deck size: ${formatNum(total, 0)} of 100 cards`),
      },
      h(
        "div",
        { class: "hud-ring-inner" },
        h("strong", { class: "hud-ring-num" }, formatNum(total, 0)),
        h("span", { class: "hud-ring-den" }, "/ 100")
      )
    );
    ring.style.setProperty("--fill", `${fillPct}%`);
    if (lastTotal !== null && lastTotal !== total) {
      ring.classList.add("bump");
      ring.addEventListener("animationend", () => ring.classList.remove("bump"), { once: true });
    }
    lastTotal = total;

    const maxCurve = Math.max(1, ...summary.curve);
    const curveLabels = ["0", "1", "2", "3", "4", "5", "6", "7+"];
    const curveBars = h(
      "div",
      { class: "hud-curve" },
      h(
        "div",
        { class: "hud-curve-head" },
        h(
          "span",
          {},
          (deckhudGerman
            ? `Manakurve · ${formatNum(summary.nonLands, 0)} Nicht-Länder${summary.unknownMv > 0 ? ` (${formatNum(summary.unknownMv, 0)} unbekannter Manawert)` : ""}`
            : `Mana curve · ${formatNum(summary.nonLands, 0)} nonland cards${summary.unknownMv > 0 ? ` (${formatNum(summary.unknownMv, 0)} unknown MV)` : ""}`)
        )
      ),
      h(
        "div",
        { class: "bars hud-bars" },
        summary.curve.map((val, idx) => {
          const pct = Math.max(0, Math.min(100, Math.round((100 * val) / maxCurve)));
          return h(
            "div",
            {
              class: `bh-${pct}`,
              title: (deckhudGerman ? `Manawert ${curveLabels[idx]}: ${formatNum(val, 0)} von ${formatNum(summary.nonLands, 0)} Nicht-Ländern` : `Mana value ${curveLabels[idx]}: ${formatNum(val, 0)} of ${formatNum(summary.nonLands, 0)} nonland cards`),
            },
            h("span", {}, val ? formatNum(val, 0) : "")
          );
        })
      ),
      h("div", { class: "axis hud-axis" }, curveLabels.map((lbl) => h("span", {}, lbl)))
    );

    const typeDenom = Math.max(1, summary.total || 99);
    const typeSegments = GROUPS.filter((g) => summary.types[g] > 0).map((g) => {
      const c = summary.types[g];
      const pct = Math.max(2, Math.round((1000 * c) / typeDenom) / 10);
      const seg = h("span", {
        class: `hud-type-seg grp-${g}`,
        title: (deckhudGerman ? `${GROUP_NAMES[g] || g}: ${formatNum(c, 0)} von ${formatNum(summary.total, 0)}` : `${GROUP_NAMES[g] || g}: ${formatNum(c, 0)} of ${formatNum(summary.total, 0)}`),
      });
      seg.style.setProperty("--w", `${pct}%`);
      return seg;
    });
    const typeStrip = h(
      "div",
      { class: "hud-types", title: (deckhudGerman ? "Typ-Verteilung (gezählt aus der Deckliste)" : "Type distribution (counted from the deck list)") },
      typeSegments.length ? typeSegments : h("span", { class: "hud-type-empty" })
    );

    const pipChips = PIP_KEYS.map((k) =>
      h(
        "span",
        {
          class: `hud-pip${summary.pips[k] ? "" : " dim"}`,
          title: (deckhudGerman ? `${PIP_LABELS[k]}-Manasymbole in Nicht-Land-Kosten: ${formatNum(summary.pips[k], 0)}` : `${PIP_LABELS[k]} mana symbols in nonland costs: ${formatNum(summary.pips[k], 0)}`),
        },
        h("span", { class: `ms ms-${k}` }, k),
        h("span", { class: "num" }, formatNum(summary.pips[k], 0))
      )
    );

    const chips = h(
      "div",
      { class: "hud-chips" },
      h(
        "span",
        { class: "pill", title: (deckhudGerman ? "Gezählte Länder in der 99-Karten-Liste" : "Lands counted in the 99-card main deck") },
        (deckhudGerman ? `Länder ${formatNum(summary.lands, 0)} von 99` : `Lands ${formatNum(summary.lands, 0)} of 99`)
      ),
      h(
        "span",
        { class: "pill", title: (deckhudGerman ? "Durchschnittlicher Manawert der Nicht-Länder" : "Average mana value of nonland cards") },
        (deckhudGerman
          ? `Ø Manawert ${summary.avgMv === null ? "–" : formatNum(summary.avgMv, 1)}${summary.unknownMv > 0 ? ` (${formatNum(summary.unknownMv, 0)} unbek.)` : ""}`
          : `Avg. mana value ${summary.avgMv === null ? "–" : formatNum(summary.avgMv, 1)}${summary.unknownMv > 0 ? ` (${formatNum(summary.unknownMv, 0)} unknown)` : ""}`)
      )
    );

    const topRow = h("div", { class: "hud-top" }, ring, curveBars);
    const metaRow = h(
      "div",
      { class: "hud-meta" },
      typeStrip,
      h("div", { class: "hud-pips" }, ...pipChips),
      chips,
      h("div", { class: "hud-footnote muted" }, (deckhudGerman ? "gezählt aus der Deckliste" : "counted from the deck list"))
    );

    host.replaceChildren(...kidsList([banner, topRow, metaRow, renderHealth(deps)]));
  }

  function cancelRepeatedEnter(event) {
    if (event.key !== "Enter" || !event.repeat) return false;
    event.preventDefault();
    return true;
  }

  function makeStackCard(card, deps) {
    const { h, qty, maxCopies, add, remove, openCard, cardImageUrl, mana, hoverPreview } = deps;
    const count = qty(card.card_id);
    const faceChildren = [];
    if (card.has_image) {
      const img = h("img", {
        loading: "lazy",
        referrerpolicy: "no-referrer",
        alt: card.name,
        src: cardImageUrl(card, "front"),
      });
      img.addEventListener("error", () => {
        img.replaceWith(
          h("div", { class: "stack-fallback" }, h("b", {}, card.name), mana(card.mana_cost), h("span", { class: "muted" }, card.type_line))
        );
      }, { once: true });
      faceChildren.push(img);
    } else {
      faceChildren.push(
        h("div", { class: "stack-fallback" }, h("b", {}, card.name), mana(card.mana_cost), h("span", { class: "muted" }, card.type_line))
      );
    }

    const actions = h(
      "div",
      { class: "stack-actions" },
      h("button", {
        type: "button",
        class: "small",
        dataset: { copyAction: "add" },
        title: (deckhudGerman ? "Kopie hinzufügen" : "Add copy"),
        "aria-label": (deckhudGerman ? `${card.name} hinzufügen` : `Add ${card.name}`),
        disabled: count >= maxCopies(card),
        onclick: (e) => {
          e.stopPropagation();
          add(card);
        },
      }, "+"),
      h("button", {
        type: "button",
        class: "small",
        dataset: { copyAction: "remove" },
        title: (deckhudGerman ? "Kopie entfernen" : "Remove copy"),
        "aria-label": (deckhudGerman ? `${card.name} entfernen` : `Remove ${card.name}`),
        disabled: count <= 0,
        onclick: (e) => {
          e.stopPropagation();
          remove(card);
        },
      }, "−")
    );

    const el = h(
      "div",
      {
        class: "stack-card",
        tabindex: "0",
        draggable: "true",
        dataset: { cardId: card.card_id },
        "aria-label": `${card.name} (${formatNum(count, 0)}×)`,
        onclick: () => openCard(card),
        onkeydown: (e) => {
          // A held Enter must not activate a different target after the redraw.
          if (cancelRepeatedEnter(e)) return;
          // Keep the native Enter / Space click on the nested copy buttons.
          if (e.target !== e.currentTarget) return;
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openCard(card);
          }
        },
        ondragstart: (e) => {
          draggingSource = "deck";
          if (e.dataTransfer) {
            e.dataTransfer.setData(MIME, card.card_id);
            e.dataTransfer.effectAllowed = "move";
          }
        },
        ondragend: () => {
          draggingSource = "";
        },
      },
      ...faceChildren,
      count > 1 ? h("span", { class: "stack-qty" }, `${formatNum(count, 0)}×`) : null,
      actions
    );
    hoverPreview(el, card);
    return el;
  }

  function stackScope(state) {
    return JSON.stringify([state?.deckId, state?.branch, state?.baseRevision]);
  }

  // Local edits and the later check response both replace the stack DOM.
  // Restore keyboard focus synchronously, never after the user has moved on.
  function captureStackFocus(body, state) {
    const active = body.querySelector(".stack-card:focus-visible, .stack-actions button:focus-visible");
    const row = active?.closest(".stack-card");
    const board = row?.closest(".stack-board");
    if (!board || board.dataset.scope !== stackScope(state)) return null;
    const id = row.dataset.cardId;
    const action = active.dataset.copyAction;
    const index = Array.from(board.querySelectorAll(".stack-card")).indexOf(row);
    return () => {
      if (document.activeElement !== document.body || board.dataset.scope !== stackScope(state)) return;
      const next = body.querySelector(".stack-board");
      if (!next) {
        const toggle = body.querySelector('#list-view-toggle button[aria-pressed="true"]');
        if (toggle) {
          toggle.addEventListener("keydown", cancelRepeatedEnter);
          toggle.focus();
        }
        return;
      }
      if (board.dataset.mode !== next.dataset.mode || board.dataset.scope !== next.dataset.scope) return;
      const rows = Array.from(next.querySelectorAll(".stack-card"));
      const same = rows.find(item => item.dataset.cardId === id);
      // A disappearing row must not arm a destructive action on another card.
      const target = same || rows[Math.min(index, rows.length - 1)];
      if (!target) return;
      const enabled = same && action ? Array.from(same.querySelectorAll(".stack-actions button:enabled")) : [];
      (enabled.find(button => button.dataset.copyAction === action) || enabled[0] || target).focus();
    };
  }

  function renderStacks(body, deps, mode) {
    latestDeps = deps;
    const { h, deckCards, qty, GROUPS, GROUP_NAMES } = deps;
    const cards = deckCards();
    if (!cards.length) {
      body.append(h("p", { class: "muted" }, (deckhudGerman ? "Noch keine Karten. Wähle links Karten aus deiner Sammlung aus oder drücke Strg+K." : "No cards yet. Choose cards from your collection on the left or press Ctrl+K.")));
      return;
    }

    const columns = [];
    if (mode === "curve") {
      const buckets = [
        ["0", "MV 0", []],
        ["1", "MV 1", []],
        ["2", "MV 2", []],
        ["3", "MV 3", []],
        ["4", "MV 4", []],
        ["5", "MV 5", []],
        ["6", "MV 6", []],
        ["7+", "MV 7+", []],
        ["unknown", (deckhudGerman ? "Unbekannt" : "Unknown"), []],
        ["land", (deckhudGerman ? "Länder" : "Lands"), []],
      ];
      for (const card of cards) {
        if (card.group === "Land") {
          buckets[9][2].push(card);
        } else {
          const mv = knownManaValue(card);
          if (mv === null) {
            buckets[8][2].push(card);
          } else {
            const idx = Math.min(7, Math.floor(mv));
            buckets[idx][2].push(card);
          }
        }
      }
      for (const [key, label, items] of buckets) {
        if (!items.length) continue;
        items.sort((a, b) => a.name.localeCompare(b.name));
        columns.push({ key, label, items });
      }
    } else {
      for (const group of GROUPS) {
        const items = cards
          .filter((card) => card.group === group)
          .sort((a, b) => (knownManaValue(a) ?? Infinity) - (knownManaValue(b) ?? Infinity) || a.name.localeCompare(b.name));
        if (!items.length) continue;
        columns.push({ key: group, label: GROUP_NAMES[group] || group, items });
      }
    }

    const board = h(
      "div",
      { class: "stack-board", dataset: { mode, scope: stackScope(deps.state) } },
      columns.map((col) => {
        const colCount = col.items.reduce((sum, c) => sum + qty(c.card_id), 0);
        return h(
          "div",
          { class: "stack-col" },
          h(
            "div",
            { class: "stack-col-head" },
            h("span", { class: "stack-col-title" }, col.label),
            h("span", { class: "pill" }, formatNum(colCount, 0))
          ),
          h(
            "div",
            { class: "stack-col-cards" },
            col.items.map((card) => makeStackCard(card, deps))
          )
        );
      })
    );
    body.append(board);
  }

  function flashPoolTile(cardId) {
    const poolBody = document.getElementById("pool-body");
    if (!poolBody || !cardId) return;
    for (const node of poolBody.querySelectorAll(".tile")) {
      if (node.dataset && node.dataset.cardId === cardId) {
        node.classList.remove("added");
        void node.offsetWidth;
        node.classList.add("added");
        const clear = () => node.classList.remove("added");
        node.addEventListener("animationend", clear, { once: true });
        setTimeout(clear, 750);
      }
    }
  }

  function ensurePalette(deps) {
    if (paletteEl) return paletteEl;
    const { h } = deps;
    paletteInput = h("input", {
      type: "search",
      id: "quick-add-input",
      "aria-label": (deckhudGerman ? "Karte schnell suchen" : "Quick card search"),
      placeholder: (deckhudGerman ? "Kartenname suchen… (↑↓ wählen, Enter hinzufügen, Umschalt+Enter entfernen, Esc schließen)" : "Search for a card… (↑↓ select, Enter add, Shift+Enter remove, Esc close)"),
      autocomplete: "off",
      oninput: () => {
        paletteIndex = 0;
        renderPaletteList();
      },
      onkeydown: (e) => {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          if (paletteMatches.length) {
            paletteIndex = (paletteIndex + 1) % paletteMatches.length;
            renderPaletteList();
          }
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (paletteMatches.length) {
            paletteIndex = (paletteIndex - 1 + paletteMatches.length) % paletteMatches.length;
            renderPaletteList();
          }
        } else if (e.key === "Enter" && paletteMode === "actions") {
          e.preventDefault();
          runAction(paletteMatches[paletteIndex]);
        } else if (e.key === "Enter") {
          e.preventDefault();
          const card = paletteMatches[paletteIndex];
          if (!card || !latestDeps) return;
          const d = latestDeps;
          const cur = d.qty(card.card_id);
          if (e.shiftKey) {
            if (cur > 0) {
              d.remove(card);
              d.toast((deckhudGerman ? `${card.name} entfernt (${formatNum(d.deckTotal(), 0)} / 100)` : `Removed ${card.name} (${formatNum(d.deckTotal(), 0)} / 100)`));
              renderPaletteList();
            }
          } else if (cur < d.maxCopies(card)) {
            d.add(card);
            d.toast((deckhudGerman ? `${card.name} hinzugefügt (${formatNum(d.deckTotal(), 0)} / 100)` : `Added ${card.name} (${formatNum(d.deckTotal(), 0)} / 100)`));
            flashPoolTile(card.card_id);
            renderPaletteList();
          } else {
            d.toast((deckhudGerman ? "Maximale Kopienzahl erreicht" : "Maximum copies reached"));
          }
        } else if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          closePalette();
        }
      },
    });
    paletteList = h("div", {
      id: "quick-add-list",
      role: "listbox",
      "aria-label": (deckhudGerman ? "Suchergebnisse" : "Search results"),
    });
    const panel = h(
      "div",
      {
        class: "quick-add-panel",
        role: "dialog",
        "aria-modal": "true",
        "aria-label": (deckhudGerman ? "Karte schnell hinzufügen" : "Quick add card"),
        onclick: (e) => e.stopPropagation(),
      },
      h(
        "div",
        { class: "quick-add-head" },
        paletteInput,
        h("button", { type: "button", class: "ghost", onclick: closePalette }, "Esc")
      ),
      paletteList,
      h(
        "div",
        { class: "quick-add-foot muted" },
        (deckhudGerman ? "Enter: hinzufügen · Umschalt+Enter: entfernen · ↑↓: wählen · Esc: schließen · > am Anfang: Befehle" : "Enter: add · Shift+Enter: remove · ↑↓: select · Esc: close · Begin with > for commands")
      )
    );
    paletteEl = h("div", {
      id: "quick-add",
      hidden: true,
      onclick: closePalette,
    }, panel);
    document.body.append(paletteEl);
    return paletteEl;
  }

  function runAction(action) {
    if (!action || typeof action.run !== "function") return;
    closePalette();
    action.run();
  }

  function renderActionList() {
    const { h } = latestDeps;
    const q = paletteInput ? paletteInput.value : "";
    const all = actionProvider ? actionProvider() : [];
    const ranked = typeof StudioWorkbench !== "undefined" ? StudioWorkbench.rankActions(all, q) : all;
    paletteMatches = ranked.slice(0, 40);
    if (paletteIndex >= paletteMatches.length) paletteIndex = Math.max(0, paletteMatches.length - 1);
    if (!paletteMatches.length) {
      paletteList.replaceChildren(h("div", { class: "quick-add-empty muted" }, (deckhudGerman ? "Kein passender Befehl." : "No matching commands.")));
      return;
    }
    const rows = paletteMatches.map((action, idx) => {
      const selected = idx === paletteIndex;
      return h(
        "div",
        {
          class: `quick-add-row is-action${selected ? " is-selected" : ""}`,
          role: "option",
          "aria-selected": selected ? "true" : "false",
          onclick: () => runAction(action),
        },
        h("span", { class: "quick-add-thumb action-icon", "aria-hidden": "true" }, action.icon || "›"),
        h(
          "div",
          { class: "quick-add-main" },
          h("div", { class: "quick-add-name" }, action.label),
          h("div", { class: "quick-add-sub muted" }, [action.group, action.hint].filter(Boolean).join(" · "))
        ),
        action.keys ? h("kbd", { class: "action-keys" }, action.keys) : null
      );
    });
    paletteList.replaceChildren(...kidsList(rows));
    const sel = paletteList.children[paletteIndex];
    if (sel && typeof sel.scrollIntoView === "function") {
      sel.scrollIntoView({ block: "nearest" });
    }
  }

  function renderPaletteList() {
    if (!paletteList || !latestDeps) return;
    const q = paletteInput ? paletteInput.value : "";
    paletteMode = actionProvider && q.trimStart().startsWith(">") ? "actions" : "cards";
    if (paletteEl) paletteEl.classList.toggle("is-commands", paletteMode === "actions");
    const foot = paletteEl ? paletteEl.querySelector(".quick-add-foot") : null;
    if (foot) {
      foot.textContent = paletteMode === "actions"
        ? (deckhudGerman ? "Enter: Befehl ausführen · ↑↓: wählen · Esc: schließen · ohne > am Anfang: Karten suchen" : "Enter: run command · ↑↓: select · Esc: close · Remove > to search for cards")
        : (deckhudGerman ? "Enter: hinzufügen · Umschalt+Enter: entfernen · ↑↓: wählen · Esc: schließen · > am Anfang: Befehle" : "Enter: add · Shift+Enter: remove · ↑↓: select · Esc: close · Begin with > for commands");
    }
    if (paletteMode === "actions") {
      renderActionList();
      return;
    }
    const { h, state, qty, maxCopies, add, cardImageUrl, mana, toast, deckTotal } = latestDeps;
    paletteMatches = rankMatches(state.pool, q, 12, state.commanderIds);
    if (paletteIndex >= paletteMatches.length) paletteIndex = Math.max(0, paletteMatches.length - 1);

    if (!paletteMatches.length) {
      paletteList.replaceChildren(h("div", { class: "quick-add-empty muted" }, (deckhudGerman ? "Keine passende Karte im Pool." : "No matching cards in the pool.")));
      return;
    }

    const rows = paletteMatches.map((card, idx) => {
      const cur = qty(card.card_id);
      const atMax = cur >= maxCopies(card);
      const selected = idx === paletteIndex;
      const thumb = card.has_image
        ? h("img", { class: "quick-add-thumb", alt: "", loading: "lazy", referrerpolicy: "no-referrer", src: cardImageUrl(card, "front") })
        : h("span", { class: "quick-add-thumb placeholder" }, "?");
      const row = h(
        "div",
        {
          class: `quick-add-row${selected ? " is-selected" : ""}${atMax ? " at-max" : ""}`,
          role: "option",
          "aria-selected": selected ? "true" : "false",
          onmouseenter: () => {
            if (paletteIndex !== idx) {
              paletteIndex = idx;
              for (const child of paletteList.children) {
                child.classList.remove("is-selected");
                child.setAttribute("aria-selected", "false");
              }
              row.classList.add("is-selected");
              row.setAttribute("aria-selected", "true");
            }
          },
          onclick: () => {
            paletteIndex = idx;
            if (!atMax) {
              add(card);
              toast((deckhudGerman ? `${card.name} hinzugefügt (${formatNum(deckTotal(), 0)} / 100)` : `Added ${card.name} (${formatNum(deckTotal(), 0)} / 100)`));
              flashPoolTile(card.card_id);
              renderPaletteList();
            } else {
              toast((deckhudGerman ? "Maximale Kopienzahl erreicht" : "Maximum copies reached"));
            }
            if (paletteInput) paletteInput.focus();
          },
        },
        thumb,
        h(
          "div",
          { class: "quick-add-main" },
          h("div", { class: "quick-add-name" }, card.name),
          h("div", { class: "quick-add-sub muted" }, card.type_line)
        ),
        mana(card.mana_cost),
        h("span", { class: "pill" }, (deckhudGerman ? `im Deck ${formatNum(cur, 0)}` : `In deck ${formatNum(cur, 0)}`)),
        h("span", { class: "pill" }, (deckhudGerman ? `frei ${formatNum(card.available, 0)}` : `Available ${formatNum(card.available, 0)}`)),
        atMax ? h("span", { class: "pill warn" }, "max.") : null
      );
      return row;
    });
    paletteList.replaceChildren(...kidsList(rows));
    const sel = paletteList.children[paletteIndex];
    if (sel && typeof sel.scrollIntoView === "function") {
      sel.scrollIntoView({ block: "nearest" });
    }
  }

  function openPalette(prefix) {
    if (!latestDeps) return;
    ensurePalette(latestDeps);
    if (paletteEl.hidden) paletteReturnFocus = document.activeElement;
    paletteEl.hidden = false;
    paletteIndex = 0;
    if (paletteInput) {
      paletteInput.value = typeof prefix === "string" ? prefix : "";
      renderPaletteList();
      paletteInput.focus();
    }
  }

  function closePalette() {
    if (!paletteEl || paletteEl.hidden) return;
    paletteEl.hidden = true;
    if (paletteReturnFocus && typeof paletteReturnFocus.focus === "function") {
      paletteReturnFocus.focus();
    }
    paletteReturnFocus = null;
  }

  function setup(deps) {
    latestDeps = deps;
    if (didSetup) return;
    didSetup = true;

    const openBtn = document.getElementById("quick-add-open");
    if (openBtn) openBtn.addEventListener("click", () => openPalette());

    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (paletteEl && !paletteEl.hidden) closePalette();
        else openPalette();
        return;
      }
      if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const active = document.activeElement;
        const tag = active ? active.tagName : "";
        if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT" && !(active && active.isContentEditable)) {
          e.preventDefault();
          openPalette();
        }
      }
    });

    const deckEl = document.getElementById("deck");
    const poolEl = document.getElementById("pool");
    const hasMime = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes(MIME);

    if (deckEl) {
      deckEl.addEventListener("dragover", (e) => {
        if (!hasMime(e) || draggingSource === "deck") return;
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
        deckEl.classList.add("drop-ready");
      });
      deckEl.addEventListener("dragleave", (e) => {
        if (!deckEl.contains(e.relatedTarget)) deckEl.classList.remove("drop-ready");
      });
      deckEl.addEventListener("drop", (e) => {
        deckEl.classList.remove("drop-ready");
        if (!hasMime(e) || draggingSource === "deck" || !latestDeps) return;
        e.preventDefault();
        const cardId = e.dataTransfer.getData(MIME);
        const card = latestDeps.state.byId.get(cardId);
        if (!card) return;
        if (latestDeps.qty(cardId) < latestDeps.maxCopies(card)) {
          latestDeps.add(card);
          flashPoolTile(cardId);
          latestDeps.toast((deckhudGerman ? `${card.name} hinzugefügt` : `Added ${card.name}`));
        } else {
          latestDeps.toast((deckhudGerman ? "Maximale Kopienzahl erreicht" : "Maximum copies reached"));
        }
      });
    }

    if (poolEl) {
      poolEl.addEventListener("dragover", (e) => {
        if (!hasMime(e) || draggingSource !== "deck") return;
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = "move";
        poolEl.classList.add("drop-ready");
      });
      poolEl.addEventListener("dragleave", (e) => {
        if (!poolEl.contains(e.relatedTarget)) poolEl.classList.remove("drop-ready");
      });
      poolEl.addEventListener("drop", (e) => {
        poolEl.classList.remove("drop-ready");
        if (!hasMime(e) || draggingSource !== "deck" || !latestDeps) return;
        e.preventDefault();
        const cardId = e.dataTransfer.getData(MIME);
        const card = latestDeps.state.byId.get(cardId);
        if (!card) return;
        if (latestDeps.qty(cardId) > 0) {
          latestDeps.remove(card);
          latestDeps.toast((deckhudGerman ? `${card.name} entfernt` : `Removed ${card.name}`));
        }
      });
    }
  }

  function setDraggingSource(src) {
    draggingSource = src || "";
  }

  function setActionProvider(fn) {
    actionProvider = typeof fn === "function" ? fn : null;
  }

  return { MIME, summarize, healthSummary, healthBands, healthRoleRows, healthComboFacts, renderHealth, rankMatches, render, renderStacks, captureStackFocus, setup, setDraggingSource, setActionProvider, open: openPalette, close: closePalette };
})();

if (typeof module !== "undefined") module.exports = StudioDeckHud;
