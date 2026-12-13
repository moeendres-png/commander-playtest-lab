"""Synthetic UI regression: batch monitor renders every modeled placement column."""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "src" / "commander_lab" / "studio" / "static" / "app.js"
NODE = shutil.which("node")

# Run the real SIMULATE renderer with a small DOM shim and synthetic Batch payloads.
# Unrelated launcher, status and history helpers are not under test.
HARNESS = """
function h(tag, props, ...children) {
  return {
    tag, props, children: children.flat().filter(c => c != null && c !== false),
    append(...nodes) { this.children.push(...nodes); },
    addEventListener() {},
  };
}
const StudioUI = {
  num: (n, digits) => Number(n).toFixed(digits),
};
const BATCH_MIN_SEATS = 2, BATCH_MAX_SEATS = 8, BATCH_DEFAULT_SEATS = 4;
const BATCH_RELEASED_SEATS = 8;
const batchTableOptions = () => [];
const batchDurationNote = () => "";
const batchResultClasses = () => ({});
const batchClassLines = () => ({});
const batchCompletedStatus = () => "";
const batchReplayInfo = () => null;
const seriesPlayedText = () => "";
const batchInterimTexts = b => b.interim_summary
  ? { placements: b.interim_summary.placements_modeled, seats: [] } : null;
const batchFailureRows = () => [];
const batchDecided = () => null;
const batchSummaryTitle = () => "";
const batchLatestGames = () => [];
const state = {};
function find(node, predicate) {
  if (typeof node !== "object" || node === null) return null;
  if (predicate(node)) return node;
  for (const child of node.children) {
    const found = find(child, predicate);
    if (found) return found;
  }
  return null;
}
function contents(node) {
  return typeof node === "object" ? node.children.map(contents).join("") : String(node);
}
const CANONICAL_SOURCE = "abgeleitet aus Spielverlauf (winner_seats + players[].lost), keine Engine-Platzierungsmeldung";
function placements(size, games, provenance) {
  const scale = games / 10;
  const ranks = Object.fromEntries(Array.from({ length: size }, (_, i) => [i + 1, 0]));
  ranks[1] = scale;
  ranks[4] = size === 4 ? 7 * scale : 2 * scale;
  if (size > 4) ranks[size] = 5 * scale;
  // Only the first row is the full fixture. Later rows exercise missing historical data.
  return {
    data_class: "MODELED", provenance,
    by_seat: Array.from({ length: size }, (_, i) => ({
      seat: i + 1, label: i === 0 ? "Chulane" : null, games: i === 2 ? null : games,
      ranks: i === 1 ? { 1: scale } : ranks,
      unknown: i === 1 ? undefined : 2 * scale, mean_placement: i === 0 ? 3.50 : null,
    })),
  };
}
function exercise(size, stage) {
  const games = stage === "interim" ? 10 : 20;
  state.activeBatch = {
    status: stage === "interim" ? "running" : "completed",
    games_planned: 20, games_completed: games, games: [],
    // The final payload can carry both: only the final block should show then.
    interim_summary: { placements_modeled: placements(size, 10, CANONICAL_SOURCE) },
    summary: stage === "finished"
      ? { placements_modeled: placements(size, 20, "Legacy placement source") } : null,
  };
  const host = h("main", {});
  renderSimulations(host);
  const review = find(host, node => (node.props.class || "").startsWith("placements-block"));
  const head = find(review, node => node.tag === "thead");
  const body = find(review, node => node.tag === "tbody");
  return {
    size, stage, headings: head.children[0].children.map(contents),
    rows: body.children.map(row => row.children.map(contents)),
    dataClass: review.props["data-data-class"],
    scrollWrap: find(review, node => node.props.class === "table-wrap") !== null,
    text: contents(review),
  };
}
"""


@unittest.skipUnless(NODE, "NOT_RUN: Node is required for the synthetic SIMULATE renderer")
class ExactBatchPlacementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        app = APP.read_text(encoding="utf-8")
        start = app.index("function renderBatchEngineHint(")
        end = app.index("function formatCensoredFirstCastRound(", start)
        renderer = app[start:end]
        cases = """
const cases = [4, 6, 7, 8].flatMap(size =>
  ["interim", "finished"].map(stage => exercise(size, stage))
);
process.stdout.write(JSON.stringify(cases));
"""
        proc = subprocess.run(
            [NODE, "-"],
            input=HARNESS + renderer + cases,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=10,
            check=True,
        )
        cls.cases = json.loads(proc.stdout)

    def test_exact_placements_and_denominators(self) -> None:
        for case in self.cases:
            size, stage = case["size"], case["stage"]
            denominator = 10 if stage == "interim" else 20
            scale = denominator // 10
            with self.subTest(size=size, stage=stage):
                self.assertEqual(len(case["headings"]), size + 3)
                for rank, heading in enumerate(case["headings"][1:-2], start=1):
                    self.assertRegex(heading, rf"\b{rank}\b")
                    self.assertNotIn("+", heading)
                self.assertEqual(len(case["rows"]), size)
                first, second, third = case["rows"][:3]
                self.assertEqual(len(first), size + 3)
                self.assertEqual(first[2], f"0/{denominator} (0 %)")
                fourth = 7 if size == 4 else 2
                self.assertEqual(first[4], f"{fourth * scale}/{denominator} ({fourth * 10} %)")
                if size > 4:
                    self.assertEqual(first[size], f"{5 * scale}/{denominator} (50 %)")
                self.assertEqual(first[-2:], [f"{2 * scale}/{denominator}", "3.50"])
                self.assertEqual(second[2], "\N{EN DASH}")
                self.assertEqual(second[-2:], ["\N{EN DASH}", "\N{EN DASH}"])
                self.assertEqual(third[1], "\N{EN DASH}")

    def test_block_keeps_modeled_provenance_and_scroll_wrapper(self) -> None:
        for case in self.cases:
            with self.subTest(size=case["size"], stage=case["stage"]):
                self.assertEqual(case["dataClass"], "MODELED")
                self.assertIn("MODELED", case["text"])
                if case["stage"] == "interim":
                    self.assertIn("winner_seats + players[].lost", case["text"])
                    self.assertIn("not engine-reported placement", case["text"])
                else:
                    self.assertIn("Legacy placement source", case["text"])
                self.assertTrue(case["scrollWrap"])

    def test_placement_labels_are_english(self) -> None:
        for case in self.cases:
            with self.subTest(size=case["size"], stage=case["stage"]):
                headings = case["headings"]
                self.assertEqual(headings[0], "Seat")
                self.assertEqual(headings[-2:], ["Unknown", "Average placement"])
                self.assertIn("Source:", case["text"])
                self.assertIn("Tier List", case["text"])


if __name__ == "__main__":
    unittest.main()
