"use strict";
// Test harness (node): runs ui.js with a fake DOM and prints the error cards, failure reasons, busy
// view, theme toggle and bridge status for the page language given as argv[2] ("de" or "en").
const fs = require("fs");
const path = require("path");
const lang = process.argv[2];
const staticDir = process.cwd();

class FakeNode {
  constructor(tag) { this.tagName = String(tag).toUpperCase(); this.nodeType = 1; this.className = ""; this.children = []; this.attrs = {}; this.hidden = false; this.isConnected = true; }
  append(...items) { for (const item of items) this.children.push(item); }
  replaceChildren(...items) { this.children = [...items]; }
  setAttribute(key, value) { this.attrs[key] = String(value); }
  hasAttribute(key) { return key in this.attrs; }
  removeAttribute(key) { delete this.attrs[key]; }
  addEventListener() {}
  focus() {}
  get textContent() { return this.children.map((child) => (typeof child === "string" ? child : child.nodeType === 3 ? child.text : child.textContent)).join(""); }
  set textContent(value) { this.children = [{ nodeType: 3, text: String(value) }]; }
}
const byId = new Map();
const ready = [];
const documentObj = {
  documentElement: { dataset: {}, lang },
  readyState: "loading",
  addEventListener(type, fn) { if (type === "DOMContentLoaded") ready.push(fn); },
  createElement: (tag) => new FakeNode(tag),
  createTextNode: (text) => ({ nodeType: 3, text: String(text) }),
  getElementById: (id) => byId.get(id) || null,
  querySelectorAll: () => [],
};
const intervals = [];
globalThis.setInterval = (fn) => { intervals.push(fn); return intervals.length; };
globalThis.clearInterval = () => {};
const windowObj = { matchMedia: () => ({ matches: false }) };
const storage = { getItem: () => null, setItem: () => {} };
const fetchLog = [];
const StudioUI = new Function("window", "document", "localStorage", "fetch", "location", fs.readFileSync(path.join(staticDir, "ui.js"), "utf8") + "; return StudioUI;")(
  windowObj, documentObj, storage, async (url) => { fetchLog.push(url); return { ok: true, json: async () => globalThis.__status }; }, { pathname: "/partie.html" });

function ser(node) {
  if (node === null || node === undefined) return null;
  if (typeof node === "string") return node;
  if (node.nodeType === 3) return node.text;
  return { tag: node.tagName, cls: node.className, attrs: node.attrs, kids: node.children.map(ser) };
}
const handlers = { newGame() {}, retry() {}, gamesList() {} };
const inputs = {
  unclean: { status: "failed", game_reached_engine_end: true, shutdown_disposition: "forced_kill", uncredited_winner_seats: [1, 3] },
  uncleanNone: { status: "failed", game_reached_engine_end: true, shutdown_disposition: "unacked_exit" },
  decisionTimeout: { status: "failed", failure_class: "DECISION_TIMEOUT", failure_message: "DECISION_TIMEOUT x" },
  bridgeTimeout: { status: "failed", failure_class: "BRIDGE_TIMEOUT" },
  bridgeError: { status: "failed", failure_class: "BRIDGE_ERROR", failure_message: "engine gone (diagnostics sha256:0123456789abcdef0123)" },
  validation: { status: "failed", failure_message: "Ungültiges Commander-Deck: 101 von 100 Karten" },
  validationEmpty: { status: "failed", failure_message: "100 Karten" },
  startFailed: { status: "failed", failure_class: "start_failed", failure_message: "Start fehlgeschlagen: boom" },
  startFailedServer: { status: "failed", failure_class: "start_failed", failure_message: "Der Engine-Prozess konnte vor Spielbeginn nicht gestartet werden." },
  traceback: { status: "failed", failure_message: "Traceback (most recent call last):\n  File \"/home/x.py\", line 3\nBoom" },
  network: new Error("Failed to fetch"),
  cancelledStatus: { status: "cancelled" },
  cancelledText: "abgebrochen",
  plainText: "something odd happened",
  germanText: "Diese Karte kennt das Studio nicht",
  unknownDeck: { status: "failed", failure_message: "unknown deck 7" },
  empty: {},
};
const out = { lang, cards: {}, reasons: {}, busy: {}, theme: null, bridge: null, errors: {} };
for (const [name, input] of Object.entries(inputs)) {
  for (const context of ["game", "batch", "start", "network"]) {
    const spec = StudioUI.classifyError(input, { context });
    out.cards[`${name}/${context}`] = { spec, rendered: ser(StudioUI.renderErrorCard(spec, handlers)), renderedNoHandlers: ser(StudioUI.renderErrorCard(spec)) };
  }
}
for (const text of ["", "DECISION_TIMEOUT", "BRIDGE_TIMEOUT", "TimeLimit", "BRIDGE_ERROR", "start_failed", "Start fehlgeschlagen", "100 Karten", "deck_size", "abgebrochen", "cancelled", "unbekannt", "weird reason\nsecond line", "x".repeat(120)]) {
  out.reasons[text.slice(0, 30)] = StudioUI.mapFailureReason(text);
}
const busy = StudioUI.createBusyView({ stages: [{ afterSec: 0, text: "stage zero" }] });
const before = ser(busy.el);
intervals.forEach((fn) => fn());
out.busy = { before, afterTick: ser(busy.el), compact: ser(StudioUI.createBusyView({ title: "Custom", compact: true }).el) };
out.errors = {
  validation: StudioUI.germanError({ detail: [{ loc: ["body", "seed"], type: "missing" }] }),
  english: StudioUI.englishError({ detail: [{ loc: ["body", "seed"], type: "missing" }] }),
};
byId.set("theme-toggle", new FakeNode("button"));
byId.set("shell-status", new FakeNode("button"));
byId.set("shell-pop", new FakeNode("div"));
byId.set("shell-status-text", new FakeNode("span"));
byId.set("shell-pop-bridge-text", new FakeNode("p"));
byId.set("brand", new FakeNode("header"));
async function main() {
  const statuses = {
    sealed: { bridge_qualification: { status: "ALIGNED_WITH_SEALED_EPOCH", sealed_epoch: "E1" } },
    ahead: { bridge_qualification: { status: "BRIDGE_AHEAD_OF_QUALIFICATION", reason: "bridge changed", sealed_epoch: "E1" } },
    other: { bridge_qualification: { status: "SOMETHING_ELSE" } },
    none: {},
  };
  out.bridge = {};
  out.theme = {};
  for (const [name, status] of Object.entries(statuses)) {
    globalThis.__status = status;
    StudioUI.clearSharedCache();
    byId.get("shell-status-text").children = [];
    byId.get("shell-pop-bridge-text").children = [];
    documentObj.readyState = "loading";
    ready[0]();
    await new Promise((resolve) => setTimeout(resolve, 20));
    out.bridge[name] = { chip: ser(byId.get("shell-status-text")), detail: ser(byId.get("shell-pop-bridge-text")) };
  }
  const toggle = byId.get("theme-toggle");
  out.theme = { text: toggle.textContent, title: toggle.title || toggle.attrs.title || null };
  console.log(JSON.stringify(out));
}
main();
