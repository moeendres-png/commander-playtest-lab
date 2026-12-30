"use strict";
// Experiments of the open deck (B2b, #1658): the list comes from the deck's series answer
// (/api/decks/{id}/series), the detail from GET /api/experiments/{id}. Shown is what the answers
// hold: plan, arms with hashes, seeds, purpose (Erkundung / Bestätigung / Kontrolle), plan state,
// provenance, the finding with n/N and its maturity. The maturity, the state relation and the
// "empfehlungsfähig" flag are taken from the route as they are; nothing is computed here, no
// figure is added up over the arms or over series. A figure of the deck's series is shown only
// through the number contract (zahl.js, class SIMULIERT) and only when the route counts the
// result. Unknown stays text, never 0. SIMULATED_RESULT, never mixed with EDHREC, Playgroup or
// tournament figures, never part of the tier list.
// "Übernehmen" / "Verwerfen" only after an explicit click on the confirmation panel, which names
// the consequences; the decision goes to the B2a routes (POST /api/experiments/{id}/decision).
// Rejecting keeps the state, plan, series and finding; only the decision is recorded. No deck
// file is written. The list is keyed by the experiment id, never by the series id (two index
// rows can name the same series).
// DOM only through h() and text nodes; numbers only through StudioUI.num.

// German unless the page's locale says English; every page that loads this file has one.
function expCopy(english, german) {
  return typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english;
}
// A German sentence the server wrote, in the page language (ui.js holds the map).
function expServer(text) {
  return text && expCopy(true, false) && typeof StudioUI !== "undefined" && StudioUI.englishError ? StudioUI.englishError(text) : text;
}
const expError = (error) => expCopy(StudioUI.englishError, StudioUI.germanError)(error);
const EXPERIMENT_PURPOSE_TEXT = { exploration: expCopy("Exploration", "Erkundung"), confirmation: expCopy("Confirmation", "Bestätigung"), control: expCopy("Control", "Kontrolle") };
const EXPERIMENT_RUN_MODE_META = {
  decide: { label: expCopy("Decide", "Entscheiden"), badge: expCopy("DECIDE", "ENTSCHEIDEN"), cls: "pill mode-badge-decide", showsSignificance: true },
  estimate: { label: expCopy("Estimate", "Schätzen"), badge: expCopy("ESTIMATE", "SCHÄTZEN"), cls: "pill mode-badge-estimate", showsSignificance: false },
  explore: { label: expCopy("Explore", "Erkunden"), badge: expCopy("EXPLORATION", "ERKUNDUNG"), cls: "pill warn mode-badge-explore", showsSignificance: false },
};
const EXPERIMENT_KIND_TEXT = { package: expCopy("Package", "Paket"), axis: expCopy("Build axis", "Bauachse"), single_swap: expCopy("Single swap", "Einzeltausch") };
const EXPERIMENT_PLAN_STATE = {
  intact: ["pill good", expCopy("Plan intact (plan SHA matches the index)", "Plan intakt (Plan-SHA passt zum Index)")],
  mismatch: ["pill bad", expCopy("Plan file does not match the index: the finding does not count", "Plan-Datei passt nicht zum Index: der Befund zählt nicht")],
  missing: ["pill bad", expCopy("Plan file missing: the finding does not count", "Plan-Datei fehlt: der Befund zählt nicht")],
  legacy: ["pill warn", expCopy("Legacy series without a plan (before #1658)", "Alt-Serie ohne Plan (vor #1658)")],
};
const EXPERIMENT_SIMULATED = expCopy("SIMULATED_RESULT: simulated with the same seeds, seats and opponent table; never added to EDHREC, playgroup or tournament figures, not part of the tier list.", "SIMULATED_RESULT: simuliert mit gleichen Seeds, Sitzen und Gegner-Tisch; nie mit EDHREC-, Playgroup- oder Turnier-Zahlen zusammengezählt, kein Teil der Tierliste.");

const experimentPurpose = (value) => EXPERIMENT_PURPOSE_TEXT[value] || expCopy("Purpose unknown", "Zweck unbekannt");
const experimentShort = (sha) => (typeof sha === "string" && sha ? sha.slice(0, 12) : expCopy("unknown", "unbekannt"));
const experimentText = (value) => (typeof value === "string" && value ? value : expCopy("unknown", "unbekannt"));
const experimentDate = (iso) => (iso ? iso.slice(0, 16).replace("T", " ") : expCopy("unknown", "unbekannt"));
const experimentPp = (value) =>
  value === null || value === undefined ? expCopy("unknown", "unbekannt") : `${value >= 0 ? "+" : ""}${StudioUI.num(value, 1)} pp`;
const experimentKnown = (value) =>
  value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));

// The story of a finished series (Bold-UX S2): the verdict in one sentence at the top of the
// detail. Every part is a stored text, repeated as it is: the maturity verdict
// (reifegrad.urteil_text) verbatim — without a maturity finding the stored status text —
// the pair count and the recorded decision (decision_text) verbatim. No verdict word is
// written here; a missing part is left out, never paraphrased. The difference itself is
// not repeated here: it stands in the finding below as the view's only number-contract
// figure (zahl.js) and is never shown twice. Null when the series does not count as a
// result (nothing told yet).
function experimentStory(h, detail, ctx) {
  const result = detail && detail.result && typeof detail.result === "object" ? detail.result : null;
  if (!result || !result.counts_as_result) return null;
  const befund = detail.reifegrad && typeof detail.reifegrad === "object" ? detail.reifegrad : null;
  const exp = detail.experiment && typeof detail.experiment === "object" ? detail.experiment : null;
  const verdict = befund && befund.urteil_text
    ? String(expServer(befund.urteil_text))
    : result.status_text
      ? String(expServer(result.status_text))
      : null;
  const segments = [];
  if (verdict) segments.push(verdict);
  segments.push(experimentPairs(result));
  if (exp && exp.decision_text) segments.push(`Decision: ${expServer(exp.decision_text)}`);
  if (!segments.length) return null;
  return h("div", { class: "sim-box experiment-story" },
    h("h4", {}, "Result story"),
    h("p", {}, segments.join(" · ")));
}

