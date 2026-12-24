"""Bold-UX S1 (Mission Control): live cards for every running series.

The pure model block of missioncontrol.js is exercised under node with fixture job
payloads in the shapes the server really publishes (paired job ``to_dict(live=True)``
and batch ``to_dict``): the pace must be the existing helpers' pace (pairedPaceEta /
batchPaceEta — reused, never re-derived), the interim delta must keep its honesty class
(sequential look view vs. descriptive interim comparison), and what a job does not
publish stays unknown, never 0.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def _sources() -> str:
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    batch_src = app_js[
        app_js.index("// BEGIN batch-interim") : app_js.index("// END batch-interim")
    ]
    paired_js = (STATIC / "paired.js").read_text(encoding="utf-8")
    mission_js = (STATIC / "missioncontrol.js").read_text(encoding="utf-8")
    return batch_src + "\n" + paired_js + "\n" + mission_js


_PREAMBLE = r"""
const StudioUI = {
  num: (v, d = 0) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)))
    ? "unbekannt" : Number(v).toLocaleString("de-DE", {minimumFractionDigits: d, maximumFractionDigits: d}),
  numFlex: (v, d = 2) => (v === null || v === undefined || v === "" || !Number.isFinite(Number(v)))
    ? "unbekannt" : Number(v).toLocaleString("de-DE", {maximumFractionDigits: d}),
  renderErrorCard: () => ({ tag: "div", children: [] }),
  classifyError: () => ({ title: "E", sentence: "S", actions: [] }),
  germanError: (e) => `Fehler (${e && e.detail ? e.detail : "?"})`
};
const makeNode = (tag, props, ...kids) => ({
  tag, props: props || {},
  children: kids.flat().filter(Boolean),
  get textContent() {
    return this.children.map(c => typeof c === "string" || typeof c === "number" ? String(c) : c.textContent).join(" ");
  },
  append(...more) { this.children.push(...more.flat().filter(Boolean)); },
  replaceChildren(...next) { this.children = next.flat().filter(Boolean); }
});
const document = { getElementById: () => null };
const findButtons = (node, out = []) => {
  if (!node || typeof node !== "object") return out;
  if (node.tag === "button") out.push(node);
  for (const c of node.children || []) findButtons(c, out);
  return out;
};
const PAIRED_JOB = {
  series_id: "paired-x", status: "running", pod: "precon", seed_plan: {run_mode: "decide"},
  base_ref: "repo:main", variant_ref: "rev@b",
  budget_pairs: 40, pairs_attempted: 12,
  games_played: 24, games_planned_max: 80,
  run_started_at: "2026-11-26T22:00:00Z", observed_at: "2026-11-26T22:10:00Z",
  games_played_at_run_start: 4,
  interim: { look_index: 1, looks_planned: 4, look_alpha: 0.025, look_decides: false,
             censoring_blocker: null, status: "continue", answer: null,
             pairs_completed: 12, pairs_attempted: 12, pairs_censored: 0,
             base_rate: 0.46, variant_rate: 0.5,
             difference_pp: 4.2, difference_ci95_pp: [0.5, 7.9],
             decision_level_pct: 97.5, decision_ci_pp: [1.0, 7.4],
             variant_only_wins: 7, baseline_only_wins: 3, tied_pairs: 2,
             sign_test_p_value: 0.34, seed_sign_test: null, derived_games: null, derived_games_note: null,
             data_class: "SIMULATED_RESULT", partial: true,
             pairs_budget: 40, threshold_pp: 5, observed_at: "2026-11-26T22:10:00Z" },
  interim_comparison: null
};
const PAIRED_DESCRIPTIVE = {
  series_id: "paired-y", status: "running", pod: "mixed",
  budget_pairs: 40, pairs_attempted: 5, games_played: 10, games_planned_max: 80,
  interim: null,
  interim_comparison: { difference_pp: -2.5, difference_ci95_pp: [-9.0, 4.0],
                        pairs_completed: 5, pairs_budget: 40 }
};
const BATCH_JOB = {
  batch_id: "batch-1", status: "running", pod: "mixed", deck_id: "chulane",
  games_planned: 120, games_played: 30, games_failed: 2, games_cancelled: 1,
  run_started_at: "2026-11-26T22:00:00Z", observed_at: "2026-11-26T22:05:00Z",
  games_played_at_run_start: 10, run_seeds_planned: null,
  interim_summary: { games_planned: 120, games_completed: 31, games_decided: 28,
    games_drawn: 3, games_failed: 2, win_rate: 0.315, win_rate_percent: 31.5,
    confidence_interval_95: { lower_percent: 22.0, upper_percent: 42.0 } }
};
"""


def test_mission_models_reuse_the_existing_pace_helpers() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const pairedModel = missionPairedCardModel(PAIRED_JOB);
const pairedPace = pairedPaceEta(PAIRED_JOB);
const batchModel = missionBatchCardModel(BATCH_JOB);
const batchPace = batchPaceEta(BATCH_JOB);
const descModel = missionPairedCardModel(PAIRED_DESCRIPTIVE);
console.log(JSON.stringify({
  pairedPerHour: pairedModel.pace.perHour, pairedPerHourRef: pairedPace.perHour,
  pairedEta: pairedModel.pace.etaSeconds, pairedEtaRef: pairedPace.etaSeconds,
  pairedPct: pairedModel.progressPct, pairedDone: pairedModel.progressDone,
  deltaKind: pairedModel.delta.kind, deltaPp: pairedModel.delta.differencePp,
  deltaIv: pairedModel.delta.intervalPp, deltaLevel: pairedModel.delta.levelPct,
  deltaCompleted: pairedModel.delta.pairsCompleted, deltaPlanned: pairedModel.delta.pairsPlanned,
  descKind: descModel.delta.kind, descPp: descModel.delta.differencePp, descIv: descModel.delta.intervalPp,
  descCompleted: descModel.delta.pairsCompleted, descPlanned: descModel.delta.pairsPlanned,
  batchPerHour: batchModel.pace.perHour, batchPerHourRef: batchPace.perHour,
  batchEta: batchModel.pace.etaSeconds, batchEtaRef: batchPace.etaSeconds,
  batchDone: batchModel.progressDone, batchPct: batchModel.progressPct,
  batchRate: batchModel.interim.winRatePercent, batchIv: batchModel.interim.intervalPercent,
  batchDecided: batchModel.interim.decided
}));
"""
    )
    # pace parity: the card shows exactly what the existing helpers derive (no second formula)
    assert out["pairedPerHour"] == out["pairedPerHourRef"] == 120.0
    assert out["pairedEta"] == out["pairedEtaRef"] == 1680.0
    assert out["batchPerHour"] == out["batchPerHourRef"] == 240.0
    assert out["batchEta"] == out["batchEtaRef"] == 1320.0
    # progress: paired counts attempted pairs of the budget; batch counts every settled
    # game (played + failed + cancelled) against the plan, like the batch monitor's bar
    assert out["pairedDone"] == 12 and out["pairedPct"] == 30
    assert out["batchDone"] == 33 and out["batchPct"] == 28
    # the look view keeps its class and its decision interval at the look level
    assert out["deltaKind"] == "look" and out["deltaPp"] == 4.2
    assert out["deltaIv"] == [1.0, 7.4] and out["deltaLevel"] == 97.5
    # without a look view the descriptive comparison is used, labelled by its 95 % interval
    assert out["descKind"] == "descriptive" and out["descPp"] == -2.5
    assert out["descIv"] == [-9.0, 4.0]
    # the delta's pair context comes from the counts the server publishes: pairs_completed
    # and pairs_budget (the look view has no pairs_planned field — see the shape test below)
    assert out["deltaCompleted"] == 12 and out["deltaPlanned"] == 40
    assert out["descCompleted"] == 5 and out["descPlanned"] == 40
    # the batch interim is the published interim_summary, unchanged
    assert out["batchRate"] == 31.5 and out["batchIv"] == [22.0, 42.0]
    assert out["batchDecided"] == 28


