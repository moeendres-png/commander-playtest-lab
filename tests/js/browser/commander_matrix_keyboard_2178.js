"use strict";
// Real PLAY DOM and native keyboard input against an engine-shaped public fixture, not a game.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);
const onlySeats = process.env.PLAY_2178_SEATS;
const title = "Commander damage matrix";
const openerFor = (page, seat, kind = "cmd-matrix-btn") => page.locator(`#table [data-seat="${seat}"] .${kind}`);
const isFocused = (locator) => locator.evaluate((node) => document.activeElement === node);

function decisions(scen) {
  const { pending_decision: pending, seatCount } = scen;
  const ps = pending.pilot_state;
  const damage = ps.commander_status.map((cmd, index) => {
    return {
      ...cmd,
      commander_damage_to_player: index === 1 ? [
        { player_id: ps.players[0].player_id, total: 17 },
        { player_id: ps.players[seatCount - 1].player_id, total: 0 },
      ] : index === 2 ? [{ player_id: ps.players[0].player_id, total: 7 }] : [],
    };
  });
  const first = { ...pending, pilot_state: {
    ...ps, phase: "precombat_main", step: "precombat_main", stack: [], commander_status: damage,
  } };
  const replaced = { ...first, decision_id: "seat-replaced", pilot_state: {
    ...first.pilot_state,
    active_player_id: ps.players[seatCount - 1].player_id,
    players: ps.players.map((player, index) => index === seatCount - 1 ? { ...player, life: 19 } : player),
  } };
  // The overflow button disappears when its second public source is no longer in the new frame.
  const shrunkDamage = damage.map((cmd, index) => index === 2 ? { ...cmd, commander_damage_to_player: [] } : cmd);
  const shrunk = { ...replaced, decision_id: "overflow-gone", pilot_state: {
    ...replaced.pilot_state, commander_status: shrunkDamage,
  } };
  return [first, replaced, shrunk];
}

async function expectFocus(page, selector) {
  await page.waitForFunction((sel) => document.activeElement === document.querySelector(sel), selector);
}

async function exercise(page, server, seats) {
  const boardSelector = `#table [data-seat="${seats - 1}"] .cmd-matrix-btn`;
  const invoker = openerFor(page, seats - 1);
  const heading = page.getByRole("heading", { name: title, exact: true });
  const named = page.getByRole("dialog", { name: title, exact: true });
  await invoker.focus();
  await page.keyboard.press("Enter");
  await heading.waitFor();
  const entryFocus = await isFocused(heading);
  const nameCount = await named.count();
  const oldDialog = heading.locator("..");
  await page.keyboard.press("Tab");
  const tabInside = await oldDialog.evaluate((node) => node.contains(document.activeElement));
  await page.keyboard.press("Shift+Tab");
  const shiftTabInside = await oldDialog.evaluate((node) => node.contains(document.activeElement));
  assert.deepEqual({ entryFocus, nameCount, tabInside, shiftTabInside },
    { entryFocus: true, nameCount: 1, tabInside: true, shiftTabInside: true },
    "real keyboard entry, named dialog and focus containment");
  const close = named.getByRole("button", { name: "Close", exact: true });
  for (const key of ["Tab", "Tab", "Shift+Tab", "Shift+Tab"]) {
    await page.keyboard.press(key);
    assert.ok(await isFocused(close), `${key} must stay on the only dialog action`);
  }
  await page.locator("#new-game").evaluate((background) => background.focus());
  assert.ok(await isFocused(close), "native modal dialog keeps background focus inert");

  const matrix = named.locator(".cmd-matrix");
  assert.equal(await matrix.locator("tbody tr").count(), seats);
  assert.equal(await matrix.locator("thead th").count(), seats + 1);
  assert.equal(await matrix.locator("tbody tr").last().locator("th").textContent(), `Seat ${seats}`);
  const ownCells = matrix.locator("tbody tr").first().locator("td");
  assert.equal((await ownCells.nth(1).textContent()).trim(), "⚠ 17/21");
  assert.equal((await ownCells.nth(2).textContent()).trim(), "7/21");
  const lastCells = matrix.locator("tbody tr").last().locator("td");
  assert.equal((await lastCells.nth(1).textContent()).trim(), "0/21", "a published zero must remain an amount");
  assert.equal((await lastCells.nth(2).textContent()).trim(), "—");
  assert.equal(await lastCells.nth(2).getAttribute("title"), "Not reported by the engine");
  if (process.env.PLAY_2178_SCREENS) {
    await page.screenshot({ type: "jpeg", quality: 78,
      path: `${process.env.PLAY_2178_SCREENS}/${seats}-seats-1440.jpg` });
  }

  await heading.focus();
  await page.keyboard.press("Space");
  await page.keyboard.press("Enter");
  assert.deepEqual(server.posts, [], "matrix keys cannot choose the current legal option");
  await page.keyboard.press("Escape");
  await named.waitFor({ state: "hidden" });
  await expectFocus(page, boardSelector);

  await page.keyboard.press("Space");
  await named.waitFor();
  const oldInvoker = await invoker.elementHandle();
  server.advance();
  await page.waitForFunction((oldNode) => !oldNode.isConnected, oldInvoker);
  await oldInvoker.dispose();
  assert.ok(await isFocused(heading), "live seat replacement does not refocus the background");
  await page.keyboard.press("Tab");
  assert.ok(await isFocused(close));
  await page.keyboard.press("Enter");
  await named.waitFor({ state: "hidden" });
  await expectFocus(page, boardSelector);

  const overflow = openerFor(page, 0, "cmd-chip-more");
  await overflow.focus();
  await page.keyboard.press("Enter");
  await named.waitFor();
  await close.click();
  await expectFocus(page, '#table [data-seat="0"] .cmd-chip-more');

  await page.keyboard.press("Enter");
  await named.waitFor();
  server.advance();
  await overflow.waitFor({ state: "detached" });
  assert.ok(await isFocused(heading), "focus stays in the matrix when the source control disappears");
  await page.keyboard.press("Escape");
  await named.waitFor({ state: "hidden" });
  await expectFocus(page, '#table [data-seat="0"] .cmd-matrix-btn');
  await openerFor(page, 0).click();
  await named.waitFor();
  await page.mouse.click(1, 1);
  await named.waitFor({ state: "hidden" });
  await expectFocus(page, '#table [data-seat="0"] .cmd-matrix-btn');
  assert.deepEqual(server.posts, [], "opening or closing the matrix never submits a decision");

  return { seats, named: true, tabContained: true, backgroundInert: true, untouchedAmounts: true,
    restoredExact: true, restoredReplacement: true, restoredOverflow: true, restoredSeatFallback: true, posts: server.posts.length };
}

(async () => {
  const cases = [];
  for (const seats of [5, 6]) {
    if (onlySeats && +onlySeats !== seats) continue;
    const browser = await chromium.launch();
    const server = await start(staticDir, 0, seats, { decisions, pollMs: 120 });
    try {
      const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
      page.setDefaultTimeout(7500);
      await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
      cases.push(await exercise(page, server, seats));
    } catch (error) {
      throw new Error(`${seats} seats: ${error.stack}`);
    } finally {
      await browser.close();
      await new Promise((resolve) => server.close(resolve));
    }
  }
  assert.ok(cases.length, "exercise at least one matrix");
  console.log(JSON.stringify({ cases }));
})().catch((error) => { console.log(JSON.stringify({ error: String(error.stack) })); process.exitCode = 1; });
