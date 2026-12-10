"use strict";
// Synthetic Chromium test of the actual PLAY page, replay index and paged frame load.
// Usage: node replay_life_changes.js <staticDir> (Playwright + Chromium; no XMage).
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);
const id = "test-replay";
const header = { seats: Array.from({ length: 6 }, (_, seat) => ({ seat, name: `Player ${seat + 1}` })) };
const result = { status: "finished", winner_seat: 0 };
const totals = [40, 25, 19, 10, 33, 12];
const frame = (n, order, life = {}, minor = false) => ({
  kind: "frame", n, turn: n < 4 ? 1 : 2, seat: 0, active_seat: 0,
  phase: "PRECOMBAT_MAIN", step: "PRECOMBAT_MAIN", prompt: "Fixture", options: 1, stack: [],
  decision_class: minor ? "priority" : "choose_use", chosen: [minor ? "Pass priority" : "Yes"],
  players: order.map((seat) => ({
    seat, life: Object.hasOwn(life, seat) ? life[seat] : totals[seat],
    hand: [], battlefield: [], graveyard: [], exile: [], command: [], lost: false,
  })),
});
const order = [0, 1, 2, 3, 4, 5];
const frames = [
  frame(1, order),
  frame(2, [5, 3, 2, 1, 4, 0], { 0: 43, 2: null, 5: 0 }, true),
  frame(3, order, { 0: 43, 2: 17, 5: 0 }),
  frame(4, order, { 0: 43, 2: 17, 5: -2 }, true),
  frame(6, order, { 0: 23, 2: 17, 5: -2 }), // unavailable published frame number 5
];

async function main() {
  const server = await start(staticDir, 0, 6);
  const origin = `http://127.0.0.1:${server.address().port}`;
  let browser;
  try {
    browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {});
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    let replayFrames = frames;
    page.on("pageerror", (error) => errors.push(error.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname === "/api/games") return route.fulfill({ json: [
        { game_id: id, header, running: false, frames: replayFrames.length, table_size: 6, result },
      ] });
      if (url.pathname === `/api/games/${id}`) {
        const offset = Number(url.searchParams.get("start") || 0);
        return route.fulfill({ json: {
          header, result, running: false, interactive: false, table_size: 6,
          frames: replayFrames.slice(offset, offset === 0 ? 2 : undefined), start: offset, total: replayFrames.length,
        } });
      }
      return route.continue();
    });
    await page.goto(`${origin}/partie.html?game=${id}`);
    const timeline = page.locator("#replay-timeline");
    await timeline.getByRole("button", { name: "Events (3)", exact: true }).click({ timeout: 5000 });
    const rows = timeline.locator(".event-row");
    const indexes = () => rows.evaluateAll((elements) => elements.map((row) => row.dataset.frameIndex));
    const position = () => page.locator("#position").inputValue();
    const focus = () => page.locator(":focus").getAttribute("data-frame-index");
    assert.deepEqual(await indexes(), ["0", "2", "4"]);
    const unselected = timeline.getByRole("button", { name: "Life changes", exact: true });
    assert.equal(await unselected.count(), 1, "the replay list offers an opt-in Life changes filter");
    await unselected.press("Enter");
    assert.equal(await unselected.getAttribute("aria-pressed"), "true");
    assert.equal(await timeline.getByRole("button", { name: "All (3)", exact: true }).getAttribute("aria-pressed"), "false");
    assert.deepEqual(await indexes(), ["1", "3"]);
    assert.deepEqual(await rows.locator(".event-label").allTextContents(), [
      "Seat 1: 40 → 43 (+3) · Seat 6: 12 → 0 (-12)",
      "Seat 6: 0 → -2 (-2)",
    ]);
    await page.keyboard.press("Tab");
    assert.equal(await focus(), "1");
    await page.keyboard.press("Enter");
    assert.equal(await position(), "1");
    assert.equal(await focus(), "1");
    await page.keyboard.press("ArrowDown");
    assert.equal(await position(), "3");
    assert.equal(await focus(), "3");
    await page.keyboard.press("ArrowUp");
    assert.equal(await position(), "1");
    assert.equal(await focus(), "1");
    await timeline.getByRole("button", { name: "All (3)", exact: true }).click();
    assert.deepEqual(await indexes(), ["0", "2", "4"]);
    await page.locator("#next").click(); // normal frame navigation is unchanged
    assert.equal(await position(), "2");
    // A long recording with only passes and no turn stamps must still expose the filter.
    replayFrames = Array.from({ length: 153 }, (_, i) => ({
      ...frame(i + 1, order, { 0: 40 + i }, true), turn: null,
    }));
    await page.reload();
    await timeline.getByRole("button", { name: "Events", exact: true }).click({ timeout: 5000 });
    await unselected.press("Enter");
    assert.equal(await rows.count(), 150);
    await rows.last().press("Enter");
    await page.keyboard.press("ArrowDown");
    assert.equal(await position(), "151");
    assert.equal(await focus(), "151");
    assert.equal(await rows.count(), 2);
    await page.keyboard.press("ArrowUp");
    assert.equal(await position(), "150");
    assert.equal(await focus(), "150");
    assert.equal(await rows.count(), 150);
    // A distant slider position cannot turn a keyboard jump into an implicit Show all.
    replayFrames = Array.from({ length: 2502 }, (_, i) => frame(i + 1, order, { 0: 40 + i }, true));
    await page.reload();
    await timeline.getByRole("button", { name: "Events", exact: true }).click({ timeout: 5000 });
    await unselected.press("Enter");
    assert.equal(await rows.count(), 150);
    await page.locator("#position").evaluate((slider) => {
      slider.value = "2400";
      slider.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await rows.last().focus();
    await page.keyboard.press("ArrowDown");
    assert.equal(await position(), "2401");
    assert.equal(await focus(), "2401");
    assert.equal(await rows.count(), 101);
    const showAll = timeline.getByRole("button", { name: "Show all 2501 events", exact: true });
    await showAll.press("Enter");
    assert.equal(await rows.count(), 2501);
    assert.equal(await focus(), "2401");
    assert.equal(await showAll.count(), 0);
    await page.setViewportSize({ width: 390, height: 844 });
    replayFrames = [
      frame(1, order),
      frame(2, order, { 0: 43, 1: 20, 2: 16, 3: 3, 4: 31, 5: 0 }, true),
    ];
    await page.reload();
    await timeline.getByRole("button", { name: "Events (1)", exact: true }).click({ timeout: 5000 });
    await unselected.press("Enter");
    assert.equal(await rows.count(), 1);
    assert.match(await rows.locator(".event-label").textContent(), /Seat 6: 12 → 0/);
    const pageWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    assert.equal(pageWidth, 390, "simultaneous life changes may wrap but must not spill out");
    await rows.first().press("Enter");
    assert.equal(await position(), "1");
    assert.equal(await focus(), "1");
    assert.deepEqual(errors, []);
    console.log("PASS: synthetic 6-seat paged replay, opt-in, exact keyboard jumps and capped-list focus");
  } finally {
    if (browser) await browser.close();
    server.closeAllConnections();
    server.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });
