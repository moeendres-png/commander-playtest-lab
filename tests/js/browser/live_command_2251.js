"use strict";
// Native PLAY on the existing synthetic server. The published options and result sequence
// are written by this test; the browser receives no real game state or private user data.
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const { start } = require("./server");
const [staticDir] = process.argv.slice(2);
const firstPrompt = "Choose whether to draw from the Moonlit Rite";
const secondPrompt = "Choose which creature receives the next counter";
const faceDownName = "synthetic unobservable top object";
const relevantPageErrors = [];

function decisions(scen) {
  const base = scen.pending_decision;
  const ps = base.pilot_state;
  const option = (id, label) => ({ option_id: id, option_type: "choice", label });
  // Make both rail panes scrollable and make a field update without changing the table.
  const options = [option("first", "Draw from the rite"), ...Array.from({ length: 28 }, (_, i) =>
    option(`filler-${i}`, `Other offered choice ${i + 1}`))];
  const stack = [{ object_id: "hidden", face_down: true, name: faceDownName, controller_id: "unknown" }, ...ps.stack];
  const first = { ...base, decision_id: "first-window", decision_class: "choice", prompt: firstPrompt,
    legal_options: options, __reject: true, pilot_state: { ...ps, stack } };
  const advanced = { ...first, decision_id: "next-window", prompt: secondPrompt, __reject: false,
    legal_options: [option("second", "Choose the next creature")], pilot_state: { ...ps, stack: [] } };
  return [first, advanced];
}

const loc = (page, id) => page.locator(`#${id}`);
const active = l => l.evaluate(el => el === document.activeElement);
const scroll = l => l.evaluate(el => el.scrollTop);
const context = p => loc(p, "play-live-context");
const prompt = p => loc(p, "play-live-prompt");
const decision = p => loc(p, "play-jump-decision");
const stack = p => loc(p, "play-jump-stack");
const rail = p => loc(p, "side-body");

function waitForText(locator, text) {
  return locator.getByText(text, { exact: true }).waitFor();
}
function anchors(page) {
  return page.evaluate(() => ({
    pageY: scrollY, width: document.documentElement.scrollWidth,
    tableY: document.getElementById("table").scrollTop,
    wells: [...document.querySelectorAll(".seat-well")].map(el => el.scrollTop),
    pinned: [...document.querySelectorAll(".seat-plate .life, #stack-top, #play-live-command")].map(el => {
      const r = el.getBoundingClientRect();
      return [r.left, r.top, r.right, r.bottom];
    }),
  }));
}
async function withPage(browser, seats, viewport, exercise, locale = "en-US") {
  const server = await start(staticDir, 0, seats, { decisions, pollMs: 200 });
  const page = await browser.newPage({ viewport, locale, colorScheme: seats === 6 ? "dark" : "light", reducedMotion: "reduce" });
  page.on("pageerror", e => relevantPageErrors.push(String(e)));
  page.setDefaultTimeout(7500);
  try {
    await page.goto(`http://127.0.0.1:${server.address().port}/partie.html`);
    if (seats === 4) await loc(page,"human-decision").waitFor();
    else await decision(page).waitFor();
    await exercise(page, server);
  } finally {
    await page.close();
    server.closeAllConnections();
    server.close();
  }
}

async function seatDecision(page, server) {
  // Synthetic server publishes active seat 1 and asks seat 0 for an answer.
  const facts = await page.evaluate(() => {
    const seat = i => document.querySelector('#table .seat[data-seat="' + i + '"]');
    const read = () => ({
      decision: [...document.querySelectorAll('#table .seat-plate .pill')]
        .filter(el => el.textContent === "Your decision" && el.getClientRects().length)
        .map(el => el.closest(".seat").dataset.seat),
      active: [...document.querySelectorAll('#table .seat.active')].map(el => el.dataset.seat),
      ring: seat(0).classList.contains("human-turn"),
      wrong: /Your turn|It is your turn!/.test(seat(0).innerText),
    });
    const check = () => { renderPlayLiveCommand(); return read(); };
    const initial = read();
    const pending = state.pendingDecision;
    const saved = {...state};
    const suppressed = [];
    for (const patch of [
      {pendingDecisionId:"other"}, {pendingDecisionId:null, pendingDecision:{...pending,decision_id:null}},
      {pollFailures:1}, {submitting:true}, {running:false}, {interactive:false},
      {eliminatedSeats:[0]}, {humanSeats:[0,1],eliminatedSeats:[0]}, {humanSeats:[1]}, {index:0,frames:[{},{}]},
      {ff:{...state.ff,on:true}}, {pendingDecision:{...pending,seat:1}},
    ]) {
      Object.assign(state, patch);
      suppressed.push(check());
      Object.assign(state, saved);
    }
    const restored = check();
    const sample = active_player_id => {
      const current = {...pending,decision_class:"priority",
        pilot_state:{...pending.pilot_state,active_player_id}};
      state.pendingDecision = current;
      const frame = pilotStateToFrame(current);
      const own = seatPanel(frame.players[0], frame);
      return [own.classList.contains("active"),own.textContent.includes("Your decision"),
        /Your turn|It is your turn!/.test(own.textContent)];
    };
    const unknown = sample(undefined), own = sample(pending.pilot_state.players[0].player_id);
    Object.assign(state, saved);
    return {initial,suppressed,restored,unknown,own};
  });
  assert.deepEqual(facts.initial, {decision:["0"],active:["1"],ring:true,wrong:false});
  assert.deepEqual(facts.restored,facts.initial);
  assert.deepEqual(facts.unknown,[false,true,false]);
  assert.deepEqual(facts.own,[true,true,false]);
  for (const row of facts.suppressed) {
    assert.deepEqual(row.decision, []);
    assert.deepEqual(row.active, ["1"]);
    assert.equal(row.ring,false);
  }
  assert.equal(server.posts.length, 0);
}

