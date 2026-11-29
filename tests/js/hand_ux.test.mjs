// Refs #1897 — fixed-width hand overflow and stable portal hover.
import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const SOURCE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src/commander_lab/studio/static/hand_ux.js");
const UX = require(SOURCE);

class FakeElement {
  constructor(tagName = "div") {
    this.tagName = tagName.toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.className = "";
    this.dataset = {};
    this.attributes = new Map();
    this.listeners = new Map();
    this.style = { setProperty: (key, value) => { this.style[key] = value; } };
    this.hidden = false;
    this.disabled = false;
    this.clientWidth = 0;
    this.offsetWidth = 0;
    this.offsetHeight = 0;
    this.scrollLeft = 0;
    this.tabIndex = this.tagName === "BUTTON" ? 0 : -1;
    this.textContent = "";
    this.id = "";
    this._rect = { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 };
    const element = this;
    this.classList = {
      add(...names) { for (const name of names) if (!this.contains(name)) element.className = `${element.className} ${name}`.trim(); },
      remove(...names) { element.className = element.className.split(/\s+/).filter((name) => name && !names.includes(name)).join(" "); },
      toggle(name, force) { if (force === undefined ? !this.contains(name) : force) this.add(name); else this.remove(name); },
      contains(name) { return element.className.split(/\s+/).includes(name); }
    };
  }
  append(...children) {
    for (const child of children.flat()) {
      if (!child) continue;
      const node = typeof child === "string" ? new FakeElement("span") : child;
      if (typeof child === "string") node.textContent = child;
      if (node.parentNode) node.parentNode.children = node.parentNode.children.filter((entry) => entry !== node);
      node.parentNode = this;
      this.children.push(node);
    }
  }
  replaceChildren(...children) {
    for (const child of this.children) child.parentNode = null;
    this.children = [];
    this.append(...children);
  }
  addEventListener(type, listener) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(listener);
  }
  dispatch(type, properties = {}) {
    const event = {
      type, target: this, currentTarget: this, defaultPrevented: false, propagationStopped: false,
      preventDefault() { this.defaultPrevented = true; },
      stopPropagation() { this.propagationStopped = true; },
      stopImmediatePropagation() { this.propagationStopped = true; },
      ...properties
    };
    for (const listener of this.listeners.get(type) || []) listener(event);
    return event;
  }
  setAttribute(name, value) {
    this.attributes.set(name, String(value));
    if (name === "id") this.id = String(value);
    if (name.startsWith("data-")) this.dataset[name.slice(5).replace(/-([a-z])/g, (_, char) => char.toUpperCase())] = String(value);
  }
  removeAttribute(name) {
    this.attributes.delete(name);
    if (name.startsWith("data-")) delete this.dataset[name.slice(5).replace(/-([a-z])/g, (_, char) => char.toUpperCase())];
  }
  getBoundingClientRect() { return this._rectFn ? this._rectFn() : this._rect; }
  querySelectorAll(selector) {
    const matches = [];
    const visit = (node) => {
      for (const child of node.children) {
        if (selector === "*" || (selector.startsWith(".") && child.classList.contains(selector.slice(1)))) matches.push(child);
        visit(child);
      }
    };
    visit(this);
    return matches;
  }
  closest(selector) {
    let node = this;
    while (node) {
      for (const part of selector.split(",")) {
        const candidate = part.trim();
        if (candidate.startsWith(".") && node.classList.contains(candidate.slice(1))) return node;
        if (candidate === "[data-draggable='1']" && node.dataset.draggable === "1") return node;
        if (candidate === "[data-no-hand-drag]" && node.attributes.has("data-no-hand-drag")) return node;
      }
      node = node.parentNode;
    }
    return null;
  }
  contains(candidate) {
    for (let node = candidate; node; node = node.parentNode) if (node === this) return true;
    return false;
  }
  cloneNode(deep) {
    const clone = new FakeElement(this.tagName);
    clone.className = this.className;
    clone.dataset = { ...this.dataset };
    clone.attributes = new Map(this.attributes);
    Object.assign(clone.style, this.style);
    clone.hidden = this.hidden;
    clone.clientWidth = this.clientWidth;
    clone.offsetWidth = this.classList.contains("hand-card") ? Math.min(this.offsetWidth, 109) : this.offsetWidth;
    clone.offsetHeight = this.classList.contains("hand-card") ? Math.min(this.offsetHeight, 133) : this.offsetHeight;
    clone.textContent = this.textContent;
    clone.id = this.id;
    clone._rect = { ...this._rect };
    if (deep) for (const child of this.children) clone.append(child.cloneNode(true));
    return clone;
  }
  scrollTo({ left, behavior }) { this.scrollLeft = left; this.lastScrollBehavior = behavior; }
  setPointerCapture(pointerId) { this.capturedPointer = pointerId; }
  hasPointerCapture(pointerId) { return this.capturedPointer === pointerId; }
  releasePointerCapture() { this.capturedPointer = null; }
}

