import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

// The pure parts of the table picker and of the pages "Play" and "Simulate". The pages themselves run in
// tests/js/browser/round_pages.js.
const load = (name) => createRequire(import.meta.url)(`../../src/commander_lab/studio/static/${name}`);
const Round = load("runde.js"), Lobby = load("spielen.js"), Series = load("simulieren.js");

test("seat 1 sits in front and the others follow clockwise", () => {
  for (let count = 2; count <= 8; count += 1) {
    const seats = Round.places(count);
    assert.equal(seats.length, count);
    assert.deepEqual(seats[0], { x: 0, y: 1 });
    assert.equal(new Set(seats.map((seat) => `${seat.x}/${seat.y}`)).size, count);
  }
  const four = Round.places(4);
  assert.equal(four[1].x, -1, "seat 2 sits on the left of seat 1");
  assert.equal(four[3].x, 1);
});

test("filling the table never seats a deck twice and makes none up", () => {
  const seated = [{ id: "a", playStyle: 1 }];
  assert.deepEqual(Round.fillUp(seated, 3, ["a", "b", "b", "c"]), [{ id: "a", playStyle: 1 }, { id: "b", playStyle: 0.5 }, { id: "c", playStyle: 0.5 }]);
  assert.equal(Round.fillUp(seated, 5, ["a", "b"]).length, 2);
  assert.deepEqual(Round.fillUp([{ id: "a", playStyle: 1 }, { id: "b", playStyle: 0 }], 1, ["c"]), seated);
  assert.equal(seated.length, 1, "the given list stays as it is");
});

test("the last table comes back only as far as it still exists", () => {
  const known = new Set(["a", "b", "c"]), sizes = { min: 2, max: 3 };
  assert.deepEqual(Round.fromSaved({ opponents: ["a", "gone", "a", "b"], oppStyles: [0.25, 1, 1, 7] }, known, sizes), [{ id: "a", playStyle: 0.25 }, { id: "b", playStyle: 0.5 }]);
  assert.equal(Round.fromSaved({ opponents: ["a", "b", "c"] }, known, sizes).length, 2, "never more seats than released");
  for (const broken of [null, {}, { opponents: "a" }, { opponents: ["gone"] }]) assert.deepEqual(Round.fromSaved(broken, known, sizes), []);
});

test("the deck asked for is never replaced silently", () => {
  const table = { decks: [
    { deck_id: "d1", name: "One", commanders: ["Ann"], branches: [{ revision_id: "r1", branch: "main", cards: 100 }] },
    { deck_id: "d2", name: "Two", commanders: ["Bob"], branches: [{ revision_id: "r2", branch: "main", cards: 60 }, { revision_id: "r3", branch: "b", cards: 100 }] },
  ] };
  assert.deepEqual(Round.startDeck(table, "r2", { revision_id: "r1" }, "Ann"), { id: "r2", missing: false });
  assert.deepEqual(Round.startDeck(table, "gone", { revision_id: "r1" }, "Ann"), { id: "", missing: true });
  assert.deepEqual(Round.startDeck(table, "", null, "Ann"), { id: "", missing: true }, "an empty hand-off asks for a deck");
  assert.equal(Round.startDeck(table, null, null, "Bob").id, "r3", "a full deck of the commander first");
  assert.equal(Round.startDeck(table, null, { revision_id: "r2" }, "Bob").id, "r2", "the last one played");
  assert.equal(Round.startDeck(table, null, { revision_id: "gone" }, "Nobody").id, "r1");
  assert.deepEqual(Round.startDeck({ decks: [] }, null, null, "Ann"), { id: "", missing: false });
});

test("a ready-made deck is offered until it is an own deck", () => {
  const opponents = [{ deck_id: "precon/2011/counterpunch" }, { deck_id: "precon/2024/animated-army" }];
  assert.deepEqual(Round.readyDecks({ opponents }), opponents);
  assert.deepEqual(Round.readyDecks({ opponents, decks: [{ deck_id: "ready-precon-2011-counterpunch" }] }), [opponents[1]]);
  assert.deepEqual(Round.readyDecks({}), []);
});

test("the start request carries the table as shown", () => {
  const round = { own: "r1", ownStyle: 0.25, opponents: [{ id: "a", playStyle: 1 }, { id: "r3", playStyle: 0 }] };
  const plain = { round, human: false, free: null, range: "ALL", pace: 250, seed: 7 };
  assert.deepEqual(Lobby.startBody(plain), { revision_id: "r1", opponent_ids: ["a", "r3"], seed: 7, style: 0.25, seat_styles: [0.25, 1, 0] });
  const mine = Lobby.startBody({ ...plain, human: true, free: 0, range: "ONE" });
  assert.deepEqual(mine.human_seats, [0]);
  assert.equal(mine.decision_timeout_seconds, 0, "a person has no time limit");
  assert.equal(mine.ai_delay_ms, 250);
  assert.equal(mine.free_mulligans, 0, "none is a choice, not the default");
  assert.equal(mine.range_of_influence, "ONE");
});

test("played and simulated games stay apart, series games are on neither shelf", () => {
  const games = [
    { game_id: "g1", cohort: "PLAYED_GAME" }, { game_id: "g2", cohort: "SIMULATED_RESULT" }, { game_id: "g3" },
    { game_id: "batch-batch-179-chulane-s1000", cohort: "SIMULATED_RESULT" }, { game_id: "cmp-179-variant-s7-t2", cohort: "SIMULATED_RESULT" },
    { game_id: "my-series-base-s7-t0", cohort: "SIMULATED_RESULT" }, { game_id: "batch-of-elves-4p-seed7", cohort: "SIMULATED_RESULT" },
  ];
  const { played, watched, other } = Lobby.shelves(games);
  assert.deepEqual([played, watched, other].map((list) => list.map((game) => game.game_id)), [["g1"], ["g2", "batch-of-elves-4p-seed7"], ["g3"]]);
});

