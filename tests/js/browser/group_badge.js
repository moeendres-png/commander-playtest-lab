"use strict";
// Browser check of the group badge grammar (#1938): a click on a group tile of 12 identical tokens
// reaches the engine only through option ids the engine offered, one decision at a time.
// usage: node group_badge.js <staticDir>   (needs playwright + chromium)
// Prints one JSON line; exits 0 after printing.
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);

const OWN = "11111111-aaaa-4bbb-8ccc-000000000000";

// the 12 ready Spirit Tokens of seat 0 in the synthetic game (one group of x12)
function readyTokens(scen) {
  return scen.pending_decision.pilot_state.players[0].battlefield
    .filter((c) => c.name === "Spirit Token" && !c.tapped && c.power === 1 && !c.damage && !c.counters)
    .map((c) => c.object_id);
}

// the engine asks about one token at a time: attack seat 2, seat 3 or seat 4, or do not attack
function attackerDecision(scen, ids, index) {
  const id = ids[index];
  const options = [2, 3, 4].map((seatNo) => ({
    option_id: `atk-${id}-s${seatNo}`, option_type: "declare_attacker",
    label: `Spirit Token attacks Full Game Seat ${seatNo}`,
    metadata: { object_id: id, defender_id: `op-${seatNo - 1}`, name: "Spirit Token" },
  }));
  options.push({ option_id: `hold-${id}`, option_type: "hold_attacker", label: "Spirit Token does not attack", metadata: { object_id: id, name: "Spirit Token" } });
  return {
    actor_id: OWN, context: {}, decision_class: "declare_attacker", decision_id: `atk-dec-${index}`,
    legal_options: options, maximum_selections: 1, minimum_selections: 1, prompt: "Declare attackers", seat: 0,
    pilot_state: scen.pending_decision.pilot_state,
  };
}

// a staged prompt that asks for up to three targets among the 12 identical tokens
function targetDecision(scen, ids) {
  return {
    actor_id: OWN, context: {}, decision_class: "choose_object", decision_id: "tgt-dec-0",
    legal_options: ids.map((id) => ({ option_id: id, option_type: "choose_object", label: `Choose Spirit Token ${id}`, metadata: { object_id: id, zone: "BATTLEFIELD", name: "Spirit Token" } })),
    maximum_selections: 3, minimum_selections: 0, prompt: "Choose up to three target creatures", seat: 0,
    pilot_state: scen.pending_decision.pilot_state,
  };
}

async function open(browser, server) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
  await page.waitForSelector("#table .seat", { timeout: 15000 });
  await page.waitForTimeout(700);
  // the focus view shows every tile of seat 1 (the paged row would hide part of the board)
  await page.locator('#table .seat[data-seat="0"] .seat-focus-btn').click();
  await page.waitForTimeout(300);
  return page;
}

// Playwright scrolls a target into view before it clicks; the page closes an open menu on a table
// scroll, so the scroll is done and settled first.
async function settle(locator) {
  await locator.scrollIntoViewIfNeeded();
  await locator.page().waitForTimeout(250);
}

const groupTile = (page) => page.locator('#table .seat[data-seat="0"] .perm[data-member-ids]').filter({ has: page.locator(".badge.count", { hasText: "×12" }) });

