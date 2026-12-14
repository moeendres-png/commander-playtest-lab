import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_abilities.js", import.meta.url), "utf8");
const mount = vm.runInNewContext(code + "\nStudioTamAbilities.referenceExplorer", {URLSearchParams});
const scope = {deck_id: "Tam", branch: "main", revision_id: "A", draft_stamp: "", epoch: 0};
const text = node => typeof node === "string" ? node : node.textContent || node.children.map(text).join(" ");
function fixture() {
  let current = scope;
  const calls = [];
  const h = (tag, props, ...children) => ({tag, props, children, isConnected: true,
    addEventListener(type, fn) { this[type] = fn; },
    replaceChildren(...items) { this.children = items; }});
  const ui = mount({h, scope: () => current,
    api: url => new Promise((resolve, reject) => calls.push({url, resolve, reject}))});
  const toggle = open => { ui.details.open = open; return ui.details.toggle(); };
  return {calls, toggle, read: () => text(ui.details),
    change(value) { current = value; ui.recheck(); }};
}
const row = (n, name, quantity, current_quantity) => ({
  zone: n === 0 ? "commander" : "main", name, quantity, current_quantity,
  oracle_id: n === 0 ? "c92c7744-0c92-4a36-9ada-4ffca812009e" : "00000000-0000-0000-0000-" + String(n).padStart(12, "0")
});
const answer = () => ({scope, source_url: "https://proxyscriptorium.com/blogs/deck-guides/how-to-play-tam-the-possibility-in-commander",
  source_reported_bracket: 3, catalog_date: "2026-12-07", captured_on: "2026-12-11",
  canonical_sha256: "a".repeat(64), current_complete: true,
  rows: [row(0, "Tam, the Possibility", 1, 1), row(1, "Forest", 1, 3), row(2, "Island", 98, 96)]});

test("no default fetch; 3 vs 1 Forest counts one shared and two extra, commander excluded", async () => {
  const f = fixture();
  assert.equal(f.calls.length, 0);
  const pending = f.toggle(true);
  assert.equal(f.calls.length, 1);
  assert.equal(f.calls[0].url, "/api/tam/reference?deck_id=Tam&branch=main&revision_id=A&draft_stamp=");
  f.calls[0].resolve(answer());
  await pending;
  assert.match(f.read(), /Shared: 97\/99.*Current only: 2.*Reference only: 2/);
  assert.match(f.read(), /Forest 1 3 \+2.*Island 98 96 −2/);
  assert.match(f.read(), /Commander: Tam, the Possibility/);
  assert.match(f.read(), /Source-reported Bracket 3/);
  await f.toggle(false);
  assert.doesNotMatch(f.read(), /Forest/);
});

test("partial draft: known overlap is a lower bound, no absence or exact delta", async () => {
  const f = fixture(), payload = answer();
  payload.current_complete = false;
  payload.rows[2].current_quantity = null;
  payload.source_reported_bracket = null;
  const pending = f.toggle(true);
  f.calls[0].resolve(payload);
  await pending;
  assert.match(f.read(), /At least 1\/99.*Forest 1 ≥3.*Island 98 Unknown/);
  assert.match(f.read(), /Bracket unknown/);
  assert.doesNotMatch(f.read(), /only:|\+2|−2/);
});

test("invalid or stale payload cannot produce a comparison", async () => {
  for (const change of [
    p => p.rows.pop(), p => p.rows[1].quantity = true, p => p.rows[0].current_quantity = 0,
    p => p.rows[1].current_quantity = null, p => p.rows[1].current_quantity = 4,
    p => p.rows[1].oracle_id = p.rows[2].oracle_id, p => p.current_complete = "false",
    p => p.source_url = "https://example.invalid", p => p.scope = {...scope, revision_id:"old"},
    p => p.canonical_sha256 = "", p => p.rows[2].name = " ",
    p => p.source_reported_bracket = true, p => p.catalog_date = "2026-02-31", p => delete p.captured_on
  ]) {
    const f = fixture(), p = answer(), pending = f.toggle(true);
    change(p);
    f.calls[0].resolve(p);
    await pending;
    assert.match(f.read(), /unavailable/);
    assert.doesNotMatch(f.read(), /Shared|Forest/);
  }
});

test("leaving or changing the draft invalidates pending and rendered comparisons", async () => {
  const f = fixture(), pending = f.toggle(true);
  f.change({...scope, epoch:1});
  f.calls[0].resolve(answer());
  await pending;
  assert.doesNotMatch(f.read(), /Forest/);
  const again = f.toggle(true);
  f.calls[1].resolve(answer());
  await again;
  assert.match(f.read(), /Forest/);
  f.change(null);
  assert.doesNotMatch(f.read(), /Forest/);
});


test("copies outside the reference still contribute to current-only, with no identity lookup", async () => {
  const f = fixture(), p = answer(), pending = f.toggle(true);
  p.rows[2].current_quantity = 0;
  f.calls[0].resolve(p);
  await pending;
  assert.match(f.read(), /Shared: 1\/99.*Current only: 98.*Reference only: 98/);
  assert.match(f.read(), /Island 98 0 −98/);
  assert.equal(f.calls.length, 1);
});

test("catalog refusal gives recovery guidance, never a diff or an automatic retry", async () => {
  for (const detail of ["invalid_catalog_printing_id", "catalog_printing_conflict",
    "catalog_snapshot_mismatch", "catalog_snapshot_incomplete", "catalog_projection_mismatch"]) {
    const f = fixture(), pending = f.toggle(true);
    f.calls[0].reject({status: 503, detail});
    await pending;
    assert.match(f.read(), /catalog could not be verified.*2026-12-07.*reopen/);
    assert.doesNotMatch(f.read(), /Shared|Forest/);
    assert.equal(f.calls.length, 1);
    await f.toggle(false);
    const retry = f.toggle(true);
    f.calls[1].resolve(answer());
    await retry;
    assert.match(f.read(), /Shared: 97\/99/);
    assert.doesNotMatch(f.read(), /unavailable/);
  }
});

test("revision, unknown and late errors cannot falsely blame the catalog or leak details", async () => {
  for (const status of [409, 503, 500]) {
    const f = fixture(), pending = f.toggle(true);
    f.calls[0].reject({status, detail: "private-message"});
    await pending;
    assert.match(f.read(), status === 409 ? /current deck revision/ : /unavailable/);
    assert.doesNotMatch(f.read(), /2026-12-07|private-message|Shared/);
  }
  const f = fixture(), pending = f.toggle(true);
  f.change({...scope, epoch: 1});
  f.calls[0].reject({status: 503, detail: "invalid_catalog_printing_id"});
  await pending;
  assert.doesNotMatch(f.read(), /unavailable|2026-12-07/);
});
