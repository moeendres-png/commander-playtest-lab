"use strict";
// Browser check of the motion layer (#1937): a clickable board card keeps its final hit box while
// its art animates. usage: node motion_hitbox.js <staticDir>   (needs playwright + chromium)
// Prints one JSON line; exits 0 after printing.
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);

async function openPage(browser, url, opts = {}) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: opts.reduced ? "reduce" : "no-preference" });
  const page = await ctx.newPage();
  if (opts.abort) await page.route(opts.abort, (r) => r.abort());
  await page.goto(url);
  await page.waitForSelector("#table .seat [data-object-id]", { timeout: 15000 });
  await page.waitForTimeout(700);
  return page;
}

(async () => {
  const browser = await chromium.launch();
  const server = await start(staticDir, 0, 4);
  const url = `http://127.0.0.1:${server.address().port}/partie.html`;
  const out = {};
  try {
    const page = await openPage(browser, url);
    const setup = await page.evaluate(() => {
      window.__clicks = [];
      document.addEventListener("click", (e) => { const t = e.target.closest && e.target.closest("[data-object-id]"); window.__clicks.push(t ? t.dataset.objectId : "other:" + e.target.tagName); }, true);
      window.__orig = JSON.parse(JSON.stringify(state.pendingDecision.pilot_state));
      window.__mut = JSON.parse(JSON.stringify(window.__orig));
      for (const p of window.__mut.players) p.battlefield.reverse();
      window.__apply = (ps) => { state.pendingDecision.pilot_state = JSON.parse(JSON.stringify(ps)); renderView(); };
      const centres = () => { const m = {}; for (const el of document.querySelectorAll("#table [data-object-id]")) { const r = el.getBoundingClientRect(); if (!r.width || !r.height) continue; m[el.dataset.objectId] = { x: r.left + r.width / 2, y: r.top + r.height / 2 }; } return m; };
      StudioMotion.setSpeedId("instant"); window.__apply(window.__mut); const fin = centres();
      window.__apply(window.__orig); const orig = centres(); StudioMotion.setSpeedId("1x");
      return { fin, orig };
    });
    const moved = Object.keys(setup.fin).filter((id) => setup.orig[id] && Math.hypot(setup.fin[id].x - setup.orig[id].x, setup.fin[id].y - setup.orig[id].y) > 30);
    out.movedTiles = moved.length;
    // five picks from different seats' rows, far apart so the clicks do not share a tile
    const pick = [];
    for (const id of moved) { if (pick.every((p) => Math.hypot(setup.fin[p].x - setup.fin[id].x, setup.fin[p].y - setup.fin[id].y) > 60)) pick.push(id); if (pick.length === 5) break; }
    out.picks = pick.length;
    // 1) five fast clicks inside 500 ms during the flight: every one reaches its tile
    await page.evaluate(() => { window.__clicks = []; window.__apply(window.__mut); });
    out.animatingAtStart = await page.evaluate(() => StudioMotion.activeCount());
    const t0 = Date.now();
    for (const id of pick) { await page.mouse.click(setup.fin[id].x, setup.fin[id].y); await page.waitForTimeout(60); }
    out.fiveClicksMs = Date.now() - t0;
    const clicks = await page.evaluate(() => window.__clicks.slice());
    out.fiveReceived = pick.filter((id, i) => clicks[i] === id).length;
    // 2) the hit box is at its final place for the whole flight: sample the card rect mid-flight
    await page.evaluate(() => { StudioMotion.setSpeedId("instant"); window.__apply(window.__orig); StudioMotion.setSpeedId("1x"); window.__clicks = []; window.__apply(window.__mut); });
    await page.waitForTimeout(40);
    out.cardOffsetMidFlight = await page.evaluate((fin) => { let worst = 0; for (const el of document.querySelectorAll("#table [data-object-id]")) { const r = el.getBoundingClientRect(); const f = fin[el.dataset.objectId]; if (f) worst = Math.max(worst, Math.hypot(r.left + r.width / 2 - f.x, r.top + r.height / 2 - f.y)); } return Math.round(worst); }, setup.fin);
    out.animatedTargetsAreCards = await page.evaluate(() => document.getAnimations().filter((a) => a.effect.target.hasAttribute("data-object-id") && a.effect.target.closest("#table") && a.effect.getKeyframes()[0].transform !== undefined).length);
    out.flightAnimations = await page.evaluate(() => document.getAnimations().length);
    // 3) one click on the last tile 700 ms later (after the 200 ms move) still lands
    await page.waitForTimeout(700);
    const last = pick[pick.length - 1];
    await page.mouse.click(setup.fin[last].x, setup.fin[last].y);
    out.lateClickLanded = (await page.evaluate(() => window.__clicks.slice())).includes(last);
    // 4) first render / game switch: nothing is faded or animated
    await page.evaluate(() => { StudioMotion.setSpeedId("1x"); StudioMotion.finishAll(); $("table").replaceChildren(); window.__apply(window.__orig); });
    out.firstRender = await page.evaluate(() => ({ animations: document.getAnimations().length, faded: [...document.querySelectorAll("#table [data-object-id]")].filter((e) => Number(getComputedStyle(e).opacity) < 0.99).length }));
    // 5) drag still works while a move is running
    await page.evaluate(() => {
      // the engine offers a land play from the hand: that hand card becomes draggable
      state.pendingDecision.legal_options.push({ option_id: "opt-land", option_type: "play_land", label: "Play Mossy Glade", source_object_id: "hand-5", metadata: { zone: "HAND" } });
      StudioMotion.setSpeedId("instant"); window.__apply(window.__orig); StudioMotion.setSpeedId("1x"); window.__apply(window.__mut);
    });
    const drag = await page.evaluate(() => { const el = [...document.querySelectorAll("#table [data-draggable], #hand [data-draggable]")][0]; if (!el) return null; const r = el.getBoundingClientRect(); let px = r.left + r.width / 2, py = r.top + r.height / 2;
      const ok = (x, y) => { const t = document.elementFromPoint(x, y); return t && t.closest("[data-draggable]") === el && !t.closest(".hand-zoom-btn, .seat-focus-btn"); };
      for (const f of [0.5, 0.35, 0.65, 0.25, 0.8]) { if (ok(r.left + r.width * f, r.top + r.height * 0.6)) { px = r.left + r.width * f; py = r.top + r.height * 0.6; break; } }
      return { hand: Boolean(el.closest("#hand")), id: el.dataset.objectId, x: px, y: py, hit: ok(px, py), anims: document.getAnimations().length }; });
    if (drag) {
      await page.mouse.move(drag.x, drag.y); await page.mouse.down(); await page.mouse.move(drag.x + 60, drag.y - 60, { steps: 6 });
      out.drag = { inHand: drag.hand, startedWhileAnimating: drag.anims > 0, pointHit: drag.hit, active: await page.evaluate(() => Boolean(state.drag)), source: await page.evaluate(() => (state.drag && state.drag.sourceEl && state.drag.sourceEl.dataset.objectId) || null) };
      await page.mouse.up();
    } else out.drag = "no-draggable-tile";
    // 6) watchdog: paused animations are cleaned up after the TTL
    await page.evaluate(() => { StudioMotion.setSpeedId("instant"); window.__apply(window.__orig); StudioMotion.setSpeedId("1x"); window.__apply(window.__mut); document.getAnimations().forEach((a) => a.pause()); });
    await page.waitForTimeout(2700);
    out.watchdog = await page.evaluate(() => ({ active: StudioMotion.activeCount(), promoted: StudioMotion.promotedCount(), running: document.getAnimations().filter((a) => a.playState !== "finished").length, strayWillChange: [...document.querySelectorAll("#table *")].filter((e) => e.style.willChange).length }));
    // 7) reduced motion: moves do not animate
    const rm = await openPage(browser, url, { reduced: true });
    out.reduced = await rm.evaluate(() => { window.__o = JSON.parse(JSON.stringify(state.pendingDecision.pilot_state)); const m = JSON.parse(JSON.stringify(window.__o)); for (const p of m.players) p.battlefield.reverse(); state.pendingDecision.pilot_state = m; renderView(); return { moveAnimations: document.getAnimations().filter((a) => (a.effect.getKeyframes()[0] || {}).transform !== undefined).length }; });
    // 8) motion.js missing: the board still renders and says so
    const miss = await openPage(browser, url, { abort: "**/motion.js" });
    out.missing = await miss.evaluate(() => ({ tiles: document.querySelectorAll("#table [data-object-id]").length, selectDisabled: document.querySelector("#motion-speed").disabled, toast: document.getElementById("toast") ? document.getElementById("toast").textContent : "" }));
  } finally {
    console.log(JSON.stringify(out));
    await browser.close(); server.closeAllConnections(); server.close();
  }
  process.exit(0);
})().catch((e) => { console.log(JSON.stringify({ error: String(e) })); process.exit(1); });
