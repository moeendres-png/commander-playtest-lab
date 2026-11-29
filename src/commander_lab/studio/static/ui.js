"use strict";
// Commander Studio: what all pages share. Colour scheme (system choice plus a toggle that is
// remembered), the area bar with the chosen commander, toasts, German error sentences, busy
// buttons and the data-state box. Text from data is always set as text, never as HTML.

const StudioUI = (() => {
  const THEME_KEY = "studio-theme";

  // ---------- remembered view settings (never anything that must persist) ----------
  function recall(key, fallback = null) {
    try { const value = localStorage.getItem(key); return value === null ? fallback : value; } catch (error) { return fallback; }
  }
  function remember(key, value) {
    try { localStorage.setItem(key, value); } catch (error) { /* private mode: no memory */ }
  }

  // ---------- colour scheme ----------
  const systemDark = () => window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  function effectiveTheme() {
    const chosen = document.documentElement.dataset.theme;
    return chosen === "light" || chosen === "dark" ? chosen : (systemDark() ? "dark" : "light");
  }
  function applyTheme(value) {
    if (value === "light" || value === "dark") document.documentElement.dataset.theme = value;
    else delete document.documentElement.dataset.theme;
  }
  applyTheme(recall(THEME_KEY, ""));

  // ---------- small helpers ----------
  // A name/chip that opens something on click must be reachable and operable by keyboard too.
  const NATIVE_CONTROLS = new Set(["BUTTON", "A", "INPUT", "SELECT", "TEXTAREA", "SUMMARY"]);
  function makeKeyboardOperable(node, props) {
    if (!props || !props.onclick || NATIVE_CONTROLS.has(node.tagName) || node.hasAttribute("tabindex")) return;
    if (!/(^|\s)(name|nm|chip)(\s|$)/.test(node.className)) return;
    node.setAttribute("tabindex", "0");
    if (node.tagName !== "TD") node.setAttribute("role", "button");
    node.addEventListener("keydown", (event) => {
      if (event.target === node && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); node.click(); }
    });
  }
  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === null || value === undefined || value === false) continue;
      if (key === "class") node.className = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else if (key in node && key !== "list") node[key] = value;
      else node.setAttribute(key, value);
    }
    for (const child of children.flat(Infinity)) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child.nodeType ? child : document.createTextNode(String(child)));
    }
    makeKeyboardOperable(node, props);
    return node;
  }

  // replaceChildren shows a null argument as the text "null": drop empty children. The one
  // shared helper of every page; a page never keeps its own copy (#1404, WP-1).
  const kids = (...items) => items.filter((item) => item !== null && item !== undefined && item !== false);

  // ---------- toasts ----------
  let toastTimer = 0;
  function toast(text, kind = "") {
    let box = document.getElementById("toast");
    if (!box) { box = el("div", { id: "toast", role: "status", "aria-live": "polite" }); document.body.append(box); }
    box.textContent = text;
    box.className = kind;
    box.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { box.hidden = true; }, kind === "error" ? 7000 : 4000);
  }
  const fail = (text) => toast(text, "error");

  // ---------- German sentences for server errors ----------
  const FIELD_NAMES = {
    min_main_cards: "Mindestgröße Hauptdeck", min_universe: "Mindest-Universum", date_from: "Datum ab", date_to: "Datum bis",
    min_coverage: "Mindest-Datenlage", min_components: "Mindestanzahl Signale", must_contain: "Muss enthalten",
    platforms: "Plattformen", cohorts: "Kohorten", commanders: "Commander", weights: "Gewichte", tier_cuts: "Tier-Grenzen",
    min_denominators: "Mindest-Nenner", name: "Name", commander: "Commander", settings: "Einstellungen",
  };
  function fieldName(loc) {
    const parts = (loc || []).filter((part) => part !== "body" && part !== "query" && part !== "path");
    return parts.map((part) => FIELD_NAMES[part] || String(part)).join(" / ") || "Eingabe";
  }
  function pydanticSentence(item) {
    const field = fieldName(item.loc), ctx = item.ctx || {};
    switch (item.type) {
      case "greater_than_equal": return `${field}: Der Wert muss mindestens ${ctx.ge} sein.`;
      case "less_than_equal": return `${field}: Der Wert darf höchstens ${ctx.le} sein.`;
      case "greater_than": return `${field}: Der Wert muss größer als ${ctx.gt} sein.`;
      case "less_than": return `${field}: Der Wert muss kleiner als ${ctx.lt} sein.`;
      case "missing": return `${field}: Dieses Feld fehlt.`;
      case "string_too_short": return `${field}: Der Text ist zu kurz.`;
      case "string_too_long": return `${field}: Der Text ist zu lang (höchstens ${ctx.max_length} Zeichen).`;
      case "too_long": return `${field}: Zu viele Einträge (höchstens ${ctx.max_length}).`;
      case "extra_forbidden": return `${field}: Dieses Feld gibt es nicht.`;
      case "int_parsing": case "int_type": case "float_parsing": case "float_type": return `${field}: Hier ist eine Zahl nötig.`;
      case "bool_parsing": case "bool_type": return `${field}: Hier ist ja oder nein nötig.`;
      default: return `${field}: Der Wert ist nicht erlaubt.`;
    }
  }
  const KNOWN = [
    [/^unknown commander, preset, profile or universe profile/, "Commander, Voreinstellung, Einstellung oder Universum ist unbekannt."],
    [/^unknown universe profile/, "Dieses Universum gibt es nicht."],
    [/^unknown strength profile/, "Diese gespeicherte Einstellung gibt es nicht."],
    [/^commander not in the collection/, "Der Commander steht nicht in der Sammlung."],
    [/^unknown card/, "Diese Karte kennt das Studio nicht."],
    [/^unknown revision/, "Diesen Stand gibt es nicht."],
    [/^unknown deck/, "Dieses Deck gibt es nicht."],
    [/^local use only/, "Das Studio läuft nur auf diesem Rechner."],
    [/^missing request marker/, "Die Anfrage kam nicht von der Studio-Seite."],
    [/^the universe is defined for/, "Dieses Universum gehört zu einem anderen Commander."],
    [/^unknown universe card/, "Diese Karte kennt das Studio nicht. Wähle eine Karte aus der Vorschlagsliste."],
    [/^(Not Found|Unprocessable)/i, "Die Eingabe ist nicht gültig."],
    [/^Failed to fetch|NetworkError|Load failed/i, "Das Studio ist nicht erreichbar. Läuft der Server noch?"],
  ];
  function germanError(error) {
    const detail = error && error.detail !== undefined ? error.detail : error && error.message !== undefined ? error.message : String(error);
    if (Array.isArray(detail)) return detail.map(pydanticSentence).join(" ");
    const text = String(detail);
    if (/[äöüß]|Wähle|Teilmenge|Diese Karte|Gib ein|im Deck|Sammlung|nicht erlaubt/.test(text)) return text; // the server already wrote German
    for (const [pattern, sentence] of KNOWN) if (pattern.test(text)) return sentence;
    return `Das hat nicht geklappt (${text}).`;
  }
  // ---------- English sentences for server errors (the PLAY page, #1167) ----------
  // The same two steps as germanError (a validation list becomes sentences, a known server text
  // becomes a friendly sentence), worded in English for the English PLAY page. The German pages keep
  // germanError; nothing here changes what they show.
  const FIELD_NAMES_EN = {
    min_main_cards: "Minimum main deck size", min_universe: "Minimum universe", date_from: "Date from", date_to: "Date to",
    min_coverage: "Minimum data coverage", min_components: "Minimum number of signals", must_contain: "Must contain",
    platforms: "Platforms", cohorts: "Cohorts", commanders: "Commanders", weights: "Weights", tier_cuts: "Tier cuts",
    min_denominators: "Minimum denominators", name: "Name", commander: "Commander", settings: "Settings",
  };
  function fieldNameEnglish(loc) {
    const parts = (loc || []).filter((part) => part !== "body" && part !== "query" && part !== "path");
    return parts.map((part) => FIELD_NAMES_EN[part] || String(part)).join(" / ") || "Input";
  }
  function pydanticSentenceEnglish(item) {
    const field = fieldNameEnglish(item.loc), ctx = item.ctx || {};
    switch (item.type) {
      case "greater_than_equal": return `${field}: The value must be at least ${ctx.ge}.`;
      case "less_than_equal": return `${field}: The value must be at most ${ctx.le}.`;
      case "greater_than": return `${field}: The value must be greater than ${ctx.gt}.`;
      case "less_than": return `${field}: The value must be less than ${ctx.lt}.`;
      case "missing": return `${field}: This field is missing.`;
      case "string_too_short": return `${field}: The text is too short.`;
      case "string_too_long": return `${field}: The text is too long (at most ${ctx.max_length} characters).`;
      case "too_long": return `${field}: Too many entries (at most ${ctx.max_length}).`;
      case "extra_forbidden": return `${field}: This field does not exist.`;
      case "int_parsing": case "int_type": case "float_parsing": case "float_type": return `${field}: A number is needed here.`;
      case "bool_parsing": case "bool_type": return `${field}: Yes or no is needed here.`;
      default: return `${field}: The value is not allowed.`;
    }
  }
  const KNOWN_EN = [
    [/^unknown commander, preset, profile or universe profile/, "The commander, preset, profile or universe is unknown."],
    [/^unknown universe profile/, "This universe does not exist."],
    [/^unknown strength profile/, "This saved setting does not exist."],
    [/^commander not in the collection/, "The commander is not in the collection."],
    [/^unknown card/, "The Studio does not know this card."],
    [/^unknown revision/, "This revision does not exist."],
    [/^unknown deck/, "This deck does not exist."],
    [/^local use only/, "The Studio only runs on this computer."],
    [/^missing request marker/, "The request did not come from the Studio page."],
    [/^the universe is defined for/, "This universe belongs to another commander."],
    [/^unknown universe card/, "The Studio does not know this card. Choose a card from the suggestion list."],
    [/^(Not Found|Unprocessable)/i, "The input is not valid."],
    [/^Failed to fetch|NetworkError|Load failed/i, "The Studio is not reachable. Is the server still running?"],
  ];
  function englishError(error) {
    const detail = error && error.detail !== undefined ? error.detail : error && error.message !== undefined ? error.message : String(error);
    if (Array.isArray(detail)) return detail.map(pydanticSentenceEnglish).join(" ");
    const text = String(detail);
    for (const [pattern, sentence] of KNOWN_EN) if (pattern.test(text)) return sentence;
    return text; // the PLAY server texts are already English
  }
  // Shared per-page GET cache for /api/status and /api/layers: mountBar, dataState and page
  // modules ask for the same snapshot concurrently; failures evict so retries work cleanly.
  const sharedGetCache = new Map();
  const isSharedGetPath = (path) => path === "/api/status" || path === "/api/layers" || path.startsWith("/api/layers?");
  function clearSharedCache() { sharedGetCache.clear(); }
  // The same fetch wrapper for every page: errors carry the server detail for germanError.
  function request(path, method = "GET", body) {
    const cacheable = method === "GET" && body === undefined && isSharedGetPath(path);
    if (cacheable && sharedGetCache.has(path)) return sharedGetCache.get(path);
    const run = (async () => {
      const options = { method, headers: { "X-Studio": "1" } };
      if (body !== undefined) { options.headers["Content-Type"] = "application/json"; options.body = JSON.stringify(body); }
      let response;
      try { response = await fetch(path, options); } catch (error) { const failure = new Error("Failed to fetch"); failure.detail = "Failed to fetch"; throw failure; }
      if (!response.ok) {
        let detail = response.statusText;
        try { detail = (await response.json()).detail || detail; } catch (error) { /* keep status text */ }
        const failure = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
        failure.detail = detail;
        failure.status = response.status;
        throw failure;
      }
      return response.json();
    })();
    if (!cacheable) return run;
    const tracked = run.catch((error) => {
      if (sharedGetCache.get(path) === tracked) sharedGetCache.delete(path);
      throw error;
    });
    sharedGetCache.set(path, tracked);
    return tracked;
  }

  // ---------- busy buttons ----------
  async function busy(button, work) {
    if (button) { button.disabled = true; button.classList.add("busy"); button.setAttribute("aria-busy", "true"); }
    try { return await work(); } finally {
      if (button) { button.disabled = false; button.classList.remove("busy"); button.removeAttribute("aria-busy"); }
    }
  }
  const loading = (text = "lädt …") => el("div", { class: "loading", role: "status" }, el("span", { class: "spinner", "aria-hidden": "true" }), text);
  const skeleton = (lines = 6) => el("div", { class: "skeleton-box", "aria-hidden": "true" }, Array.from({ length: lines }, () => el("div", { class: "skeleton" })));

  // ---------- number display ----------
  // One place for number display: de-DE decimal comma, thousands dot, and typographic minus (\u2212).
  // null, undefined and "" are unknown, never 0.
  function _formatDe(n, opts) {
    const abs = Math.abs(n);
    const formatted = abs.toLocaleString("de-DE", opts);
    if (n < 0 && /[1-9]/.test(formatted)) return `\u2212${formatted}`;
    return formatted;
  }
  function num(value, digits = 0) {
    if (value === null || value === undefined || value === "") return "unbekannt";
    const n = Number(value);
    if (!Number.isFinite(n)) return "unbekannt";
    return _formatDe(n, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }
  // value is a fraction (0.253 -> "25,3 %").
  function pct(value, digits = 1) {
    if (value === null || value === undefined || value === "") return "unbekannt";
    const n = Number(value);
    return Number.isFinite(n) ? `${num(100 * n, digits)} %` : "unbekannt";
  }
  // Like num(), but trailing zeros are dropped: 33 -> "33", 31.5 -> "31,5", 0.25 -> "0,25".
  // For measured spans and weights whose natural precision varies per value.
  function numFlex(value, digits = 2) {
    if (value === null || value === undefined || value === "") return "unbekannt";
    const n = Number(value);
    if (!Number.isFinite(n)) return "unbekannt";
    return _formatDe(n, { maximumFractionDigits: digits });
  }
  function numSig(value, sigDigits = 4) {
    if (value === null || value === undefined || value === "") return "unbekannt";
    const n = Number(value);
    if (!Number.isFinite(n)) return "unbekannt";
    return _formatDe(n, { maximumSignificantDigits: sigDigits });
  }
  // Simulator readiness codes (deck_readiness.CardReadinessStatus) in plain German.
  // The raw code is data, not UI text; unknown codes stay "unbekannt", never a guess.
  const SIM_STATUS_LABELS = {
    OK: "bereit",
    NO_CARD_FACTS: "keine Simulator-Kartendaten",
    KNOWN_MISSING_IN_XMAGE: "Engine kennt die Karte nicht",
    NO_PILOT_KNOWLEDGE: "Piloten kennen die Karte nicht",
    UNKNOWN: "unbekannt",
  };
  function simStatusLabel(status) {
    return SIM_STATUS_LABELS[status] || "unbekannt";
  }

  // ---------- number inputs with limits ----------
  // Every numeric field gets min, max and step; a typed value is clamped on leaving the field.
  function limitNumber(input, min, max, step = 1) {
    input.min = String(min); input.max = String(max); input.step = String(step);
    input.addEventListener("change", () => {
      if (input.value.trim() === "") return;
      const number = Number(input.value);
      if (!Number.isFinite(number)) { input.value = ""; return; }
      const clamped = Math.min(max, Math.max(min, number));
      if (clamped !== number) { input.value = String(clamped); toast(`Der Wert wurde auf ${numFlex(clamped, 4)} gesetzt (erlaubt: ${numFlex(min, 4)} bis ${numFlex(max, 4)}).`); }
    });
    return input;
  }

  // ---------- area bar ----------
  function mountBar() {
    const here = location.pathname.split("/").pop() || "index.html";
    for (const link of document.querySelectorAll("#areas a")) {
      if (link.getAttribute("href") === here) link.setAttribute("aria-current", "page");
    }
    const bar = document.getElementById("brand");
    if (bar && typeof StudioCommander !== "undefined" && !document.getElementById("commander-badge")) {
      const badge = el("span", { id: "commander-badge", class: "commander-badge", title: StudioCommander.current }, StudioCommander.shortName(StudioCommander.current));
      const select = document.getElementById("commander-select");
      const status = bar.querySelector(".shell-status-wrap");
      if (select && select.closest("label")) select.closest("label").before(badge); else if (status) status.after(badge); else bar.append(badge);
    }
    const toggle = document.getElementById("theme-toggle");
    if (toggle) {
      const paint = () => {
        const dark = effectiveTheme() === "dark";
        toggle.textContent = dark ? "☀ Hell" : "☾ Dunkel";
        toggle.title = dark ? "Zum hellen Farbschema wechseln" : "Zum dunklen Farbschema wechseln";
      };
      toggle.addEventListener("click", () => {
        const next = effectiveTheme() === "dark" ? "light" : "dark";
        applyTheme(next); remember(THEME_KEY, next); paint();
      });
      paint();
    }
    mountStatusChip(bar);
  }
  // The one status chip of the shell (shell.js builds the markup): bridge/qualification state and the
  // data-gap notice share it; the popover keeps the full, truthful texts reachable. The chip text is
  // never empty, and BRIDGE_AHEAD_OF_QUALIFICATION shows as "nicht qualifiziert" with the raw code in the title.
  function mountStatusChip(bar) {
    const chip = document.getElementById("shell-status");
    const pop = document.getElementById("shell-pop");
    if (!bar || !chip || !pop) return;
    const tones = { idle: 0, good: 1, warn: 2, bad: 3 };
    const parts = { bridge: "idle", data: "idle" };
    const paintTone = () => chip.setAttribute("data-tone", Object.values(parts).sort((x, y) => tones[y] - tones[x])[0]);
    const setOpen = (open) => { pop.hidden = !open; chip.setAttribute("aria-expanded", String(open)); };
    chip.addEventListener("click", () => setOpen(pop.hidden));
    document.addEventListener("keydown", (event) => { if (event.key === "Escape" && !pop.hidden) { setOpen(false); chip.focus(); } });
    document.addEventListener("click", (event) => { if (!pop.hidden && !event.target.closest(".shell-status-wrap")) setOpen(false); });

    // the data-gap notice moves into the popover (the tier list keeps its own copy inside its method panel)
    const host = document.getElementById("data-state");
    const gap = document.getElementById("shell-gap");
    const dataSection = document.getElementById("shell-pop-data");
    if (host && gap && dataSection && !host.closest("#method-panel")) {
      dataSection.hidden = false;
      dataSection.append(host);
      const sync = () => {
        const summary = host.querySelector("details.datastate > summary");
        const text = summary ? summary.textContent : "";
        const counted = /(\d+) von (\d+)/.exec(text);
        const missing = /^Es fehlen Daten/.test(text);
        gap.hidden = !missing;
        gap.textContent = missing && counted ? `Daten: ${counted[1]} von ${counted[2]} leer` : (missing ? "Daten fehlen" : "");
        parts.data = missing ? "warn" : "idle";
        paintTone();
      };
      new MutationObserver(sync).observe(host, { childList: true, subtree: true, characterData: true });
      sync();
    }

    const showBridgeStatus = async () => {
      const text = document.getElementById("shell-status-text");
      const detail = document.getElementById("shell-pop-bridge-text");
      // An unreadable status stays visibly unknown, never "loading" forever and never "sealed".
      const unknown = () => {
        if (text) text.textContent = "Bridge-Stand unbekannt";
        if (detail) detail.textContent = "Bridge-Stand unbekannt";
      };
      try {
        const status = await request("/api/status");
        const qual = status && status.bridge_qualification;
        if (!qual || !qual.status) { unknown(); return; }
        const state = String(qual.status);
        let tone = "warn";
        let label = state;
        let short = state;
        if (state === "ALIGNED_WITH_SEALED_EPOCH") {
          tone = "good";
          label = qual.sealed_epoch ? `Bridge: versiegelt (${qual.sealed_epoch})` : "Bridge: versiegelt";
          short = "Bridge: versiegelt";
        } else if (state === "BRIDGE_AHEAD_OF_QUALIFICATION") {
          label = "Bridge: Engine-Stand noch nicht qualifiziert";
          short = "Bridge: nicht qualifiziert";
        } else {
          tone = "bad";
          label = `Bridge: ${state}`;
          short = label;
        }
        const tip = [state === "BRIDGE_AHEAD_OF_QUALIFICATION" ? `Rohcode: ${state}` : null, qual.reason, qual.sealed_epoch ? `Versiegelte Epoche: ${qual.sealed_epoch}` : null].filter(Boolean).join(" · ");
        text.replaceChildren(el("span", { id: "bridge-qualification-pill", title: tip || label }, el("span", { class: "pill-long" }, label), el("span", { class: "pill-short" }, short)));
        detail.replaceChildren(...kids(label, tip ? el("span", { class: "shell-pop-reason" }, ` ${tip}`) : null));
        parts.bridge = tone;
        paintTone();
      } catch (error) { unknown(); /* status endpoint is optional in isolated views */ }
    };
    void showBridgeStatus();
  }
  document.addEventListener("DOMContentLoaded", mountBar);

  // ---------- data state: which layers are there, which are missing ----------
  const STATUS_TEXT = { COMPLETE: "vollständig", PARTIAL: "teilweise", MISSING: "fehlt", PRESENT: "vorhanden", NOT_PROVIDED: "nicht angegeben" };
  async function dataState(host, commander, { onlyWhenMissing = true, only = null } = {}) {
    const [overview, status] = await Promise.all([
      request(`/api/layers?commander=${encodeURIComponent(commander)}`).catch(() => null),
      request("/api/status").catch(() => null),
    ]);
    if (!overview) { host.replaceChildren(); return; }
    // ``only`` limits the check to the named layer keys (the tier list needs just the sources of the index)
    const missing = overview.layers.filter((layer) => layer.status === "MISSING" && (!only || only.includes(layer.key)));
    const freshness = status && status.freshness ? status.freshness : null;
    const layers = status && Array.isArray(status.source_layers) ? status.source_layers : [];
    if (onlyWhenMissing && !missing.length && !layers.length) { host.replaceChildren(); return; }
    // One line per source layer: "n datiert von N", the real oldest/newest date, or the neutral text.
    const layerLine = (layer) => {
      const range = layer.dated
        ? (layer.oldest === layer.newest ? layer.oldest : `${layer.oldest} bis ${layer.newest}`)
        : (layer.undated_note || "Datum nicht im Store");
      const ident = layer.with_identifier ? `, ${num(layer.with_identifier, 0)} nur mit Kennung` : "";
      return el("tr", {}, el("td", {}, layer.layer), el("td", { class: "num" }, `${num(layer.dated, 0)} von ${num(layer.sources, 0)}`), el("td", {}, `${range}${ident}`));
    };
    const short = StudioCommander.shortName(commander);
    // The date table counts the sources of the whole store: no source row names a commander.
    const layerTable = () => el("div", { class: "table-wrap" },
      el("p", { class: "note" }, "Quellenstand: gezählt im ganzen Store, alle Commander zusammen (nicht nur für " + short + ")."),
      el("table", {},
        el("thead", {}, el("tr", {}, ["Quellschicht (ganzer Store)", "datiert", "Stand (Datum)"].map((label, index) => el("th", { class: index === 1 ? "num" : "" }, label)))),
        el("tbody", {}, layers.map(layerLine))));
    if (onlyWhenMissing && !missing.length) {
      const span = freshness && freshness.newest_snapshot
        ? `Quellenstand im ganzen Store: ${freshness.oldest_snapshot && freshness.oldest_snapshot !== freshness.newest_snapshot ? `${freshness.oldest_snapshot} bis ${freshness.newest_snapshot}` : freshness.newest_snapshot} (${num(freshness.with_snapshot_date, 0)} von ${num(freshness.total_sources, 0)} Quellen datiert${freshness.with_identifier ? `, ${num(freshness.with_identifier, 0)} nur mit Kennung` : ""})`
        : "Datenstand";
      host.replaceChildren(el("details", { class: "datastate" },
        el("summary", {}, span),
        layerTable(),
        el("p", { class: "note" }, "Datum wie beim Import eingetragen (Dateiname oder Vorgabe), nicht aus dem Inhalt geprüft. Wo kein Datum im Store steht, wird keines angenommen.")));
      return;
    }
    // What a layer counts: this commander's own rows, the rows AND coverage of every commander
    // (corpus, EDHREC views), or facts about cards (rows: the whole store; coverage: this pool).
    const SCOPE_TEXT = { commander: short, all_commanders: "alle Commander (Zeilen und Abdeckung)", card_facts: "Kartenfakten: Zeilen im Store" };
    const rowsScope = (layer) => SCOPE_TEXT[layer.rows_scope] || "unbekannt";
    const rows = overview.layers.map((layer) => el("tr", {},
      el("td", {}, layer.layer),
      el("td", { class: "num" }, num(layer.rows, 0)),
      el("td", {}, rowsScope(layer)),
      el("td", { class: "num" }, layer.pool === null ? "unbekannt" : `${num(layer.covered, 0)} von ${num(layer.pool, 0)}`),
      el("td", {}, el("span", { class: `badge status-${layer.status}` }, STATUS_TEXT[layer.status] || layer.status)),
      el("td", {}, layer.status === "MISSING" ? el("code", { class: "cmd" }, layer.command) : "")));
    const byKey = (key) => overview.layers.find((layer) => layer.key === key);
    const ownDecks = byKey("decklists");
    const storeDecks = status && Number.isInteger(status.source_decks) ? status.source_decks : (byKey("corpus") ? byKey("corpus").rows : null);
    const decksLine = ownDecks && storeDecks !== null
      ? ` Quelldecks im Store (alle Commander zusammen, mit Duplikaten): ${num(storeDecks, 0)} · an ${short} gebunden (ohne Duplikate): ${num(ownDecks.rows, 0)}.`
      : "";
    const tamDrive = missing.some((layer) => String(layer.command || "").includes("import_tam_drive"));
    // Open only when nothing to build with is there (collection, card facts); a missing deck-list or signal layer is a note, not a stop.
    // (The tier list asks for ``only`` the layers of its index and keeps the deck lists as one of them: no deck lists, no index.)
    const stop = only ? ["inventory", "scryfall", "decklists"] : ["inventory", "scryfall"];
    const essential = missing.some((layer) => stop.includes(layer.key));
    host.replaceChildren(el("details", { class: "datastate", open: essential },
      el("summary", {}, missing.length ? `Es fehlen Daten: ${num(missing.length, 0)} von ${num(overview.layers.length, 0)} Schichten sind leer` : "Datenstand"),
      el("p", { class: "note" }, `Pool und Abdeckung gezählt für ${short}. Eine leere Schicht ist keine schwache Karte, sondern fehlende Beobachtung. ${overview.pool_size === null ? "Der Commander steht nicht in der Sammlung: zuerst die Sammlung importieren." : `Kartenpool: ${num(overview.pool_size, 0)} Karten.`}${freshness && freshness.newest_snapshot ? ` Neuester Quellenstand im Store: ${freshness.newest_snapshot}.` : ""}${decksLine}`),
      layers.length ? layerTable() : null,
      el("div", { class: "table-wrap" }, el("table", {},
        el("thead", {}, el("tr", {}, ["Schicht", "Zeilen", "Gezählt über", `Pool von ${short} abgedeckt`, "Stand", "Befehl zum Importieren"].map((label, index) => el("th", { class: index === 1 || index === 3 ? "num" : "" }, label)))),
        el("tbody", {}, rows))),
      missing.some((layer) => layer.key.startsWith("signal:")) ? el("p", { class: "note" }, "Nutzungsdaten (EDHREC, Turnierlisten, Kombos) laden: ", el("code", { class: "cmd" }, overview.signals_command)) : null,
      tamDrive ? el("p", { class: "note" }, "Die Decks und EDHREC-Ansichten von Tam kommen aus den lokal geladenen Drive-Dateien (scripts/import_tam_drive.py, aus dem Repo-Ordner mit --tam91-dir, --tam381-dir und/oder --edhrec78-dir), nicht aus import-all. Ohne gesetzte Umgebungsvariable COMMANDER_LAB_STUDIO_DATA (oder COMMANDER_LAB_OWNER_DATA) kommt --db \"<Datenordner>\" hinzu (der Ordner, den das Studio mit --data benutzt).") : null,
      el("p", { class: "note" }, `Ein Aufruf mit allen Dateien: ${overview.doc}. Unter Windows kommt vor „import-all“ die Option --data "$env:LOCALAPPDATA\\CommanderStudio".`)));
  }

  function sanitizeTechnicalText(raw) {
    if (raw === null || raw === undefined) return "";
    let text = String(raw).trim();
    text = text.replace(/\s*\(diagnostics sha256:[^)]+\)/gi, "");
    text = text.replace(/\bsha256:[0-9a-f]{12,64}\b/gi, "");
    return text.trim();
  }

  function mapFailureReason(codeOrMessage) {
    const text = String(codeOrMessage || "").trim();
    if (!text) return "unbekannter Grund";
    if (/DECISION_TIMEOUT/i.test(text)) return "Entscheidungs-Zeitlimit";
    if (/BRIDGE_TIMEOUT|TimeLimit/i.test(text)) return "Engine-Zeitlimit";
    if (/BRIDGE_ERROR|ENGINE_FAILURE|BRIDGE_CLOSED|BRIDGE_EXITED|BRIDGE_UNUSABLE|XMAGE_FULL_GAME_FAILED|EngineError|WorkerExited/i.test(text)) return "Engine-Fehler";
    if (/start_failed|Start fehlgeschlagen/i.test(text)) return "Start fehlgeschlagen";
    if (/100 Karten|Commander-Deck|deck_size|commander_count/i.test(text)) return "Deck-Validierung";
    if (/abgebrochen|cancelled/i.test(text)) return "abgebrochen";
    if (/^unbekannt$/i.test(text)) return "unbekannter Grund";
    return sanitizeTechnicalText(text).split(/\r?\n/)[0].slice(0, 80) || "Fehler";
  }

  function classifyError(input, opts = {}) {
    const context = opts && opts.context ? opts.context : "generic";
    let rawCode = "";
    let rawMessage = "";
    let rawDetails = "";
    let cancelled = false;
    if (input && typeof input === "object" && !(input instanceof Error)) {
      rawCode = String(input.failure_class || input.code || input.status || "").trim();
      rawMessage = String(input.failure_message || input.error || input.detail || input.message || "").trim();
      rawDetails = String(input.stdout || input.traceback || "").trim();
      cancelled = input.status === "cancelled";
    } else if (input instanceof Error) {
      rawMessage = String(input.detail !== undefined ? input.detail : input.message || "").trim();
      rawCode = input.status ? `HTTP ${input.status}` : "";
    } else {
      rawMessage = String(input || "").trim();
    }
    const sanitizedMsg = sanitizeTechnicalText(rawMessage);
    const combined = [rawCode, rawMessage, rawDetails].filter(Boolean).join("\n");
    const looksLikeTrace = /Traceback \(most recent call last\):|\.py", line \d+|\/home\/|[A-Z]:\\|\(diagnostics sha256:/i.test(combined);
    const detailsText = rawDetails || (looksLikeTrace || rawCode ? [rawCode ? `Code: ${rawCode}` : "", rawMessage].filter(Boolean).join("\n") : "");
    const stepPrimary = context === "batch"
      ? { action: "retry", label: "Serie erneut starten", primary: true }
      : { action: "newGame", label: "Neue Partie starten", primary: true };
    const stepSecondary = context === "batch"
      ? { action: "build", label: "Zum Deckbau" }
      : { action: "gamesList", label: "Zur Spieleliste" };

    if (input && typeof input === "object" && input.game_reached_engine_end === true && input.shutdown_disposition) {
      const uncredited = Array.isArray(input.uncredited_winner_seats) ? input.uncredited_winner_seats : [];
      const extra = uncredited.length ? ` (nicht gewertete Sieger-Plätze: ${uncredited.map((s) => `Sitz ${s + 1}`).join(", ")})` : "";
      return {
        code: "UNCLEAN_SHUTDOWN",
        title: "Ergebnis nicht gewertet",
        sentence: `Die Partie lief bis zum Ende, aber der Engine-Prozess endete danach nicht sauber.${extra}`,
        consequence: "Das Ergebnis wird zur Sicherheit nicht gewertet.",
        nextSteps: [stepPrimary, stepSecondary],
        details: detailsText || `shutdown_disposition: ${input.shutdown_disposition}`,
      };
    }

    if (/DECISION_TIMEOUT/i.test(combined)) {
      return {
        code: "DECISION_TIMEOUT",
        title: "Entscheidungs-Zeitlimit überschritten",
        sentence: "Die Regeln-Engine hat auf eine Entscheidung gewartet und das Zeitlimit erreicht.",
        consequence: context === "batch" ? "Betroffene Partien wurden beendet." : "Die laufende Partie wurde beendet.",
        nextSteps: [stepPrimary, stepSecondary],
        details: detailsText,
      };
    }

    if (/BRIDGE_TIMEOUT|TimeLimit/i.test(combined)) {
      return {
        code: "BRIDGE_TIMEOUT",
        title: "Engine hat nicht rechtzeitig geantwortet",
        sentence: "Die XMage-Bridge hat das Zeitlimit einer Anfrage überschritten.",
        consequence: context === "batch" ? "Betroffene Partien wurden abgebrochen und zählen nicht in die Siegrate." : "Diese Partie konnte nicht fortgesetzt werden.",
        nextSteps: [
          { action: "retry", label: "Erneut versuchen", primary: true },
          stepSecondary,
        ],
        details: detailsText,
      };
    }

    if (/BRIDGE_ERROR|ENGINE_FAILURE|BRIDGE_CLOSED|BRIDGE_EXITED|BRIDGE_UNUSABLE|XMAGE_FULL_GAME_FAILED|EngineError|WorkerExited/i.test(combined)) {
      return {
        code: "BRIDGE_ERROR",
        title: "Engine-Verbindung unterbrochen",
        sentence: "Die Regeln-Engine (XMage) wurde unerwartet beendet oder hat einen internen Fehler gemeldet.",
        consequence: context === "batch" ? "Die betroffenen Partien wurden nicht zu Ende gespielt." : "Die Partie wurde beendet und nicht gewertet.",
        nextSteps: [stepPrimary, stepSecondary],
        details: detailsText,
      };
    }

    if (/Ungültiges Commander-Deck|100 Karten|Commander-Deck braucht|unterstützt diese Karten noch nicht|kennt diese Karten noch nicht/i.test(combined)) {
      const cleanSentence = sanitizeTechnicalText(rawMessage.split(/Traceback/i)[0]).trim();
      return {
        code: "VALIDATION",
        title: "Deck oder Startvorgabe ungültig",
        sentence: cleanSentence || "Das ausgewählte Deck erfüllt noch nicht alle Commander-Regeln (genau 100 Karten, 1–2 Commander).",
        consequence: "Es wurde keine Engine gestartet.",
        nextSteps: [
          { action: "build", label: "Zum Deckbau", primary: true },
        ],
        details: "",
      };
    }

    if (/start_failed|Start fehlgeschlagen/i.test(rawCode) || (/Traceback/i.test(combined) && context !== "network")) {
      return {
        code: "START_FAILED",
        title: "Start fehlgeschlagen",
        sentence: "Die Engine konnte diese Partie nicht starten (häufige Ursache: Deckgröße ungleich 100 Karten oder fehlende Engine-Dateien).",
        consequence: "Es wurden keine Spielzüge aufgezeichnet.",
        nextSteps: [
          { action: "build", label: "Deck im Deckbau prüfen", primary: true },
          stepSecondary,
        ],
        details: detailsText || sanitizedMsg,
      };
    }

    if (/Failed to fetch|NetworkError|Load failed|Verbindung zum Studio|timeout/i.test(combined) || context === "network") {
      return {
        code: "NETWORK",
        title: "Verbindung zum Studio unterbrochen",
        sentence: "Der lokale Studio-Server antwortet aktuell nicht.",
        consequence: context === "batch"
          ? "Die Aktualisierung wurde angehalten; auf Wunsch erneut abfragen."
          : "Die Seite versucht es automatisch weiter — ob eine laufende Partie weiterläuft, ist derzeit unbekannt.",
        nextSteps: [
          { action: "retry", label: "Erneut versuchen", primary: true },
          stepSecondary,
        ],
        details: detailsText || sanitizedMsg,
      };
    }

    if (cancelled || /^cancelled$/i.test(rawCode) || /^abgebrochen$/i.test(sanitizedMsg)) {
      return {
        code: "CANCELLED",
        title: "Vorgang abgebrochen",
        sentence: "Die Ausführung wurde abgebrochen.",
        consequence: context === "batch" ? "Unfertige Partien zählen nicht in die Auswertung." : "Die Partie wurde vorzeitig beendet.",
        nextSteps: [stepPrimary, stepSecondary],
        details: detailsText,
      };
    }

    let fallbackMsg = "Während der Ausführung ist ein unerwarteter Fehler aufgetreten.";
    if (!looksLikeTrace && sanitizedMsg && !/^unbekannter fehler$/i.test(sanitizedMsg)) {
      fallbackMsg = /[äöüß]|Wähle|Teilmenge|Diese Karte|Gib ein|im Deck|Sammlung|nicht erlaubt|Ungültig|Fehlgeschlagen/i.test(sanitizedMsg)
        ? sanitizedMsg
        : germanError(sanitizedMsg);
    }
    return {
      code: rawCode || "UNKNOWN",
      title: "Aktion nicht abgeschlossen",
      sentence: fallbackMsg,
      consequence: context === "batch" ? "Die Serie konnte nicht vollständig ausgewertet werden." : "Die Partie wurde nicht zu Ende gespielt.",
      nextSteps: [
        { action: "retry", label: "Erneut versuchen", primary: true },
        stepSecondary,
      ],
      details: detailsText,
    };
  }

  function renderErrorCard(spec, handlers = {}) {
    const info = spec && typeof spec === "object" && spec.sentence ? spec : classifyError(spec);
    const actions = [];
    for (const step of info.nextSteps || []) {
      const fn = handlers && typeof handlers[step.action] === "function" ? handlers[step.action] : null;
      if (!fn && step.action === "build") {
        actions.push(el("a", { class: `btn${step.primary ? " primary" : ""}`, href: "index.html" }, step.label));
      } else if (fn) {
        actions.push(el("button", { type: "button", class: step.primary ? "primary" : "", onclick: fn }, step.label));
      }
    }
    return el("div", { class: "error-card", role: "alert" },
      el("div", { class: "error-card-head" },
        el("span", { class: "pill bad" }, "Fehler"),
        el("strong", { class: "error-card-title" }, info.title)),
      el("p", { class: "error-card-sentence" }, info.sentence),
      info.consequence ? el("p", { class: "error-card-consequence" }, info.consequence) : null,
      actions.length ? el("div", { class: "error-card-actions" }, actions) : null,
      info.details
        ? el("details", { class: "error-details" },
            el("summary", {}, "Technische Details"),
            el("pre", { class: "error-out" }, info.details))
        : null);
  }

  const busyControlLocks = new WeakMap();

  function setControlsBusy(targets, isBusy) {
    const raw = (Array.isArray(targets) ? targets : [targets]).flat(Infinity).filter(Boolean);
    const hasDoc = typeof document !== "undefined";
    const nodes = new Set();
    for (const target of raw) {
      const node = typeof target === "string" ? (hasDoc ? document.getElementById(target.replace(/^#/, "")) : null) : target;
      if (node && typeof node === "object") nodes.add(node);
    }
    for (const node of nodes) {
      if (isBusy) {
        const entry = busyControlLocks.get(node);
        if (entry) {
          entry.count += 1;
        } else {
          busyControlLocks.set(node, { count: 1, prevDisabled: Boolean(node.disabled) });
        }
        if ("disabled" in node) node.disabled = true;
        if (node.setAttribute) node.setAttribute("aria-busy", "true");
        if (node.classList && node.classList.add) node.classList.add("is-busy");
      } else {
        const entry = busyControlLocks.get(node);
        if (!entry) continue;
        entry.count -= 1;
        if (entry.count > 0) continue;
        busyControlLocks.delete(node);
        if ("disabled" in node) node.disabled = entry.prevDisabled;
        if (node.removeAttribute) node.removeAttribute("aria-busy");
        if (node.classList && node.classList.remove) node.classList.remove("is-busy");
      }
    }
  }

  function createBusyView(opts = {}) {
    const title = opts.title || "Wird geladen …";
    const stages = Array.isArray(opts.stages) ? opts.stages.filter((s) => s && s.text) : [];
    const compact = Boolean(opts.compact);
    const lines = Number.isInteger(opts.lines) ? opts.lines : (compact ? 1 : 3);
    const initialStage = (stages[0] && stages[0].text) || opts.subtitle || "";
    const timerBadge = el("span", { class: "busy-timer" }, "Läuft seit 0 s");
    const stageEl = el("div", { class: "busy-stage" }, initialStage);
    const cardAttrs = {
      class: `busy-card${compact ? " compact" : ""}`,
      role: "status",
      "aria-live": "polite",
      "aria-busy": "true",
    };
    if (opts.id) cardAttrs.id = opts.id;
    const skel = lines > 0
      ? el("div", { class: "busy-skeleton" }, Array.from({ length: lines }, (_, i) =>
          el("div", { class: `skeleton${i === lines - 1 && lines > 1 ? " short" : ""}` })))
      : null;
    const node = el("div", cardAttrs,
      el("div", { class: "busy-head" },
        el("span", { class: "spinner", "aria-hidden": "true" }),
        el("strong", { class: "busy-title" }, title),
        timerBadge),
      stageEl,
      el("div", { class: "busy-bar", "aria-hidden": "true" }, el("div", { class: "busy-bar-fill" })),
      skel);

    let seconds = 0;
    let manualStage = false;
    let seenConnected = Boolean(node.isConnected);
    let detachedTicks = 0;
    let stopped = false;
    let timerId = null;
    const stop = () => {
      if (stopped) return;
      stopped = true;
      if (timerId !== null) {
        clearInterval(timerId);
        timerId = null;
      }
      if (node.removeAttribute) node.removeAttribute("aria-busy");
    };
    if (typeof setInterval === "function") {
      timerId = setInterval(() => {
        if (stopped) return;
        if (node.isConnected) {
          seenConnected = true;
          detachedTicks = 0;
        } else if (seenConnected || ++detachedTicks >= 1) {
          stop();
          return;
        }
        seconds += 1;
        timerBadge.textContent = `Läuft seit ${num(seconds, 0)} s`;
        if (!manualStage && stages.length) {
          let active = stages[0];
          for (const st of stages) {
            if ((Number(st.afterSec) || 0) <= seconds) active = st;
          }
          if (active && active.text && stageEl.textContent !== active.text) {
            stageEl.textContent = active.text;
          }
        }
      }, 1000);
    }
    return {
      el: node,
      setStage(text) {
        manualStage = true;
        stageEl.textContent = String(text || "");
      },
      stop,
    };
  }

  return { recall, remember, el, h: el, kids, toast, fail, germanError, englishError, classifyError, renderErrorCard, mapFailureReason, sanitizeTechnicalText, request, api: request, clearSharedCache, busy, loading, skeleton, createBusyView, setControlsBusy, num, pct, numFlex, numSig, simStatusLabel, limitNumber, dataState, effectiveTheme, applyTheme };
})();