def test_mission_unknowns_stay_unknown_and_finished_series_are_filtered() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const barePaired = missionPairedCardModel({ series_id: "p-bare", status: "running" });
const bareBatch = missionBatchCardModel({ batch_id: "b-bare", status: "pending" });
const cards = missionCards(
  [PAIRED_JOB, { series_id: "p-done", status: "completed" }, { series_id: "p-x", status: "cancelled" }],
  [BATCH_JOB, { batch_id: "b-failed", status: "failed" }]
);
console.log(JSON.stringify({
  bareDelta: barePaired.delta, barePace: barePaired.pace, barePct: barePaired.progressPct,
  bareInterim: bareBatch.interim, bareBatchPace: bareBatch.pace, bareBatchDone: bareBatch.progressDone,
  cardKinds: cards.map((c) => c.kind), cardIds: cards.map((c) => c.id)
}));
"""
    )
    assert out["bareDelta"] is None and out["barePace"] is None and out["barePct"] is None
    assert out["bareInterim"] is None and out["bareBatchPace"] is None
    assert out["bareBatchDone"] is None
    assert out["cardKinds"] == ["paired", "batch"]
    assert out["cardIds"] == ["paired-x", "batch-1"]


def test_mission_control_renders_cards_honesty_and_empty_states() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const slot = makeNode("div", {});
  const deps = { h: makeNode, fail: () => {}, toast: () => {},
    api: async (path) => path.includes("paired") ? [PAIRED_JOB] : [BATCH_JOB] };
  await missionControlPoll(slot, deps);
  const text = slot.textContent;
  const buttons = findButtons(slot).map((b) => b.textContent);
  const empty = makeNode("div", {});
  await missionControlPoll(empty, { ...deps, api: async () => [] });
  const broken = makeNode("div", {});
  await missionControlPoll(broken, { ...deps, api: async () => { throw new Error("down"); } });
  console.log(JSON.stringify({
    text, buttons,
    emptyText: empty.textContent, brokenText: broken.textContent
  }));
})();
"""
    )
    text = out["text"]
    assert "Mission Control — recent run feed" in text
    assert "descriptive only" in text and "never count for the tier list" in text
    assert "Interim difference (B − A): +4,2 pp" in text  # noqa: RUF001 — the UI's minus sign, asserted verbatim
    assert "decision interval at the 97,5 % look level [+1,0 pp; +7,4 pp]" in text
    assert "preliminary, no decision" in text
    assert "12 of 40 pairs attempted (30 %)" in text
    assert "Rate: ≈ 120,0 games/h · ETA about 28 min (estimate)" in text
    assert "Win rate seat 1: 31,5 %" in text
    assert "95 % Wilson interval [22,0 %, 42,0 %]" in text
    assert "33 of 120 games (28 %)" in text
    assert out["buttons"] == ["Stop series", "Stop series"]
    assert "No running series in the loaded recent records." in out["emptyText"]
    assert "could not be read (unknown)" in out["brokenText"]


