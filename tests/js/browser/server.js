"use strict";
// Static server for one Studio static dir + synthetic API for the PLAY page. No engine, no network.
const http = require("http");
const fs = require("fs");
const path = require("path");
const { build } = require("./scenario");

const MIME = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml", ".json": "application/json", ".png": "image/png" };

function svgCard(name, colour, type) {
  const esc = (s) => s.replace(/[<>&"]/g, "");
  const words = esc(name).slice(0, 38);
  return `<svg xmlns="http://www.w3.org/2000/svg" width="146" height="204" viewBox="0 0 146 204"><rect width="146" height="204" rx="9" fill="#14171d"/><rect x="5" y="5" width="136" height="194" rx="6" fill="${colour}"/><rect x="11" y="11" width="124" height="20" rx="3" fill="#0b0d12" opacity=".78"/><text x="16" y="26" font-family="sans-serif" font-size="11" font-weight="700" fill="#fff">${words.slice(0, 22)}</text><rect x="11" y="36" width="124" height="88" rx="3" fill="#0b0d12" opacity=".35"/><rect x="11" y="130" width="124" height="16" rx="3" fill="#0b0d12" opacity=".7"/><text x="16" y="142" font-family="sans-serif" font-size="9" fill="#fff">${esc(type || "").slice(0, 30)}</text><rect x="11" y="150" width="124" height="38" rx="3" fill="#f4efe3" opacity=".88"/></svg>`;
}

// script (optional): { decisions(scen) -> [pending decision, ...] }. The server then serves the
// decisions in order, moves to the next one on every POST to /decision, and records each posted
// answer in server.posts, so a test can assert exactly what the page sent and in which order.
// The mock decides nothing: it only replays the engine-shaped decisions the test wrote (a decision
// may carry __reject or __stall to play a refused or an ignored answer).
// Tests can also inject the next published state without simulating a human answer via advance().
function start(staticDir, port, seatCount, script) {
  const scen = build(seatCount, 20261129);
  const gid = `synthetic-${seatCount}`;
  const queue = script && typeof script.decisions === "function" ? script.decisions(scen) : null;
  let at = 0;
  const posts = [];
  const pendingNow = () => (queue ? (queue[at] || scen.pending_decision) : scen.pending_decision);
  const page = () => ({
    game_id: gid, interactive: true, running: true, revision: 1 + at, header: scen.header,
    data_class: "PLAYED_GAME", cohort: "PLAYED_GAME", played_seats: [0], table_size: seatCount,
    human_seats: [0], decision_timeout_seconds: 0, ai_delay_ms: 0, can_concede: true, conceded_seats: [], eliminated_seats: [],
    concede_pending_decision: false, pending_decision: pendingNow(), frames: [], start: 0, total: 0,
    hands_revealed: false, forced_passes_answered_by_engine: 0, result: null,
  });
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, "http://x");
    const send = (code, body, type) => { res.writeHead(code, { "content-type": type || "application/json", "cache-control": "no-store" }); res.end(body); };
    if (url.pathname === "/api/games" && req.method === "GET") {
      return send(200, JSON.stringify([{ game_id: gid, header: scen.header, running: true, frames: 0, cohort: "PLAYED_GAME", played_seats: [0], table_size: seatCount, result: null }]));
    }
    if (queue && req.method === "POST" && /^\/api\/play\/[^/]+\/decision$/.test(url.pathname)) {
      let body = ""; req.on("data", (c) => { body += c; });
      req.on("end", () => {
        posts.push(JSON.parse(body || "{}"));
        const cur = queue[at];
        // a decision flagged __reject refuses its first answer with 422 (the engine moved on)
        if (cur && cur.__reject) { cur.__reject = false; return send(422, JSON.stringify({ error: "stale" })); }
        // a decision flagged __stall accepts the answer (200) but stays the pending decision
        if (!(cur && cur.__stall)) at += 1;
        send(200, "{}");
      });
      return;
    }
    if (url.pathname.startsWith("/api/play/") || url.pathname.startsWith("/api/games/")) {
      if (url.searchParams.has("since")) { setTimeout(() => { try { send(200, JSON.stringify(page())); } catch (e) { /* closed */ } }, script?.pollMs ?? 25000); return; }
      return send(200, JSON.stringify(page()));
    }
    if (url.pathname === "/api/public-cards" && req.method === "POST") {
      let body = ""; req.on("data", (c) => { body += c; });
      req.on("end", () => {
        const names = (JSON.parse(body || "{}").names) || [];
        const out = {};
        for (const n of names) if (scen.catalogue[n]) out[n] = { type_line: scen.catalogue[n].type_line, mana_cost: "", oracle_text: "" };
        send(200, JSON.stringify(out));
      });
      return;
    }
    if (url.pathname === "/img-name") {
      const n = url.searchParams.get("name") || "";
      const c = scen.catalogue[n];
      if (!c) return send(404, "no");
      return send(200, svgCard(n, c.colour, c.type_line), "image/svg+xml");
    }
    if (url.pathname.startsWith("/api/")) return send(200, "{}");
    let rel = url.pathname === "/" ? "/partie.html" : url.pathname;
    const file = path.join(staticDir, rel);
    if (!file.startsWith(staticDir) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) return send(404, "nf", "text/plain");
    send(200, fs.readFileSync(file), MIME[path.extname(file)] || "application/octet-stream");
  });
  server.posts = posts;
  server.advance = () => { if (queue && at < queue.length - 1) at += 1; };
  return new Promise((resolve) => server.listen(port, "127.0.0.1", () => resolve(server)));
}
module.exports = { start };
