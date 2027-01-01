"use strict";
// Real-browser check of the pages "Play" and "Simulate" on the real Studio server. The engine answers
// (table, start, series) are synthetic: no game is played here.
// usage: node round_pages.js <base-url>   (server and store: tests/unit/test_studio_round_pages.py)
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const [base] = process.argv.slice(2);

const opponents = Array.from({ length: 9 }, (_, i) => ({ deck_id: `pre-${i + 1}`, name: `Precon ${i + 1}`, year: 2024, commanders: [`General ${i + 1}, the Tested`] }));
const TABLE = {
  engine: { ready: true, warning: "Synthetic: another engine than the pinned one", bridge_qualification: { status: "BRIDGE_AHEAD_OF_QUALIFICATION", covered_by_sealed_epoch: false, reason: "synthetic" } },
  decks: [
    { deck_id: "own", name: "Own", commanders: ["Ann, Tester"], branches: [{ branch: "main", revision_id: "own@1", cards: 100 }, { branch: "short", revision_id: "own@2", cards: 60 }] },
  ],
  opponents, pods: { mixed: ["pre-1", "pre-2", "pre-3"] },
};
const seat = (n) => ({ seat: n, deck_id: n ? `pre-${n}` : "own", commanders: [n ? `General ${n}, the Tested` : "Ann, Tester"] });
const header = { started_at: "2026-01-02T10:00:00+00:00", seats: [seat(0), seat(1)] };
const GAMES = [
  { game_id: "mine", cohort: "PLAYED_GAME", played_seats: [0], running: true, frames: 3, header, result: null },
  { game_id: "seen", cohort: "SIMULATED_RESULT", played_seats: [], running: false, frames: 9, header, result: { status: "finished", winner_seats: [1] } },
  { game_id: "broken", cohort: "UNKNOWN", played_seats: [], running: false, frames: 0, header: {}, result: { status: "failed" } },
  { game_id: "batch-batch-7-s1000", cohort: "SIMULATED_RESULT", played_seats: [], running: false, frames: 9, header, result: { status: "finished", winner_seats: [0] } },
];
const game = (seed, winner) => ({ game_id: `batch-7-${seed}`, seed, status: "finished", candidate_won: winner === 0, winner_seats: [winner], rounds: 9 });
const batch = (status, games, summary) => ({
  batch_id: "batch-7", status, deck_id: "own", revision_id: "own@1", opponent_ids: ["pre-1", "pre-2", "pre-3"], table_size: 4, seeds: [1000, 1001, 1002, 1003, 1004],
  games_planned: 5, games_played: games.length, games_failed: 0, games_drawn: 0, games_cancelled: 0, games, summary, bridge_jar_sha256: "ab".repeat(32),
  started_at: "2026-01-02T10:00:00+00:00", bridge_qualification: TABLE.engine.bridge_qualification, covered_by_sealed_epoch: false,
});
const DONE = batch("completed", [game(1000, 0), game(1001, 1), game(1002, 2), game(1003, 0), game(1004, 3)], {
  games_decided: 5, games_completed: 5, win_rate_percent: 40, wins_fractional: 2, mean_rounds: 9, confidence_interval_95: { lower_percent: 11.8, upper_percent: 76.9 },
});

