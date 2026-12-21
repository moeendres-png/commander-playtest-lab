/* #2108 · Bracket-free card assessments board with integrated 4–8P player scaling (focus 6–8P). */
"use strict";

const AssessmentBoard = (() => {
  const decks = Object.freeze({ tam: "Tam, the Possibility", chulane: "Chulane, Teller of Tales" });
  const sha = "0599ab7f33eb4e138f42bf11eabaa8bc1722feb4ee3257520ae14afdfcad229f";
  const lanes = {
    all: () => true,
    land: r => r.land === true,
    nonland: r => r.land === false,
    mana: r => /\bmana\b|ramp|fixing|acceleration|mana source/i.test(r.role),
    draw: r => /draw|card advantage|cantrip|karten(vorteil|ziehen)/i.test(r.role),
    walker: r => /\bplaneswalker\b/i.test(r.facts?.type || "") ||
      r.facts?.keywords?.includes("Proliferate") || /walker|superfriends|proliferat|loyalty/i.test(r.role),
    interact: r => /interaction|removal|wipe|counterspell|bounce|protection|exile|sweep|board clear|disrupt/i.test(r.role),
    landfall: r => r.facts?.keywords?.includes("Landfall") || /landfall|extra land/i.test(r.role),
  };
  const pageSize = 40;
  const numberOf = n => Number.isInteger(n) && n >= 0 && n <= 100 && n % 5 === 0;
  const range = r => numberOf(r.h) ? String(15 * Math.floor(r.h / 15)) : "none";
  const shortRange = min => min + "–" + (Number(min) + 10);
  const byName = (a, b) => a.name.localeCompare(b.name, "en") || a.id.localeCompare(b.id);
  function project(raw, deck) {
    if (!Object.hasOwn(decks, deck) || raw.deck !== deck || raw.commander !== decks[deck] ||
        raw.players !== 6 || raw.bracket !== 3 || raw.snapshot !== sha || raw.evidence_only !== true) throw Error("scope");
    const scores = Object.entries(raw.scores);
    const heldId = "2ffc6372-f63b-4f32-8dd0-2d7938aeb412";
    const context = raw.context;
    const decorate = (id, row) => {
      const owned = context?.inventory?.[id];
      const facts = context?.facts?.[id];
      return {id, ...row, owned: owned?.name === row.name ? owned : null,
        facts, observations: context?.inclusion?.[id]};
    };
    const catalog = scores.map(([id, row]) => {
      const hold = deck === "chulane" && id === heldId;
      if ((hold ? row.h !== null || row.status !== "hold"
          : !numberOf(row.h) || !["single", "reviewed"].includes(row.status)) ||
          typeof row.land !== "boolean" || typeof row.reason !== "string" ||
          typeof row.name !== "string" || typeof row.role !== "string" ||
          !["rc2","partial1","partial2"].includes(row.version)) throw Error("row");
      return decorate(id, row);
    }).sort(byName);
    if (catalog.length !== (deck === "tam" ? 1649 : 5660) ||
        catalog.filter(row => row.status === "reviewed").length !== (deck === "tam" ? 692 : 620) ||
        catalog.filter(row => row.status === "hold").length !== (deck === "tam" ? 0 : 1)) throw Error("coverage");
    const owned = catalog.filter(row => row.owned?.owned === true);
    for (const [id, local] of Object.entries(context?.inventory || {})) {
      if (local.owned === true && !Object.hasOwn(raw.scores, id)) {
        owned.push(decorate(id, {name: local.name, role: "", status: "unrated", h: null,
          land: local.type ? /\bLand\b/.test(local.type) : null}));
      }
    }
    const available = deck === "tam" && raw.control_status === "historical_c4_exposure";
    const panels = available ? Object.entries(raw.controls || {}).map(([id,row]) => {
      if (Object.hasOwn(raw.scores, id) || !["C3", "C4"].includes(row.panel)) throw Error("overlap");
      return decorate(id, {name: row.name, panel: row.panel, band: row.band, status: row.band ? "observed" : "disputed",
        h: null, role: "", land: true});
    }).sort(byName) : [];
    if (available && (panels.length !== 24 || panels.filter(p => p.panel === "C3").length !== 12 ||
      panels.filter(p => !p.band).length !== 1 ||
      !panels.some(p => p.name === "Blooming Marsh" && p.panel === "C4") ||
      !panels.some(p => p.name === "Sunscorched Divide" && !p.band))) throw Error("history");
    return {catalog, owned: owned.sort(byName), panels, unresolved: context?.unresolved};
  }
  function filter(rows, query, lane, status, band) {
    const term = query.trim().toLocaleLowerCase();
    const matches = rows.filter(r => (status === "all" || status === r.status) && lanes[lane](r) &&
      (band === "all" || range(r) === band) &&
      (!term || [r.name, r.role, r.facts?.type, ...(r.facts?.keywords || [])].some(s => s?.toLocaleLowerCase().includes(term))));
    const exact = term && matches.findIndex(r => r.name.toLocaleLowerCase() === term);
    if (exact > 0) matches.unshift(matches.splice(exact, 1)[0]);
    return matches;
  }
  function inclusion(obs) {
    return Number.isInteger(obs?.n) && Number.isInteger(obs.total) && obs.n >= 0 &&
      obs.total > 0 && obs.n <= obs.total ? obs : null;
  }
  function imageURL(url) {
    if (!url) return "";
    try {
      const u = new URL(url);
      return u.origin === "https://cards.scryfall.io" && u.protocol === "https:" &&
        !u.username && !u.password && u.pathname !== "/" ? u.href : "";
    } catch { return ""; }
  }
  function returnRow(data, url, deck) {
    const hash = new URLSearchParams(url.hash.slice(1));
    const id = hash.get("focus");
    if (!id || hash.size !== 1 || url.searchParams.size !== 1 ||
        url.searchParams.get("commander") !== decks[deck]) return null;
    for (const group of ["catalog", "panels", "owned"]) {
      const index = data[group].findIndex(row => row.id === id);
      if (index >= 0) return {group, index};
    }
    return null;
  }
  return {decks, project, filter, range, shortRange, inclusion, imageURL, pageSize, returnRow};
})();
if (typeof module !== "undefined" && module.exports) module.exports = AssessmentBoard;