def test_mission_look_fixture_matches_the_server_view_shape() -> None:
    # the fixture's interim object must carry exactly the fields look_interim_view
    # publishes — no invented field (a pairs_planned the server never sends) and none
    # missing, so the model tests exercise the real payload form.
    from commander_lab.studio.paired_series import look_interim_view

    view = look_interim_view({}, budget_pairs=40, observed_at="2026-11-26T22:10:00Z")
    assert "pairs_budget" in view and "pairs_planned" not in view
    out = _run_node(
        _PREAMBLE
        + r"""
console.log(JSON.stringify({ keys: Object.keys(PAIRED_JOB.interim).sort() }));
"""
    )
    assert out["keys"] == sorted(view)


def test_mission_stop_button_matches_the_series_monitors() -> None:
    # the paired monitor offers cancel while a series runs OR waits to start
    # (paired.js: isRunning = running || pending); the Mission Control card offers the
    # same stop actions on the same endpoints — and none once a series is over.
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const slot = makeNode("div", {});
  const deps = { h: makeNode, fail: () => {}, toast: () => {},
    api: async (path) => path.includes("paired") ? [{ ...PAIRED_JOB, status: "pending" }] : [] };
  await missionControlPoll(slot, deps);
  const pendingButtons = findButtons(slot).map((b) => b.textContent);
  const mkModel = (kind, status) => ({ kind, id: "x-1", pod: null, status, refsLine: null,
    progressDone: null, progressPlanned: null, progressUnit: "pairs", progressPct: null,
    delta: null, interim: null, pace: null });
  const nodeDeps = { api: async () => ({}), toast: () => {}, fail: () => {} };
  const count = (kind, status) =>
    findButtons(missionCardNode(makeNode, mkModel(kind, status), nodeDeps, async () => {})).length;
  console.log(JSON.stringify({
    pendingButtons,
    pairedPending: count("paired", "pending"), pairedRunning: count("paired", "running"),
    pairedCompleted: count("paired", "completed"),
    batchPending: count("batch", "pending"), batchCompleted: count("batch", "completed")
  }));
})();
"""
    )
    assert out["pendingButtons"] == ["Stop series"]
    assert out["pairedPending"] == 1 and out["pairedRunning"] == 1
    assert out["pairedCompleted"] == 0
    assert out["batchPending"] == 1 and out["batchCompleted"] == 0


def test_mission_control_wiring_and_reuse_guards() -> None:
    mission_js = (STATIC / "missioncontrol.js").read_text(encoding="utf-8")
    app_js = (STATIC / "app.js").read_text(encoding="utf-8")
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    # the pace helpers are reused from paired.js / app.js, never re-implemented here
    assert "pairedPaceEta(job)" in mission_js and "batchPaceEta(batch)" in mission_js
    assert "function pairedPaceEta" not in mission_js
    assert "function batchPaceEta" not in mission_js
    # mounted inside the existing SIMULATE view; no new page, no shell navigation entry
    assert 'id: "mission-control-slot"' in app_js and "renderMissionControl" in app_js
    assert "missioncontrol" not in (STATIC / "shell.js").read_text(encoding="utf-8")
    assert html.index('src="paired.js"') < html.index('src="missioncontrol.js"')
    assert html.index('src="missioncontrol.js"') < html.index('src="app.js"')
    # the honesty grammar is on the stage itself
    assert "SIMULATED_RESULT" in mission_js and "descriptive only" in mission_js


def test_study_stop_survives_redraw_and_rejects_stale_completions() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const slot = makeNode("div", {});
  const calls = [], tickets = [], errors = [], notices = [];
  let jobs = [{series_id:"same", status:"running"}];
  const batches = [{batch_id:"same", status:"pending"}, {batch_id:"other", status:"running"}];
  const deps = {h: makeNode, desk:{filter:"all"}, toast:s=>notices.push(s), fail:e=>errors.push(e.message),
    api: (path, method) => {
      if (method === "POST") {
        calls.push(path);
        return new Promise((resolve,reject)=>tickets.push({resolve,reject}));
      }
      return path.endsWith("paired") ? jobs : batches;
    }};
  const poll = () => missionControlPoll(slot, deps);
  const buttons = () => findButtons(slot);
  await poll();
  const first = buttons()[0];
  const pending = first.onclick();
  await poll();
  buttons()[0].onclick();
  deps.desk.redraw();
  buttons()[0].onclick();
  const single = calls.length;
  const batch = buttons()[1].onclick();
  const independent = buttons()[2].onclick();
  const paths = [...calls];
  if (single !== 1) { console.log(JSON.stringify({single})); return; }
  tickets[0].reject(new Error("try again"));
  await pending;
  const retry = buttons()[0].onclick();
  tickets[3].resolve();
  await retry;
  buttons()[0].onclick();  // accepted but still running
  let release;
  const stale = missionControlPoll(slot, {...deps, api:path=>path.endsWith("paired")
    ? new Promise(resolve=>{release=resolve;}) : []});
  jobs = null; // partial feed is not cancellation
  await poll();
  release([{series_id:"same",status:"cancelled"}]);
  await stale;
  jobs = [{series_id:"same",status:"running"}];
  await poll();
  buttons()[0].onclick();
  tickets[1].resolve();
  await batch;
  buttons()[1].onclick();
  batches.pop();
  batches.push({batch_id:"other",status:"completed"});
  await poll();
  tickets[2].reject(new Error("late error"));
  await independent;
  console.log(JSON.stringify({single,paths,total:calls.length,errors,notices:notices.length}));
})();
"""
    )
    assert out["single"] == 1
    assert out["paths"] == [
        "/api/simulations/paired/same/cancel",
        "/api/simulations/batch/same/cancel",
        "/api/simulations/batch/other/cancel",
    ]
    assert out["total"] == 4
    assert out["errors"] == ["try again"]
    assert out["notices"] == 2


