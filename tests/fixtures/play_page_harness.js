"use strict";
// Small DOM and server stand-in that lets node run the PLAY page script (partie.js) as written.
// A test sets `routes(path, method, body)` before start() and then drives the page's own functions.
// Events bubble to the parents and to `document`, so outside-click handlers behave as in a browser.

const elements = new Map();
const documentListeners = new Map();
const posts = [];
let routes = () => ({});

function matchesCompound(el, compound) {
  const parts = compound.match(/^[a-z]+|#[\w-]+|\.[\w-]+|\[[^\]]+\]|:not\([^)]*\)|:[\w-]+/gi) || [];
  return parts.every((part) => {
    if (part[0] === "#") return el.id === part.slice(1);
    if (part[0] === ".") return el.className.split(/\s+/).includes(part.slice(1));
    if (part[0] === "[") {
      const [, name, value] = part.match(/^\[([\w-]+)(?:="(.*)")?\]$/) || [];
      const actual = el.getAttribute(name);
      return value === undefined ? actual !== null : actual === value;
    }
    if (part.startsWith(":not(")) return !matchesCompound(el, part.slice(5, -1));
    if (part === ":disabled") return Boolean(el.disabled);
    if (part[0] === ":") return true;
    return el.tagName === part.toUpperCase();
  });
}
function matchesSelector(el, selector) {
  return selector.split(",").some((one) => {
    const chain = one.trim().split(/\s+/);
    if (!matchesCompound(el, chain[chain.length - 1])) return false;
    let node = el.parentNode;
    for (let i = chain.length - 2; i >= 0; i -= 1) {
      while (node && !matchesCompound(node, chain[i])) node = node.parentNode;
      if (!node) return false;
      node = node.parentNode;
    }
    return true;
  });
}
function descendants(root) {
  const out = [];
  for (const child of root.children || []) {
    if (child.nodeType !== 1) continue;
    out.push(child, ...descendants(child));
  }
  return out;
}

function makeEl(tag, id) {
  const listeners = new Map();
  const attributes = new Map();
  const el = {
    nodeType: 1,
    tagName: String(tag || "div").toUpperCase(),
    id: id || "",
    className: "",
    dataset: {},
    children: [],
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    options: [],
    title: "",
    style: { setProperty(name, value) { this[name] = value; } },
    parentNode: null,
    isConnected: true,
    offsetWidth: 0,
    offsetHeight: 0,
    scrollTop: 0,
    scrollLeft: 0,
    _text: "",
    get classList() {
      const list = () => el.className.split(/\s+/).filter(Boolean);
      return {
        add: (...names) => { el.className = [...new Set([...list(), ...names])].join(" "); },
        remove: (...names) => { el.className = list().filter((n) => !names.includes(n)).join(" "); },
        toggle: (name, force) => {
          const want = force === undefined ? !list().includes(name) : force;
          el.className = (want ? [...new Set([...list(), name])] : list().filter((n) => n !== name)).join(" ");
          return want;
        },
        contains: (name) => list().includes(name),
      };
    },
    get textContent() { return this._text + this.children.map((c) => c.textContent || "").join(""); },
    set textContent(value) { this._text = String(value ?? ""); this.children = []; },
    get childNodes() { return this.children; },
    get firstChild() { return this.children[0] || null; },
    setAttribute(name, value) {
      attributes.set(name, String(value));
      if (name.startsWith("data-")) this.dataset[name.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase())] = String(value);
    },
    getAttribute(name) {
      if (attributes.has(name)) return attributes.get(name);
      if (name.startsWith("data-")) {
        const key = name.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase());
        return key in this.dataset ? this.dataset[key] : null;
      }
      return null;
    },
    removeAttribute(name) { attributes.delete(name); },
    append(...kids) {
      for (const kid of kids.flat()) {
        if (kid === null || kid === undefined || kid === false) continue;
        const node = typeof kid === "object" ? kid : document.createTextNode(String(kid));
        node.parentNode = this;
        this.children.push(node);
      }
    },
    appendChild(kid) { this.append(kid); return kid; },
    prepend(...kids) { const before = this.children; this.children = []; this.append(...kids); this.children.push(...before); },
    insertBefore(kid) { this.append(kid); return kid; },
    replaceChildren(...kids) { this._text = ""; this.children = []; this.append(...kids); },
    replaceWith(other) {
      if (!this.parentNode) return;
      const at = this.parentNode.children.indexOf(this);
      if (at >= 0) { other.parentNode = this.parentNode; this.parentNode.children[at] = other; }
    },
    remove() {
      if (!this.parentNode) return;
      this.parentNode.children = this.parentNode.children.filter((c) => c !== this);
    },
    contains(node) { return node === this || descendants(this).includes(node); },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    removeEventListener(type, fn) {
      if (listeners.has(type)) listeners.set(type, listeners.get(type).filter((f) => f !== fn));
    },
    // returns the event, so a test can see whether it was handled
    dispatch(type, properties) {
      let stopped = false;
      const event = Object.assign({ type, target: el, detail: 1, shiftKey: false, preventDefault() {}, stopPropagation() { stopped = true; } }, properties || {});
      for (let node = el; node && !stopped; node = node.parentNode) node.fire(type, Object.assign(event, { currentTarget: node }));
      if (!stopped) for (const fn of documentListeners.get(type) || []) fn(event);
      return event;
    },
    fire(type, event) { for (const fn of listeners.get(type) || []) fn(event); },
    click() { return this.dispatch("click"); },
    closest(selector) {
      for (let node = this; node; node = node.parentNode) if (matchesSelector(node, selector)) return node;
      return null;
    },
    matches(selector) { return matchesSelector(this, selector); },
    focus() { document.activeElement = this; },
    scrollIntoView() {},
    scrollTo() {},
    getBoundingClientRect() { return { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }; },
    querySelectorAll(selector) { return descendants(this).filter((node) => matchesSelector(node, selector)); },
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; },
    cloneNode() { return makeEl(tag, ""); },
    showModal() { this.open = true; },
    close() { this.open = false; },
  };
  return el;
}
function byId(id) {
  if (!elements.has(id)) {
    const el = makeEl(id === "log-search" || id === "position" ? "input" : "div", id);
    el.hidden = id === "modal" || id === "board-menu";
    elements.set(id, el);
  }
  return elements.get(id);
}
const allRoots = () => [...elements.values()];
const document = {
  body: makeEl("body", ""),
  documentElement: makeEl("html", ""),
  activeElement: null,
  visibilityState: "visible",
  getElementById: byId,
  createElement: (tag) => makeEl(tag, ""),
  createElementNS: (ns, tag) => makeEl(tag, ""),
  createTextNode: (text) => ({ nodeType: 3, textContent: String(text), parentNode: null }),
  addEventListener(type, fn, capture) {
    if (capture === true) return;
    if (!documentListeners.has(type)) documentListeners.set(type, []);
    documentListeners.get(type).push(fn);
  },
  removeEventListener(type, fn) {
    if (documentListeners.has(type)) documentListeners.set(type, documentListeners.get(type).filter((f) => f !== fn));
  },
  querySelectorAll(selector) {
    return allRoots().flatMap((root) => (matchesSelector(root, selector) ? [root] : []).concat(root.querySelectorAll(selector)));
  },
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; },
};
const window = { addEventListener() {}, removeEventListener() {}, location: { search: "" }, innerWidth: 1280, innerHeight: 800 };
const location = window.location;
const history = { replaceState() {} };
const sessionStorage = { getItem() { return null; }, setItem() {}, removeItem() {} };
const StudioUI = {
  germanError: (e) => String((e && e.message) || e),
  classifyError: (e) => ({ title: "Error", sentence: String((e && e.message) || e), actions: [] }),
  renderErrorCard: (error, options) => {
    const card = makeEl("div", "");
    card.className = "error-card";
    card.append(String((error && error.message) || error));
    if (options && options.onRetry) {
      const retry = makeEl("button", "");
      retry.append("Try again");
      retry.addEventListener("click", options.onRetry);
      card.append(retry);
    }
    return card;
  },
  sanitizeTechnicalText: (text) => text,
  kids: (...nodes) => nodes.flat().filter(Boolean),
  setControlsBusy() {},
  createBusyView: () => null,
};
const fetch = async (path, options) => {
  const method = (options && options.method) || "GET";
  const body = options && options.body ? JSON.parse(options.body) : undefined;
  if (method === "POST" && !path.startsWith("/api/public-cards")) posts.push({ path, body });
  const answer = await routes(path, method, body);
  const status = answer && answer.__status ? answer.__status : 200;
  return { ok: status < 400, status, statusText: "status " + status, json: async () => answer };
};
