"use strict";
// "Kartenverständnis (Modellurteil)" in the card window (WP-6, T2; tier list and deck builder): the single ratings of
// one card from GET /api/cards/{id}/understanding. All seven criteria E, F, T, R, K, D, H as number contracts of class
// URTEIL (zahl.js), the rater's note per criterion, reason, rules claims, the audit doubt, the land scale, the spread
// of one rating and the coverage n of N per criterion. H is the mean of the two ratings (Owner decision E19) with both
// raw values and their run; the other six criteria, notes, reason and claims are from the first run. A card the data set does not list shows "unbekannt" for every
// criterion, never 0. For every commander but the data set's the server says anzeigen: false and nothing is shown
// (no TAM, no other commander). A model judgement from the rules text: no strength in play, no tier, no rank.
const StudioKartenverstaendnis = (() => {
  const english = () => typeof StudioUI !== "undefined" && (StudioUI.workspacePageEnglish?.() ?? StudioUI.workspaceEnglish?.()) === true;
  const t = (en, de) => (english() ? en : de);
  const workspace = render => typeof StudioUI !== "undefined" && StudioUI.withWorkspacePresentation
    ? StudioUI.withWorkspacePresentation(render) : render();
  const title = () => t("Card understanding (model judgment)", NAME);
  const titleV4 = () => t("Card understanding v4.1 (model judgment)", "Kartenverständnis v4.1 (Modellurteil)");
  const unknown = () => t("unknown", UNKNOWN);
  const modelJudgment = () => t("Model judgment", "Modellurteil");
  const NAME = "Kartenverständnis (Modellurteil)";
  const inWorkspace = (render) => typeof StudioUI !== "undefined" && StudioUI.withWorkspacePresentation
    ? StudioUI.withWorkspacePresentation(render) : render();
  const UNKNOWN = "unbekannt";
  const CONFIDENCE = { high: "hoch", medium: "mittel", low: "niedrig" };
  const CONFIDENCE_EN = { high: "high", medium: "medium", low: "low" };
  // fallback wording when an older answer carries no heading or note of its own
  const CLAIMS_HEADING = "Regelclaims des Raters (Modellurteil, keine Regelaussage; Regelautorität XMage/CR)";
  const CLAIMS_NOTE = "Zitate nicht einzeln geprüft";
  const num = (value) => (typeof StudioUI !== "undefined" ? StudioUI.num(value, 0) : String(value));
  // a score unrounded (the mean of two ratings is a multiple of 2,5): 42,5 and 40
  const score = (value) => (typeof StudioUI !== "undefined" ? StudioUI.numFlex(value, 1) : String(value));
  const RUN_SHORT = { mittel: "Mittel aus 2 Bewertungen", nur_erstbewertung: "1 Bewertung, nur erste", nur_lauf_1: "nur Lauf 1" };
  const RUN_SHORT_EN = { mittel: "Mean of 2 ratings", nur_erstbewertung: "1 rating, first run only", nur_lauf_1: "Run 1 only" };
  const DEVIATION_LABEL = "Bewertungen weichen stark ab";

  // Translate only renderer-owned labels. Rater prose, audit evidence and source citations stay
  // in the original language, and the number contracts / server payloads remain unchanged.
  const CRITERIA_EN = {
    E: "Efficiency", F: "Fit with Chulane", T: "Table impact (three opponents)",
    R: "Reliability", K: "Engine and combo potential", D: "Deck costs and risk (100 = no risk)",
    H: "Overall score",
    K1: "Core impact in the slot and at a four-player table (0–100)",
    K2: "Mana efficiency and timing (0–100)", K3: "Fit with Chulane (−40 to +40)",
    K4: "Reliability and castability (0–100)", K5: "Floor without the commander / flexibility (0–100)",
    N_risk: "Deck and table risk / drawback (0–100, separate)",
  };
  const ZONE_EN = {
    S: "Zone S (90–100, core / essential)", A: "Zone A (75–89, strong staple)",
    B: "Zone B (60–74, good flex slot)", C: "Zone C (45–59, borderline / cut line)",
    D: "Zone D (25–44, weak / niche)", F: "Zone F (0–24, below cut line / anti-synergy)",
  };
  const RISK_EN = {
    niedrig: "Low risk (0–20)", mittel: "Medium risk (25–45)",
    hoch: "High risk (50–65)", sehr_hoch: "Very high risk (70–100)",
  };
  const MARK_EN = { scharf: "Tight (spread < 10)", mittel: "Moderate (spread 10–14)", unscharf: "Wide (spread ≥ 15)" };
  const CONTEXT_EN = {
    standalone: "Standalone model judgment (without the package)",
    paket_abhaengig: "Package-dependent (rated without the package)",
    board_wipe: "Board wipe (compare separately)", land: "Land (separate scale)",
  };
  const BKT_EN = {
    board_wipe: "Board wipe", bounce_engine: "Bounce engine", card_advantage: "Card advantage",
    counterspell: "Counterspell", land_ramp: "Land ramp", lands: "Lands", mana_dork: "Mana creatures",
    mana_rock: "Mana rocks", payoff_token: "Tokens / payoff", protection: "Protection",
    removal: "Single-target removal", utility_flex: "Flex / utility",
  };
  const ROLE_EN = {
    core_enabler: "Core enabler", strong_payoff: "Strong payoff",
    moderate_boost: "Moderate boost", minimal_change: "Minimal change",
  };
  const ARBITRATION_EN = { keep: "Kept", keep_manual_flagged: "Kept with a manual flag" };
  const AUDIT_EN = { falsch: "Audit D: rules claim is incorrect", "unscharf formuliert": "Audit D: rules claim is imprecisely worded" };
  const METADATA_EN = new Map([
    ["Zeilen des Datensatzes (mit Wert / gesamt)", "Dataset rows (with a value / total)"],
    ["Zeilen des v4.1-Datensatzes (mit Wert / gesamt)", "v4.1 dataset rows (with a value / total)"],
    ["Mindestwert der Streuung eines Einzelwerts, kein gemessenes Intervall je Karte", "Minimum spread of a single rating; not a measured per-card interval"],
    ["Mindestwert der Einzelstreuung (intervall bleibt null)", "Minimum spread of a single rating (interval is unknown)"],
  ]);
  const mapped = (map, key, fallback) => (Object.hasOwn(map, key) ? map[key] : fallback);
  const englishLabel = (map, key, fallback) => (english() ? mapped(map, key, fallback) : fallback);
  const criterionName = (entry) => englishLabel(CRITERIA_EN, entry.kriterium, entry.name);
  const metaLabel = (label) => (english() ? (METADATA_EN.get(label) ?? label) : label);
  const confidence = (key) => mapped(t(CONFIDENCE_EN, CONFIDENCE), key, key);

  function unavailableReason(reason) {
    if (!reason) return t("no reason provided", "kein Grund geliefert");
    if (!english()) return reason;
    if (/^Datensatz Kartenverständnis(?: v4\.1)? nicht lesbar:/.test(reason)) return "the rating dataset could not be read";
    if (/^Gepoolte Werte nicht lesbar:/.test(reason)) return "the pooled ratings could not be read";
    if (/^gepoolter Wert passt nicht zum Datensatz/.test(reason)) return "the pooled rating does not match the dataset";
    if (/^Rating-Audit nicht lesbar:/.test(reason) || reason === "Audit-Datei nicht gefunden") return "the rating audit could not be read";
    if (reason === "kein gepoolter Wert für diese Karte") return "this card has no pooled rating";
    if (reason === "keine gültige zweite Bewertung") return "no valid second rating";
    return reason;
  }

  function loadError(error) {
    if (typeof StudioUI === "undefined") return String(error);
    return english() ? unavailableReason(StudioUI.englishError(error)) : StudioUI.germanError(error);
  }

  const claimHeading = (detail) => t("Rater's rules claims (model judgment, not a ruling; XMage and the Comprehensive Rules are authoritative)", detail.regelclaims_titel || CLAIMS_HEADING);
  const claimNote = (detail) => detail.regelclaims_hinweis || t("Quotes have not been individually verified", CLAIMS_NOTE);
  const auditLabel = (finding) => englishLabel(AUDIT_EN, finding.urteil, finding.kurz);
  const cohortLabel = (cohort) => (english() && typeof cohort === "string" ? cohort.replace(/ \(Annahme der Rater\)$/, " (raters' assumption)") : cohort);

  function notice(detail, v4 = false) {
    if (!detail.hinweis) return t("Model judgment, not in-game strength.", "Modellurteil, keine Spielstärke.");
    if (!english()) return `${detail.hinweis}.`;
    const known = v4
      ? /^Modellurteil aus dem Regeltext \(Rubrik v4\.1\), keine Spielstärke; nicht sortierbar, kein Teil des Stärke-Index, [^;]+; nicht gegen Spielergebnisse validiert$/.test(detail.hinweis)
      : detail.hinweis === "Modellurteil aus dem Regeltext, keine Spielstärke; keine Stufe, kein Rang, nicht Teil des Stärke-Index; nicht gegen Spielergebnisse validiert";
    if (!known) return `${detail.hinweis}.`;
    return v4
      ? "Model judgment based on rules text (rubric v4.1), not in-game strength. Not sortable, not part of the Strength Index, and based only on rules text, not usage or simulation. Not validated against game results."
      : "Model judgment based on rules text, not in-game strength. No tier or rank, not part of the Strength Index, and not validated against game results.";
  }

  function reviewerLabel(finding) {
    if (!english()) return finding.kurz || "Prüfer-Modell-Zweifel";
    if (finding.art === "Begründung faktisch falsch") return "Reviewer model: reasoning contains a factual error";
    if (finding.unter_rauschgate === true) return "Reviewer model: span within the noise threshold (Run 1 H)";
    if (finding.art === "H zu hoch") return "Reviewer model: H is too high (Run 1)";
    if (finding.art === "H zu niedrig") return "Reviewer model: H is too low (Run 1)";
    return finding.kurz || "Reviewer model finding (Run 1)";
  }

  // The shown H and how it comes about (Owner decision E19): the number of ratings, both raw values with their run and
  // n/N per run, the deviation mark at |ΔH| >= 15, and that only H is averaged. "unbekannt" never reads as 0.
  function ratingNodes(h, ratings) {
    if (!ratings) return [h("p", { class: "understanding-ratings unknown" }, t("Number of ratings for H: unknown.", "Zahl der Bewertungen von H: unbekannt."))];
    const card = ratings.karte;
    const runs = Array.isArray(ratings.laeufe) ? ratings.laeufe : [];
    const nN = (run) => `n/N ${run && Number.isInteger(run.n) ? num(run.n) : unknown()} / ${run && Number.isInteger(run.N) ? num(run.N) : unknown()}`;
    const out = [];
    if (card) {
      out.push(h("p", { class: "understanding-ratings" }, h("b", {}, `${t("H shown", "H angezeigt")}: ${score(card.wert)}`), ` · ${mapped(t(RUN_SHORT_EN, RUN_SHORT), card.art, card.kurz)}`, card.grund ? ` (${unavailableReason(card.grund)})` : ""));
      const second = card.h_r2 === null || card.h_r2 === undefined ? (card.art === "nur_lauf_1" ? `${unknown()} (${t("not loaded", "nicht gelesen")})` : `${t("missing", "fehlt")} (${unavailableReason(card.grund || "keine gültige zweite Bewertung")})`) : score(card.h_r2);
      out.push(h("ul", { class: "understanding-runs" },
        h("li", { "data-lauf": "F1" }, `${t("Run 1 (F1)", (runs[0] && runs[0].lauf) || "Lauf 1 (F1)")}: H ${score(card.h_f1)} · ${nN(runs[0])}`),
        h("li", { "data-lauf": "R2" }, `${t("Run 2 (R2)", (runs[1] && runs[1].lauf) || "Lauf 2 (R2)")}: H ${second} · ${nN(runs[1])}${card.quelle_r2 ? ` · ${t("Source", "Quelle")} ${card.quelle_r2}` : ""}`)));
      if (card.abweichung === true && typeof card.h_r2 === "number") {
        out.push(h("p", { class: "bewertungen-abweichung-detail" },
          h("span", { class: "badge warn bewertungen-abweichung" }, `${t("Ratings differ substantially", DEVIATION_LABEL)} (Δ ${score(Math.abs(card.h_r2 - card.h_f1))})`),
          t(` Run 1 (F1): ${score(card.h_f1)}; Run 2 (R2): ${score(card.h_r2)}.`, ` ${card.marke || ""}`)));
      }
    }
    if (ratings.verfuegbar !== true) out.push(h("p", { class: "muted" }, t(`Mean of two ratings unavailable: ${unavailableReason(ratings.grund)}. Showing H from Run 1 (F1).`, `Mittel der zwei Bewertungen nicht verfügbar: ${unavailableReason(ratings.grund)}; gezeigt wird H aus Lauf 1 (F1).`)));
    out.push(h("p", { class: "understanding-note ratings-note" }, [ratings.text, ratings.andere_kriterien, ratings.standardfehler_hinweis].filter(Boolean).join(". ") + (ratings.quelle ? `. ${t("Source", "Quelle")}: ${ratings.quelle}.` : ".")));
    return out;
  }

  function coverageText(entry) {
    return entry && Number.isInteger(entry.n) && Number.isInteger(entry.N) ? `${num(entry.n)} / ${num(entry.N)}` : unknown();
  }

  function spreadNodes(h, spread, gate) {
    if (!spread) return [h("p", { class: "understanding-spread" }, t("Spread: unknown.", "Streuung: unbekannt."))];
    return [
      h("p", { class: "understanding-spread" }, `${t("Spread of", "Streuung von")} ${spread.kriterium || "H"}: ${spread.text} (${metaLabel(spread.art)}).`),
      gate && typeof gate.punkte === "number" ? h("p", { class: "understanding-gate" }, `${gate.text} (${gate.quelle}).`) : null,
      h("ul", { class: "understanding-bands" }, (spread.baender || []).map((b) => h("li", {}, `H ${num(b.ab)} ${t("to", "bis")} ${num(b.bis)}: ${b.text} (${b.quelle})`))),
      h("ul", { class: "understanding-sources" }, (spread.quellen || []).map((q) => h("li", {}, `${q.name}: ${q.kennzahl} · ${q.gemessen === false ? t("estimated", "Schätzung") : t("measured", "gemessen")} · n/N ${num(q.n)} / ${num(q.N)} ${q.bezug} · ${q.datei}`))),
    ];
  }

  function claimNodes(h, claims, findings) {
    if (!Array.isArray(claims) || !claims.length) return [h("p", { class: "muted" }, t("The dataset has no rules claims for this card.", "Keine Regelclaims im Datensatz für diese Karte."))];
    const byIndex = new Map((Array.isArray(findings) ? findings : []).map((f) => [f.index, f]));
    return [h("ol", { class: "understanding-claims" }, claims.map((claim, index) => h("li", {},
      byIndex.has(index) ? h("div", { class: "regelclaim-befund-detail" }, h("span", { class: "badge warn regelclaim-befund" }, auditLabel(byIndex.get(index))), ` ${byIndex.get(index).korrektur} (${byIndex.get(index).quelle})`) : null,
      claim.quote ? h("div", {}, h("b", {}, t("Quote as reported by the rater: ", "Zitat laut Rater: ")), t(`“${claim.quote}”`, `„${claim.quote}“`)) : null,
      claim.interaction ? h("div", {}, h("b", {}, t("Interaction: ", "Zusammenspiel: ")), String(claim.interaction)) : null,
      claim.claim ? h("div", {}, h("b", {}, t("Rater’s claim: ", "Aussage des Raters: ")), String(claim.claim)) : null,
      claim.basis ? h("div", { class: "muted" }, h("b", {}, t("Basis: ", "Grundlage: ")), String(claim.basis)) : null)))];
  }

  // The box for one answer; null when nothing may be shown (another commander).
  function box(h, detail) {
    if (!detail || detail.anzeigen === false) return null;
    const out = h("div", { class: "layer understanding-detail" }, h("h3", {}, title(), " ", h("span", { class: "zahl-klasse zahl-urteil" }, modelJudgment())));
    out.append(h("p", { class: "understanding-note" }, notice(detail)));
    if (detail.verfuegbar !== true) { out.append(h("p", {}, `${title()} ${t("unavailable", "nicht verfügbar")}: ${unavailableReason(detail.grund)}.`)); return out; }
    const origin = detail.herkunft || {};
    const tier = origin.rater_tier ? `, ${t("model rater tier", "Modell-Rater Stufe")} ${origin.rater_tier}, ${num(origin.raters)} ${origin.raters === 1 ? t("rater", "Bewerter") : t("raters", "Bewerter")}${detail.bewertungen ? t(", Run 1 (F1)", ", Lauf 1 (F1)") : ""}` : "";
    out.append(h("p", { class: "understanding-origin" }, `${t("Source: rubric", "Quelle: Rubrik")} ${origin.version || unknown()} (${origin.rubric || unknown()})${tier} · ${t("Cohort", "Kohorte")}: ${cohortLabel(detail.kohorte) || unknown()}`));
    if (detail.bewertet !== true) out.append(h("p", { class: "understanding-unrated" }, t("This card is not rated in the dataset: all seven criteria are unknown, not zero.", "Diese Karte ist im Datensatz nicht bewertet: alle sieben Kriterien sind unbekannt, nicht 0.")));
    else out.append(...ratingNodes(h, detail.bewertungen));
    if (detail.pruefer_zweifel) {
      const d = detail.pruefer_zweifel;
      out.append(h("p", { class: "pruefer-zweifel-detail" }, h("span", { class: d.unter_rauschgate === true ? "badge pruefer-zweifel unter-rauschgate" : "badge warn pruefer-zweifel" }, reviewerLabel(d)), ` ${d.text}. ${d.grund}`));
    }
    if (detail.pruefer_audit && detail.pruefer_audit.pruefbasis) out.append(h("p", { class: "understanding-note pruefbasis" }, `${detail.pruefer_audit.pruefbasis.text}.`));
    if (Array.isArray(detail.regelclaim_befunde) && detail.regelclaim_befunde.length) out.append(h("p", { class: "regelclaim-befund-head" }, ...detail.regelclaim_befunde.map((f) => h("span", { class: "badge warn regelclaim-befund" }, `${auditLabel(f)} (Claim ${num(f.index + 1)})`))));
    if (!detail.pruefer_zweifel && detail.pruefer_audit && detail.pruefer_audit.verfuegbar === false) {
      out.append(h("p", { class: "muted" }, `${t("Reviewer audit unavailable", "Prüfer-Audit nicht verfügbar")}: ${unavailableReason(detail.pruefer_audit.grund)}.`));
    }
    if (detail.laender_skala) out.append(h("p", { class: "laender-skala-detail" }, h("span", { class: "badge laender-skala" }, t("Land scale", "Länder-Skala")), ` ${detail.laender_skala.text} (${detail.laender_skala.quelle}).`));
    const coverage = detail.abdeckung || {};
    const rows = (detail.kriterien || []).map((entry) => h("tr", { "data-kriterium": entry.kriterium },
      h("th", { scope: "row" }, `${entry.kriterium} ${criterionName(entry)}`),
      StudioZahl.zelle(h, entry.zahl || null, "URTEIL", { class: "num" }, { kompakt: true }),
      h("td", { class: entry.notiz ? "" : "unknown" }, entry.notiz || unknown()),
      h("td", { class: "num nowrap", title: metaLabel((coverage[entry.kriterium] || {}).bezug || "") }, coverageText(coverage[entry.kriterium]))));
    const firstCoverage = Object.values(coverage)[0];
    const coverageBezug = firstCoverage && firstCoverage.bezug ? metaLabel(firstCoverage.bezug) : "";
    out.append(h("div", { class: "table-wrap" }, h("table", { class: "understanding-criteria" },
      h("thead", {}, h("tr", {}, h("th", {}, t("Criterion (0 to 100)", "Kriterium (0 bis 100)")), h("th", {}, t("Value", "Wert")), h("th", {}, t("Rater’s note", "Notiz des Raters")), h("th", { title: coverageBezug }, t("Coverage n/N", "Abdeckung n/N")))),
      h("tbody", {}, rows))));
    if (coverageBezug) out.append(h("p", { class: "understanding-note" }, `${t("Coverage n/N", "Abdeckung n/N")}: ${coverageBezug}.`));
    out.append(...spreadNodes(h, detail.streuung, detail.rauschgate).filter(Boolean));
    if (detail.vertrauen) out.append(h("p", {}, `${t("Rater confidence (self-reported)", "Rater-Vertrauen (Selbstauskunft)")}: ${confidence(detail.vertrauen)}.`));
    const reasonNotes = (Array.isArray(detail.regelclaim_befunde) ? detail.regelclaim_befunde : []).map((f) => f.begruendung_hinweis).filter(Boolean);
    out.append(h("h4", {}, t("Rater’s reasoning", "Begründung des Raters")),
      ...reasonNotes.map((note) => h("p", { class: "regelclaim-befund-detail begruendung-befund" }, h("span", { class: "badge warn regelclaim-befund" }, t("Audit D: reasoning affected", "Begründung laut Audit D betroffen")), ` ${note}.`)),
      h("p", { class: detail.begruendung ? "" : "unknown" }, detail.begruendung || unknown()));
    out.append(h("h4", {}, claimHeading(detail)),
      h("p", { class: "understanding-note claims-note" }, `${claimNote(detail)}.`),
      ...claimNodes(h, detail.regelclaims, detail.regelclaim_befunde));
    return out;
  }

  // Loads the answer into `into`; on another commander `into` stays empty, on an error it says so.
  async function fill(into, h, api, cardId, commander) {
    try {
      const detail = await api(`/api/cards/${encodeURIComponent(cardId)}/understanding?commander=${encodeURIComponent(commander)}`);
      const node = inWorkspace(() => box(h, detail));
      into.replaceChildren(...(node ? [node] : []));
    } catch (error) {
      into.replaceChildren(h("p", { class: "muted" }, `${t("Could not load card understanding", `${NAME} nicht ladbar`)}: ${loadError(error)}`));
    }
  }

  // Rating v4.1 detail box (4-layer architecture, #2108): primary H_hol (5-step, URTEIL) + descriptive zone,
  // separate N_risk badge, context_mode tag, M2 arbitration review, transparent G_ref/G_nodbl reference block,
  // K1-K5 + N_risk criteria with R1-R3 values, honest UNKNOWN panel label, and optional Stage-2 overlays.
  function boxV4(h, detail) {
    if (!detail || detail.anzeigen === false) return null;
    const title = t(titleV4(), detail.name || titleV4());
    const out = h("div", { class: "layer understanding-detail understanding-v4-detail" },
      h("h3", {}, title, " ", h("span", { class: "zahl-klasse zahl-urteil" }, modelJudgment())));
    out.append(h("p", { class: "understanding-note" }, notice(detail, true)));
    if (detail.verfuegbar !== true) {
      out.append(h("p", {}, `${title} ${t("unavailable", "nicht verfügbar")}: ${unavailableReason(detail.grund)}.`));
      return out;
    }
    const origin = detail.herkunft || {};
    out.append(h("p", { class: "understanding-origin" },
      `${t("Source: rubric", "Quelle: Rubrik")} ${origin.version || unknown()} (${origin.rubric || unknown()}) · Panel: ${origin.n_rater != null ? `${num(origin.n_rater)} ${t(origin.n_rater === 1 ? "rater" : "raters", "Rater")}` : unknown()} · ${t("Cohort", "Kohorte")}: ${cohortLabel(detail.kohorte) || unknown()}`));
    if (detail.kalibration_hinweis) out.append(h("p", { class: "understanding-note v4-calibration-note" }, detail.kalibration_hinweis));
    if (detail.panel_hinweis) out.append(h("p", { class: "understanding-note v4-panel-note" }, detail.panel_hinweis));
    if (detail.bewertet !== true) {
      out.append(h("p", { class: "understanding-unrated" }, t("This card is not rated in the v4.1 dataset: all values are unknown, not zero.", "Diese Karte ist im v4.1-Datensatz nicht bewertet: alle Werte sind unbekannt, nicht 0.")));
      return out;
    }
    const pri = detail.primaer || {};
    const risk = detail.risiko || {};
    const ctx = detail.kontext || {};
    const badges = [
      pri.band ? h("span", { class: "badge v4-band", title: englishLabel(ZONE_EN, pri.band, pri.band_text || pri.band) }, englishLabel(ZONE_EN, pri.band, pri.band_text || `Zone ${pri.band}`)) : null,
      pri.marke ? h("span", { class: pri.marke === "unscharf" ? "badge warn v4-marke" : "badge v4-marke" }, englishLabel(MARK_EN, pri.marke, pri.marke_text || pri.marke)) : null,
      risk.band ? h("span", { class: (risk.band === "hoch" || risk.band === "sehr_hoch") ? "badge warn v4-risk" : "badge v4-risk" }, `${englishLabel(RISK_EN, risk.band, risk.band_text || risk.band)} (N_risk ${score(risk.zahl ? risk.zahl.wert : 0)})`) : null,
      ctx.mode && ctx.mode !== "standalone" ? h("span", { class: ctx.mode === "paket_abhaengig" ? "badge warn v4-context" : "badge v4-context" }, englishLabel(CONTEXT_EN, ctx.mode, ctx.text || ctx.mode)) : null,
      ctx.game_changer === true ? h("span", { class: "badge v4-gc" }, "Game Changer (Bracket 3: max. 3)") : null,
    ].filter(Boolean);
    const rVals = pri.einzelrater ? `R1 ${score(pri.einzelrater.R1)} / R2 ${score(pri.einzelrater.R2)} / R3 ${score(pri.einzelrater.R3)}` : unknown();
    out.append(h("p", { class: "understanding-v4-primary" },
      h("b", {}, `${t("Primary score", "Primärwert")} H_hol: ${pri.zahl ? score(pri.zahl.wert) : unknown()}`),
      ` (${t("5-point steps · Spread", "5er-Schritt · Spanne")} ${pri.spannweite != null ? score(pri.spannweite) : unknown()} · ${rVals})`));
    if (badges.length) out.append(h("p", { class: "understanding-v4-badges" }, ...badges));
    if (Array.isArray(ctx.subpackage_tags) && ctx.subpackage_tags.length) {
      out.append(h("p", { class: "understanding-note v4-tags" }, `${t("Package and card class tags", "Sub-Paket-/Klassen-Tags")}: ${ctx.subpackage_tags.join(", ")}.`));
    }
    const arb = detail.schiedslauf && detail.schiedslauf.review ? detail.schiedslauf.review : null;
    if (arb) {
      const warn = arb.decision === "keep_manual_flagged" || (Array.isArray(arb.flagged_raters) && arb.flagged_raters.length > 0);
      out.append(h("p", { class: "v4-arbitration-detail" },
        h("span", { class: warn ? "badge warn v4-arb" : "badge v4-arb" }, `${t("M2 arbitration", "Schiedslauf M2")}: ${englishLabel(ARBITRATION_EN, arb.decision, arb.decision || t("reviewed", "geprüft"))}`),
        arb.flagged_raters && arb.flagged_raters.length ? ` (${t("flagged", "markiert")}: ${arb.flagged_raters.join(", ")})` : "",
        arb.rationale ? ` — ${arb.rationale}` : ""));
    }
    if (Array.isArray(detail.claim_audit_befunde) && detail.claim_audit_befunde.length) {
      out.append(h("ul", { class: "v4-claim-audit" }, detail.claim_audit_befunde.map((f) =>
        h("li", {}, h("span", { class: "badge warn" }, `${f.audit_id} (${f.rater}): ${f.verdict}`), ` ${f.reason || ""}`))));
    }
    const score2 = (value) => (typeof StudioUI !== "undefined" ? StudioUI.numFlex(value, 2) : String(value));
    const ref = detail.referenz_formeln;
    if (ref) {
      out.append(h("details", { class: "v4-ref-formulas" },
        h("summary", {}, `${t("Reference formulas & audit values", "Referenzformeln & Audit-Werte")}: G_ref ${score2(ref.G_ref)} (H_ref ${num(ref.H_ref)}, Zone ${ref.band_ref}) · G_nodbl ${score2(ref.G_nodbl)} · Δ(H_hol − G_ref) ${score2(ref.konsistenz_delta)}`),
        h("p", { class: "understanding-note" },
          t(`Preregistered v4 formula G_ref = ${score2(ref.G_ref)} (before arbitration ${score2(ref.G_ref_pre)}, raw ${score2(ref.G_raw)}, spread ${score2(ref.spannweite)}, marker ${englishLabel(MARK_EN, ref.marke, ref.marke)}). `, `Präregistrierte v4-Formel G_ref = ${score2(ref.G_ref)} (vor Schiedslauf ${score2(ref.G_ref_pre)}, roh ${score2(ref.G_raw)}, Spanne ${score2(ref.spannweite)}, Marke ${ref.marke}). `)
          + t(`Reference formula G_nodbl = ${score2(ref.G_nodbl)} (without the double N_risk deduction). `, `Entdoppelte Referenzformel G_nodbl = ${score2(ref.G_nodbl)} (ohne N_risk-Doppelabzug). `)
          + (ref.konsistenz_flag_gt12 ? t("Note: |H_hol − G_ref| > 12 points (double-penalty divergence).", "Hinweis: |H_hol − G_ref| > 12 Punkte (Doppelbestrafungs-Divergenz).") : ""))));
    }
    const BKT_DE = { board_wipe: "Massenremoval", bounce_engine: "Bounce-Motor", card_advantage: "Kartenvorteil", counterspell: "Gegenzauber", land_ramp: "Land-Ramp", lands: "Länder", mana_dork: "Mana-Kreaturen", mana_rock: "Mana-Artefakte", payoff_token: "Token / Payoff", protection: "Schutz", removal: "Einzelremoval", utility_flex: "Flex / Nützlichkeit" };
    const ROLE_DE = { core_enabler: "Kern-Enabler", strong_payoff: "Starker Payoff", moderate_boost: "Moderater Schub", minimal_change: "Kaum Änderung" };
    if (detail.schicht2_kontext) {
      const s2c = detail.schicht2_kontext;
      const d = typeof s2c.delta_H_ctx_vs_standalone === "number" ? `${s2c.delta_H_ctx_vs_standalone > 0 ? "+" : ""}${score(s2c.delta_H_ctx_vs_standalone)}` : unknown();
      const pTxt = Array.isArray(s2c.H_ctx_passes) ? ` (${t("passes", "Pässe")}: ${s2c.H_ctx_passes.join(" / ")})` : "";
      out.append(h("p", { class: "v4-stage2-context" },
        h("span", { class: "badge v4-ctx-pill" }, t("Layer 2: context add-on (Clue / Token package)", "Schicht 2: Kontext-Add-on (Clue-/Token-Paket)")),
        ` H_ctx ${score(s2c.H_ctx_median)}${pTxt} · Δ vs. Standalone ${d} · K3_ctx ${score(s2c.K3_ctx_median)} · ${t("Role", "Rolle")}: ${mapped(t(ROLE_EN, ROLE_DE), s2c.depends_on_package, s2c.depends_on_package || unknown())} (n=${num(s2c.n_passes || 0)}). ${t("The standalone score is unchanged.", "Standalone-Wert bleibt unverändert.")}`));
    }
    if (detail.schicht2_bws) {
      const s2b = detail.schicht2_bws;
      const bLabel = mapped(t(BKT_EN, BKT_DE), s2b.bucket, s2b.bucket || unknown());
      const ciTxt = Array.isArray(s2b.bt_ci95) && s2b.bt_ci95.length === 2 ? ` · ${t("95% CI", "95%-KI")} [${score(s2b.bt_ci95[0])}; ${score(s2b.bt_ci95[1])}]` : "";
      const rhoTxt = typeof s2b.split_half_spearman === "number" ? ` · Split-Half ρ = ${typeof StudioUI !== "undefined" ? StudioUI.num(s2b.split_half_spearman, 3) : String(s2b.split_half_spearman)}` : "";
      out.append(h("p", { class: "v4-stage2-bws" },
        h("span", { class: "badge v4-bws-pill" }, `${t("Layer 2: slot BWS", "Schicht 2: Slot-BWS")} (${bLabel})`),
        ` ${t("Rank", "Platz")} ${s2b.rank != null ? num(s2b.rank) : unknown()}/${s2b.n_bucket != null ? num(s2b.n_bucket) : unknown()} · ${t("BT anchor", "BT-Anker")} ${s2b.anchored_score != null ? score(s2b.anchored_score) : unknown()}${ciTxt} · θ ${s2b.theta != null ? score2(s2b.theta) : unknown()}${rhoTxt}.`));
    }
    const rows = (detail.kriterien || []).map((entry) => {
      const er = entry.einzelrater ? `${score(entry.einzelrater.R1)} / ${score(entry.einzelrater.R2)} / ${score(entry.einzelrater.R3)}` : unknown();
      return h("tr", { "data-kriterium": entry.kriterium },
        h("th", { scope: "row" }, `${entry.kriterium} ${criterionName(entry)}`),
        StudioZahl.zelle(h, entry.zahl || null, "URTEIL", { class: "num" }, { kompakt: true }),
        h("td", { class: "num nowrap" }, er),
        h("td", { class: entry.notiz ? "" : "unknown" }, entry.notiz || unknown()));
    });
    out.append(h("div", { class: "table-wrap" }, h("table", { class: "understanding-criteria understanding-v4-criteria" },
      h("thead", {}, h("tr", {}, h("th", {}, t("Criterion", "Kriterium")), h("th", {}, "Median"), h("th", {}, "R1 / R2 / R3"), h("th", {}, t("Note", "Notiz")))),
      h("tbody", {}, rows))));
    if (detail.streuung) out.append(h("p", { class: "understanding-spread" }, `${t("Spread", "Streuung")}: ${detail.streuung.text} (${metaLabel(detail.streuung.art)}).`));
    if (detail.rauschgate && typeof detail.rauschgate.punkte === "number") out.append(h("p", { class: "understanding-gate" }, `${detail.rauschgate.text}.`));
    if (detail.vertrauen) out.append(h("p", {}, `${t("Rater confidence (self-reported)", "Rater-Vertrauen (Selbstauskunft)")}: ${confidence(detail.vertrauen)}.`));
    out.append(h("h4", {}, t("Rater’s reasoning", "Begründung des Raters")),
      h("p", { class: detail.begruendung ? "" : "unknown" }, detail.begruendung || unknown()));
    if (detail.unsicherheit) out.append(h("p", { class: "muted" }, `${t("Open uncertainty", "Offene Unsicherheit")}: ${detail.unsicherheit}`));
    out.append(h("h4", {}, claimHeading(detail)),
      h("p", { class: "understanding-note claims-note" }, `${claimNote(detail)}.`),
      ...claimNodes(h, detail.regelclaims, []));
    return out;
  }

  async function fillV4(into, h, api, cardId, commander) {
    try {
      const detail = await api(`/api/cards/${encodeURIComponent(cardId)}/understanding/v4?commander=${encodeURIComponent(commander)}`);
      const node = inWorkspace(() => boxV4(h, detail));
      into.replaceChildren(...(node ? [node] : []));
    } catch (error) {
      into.replaceChildren(h("p", { class: "muted" }, `${t("Could not load card understanding v4.1", "Kartenverständnis v4.1 nicht ladbar")}: ${loadError(error)}`));
    }
  }

  return { box: (...args) => inWorkspace(() => box(...args)), fill, boxV4: (...args) => inWorkspace(() => boxV4(...args)), fillV4 };
})();
if (typeof module !== "undefined") module.exports = StudioKartenverstaendnis;
