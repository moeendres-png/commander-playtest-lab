"""Discriminating tests for Mission Control recent finished series summary (Refs #2100)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(["node", "-"], input=script, capture_output=True, text=True)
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
"""


def test_mission_recent_cards_filters_sorts_and_separates_completed_from_attempted() -> None:
    subprocess.run(["node", "--check", str(STATIC / "missioncontrol.js")], check=True)
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const paired = [
  { series_id: "p-run", status: "running", started_at: "2026-12-04T19:00:00Z" },
  {
    series_id: "p-done", status: "completed", pod: "precon", seed_plan: {run_mode: "decide"},
    base_ref: "main", variant_ref: "rev@2", budget_pairs: 20, pairs_attempted: 20,
    ended_at: "2026-12-04T18:00:00Z", covered_by_sealed_epoch: true,
    result: {
      pairs_completed: 20, difference_pp: 6.0, difference_ci95_pp: [1.2, 10.8],
      answer: "ABOVE"
    }
  },
  {
    series_id: "p-cancel-interim", status: "cancelled", pod: "precon",
    base_ref: "main", variant_ref: "rev@3", budget_pairs: 20, pairs_attempted: 8,
    ended_at: "2026-12-04T17:30:00Z", summary_partial: true, result: null,
    interim_comparison: {
      pairs_completed: 7, difference_pp: 3.5, difference_ci95_pp: [-2.0, 9.0],
      answer: "ABOVE"
    }
  },
  {
    series_id: "p-bare-fail", status: "failed", pod: "precon",
    budget_pairs: 10, pairs_attempted: 4, created_at: "2026-12-04T15:00:00Z",
    result: null
  }
];
const batches = [
  { batch_id: "b-pend", status: "pending", started_at: "2026-12-04T19:10:00Z" },
  {
    batch_id: "b-ok", status: "completed", deck_id: "chulane-current", pod: "precon",
    table_size: 4, games_planned: 10, games_played: 10, games_completed: 10, games_failed: 0,
    games_cancelled: 0, started_at: "2026-12-04T17:18:22Z", ended_at: "2026-12-04T17:21:00Z",
    summary: {
      games_planned: 10, games_completed: 10, games_decided: 10, games_failed: 0,
      games_cancelled: 0, win_rate_percent: 20.0, mean_rounds: 17.9,
      covered_by_sealed_epoch: true,
      confidence_interval_95: { lower_percent: 5.7, upper_percent: 51.0 }
    }
  },
  {
    batch_id: "b-failed-nosum", status: "failed", deck_id: "chulane-current", pod: "precon",
    table_size: 2, games_planned: 10, games_played: 5, games_completed: 3, games_failed: 2,
    games_cancelled: 0, ended_at: "2026-12-04T17:15:00Z", summary: null
  },
  {
    batch_id: "b-cancel", status: "cancelled", deck_id: "chulane-current", pod: "precon",
    table_size: 2, games_planned: 10, games_played: 0, games_completed: 0, games_failed: 0,
    games_cancelled: 6, started_at: "2026-12-04T17:06:15Z", ended_at: "2026-12-04T17:10:40Z",
    summary: {
      games_planned: 10, games_completed: 0, games_decided: 0, games_failed: 0,
      games_cancelled: 6, win_rate_percent: null, mean_rounds: null,
      covered_by_sealed_epoch: false,
      confidence_interval_95: { lower_percent: null, upper_percent: null }
    }
  }
];
const running = missionCards(paired, batches);
const recentAll = missionRecentCards(paired, batches, 10);
const recentTop2 = missionRecentCards(paired, batches, 2);
const twoSeatGate = missionRecentBatchModel({
  batch_id: "b-2seat", status: "completed", deck_id: "chulane-current", pod: "precon",
  table_size: 2, games_planned: 10, games_played: 10, games_completed: 10,
  summary: { games_planned: 10, games_completed: 10, games_decided: 10, win_rate_percent: 50.0, covered_by_sealed_epoch: true }
});
console.log(JSON.stringify({
  runningIds: running.map(c => c.id),
  recentIds: recentAll.map(c => c.id),
  recentTop2Ids: recentTop2.map(c => c.id),
  cancelRate: recentAll.find(c => c.id === "b-cancel").winRatePercent,
  okModel: recentAll.find(c => c.id === "b-ok"),
  twoSeatGate,
  failedNoSumModel: recentAll.find(c => c.id === "b-failed-nosum"),
  pairedDone: recentAll.find(c => c.id === "p-done"),
  pairedCancelInterim: recentAll.find(c => c.id === "p-cancel-interim"),
  pairedBareFail: recentAll.find(c => c.id === "p-bare-fail")
}));
"""
    )
    assert out["runningIds"] == ["p-run", "b-pend"]
    assert out["recentIds"] == [
        "p-done",
        "p-cancel-interim",
        "b-ok",
        "b-failed-nosum",
        "b-cancel",
        "p-bare-fail",
    ]
    assert out["recentTop2Ids"] == ["p-done", "p-cancel-interim"]
    assert out["cancelRate"] is None
    assert out["okModel"]["winRatePercent"] == 20.0
    assert out["okModel"]["intervalPercent"] == [5.7, 51.0]
    assert out["okModel"]["coveredBySealedEpoch"] is True
    assert out["okModel"]["outsideQualifiedSeatRange"] is False
    assert out["twoSeatGate"]["coveredBySealedEpoch"] is False
    assert out["twoSeatGate"]["outsideQualifiedSeatRange"] is True
    # Failed batch with summary=null must use games_completed (3), NOT games_played (5)
    assert out["failedNoSumModel"]["completed"] == 3
    assert out["failedNoSumModel"]["decided"] is None
    # Paired completed keeps final answer; cancelled interim is partial and ignores interim.answer
    assert out["pairedDone"]["answer"] == "ABOVE"
    assert out["pairedDone"]["isPartial"] is False
    assert out["pairedCancelInterim"]["isPartial"] is True
    assert out["pairedCancelInterim"]["answer"] is None
    # Failed paired without result keeps completed=null and attempted=4 separately
    assert out["pairedBareFail"]["completed"] is None
    assert out["pairedBareFail"]["attempted"] == 4


def test_mission_control_renders_recent_finished_series_honestly() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const slot = makeNode("div", {});
  const paired = [
    {
      series_id: "p-done", status: "completed", pod: "precon", seed_plan: {run_mode: "decide"},
      base_ref: "main", variant_ref: "rev@2", budget_pairs: 20, pairs_attempted: 20,
      ended_at: "2026-12-04T18:00:00Z", covered_by_sealed_epoch: true,
      result: {
        pairs_completed: 20, difference_pp: 6.0, difference_ci95_pp: [1.2, 10.8],
        answer: "ABOVE"
      }
    },
    {
      series_id: "p-legacy", status: "completed", pod: "precon",
      seed_plan: {purpose: "confirmation"},
      budget_pairs: 20, pairs_attempted: 20, ended_at: "2026-12-04T17:55:00Z",
      result: {
        status: "DECIDED", answer: "ABOVE",
        pairs_completed: 20, difference_pp: 7.0, difference_ci95_pp: [2.2, 11.8]
      }
    },
    {
      series_id: "p-cancel", status: "cancelled", pod: "precon",
      base_ref: "main", variant_ref: "rev@3", budget_pairs: 20, pairs_attempted: 8,
      ended_at: "2026-12-04T17:45:00Z", summary_partial: true, result: null,
      interim_comparison: {
        pairs_completed: 7, difference_pp: 3.5, difference_ci95_pp: [-2.0, 9.0],
        answer: "ABOVE"
      }
    },
    {
      series_id: "p-fail", status: "failed", pod: "precon",
      budget_pairs: 10, pairs_attempted: 4, ended_at: "2026-12-04T17:30:00Z",
      result: null
    }
  ];
  const batches = [
    {
      batch_id: "b-ok", status: "completed", deck_id: "chulane-current", pod: "precon",
      table_size: 2, games_planned: 10, games_played: 10, games_completed: 10, games_failed: 0,
      games_cancelled: 0, started_at: "2026-12-04T17:18:22Z", ended_at: "2026-12-04T17:21:00Z",
      summary: {
        games_planned: 10, games_completed: 10, games_decided: 10, games_failed: 0,
        games_cancelled: 0, win_rate_percent: 20.0, mean_rounds: 17.9,
        covered_by_sealed_epoch: true,
        confidence_interval_95: { lower_percent: 5.7, upper_percent: 51.0 }
      }
    },
    {
      batch_id: "b-fail", status: "failed", deck_id: "chulane-current", pod: "precon",
      table_size: 2, games_planned: 10, games_played: 5, games_completed: 3, games_failed: 2,
      games_cancelled: 0, ended_at: "2026-12-04T17:15:00Z", summary: null
    }
  ];
  const deps = {
    h: makeNode, fail: () => {}, toast: () => {},
    api: async (path) => path.includes("paired") ? paired.filter(p => p.series_id !== "p-legacy") : batches
  };
  await missionControlPoll(slot, deps);
  const legacySlot = makeNode("div", {});
  await missionControlPoll(legacySlot, {
    ...deps,
    api: async (path) => path.includes("paired") ? paired.filter(p => p.series_id === "p-legacy") : [],
  });
  const cancelBatchSlot = makeNode("div", {});
  await missionControlPoll(cancelBatchSlot, {
    ...deps,
    api: async (path) => path.includes("paired") ? [] : [{
      batch_id: "b-cancel", status: "cancelled", deck_id: "chulane-current", pod: "precon",
      table_size: 2, games_planned: 10, games_played: 0, games_completed: 0, games_failed: 0,
      games_cancelled: 6, ended_at: "2026-12-04T17:10:40Z",
      summary: {
        games_planned: 10, games_completed: 0, games_decided: 0, games_failed: 0,
        games_cancelled: 6, win_rate_percent: null, mean_rounds: null,
        covered_by_sealed_epoch: false,
        confidence_interval_95: { lower_percent: null, upper_percent: null }
      }
    }]
  });
  console.log(JSON.stringify({
    text: slot.textContent,
    legacyText: legacySlot.textContent,
    cancelBatchText: cancelBatchSlot.textContent,
    buttons: findButtons(slot).map(b => b.textContent)
  }));
})();
"""
    )
    text = out["text"]
    assert "No running series in the loaded recent records." in text
    assert "Recent finished series (SIMULATED_RESULT)" in text
    assert "10 of 10 games completed" in text
    assert "Win rate seat 1: 20,0 % (10 decided games)" in text
    assert "95 % Wilson interval [5,7 %, 51,0 %]" in text
    assert "mean 17,9 rounds" in text
    assert "sealed epoch" in text
    # Failed batch with summary=null: 3 of 10 games completed (not 5) & no summary published
    assert "3 of 10 games completed · 2 failed" in text
    assert "Win rate seat 1: unknown (no summary published)." in text
    # Completed paired shows real ABOVE verdict; cancelled paired shows partial/descriptive and no verdict
    assert (
        "Difference (B \u2212 A): +6,0 pp · 95 % CI [+1,2 pp; +10,8 pp] · verdict: ABOVE." in text
    )
    assert (
        "Difference (B \u2212 A): +3,5 pp · 95 % CI [-2,0 pp; +9,0 pp] — partial (unplanned stop), descriptive only, no decision."
        in text
    )
    assert (
        "Difference (B \u2212 A): +7,0 pp · 95 % CI [+2,2 pp; +11,8 pp] — method unknown, descriptive only."
        in out["legacyText"]
    )
    assert "verdict:" not in out["legacyText"]
    # Failed paired without result does NOT mislabel attempted pairs as completed
    assert "4 of 10 pairs attempted (completed unknown)" in text
    assert "4 of 10 pairs completed" not in text
    # Cancelled batch with decided=0 says no decided game + unsealed
    assert "0 of 10 games completed · 6 cancelled" in out["cancelBatchText"]
    assert "Win rate seat 1: unknown (no decided game)." in out["cancelBatchText"]
    assert "unsealed" in out["cancelBatchText"]
    assert out["buttons"] == []


