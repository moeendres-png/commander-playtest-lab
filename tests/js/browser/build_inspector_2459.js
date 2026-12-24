"use strict";
// Real-browser acceptance of the BUILD workbench and card inspector (#2459) against the real Studio
// server on a synthetic store (invented card names, no private data). Usage:
//   node build_inspector_2459.js <base-url> [<screenshot-dir>]
// The server and the store come from tests/unit/test_studio_build_inspector_browser_2459.py.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const [base, shotDir] = process.argv.slice(2);
const URL_ = base.replace(/\/$/, "") + "/index.html?commander=" + encodeURIComponent("Cmd A");
const SIZES = [[2560, 1440], [1440, 900], [390, 844]];
const results = [];

async function open(browser, width, height, extra = {}) {
  const context = await browser.newContext({ viewport: { width, height }, ...extra });
  const page = await context.newPage();
  const problems = [];
  page.on("console", m => { if (m.type() === "error") problems.push("console: " + m.text()); });
  page.on("pageerror", e => problems.push("pageerror: " + e.message));
  await page.goto(URL_);
  await page.waitForSelector("#pool-body .tile .tile-name");
  await page.waitForFunction(() => document.querySelectorAll("#pool-body .tile").length > 10);
  await page.waitForFunction(() => document.getElementById("counter")?.textContent === "1 / 100");
  await page.waitForFunction(() => /^(Draft saved|saved)/.test(document.getElementById("save-state")?.textContent ?? ""));
  return { context, page, problems };
}

const box = (page, selector) => page.locator(selector).first().boundingBox();
const inspectorText = page => page.evaluate(() => {
  const dialog = document.getElementById("build-inspector-dialog");
  const root = dialog.open ? dialog : document.getElementById("build-inspector");
  return root.textContent.replace(/\s+/g, " ");
});