// "What would decide it?" (Bold-UX S2): the projection of the existing plan computation at
// this series' own stored plan — the lines of the plan box (planPairedLines of paired.js,
// the same lines the start form shows) at the planned budget — plus a one-click follow-up:
// the paired start form prefilled with this series' two arms (ctx.openPaired, wired by
// app.js). Shown only while the decision is open, the plan is intact and the series counts
// as a result. The figures come from the plan endpoint; nothing is projected locally beyond
// subtracting the completed pairs from the plan's own pairs-needed figures.
function experimentDecideBlock(h, detail, ctx) {
  const exp = detail && detail.experiment && typeof detail.experiment === "object" ? detail.experiment : null;
  const plan = detail && detail.plan_state === "intact" && detail.plan && typeof detail.plan === "object" ? detail.plan : null;
  const result = detail && detail.result && typeof detail.result === "object" ? detail.result : null;
  if (!exp || exp.decision !== "open" || !plan || !result || !result.counts_as_result) return null;
  if (!experimentKnown(plan.budget_pairs)) return null;
  const arms = Array.isArray(detail.arms) ? detail.arms : [];
  const base = arms.find((arm) => arm && arm.role === "base");
  const variant = arms.find((arm) => arm && arm.role === "variant");
  if (!base || !variant || !base.revision_id || !variant.revision_id) return null;
  if (!ctx || typeof ctx.api !== "function") return null;
  const slot = h("div", { class: "muted" });
  const button = h("button", {
    type: "button",
    class: "ghost",
    onclick: async () => {
      button.disabled = true;
      slot.replaceChildren("Reading the plan computation …");
      try {
        const table = detail.table && typeof detail.table === "object" ? detail.table : null;
        const tableSize = table && Number.isInteger(table.seats) ? table.seats
          : Number.isInteger(result.table_size) ? result.table_size : null;
        let url = null;
        if (tableSize !== null && tableSize >= 2) {
          const rotate = !(table && table.seat_policy === "fixed");
          url = `/api/simulations/paired-plan?budget_pairs=${encodeURIComponent(plan.budget_pairs)}&table_size=${encodeURIComponent(tableSize)}&rotate_seats=${rotate ? "true" : "false"}`;
        } else if (Array.isArray(detail.tested_seats) && detail.tested_seats.length) {
          url = `/api/simulations/paired-plan?budget_pairs=${encodeURIComponent(plan.budget_pairs)}&seats_per_seed=${encodeURIComponent(detail.tested_seats.length)}`;
        }
        if (url === null) {
          slot.replaceChildren("Projection unknown: the series names neither a table size nor tested seats.");
          button.disabled = false;
          return;
        }
        const planData = await ctx.api(url);
        const lines = typeof planPairedLines === "function"
          ? planPairedLines(planData, experimentKnown(plan.threshold_pp) ? Number(plan.threshold_pp) : 0)
          : null;
        const kids = [];
        if (lines && lines.length) {
          kids.push(h("p", {}, "Projection from the plan computation, at this series' stored plan:"));
          for (const line of lines) kids.push(h("p", { class: "muted" }, line));
        } else {
          kids.push(h("p", {}, "Projection unknown: the plan computation sent no lines."));
        }
        if (planData && experimentKnown(planData.pairs_needed_low) && experimentKnown(result.pairs_completed)) {
          const moreLow = Math.max(0, Number(planData.pairs_needed_low) - Number(result.pairs_completed));
          const moreHigh = experimentKnown(planData.pairs_needed_high)
            ? Math.max(0, Number(planData.pairs_needed_high) - Number(result.pairs_completed))
            : null;
          kids.push(h("p", {},
            `At the reference effect of ${experimentPp(planData.reference_effect_pp)} that is about ${StudioUI.num(moreLow, 0)}${moreHigh !== null ? ` to ${StudioUI.num(moreHigh, 0)}` : ""} more pairs than the ${StudioUI.num(result.pairs_completed, 0)} completed.`));
        }
        if (typeof ctx.openPaired === "function") {
          const follow = h("button", {
            type: "button",
            onclick: () => ctx.openPaired(base.revision_id, variant.revision_id),
          }, "Plan follow-up series");
          kids.push(h("p", {}, follow));
        }
        slot.replaceChildren(...kids);
      } catch (error) {
        slot.replaceChildren(expError(error));
        button.disabled = false;
      }
    },
  }, "What would decide it?");
  return h("div", { class: "sim-box experiment-decide" },
    h("h4", {}, "What would decide it?"),
    h("p", {}, button),
    slot);
}

function experimentStand(revisionId, labels) {
  if (!revisionId) return expCopy("unknown", "unbekannt");
  return labels && labels.has(revisionId) ? labels.get(revisionId) : expCopy(`Revision ${revisionId}`, `Stand ${revisionId}`);
}