class FakeDocument {
  constructor() { this.body = new FakeElement("body"); }
  createElement(tagName) { return new FakeElement(tagName); }
  querySelectorAll(selector) { return this.body.querySelectorAll(selector); }
}

class FakeWindow {
  constructor(document) {
    this.document = document;
    this.innerWidth = 1280;
    this.innerHeight = 720;
    this.frames = [];
    this.listeners = new Map();
  }
  requestAnimationFrame(callback) { this.frames.push(callback); return this.frames.length; }
  flush() {
    for (let guard = 0; this.frames.length && guard < 100; guard += 1) this.frames.shift()();
    assert.equal(this.frames.length, 0);
  }
  addEventListener(type, listener) { this.listeners.set(type, listener); }
  dispatch(type) { if (this.listeners.has(type)) this.listeners.get(type)(); }
  matchMedia() { return { matches: false }; }
  getComputedStyle() { return { paddingLeft: "0px", paddingRight: "0px" }; }
}

function makeHand(count, trayWidth = 500) {
  const document = new FakeDocument();
  const window = new FakeWindow(document);
  const hand = new FakeElement("div");
  hand.className = "cards hand-fan fan-ultra";
  hand.clientWidth = trayWidth;
  hand._rect = { left: 100, top: 500, right: 100 + trayWidth, bottom: 680, width: trayWidth, height: 180 };
  const host = new FakeElement("div");
  const cards = [];
  for (let index = 0; index < count; index += 1) {
    const card = new FakeElement("div");
    card.className = "hand-card";
    card.dataset.objectId = `object-${index}`;
    card.dataset.cardName = `Card ${index}`;
    card.dataset.zoomName = `Card ${index}`;
    card.offsetWidth = 128;
    card.offsetHeight = 158;
    card._rectFn = () => ({ left: 100 + index * 56 - hand.scrollLeft, top: 510, right: 228 + index * 56 - hand.scrollLeft, bottom: 668, width: 128, height: 158 });
    const main = new FakeElement("button");
    main.className = "hand-card-main";
    main.dataset.zoomName = `Card ${index}`;
    card.append(main);
    hand.append(card);
    cards.push(card);
  }
  document.body.append(hand, host);
  return { document, window, hand, host, cards };
}

