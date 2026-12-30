"use strict";
// Real-browser check of the page "Play decks" on the real Studio server with a small card store.
// usage: node play_deck_page.js <base-url>   (server and store: tests/unit/test_studio_play_deck_page.py)
const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const [base] = process.argv.slice(2);
const PIXEL = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==", "base64");
const SIZES = [[360, 740], [390, 844], [768, 1024], [1366, 768], [1920, 1080]];

(async () => {
  const browser = await chromium.launch();
  const problems = [];
  const open = async (path, { width, height, language = "en" }) => {
    const phone = width < 1000;
    const context = await browser.newContext({ viewport: { width, height }, hasTouch: phone, isMobile: phone, reducedMotion: "reduce" });
    await context.addInitScript((lang) => localStorage.setItem("studio.workspace.language", lang), language);
    await context.route("https://cards.scryfall.io/**", (route) => route.fulfill({ contentType: "image/png", body: PIXEL }));
    const page = await context.newPage();
    page.setDefaultTimeout(10000);
    page.on("pageerror", (error) => problems.push(error.message));
    page.on("console", (message) => { if (message.type() === "error") problems.push(message.text()); });
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.pathname.startsWith("/api/") && !url.pathname.startsWith("/api/play-decks")) problems.push(`foreign route ${url.pathname}`);
    });
    await page.goto(`${base}/${path}`);
    return page;
  };
  const fits = async (page, where) => {
    const found = await page.evaluate(() => ({
      wide: document.documentElement.scrollWidth - innerWidth,
      small: innerWidth > 800 ? [] : [...document.querySelectorAll("button,select,input:not([type=file]),#pd-back")].filter((node) => {
        const box = node.getBoundingClientRect();
        return box.width && (box.height < 43.5 || box.width < 43.5) && !node.matches(".banner-name");
      }).map((node) => node.id || node.className),
    }));
    assert.ok(found.wide <= 0, `${where}: ${found.wide}px too wide`);
    assert.deepEqual(found.small, [], `${where}: small touch targets`);
  };
  const word = (page, text) => page.waitForFunction((wanted) => document.querySelector(".check-word")?.textContent === wanted, text);

  for (const [width, height] of SIZES) {
    const at = `${width}x${height}`, page = await open("spieldeck.html?return=lobby.html", { width, height });
    const deckTab = async () => { if (width < 1100) await page.click("#tab-deck"); };
    await page.waitForSelector("#saved .empty, #saved .saved-deck");
    await fits(page, `${at} start`);

    // choose a commander, add cards, fill up, play
    await page.click("#start-new");
    await page.fill("#commander-q", "chulane");
    await page.waitForFunction(() => document.querySelectorAll("#commander-grid .tile").length === 1);
    await fits(page, `${at} commander`);
    await page.click(".tile-pick");
    await page.waitForSelector("#pool-grid [data-card='Sol Ring']");
    assert.equal(await page.locator("#pool-grid [data-card='Lightning Bolt']").count(), 0, "a red card is not offered");
    await page.click("[data-card='Sol Ring'] .tile-add");
    assert.equal(await page.getAttribute("[data-card='Sol Ring'] .tile-add", "aria-pressed"), "true");
    await page.click("[data-card='Rhystic Study'] .tile-pic");
    await page.click("#card-actions .tile-add");
    await fits(page, `${at} card`);
    await page.keyboard.press("Escape");
    await deckTab();
    await word(page, "1 open");
    await page.click("#deck-basics");
    await word(page, "Ready to play");
    await fits(page, `${at} deck`);
    assert.equal(await page.locator(".row-card", { hasText: "Island" }).count(), 1, "the blue card asks for islands");
    await page.fill("#pd-name", `Druids ${at}`);

    // reloading keeps the unsaved deck
    await page.reload();
    await page.waitForFunction(() => document.querySelectorAll(".row-card").length >= 3);
    assert.equal(await page.inputValue("#pd-name"), `Druids ${at}`);
    await page.route("**/lobby.html*", (route) => route.fulfill({ contentType: "text/html", body: "<title>lobby</title>" }));
    await page.waitForSelector("#pd-use:not(:disabled)");
    await page.click("#pd-use");
    await page.waitForURL(/lobby\.html\?deck=pd-[0-9a-f]{12}$/);
    await page.context().close();
  }

  // a pasted list with everything wrong, in German
  const page = await open("spieldeck.html", { width: 390, height: 844, language: "de" });
  assert.equal(await page.locator("#start-lead-text").textContent().then((text) => text.startsWith("Bau eins")), true);
  await page.waitForSelector(".saved-deck");
  assert.equal(await page.locator(".saved-deck").count(), SIZES.length);
  await page.click("#start-import");
  await page.fill("#import-text", "1 Chulane, Teller of Tales\n1 Sol Rang\n1 <img src=x onerror=alert(1)>\n2 Rhystic Study\n1 Lightning Bolt\n94 Forest");
  await page.click("#import-go");
  await page.click(".candidate");
  await word(page, "5 Punkte offen");
  assert.equal(await page.locator("#deck-check img").count(), 0, "a line is text, never markup");
  await fits(page, "problems");
  await page.click("text=Sol Ring nehmen");
  await word(page, "4 Punkte offen");
  await page.click("text=Zeile weglassen");
  await word(page, "3 Punkte offen");
  await page.click("text=Nur eine behalten");
  await word(page, "2 Punkte offen");
  await page.locator(".problems li", { hasText: "Lightning Bolt" }).locator("button").click();
  await word(page, "1 Punkt offen");
  await page.locator(".problem-actions button").click();
  await word(page, "Spielbereit");
  assert.equal(await page.locator("#pd-use").isVisible(), false, "without a way back there is nothing to hand the deck to");
  await page.click("#pd-more"); await page.click("#menu-export");
  assert.match(await page.inputValue("#export-text"), /^Commander\n1 Chulane, Teller of Tales\n\nDeck\n94 Forest\n2 Island\n1 Plains\n1 Rhystic Study\n1 Sol Ring\n$/);
  await page.click("#export-close");
  await page.click("#pd-save");
  await page.waitForFunction(() => document.querySelector("#pd-save").disabled);

  // copy and delete
  await page.click("#pd-back");
  await page.waitForFunction((count) => document.querySelectorAll(".saved-deck").length === count, SIZES.length + 1);
  await page.locator(".saved-deck").first().locator("text=Kopieren").click();
  await page.waitForFunction((count) => document.querySelectorAll(".saved-deck").length === count, SIZES.length + 2);
  await page.locator(".saved-deck").first().locator("text=Löschen").click();
  await page.click("#ask-dialog .danger");
  await page.waitForFunction((count) => document.querySelectorAll(".saved-deck").length === count, SIZES.length + 1);
  await browser.close();
  assert.deepEqual(problems, []);
  console.log("play deck page: ok");
})().catch((error) => { console.error(error); process.exit(1); });
