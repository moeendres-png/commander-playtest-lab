"use strict";
// Mission Control (Bold-UX S1): one stage for running series within the records returned — paired
// comparisons and batch series side by side, each as a live card with progress, the current
// interim figures, the pace and a stop action. Display only: every figure comes from the job
// payloads the server already publishes, the pace comes from the existing helpers
// (pairedPaceEta in paired.js, batchPaceEta below) — nothing is derived here that the
// series monitors do not also show, and nothing here is a decision: interim figures are
// descriptive only (the sequential-look grammar of paired.js), a verdict exists only at a
// planned look or at the end of a series. Simulation results (SIMULATED_RESULT) never count
// for the tier list. The pure model block between the markers is sliced by the unit tests;
// the renderer below it owns the polling.

// BEGIN mission-control
function missionCopy(english, german) {
  return typeof StudioLocale !== "undefined" && StudioLocale.language === "de" ? german : english;
}
function missionKnown(v) {
  return v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
}
const MISSION_PACE_MIN_SECONDS = 10; // a start time of one second resolution says nothing below this
// Games per hour and the time left, over the games this run played since its own start. Anything
// that is missing, not yet measurable or not plausible is null (shown as "unbekannt"), never 0.
function batchPaceEta(b) {
  const none = { perHour: null, etaSeconds: null, done: null, seconds: null };
  if (!b || !b.run_started_at || !b.observed_at) return none;
  if (!missionKnown(b.games_played) || !missionKnown(b.games_played_at_run_start) || !missionKnown(b.games_planned)) return none;
  const seconds = (Date.parse(b.observed_at) - Date.parse(b.run_started_at)) / 1000;
  const done = Number(b.games_played) - Number(b.games_played_at_run_start);
  if (!Number.isFinite(seconds) || seconds < MISSION_PACE_MIN_SECONDS || !(done >= 1)) return none;
  const perSecond = done / seconds;
  // games that failed are not played again in this run: they are no games left.
  // When run_seeds_planned is present (#1828 resumed ETA), count against this run's scheduled seeds
  // so previously-failed re-queued seeds are never subtracted from remaining work.
  const failedRaw = b.interim_summary && missionKnown(b.interim_summary.games_failed) ? b.interim_summary.games_failed : b.games_failed;
  if (!missionKnown(failedRaw)) return none;
  const left = missionKnown(b.run_seeds_planned)
    ? Math.max(0, Number(b.run_seeds_planned) - done - Number(failedRaw))
    : Math.max(0, Number(b.games_planned) - Number(b.games_played) - Number(failedRaw));
  return { perHour: perSecond * 3600, etaSeconds: left / perSecond, done, seconds };
}
function missionIsRunning(job) {
  return !!job && (job.status === "running" || job.status === "pending");
}
function missionPp(v) {
  return missionKnown(v) ? `${Number(v) > 0 ? "+" : ""}${StudioUI.num(v, 1)} pp` : missionCopy("unknown", "unbekannt");
}
function missionPpInterval(iv) {
  return Array.isArray(iv) && iv.length === 2 && missionKnown(iv[0]) && missionKnown(iv[1])
    ? `[${missionPp(iv[0])}; ${missionPp(iv[1])}]`
    : null;
}
// Duration words for a number of seconds a pace helper derived; follows StudioLocale (EN default, DE switchable).
function missionDurationText(seconds) {
  if (!missionKnown(seconds)) return missionCopy("unknown", "unbekannt");
  const total = Math.max(0, Math.round(Number(seconds)));
  if (total < 60) return missionCopy(`about ${total} s`, `etwa ${total} s`);
  const minutes = Math.round(total / 60);
  if (minutes < 60) return missionCopy(`about ${minutes} min`, `etwa ${minutes} Min.`);
  return missionCopy(`about ${Math.floor(minutes / 60)} h ${minutes % 60} min`, `etwa ${Math.floor(minutes / 60)} Std. ${minutes % 60} Min.`);
}
function missionPaceModel(pace) {
  if (!pace || !missionKnown(pace.perHour)) return null;
  return {
    perHour: Number(pace.perHour),
    etaSeconds: missionKnown(pace.etaSeconds) ? Number(pace.etaSeconds) : null,
  };
}
// The live delta of a paired job, with the honesty class it carries: the sequential look
// view when the server sent one (decision interval at the look level, still no decision),
// else the descriptive interim comparison (95 % interval, descriptive only), else unknown.
function missionPairedDelta(job) {
  const look = job && job.interim && typeof job.interim === "object" ? job.interim : null;
  const mode = job?.seed_plan?.run_mode;
  if (mode === "decide" && look && missionKnown(look.difference_pp)) {
    return {
      kind: "look",
      differencePp: Number(look.difference_pp),
      intervalPp: Array.isArray(look.decision_ci_pp) ? look.decision_ci_pp : null,
      levelPct: missionKnown(look.decision_level_pct) ? Number(look.decision_level_pct) : null,
      pairsCompleted: missionKnown(look.pairs_completed) ? Number(look.pairs_completed) : null,
      pairsAttempted: missionKnown(look.pairs_attempted) ? Number(look.pairs_attempted) : null,
      pairsCensored: missionKnown(look.pairs_censored) ? Number(look.pairs_censored) : null,
      pairsPlanned: missionKnown(look.pairs_budget) ? Number(look.pairs_budget) : null,
    };
  }
  const cmp =
    job && job.interim_comparison && typeof job.interim_comparison === "object"
      ? job.interim_comparison
      // An older record may have only a look object; its unadjusted interval is still descriptive.
      : !["decide", "estimate", "explore"].includes(mode) ? look : null;
  if (cmp && missionKnown(cmp.difference_pp)) {
    return {
      kind: "descriptive",
      differencePp: Number(cmp.difference_pp),
      intervalPp: Array.isArray(cmp.difference_ci95_pp) ? cmp.difference_ci95_pp : null,
      levelPct: 95,
      pairsCompleted: missionKnown(cmp.pairs_completed) ? Number(cmp.pairs_completed) : null,
      pairsPlanned: missionKnown(cmp.pairs_budget) ? Number(cmp.pairs_budget) : null,
    };
  }
  return null;
}
// Table and seed identity only come from each record's own published fields.
function missionTableSize(value) {
  return Number.isInteger(value) && value >= 2 && value <= 8 ? value : null;
}
function missionBatchIdentity(batch) {
  const seed = Array.isArray(batch.seeds) ? batch.seeds[0] : null;
  return { tableSize: missionTableSize(batch.table_size), firstSeed: Number.isSafeInteger(seed) ? seed : null };
}
function missionPairedIdentity(job) {
  // A rotation length can be one even at a large table. Use only the recorded seed plan.
  const { player_count: seats, run_mode: mode } = job.seed_plan || {};
  return {
    tableSize: missionTableSize(seats),
    firstSeed: Number.isSafeInteger(job.seed_plan?.first_seed) ? job.seed_plan.first_seed : null,
    method: ["decide", "estimate", "explore"].includes(mode) ? mode : null,
  };
}
function missionPairedCardModel(job) {
  const pace = typeof pairedPaceEta === "function" ? missionPaceModel(pairedPaceEta(job)) : null;
  const attempted = missionKnown(job.pairs_attempted) ? Number(job.pairs_attempted) : null;
  const budget = missionKnown(job.budget_pairs) ? Number(job.budget_pairs) : null;
  return {
    kind: "paired",
    id: String(job.series_id || ""),
    pod: job.pod ? String(job.pod) : null,
    ...missionPairedIdentity(job),
    status: String(job.status || ""),
    refsLine:
      job.base_ref || job.variant_ref
        ? `${job.base_ref || missionCopy("unknown", "unbekannt")} → ${job.variant_ref || missionCopy("unknown", "unbekannt")}`
        : null,
    progressDone: attempted,
    progressPlanned: budget,
    progressUnit: missionCopy("pairs attempted", "Paare versucht"),
    progressPct:
      attempted !== null && budget ? Math.min(100, Math.round((100 * attempted) / budget)) : null,
    delta: missionPairedDelta(job),
    interim: null,
    pace,
  };
}
function missionBatchCardModel(batch) {
  const pace = typeof batchPaceEta === "function" ? missionPaceModel(batchPaceEta(batch)) : null;
  const part =
    batch && batch.interim_summary && typeof batch.interim_summary === "object"
      ? batch.interim_summary
      : null;
  const played = missionKnown(batch.games_played) ? Number(batch.games_played) : null;
  const planned = missionKnown(batch.games_planned) ? Number(batch.games_planned) : null;
  const failed = missionKnown(batch.games_failed) ? Number(batch.games_failed) : 0;
  const cancelled = missionKnown(batch.games_cancelled) ? Number(batch.games_cancelled) : 0;
  // the batch monitor's bar counts every game that is settled for this run (played, failed
  // or cancelled); the card shows the same accounting, capped at the plan.
  const accounted = played === null ? null : played + failed + cancelled;
  let interim = null;
  if (part) {
    const ci = part.confidence_interval_95 || {};
    const decided = missionKnown(part.games_decided) ? Number(part.games_decided) : null;
    interim = {
      winRatePercent:
        decided !== null && decided > 0 && missionKnown(part.win_rate_percent)
          ? Number(part.win_rate_percent)
          : null,
      intervalPercent:
        missionKnown(ci.lower_percent) && missionKnown(ci.upper_percent)
          ? [Number(ci.lower_percent), Number(ci.upper_percent)]
          : null,
      decided,
      completed: missionKnown(part.games_completed) ? Number(part.games_completed) : null,
      planned: missionKnown(part.games_planned) ? Number(part.games_planned) : null,
    };
  }
  return {
    kind: "batch",
    ...missionBatchIdentity(batch),
    id: String(batch.batch_id || ""),
    pod: batch.pod ? String(batch.pod) : null,
    status: String(batch.status || ""),
    refsLine: batch.deck_id ? `Deck ${batch.deck_id}` : null,
    progressDone: accounted === null || planned === null ? null : Math.min(accounted, planned),
    progressPlanned: planned,
    progressUnit: missionCopy("games", "Partien"),
    progressPct:
      accounted !== null && planned
        ? Math.min(100, Math.round((100 * accounted) / planned))
        : null,
    delta: null,
    interim,
    pace,
  };
}
function missionIsFinished(job) {
  return (
    !!job &&
    !missionIsRunning(job) &&
    (job.status === "completed" ||
      job.status === "cancelled" ||
      job.status === "failed" ||
      job.status === "interrupted")
  );
}
function missionRecentBatchModel(batch) {
  const summary =
    batch && batch.summary && typeof batch.summary === "object" ? batch.summary : null;
  const completed =
    summary && missionKnown(summary.games_completed)
      ? Number(summary.games_completed)
      : missionKnown(batch.games_completed)
        ? Number(batch.games_completed)
        : null;
  const planned =
    summary && missionKnown(summary.games_planned)
      ? Number(summary.games_planned)
      : missionKnown(batch.games_planned)
        ? Number(batch.games_planned)
        : null;
  const failed =
    summary && missionKnown(summary.games_failed)
      ? Number(summary.games_failed)
      : missionKnown(batch.games_failed)
        ? Number(batch.games_failed)
        : null;
  const cancelled =
    summary && missionKnown(summary.games_cancelled)
      ? Number(summary.games_cancelled)
      : missionKnown(batch.games_cancelled)
        ? Number(batch.games_cancelled)
        : null;
  const decided = summary && missionKnown(summary.games_decided) ? Number(summary.games_decided) : null;
  const ci =
    summary && summary.confidence_interval_95 && typeof summary.confidence_interval_95 === "object"
      ? summary.confidence_interval_95
      : null;
  const winRatePercent =
    summary && decided !== null && decided > 0 && missionKnown(summary.win_rate_percent)
      ? Number(summary.win_rate_percent)
      : null;
  const intervalPercent =
    ci && missionKnown(ci.lower_percent) && missionKnown(ci.upper_percent)
      ? [Number(ci.lower_percent), Number(ci.upper_percent)]
      : null;
  const meanRounds =
    summary && missionKnown(summary.mean_rounds) ? Number(summary.mean_rounds) : null;
  const ident = missionBatchIdentity(batch);
  const outsideSeatRange =
    batch.outside_qualified_seat_range === true ||
    summary?.outside_qualified_seat_range === true ||
    (ident.tableSize !== null && ident.tableSize !== 4);
  const rawCovered =
    summary && typeof summary.covered_by_sealed_epoch === "boolean"
      ? summary.covered_by_sealed_epoch
      : typeof batch.covered_by_sealed_epoch === "boolean"
        ? batch.covered_by_sealed_epoch
        : null;
  const covered = outsideSeatRange && rawCovered !== null ? false : rawCovered;
  return {
    kind: "batch",
    ...ident,
    id: String(batch.batch_id || ""),
    pod: batch.pod ? String(batch.pod) : null,
    status: String(batch.status || ""),
    refsLine: batch.deck_id ? `Deck ${batch.deck_id}` : null,
    completed,
    attempted: null,
    planned,
    failed,
    cancelled,
    decided,
    winRatePercent,
    intervalPercent,
    meanRounds,
    differencePp: null,
    differenceCi95Pp: null,
    answer: null,
    verdict: null,
    isPartial: batch.status === "cancelled" || batch.status === "interrupted",
    coveredBySealedEpoch: covered,
    outsideQualifiedSeatRange: outsideSeatRange,
    endedAt: batch.ended_at ? String(batch.ended_at) : null,
    startedAt: batch.started_at ? String(batch.started_at) : null,
    createdAt: batch.created_at ? String(batch.created_at) : null,
  };
}
function missionRecentPairedModel(job) {
  const res = job && job.result && typeof job.result === "object" ? job.result : null;
  const cmp =
    !res && job && job.interim_comparison && typeof job.interim_comparison === "object"
      ? job.interim_comparison
      : null;
  const src = res || cmp;
  const completed =
    src && missionKnown(src.pairs_completed) ? Number(src.pairs_completed) : null;
  const attempted = missionKnown(job.pairs_attempted) ? Number(job.pairs_attempted) : null;
  const planned = missionKnown(job.budget_pairs) ? Number(job.budget_pairs) : null;
  const differencePp =
    src && missionKnown(src.difference_pp) ? Number(src.difference_pp) : null;
  const differenceCi95Pp =
    src && Array.isArray(src.difference_ci95_pp) && src.difference_ci95_pp.length === 2
      ? src.difference_ci95_pp
      : null;
  const mode = job.seed_plan?.run_mode;
  const isPartial = Boolean((!res && cmp) || job.summary_partial === true);
  const answer = mode === "decide" && !isPartial && res && typeof res.answer === "string" && res.answer ? res.answer : null;
  const verdict = mode === "decide" && !isPartial && res && res.verdict && typeof res.verdict === "object" ? res.verdict : null;
  const ident = missionPairedIdentity(job);
  const outsideSeatRange =
    job.outside_qualified_seat_range === true ||
    res?.outside_qualified_seat_range === true ||
    (ident.tableSize !== null && ident.tableSize !== 4);
  const rawCovered =
    typeof job.covered_by_sealed_epoch === "boolean"
      ? job.covered_by_sealed_epoch
      : res && typeof res.covered_by_sealed_epoch === "boolean"
        ? res.covered_by_sealed_epoch
        : null;
  const covered = outsideSeatRange && rawCovered !== null ? false : rawCovered;
  return {
    kind: "paired",
    id: String(job.series_id || ""),
    pod: job.pod ? String(job.pod) : null,
    ...ident,
    status: String(job.status || ""),
    refsLine:
      job.base_ref || job.variant_ref
        ? `${job.base_ref || missionCopy("unknown", "unbekannt")} → ${job.variant_ref || missionCopy("unknown", "unbekannt")}`
        : null,
    completed,
    attempted,
    planned,
    failed: null,
    cancelled: null,
    decided: null,
    winRatePercent: null,
    intervalPercent: null,
    meanRounds: null,
    differencePp,
    differenceCi95Pp,
    answer,
    verdict,
    noDecision: mode === "decide" && res?.status === "NOT_DECIDED",
    censoringStop: res?.stop_reason === "CENSORING_LIMIT" || res?.stop_reason === "ASYMMETRIC_CENSORING",
    methodUnknown: mode !== "decide" && mode !== "estimate" && mode !== "explore",
    isPartial,
    coveredBySealedEpoch: covered,
    outsideQualifiedSeatRange: outsideSeatRange,
    endedAt: job.ended_at ? String(job.ended_at) : null,
    startedAt: job.started_at ? String(job.started_at) : null,
    createdAt: job.created_at ? String(job.created_at) : null,
  };
}
function missionRecentCards(pairedList, batchList, limit = 5) {
  const maxItems = Number.isInteger(limit) && limit >= 0 ? limit : 5;
  const cards = [];
  for (const job of Array.isArray(pairedList) ? pairedList : []) {
    if (missionIsFinished(job)) cards.push(missionRecentPairedModel(job));
  }
  for (const batch of Array.isArray(batchList) ? batchList : []) {
    if (missionIsFinished(batch)) cards.push(missionRecentBatchModel(batch));
  }
  cards.sort((a, b) => {
    const ta = a.endedAt || a.startedAt || a.createdAt || "";
    const tb = b.endedAt || b.startedAt || b.createdAt || "";
    return tb.localeCompare(ta) || b.id.localeCompare(a.id);
  });
  return cards.slice(0, maxItems);
}
function missionCards(pairedList, batchList) {
  const cards = [];
  for (const job of Array.isArray(pairedList) ? pairedList : []) {
    if (missionIsRunning(job)) cards.push(missionPairedCardModel(job));
  }
  for (const batch of Array.isArray(batchList) ? batchList : []) {
    if (missionIsRunning(batch)) cards.push(missionBatchCardModel(batch));
  }
  return cards;
}
// Filter the whole returned snapshot before applying the five-card reading window.
function missionStudyView(paired, batches, filter) {
  const matches = (c) => filter === "large" ? c.tableSize === 7 || c.tableSize === 8
    : filter === "unknown" ? c.tableSize === null
    : filter === "all" || c.tableSize === Number(filter);
  const active = missionCards(paired, batches);
  const history = missionRecentCards(paired, batches, Number.MAX_SAFE_INTEGER);
  const matching = history.filter(matches);
  return {active: active.filter(matches), recent: matching.slice(0, 5),
    activeTotal: active.length, recentTotal: history.length, recentMatches: matching.length};
}
// END mission-control

