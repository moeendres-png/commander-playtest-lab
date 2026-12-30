// The frame around the Studio pages. It outlives page changes, so the Studio (Python, in
// worker.js) starts once per visit. It answers what was prepared at build time or computed before
// on this device, as long as nothing the answer reads was written since; the rest goes to the
// worker.

(() => {
  "use strict";
  const KNOWN = "studio-web-state";
  const byId = (id) => document.getElementById(id);
  const frame = byId("page");
  const read = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
  // No memory is safe (nothing prepared is used); an outdated one would show an old state.
  const keep = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { try { localStorage.removeItem(key); } catch { /* no storage at all */ } } };

  let config = null;
  let worker = null;
  let known = read(KNOWN);
  let empty = false; // no store on this device yet: every prepared answer is true
  let ready = false;
  let stopped = null;
  let writing = 0;
  let number = 0;
  const waiting = new Map();
  const same = (values, wanted) => Object.entries(wanted).every(([group, version]) => (values[group] || 0) === version);

  // ---- language: the one the pages remember, English until then ----
  const LANGUAGE = "studio.workspace.language";
  let german = false;
  try { german = localStorage.getItem(LANGUAGE) === "de"; } catch { /* no storage */ }
  const say = (english, inGerman) => (german ? inGerman : english);
  // Texts of the worker (worker.js); a reason it only passes on stays as it is.
  const WORKER_TEXTS = {
    "Kartendaten werden geladen": "Loading the card data",
    "Neue Kartendaten werden geladen": "Loading new card data",
    "Studio wird gestartet": "Starting the Studio",
    "Auf dem Gerät ist zu wenig Platz frei.": "There is too little free space on this device.",
    "Kartendaten unvollständig": "The card data is incomplete",
    "Der Speicher ist nicht geöffnet.": "The storage is not open.",
    "Es ist unklar, welcher der zwei Speicherplätze der aktuelle ist. Es wurde nichts verändert.": "It is unclear which of the two storage slots is current. Nothing was changed.",
    "Die neuen Kartendaten ließen sich nicht übernehmen. Dein bisheriger Stand läuft unverändert weiter.": "The new card data could not be taken over. Your previous state keeps running unchanged.",
  };
  function fromWorker(text) {
    if (german || !text) return text;
    // "file: reason" for a part that arrived damaged.
    const damaged = text.replace(/: Prüfsumme stimmt nicht$/, ": the checksum does not match").replace(/: Länge stimmt nicht$/, ": the length does not match");
    if (damaged !== text) return damaged;
    const known = Object.keys(WORKER_TEXTS).find((start) => text.startsWith(start));
    return known ? WORKER_TEXTS[known] + text.slice(known.length) : text;
  }
  function showLanguage() {
    document.documentElement.lang = german ? "de" : "en";
    for (const node of document.querySelectorAll("[data-de]")) {
      node.dataset.en ??= node.textContent;
      node.textContent = german ? node.dataset.de : node.dataset.en;
    }
    if (config) showVersion();
  }

  // ---- status line ----
  let boot = "";
  let slow = 0;
  function showWork(share = null) {
    const text = boot || (slow ? say("Computing …", "Wird berechnet …") : "");
    byId("work").hidden = !text;
    byId("work-text").textContent = share === null ? text : `${text} ${Math.round(share * 100)} %`;
    byId("work-share").hidden = share === null;
    if (share !== null) byId("work-share").value = share;
  }

  function stop(title, text, action = say("Reload", "Neu laden")) {
    stopped = new Error(text);
    boot = "";
    showWork();
    byId("stop-title").textContent = title;
    byId("stop-text").textContent = text;
    byId("stop-action").textContent = action;
    byId("stop").hidden = false;
    for (const entry of waiting.values()) entry.refuse(stopped);
    waiting.clear();
  }

  const signIn = () => { window.location.reload(); };

  // ---- requests ----
  function send(kind, fields = {}, transfer = []) {
    if (stopped) return Promise.reject(stopped);
    number += 1;
    const id = number;
    return new Promise((done, refuse) => {
      waiting.set(id, { done, refuse });
      worker.postMessage({ kind, id, ...fields }, transfer);
    });
  }

  function remember(report) {
    known = { database: known && known.database ? known.database : config.database.version, ...report };
    keep(KNOWN, known);
  }

  const readsOf = (key) => (config.answers[key] ? config.answers[key].reads : config.groups);
  const answersCache = () => caches.open(`studio-answers-${config.build}`);
  const digest = async (text) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)))].map((byte) => byte.toString(16).padStart(2, "0")).join("");

  async function prepared(key) {
    const entry = config.answers[key];
    if (!entry) return null;
    if (known ? (known.database !== config.database.version || !entry.reads.every((group) => !(known.values[group] || 0))) : !empty) return null;
    const response = await fetch(entry.path, { redirect: "manual", credentials: "same-origin" });
    if (response.type === "opaqueredirect") { signIn(); return null; }
    if (!response.ok) return null;
    return { status: 200, headers: { "content-type": entry.type }, body: await response.arrayBuffer() };
  }

  async function ask(method, target, headers, body) {
    await configured;
    const text = body ? new TextDecoder().decode(body) : "";
    const key = `${method} ${target}\n${text}`;
    const computesOnly = method === "GET" || config.compute.includes(`${method} ${target.split("?")[0]}`);
    // A report that counts days is only true on the day it was made.
    const dated = /^\/api\/(data-report|corpus-audit)/.test(target) ? `\n${new Date().toISOString().slice(0, 10)}` : "";
    let place = null;
    if (computesOnly && !writing) {
      try {
        const found = await prepared(key);
        if (found) return found;
        place = `/antwort/${await digest(key + dated)}`;
        const old = known && known.database ? await (await answersCache()).match(place) : null;
        if (old && !writing) {
          const made = JSON.parse(old.headers.get("x-studio-made"));
          if (made.database === known.database && same(known.values, made.values)) {
            return { status: 200, headers: { "content-type": old.headers.get("content-type") }, body: await old.arrayBuffer() };
          }
        }
      } catch (error) { console.warn("studio-web: Zwischenspeicher", error); }
    }
    if (!computesOnly) writing += 1;
    const begun = performance.now();
    let late = false;
    const patience = setTimeout(() => { late = true; slow += 1; showWork(); }, 700);
    try {
      const answer = await send("ask", { method, target, headers, body: body ? body.buffer : null }, body ? [body.buffer] : []);
      if (place && answer.status === 200 && performance.now() - begun > 400) {
        const values = Object.fromEntries(readsOf(key).map((group) => [group, answer.report.values[group] || 0]));
        const copy = new Response(answer.body.slice(0), { headers: { "content-type": answer.headers["content-type"] || "application/json", "x-studio-made": JSON.stringify({ database: known.database, values }) } });
        answersCache().then((cache) => cache.put(place, copy)).catch(() => {});
      }
      return answer;
    } finally {
      clearTimeout(patience);
      if (late) { slow -= 1; showWork(); }
      if (!computesOnly) writing -= 1;
    }
  }

  // ---- worker ----
  function receive({ data }) {
    if (data.kind === "progress") { boot = fromWorker(data.text); showWork(data.share); return; }
    if (data.kind === "ready") {
      ready = true;
      boot = "";
      showWork();
      known = { database: data.database };
      remember(data.report);
      if (data.notice) note(fromWorker(data.notice), true);
      showVersion();
      return;
    }
    if (data.kind === "failed" && data.signIn) { signIn(); return; }
    if (data.kind === "failed" && data.during === "start") {
      if (data.locked) stop(say("The Studio is already open", "Das Studio ist schon offen"), say("It runs in another tab or window of this browser. Close it there and reload this page.", "Es läuft in einem anderen Tab oder Fenster dieses Browsers. Schließe es dort und lade diese Seite neu."));
      else stop(say("The Studio could not start", "Das Studio konnte nicht starten"), say(`Your decks are not affected. Reason: ${fromWorker(data.reason)}`, `Deine Decks sind davon nicht betroffen. Grund: ${data.reason}`));
      return;
    }
    const entry = waiting.get(data.id);
    if (!entry) return;
    waiting.delete(data.id);
    if (data.report) remember(data.report);
    if (data.kind === "failed") entry.refuse(new Error(fromWorker(data.reason)));
    else entry.done(data);
  }

  // ---- own data ----
  function note(text, open = false) {
    byId("menu-note").textContent = text;
    if (open && !byId("menu").open) byId("menu").showModal();
  }
  function showVersion() {
    const { date } = config.database;
    const commit = config.commit.slice(0, 9);
    byId("version").textContent = say(
      `Card data of ${date}, Studio version ${commit}. Playing and simulating need the Studio on the PC.`,
      `Kartendaten vom ${date.split("-").reverse().join(".")}, Studio-Stand ${commit}. Spielen und Simulieren laufen nur im Studio auf dem PC.`,
    );
  }
  async function saveCopy(prefix) {
    const { body } = await send("export");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([body], { type: "application/gzip" }));
    link.download = `${prefix}-${new Date().toISOString().slice(0, 16).replace(/[-:]/g, "").replace("T", "-")}.json.gz`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  }
  async function guarded(button, action) {
    button.disabled = true;
    try { await action(); } catch (error) { note(say(`That did not work: ${error.message}`, `Das hat nicht geklappt: ${error.message}`), true); } finally { button.disabled = false; }
  }

  byId("menu-close").addEventListener("click", () => byId("menu").close());
  byId("save").addEventListener("click", () => guarded(byId("save"), async () => {
    note(say("Writing the backup …", "Sicherung wird geschrieben …"));
    await saveCopy("studio-sicherung");
    note(say("Backup saved. You find it in your downloads.", "Sicherung gespeichert. Du findest sie bei den Downloads."));
  }));
  byId("load").addEventListener("click", () => byId("file").click());
  let chosen = null;
  byId("file").addEventListener("change", () => {
    [chosen] = byId("file").files;
    byId("file").value = "";
    if (chosen) byId("confirm").showModal();
  });
  byId("confirm-no").addEventListener("click", () => byId("confirm").close());
  byId("confirm-yes").addEventListener("click", () => guarded(byId("confirm-yes"), async () => {
    const file = chosen;
    byId("confirm").close();
    note(say("Loading the backup …", "Sicherung wird geladen …"));
    await saveCopy("studio-vorher");
    const body = await file.arrayBuffer();
    const { rows } = await send("import", { body }, [body]);
    const count = (number, one, many) => `${number || 0} ${number === 1 ? one : many}`;
    note(say(
      `Loaded: ${count(rows.deck, "deck", "decks")}, ${count(rows.deck_revision, "saved version", "saved versions")}.`,
      `Geladen: ${count(rows.deck, "Deck", "Decks")}, ${count(rows.deck_revision, "gespeicherter Stand", "gespeicherte Stände")}.`,
    ));
    frame.contentWindow.location.reload();
  }));
  byId("stop-action").addEventListener("click", () => window.location.reload());

  // ---- pages ----
  frame.addEventListener("load", () => {
    let location;
    try { ({ location } = frame.contentWindow); void location.href; } catch { signIn(); return; }
    if (location.href === "about:blank") return;
    // The switch of the pages reloads them: the frame follows.
    german = frame.contentDocument.documentElement.lang === "de";
    showLanguage();
    document.title = frame.contentDocument.title || "Commander Studio";
    history.replaceState(null, "", `#${location.pathname}${location.search}`);
  });

  window.StudioWeb = { ask, openMenu() { note(""); if (!byId("menu").open) byId("menu").showModal(); }, get ready() { return ready; } };

  showLanguage();
  const configured = (async () => {
    const response = await fetch("web.json", { redirect: "manual", credentials: "same-origin", cache: "no-cache" });
    if (response.type === "opaqueredirect") { signIn(); await new Promise(() => {}); }
    config = await response.json();
    if (!known) empty = await (await navigator.storage.getDirectory()).getDirectoryHandle("studio").then(() => false, (error) => error.name === "NotFoundError");
  })();

  configured.then(async () => {
    showVersion();
    for (const name of await caches.keys()) if (name.startsWith("studio-answers-") && name !== `studio-answers-${config.build}`) await caches.delete(name);
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    if (!localStorage.getItem(config.language.key)) localStorage.setItem(config.language.key, config.language.first);
    boot = say("Starting the Studio", "Studio wird gestartet");
    showWork();
    worker = new Worker("worker.js", { type: "module" });
    worker.addEventListener("message", receive);
    worker.addEventListener("error", (event) => { if (!ready) stop(say("The Studio could not start", "Das Studio konnte nicht starten"), say(`This browser cannot run the Studio. (${event.message || "unknown"})`, `Dieser Browser kann das Studio nicht ausführen. (${event.message || "unbekannt"})`)); });
    worker.postMessage({ kind: "start", config, known });
    const wanted = window.location.hash.slice(1);
    const page = config.pages.find((name) => wanted === `/${name}` || wanted.startsWith(`/${name}?`));
    frame.contentWindow.location.replace(page ? wanted : `/${config.pages[0]}`);
  }).catch((error) => stop(say("The Studio could not start", "Das Studio konnte nicht starten"), error.message));
})();