(async () => {
  const browser = await chromium.launch();
  const problems = [], posts = [];
  let series = null, refuse = false;
  const open = async (path, { width = 1440, height = 900, locale = "en-US", storage = {} } = {}) => {
    const context = await browser.newContext({ viewport: { width, height }, locale, reducedMotion: "reduce" });
    await context.addInitScript((items) => { for (const [key, value] of Object.entries(items)) if (localStorage.getItem(key) === null) localStorage.setItem(key, value); }, storage);
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    page.on("pageerror", (error) => problems.push(error.message));
    const json = (route, body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    await page.route("**/img-name?**", (route) => route.fulfill({ status: 200, contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="488" height="680"><rect width="488" height="680" fill="#446"/></svg>' }));
    await page.route("**/api/table", (route) => json(route, TABLE));
    await page.route("**/api/games", (route) => {
      if (route.request().method() !== "POST") return json(route, GAMES);
      if (refuse) return json(route, { detail: "Synthetic refusal" }, 422);
      posts.push(route.request().postDataJSON());
      return json(route, { game_id: "fresh", interactive: true });
    });
    await page.route("**/api/decks/from-ready", (route) => {
      const { deck_id } = route.request().postDataJSON();
      return deck_id === "pre-9" ? json(route, { detail: { problems: [{ message: "Deutsch", message_en: "Synthetic problem" }] } }, 422)
        : json(route, { deck_id: `ready-${deck_id}`, revision_id: "ready@1", name: "Precon 8", commanders: ["General 8, the Tested"], count: 100 });
    });
    await page.route("**/partie.html**", (route) => route.fulfill({ status: 200, contentType: "text/html", body: "<title>game</title>" }));
    await page.route("**/api/simulations/batch", (route) => { posts.push(route.request().postDataJSON()); series = batch("running", [game(1000, 0)], undefined); return json(route, { batch_id: "batch-7" }); });
    await page.route("**/api/simulations/batches", (route) => json(route, series ? [series] : []));
    await page.route("**/api/simulations/batch/batch-7", (route) => json(route, series));
    await page.goto(`${base}/${path}`);
    await page.locator(".seat-tile").first().waitFor();
    return page;
  };
  const start = (page) => page.locator(".round-start");
  const seats = (page) => page.locator(".seat-tile").count();
  const noSideScroll = async (page, name) => assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${name}: the page scrolls sideways`);
  try {
    // ---- Play: size of the table, the deck picker by keyboard, the start request ----
    let page = await open("spielen.html");
    assert.equal(await seats(page), 4, "the usual table");
    assert.match(await page.locator("#notice").textContent(), /another engine than the pinned one.*BRIDGE_AHEAD_OF_QUALIFICATION/);
    const more = page.getByRole("button", { name: "One player more" }), less = page.getByRole("button", { name: "One player fewer" });
    await more.click(); await more.click();
    assert.equal(await seats(page), 6);
    assert.equal(await more.isDisabled(), true, "six seats are the released maximum");
    assert.equal(await page.locator("#size-note").isVisible(), true);
    await page.getByRole("button", { name: "Mixed table" }).click();
    assert.equal(await seats(page), 4);
    await less.click(); await less.click();
    assert.equal(await seats(page), 2);
    assert.equal(await less.isDisabled(), true);
    await page.locator(".seat-tile").nth(1).focus();
    await page.keyboard.press("Enter");
    const picker = page.locator("dialog.deck-picker");
    await picker.waitFor();
    assert.equal(await picker.locator("input[type=search]").evaluate((el) => el === document.activeElement), true);
    await page.keyboard.type("general 7");
    assert.equal(await picker.locator(".deck-tile").count(), 1);
    await picker.getByLabel("Play style").selectOption("1");
    await picker.locator(".deck-tile").click();
    await picker.waitFor({ state: "detached" });
    assert.match(await page.locator(".seat-tile").nth(1).getAttribute("aria-label"), /General 7, AI, controlling/);
    assert.equal(await page.locator(".seat-tile").nth(1).evaluate((el) => el === document.activeElement), true, "the focus returns to the seat");
    // a deck that is not complete cannot be chosen for seat 1
    await page.locator(".seat-tile").first().click();
    assert.equal(await picker.locator(".deck-tile", { hasText: "short" }).isDisabled(), true);
    await page.keyboard.press("Escape");
    // a ready-made deck becomes the own deck; one that is refused says why and changes nothing
    await page.locator(".seat-tile").first().click();
    await picker.locator(".deck-tile", { hasText: "Precon 9" }).click();
    await picker.getByText("Not taken over: Synthetic problem").waitFor();
    await picker.locator(".deck-tile", { hasText: "Precon 8 · ready-made" }).click();
    await picker.waitFor({ state: "detached" });
    assert.match(await page.locator(".seat-tile").first().getAttribute("aria-label"), /General 8/);
    await page.locator(".seat-tile").first().click();
    assert.equal(await picker.locator(".deck-tile", { hasText: "Precon 8" }).count(), 1, "taken over, it is listed once");
    await picker.locator(".deck-tile", { hasText: "Own · main" }).click();
    await picker.waitFor({ state: "detached" });
    // a refused start says so and gives the button back
    refuse = true;
    await start(page).click();
    await page.locator("#notice", { hasText: "Synthetic refusal" }).waitFor();
    assert.equal(await start(page).isDisabled(), false);
    refuse = false;
    await page.locator("#table-rules summary").click();
    await page.locator("#seed").fill("42");
    await start(page).click();
    await page.waitForURL("**/partie.html?partie=fresh");
    assert.deepEqual(posts.pop(), { revision_id: "own@1", opponent_ids: ["pre-7"], seed: 42, style: 0.5, seat_styles: [0.5, 1], human_seats: [0], decision_timeout_seconds: 0, ai_delay_ms: 250 });
    // the table is remembered, an AI game sends no human seat
    await page.goto(`${base}/spielen.html`);
    await page.locator(".seat-tile").first().waitFor();
    assert.match(await page.locator(".seat-tile").nth(1).getAttribute("aria-label"), /General 7/);
    assert.equal(await page.locator("#no-limit").isVisible(), true);
    await page.getByRole("button", { name: "AI plays every seat" }).click();
    assert.equal(await page.locator("#no-limit").isVisible(), false);
    await start(page).click();
    await page.waitForURL("**/partie.html?partie=fresh");
    assert.equal("human_seats" in posts.pop(), false);
    // the shelves: a waiting table on top, series games on no shelf
    await page.goto(`${base}/spielen.html`);
    assert.equal(await page.locator("#resume a").getAttribute("href"), "partie.html?partie=mine");
    assert.equal(await page.locator("#played .game-card").count(), 1);
    assert.equal(await page.locator("#watched .game-card").count(), 1);
    assert.equal(await page.locator("#other .game-card").count(), 1, "a record that names no cohort is shown apart");
    assert.match(await page.locator("#watched .game-card").textContent(), /General 1 won/);
    await page.context().close();

    // a revision that is gone is named, nothing is started in its place
    page = await open("spielen.html?revision=own%40gone");
    await page.locator("#notice", { hasText: "no longer saved" }).waitFor();
    assert.equal(await start(page).isDisabled(), true);
    await page.locator(".seat-tile").first().click();
    await page.locator(".deck-tile", { hasText: "main" }).click();
    await page.locator(".round-start:enabled").waitFor();
    await page.context().close();

    // ---- Simulate: up to eight seats, a series from the start to its result ----
    page = await open("simulieren.html");
    for (let i = 0; i < 4; i += 1) await page.getByRole("button", { name: "One player more" }).click();
    assert.equal(await seats(page), 8);
    assert.equal(await page.getByRole("button", { name: "One player more" }).isDisabled(), true);
    await page.getByRole("button", { name: "Mixed table" }).click();
    await page.locator('[data-count="5"]').click();
    await start(page).click();
    await page.locator(".series .cell").first().waitFor();
    assert.deepEqual(posts.pop(), { revision_id: "own@1", pod: "mixed", opponent_ids: ["pre-1", "pre-2", "pre-3"], table_size: 4, games_count: 5, base_seed: 1000 });
    assert.equal(await page.locator(".series .cell").count(), 5, "one cell per planned game");
    assert.match(await page.locator(".series").textContent(), /No game decided yet \(0 of 5 planned\)/);
    const stop = page.getByRole("button", { name: "Stop the series" });
    assert.equal(await stop.isVisible(), true);
    // a redraw never moves the focus onto a button: a space bar pressed to scroll would stop the series
    const focused = () => page.evaluate(() => document.activeElement.id || document.activeElement.textContent);
    assert.equal(await focused(), "series");
    series = batch("running", [game(1000, 0), game(1001, 1)], undefined);
    await page.locator(".series a.cell").nth(1).waitFor();
    assert.equal(await focused(), "series");
    await stop.focus();
    series = batch("running", [game(1000, 0), game(1001, 1), game(1002, 0)], undefined);
    await page.locator(".series a.cell").nth(2).waitFor();
    assert.equal(await focused(), "Stop the series", "a chosen button keeps the focus");
    series = DONE;
    await page.locator(".rate-big", { hasText: "40" }).waitFor();
    assert.equal(await focused(), "series", "a button that is gone passes it to the series, not to another action");
    const text = await page.locator(".series").textContent();
    assert.match(text, /2 wins in 5 decided games, 5 planned/);
    assert.match(text, /SIMULATED_RESULT/); assert.match(text, /BRIDGE_AHEAD_OF_QUALIFICATION/); assert.match(text, /11\.8 % and 76\.9 %/);
    assert.deepEqual(await page.locator(".seat-row .num").allTextContents(), ["2 / 5", "1 / 5", "1 / 5", "1 / 5"]);
    assert.equal(await page.locator(".series a.cell").first().getAttribute("href"), "partie.html?partie=batch-7-1000");
    assert.match(page.url(), /serie=batch-7/);
    // the Studio was closed in the middle of a series: it says so and can go on
    series = batch("interrupted", [game(1000, 0)], undefined);
    await page.reload();
    await page.locator(".series-head", { hasText: "interrupted" }).waitFor();
    assert.equal(await page.getByRole("button", { name: "Play the missing games" }).isVisible(), true);
    assert.match(await page.locator(".series-item").textContent(), /interrupted/);
    series = DONE;
    await page.context().close();

    // ---- low windows: the button, the number of games and the note never lie on a seat ----
    for (const [width, height] of [[1366, 768], [1440, 900], [1920, 1080]]) {
      for (const path of ["spielen.html", "simulieren.html"]) {
        page = await open(path, { width, height, storage: { "studio.play.lastTable": JSON.stringify({ own: "own@2" }) } });
        for (const count of [4, 6]) {
          while (await seats(page) < count) await page.getByRole("button", { name: "One player more" }).click();
          const hits = await page.evaluate(() => {
            const middle = [...document.querySelectorAll(".round-middle *")].filter((node) => !node.children.length && node.getClientRects().length).map((node) => node.getBoundingClientRect());
            return [...document.querySelectorAll(".seat-tile")].flatMap((tile) => {
              const a = tile.getBoundingClientRect();
              return middle.filter((b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1).map((b) => `${tile.getAttribute("aria-label")} by ${Math.round(Math.min(a.bottom - b.top, b.bottom - a.top))}px`);
            });
          });
          assert.deepEqual(hits, [], `${path} ${width}x${height}, ${count} seats`);
        }
        await page.context().close();
      }
    }

    // ---- phone, both languages ----
    for (const [path, title] of [["spielen.html", "Spielen"], ["simulieren.html?serie=batch-7", "Simulieren"]]) {
      page = await open(path, { width: 390, height: 844, locale: "de-DE", storage: { "studio.workspace.language": "de" } });
      await noSideScroll(page, path);
      for (const tile of await page.locator(".seat-tile").all()) {
        const box = await tile.boundingBox();
        assert.ok(box.x >= 0 && box.x + box.width <= 390 && box.width >= 44 && box.height >= 44, `${path}: ${JSON.stringify(box)}`);
      }

      assert.equal(await page.locator("main h2").first().textContent(), title);
      await page.locator(".seat-tile").nth(1).click();
      await page.locator("dialog.deck-picker").waitFor();
      await noSideScroll(page, `${path} picker`);
      await page.context().close();
    }
    assert.deepEqual(problems, []);
  } finally { await browser.close(); }
  console.log("ok");
})().catch((error) => { console.error(error); process.exit(1); });