const MISSION_POLL_MS = 2500;
let missionTimer = null;
let missionGeneration = 0;

function missionDeltaText(model) {
  const d = model.delta;
  if (!d) return missionCopy("Interim difference: unknown (no interim published yet).", "Zwischendifferenz: unbekannt (noch kein Zwischenstand veröffentlicht).");
  const iv = missionPpInterval(d.intervalPp);
  if (d.kind === "look") {
    const count = n => Number.isSafeInteger(n) && n >= 0 ? StudioUI.num(n, 0) : missionCopy("unknown", "unbekannt");
    const counts = missionCopy(
      `Last look: ${count(d.pairsCompleted)}/${count(d.pairsAttempted)} pairs evaluated · ${count(d.pairsCensored)} censored.`,
      `Letzter Look: ${count(d.pairsCompleted)}/${count(d.pairsAttempted)} Paare ausgewertet · ${count(d.pairsCensored)} zensiert.`,
    );
    const level = d.levelPct !== null ? missionCopy(` at the ${StudioUI.num(d.levelPct, 1)} % look level`, ` auf dem ${StudioUI.num(d.levelPct, 1)}-%-Look-Niveau`) : "";
    return missionCopy(
      `Interim difference (B − A): ${missionPp(d.differencePp)}${iv ? ` · decision interval${level} ${iv}` : ""} — preliminary, no decision. ${counts}`,
      `Zwischendifferenz (B − A): ${missionPp(d.differencePp)}${iv ? ` · Entscheidungsintervall${level} ${iv}` : ""} — vorläufig, kein Entscheid. ${counts}`,
    );
  }
  return missionCopy(
    `Interim difference (B − A): ${missionPp(d.differencePp)}${iv ? ` · 95 % CI ${iv}` : ""} — descriptive only, no decision.`,
    `Zwischendifferenz (B − A): ${missionPp(d.differencePp)}${iv ? ` · 95-%-KI ${iv}` : ""} — nur beschreibend, kein Entscheid.`,
  );
}
function missionInterimText(model) {
  const part = model.interim;
  if (!part) return missionCopy("Interim rate: unknown (no interim published yet).", "Zwischenrate: unbekannt (noch kein Zwischenstand veröffentlicht).");
  if (part.winRatePercent === null) {
    return missionCopy(
      `Win rate seat 1: unknown (no decided game yet) · ${part.completed !== null ? StudioUI.num(part.completed, 0) : "unknown"} of ${part.planned !== null ? StudioUI.num(part.planned, 0) : "unknown"} games completed.`,
      `Siegrate Sitz 1: unbekannt (noch keine entschiedene Partie) · ${part.completed !== null ? StudioUI.num(part.completed, 0) : "unbekannt"} von ${part.planned !== null ? StudioUI.num(part.planned, 0) : "unbekannt"} Partien abgeschlossen.`,
    );
  }
  const iv =
    part.intervalPercent !== null
      ? missionCopy(
          ` · 95 % Wilson interval [${StudioUI.num(part.intervalPercent[0], 1)} %, ${StudioUI.num(part.intervalPercent[1], 1)} %]`,
          ` · 95-%-Wilson-Intervall [${StudioUI.num(part.intervalPercent[0], 1)} %, ${StudioUI.num(part.intervalPercent[1], 1)} %]`,
        )
      : "";
  return missionCopy(
    `Win rate seat 1: ${StudioUI.num(part.winRatePercent, 1)} % (${StudioUI.num(part.decided, 0)} decided games)${iv} — descriptive only, no decision.`,
    `Siegrate Sitz 1: ${StudioUI.num(part.winRatePercent, 1)} % (${StudioUI.num(part.decided, 0)} entschiedene Partien)${iv} — nur beschreibend, kein Entscheid.`,
  );
}
function missionPaceText(model) {
  if (!model.pace) return missionCopy("Rate: unknown · ETA: unknown", "Tempo: unbekannt · Restzeit: unbekannt");
  return missionCopy(
    `Rate: ≈ ${StudioUI.num(model.pace.perHour, 1)} games/h · ETA ${missionDurationText(model.pace.etaSeconds)} (estimate)`,
    `Tempo: ≈ ${StudioUI.num(model.pace.perHour, 1)} Partien/Std. · Restzeit ${missionDurationText(model.pace.etaSeconds)} (Schätzung)`,
  );
}
function missionRecentStatusBadge(status) {
  if (status === "completed") return [missionCopy("Completed", "Abgeschlossen"), "ok"];
  if (status === "cancelled") return [missionCopy("Cancelled", "Abgebrochen"), "warn"];
  if (status === "interrupted") return [missionCopy("Interrupted", "Unterbrochen"), "warn"];
  return [missionCopy("Failed", "Fehlgeschlagen"), "bad"];
}
function missionRecentSummaryText(model) {
  if (model.kind === "paired") {
    if (model.censoringStop) {
      return missionCopy(
        `No decision: censoring blocked the result. Difference (B − A): ${missionPp(model.differencePp)} (descriptive only).`,
        `Kein Entscheid: Zensierung hat das Ergebnis gesperrt. Differenz (B − A): ${missionPp(model.differencePp)} (nur beschreibend).`,
      );
    }
    if (model.differencePp === null) return missionCopy("Difference (B − A): unknown (no paired result published).", "Differenz (B − A): unbekannt (kein Paar-Ergebnis veröffentlicht).");
    const iv = missionPpInterval(model.differenceCi95Pp);
    if (model.isPartial) {
      return missionCopy(
        `Difference (B − A): ${missionPp(model.differencePp)}${iv ? ` · 95 % CI ${iv}` : ""} — partial (unplanned stop), descriptive only, no decision.`,
        `Differenz (B − A): ${missionPp(model.differencePp)}${iv ? ` · 95-%-KI ${iv}` : ""} — Teilergebnis (ungeplanter Stopp), nur beschreibend, kein Entscheid.`,
      );
    }
    const verdictLabel = model.verdict && (model.verdict.label_en || model.verdict.label_de)
      ? ` · ${missionCopy(model.verdict.label_en || model.verdict.label_de, model.verdict.label_de || model.verdict.label_en)}`
      : null;
    const verdict = model.methodUnknown
      ? missionCopy(" — method unknown, descriptive only", " — Methode unbekannt, nur beschreibend")
      : verdictLabel
        ? verdictLabel
        : model.noDecision
          ? missionCopy(" — no decision", " — kein Entscheid")
          : model.answer ? ` · ${missionCopy("verdict", "Ergebnis")}: ${model.answer}` : "";
    return missionCopy(
      `Difference (B − A): ${missionPp(model.differencePp)}${iv ? ` · 95 % CI ${iv}` : ""}${verdict}.`,
      `Differenz (B − A): ${missionPp(model.differencePp)}${iv ? ` · 95-%-KI ${iv}` : ""}${verdict}.`,
    );
  }
  if (model.winRatePercent === null) {
    if (model.decided === 0) return missionCopy("Win rate seat 1: unknown (no decided game).", "Siegrate Sitz 1: unbekannt (keine entschiedene Partie).");
    return missionCopy("Win rate seat 1: unknown (no summary published).", "Siegrate Sitz 1: unbekannt (keine Auswertung veröffentlicht).");
  }
  const iv =
    model.intervalPercent !== null
      ? missionCopy(
          ` · 95 % Wilson interval [${StudioUI.num(model.intervalPercent[0], 1)} %, ${StudioUI.num(model.intervalPercent[1], 1)} %]`,
          ` · 95-%-Wilson-Intervall [${StudioUI.num(model.intervalPercent[0], 1)} %, ${StudioUI.num(model.intervalPercent[1], 1)} %]`,
        )
      : "";
  const rounds =
    model.meanRounds !== null ? missionCopy(` · mean ${StudioUI.num(model.meanRounds, 1)} rounds`, ` · Ø ${StudioUI.num(model.meanRounds, 1)} Runden`) : "";
  const suffix = model.isPartial ? missionCopy(" — partial (stopped early), descriptive only.", " — Teilergebnis (vorzeitig gestoppt), nur beschreibend.") : ".";
  return missionCopy(
    `Win rate seat 1: ${StudioUI.num(model.winRatePercent, 1)} % (${model.decided !== null ? StudioUI.num(model.decided, 0) : "unknown"} decided games)${iv}${rounds}${suffix}`,
    `Siegrate Sitz 1: ${StudioUI.num(model.winRatePercent, 1)} % (${model.decided !== null ? StudioUI.num(model.decided, 0) : "unbekannt"} entschiedene Partien)${iv}${rounds}${suffix}`,
  );
}
function missionRecentCountText(model) {
  const plan = model.planned !== null ? StudioUI.num(model.planned, 0) : missionCopy("unknown", "unbekannt");
  if (model.kind === "paired") {
    if (model.completed !== null) return missionCopy(`${StudioUI.num(model.completed, 0)} of ${plan} pairs completed`, `${StudioUI.num(model.completed, 0)} von ${plan} Paaren abgeschlossen`);
    if (model.attempted !== null) {
      return missionCopy(
        `${StudioUI.num(model.attempted, 0)} of ${plan} pairs attempted (completed unknown)`,
        `${StudioUI.num(model.attempted, 0)} von ${plan} Paaren versucht (abgeschlossen unbekannt)`,
      );
    }
    return missionCopy(`unknown of ${plan} pairs completed`, `unbekannt von ${plan} Paaren abgeschlossen`);
  }
  const done = model.completed !== null ? StudioUI.num(model.completed, 0) : missionCopy("unknown", "unbekannt");
  const parts = [missionCopy(`${done} of ${plan} games completed`, `${done} von ${plan} Partien abgeschlossen`)];
  if (model.failed !== null && model.failed > 0) parts.push(missionCopy(`${StudioUI.num(model.failed, 0)} failed`, `${StudioUI.num(model.failed, 0)} fehlgeschlagen`));
  if (model.cancelled !== null && model.cancelled > 0) parts.push(missionCopy(`${StudioUI.num(model.cancelled, 0)} cancelled`, `${StudioUI.num(model.cancelled, 0)} abgebrochen`));
  return parts.join(" · ");
}
function missionTableLabel(model) {
  return missionTableSize(model.tableSize) !== null
    ? missionCopy(`${StudioUI.num(model.tableSize, 0)} seats`, `${StudioUI.num(model.tableSize, 0)} Sitze`)
    : missionCopy("table size unknown", "Tischgröße unbekannt");
}
function missionMethodName(method) {
  if (method === "decide") return missionCopy("Decide", "Entscheiden");
  if (method === "estimate") return missionCopy("Estimate", "Schätzen");
  if (method === "explore") return missionCopy("Explore", "Erkunden");
  return missionCopy("method unknown", "Methode unbekannt");
}
function missionPairedTitle(model) {
  const size = missionTableLabel(model);
  return [missionCopy("Paired series", "Paar-Serie"), model.pod, size, missionMethodName(model.method)].filter(Boolean).join(" · ");
}
function missionBatchTitle(model) {
  return [missionCopy("Batch series", "Batch-Serie"), model.pod, missionTableLabel(model)].filter(Boolean).join(" · ");
}
function missionRecentCardNode(h, model) {
  const title = model.kind === "paired" ? missionPairedTitle(model) : missionBatchTitle(model);
  const [statusLabel, statusTone] = missionRecentStatusBadge(model.status);
  const badges = [h("span", { class: `pill ${statusTone}` }, statusLabel)];
  if (model.coveredBySealedEpoch === true && !model.outsideQualifiedSeatRange) {
    badges.push(h("span", { class: "pill ok" }, missionCopy("sealed epoch", "versiegelte Epoche")));
  } else if (model.outsideQualifiedSeatRange) {
    badges.push(h("span", { class: "pill warn" }, missionCopy("unsealed · outside 4-seat qualification", "unversiegelt · außerhalb 4-Sitz-Qualifikation")));
  } else if (model.coveredBySealedEpoch === false) {
    badges.push(h("span", { class: "pill warn" }, missionCopy("unsealed", "unversiegelt")));
  }
  const metaParts = [model.refsLine, model.id || null].filter(Boolean);
  const kids = [
    h(
      "div",
      { class: "mission-card-head" },
      h("strong", {}, title),
      h("span", { class: "mission-card-badges" }, ...badges),
    ),
  ];
  if (metaParts.length) kids.push(h("p", { class: "muted" }, metaParts.join(" · ")));
  kids.push(missionSeedLine(h, model));
  kids.push(h("p", {}, missionRecentCountText(model)));
  kids.push(h("p", {}, missionRecentSummaryText(model)));
  return h("div", { class: "mission-card recent", "data-series-id": model.id }, ...kids);
}
function missionSeedLine(h, model) {
  return h("p", { class: "mission-seed" }, missionCopy("First planned seed: ", "Erster geplanter Seed: "),
    h("code", {}, Number.isSafeInteger(model.firstSeed) ? String(model.firstSeed) : missionCopy("unknown", "unbekannt")));
}
// The same job can appear across polls, filter changes and remounts. Only
// a rejected POST or an explicit terminal record releases its lock.
const missionStops = new Map();
function missionCardNode(h, model, deps, refresh) {
  const title = model.kind === "paired" ? missionPairedTitle(model) : missionBatchTitle(model);
  const kids = [
    h(
      "div",
      { class: "mission-card-head" },
      h("strong", {}, title),
      h(
        "span",
        { class: `pill ${model.status === "running" ? "ok" : "warn"}` },
        model.status === "running" ? missionCopy("Running", "Läuft") : missionCopy("Pending", "Ausstehend"),
      ),
    ),
  ];
  if (model.refsLine) kids.push(h("p", { class: "muted" }, model.refsLine));
  kids.push(missionSeedLine(h, model));
  if (model.progressPct !== null && model.progressPlanned) {
    kids.push(
      h("progress", { value: String(model.progressDone), max: String(model.progressPlanned) }),
    );
    kids.push(
      h(
        "p",
        {},
        missionCopy(
          `${StudioUI.num(model.progressDone, 0)} of ${StudioUI.num(model.progressPlanned, 0)} ${model.progressUnit} (${StudioUI.num(model.progressPct, 0)} %)`,
          `${StudioUI.num(model.progressDone, 0)} von ${StudioUI.num(model.progressPlanned, 0)} ${model.progressUnit} (${StudioUI.num(model.progressPct, 0)} %)`,
        ),
      ),
    );
  } else {
    kids.push(h("progress", {}));
    kids.push(h("p", {}, missionCopy("Progress: unknown (the job has not published a count yet).", "Fortschritt: unbekannt (der Lauf hat noch keine Anzahl gemeldet).")));
  }
  kids.push(h("p", {}, model.kind === "paired" ? missionDeltaText(model) : missionInterimText(model)));
  kids.push(h("p", { class: "muted" }, missionPaceText(model)));
  // the same stop actions the series monitors offer, on the same endpoints: a series can
  // be stopped while it runs or while it waits to start (the paired monitor's isRunning
  // covers both states, the batch monitor likewise).
  const canStop = model.id && (model.status === "running" || model.status === "pending");
  if (canStop) {
    const key = model.kind + ":" + model.id;
    const state = missionStops.get(key);
    // Keep the action focusable while locked. Guard both keyboard and pointer activation.
    const stop = h("button", {type:"button", class:"danger", "data-stop-key":key,
      "aria-disabled": String(Boolean(state))}, state?.label || missionCopy("Stop series", "Serie stoppen"));
    // A remount replaces the notification target, not the in-flight request.
    // A filter can hide a button without detaching the desk tracking its status.
    const generation = missionGeneration;
    const current = () => generation === missionGeneration && stop.isConnected !== false;
    const tracking = () => generation === missionGeneration &&
      deps.desk?.stopKey === key && deps.desk.status?.isConnected === true;
    const update = (message) => {
      if (deps.desk?.status) {
        deps.desk.stopKey = key;
        deps.desk.status.replaceChildren(title + " · " + model.id + ": " + message);
      }
      deps.desk?.redraw?.();
    };
    const settle = async (accepted, error) => {
      if (!current() && !tracking()) return;
      if (!accepted) {
        update(missionCopy("Stop request failed. Try again.", "Stopp-Anfrage fehlgeschlagen. Bitte erneut versuchen."));
        if (deps.fail) deps.fail(error);
        return;
      }
      const message = missionCopy(
        "Stop requested — the series ends at its next safe point.",
        "Stopp angefordert — die Serie endet am nächsten sicheren Punkt.",
      );
      update(message);
      if (deps.toast) deps.toast(message);
      await refresh();
    };
    if (state?.settle) state.settle = settle;
    stop.onclick = async () => {
      if (!current() || state || missionStops.has(key)) return;
      const request = {label: missionCopy("Requesting stop…", "Stopp wird angefordert…"), settle};
      missionStops.set(key, request);
      update(request.label);
      try {
        const path =
          model.kind === "paired"
            ? `/api/simulations/paired/${encodeURIComponent(model.id)}/cancel`
            : `/api/simulations/batch/${encodeURIComponent(model.id)}/cancel`;
        await deps.api(path, "POST", {});
      } catch (err) {
        if (missionStops.get(key) !== request) return;
        missionStops.delete(key);
        return request.settle(false, err);
      }
      if (missionStops.get(key) !== request) return;
      missionStops.set(key, {label: missionCopy("Stop requested", "Stopp angefordert")});
      return request.settle(true);
    };
    kids.push(h("p", {}, stop));
  }
  return h("div", { class: "mission-card" }, ...kids);
}
// One read-and-render pass; renderMissionControl repeats it while the view is on screen.
async function missionControlPoll(slot, deps) {
  let pairedList = null;
  let batchList = null;
  // A stale request or a filter change must not replace a newer snapshot.
  const ticket = {generation: missionGeneration};
  missionReads.set(slot, ticket);
  const read = async (path) => {
    try {
      const feed = await deps.api(path);
      return Array.isArray(feed) ? feed : null;
    } catch { return null; }
  };
  [pairedList, batchList] = await Promise.all([
    read("/api/simulations/paired"), read("/api/simulations/batches"),
  ]);
  if (slot.isConnected === false || missionReads.get(slot) !== ticket ||
      ticket.generation !== missionGeneration) return;
  const retire = (job, key) => {
    if (!missionIsFinished(job)) return;
    missionStops.delete(key);
    if (deps.desk?.stopKey === key) {
      deps.desk.stopKey = null;
      deps.desk.status.replaceChildren(key + " · " + job.status);
    }
  };
  for (const job of pairedList || []) retire(job, "paired:" + job?.series_id);
  for (const job of batchList || []) retire(job, "batch:" + job?.batch_id);
  const draw = () => missionDrawSnapshot(slot, deps, pairedList, batchList);
  if (deps.desk) deps.desk.redraw = draw;
  draw();
}
const missionReads = new WeakMap();
function missionDrawSnapshot(slot, deps, pairedList, batchList) {
  const h = deps.h;
  const filter = deps.desk?.filter || "all";
  const {active: cards, recent, activeTotal, recentTotal, recentMatches} = missionStudyView(pairedList, batchList, filter);
  const partial = pairedList === null || batchList === null;
  if (deps.desk?.availability && deps.desk.partial !== partial) {
    deps.desk.partial = partial;
    deps.desk.availability.replaceChildren(partial ? missionCopy("Feed incomplete. Missing runs are unknown.", "Feed unvollständig. Fehlende Läufe sind unbekannt.") : "");
  }
  const kids = [
    h(
      "div",
      { class: "sim-monitor-head" },
      h("h3", {}, missionCopy("Mission Control — recent run feed", "Mission Control — aktuelle Läufe")),
      h("span", { class: partial ? "pill warn" : "pill ok" }, partial ? missionCopy("incomplete", "unvollständig") : "live"),
    ),
    h(
      "p",
      { class: "muted" },
      missionCopy(
        "Shows running and finished series from the loaded recent records. Older runs may not appear. Interim figures are descriptive only — no decision before a planned look or the end of a series. Simulation results (SIMULATED_RESULT) never count for the tier list.",
        "Zeigt laufende und abgeschlossene Serien aus den geladenen aktuellen Einträgen. Ältere Läufe erscheinen möglicherweise nicht. Zwischenwerte sind nur beschreibend — kein Entscheid vor einem geplanten Look oder dem Ende einer Serie. Simulationsergebnisse (SIMULATED_RESULT) fließen nie in die Tierliste ein.",
      ),
    ),
  ];
  if (pairedList === null) kids.push(h("p", {class: "note"}, missionCopy("Paired series unavailable. Their activity and history are unknown.", "Paar-Serien nicht verfügbar. Aktivität und Verlauf sind unbekannt.")));
  if (batchList === null) kids.push(h("p", {class: "note"}, missionCopy("Batch series unavailable. Their activity and history are unknown.", "Batch-Serien nicht verfügbar. Aktivität und Verlauf sind unbekannt.")));
  if (deps.desk && (pairedList !== null || batchList !== null)) {
    kids.push(h("p", {class: "mission-coverage"}, missionCopy(
      `Running: ${cards.length}/${activeTotal} loaded runs match · Finished: ${recentMatches}/${recentTotal} match; showing ${recent.length} most recent. Counts refer to loaded records, not all games.`,
      `Laufend: ${cards.length}/${activeTotal} geladene Läufe passen · Abgeschlossen: ${recentMatches}/${recentTotal} passen; ${recent.length} neueste angezeigt. Zählwerte beziehen sich auf geladene Einträge, nicht alle Partien.`,
    )));
  }
  if (pairedList === null && batchList === null) {
    kids.push(h("p", {}, missionCopy("Running series could not be read (unknown).", "Laufende Serien konnten nicht gelesen werden (unbekannt).")));
  } else if (!cards.length) {
    kids.push(h("p", { class: "muted" }, filter === "all"
      ? missionCopy("No running series in the loaded recent records.", "Keine laufenden Serien in den geladenen aktuellen Einträgen.")
      : missionCopy("No running series matches this table filter in the loaded recent records.", "Keine laufende Serie passt zu diesem Tischfilter in den geladenen aktuellen Einträgen.")));
  } else {
    kids.push(
      h(
        "div",
        { class: "mission-grid" },
        ...cards.map((model) =>
          missionCardNode(h, model, deps, () => missionControlPoll(slot, deps)),
        ),
      ),
    );
  }
  if (recent.length) {
    kids.push(
      h(
        "div",
        { class: "mission-recent" },
        h("h4", { class: "mission-recent-head" }, missionCopy("Recent finished series (SIMULATED_RESULT)", "Zuletzt abgeschlossene Serien (SIMULATED_RESULT)")),
        h(
          "div",
          { class: "mission-grid mission-recent-grid" },
          ...recent.map((model) => missionRecentCardNode(h, model)),
        ),
      ),
    );
  }
  const focused = slot.ownerDocument?.activeElement;
  const key = focused && slot.contains(focused) && focused.dataset?.stopKey;
  slot.replaceChildren(h("section", { class: "sim-box mission-control" }, ...kids));
  if (key) {
    const next = Array.from(slot.querySelectorAll("button[data-stop-key]"))
      .find(button => button.dataset.stopKey === key);
    (next || deps.desk?.lens)?.focus({preventScroll:true});
  }
}
function renderMissionControl(slot, deps) {
  if (!slot) return;
  // The lens and launch controls stay mounted across all monitor polls. Changing a
  // filter redraws only the last snapshot: it cannot submit or reconfigure either form.
  const h = deps.h;
  const lang = missionCopy("en", "de");
  const desk = {filter: "all", redraw: null};
  const feed = h("div", {id: "study-run-feed", lang});
  const lens = h("select", {id: "study-table-lens", "aria-controls": feed.id,
    onchange: event => { desk.filter = event.target.value; if (desk.redraw) desk.redraw(); }},
    ...[
      ["all", missionCopy("All recorded tables", "Alle erfassten Tische")],
      ["large", missionCopy("Large tables · 7–8 seats", "Große Tische · 7–8 Sitze")],
      ...Array.from({length: 7}, (_, i) => [String(i+2), missionCopy(`${i+2} seats`, `${i+2} Sitze`)]),
      ["unknown", missionCopy("Table size unknown", "Tischgröße unbekannt")],
    ].map(([value,label]) => h("option", {value}, label)));
  desk.lens = lens;
  desk.availability = h("div", {role:"status", "aria-atomic":"true"});
  desk.status = h("div", {role:"status", "aria-atomic":"true"});
  const jump = (id, tag, title, detail) => h("a", {class:"study-path", href:"#"+id},
    h("span", {class:"study-path-tag"}, tag), h("strong", {}, title), h("span", {}, detail));
  slot.replaceChildren(h("section", {class: "study-header", lang, "aria-labelledby":"study-title"},
    h("div", {class:"study-heading"}, h("div", {}, h("span", {class:"study-kicker"}, missionCopy("SIMULATE / STUDY DESK", "SIMULIEREN / STUDIEN-DESK")),
      h("h2", {id:"study-title"}, missionCopy("What do you want to test?", "Was möchtest du testen?"))),
      h("label", {class:"study-lens"}, missionCopy("Run feed · table filter", "Lauf-Feed · Tischfilter"), lens)),
    h("nav", {class:"study-paths", "aria-label": missionCopy("Study shortcuts", "Studien-Direktlinks")},
      jump("paired-table-size-select", missionCopy("01 / COMPARE", "01 / VERGLEICH"), missionCopy("Two deck revisions", "Zwei Deck-Stände"), missionCopy("Plan a matched A/B series at one table.", "Eine gepaarte A/B-Serie an einem Tisch planen.")),
      jump("batch-table-size-select", missionCopy("02 / SAMPLE", "02 / STICHPROBE"), missionCopy("One deck revision", "Ein Deck-Stand"), missionCopy("Plan a batch against a chosen pod.", "Eine Batch-Serie gegen einen gewählten Tisch planen.")),
      jump("card-outcomes-slot", missionCopy("03 / INSPECT", "03 / PRÜFEN"), missionCopy("Card outcomes", "Karten-Ergebnisse"), missionCopy("Inspect recorded observations for the active deck.", "Erfasste Beobachtungen für das aktive Deck prüfen.")))), desk.status, desk.availability, feed);
  deps = {...deps, desk};
  const generation = ++missionGeneration;
  if (missionTimer !== null) {
    clearTimeout(missionTimer);
    missionTimer = null;
  }
  const tick = async () => {
    if (generation !== missionGeneration || feed.isConnected === false || slot.isConnected === false) return;
    await missionControlPoll(feed, deps);
    if (generation !== missionGeneration || feed.isConnected === false || slot.isConnected === false) return;
    missionTimer = setTimeout(tick, MISSION_POLL_MS);
  };
  tick();
}
if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    missionKnown,
    missionIsRunning,
    missionIsFinished,
    missionPp,
    missionPpInterval,
    missionDurationText,
    missionPairedDelta,
    missionPairedCardModel,
    missionBatchCardModel,
    missionRecentBatchModel,
    missionRecentPairedModel,
    missionRecentCards,
    missionCards,
    missionDeltaText,
    missionInterimText,
    missionPaceText,
    missionRecentSummaryText,
    missionRecentCountText,
    missionControlPoll,
    renderMissionControl,
  };
}
