"use strict";
// "Kartenverständnis (Modellurteil)" in the card window (WP-6, T2; tier list and deck builder): the single ratings of
// one card from GET /api/cards/{id}/understanding. All seven criteria E, F, T, R, K, D, H as number contracts of class
// URTEIL (zahl.js), the rater's note per criterion, reason, rules claims, the audit doubt, the land scale, the spread
// of one rating and the coverage n of N per criterion. H is the mean of the two ratings (Owner decision E19) with both
// raw values and their run; the other six criteria, notes, reason and claims are from the first run. A card the data set does not list shows "unbekannt" for every
// criterion, never 0. For every commander but the data set's the server says anzeigen: false and nothing is shown
// (no TAM, no other commander). A model judgement from the rules text: no strength in play, no tier, no rank.
const StudioKartenverstaendnis = (() => {
  const NAME = "Kartenverständnis (Modellurteil)";
  const UNKNOWN = "unbekannt";
  const CONFIDENCE = { high: "hoch", medium: "mittel", low: "niedrig" };
  // fallback wording when an older answer carries no heading or note of its own
  const CLAIMS_HEADING = "Regelclaims des Raters (Modellurteil, keine Regelaussage; Regelautorität XMage/CR)";
  const CLAIMS_NOTE = "Zitate nicht einzeln geprüft";
  const num = (value) => (typeof StudioUI !== "undefined" ? StudioUI.num(value, 0) : String(value));
  // a score unrounded (the mean of two ratings is a multiple of 2,5): 42,5 and 40
  const score = (value) => (typeof StudioUI !== "undefined" ? StudioUI.numFlex(value, 1) : String(value));
  const RUN_SHORT = { mittel: "Mittel aus 2 Bewertungen", nur_erstbewertung: "1 Bewertung, nur erste", nur_lauf_1: "nur Lauf 1" };
  const DEVIATION_LABEL = "Bewertungen weichen stark ab";

  // The shown H and how it comes about (Owner decision E19): the number of ratings, both raw values with their run and
  // n/N per run, the deviation mark at |ΔH| >= 15, and that only H is averaged. "unbekannt" never reads as 0.
  function ratingNodes(h, ratings) {
    if (!ratings) return [h("p", { class: "understanding-ratings unknown" }, "Zahl der Bewertungen von H: unbekannt.")];
    const card = ratings.karte;
    const runs = Array.isArray(ratings.laeufe) ? ratings.laeufe : [];
    const nN = (run) => `n/N ${run && Number.isInteger(run.n) ? num(run.n) : UNKNOWN} / ${run && Number.isInteger(run.N) ? num(run.N) : UNKNOWN}`;
    const out = [];
    if (card) {
      out.push(h("p", { class: "understanding-ratings" }, h("b", {}, `H angezeigt: ${score(card.wert)}`), ` · ${RUN_SHORT[card.art] || card.kurz}`, card.grund ? ` (${card.grund})` : ""));
      const second = card.h_r2 === null || card.h_r2 === undefined ? (card.art === "nur_lauf_1" ? `${UNKNOWN} (nicht gelesen)` : `fehlt (${card.grund || "keine gültige zweite Bewertung"})`) : score(card.h_r2);
      out.push(h("ul", { class: "understanding-runs" },
        h("li", { "data-lauf": "F1" }, `${(runs[0] && runs[0].lauf) || "Lauf 1 (F1)"}: H ${score(card.h_f1)} · ${nN(runs[0])}`),
        h("li", { "data-lauf": "R2" }, `${(runs[1] && runs[1].lauf) || "Lauf 2 (R2)"}: H ${second} · ${nN(runs[1])}${card.quelle_r2 ? ` · Quelle ${card.quelle_r2}` : ""}`)));
      if (card.abweichung === true && typeof card.h_r2 === "number") {
        out.push(h("p", { class: "bewertungen-abweichung-detail" }, h("span", { class: "badge warn bewertungen-abweichung" }, `${DEVIATION_LABEL} (Δ ${score(Math.abs(card.h_r2 - card.h_f1))})`), ` ${card.marke || ""}`));
      }
    }
    if (ratings.verfuegbar !== true) out.push(h("p", { class: "muted" }, `Mittel der zwei Bewertungen nicht verfügbar: ${ratings.grund || "kein Grund geliefert"}; gezeigt wird H aus Lauf 1 (F1).`));
    out.push(h("p", { class: "understanding-note ratings-note" }, [ratings.text, ratings.andere_kriterien, ratings.standardfehler_hinweis].filter(Boolean).join(". ") + (ratings.quelle ? `. Quelle: ${ratings.quelle}.` : ".")));
    return out;
  }

  function coverageText(entry) {
    return entry && Number.isInteger(entry.n) && Number.isInteger(entry.N) ? `${num(entry.n)} / ${num(entry.N)}` : UNKNOWN;
  }

  function spreadNodes(h, spread, gate) {
    if (!spread) return [h("p", { class: "understanding-spread" }, "Streuung: unbekannt.")];
    return [
      h("p", { class: "understanding-spread" }, `Streuung von ${spread.kriterium || "H"}: ${spread.text} (${spread.art}).`),
      gate && typeof gate.punkte === "number" ? h("p", { class: "understanding-gate" }, `${gate.text} (${gate.quelle}).`) : null,
      h("ul", { class: "understanding-bands" }, (spread.baender || []).map((b) => h("li", {}, `H ${num(b.ab)} bis ${num(b.bis)}: ${b.text} (${b.quelle})`))),
      h("ul", { class: "understanding-sources" }, (spread.quellen || []).map((q) => h("li", {}, `${q.name}: ${q.kennzahl} · ${q.gemessen === false ? "Schätzung" : "gemessen"} · n/N ${num(q.n)} / ${num(q.N)} ${q.bezug} · ${q.datei}`))),
    ];
  }

  function claimNodes(h, claims, findings) {
    if (!Array.isArray(claims) || !claims.length) return [h("p", { class: "muted" }, "Keine Regelclaims im Datensatz für diese Karte.")];
    const byIndex = new Map((Array.isArray(findings) ? findings : []).map((f) => [f.index, f]));
    return [h("ol", { class: "understanding-claims" }, claims.map((claim, index) => h("li", {},
      byIndex.has(index) ? h("div", { class: "regelclaim-befund-detail" }, h("span", { class: "badge warn regelclaim-befund" }, byIndex.get(index).kurz), ` ${byIndex.get(index).korrektur} (${byIndex.get(index).quelle})`) : null,
      claim.quote ? h("div", {}, h("b", {}, "Zitat laut Rater: "), `„${claim.quote}“`) : null,
      claim.interaction ? h("div", {}, h("b", {}, "Zusammenspiel: "), String(claim.interaction)) : null,
      claim.claim ? h("div", {}, h("b", {}, "Aussage des Raters: "), String(claim.claim)) : null,
      claim.basis ? h("div", { class: "muted" }, h("b", {}, "Grundlage: "), String(claim.basis)) : null)))];
  }

  // The box for one answer; null when nothing may be shown (another commander).
  function box(h, detail) {
    if (!detail || detail.anzeigen === false) return null;
    const out = h("div", { class: "layer understanding-detail" }, h("h3", {}, NAME, " ", h("span", { class: "zahl-klasse zahl-urteil" }, "Modellurteil")));
    out.append(h("p", { class: "understanding-note" }, `${detail.hinweis || "Modellurteil, keine Spielstärke"}.`));
    if (detail.verfuegbar !== true) { out.append(h("p", {}, `${NAME} nicht verfügbar: ${detail.grund || "kein Grund geliefert"}.`)); return out; }
    const origin = detail.herkunft || {};
    const tier = origin.rater_tier ? `, Modell-Rater Stufe ${origin.rater_tier}, ${origin.raters === 1 ? "1 Bewerter" : `${num(origin.raters)} Bewerter`}${detail.bewertungen ? ", Lauf 1 (F1)" : ""}` : "";
    out.append(h("p", { class: "understanding-origin" }, `Quelle: Rubrik ${origin.version || UNKNOWN} (${origin.rubric || UNKNOWN})${tier} · Kohorte: ${detail.kohorte || UNKNOWN}`));
    if (detail.bewertet !== true) out.append(h("p", { class: "understanding-unrated" }, "Diese Karte ist im Datensatz nicht bewertet: alle sieben Kriterien sind unbekannt, nicht 0."));
    else out.append(...ratingNodes(h, detail.bewertungen));
    if (detail.pruefer_zweifel) {
      const d = detail.pruefer_zweifel;
      out.append(h("p", { class: "pruefer-zweifel-detail" }, h("span", { class: d.unter_rauschgate === true ? "badge pruefer-zweifel unter-rauschgate" : "badge warn pruefer-zweifel" }, d.kurz || "Prüfer-Modell-Zweifel"), ` ${d.text}. ${d.grund}`));
    }
    if (detail.pruefer_audit && detail.pruefer_audit.pruefbasis) out.append(h("p", { class: "understanding-note pruefbasis" }, `${detail.pruefer_audit.pruefbasis.text}.`));
    if (Array.isArray(detail.regelclaim_befunde) && detail.regelclaim_befunde.length) out.append(h("p", { class: "regelclaim-befund-head" }, ...detail.regelclaim_befunde.map((f) => h("span", { class: "badge warn regelclaim-befund" }, `${f.kurz} (Claim ${num(f.index + 1)})`))));
    if (!detail.pruefer_zweifel && detail.pruefer_audit && detail.pruefer_audit.verfuegbar === false) {
      out.append(h("p", { class: "muted" }, `Prüfer-Audit nicht verfügbar: ${detail.pruefer_audit.grund || "kein Grund geliefert"}.`));
    }
    if (detail.laender_skala) out.append(h("p", { class: "laender-skala-detail" }, h("span", { class: "badge laender-skala" }, "Länder-Skala"), ` ${detail.laender_skala.text} (${detail.laender_skala.quelle}).`));
    const coverage = detail.abdeckung || {};
    const rows = (detail.kriterien || []).map((entry) => h("tr", { "data-kriterium": entry.kriterium },
      h("th", { scope: "row" }, `${entry.kriterium} ${entry.name}`),
      StudioZahl.zelle(h, entry.zahl || null, "URTEIL", { class: "num" }, { kompakt: true }),
      h("td", { class: entry.notiz ? "" : "unknown" }, entry.notiz || UNKNOWN),
      h("td", { class: "num nowrap", title: (coverage[entry.kriterium] || {}).bezug || "" }, coverageText(coverage[entry.kriterium]))));
    const firstCoverage = Object.values(coverage)[0];
    const coverageBezug = firstCoverage && firstCoverage.bezug ? firstCoverage.bezug : "";
    out.append(h("div", { class: "table-wrap" }, h("table", { class: "understanding-criteria" },
      h("thead", {}, h("tr", {}, h("th", {}, "Kriterium (0 bis 100)"), h("th", {}, "Wert"), h("th", {}, "Notiz des Raters"), h("th", { title: coverageBezug }, "Abdeckung n/N"))),
      h("tbody", {}, rows))));
    if (coverageBezug) out.append(h("p", { class: "understanding-note" }, `Abdeckung n/N: ${coverageBezug}.`));
    out.append(...spreadNodes(h, detail.streuung, detail.rauschgate).filter(Boolean));
    if (detail.vertrauen) out.append(h("p", {}, `Rater-Vertrauen (Selbstauskunft): ${CONFIDENCE[detail.vertrauen] || detail.vertrauen}.`));
    const reasonNotes = (Array.isArray(detail.regelclaim_befunde) ? detail.regelclaim_befunde : []).map((f) => f.begruendung_hinweis).filter(Boolean);
    out.append(h("h4", {}, "Begründung des Raters"),
      ...reasonNotes.map((note) => h("p", { class: "regelclaim-befund-detail begruendung-befund" }, h("span", { class: "badge warn regelclaim-befund" }, "Begründung laut Audit D betroffen"), ` ${note}.`)),
      h("p", { class: detail.begruendung ? "" : "unknown" }, detail.begruendung || UNKNOWN));
    out.append(h("h4", {}, detail.regelclaims_titel || CLAIMS_HEADING),
      h("p", { class: "understanding-note claims-note" }, `${detail.regelclaims_hinweis || CLAIMS_NOTE}.`),
      ...claimNodes(h, detail.regelclaims, detail.regelclaim_befunde));
    return out;
  }

  // Loads the answer into `into`; on another commander `into` stays empty, on an error it says so.
  async function fill(into, h, api, cardId, commander) {
    try {
      const detail = await api(`/api/cards/${encodeURIComponent(cardId)}/understanding?commander=${encodeURIComponent(commander)}`);
      const node = box(h, detail);
      into.replaceChildren(...(node ? [node] : []));
    } catch (error) {
      into.replaceChildren(h("p", { class: "muted" }, `${NAME} nicht ladbar: ${typeof StudioUI !== "undefined" ? StudioUI.germanError(error) : String(error)}`));
    }
  }

  // Rating v4.1 detail box (4-layer architecture, #2108): primary H_hol (5-step, URTEIL) + descriptive zone,
  // separate N_risk badge, context_mode tag, M2 arbitration review, transparent G_ref/G_nodbl reference block,
  // K1-K5 + N_risk criteria with R1-R3 values, honest UNKNOWN panel label, and optional Stage-2 overlays.
  function boxV4(h, detail) {
    if (!detail || detail.anzeigen === false) return null;
    const title = detail.name || "Kartenverständnis v4.1 (Modellurteil)";
    const out = h("div", { class: "layer understanding-detail understanding-v4-detail" },
      h("h3", {}, title, " ", h("span", { class: "zahl-klasse zahl-urteil" }, "Modellurteil")));
    out.append(h("p", { class: "understanding-note" }, `${detail.hinweis || "Modellurteil, keine Spielstärke"}.`));
    if (detail.verfuegbar !== true) {
      out.append(h("p", {}, `${title} nicht verfügbar: ${detail.grund || "kein Grund geliefert"}.`));
      return out;
    }
    const origin = detail.herkunft || {};
    out.append(h("p", { class: "understanding-origin" },
      `Quelle: Rubrik ${origin.version || UNKNOWN} (${origin.rubric || UNKNOWN}) · Panel: ${origin.n_rater != null ? `${num(origin.n_rater)} Rater` : UNKNOWN} · Kohorte: ${detail.kohorte || UNKNOWN}`));
    if (detail.kalibration_hinweis) out.append(h("p", { class: "understanding-note v4-calibration-note" }, detail.kalibration_hinweis));
    if (detail.panel_hinweis) out.append(h("p", { class: "understanding-note v4-panel-note" }, detail.panel_hinweis));
    if (detail.bewertet !== true) {
      out.append(h("p", { class: "understanding-unrated" }, "Diese Karte ist im v4.1-Datensatz nicht bewertet: alle Werte sind unbekannt, nicht 0."));
      return out;
    }
    const pri = detail.primaer || {};
    const risk = detail.risiko || {};
    const ctx = detail.kontext || {};
    const badges = [
      pri.band ? h("span", { class: "badge v4-band", title: pri.band_text || pri.band }, pri.band_text || `Zone ${pri.band}`) : null,
      pri.marke ? h("span", { class: pri.marke === "unscharf" ? "badge warn v4-marke" : "badge v4-marke" }, pri.marke_text || pri.marke) : null,
      risk.band ? h("span", { class: (risk.band === "hoch" || risk.band === "sehr_hoch") ? "badge warn v4-risk" : "badge v4-risk" }, `${risk.band_text || risk.band} (N_risk ${score(risk.zahl ? risk.zahl.wert : 0)})`) : null,
      ctx.mode && ctx.mode !== "standalone" ? h("span", { class: ctx.mode === "paket_abhaengig" ? "badge warn v4-context" : "badge v4-context" }, ctx.text || ctx.mode) : null,
      ctx.game_changer === true ? h("span", { class: "badge v4-gc" }, "Game Changer (Bracket 3: max. 3)") : null,
    ].filter(Boolean);
    const rVals = pri.einzelrater ? `R1 ${score(pri.einzelrater.R1)} / R2 ${score(pri.einzelrater.R2)} / R3 ${score(pri.einzelrater.R3)}` : UNKNOWN;
    out.append(h("p", { class: "understanding-v4-primary" },
      h("b", {}, `Primärwert H_hol: ${pri.zahl ? score(pri.zahl.wert) : UNKNOWN}`),
      ` (5er-Schritt · Spanne ${pri.spannweite != null ? score(pri.spannweite) : UNKNOWN} · ${rVals})`));
    if (badges.length) out.append(h("p", { class: "understanding-v4-badges" }, ...badges));
    if (Array.isArray(ctx.subpackage_tags) && ctx.subpackage_tags.length) {
      out.append(h("p", { class: "understanding-note v4-tags" }, `Sub-Paket-/Klassen-Tags: ${ctx.subpackage_tags.join(", ")}.`));
    }
    const arb = detail.schiedslauf && detail.schiedslauf.review ? detail.schiedslauf.review : null;
    if (arb) {
      const warn = arb.decision === "keep_manual_flagged" || (Array.isArray(arb.flagged_raters) && arb.flagged_raters.length > 0);
      out.append(h("p", { class: "v4-arbitration-detail" },
        h("span", { class: warn ? "badge warn v4-arb" : "badge v4-arb" }, `Schiedslauf M2: ${arb.decision || "geprüft"}`),
        arb.flagged_raters && arb.flagged_raters.length ? ` (markiert: ${arb.flagged_raters.join(", ")})` : "",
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
        h("summary", {}, `Referenzformeln & Audit-Werte: G_ref ${score2(ref.G_ref)} (H_ref ${num(ref.H_ref)}, Zone ${ref.band_ref}) · G_nodbl ${score2(ref.G_nodbl)} · Δ(H_hol − G_ref) ${score2(ref.konsistenz_delta)}`),
        h("p", { class: "understanding-note" },
          `Präregistrierte v4-Formel G_ref = ${score2(ref.G_ref)} (vor Schiedslauf ${score2(ref.G_ref_pre)}, roh ${score2(ref.G_raw)}, Spanne ${score2(ref.spannweite)}, Marke ${ref.marke}). `
          + `Entdoppelte Referenzformel G_nodbl = ${score2(ref.G_nodbl)} (ohne N_risk-Doppelabzug). `
          + (ref.konsistenz_flag_gt12 ? "Hinweis: |H_hol − G_ref| > 12 Punkte (Doppelbestrafungs-Divergenz)." : ""))));
    }
    const BKT_DE = { board_wipe: "Massenremoval", bounce_engine: "Bounce-Motor", card_advantage: "Kartenvorteil", counterspell: "Gegenzauber", land_ramp: "Land-Ramp", lands: "Länder", mana_dork: "Mana-Kreaturen", mana_rock: "Mana-Artefakte", payoff_token: "Token / Payoff", protection: "Schutz", removal: "Einzelremoval", utility_flex: "Flex / Nützlichkeit" };
    const ROLE_DE = { core_enabler: "Kern-Enabler", strong_payoff: "Starker Payoff", moderate_boost: "Moderater Schub", minimal_change: "Kaum Änderung" };
    if (detail.schicht2_kontext) {
      const s2c = detail.schicht2_kontext;
      const d = typeof s2c.delta_H_ctx_vs_standalone === "number" ? `${s2c.delta_H_ctx_vs_standalone > 0 ? "+" : ""}${score(s2c.delta_H_ctx_vs_standalone)}` : UNKNOWN;
      const pTxt = Array.isArray(s2c.H_ctx_passes) ? ` (Pässe: ${s2c.H_ctx_passes.join(" / ")})` : "";
      out.append(h("p", { class: "v4-stage2-context" },
        h("span", { class: "badge v4-ctx-pill" }, "Schicht 2: Kontext-Add-on (Clue-/Token-Paket)"),
        ` H_ctx ${score(s2c.H_ctx_median)}${pTxt} · Δ vs. Standalone ${d} · K3_ctx ${score(s2c.K3_ctx_median)} · Rolle: ${ROLE_DE[s2c.depends_on_package] || s2c.depends_on_package || UNKNOWN} (n=${num(s2c.n_passes || 0)}). Standalone-Wert bleibt unverändert.`));
    }
    if (detail.schicht2_bws) {
      const s2b = detail.schicht2_bws;
      const bLabel = BKT_DE[s2b.bucket] || s2b.bucket || UNKNOWN;
      const ciTxt = Array.isArray(s2b.bt_ci95) && s2b.bt_ci95.length === 2 ? ` · 95%-KI [${score(s2b.bt_ci95[0])}; ${score(s2b.bt_ci95[1])}]` : "";
      const rhoTxt = typeof s2b.split_half_spearman === "number" ? ` · Split-Half ρ = ${typeof StudioUI !== "undefined" ? StudioUI.num(s2b.split_half_spearman, 3) : String(s2b.split_half_spearman)}` : "";
      out.append(h("p", { class: "v4-stage2-bws" },
        h("span", { class: "badge v4-bws-pill" }, `Schicht 2: Slot-BWS (${bLabel})`),
        ` Platz ${s2b.rank != null ? num(s2b.rank) : UNKNOWN}/${s2b.n_bucket != null ? num(s2b.n_bucket) : UNKNOWN} · BT-Anker ${s2b.anchored_score != null ? score(s2b.anchored_score) : UNKNOWN}${ciTxt} · θ ${s2b.theta != null ? score2(s2b.theta) : UNKNOWN}${rhoTxt}.`));
    }
    const rows = (detail.kriterien || []).map((entry) => {
      const er = entry.einzelrater ? `${score(entry.einzelrater.R1)} / ${score(entry.einzelrater.R2)} / ${score(entry.einzelrater.R3)}` : UNKNOWN;
      return h("tr", { "data-kriterium": entry.kriterium },
        h("th", { scope: "row" }, `${entry.kriterium} ${entry.name}`),
        StudioZahl.zelle(h, entry.zahl || null, "URTEIL", { class: "num" }, { kompakt: true }),
        h("td", { class: "num nowrap" }, er),
        h("td", { class: entry.notiz ? "" : "unknown" }, entry.notiz || UNKNOWN));
    });
    out.append(h("div", { class: "table-wrap" }, h("table", { class: "understanding-criteria understanding-v4-criteria" },
      h("thead", {}, h("tr", {}, h("th", {}, "Kriterium"), h("th", {}, "Median"), h("th", {}, "R1 / R2 / R3"), h("th", {}, "Notiz"))),
      h("tbody", {}, rows))));
    if (detail.streuung) out.append(h("p", { class: "understanding-spread" }, `Streuung: ${detail.streuung.text} (${detail.streuung.art}).`));
    if (detail.rauschgate && typeof detail.rauschgate.punkte === "number") out.append(h("p", { class: "understanding-gate" }, `${detail.rauschgate.text}.`));
    if (detail.vertrauen) out.append(h("p", {}, `Rater-Vertrauen (Selbstauskunft): ${CONFIDENCE[detail.vertrauen] || detail.vertrauen}.`));
    out.append(h("h4", {}, "Begründung des Raters"),
      h("p", { class: detail.begruendung ? "" : "unknown" }, detail.begruendung || UNKNOWN));
    if (detail.unsicherheit) out.append(h("p", { class: "muted" }, `Offene Unsicherheit: ${detail.unsicherheit}`));
    out.append(h("h4", {}, detail.regelclaims_titel || CLAIMS_HEADING),
      h("p", { class: "understanding-note claims-note" }, `${detail.regelclaims_hinweis || CLAIMS_NOTE}.`),
      ...claimNodes(h, detail.regelclaims, []));
    return out;
  }

  async function fillV4(into, h, api, cardId, commander) {
    try {
      const detail = await api(`/api/cards/${encodeURIComponent(cardId)}/understanding/v4?commander=${encodeURIComponent(commander)}`);
      const node = boxV4(h, detail);
      into.replaceChildren(...(node ? [node] : []));
    } catch (error) {
      into.replaceChildren(h("p", { class: "muted" }, `Kartenverständnis v4.1 nicht ladbar: ${typeof StudioUI !== "undefined" ? StudioUI.germanError(error) : String(error)}`));
    }
  }

  return { box, fill, boxV4, fillV4 };
})();
if (typeof module !== "undefined") module.exports = StudioKartenverstaendnis;
