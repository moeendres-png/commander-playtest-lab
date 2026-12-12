import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_compare.js",
  import.meta.url), "utf8");
const id = n => "00000000-0000-0000-0000-" + n.toString(16).padStart(12, "0");
const initial = {deck_id: "tam", branch: "main", revision_id: "base", draft_stamp: "", epoch: 0};
const known = value => ({status: "known", value});
const unknown = reason => ({status: "unknown", reason});
const row = (n, fields = {}) => ({oracle_id: id(n), name: "Card " + n, primary_role: "walker",
  note_de: "Lokale Notiz", score_0_100: 75, ...fields});
const scopeDate = "2026-12-11";
const plain = value => JSON.parse(JSON.stringify(value));

function setup() {
  const unexpected = () => { throw new Error("comparison must not use a side-effect capability"); };
  const globals = {structuredClone, fetch: unexpected, XMLHttpRequest: unexpected};
  for (const key of ["localStorage", "sessionStorage", "indexedDB", "document", "window"])
    Object.defineProperty(globals, key, {get: unexpected});
  const api = vm.runInNewContext(code + "\nStudioTamCompare", globals);
  let live = {...initial};
  const controller = api.create(() => live);
  return {api, controller, set: value => { live = value; }};
}

test("four explicit pins, stable FIFO display order, exact canonical IDs never names", () => {
  const {controller: c} = setup();
  const scope = c.scope();
  const first = c.pick(scope, id(1), "Same name");
  assert.equal(first.status, "added");
  assert.equal(c.pick(scope, id(2), "Same name").status, "added");
  assert.equal(c.pick(scope, id(3), "Third").status, "added");
  assert.equal(c.pick(scope, id(4), "Fourth").status, "added");
  const duplicate = c.pick(scope, id(1), "Same name");
  assert.equal(duplicate.status, "existing");
  assert.equal(duplicate.handle, first.handle);
  assert.equal(c.pick(scope, id(5), "Fifth").status, "full");
  assert.equal(c.pick(scope, id(42).toUpperCase(), "Wrong ID").status, "invalid");
  assert.deepEqual(plain(c.snapshot().map(card => card.id)), [1, 2, 3, 4].map(id));
  assert.equal(c.remove(first.handle), true);
  assert.equal(c.pick(scope, id(5), "Fifth").status, "added");
  assert.deepEqual(plain(c.snapshot().map(card => card.id)), [2, 3, 4, 5].map(id));
});

test("each missing, loaded or unavailable field is independent from other evidence", () => {
  const {api, controller: c} = setup();
  const handle = c.pick(c.scope(), id(1), "A").handle;
  const set = (field, result) => c.resolveField(c.beginField(handle, field), id(1), result);
  const ratio = [{n: 0, N: 32, cohort: "test", tier: "B3"}];
  assert.equal(set("inclusion", known(ratio)), true);
  assert.equal(set("roles", unknown("unavailable")), true);
  assert.equal(set("price", known(200)), false);
  assert.equal(set("ownership", known("not_owned")), true);
  assert.equal(set("legality", unknown("not_applicable")), true);
  assert.equal(set("composite", known(99)), false);
  assert.equal(set("review", known(99)), false);
  const guides = c.beginField(handle, "guides");
  const out = c.snapshot()[0];
  assert.equal(out.handle, handle);
  assert.deepEqual(plain(out.fields), {
    faces: unknown("not_loaded"), roles: unknown("unavailable"), legality: unknown("not_applicable"),
    ownership: known("not_owned"), guides: unknown("loading"),
    inclusion: known(ratio), multiplayer: unknown("not_loaded"), review: unknown("not_loaded"),
  });
  assert.equal(c.resolveField(guides, id(1), known([])), true);
  ratio[0].n = 31;
  out.fields.inclusion.value[0].n = 20;
  assert.equal(c.snapshot()[0].fields.inclusion.value[0].n, 0);
  assert.deepEqual(plain(c.snapshot()[0].fields.guides), known([]));
  assert.equal(api.maxCards, 4);
});

test("wrong exact card, stale per-field response and replay cannot overwrite", () => {
  const {controller: c} = setup();
  const handle = c.pick(c.scope(), id(1), "A").handle;
  const old = c.beginField(handle, "ownership");
  const faces = c.beginField(handle, "faces");
  const latest = c.beginField(handle, "ownership");
  assert.equal(c.resolveField(latest, id(2), known("owned")), false);
  assert.equal(c.resolveField(old, id(1), known("owned")), false);
  assert.equal(c.resolveField(latest, id(1), known("not_owned")), true);
  assert.equal(c.resolveField(latest, id(1), known("owned")), false);
  assert.equal(c.resolveField(faces, id(1), known([{side: "front", oracle: "Alpha"},
    {side: "back", oracle: "Beta"}])), true);
  assert.equal(c.snapshot()[0].fields.ownership.value, "not_owned");
  assert.equal(c.snapshot()[0].fields.faces.value[1].oracle, "Beta");
});

test("removing then selecting the same Oracle ID invalidates all prior callbacks", () => {
  const {controller: c} = setup();
  const scope = c.scope();
  const one = c.pick(scope, id(1), "A").handle;
  const ownership = c.beginField(one, "ownership");
  const file = c.renewReviewFile();
  assert.equal(c.remove(one), true);
  const two = c.pick(scope, id(1), "A").handle;
  assert.notEqual(one, two);
  assert.equal(c.resolveField(ownership, id(1), known("owned")), false);
  assert.equal(c.setReview(one, file, row(1), scopeDate), false);
  assert.equal(c.remove(one), false);
  assert.equal(c.snapshot()[0].handle, two);
});