test("only a finished game has a result", () => {
  assert.equal(Lobby.outcome({ running: true, result: { winner_seats: [1] } }).kind, "running");
  assert.deepEqual(Lobby.outcome({ result: { status: "finished", winner_seats: [0, 2] } }), { kind: "won", winners: [0, 2] });
  assert.equal(Lobby.outcome({ result: { status: "finished", winner_seats: [] } }).kind, "draw");
  assert.equal(Lobby.outcome({ result: { status: "failed" } }).kind, "open");
  assert.equal(Lobby.outcome({}).kind, "open");
});

const won = { status: "finished", candidate_won: true, winner_seats: [0], seed: 2 };
const lost = { status: "finished", winner_seats: [1], seed: 1 };
const draw = { status: "finished", winner_seats: [], seed: 3 };
const failed = { status: "failed", seed: 4 };

test("every planned game is one cell and nothing is guessed", () => {
  assert.deepEqual([won, lost, draw, failed, { status: "failed", failure_class: "Cancelled" }, null].map(Series.gameClass), ["won", "lost", "draw", "failed", "cancelled", null]);
  const live = { status: "running", games_planned: 6, games_played: 4, games: [won, lost] };
  assert.deepEqual(Series.field(live).map((cell) => cell.kind), ["lost", "won", "played", "played", "waiting", "waiting"]);
  assert.deepEqual(Series.field({ ...live, status: "interrupted" }).map((cell) => cell.kind).slice(2), ["waiting", "waiting", "waiting", "waiting"]);
  const repeated = { status: "completed", games_planned: 2, games: [failed, lost, { ...won, seed: 4 }] };
  assert.deepEqual(Series.field(repeated).map((cell) => cell.kind), ["lost", "won"], "a repeated game replaces its failed try");
});

test("a rate needs decided games, no game is no zero", () => {
  const empty = Series.figures({ status: "running", games_planned: 5, opponent_ids: ["a"] });
  assert.equal(empty.rate, null);
  assert.equal(empty.decided, 0);
  assert.equal(empty.low, null);
  const zero = Series.figures({ summary: { games_decided: 0, win_rate_percent: 0, confidence_interval_95: { lower_percent: 0, upper_percent: 100 } } });
  assert.equal(zero.rate, null);
  const done = Series.figures({ games_planned: 3, games_failed: 1, opponent_ids: ["a"], games: [won, lost, failed], summary: { games_decided: 2, win_rate_percent: 50, wins_fractional: 1, confidence_interval_95: { lower_percent: 9.5, upper_percent: 90.5 } } });
  assert.deepEqual([done.rate, done.decided, done.planned, done.failed, done.low, done.high], [50, 2, 3, 1, 9.5, 90.5]);
  assert.deepEqual(done.seats, [{ seat: 1, games: 2, wins: 1 }, { seat: 2, games: 2, wins: 1 }]);
  assert.equal(done.exact, true);
  assert.equal(Series.figures({ summary: { games_completed: 3, win_rate_percent: 33 } }).exact, false, "an older record counts completed games");
  const ranked = Series.figures({ summary: { placements_modeled: { by_seat: [{ seat: 1, games: 5, unknown: 2, mean_placement: 1.5 }, { seat: 2, games: 5, unknown: 5, mean_placement: null }] } } });
  assert.deepEqual([...ranked.placements.values()], [{ mean: 1.5, of: 3, games: 5 }, null]);
  const partial = Series.figures({ opponent_ids: ["a"], games: [won], summary: { games_decided: 2, win_rate_percent: 50 } });
  assert.deepEqual(partial.seats, [], "wins per seat only when every decided game is on record");
});

test("a series that was cut off can go on", () => {
  for (const status of ["cancelled", "interrupted", "failed"]) assert.equal(Series.resumable({ status, games_failed: 0 }), true, status);
  assert.equal(Series.resumable({ status: "completed", games_failed: 1 }), true);
  assert.equal(Series.resumable({ status: "completed", games_failed: 0 }), false);
  assert.equal(Series.resumable({ status: "running", games_failed: 1 }), false);
  assert.equal(Series.unverifiedNote({ resume_unverified: [] }, false), "");
  assert.equal(Series.unverifiedNote({}, true), "");
  assert.equal(
    Series.unverifiedNote({ resume_unverified: ["bridge_jar_sha256", "engine_pin", "pilot_fingerprint", "custom_field"] }, false),
    "Fortgesetzt ohne Prüfung gegen den ersten Teil: Bridge-JAR, Engine-Pin, Pilot-Fingerabdruck, custom_field.",
  );
  assert.equal(
    Series.unverifiedNote({ resume_unverified: ["engine_pin"] }, true),
    "Resumed without verifying against the first part: engine pin.",
  );
});

test("a preset keeps its name across 2-8 seat prefixes and becomes custom when changed", () => {
  const pods = { mixed: ["a", "b", "c", "d"] };
  assert.equal(Series.podName(["a", "b", "c", "d"], pods), "mixed");
  assert.equal(Series.podName(["a"], pods), "mixed");
  assert.equal(Series.podName(["a", "b"], pods), "mixed");
  assert.equal(Series.podName(["b", "a"], pods), "custom");
  assert.equal(Series.podName(["a", "z"], pods), "custom");
  assert.equal(Series.podName(["a", "b", "c", "d", "e"], pods), "custom");
  assert.equal(Series.podName([], pods), "custom");
});
