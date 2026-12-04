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


def test_mission_recent_cards_filters_sorts_and_limits() -> None:
    subprocess.run(["node", "--check", str(STATIC / "missioncontrol.js")], check=True)
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
const paired = [
  { series_id: "p-run", status: "running", started_at: "2026-12-04T19:00:00Z" },
  {
    series_id: "p-done", status: "completed", pod: "precon",
    base_ref: "main", variant_ref: "rev@2", budget_pairs: 20, pairs_attempted: 20,
    ended_at: "2026-12-04T18:00:00Z", covered_by_sealed_epoch: true,
    result: {
      pairs_completed: 20, difference_pp: 6.0, difference_ci95_pp: [1.2, 10.8],
      answer: "variant_better"
    }
  },
  {
    series_id: "p-bare-fail", status: "failed", pod: "precon",
    budget_pairs: 10, started_at: "2026-12-04T15:00:00Z"
  }
];
const batches = [
  { batch_id: "b-pend", status: "pending", started_at: "2026-12-04T19:10:00Z" },
  {
    batch_id: "b-ok", status: "completed", deck_id: "chulane-current", pod: "precon",
    table_size: 2, games_planned: 10, games_played: 10, games_failed: 0, games_cancelled: 0,
    started_at: "2026-12-04T17:18:22Z", ended_at: "2026-12-04T17:21:00Z",
    summary: {
      games_planned: 10, games_completed: 10, games_decided: 10, games_failed: 0,
      games_cancelled: 0, win_rate_percent: 20.0, mean_rounds: 17.9,
      covered_by_sealed_epoch: true,
      confidence_interval_95: { lower_percent: 5.7, upper_percent: 51.0 }
    }
  },
  {
    batch_id: "b-cancel", status: "cancelled", deck_id: "chulane-current", pod: "precon",
    table_size: 2, games_planned: 10, games_played: 0, games_failed: 0, games_cancelled: 6,
    started_at: "2026-12-04T17:06:15Z", ended_at: "2026-12-04T17:10:40Z",
    summary: {
      games_planned: 10, games_completed: 0, games_decided: 0, games_failed: 0,
      games_cancelled: 6, win_rate_percent: null, mean_rounds: null,
      covered_by_sealed_epoch: false,
      confidence_interval_95: { lower_percent: null, upper_percent: null }
    }
  }
];
const running = missionCards(paired, batches);
const recentAll = missionRecentCards(paired, batches, 5);
const recentTop2 = missionRecentCards(paired, batches, 2);
console.log(JSON.stringify({
  runningIds: running.map(c => c.id),
  recentIds: recentAll.map(c => c.id),
  recentTop2Ids: recentTop2.map(c => c.id),
  cancelRate: recentAll.find(c => c.id === "b-cancel").winRatePercent,
  okModel: recentAll.find(c => c.id === "b-ok"),
  pairedModel: recentAll.find(c => c.id === "p-done"),
  bareFailModel: recentAll.find(c => c.id === "p-bare-fail")
}));
"""
    )
    assert out["runningIds"] == ["p-run", "b-pend"]
    assert out["recentIds"] == ["p-done", "b-ok", "b-cancel", "p-bare-fail"]
    assert out["recentTop2Ids"] == ["p-done", "b-ok"]
    assert out["cancelRate"] is None
    assert out["okModel"]["winRatePercent"] == 20.0
    assert out["okModel"]["intervalPercent"] == [5.7, 51.0]
    assert out["okModel"]["coveredBySealedEpoch"] is True
    assert out["pairedModel"]["differencePp"] == 6.0
    assert out["pairedModel"]["answer"] == "variant_better"
    assert out["bareFailModel"]["differencePp"] is None


def test_mission_control_renders_recent_finished_series_honestly() -> None:
    out = _run_node(
        _PREAMBLE
        + _sources()
        + r"""
(async () => {
  const slot = makeNode("div", {});
  const paired = [{
    series_id: "p-done", status: "completed", pod: "precon",
    base_ref: "main", variant_ref: "rev@2", budget_pairs: 20, pairs_attempted: 20,
    ended_at: "2026-12-04T18:00:00Z", covered_by_sealed_epoch: true,
    result: {
      pairs_completed: 20, difference_pp: 6.0, difference_ci95_pp: [1.2, 10.8],
      answer: "variant_better"
    }
  }];
  const batches = [
    {
      batch_id: "b-ok", status: "completed", deck_id: "chulane-current", pod: "precon",
      table_size: 2, games_planned: 10, games_played: 10, games_failed: 0, games_cancelled: 0,
      started_at: "2026-12-04T17:18:22Z", ended_at: "2026-12-04T17:21:00Z",
      summary: {
        games_planned: 10, games_completed: 10, games_decided: 10, games_failed: 0,
        games_cancelled: 0, win_rate_percent: 20.0, mean_rounds: 17.9,
        covered_by_sealed_epoch: true,
        confidence_interval_95: { lower_percent: 5.7, upper_percent: 51.0 }
      }
    },
    {
      batch_id: "b-cancel", status: "cancelled", deck_id: "chulane-current", pod: "precon",
      table_size: 2, games_planned: 10, games_played: 0, games_failed: 0, games_cancelled: 6,
      started_at: "2026-12-04T17:06:15Z", ended_at: "2026-12-04T17:10:40Z",
      summary: {
        games_planned: 10, games_completed: 0, games_decided: 0, games_failed: 0,
        games_cancelled: 6, win_rate_percent: null, mean_rounds: null,
        covered_by_sealed_epoch: false,
        confidence_interval_95: { lower_percent: null, upper_percent: null }
      }
    }
  ];
  const deps = {
    h: makeNode, fail: () => {}, toast: () => {},
    api: async (path) => path.includes("paired") ? paired : batches
  };
  await missionControlPoll(slot, deps);
  console.log(JSON.stringify({
    text: slot.textContent,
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
    assert "0 of 10 games completed · 6 cancelled" in text
    assert "Win rate seat 1: unknown (no decided game)." in text
    assert "unsealed" in text
    assert (
        "Difference (B \u2212 A): +6,0 pp · 95 % CI [+1,2 pp; +10,8 pp] · verdict: variant_better."
        in text
    )
    assert out["buttons"] == []
