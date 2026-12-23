"use strict";
// Actual native PLAY over a synthetic engine-shaped API. No real game or private card data.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir, only] = process.argv.slice(2);
const TARGET = "dense-1-49";
const LONG = "Council of " + "Unanimously Unyielding Councillors ".repeat(9).trim();
const PRIVATE = "Synthetic face-down name must not be rendered";

function decisions(scen) {
  const base = scen.pending_decision;
  const ps = base.pilot_state;
  const zero = ps.players.at(-1);
  zero.life = 0;
  zero.battlefield = [];
  ps.players[0].life = null;
  for (const seat of [1, 2]) {
    const player = ps.players[seat];
    for (let i = 0; i < 50; i += 1) {
      const name = `Public permanent ${seat}.${i + 1}`;
      scen.catalogue[name] = { type_line: "Creature", colour: seat === 1 ? "#447a63" : "#745980" };
      player.battlefield.push({ name, controller_id: player.player_id, object_id: `dense-${seat}-${i}`, power: 2, toughness: 2, tapped: false });
    }
  }
  ps.stack[0].name = LONG;
  ps.stack[0].controller_id = "unpublished";
  // A named entry with no known controller sits above known grouped triggers.
  const targeting = {
    ...base,
    decision_class: "target", decision_id: "target-live", prompt: "Choose a target creature",
    legal_options: [{ option_id: TARGET, option_type: "target", label: "Target public permanent 1.50", metadata: { object_id: TARGET, zone: "BATTLEFIELD" } }],
  };
  const advanced = { ...targeting, pilot_state: { ...ps, active_player_id: ps.players[2].player_id } };
  const faceDown = { ...base, decision_id: "face-down", pilot_state: { ...ps, stack: [{ name: PRIVATE, face_down: true, controller_id: "unpublished" }, ...ps.stack] } };
  const ready = ps.players[0].battlefield.find(c => c.name === "Thornback Mauler" && !c.tapped);
  const alreadyAttacking = ps.players[0].battlefield.find(c => c.name === "Silverleaf Ranger");
  const attacker = { ...base, decision_id: "attacker", decision_class: "declare_attacker", prompt: "Declare attackers",
    pilot_state: { ...ps, phase: "combat", step: "declare_attackers", active_player_id: base.actor_id, stack: [],
      combat: { attacks: [{ attacker_id: alreadyAttacking.object_id, attacker: alreadyAttacking.name,
        target_id: ps.players[2].player_id, target: "Full Game Seat 3" }], blocks: [] } },
    legal_options: [{ option_id: "attack", option_type: "declare_attacker", label: "Thornback Mauler attacks Full Game Seat 3",
      metadata: { object_id: ready.object_id, name: ready.name, defender_id: ps.players[2].player_id } }],
  };
  const missing = { ...base, decision_id: "stack-missing", pilot_state: { ...ps, stack: undefined } };
  return [targeting, advanced, faceDown, attacker, missing];
}

const well = (page, seat) => page.locator(`#table .seat[data-seat="${seat}"] .seat-well`);
const card = page => well(page, 1).locator(`button[data-object-id="${TARGET}"]`);
const summary = page => page.locator("#stack-top");
const stackName = page => page.locator("#stack .stack-item.top .stack-item-name");
const scroll = loc => loc.evaluate(el => el.scrollTop);
const cardCenterInWell = (el) => {
  const outer = el.closest(".seat-well").getBoundingClientRect();
  const inner = el.getBoundingClientRect();
  const at = (inner.top + inner.bottom) / 2;
  return at > outer.top && at < outer.bottom;
};

function anchors(page) {
  return page.evaluate(() => {
    // on a small desktop the damage chips share their line with the turn marks and move beside them
    const chips = innerWidth >= 1500 ? ".seat-plate .cmd-chip, " : "";
    const rects = [...document.querySelectorAll(chips + ".seat-plate .life, #hand-dock, #hand .hand-card:first-child, #stack-top")].map(el => {
      const b = el.getBoundingClientRect();
      return [b.x, b.y, b.width, b.height].map(Math.round);
    });
    return { rects, page: scrollY, table: document.querySelector("#table").scrollTop,
      rootWidth: document.documentElement.scrollWidth };
  });
}