test("hand geometry keeps fixed cards and freezes the exposed strip at 56 px", () => {
  assert.equal(UX.HAND_MIN_STRIP_PX, 56);
  assert.equal(UX.HAND_HOVER_SCALE, 1.4);
  assert.deepEqual(UX.handDensity(0, 500, 128), {
    count: 0, density: "fan-sparse", cardWidth: 128, strip: 128, contentWidth: 0, overflow: false
  });
  const seven = UX.handDensity(7, 500, 128);
  assert.equal(seven.strip, 62);
  assert.equal(seven.contentWidth, 500);
  assert.equal(seven.overflow, false);
  const fitted = UX.handDensity(15, 1100, 128);
  assert.ok(fitted.strip > 56 && fitted.strip < 128);
  assert.equal(fitted.overflow, false);
  for (const count of [15, 25]) {
    const geometry = UX.handDensity(count, 500, 128);
    assert.equal(geometry.cardWidth, 128);
    assert.equal(geometry.strip, 56);
    assert.equal(geometry.overflow, true);
  }
  for (const width of [320, 500, 1000, 1920]) {
    for (let count = 1; count <= 30; count += 1) {
      const geometry = UX.handDensity(count, width, 128);
      assert.ok(geometry.strip >= 56 && geometry.strip <= 128);
      assert.equal(geometry.contentWidth, 128 + (count - 1) * geometry.strip);
    }
  }
  const overflow = UX.handDensity(25, 500, 128);
  assert.deepEqual(UX.handHiddenCounts(overflow, 500, 0), { left: 0, right: 16, maxScroll: 972 });
});

test("ten pointer sweeps retain one fixed portal and stable static-hitbox clones", () => {
  const { document, window, hand, host, cards } = makeHand(15);
  UX.bindHandScrolling(hand, host, cards.length, { window, document });
  UX.bindHandHover(hand, { window, document });
  const points = [10, 66, 122, 178, 234, 290, 346, 402];
  let portal = null;
  for (let sweep = 0; sweep < 10; sweep += 1) {
    const ordered = sweep % 2 ? [...points].reverse() : points;
    for (const x of ordered) {
      hand.dispatch("pointermove", { clientX: 100 + x, clientY: 530, pointerType: "mouse" });
      window.flush();
      const portals = document.querySelectorAll(".hand-hover-portal");
      assert.equal(portals.length, 1);
      if (portal) assert.equal(portals[0], portal);
      portal = portals[0];
      assert.equal(portal.hidden, false);
      assert.equal(portal.children.length, 1);
      assert.equal(portal.children[0].dataset.cardName, `Card ${Math.round((x - 10) / 56)}`);
      assert.equal(portal.children[0].dataset.objectId, undefined);
      assert.equal(portal.children[0].dataset.zoomName, undefined);
      assert.equal(portal.children[0].children[0].dataset.zoomName, undefined);
      assert.ok(parseFloat(portal.style.left) >= 8);
      assert.ok(parseFloat(portal.style.top) >= 8);
      assert.equal(cards.filter((card) => card.dataset.objectId).length, cards.length);
    }
  }
  hand.dispatch("pointermove", { clientX: 110, clientY: 530, pointerType: "mouse" });
  window.flush();
  const stableClone = portal.children[0];
  hand.dispatch("pointermove", { clientX: 111, clientY: 531, pointerType: "mouse" });
  window.flush();
  assert.equal(portal.children[0], stableClone);
  hand.dispatch("pointerleave");
  assert.equal(portal.hidden, true);
  assert.equal(portal.children.length, 0);
  hand.dispatch("focusin", { target: cards[3].children[0] });
  window.flush();
  assert.equal(portal.hidden, false);
  assert.equal(portal.children[0].dataset.cardName, "Card 3");
  hand.dispatch("focusout", { relatedTarget: null });
  assert.equal(portal.hidden, true);
});

test("portal positioning compensates for centre scaling in a small viewport", () => {
  const { document, window, hand, host, cards } = makeHand(7);
  window.innerWidth = 200;
  window.innerHeight = 300;
  UX.bindHandScrolling(hand, host, cards.length, { window, document });
  UX.bindHandHover(hand, { window, document });
  hand.dispatch("pointermove", { clientX: 110, clientY: 530, pointerType: "mouse" });
  window.flush();
  const portal = document.querySelectorAll(".hand-hover-portal")[0];
  // Visual maximum left/top = 200-179.2-8 = 12.8 and 300-221.2-8 = 70.8.
  // Centre scaling adds 25.6 px horizontally and 31.6 px vertically to the unscaled box.
  assert.equal(portal.style.left, "38px");
  assert.equal(portal.style.top, "102px");
});

