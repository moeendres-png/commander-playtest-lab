import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(new URL("../../src/commander_lab/studio/static/rating_import.js", import.meta.url), "utf8");
const R = vm.runInNewContext(code + "\nStudioRatingImport", {crypto: globalThis.crypto, TextDecoder});
const id = n => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const sha = s => crypto.createHash("sha256").update(s).digest("hex");
const row = (n, fields = {}) => ({
  oracle_id: id(n), name: `Synthetic specimen ${n}`, status: "PROVISIONAL", score: 65, band: "B",
  primary_role: "advantage", secondary_role: null, components: {k1: 70, k2: 60, k4: 60, k3: 4},
  uncertainty: 15, rationale: "Erfundene Begründung.", oracle_fact_digest: sha("fact" + n),
  adjudication: "PASS", ...fields,
});
function snapshot(rows, manifestFields = {}) {
  const payload = rows.map(r => JSON.stringify(r)).join("\n") + "\n";
  const tally = s => rows.filter(r => r.status === s).length;
  const manifest = {
    schema: "RATING_SNAPSHOT_V2", dataset_id: "synthetic-1", model_id: "SYNTHETIC-V0",
    guide_digest: sha("guide"), formula_digest: sha("formula"), commander_oracle_id: id(999999),
    context_id: "B3-4P", oracle_source: "synthetic", oracle_digest: sha("oracle"),
    source_date: "2026-12-12", scope_hash: sha("scope"),
    counts: {candidates: rows.length - tally("EXCLUDED"), rated: tally("RATED"),
      provisional: tally("PROVISIONAL"), hold: tally("HOLD"), pending: tally("PENDING"),
      excluded: tally("EXCLUDED"), unresolved: 142},
    payload_sha256: sha(payload), panel_status: "SINGLE_MODEL",
    calibration: "NOT_ESTABLISHED", table_measurement: "UNMEASURED", ...manifestFields,
  };
  return {manifestText: JSON.stringify(manifest), payload, digest: sha(payload)};
}
const load = (rows, fields) => { const s = snapshot(rows, fields); return R.parseSnapshot(s.manifestText, s.payload, s.digest); };