(async () => {
  const browser = await chromium.launch();
  const out = {};
  let ids = [];
  try {
    // ---- 1) declare attackers: right-click the x12 group, "Attack with exactly 3 of 12", seat 3
    const server = await start(staticDir, 0, 4, { decisions: (scen) => { ids = readyTokens(scen); return ids.map((_, i) => attackerDecision(scen, ids, i)); } });
    const page = await open(browser, server);
    const tile = groupTile(page);
    out.groupTiles = await tile.count();
    out.memberIds = (await tile.first().getAttribute("data-member-ids")).split(",").length;
    out.groupHasObjectId = await tile.first().evaluate((el) => el.hasAttribute("data-object-id"));
    out.tileIsButton = await tile.first().evaluate((el) => el.tagName === "BUTTON");
    await settle(tile.first());
    await tile.first().locator(".badge.badge-all").click({ button: "right" });
    await page.waitForSelector("#board-menu:not([hidden]) button");
    out.menuItems = await page.locator("#board-menu button").count();
    out.menuNote = await page.locator("#board-menu .board-menu-note").count();
    await page.locator("#board-menu button", { hasText: /^Attack with exactly 3 of 12$/ }).click();
    await page.waitForSelector("#board-menu:not([hidden]) button");
    out.defenderItems = await page.locator("#board-menu button").allTextContents();
    await page.locator("#board-menu button", { hasText: /Seat 3$/ }).click();
    const deadline = Date.now() + 8000;
    while (server.posts.length < 3 && Date.now() < deadline) await page.waitForTimeout(50);
    await page.waitForTimeout(800); // a fourth answer would show up here
    out.posts = server.posts.map((p) => ({ decision_id: p.decision_id, selected: p.selected_option_ids }));
    out.planAfter = await page.evaluate(() => state.attackPlan);
    out.pendingAfter = await page.evaluate(() => state.pendingDecision && state.pendingDecision.decision_id);
    out.ids = ids.slice(0, 4);
    server.closeAllConnections(); server.close();
    await page.context().close();

    // ---- 2) staged multi-target prompt: the group fans out by itself, nothing is sent
    const server2 = await start(staticDir, 0, 4, { decisions: (scen) => { ids = readyTokens(scen); return [targetDecision(scen, ids)]; } });
    const page2 = await open(browser, server2);
    out.fanTiles = await page2.locator('#table .seat[data-seat="0"] .perm.fan-member[data-object-id]').count();
    out.fanCollapse = await page2.locator("#table .fan-collapse").count();
    await page2.locator("#table .fan-collapse").click();
    await page2.waitForTimeout(200);
    const tile2 = groupTile(page2);
    out.collapsedGroups = await tile2.count();
    out.focusAfterCollapse = await page2.evaluate(() => (document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.groupKey || null : null));
    await tile2.first().locator(".badge.badge-all").click();
    await page2.waitForTimeout(200);
    out.selectedByBadge = await page2.evaluate(() => state.selectedOptions.slice());
    await settle(tile2.first());
    await tile2.first().locator(".badge.badge-all").click({ button: "right" });
    await page2.waitForSelector("#board-menu:not([hidden]) button");
    out.selectMenu = await page2.locator("#board-menu button, #board-menu .board-menu-note").allTextContents();
    await page2.locator("#board-menu button", { hasText: /^Select exactly 2 copies$/ }).click();
    await page2.waitForTimeout(200);
    out.selectedExactTwo = await page2.evaluate(() => state.selectedOptions.slice());
    // keyboard: the focused group tile opens the same menu with G
    await page2.waitForTimeout(300);
    await tile2.first().focus();
    await page2.waitForTimeout(300); // the focus scroll (if any) settles before the key
    await page2.keyboard.press("g");
    await page2.waitForTimeout(200);
    out.keyboardMenu = await page2.evaluate(() => !document.getElementById("board-menu").hidden);
    out.postsStaged = server2.posts.length;
    server2.closeAllConnections(); server2.close();
    await page2.context().close();

    // ---- 3) the engine refuses the first answer of the plan (422): the plan ends, nothing more is sent
    // ---- 4) the engine accepts but the same decision stays pending: one send per decision only
    for (const [name, flag] of [["rejected", "__reject"], ["stalled", "__stall"]]) {
      const srv = await start(staticDir, 0, 4, { decisions: (scen) => { ids = readyTokens(scen); return ids.map((_, i) => Object.assign(attackerDecision(scen, ids, i), i === 0 ? { [flag]: true } : {})); } });
      const pg = await open(browser, srv);
      const t = groupTile(pg);
      await settle(t.first());
      await t.first().locator(".badge.badge-all").click({ button: "right" });
      await pg.waitForSelector("#board-menu:not([hidden]) button");
      await pg.locator("#board-menu button", { hasText: /^Attack with exactly 3 of 12$/ }).click();
      await pg.waitForSelector("#board-menu:not([hidden]) button");
      await pg.locator("#board-menu button", { hasText: /Seat 3$/ }).click();
      await pg.waitForTimeout(2000);
      out[name] = {
        posts: srv.posts.length,
        plan: await pg.evaluate(() => (state.attackPlan ? { remaining: state.attackPlan.remaining, answered: state.attackPlan.answered } : null)),
        toast: await pg.evaluate(() => (document.getElementById("toast") || {}).textContent || ""),
      };
      srv.closeAllConnections(); srv.close();
      await pg.context().close();
    }
  } finally {
    console.log(JSON.stringify(out));
    await browser.close();
  }
  process.exit(0);
})().catch((e) => { console.log(JSON.stringify({ error: String(e) })); process.exit(1); });
