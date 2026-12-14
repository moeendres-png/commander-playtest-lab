import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const ui = fs.readFileSync(new URL("../../src/commander_lab/studio/static/ui.js", import.meta.url), "utf8");
const code = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_discovery.js", import.meta.url), "utf8");
const h = (tag, props, ...children) => ({tag, props, children: children.filter(Boolean)});
const text = node => typeof node === "string" ? node : node.children.map(text).join(" ");
const row = {source: "edhrec", bracket: 4, attested: true, selected: true, status: "recorded",
  reason: "eligible", n: 109, total: 209, snapshot_date: "2026-11-17", snapshot_ref: "9f2918b5ad737b9c"};
function render(cohorts, german = false, available = true) {
  const d = vm.runInNewContext(ui + "\n" + code + "\nStudioTamDiscovery", {
    StudioLocale: {text: (en, de) => german ? de : en},
    document: {addEventListener() {}, documentElement: {lang: german ? "de" : "en", dataset: {studioPane: "simulate"}}},
    location: {pathname: "/index.html"},
  });
  const evidence = {cohorts, guides: [], available};
  const before = JSON.stringify(evidence);
  const section = d.evidenceSources(h, {evidence}, null);
  assert.equal(JSON.stringify(evidence), before);
  const details = section?.children.find(x => x.tag === "details");
  if (!details) return null;
  assert.equal(details.props.open, undefined);
  return details.children[1].children.map(text).join(" | ");
}

test("source-specific n/N and date, thin and missing remain separate", () => {
  const thin = {...row, bracket: 5, n: 8, total: 10, reason: "thin_cohort"};
  const rows = [thin, row, {...row, source: "archidekt", bracket: 3}];
  assert.match(render(rows), /B3 +Unknown \| B4 +109\/209 · 52.2% · 2026-11-17 \| B5 +Thin sample · N=10 · 2026-11-17$/);
  assert.match(render(rows, true), /52,2 %/);
  assert.match(render([{...row, bracket: 3, n: 272, total: 763}]), /272\/763 · 35.6%/);
  assert.equal(render([{...row, source: "archidekt"}]), null);
  assert.equal(render([row], false, false), null);
  assert.equal(render([]), null);
});

test("unknown, zero, singleton, threshold and near-zero/extreme values", () => {
  for (const [n, reason, pattern] of [
    [null, "unknown", /B4 +Unknown/], [0, "recorded_zero", /Recorded zero · 0\/20/],
    [1, "singleton", /Recorded once · 1\/20/], [2, "eligible", /2\/20 · 10.0%/],
  ]) assert.match(render([{...row, n, total: 20, reason}]), pattern);
  assert.match(render([{...row, n: 2, total: 10000}]), /<0.1%/);
  assert.match(render([{...row, n: 9999, total: 10000}]), />99.9%/);
});

test("unattested, duplicate, malformed and conflicting inputs cannot produce rates", () => {
  for (const delta of [{n: 0}, {n: 1}, {n: 210}, {n: 2.5}, {total: null}, {total: 19, n: 9},
    {selected: false}, {attested: false}, {status: "unknown"}, {reason: "conflict"},
    {snapshot_date: "2026-02-31"}, {snapshot_ref: null}, {snapshot_ref: "bad"}]) {
    assert.match(render([{...row, ...delta}]), /B4 +Unknown/);
  }
  assert.doesNotMatch(render([row, {...row, n: 13}]), /%/);
});
