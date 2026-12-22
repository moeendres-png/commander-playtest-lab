"use strict";
// A phone on its side is too low for a fixed frame: the page scrolls, and the table and every choice of
// the open question can be reached and touched. Synthetic decision, no game is played.
// usage: node phone_landscape.js <staticDir>
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);

const decisions = (scen) => [{
  ...scen.pending_decision, decision_id: "yes-no", decision_class: "yes_no", prompt: "Pay 2 life?",
  legal_options: [{ option_id: "yes", option_type: "yes", label: "Yes" }, { option_id: "no", option_type: "no", label: "No" }],
}];

(async () => {
  const browser = await chromium.launch();
  const cases = [];
  try {
    for (const [width, height] of [[844, 390], [740, 360], [667, 375], [932, 430]]) {
      const server = await start(staticDir, 0, 4, { decisions });
      const page = await browser.newPage({ viewport: { width, height }, reducedMotion: "reduce", hasTouch: true });
      page.setDefaultTimeout(7500);
      await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
      await page.locator("#table .seat").first().waitFor();
      assert.ok((await page.locator("#table").boundingBox()).height > 200, `${width}x${height}: the table has a height`);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), "no sideways scrolling");
      const choices = page.locator("#human-decision button:visible");
      assert.ok(await choices.count() >= 2, "both answers are offered");
      for (const choice of await choices.all()) {
        await choice.evaluate((el) => el.scrollIntoView({ block: "center" }));
        assert.equal(await choice.evaluate((el) => { const r = el.getBoundingClientRect(); return el.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }), true,
          `${width}x${height}: ${await choice.textContent()} can be touched`);
      }
      cases.push(`${width}x${height}`);
      await page.close(); server.closeAllConnections(); server.close();
    }
  } finally { await browser.close(); }
  console.log(JSON.stringify({ cases }));
  process.exit(0);
})().catch((error) => { console.log(JSON.stringify({ error: String(error.stack) })); process.exit(1); });
