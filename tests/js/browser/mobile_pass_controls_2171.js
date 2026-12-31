"use strict";
// Native PLAY using only the seeded synthetic public browser fixture (#2171).
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir, directWidth, directSeats] = process.argv.slice(2);
const onlyWidth = directWidth || process.env.PLAY_2171_WIDTH;
const onlySeats = directSeats || process.env.PLAY_2171_SEATS;
const passIDs = ["pass-once", "pass-continue", "pass-to-my-turn"];
const viewports = [[390, 844], [999, 800], [1000, 800], [1001, 800], [1100, 800], [1440, 900]];

function decisions(scen) {
  const critical = {
    ...scen.pending_decision,
    legal_options: [
      ...scen.pending_decision.legal_options,
      {
        option_id: "opt-respond",
        option_type: "cast_spell",
        label: "Cast Burnout Bolt",
        metadata: { ability_type: "spell", source_object_id: "hand-1" },
      },
    ],
  };
  const safe = { ...scen.pending_decision, decision_id: "uncontested-priority",
    pilot_state: { ...scen.pending_decision.pilot_state, phase: "precombat_main", step: "precombat_main", stack: [] },
    legal_options: [{ option_id: "offered-pass", option_type: "pass_priority", label: "Pass priority" }] };
  return [critical, safe, { ...safe, decision_id: "after-pass" }];
}

const focusId = page => page.evaluate(() => document.activeElement?.id);
async function hitPoint(button) {
  await button.scrollIntoViewIfNeeded();
  return button.evaluate(el => {
    const rect = el.getBoundingClientRect();
    const x = rect.x + rect.width / 2, y = rect.y + rect.height / 2;
    const hit = document.elementFromPoint(x, y);
    const blocker = hit?.closest("#board-bar") ? "#board-bar" : hit?.id || hit?.tagName || null;
    return { x, y, target: hit && el.contains(hit) ? el.id : blocker, scroll: scrollY };
  });
}

async function exercise(page, server, seats, width) {
  // the pass action of the open question: one big button, and no second bar that says the same
  const bar = page.locator("#decision-bar");
  const boardPass = bar.locator("button.decision-primary-btn");
  await boardPass.waitFor();
  assert.equal(await page.locator("#board-bar").isVisible(), false);
  const barText = await bar.textContent();
  // the protection against a hasty pass is a setting of the menu
  await page.locator("#game-menu-btn").click();
  assert.equal(await page.locator("#hold-confirm-toggle").isChecked(), true);
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("#game-menu").isVisible(), false);
  await page.locator("#pass-once").focus();
  for (const [index, id] of passIDs.entries()) {
    if (index) await page.keyboard.press("Tab");
    assert.equal(await focusId(page), id, "native forward Tab keeps all three controls in source order");
  }
  await page.keyboard.press("Shift+Tab");
  assert.equal(await focusId(page), "pass-continue");

  if (width <= 1000) {
    // Scroll as a player would: only the table moves, hand and actions stay where they are.
    const middle = await page.locator("#game").boundingBox();
    await page.mouse.move(middle.x + middle.width - 6, middle.y + middle.height - 6);
    await page.mouse.wheel(0, 120);
    await page.waitForFunction(() => document.getElementById("game").scrollTop > 0);
  }
  if (width === 390 && process.env.PLAY_2171_SCREENS) {
    await page.screenshot({ type: "jpeg", quality: 72,
      path: `${process.env.PLAY_2171_SCREENS}/${seats}-seats-390.jpg` });
  }

  assert.equal((await hitPoint(boardPass)).target, await boardPass.evaluate(el => el.id),
    "preserve an unobstructed center on the primary action");

  await page.evaluate(() => {
    window.passInputs = [];
    document.addEventListener("pointerdown", event => {
      const button = event.target.closest("#pass-element button");
      if (button) window.passInputs.push([event.pointerType, button.id]);
    }, true);
  });
  const expectedInputs = [];
  for (const id of passIDs) {
    const button = page.locator(`#${id}`);
    const center = await hitPoint(button);
    assert.equal(center.target, id, `${id} at ${seats} seats and ${width}px must not be covered`);
    await page.mouse.click(center.x, center.y);
    assert.equal(await page.evaluate(() => window.scrollY), center.scroll, "pointer click must not jump the page");
    expectedInputs.push(["mouse", id]);
    if (width === 390) {
      await page.touchscreen.tap(center.x, center.y);
      assert.equal(await page.evaluate(() => window.scrollY), center.scroll, "touch tap must not jump the page");
      expectedInputs.push(["touch", id]);
    }
  }
  assert.deepEqual(await page.evaluate(() => window.passInputs), expectedInputs);
  assert.deepEqual(server.posts, [], "the existing critical-window hold still blocks plain clicks");
  assert.match(await page.locator("#toast").textContent(), /Critical moment/);
  assert.equal((await hitPoint(boardPass)).target, await boardPass.evaluate(el => el.id),
    "the message leaves the button it names free");
  assert.equal(await bar.textContent(), barText);
  const layout = await page.evaluate(() => {
    const rect = id => document.getElementById(id).getBoundingClientRect();
    const controls = rect("controls"), primary = rect("decision-bar"), group = rect("pass-element");
    return { docWidth: document.documentElement.scrollWidth, controlsHeight: Math.round(controls.height),
      groupFits: group.bottom <= controls.bottom + 1, nonOverlapping: primary.bottom <= group.top + 1,
      inWindow: scrollY === 0 && group.bottom <= innerHeight + 1 };
  });
  assert.equal(layout.docWidth, width);
  assert.equal(layout.groupFits && layout.nonOverlapping, true);
  assert.equal(layout.inWindow, true, "hand and actions are always on the screen");

  if (width === 390) {
    server.advance();
    await page.waitForFunction(() => state.pendingDecision?.decision_id === "uncontested-priority");
    const pass = page.locator("#pass-once");
    const ack = page.waitForResponse(r => r.url().endsWith("/decision") && r.request().method() === "POST");
    if (seats === 5) {
      const center = await hitPoint(pass);
      assert.equal(center.target, "pass-once");
      await page.mouse.click(center.x, center.y);
    } else {
      await pass.focus();
      await page.keyboard.press("Enter");
    }
    await ack;
    assert.deepEqual(server.posts.map(x => [x.decision_id, x.selected_option_ids]),
      [["uncontested-priority", ["offered-pass"]]], "a deliberate action sends only the engine's offer");
  }
  return { seats, width, ...layout, pointer: passIDs.length, touch: width === 390 ? passIDs.length : 0,
    tab: passIDs.length, deliberatePasses: server.posts.length };
}

(async () => {
  const cases = [];
  for (const seats of [5, 6]) {
    if (onlySeats && +onlySeats !== seats) continue;
    for (const [width, height] of viewports) {
      if (onlyWidth && +onlyWidth !== width) continue;
      const browser = await chromium.launch();
      const server = await start(staticDir, 0, seats, { decisions, pollMs: 180 });
      try {
        const page = await browser.newPage({ viewport: { width, height }, reducedMotion: "reduce", hasTouch: true });
        page.setDefaultTimeout(7500);
        await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
        cases.push(await exercise(page, server, seats, width));
      } catch (error) {
        throw new Error(`${seats} seats, ${width}px: ${error.stack}`);
      } finally {
        await browser.close();
        server.closeAllConnections();
        server.close();
      }
    }
  }
  console.log(JSON.stringify({ cases }));
})().catch(err => { console.log(JSON.stringify({ error: String(err.stack) })); process.exitCode = 1; });