def test_study_stop_remount_settles_only_the_connected_desk() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const ticks = [], requests = [], reports = [];
  globalThis.setTimeout = fn => { ticks.push(fn); return ticks.length; };
  globalThis.clearTimeout = () => {};
  const root = makeNode("div", {});
  const button = () => findButtons(root)[0];
  const mount = async name => {
    renderMissionControl(root, {h:makeNode, fail:e=>reports.push(name + ":" + e.message),
      toast:()=>reports.push(name + ":toast"),
      api:(path, method) => {
        if (method === "POST") return new Promise((ok,fail)=>requests.push({ok,fail}));
        return path.endsWith("paired") ? [PAIRED_JOB] : [];
      }});
    await new Promise(resolve=>setImmediate(resolve));
  };
  await mount("first");
  const pending = button().onclick();
  await mount("second");
  const locked = button();
  await locked.onclick();
  requests[0].fail(Error("retry"));
  await pending;
  const enabled = button().props["aria-disabled"];
  const retry = button().onclick();
  if (requests.length !== 2) throw Error("retry did not start");
  button().isConnected = false;
  root.replaceChildren();
  requests[1].ok();
  await retry;
  await mount("third");
  console.log(JSON.stringify({reports,enabled,total:requests.length,label:button().textContent}));
})();
"""
    )
    assert out == {
        "reports": ["second:retry"],
        "enabled": "false",
        "total": 2,
        "label": "Stop requested",
    }


def test_study_stop_reports_settlement_while_filtered_or_partially_offline() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const root = makeNode("div", {}), status = makeNode("div", {});
  status.isConnected = true;
  const desk = {filter:"all", status};
  const requests = [], reports = [];
  let feed = [{...PAIRED_JOB, table_size:4}];
  const deps = {h:makeNode,desk,fail:e=>reports.push(e.message),toast:()=>reports.push("toast"),
    api:(path, method) => {
      if (method === "POST") return new Promise((ok,fail)=>requests.push({ok,fail}));
      return path.endsWith("paired") ? feed : [];
    }};
  const poll = () => missionControlPoll(root,deps);
  const button = () => findButtons(root)[0];
  await poll();
  const fail = button().onclick();
  button().isConnected = false;
  desk.filter = "large";
  desk.redraw();
  if (button()) throw Error("not filtered");
  requests[0].fail(Error("try again"));
  await fail;
  const failure = status.textContent;
  desk.filter = "all";
  desk.redraw();
  const retry = button().onclick();
  button().isConnected = false;
  feed = null;
  await poll();
  requests[1].ok();
  await retry;
  const success = status.textContent;
  feed = [PAIRED_JOB];
  await poll();
  console.log(JSON.stringify({reports,failure,success,label:button().textContent}));
})();
"""
    )
    assert out["reports"] == ["try again", "toast"]
    assert "Stop request failed" in out["failure"]
    assert "Stop requested" in out["success"]
    assert out["label"] == "Stop requested"