// The cut of the legacy scan, as the series answer states it: "≥ N" when files stayed unread.
function experimentLegacyNote(data) {
  const shown = data.legacy_series_shown;
  const found = data.legacy_series_found;
  if (data.legacy_series_found_lower_bound || data.scan_truncated) {
    return expCopy(`Legacy series without index: ${StudioUI.num(shown)} shown of ≥ ${StudioUI.num(found)} found; ${StudioUI.num(data.scan_truncated)} older files not checked, total unknown.`, `Alt-Serien ohne Index: ${StudioUI.num(shown)} gezeigt von ≥ ${StudioUI.num(found)} gefunden; ${StudioUI.num(data.scan_truncated)} ältere Dateien nicht geprüft, Gesamtzahl unbekannt.`);
  }
  if (typeof shown === "number" && typeof found === "number" && shown < found) {
    return expCopy(`Legacy series without index: cut off, ${StudioUI.num(shown)}/${StudioUI.num(found)} shown.`, `Alt-Serien ohne Index: gekürzt, ${StudioUI.num(shown)}/${StudioUI.num(found)} gezeigt.`);
  }
  return null;
}

// Pairs of one series as the answer counts them (completed / planned); never a sum.
function experimentPairs(result) {
  if (!result) return expCopy("Pair count unknown", "Paare unbekannt");
  if (!result.counts_as_result) return expCopy(`no result (${StudioUI.num(result.pairs_attempted)} of ${StudioUI.num(result.pairs_planned)} pairs started)`, `kein Ergebnis (${StudioUI.num(result.pairs_attempted)} von ${StudioUI.num(result.pairs_planned)} Paaren begonnen)`);
  return expCopy(`n/N ${StudioUI.num(result.pairs_completed)} / ${StudioUI.num(result.pairs_planned)} pairs (completed / planned)`, `n/N ${StudioUI.num(result.pairs_completed)} / ${StudioUI.num(result.pairs_planned)} Paare (abgeschlossen / geplant)`);
}

// The one-click result report of a stored run (#1929): the export route renders a single
// self-contained HTML file, or the JSON with the same numbers, from the stored run only.
// The UI only links there; the numbers are never recomputed in the browser.
function experimentExportHref(id, format) {
  return `/api/experiments/${encodeURIComponent(id)}/export?format=${format}`;
}

function experimentExportId(detail) {
  if (detail.experiment && detail.experiment.experiment_id) return detail.experiment.experiment_id;
  if (detail.experiment_id) return detail.experiment_id;
  return detail.result ? detail.result.series_id : null;
}

function experimentExportLinks(h, id) {
  return h("span", { class: "experiment-export" },
    h("a", { href: experimentExportHref(id, "html"), download: "", "aria-label": "Download HTML report" }, "HTML"),
    " · ",
    h("a", { href: experimentExportHref(id, "json"), download: "", "aria-label": "Download JSON report" }, "JSON"));
}

function experimentExport(h, detail) {
  const result = detail.result || {};
  const id = experimentExportId(detail);
  if (!result.counts_as_result || !id) return h("div", {});
  return h("div", { class: "experiment-export-block" },
    h("h4", {}, "Export report"),
    h("p", { class: "muted" }, "One self-contained file with the same numbers as this view, rendered from the stored run (SIMULATED_RESULT)."),
    h("div", { class: "actions" },
      h("a", { class: "btn", href: experimentExportHref(id, "html"), download: "" }, "HTML report"),
      h("a", { class: "btn", href: experimentExportHref(id, "json"), download: "" }, "JSON (same numbers)")));
}

function experimentRows(data) {
  return data.series.map((entry) => ({
    key: entry.experiment ? entry.experiment.experiment_id : entry.series_id,
    entry,
  }));
}

// The table of a listed series (#1661): 4-, 5- and 6-seat runs of the same question are separate
// cohorts, so each row names its size; a size the played games do not prove is named as such.
const EXPERIMENT_TABLE_CHECK_TEXT = {
  mismatch: expCopy("Table size unknown (plan and played games differ)", "Tischgröße unbekannt (Plan und gespielte Partien weichen ab)"),
  unreadable: expCopy("Table size unknown (seat count of the played games not readable)", "Tischgröße unbekannt (Sitzzahl der gespielten Partien nicht lesbar)"),
};
function experimentEntryTable(entry) {
  if (EXPERIMENT_TABLE_CHECK_TEXT[entry.table_size_check]) return EXPERIMENT_TABLE_CHECK_TEXT[entry.table_size_check];
  if (!Number.isInteger(entry.table_size) || entry.table_size < 2) return expCopy("Table size unknown", "Tischgröße unbekannt");
  const unobserved = entry.table_size_check === "unobserved";
  return expCopy(`${StudioUI.num(entry.table_size, 0)} seats${unobserved ? " (planned, not checked against games)" : ""}`, `${StudioUI.num(entry.table_size, 0)} Sitze${unobserved ? " (geplant, nicht an Partien geprüft)" : ""}`);
}

function experimentListTable(h, data, onOpen) {
  const rows = experimentRows(data).map(({ key, entry }) => {
    const exp = entry.experiment;
    return h("tr", {},
      h("td", {}, experimentDate(entry.created_at)),
      h("td", {}, exp ? exp.question : expCopy("Legacy series without a plan", "Alt-Serie ohne Plan")),
      h("td", {}, exp ? experimentPurpose(exp.purpose) : expCopy("Purpose unknown", "Zweck unbekannt")),
      h("td", {}, experimentEntryTable(entry)),
      h("td", { class: "num" }, experimentPairs(entry)),
      h("td", {}, expServer(entry.status_text)),
      h("td", {}, exp ? (exp.status === "withdrawn" ? (expServer(exp.status_text) || expCopy("withdrawn", "zurückgezogen")) : expServer(exp.decision_text)) : expCopy("no decision (legacy series)", "keine Entscheidung (Alt-Serie)")),
      h("td", {}, h("button", { type: "button", class: "small", onclick: () => onOpen(key) }, expCopy("View", "Ansehen")),
        entry.counts_as_result ? experimentExportLinks(h, key) : ""));
  });
  return h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, expCopy(["Created", "Question", "Purpose", "Table", "Pairs (n/N)", "Status", "Decision", ""], ["Angelegt", "Frage", "Zweck", "Tisch", "Paare (n/N)", "Status", "Entscheidung", ""]).map((label) => h("th", {}, label)))),
    h("tbody", {}, rows)));
}