def test_mission_paired_card_titles_distinguish_table_sizes_and_recorded_methods() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const slot = makeNode("div", {});
  // The actual paired-job payload stores the method and table size in seed_plan
  // (PairedSeriesJob.to_dict). seats_per_seed is rotation, not table size.
  const paired = (stamp, status, plan) => ({
    schema: "studio-paired-series-job-1", series_id: `paired-${status}-${stamp}`,
    status, pod: "precon", base_ref: "repo:main", variant_ref: "rev@2",
    seed_plan: plan, pairs_attempted: 4, budget_pairs: 8,
    created_at: `2026-12-04T18:0${stamp}:00Z`,
    ...(status === "completed" ? {result: {
      status: "DECIDED", answer: "ABOVE", pairs_completed: 4,
      difference_pp: 20, difference_ci95_pp: [7, 42], decision_ci_pp: [15, 30],
    }} : {interim_comparison: {
      pairs_completed: 4, pairs_budget: 8, difference_pp: 20,
      difference_ci95_pp: [7, 42], decision_ci_pp: [15, 30],
    }}),
  });
  const sizesAndMethods = [
    {player_count: 6, run_mode: "decide", seats_per_seed: 1},
    {player_count: 7, run_mode: "estimate", seats_per_seed: 1},
    {player_count: 8, run_mode: "explore", seats_per_seed: 1},
    {purpose: "confirmation", seats_per_seed: 8},
  ];
  const entries = ["running", "completed"].flatMap(status =>
    sizesAndMethods.map((plan, i) => paired(i, status, plan)));
  const batches = ["running", "completed"].map(status => ({
    batch_id: `batch-${status}`, status, pod: "mixed", table_size: 4,
    created_at: "2026-12-04T17:59:00Z",
  }));
  await missionControlPoll(slot, {
    h: makeNode, api: async path => path === "/api/simulations/paired" ? entries : batches,
  });
  const active = slot.children[0].children.find(n => n.props.class === "mission-grid").children;
  const recent = slot.children[0].children.find(n => n.props.class === "mission-recent").children
    .find(n => n.props.class === "mission-grid mission-recent-grid").children;
  const titles = nodes => nodes.map(n => n.children[0].children[0].textContent).sort();
  const recentText = recent.map(n => n.textContent).join(" ");
  console.log(JSON.stringify({active: titles(active), recent: titles(recent), recentText}));
})();
"""
    )
    paired_titles = [
        "Paired series · precon · 6 seats · Decide",
        "Paired series · precon · 7 seats · Estimate",
        "Paired series · precon · 8 seats · Explore",
        "Paired series · precon · table size unknown · method unknown",
    ]
    assert out["active"] == ["Batch series · mixed · 4 seats", *paired_titles]
    assert out["recent"] == ["Batch series · mixed · 4 seats", *paired_titles]
    assert out["recentText"].count("verdict: ABOVE.") == 1
    assert "repo:main → rev@2" in out["recentText"]


def test_study_desk_filters_the_published_table_before_the_recent_limit() -> None:
    result = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const paired = Array.from({length: 7}, (_, i) => ({
  series_id: "paired-" + i, status: "completed", tested_seats: [1],
  seed_plan: {player_count: i === 0 ? 8 : 4, run_mode: "estimate",
              first_seed: i === 0 ? 0 : 13},
  ended_at: "2026-12-0" + (i + 1)
}));
const batches = [
  {batch_id: "seven", status: "running", table_size: 7, seeds: [9, 14]},
  {batch_id: "legacy", status: "running", tested_seats: [1,2,3,4,5,6,7,8]},
  {batch_id: "invalid", status: "pending", table_size: "8"}
];
const large = missionStudyView(paired, batches, "large");
const unknown = missionStudyView(paired, batches, "unknown");
console.log(JSON.stringify({large, unknown: unknown.active.map(x => x.id),
  all: missionStudyView(paired, batches, "all").recent.length}));
"""
    )
    large = result["large"]
    assert large["activeTotal"] == 3 and large["recentTotal"] == 7
    assert [card["id"] for card in large["active"]] == ["seven"]
    assert large["active"][0]["firstSeed"] == 9
    assert [card["id"] for card in large["recent"]] == ["paired-0"]
    assert large["recent"][0]["firstSeed"] == 0
    assert result["unknown"] == ["legacy", "invalid"]
    assert result["all"] == 5