def test_last_look_counts_are_not_live_progress() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
      const look = {...PAIRED_JOB.interim, pairs_completed: 7, pairs_attempted: 8, pairs_censored: 1};
      const model = missionPairedCardModel({...PAIRED_JOB, interim: look});
      delete look.pairs_attempted;
      delete look.pairs_censored;
      const legacy = missionPairedCardModel({...PAIRED_JOB, interim: look});
      console.log(JSON.stringify({progress: model.progressDone, line: missionDeltaText(model), legacy: missionDeltaText(legacy)}));
    """
    )
    assert out["progress"] == 12
    assert "Last look: 7/8 pairs evaluated · 1 censored." in out["line"]
    assert "Last look: 7/unknown pairs evaluated · unknown censored." in out["legacy"]


def test_recent_ended_job_is_not_a_decision_when_censored() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
      const job = {...PAIRED_JOB, status:"completed", result:{status:"NOT_DECIDED", difference_pp:100,
        stop_reason:"CENSORING_LIMIT", pairs_completed:7, pairs_censored:1}};
      const card = missionRecentCardNode(makeNode, missionRecentPairedModel(job));
      console.log(JSON.stringify({text: card.textContent}));
    """
    )
    assert "No decision: censoring blocked the result" in out["text"]
    assert "descriptive only" in out["text"] and "verdict:" not in out["text"]