function experimentMaturity(h, detail) {
  const befund = detail.reifegrad;
  if (!befund) return h("div", { class: "muted" }, expCopy(`Evidence maturity: ${expServer(detail.reifegrad_hinweis) || "no finding (unknown)"}`, `Reifegrad: ${detail.reifegrad_hinweis || "kein Befund (unbekannt)"}`));
  const other = !befund.stand || befund.stand.bezug !== "aktuell";
  const pairs = befund.n === null || befund.N === null ? expCopy("Pair count unknown", "Paare unbekannt") : `n/N ${StudioUI.num(befund.n)} / ${StudioUI.num(befund.N)} ${expServer(befund.bezug)}`;
  return h("div", { class: "evidence-row" },
    befund.stufe ? h("span", { class: "pill" }, expServer(befund.stufe_text)) : h("span", { class: "muted" }, expServer(befund.stufe_text)),
    h("div", {}, expCopy("Result (simulated): ", "Ergebnis (simuliert): ") + `${expServer(befund.urteil_text)} · ${pairs} · ${typeof befund.tisch_text === "string" && befund.tisch_text ? expServer(befund.tisch_text) : expCopy("Table size unknown", "Tischgröße unbekannt")}`),
    h("div", { class: other ? "muted" : "" },
      other ? h("span", { class: "pill warn" }, expCopy("other revision", "anderer Stand")) : null,
      other ? " " : "",
      befund.stand ? expServer(befund.stand.text) : expCopy("Revision unknown", "Stand unbekannt")),
    befund.empfehlungsfaehig
      ? h("div", {}, h("span", { class: "pill good" }, expCopy("eligible for recommendation", "empfehlungsfähig")))
      : h("div", { class: "muted" }, expCopy("not eligible for recommendation: ", "nicht empfehlungsfähig: ") + ((befund.empfehlungsfaehig_gruende || []).map(expServer).join("; ") || expCopy("reason unknown", "Grund unbekannt"))),
    ...(befund.hinweise || []).map((note) => h("div", { class: "muted" }, expServer(note))));
}

function experimentFinding(h, detail, zahlen) {
  const result = detail.result;
  const counted = Boolean(result && result.counts_as_result);
  const zahl = counted && zahlen ? zahlen.get(`series.${result.series_id}.difference_pp`) : undefined;
  const figure = !counted
    ? h("div", { class: "muted" }, expCopy(`not counted as a result (${result ? expServer(result.status_text) : "status unknown"})`, `nicht als Ergebnis gezählt (${result ? result.status_text : "Status unbekannt"})`))
    : zahl
      ? h("div", {}, expCopy("Difference (B − A): ", "Differenz (B − A): "), StudioZahl.knoten(h, zahl))
      : h("div", { class: "muted" }, expCopy("Difference (B − A): unknown (no valid figure in the number contract)", "Differenz (B − A): unbekannt (keine gültige Zahl im Zahl-Vertrag)"));
  return h("div", {},
    h("h4", {}, expCopy("Finding", "Befund")),
    h("p", { class: "note note-compact" }, EXPERIMENT_SIMULATED),
    h("div", {}, experimentPairs(result)),
    figure,
    experimentMaturity(h, detail),
    h("div", { class: "muted" }, expCopy(`Source: plan ${experimentText(detail.sources && detail.sources.plan)} · result ${experimentText(detail.sources && detail.sources.result)} · ${experimentText(expServer(detail.sources && detail.sources.index))}`, `Herkunft: Plan ${experimentText(detail.sources && detail.sources.plan)} · Ergebnis ${experimentText(detail.sources && detail.sources.result)} · ${experimentText(detail.sources && detail.sources.index)}`)));
}

// The table of the plan (#1661): its seat count from the resolved table; 4-, 5- and 6-seat
// experiments are separate cohorts (own Holm family, own base win rate 1/N), but only once the
// played games prove the size (result.table_size_check "consistent"): a mismatch or an
// unreadable table claims no cohort, a size no pair has checked yet is named as planned only.
function experimentTableText(detail) {
  const seats = detail && detail.table ? detail.table.seats : null;
  const check = detail && detail.result ? detail.result.table_size_check : undefined;
  if (EXPERIMENT_TABLE_CHECK_TEXT[check]) return expCopy(`Table: ${EXPERIMENT_TABLE_CHECK_TEXT[check]}`, `Tisch: ${EXPERIMENT_TABLE_CHECK_TEXT[check]}`);
  if (!Number.isInteger(seats) || seats < 2) return expCopy("Table: table size unknown", "Tisch: Tischgröße unbekannt");
  if (check !== "consistent") return expCopy(`Table: ${StudioUI.num(seats, 0)} seats (planned, not checked against games)`, `Tisch: ${StudioUI.num(seats, 0)} Sitze (geplant, nicht an Partien geprüft)`);
  return expCopy(`Table: ${StudioUI.num(seats, 0)} seats (chance baseline 1/${StudioUI.num(seats, 0)}, its own cohort)`, `Tisch: ${StudioUI.num(seats, 0)} Sitze (Zufallsbasis 1/${StudioUI.num(seats, 0)}, eigene Kohorte)`);
}

