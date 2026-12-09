"use strict";
// Chulane Rating v4.1 (4-Schichten-Verfahren, #2108) for the Studio Tierliste page.
//
// Policy & contract guarantees (E15 Q1, #1678, #1680, #1701, Owner-Go 2026-12-07):
// * Shown ONLY for Chulane (Bracket 3 / "upgraded"); silent no-op for any other commander or global view.
// * Class URTEIL via StudioZahl (B3 number contract); NEVER a sort key in SORTS, NEVER part of the usage index.
// * NO second S-F tier-letter scale in table cells (the only lettered scale on the page stays the usage index S..D).
// * Primary value: H_hol (panel median of G_hol in steps of 5, 0..100, exploratory calibration decision 2026-12-07).
// * Separate risk axis N_risk (never double-subtracted inside H_hol).
// * Spread floor ±8 (intervall stays null); noise gate 10 points (differences < 10 are no reliable rank gap).
// * Honest panel provenance: R3:24-58 & retest (n=93) family independence stays UNKNOWN.
// * Archived rubric v2.1 stays 100% untouched and reachable via 1-click toggle.
const StudioTierlisteV4 = (() => {
  const NAME = "Card Understanding v4.1 (Model Judgment)";
  const ID_PREFIX = "kartenverstaendnis_v4:";
  const UNKNOWN = "Unknown";
  const DEFAULT_SPREAD_FLOOR = 8;
  const DEFAULT_NOISE_GATE = 10;

  const BUCKET_LABELS = {
    board_wipe: "Board wipes",
    bounce_engine: "Bounce engines",
    card_advantage: "Card advantage",
    counterspell: "Counterspells",
    land_ramp: "Land ramp",
    lands: "Lands",
    mana_dork: "Mana creatures",
    mana_rock: "Mana rocks",
    payoff_token: "Tokens / payoffs",
    protection: "Protection",
    removal: "Spot removal",
    utility_flex: "Flex / utility",
  };
  const PACKAGE_ROLE_LABELS = {
    core_enabler: "Core enabler",
    strong_payoff: "Strong payoff",
    moderate_boost: "Moderate boost",
    minimal_change: "Minimal change",
  };
  const RISK_SHORT = {
    niedrig: "Low",
    mittel: "Medium",
    hoch: "High",
    sehr_hoch: "Very high",
  };
  const CONTEXT_LABELS = {
    standalone: "Standalone model judgment (without the package)",
    paket_abhaengig: "Package-dependent (rated without the package)",
    board_wipe: "Board wipes (compare separately)",
    land: "Lands (separate scale)",
  };
  const SPAN_LABELS = { scharf: "narrow", mittel: "moderate", unscharf: "wide" };
  const CALIBRATION_NOTE = "Exploratory calibration with owner approval on 2026-12-07. H_hol is the panel median of G_hol in 5-point steps. It avoids the double penalty (0.80 × negative K3 + 0.18 × N_risk); the preregistered G_ref and adjusted G_nodbl remain in the card details.";
  const PANEL_NOTE = "Three batch-separated raters: R1:1–58, R2:1–58, and R3:1–23 are family A. R3:24–58 and the retest (93/922) were declared a family change, but family independence remains UNKNOWN after comparison with pilot P-B R3 (MAD 3.01 vs. 6.35).";
  const ISOLATION_NOTE = "Blinded Layer 2 runs used separate temporary directories with instructions limiting file access, not an OS sandbox (0 schema errors, 0 score or reference leaks). Command use of zero was reported for 3/3 context passes and 16/24 BWS passes. The other 8/24 BWS passes wrote valid output before a quota pause; their command use is UNKNOWN. Model family independence is UNKNOWN; not validated against game outcomes.";
  function unavailableReason(reason) {
    if (!reason) return "No reason supplied";
    if (/gilt für Bracket 3/.test(reason)) return "The rubric applies only to Bracket 3 (Upgraded)";
    if (/nicht lesbar|Ungültig/.test(reason)) return "The analysis dataset could not be read";
    if (/nicht gefunden|Keine .*Daten/.test(reason)) return "No analysis data found";
    if (/nur für Chulane/i.test(reason)) return "Available only for Chulane";
    return reason;
  }
  const FILTER_OPTIONS = [
    ["", "v4.1 context: all"],
    ["standalone", "v4.1: Standalone"],
    ["paket_abhaengig", "v4.1: Package-dependent"],
    ["has_context_addon", "v4.1: Clue / token add-on (23)"],
    ["has_bws", "v4.1: Slot BWS shortlist (178)"],
    ["bws_bench", "v4.1: Slot BWS bench (not in deck)"],
    ["board_wipe", "v4.1: Board wipes (separate)"],
    ["land", "v4.1: Land scale"],
    ["high_risk", "v4.1: High risk (N_risk ≥ 50)"],
    ["divergent", "v4.1: Divergence |H_hol − G_ref| > 12"],
    ["flagged", "v4.1: Arbitration or rules claim flag"],
  ];

  const nf = (v, d = 0) => (typeof StudioUI !== "undefined" ? StudioUI.num(v, d) : String(v));
  const flex = (v, d = 1) => (typeof StudioUI !== "undefined" ? StudioUI.numFlex(v, d) : String(v));
  const bucketLabel = (key) => BUCKET_LABELS[key] || key;
  const roleLabel = (key) => PACKAGE_ROLE_LABELS[key] || key;
  const plainHead = (h, label, cls = "", title = "") => h("th", { scope: "col", class: cls, title }, label);
  const deltaText = (v) => `${v > 0 ? "+" : ""}${flex(v, 0)}`;

  function spreadFloor(field) {
    const raw = field && field.streuung && Number.isFinite(field.streuung.mindestens)
      ? field.streuung.mindestens
      : DEFAULT_SPREAD_FLOOR;
    return Math.max(DEFAULT_SPREAD_FLOOR, raw);
  }

  function noiseGatePoints(field) {
    const raw = field && field.rauschgate && Number.isFinite(field.rauschgate.punkte)
      ? field.rauschgate.punkte
      : DEFAULT_NOISE_GATE;
    return Math.max(DEFAULT_NOISE_GATE, raw);
  }

  function primaryTooltip(field, meta) {
    if (!meta) return "Overall H_hol judgment (0 to 100 in steps of 5; class URTEIL; not sortable).";
    const parts = [
      `H_hol ${flex(meta.H_hol, 1)} (steps of 5, spread ${flex(meta.G_hol_span, 1)}, ${(SPAN_LABELS[meta.G_hol_marke] || meta.G_hol_marke)})`,
      `Reference G_ref ${flex(meta.G_ref, 2)} · G_nodbl ${flex(meta.G_nodbl, 2)} · Δ ${flex(meta.konsistenz_delta, 2)}`,
      `Separate risk: N_risk ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`,
      CONTEXT_LABELS[meta.context_mode] || meta.context_mode,
      `Noise threshold: Differences under ${nf(noiseGatePoints(field))} points do not establish a reliable rank difference`,
      "Family status R3:24–58 = UNKNOWN · Not gameplay strength or a tier; not validated against game outcomes",
    ];
    return parts.join(" · ");
  }

  function riskBadge(h, meta, { compact = false } = {}) {
    if (!meta || typeof meta.N_risk !== "number") return null;
    const band = meta.n_risk_band || "niedrig";
    if (compact && band !== "hoch" && band !== "sehr_hoch") return null;
    const cls = band === "hoch" || band === "sehr_hoch" ? "badge warn v4-risk-pill" : "badge v4-risk-pill dim";
    const text = compact ? `Risk ${flex(meta.N_risk, 0)}` : `${flex(meta.N_risk, 0)} · ${RISK_SHORT[band] || band}`;
    return h("span", {
      class: cls,
      title: `Separate deck / table risk N_risk = ${flex(meta.N_risk, 0)} (${RISK_SHORT[band] || band}); it is not deducted twice in H_hol.`,
    }, text);
  }

  function contextBadge(h, meta) {
    if (!meta) return null;
    const addon = meta.context_addon;
    if (addon && typeof addon.H_ctx_median === "number") {
      const d = typeof addon.delta_H_ctx_vs_standalone === "number" ? addon.delta_H_ctx_vs_standalone : 0;
      const cls = d >= 15 ? "badge v4-ctx-pill boost" : "badge v4-ctx-pill";
      const passes = Array.isArray(addon.H_ctx_passes) ? ` [${addon.H_ctx_passes.join(", ")}]` : "";
      return h("span", {
        class: cls,
        title: `Layer 2 context add-on (with Clue / token package, n=${nf(addon.n_passes || 0)} passes): H_ctx = ${flex(addon.H_ctx_median, 0)}${passes} (${deltaText(d)} vs. standalone ${flex(meta.H_hol, 0)}). Role: ${roleLabel(addon.depends_on_package)}. Does not replace the standalone score.`,
      }, `Clue ${flex(addon.H_ctx_median, 0)} (${deltaText(d)})`);
    }
    if (meta.context_mode === "paket_abhaengig") {
      return h("span", {
        class: "badge warn v4-ctx-pill",
        title: `${CONTEXT_LABELS[meta.context_mode] || "Package-dependent"}${meta.subpackage_tags && meta.subpackage_tags.length ? ` · Tags: ${meta.subpackage_tags.join(", ")}` : ""}`,
      }, "Package");
    }
    return null;
  }

  function bwsBadge(h, meta, { showScore = false } = {}) {
    const b = meta && meta.stage2_bws;
    if (!b || b.rank == null || b.n_bucket == null) return null;
    const label = bucketLabel(b.bucket);
    const ci = Array.isArray(b.bt_ci95) && b.bt_ci95.length === 2
      ? ` · 95% CI [${flex(b.bt_ci95[0], 1)}; ${flex(b.bt_ci95[1], 1)}]`
      : "";
    const rho = typeof b.split_half_spearman === "number"
      ? ` · Split-Half ρ = ${nf(b.split_half_spearman, 3)}`
      : "";
    const title = `Layer 2 slot BWS (${label}): rank ${nf(b.rank)} of ${nf(b.n_bucket)} · Anchored BT ${flex(b.anchored_score, 1)}${ci}${rho}. Model judgment from blinded four-card comparisons, not a tier.`;
    const text = showScore
      ? `${label} #${nf(b.rank)}/${nf(b.n_bucket)} (${flex(b.anchored_score, 1)})`
      : `Slot #${nf(b.rank)}/${nf(b.n_bucket)}`;
    return h("span", { class: "badge v4-bws-pill", title }, text);
  }

  // Primary URTEIL cell (H_hol, 5-point step, ±8 floor, NO second S-F tier letter!).
  function cellPrimary(h, card, field, figure, { compact = false } = {}) {
    const valid = Boolean(figure && StudioZahl.pruefe(figure).length === 0 && figure.klasse === "URTEIL");
    if (!valid) {
      return StudioZahl.zelle(h, null, "URTEIL", { class: "understanding understanding-v4" }, { kompakt: true });
    }
    const meta = field && field.karten ? field.karten[card.card_id] : null;
    const floor = spreadFloor(field);
    const tip = primaryTooltip(field, meta);
    const extras = [
      h("span", {
        class: "zahl-band typisch",
        title: `Minimum spread ±${nf(floor)} points (no measured per-card interval; interval remains null). ${tip}`,
      }, ` ±${nf(floor)}`),
    ];
    if (meta) {
      if (meta.G_hol_marke === "unscharf") {
        extras.push(h("span", { class: "badge warn v4-span-pill", title: `Rater spread of G_hol = ${flex(meta.G_hol_span, 0)} (≥ 15, uncertain)` }, "Uncertain"));
      }
      if (compact) {
        const rb = riskBadge(h, meta, { compact: true });
        if (rb) extras.push(rb);
        const cb = contextBadge(h, meta);
        if (cb) extras.push(cb);
        const bb = bwsBadge(h, meta);
        if (bb) extras.push(bb);
      }
      if (meta.context_mode === "land") {
        extras.push(h("span", { class: "badge laender-skala", title: "Lands were scored against land anchors on a separate scale." }, "Land scale"));
      } else if (meta.context_mode === "board_wipe") {
        extras.push(h("span", { class: "badge v4-wipe-pill", title: "Compare board wipes separately from spot removal and ramp." }, "Board wipes"));
      }
      if (meta.arbitration_decision === "keep_manual_flagged") {
        const fl = Array.isArray(meta.arbitration_flagged_raters) && meta.arbitration_flagged_raters.length
          ? ` (${meta.arbitration_flagged_raters.join(", ")})`
          : "";
        extras.push(h("span", {
          class: "badge warn v4-arb-pill",
          title: `Blind arbitration M2: 2 of 3 ratings flagged for rules errors${fl}; no automatic removal under rule 4. See the card details.`,
        }, "Arbitration: 2/3"));
      } else if (meta.n_claim_audit_flags > 0) {
        extras.push(h("span", {
          class: "badge warn v4-claim-pill",
          title: `${nf(meta.n_claim_audit_flags)} flags from the sample audit of 80 rules claims. See the card details.`,
        }, "Rules claim flag"));
      }
      if (meta.konsistenz_flag_gt12) {
        extras.push(h("span", {
          class: "badge dim v4-div-pill",
          title: `Deviation from preregistered formula G_ref (${flex(meta.G_ref, 2)}): Δ = ${deltaText(meta.konsistenz_delta)} (avoids G_ref’s double penalty; G_nodbl = ${flex(meta.G_nodbl, 2)}).`,
        }, `Δ${deltaText(meta.konsistenz_delta)}`));
      }
    }
    return StudioZahl.zelle(
      h,
      figure,
      "URTEIL",
      { class: "understanding understanding-v4", title: tip },
      { kompakt: true, zusatz: extras }
    );
  }

  function cellRisk(h, card, field) {
    const meta = field && field.karten ? field.karten[card.card_id] : null;
    if (!meta || typeof meta.N_risk !== "number") {
      return h("td", { class: "understanding-v4-risk" }, h("span", { class: "unknown" }, UNKNOWN));
    }
    return h("td", { class: "understanding-v4-risk" }, riskBadge(h, meta, { compact: false }));
  }

  function cellStage2(h, card, field) {
    const meta = field && field.karten ? field.karten[card.card_id] : null;
    if (!meta) return h("td", { class: "understanding-v4-s2" }, h("span", { class: "unknown" }, "–"));
    const items = [
      bwsBadge(h, meta, { showScore: true }),
      contextBadge(h, meta),
    ].filter(Boolean);
    if (!items.length) return h("td", { class: "understanding-v4-s2" }, h("span", { class: "unknown" }, "–"));
    return h("td", { class: "understanding-v4-s2" }, h("span", { class: "v4-s2-wrap" }, ...items));
  }

  // Non-sortable columns for tableColumns() (never in SORTS!).
  function columns(h, field, figureLookup, { compact = false } = {}) {
    if (!field || field.verfuegbar !== true) return [];
    const hTitle = `H_hol (0 to 100 in steps of 5): Exploratory calibration per owner approval on 2026-12-07. Minimum spread ±${nf(spreadFloor(field))}, noise threshold ${nf(noiseGatePoints(field))} points. Model judgment (class URTEIL), not sortable, not a tier, and not part of the Strength Index.`;
    const out = [
      {
        head: () => plainHead(h, NAME, "understanding understanding-v4", hTitle),
        cell: (card) => cellPrimary(h, card, field, figureLookup(card), { compact }),
      },
    ];
    if (!compact) {
      out.push(
        {
          head: () => plainHead(h, "Risk (N_risk)", "understanding-v4-risk", "Separate deck / table risk (0 to 100, class URTEIL). Not deducted twice in H_hol. Not sortable."),
          cell: (card) => cellRisk(h, card, field),
        },
        {
          head: () => plainHead(h, "Layer 2 (BWS / package)", "understanding-v4-s2", "PRePair BWS within roles (178 shortlisted cards in 12 slots), plus a conditional Clue / token context add-on (23 cards) that never replaces the standalone score. Not sortable."),
          cell: (card) => cellStage2(h, card, field),
        }
      );
    }
    return out;
  }

  // Collapsible banner above the table (#understanding-v4-hint), default collapsed per UX polish #2100.
  function hintBanner(h, field, mode, onModeChange, onOpenBwsTab) {
    if (!field) return [];
    if (field.verfuegbar !== true) {
      return [h("div", { id: "understanding-v4-hint", class: "hint" }, `${NAME} unavailable: ${unavailableReason(field.grund)}.`)];
    }
    const s2 = field.schicht2_status || {};
    const cls = field.klassen_zaehlung || {};
    const origin = field.herkunft || {};
    const floor = spreadFloor(field);
    const gate = noiseGatePoints(field);
    const rhoText = typeof s2.bws_mean_split_half_spearman === "number"
      ? ` (mean split-half ρ = ${nf(s2.bws_mean_split_half_spearman, 3)})`
      : "";
    const s2Short = [
      s2.bws_verfuegbar ? `${nf(s2.bws_n)} Slot BWS${rhoText}` : null,
      s2.context_addon_verfuegbar ? `${nf(s2.context_addon_n)} Clue / token context` : null,
    ].filter(Boolean).join(" · ");

    const modeSwitch = typeof onModeChange === "function"
      ? h("span", { class: "v4-mode-switch", role: "group", "aria-label": "Rubric version" },
          h("button", { type: "button", class: "chip small" + (mode === "v4" ? " on" : ""), "aria-pressed": String(mode === "v4"), onclick: () => onModeChange("v4") }, "v4.1 (active)"),
          h("button", { type: "button", class: "chip small" + (mode === "v2" ? " on" : ""), "aria-pressed": String(mode === "v2"), onclick: () => onModeChange("v2") }, "v2.1 (archive)"))
      : null;
    const bwsJump = s2.bws_verfuegbar && typeof onOpenBwsTab === "function"
      ? h("button", { type: "button", class: "chip small v4-open-bws", onclick: onOpenBwsTab }, "Open slot comparison (BWS) →")
      : null;

    return [h("details", { id: "understanding-v4-hint", class: "hint" },
      h("summary", {},
        h("b", {}, `${NAME}: `),
        `H_hol (steps of 5), ${nf(field.n_bewertet)} of ${nf(field.n_gesamt)} cards · minimum ±${nf(floor)} · Noise threshold ${nf(gate)} pts.`,
        s2Short ? ` · Layer 2: ${s2Short}` : "",
        " · Not a tier or rank · Method and archive"),
      h("div", { class: "understanding-hint-body" },
        h("p", { class: "v4-hint-line" },
          `Source: Rubric ${origin.version || "v4.1"} (${origin.rubric || UNKNOWN}) · Cohort: ${(field.kohorte || UNKNOWN).replace("(Annahme der Rater)", "(rater assumption)")} · Classes (n/N = ${nf(cls.N || field.n_bewertet)}): ${nf(cls.n_laender || 0)} lands, ${nf(cls.n_board_wipes || 0)} board wipes, ${nf(cls.n_paket_abhaengig || 0)} package-dependent.`),
        origin.kalibration_hinweis ? h("p", { class: "v4-hint-line" }, CALIBRATION_NOTE) : null,
        origin.panel_status ? h("p", { class: "v4-hint-line" }, PANEL_NOTE) : null,
        h("p", { class: "v4-hint-line" },
          `Spread: At least ±${nf(floor)} points. Differences under ${nf(gate)} points do not establish a reliable rank difference. Model judgment, not gameplay strength, a tier, or a rank; not part of the Strength Index; not validated against game outcomes.`),
        modeSwitch || bwsJump ? h("div", { class: "v4-hint-actions" }, modeSwitch, bwsJump) : null))];
  }

  function matchesFilter(card, meta, filterValue, inTargetDeck) {
    if (!filterValue) return true;
    if (!meta) return false;
    if (filterValue === "standalone") return meta.context_mode === "standalone";
    if (filterValue === "paket_abhaengig") return meta.context_mode === "paket_abhaengig";
    if (filterValue === "board_wipe") return meta.context_mode === "board_wipe";
    if (filterValue === "land") return meta.context_mode === "land";
    if (filterValue === "has_context_addon") return Boolean(meta.context_addon);
    if (filterValue === "has_bws") return Boolean(meta.stage2_bws);
    if (filterValue === "bws_bench") return Boolean(meta.stage2_bws) && !inTargetDeck;
    if (filterValue === "high_risk") return typeof meta.N_risk === "number" && meta.N_risk >= 50;
    if (filterValue === "divergent") return meta.konsistenz_flag_gt12 === true;
    if (filterValue === "flagged") return Boolean(meta.arbitration_decision) || (meta.n_claim_audit_flags || 0) > 0;
    return true;
  }

  function previewLine(h, card, field) {
    if (!field || field.verfuegbar !== true || !field.karten) return null;
    const meta = field.karten[card.card_id];
    if (!meta) return null;
    const parts = [
      `v4.1: H_hol ${flex(meta.H_hol, 0)} (±${nf(spreadFloor(field))})`,
      `Risk ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`,
    ];
    if (meta.stage2_bws && meta.stage2_bws.rank != null) {
      parts.push(`Slot #${nf(meta.stage2_bws.rank)}/${nf(meta.stage2_bws.n_bucket)} ${bucketLabel(meta.stage2_bws.bucket)}`);
    }
    if (meta.context_addon && typeof meta.context_addon.H_ctx_median === "number") {
      parts.push(`Clue package ${flex(meta.context_addon.H_ctx_median, 0)} (${deltaText(meta.context_addon.delta_H_ctx_vs_standalone || 0)})`);
    }
    return h("div", { class: "preview-tier preview-v4" }, parts.join(" · "));
  }

  function ciBar(h, anchored, ci) {
    const q2 = (v) => Math.max(0, Math.min(100, Math.round(v / 2) * 2));
    const val = Math.max(0, Math.min(100, Number(anchored) || 0));
    const lo = Array.isArray(ci) ? Math.max(0, Math.min(100, Number(ci[0]) || val)) : val;
    const hi = Array.isArray(ci) ? Math.max(lo, Math.min(100, Number(ci[1]) || val)) : val;
    const loStep = q2(lo);
    const wStep = Math.max(2, Math.min(100 - loStep, q2(hi - lo)));
    const valStep = q2(val);
    return h("span", {
      class: "bws-ci-bar",
      "aria-hidden": "true",
      title: `Anchored BT ${flex(val, 1)} · 95% CI [${flex(lo, 1)}; ${flex(hi, 1)}]`,
    },
      h("span", { class: `bws-ci-span bws-l-${loStep} bws-w-${wStep}` }),
      h("span", { class: `bws-ci-dot bws-l-${valStep}` }));
  }

  // Dedicated "Slot-Vergleich (BWS)" tab inside #pool-body.
  function stage2Panel(h, stage2, opts = {}) {
    const {
      subtab = "bws",
      bucket = "all",
      scope = "all",
      search = "",
      poolMap = new Map(),
      deckCards = new Map(),
      onSubtab = () => {},
      onBucket = () => {},
      onScope = () => {},
      onOpenCard = () => {},
      onRetry = null,
      renderActions = null,
    } = opts;
    const wrap = h("div", { id: "v4-stage2-panel", class: "v4-stage2-panel" });
    if (!stage2) {
      wrap.append(h("p", { class: "empty-note" }, "Loading Layer 2 analysis …"));
      return wrap;
    }
    if (stage2.anzeigen === false) {
      wrap.append(h("p", { class: "empty-note" }, unavailableReason(stage2.grund) || "Available only for Chulane."));
      return wrap;
    }
    if (stage2.verfuegbar !== true) {
      const msg = [`Layer 2 analysis unavailable: ${unavailableReason(stage2.grund || "No data")}.`];
      if (typeof onRetry === "function") {
        msg.push(" ", h("button", { type: "button", class: "chip small", onclick: () => onRetry() }, "Retry"));
      }
      wrap.append(h("p", { class: "empty-note" }, ...msg));
      return wrap;
    }

    const bws = stage2.bws || {};
    const ctx = stage2.context_addon || {};
    const q = String(search || "").trim().toLowerCase();
    const isInDeck = (row) => (row.card_id && deckCards.has(row.card_id)) || (!deckCards.size && row.in_active_deck === true);

    wrap.append(
      h("div", { class: "policy v4-stage2-policy" },
        h("b", {}, "Layer 2 model judgment (class URTEIL): "),
        "Not gameplay strength, not a tier, and not part of the Strength Index. ",
        stage2.isolation_hinweis ? ISOLATION_NOTE : "Model family independence is UNKNOWN; not validated against game outcomes."),
      h("div", { class: "v4-kpi-strip" },
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_buckets || 0)}`), h("span", { class: "v4-kpi-lbl" }, "Role buckets")),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_cards || 0)}`), h("span", { class: "v4-kpi-lbl" }, "Shortlisted cards")),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_tuples || 0)}`), h("span", { class: "v4-kpi-lbl" }, `Four-card sets (${nf(bws.n_passes || 0)} passes)`)),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_implied_pairs || 0)}`), h("span", { class: "v4-kpi-lbl" }, "Implied pairs")),
        h("div", { class: "v4-kpi" },
          h("span", { class: "v4-kpi-val" }, typeof bws.mean_split_half_spearman === "number" ? nf(bws.mean_split_half_spearman, 4) : UNKNOWN),
          h("span", { class: "v4-kpi-lbl" }, `Mean split-half ρ (n=${nf(bws.n_buckets_mit_split_half || 0)})`)),
        h("div", { class: "v4-kpi" },
          h("span", { class: "v4-kpi-val" }, `${nf(ctx.n_cards || 0)} × ${nf(ctx.n_passes || 0)}`),
          h("span", { class: "v4-kpi-lbl" }, "Clue-/Token-Kontext"))),
      h("div", { class: "v4-stage2-bar" },
        h("span", { class: "chips", role: "group", "aria-label": "Schicht-2-Ansicht" },
          h("button", { type: "button", class: "chip" + (subtab === "bws" ? " on" : ""), "aria-pressed": String(subtab === "bws"), onclick: () => onSubtab("bws") }, `Role BWS (${nf(bws.n_cards || 0)})`),
          h("button", { type: "button", class: "chip" + (subtab === "context" ? " on" : ""), "aria-pressed": String(subtab === "context"), onclick: () => onSubtab("context") }, `Clue / token context (${nf(ctx.n_cards || 0)})`)),
        h("span", { class: "chips", role: "group", "aria-label": "Deck filter" },
          ...[["all", "All"], ["bench", "Bench only (not in deck)"], ["deck", "In deck only"]].map(([key, label]) =>
            h("button", { type: "button", class: "chip" + (scope === key ? " on" : ""), "aria-pressed": String(scope === key), onclick: () => onScope(key) }, label))))
    );

    const matchScope = (row) => {
      if (q && !String(row.card || "").toLowerCase().includes(q)) return false;
      const ind = isInDeck(row);
      if (scope === "bench") return !ind;
      if (scope === "deck") return ind;
      return true;
    };

    const nameCell = (row) => {
      const poolCard = row.card_id ? poolMap.get(row.card_id) : null;
      if (poolCard) {
        return h("td", {
          class: "name",
          role: "button",
          tabindex: "0",
          onclick: () => onOpenCard(poolCard),
          onkeydown: (ev) => {
            if (ev && (ev.key === "Enter" || ev.key === " ")) {
              if (typeof ev.preventDefault === "function") ev.preventDefault();
              onOpenCard(poolCard);
            }
          },
        }, row.card);
      }
      return h("td", {}, row.card);
    };
    const actionCell = (row) => {
      const poolCard = row.card_id ? poolMap.get(row.card_id) : null;
      if (poolCard && typeof renderActions === "function") {
        return h("td", { class: "acts" }, ...renderActions(poolCard));
      }
      return h("td", {}, isInDeck(row) ? h("span", { class: "badge v4-in-deck" }, "In deck") : h("span", { class: "badge dim" }, "Bench"));
    };

    if (subtab === "context") {
      const rows = (ctx.cards || []).filter(matchScope);
      wrap.append(h("p", { class: "understanding-note" },
        "Conditional rating assuming the active Clue / artifact-token package (~15–18 slots) is in the deck. It never replaces the standalone model judgment H_hol."));
      if (!rows.length) {
        wrap.append(h("p", { class: "empty-note" }, "No context add-on cards match the current filter."));
        return wrap;
      }
      wrap.append(h("div", { class: "table-wrap v4-s2-table-wrap" },
        h("table", { class: "v4-s2-table", id: "v4-context-table" },
          h("thead", {}, h("tr", {},
            h("th", { scope: "col" }, "Card"),
            h("th", { scope: "col" }, "Deck / action"),
            h("th", { scope: "col", class: "num" }, "H_hol (Standalone)"),
            h("th", { scope: "col", class: "num" }, "H_ctx (with package)"),
            h("th", { scope: "col", class: "num" }, "ΔH"),
            h("th", { scope: "col" }, "Individual passes"),
            h("th", { scope: "col", class: "num" }, "Spread"),
            h("th", { scope: "col" }, "K3 → K3_ctx"),
            h("th", { scope: "col" }, "Package role"))),
          h("tbody", {}, rows.map((row) => {
            const d = Number(row.delta_H_ctx_vs_standalone || 0);
            const dCls = d >= 30 ? "badge v4-ctx-pill boost" : d >= 15 ? "badge v4-ctx-pill" : "badge dim";
            return h("tr", {},
              nameCell(row),
              actionCell(row),
              h("td", { class: "num" }, flex(row.H_hol_standalone, 0)),
              h("td", { class: "num" }, h("b", {}, flex(row.H_ctx_median, 0))),
              h("td", { class: "num" }, h("span", { class: dCls }, deltaText(d))),
              h("td", { class: "nowrap muted" }, Array.isArray(row.H_ctx_passes) ? row.H_ctx_passes.join(" / ") : UNKNOWN),
              h("td", { class: "num" }, nf(row.H_ctx_span || 0)),
              h("td", { class: "nowrap" }, `${deltaText(row.K3_standalone || 0)} → ${deltaText(row.K3_ctx_median || 0)}`),
              h("td", {}, h("span", { class: "badge" }, roleLabel(row.depends_on_package))));
          })))));
      return wrap;
    }

    // Default subtab: role-internal PRePair BWS across all 12 buckets
    const buckets = Array.isArray(bws.buckets) ? bws.buckets : [];
    wrap.append(h("div", { class: "chips v4-bucket-chips", role: "group", "aria-label": "Role bucket" },
      h("button", { type: "button", class: "chip" + (bucket === "all" ? " on" : ""), "aria-pressed": String(bucket === "all"), onclick: () => onBucket("all") }, `All ${nf(buckets.length)} slots`),
      ...buckets.map((b) => h("button", {
        type: "button",
        class: "chip" + (bucket === b.bucket ? " on" : ""),
        "aria-pressed": String(bucket === b.bucket),
        title: typeof b.split_half_spearman === "number" ? `Split-Half-Spearman ρ = ${nf(b.split_half_spearman, 4)} · ${nf(b.n_tuples)} sets` : `${nf(b.n_tuples)} sets`,
        onclick: () => onBucket(b.bucket),
      }, `${bucketLabel(b.bucket)} (${nf(b.n_cards)})`))));

    const shownBuckets = bucket === "all" ? buckets : buckets.filter((b) => b.bucket === bucket);
    let anyRows = false;
    for (const b of shownBuckets) {
      const rows = (b.cards || []).filter(matchScope);
      if (!rows.length) continue;
      anyRows = true;
      const rhoBadge = typeof b.split_half_spearman === "number"
        ? h("span", { class: "badge", title: "Split-half Spearman correlation between independent passes 1 and 2" }, `Split-Half ρ = ${nf(b.split_half_spearman, 3)}`)
        : h("span", { class: "badge dim" }, "Pair comparison (k = 2)");
      wrap.append(h("section", { class: "layer v4-bucket-section", "data-bucket": b.bucket },
        h("h3", {},
          bucketLabel(b.bucket),
          h("span", { class: "muted v4-bucket-meta" }, `${nf(rows.length)}/${nf(b.n_cards)} cards · ${nf(b.n_tuples)} sets · ${nf(b.n_implied_pairs)} pairs`),
          rhoBadge),
        h("div", { class: "table-wrap v4-s2-table-wrap" },
          h("table", { class: "v4-s2-table" },
            h("thead", {}, h("tr", {},
              h("th", { scope: "col", class: "num" }, "Rank"),
              h("th", { scope: "col" }, "Card"),
              h("th", { scope: "col" }, "Deck / action"),
              h("th", { scope: "col", class: "num", title: "Layer 1 standalone score (steps of 5)" }, "H_hol"),
              h("th", { scope: "col", class: "num", title: "Preregistered v4 reference formula" }, "G_ref"),
              h("th", { scope: "col", title: "Bradley–Terry MAP MLE (prior 0.25), anchored to the H_hol scale with a 95% bootstrap CI" }, "Anchored BT and 95% CI"),
              h("th", { scope: "col", class: "num", title: "(Best − Worst) / appearances" }, "BWS"),
              h("th", { scope: "col", class: "nowrap" }, "B / W / n"))),
            h("tbody", {}, rows.map((row) => {
              const ci = Array.isArray(row.bt_ci95) ? `[${flex(row.bt_ci95[0], 1)}; ${flex(row.bt_ci95[1], 1)}]` : UNKNOWN;
              const bwsVal = Number(row.bws_count_score || 0);
              return h("tr", { class: isInDeck(row) ? "v4-row-indeck" : "v4-row-bench" },
                h("td", { class: "num" }, `#${nf(row.slot_rank)}`),
                nameCell(row),
                actionCell(row),
                h("td", { class: "num" }, flex(row.H_hol, 0)),
                h("td", { class: "num muted" }, flex(row.G_ref, 2)),
                h("td", { class: "nowrap bws-bt-cell" }, h("b", {}, flex(row.bt_anchored, 1)), " ", ciBar(h, row.bt_anchored, row.bt_ci95), " ", h("span", { class: "muted rule" }, ci)),
                h("td", { class: "num nowrap" }, `${bwsVal > 0 ? "+" : ""}${nf(bwsVal, 2)}`),
                h("td", { class: "nowrap muted" }, `${nf(row.best || 0)} / ${nf(row.worst || 0)} / ${nf(row.appearances || 0)}`));
            }))))));
    }
    if (!anyRows) {
      wrap.append(h("p", { class: "empty-note" }, "No cards match the current slot and deck filters."));
    }
    return wrap;
  }

  return {
    NAME,
    ID_PREFIX,
    BUCKET_LABELS,
    PACKAGE_ROLE_LABELS,
    FILTER_OPTIONS,
    bucketLabel,
    roleLabel,
    cellPrimary,
    cellRisk,
    cellStage2,
    columns,
    hintBanner,
    matchesFilter,
    previewLine,
    stage2Panel,
  };
})();
if (typeof module !== "undefined") module.exports = StudioTierlisteV4;
