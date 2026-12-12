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
  const tierV4Copy = (en, de) => typeof StudioLocale === "undefined" || StudioLocale.language === "en" ? en : de;
  const NAME = tierV4Copy("Card Understanding v4.1 (Model Judgment)", "Kartenverständnis v4.1 (Modellurteil)");
  const ID_PREFIX = "kartenverstaendnis_v4:";
  const UNKNOWN = tierV4Copy("Unknown", "unbekannt");
  const DEFAULT_SPREAD_FLOOR = 8;
  const DEFAULT_NOISE_GATE = 10;

  const BUCKET_LABELS = {
    board_wipe: tierV4Copy("Board wipes", "Massenremoval"),
    bounce_engine: tierV4Copy("Bounce engines", "Bounce-Motor"),
    card_advantage: tierV4Copy("Card advantage", "Kartenvorteil"),
    counterspell: tierV4Copy("Counterspells", "Gegenzauber"),
    land_ramp: tierV4Copy("Land ramp", "Land-Ramp"),
    lands: tierV4Copy("Lands", "Länder"),
    mana_dork: tierV4Copy("Mana creatures", "Mana-Kreaturen"),
    mana_rock: tierV4Copy("Mana rocks", "Mana-Artefakte"),
    payoff_token: tierV4Copy("Tokens / payoffs", "Token / Payoff"),
    protection: tierV4Copy("Protection", "Schutz"),
    removal: tierV4Copy("Spot removal", "Einzelremoval"),
    utility_flex: tierV4Copy("Flex / utility", "Flex / Nützlichkeit"),
  };
  const PACKAGE_ROLE_LABELS = {
    core_enabler: tierV4Copy("Core enabler", "Kern-Enabler"),
    strong_payoff: tierV4Copy("Strong payoff", "Starker Payoff"),
    moderate_boost: tierV4Copy("Moderate boost", "Moderater Schub"),
    minimal_change: tierV4Copy("Minimal change", "Kaum Änderung"),
  };
  const RISK_SHORT = {
    niedrig: tierV4Copy("Low", "niedrig"),
    mittel: tierV4Copy("Medium", "mittel"),
    hoch: tierV4Copy("High", "hoch"),
    sehr_hoch: tierV4Copy("Very high", "sehr hoch"),
  };
  const CONTEXT_LABELS = {
    standalone: tierV4Copy("Standalone model judgment (without the package)", "Eigenständiges Modellurteil (ohne das Paket)"),
    paket_abhaengig: tierV4Copy("Package-dependent (rated without the package)", "Paketabhängig (ohne das Paket bewertet)"),
    board_wipe: tierV4Copy("Board wipes (compare separately)", "Massenentfernung (gesondert vergleichen)"),
    land: tierV4Copy("Lands (separate scale)", "Länder (eigene Skala)"),
  };
  const SPAN_LABELS = { scharf: tierV4Copy("narrow", "scharf"), mittel: tierV4Copy("moderate", "mittel"), unscharf: tierV4Copy("wide", "unscharf") };
  const CALIBRATION_NOTE = tierV4Copy("Exploratory calibration with owner approval on 2026-12-07. H_hol is the panel median of G_hol in 5-point steps. It avoids the double penalty (0.80 × negative K3 + 0.18 × N_risk); the preregistered G_ref and adjusted G_nodbl remain in the card details.", "Explorative Kalibrierung mit Owner-Freigabe vom 07.12.2026. H_hol ist der Panel-Median von G_hol in 5er-Schritten. Er vermeidet den doppelten Abzug (0,80 × negatives K3 + 0,18 × N_risk). Das präregistrierte G_ref und das angepasste G_nodbl bleiben in den Kartendetails.");
  const PANEL_NOTE = tierV4Copy("Three batch-separated raters: R1:1–58, R2:1–58, and R3:1–23 are family A. R3:24–58 and the retest (93/922) were declared a family change, but family independence remains UNKNOWN after comparison with pilot P-B R3 (MAD 3.01 vs. 6.35).", "Drei getrennt eingesetzte Rater: R1:1–58, R2:1–58 und R3:1–23 gehören zu Familie A. Für R3:24–58 und den Retest (93/922) wurde ein Familienwechsel angegeben. Die Familienunabhängigkeit bleibt nach dem Vergleich mit Pilot P-B R3 unbekannt (MAD 3,01 vs. 6,35).");
  const ISOLATION_NOTE = tierV4Copy("Blinded Layer 2 runs used separate temporary directories with instructions limiting file access, not an OS sandbox (0 schema errors, 0 score or reference leaks). Command use of zero was reported for 3/3 context passes and 16/24 BWS passes. The other 8/24 BWS passes wrote valid output before a quota pause; their command use is UNKNOWN. Model family independence is UNKNOWN; not validated against game outcomes.", "Verblindete Läufe der Schicht 2 nutzten getrennte temporäre Verzeichnisse mit Anweisungen zur Begrenzung des Dateizugriffs, keine Betriebssystem-Sandbox (0 Schemafehler, 0 Offenlegungen von Bewertungen oder Referenzen). Für 3/3 Kontext-Pässe und 16/24 BWS-Pässe wurden null Befehlsaufrufe gemeldet. Die übrigen 8/24 BWS-Pässe schrieben vor einer Kontingentpause gültige Ergebnisse; ihre Befehlsnutzung ist unbekannt. Die Unabhängigkeit der Modellfamilien ist unbekannt. Nicht gegen Spielergebnisse validiert.");
  function unavailableReason(reason) {
    if (!reason) return tierV4Copy("No reason supplied", "Keine Begründung angegeben");
    if (/gilt für Bracket 3/.test(reason)) return tierV4Copy("The rubric applies only to Bracket 3 (Upgraded)", "Die Rubrik gilt nur für Bracket 3 (Upgraded)");
    if (/nicht lesbar|Ungültig/.test(reason)) return tierV4Copy("The analysis dataset could not be read", "Der Analysedatensatz konnte nicht gelesen werden");
    if (/nicht gefunden|Keine .*Daten/.test(reason)) return tierV4Copy("No analysis data found", "Keine Analysedaten gefunden");
    if (/nur für Chulane/i.test(reason)) return tierV4Copy("Available only for Chulane", "Nur für Chulane verfügbar");
    return reason;
  }
  const FILTER_OPTIONS = [
    ["", tierV4Copy("v4.1 context: all", "v4.1-Kontext: alle")],
    ["standalone", "v4.1: Standalone"],
    ["paket_abhaengig", tierV4Copy("v4.1: Package-dependent", "v4.1: Sub-Paket-abhängig")],
    ["has_context_addon", tierV4Copy("v4.1: Clue / token add-on (23)", "v4.1: Clue-/Token-Add-on (23)")],
    ["has_bws", tierV4Copy("v4.1: Slot BWS shortlist (178)", "v4.1: Slot-BWS-Shortlist (178)")],
    ["bws_bench", tierV4Copy("v4.1: Slot BWS bench (not in deck)", "v4.1: Slot-BWS Bank (nicht im Deck)")],
    ["board_wipe", tierV4Copy("v4.1: Board wipes (separate)", "v4.1: Massenremoval (getrennt)")],
    ["land", tierV4Copy("v4.1: Land scale", "v4.1: Länder-Skala")],
    ["high_risk", tierV4Copy("v4.1: High risk (N_risk ≥ 50)", "v4.1: Risiko hoch (N_risk >= 50)")],
    ["divergent", tierV4Copy("v4.1: Divergence |H_hol − G_ref| > 12", "v4.1: Divergenz |H_hol − G_ref| > 12")],
    ["flagged", tierV4Copy("v4.1: Arbitration or rules claim flag", "v4.1: Schiedslauf / Claim-Hinweis")],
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
    if (!meta) return tierV4Copy("Overall H_hol judgment (0 to 100 in steps of 5; class URTEIL; not sortable).", "H_hol Gesamteinschätzung (0 bis 100, 5er-Schritt, Klasse URTEIL, nicht sortierbar).");
    const parts = [
      tierV4Copy(`H_hol ${flex(meta.H_hol, 1)} (steps of 5, spread ${flex(meta.G_hol_span, 1)}, ${(SPAN_LABELS[meta.G_hol_marke] || meta.G_hol_marke)})`, `H_hol ${flex(meta.H_hol, 1)} (5er-Schritte, Spanne ${flex(meta.G_hol_span, 1)}, ${(SPAN_LABELS[meta.G_hol_marke] || meta.G_hol_marke)})`),
      tierV4Copy(`Reference G_ref ${flex(meta.G_ref, 2)} · G_nodbl ${flex(meta.G_nodbl, 2)} · Δ ${flex(meta.konsistenz_delta, 2)}`, `Referenz G_ref ${flex(meta.G_ref, 2)} · G_nodbl ${flex(meta.G_nodbl, 2)} · Δ ${flex(meta.konsistenz_delta, 2)}`),
      tierV4Copy(`Separate risk: N_risk ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`, `Risiko separat: N_risk ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`),
      CONTEXT_LABELS[meta.context_mode] || meta.context_mode,
      tierV4Copy(`Noise threshold: Differences under ${nf(noiseGatePoints(field))} points do not establish a reliable rank difference`, `Rauschgate: Unterschiede unter ${nf(noiseGatePoints(field))} Punkten sind kein belastbarer Rangunterschied`),
      tierV4Copy("Family status R3:24–58 = UNKNOWN · Not gameplay strength or a tier; not validated against game outcomes", "Familienstatus R3:24-58 = UNKNOWN · keine Spielstärke, keine Stufe, nicht gegen Partien validiert"),
    ];
    return parts.join(" · ");
  }

  function riskBadge(h, meta, { compact = false } = {}) {
    if (!meta || typeof meta.N_risk !== "number") return null;
    const band = meta.n_risk_band || "niedrig";
    if (compact && band !== "hoch" && band !== "sehr_hoch") return null;
    const cls = band === "hoch" || band === "sehr_hoch" ? "badge warn v4-risk-pill" : "badge v4-risk-pill dim";
    const text = compact ? tierV4Copy(`Risk ${flex(meta.N_risk, 0)}`, `Risiko ${flex(meta.N_risk, 0)}`) : `${flex(meta.N_risk, 0)} · ${RISK_SHORT[band] || band}`;
    return h("span", {
      class: cls,
      title: tierV4Copy(`Separate deck / table risk N_risk = ${flex(meta.N_risk, 0)} (${RISK_SHORT[band] || band}); it is not deducted twice in H_hol.`, `Separates Deck- und Tischrisiko N_risk = ${flex(meta.N_risk, 0)} (${RISK_SHORT[band] || band}); es wird in H_hol nicht doppelt abgezogen.`),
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
        title: tierV4Copy(`Layer 2 context add-on (with Clue / token package, n=${nf(addon.n_passes || 0)} passes): H_ctx = ${flex(addon.H_ctx_median, 0)}${passes} (${deltaText(d)} vs. standalone ${flex(meta.H_hol, 0)}). Role: ${roleLabel(addon.depends_on_package)}. Does not replace the standalone score.`, `Schicht-2 Kontext-Add-on (mit Clue-/Token-Paket, n=${nf(addon.n_passes || 0)} Pässe): H_ctx = ${flex(addon.H_ctx_median, 0)}${passes} (${deltaText(d)} vs. Standalone ${flex(meta.H_hol, 0)}). Rolle: ${roleLabel(addon.depends_on_package)}. Überschreibt Standalone nicht.`),
      }, `Clue ${flex(addon.H_ctx_median, 0)} (${deltaText(d)})`);
    }
    if (meta.context_mode === "paket_abhaengig") {
      return h("span", {
        class: "badge warn v4-ctx-pill",
        title: `${CONTEXT_LABELS[meta.context_mode] || tierV4Copy("Package-dependent", "Paketabhängig")}${meta.subpackage_tags && meta.subpackage_tags.length ? tierV4Copy(` · Tags: ${meta.subpackage_tags.join(", ")}`, ` · Schlagworte: ${meta.subpackage_tags.join(", ")}`) : ""}`,
      }, tierV4Copy("Package", "Sub-Paket"));
    }
    return null;
  }

  function bwsBadge(h, meta, { showScore = false } = {}) {
    const b = meta && meta.stage2_bws;
    if (!b || b.rank == null || b.n_bucket == null) return null;
    const label = bucketLabel(b.bucket);
    const ci = Array.isArray(b.bt_ci95) && b.bt_ci95.length === 2
      ? tierV4Copy(` · 95% CI [${flex(b.bt_ci95[0], 1)}; ${flex(b.bt_ci95[1], 1)}]`, ` · 95%-KI [${flex(b.bt_ci95[0], 1)}; ${flex(b.bt_ci95[1], 1)}]`)
      : "";
    const rho = typeof b.split_half_spearman === "number"
      ? ` · Split-Half ρ = ${nf(b.split_half_spearman, 3)}`
      : "";
    const title = tierV4Copy(`Layer 2 slot BWS (${label}): rank ${nf(b.rank)} of ${nf(b.n_bucket)} · Anchored BT ${flex(b.anchored_score, 1)}${ci}${rho}. Model judgment from blinded four-card comparisons, not a tier.`, `Schicht-2 Slot-BWS (${label}): Platz ${nf(b.rank)} von ${nf(b.n_bucket)} · BT-Anker ${flex(b.anchored_score, 1)}${ci}${rho}. Modellurteil aus blinden 4er-Vergleichen, keine Stufe.`);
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
        title: tierV4Copy(`Minimum spread ±${nf(floor)} points (no measured per-card interval; interval remains null). ${tip}`, `Mindeststreuung ±${nf(floor)} Punkte (kein gemessenes Intervall je Karte; intervall bleibt null). ${tip}`),
      }, ` ±${nf(floor)}`),
    ];
    if (meta) {
      if (meta.G_hol_marke === "unscharf") {
        extras.push(h("span", { class: "badge warn v4-span-pill", title: tierV4Copy(`Rater spread of G_hol = ${flex(meta.G_hol_span, 0)} (≥ 15, uncertain)`, `Rater-Spanne von G_hol = ${flex(meta.G_hol_span, 0)} (>= 15, unscharf)`) }, tierV4Copy("Uncertain", "unscharf")));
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
        extras.push(h("span", { class: "badge laender-skala", title: tierV4Copy("Lands were scored against land anchors on a separate scale.", "Länder wurden gegen eigene Länder-Anker auf einer eigenen Skala bewertet.") }, tierV4Copy("Land scale", "Länder-Skala")));
      } else if (meta.context_mode === "board_wipe") {
        extras.push(h("span", { class: "badge v4-wipe-pill", title: tierV4Copy("Compare board wipes separately from spot removal and ramp.", "Massenremoval (Board Wipe): getrennt von Einzelremoval/Ramp vergleichen.") }, tierV4Copy("Board wipes", "Massenremoval")));
      }
      if (meta.arbitration_decision === "keep_manual_flagged") {
        const fl = Array.isArray(meta.arbitration_flagged_raters) && meta.arbitration_flagged_raters.length
          ? ` (${meta.arbitration_flagged_raters.join(", ")})`
          : "";
        extras.push(h("span", {
          class: "badge warn v4-arb-pill",
          title: tierV4Copy(`Blind arbitration M2: 2 of 3 ratings flagged for rules errors${fl}; no automatic removal under rule 4. See the card details.`, `Blinder Schiedslauf M2: 2/3 Ratings mit Regelfehler markiert${fl}; keine automatische Streichung nach Regel 4. Details im Kartenfenster.`),
        }, tierV4Copy("Arbitration: 2/3", "Schiedslauf 2/3")));
      } else if (meta.n_claim_audit_flags > 0) {
        extras.push(h("span", {
          class: "badge warn v4-claim-pill",
          title: tierV4Copy(`${nf(meta.n_claim_audit_flags)} flags from the sample audit of 80 rules claims. See the card details.`, `${nf(meta.n_claim_audit_flags)} Hinweis(e) aus dem 80-Claim-Stichprobenaudit. Details im Kartenfenster.`),
        }, tierV4Copy("Rules claim flag", "Claim-Hinweis")));
      }
      if (meta.konsistenz_flag_gt12) {
        extras.push(h("span", {
          class: "badge dim v4-div-pill",
          title: tierV4Copy(`Deviation from preregistered formula G_ref (${flex(meta.G_ref, 2)}): Δ = ${deltaText(meta.konsistenz_delta)} (avoids G_ref’s double penalty; G_nodbl = ${flex(meta.G_nodbl, 2)}).`, `Abweichung zur präregistrierten Formel G_ref (${flex(meta.G_ref, 2)}): Δ = ${deltaText(meta.konsistenz_delta)} (Doppelbestrafung in G_ref vermieden; G_nodbl = ${flex(meta.G_nodbl, 2)}).`),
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
    const hTitle = tierV4Copy(`H_hol (0 to 100 in steps of 5): Exploratory calibration per owner approval on 2026-12-07. Minimum spread ±${nf(spreadFloor(field))}, noise threshold ${nf(noiseGatePoints(field))} points. Model judgment (class URTEIL), not sortable, not a tier, and not part of the Strength Index.`, `H_hol (0 bis 100, 5er-Schritt): explorative Kalibrationsentscheidung per Owner-Go 2026-12-07. Mindeststreuung ±${nf(spreadFloor(field))}, Rauschgate ${nf(noiseGatePoints(field))} Punkte. Modellurteil (Klasse URTEIL), nicht sortierbar, keine Stufe, nicht Teil des Stärke-Index.`);
    const out = [
      {
        head: () => plainHead(h, NAME, "understanding understanding-v4", hTitle),
        cell: (card) => cellPrimary(h, card, field, figureLookup(card), { compact }),
      },
    ];
    if (!compact) {
      out.push(
        {
          head: () => plainHead(h, tierV4Copy("Risk (N_risk)", "Risiko (N_risk)"), "understanding-v4-risk", tierV4Copy("Separate deck / table risk (0 to 100, class URTEIL). Not deducted twice in H_hol. Not sortable.", "Separates Deck-/Tisch-Risiko (0 bis 100, Klasse URTEIL). Wird in H_hol nicht doppelt abgezogen; nicht sortierbar.")),
          cell: (card) => cellRisk(h, card, field),
        },
        {
          head: () => plainHead(h, tierV4Copy("Layer 2 (BWS / package)", "Schicht 2 (BWS / Paket)"), "understanding-v4-s2", tierV4Copy("PRePair BWS within roles (178 shortlisted cards in 12 slots), plus a conditional Clue / token context add-on (23 cards) that never replaces the standalone score. Not sortable.", "Rollen-internes PRePair-BWS (178 Shortlist-Karten in 12 Slots) und bedingtes Clue-/Token-Kontext-Add-on (23 Karten, überschreibt Standalone nie). Nicht sortierbar.")),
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
      return [h("div", { id: "understanding-v4-hint", class: "hint" }, tierV4Copy(`${NAME} unavailable: ${unavailableReason(field.grund)}.`, `${NAME} nicht verfügbar: ${unavailableReason(field.grund)}.`))];
    }
    const s2 = field.schicht2_status || {};
    const cls = field.klassen_zaehlung || {};
    const origin = field.herkunft || {};
    const cohort = field.kohorte || UNKNOWN;
    const cohortEnglish = cohort.replace(/\b(\d+) Spieler\b/, "$1 players")
      .replace("(Annahme der Rater)", "(raters' assumption)");
    const floor = spreadFloor(field);
    const gate = noiseGatePoints(field);
    const rhoText = typeof s2.bws_mean_split_half_spearman === "number"
      ? tierV4Copy(` (mean split-half ρ = ${nf(s2.bws_mean_split_half_spearman, 3)})`, ` (mittl. Split-Half ρ = ${nf(s2.bws_mean_split_half_spearman, 3)})`)
      : "";
    const s2Short = [
      s2.bws_verfuegbar ? tierV4Copy(`${nf(s2.bws_n)} Slot BWS${rhoText}`, `${nf(s2.bws_n)} Slot-BWS${rhoText}`) : null,
      s2.context_addon_verfuegbar ? tierV4Copy(`${nf(s2.context_addon_n)} Clue / token context`, `${nf(s2.context_addon_n)} Clue-/Token-Kontext`) : null,
    ].filter(Boolean).join(" · ");

    const modeSwitch = typeof onModeChange === "function"
      ? h("span", { class: "v4-mode-switch", role: "group", "aria-label": tierV4Copy("Rubric version", "Rubrik-Version") },
          h("button", { type: "button", class: "chip small" + (mode === "v4" ? " on" : ""), "aria-pressed": String(mode === "v4"), onclick: () => onModeChange("v4") }, tierV4Copy("v4.1 (active)", "v4.1 (aktiv)")),
          h("button", { type: "button", class: "chip small" + (mode === "v2" ? " on" : ""), "aria-pressed": String(mode === "v2"), onclick: () => onModeChange("v2") }, tierV4Copy("v2.1 (archive)", "v2.1 (Archiv)")))
      : null;
    const bwsJump = s2.bws_verfuegbar && typeof onOpenBwsTab === "function"
      ? h("button", { type: "button", class: "chip small v4-open-bws", onclick: onOpenBwsTab }, tierV4Copy("Open slot comparison (BWS) →", "Slot-Vergleich (BWS) öffnen →"))
      : null;

    return [h("details", { id: "understanding-v4-hint", class: "hint" },
      h("summary", {},
        h("b", {}, `${NAME}: `),
        tierV4Copy(`H_hol (steps of 5), ${nf(field.n_bewertet)} of ${nf(field.n_gesamt)} cards · minimum ±${nf(floor)} · Noise threshold ${nf(gate)} pts.`, `H_hol (5er-Schritt), ${nf(field.n_bewertet)} von ${nf(field.n_gesamt)} Karten · mind. ±${nf(floor)} · Rauschgate ${nf(gate)} Pkt.`),
        s2Short ? tierV4Copy(` · Layer 2: ${s2Short}`, ` · Schicht 2: ${s2Short}`) : "",
        tierV4Copy(" · Not a tier or rank · Method and archive", " · keine Stufe, kein Rang · Methodik & Archiv")),
      h("div", { class: "understanding-hint-body" },
        h("p", { class: "v4-hint-line" },
          tierV4Copy(`Source: Rubric ${origin.version || "v4.1"} (${origin.rubric || UNKNOWN}) · Cohort: ${cohortEnglish} · Classes (n/N = ${nf(cls.N || field.n_bewertet)}): ${nf(cls.n_laender || 0)} lands, ${nf(cls.n_board_wipes || 0)} board wipes, ${nf(cls.n_paket_abhaengig || 0)} package-dependent.`, `Quelle: Rubrik ${origin.version || "v4.1"} (${origin.rubric || UNKNOWN}) · Kohorte: ${cohort} · Klassen (n/N = ${nf(cls.N || field.n_bewertet)}): ${nf(cls.n_laender || 0)} Länder, ${nf(cls.n_board_wipes || 0)} Massenentfernungen, ${nf(cls.n_paket_abhaengig || 0)} paketabhängig.`)),
        origin.kalibration_hinweis ? h("p", { class: "v4-hint-line" }, CALIBRATION_NOTE) : null,
        origin.panel_status ? h("p", { class: "v4-hint-line" }, PANEL_NOTE) : null,
        h("p", { class: "v4-hint-line" },
          tierV4Copy(`Spread: At least ±${nf(floor)} points. Differences under ${nf(gate)} points do not establish a reliable rank difference. Model judgment, not gameplay strength, a tier, or a rank; not part of the Strength Index; not validated against game outcomes.`, `Streuung: mindestens ±${nf(floor)} Punkte. Unterschiede unter ${nf(gate)} Punkten belegen keinen belastbaren Rangunterschied. Modellurteil, keine Spielstärke, Stufe oder Rang. Kein Teil des Stärke-Index und nicht gegen Spielergebnisse validiert.`)),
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
      tierV4Copy(`Risk ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`, `Risiko ${flex(meta.N_risk, 0)} (${RISK_SHORT[meta.n_risk_band] || meta.n_risk_band})`),
    ];
    if (meta.stage2_bws && meta.stage2_bws.rank != null) {
      parts.push(tierV4Copy(`Slot #${nf(meta.stage2_bws.rank)}/${nf(meta.stage2_bws.n_bucket)} ${bucketLabel(meta.stage2_bws.bucket)}`, `Slot Nr. ${nf(meta.stage2_bws.rank)}/${nf(meta.stage2_bws.n_bucket)} ${bucketLabel(meta.stage2_bws.bucket)}`));
    }
    if (meta.context_addon && typeof meta.context_addon.H_ctx_median === "number") {
      parts.push(tierV4Copy(`Clue package ${flex(meta.context_addon.H_ctx_median, 0)} (${deltaText(meta.context_addon.delta_H_ctx_vs_standalone || 0)})`, `Clue-Paket ${flex(meta.context_addon.H_ctx_median, 0)} (${deltaText(meta.context_addon.delta_H_ctx_vs_standalone || 0)})`));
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
      title: tierV4Copy(`Anchored BT ${flex(val, 1)} · 95% CI [${flex(lo, 1)}; ${flex(hi, 1)}]`, `BT-Anker ${flex(val, 1)} · 95%-KI [${flex(lo, 1)}; ${flex(hi, 1)}]`),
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
      wrap.append(h("p", { class: "empty-note" }, tierV4Copy("Loading Layer 2 analysis …", "Schicht-2-Auswertung wird geladen …")));
      return wrap;
    }
    if (stage2.anzeigen === false) {
      wrap.append(h("p", { class: "empty-note" }, unavailableReason(stage2.grund) || tierV4Copy("Available only for Chulane.", "Nur für Chulane verfügbar.")));
      return wrap;
    }
    if (stage2.verfuegbar !== true) {
      const msg = [tierV4Copy(`Layer 2 analysis unavailable: ${unavailableReason(stage2.grund || tierV4Copy("No data", "Keine Daten"))}.`, `Schicht-2-Analyse nicht verfügbar: ${unavailableReason(stage2.grund || "Keine Daten")}.`)];
      if (typeof onRetry === "function") {
        msg.push(" ", h("button", { type: "button", class: "chip small", onclick: () => onRetry() }, tierV4Copy("Retry", "Erneut laden")));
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
        h("b", {}, tierV4Copy("Layer 2 model judgment (class URTEIL): ", "Schicht-2-Modellurteil (Klasse URTEIL): ")),
        tierV4Copy("Not gameplay strength, not a tier, and not part of the Strength Index. ", "Keine Spielstärke, keine Stufe, kein Teil des Stärke-Index. "),
        stage2.isolation_hinweis ? ISOLATION_NOTE : tierV4Copy("Model family independence is UNKNOWN; not validated against game outcomes.", "Die Unabhängigkeit der Modellfamilien ist unbekannt. Nicht gegen Spielergebnisse validiert.")),
      h("div", { class: "v4-kpi-strip" },
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_buckets || 0)}`), h("span", { class: "v4-kpi-lbl" }, tierV4Copy("Role buckets", "Rollen-Buckets"))),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_cards || 0)}`), h("span", { class: "v4-kpi-lbl" }, tierV4Copy("Shortlisted cards", "Shortlist-Karten"))),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_tuples || 0)}`), h("span", { class: "v4-kpi-lbl" }, tierV4Copy(`Four-card sets (${nf(bws.n_passes || 0)} passes)`, `4er-Tupel (${nf(bws.n_passes || 0)} Pässe)`))),
        h("div", { class: "v4-kpi" }, h("span", { class: "v4-kpi-val" }, `${nf(bws.n_implied_pairs || 0)}`), h("span", { class: "v4-kpi-lbl" }, tierV4Copy("Implied pairs", "Implizite Paare"))),
        h("div", { class: "v4-kpi" },
          h("span", { class: "v4-kpi-val" }, typeof bws.mean_split_half_spearman === "number" ? nf(bws.mean_split_half_spearman, 4) : UNKNOWN),
          h("span", { class: "v4-kpi-lbl" }, tierV4Copy(`Mean split-half ρ (n=${nf(bws.n_buckets_mit_split_half || 0)})`, `Mittl. Split-Half ρ (n=${nf(bws.n_buckets_mit_split_half || 0)})`))),
        h("div", { class: "v4-kpi" },
          h("span", { class: "v4-kpi-val" }, `${nf(ctx.n_cards || 0)} × ${nf(ctx.n_passes || 0)}`),
          h("span", { class: "v4-kpi-lbl" }, tierV4Copy("Clue / token context", "Clue-/Token-Kontext")))),
      h("div", { class: "v4-stage2-bar" },
        h("span", { class: "chips", role: "group", "aria-label": tierV4Copy("Layer 2 view", "Schicht-2-Ansicht") },
          h("button", { type: "button", class: "chip" + (subtab === "bws" ? " on" : ""), "aria-pressed": String(subtab === "bws"), onclick: () => onSubtab("bws") }, tierV4Copy(`Role BWS (${nf(bws.n_cards || 0)})`, `Rollen-BWS (${nf(bws.n_cards || 0)})`)),
          h("button", { type: "button", class: "chip" + (subtab === "context" ? " on" : ""), "aria-pressed": String(subtab === "context"), onclick: () => onSubtab("context") }, tierV4Copy(`Clue / token context (${nf(ctx.n_cards || 0)})`, `Clue-/Token-Kontext (${nf(ctx.n_cards || 0)})`))),
        h("span", { class: "chips", role: "group", "aria-label": tierV4Copy("Deck filter", "Deck-Filter") },
          ...[["all", tierV4Copy("All", "Alle")], ["bench", tierV4Copy("Bench only (not in deck)", "Nur Bank (nicht im Deck)")], ["deck", tierV4Copy("In deck only", "Nur im Deck")]].map(([key, label]) =>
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
      return h("td", {}, isInDeck(row) ? h("span", { class: "badge v4-in-deck" }, tierV4Copy("In deck", "im Deck")) : h("span", { class: "badge dim" }, tierV4Copy("Bench", "Bank")));
    };

    if (subtab === "context") {
      const rows = (ctx.cards || []).filter(matchScope);
      wrap.append(h("p", { class: "understanding-note" },
        tierV4Copy("Conditional rating assuming the active Clue / artifact-token package (~15–18 slots) is in the deck. It never replaces the standalone model judgment H_hol.", "Bedingte Bewertung unter der Annahme, dass das aktive Clue-/Artifact-Token-Subpaket (~15–18 Slots) im Deck gespielt wird. Überschreibt das Standalone-Modellurteil H_hol niemals.")));
      if (!rows.length) {
        wrap.append(h("p", { class: "empty-note" }, tierV4Copy("No context add-on cards match the current filter.", "Keine Karte des Kontext-Add-ons entspricht dem aktuellen Filter.")));
        return wrap;
      }
      wrap.append(h("div", { class: "table-wrap v4-s2-table-wrap" },
        h("table", { class: "v4-s2-table", id: "v4-context-table" },
          h("thead", {}, h("tr", {},
            h("th", { scope: "col" }, tierV4Copy("Card", "Karte")),
            h("th", { scope: "col" }, tierV4Copy("Deck / action", "Deck / Aktion")),
            h("th", { scope: "col", class: "num" }, "H_hol (Standalone)"),
            h("th", { scope: "col", class: "num" }, tierV4Copy("H_ctx (with package)", "H_ctx (mit Paket)")),
            h("th", { scope: "col", class: "num" }, "ΔH"),
            h("th", { scope: "col" }, tierV4Copy("Individual passes", "Einzelpässe")),
            h("th", { scope: "col", class: "num" }, tierV4Copy("Spread", "Spanne")),
            h("th", { scope: "col" }, "K3 → K3_ctx"),
            h("th", { scope: "col" }, tierV4Copy("Package role", "Paket-Rolle")))),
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
    wrap.append(h("div", { class: "chips v4-bucket-chips", role: "group", "aria-label": tierV4Copy("Role bucket", "Rollen-Bucket") },
      h("button", { type: "button", class: "chip" + (bucket === "all" ? " on" : ""), "aria-pressed": String(bucket === "all"), onclick: () => onBucket("all") }, tierV4Copy(`All ${nf(buckets.length)} slots`, `Alle ${nf(buckets.length)} Slots`)),
      ...buckets.map((b) => h("button", {
        type: "button",
        class: "chip" + (bucket === b.bucket ? " on" : ""),
        "aria-pressed": String(bucket === b.bucket),
        title: typeof b.split_half_spearman === "number" ? tierV4Copy(`Split-Half-Spearman ρ = ${nf(b.split_half_spearman, 4)} · ${nf(b.n_tuples)} sets`, `Split-Half-Spearman ρ = ${nf(b.split_half_spearman, 4)} · ${nf(b.n_tuples)} Tupel`) : tierV4Copy(`${nf(b.n_tuples)} sets`, `${nf(b.n_tuples)} Tupel`),
        onclick: () => onBucket(b.bucket),
      }, `${bucketLabel(b.bucket)} (${nf(b.n_cards)})`))));

    const shownBuckets = bucket === "all" ? buckets : buckets.filter((b) => b.bucket === bucket);
    let anyRows = false;
    for (const b of shownBuckets) {
      const rows = (b.cards || []).filter(matchScope);
      if (!rows.length) continue;
      anyRows = true;
      const rhoBadge = typeof b.split_half_spearman === "number"
        ? h("span", { class: "badge", title: tierV4Copy("Split-half Spearman correlation between independent passes 1 and 2", "Split-Half-Spearman-Korrelation zwischen den unabhängigen Pässen 1 und 2") }, `Split-Half ρ = ${nf(b.split_half_spearman, 3)}`)
        : h("span", { class: "badge dim" }, tierV4Copy("Pair comparison (k = 2)", "Paarvergleich (k = 2)"));
      wrap.append(h("section", { class: "layer v4-bucket-section", "data-bucket": b.bucket },
        h("h3", {},
          bucketLabel(b.bucket),
          h("span", { class: "muted v4-bucket-meta" }, tierV4Copy(`${nf(rows.length)}/${nf(b.n_cards)} cards · ${nf(b.n_tuples)} sets · ${nf(b.n_implied_pairs)} pairs`, `${nf(rows.length)}/${nf(b.n_cards)} Karten · ${nf(b.n_tuples)} Tupel · ${nf(b.n_implied_pairs)} Paare`)),
          rhoBadge),
        h("div", { class: "table-wrap v4-s2-table-wrap" },
          h("table", { class: "v4-s2-table" },
            h("thead", {}, h("tr", {},
              h("th", { scope: "col", class: "num" }, tierV4Copy("Rank", "Rang")),
              h("th", { scope: "col" }, tierV4Copy("Card", "Karte")),
              h("th", { scope: "col" }, tierV4Copy("Deck / action", "Deck / Aktion")),
              h("th", { scope: "col", class: "num", title: tierV4Copy("Layer 1 standalone score (steps of 5)", "Eigenständige Bewertung der Schicht 1 (5er-Schritte)") }, "H_hol"),
              h("th", { scope: "col", class: "num", title: tierV4Copy("Preregistered v4 reference formula", "Präregistrierte v4-Referenzformel") }, "G_ref"),
              h("th", { scope: "col", title: tierV4Copy("Bradley–Terry MAP MLE (prior 0.25), anchored to the H_hol scale with a 95% bootstrap CI", "Bradley–Terry MAP MLE (Prior 0,25), an der H_hol-Skala verankert, mit 95%-Bootstrap-Konfidenzintervall") }, tierV4Copy("Anchored BT and 95% CI", "Verankerter BT und 95%-KI")),
              h("th", { scope: "col", class: "num", title: tierV4Copy("(Best − Worst) / appearances", "(Beste Wahl − schlechteste Wahl) / Vorkommen") }, "BWS"),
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
      wrap.append(h("p", { class: "empty-note" }, tierV4Copy("No cards match the current slot and deck filters.", "Keine Karte entspricht dem aktuellen Slot-/Deck-Filter.")));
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
