"use strict";
// Browser check of the passing torch (#1947, MP-22): it is geometry-free (the same rects with and
// without it, also when the active seat moves), never switches the view by itself, uses no animation,
// keeps the casting spotlight, and leaves the controls row (#where) untouched. The compass sits in
// the phase bar. usage: node torch.js <staticDir>   (needs playwright + chromium)
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);

const rects = () => {
  const r = (el) => { if (!el) return "none"; const b = el.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map((v) => Math.round(v * 10) / 10).join(","); };
  const where = document.getElementById("where");
  const dock = document.getElementById("hand-dock");
  return JSON.stringify({
    seats: [...document.querySelectorAll("#table .seat")].map(r), plates: [...document.querySelectorAll("#table .seat-plate")].map(r),
    table: r(document.getElementById("table")), controls: r(document.getElementById("controls")), phaseBar: r(document.getElementById("phase-bar")),
    where: [r(where), where.scrollWidth, where.clientWidth, where.textContent], dock: dock ? Math.round(dock.getBoundingClientRect().height) : null,
  });
};
const stripTorch = () => { for (const e of document.querySelectorAll("#table .seat")) e.classList.remove("torch-active", "torch-next"); for (const c of document.querySelectorAll("#phase-bar .torch-compass")) c.remove(); };

