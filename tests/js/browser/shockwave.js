"use strict";
// Browser check of the mega-hit shockwave (#1952): the ring stays inside the seat panel it
// belongs to. usage: node shockwave.js <staticDir>   (needs playwright + chromium)
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);

async function sample(page, seat) {
  return page.evaluate((s) => {
    const canvas = document.getElementById("fx-canvas");
    const ctx = canvas.getContext("2d");
    const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    let minX = Infinity, minY = Infinity, maxX = -1, maxY = -1, lit = 0;
    for (let y = 0; y < canvas.height; y += 1) {
      for (let x = 0; x < canvas.width; x += 1) {
        if (data[(y * canvas.width + x) * 4 + 3] > 0) {
          lit += 1;
          if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y;
        }
      }
    }
    const r = document.querySelector(`[data-seat="${s}"]`).getBoundingClientRect();
    return { lit, box: lit ? [minX, minY, maxX, maxY] : null, rect: [r.left, r.top, r.right, r.bottom] };
  }, seat);
}

(async () => {
  const browser = await chromium.launch();
  const server = await start(staticDir, 0, 4);
  const url = `http://127.0.0.1:${server.address().port}/partie.html`;
  const out = {};
  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "no-preference" });
    const page = await ctx.newPage();
    await page.goto(url);
    await page.waitForSelector("#table .seat [data-object-id]", { timeout: 15000 });
    await page.waitForTimeout(700);
    out.pointerEvents = await page.evaluate(() => getComputedStyle(document.getElementById("fx-canvas")).pointerEvents);
    out.seats = [];
    for (const seat of [0, 1, 2, 3]) {
      const samples = [];
      await page.evaluate((s) => fireShockwave(s), seat);
      for (let i = 0; i < 5; i += 1) { await page.waitForTimeout(35); samples.push(await sample(page, seat)); }
      await page.waitForTimeout(150);
      const lit = samples.filter((s) => s.lit > 0);
      let worst = 0;
      for (const s of lit) worst = Math.max(worst, s.rect[0] - s.box[0], s.rect[1] - s.box[1], s.box[2] - s.rect[2], s.box[3] - s.rect[3]);
      out.seats.push({ seat, litSamples: lit.length, worstOverhangPx: Math.round(worst) });
    }
    // one-shot: after the animation the canvas is empty again
    out.afterwards = (await sample(page, 0)).lit;
    // reduced motion draws nothing
    const rm = await (await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" })).newPage();
    await rm.goto(url);
    await rm.waitForSelector("#table .seat [data-object-id]", { timeout: 15000 });
    await rm.waitForTimeout(700);
    await rm.evaluate(() => fireShockwave(1));
    await rm.waitForTimeout(80);
    out.reducedLit = (await sample(rm, 1)).lit;
  } finally {
    console.log(JSON.stringify(out));
    await browser.close(); server.closeAllConnections(); server.close();
  }
  process.exit(0);
})().catch((e) => { console.log(JSON.stringify({ error: String(e) })); process.exit(1); });
