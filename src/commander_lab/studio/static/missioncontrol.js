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
  if (look && missionKnown(look.difference_pp)) {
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
      : null;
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
function missionPairedCardModel(job) {
  const pace = typeof pairedPaceEta === "function" ? missionPaceModel(pairedPaceEta(job)) : null;
  const attempted = missionKnown(job.pairs_attempted) ? Number(job.pairs_attempted) : null;
  const budget = missionKnown(job.budget_pairs) ? Number(job.budget_pairs) : null;
  return {
    kind: "paired",
    id: String(job.series_id || ""),
    pod: job.pod ? String(job.pod) : null,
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
function missionCardNode(h, model, deps, refresh) {
  const title =
    model.kind === "paired"
      ? `Paired series${model.pod ? ` · ${model.pod}` : ""}`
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
    missionPp,
    missionPpInterval,
    missionDurationText,
    missionPairedDelta,
    missionPairedCardModel,
    missionBatchCardModel,
    missionCards,
    missionDeltaText,
    missionInterimText,
    missionPaceText,
    missionControlPoll,
    renderMissionControl,
  };
}