(async () => {
  const browser = await chromium.launch();
  const out = {};
  try {
    for (const [seats, width] of [[4, 1440], [6, 1440], [6, 1280]]) {
      const server = await start(staticDir, 0, seats);
      const page = await (await browser.newContext({ viewport: { width, height: 900 } })).newPage();
      await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
      await page.waitForSelector("#table .seat");
      await page.waitForTimeout(800);
      const r = {};
      r.active = await page.evaluate(() => [...document.querySelectorAll("#table .seat.torch-active")].map((e) => e.dataset.seat));
      r.next = await page.evaluate(() => [...document.querySelectorAll("#table .seat.torch-next")].map((e) => e.dataset.seat));
      r.compass = await page.evaluate(() => { const c = document.querySelectorAll("#phase-bar svg.torch-compass"); const e = c[0]; return { inPhaseBar: c.length, inControls: document.querySelectorAll("#controls svg, #controls #layout-arc").length, texts: e ? e.querySelectorAll("text").length : null, title: e ? e.querySelector("title").textContent : null, role: e ? e.getAttribute("role") : null, nodes: e ? e.querySelectorAll(".torch-node").length : 0 }; });
      r.nextTitle = await page.evaluate(() => { const n = document.querySelector("#table .seat.torch-next .seat-name"); return n ? n.getAttribute("title") : null; });
      // geometry: identical with the torch (classes + compass) and with it stripped; #where not shrunk
      const withTorch = await page.evaluate(rects);
      await page.evaluate(stripTorch);
      const withoutTorch = await page.evaluate(rects);
      r.geometryIdentical = withTorch === withoutTorch;
      r.where = JSON.parse(withTorch).where;
      r.dock = JSON.parse(withTorch).dock;
      r.controlsHasNoTorchElement = await page.evaluate(() => !document.getElementById("torch-slot") && !document.getElementById("layout-arc"));
      // no keyframe animation, nothing loops, nothing promoted
      r.keyframeAnimations = await page.evaluate(() => document.getAnimations().filter((a) => typeof CSSAnimation !== "undefined" && a instanceof CSSAnimation).length);
      r.infinite = await page.evaluate(() => document.getAnimations().filter((a) => a.effect && a.effect.getTiming().iterations === Infinity).length);
      r.willChange = await page.evaluate(() => [...document.querySelectorAll("#table .seat, #table .seat *, #phase-bar svg, #phase-bar svg *")].filter((e) => getComputedStyle(e).willChange !== "auto").length);
      // the active seat moves (an AI turn passes): the ring moves, no rect changes, no view switch, and
      // the casting spotlight of that seat keeps its shadow
      await page.evaluate(() => { renderView(); });
      const rectsBefore = await page.evaluate(rects);
      const moved = await page.evaluate(() => {
        state.pendingDecision.pilot_state.active_player_id = "op-2"; renderView();
        const seat2 = document.querySelector('#table .seat[data-seat="2"]');
        const shadowWith = getComputedStyle(seat2).boxShadow; const classes = seat2.className;
        const active = [...document.querySelectorAll("#table .seat.torch-active")].map((e) => e.dataset.seat);
        seat2.classList.remove("torch-active", "torch-next");
        const shadowWithout = getComputedStyle(seat2).boxShadow;
        return { focus: document.getElementById("table").classList.contains("focus-mode"), active, modeBarHidden: document.getElementById("table-mode-bar").hidden, castingKept: classes.includes("casting-spotlight") && shadowWith === shadowWithout };
      });
      await page.evaluate(() => { state.pendingDecision.pilot_state.active_player_id = "op-2"; renderView(); });
      const rectsAfter = await page.evaluate(rects);
      // MP-17 (#1942): the table contracts on an ELIMINATION only. A lost flag turns a seat into a
      // plaque (and the last two survivors into the final duel); a mere change of the active seat after
      // it moves nothing.
      const stepLoss = async (seatNo) => {
        await page.evaluate((n) => { const ps = state.pendingDecision.pilot_state; ps.active_player_id = "op-1"; renderView(); const p = ps.players.find((q) => q.seat === n); p.has_lost = true; p.life = -3; renderView(); }, seatNo);
        return page.evaluate(rects);
      };
      const lossState = () => page.evaluate(() => ({ cls: document.getElementById("table").className, plaques: document.querySelectorAll("#table .seat.plaque").length, banner: [...document.querySelectorAll("#table-mode-bar .finale-banner")].length, focus: document.getElementById("table").classList.contains("focus-mode") }));
      const alive = await page.evaluate(() => state.pendingDecision.pilot_state.players.filter((p) => !p.has_lost && p.seat >= 2).map((p) => p.seat));
      const beforeLoss = await page.evaluate(rects);
      r.beforeLoss = await lossState();
      // a decision is open (the live tail): the applied layout stays frozen, so a loss does not move the table
      // until the next non-live render releases it (state.appliedTable is what renderView froze last)
      await page.evaluate(() => { state.appliedTable = StudioBoardUX.tableContractionModel(pilotStateToFrame(state.pendingDecision).players); });
      const frozenRects = await stepLoss(alive[0]);
      r.frozenWhileDecisionOpen = frozenRects === beforeLoss && JSON.stringify(await lossState()) === JSON.stringify(r.beforeLoss);
      await page.evaluate(() => { state.appliedTable = null; renderView(); });
      const afterFirstLoss = await page.evaluate(rects);
      r.firstLoss = await lossState();
      r.lossChangedGeometry = beforeLoss !== afterFirstLoss;
      await page.evaluate(() => { state.pendingDecision.pilot_state.active_player_id = "op-0"; renderView(); });
      r.activeChangeAfterLossIdentical = JSON.parse(await page.evaluate(rects)).seats.join("|") === JSON.parse(afterFirstLoss).seats.join("|");
      for (const seatNo of alive.slice(1)) await stepLoss(seatNo);
      r.duel = await lossState();
      const duelRects = await page.evaluate(rects);
      await page.evaluate(() => { state.pendingDecision.pilot_state.active_player_id = "op-1"; renderView(); });
      r.activeChangeInDuelIdentical = JSON.stringify(JSON.parse(await page.evaluate(rects)).seats) === JSON.stringify(JSON.parse(duelRects).seats);
      r.moved = moved;
      r.movedRectsIdentical = rectsBefore === rectsAfter;
      out[`seats${seats}w${width}`] = r;
      server.closeAllConnections(); server.close(); await page.context().close();
    }
  } finally {
    console.log(JSON.stringify(out));
    await browser.close();
  }
  process.exit(0);
})().catch((e) => { console.log(JSON.stringify({ error: String(e) })); process.exit(1); });