function experimentPlan(h, detail) {
  const plan = detail.plan;
  const [cls, text] = EXPERIMENT_PLAN_STATE[detail.plan_state] || ["pill warn", expCopy("Plan state unknown", "Plan-Zustand unbekannt")];
  const seeds = detail.seeds || {};
  const seedText = seeds.first === null || seeds.first === undefined
    ? expCopy("unknown", "unbekannt")
    : `${String(seeds.first)} ${expCopy("to", "bis")} ${seeds.last === null || seeds.last === undefined ? expCopy("unknown", "unbekannt") : String(seeds.last)} (${StudioUI.num(seeds.count)} Seeds)`; // seeds are ids: no thousands dots
  const decl = detail && detail.method_declaration && typeof detail.method_declaration === "object"
    ? detail.method_declaration
    : null;
  const modeKey = (decl && decl.mode) || (detail && detail.run_mode) || null;
  const modeMeta = EXPERIMENT_RUN_MODE_META[modeKey] || { cls: "pill", badge: "Unknown method" };
  const items = [
    h("div", {}, h("span", { class: cls }, text), " ", h("span", { class: modeMeta.cls }, expServer(decl && decl.badge) || modeMeta.badge)),
    decl && decl.summary ? h("div", { class: "muted" }, expCopy(`Method: ${expServer(decl.summary)}`, `Methode: ${decl.summary}`)) : null,
    h("div", {}, expCopy(`Purpose: ${experimentPurpose(detail.purpose)}`, `Zweck: ${experimentPurpose(detail.purpose)}`)),
    h("div", {}, `Seeds: ${seedText}`),
    h("div", {}, experimentTableText(detail)),
    h("div", {}, expCopy(`Seats tested: ${Array.isArray(detail.tested_seats) ? detail.tested_seats.map((seat) => StudioUI.num(seat + 1)).join(", ") : "unknown"}`, `Sitze getestet: ${Array.isArray(detail.tested_seats) ? detail.tested_seats.map((seat) => StudioUI.num(seat + 1)).join(", ") : "unbekannt"}`)),
    h("div", {}, expCopy(`Table hash: ${experimentShort(detail.table_hash)}`, `Tisch-Hash: ${experimentShort(detail.table_hash)}`)),
  ];
  if (plan) {
    items.push(
      h("div", {}, expCopy(`Kind: ${EXPERIMENT_KIND_TEXT[plan.question_kind] || "unknown"}`, `Art: ${EXPERIMENT_KIND_TEXT[plan.question_kind] || "unbekannt"}`)),
      h("div", {}, expCopy(`Budget: ${StudioUI.num(plan.budget_pairs)} pairs · look every ${StudioUI.num(plan.look_every_pairs)} pairs · stop rule ${experimentText(plan.stop_rule)}`, `Budget: ${StudioUI.num(plan.budget_pairs)} Paare · Look alle ${StudioUI.num(plan.look_every_pairs)} Paare · Stopp-Regel ${experimentText(plan.stop_rule)}`)),
      h("div", {}, expCopy(`Threshold: ${experimentPp(plan.threshold_pp)} · level ${StudioUI.num(plan.significance_level, 3)}`, `Schwelle: ${experimentPp(plan.threshold_pp)} · Niveau ${StudioUI.num(plan.significance_level, 3)}`)));
  } else {
    items.push(h("div", { class: "muted" }, expCopy("Plan not shown (not intact or legacy series).", "Plan nicht angezeigt (nicht intakt oder Alt-Serie).")));
  }
  return h("div", {}, h("h4", {}, "Plan"), ...items);
}

function experimentArms(h, detail, labels) {
  const roleText = { base: expCopy("Base (A)", "Basis (A)"), variant: expCopy("Variant (B)", "Variante (B)") };
  return h("div", {}, h("h4", {}, expCopy("Arms", "Arme")), h("div", { class: "table-wrap" }, h("table", {},
    h("thead", {}, h("tr", {}, expCopy(["Role", "Revision", "Deck hash"], ["Rolle", "Stand", "Deck-Hash"]).map((label) => h("th", {}, label)))),
    h("tbody", {}, (detail.arms || []).map((arm) => h("tr", {},
      h("td", {}, roleText[arm.role] || expCopy("unknown", "unbekannt")),
      h("td", {}, experimentStand(arm.revision_id, labels)),
      h("td", {}, experimentShort(arm.deck_hash))))))));
}

function experimentProvenance(h, detail) {
  const p = detail.provenance || {};
  const manifest = detail.run_manifest || {};
  const code = manifest.code_version || {};
  const codeText = code.git_commit || code.package_version || expCopy("unknown", "unbekannt");
  return h("div", { class: "muted" },
    expCopy(`Engine pin: ${experimentShort(p.engine_pin)} · Bridge JAR: ${experimentShort(p.bridge_jar_sha256)} · Bridge state: ${experimentText(p.bridge_state)} · Pilot fingerprint: ${experimentShort(p.pilot_fingerprint)} · Code: ${codeText} · Manifest: ${experimentShort(manifest.manifest_sha256)}`, `Engine-Pin: ${experimentShort(p.engine_pin)} · Bridge-JAR: ${experimentShort(p.bridge_jar_sha256)} · Bridge-Zustand: ${experimentText(p.bridge_state)} · Pilot-Fingerabdruck: ${experimentShort(p.pilot_fingerprint)} · Code: ${codeText} · Manifest: ${experimentShort(manifest.manifest_sha256)}`));
}

// Whether the route already says the server will refuse the adoption (main moved off the base).
function experimentAdoptRefused(detail) {
  const base = (detail.arms || []).find((arm) => arm.role === "base");
  return !base || detail.current_main_revision_id !== base.revision_id;
}

