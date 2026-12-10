"""Completed paired replay rows page and filter without altering series evidence."""

from tests.unit.test_play_animation_pipeline_1937 import STATIC_DIR, _drive
from tests.unit.test_seats_5_6_simulate_1702 import _paired_node

_FIXTURE = """
const rows = Array.from({ length: 80 }, (_, i) => ({
  seed: i + 1, seat: 1, difference: -1, status: 'paired',
  base_credit: 1, variant_credit: 0,
  base_game_id: 'pair-' + (i + 1) + '-A', variant_game_id: 'pair-' + (i + 1) + '-B',
}));
Object.assign(rows[70], { seat: 8, difference: 1, base_credit: 0, variant_credit: 1,
  base_game_id: 'A/71 ?', variant_game_id: 'B#71 &' });
Object.assign(rows[71], { seat: 8, difference: 0, base_credit: 0, variant_game_id: null });
Object.assign(rows[72], { seat: 8, difference: null, status: 'pending', variant_credit: null });
Object.assign(rows[73], { seat: 8, difference: 0, status: 'censored', base_error: 'ERROR' });
Object.assign(rows[74], { seat: 8, difference: '0' });
Object.assign(rows[75], { seat: 8, difference: ' ' });
Object.assign(rows[76], { seat: null });
Object.assign(rows[77], { seat: 99 });

const { renderPairedMonitor } = loadPaired(false);
const job = { status: 'completed', series_id: 'saved', pod: 'fixture', budget_pairs: 90,
  pairs_attempted: 90, games_played: 180, games_planned_max: 180,
  result: { status: 'NOT_DECIDED', stop_reason: 'BUDGET_EXHAUSTED', pairs_played: 90,
    pairs_censored: 2, pairs_completed: 76 }, seed_pairs: rows };
const detail = renderPairedMonitor(h, job, {});
const byId = (id) => detail.all().find((node) => node.id === id);
const body = byId('paired-replay-rows');
const list = () => body.children.map((row) => row.children[0].textContent);
const links = () => body.all().filter((node) => node.tagName === 'A').map((a) => a.attrs.href);
const prev = byId('paired-replay-prev');
const next = byId('paired-replay-next');
const seat = byId('paired-replay-seat');
const result = byId('paired-replay-result');
const note = byId('paired-replay-status');
const fullCounts = () => byId('paired-seed-pairs-counts').textContent;
const pick = (select, value) => { select.value = value; select.fire('change'); };
"""


def test_completed_replays_page_and_filter_before_the_window() -> None:
    result = _paired_node(
        _FIXTURE
        + """
const start = { seeds: list(), prev: prev.attrs['aria-disabled'], next: next.attrs['aria-disabled'],
  count: fullCounts(), range: note.textContent };
prev.fire('click'); // aria-disabled controls cannot act even on a delivered event
const afterDisabled = list();
next.fire('click');
const pageTwo = { seeds: list(), prev: prev.attrs['aria-disabled'], next: next.attrs['aria-disabled'],
  range: note.textContent };
next.fire('click');
const afterEnd = list();
pick(seat, '8');
const seatEight = { seeds: list(), range: note.textContent };
pick(result, 'variant');
const wins = { seeds: list(), links: links(), range: note.textContent };
pick(result, 'baseline');
const empty = { seeds: list(), range: note.textContent };
byId('paired-replay-clear').fire('click');
console.log(JSON.stringify({ start, afterDisabled, pageTwo, afterEnd, seatEight, wins, empty,
  cleared: { seeds: list(), seat: seat.value, result: result.value, counts: fullCounts() },
  stable: byId('paired-replay-seat') === seat && byId('paired-replay-next') === next,
  liveRole: note.attrs.role }));
""",
        {},
    )
    assert isinstance(result, dict)
    first, second = [str(n) for n in range(1, 61)], [str(n) for n in range(61, 81)]
    assert result["start"]["seeds"] == result["afterDisabled"] == first
    assert (result["start"]["prev"], result["start"]["next"]) == ("true", "false")
    assert result["pageTwo"]["seeds"] == result["afterEnd"] == second
    assert (result["pageTwo"]["prev"], result["pageTwo"]["next"]) == ("false", "true")
    assert result["pageTwo"]["range"] == "Showing 61\u201380 of 80 matching pairs (80 listed)."
    assert result["seatEight"]["seeds"] == ["71", "72", "73", "74", "75", "76"]
    assert result["wins"] == {
        "seeds": ["71"],
        "links": ["partie.html?partie=A%2F71%20%3F", "partie.html?partie=B%2371%20%26"],
        "range": "Showing 1\u20131 of 1 matching pairs (80 listed).",
    }
    assert result["empty"] == {"seeds": [], "range": "No matching pairs (80 listed)."}
    assert result["cleared"] == {
        "seeds": first,
        "seat": "",
        "result": "",
        "counts": result["start"]["count"],
    }
    assert "76/90" in result["start"]["count"]
    assert result["stable"] is True
    assert result["liveRole"] == "status"