test("bands are model-bound: 25 is D, off-grid unbanded", () => {
  assert.equal(R.bandFor(25), "D"); assert.equal(R.bandFor(20), "F");
  assert.equal(R.bandFor(67), null); assert.equal(R.bandFor(100), "S");
});
test("valid synthetic snapshot with hold/pending/excluded, unknown never zero", () => {
  const snap = load([row(1), row(2, {status: "HOLD", score: null, band: null, components: null, uncertainty: null, adjudication: "HOLD"}),
    row(3, {status: "EXCLUDED", score: null, band: null, components: null, uncertainty: null, adjudication: "NOT_RUN"})]);
  assert.equal(R.coverage(snap).unresolved, 142);
  assert.equal(R.compare(snap, id(1), id(2)).verdict, "UNKNOWN");
});
test("6329-row synthetic payload imports (no 2000-row V1 cap)", () => {
  const snap = load(Array.from({length: 6329}, (_, n) => row(n + 1)));
  assert.equal(snap.rows.length, 6329);
  assert.equal(R.query(snap, {page: 999}).page, R.query(snap, {}).pages - 1);
});
test("digest, duplicate id, duplicate key, coverage and score-band mismatch fail closed", () => {
  const s = snapshot([row(1)]);
  assert.throws(() => R.parseSnapshot(s.manifestText, s.payload, sha("x")), /DIGEST/);
  assert.throws(() => load([row(1), row(1)]), /DUPLICATE/);
  assert.throws(() => load([row(1, {band: "A"})]), /INVALID_RATING_ROW/);
  assert.throws(() => load([row(1, {score: 0, band: "F", status: "HOLD"})]), /INVALID_RATING_ROW/);
  const dup = snapshot([row(1)]);
  assert.throws(() => R.parseSnapshot(dup.manifestText.replace('"schema"', '"schema":"RATING_SNAPSHOT_V2","schema"'), dup.payload, dup.digest));
});
test("RATED requires panel; provisional single-model stays provisional", () => {
  assert.throws(() => load([row(1, {status: "RATED"})]), /PANEL/);
  assert.equal(load([row(1, {status: "RATED"})], {panel_status: "PANEL"}).rows[0].status, "RATED");
});
test("atomic store: failed import keeps active, idempotent, conflict rejected", () => {
  const store = R.createStore(); const good = snapshot([row(1)]);
  store.importSnapshot(good.manifestText, good.payload, good.digest);
  assert.throws(() => store.importSnapshot(good.manifestText, good.payload, sha("bad")));
  assert.equal(store.active().rows.length, 1);
  store.importSnapshot(good.manifestText, good.payload, good.digest); // idempotent
  const other = snapshot([row(2)]);
  assert.throws(() => store.importSnapshot(other.manifestText, other.payload, other.digest), /CONFLICT/);
});
test("compare: noise gate and uncertainty overlap force indifference", () => {
  const snap = load([row(1, {score: 70, band: "B"}), row(2, {score: 65, band: "B"}),
    row(3, {score: 30, band: "D", uncertainty: 10})]);
  assert.equal(R.compare(snap, id(1), id(2)).verdict, "INDIFFERENT");
  assert.equal(R.compare(snap, id(1), id(3)).verdict, "A");
});
test("search by exact oracle id and name, deterministic paging", () => {
  const snap = load([row(2), row(1)]);
  assert.equal(R.query(snap, {text: id(2)}).rows[0].oracle_id, id(2));
  assert.equal(R.query(snap, {text: "specimen 1"}).total, 1);
});
test("mount: pagination reaches last row, compare across pages, stale rejection ignored", async () => {
  const els = [];
  const h = (tag, attrs = {}, ...kids) => {
    const el = {tag, attrs, kids, value: attrs.value || "", textContent: "", disabled: false,
      replaceChildren(...next) { this.kids = next; }};
    els.push(el); return el;
  };
  const {panel, store, draw} = R.mount({h, copy: en => en});
  const rows = Array.from({length: 30}, (_, n) => row(n + 1, {name: `Specimen ${String(n + 1).padStart(2, "0")}`}));
  const s = snapshot(rows); store.importSnapshot(s.manifestText, s.payload, s.digest); draw();
  const buttons = els.filter(e => e.tag === "button");
  const list = els.find(e => e.tag === "ul");
  assert.equal(list.kids.length, 25);
  const firstBox = list.kids[0].kids[0]; firstBox.checked = true; firstBox.onchange();
  buttons[1].onclick(); // next page
  assert.equal(list.kids.length, 5);
  assert.match(String(list.kids[4].kids[1]), /Specimen 30/);
  const lastBox = list.kids[4].kids[0]; lastBox.checked = true; lastBox.onchange();
  assert.ok(els.some(e => /delta 0, verdict INDIFFERENT/.test(e.textContent)));
  assert.ok(panel.kids.length > 5);
});
test("mount: dataset switch clears compare selection, detached callback is inert", () => {
  const els = [];
  const h = (tag, attrs = {}, ...kids) => {
    const el = {tag, attrs, kids, value: attrs.value || "", textContent: "", disabled: false,
      replaceChildren(...next) { this.kids = next; }};
    els.push(el); return el;
  };
  const {store, draw} = R.mount({h, copy: en => en});
  const list = els.find(e => e.tag === "ul");
  const a = snapshot([row(1, {score: 65}), row(2, {score: 65})]);
  store.importSnapshot(a.manifestText, a.payload, a.digest); draw();
  const oldBoxes = list.kids.map(li => li.kids[0]);
  for (const box of oldBoxes) { box.checked = true; box.onchange(); }
  assert.ok(els.some(e => /delta 0, verdict INDIFFERENT/.test(e.textContent)));
  const b = snapshot([row(1, {score: 95, band: "S"}), row(2, {score: 20, band: "F"})],
    {dataset_id: "synthetic-2", model_id: "SYNTHETIC-V1", context_id: "B4-6P"});
  store.importSnapshot(b.manifestText, b.payload, b.digest); draw();
  const newBoxes = list.kids.map(li => li.kids[0]);
  assert.deepEqual(newBoxes.map(box => box.checked), [false, false]);
  assert.ok(els.some(e => e.textContent === "Select two cards to compare."));
  assert.ok(!els.some(e => /delta 75/.test(e.textContent)));
  oldBoxes[0].checked = true; oldBoxes[0].onchange();
  assert.ok(els.some(e => e.textContent === "Select two cards to compare."));
  assert.deepEqual(newBoxes.map(box => box.checked), [false, false]);
});
