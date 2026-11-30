"use strict";
// Browser check of the passing torch (#1947, MP-22): it is geometry-free (the same rects with and
// without it), never switches the view by itself, uses no animation, and the arc layout is a manual,
// default-off toggle. usage: node torch.js <staticDir>   (needs playwright + chromium)
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);

const rects = () => {
  const r = (el) => { const b = el.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map((v) => Math.round(v * 10) / 10).join(","); };
  const out = { seats: [...document.querySelectorAll("#table .seat")].map(r), plates: [...document.querySelectorAll("#table .seat-plate")].map(r), table: r(document.getElementById("table")), controls: r(document.getElementById("controls")) };
  const dock = document.getElementById("hand-dock"); out.dock = dock ? Math.round(dock.getBoundingClientRect().height) : null;
  return JSON.stringify(out);
};

(async () => {
  const browser = await chromium.launch();
  const out = {};
  try {
    for (const seats of [4, 6]) {
      const server = await start(staticDir, 0, seats);
      const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
      await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
      await page.waitForSelector("#table .seat");
      await page.waitForTimeout(800);
      const r = {};
      r.active = await page.evaluate(() => [...document.querySelectorAll("#table .seat.torch-active")].map((e) => e.dataset.seat));
      r.next = await page.evaluate(() => [...document.querySelectorAll("#table .seat.torch-next")].map((e) => e.dataset.seat));
      r.compassNodes = await page.evaluate(() => document.querySelectorAll("#torch-slot .torch-node").length);
      r.compassLabel = await page.evaluate(() => { const c = document.querySelector("#torch-slot svg"); return c ? c.getAttribute("aria-label") : null; });
      r.nextTitle = await page.evaluate(() => { const n = document.querySelector("#table .seat.torch-next .seat-name"); return n ? n.getAttribute("title") : null; });
      // geometry: identical rects with the torch (classes + compass) and with it stripped
      const withTorch = await page.evaluate(rects);
      await page.evaluate(() => { for (const e of document.querySelectorAll("#table .seat")) e.classList.remove("torch-active", "torch-next"); document.getElementById("torch-slot").replaceChildren(); });
      const withoutTorch = await page.evaluate(rects);
      r.geometryIdentical = withTorch === withoutTorch;
      r.dock = JSON.parse(withTorch).dock;
      // no keyframe animation, nothing loops (a seat's border colour keeps the page's existing short
      // transition, as for .seat.active), nothing is promoted
      r.keyframeAnimations = await page.evaluate(() => document.getAnimations().filter((a) => typeof CSSAnimation !== "undefined" && a instanceof CSSAnimation).length);
      r.infinite = await page.evaluate(() => document.getAnimations().filter((a) => a.effect && a.effect.getTiming().iterations === Infinity).length);
      r.willChange = await page.evaluate(() => [...document.querySelectorAll("#table .seat, #table .seat *, #torch-slot, #torch-slot *")].filter((e) => getComputedStyle(e).willChange !== "auto").length);
      // the active seat moves (an AI turn passes): the view never switches by itself
      const moved = await page.evaluate(() => { const ps = state.pendingDecision.pilot_state; ps.active_player_id = "op-2"; renderView(); return { focus: document.getElementById("table").classList.contains("focus-mode"), arc: document.getElementById("table").classList.contains("arc-mode"), active: [...document.querySelectorAll("#table .seat.torch-active")].map((e) => e.dataset.seat), modeBarHidden: document.getElementById("table-mode-bar").hidden }; });
      r.moved = moved;
      // the arc layout: off by default, manual toggle, Escape leaves it
      r.arcDefault = await page.evaluate(() => ({ pressed: document.getElementById("layout-arc").getAttribute("aria-pressed"), arc: document.getElementById("table").classList.contains("arc-mode") }));
      await page.locator("#layout-arc").click();
      await page.waitForTimeout(300);
      r.arcOn = await page.evaluate(() => ({ pressed: document.getElementById("layout-arc").getAttribute("aria-pressed"), arc: document.getElementById("table").classList.contains("arc-mode"), bays: document.querySelectorAll("#table .seat.arc-bay").length, selfs: document.querySelectorAll("#table .seat.arc-self").length, wings: document.querySelectorAll("#table .seat.arc-wing").length }));
      await page.keyboard.press("Escape");
      await page.waitForTimeout(300);
      r.arcAfterEscape = await page.evaluate(() => document.getElementById("table").classList.contains("arc-mode"));
      out[`seats${seats}`] = r;
      server.closeAllConnections(); server.close(); await page.context().close();
    }
  } finally {
    console.log(JSON.stringify(out));
    await browser.close();
  }
  process.exit(0);
})().catch((e) => { console.log(JSON.stringify({ error: String(e) })); process.exit(1); });
