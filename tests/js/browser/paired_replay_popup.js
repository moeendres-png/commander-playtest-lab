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
    const page = await browser.newPage({ viewport: { width: 1100, height: 800 } });
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== localOrigin) return route.abort();
      if (url.pathname === "/api/simulations/batch/ordinary-batch") {
        calls++;
        if (failNext) return route.fulfill({ status: 503, json: { detail: "Fixture update refused" } });
        const completed = calls >= 5;
        return route.fulfill({ json: {
          batch_id: "ordinary-batch", pod: "ordinary-fixture", status: completed ? "completed" : "running",
          games_planned: 5, games_completed: calls, games_played: calls,
          games_failed: 0, games_cancelled: 0, games: [], deck_revision_id: "stub",
        } });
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
    await page.evaluate(() => {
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
      state.pairedHistory = [job, { ...job, series_id: "other-series" }];
      renderDeck();
    });
    await page.getByRole("row").filter({ hasText: "saved" }).getByRole("button", { name: "Details" }).press("Enter");
    const details = page.locator("#paired-seed-pairs");
    await details.locator("summary").press("Enter");
    const seat = page.getByRole("combobox", { name: "Tested seat" });
    const result = page.getByRole("combobox", { name: "Pair result" });
    const status = page.locator("#paired-replay-status");
    const next = page.getByRole("button", { name: "Next page" });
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
    assert.equal(await status.textContent(), "Showing 61–80 of 80 matching pairs (80 listed).");
    await open(result);
    await page.evaluate(() => pollBatch("ordinary-batch"));
    for (const n of [1, 2]) {
      await seenBatch(n);
      assert.equal(await isOpen(result), true, `Pair result lost its native popup after ordinary poll ${n}`);
      assert.equal(await hasFocus(result), true);
    }
    await page.keyboard.press("Escape");
    assert.equal(await isOpen(result), false);
    assert.equal(await result.inputValue(), "", "Escape did not commit a filter");
    assert.equal(await status.textContent(), "Showing 61–80 of 80 matching pairs (80 listed).");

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
    assert.equal(await status.textContent(), "Showing 1–1 of 1 matching pairs (80 listed).");
    assert.deepEqual(await links(), ["partie.html?partie=A%2F71%20%3F", "partie.html?partie=B%2371%20%26"]);

    await seenBatch(5);
    await page.locator('a[href="partie.html?partie=new-recorded-game"]').waitFor();
    await page.locator("#pod-matchup-matrix").getByText("new-history-run").waitFor();
    assert.equal(await hasFocus(seat), true, "terminal batch and history refresh left paired focus alone");
    assert.equal(await seat.inputValue(), "8");
    failNext = true;
    await page.evaluate(() => pollBatch("ordinary-batch"));
    await page.waitForFunction(() => !!state.activeBatch.pollError);
    await page.locator("#batch-simulations-slot .sim-monitor .error-card").waitFor();
    assert.equal(await hasFocus(seat), true, "batch error refresh left paired focus alone");

    await page.getByRole("row").filter({ hasText: "other-series" }).getByRole("button", { name: "Details" }).press("Enter");
    assert.equal(await details.evaluate((node) => node.open), false, "new series starts with an independent window");
    assert.equal(await page.locator("#paired-replay-seat").inputValue(), "");
    assert.equal(await status.textContent(), "Showing 1–60 of 80 matching pairs (80 listed).");
    assert.deepEqual(errors, [], "no app page errors");
    console.log(JSON.stringify({ calls, nativePickerPolls: 4, completedHistory: true, failedPoll: true, newSeries: true }));
  } finally { await browser.close(); }
})().catch((error) => { console.log(JSON.stringify({ error: error.stack || String(error) })); process.exitCode = 1; });
