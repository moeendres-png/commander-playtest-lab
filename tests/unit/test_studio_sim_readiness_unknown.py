"""BUILD readiness: the filter, its message and the deck must not hide unknowns."""

import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static/app.js"


def test_missing_sim_status_counts_as_not_ready() -> None:
    source = APP.read_text(encoding="utf-8")
    assert 'currentCards.filter((card) => card.sim_status !== "OK")' in source
    assert 'card.sim_status && card.sim_status !== "OK"' not in source
    assert 'card.sim_status || "UNKNOWN"' in source


def test_empty_deck_and_empty_pool_prove_no_readiness() -> None:
    source = APP.read_text(encoding="utf-8")
    assert "if (currentCards.length && !notReady.length)" in source
    assert "simulation readiness is unknown" in source
    assert "info.ready === info.total" in source
    assert "extra.ready === extra.total" in source


def test_readiness_controls_and_deck_rendering() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is required for the BUILD controls")
    result = subprocess.run(
        [node, "-e", _CHECK, str(APP)], capture_output=True, text=True, timeout=15, check=False
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"


_CHECK = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm");
const source = require("node:fs").readFileSync(process.argv[1], "utf8");
const fields = {"f-sim": {}, "f-sim-text": {}, "f-sim-label": {}};
const box = fields["f-sim"], label = fields["f-sim-label"], text = fields["f-sim-text"];
const state = {issues: [], byId: new Map([[1, {name: "Known", sim_status: "OK"}]])};
const messages = [];
const app = vm.createContext({
  state, $: id => fields[id], buildCopy: en => en, toast: msg => messages.push(msg),
  h: (tag, attrs, ...children) => children, renderEngineCheck() {},
  StudioUI: {num: String, simStatusLabel: status => status}
});
for (const name of ["poolReadiness", "simAllReady", "renderSimReadiness", "deckCards", "renderCheck"]) {
  const start = source.indexOf("function " + name + "(");
  if (start >= 0) vm.runInContext(source.slice(start, source.indexOf("\n}", start) + 2), app);
}
let change;
box.addEventListener = (name, callback) => { if (name === "change") change = callback; };
const start = source.indexOf('$("f-sim").addEventListener("change"');
vm.runInContext(source.slice(start, source.indexOf("\n  });", start) + 6), app);
const full = {available: true, ready: 2, total: 2};
const empty = {available: true, ready: 0, total: 0};
function check(info, extra, included, expected) {
  Object.assign(state, {simReadiness: info, simReadinessUnowned: extra, includeUnowned: included});
  box.checked = true;
  app.renderSimReadiness();
  assert.equal(Boolean(box.disabled), expected === "unknown");
  assert.equal(box.checked, expected !== "unknown");
  assert.equal(text.textContent.includes("unknown"), expected === "unknown");
  assert.equal(label.title.includes("All cards"), expected === "ready");
  messages.length = 0;
  box.checked = true;
  change();
  assert.equal(messages.length, expected === "ready" ? 1 : 0);
  if (messages.length) assert.equal(messages[0], label.title);
}
check(full, undefined, false, "ready");
check(empty, undefined, false, "unknown");
check(full, null, true, "unknown");
check(full, undefined, true, "unknown");
for (const invalid of [null, undefined, {available:true}, {...full, available:false},
                       {...full, available:1}, {...full, ready:3}, {...full, ready:-1},
                       {...full, total:1.5}, {...full, ready:"2", total:"2"}]) {
  check(invalid, null, false, "unknown");
  check(full, invalid, true, "unknown");
}
check(full, {available:false, ready:0, total:0}, false, "unknown");
check(full, empty, true, "ready");
check({...full, ready:0}, null, false, "partial");
check(full, {...full, ready:1}, true, "partial");
check(full, full, true, "ready");
assert.match(text.textContent, /collection 2 of 2 .*outside collection 2 of 2/);
function deck(commanders, ids) {
  state.commanderIds = commanders;
  state.list = new Map(ids.map(id => [id, 1]));
  const output = [];
  app.renderCheck({append: (...nodes) => output.push(...nodes)});
  return output.flat(Infinity).join(" ");
}
assert.match(deck([], []), /simulation readiness is unknown/);
assert.match(deck([1], [1]), /All 1 unique/);
for (const missing of [deck([1], ["secret"]), deck(["secret"], [1]), deck([], ["secret"])]) {
  assert.match(missing, /UNKNOWN/);
  assert.doesNotMatch(missing, /secret|All \d+ unique/);
}
state.byId.set(2, {name:"Pending"});
assert.match(deck([1], [2]), /Pending: UNKNOWN/);
console.log("ok");
"""
