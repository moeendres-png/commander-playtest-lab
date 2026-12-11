"use strict";
// Optional local Tam Finder view. No uploads, persistence, sorting scores or draft actions.
const StudioTamProvisional = (() => {
  const maxBytes = 256 * 1024;
  const schema = "TAM_PROVISIONAL_CARD_REVIEW_V1";
  const commander = "Tam, the Possibility";
  const rootFields = ["schema", "commander", "date", "calibration", "table_measurement", "rows"];
  const rowFields = ["oracle_id", "name", "score_0_100", "primary_role", "status", "oracle_review",
    "table_evidence", "note_de", "original_row_sha256"];
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
  const canonicalId = value => typeof value === "string" && value.length === 36 && uuid.test(value);
  const sha256 = /^[0-9a-f]{64}$/;
  const roles = new Map([
    ["walker", ["Planeswalker", "Planeswalker"]],
    ["land", ["Land", "Land"]],
    ["fixing_ramp", ["Fixing / ramp", "Farbfixierung / Ramp"]],
    ["interaction_single", ["Targeted interaction", "Gezielte Interaktion"]],
    ["interaction_wide", ["Broad interaction", "Breite Interaktion"]],
    ["advantage", ["Card advantage / engine", "Kartenvorteil / Engine"]],
    ["protection_recovery", ["Protection / recovery", "Schutz / Wiederaufbau"]],
    ["body_support", ["Creature / support", "Kreatur / Unterstützung"]],
    ["offense_finish", ["Offence / finisher", "Angriff / Abschluss"]],
    ["other", ["Other", "Sonstige"]],
  ]);
  const formatError = () => new Error("INVALID_LOCAL_TAM_REVIEW");
  const isFields = (value, names) => value !== null && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).length === names.length && names.every(name => Object.hasOwn(value, name));
  const nonblank = (value, max) => typeof value === "string" && value.length <= max && Boolean(value.trim()) &&
    !/[\u0000-\u001F\u007F-\u009F\u202A-\u202E\u2066-\u2069\uD800-\uDFFF]/u.test(value);
  function calendarDay(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const day = new Date(value + "T00:00:00Z");
    return !Number.isNaN(day.getTime()) && day.toISOString().slice(0, 10) === value;
  }

  // JSON.parse first establishes syntax. This second bounded scan catches duplicate keys that
  // JSON.parse would silently discard, including escaped spellings of the same key.
  function uniqueObjectKeys(text) {
    const tokens = /"(?:\\[\s\S]|[^"\\])*"|[{}\[\]:]/g;
    const stack = [];
    let prior = "";
    for (const [part] of text.matchAll(tokens)) {
      if (part === "{") stack.push(new Set());
      else if (part === "[") stack.push(null);
      else if (part === "}" || part === "]") stack.pop();
      else if (part === ":") {
        const key = JSON.parse(prior);
        const names = stack[stack.length - 1];
        if (names.has(key)) throw formatError();
        names.add(key);
      }
      prior = part;
    }
  }

  function parse(text) {
    if (typeof text !== "string" || text.length > maxBytes) throw formatError();
    const item = JSON.parse(text);
    uniqueObjectKeys(text);
    if (!isFields(item, rootFields) || item.schema !== schema || item.commander !== commander ||
      !calendarDay(item.date) || item.calibration !== "NOT_ESTABLISHED" || item.table_measurement !== "UNMEASURED" ||
      !Array.isArray(item.rows) || item.rows.length < 1 || item.rows.length > 128) throw formatError();
    const ids = new Set(), hashes = new Set();
    for (const row of item.rows) {
      if (!isFields(row, rowFields) || !canonicalId(row.oracle_id) ||
        ids.has(row.oracle_id) || !nonblank(row.name, 240) || !Number.isInteger(row.score_0_100) ||
        row.score_0_100 < 0 || row.score_0_100 > 100 || !roles.has(row.primary_role) ||
        row.status !== "PROVISIONAL_SINGLE_MODEL" || row.oracle_review !== "PASS" ||
        row.table_evidence !== "UNMEASURED" || !nonblank(row.note_de, 800) ||
        typeof row.original_row_sha256 !== "string" || row.original_row_sha256.length !== 64 ||
        !sha256.test(row.original_row_sha256) ||
        hashes.has(row.original_row_sha256)) throw formatError();
      ids.add(row.oracle_id);
      hashes.add(row.original_row_sha256);
    }
    return item;
  }

  function contextKey(value) {
    if (!value || !["deck_id", "branch", "revision_id"].every(key => (
      typeof value[key] === "string" && value[key].length > 0
    )) || typeof value.draft_stamp !== "string" || !Number.isSafeInteger(value.epoch) ||
      value.epoch < 0) return null;
    return JSON.stringify([value.deck_id, value.branch, value.revision_id, value.draft_stamp, value.epoch]);
  }

  // The host must supply its live, sole-Tam Finder authority as well as a revocable deck scope.
  function mount({h, copy, scope, live, refocus = () => {}}) {
    const field = h("input", {id: "tam-provisional-file", type: "file", accept: ".json,application/json",
      disabled: true, "aria-describedby": "tam-provisional-explainer",
      onchange: event => load(event.currentTarget.files), oncancel: () => { reset(); recheck(); }});
    const lookup = h("input", {id: "tam-provisional-oracle", type: "search", maxLength: 80,
      spellcheck: false, autocomplete: "off", oninput: () => { if (recheck() && loaded) draw(); }});
    const lookupRow = h("div", {class: "actions", hidden: true},
      h("label", {for: "tam-provisional-oracle"}, copy("Exact Oracle ID (optional)", "Exakte Oracle-ID (optional)")), lookup);
    const clear = h("button", {type: "button", class: "small", hidden: true,
      onclick: () => { reset(); if (recheck()) field.focus(); }},
    copy("Clear local review", "Lokale Prüfung entfernen"));
    const status = h("p", {class: "tam-result-status", role: "status", "aria-live": "polite", "aria-atomic": "true"});
    const cards = h("ul", {class: "tam-result-list", "aria-label": copy("Local Tam card judgments", "Lokale Tam-Kartenchecks")});
    const panel = h("section", {class: "tam-provisional", hidden: true},
      h("p", {id: "tam-provisional-explainer", class: "note"}, copy(
        "Choose a Tam review file on this device. The Studio reads it locally and checks its format only; it does not authenticate the file or verify scores. No calibration or performance at six or eight seats is claimed. Nothing is uploaded or saved. Leaving this view clears the file.",
        "Wähle eine Tam-Prüfdatei auf diesem Gerät. Das Studio liest sie lokal und prüft nur das Format, nicht die Herkunft oder die Bewertung. Keine Kalibrierung und keine gemessene Leistung mit sechs oder acht Sitzen. Nichts wird hochgeladen oder gespeichert. Beim Verlassen der Ansicht wird die Datei verworfen."
      )),
      h("div", {class: "actions"},
        h("label", {for: "tam-provisional-file"}, copy("Choose local JSON", "Lokale JSON-Datei wählen")), field, clear),
      lookupRow, status, cards);

    let bound = null, ticket = 0, loaded = null;
    function reset() {
      ticket++;
      field.value = "";
      lookup.value = "";
      lookupRow.hidden = true;
      loaded = null;
      clear.hidden = true;
      status.textContent = "";
      cards.replaceChildren();
    }
    function recheck() {
      const visible = live() && !panel.hidden;
      const current = visible ? contextKey(scope()) : null;
      const changed = bound !== current;
      const focused = panel.ownerDocument?.activeElement;
      if (visible && focused && ((current === null && focused === field) ||
        (changed && (focused === clear || lookupRow.contains(focused) || cards.contains(focused))))) {
        // Restore focus before hiding a control or disabling the native file chooser blurs it.
        refocus();
      }
      if (changed) reset();
      bound = current;
      field.disabled = current === null;
      return current !== null;
    }
    function open({focus = false} = {}) {
      if (recheck() && focus) field.focus();
    }

    function draw() {
      const query = lookup.value;
      if (query && !canonicalId(query)) {
        cards.replaceChildren();
        status.textContent = copy("Enter an exact lower-case Oracle ID.", "Gib eine exakte, kleingeschriebene Oracle-ID ein.");
        return;
      }
      const rows = query ? loaded.rows.filter(row => row.oracle_id === query) : loaded.rows;
      if (!rows.length) {
        cards.replaceChildren();
        status.textContent = copy("No local review for this exact Oracle ID.", "Kein lokaler Check für diese exakte Oracle-ID.");
        return;
      }
      cards.replaceChildren(...rows.map(row => {
        const name = h("strong", {});
        name.textContent = row.name;
        const reason = h("p", {lang: "de"});
        reason.textContent = row.note_de;
        const digest = h("code", {});
        digest.textContent = row.original_row_sha256;
        const oracle = h("code", {});
        oracle.textContent = row.oracle_id;
        return h("li", {class: "tam-result"},
          name,
          h("p", {}, copy(...roles.get(row.primary_role)), " · ",
            copy(`Preliminary single-model opinion: ${row.score_0_100}/100`,
              `Vorläufige Einzelmodell-Einschätzung: ${row.score_0_100}/100`)),
          reason,
          h("details", {}, h("summary", {}, copy("Evidence in this file", "Belege laut Datei")),
            h("p", {}, copy("The file marks the factual Oracle check PASS. The Studio did not verify it or the score. Table performance was not measured.",
              "Die Datei markiert die fachliche Oracle-Prüfung als bestanden. Das Studio hat weder die Prüfung noch die Punktzahl verifiziert. Tischleistung wurde nicht gemessen.")),
            h("p", {}, "Oracle ID: ", oracle),
            h("p", {}, copy("Original row SHA-256 (file metadata): ", "SHA-256 der Originalzeile (Dateiangabe): "), digest)));
      }));
      status.textContent = query ? copy(`Exact local match · ${loaded.date} · not calibrated`,
        `Exakter lokaler Treffer · ${loaded.date} · nicht kalibriert`)
        : copy(`Loaded ${rows.length} local card judgments · ${loaded.date} · not calibrated`,
          `${rows.length} lokale Kartenchecks geladen · ${loaded.date} · nicht kalibriert`);
    }

    async function load(files) {
      // Capture the File before reset clears the native FileList.
      const picked = files?.length === 1 ? files[0] : null;
      reset();
      if (!recheck() || !picked) return;
      const serial = ticket, scopeAtStart = bound;
      const stillCurrent = () => recheck() && serial === ticket && scopeAtStart === bound;
      const large = copy("File too large (maximum 256 KiB).", "Datei zu groß (höchstens 256 KiB).");
      if (picked.size > maxBytes) { status.textContent = large; return; }
      clear.hidden = false;
      status.textContent = copy("Reading local file…", "Lokale Datei wird gelesen…");
      let text;
      try {
        const bytes = await picked.arrayBuffer();
        if (!stillCurrent()) return;
        if (bytes.byteLength > maxBytes) { reset(); status.textContent = large; return; }
        text = new TextDecoder("utf-8", {fatal: true}).decode(bytes);
      } catch {
        if (stillCurrent()) {
          reset();
          status.textContent = copy("The local file could not be read as UTF-8.", "Die lokale Datei ist nicht als UTF-8 lesbar.");
        }
        return;
      }
      try {
        loaded = parse(text);
        lookupRow.hidden = false;
        draw();
      } catch {
        reset();
        status.textContent = copy("This file is not the supported Tam review format.",
          "Diese Datei entspricht nicht dem unterstützten Tam-Prüfformat.");
      }
    }

    return {panel, open, recheck, reset};
  }

  return {parse, mount, maxBytes};
})();
