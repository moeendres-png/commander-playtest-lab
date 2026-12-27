// First script of every Studio page in the web build: the page stays as it is, only its requests
// to the local server go to the frame around it (shell.js), which owns the Studio.

(() => {
  "use strict";
  if (window.parent === window) {
    window.location.replace(`/#${window.location.pathname}${window.location.search}`);
    return;
  }
  let host = null;
  try { host = window.parent.StudioWeb; } catch { host = null; }
  if (!host) return;

  const own = (target) => {
    const url = new URL(target, window.location.href);
    if (url.origin !== window.location.origin) return null;
    return /^\/(api|img|img-name)(\/|$)/.test(url.pathname) ? url.pathname + url.search : null;
  };

  const direct = window.fetch.bind(window);
  window.fetch = async (input, options = {}) => {
    const request = input instanceof Request ? input : null;
    const target = own(request ? request.url : String(input));
    if (!target) return direct(input, options);
    const signal = options.signal || (request && request.signal);
    if (signal && signal.aborted) throw signal.reason;
    const headers = Object.fromEntries(new Headers(options.headers || (request ? request.headers : undefined)));
    const method = (options.method || (request ? request.method : "GET")).toUpperCase();
    const given = options.body !== undefined ? options.body : request && method !== "GET" ? await request.arrayBuffer() : null;
    const body = given === null || given === undefined ? null : new Uint8Array(await new Response(given).arrayBuffer());
    const answer = host.ask(method, target, headers, body);
    const done = signal
      ? await Promise.race([answer, new Promise((_, refuse) => signal.addEventListener("abort", () => refuse(signal.reason), { once: true }))])
      : await answer;
    return new Response([204, 205, 304].includes(done.status) ? null : done.body, { status: done.status, headers: done.headers });
  };

  // Card images by name: the local server answers with a redirect to the public image address.
  const source = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src");
  const setAttribute = Element.prototype.setAttribute;
  const wanted = new WeakMap();
  const redirect = (image, value) => {
    const target = own(value);
    if (!target) { wanted.delete(image); return false; }
    wanted.set(image, target);
    host.ask("GET", target, {}, null).then((answer) => {
      if (wanted.get(image) !== target) return;
      const location = answer.headers.location;
      if (location) source.set.call(image, location);
      else image.dispatchEvent(new Event("error"));
    }, () => image.dispatchEvent(new Event("error")));
    return true;
  };
  Object.defineProperty(HTMLImageElement.prototype, "src", {
    ...source,
    set(value) { if (!redirect(this, String(value))) source.set.call(this, value); },
  });
  Element.prototype.setAttribute = function (name, value) {
    if (this instanceof HTMLImageElement && String(name).toLowerCase() === "src" && redirect(this, String(value))) return undefined;
    return setAttribute.call(this, name, value);
  };

  // One more entry next to the areas of the page: backup and state, shown by the frame.
  document.addEventListener("DOMContentLoaded", () => {
    const areas = document.getElementById("areas");
    if (!areas) return;
    const entry = document.createElement("a");
    entry.href = "#sicherung";
    entry.setAttribute("aria-haspopup", "dialog");
    const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    for (const [name, value] of Object.entries({ class: "area-icon", viewBox: "0 0 24 24", "aria-hidden": "true" })) icon.setAttribute(name, value);
    const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
    for (const [name, value] of Object.entries({ d: "M12 3v11M8 10l4 4 4-4M5 16v4h14v-4", fill: "none", stroke: "currentColor", "stroke-width": "1.7", "stroke-linecap": "round", "stroke-linejoin": "round" })) line.setAttribute(name, value);
    icon.append(line);
    const label = document.createElement("span");
    label.textContent = document.documentElement.lang === "de" ? "Sicherung" : "Backup";
    entry.append(icon, label);
    entry.addEventListener("click", (event) => { event.preventDefault(); host.openMenu(); });
    areas.append(entry);
  });
})();