test("scope authority binds deck, branch, revision, draft stamp and app epoch", () => {
  for (const [field, next] of Object.entries({
    deck_id: "another-tam", branch: "variants", revision_id: "R2", draft_stamp: "changed", epoch: 1,
  })) {
    const {controller: c, set} = setup();
    const scope = c.scope();
    const handle = c.pick(scope, id(1), "A").handle;
    const pending = c.beginField(handle, "roles");
    const file = c.renewReviewFile();
    set({...initial, [field]: next});
    assert.equal(c.resolveField(pending, id(1), known(["draw"])), false, field);
    assert.deepEqual(plain(c.snapshot()), [], field);
    assert.equal(c.pickReviewed(scope, file, row(1), scopeDate).status, "stale", field);
    set({...initial});
    assert.equal(c.pick(scope, id(1), "Old closure").status, "stale", field);
    assert.equal(c.pick(c.scope(), id(1), "New scope").status, "added", field);
  }
});

test("revoked and closed dialogs reject mutations and old async deliveries", () => {
  const {controller: c, set} = setup();
  const scope = c.scope();
  const field = c.beginField(c.pick(scope, id(1), "A").handle, "roles");
  set(null);
  assert.equal(c.scope(), null);
  assert.equal(c.resolveField(field, id(1), known(["draw"])), false);
  assert.equal(c.pick(scope, id(2), "B").status, "stale");
  set(initial);
  assert.equal(c.pick(c.scope(), id(2), "B").status, "added");
  c.close();
  assert.equal(c.scope(), null);
  assert.equal(c.renewReviewFile(), null);
  assert.deepEqual(plain(c.snapshot()), []);
  assert.equal(c.pick(null, id(3), "C").status, "stale");
});

test("review file change purges review-only pins and scores but preserves public fields", () => {
  const {controller: c} = setup();
  const scope = c.scope();
  const one = c.pick(scope, id(1), "CARD 1").handle;
  assert.equal(c.resolveField(c.beginField(one, "ownership"), id(1), known("owned")), true);
  const file = c.renewReviewFile();
  assert.equal(c.pickReviewed(scope, file, row(1), scopeDate).status, "existing");
  assert.equal(c.pickReviewed(scope, file, row(2), scopeDate).status, "added");
  assert.equal(c.snapshot()[0].name, "CARD 1");
  assert.equal(c.snapshot()[0].fields.review.value.kind, "local_provisional");
  const two = c.snapshot()[1].handle;
  assert.equal(c.setReview(two, file, row(1), scopeDate), false);
  const replacement = c.renewReviewFile();
  assert.equal(c.setReview(one, file, row(1), scopeDate), false);
  assert.equal(c.pickReviewed(scope, file, row(2), scopeDate).status, "stale");
  assert.equal(c.remove(two), false);
  assert.equal(c.snapshot().length, 1);
  assert.equal(c.snapshot()[0].fields.ownership.value, "owned");
  assert.deepEqual(plain(c.snapshot()[0].fields.review), unknown("not_loaded"));
  assert.equal(c.setReview(one, replacement, row(1, {score_0_100: 0}), scopeDate), true);
  assert.equal(c.snapshot()[0].fields.review.value.score, 0);
});

test("subsequent public selection can promote the same pin without leaking file names", () => {
  const {controller: c} = setup();
  const scope = c.scope(), file = c.renewReviewFile();
  assert.equal(c.pickReviewed(scope, file, row(1), "2026-02-31").status, "invalid");
  assert.equal(c.pickReviewed(scope, file, row(1, {score_0_100: -1}), scopeDate).status, "invalid");
  assert.equal(c.pickReviewed(scope, null, row(1), scopeDate).status, "stale");
  const fromReview = c.pickReviewed(scope, file, row(1, {name: "Filename identity"}), scopeDate);
  const fromFinder = c.pick(scope, id(1), "Verified catalog label");
  assert.equal(fromReview.handle, fromFinder.handle);
  assert.deepEqual(plain(c.snapshot()[0].fields.review), unknown("identity_conflict"));
  c.renewReviewFile();
  assert.equal(c.snapshot().length, 1);
  assert.equal(c.snapshot()[0].name, "Verified catalog label");
  assert.equal(plain(c.snapshot()[0].fields).review.reason, "not_loaded");
});

test("an exact ID is necessary, but an unverified alias or missing name cannot confirm a review", () => {
  const {controller: c} = setup();
  const scope = c.scope(), file = c.renewReviewFile();
  const name = "Écho // Back";
  const {handle} = c.pick(scope, id(1), name);
  assert.equal(c.setReview(handle, file, row(1, {name:" e\u0301cho  //   BACK "}), scopeDate), true);
  assert.equal(c.setReview(handle, file, row(2, {name}), scopeDate), false);
  assert.equal(c.snapshot()[0].fields.review.value.score, 75);
  for (const alternate of ["Écho", "Echo // Back", "Écho // Else", "Other"]) {
    assert.equal(c.setReview(handle, file, row(1, {name:alternate}), scopeDate), false);
    assert.deepEqual(plain(c.snapshot()[0].fields.review), unknown("identity_conflict"));
    assert.equal(c.pickReviewed(scope, file, row(1, {name:alternate}), scopeDate).status,
      "identity_conflict");
    assert.equal(c.snapshot()[0].name, name);
    assert.equal(c.snapshot()[0].fields.review.status, "unknown");
  }
  for (const missing of ["", " ", null, undefined]) {
    assert.equal(c.pick(scope, id(2), missing).status, "invalid");
    assert.equal(c.pickReviewed(scope, file, row(1, {name:missing}), scopeDate).status, "invalid");
    assert.equal(c.setReview(handle, file, row(1, {name:missing}), scopeDate), false);
    assert.equal(c.snapshot()[0].fields.review.status, "unknown");
  }
});