def test_partial_or_malformed_run_feed_never_claims_an_empty_desk() -> None:
    result = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const cases = [];
  for (const [source, payload] of [["null-response", null], ["object-response", {}], ["offline", "offline"]]) {
    const s = makeNode("div", {});
    await missionControlPoll(s, {h: makeNode, api: async path => {
      if (path.includes("paired")) return [];
      if (payload === "offline") throw Error("offline");
      return payload;
    }});
    cases.push({source, rendered: s.textContent});
  }
  console.log(JSON.stringify({cases}));
})();
"""
    )
    cases = result["cases"]
    assert [case["source"] for case in cases] == ["null-response", "object-response", "offline"]
    for case in cases:
        rendered = case["rendered"]
        assert "Batch series unavailable" in rendered
        assert "No series is running right now." not in rendered


def test_capped_recent_feed_does_not_assert_global_idle() -> None:
    result = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  // The backend returns at most the newest 30 paired jobs. Its HTTP request can succeed
  // even when an older job is still running beyond that window.
  const allPaired = [{series_id:"older-running", status:"running"},
    ...Array.from({length:30}, (_, i) => ({series_id:`newer-${i}`, status:"completed"}))];
  const loaded = allPaired.slice(-30);
  const slot = makeNode("div", {});
  await missionControlPoll(slot, {h: makeNode, desk:{filter:"all"},
    api: async path => path.includes("paired") ? loaded : []});
  console.log(JSON.stringify({text:slot.textContent, actuallyRunning:allPaired[0].status}));
})();
"""
    )
    text = result["text"]
    assert result["actuallyRunning"] == "running"
    assert "No running series in the loaded recent records." in text
    assert "Older runs may not appear." in text
    assert "older-running" not in text
    assert "No series is running right now." not in text and "Every running series" not in text


def test_batch_titles_report_missing_table_size_independently_of_seed_zero() -> None:
    result = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const slot = makeNode("div", {});
  const payload = [
    {batch_id:"known-live", status:"running", table_size:7, seeds:[0]},
    {batch_id:"unknown-live", status:"running", opponent_ids:["one","two","three"]},
    {batch_id:"known-result", status:"completed", table_size:8, seeds:[0]},
    {batch_id:"unknown-result", status:"completed", table_size:"7", seeds:[0]}
  ];
  await missionControlPoll(slot, {h: makeNode, api: async path => path.includes("paired") ? [] : payload});
  console.log(JSON.stringify({text:slot.textContent}));
})();
"""
    )
    text = result["text"]
    assert "Batch series · 7 seats" in text
    assert "Batch series · 8 seats" in text
    assert text.count("Batch series · table size unknown") == 2
    assert text.count("First planned seed:  0") == 3
