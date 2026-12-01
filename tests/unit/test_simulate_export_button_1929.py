"""#1929 follow-up: the export button of the SIMULATE result views.

PR #1990 built the one-click report (route ``/api/experiments/{id}/export``)
without a UI entry point. This package adds the links: in the experiment
detail view (both formats, only for a run that counts as a result) and as
compact HTML/JSON links in the experiment list row. The UI only links to
the route — the numbers are rendered by the server from the stored run,
never recomputed in the browser.

The JS runs in the repo's node harness (same shape as
``test_studio_static_guards``): a fake ``h`` records tag/attrs/kids, so the
tests assert the rendered anchors, their hrefs and the gating.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from commander_lab.studio import paired_series

STATIC = Path(paired_series.__file__).resolve().parent / "static"


def _node() -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not available")
    return node


_HARNESS = r"""
const vm = require("vm");
const fs = require("fs");
function node(tag, attrs, kids) {
  const n = { tag, attrs: attrs || {}, kids: [], value: "", disabled: Boolean(attrs && attrs.disabled) };
  n.replaceChildren = (...k) => { n.kids = k.flat(9).filter((x) => x !== null && x !== undefined && x !== false); };
  n.append = (...k) => { n.kids.push(...k); };
  n.replaceChildren(...kids);
  return n;
}
const h = (tag, attrs, ...kids) => node(tag, attrs, kids);
const text = (n) => (typeof n === "string" || typeof n === "number" ? String(n) : n.kids.map(text).join(""));
const all = (n) => (typeof n === "object" && n !== null ? [n, ...n.kids.flatMap(all)] : []);
const anchors = (root) => all(root).filter((x) => x.tag === "a").map((x) => ({ href: x.attrs.href, download: x.attrs.download, label: text(x), aria: x.attrs["aria-label"] || null }));
globalThis.StudioUI = { num: (v, d = 0) => String(v), germanError: (e) => "Fehler" };
vm.runInThisContext(fs.readFileSync("zahl.js", "utf8"));
vm.runInThisContext(fs.readFileSync("experiments.js", "utf8"));
const E = module.exports;
const out = {};

// href builder: the id is URL-encoded, the format is the route's parameter
out.hrefHtml = E.experimentExportHref("exp 1/x", "html");
out.hrefJson = E.experimentExportHref("exp-1", "json");

// detail block: a completed run gets both download anchors
const done = { experiment_id: "exp-1-1-a", experiment: { experiment_id: "exp-1-1-a" },
  result: { series_id: "paired-1", counts_as_result: true } };
out.doneAnchors = anchors(E.experimentExport(h, done));
out.doneText = text(E.experimentExport(h, done));

// a run without a result gets no export block at all
const open = { experiment_id: "exp-2", experiment: { experiment_id: "exp-2" },
  result: { series_id: "paired-2", counts_as_result: false } };
out.openAnchors = anchors(E.experimentExport(h, open));

// a legacy series (no experiment) falls back to its series_id
const legacy = { experiment_id: null, experiment: null,
  result: { series_id: "paired-9", counts_as_result: true } };
out.legacyAnchors = anchors(E.experimentExport(h, legacy));

// no id anywhere: no block, no broken link
const noId = { experiment: null, result: { counts_as_result: true } };
out.noIdAnchors = anchors(E.experimentExport(h, noId));

// list rows: a completed row carries the compact links with the row key,
// an unfinished row carries none
const rowDone = { series_id: "paired-1", created_at: "2026-11-22T10:00:00", status_text: "abgeschlossen",
  counts_as_result: true, pairs_completed: 4, pairs_planned: 4, pairs_attempted: 4,
  table_size: 4, table_size_check: "consistent",
  experiment: { experiment_id: "exp-1-1-a", question: "Frage", purpose: "exploration", decision_text: "offen" } };
const rowOpen = { ...rowDone, counts_as_result: false, pairs_completed: 0,
  experiment: { experiment_id: "exp-2", question: "Frage", purpose: "exploration", decision_text: "offen" } };
out.listDone = anchors(E.experimentListTable(h, { series: [rowDone] }, () => {}));
out.listOpen = anchors(E.experimentListTable(h, { series: [rowOpen] }, () => {}));

process.stdout.write(JSON.stringify(out));
"""


def _run() -> dict[str, object]:
    done = subprocess.run(
        [_node(), "-e", _HARNESS],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
        cwd=STATIC,
    )
    out: dict[str, object] = json.loads(done.stdout)
    return out


def test_export_href_encodes_the_id_and_names_the_format() -> None:
    out = _run()
    assert out["hrefHtml"] == "/api/experiments/exp%201%2Fx/export?format=html"
    assert out["hrefJson"] == "/api/experiments/exp-1/export?format=json"


def test_detail_block_links_both_formats_for_a_completed_run() -> None:
    out = _run()
    anchors = out["doneAnchors"]
    assert isinstance(anchors, list)
    assert [a["href"] for a in anchors] == [
        "/api/experiments/exp-1-1-a/export?format=html",
        "/api/experiments/exp-1-1-a/export?format=json",
    ]
    assert all(a["download"] == "" for a in anchors)
    assert "SIMULATED_RESULT" in str(out["doneText"])


def test_detail_block_is_absent_without_a_result_or_an_id() -> None:
    out = _run()
    assert out["openAnchors"] == []
    assert out["noIdAnchors"] == []


def test_detail_block_falls_back_to_the_series_id_for_legacy_runs() -> None:
    out = _run()
    anchors = out["legacyAnchors"]
    assert isinstance(anchors, list)
    assert anchors[0]["href"] == "/api/experiments/paired-9/export?format=html"


def test_list_row_links_only_for_completed_runs() -> None:
    out = _run()
    done = out["listDone"]
    assert isinstance(done, list)
    assert [a["href"] for a in done] == [
        "/api/experiments/exp-1-1-a/export?format=html",
        "/api/experiments/exp-1-1-a/export?format=json",
    ]
    assert all(a["aria"] for a in done)
    assert out["listOpen"] == []
