"use strict";
// Render the seeded live table with its pass controls, damage chips and stack.
const { chromium } = require("playwright");
const { start } = require("./server");

async function measure(page, server, viewport) {
  await page.setViewportSize(viewport);
  await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
  await page.locator("#table .seat .life").first().waitFor();
  const documentWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  const names = page.locator(".seat-plate .seat-name");
  const lives = page.locator(".seat-plate .life");
  const chips = page.locator(".seat-plate .cmd-chip");
  const top = page.locator(".stack-item.top .stack-item-name");
  const passControls = page.locator("#controls .pass-element button:visible");
  const unreachable = [];
  for (const selector of [names, lives, chips, top, passControls]) {
    for (const item of await selector.all()) {
      await item.scrollIntoViewIfNeeded();
      const bounds = await item.boundingBox();
      if (!bounds || !bounds.width || !bounds.height || bounds.x < -1 || bounds.y < -1 ||
          bounds.x + bounds.width > viewport.width + 1 || bounds.y + bounds.height > viewport.height + 1) {
        unreachable.push(await item.textContent());
      }
    }
  }
  const passHitTargets = [];
  if (viewport.width === 1100) {
    for (const button of await passControls.all()) {
      await button.scrollIntoViewIfNeeded();
      passHitTargets.push(await button.evaluate(element => {
        const bounds = element.getBoundingClientRect();
        const hit = document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2);
        return element.contains(hit) ? element.id : null;
      }));
    }
  }
  await page.locator("#pass-continue").focus();
  await page.keyboard.press("Tab");
  return {
    documentWidth, unreachable, passHitTargets, names: await names.allTextContents(), lives: await lives.allTextContents(),
    chips: await chips.evaluateAll(nodes => nodes.map(n => n.title)), top: await top.textContent(),
    nextControl: await page.evaluate(() => document.activeElement.id),
  };
}

(async () => {
  const browser = await chromium.launch();
  const result = {};
  try {
    for (const seats of [5, 6]) {
      const server = await start(process.argv[2], 0, seats);
      const page = await browser.newPage({ reducedMotion: "reduce" });
      try {
        for (const [width, height] of [[390, 844], [1100, 800], [1440, 900]]) {
          result[`${seats}x${width}`] = await measure(page, server, { width, height });
        }
      } finally {
        await page.close();
        server.closeAllConnections();
        server.close();
      }
    }
  } finally { await browser.close(); }
  console.log(JSON.stringify(result));
})().catch(error => { console.log(JSON.stringify({ error: String(error) })); process.exitCode = 1; });