async function run(browser, [width, height]) {
  const name = `${width}x${height}`;
  const { context, page, problems } = await open(browser, width, height);
  const wide = width > 1180;
  const first = page.locator("#pool-body .tile .tile-name").first();
  const cardName = (await first.textContent()).trim();

  // 1. Layout: no sideways scroll; at desktop widths pool, deck and inspector sit side by side.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  assert.equal(overflow, 0, name + ": no horizontal overflow");
  if (wide) {
    const [pool, deck, side] = await Promise.all(["#pool", "#deck", "#build-inspector"].map(s => box(page, s)));
    assert.ok(pool && deck && side, name + ": three panes are laid out");
    assert.ok(pool.x < deck.x && deck.x < side.x, name + ": pool, deck, inspector run left to right");
    assert.ok(pool.x + pool.width <= deck.x + 1 && deck.x + deck.width <= side.x + 1, name + ": panes do not overlap");
    assert.ok(side.x + side.width <= width + 1, name + ": inspector stays inside the window");
    assert.ok(pool.width >= 320, name + ": pool keeps a usable width (" + Math.round(pool.width) + ")");
  } else {
    assert.equal(await page.locator("#build-inspector").isHidden(), true, name + ": no docked inspector on a narrow window");
  }

  const selectSize = await page.evaluate(() => parseFloat(getComputedStyle(document.getElementById("deck-select")).fontSize));
  assert.ok(selectSize >= 10, name + ": the chosen deck is readable (" + selectSize + "px)");
  assert.equal(await page.locator("#sort").inputValue(), "rating_h:-1", name + ": the pool starts with the best rated cards");

  // 2. Selecting a card opens the inspector without changing the deck.
  const before = await page.locator("#counter").textContent();
  await first.focus();
  await page.keyboard.press("Enter");
  if (wide) {
    await page.waitForFunction(() => document.activeElement?.id === "inspector-heading");
  } else {
    await page.waitForSelector("#build-inspector-dialog[open]");
    assert.equal(await page.evaluate(() => document.activeElement?.textContent), "Close", name + ": focus moves to Close");
    const dialog = await box(page, "#build-inspector-dialog");
    assert.ok(dialog.x >= 0 && dialog.x + dialog.width <= width + 1 && dialog.y >= 0 && dialog.y + dialog.height <= height + 1,
      name + ": dialog fits the viewport");
  }
  assert.match(await inspectorText(page), new RegExp(cardName));
  assert.equal(await page.locator("#counter").textContent(), before, name + ": inspecting never edits the deck");
  const focusStyle = await page.evaluate(() => {
    const target = document.activeElement;
    return target ? getComputedStyle(target).outlineStyle : "none";
  });
  if (!wide) assert.notEqual(focusStyle, "none", name + ": the focused control shows an outline");

  // 3. Add and remove go through the normal deck guards.
  const root = wide ? "#build-inspector" : "#build-inspector-dialog";
  const plus = page.locator(root + " button", { hasText: "Add to deck" });
  const minus = page.locator(root + " button", { hasText: /^Remove$/ });
  assert.equal(await minus.isDisabled(), true, name + ": Remove is disabled with no copy");
  await plus.click();
  await page.waitForFunction(() => /1 in deck/.test((document.getElementById("build-inspector-dialog").open
    ? document.getElementById("build-inspector-dialog") : document.getElementById("build-inspector")).textContent));
  assert.equal(await page.locator("#counter").textContent(), "2 / 100", name + ": counter follows the deck");
  assert.equal(await plus.isDisabled(), true, name + ": a singleton card cannot be added twice");
  await minus.click();
  await page.waitForFunction(() => /0 in deck/.test((document.getElementById("build-inspector-dialog").open
    ? document.getElementById("build-inspector-dialog") : document.getElementById("build-inspector")).textContent));
  assert.equal(await page.locator("#counter").textContent(), before, name + ": counter back to start");

  if (shotDir) {
    fs.mkdirSync(shotDir, { recursive: true });
    await page.screenshot({ path: path.join(shotDir, `build-${name}.png`) });
  }

  // 4. Closing returns focus to the control that opened the card (dialog) or keeps it docked.
  if (!wide) {
    await page.evaluate(() => document.getElementById("build-inspector-dialog").close());
    await page.waitForFunction(() => !document.getElementById("build-inspector-dialog").open);
    // The dialog's close event is queued after `open` turns false, so wait for the restore.
    await page.waitForFunction(() => /tile-name|inspector-name/.test(document.activeElement?.className ?? ""), null, { timeout: 3000 })
      .catch(async () => assert.fail(name + ": focus did not return to a card control, got "
        + await page.evaluate(() => document.activeElement?.className)));
  }

  // 5. A narrow window can scroll to the deck without a sideways bar after the interaction.
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), 0,
    name + ": still no horizontal overflow");
  // The draft is saved on a debounce; the next size shares this deck, so let the last PUT land.
  await page.waitForFunction(() => /^(Draft saved|saved)/.test(document.getElementById("save-state")?.textContent ?? ""),
    null, { timeout: 15000 });
  assert.deepEqual(problems, [], name + ": no console or page errors");
  await context.close();
  results.push(name + " PASS");
}

async function reducedMotion(browser) {
  const { context, page, problems } = await open(browser, 1440, 900, { reducedMotion: "reduce" });
  const motion = await page.evaluate(() => {
    const out = [];
    for (const selector of ["#build-inspector", "#build-inspector button", "#build-inspector-dialog"]) {
      const node = document.querySelector(selector);
      if (!node) continue;
      const style = getComputedStyle(node);
      out.push([selector, style.transitionDuration, style.animationName]);
    }
    return out;
  });
  assert.equal(motion.length, 3, "all three inspector nodes exist");
  for (const [selector, transition, animation] of motion) {
    // The Studio's reduced-motion rule sets 0.00001s rather than 0s: effectively no transition.
    const longest = Math.max(0, ...transition.split(",").map(part => parseFloat(part) || 0));
    assert.ok(longest <= 0.001, selector + " transition " + transition);
    assert.ok(animation === "none" || animation === "", selector + " animation " + animation);
  }
  assert.deepEqual(problems, []);
  await context.close();
  results.push("reduced-motion PASS");
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const size of SIZES) await run(browser, size);
    await reducedMotion(browser);
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify({ ok: true, results }));
})().catch(error => { console.error(error); process.exit(1); });
