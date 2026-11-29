"""Tests for MP-01 (#1934): the PLAY snapshot store (snapshot_store.js) and its wiring in
partie.js/partie.html.

The store is the single admission point for every frame the Partie page holds: it freezes each
snapshot (the UI renders from immutable snapshots only), stamps a monotone localSeq and
drops late traffic — packets whose session revision is older than the bound one, frames whose
position is already held, and packets that would leave a gap.

The issue's acceptance is a stress test over 50 rapid state updates with 0 stuck overlays and
demonstrable discarding of old versions. Overlays are DOM state and cannot be exercised
headless; what is proven here is the store-level property the acceptance rests on — after 50
rapid updates with stale packets, duplicates and overwrite attempts mixed in, the held
snapshots are exactly the 50 updates in order, every one frozen, the newest one current, and
every late packet/frame counted as discarded. A stale snapshot can therefore never displace a
newer one underneath a rendered overlay.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _run_node(script: str) -> dict:
    proc = subprocess.run(
        ["node", "-"],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"node failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def _store_script(body: str) -> dict:
    store_js = (STATIC / "snapshot_store.js").read_text(encoding="utf-8")
    return _run_node(f'"use strict";\n{store_js}\n{body}')


def test_snapshot_store_admits_monotone_versions_and_freezes_snapshots() -> None:
    out = _store_script(
        """
const store = StudioSnapshotStore.createStore();
const frame = (n) => ({seq: n, players: [{seat: 0, battlefield: [{name: "A" + n, tapped: false}]}]});
const first = store.admit({frames: [frame(1), frame(2)], start: 0, revision: 5});
const second = store.admit({frames: [frame(3)], start: 2, revision: 6});
let mutationBlocked = false;
try { first.accepted[0].players[0].battlefield[0].tapped = true; } catch (e) { mutationBlocked = e instanceof TypeError; }
let pushBlocked = false;
try { first.accepted[0].players.push({seat: 1}); } catch (e) { pushBlocked = e instanceof TypeError; }
console.log(JSON.stringify({
  accepted: [first.accepted.length, second.accepted.length],
  localSeqs: [store.localSeqAt(0), store.localSeqAt(1), store.localSeqAt(2)],
  versionOutside: [store.localSeqAt(3), store.localSeqAt(-1)],
  currentLocalSeq: store.currentLocalSeq(),
  length: store.length(),
  revision: store.revision(),
  frozenDeep: [Object.isFrozen(first.accepted[0]), Object.isFrozen(first.accepted[0].players),
    Object.isFrozen(first.accepted[0].players[0].battlefield[0])],
  mutationBlocked, pushBlocked,
  tappedUnchanged: first.accepted[0].players[0].battlefield[0].tapped === false,
  revisions: [StudioSnapshotStore.parseRevision(0), StudioSnapshotStore.parseRevision(4),
    StudioSnapshotStore.parseRevision(-1), StudioSnapshotStore.parseRevision("4"),
    StudioSnapshotStore.parseRevision(null), StudioSnapshotStore.parseRevision(undefined)]
}));
"""
    )
    assert out["accepted"] == [2, 1]
    assert out["localSeqs"] == [1, 2, 3]  # monotone localSeq, one per admitted snapshot
    assert out["versionOutside"] == [None, None]
    assert out["currentLocalSeq"] == 3 and out["length"] == 3
    assert out["revision"] == 6
    assert out["frozenDeep"] == [True, True, True]
    assert out["mutationBlocked"] is True and out["pushBlocked"] is True
    assert out["tappedUnchanged"] is True
    assert out["revisions"] == [0, 4, None, None, None, None]


def test_snapshot_store_discards_stale_packets_duplicates_and_gaps() -> None:
    out = _store_script(
        """
const store = StudioSnapshotStore.createStore();
const frame = (n) => ({seq: n, players: []});
const rows = {};
// no revision reported: positions alone decide, the packet is admitted
rows.noRevision = store.admit({frames: [frame(1)], start: 0, revision: null}).accepted.length;
// an empty page still binds its revision
rows.emptyBinds = store.admit({frames: [], start: 1, revision: 7}).accepted.length;
rows.boundRevision = store.revision();
// an older revision is a stale packet, dropped whole even with new positions
const stale = store.admit({frames: [frame(2)], start: 1, revision: 6});
rows.stale = {accepted: stale.accepted.length, stalePacket: stale.stalePacket};
// the same revision at an already-held position is a late duplicate, never an overwrite
const dup = store.admit({frames: [frame(-1)], start: 0, revision: 7});
rows.duplicate = {accepted: dup.accepted.length, discarded: dup.discarded};
// a packet that skips positions would invent the snapshots in between: dropped as a gap
const gap = store.admit({frames: [frame(9)], start: 5, revision: 8});
rows.gap = {accepted: gap.accepted.length, gap: gap.gap};
// the stream continues exactly where it is held, under the bound revision
rows.continued = store.admit({frames: [frame(2)], start: 1, revision: 7}).accepted.length;
const stats = store.stats();
console.log(JSON.stringify({rows, stats, length: store.length(),
  localSeqs: [store.localSeqAt(0), store.localSeqAt(1)]}));