def test_replay_filters_never_infer_ties_seats_or_link_targets() -> None:
    result = _paired_node(
        _FIXTURE
        + """
const choices = seat.children.map((option) => option.value);
pick(seat, '8');
pick(result, 'equal');
const ties = { seeds: list(), links: links() };
pick(result, 'unknown');
const unknown = { seeds: list(), cells: body.children.map((r) => r.children[4].textContent) };
pick(result, 'censored');
const censored = { seeds: list(), cells: body.children.map((r) => r.children[4].textContent) };
pick(result, '');
pick(seat, 'unknown');
const unknownSeat = { seeds: list(), cells: body.children.map((r) => r.children[1].textContent) };
console.log(JSON.stringify({ choices, ties, unknown, censored, unknownSeat }));
""",
        {},
    )
    assert result == {
        "choices": ["", "1", "8", "unknown"],
        "ties": {"seeds": ["72"], "links": ["partie.html?partie=pair-72-A"]},
        "unknown": {"seeds": ["73", "75", "76"], "cells": ["\u2013", "\u2013", "\u2013"]},
        "censored": {"seeds": ["74"], "cells": ["zensiert"]},
        "unknownSeat": {"seeds": ["77", "78"], "cells": ["\u2013", "\u2013"]},
    }


def test_replay_filters_are_not_added_to_running_or_stopped_tables() -> None:
    result = _paired_node(
        _FIXTURE
        + """
const stopped = renderPairedMonitor(h, { ...job, status: 'cancelled', result: null,
  result_partial: { pairs: rows.slice(0, 3).map((r) => ({...r, seat: r.seat - 1})) } }, {});
const running = renderPairedMonitor(h, { ...job, status: 'running', result: null,
  interim_comparison: { pairs_completed: 80, pairs_budget: 90, pairs_censored: 2 } }, {});
const has = (view, id) => view.all().some((node) => node.id === id);
console.log(JSON.stringify([stopped, running].map((view) =>
  [has(view, 'paired-seed-pairs'), has(view, 'paired-replay-seat')])));
""",
        {},
    )
    assert result == [[True, False], [True, False]]


def test_completed_replay_window_survives_explicit_view_remount() -> None:
    result = _paired_node(
        _FIXTURE
        + r"""
const pairedSrc = fs.readFileSync('paired.js', 'utf8');
const {refreshPairedSlots} = new Function('document', 'StudioUI',
  pairedSrc + '\n;return {refreshPairedSlots};')(document, StudioUI);
let token = 0, active = job;
const api = async () => ({});
const deps = {h, api, token: () => token, activePaired: () => active, pairedHistory: () => []};
const monSlot = document.getElementById('paired-monitor-slot');
// Model the real renderDeck replacement of #deck-body, then let the production paired
// refresh build the entire monitor anew with the same API and selected series.
const renderDeck = () => { token += 1; monSlot.replaceChildren(); refreshPairedSlots(deps); };
const afterMount = (id) => monSlot.all().find((node) => node.id === id);
const inspect = () => ({
  seat: afterMount('paired-replay-seat').value,
  result: afterMount('paired-replay-result').value,
  range: afterMount('paired-replay-status').textContent,
  open: !!afterMount('paired-seed-pairs').attrs.open ||
    afterMount('paired-seed-pairs').open === true,
});
renderDeck();
const filter = afterMount('paired-replay-seat');
const opening = afterMount('paired-seed-pairs');
opening.open = true;
pick(filter, '1');
pick(afterMount('paired-replay-result'), 'baseline');
afterMount('paired-replay-next').fire('click');
const before = inspect();
renderDeck();
const remounted = { ...inspect(), replaced: filter !== afterMount('paired-replay-seat') };
const intentionallyClosed = afterMount('paired-seed-pairs');
intentionallyClosed.open = false;
delete intentionallyClosed.attrs.open;
renderDeck();
const closed = inspect();
active = { ...job, seed_pairs: rows.slice(0, 10) };
renderDeck();
const shrunk = inspect();
active = { ...job, series_id: 'unrelated-series' };
renderDeck();
console.log(JSON.stringify({before, remounted, closed, shrunk, other: inspect()}));
""",
        {},
    )
    assert isinstance(result, dict)
    expected = {
        "seat": "1",
        "result": "baseline",
        "range": "Showing 61\u201372 of 72 matching pairs (80 listed).",
        "open": True,
    }
    assert result["before"] == expected
    assert result["remounted"] == {**expected, "replaced": True}
    assert result["closed"] == {**expected, "open": False}
    assert result["shrunk"] == {
        **expected,
        "range": "Showing 1\u201310 of 10 matching pairs (10 listed).",
        "open": False,
    }
    assert result["other"] == {
        "seat": "",
        "result": "",
        "range": "Showing 1\u201360 of 80 matching pairs (80 listed).",
        "open": False,
    }