// The consequences of a decision, only from fields of the route.
function experimentConsequences(decision, detail, labels) {
  const arms = detail.arms || [];
  const base = arms.find((arm) => arm.role === "base");
  const variant = arms.find((arm) => arm.role === "variant");
  if (decision === "rejected") {
    return [
      expCopy(`The variant ${experimentStand(variant && variant.revision_id, labels)} is kept as a rejected revision.`, `Die Variante ${experimentStand(variant && variant.revision_id, labels)} bleibt als abgelehnter Stand erhalten.`),
      expCopy("Plan, series and finding stay saved; only the decision is recorded.", "Plan, Serie und Befund bleiben gespeichert; nur die Entscheidung wird vermerkt."),
      expCopy("main and the deck files stay unchanged.", "main und die Deck-Dateien bleiben unverändert."),
    ];
  }
  const lines = [
    expCopy(`main then points to the variant revision ${experimentStand(variant && variant.revision_id, labels)}.`, `main zeigt danach auf den Variantenstand ${experimentStand(variant && variant.revision_id, labels)}.`),
    expCopy("The click counts as the Owner's decision on the base (E15 Q2); no deck file is written.", "Der Klick gilt als Owner-Entscheid zur Basis (E15 Q2); keine Deck-Datei wird geschrieben."),
  ];
  if (!detail.result || !detail.result.counts_as_result) lines.push(expCopy("Without a counted finding the adoption is recorded as “untested”.", "Ohne gezählten Befund wird die Übernahme als „ungetestet“ vermerkt."));
  if (experimentAdoptRefused(detail)) {
    lines.push(expCopy("main is no longer at the base of this experiment: the server refuses the adoption, nothing is overwritten.", "main steht nicht mehr auf der Basis dieses Experiments: der Server lehnt die Übernahme ab, nichts wird überschrieben."));
  }
  return lines;
}

// Adopting moves main: an unsaved draft on main (this tab or stored on the server) would later
// put the old base back. While one exists, or the server will refuse anyway, "Ja, übernehmen"
// stays disabled and the panel says why.
async function experimentCheckDraft(detail, deps, lines, done, action = expCopy("Adopt", "Übernehmen")) {
  const h = deps.h;
  const reasons = [];
  if (action === expCopy("Adopt", "Übernehmen") && experimentAdoptRefused(detail)) reasons.push(expCopy("Adopting is blocked while main is not at the base.", "Übernehmen ist gesperrt, solange main nicht auf der Basis steht."));
  let open = Boolean(deps.localMainDraft && deps.localMainDraft());
  if (!open) {
    try {
      const found = await deps.api(`/api/decks/${encodeURIComponent(detail.deck_id)}/branches/main/draft`);
      open = Boolean(found && found.draft);
    } catch (error) {
      reasons.push(expCopy(`Cannot check the draft on main (${expError(error)}): ${action} stays blocked.`, `Entwurf auf main nicht prüfbar (${expError(error)}): ${action} bleibt gesperrt.`));
    }
  }
  if (open) reasons.push(expCopy("There is an unsaved draft on main; save or discard it first.", "Es gibt einen ungespeicherten Entwurf auf main; erst speichern oder verwerfen."));
  for (const reason of reasons) lines.append(h("li", { class: "bad" }, reason));
  done(reasons.length === 0);
}

// Take a decision back (#2486): the server restores main only while it still is the variant.
function experimentUndo(h, detail, deps) {
  const adopted = detail.experiment.decision === "adopted";
  const variant = (detail.arms || []).find((arm) => arm.role === "variant");
  const moved = adopted && (!variant || detail.current_main_revision_id !== variant.revision_id);
  const box = h("div", {});
  const showButton = () => {
    const items = [h("div", { class: "actions" }, h("button", { type: "button", disabled: moved, onclick: () => panel() }, expCopy("Undo decision …", "Entscheidung zurücknehmen …")))];
    if (moved) items.push(h("p", { class: "muted" }, expCopy("Undo blocked: main is no longer at the adopted variant.", "Zurücknehmen gesperrt: main steht nicht mehr auf der übernommenen Variante.")));
    box.replaceChildren(...items);
  };
  function panel() {
    const status = h("p", { class: "muted", role: "status" });
    const lines = h("ul", {}, [
      adopted ? expCopy("main then points to the revision before the adoption again.", "main zeigt danach wieder auf den Stand vor der Übernahme.") : expCopy("main and the deck files stay unchanged.", "main und die Deck-Dateien bleiben unverändert."),
      expCopy("The experiment is open again; plan, series and finding stay saved.", "Das Experiment ist wieder offen; Plan, Serie und Befund bleiben gespeichert."),
      expCopy("Date and note of the decision then remain only in decision.json, until the next decision.", "Datum und Notiz der Entscheidung stehen danach nur noch in decision.json, bis zur nächsten Entscheidung."),
    ].map((line) => h("li", {}, line)));
    let sending = false;
    let blocked = adopted; // until the draft check below has answered
    const cancel = h("button", { type: "button", onclick: () => { if (!sending) showButton(); } }, expCopy("Cancel", "Abbrechen"));
    const yesUndo = h("button", {
      type: "button",
      disabled: blocked,
      onclick: async () => {
        if (sending || blocked) return;
        sending = true;
        yesUndo.disabled = true;
        cancel.disabled = true;
        try {
          await deps.api(`/api/experiments/${encodeURIComponent(detail.experiment_id)}/undo`, "POST");
        } catch (error) {
          sending = false;
          yesUndo.disabled = false;
          cancel.disabled = false;
          status.replaceChildren(expError(error));
          return;
        }
        try {
          await deps.onDecided(adopted ? "adoption-undone" : "undone");
        } catch (error) {
          status.replaceChildren(expCopy(`Decision undone, view not reloaded: ${expError(error)}`, `Entscheidung zurückgenommen, Ansicht nicht neu geladen: ${StudioUI.germanError(error)}`));
        }
      },
    }, expCopy("Yes, undo", "Ja, zurücknehmen"));
    box.replaceChildren(h("div", { class: "note", role: "group", "aria-label": expCopy("Confirm undo", "Zurücknehmen bestätigen") },
      h("b", {}, expCopy("Undo the decision?", "Entscheidung zurücknehmen?")),
      lines,
      h("div", { class: "actions" }, yesUndo, cancel),
      status));
    if (!adopted) return null;
    return experimentCheckDraft(detail, deps, lines, (ok) => { blocked = !ok; yesUndo.disabled = !ok; }, expCopy("Undo", "Zurücknehmen"));
  }
  showButton();
  return box;
}