async function nativeNavigation(page, server, viewport, label) {
  assert.match(await context(page).textContent(), /Your decision.*Seat 1/);
  assert.match(await prompt(page).textContent(), /Moonlit Rite/);
  const a = await anchors(page);
  assert.equal(a.width, viewport.width);
  assert.ok(a.pinned.length >= 7);
  for (const [left, top, right, bottom] of a.pinned) {
    assert.ok(left >= 0 && top >= 0 && right <= viewport.width + 1 && bottom <= viewport.height + 1);
  }
  await loc(page, "side-tab-log").click();
  assert.equal(await loc(page, "side-pane-log").isVisible(), true);
  await rail(page).evaluate(el => { el.scrollTop = el.scrollHeight; });
  assert.ok(await scroll(rail(page)) > 0);
  assert.deepEqual(await anchors(page), a, "reading the log does not move the pinned UI");
  if (process.env.PLAY_2251_SCREENSHOTS) await page.screenshot({ path: `${process.env.PLAY_2251_SCREENSHOTS}/${label}.png` });

  await decision(page).focus();
  await page.keyboard.press("Space");
  assert.equal(await active(loc(page, "human-decision")), true);
  assert.ok(await scroll(rail(page)) < 3, "jump returns the existing panel to view");
  assert.deepEqual(await anchors(page), a, "decision jump does not move the table or page");
  await page.keyboard.press("Space");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  assert.equal(await page.evaluate(() => document.activeElement.closest("#human-decision")?.id), "human-decision");

  await stack(page).focus();
  await page.keyboard.press("Enter");
  assert.equal(await active(loc(page, "side-tab-stack")), true);
  assert.equal(await loc(page, "side-tab-stack").getAttribute("aria-selected"), "true");
  assert.equal(await loc(page, "side-pane-log").isVisible(), false);
  assert.equal(await page.locator("#stack .stack-item.top .stack-item-name").textContent(), "face down");
  assert.equal(await page.locator("#stack-top .stack-top-name").textContent(), "face down");
  assert.equal(await page.getByText(faceDownName, { exact: false }).count(), 0);
  assert.deepEqual(await anchors(page), a, "stack jump is contained to the sidebar");
  assert.deepEqual(server.posts, [], "navigation and keys on a passive destination never answer the engine");
}