async function open(page, url) {
  await page.goto(url);
  await page.locator("#table .seat[data-seat='1']").waitFor();
}

async function exercise(page, server, url, width, height, screenshotName) {
  await open(page, url);
  assert.equal(await summary(page).isVisible(), true, "the native fixed top-of-stack readout must be present");
  assert.equal(await stackName(page).textContent(), LONG);
  assert.equal(await summary(page).locator(".stack-top-name").textContent(), LONG);
  assert.match(await summary(page).textContent(), /unknown/i);
  assert.deepEqual(await summary(page).locator("button, a, [tabindex]").count(), 0, "summary must not offer actions");
  assert.equal(await page.locator("#table .seat[data-seat='0'] .life").textContent(), "?");
  assert.equal(await page.locator("#table .seat:last-child .life").textContent(), "0");
  assert.equal(await card(page).evaluate(cardCenterInWell), false, "target initially lies below the local fold");
  assert.equal(await card(page).evaluate(el => getComputedStyle(el).display !== "none"), true, "target must not be paged out");
  assert.equal(await well(page, 1).getAttribute("data-overflow"), "true");
  assert.equal(await well(page, 2).getAttribute("data-overflow"), "true");
  assert.equal(await well(page, 0).locator(".row-pill").count(), 0);
  const sparse = page.locator("#table .seat:last-child .seat-well");
  const actuallyOverflows = await sparse.evaluate(el => el.scrollHeight > el.clientHeight + 1);
  assert.equal(await sparse.getAttribute("data-overflow"), actuallyOverflows ? "true" : null);
  if (width >= 1920) assert.equal(actuallyOverflows, false);

  await page.locator("#side-tab-log").click();
  assert.equal(await stackName(page).isVisible(), false);
  assert.equal(await summary(page).locator(".stack-top-name").textContent(), LONG);
  const a = await anchors(page);
  assert.equal(a.rootWidth, width);
  assert.equal(a.page, 0);
  assert.equal(a.table, 0);
  assert.ok(a.rects.length >= (width >= 1500 ? 10 : 7));
  for (const [x, y, w, h] of a.rects) assert.ok(w > 0 && h > 0 && x >= 0 && y >= 0 && x + w <= width + 1 && y + h <= height + 1, JSON.stringify({ width, height, x, y, w, h }));
  if (screenshotName && process.env.PLAY_2194_SCREENSHOTS) await page.screenshot({ path: `${process.env.PLAY_2194_SCREENSHOTS}/${screenshotName}.png` });
  const aWell = well(page, 1), bWell = well(page, 2);
  await aWell.hover();
  await page.mouse.wheel(0, 95);
  await page.waitForFunction(() => document.querySelector(".seat[data-seat='1'] .seat-well").scrollTop > 0);
  assert.equal(await scroll(bWell), 0);
  await bWell.hover();
  await page.mouse.wheel(0, 130);
  await page.waitForFunction(() => document.querySelector(".seat[data-seat='2'] .seat-well").scrollTop > 0);
  assert.deepEqual(await anchors(page), a, "rolling a battlefield well shifts no overview bounds");
  const otherOffset = await scroll(bWell);
  await aWell.evaluate(el => { el.scrollTop = 0; });
  // Enter the well through the public seat plate, then Tab in the DOM's native order.
  await page.locator("#table .seat[data-seat='1'] .seat-focus-btn").focus();
  for (let i = 0; i < 100; i += 1) {
    await page.keyboard.press("Tab");
    if (await card(page).evaluate(el => document.activeElement === el)) break;
  }
  assert.equal(await card(page).evaluate(el => document.activeElement === el), true, "Tab reaches the offscreen legal target");
  assert.equal(await card(page).evaluate(cardCenterInWell), true, "the keyboard scrolls only the target's well");
  assert.equal(await scroll(bWell), otherOffset);
  assert.deepEqual(await anchors(page), a);
  const ownOffset = await scroll(aWell);
  assert.ok(ownOffset > 0);
  const oldCard = await card(page).elementHandle();
  server.advance(); // incoming priority/active-seat change, not a local JS mutation
  await page.locator("#table .seat[data-seat='2'].active").waitFor();
  assert.equal(await oldCard.evaluate(el => el.isConnected), false, "fixture actually caused panel DOM replacement");
  assert.equal(await card(page).evaluate(el => document.activeElement === el), true);
  assert.equal(await scroll(aWell), ownOffset);
  assert.equal(await scroll(bWell), otherOffset);
  assert.deepEqual(await anchors(page), a);
  assert.deepEqual(server.posts, []);
  // Tab exits forward to the next control, and Shift+Tab returns to the target.
  await page.keyboard.press("Tab");
  assert.equal(await card(page).evaluate(el => document.activeElement === el), false);
  await page.keyboard.press("Shift+Tab");
  assert.equal(await card(page).evaluate(el => document.activeElement === el), true);
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelector("#stack-top .stack-top-name")?.textContent === "face down");
  assert.equal(server.posts.length, 1);
  assert.equal(server.posts[0].decision_id, "target-live");
  assert.deepEqual(server.posts[0].selected_option_ids, [TARGET]);
  assert.match(await summary(page).textContent(), /unknown/i);
  assert.equal(await summary(page).textContent().then(s => s.includes(PRIVATE)), false);
  await page.locator("#side-tab-stack").click();
  assert.equal(await stackName(page).textContent(), "face down");
  server.advance();
  await page.waitForFunction(() => document.querySelector("#stack-top .stack-top-name")?.textContent === "Stack empty");
  assert.equal(await page.locator("#stack .stack-item.top").count(), 0);
  // The committed attacker is visible while the engine asks about the next one.
  // The shipped preview takes the large life slot with recorded life alongside it.
  const projected = page.locator("#table .seat[data-seat='2'] .life.projected");
  await projected.waitFor({ timeout: 5000 });
  assert.match(await projected.getAttribute("title"), /^Projected life/);
  assert.equal(await page.locator("#table .seat[data-seat='2'] .life-current").textContent(), "now 8");
  assert.equal(await summary(page).locator(".stack-top-name").textContent(), "Stack empty");
  assert.equal(server.posts.length, 1);
  if (screenshotName && process.env.PLAY_2194_SCREENSHOTS) await page.screenshot({ path: `${process.env.PLAY_2194_SCREENSHOTS}/${screenshotName}-combat.png` });

  // Same-width height change keeps geometry docked and focuses only the deliberate Focus mode.
  await page.setViewportSize({ width, height: Math.max(720, height - 90) });
  assert.equal(await summary(page).isVisible(), true);
  assert.equal((await anchors(page)).table, 0);
  await page.locator("#table .seat[data-seat='1'] .seat-focus-btn").click();
  assert.equal(await page.locator("#table.focus-mode .seat[data-seat='1'].focused").count(), 1);
  // the enlarged seat shows all its cards too: it scrolls on its own, nothing is paged out
  assert.equal(await well(page, 1).evaluate(el => getComputedStyle(el).overflowY), "auto");
  assert.equal(await well(page, 1).locator(".paged-out").count(), 0);
  await page.keyboard.press("Escape");
  assert.equal(await well(page, 1).evaluate(el => getComputedStyle(el).overflowY), "auto");
  server.advance();
  await page.waitForFunction(() => document.querySelector("#stack-top .stack-top-name")?.textContent === "Stack not reported");
  assert.equal(await page.locator("#table .seat[data-seat='2'] .life").textContent(), "8");
  assert.equal(await page.locator("#table .seat[data-seat='2'] .life-current").count(), 0);
}