function experimentDecision(h, detail, labels, deps) {
  const exp = detail.experiment;
  if (!exp) return h("div", {}, h("h4", {}, expCopy("Decision", "Entscheidung")), h("p", { class: "muted" }, expCopy("Legacy series without a plan: no decision possible.", "Alt-Serie ohne Plan: keine Entscheidung möglich.")));
  if (exp.status === "withdrawn" || detail.status === "withdrawn") {
    return h("div", {}, h("h4", {}, expCopy("Decision", "Entscheidung")),
      h("p", { class: "muted" }, expCopy("Plan withdrawn: seeds released, not part of the Holm family.", "Plan zurückgezogen: Seeds freigegeben, nicht Teil der Holm-Familie.")));
  }
  if (exp.decision !== "open") {
    return h("div", {}, h("h4", {}, expCopy("Decision", "Entscheidung")),
      h("p", {}, expCopy(`${expServer(exp.decision_text)} on ${experimentDate(exp.decision_at)}`, `${exp.decision_text} am ${experimentDate(exp.decision_at)}`)),
      exp.decision_note ? h("p", { class: "muted" }, expCopy(`Note: ${exp.decision_note}`, `Notiz: ${exp.decision_note}`)) : null,
      ["adopted", "rejected"].includes(exp.decision) ? experimentUndo(h, detail, deps) : null);
  }
  const canWithdraw = detail.withdrawable === true;
  const withdrawReasons = Array.isArray(detail.withdraw_blocked_reasons) ? detail.withdraw_blocked_reasons : [];
  const box = h("div", {});
  const showChoice = () => {
    const controls = [
      h("button", { type: "button", onclick: () => confirmPanel("adopted") }, expCopy("Adopt …", "Übernehmen …")),
      h("button", { type: "button", onclick: () => confirmPanel("rejected") }, expCopy("Reject …", "Verwerfen …")),
    ];
    if (canWithdraw) {
      controls.push(h("button", { type: "button", onclick: () => withdrawPanel() }, expCopy("Withdraw plan …", "Plan zurückziehen …")));
    }
    const items = [h("div", { class: "actions" }, ...controls)];
    if (!canWithdraw && withdrawReasons.length) {
      items.push(h("p", { class: "muted" }, expCopy("Withdrawing the plan is blocked: ", "Plan zurückziehen gesperrt: ") + withdrawReasons.map(expServer).join("; ")));
    }
    box.replaceChildren(...items);
  };
  function confirmPanel(decision) {
    const note = h("textarea", { name: "experiment-decision-note", rows: 2, "aria-label": expCopy("Note on the decision (may be empty)", "Notiz zur Entscheidung (darf leer sein)"), placeholder: expCopy("Note (may be empty)", "Notiz (darf leer sein)") });
    const status = h("p", { class: "muted", role: "status" });
    const lines = h("ul", {}, experimentConsequences(decision, detail, labels).map((line) => h("li", {}, line)));
    let sending = false;
    let blocked = decision === "adopted"; // until the draft check below has answered
    const cancel = h("button", { type: "button", onclick: () => { if (!sending) showChoice(); } }, expCopy("Cancel", "Abbrechen"));
    const yes = h("button", {
      type: "button",
      class: decision === "adopted" ? "primary" : "",
      disabled: blocked,
      onclick: async () => {
        if (sending || blocked) return; // one POST per confirmation, never while blocked
        sending = true;
        yes.disabled = true;
        cancel.disabled = true;
        try {
          await deps.api(`/api/experiments/${encodeURIComponent(detail.experiment_id)}/decision`, "POST", { decision, note: note.value || "" });
        } catch (error) {
          sending = false;
          yes.disabled = false;
          cancel.disabled = false;
          status.replaceChildren(expError(error));
          return;
        }
        try {
          await deps.onDecided(decision);
        } catch (error) { // recorded on the server; only reloading the view failed
          status.replaceChildren(expCopy(`Decision saved, view not reloaded: ${expError(error)}`, `Entscheidung gespeichert, Ansicht nicht neu geladen: ${StudioUI.germanError(error)}`));
        }
      },
    }, decision === "adopted" ? expCopy("Yes, adopt", "Ja, übernehmen") : expCopy("Yes, reject", "Ja, verwerfen"));
    box.replaceChildren(h("div", { class: "note", role: "group", "aria-label": expCopy("Confirm decision", "Entscheidung bestätigen") },
      h("b", {}, decision === "adopted" ? expCopy("Adopt the variant?", "Variante übernehmen?") : expCopy("Reject the variant?", "Variante verwerfen?")),
      lines,
      note,
      h("div", { class: "actions" }, yes, cancel),
      status));
    if (decision === "adopted") return experimentCheckDraft(detail, deps, lines, (ok) => { blocked = !ok; yes.disabled = !ok; });
    return null;
  }
  function withdrawPanel() {
    const note = h("textarea", { name: "experiment-withdraw-note", rows: 2, "aria-label": expCopy("Note on withdrawing (may be empty)", "Notiz zum Zurückziehen (darf leer sein)"), placeholder: expCopy("Note (may be empty)", "Notiz (darf leer sein)") });
    const status = h("p", { class: "muted", role: "status" });
    const lines = h("ul", {}, [
      expCopy("The plan is marked as withdrawn and stays visible in the history.", "Der Plan wird als zurückgezogen markiert und bleibt im Verlauf sichtbar."),
      expCopy("Released seeds may be used for new confirmations.", "Freigegebene Seeds dürfen für neue Bestätigungen verwendet werden."),
      expCopy("The plan no longer counts toward the Holm family.", "Der Plan zählt nicht mehr zur Holm-Familie."),
    ].map((line) => h("li", {}, line)));
    let sending = false;
    const cancel = h("button", { type: "button", onclick: () => { if (!sending) showChoice(); } }, expCopy("Cancel", "Abbrechen"));
    const yesWithdraw = h("button", {
      type: "button",
      onclick: async () => {
        if (sending) return;
        sending = true;
        yesWithdraw.disabled = true;
        cancel.disabled = true;
        try {
          await deps.api(`/api/experiments/${encodeURIComponent(detail.experiment_id)}/withdraw`, "POST", { note: note.value || "" });
        } catch (error) {
          sending = false;
          yesWithdraw.disabled = false;
          cancel.disabled = false;
          status.replaceChildren(expError(error));
          return;
        }
        try {
          await deps.onDecided("withdrawn");
        } catch (error) {
          status.replaceChildren(expCopy(`Plan withdrawn, view not reloaded: ${expError(error)}`, `Plan zurückgezogen, Ansicht nicht neu geladen: ${StudioUI.germanError(error)}`));
        }
      },
    }, expCopy("Yes, withdraw plan", "Ja, Plan zurückziehen"));
    box.replaceChildren(h("div", { class: "note", role: "group", "aria-label": expCopy("Confirm withdrawing the plan", "Plan zurückziehen bestätigen") },
      h("b", {}, expCopy("Withdraw the plan?", "Plan zurückziehen?")),
      lines,
      note,
      h("div", { class: "actions" }, yesWithdraw, cancel),
      status));
  }
  showChoice();
  return h("div", {}, h("h4", {}, expCopy("Decision", "Entscheidung")), h("p", { class: "muted" }, expCopy("open: nothing is adopted or rejected automatically.", "offen: nichts wird automatisch übernommen oder verworfen.")), box);
}