if (typeof document !== "undefined") (() => {
  const A = AssessmentBoard;
  const P = typeof StudioFinderPoolView !== "undefined" ? StudioFinderPoolView : null;
  const h = StudioUI.el, t = StudioLocale.text;
  const by = id => document.getElementById(id);
  const fmt = n => Number(n || 0).toLocaleString(StudioLocale.language);
  const deck = Object.keys(A.decks).find(k => A.decks[k] === StudioCommander.current);
  const query = "?commander=" + encodeURIComponent(StudioCommander.current);
  const button = (label, run, opts = {}) => h("button", {type:"button", onclick: run, ...opts}, label);
  const tag = (text, cls = "dim") => h("span", {class: cls}, text);
  const active = v => String(v);
  const lookup = {rc2: "RC2", partial1:"Partial V1", partial2:"Partial V2", provisional: t("Provisional", "Vorläufig")};
  const PROVISIONAL_BANNER = "Vorläufig / Provisional working rating - not qualified";
  const provisionalWord = t("provisional", "vorläufig");
  const scalingOnlyWord = t("provisional: scaling only", "vorläufig: nur Skalierung");
  const companionWord = t("provisional: rules-verified scaling", "vorläufig: regelgeprüfte Skalierung");
  const correctedWord = t("provisional: corrected from H", "vorläufig: korrigiert von H");
  const landWord = t("provisional: land", "vorläufig: Land");
  // Provisional S-F labels exist only while no qualified gate is live; never the qualified tier.
  const provisionalOn = () => Boolean(P && P.provisionalTiersActive(poolData));
  const tierOf = row => (P ? P.displayTier(row, poolData) : row.tier) || null;
  const sfStripOn = () => Boolean(poolData?.live_sf_tiers_enabled) || provisionalOn();
  const labels = {
    reviewed: t("Reviewed", "Gegengeprüft"), single: t("Single reading", "Einzelwert"),
    hold: "HOLD", unrated: t("Not assessed", "Ohne Bewertung"),
    observed: t("Same band", "Gleiches Band"), disputed: t("Disagreement", "Abweichung"),
  };
  const poolLabels = {
    relevant_owned: t("Owned (budget-independent)", "Besitz (budgetunabhängig)"),
    relevant_within_budget: t("Within budget", "Im Budget (Nichtbesitz)"),
    over_budget_hidden: t("Over budget (preserved)", "Über Budget (Bewertung erhalten)"),
    budget_unknown: t("Budget value unknown (never 0)", "Budgetwert unbekannt (nie 0)"),
    unclassified_no_local_budget: t("Catalog snapshot", "Katalog-Snapshot"),
  };
  const scalingLabels = {
    positive: t("Positive scaling (6–8P+)", "Positiv skalierend (6–8P+)"),
    negative: t("Negative scaling (6–8P−)", "Negativ skalierend (6–8P−)"),
    conditional: t("Conditional scaling", "Bedingt skalierend"),
    nonlinear: t("Nonlinear scaling", "Nichtlinear skalierend"),
    neutral: t("Neutral across 4–8P", "Neutral (4–8P)"),
    unassessed: t("Scaling pending", "Skalierung offen"),
  };
  const scalingFilterOptions = [
    ["all", t("All scaling types", "Alle Skalierungen")],
    ["affected", t("Player-count shifted (4–8P)", "Mit Spielerskalierung (4–8P)")],
    ["positive", scalingLabels.positive],
    ["negative", scalingLabels.negative],
    ["conditional", scalingLabels.conditional],
    ["nonlinear", scalingLabels.nonlinear],
    ["neutral", scalingLabels.neutral],
    ["unassessed", scalingLabels.unassessed],
  ];
  const sortModeOptions = [
    ["h_desc", t("Effective H (selected players)", "Effektiver H-Wert (Spielerzahl)")],
    ["scaling_desc", t("Player scaling delta Δ", "Skalierungs-Delta Δ")],
    ["name", t("Card name (A–Z)", "Kartenname (A–Z)")],
  ];
  const laneNames = {
    all: t("All roles", "Alle Funktionen"), land: t("Lands", "Länder"),
    nonland: t("Nonlands", "Nichtländer"), mana: t("Ramp & mana", "Ramp & Mana"),
    draw: t("Card advantage", "Kartenvorteil"), walker: "Planeswalker / Proliferate",
    interact: t("Interaction", "Interaktion"), landfall: "Landfall",
  };
  const slots = ["90","75","60","45","30","15","0"];

  let poolData = null;
  let legacyPanels = [];
  let set = "catalog";
  let players = 6;
  let includeHidden = false;
  let chosen = null;
  let compareIds = [];
  let page = 0;
  let band = "all";
  let sfTier = "all";
  let loadId = 0;

  function formatDelta(d) {
    if (!Number.isInteger(d)) return t("open", "offen");
    if (d > 0) return "+" + d;
    if (d < 0) return "−" + Math.abs(d);
    return "±0";
  }

  function scalingBadge(row) {
    if (row.panel) return null;
    const dir = row.scaling_direction || "unassessed";
    const d = row.scaling_delta;
    if (dir === "unassessed") return null;
    const cls = (Number.isInteger(d) && d > 0) ? "pos" : (Number.isInteger(d) && d < 0) ? "neg" : (dir === "conditional" || dir === "nonlinear") ? "cond" : "neutral";
    const lbl = `${players}P Δ ${formatDelta(d)}`;
    return tag(lbl, `scaling-badge ${cls}`);
  }

  function switchLinks() {
    by("switch").replaceChildren(...Object.entries(A.decks).map(([k,name]) =>
      h("a", {href:"card_assessments.html?commander=" + encodeURIComponent(name),
        "aria-current": deck === k ? "page" : null}, name.split(",")[0])));
    by("usage").href = "tierliste.html" + query;
    for (const link of document.querySelectorAll("#areas a, #brand .logo")) {
      if (link.getAttribute("href") === "tierliste.html") link.setAttribute("aria-current", "page");
      const target = new URL(link.href);
      target.searchParams.set("commander", StudioCommander.current);
      link.href = target.href;
    }
  }

  function renderContextControls() {
    by("seats-switch").replaceChildren(...[4, 5, 6, 7, 8].map(s =>
      button(
        s === 6 ? `6P (${t("Anchor", "Anker")})` : s >= 7 ? `${s}P (${t("Focus", "Fokus")})` : `${s}P`,
        () => {
          if (players === s) return;
          players = s;
          void load();
        },
        {
          class: s >= 6 ? "seat-focus" : "",
          "aria-pressed": active(players === s),
          "data-players": String(s),
        }
      )
    ));
    const statusText = poolData?.live_sf_tiers_enabled
      ? (poolData?.release_gate?.land_sf_tiers_enabled === false
        ? t("Option L3 · S–F only for qualified nonlands, lands HOLD", "Option L3 · S–F nur für qualifizierte Nichtländer, Länder HOLD")
        : t("S–F tier list active (H only)", "S–F-Tierlist aktiv (nur H)"))
      : provisionalOn()
        ? t("Provisional working H · 6P anchor + 4–8P scaling · provisional S–F* (not qualified)",
            "Vorläufiger Arbeitswert H · 6P-Anker + 4–8P-Skalierung · vorläufige S–F* (nicht qualifiziert)")
      : t("Working H · 6P anchor + 4–8P scaling (no bracket scoring), S–F locked",
          "Arbeitswert H · 6P-Anker + 4–8P-Skalierung (ohne Bracket-Abzug), S–F gesperrt");
    by("context-badge").textContent = `${players} ${t("players", "Spieler")} · ${statusText}`;
  }

  function renderGateBanner() {
    const el = by("sf-gate-banner");
    const gate = poolData?.release_gate;
    if (!gate) { el.replaceChildren(); return; }
    const pass = gate.live_sf_tiers_enabled === true;
    const landHoldL3 = pass && gate.land_sf_tiers_enabled === false;
    el.className = "gate-banner " + (pass ? "pass" : "stop");
    const items = Object.entries(gate.gates || {}).map(([name, info]) =>
      h("li", {}, h("strong", {}, name), `: ${info.status}` + (info.detail ? ` — ${info.detail}` : ""))
    );
    el.replaceChildren(...[
      provisionalOn()
        ? h("div", {class: "gate-banner-head provisional-banner", role: "note"},
            h("strong", {}, PROVISIONAL_BANNER),
            " ",
            tag(t("S–F* labels come from the working H alone and are not a qualified tier list. * = provisional.",
              "S–F*-Stufen beruhen allein auf dem Arbeitswert H und sind keine qualifizierte Tierlist. * = vorläufig.")))
        : null,
      h("div", {class: "gate-banner-head"},
        h("span", {},
          h("span", {class: "gate-pill"},
            landHoldL3
              ? t("Qualification L3 · S–F only for qualified nonlands, lands HOLD", "Qualifikation L3 · S–F nur für qualifizierte Nichtländer, Länder HOLD")
              : pass
                ? t("Qualification PASS · Live S–F enabled", "Qualifikation PASS · S–F-Tierlist aktiv")
                : t("Qualification STOP · S–F tier list locked", "Qualifikation STOP · S–F-Tierlist gesperrt")
          ),
          " ",
          tag(t("For qualified rows only, H(players) determines S–F. Deck-Fit, usage, budget, ownership and simulation stay separate.",
            "Nur für qualifizierte Zeilen bestimmt H(Spielerzahl) die S–F-Stufe. Deck-Fit, Nutzung, Budget, Besitz und Simulation bleiben getrennt."))
        ),
        h("details", {},
          h("summary", {}, t("Qualification gates & blocking reasons", "Qualifikationsgates & Blocker anzeigen")),
          h("ul", {class: "gate-list"}, ...items)
        )
      )
    ].filter(Boolean));
  }

  function renderMetrics() {
    const metric = (n, name) => h("span", {}, h("strong", {}, n), name);
    const c = poolData?.counts || {};
    const ov = poolData?.overlay_summary;
    const targetRelevant = ov?.relevant_total ?? c.relevant_active ?? 0;
    const preservedOver = ov?.over_budget_rated_preserved ?? c.over_budget_rated_preserved ?? 0;
    const unknownBudget = ov?.budget_unknown_unowned ?? c.budget_unknown ?? 0;
    by("metrics").replaceChildren(
      metric(fmt(targetRelevant), t("Relevant pool", "Relevanter Pool")),
      metric(fmt(c.reviewed || 0), labels.reviewed),
      metric(fmt(c.single || 0), labels.single),
      metric(fmt(c.hold || 0), "HOLD"),
      metric(fmt(c.scaling_affected || 0), t("Scaling affected (4–8P)", "Mit Spielerskalierung")),
      metric(fmt(preservedOver), t("Over-budget ratings kept", "Über-Budget-Bewertungen erhalten")),
      metric(fmt(unknownBudget), t("Unknown budget values", "Unbekannte Budgetwerte"))
    );
    const hiddenN = c.over_budget_hidden || 0;
    by("toggle-hidden").checked = includeHidden;
    by("toggle-hidden-text").textContent = t(
      `Show hidden over-budget (${fmt(hiddenN)}; ${fmt(preservedOver)} ratings kept)`,
      `Ausgeblendete über Budget einblenden (${fmt(hiddenN)}; ${fmt(preservedOver)} Bewertungen erhalten)`
    );
  }

  function renderPoolFilterOptions() {
    const sel = by("pool-filter");
    const prev = sel.value;
    const opts = [
      ["all", t("All visible pool cards", "Alle sichtbaren Karten")],
      ["active", t("Active relevant pool (Owned + Budget)", "Aktiver relevanter Pool (Besitz + Budget-Pool)")],
      ["relevant_owned", t("Owned only (budget-independent)", "Nur Besitz (budgetunabhängig)")],
      ["relevant_within_budget", t("Within budget (unowned)", "Im Budget (Nichtbesitz)")],
      ["budget_unknown", t("Budget value unknown (never 0)", "Budgetwert unbekannt (nie 0)")],
    ];
    if (includeHidden) {
      opts.push(["over_budget_hidden", t("Over budget (preserved)", "Über Budget (Bewertung erhalten)")]);
    }
    sel.replaceChildren(...opts.map(([val, label]) => new Option(label, val)));
    if (opts.some(([v]) => v === prev)) sel.value = prev;
    else sel.value = "all";
  }

  // `keepFilters`: a reload of the same pool (seat change, hidden toggle, retry) keeps the search,
  // role, status, scaling and band filters instead of resetting them (#2462).
  function switchSource(next, keepFilters = false) {
    set = next;
    const tabs = {catalog: t("Pool & 4–8P scaling", "Pool & 4–8P-Skalierung")};
    if (deck === "tam") {
      tabs.panels = t("Land check · history", "Ländercheck · Verlauf");
    }
    if (!tabs[set]) set = "catalog";
    const panel = set === "panels";
    by("sources").replaceChildren(...Object.entries(tabs).map(([k,label]) =>
      button(label, () => { switchSource(k); by("sources").querySelector("[aria-pressed=true]")?.focus(); },
        {"aria-pressed": active(k === set), "data-set": k})));

    const note = [];
    if (panel && legacyPanels.length) {
      note.push(t("Historical only · C3: 12/12, C4: 11/12 pairs in the same band and ≤5 apart. C4 includes a previously exposed case (Blooming Marsh). Neither panel grants live ranks.",
        "Nur Verlauf · C3: 12/12, C4: 11/12 Paare im selben Band und höchstens 5 Punkte auseinander. Blooming Marsh war vor C4 bekannt. Kein Panel gibt Ränge frei."));
    } else if (!poolData?.collection_available) {
      note.push(t("Local SQLite collection unavailable; showing available catalog/overlay rows.", "Lokaler SQLite-Bestand nicht verfügbar; Katalog-/Overlay-Stand aktiv."));
    }
    by("notice").textContent = note.join(" ");
    by("role-info").hidden = by("lane").value === "all" || panel;
    by("band-strip").hidden = by("lane").hidden = by("pool-filter").hidden = by("scaling-filter").hidden = by("sort-mode").hidden = panel;
    by("sf-strip").hidden = panel || !sfStripOn();

    const keptStage = by("stage").value;
    const stages = panel
      ? ["observed", "disputed"]
      : ["reviewed", "single", ...(deck === "chulane" ? ["hold"] : []), "unrated"];
    by("stage").replaceChildren(
      new Option(t("All statuses", "Alle Prüfstände"), "all"),
      ...stages.map(k => new Option(labels[k], k))
    );
    if (keepFilters) {
      by("stage").value = ["all", ...stages].includes(keptStage) ? keptStage : "all";
      render(true);
    } else {
      reset();
    }
  }

  function reset() {
    by("find").value = "";
    by("lane").value = by("stage").value = band = sfTier = "all";
    by("scaling-filter").value = "all";
    if (by("pool-filter").options.length) by("pool-filter").value = "all";
    render(true);
  }

  function renderSfStrip(rows) {
    const strip = by("sf-strip");
    if (!sfStripOn() || set === "panels") {
      strip.hidden = true;
      return;
    }
    strip.hidden = false;
    const mark = provisionalOn() ? "*" : "";
    const counts = {};
    for (const r of rows) {
      const tier = tierOf(r);
      if (tier) counts[tier] = (counts[tier] || 0) + 1;
    }
    strip.replaceChildren(...["all", ...(P ? P.SF_TIERS : ["S","A","B","C","D","F"])].map(k => {
      const label = k === "all" ? t("All cards", "Alle Karten") : "Tier " + k + mark;
      const n = k === "all" ? rows.length : counts[k] || 0;
      return button([h("strong", {}, label), tag(fmt(n) + (n === 1 ? t(" card"," Karte") : t(" cards"," Karten")))], () => {
        sfTier = k === sfTier ? "all" : k;
        render(true);
        strip.querySelector(`[data-tier="${k}"]`)?.focus();
      }, {class: "band", "aria-pressed": active(k === sfTier), "data-tier": k});
    }));
  }

  function bands(rows) {
    const strip = by("band-strip");
    if (strip.hidden) return;
    const counts = {};
    for (const row of rows) counts[A.range(row)] = (counts[A.range(row)] || 0) + 1;
    strip.replaceChildren(...["all", ...slots].map(k => {
      const label = k === "all" ? t("Any H", "Alle Werte") : "H " + A.shortRange(k);
      const n = k === "all" ? rows.length : counts[k] || 0;
      return button([h("strong", {}, label), tag(fmt(n) + (n === 1 ? t(" card"," Karte") : t(" cards"," Karten")))],
        () => {
          band = k === band ? "all" : k;
          render(true);
          strip.querySelector(`[data-band="${k}"]`)?.focus();
        }, {class: "band", "aria-pressed": active(k === band), "data-band": k});
    }));
  }

  function value(row) {
    if (row.panel) return row.band?.replace("-", "–") || "≠";
    // A land in the provisional lane (#2462) shows "S* · H n (provisional: land)"; the marker is
    // checked by the board projection (lane, no qualified tier) before a row gets here.
    if (P) {
      const land = row.status === "hold" ? "" : P.provisionalSuffix(row, "", "", "", "", landWord);
      return P.valueText(row, poolData) + land;
    }
    if (row.tier) return `${row.tier} · H ${row.h}`;
    if (row.h != null) return "H " + row.h;
    return row.status === "hold" ? "HOLD" : "–";
  }

  function findRowById(id) {
    return (poolData?.rows || []).find(r => r.oracle_id === id) || null;
  }

  function toggleCardCompare(oid) {
    if (P) {
      compareIds = P.toggleCompare(compareIds, oid, P.MAX_COMPARE);
    } else {
      const idx = compareIds.indexOf(oid);
      if (idx >= 0) compareIds.splice(idx, 1);
      else if (compareIds.length < 4) compareIds.push(oid);
    }
    renderCompare();
    render(false);
  }

  function art(row) {
    const frame = h("div", {class: "frame"});
    const faces = [A.imageURL(row.facts?.front || row.image_url_front), A.imageURL(row.facts?.back || row.image_url_back)];
    let side = 0, token = 0;
    const flip = button("", () => { side = 1 - side; paint(); }, {hidden: !faces[1]});
    const retry = button(t("Retry", "Erneut laden"), paint, {hidden: true});
    function paint() {
      const id = ++token;
      flip.textContent = side ? t("Front", "Vorderseite") : t("Back", "Rückseite");
      retry.hidden = true;
      const fail = () => {
        if (id !== token) return;
        retry.hidden = !faces[side];
        frame.replaceChildren(h("div", {class: "no-image"}, tag(side ? t("Back","Rückseite") : t("Front","Vorderseite"), "eyebrow"),
          h("strong", {}, faces[side] ? t("Image not loaded","Bild nicht geladen") : t("No image data","Keine Bilddaten"))));
        if (document.activeElement === retry && retry.hidden) flip.focus();
      };
      if (!faces[side]) { fail(); return; }
      const pic = h("img", {loading: "lazy", alt: row.name + " " + (side ? t("back","Rückseite") : t("front","Vorderseite")),
        referrerPolicy: "no-referrer", onerror: fail});
      frame.replaceChildren(pic);
      pic.src = faces[side];
    }
    paint();
    return h("div", {class: "art"}, frame, h("div", {class: "image-buttons"}, flip, retry));
  }

  function usage(row) {
    const cells = ["B3","B4","B5"].map(k => {
      const obs = A.inclusion(row.observations?.[k]);
      return h("div", {}, h("b", {}, k), obs ? [
        h("div", {class: "obs"}, h("span", {}, fmt(obs.n) + " / " + fmt(obs.total)),
          tag(StudioUI.pct(obs.n / obs.total, 1), "pct")),
        h("progress", {max: obs.total, value: obs.n, "aria-label": k + " EDHREC"}),
        tag(obs.date || t("Date unknown", "Stand unbekannt")),
        obs.total < 20 ? tag(t("Small sample", "Kleine Stichprobe"), "thin") : null
      ] : tag(t("No count", "Keine Zählung")));
    });
    return h("section", {class: "stat-block"}, h("strong", {}, t("Reference decks · EDHREC (metadata only, separate from H & S–F)", "Referenzdecks · EDHREC (reine Metadaten, getrennt von H & S–F)")),
      h("div", {class: "inclusions"}, cells),
      tag(t("Reference-deck bracket metadata only; brackets never adjust card H scores or tiers.",
        "Reine Metadaten von Referenzdecks; Brackets beeinflussen weder Karten-H noch S–F-Stufen.")));
  }

  function scalingDetailsBlock(row) {
    const ps = row.player_scaling;
    if (!ps || !ps.deltas) return null;
    const strip = [4, 5, 6, 7, 8].map(s => {
      const d = ps.deltas[String(s)];
      const activeSeat = s === players ? " seat-cur" : "";
      return h("span", {class: "seat-delta" + activeSeat}, `${s}P: ${formatDelta(d)}`);
    });
    return h("div", {class: "scaling-box"},
      h("h4", {}, t("4–8P player scaling (6P anchor, focus 6–8P)", "4–8P-Spielerskalierung (6P-Anker, Fokus 6–8P)")),
      h("div", {class: "title-line"},
        scalingBadge(row),
        tag(scalingLabels[ps.direction] || ps.direction, "status-tag"),
        ps.mechanism && ps.mechanism !== "none" ? tag(ps.mechanism, "status-tag") : null
      ),
      h("div", {class: "seat-delta-row"}, ...strip),
      ps.note ? h("p", {class: "dim"}, ps.note) : null
    );
  }

  function profile(row, inCompare) {
    const panel = row.panel;
    const owner = row.owned
      ? t("Owned · at least ", "Im Bestand · mindestens ") + fmt(row.free) + t(" free", " frei")
      : row.pool_status === "budget_unknown"
        ? t("Not owned · budget unknown", "Nicht im Bestand · Budget unbekannt")
        : t("Not owned", "Nicht im Bestand");
    const uncertainty = panel ? t("Diagnostic only", "Nur Diagnose") : (lookup[row.version] || row.version || t("No rating", "Keine Bewertung"));
    const poolLabel = row.pool_status ? (poolLabels[row.pool_status] || row.pool_status) : "";
    const l3LandHold = !panel && row.land === true && poolData?.release_gate?.live_sf_tiers_enabled === true && poolData?.release_gate?.land_sf_tiers_enabled === false;
    const baseTag = (!panel && row.h_base != null && row.h != null && row.h !== row.h_base)
      ? tag(`${t("6P base", "6P-Basis")} ${row.h_base}`, "status-tag")
      : null;
    const compareAction = panel ? null : button(
      inCompare ? t("Remove from 4-card compare", "Aus 4er-Vergleich entfernen")
        : t(`Compare (${compareIds.length}/4)`, `Vergleichen (${compareIds.length}/4)`),
      () => toggleCardCompare(row.oracle_id),
      {
        class: inCompare ? "" : "primary",
        disabled: !inCompare && compareIds.length >= 4,
      }
    );
    const reason = panel
      ? (row.band ? t("Both readings were in this range. No average or new H.", "Beide Bewertungen lagen in diesem Bereich. Kein Mittelwert und kein neues H.")
        : t("40 vs 50: the reviewers disagreed. No common range.", "40 gegenüber 50: Die Bewertungen weichen ab. Kein gemeinsamer Bereich."))
      : row.reason || t("No prose rationale or unassessed card yet.", "Für diese Karte liegt noch kein Bewertungstext vor.");

    const detail = h("div", {},
      tag((inCompare ? t("Compared · ", "Vergleich · ") : "") + (panel ? panel + " · TAM · " : `${players}P · `) + uncertainty, "eyebrow"),
      h("h3", {}, row.name),
      tag([row.facts?.mana, row.facts?.type || row.type_line, ...(row.facts?.keywords || [])].filter(Boolean).join(" · ")),
      h("div", {class: "title-line"},
        tag((panel && row.band ? t("Observed H range ", "Beobachteter H-Bereich ") : "") + value(row) +
          (!panel && row.provisional === true && row.h != null &&
            (row.provisional_land !== true || row.provisional_corrected === true)
            ? ` (${row.provisional_corrected === true && P?.isValidH(row.h_provisional_original)
              ? `${correctedWord} ${row.h_provisional_original}`
              : row.provisional_companion_scaling === true ? companionWord
              : row.provisional_scaling_only === true ? scalingOnlyWord : provisionalWord})` : ""), "working-value"),
        row.provisional === true && row.provisional_scaling_only !== true ? tag(PROVISIONAL_BANNER, "warn-tag") : null,
        row.provisional_scaling_only === true
          ? tag(t("Working H unchanged · only the 4–8P scaling is provisional - not qualified",
                  "Arbeitswert H unverändert · nur die 4–8P-Skalierung ist vorläufig - nicht qualifiziert"), "warn-tag")
          : null,
        baseTag,
        scalingBadge(row),
        tag(labels[row.status] || row.status, "status-tag"),
        l3LandHold ? tag(t("Land HOLD (L3)", "Land-HOLD (L3)"), "warn-tag") : null,
        poolLabel ? tag(poolLabel, "status-tag") : null,
        tag(owner, row.owned ? "mine" : (row.pool_status === "budget_unknown" ? "warn-tag" : "dim"))
      ),
      row.role ? [h("h4", {}, t("Role · assessment", "Funktion · Einordnung")), h("b", {}, row.role)] : null,
      h("h4", {}, panel ? t("Historical pair", "Historischer Vergleich") : t("Assessment", "Einschätzung")),
      h("p", {}, reason),
      scalingDetailsBlock(row),
      row.limit ? [h("h4", {}, t("Limits", "Einschränkungen")), h("p", {}, row.limit)] : null,
      panel === "C4" ? h("p", {class: "caution"}, t("C4 not eligible: prior exposure in #2358.", "C4 nicht freigabefähig: Vorbefassung in #2358.")) : null,
      h("div", {class: "actions"},
        compareAction,
        row.owned && row.card_id && !row.card_id.startsWith("scryfall:")
          ? h("a", {
              href: "tierliste.html" + query + "#inspect=" + encodeURIComponent(row.card_id) + "&oracle=" + encodeURIComponent(row.oracle_id || row.id),
              onclick: () => history.replaceState(history.state, "", "card_assessments.html" + query + "#focus=" + encodeURIComponent(row.oracle_id || row.id)),
            }, t("Usage & deck action →", "Nutzung & Deckaktion →"))
          : h("a", {href: "index.html" + query}, t("Open deck builder →", "Zum Deckbau →"))
      ),
      h("p", {class: "fit dim"}, t("Deck fit, usage, budget, ownership and simulation remain separate from H; brackets are reference-deck metadata only.",
        "Deck-Fit, Nutzung, Budget, Besitz und Simulation bleiben getrennt von H; Brackets sind nur Metadaten der Referenzdecks."))
    );
    detail.append(usage(row));
    return h("article", {class: "profile" + (inCompare ? " pinned" : "")}, h("div", {class: "card-grid"}, art(row), detail));
  }

  function renderCompare() {
    const bar = by("compare-bar");
    const grid = by("compare-grid");
    const matched = compareIds.map(findRowById).filter(Boolean);
    if (!matched.length || set === "panels") {
      bar.hidden = true;
      grid.hidden = true;
      grid.replaceChildren();
      return;
    }
    bar.hidden = false;
    grid.hidden = false;
    by("compare-count").textContent = t(
      `Four-card comparison (${players}P): ${matched.length} / 4 cards selected`,
      `Vier-Karten-Vergleich (${players}P): ${matched.length} / 4 Karten ausgewählt`
    );
    grid.replaceChildren(...matched.map(row => profile(row, true)));
  }

  function inspector() {
    if (!chosen) {
      by("inspector").replaceChildren();
      return;
    }
    const inCmp = !chosen.panel && compareIds.includes(chosen.oracle_id);
    by("inspector").replaceChildren(profile(chosen, inCmp));
  }

  function render(restart = false) {
    if (!poolData && set !== "panels") return;
    if (restart) page = 0;
    by("role-info").hidden = by("lane").value === "all" || set === "panels";

    let baseRows;
    let filteredNoBand;
    let visible;
    if (set === "panels") {
      baseRows = legacyPanels;
      filteredNoBand = A.filter(baseRows, by("find").value, "all", by("stage").value, "all");
      visible = filteredNoBand;
    } else {
      baseRows = poolData.rows || [];
      const commonOpts = {
        query: by("find").value,
        lane: by("lane").value,
        stage: by("stage").value,
        poolStatus: by("pool-filter").value || "all",
        scalingFilter: by("scaling-filter").value || "all",
        sortMode: by("sort-mode").value || "h_desc",
        players,
        includeHidden,
        releaseGate: poolData.release_gate,
        provisionalTiers: provisionalOn(),
      };
      filteredNoBand = P
        ? P.filterRows(baseRows, {...commonOpts, band: "all", tier: "all"})
        : A.filter(baseRows, commonOpts.query, commonOpts.lane, commonOpts.stage, "all");
      visible = filteredNoBand.filter(r =>
        (band === "all" || A.range(r) === band) &&
        (sfTier === "all" || tierOf(r) === sfTier)
      );
    }

    bands(filteredNoBand);
    renderSfStrip(filteredNoBand);

    const pages = Math.ceil(visible.length / A.pageSize);
    if (page >= pages && pages > 0) page = pages - 1;
    const slice = visible.slice(page * A.pageSize, (page + 1) * A.pageSize);
    if (!chosen || !slice.some(r => (r.oracle_id || r.id) === (chosen.oracle_id || chosen.id))) {
      chosen = slice[0] || null;
    }

    const mode = by("sort-mode").value || "h_desc";
    const orderLabel = String(by("find").value ?? "").trim()
      ? t(" · exact name first", " · exakter Name zuerst")
      : mode === "h_desc"
        ? t(` · H(${players}P) descending`, ` · H(${players}P) absteigend`)
        : mode === "scaling_desc"
          ? t(` · Δ(${players}P) descending`, ` · Δ(${players}P) absteigend`)
          : t(" · by name", " · nach Name");
    by("counter").textContent = `${fmt(visible.length)} / ${fmt(baseRows.length)}${orderLabel}`;
    by("band-strip").hidden = set === "panels";
    by("page").textContent = pages ? (page + 1) + " / " + pages : "–";
    by("prev").disabled = page === 0;
    by("next").disabled = page + 1 >= pages;

    const parent = by("results");
    const items = slice.map(row => {
      const id = row.oracle_id || row.id;
      const inCmp = !row.panel && compareIds.includes(id);
      const mainBtn = button([
        h("strong", {}, value(row)),
        h("span", {class: "topic"},
          h("b", {}, row.name),
          tag(row.role || row.panel || row.type_line || row.facts?.type || "–", "role")
        ),
        h("span", {class: "badge-line"},
          labels[row.status] || row.status,
          scalingBadge(row),
          row.owned ? tag(t("Owned", "Im Bestand"), "mine")
            : row.pool_status === "over_budget_hidden" ? tag(t("Over budget", "Über Budget"), "warn-tag")
              : row.pool_status === "budget_unknown" ? tag(t("Budget unknown", "Budget unbekannt"), "warn-tag")
                : null
        ),
      ], e => {
        chosen = row;
        for (const item of parent.querySelectorAll("button.result")) item.setAttribute("aria-current", active(item === e.currentTarget));
        inspector();
      }, {class: "result", "aria-current": active(chosen === row), "aria-controls": "inspector"});

      if (row.panel) return mainBtn;
      const cmpBtn = button(
        inCmp ? t("✓ Compare", "✓ Vergleich") : t("+ Compare", "+ Vergleich"),
        () => toggleCardCompare(id),
        {class: "cmp-mini", "aria-pressed": active(inCmp), disabled: !inCmp && compareIds.length >= 4}
      );
      return h("div", {class: "result-row"}, mainBtn, cmpBtn);
    });

    if (!slice.length) {
      items.push(h("div", {class: "empty"},
        h("p", {}, t("No matches in this filter. Unassessed does not mean weak.", "Keine Treffer in diesem Filter. Unbewertet bedeutet nicht schwach.")),
        button(t("Reset filters", "Filter zurücksetzen"), reset)
      ));
    }
    parent.replaceChildren(...items);
    parent.scrollTop = 0;
    renderCompare();
    inspector();
  }

  function jump(step) {
    page += step;
    render();
    by("results").querySelector("button.result")?.focus();
  }

  async function load() {
    const request = ++loadId;
    poolData = null;
    chosen = null;
    by("workspace").hidden = true;
    const url = new URL(location.href);
    if (!deck) {
      by("plan").textContent = t("Select Tam or Chulane", "Wähle Tam oder Chulane");
      by("loading").textContent = t("No assessment for the current commander.", "Keine Bewertungen für diesen Commander.");
      return;
    }
    by("plan").textContent = deck === "tam" ? "Tam · Superfriends" : t("Chulane · Ramp, landfall & draw", "Chulane · Ramp, Landfall & Kartenvorteil");
    by("loading").textContent = t("Loading card pool and qualification gate …", "Kartenpool und Qualifikationsgate werden geladen …");
    try {
      const poolResp = await fetch(
        `/api/finder-pool/${deck}?players=${players}&include_hidden=${includeHidden}`,
        {cache: "no-store"}
      );
      if (!poolResp.ok) throw Error("status");
      const rawPool = await poolResp.json();
      const loaded = P ? P.projectPoolBoard(rawPool, deck, players) : rawPool;
      if (request !== loadId) return;

      let loadedPanels = [];
      if (deck === "tam") {
        try {
          const legResp = await fetch("/api/card-assessments/tam", {cache: "no-store"});
          if (legResp.ok) {
            const leg = A.project(await legResp.json(), "tam");
            loadedPanels = leg.panels || [];
          }
        } catch {
          // Historical diagnostics are optional; the current pool is authoritative.
        }
      }
      if (request !== loadId) return;
      poolData = loaded;
      legacyPanels = loadedPanels;
      // Keep compared cards across player counts, but stop counting cards hidden or
      // removed by the current confirmed pool. Current rows alone carry H and tier.
      const currentIds = new Set((loaded.rows || [])
        .filter(row => includeHidden || row.pool_status !== "over_budget_hidden")
        .map(row => row.oracle_id));
      compareIds = compareIds.filter(id => currentIds.has(id));

      renderContextControls();
      renderGateBanner();
      renderMetrics();
      renderPoolFilterOptions();
      switchSource(set, true);
      by("loading").replaceChildren();
      by("workspace").hidden = false;

      const focusId = new URLSearchParams(url.hash.slice(1)).get("focus");
      if (focusId) {
        const idx = (poolData.rows || []).findIndex(r => r.oracle_id === focusId);
        if (idx >= 0) {
          chosen = poolData.rows[idx];
          inspector();
        }
      }
    } catch {
      if (request !== loadId) return;
      poolData = null;
      by("loading").replaceChildren(
        h("p", {}, t("Finder pool unavailable. No older or cross-commander data substituted.",
          "Finder-Pool nicht verfügbar. Keine älteren oder fremden Daten eingesetzt.")),
        button(t("Retry", "Erneut versuchen"), load)
      );
    }
  }

  switchLinks();
  by("lane").replaceChildren(...Object.entries(laneNames).map(([k, label]) => new Option(label, k)));
  by("scaling-filter").replaceChildren(...scalingFilterOptions.map(([k, label]) => new Option(label, k)));
  by("sort-mode").replaceChildren(...sortModeOptions.map(([k, label]) => new Option(label, k)));
  by("sort-mode").value = "h_desc";
  by("find").addEventListener("input", () => render(true));
  for (const el of ["lane", "stage", "pool-filter", "scaling-filter", "sort-mode"]) {
    by(el).addEventListener("change", () => render(true));
  }
  by("toggle-hidden").addEventListener("change", e => {
    includeHidden = Boolean(e.target.checked);
    void load();
  });
  by("compare-clear").onclick = () => {
    compareIds = [];
    renderCompare();
    render(false);
  };
  by("reset").onclick = () => { reset(); by("find").focus(); };
  by("next").onclick = () => jump(1);
  by("prev").onclick = () => jump(-1);
  by("results").addEventListener("keydown", e => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    const items = [...by("results").querySelectorAll(".result")];
    const index = items.indexOf(e.target);
    if (index < 0) return;
    e.preventDefault();
    const target = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : index + (e.key === "ArrowDown" ? 1 : -1);
    const next = items[Math.max(0, Math.min(target, items.length - 1))];
    next.focus();
    next.click();
  });
  window.addEventListener("pagehide", () => { ++loadId; by("workspace").hidden = true; });
  window.addEventListener("pageshow", e => { if (e.persisted) load(); });
  void load();
})();