// The smallest desktop has no stack readout, but the same battlefields: each scrolls on its own.
async function compact(page, server, url) {
  await open(page, url);
  assert.equal(await summary(page).isVisible(), false);
  assert.equal(await card(page).evaluate(cardCenterInWell), false);
  assert.equal(await page.locator("#table .row-pill").count(), 0);
  server.advance();
  await page.locator("#table .seat[data-seat='2'].active").waitFor();
  await page.locator("#table .seat[data-seat='1'] .seat-focus-btn").focus();
  for (let i = 0; i < 100 && !await card(page).evaluate(el => document.activeElement === el); i += 1) await page.keyboard.press("Tab");
  assert.equal(await card(page).evaluate(cardCenterInWell), true, "the keyboard reaches and shows the offered target");
  await page.keyboard.press("Enter");
  await stackName(page).filter({ hasText: "face down" }).waitFor({ state: "attached" });
  assert.deepEqual(server.posts.map(x => x.selected_option_ids), [[TARGET]]);
}

async function fallback(page, server, url, pinnedSummary) {
  await open(page, url);
  assert.equal(await summary(page).isVisible(), pinnedSummary);
  assert.equal(await well(page, 1).evaluate(el => getComputedStyle(el).overflowY), "visible");
  assert.ok(await page.locator("#table .seat[data-seat='1'] .row-pill").count() > 0);
  // Existing narrow pager still carries the offered target and can reveal it.
  assert.equal(await card(page).evaluate(el => el.classList.contains("paged-out")), true);
  server.advance();
  await page.locator("#table .seat[data-seat='2'].active").waitFor();
  // The target stays reachable through the existing keyboard-operated pager.
  const next = well(page, 1).locator(".perm-line.others .row-pill.next");
  for (let i = 0; i < 20 && await card(page).evaluate(el => el.classList.contains("paged-out")); i += 1) {
    await next.focus();
    await page.keyboard.press("Enter");
  }
  assert.equal(await card(page).evaluate(el => el.classList.contains("paged-out")), false);
  await card(page).focus();
  await page.keyboard.press("Enter");
  await page.locator("#stack .stack-item.top .stack-item-name").filter({ hasText: "face down" }).waitFor({ state: "attached" });
  assert.equal(server.posts.length, 1);
  assert.deepEqual(server.posts[0].selected_option_ids, [TARGET]);
}