function experimentDetailView(h, detail, ctx) {
  return h("div", { class: "experiment-detail" },
    h("h3", {}, detail.legacy ? expServer(detail.question) : detail.question),
    experimentStory(h, detail, ctx),
    experimentPlan(h, detail),
    experimentArms(h, detail, ctx.labels),
    experimentProvenance(h, detail),
    experimentFinding(h, detail, ctx.zahlen),
    experimentDecideBlock(h, detail, ctx),
    experimentDecision(h, detail, ctx.labels, ctx),
    experimentExport(h, detail));
}

async function experimentOpen(target, key, ctx) {
  const { h } = ctx;
  const token = (ctx.openSeq.n += 1); // a late answer for an earlier click never covers a later one
  target.replaceChildren(h("p", { class: "muted" }, expCopy("Loading …", "lädt …")));
  let detail = null;
  try {
    detail = await ctx.api(`/api/experiments/${encodeURIComponent(key)}`);
  } catch (error) {
    if (token !== ctx.openSeq.n) return;
    target.replaceChildren(h("p", { class: "muted" }, error && error.status === 404
      ? expCopy("not in the index (older series): visible only after the index is rebuilt; nothing is rebuilt automatically.", "nicht im Index (ältere Serie): erst nach einem Neuaufbau des Index sichtbar; nichts wird automatisch neu aufgebaut.")
      : expError(error)));
    return;
  }
  if (token !== ctx.openSeq.n) return;
  target.replaceChildren(experimentDetailView(h, detail, ctx));
}

async function renderExperiments(slot, historyRows, deps) {
  const { h } = deps;
  const title = h("h3", {}, expCopy("Experiments of this deck", "Experimente dieses Decks"));
  const labels = new Map((historyRows || []).map((row) => [row.revision_id, expCopy(`Revision ${experimentDate(row.created_at)}${row.branch ? ` (${row.branch})` : ""}`, `Stand ${experimentDate(row.created_at)}${row.branch ? ` (${row.branch})` : ""}`)]));
  const load = async () => {
    slot.replaceChildren(title, h("p", { class: "muted" }, expCopy("Loading …", "lädt …")));
    let data = null;
    try {
      data = await deps.api(`/api/decks/${encodeURIComponent(deps.deckId)}/series`);
    } catch (error) {
      slot.replaceChildren(title, h("p", { class: "muted" }, expCopy(`Experiments could not be read (unknown, not zero): ${expError(error)}`, `Experimente konnten nicht gelesen werden (unbekannt, nicht 0): ${StudioUI.germanError(error)}`)));
      return;
    }
    const detailBox = h("div", {});
    const ctx = { ...deps, labels, zahlen: StudioZahl.index(data.zahlen), openSeq: { n: 0 } };
    const legacy = experimentLegacyNote(data);
    slot.replaceChildren(title,
      h("p", { class: "note note-compact" }, EXPERIMENT_SIMULATED, legacy ? ` ${legacy}` : ""),
      data.series.length ? experimentListTable(h, data, (key) => experimentOpen(detailBox, key, ctx)) : h("p", { class: "muted" }, expCopy("no experiment saved", "kein Experiment gespeichert")),
      detailBox);
  };
  slot.replaceChildren(title, h("button", { type: "button", class: "small", onclick: load }, expCopy("Show experiments", "Experimente anzeigen")));
}

if (typeof module !== "undefined") {
  module.exports = { renderExperiments, experimentDetailView, experimentListTable, experimentLegacyNote, experimentConsequences, experimentPairs, experimentOpen, experimentTableText, experimentEntryTable, experimentStory, experimentDecideBlock, experimentExport, experimentExportHref, experimentExportLinks };
}
