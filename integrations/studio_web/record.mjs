// Opens the pages of a running Studio and writes down which read requests they send, so that
// ``scripts/build_studio_web.py`` can prepare exactly these answers.
// Call: node record.mjs http://127.0.0.1:8765 out.json page.html [page.html ...]

import { createRequire } from "node:module";
import { writeFileSync } from "node:fs";

const { chromium } = createRequire(import.meta.url)("playwright");
const [base, out, ...pages] = process.argv.slice(2);
const found = new Map();
const browser = await chromium.launch();
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  context.on("request", (request) => {
    const url = new URL(request.url());
    if (url.origin !== base || !/^\/(api|img|img-name)(\/|$)/.test(url.pathname)) return;
    const body = request.postData() || "";
    found.set(`${request.method()} ${url.pathname}${url.search}\n${body}`, { method: request.method(), target: url.pathname + url.search, body });
  });
  for (const page of pages) {
    const tab = await context.newPage();
    await tab.goto(`${base}/${page}`);
    await tab.waitForLoadState("networkidle", { timeout: 120000 });
    await tab.close();
  }
} finally { await browser.close(); }
writeFileSync(out, JSON.stringify([...found.values()], null, 1));
console.log(`${found.size} Anfragen von ${pages.length} Seiten`);