test("overflow controls, wheel, keys and horizontal drag preserve ordinary clicks", () => {
  const { document, window, hand, host, cards } = makeHand(25);
  UX.bindHandScrolling(hand, host, cards.length, { window, document });
  UX.bindHandHover(hand, { window, document });
  assert.equal(hand.dataset.handStrip, "56.00");
  assert.equal(hand.dataset.handOverflow, "1");
  assert.equal(hand.tabIndex, 0);
  const controls = host.children.find((child) => child.classList.contains("hand-scroll-controls"));
  const [left, counter, right] = controls.children;
  assert.equal(controls.hidden, false);
  assert.equal(left.disabled, true);
  assert.equal(right.disabled, false);
  assert.match(counter.textContent, /16 rechts/);

  right.dispatch("click");
  assert.equal(hand.scrollLeft, 168);
  assert.equal(hand.lastScrollBehavior, "smooth");
  const wheel = hand.dispatch("wheel", { deltaX: 0, deltaY: 120 });
  assert.equal(wheel.defaultPrevented, true);
  assert.equal(hand.scrollLeft, 288);
  hand.dispatch("keydown", { key: "End" });
  assert.equal(hand.scrollLeft, 972);
  assert.equal(right.disabled, true);
  hand.dispatch("keydown", { key: "ArrowLeft" });
  assert.equal(hand.scrollLeft, 804);
  hand.dispatch("keydown", { key: "Home" });
  assert.equal(hand.scrollLeft, 0);

  hand.dispatch("pointermove", { target: hand, clientX: 110, clientY: 530, pointerType: "mouse" });
  window.flush();
  assert.equal(document.querySelectorAll(".hand-hover-portal")[0].hidden, false);
  hand.dispatch("pointerdown", { target: hand, pointerId: 7, button: 0, clientX: 400, clientY: 500 });
  const dragMove = hand.dispatch("pointermove", { target: hand, pointerId: 7, clientX: 300, clientY: 500 });
  window.flush();
  assert.equal(document.querySelectorAll(".hand-hover-portal")[0].hidden, true);
  assert.equal(dragMove.defaultPrevented, true);
  assert.equal(hand.scrollLeft, 100);
  hand.dispatch("pointerup", { pointerId: 7 });
  const suppressed = hand.dispatch("click", { target: cards[0].children[0] });
  assert.equal(suppressed.defaultPrevented, true);
  assert.equal(suppressed.propagationStopped, true);
  const ordinaryClick = hand.dispatch("click", { target: cards[0].children[0] });
  assert.equal(ordinaryClick.defaultPrevented, false);

  const vertical = hand.dispatch("pointermove", { target: hand, pointerId: 8, clientX: 400, clientY: 580 });
  assert.equal(vertical.defaultPrevented, false);
  hand.dispatch("pointerdown", { target: hand, pointerId: 8, button: 0, clientX: 400, clientY: 500 });
  hand.dispatch("pointermove", { target: hand, pointerId: 8, clientX: 400, clientY: 580 });
  assert.equal(hand.scrollLeft, 100);
  cards[0].dataset.draggable = "1";
  hand.dispatch("pointerdown", { target: cards[0], pointerId: 9, button: 0, clientX: 400, clientY: 500 });
  hand.dispatch("pointermove", { target: cards[0], pointerId: 9, clientX: 250, clientY: 500 });
  assert.equal(hand.scrollLeft, 100);

  window.matchMedia = () => ({ matches: true });
  right.dispatch("click");
  assert.equal(hand.lastScrollBehavior, "auto");
  hand.clientWidth = 1600;
  window.dispatch("resize");
  assert.equal(hand.dataset.handOverflow, "0");
  assert.equal(hand.scrollLeft, 0);
  assert.equal(controls.hidden, true);
  assert.match(hand.attributes.get("aria-description"), /Alle 25 Handkarten/);
});
