"use strict";
// Mission Control (Bold-UX S1): one stage for every series that is running right now — paired
// comparisons and batch series side by side, each as a live card with progress, the current
// interim figures, the pace and a stop action. Display only: every figure comes from the job
// payloads the server already publishes, the pace comes from the existing helpers
// (pairedPaceEta in paired.js, batchPaceEta in app.js) — nothing is derived here that the
// series monitors do not also show, and nothing here is a decision: interim figures are
// descriptive only (the sequential-look grammar of paired.js), a verdict exists only at a
// planned look or at the end of a series. Simulation results (SIMULATED_RESULT) never count
// for the tier list. The pure model block between the markers is sliced by the unit tests;
// the renderer below it owns the polling.

// BEGIN mission-control
function missionKnown(v) {
  return v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
}
function missionIsRunning(job) {
  return !!job && (job.status === "running" || job.status === "pending");
}
function missionPp(v) {
  return missionKnown(v) ? `${Number(v) > 0 ? "+" : ""}${StudioUI.num(v, 1)} pp` : "unknown";
}
function missionPpInterval(iv) {
  return Array.isArray(iv) && iv.length === 2 && missionKnown(iv[0]) && missionKnown(iv[1])
    ? `[${missionPp(iv[0])}; ${missionPp(iv[1])}]`
    : null;
}
// English duration words for a number of seconds a pace helper derived. The helpers' own
// text is German (pairedDurationText / batchDurationText); only their numbers are reused.
function missionDurationText(seconds) {
  if (!missionKnown(seconds)) return "unknown";
  const total = Math.max(0, Math.round(Number(seconds)));
  if (total < 60) return `about ${total} s`;
  const minutes = Math.round(total / 60);
  if (minutes < 60) return `about ${minutes} min`;
  return `about ${Math.floor(minutes / 60)} h ${minutes % 60} min`;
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
function missionPairedIdentity(job) {
  // A rotation length can be one even at a large table. Use only the recorded seed plan.
  const { player_count: seats, run_mode: mode } = job.seed_plan || {};
  return {
    tableSize: Number.isInteger(seats) && seats >= 2 && seats <= 8 ? seats : null,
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
        ? `${job.base_ref || "unknown"} → ${job.variant_ref || "unknown"}`
        : null,
    progressDone: attempted,
    progressPlanned: budget,
    progressUnit: "pairs",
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
    id: String(batch.batch_id || ""),
    pod: batch.pod ? String(batch.pod) : null,
    status: String(batch.status || ""),
    refsLine: batch.deck_id ? `Deck ${batch.deck_id}` : null,
    progressDone: accounted === null || planned === null ? null : Math.min(accounted, planned),
    progressPlanned: planned,
    progressUnit: "games",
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
  const covered =
    summary && typeof summary.covered_by_sealed_epoch === "boolean"
      ? summary.covered_by_sealed_epoch
      : typeof batch.covered_by_sealed_epoch === "boolean"
        ? batch.covered_by_sealed_epoch
        : null;
  return {
    kind: "batch",
    id: String(batch.batch_id || ""),
    pod: batch.pod ? String(batch.pod) : null,
    tableSize: missionKnown(batch.table_size) ? Number(batch.table_size) : null,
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
    isPartial: batch.status === "cancelled" || batch.status === "interrupted",
    coveredBySealedEpoch: covered,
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
  const answer = mode === "decide" && res && typeof res.answer === "string" && res.answer ? res.answer : null;
  const isPartial = Boolean((!res && cmp) || job.summary_partial === true);
  const covered =
    typeof job.covered_by_sealed_epoch === "boolean"
      ? job.covered_by_sealed_epoch
      : res && typeof res.covered_by_sealed_epoch === "boolean"
        ? res.covered_by_sealed_epoch
        : null;
  return {
    kind: "paired",
    id: String(job.series_id || ""),
    pod: job.pod ? String(job.pod) : null,
    ...missionPairedIdentity(job),
    status: String(job.status || ""),
    refsLine:
      job.base_ref || job.variant_ref
        ? `${job.base_ref || "unknown"} → ${job.variant_ref || "unknown"}`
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
    methodUnknown: mode !== "decide" && mode !== "estimate" && mode !== "explore",
    isPartial,
    coveredBySealedEpoch: covered,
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
// END mission-control

const MISSION_POLL_MS = 2500;
let missionTimer = null;
let missionGeneration = 0;

function missionDeltaText(model) {
  const d = model.delta;
  if (!d) return "Interim difference: unknown (no interim published yet).";
  const iv = missionPpInterval(d.intervalPp);
  if (d.kind === "look") {
    const level = d.levelPct !== null ? ` at the ${StudioUI.num(d.levelPct, 1)} % look level` : "";
    return `Interim difference (B − A): ${missionPp(d.differencePp)}${iv ? ` · decision interval${level} ${iv}` : ""} — preliminary, no decision.`;
  }
  return `Interim difference (B − A): ${missionPp(d.differencePp)}${iv ? ` · 95 % CI ${iv}` : ""} — descriptive only, no decision.`;
}
function missionInterimText(model) {
  const part = model.interim;
  if (!part) return "Interim rate: unknown (no interim published yet).";
  if (part.winRatePercent === null) {
    return `Win rate seat 1: unknown (no decided game yet) · ${part.completed !== null ? StudioUI.num(part.completed, 0) : "unknown"} of ${part.planned !== null ? StudioUI.num(part.planned, 0) : "unknown"} games completed.`;
  }
  const iv =
    part.intervalPercent !== null
      ? ` · 95 % Wilson interval [${StudioUI.num(part.intervalPercent[0], 1)} %, ${StudioUI.num(part.intervalPercent[1], 1)} %]`
      : "";
  return `Win rate seat 1: ${StudioUI.num(part.winRatePercent, 1)} % (${StudioUI.num(part.decided, 0)} decided games)${iv} — descriptive only, no decision.`;
}
function missionPaceText(model) {
  if (!model.pace) return "Rate: unknown · ETA: unknown";
  return `Rate: ≈ ${StudioUI.num(model.pace.perHour, 1)} games/h · ETA ${missionDurationText(model.pace.etaSeconds)} (estimate)`;
}
function missionRecentStatusBadge(status) {
  if (status === "completed") return ["Completed", "ok"];
  if (status === "cancelled") return ["Cancelled", "warn"];
  if (status === "interrupted") return ["Interrupted", "warn"];
  return ["Failed", "bad"];
}
function missionRecentSummaryText(model) {
  if (model.kind === "paired") {
    if (model.differencePp === null) return "Difference (B − A): unknown (no paired result published).";
    const iv = missionPpInterval(model.differenceCi95Pp);
    if (model.isPartial) {
      return `Difference (B − A): ${missionPp(model.differencePp)}${iv ? ` · 95 % CI ${iv}` : ""} — partial (unplanned stop), descriptive only, no decision.`;
    }
    const verdict = model.methodUnknown
      ? " — method unknown, descriptive only"
      : model.answer ? ` · verdict: ${model.answer}` : "";
    return `Difference (B − A): ${missionPp(model.differencePp)}${iv ? ` · 95 % CI ${iv}` : ""}${verdict}.`;
  }
  if (model.winRatePercent === null) {
    if (model.decided === 0) return "Win rate seat 1: unknown (no decided game).";
    return "Win rate seat 1: unknown (no summary published).";
  }
  const iv =
    model.intervalPercent !== null
      ? ` · 95 % Wilson interval [${StudioUI.num(model.intervalPercent[0], 1)} %, ${StudioUI.num(model.intervalPercent[1], 1)} %]`
      : "";
  const rounds =
    model.meanRounds !== null ? ` · mean ${StudioUI.num(model.meanRounds, 1)} rounds` : "";
  const suffix = model.isPartial ? " — partial (stopped early), descriptive only." : ".";
  return `Win rate seat 1: ${StudioUI.num(model.winRatePercent, 1)} % (${model.decided !== null ? StudioUI.num(model.decided, 0) : "unknown"} decided games)${iv}${rounds}${suffix}`;
}
function missionRecentCountText(model) {
  const plan = model.planned !== null ? StudioUI.num(model.planned, 0) : "unknown";
  if (model.kind === "paired") {
    if (model.completed !== null) return `${StudioUI.num(model.completed, 0)} of ${plan} pairs completed`;
    if (model.attempted !== null) {
      return `${StudioUI.num(model.attempted, 0)} of ${plan} pairs attempted (completed unknown)`;
    }
    return `unknown of ${plan} pairs completed`;
  }
  const done = model.completed !== null ? StudioUI.num(model.completed, 0) : "unknown";
  const parts = [`${done} of ${plan} games completed`];
  if (model.failed !== null && model.failed > 0) parts.push(`${StudioUI.num(model.failed, 0)} failed`);
  if (model.cancelled !== null && model.cancelled > 0) parts.push(`${StudioUI.num(model.cancelled, 0)} cancelled`);
  return parts.join(" · ");
}
function missionPairedTitle(model) {
  const size = Number.isInteger(model.tableSize) ? `${StudioUI.num(model.tableSize, 0)} seats` : "table size unknown";
  const method = model.method ? model.method[0].toUpperCase() + model.method.slice(1) : "method unknown";
  return ["Paired series", model.pod, size, method].filter(Boolean).join(" · ");
}
function missionRecentCardNode(h, model) {
  const seatSuffix = model.kind === "batch" && model.tableSize !== null ? ` (${StudioUI.num(model.tableSize, 0)} seats)` : "";
  const title =
    model.kind === "paired"
      ? missionPairedTitle(model)
      : `Batch series${model.pod ? ` · ${model.pod}` : ""}${seatSuffix}`;
  const [statusLabel, statusTone] = missionRecentStatusBadge(model.status);
  const badges = [h("span", { class: `pill ${statusTone}` }, statusLabel)];
  if (model.coveredBySealedEpoch === true) {
    badges.push(h("span", { class: "pill ok" }, "sealed epoch"));
  } else if (model.coveredBySealedEpoch === false) {
    badges.push(h("span", { class: "pill warn" }, "unsealed"));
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
  kids.push(h("p", {}, missionRecentCountText(model)));
  kids.push(h("p", {}, missionRecentSummaryText(model)));
  return h("div", { class: "mission-card recent", "data-series-id": model.id }, ...kids);
}
function missionCardNode(h, model, deps, refresh) {
  const title =
    model.kind === "paired"
      ? missionPairedTitle(model)
      : `Batch series${model.pod ? ` · ${model.pod}` : ""}`;
  const kids = [
    h(
      "div",
      { class: "mission-card-head" },
      h("strong", {}, title),
      h(
        "span",
        { class: `pill ${model.status === "running" ? "ok" : "warn"}` },
        model.status === "running" ? "Running" : "Pending",
      ),
    ),
  ];
  if (model.refsLine) kids.push(h("p", { class: "muted" }, model.refsLine));
  if (model.progressPct !== null && model.progressPlanned) {
    kids.push(
      h("progress", { value: String(model.progressDone), max: String(model.progressPlanned) }),
    );
    kids.push(
      h(
        "p",
        {},
        `${StudioUI.num(model.progressDone, 0)} of ${StudioUI.num(model.progressPlanned, 0)} ${model.progressUnit} (${StudioUI.num(model.progressPct, 0)} %)`,
      ),
    );
  } else {
    kids.push(h("progress", {}));
    kids.push(h("p", {}, "Progress: unknown (the job has not published a count yet)."));
  }
  kids.push(h("p", {}, model.kind === "paired" ? missionDeltaText(model) : missionInterimText(model)));
  kids.push(h("p", { class: "muted" }, missionPaceText(model)));
  // the same stop actions the series monitors offer, on the same endpoints: a series can
  // be stopped while it runs or while it waits to start (the paired monitor's isRunning
  // covers both states, the batch monitor likewise).
  const canStop = model.id && (model.status === "running" || model.status === "pending");
  if (canStop) {
    const stop = h("button", { type: "button", class: "danger" }, "Stop series");
    stop.onclick = async () => {
      stop.disabled = true;
      try {
        const path =
          model.kind === "paired"
            ? `/api/simulations/paired/${encodeURIComponent(model.id)}/cancel`
            : `/api/simulations/batch/${encodeURIComponent(model.id)}/cancel`;
        await deps.api(path, "POST", {});
        if (deps.toast) deps.toast("Stop requested — the series ends at its next safe point.");
        await refresh();
      } catch (err) {
        if (deps.fail) deps.fail(err);
        stop.disabled = false;
      }
    };
    kids.push(h("p", {}, stop));
  }
  return h("div", { class: "mission-card" }, ...kids);
}
// One read-and-render pass; renderMissionControl repeats it while the view is on screen.
async function missionControlPoll(slot, deps) {
  const h = deps.h;
  let pairedList = null;
  let batchList = null;
  let readFailed = false;
  try {
    pairedList = await deps.api("/api/simulations/paired");
  } catch {
    readFailed = true;
  }
  try {
    batchList = await deps.api("/api/simulations/batches");
  } catch {
    readFailed = true;
  }
  if (slot.isConnected === false) return;
  const cards = missionCards(pairedList, batchList);
  const recent = missionRecentCards(pairedList, batchList);
  const kids = [
    h(
      "div",
      { class: "sim-monitor-head" },
      h("h3", {}, "Mission Control — running series"),
      h("span", { class: "pill ok" }, "live"),
    ),
    h(
      "p",
      { class: "muted" },
      "Every running series on one stage. Interim figures are descriptive only — no decision before a planned look or the end of a series. Simulation results (SIMULATED_RESULT) never count for the tier list.",
    ),
  ];
  if (readFailed && pairedList === null && batchList === null) {
    kids.push(h("p", {}, "Running series could not be read (unknown)."));
  } else if (!cards.length) {
    kids.push(h("p", { class: "muted" }, "No series is running right now."));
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
        h("h4", { class: "mission-recent-head" }, "Recent finished series (SIMULATED_RESULT)"),
        h(
          "div",
          { class: "mission-grid mission-recent-grid" },
          ...recent.map((model) => missionRecentCardNode(h, model)),
        ),
      ),
    );
  }
  slot.replaceChildren(h("section", { class: "sim-box mission-control" }, ...kids));
}
function renderMissionControl(slot, deps) {
  if (!slot) return;
  const generation = ++missionGeneration;
  if (missionTimer !== null) {
    clearTimeout(missionTimer);
    missionTimer = null;
  }
  const tick = async () => {
    if (generation !== missionGeneration || slot.isConnected === false) return;
    await missionControlPoll(slot, deps);
    if (generation !== missionGeneration || slot.isConnected === false) return;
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
