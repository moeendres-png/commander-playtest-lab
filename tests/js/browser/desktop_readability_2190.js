"use strict";
// Measure the real PLAY page with seed 20261129 at CSS viewports, without an engine.
const { chromium } = require("playwright");
const { start } = require("./server");

const DESKTOP = [[1920, 1080], [2560, 1440]];
const NARROW = [[390, 844], [1100, 800]];

async function inspect(page, url, width, desktop) {
  await page.goto(url);
  const stackName = page.locator("#stack .stack-item.top .stack-item-name");
  await stackName.waitFor({ state: "attached" });
  // This measurement must run before scroll, focus, or Playwright locator actions.
  const layout = await page.evaluate(() => {
    const side = document.querySelector("#side");
    const decision = document.querySelector("#human-decision");
    const tabs = side.querySelector(".side-tabs");
    const pane = document.querySelector("#side-pane-stack");
    const threat = document.querySelector("#threat-panel");
    const name = document.querySelector("#stack .stack-item.top .stack-item-name");
    const sideBox = side.getBoundingClientRect();
    const nameBox = name.getBoundingClientRect();
    const within = nameBox.width > 0 && nameBox.height > 0 &&
      nameBox.left >= sideBox.left && nameBox.top >= Math.max(0, sideBox.top) &&
      nameBox.right <= Math.min(innerWidth, sideBox.left + side.clientWidth) + 1 &&
      nameBox.bottom <= Math.min(innerHeight, sideBox.top + side.clientHeight) + 1;
    const before = (a, b) => Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
    const allText = selector => [...document.querySelectorAll(selector)].map(e => e.textContent.trim());
    const sizes = selector => [...document.querySelectorAll(selector)].map(e => parseFloat(getComputedStyle(e).fontSize));
    const life = ".seat-plate .life";
    const names = ".seat-plate .seat-name";
    return {
      documentWidth: document.documentElement.scrollWidth,
      tableWidth: document.querySelector("#table").clientWidth,
      colorScheme: getComputedStyle(document.documentElement).colorScheme,
      life: allText(life),
      names: allText(names),
      lifePx: sizes(life),
      namePx: sizes(names),
      chips: [...document.querySelectorAll(".seat-plate .cmd-chip")].map(e => e.title),
      stackName: name.textContent.trim(),
      stackInInitialRail: within && side.scrollTop === 0 && scrollY === 0,
      stackTop: Math.round(nameBox.top),
      railBottom: Math.round(sideBox.top + side.clientHeight),
      sourceOrder: before(decision, tabs) && before(pane, threat),
      visualOrder: decision.getBoundingClientRect().bottom <= tabs.getBoundingClientRect().top + 1 &&
        pane.getBoundingClientRect().bottom <= threat.getBoundingClientRect().top + 1,
    };
  });

  if (!desktop) return layout;

  const offscreen = [];
  const viewport = page.viewportSize();
  for (const selector of [".seat-plate .life", ".seat-plate .seat-name", ".seat-plate .cmd-chip", "#controls .pass-element button"]) {
    for (const locator of await page.locator(selector).all()) {
      await locator.scrollIntoViewIfNeeded();
      const bounds = await locator.boundingBox();
      if (!bounds || !bounds.width || !bounds.height || bounds.x < -1 || bounds.y < -1 ||
          bounds.x + bounds.width > width + 1 || bounds.y + bounds.height > viewport.height + 1) {
        offscreen.push(await locator.textContent());
      }
    }
  }
  const passHits = [];
  for (const button of await page.locator("#controls .pass-element button").all()) {
    await button.scrollIntoViewIfNeeded();
    passHits.push(await button.evaluate(e => {
      const r = e.getBoundingClientRect();
      return e.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)) ? e.id : null;
    }));
  }
  const stackTab = page.locator("#side-tab-stack");
  const logTab = page.locator("#side-tab-log");
  await stackTab.focus();
  await page.keyboard.press("ArrowRight");
  const selectedLog = await logTab.getAttribute("aria-selected") === "true" &&
    await page.locator("#side-pane-log").isVisible() &&
    await logTab.evaluate(e => document.activeElement === e);
  await page.keyboard.press("ArrowLeft");
  const selectedStack = await stackTab.getAttribute("aria-selected") === "true" &&
    await page.locator("#side-pane-stack").isVisible() &&
    await stackTab.evaluate(e => document.activeElement === e);
  let fixedWidthResize = null;
  if (width === 1920 || width === 2560) {
    const rowMetrics = () => page.evaluate(() => {
      const row = document.querySelector(".seat:not(.own) .perm-row");
      const card = row.querySelector(".card.perm:not(.tapped)");
      return [parseFloat(getComputedStyle(card).width), row.querySelectorAll(".card.perm:not(.paged-out)").length, row.clientWidth];
    });
    const first = await rowMetrics();
    await page.setViewportSize({ width, height: 850 });
    const shorter = await rowMetrics();
    await page.setViewportSize(viewport);
    fixedWidthResize = [first, shorter, await rowMetrics()];
  }
  return { ...layout, offscreen, passHits, selectedLog, selectedStack, fixedWidthResize };
}

(async () => {
  const browser = await chromium.launch();
  const result = {};
  try {
    for (const seats of [5, 6]) {
      const server = await start(process.argv[2], 0, seats);
      const url = `http://127.0.0.1:${server.address().port}/partie.html`;
      try {
        for (const colorScheme of ["light", "dark"]) {
          for (const [width, height] of colorScheme === "light" ? [...DESKTOP, ...NARROW] : DESKTOP) {
            const page = await browser.newPage({ viewport: { width, height }, colorScheme, reducedMotion: "reduce" });
            await page.addInitScript((theme) => localStorage.setItem("studio-theme", theme), colorScheme); // the table starts dark
            try {
              result[`${seats}x${width}-${colorScheme}`] = await inspect(page, url, width, width >= 1920);
            } finally { await page.close(); }
          }
        }
      } finally {
        server.closeAllConnections();
        server.close();
      }
    }
  } finally { await browser.close(); }
  console.log(JSON.stringify(result));
})().catch(error => { console.log(JSON.stringify({ error: String(error) })); process.exitCode = 1; });