def test_batch_poll_updates_its_slot_and_histories_without_remounting_other_sections() -> None:
    result = _paired_node(
        r"""
const source = fs.readFileSync('app.js', 'utf8');
const boundary = source.indexOf('function refreshBatchSimulations(');
const code = source.slice(boundary >= 0 ? boundary : source.indexOf('function pollBatch('),
  source.indexOf('function openPairedWithPreset('));
const state = {tab: 'sim', batchPollTimer: null};
let remounts = 0, outcomeRefreshes = 0, mode = 'running', missing = false;
const slot = h('div');
const apiCalls = [], delays = [], timers = [], updates = [];
const api = async (path) => {
  apiCalls.push(path);
  if (path === '/api/games') return ['recorded'];
  if (path === '/api/simulations?fixture') return ['stored'];
  if (mode === 'error') throw Error('fixture error');
  return {batch_id:'batch-a', status:mode, games_completed: mode === 'completed' ? 5 : 2};
};
const poll = new Function('$', 'api', 'state', 'StudioCommander', 'setTimeout',
  'clearTimeout', 'document', 'renderDeck', 'renderBatchSimulations', 'fail', 'refreshCardOutcomes',
  code + '\n;return pollBatch;')(
  () => missing ? null : slot,
  api, state, {query:'fixture'},
  (callback, delay) => { timers.push(callback); delays.push(delay); return timers.length; },
  () => {}, {createDocumentFragment: () => h('fragment')},
  () => { remounts += 1; },
  (fragment) => {
    const {status, games_completed, pollError} = state.activeBatch;
    const update = [status, games_completed, pollError || null,
      state.simulations || [], state.recordedGames || []];
    fragment.append(h('p', {}, JSON.stringify(update)));
    updates.push(update);
  },
  (error) => error.message,
  () => { outcomeRefreshes += 1; },
);
poll('batch-a');
await timers.shift()();
mode = 'completed';
await timers.shift()();
mode = 'error';
poll('batch-a');
await timers.shift()();
const mounted = {remounts, outcomeRefreshes, updates:[...updates], shown:JSON.parse(slot.textContent||'null')};
state.tab = 'list';
mode = 'completed';
poll('batch-a');
await timers.shift()();
const left = {remounts, outcomeRefreshes, updates:updates.length};
state.tab = 'sim';
missing = true;
poll('batch-a');
await timers.shift()();
console.log(JSON.stringify({mounted,left,remounts,outcomeRefreshes,apiCalls,delays,timers:timers.length}));
""",
        {},
    )
    assert isinstance(result, dict)
    expected_error = ["completed", 5, "fixture error", ["stored"], ["recorded"]]
    assert result["mounted"] == {
        "remounts": 0,
        "outcomeRefreshes": 1,
        "updates": [
            ["running", 2, None, [], []],
            ["completed", 5, None, ["stored"], ["recorded"]],
            expected_error,
        ],
        "shown": expected_error,
    }
    assert result["left"] == {"remounts": 0, "outcomeRefreshes": 1, "updates": 3}
    assert result["remounts"] == 1
    assert result["outcomeRefreshes"] == 1  # Full redraw handles its own Outcomes mount.
    assert result["apiCalls"] == [
        "/api/simulations/batch/batch-a",
        "/api/simulations/batch/batch-a",
        "/api/simulations?fixture",
        "/api/games",
        "/api/simulations/batch/batch-a",
        "/api/simulations/batch/batch-a",
        "/api/simulations?fixture",
        "/api/games",
        "/api/simulations/batch/batch-a",
        "/api/simulations?fixture",
        "/api/games",
    ]
    assert result["delays"] == [1200] * 5 and result["timers"] == 0


def test_native_replay_pickers_stay_open_during_batch_updates() -> None:
    result = _drive(STATIC_DIR, "paired_replay_popup.js")
    assert result == {
        "calls": 10,
        "nativePickerPolls": 5,
        "completedHistory": True,
        "failedPoll": True,
        "newSeries": True,
        "outcomeQueries": ["rev@fixture/first/main/current"] * 5 + ["fixture/second"] * 2,
        "latestRefreshWins": True,
        "deckChangeIsolated": True,
        "outcomesErrorPreservesResults": True,
    }
