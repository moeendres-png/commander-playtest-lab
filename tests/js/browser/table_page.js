"use strict";
// Real-browser check of the table page against the real Studio server on a synthetic store.
// usage: node table_page.js <base-url> <deck-id>   (server and store: tests/unit/test_studio_table_browser.py)
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const [base, deck] = process.argv.slice(2);
const ROUTE = `${base}/api/decks/${encodeURIComponent(deck)}/branches/main/`;
const HEADERS = { "x-studio": "1" };

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
  const problems = [];
  const names = async () => (await (await context.request.get(ROUTE + "spread")).json()).cards.map((c) => c.name).sort();
  const elsewhere = async (id, delta) => { const r = await context.request.post(ROUTE + "draft/card", { headers: HEADERS, data: { card_id: id, delta } }); assert.ok(r.ok(), await r.text()); };
  const wipe = async () => { const now = await (await context.request.get(ROUTE + "spread")).json(); if (now.draft_updated_at) await context.request.delete(`${ROUTE}draft?expected_updated_at=${encodeURIComponent(now.draft_updated_at)}`, { headers: HEADERS }); };
  const open = async () => {
    const page = await context.newPage();
    page.on("pageerror", (e) => problems.push(e.message));
    page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
    await page.goto(`${base}/tisch.html?deck=${encodeURIComponent(deck)}`);
    await page.waitForSelector(".mcard");
    return page;
  };
  const card = (page, name) => page.locator(`.mcard[aria-label^="${name},"]`);
  const state = (page, text) => page.waitForFunction((t) => document.getElementById("save-state").textContent === t, text);
  const toast = (page, text) => page.waitForFunction((t) => document.getElementById("toast").textContent.includes(t), text);
  const off = async (page, name) => { await card(page, name).focus(); await page.keyboard.press("Delete"); await card(page, name).waitFor({ state: "detached" }); };
  const saved = await names();
  try {
    let page = await open();
    // drag a card off the mat, take it back, save nothing
    const box = async () => card(page, "Elf 00").boundingBox();
    let from = await box();
    for (let last = null; JSON.stringify(last) !== JSON.stringify(from); from = await box()) { last = from; await page.waitForTimeout(150); } // the mat has settled
    await page.mouse.move(from.x + 30, from.y + 6); await page.mouse.down();
    await page.mouse.move(700, 300, { steps: 4 }); await page.mouse.move(1290, 640, { steps: 4 }); await page.mouse.up();
    await state(page, "Draft: 0 added, 1 taken off");
    await page.click("#undo"); await state(page, "Saved");
    assert.deepEqual(await names(), saved, "undo restores the saved list");

    // a) another window adds cards before this window's first change: undo must not delete them
    await elsewhere("card:synth:elf-05", 1);
    await off(page, "Elf 01");
    await state(page, "Draft: 1 added, 1 taken off");
    await page.click("#undo"); await state(page, "Draft: 1 added, 0 taken off");
    assert.ok((await names()).includes("Elf 05"), "a) the other window's card survives undo");

    // b) another window changes the draft after this window's change: undo is withdrawn, not applied
    await off(page, "Elf 02");
    await elsewhere("card:synth:elf-06", 1);
    await page.click("#undo"); await toast(page, "changed in another window");
    const after = await names();
    assert.ok(after.includes("Elf 05") && after.includes("Elf 06") && !after.includes("Elf 02"), "b) nothing was overwritten: " + after);
    assert.equal(await page.locator("#undo").isHidden(), true, "b) the stale undo is gone");

    // c) save and discard act on what this window shows, too
    await elsewhere("card:synth:elf-07", 1);
    await page.click("#save"); await toast(page, "changed in another window");
    assert.ok((await (await context.request.get(ROUTE + "spread")).json()).draft_updated_at, "c) nothing was saved unseen");
    await page.click("#save"); await state(page, "Saved");
    assert.ok((await names()).includes("Elf 07"));

    // focus goes on at the neighbour when the large card's button takes the card off
    await card(page, "Elf 03").click({ position: { x: 20, y: 6 } });
    await page.getByRole("button", { name: "Take off the table" }).focus();
    await page.keyboard.press("Enter");
    await state(page, "Draft: 0 added, 1 taken off");
    assert.equal(await page.evaluate(() => document.activeElement.classList.contains("mcard")), true, "focus stays on the mat");

    // d) another window writes between this page's own write and its reading back: undo is withdrawn
    const intrude = async (method, card_id, act) => {
      let injected = false;
      await page.route(/\/branches\/main\/draft/, async (r) => {
        const answer = await r.fetch();
        if (r.request().method() === method && !injected) { injected = true; await elsewhere(card_id, 1); }
        await r.fulfill({ response: answer });
      });
      await act();
      await page.waitForFunction((name) => [...document.querySelectorAll(".mcard")].some((node) => (node.getAttribute("aria-label") || node.textContent).includes(name)), card_id.replace("card:synth:elf-", "Elf "));
      await page.waitForFunction(() => document.getElementById("undo").hidden);
      assert.equal(injected, true, method);
      await page.unroute(/\/branches\/main\/draft/);
    };
    await intrude("PUT", "card:synth:elf-08", () => page.locator("#beside .mini").click());
    await intrude("POST", "card:synth:elf-09", () => off(page, "Elf 04"));
    await off(page, "Elf 05"); await off(page, "Elf 06"); await page.waitForFunction(() => !document.getElementById("undo").hidden);
    await intrude("PUT", "card:synth:elf-10", () => page.click("#undo"));
    await intrude("DELETE", "card:synth:elf-11", () => page.click("#discard"));

    // e) a planned card outside the collection can be taken off; a second click on undo is harmless
    const now = await (await context.request.get(ROUTE + "spread")).json();
    const put = await context.request.put(ROUTE + "draft", { headers: HEADERS, data: { cards: [...now.working, { card_id: "scryfall:o-public", quantity: 1, zone: "main" }], base_revision_id: now.draft_base_revision_id } });
    assert.ok(put.ok(), await put.text());
    await page.reload(); await page.waitForSelector(".mcard");
    await off(page, "Public Relic");
    assert.ok(!(await names()).includes("Public Relic"));
    await page.waitForFunction(() => !document.getElementById("undo").hidden);
    await page.evaluate(() => { const undo = document.getElementById("undo"); undo.click(); undo.click(); });
    await card(page, "Public Relic").waitFor();
    assert.doesNotMatch(await page.locator("#toast").textContent(), /undefined/);

    // the focus stays with the large card when its stack only gets smaller
    await card(page, "Wood").click({ position: { x: 20, y: 6 } });
    await page.getByRole("button", { name: "Take one off (3)" }).focus();
    await page.keyboard.press("Enter");
    await page.getByRole("button", { name: "Take one off (2)" }).waitFor();
    assert.equal(await page.evaluate(() => document.activeElement.textContent), "Take one off (2)");
    await page.getByRole("button", { name: "Add one" }).focus();
    for (const count of [3, 4]) {
      await page.keyboard.press("Enter");
      await page.getByRole("button", { name: `Take one off (${count})` }).waitFor();
      assert.equal(await page.evaluate(() => document.activeElement.textContent), "Add one", "the same key does the same again");
    }
    await page.close(); await wipe();

    // every shell control stays inside the window at awkward sizes, on the rail and on the game page
    for (const [name, width, height] of [["tisch.html", 901, 420], ["tisch.html", 960, 470], ["tisch.html", 390, 844], ["partie.html", 920, 800], ["partie.html", 1180, 800]]) {
      page = await context.newPage(); await page.setViewportSize({ width, height });
      await page.goto(`${base}/${name}`); await page.waitForSelector("#shell-status-text", { state: "attached" });
      await page.locator(".shell-status").first().click();
      const outside = await page.evaluate(() => [...document.querySelectorAll("#theme-toggle, #studio-language, .shell-status, .shell-pop")].filter((e) => { const r = e.getBoundingClientRect(); return r.width && (r.left < -1 || r.right > innerWidth + 1 || r.top < -1 || r.bottom > innerHeight + 1); }).map((e) => e.id || e.className));
      assert.deepEqual(outside, [], `${name} ${width}x${height}`);
      if (name === "partie.html") assert.ok((await page.locator("#brand").boundingBox()).height < 60, `${name} ${width}: one line`);
      await page.close();
    }
    assert.deepEqual(problems, []);
    console.log(JSON.stringify({ ok: true }));
  } finally { await browser.close(); }
})().catch((e) => { console.error(e); process.exit(1); });