(async () => {
  const browser = await chromium.launch();
  const ok = [];
  try {
    for (const seats of [5, 6]) for (const [width, height] of [[1920, 1080], [2560, 1440], [1536, 864], [1280, 720], [2048, 1152], [1707, 960], [1100, 800], [999, 800]]) {
      const themes = width === 1920 || width === 2560 ? ["light", "dark"] : ["light"];
      for (const colorScheme of themes) {
        const name = `${seats}-seats-${width}x${height}-${colorScheme}`;
        if (only && !name.includes(only)) continue;
        const server = await start(staticDir, 0, seats, { decisions, pollMs: 180 });
        const page = await browser.newPage({ viewport: { width, height }, colorScheme, reducedMotion: "reduce" });
        try {
          const url = `http://127.0.0.1:${server.address().port}/partie.html`;
          if (width < 1001) await fallback(page, server, url, false);
          else if (width < 1200) await compact(page, server, url);
          else await exercise(page, server, url, width, height, width >= 1920 ? name : null);
          ok.push(name);
        } catch (problem) {
          throw new Error(`${name}: ${problem.stack}`);
        } finally {
          await page.close();
          server.closeAllConnections();
          server.close();
        }
      }
    }
  } finally { await browser.close(); }
  console.log(JSON.stringify({ cases: ok }));
})().catch(error => { console.log(JSON.stringify({ error: String(error) })); process.exitCode = 1; });