"""
    )
    rows = out["rows"]
    assert rows["noRevision"] == 1
    assert rows["emptyBinds"] == 0 and rows["boundRevision"] == 7
    assert rows["stale"] == {"accepted": 0, "stalePacket": True}
    assert rows["duplicate"] == {"accepted": 0, "discarded": 1}
    assert rows["gap"] == {"accepted": 0, "gap": True}
    assert rows["continued"] == 1
    assert out["length"] == 2 and out["localSeqs"] == [1, 2]
    stats = out["stats"]
    assert stats["admitted"] == 2
    assert stats["discardedPackets"] == 2  # the stale packet and the gap packet
    assert stats["discardedFrames"] == 3  # stale 1 + duplicate 1 + gap 1
    assert stats["boundRevision"] == 7 and stats["currentLocalSeq"] == 2


def test_snapshot_store_stress_fifty_rapid_updates() -> None:
    """Acceptance shape: 50 rapid updates, stale traffic mixed in — nothing stale is held,
    nothing held is overwritten, the newest update is current, every drop is counted."""
    out = _store_script(
        """
const store = StudioSnapshotStore.createStore();
const held = []; // what the page holds, fed exactly as partie.js feeds state.frames
const feed = (packet) => { const v = store.admit(packet); held.push(...v.accepted); return v; };
let stalePackets = 0, duplicateFrames = 0;
for (let n = 1; n <= 50; n += 1) {
  feed({frames: [{seq: n, players: [{seat: 0, life: 41 - n}]}], start: n - 1, revision: n});
  if (n % 5 === 0) {
    // a late answer from an older revision arrives after the newer state
    if (feed({frames: [{seq: -n}], start: n, revision: n - 2}).stalePacket) stalePackets += 1;
    // a re-delivery of the position just taken, trying to overwrite it
    duplicateFrames += feed({frames: [{seq: -1000 - n}], start: n - 1, revision: n}).discarded;
  }
}
const stats = store.stats();
console.log(JSON.stringify({
  heldCount: held.length,
  heldSeqsInOrder: held.every((f, i) => f.seq === i + 1),
  allFrozen: held.every((f) => Object.isFrozen(f) && Object.isFrozen(f.players)),
  fifthUntouched: held[4].seq === 5,
  newestIsCurrent: held[held.length - 1].seq === 50 && store.currentLocalSeq() === 50,
  localSeqsMonotone: held.every((_, i) => store.localSeqAt(i) === i + 1),
  stalePackets, duplicateFrames, stats
}));
"""
    )
    assert out["heldCount"] == 50
    assert out["heldSeqsInOrder"] is True
    assert out["allFrozen"] is True
    assert out["fifthUntouched"] is True  # the overwrite attempt at update 5 changed nothing
    assert out["newestIsCurrent"] is True
    assert out["localSeqsMonotone"] is True
    assert out["stalePackets"] == 10 and out["duplicateFrames"] == 10
    stats = out["stats"]
    assert stats["admitted"] == 50
    assert stats["discardedPackets"] == 10
    assert stats["discardedFrames"] == 20  # 10 stale-packet frames + 10 duplicate frames
    assert stats["boundRevision"] == 50 and stats["currentLocalSeq"] == 50


def test_snapshot_store_annotations_stay_off_the_snapshot() -> None:
    out = _store_script(
        """
const store = StudioSnapshotStore.createStore();
const verdict = store.admit({frames: [{seq: 1, players: []}], start: 0, revision: 0});
const snapshot = verdict.accepted[0];
store.annotate(snapshot, "handClassified", [{name: "Sol Ring", status: "playable"}]);
// a frame that was never admitted (a freshly derived live frame) annotates the same way
const derived = {seq: "live", players: []};
store.annotate(derived, "handClassified", []);
console.log(JSON.stringify({
  readBack: store.annotation(snapshot, "handClassified"),
  derivedReadBack: store.annotation(derived, "handClassified"),
  missingKey: store.annotation(snapshot, "nope") === undefined,
  nullSafe: store.annotation(null, "handClassified") === undefined,
  noOwnProperty: !("handClassified" in snapshot),
  stillFrozen: Object.isFrozen(snapshot)
}));
"""
    )
    assert out["readBack"] == [{"name": "Sol Ring", "status": "playable"}]
    assert out["derivedReadBack"] == []
    assert out["missingKey"] is True and out["nullSafe"] is True
    assert out["noOwnProperty"] is True  # derived data never lands on the snapshot
    assert out["stillFrozen"] is True


def test_snapshot_store_module_is_pure() -> None:
    store_js = (STATIC / "snapshot_store.js").read_text(encoding="utf-8")
    for forbidden in ("innerHTML", "outerHTML", "document.", "window.", "fetch(", "eval("):
        assert forbidden not in store_js, forbidden


def test_partie_page_routes_frames_through_the_snapshot_store() -> None:
    html = (STATIC / "partie.html").read_text(encoding="utf-8")
    js = (STATIC / "partie.js").read_text(encoding="utf-8")
    assert html.index('src="snapshot_store.js"') < html.index('src="partie.js"')
    # a new game and every reset start a fresh store; loads run through it
    assert (
        "snapshotStore: null," in js
    )  # openGame: the next snapshotStore() call starts a fresh one
    assert "state.snapshotStore = StudioSnapshotStore.createStore();" in js
    assert "resetSnapshotStore();" in js
    once = js.split("async function loadMoreOnce(hold, prefetched) {", 1)[1].split(
        "async function openGame", 1
    )[0]
    assert "snapshotStore().admit({" in once
    assert "state.frames.push(...verdict.accepted)" in once
    assert "state.frames.push(...page.frames)" not in js  # no admission bypasses the store
    # derived hand data lives in the store's annotation map, never on the snapshot
    assert 'snapshotStore().annotate(frame, "handClassified", classified)' in js
    assert 'snapshotStore().annotation(frame, "handClassified")' in js
    assert "frame.handClassified =" not in js
