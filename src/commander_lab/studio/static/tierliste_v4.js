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
  const NAME = "Kartenverständnis v4.1 (Modellurteil)";
  const ID_PREFIX = "kartenverstaendnis_v4:";
  const UNKNOWN = "unbekannt";
  const DEFAULT_SPREAD_FLOOR = 8;
  const DEFAULT_NOISE_GATE = 10;

  const BUCKET_LABELS = {
    board_wipe: "Massenremoval",
    bounce_engine: "Bounce-Motor",
    card_advantage: "Kartenvorteil",
    counterspell: "Gegenzauber",
    land_ramp: "Land-Ramp",
    lands: "Länder",
    mana_dork: "Mana-Kreaturen",
    mana_rock: "Mana-Artefakte",
    payoff_token: "Token / Payoff",
    protection: "Schutz",
    removal: "Einzelremoval",
    utility_flex: "Flex / Nützlichkeit",
  };
  const PACKAGE_ROLE_LABELS = {
    core_enabler: "Kern-Enabler",
    strong_payoff: "Starker Payoff",
    moderate_boost: "Moderater Schub",
    minimal_change: "Kaum Änderung",
  };
  const RISK_SHORT = {
    niedrig: "niedrig",
    mittel: "mittel",
    hoch: "hoch",
    sehr_hoch: "sehr hoch",
  };
  const FILTER_OPTIONS = [
    ["", "v4.1-Kontext: alle"],
    ["standalone", "v4.1: Standalone"],
    ["paket_abhaengig", "v4.1: Sub-Paket-abhängig"],
    ["has_context_addon", "v4.1: Clue-/Token-Add-on (23)"],
    ["has_bws", "v4.1: Slot-BWS-Shortlist (178)"],
    ["bws_bench", "v4.1: Slot-BWS Bank (nicht im Deck)"],
    ["board_wipe", "v4.1: Massenremoval (getrennt)"],
    ["land", "v4.1: Länder-Skala"],
    ["high_risk", "v4.1: Risiko hoch (N_risk >= 50)"],
    ["divergent", "v4.1: Divergenz |H_hol − G_ref| > 12"],
    ["flagged", "v4.1: Schiedslauf / Claim-Hinweis"],
  ];

  const nf = (v, d = 0) => (typeof StudioUI !== "undefined" ? StudioUI.num(v, d) : String(v));
  const flex = (v, d = 1) => (typeof StudioUI !== "undefined" ? StudioUI.numFlex(v, d) : String(v));
  const bucketLabel = (key, labels) => (labels && labels[key]) || BUCKET_LABELS[key] || key;
  const roleLabel = (key, labels) => (labels && labels[key]) || PACKAGE_ROLE_LABELS[key] || key;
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
    if (!meta) return "H_hol Gesamteinschätzung (0 bis 100, 5er-Schritt, Klasse URTEIL, nicht sortierbar).";
    const parts = [
      `H_hol ${flex(meta.H_hol, 1)} (5er-Schritt, Spanne ${flex(meta.G_hol_span, 1)}, ${meta.G_hol_marke})`,
      `Referenz G_ref ${flex(meta.G_ref, 2)} · G_nodbl ${flex(meta.G_nodbl, 2)} · Δ ${flex(meta.konsistenz_delta, 2)}`,
      `Risiko separat: N_risk ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`,
      meta.context_text || meta.context_mode,
      `Rauschgate: Unterschiede unter ${nf(noiseGatePoints(field))} Punkten sind kein belastbarer Rangunterschied`,
      "Familienstatus R3:24-58 = UNKNOWN · keine Spielstärke, keine Stufe, nicht gegen Partien validiert",
    ];
    return parts.join(" · ");
  }

  function riskBadge(h, meta, { compact = false } = {}) {
    if (!meta || typeof meta.N_risk !== "number") return null;
    const band = meta.n_risk_band || "niedrig";
    if (compact && band !== "hoch" && band !== "sehr_hoch") return null;
    const cls = band === "hoch" || band === "sehr_hoch" ? "badge warn v4-risk-pill" : "badge v4-risk-pill dim";
    const text = compact ? `Risiko ${flex(meta.N_risk, 0)}` : `${flex(meta.N_risk, 0)} · ${RISK_SHORT[band] || band}`;
    return h("span", {
      class: cls,
      title: `Separates Deck-/Tisch-Risiko N_risk = ${flex(meta.N_risk, 0)} (${meta.n_risk_text || band}); wird in H_hol nicht doppelt abgezogen.`,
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
        title: `Schicht-2 Kontext-Add-on (mit Clue-/Token-Paket, n=${nf(addon.n_passes || 0)} Pässe): H_ctx = ${flex(addon.H_ctx_median, 0)}${passes} (${deltaText(d)} vs. Standalone ${flex(meta.H_hol, 0)}). Rolle: ${roleLabel(addon.depends_on_package)}. Überschreibt Standalone nicht.`,
      }, `Clue ${flex(addon.H_ctx_median, 0)} (${deltaText(d)})`);
    }
    if (meta.context_mode === "paket_abhaengig") {
      return h("span", {
        class: "badge warn v4-ctx-pill",
        title: `${meta.context_text || "Sub-Paket-abhängig"}${meta.subpackage_tags && meta.subpackage_tags.length ? ` · Tags: ${meta.subpackage_tags.join(", ")}` : ""}`,
      }, "Sub-Paket");
    }
    return null;
  }

  function bwsBadge(h, meta, bucketLabels, { showScore = false } = {}) {
    const b = meta && meta.stage2_bws;
    if (!b || b.rank == null || b.n_bucket == null) return null;
    const label = bucketLabel(b.bucket, bucketLabels);
    const ci = Array.isArray(b.bt_ci95) && b.bt_ci95.length === 2
      ? ` · 95%-KI [${flex(b.bt_ci95[0], 1)}; ${flex(b.bt_ci95[1], 1)}]`
      : "";
    const rho = typeof b.split_half_spearman === "number"
      ? ` · Split-Half ρ = ${nf(b.split_half_spearman, 3)}`
      : "";
    const title = `Schicht-2 Slot-BWS (${label}): Platz ${nf(b.rank)} von ${nf(b.n_bucket)} · BT-Anker ${flex(b.anchored_score, 1)}${ci}${rho}. Modellurteil aus blinden 4er-Vergleichen, keine Stufe.`;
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
    const labels = field && field.schicht2_status ? field.schicht2_status.bucket_labels : null;
    const floor = spreadFloor(field);
    const tip = primaryTooltip(field, meta);
    const extras = [
      h("span", {
        class: "zahl-band typisch",
        title: `Mindeststreuung ±${nf(floor)} Punkte (kein gemessenes Intervall je Karte; intervall bleibt null). ${tip}`,
      }, ` ±${nf(floor)}`),
    ];
    if (meta) {
      if (meta.G_hol_marke === "unscharf") {
        extras.push(h("span", { class: "badge warn v4-span-pill", title: `Rater-Spanne von G_hol = ${flex(meta.G_hol_span, 0)} (>= 15, unscharf)` }, "unscharf"));
      }
      if (compact) {
        const rb = riskBadge(h, meta, { compact: true });
        if (rb) extras.push(rb);
        const cb = contextBadge(h, meta);
        if (cb) extras.push(cb);
        const bb = bwsBadge(h, meta, labels, { showScore: false });
        if (bb) extras.push(bb);
      }
      if (meta.context_mode === "land") {
        extras.push(h("span", { class: "badge laender-skala", title: "Länder wurden gegen eigene Länder-Anker auf einer eigenen Skala bewertet." }, "Länder-Skala"));
      } else if (meta.context_mode === "board_wipe") {
        extras.push(h("span", { class: "badge v4-wipe-pill", title: "Massenremoval (Board Wipe): getrennt von Einzelremoval/Ramp vergleichen." }, "Massenremoval"));
      }
      if (meta.arbitration_decision === "keep_manual_flagged") {
        const fl = Array.isArray(meta.arbitration_flagged_raters) && meta.arbitration_flagged_raters.length
          ? ` (${meta.arbitration_flagged_raters.join(", ")})`
          : "";
        extras.push(h("span", {
          class: "badge warn v4-arb-pill",
          title: `Blinder Schiedslauf M2: 2/3 Ratings mit Regelfehler markiert${fl}; keine automatische Streichung nach Regel 4. Details im Kartenfenster.`,
        }, "Schiedslauf 2/3"));
      } else if (meta.n_claim_audit_flags > 0) {
        extras.push(h("span", {
          class: "badge warn v4-claim-pill",
          title: `${nf(meta.n_claim_audit_flags)} Hinweis(e) aus dem 80-Claim-Stichprobenaudit. Details im Kartenfenster.`,
        }, "Claim-Hinweis"));
      }
      if (meta.konsistenz_flag_gt12) {
        extras.push(h("span", {
          class: "badge dim v4-div-pill",
          title: `Abweichung zur präregistrierten Formel G_ref (${flex(meta.G_ref, 2)}): Δ = ${deltaText(meta.konsistenz_delta)} (Doppelbestrafung in G_ref vermieden; G_nodbl = ${flex(meta.G_nodbl, 2)}).`,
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
    const labels = field && field.schicht2_status ? field.schicht2_status.bucket_labels : null;
    if (!meta) return h("td", { class: "understanding-v4-s2" }, h("span", { class: "unknown" }, "–"));
    const items = [
      bwsBadge(h, meta, labels, { showScore: true }),
      contextBadge(h, meta),
    ].filter(Boolean);
    if (!items.length) return h("td", { class: "understanding-v4-s2" }, h("span", { class: "unknown" }, "–"));
    return h("td", { class: "understanding-v4-s2" }, h("span", { class: "v4-s2-wrap" }, ...items));
  }

  // Non-sortable columns for tableColumns() (never in SORTS!).
  function columns(h, field, figureLookup, { compact = false } = {}) {
    if (!field || field.verfuegbar !== true) return [];
    const hTitle = `H_hol (0 bis 100, 5er-Schritt): explorative Kalibrationsentscheidung per Owner-Go 2026-12-07. Mindeststreuung ±${nf(spreadFloor(field))}, Rauschgate ${nf(noiseGatePoints(field))} Punkte. Modellurteil (Klasse URTEIL), nicht sortierbar, keine Stufe, nicht Teil des Stärke-Index.`;
    const out = [
      {
        head: () => plainHead(h, NAME, "understanding understanding-v4", hTitle),
        cell: (card) => cellPrimary(h, card, field, figureLookup(card), { compact }),
      },
    ];
    if (!compact) {
      out.push(
        {
          head: () => plainHead(h, "Risiko (N_risk)", "understanding-v4-risk", "Separates Deck-/Tisch-Risiko (0 bis 100, Klasse URTEIL). Wird in H_hol nicht doppelt abgezogen; nicht sortierbar."),
          cell: (card) => cellRisk(h, card, field),
        },
        {
          head: () => plainHead(h, "Schicht 2 (BWS / Paket)", "understanding-v4-s2", "Rollen-internes PRePair-BWS (178 Shortlist-Karten in 12 Slots) und bedingtes Clue-/Token-Kontext-Add-on (23 Karten, überschreibt Standalone nie). Nicht sortierbar."),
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
      return [h("div", { id: "understanding-v4-hint", class: "hint" }, `${NAME} nicht verfügbar: ${field.grund || "kein Grund geliefert"}.`)];
    }
    const s2 = field.schicht2_status || {};
    const cls = field.klassen_zaehlung || {};
    const origin = field.herkunft || {};
    const floor = spreadFloor(field);
    const gate = noiseGatePoints(field);
    const rhoText = typeof s2.bws_mean_split_half_spearman === "number"
      ? ` (mittl. Split-Half ρ = ${nf(s2.bws_mean_split_half_spearman, 3)})`
      : "";
    const s2Short = [
      s2.bws_verfuegbar ? `${nf(s2.bws_n)} Slot-BWS${rhoText}` : null,
      s2.context_addon_verfuegbar ? `${nf(s2.context_addon_n)} Clue-/Token-Kontext` : null,
    ].filter(Boolean).join(" · ");

    const modeSwitch = typeof onModeChange === "function"
      ? h("span", { class: "v4-mode-switch", role: "group", "aria-label": "Rubrik-Version" },
          h("button", { type: "button", class: "chip small" + (mode === "v4" ? " on" : ""), "aria-pressed": String(mode === "v4"), onclick: () => onModeChange("v4") }, "v4.1 (aktiv)"),
          h("button", { type: "button", class: "chip small" + (mode === "v2" ? " on" : ""), "aria-pressed": String(mode === "v2"), onclick: () => onModeChange("v2") }, "v2.1 (Archiv)"))
      : null;
    const bwsJump = s2.bws_verfuegbar && typeof onOpenBwsTab === "function"
      ? h("button", { type: "button", class: "chip small v4-open-bws", onclick: onOpenBwsTab }, "Slot-Vergleich (BWS) öffnen →")
      : null;

    return [h("details", { id: "understanding-v4-hint", class: "hint" },
      h("summary", {},
        h("b", {}, `${NAME}: `),
        `H_hol (5er-Schritt), ${nf(field.n_bewertet)} von ${nf(field.n_gesamt)} Karten · mind. ±${nf(floor)} · Rauschgate ${nf(gate)} Pkt.`,
        s2Short ? ` · Schicht 2: ${s2Short}` : "",
        " · keine Stufe, kein Rang · Methodik & Archiv"),
      h("div", { class: "understanding-hint-body" },
        h("p", { class: "v4-hint-line" },
          `Quelle: Rubrik ${origin.version || "v4.1"} (${origin.rubric || UNKNOWN}) · Kohorte: ${field.kohorte || UNKNOWN} · Klassen (n/N = ${nf(cls.N || field.n_bewertet)}): ${nf(cls.n_laender || 0)} Länder, ${nf(cls.n_board_wipes || 0)} Massenremoval, ${nf(cls.n_paket_abhaengig || 0)} Sub-Paket-abhängig.`),
        origin.kalibration_hinweis ? h("p", { class: "v4-hint-line" }, origin.kalibration_hinweis) : null,
        origin.panel_status ? h("p", { class: "v4-hint-line" }, origin.panel_status) : null,
        h("p", { class: "v4-hint-line" },
          `Streuung: ${(field.streuung && field.streuung.text) || `mindestens ±${nf(floor)} Punkte`}. ${(field.rauschgate && field.rauschgate.text) || `Unterschiede unter ${nf(gate)} Punkten sind kein belastbarer Rangunterschied`}. ${field.hinweis || "Modellurteil, keine Spielstärke"}; nicht gegen Spielergebnisse validiert.`),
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
    const labels = field.schicht2_status ? field.schicht2_status.bucket_labels : null;
    const parts = [
      `v4.1: H_hol ${flex(meta.H_hol, 0)} (±${nf(spreadFloor(field))})`,
      `Risiko ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`,
    ];
    if (meta.stage2_bws && meta.stage2_bws.rank != null) {
      parts.push(`Slot #${nf(meta.stage2_bws.rank)}/${nf(meta.stage2_bws.n_bucket)} ${bucketLabel(meta.stage2_bws.bucket, labels)}`);
    }
    if (meta.context_addon && typeof meta.context_addon.H_ctx_median === "number") {
      parts.push(`Clue-Paket ${flex(meta.context_addon.H_ctx_median, 0)} (${deltaText(meta.context_addon.delta_H_ctx_vs_standalone || 0)})`);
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
      title: `BT-Anker ${flex(val, 1)} · 95%-KI [${flex(lo, 1)}; ${flex(hi, 1)}]`,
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
      deckCards = null,
      onSubtab = () => {},
      onBucket = () => {},
      onScope = () => {},
      onOpenCard = () => {},
      onRetry = null,
      renderActions = null,
    } = opts;
    const wrap = h("div", { id: "v4-stage2-panel", class: "v4-stage2-panel" });
    if (!stage2) {
      wrap.append(h("p", { class: "empty-note" }, "Schicht-2-Auswertung wird geladen …"));
      return wrap;
    }
    if (stage2.anzeigen === false) {
      wrap.append(h("p", { class: "empty-note" }, stage2.grund || "Nur für Chulane verfügbar."));
      return wrap;
    }
    if (stage2.verfuegbar !== true) {
      const msg = [`Schicht-2-Auswertung nicht verfügbar: ${stage2.grund || "keine Daten"}.`];
      if (typeof onRetry === "function") {
        msg.push(" ", h("button", { type: "button", class: "chip small", onclick: () => onRetry() }, "Erneut laden"));
      }
      wrap.append(h("p", { class: "empty-note" }, ...msg));
      return wrap;
    }

    const bws = stage2.bws || {};
    const ctx = stage2.context_addon || {};
    const q = String(search || "").trim().toLowerCase();
    const isInDeck = (row) => deckCards === null
      ? row.in_active_deck === true
      : Boolean(row.card_id && deckCards.has(row.card_id));

    wrap.append(
      h("div", { class: "policy v4-stage2-policy" },
        h("b", {}, "Schicht-2-Modellurteil (Klasse URTEIL): "),
        "Keine Spielstärke, keine Stufe, kein Teil des Stärke-Index. ",
        stage2.isolation_hinweis || "Familien-Unabhängigkeit UNKNOWN; nicht gegen Partien validiert."),
      h("div", { class: "v4-kpi-strip" },
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_buckets || 0)}`), h("span", { class: "v4-kpi-lbl" }, "Rollen-Buckets")),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_cards || 0)}`), h("span", { class: "v4-kpi-lbl" }, "Shortlist-Karten")),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_tuples || 0)}`), h("span", { class: "v4-kpi-lbl" }, `4er-Tupel (${nf(bws.n_passes || 0)} Pässe)`)),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_implied_pairs || 0)}`), h("span", { class: "v4-kpi-lbl" }, "Implizite Paare")),
        h("div", { class: "v4-kpi" },
          h("span", { class: "v4-kpi-val" }, typeof bws.mean_split_half_spearman === "number" ? nf(bws.mean_split_half_spearman, 4) : UNKNOWN),
          h("span", { class: "v4-kpi-lbl" }, `Mittl. Split-Half ρ (n=${nf(bws.n_buckets_mit_split_half || 0)})`)),
        h("div", { class: "v4-kpi" },
          h("span", { class: "v4-kpi-val" }, `${nf(ctx.n_cards || 0)} × ${nf(ctx.n_passes || 0)}`),
          h("span", { class: "v4-kpi-lbl" }, "Clue-/Token-Kontext"))),
      h("div", { class: "v4-stage2-bar" },
        h("span", { class: "chips", role: "group", "aria-label": "Schicht-2-Ansicht" },
          h("button", { type: "button", class: "chip" + (subtab === "bws" ? " on" : ""), "aria-pressed": String(subtab === "bws"), onclick: () => onSubtab("bws") }, `Rollen-BWS (${nf(bws.n_cards || 0)})`),
          h("button", { type: "button", class: "chip" + (subtab === "context" ? " on" : ""), "aria-pressed": String(subtab === "context"), onclick: () => onSubtab("context") }, `Clue-/Token-Kontext (${nf(ctx.n_cards || 0)})`)),
        h("span", { class: "chips", role: "group", "aria-label": "Deck-Filter" },
          ...[["all", "Alle"], ["bench", "Nur Bank (nicht im Deck)"], ["deck", "Nur im Deck"]].map(([key, label]) =>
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
      return h("td", {}, isInDeck(row) ? h("span", { class: "badge v4-in-deck" }, "im Deck") : h("span", { class: "badge dim" }, "Bank"));
    };

    if (subtab === "context") {
      const rows = (ctx.cards || []).filter(matchScope);
      wrap.append(h("p", { class: "understanding-note" },
        "Bedingte Bewertung unter der Annahme, dass das aktive Clue-/Artifact-Token-Subpaket (~15–18 Slots) im Deck gespielt wird. Überschreibt das Standalone-Modellurteil H_hol niemals."));
      if (!rows.length) {
        wrap.append(h("p", { class: "empty-note" }, "Keine Karte des Kontext-Add-ons entspricht dem aktuellen Filter."));
        return wrap;
      }
      wrap.append(h("div", { class: "table-wrap v4-s2-table-wrap" },
        h("table", { class: "v4-s2-table", id: "v4-context-table" },
          h("thead", {}, h("tr", {},
            h("th", { scope: "col" }, "Karte"),
            h("th", { scope: "col" }, "Deck / Aktion"),
            h("th", { scope: "col", class: "num" }, "H_hol (Standalone)"),
            h("th", { scope: "col", class: "num" }, "H_ctx (mit Paket)"),
            h("th", { scope: "col", class: "num" }, "ΔH"),
            h("th", { scope: "col" }, "Einzelpässe"),
            h("th", { scope: "col", class: "num" }, "Spanne"),
            h("th", { scope: "col" }, "K3 → K3_ctx"),
            h("th", { scope: "col" }, "Paket-Rolle"))),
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
              h("td", {}, h("span", { class: "badge" }, row.depends_label || roleLabel(row.depends_on_package))));
          })))));
      return wrap;
    }

    // Default subtab: role-internal PRePair BWS across all 12 buckets
    const buckets = Array.isArray(bws.buckets) ? bws.buckets : [];
    wrap.append(h("div", { class: "chips v4-bucket-chips", role: "group", "aria-label": "Rollen-Bucket" },
      h("button", { type: "button", class: "chip" + (bucket === "all" ? " on" : ""), "aria-pressed": String(bucket === "all"), onclick: () => onBucket("all") }, `Alle ${nf(buckets.length)} Slots`),
      ...buckets.map((b) => h("button", {
        type: "button",
        class: "chip" + (bucket === b.bucket ? " on" : ""),
        "aria-pressed": String(bucket === b.bucket),
        title: typeof b.split_half_spearman === "number" ? `Split-Half-Spearman ρ = ${nf(b.split_half_spearman, 4)} · ${nf(b.n_tuples)} Tupel` : `${nf(b.n_tuples)} Tupel`,
        onclick: () => onBucket(b.bucket),
      }, `${b.label || bucketLabel(b.bucket)} (${nf(b.n_cards)})`))));

    const shownBuckets = bucket === "all" ? buckets : buckets.filter((b) => b.bucket === bucket);
    let anyRows = false;
    for (const b of shownBuckets) {
      const rows = (b.cards || []).filter(matchScope);
      if (!rows.length) continue;
      anyRows = true;
      const rhoBadge = typeof b.split_half_spearman === "number"
        ? h("span", { class: "badge", title: "Split-Half-Spearman-Korrelation zwischen unabhängigem Pass 1 und Pass 2" }, `Split-Half ρ = ${nf(b.split_half_spearman, 3)}`)
        : h("span", { class: "badge dim" }, "Paarvergleich (k = 2)");
      wrap.append(h("section", { class: "layer v4-bucket-section", "data-bucket": b.bucket },
        h("h3", {},
          b.label || bucketLabel(b.bucket),
          h("span", { class: "muted v4-bucket-meta" }, `${nf(rows.length)}/${nf(b.n_cards)} Karten · ${nf(b.n_tuples)} Tupel · ${nf(b.n_implied_pairs)} Paare`),
          rhoBadge),
        h("div", { class: "table-wrap v4-s2-table-wrap" },
          h("table", { class: "v4-s2-table" },
            h("thead", {}, h("tr", {},
              h("th", { scope: "col", class: "num" }, "Platz"),
              h("th", { scope: "col" }, "Karte"),
              h("th", { scope: "col" }, "Deck / Aktion"),
              h("th", { scope: "col", class: "num", title: "Schicht-1 Standalone-Wert (5er-Schritt)" }, "H_hol"),
              h("th", { scope: "col", class: "num", title: "Präregistrierte v4-Referenzformel" }, "G_ref"),
              h("th", { scope: "col", title: "Bradley-Terry MAP MLE (prior 0,25), verankert an H_hol-Skala mit 95%-Bootstrap-KI" }, "BT-Anker & 95%-KI"),
              h("th", { scope: "col", class: "num", title: "(Best − Worst) / Erscheinungen" }, "BWS"),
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
      wrap.append(h("p", { class: "empty-note" }, "Keine Karte entspricht dem aktuellen Slot-/Deck-Filter."));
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
