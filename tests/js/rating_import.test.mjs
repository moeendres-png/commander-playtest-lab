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
test("RATED requires an authorized panel; self-declared panel stays unverified", () => {
  assert.throws(() => load([row(1, {status: "RATED"})]), /PANEL/);
  assert.throws(() => load([row(1, {status: "RATED"})], {panel_status: "PANEL"}), /PANEL_UNVERIFIED/);
  assert.equal(load([row(1)]).rows[0].status, "PROVISIONAL");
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

test("self-declared panel is not authorization: RATED rejected, provisional labelled unverified", () => {
  assert.throws(() => load([row(1, {status: "RATED"})], {panel_status: "PANEL"}), /PANEL_UNVERIFIED/);
  const snap = load([row(1)]);
  assert.equal(R.coverage(snap).authorization, "SELF_DECLARED_UNVERIFIED");
  assert.equal(snap.authorization, "SELF_DECLARED_UNVERIFIED");
});
test("criteria and adjudication fully validated, roles distinct", () => {
  assert.throws(() => load([row(1, {components: null})]), /INVALID_RATING_ROW/);
  assert.throws(() => load([row(1, {components: {k1: 12.34, k2: 60, k4: 60, k3: 4}})]), /INVALID_RATING_ROW/);
  assert.throws(() => load([row(1, {components: {k1: 70, k2: 60, k4: 60, k3: 4.5}})]), /INVALID_RATING_ROW/);
  assert.throws(() => load([row(1, {secondary_role: " Advantage "})]), /INVALID_RATING_ROW/);
  const unscored = {score: null, band: null, components: null, uncertainty: null};
  assert.throws(() => load([row(1, {status: "HOLD", adjudication: "PASS", ...unscored})]), /INVALID_RATING_ROW/);
  assert.throws(() => load([row(1, {status: "PENDING", adjudication: "PASS", ...unscored})]), /INVALID_RATING_ROW/);
  assert.throws(() => load([row(1, {status: "EXCLUDED", adjudication: "HOLD", ...unscored})]), /INVALID_RATING_ROW/);
});
test("store is bounded and clearable", () => {
  const store = R.createStore();
  for (let n = 1; n <= 4; n++) {
    const s = snapshot([row(n)], {dataset_id: `synthetic-${n}`});
    store.importSnapshot(s.manifestText, s.payload, s.digest);
  }
  const fifth = snapshot([row(5)], {dataset_id: "synthetic-5"});
  assert.throws(() => store.importSnapshot(fifth.manifestText, fifth.payload, fifth.digest), /STORE_FULL/);
  assert.equal(store.datasets().length, 4);
  store.clear();
  assert.equal(store.active(), null); assert.equal(store.datasets().length, 0);
  store.importSnapshot(fifth.manifestText, fifth.payload, fifth.digest);
  assert.equal(store.active().manifest.dataset_id, "synthetic-5");
});
function mountHarness(extra = {}) {
  const els = [];
  const h = (tag, attrs = {}, ...kids) => {
    const el = {tag, attrs, kids, value: attrs.value || "", textContent: "", disabled: false,
      replaceChildren(...next) { this.kids = next; }};
    els.push(el); return el;
  };
  const mounted = R.mount({h, copy: en => en, ...extra});
  return {els, ...mounted, list: els.find(e => e.tag === "ul")};
}
test("mount: A-B-A clears selection, redraw-detached and non-live callbacks inert", () => {
  let live = true;
  const {els, store, draw, list} = mountHarness({live: () => live});
  const a = snapshot([row(1), row(2)]);
  store.importSnapshot(a.manifestText, a.payload, a.digest); draw();
  let boxes = list.kids.map(li => li.kids[0]);
  boxes[0].checked = true; boxes[0].onchange();
  draw(); // redraw detaches previous boxes (same snapshot)
  boxes[1].checked = true; boxes[1].onchange(); // detached: must not add
  assert.ok(!els.some(e => /delta 0/.test(e.textContent)));
  boxes = list.kids.map(li => li.kids[0]);
  assert.deepEqual(boxes.map(b => b.checked), [true, false]);
  live = false; // hidden/closed
  boxes[1].checked = true; boxes[1].onchange();
  assert.ok(!els.some(e => /delta 0/.test(e.textContent)));
  live = true; draw();
  boxes = list.kids.map(li => li.kids[0]);
  boxes[1].checked = true; boxes[1].onchange();
  assert.ok(els.some(e => /delta 0, verdict INDIFFERENT/.test(e.textContent)));
  const b = snapshot([row(1, {score: 95, band: "S"}), row(2, {score: 20, band: "F"})],
    {dataset_id: "synthetic-2", model_id: "SYNTHETIC-V1", context_id: "B4-6P"});
  store.importSnapshot(b.manifestText, b.payload, b.digest); draw();
  store.importSnapshot(a.manifestText, a.payload, a.digest); draw(); // back to A
  assert.deepEqual(list.kids.map(li => li.kids[0].checked), [false, false]);
  assert.ok(!els.some(e => /delta 75/.test(e.textContent)));
});
test("mount: stale async rejection and stale async success do not replace newer import", async () => {
  const {els, store} = mountHarness();
  const fileFields = els.filter(e => e.tag === "input" && e.attrs.type === "file");
  const flush = async (until = () => true) => {
    const deadline = Date.now() + 10_000;
    while (!until() && Date.now() < deadline) await new Promise(r => setImmediate(r));
    for (let i = 0; i < 10; i++) await new Promise(r => setImmediate(r));
  };
  const setFiles = (manifestFile, payloadText) => {
    fileFields[0].files = [manifestFile];
    fileFields[1].files = [{size: payloadText.length,
      arrayBuffer: async () => new TextEncoder().encode(payloadText).buffer}];
  };
  // First load hangs on manifest read; second load completes; first then rejects.
  let rejectFirst;
  const first = snapshot([row(1)], {dataset_id: "synthetic-first"});
  setFiles({size: 10, text: () => new Promise((_, reject) => { rejectFirst = reject; })}, first.payload);
  fileFields[0].onchange();
  const second = snapshot([row(2)], {dataset_id: "synthetic-second"});
  setFiles({size: second.manifestText.length, text: async () => second.manifestText}, second.payload);
  fileFields[0].onchange();
  await flush(() => store.active()?.manifest.dataset_id === "synthetic-second");
  assert.equal(store.active().manifest.dataset_id, "synthetic-second");
  rejectFirst(new Error("late failure"));
  await flush();
  assert.equal(store.active().manifest.dataset_id, "synthetic-second");
  assert.ok(!els.some(e => /Import rejected/.test(e.textContent)));
  // Stale success: third load hangs, fourth completes, third resolves late.
  let resolveThird;
  const third = snapshot([row(3)], {dataset_id: "synthetic-third"});
  setFiles({size: 10, text: () => new Promise(resolve => { resolveThird = () => resolve(third.manifestText); })}, third.payload);
  fileFields[0].onchange();
  const fourth = snapshot([row(4)], {dataset_id: "synthetic-fourth"});
  setFiles({size: fourth.manifestText.length, text: async () => fourth.manifestText}, fourth.payload);
  fileFields[0].onchange();
  await flush(() => store.active()?.manifest.dataset_id === "synthetic-fourth");
  assert.equal(store.active().manifest.dataset_id, "synthetic-fourth");
  resolveThird();
  await flush();
  assert.equal(store.active().manifest.dataset_id, "synthetic-fourth");
});

test("snapshot identity and digests require strings", () => {
  const store = R.createStore();
  const valid = snapshot([row(1)]);
  const active = store.importSnapshot(valid.manifestText, valid.payload, valid.digest);
  const manifest = JSON.parse(valid.manifestText);
  for (const key of ["commander_oracle_id", "guide_digest", "formula_digest",
    "oracle_digest", "scope_hash", "payload_sha256"]) {
    assert.throws(() => R.parseManifest(JSON.stringify({...manifest, [key]: [manifest[key]]})),
      /INVALID_RATING_MANIFEST/);
  }
  for (const fields of [{oracle_id: [id(1)]}, {oracle_fact_digest: [sha("fact1")]}]) {
    const bad = snapshot([row(1, fields)], {dataset_id: "bad"});
    assert.throws(() => store.importSnapshot(bad.manifestText, bad.payload, bad.digest),
      /INVALID_RATING_ROW/);
    assert.equal(store.active(), active);
  }
});

for (const action of ["clear", "select"]) {
  test("a pending file read cannot undo " + action, async () => {
    const {els, store, draw} = mountHarness();
    for (const n of [1, 2]) {
      const fixture = snapshot([row(n)], {dataset_id: "dataset-" + n});
      store.importSnapshot(fixture.manifestText, fixture.payload, fixture.digest);
    }
    draw();
    const [mf, pf] = els.filter(e => e.attrs.type === "file");
    const fresh = snapshot([row(3)], {dataset_id: "late"});
    let resolve;
    mf.files = [{size: fresh.manifestText.length, text: () => new Promise(done => { resolve = done; })}];
    pf.files = [{size: fresh.payload.length, arrayBuffer: async () => new TextEncoder().encode(fresh.payload).buffer}];
    mf.value = "manifest.json"; pf.value = "data.jsonl";
    const pending = mf.onchange();
    if (action === "clear") {
      els.find(e => e.kids[0] === "Clear imported snapshots").onclick();
    } else {
      const select = els.find(e => e.attrs["aria-label"] === "Imported dataset");
      select.value = "dataset-1";
      select.onchange();
    }
    resolve(fresh.manifestText);
    await pending;
    assert.equal(store.datasets().length, action === "clear" ? 0 : 2);
    assert.equal(store.active()?.manifest.dataset_id, action === "clear" ? undefined : "dataset-1");
    if (action === "clear") {
      assert.equal(mf.value, "");
      assert.equal(pf.value, "");
    }
  });
}
