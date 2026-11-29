"use strict";
// The snapshot store of the Partie page (MP-01, Issue #1934). Pure helpers: no network, no DOM,
// no rules. Every frame the page holds enters through this store and nowhere else: the store
// freezes each snapshot on admission (the UI is rendered from immutable snapshots only), stamps
// it with a monotone stateVersion and drops what arrives too late — a packet whose session
// revision is older than the newest one already bound, and single frames whose position is
// already held (a held snapshot is never overwritten). The wire protocol carries no per-frame
// version: a state page carries the frames from its start position on, and a live session counts
// its changes in the page revision. The stateVersion is therefore the store's own counter, bound
// to that revision — a packet is admitted only while its revision is not older than the bound
// one. Where a page reports no revision, positions alone decide what is late. Derived UI data
// (the classification of a hand, say) never lands on a snapshot; it lives in the store's
// annotation map, keyed by the snapshot object itself.
const StudioSnapshotStore = (() => {
  // The revision of a page, read as StudioFollow.parseRevision reads it: a non-negative
  // integer; anything else means the server did not report one.
  function parseRevision(value) {
    return Number.isInteger(value) && value >= 0 ? value : null;
  }

  // Freeze a snapshot and everything inside it. Snapshots are plain JSON data; the seen set
  // only guards a hand-built cyclic object, which is frozen as far as it was walked.
  function deepFreeze(value, seen) {
    if (value === null || typeof value !== "object") return value;
    const visited = seen || new WeakSet();
    if (visited.has(value)) return value;
    visited.add(value);
    for (const key of Object.keys(value)) deepFreeze(value[key], visited);
    return Object.freeze(value);
  }

  function createStore() {
    const versions = []; // versions[i] is the stateVersion of the i-th admitted snapshot
    let lastVersion = 0; // the newest stateVersion handed out; versions are 1, 2, 3, ...
    let boundRevision = null; // newest session revision admitted; null = none reported so far
    let admitted = 0;
    let discardedPackets = 0; // whole packets dropped (stale revision, or a gap in positions)
    let discardedFrames = 0; // single frames dropped because their position is already held
    const annotations = new WeakMap(); // snapshot object -> Map of derived UI values

    // packet: {frames, start, revision} as a state page carries them — the frames from
    // position start on, and the revision the page reported (or null). Returns {accepted,
    // discarded, stalePacket, gap}: accepted are the admitted snapshots, in order, frozen and
    // versioned; the rest of the packet was dropped as late, and the drops are counted.
    function admit(packet) {
      const frames = packet && Array.isArray(packet.frames) ? packet.frames : [];
      const revision = parseRevision(packet ? packet.revision : null);
      if (revision !== null && boundRevision !== null && revision < boundRevision) {
        discardedPackets += 1;
        discardedFrames += frames.length;
        return { accepted: [], discarded: frames.length, stalePacket: true, gap: false };
      }
      const start = packet ? packet.start : null;
      if (frames.length && (!Number.isInteger(start) || start < 0 || start > versions.length)) {
        // The packet does not continue the held snapshots: placing it would invent the ones
        // in between, so it is dropped whole and the page asks again from what it holds.
        discardedPackets += 1;
        discardedFrames += frames.length;
        return { accepted: [], discarded: frames.length, stalePacket: false, gap: true };
      }
      const accepted = [];
      for (let i = 0; i < frames.length; i += 1) {
        if (start + i < versions.length) {
          discardedFrames += 1; // a late duplicate: the held snapshot at this position stays
          continue;
        }
        deepFreeze(frames[i]);
        lastVersion += 1;
        versions.push(lastVersion);
        accepted.push(frames[i]);
      }
      admitted += accepted.length;
      if (revision !== null && (boundRevision === null || revision > boundRevision)) {
        boundRevision = revision;
      }
      return { accepted, discarded: frames.length - accepted.length, stalePacket: false, gap: false };
    }

    function length() {
      return versions.length;
    }

    // The stateVersion of the snapshot at an index, or null outside the held range.
    function versionAt(index) {
      return Number.isInteger(index) && index >= 0 && index < versions.length ? versions[index] : null;
    }

    // The stateVersion of the newest admitted snapshot (0 while the store is empty).
    function currentVersion() {
      return lastVersion;
    }

    // The newest session revision admitted so far (null = no page reported one).
    function revision() {
      return boundRevision;
    }

    function stats() {
      return { admitted, discardedPackets, discardedFrames, boundRevision, currentVersion: lastVersion };
    }

    // Derived UI data for one snapshot, kept off the frozen snapshot itself. Works for any
    // frame object, admitted or freshly derived; the value is gone with the object.
    function annotate(snapshot, key, value) {
      if (!snapshot || typeof snapshot !== "object") return;
      let bag = annotations.get(snapshot);
      if (!bag) {
        bag = new Map();
        annotations.set(snapshot, bag);
      }
      bag.set(key, value);
    }

    function annotation(snapshot, key) {
      if (!snapshot || typeof snapshot !== "object") return undefined;
      const bag = annotations.get(snapshot);
      return bag ? bag.get(key) : undefined;
    }

    return { admit, length, versionAt, currentVersion, revision, stats, annotate, annotation };
  }

  return { createStore, deepFreeze, parseRevision };
})();
if (typeof module !== "undefined") module.exports = StudioSnapshotStore;
