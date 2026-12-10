"use strict";
// Native PLAY, synthetic published states. No key is tested through an internal handler.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir, only] = process.argv.slice(2);
const seat = page => page.locator("#table .seat[data-seat='1']");
const well = page => seat(page).locator(".seat-well");
const focused = loc => loc.evaluate(el => document.activeElement === el);
const modal = page => page.locator("#modal");

function denseFixture(scen) {
  const pilot = scen.pending_decision.pilot_state;
  const player = pilot.players[1];
  for (let i = 0; i < 28; i += 1) {
    player.battlefield.push({ name: "Lantern Sprite", controller_id: player.player_id, object_id: `dense-${i}`, power: i + 1, toughness: 2 });
  }
  return scen.pending_decision;
}

function payments(scen) {
  const priority = denseFixture(scen);
  const mana = { ...priority, decision_id: "pay-live", decision_class: "mana_payment", source: "Moonlit Rite",
    legal_options: [{ option_id: "offered-cancel", option_type: "cancel_mana_payment", label: "Cancel mana payment" }] };
  return [priority, mana, { ...priority, decision_id: "after-cancel" }];
}

async function keys(page, server) {
  await well(page).focus();
  assert.equal(await focused(well(page)), true);
  await page.keyboard.press("Space");
  await page.waitForFunction(() => document.querySelector(".seat[data-seat='1'] .seat-well").scrollTop > 0);
  await page.keyboard.press("Enter");
  assert.deepEqual(server.posts, [], "Space and Enter on the scroller must not pass");
  assert.equal(await page.locator("#ff-status").isVisible(), false, "Enter must not start fast-forward");

  server.advance();
  await page.locator('#mana-stage-bar button[title="Keyboard: Z"]').waitFor();
  await seat(page).getByRole("button", { name: /^Graveyard/ }).click();
  await modal(page).getByRole("button", { name: "Close", exact: true }).focus();
  await page.keyboard.press("z");
  assert.equal(await modal(page).isVisible(), true);
  assert.deepEqual(server.posts, [], "a modal must still block payment cancellation");
  await page.keyboard.press("Escape");
  assert.equal(await modal(page).isVisible(), false);

  await well(page).focus();
  await page.keyboard.press("Control+z");
  assert.deepEqual(server.posts, [], "modified key must not cancel");
  assert.equal(await focused(well(page)), true);
  const response = page.waitForResponse(r => r.url().endsWith("/decision") && r.request().method() === "POST", { timeout: 5000 });
  await page.keyboard.press("z");
  await response.catch(() => assert.fail("Z from the focused battlefield well did not send the offered cancellation"));
  assert.deepEqual(server.posts, [{ decision_id: "pay-live", selected_option_ids: ["offered-cancel"], ordering: [], start: 0 }]);
}

function zoneFrames(scen) {
  const base = denseFixture(scen);
  scen.header.seats[1].deck_plan = { focus: "Synthetic fixture" };
  const ps = base.pilot_state;
  const publicCard = (i) => ({ name: "Burnout Bolt", object_id: `extra-${i}` });
  return [1, 2, 1, 2].map((activeSeat, revision) => ({
    ...base,
    pilot_state: { ...ps, active_player_id: ps.players[activeSeat].player_id,
      players: ps.players.map(p => p.seat !== 1 ? p : { ...p,
        graveyard: [...p.graveyard, ...Array.from({ length: revision }, (_, i) => publicCard(i))],
        exile: Array.from({ length: revision + 1 }, (_, i) => ({ name: "Moonlit Rite", object_id: `exile-${i}` })) }) },
  }));
}

async function stats(page, server) {
  for (const [name, nextActive, expectedLabel, heading] of [
    [/^Graveyard/, 2, "Graveyard 5", "Graveyard of Seat 2"],
    [/^Exile/, 1, "Exile 3", "Exile of Seat 2"],
    ["Plan", 2, "Plan", "Game plan (Seat 2)"],
  ]) {
    const button = seat(page).getByRole("button", { name });
    await button.focus();
    assert.equal(await focused(button), true);
    const original = await button.elementHandle();
    server.advance();
    await page.locator(`#table .seat[data-seat="${nextActive}"].active`).waitFor();
    assert.equal(await original.evaluate(el => el.isConnected), false, "the native poll must replace the seat DOM");
    assert.equal(await button.textContent(), expectedLabel);
    assert.equal(await focused(button), true, `${expectedLabel}: focus moved away from its surviving control`);
    await page.keyboard.press("Enter");
    await modal(page).getByRole("heading", { name: heading, exact: true }).waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await modal(page).isVisible(), false);
  }
  assert.deepEqual(server.posts, [], "opening a public zone or plan is not a game answer");
}

(async () => {
  const browser = await chromium.launch();
  const cases = [];
  try {
    for (const [name, seats, decisions, test] of [["keys", 5, payments, keys], ["stats", 6, zoneFrames, stats]]) {
      if (only && only !== name) continue;
      const server = await start(staticDir, 0, seats, { decisions, pollMs: 180 });
      const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, reducedMotion: "reduce" });
      page.setDefaultTimeout(7500);
      try {
        await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
        await page.locator(".seat-well[data-overflow='true']").first().waitFor();
        await test(page, server);
        cases.push(name);
      } finally {
        await page.close();
        server.closeAllConnections();
        server.close();
      }
    }
  } finally { await browser.close(); }
  console.log(JSON.stringify({ cases }));
})().catch(error => { console.log(JSON.stringify({ error: String(error.stack) })); process.exitCode = 1; });
