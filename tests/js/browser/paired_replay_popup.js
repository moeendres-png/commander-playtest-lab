"use strict";
// Native select lifecycle across actual ordinary-batch polls on the shipped SIMULATE page.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const fs = require("node:fs");
const path = require("node:path");

(async () => {
  const staticDir = process.argv[2];
  const localOrigin = "http://studio-fixture.invalid";
  const browser = await chromium.launch({ args: ["--disable-gpu", "--disable-extensions", "--disable-crash-reporter"] });
  try {
    let calls = 0;
    let failNext = false;
    const outcomeQueries = [], plannedOutcomes = [];
    const firstDeck = "fixture/first", secondDeck = "fixture/second";
    const firstRevision = "rev@fixture/first/main/current";
    const planOutcome = () => {
      let requested, respond;
      const request = new Promise((resolve) => { requested = resolve; });
      const response = new Promise((resolve) => { respond = resolve; });
      plannedOutcomes.push({ requested, response });
      return { request, respond };
    };
    const page = await browser.newPage({ viewport: { width: 1100, height: 800 } });
    // the texts waited for below are those of German mode
    await page.addInitScript(() => localStorage.setItem("studio.workspace.language", "de"));
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== localOrigin) return route.abort();
      if (url.pathname === "/api/simulations/batch/ordinary-batch") {
        calls++;
        if (failNext) return route.fulfill({ status: 503, json: { detail: "Fixture update refused" } });
        const completed = calls >= 5;
        return route.fulfill({ json: {
          batch_id: "ordinary-batch", pod: "ordinary-fixture", status: completed ? "completed" : "running",
          games_planned: 5, games_completed: Math.min(calls, 5), games_played: Math.min(calls, 5),
          games_failed: 0, games_cancelled: 0, games: [], deck_revision_id: "stub",
        } });
      }
      if (url.pathname === "/api/outcomes/decks") {
        return route.fulfill({ json: { decks: [{ deck_id: firstRevision }] } });
      }
      if (url.pathname === "/api/outcomes") {
        const query = url.searchParams.get("deck_id");
        outcomeQueries.push(query);
        const plan = plannedOutcomes.shift();
        let games = query === secondDeck ? 11 : calls >= 5 ? 5 : 0;
        if (plan) {
          plan.requested(query);
          games = await plan.response;
          if (games === null) return route.fulfill({ status: 503, json: { detail: "Fixture outcomes refused" } });
        }
        return route.fulfill({ json: { status: "NO_GAMES", deck_id: query, games_total: games, cards: [] } });
      }
      if (calls >= 5 && url.pathname === "/api/games") {
        return route.fulfill({ json: [{
          game_id: "new-recorded-game", header: { seed: 33 }, running: false, frames: 1,
          result: { status: "finished", winner_seats: [0] },
        }] });
      }
      if (calls >= 5 && url.pathname === "/api/simulations") {
        return route.fulfill({ json: [{
          pod: "new-history-run", games_planned: 5, games_completed: 5, wins_fractional: 1, win_rate: 0.2,
        }] });
      }
      if (url.pathname === "/api/games") return route.fulfill({ json: [] });
      if (url.pathname.startsWith("/api/")) return route.fulfill({ json: {} });
      const asset = path.join(staticDir, url.pathname);
      return fs.existsSync(asset) && fs.statSync(asset).isFile()
        ? route.fulfill({ path: asset }) : route.fulfill({ status: 404, body: "Fixture asset not found" });
    });

    await page.goto(localOrigin + "/index.html", { waitUntil: "networkidle" });
    await page.evaluate(({ deckId, revision }) => {
      const mountCardOutcomes = renderCardOutcomes;
      window.fixtureOutcomesRendered = 0;
      renderCardOutcomes = async (...args) => {
        const result = await mountCardOutcomes(...args);
        window.fixtureOutcomesRendered++;
        return result;
      };
      const rows = Array.from({ length: 80 }, (_, i) => ({
        seed: i + 1, seat: 1, difference: -1, status: "paired", base_credit: 1, variant_credit: 0,
        base_game_id: "pair-" + (i + 1) + "-A", variant_game_id: "pair-" + (i + 1) + "-B",
      }));
      Object.assign(rows[70], { seat: 8, difference: 1, base_credit: 0, variant_credit: 1,
        base_game_id: "A/71 ?", variant_game_id: "B#71 &" });
      StudioWorkbench.setup({ h, toast, currentTab: () => state.tab,
        setTab: (key) => { state.tab = key; renderDeck(); } });
      const job = { status: "completed", series_id: "saved", pod: "fixture", budget_pairs: 80,
        pairs_attempted: 80, games_played: 160, games_planned_max: 160,
        result: { status: "NOT_DECIDED", stop_reason: "BUDGET_EXHAUSTED",
          pairs_played: 80, pairs_censored: 0, pairs_completed: 80 }, seed_pairs: rows };
      state.tab = "sim";
      state.deckId = deckId;
      state.baseRevision = revision;
      state.pairedHistory = [job, { ...job, series_id: "other-series" }];
      renderDeck();
    }, { deckId: firstDeck, revision: firstRevision });
    const outcomes = page.locator("#card-outcomes-slot");
    const hasGames = (n) => outcomes.getByText(new RegExp("Partien: " + n + " ausgewertet")).waitFor({ timeout: 5000 });
    const renderedCount = (n) => page.waitForFunction((count) => window.fixtureOutcomesRendered === count, n, { timeout: 5000 });
    const batchPoll = () => page.evaluate(() => { pollBatch("ordinary-batch"); });
    await hasGames(0);
    assert.deepEqual(outcomeQueries, [firstRevision]);
    await page.getByRole("row").filter({ hasText: "saved" }).getByRole("button", { name: "Details" }).press("Enter");
    const details = page.locator("#paired-seed-pairs");
    await details.locator("summary").press("Enter");
    const seat = page.getByRole("combobox", { name: "Getesteter Sitz" });
    const result = page.getByRole("combobox", { name: "Paar-Ergebnis" });
    const status = page.locator("#paired-replay-status");
    const next = page.getByRole("button", { name: "Nächste Seite" });
    const links = () => page.locator("#paired-replay-rows a").evaluateAll((nodes) =>
      nodes.map((node) => node.getAttribute("href")));
    const isOpen = (select) => select.evaluate((element) => element.matches(":open"));
    const hasFocus = (select) => select.evaluate((element) => document.activeElement === element);
    const open = async (select) => {
      await select.focus();
      await page.keyboard.press("Alt+ArrowDown");
      assert.equal(await isOpen(select), true, "opened the native picker by keyboard");
    };
    const seenBatch = (n) => page.locator(".sim-monitor-head", { hasText: new RegExp(n + " von 5 Partien") }).waitFor();
    await next.press("Enter");
    assert.equal(await status.textContent(), "Zeige 61–80 von 80 passenden Paaren (80 gelistet).");
    await open(result);
    await batchPoll();
    for (const n of [1, 2]) {
      await seenBatch(n);
      assert.equal(await isOpen(result), true, `Pair result lost its native popup after ordinary poll ${n}`);
      assert.equal(await hasFocus(result), true);
    }
    await page.keyboard.press("Escape");
    assert.equal(await isOpen(result), false);
    assert.equal(await result.inputValue(), "", "Escape did not commit a filter");
    assert.equal(await status.textContent(), "Zeige 61–80 von 80 passenden Paaren (80 gelistet).");

    await open(seat);
    for (const n of [3, 4]) {
      await seenBatch(n);
      assert.equal(await isOpen(seat), true, `Tested seat lost its native popup after ordinary poll ${n}`);
      assert.equal(await hasFocus(seat), true);
    }
    await page.keyboard.press("End");
    await page.keyboard.press("Enter");
    assert.equal(await isOpen(seat), false);
    assert.equal(await seat.inputValue(), "8");
    assert.equal(await status.textContent(), "Zeige 1–1 von 1 passenden Paaren (80 gelistet).");
    assert.deepEqual(await links(), ["partie.html?partie=A%2F71%20%3F", "partie.html?partie=B%2371%20%26"]);

    await open(seat);
    await seenBatch(5);
    await page.locator('a[href="partie.html?partie=new-recorded-game"]').waitFor();
    await page.locator("#pod-matchup-matrix").getByText("new-history-run").waitFor();
    await hasGames(5);
    assert.deepEqual(outcomeQueries, [firstRevision, firstRevision], "only terminal batch re-reads outcomes");
    assert.equal(await isOpen(seat), true, "terminal batch and Card Outcomes refresh left paired native popup open");
    assert.equal(await hasFocus(seat), true, "terminal batch and history refresh left paired focus alone");
    await page.keyboard.press("Escape");
    assert.equal(await seat.inputValue(), "8");
    failNext = true;
    await batchPoll();
    await page.waitForFunction(() => !!state.activeBatch.pollError);
    await page.locator("#batch-simulations-slot .sim-monitor .error-card").waitFor();
    assert.equal(await hasFocus(seat), true, "batch error refresh left paired focus alone");
    await hasGames(5);
    assert.equal(outcomeQueries.length, 2, "failed batch polling does not re-read outcomes");
    failNext = false;

    const older = planOutcome();
    await batchPoll();
    assert.equal(await older.request, firstRevision);
    await hasGames(5);
    const latest = planOutcome();
    await batchPoll();
    assert.equal(await latest.request, firstRevision);
    latest.respond(9);
    await hasGames(9);
    older.respond(7);
    await renderedCount(4);
    await hasGames(9);

    const departedDeck = planOutcome();
    await batchPoll();
    assert.equal(await departedDeck.request, firstRevision);
    const nextDeck = planOutcome();
    await page.evaluate((deckId) => {
      state.deckId = deckId;
      state.baseRevision = "rev@fixture/second/main/current";
      renderDeck();
    }, secondDeck);
    assert.equal(await nextDeck.request, secondDeck, "new deck falls back to its own ID");
    nextDeck.respond(11);
    await hasGames(11);
    departedDeck.respond(8);
    await renderedCount(6);
    await hasGames(11);

    const unavailable = planOutcome();
    await batchPoll();
    assert.equal(await unavailable.request, secondDeck);
    unavailable.respond(null);
    await renderedCount(7);
    await hasGames(11);
    assert.equal(await outcomes.getByText(/konnte nicht geladen werden/).count(), 0, "transport failure keeps previous results");

    await page.getByRole("row").filter({ hasText: "other-series" }).getByRole("button", { name: "Details" }).press("Enter");
    assert.equal(await details.evaluate((node) => node.open), false, "new series starts with an independent window");
    assert.equal(await page.locator("#paired-replay-seat").inputValue(), "");
    assert.equal(await status.textContent(), "Zeige 1–60 von 80 passenden Paaren (80 gelistet).");
    assert.deepEqual(errors, [], "no app page errors");
    console.log(JSON.stringify({
      calls, nativePickerPolls: 5, completedHistory: true, failedPoll: true, newSeries: true,
      outcomeQueries, latestRefreshWins: true, deckChangeIsolated: true, outcomesErrorPreservesResults: true,
    }));
  } finally { await browser.close(); }
})().catch((error) => { console.log(JSON.stringify({ error: error.stack || String(error) })); process.exitCode = 1; });
