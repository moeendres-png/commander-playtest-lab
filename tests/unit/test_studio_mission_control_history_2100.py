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
console.log(JSON.stringify({
  runningIds: running.map(c => c.id),
  recentIds: recentAll.map(c => c.id),
  recentTop2Ids: recentTop2.map(c => c.id),
  cancelRate: recentAll.find(c => c.id === "b-cancel").winRatePercent,
  okModel: recentAll.find(c => c.id === "b-ok"),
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
    assert "No series is running right now." in text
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