async function staleAndDisconnected(page, server) {
  let release = () => {};
  const gate = new Promise(resolve => { release = resolve; });
  await page.route("**/decision", async route => {
    const response = await route.fetch();
    assert.equal(response.status(), 422);
    server.advance();
    await gate;
    await route.fulfill({ response });
  });

  await decision(page).click();
  await loc(page, "human-decision").getByRole("button", { name: "Draw from the rite", exact: true }).click();
  try {
    await waitForText(loc(page, "play-live-command"), "Sending your answer…");
    assert.equal(await decision(page).isVisible(), false);
    assert.equal(await prompt(page).isVisible(), false);
  } finally { release(); }

  await prompt(page).filter({ hasText: /next counter/ }).waitFor();
  assert.equal(await loc(page, "stack-top").locator(".stack-top-name").textContent(), "Stack empty");
  assert.equal(await decision(page).isVisible(), true);
  assert.equal(await stack(page).isVisible(), false);
  assert.match(await loc(page, "toast").textContent(), /engine did not accept/i);
  assert.deepEqual(server.posts, [
    { decision_id: "first-window", selected_option_ids: ["first"], ordering: [], start: 0 },
  ]);

  // The new question after the stale 422 is navigable, and keys on the
  // passive panel destination still send nothing.
  await decision(page).focus();
  await page.keyboard.press("Space");
  assert.equal(await active(loc(page, "human-decision")), true);
  await page.keyboard.press("Space");
  await page.keyboard.press("Enter");
  assert.equal(server.posts.length, 1, "keys after the stale 422 never answer the new question");

  // A single failed poll (below the connection-lost banner threshold)
  // already retires the question as possibly stale, then recovers.
  await decision(page).focus();
  let failuresLeft = 1;
  const failOnce = route => failuresLeft-- > 0
    && new URL(route.request().url()).searchParams.has("since")
    ? route.fulfill({ status: 503, body: "Synthetic one failed poll" })
    : route.continue();
  await page.route("**/api/play/**", failOnce);
  await context(page).filter({ hasText: "Connection interrupted · last received frame" }).waitFor();
  assert.equal(await decision(page).isVisible(), false, "first failed poll hides the stale jump");
  assert.equal(await prompt(page).isVisible(), false, "first failed poll hides the stale prompt");
  assert.equal(await active(context(page)), true, "focus retires to the stale-frame status");
  await page.keyboard.press("Enter");
  await page.keyboard.press("Space");
  assert.equal(server.posts.length, 1, "keys on the interrupted status do not act");
  await decision(page).waitFor();
  assert.match(await prompt(page).textContent(), /next counter/, "recovery restores the current question");
  await page.unroute("**/api/play/**", failOnce);

  await decision(page).focus();
  let disconnect = true;
  await page.route("**/api/play/**", route => disconnect && new URL(route.request().url()).searchParams.has("since")
    ? route.fulfill({ status: 503, body: "Synthetic disconnected" })
    : route.continue());
  await context(page).filter({ hasText: "Connection lost · last received frame" }).waitFor();
  assert.equal(await active(context(page)), true, "retire the stale focused button to the visible status");
  assert.equal(await decision(page).isVisible(), false);
  assert.equal(await prompt(page).isVisible(), false);
  await page.keyboard.press("Enter");
  assert.equal(server.posts.length, 1, "Enter on status after a stale decision does not act");
  disconnect = false;
  await loc(page, "conn-status").getByRole("button", { name: "Reconnect", exact: true }).click();
  await decision(page).waitFor();
  assert.match(await prompt(page).textContent(), /next counter/);
  await decision(page).focus();
  await page.setViewportSize({ width: 1100, height: 800 });
  assert.equal(await loc(page, "play-live-command").isVisible(), false);
  assert.equal(await loc(page, "human-decision").isVisible(), true);
  assert.equal(await active(loc(page, "human-decision")), true,
    "narrow resize retires jump focus to the visible decision panel, not <body>");
  await page.keyboard.press("Space");
  await page.keyboard.press("Enter");
  assert.equal(server.posts.length, 1, "keys after the narrow resize do not act");
  await page.setViewportSize({ width: 1920, height: 1080 });
  await decision(page).waitFor();
  await decision(page).focus();
  await page.route("**/api/play/**", route => new URL(route.request().url()).searchParams.has("since")
    ? route.fulfill({ status: 404, body: "Synthetic deleted game" })
    : route.continue());
  await loc(page, "toast").filter({ hasText: "The game no longer exists (deleted)." }).waitFor();
  assert.equal(await loc(page, "play-live-command").isVisible(), false, "do not show a live question after deletion");
  assert.equal(await active(loc(page, "game-menu-btn")), true,
    "deletion retires jump focus to the menu with the game list, not <body>");
  assert.equal(server.posts.length, 1, "deletion sends no answer");
}

(async () => {
  const browser = await chromium.launch(process.env.PLAY_2251_CHROMIUM ? { executablePath: process.env.PLAY_2251_CHROMIUM } : {});
  const cases = [];
  try {
    for (const seats of [4, 6]) {
      for (const locale of ["en-US", "de-DE"]) {
        await withPage(browser, seats, {width:1920,height:1080}, seatDecision, locale);
      }
    }
    for (const seats of [5, 6]) {
      for (const [width, height] of [[1920, 1080], [2560, 1440]]) {
        const label = `${seats}-${width}x${height}`;
        await withPage(browser, seats, { width, height }, (page, server) => nativeNavigation(page, server, { width, height }, label));
        cases.push(label);
      }
    }
    await withPage(browser, 6, { width: 1920, height: 1080 }, staleAndDisconnected);
    cases.push("6-stale-disconnect-narrow");
    assert.deepEqual(relevantPageErrors, []);
  } finally { await browser.close(); }
  console.log(JSON.stringify({ cases }));
})().catch(error => { console.log(JSON.stringify({ error: String(error.stack) })); process.exitCode = 1; });
