"use strict";

// Ephemeral, source-agnostic comparison state for one mounted TAM Finder.
// This module never reads storage, looks up a card or starts a request. Callers
// normalize the existing scoped server data and deliver only fields that they
// have already been authorized to read for that Oracle ID.
const StudioTamCompare = (() => {
  const oracleId = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;
  const maxCards = 4;
  const fields = Object.freeze(["faces", "roles", "legality", "ownership", "price",
    "guides", "inclusion", "multiplayer"]);
  const fieldSet = new Set(fields);
  const unknown = reason => ({status: "unknown", reason});
  const ticket = () => Object.freeze({});
  const validId = value => typeof value === "string" && oracleId.test(value);
  const validName = value => typeof value === "string" && value.trim().length > 0;
  const clone = value => structuredClone(value);

  function scopeKey(value) {
    if (!value || !["deck_id", "branch", "revision_id"].every(key =>
      typeof value[key] === "string" && value[key].length > 0) ||
      typeof value.draft_stamp !== "string" ||
      !Number.isSafeInteger(value.epoch) || value.epoch < 0) return null;
    return JSON.stringify([value.deck_id, value.branch, value.revision_id,
      value.draft_stamp, value.epoch]);
  }

  function create(readScope) {
    let closed = false, bound = null, currentScope = null, reviewFile = null;
    const entries = new Map();
    let handles = new WeakMap(), requests = new WeakMap();

    function sync() {
      const now = closed ? null : scopeKey(readScope());
      if (now !== bound) {
        bound = now;
        currentScope = now === null ? null : ticket();
        reviewFile = null;
        entries.clear();
        handles = new WeakMap();
        requests = new WeakMap();
      }
      return currentScope;
    }

    function get(handle) {
      if (!sync()) return null;
      const entry = handles.get(handle);
      return entry && entries.get(entry.id) === entry ? entry : null;
    }

    function add(scope, id, name, fromCatalog) {
      if (!sync() || scope !== currentScope) return {status: "stale"};
      if (!validId(id) || !validName(name)) return {status: "invalid"};
      const previous = entries.get(id);
      if (previous) {
        if (fromCatalog) {
          previous.catalog = true;
          previous.name = name;
        }
        return {status: "existing", handle: previous.handle};
      }
      if (entries.size >= maxCards) return {status: "full"};
      const handle = ticket();
      const entry = {id, name, handle, catalog: fromCatalog,
        pending: new Map(), values: new Map(), review: unknown("not_loaded")};
      entries.set(id, entry);
      handles.set(handle, entry);
      return {status: "added", handle};
    }

    function pick(scope, id, name) {
      return add(scope, id, name, true);
    }

    function remove(handle) {
      const entry = get(handle);
      if (!entry) return false;
      handles.delete(handle);
      for (const request of entry.pending.values()) requests.delete(request);
      return entries.delete(entry.id);
    }

    function beginField(handle, field) {
      const entry = get(handle);
      if (!entry || !fieldSet.has(field)) return null;
      const request = ticket();
      requests.delete(entry.pending.get(field));
      entry.pending.set(field, request);
      entry.values.set(field, unknown("loading"));
      requests.set(request, {entry, field});
      return request;
    }

    function resolveField(request, exactId, result) {
      const registered = requests.get(request);
      if (!registered) return false;
      const {entry, field} = registered;
      if (get(entry.handle) !== entry || entry.id !== exactId ||
          entry.pending.get(field) !== request) return false;
      let normalized;
      if (result?.status === "known" && result.value !== null && result.value !== undefined) {
        try { normalized = {status: "known", value: clone(result.value)}; }
        catch (_error) { return false; }
      } else if (result?.status === "unknown" &&
          ["unavailable", "not_applicable"].includes(result.reason)) {
        normalized = unknown(result.reason);
      } else {
        return false;
      }
      requests.delete(request);
      entry.pending.delete(field);
      entry.values.set(field, normalized);
      return true;
    }

    function renewReviewFile() {
      if (!sync()) return null;
      reviewFile = ticket();
      for (const entry of entries.values()) {
        if (!entry.catalog) remove(entry.handle);
        else entry.review = unknown("not_loaded");
      }
      return reviewFile;
    }

    function reviewValue(row, reviewedOn) {
      if (!row || !validId(row.oracle_id) || !validName(row.name) ||
          !Number.isSafeInteger(row.score_0_100) || row.score_0_100 < 0 ||
          row.score_0_100 > 100 || typeof reviewedOn !== "string" ||
          !/^\d{4}-\d{2}-\d{2}$/.test(reviewedOn) || typeof row.primary_role !== "string" ||
          typeof row.note_de !== "string") return null;
      const date = new Date(reviewedOn);
      if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== reviewedOn)
        return null;
      return {status: "known", value: {kind: "local_provisional",
        reviewedOn, score: row.score_0_100, role: row.primary_role, note: row.note_de}};
    }

    // Only the already-validated V1 review adapter calls these, after its own
    // file-view freshness check. Scores have no bearing on the other fields.
    function pickReviewed(scope, file, row, reviewedOn) {
      if (!sync() || scope !== currentScope || file === null || file !== reviewFile)
        return {status: "stale"};
      const value = reviewValue(row, reviewedOn);
      if (!value) return {status: "invalid"};
      const picked = add(scope, row.oracle_id, row.name, false);
      if (picked.handle) get(picked.handle).review = value;
      return picked;
    }

    function setReview(handle, file, row, reviewedOn) {
      const entry = get(handle);
      if (!entry || file === null || file !== reviewFile || row?.oracle_id !== entry.id)
        return false;
      const value = reviewValue(row, reviewedOn);
      if (!value) return false;
      entry.review = value;
      return true;
    }

    function snapshot() {
      if (!sync()) return [];
      return [...entries.values()].map(entry => ({
        id: entry.id, name: entry.name, handle: entry.handle,
        fields: Object.fromEntries([...fields.map(field => [field,
          clone(entry.values.get(field) ?? unknown("not_loaded"))]),
          ["review", clone(entry.review)]]),
      }));
    }

    function close() {
      closed = true;
      sync();
    }

    return Object.freeze({scope: sync, pick, remove, beginField, resolveField, renewReviewFile,
      pickReviewed, setReview, snapshot, close});
  }

  return Object.freeze({create, maxCards, fields});
})();
