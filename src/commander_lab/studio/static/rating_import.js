// Versioned private rating snapshot import (synthetic-data ready, Option B: ephemeral).
// Manifest + JSONL payload. Structural validation only: a hash or a receipt string
// inside the package never proves fachliche Freigabe. No real ratings ship here;
// Viewing a local snapshot is not production activation and proves no release.
const StudioRatingImport = (() => {
  const SCHEMA = "RATING_SNAPSHOT_V2";
  const MAX_MANIFEST_BYTES = 64 * 1024;
  const MAX_PAYLOAD_BYTES = 32 * 1024 * 1024;
  const MAX_ROWS = 20000;
  const NOISE_GATE = 10;
  const BANDS = [[90,100,"S"],[75,85,"A"],[60,70,"B"],[45,55,"C"],[25,40,"D"],[0,20,"F"]];
  const MANIFEST_FIELDS = ["schema","dataset_id","model_id","guide_digest","formula_digest",
    "commander_oracle_id","context_id","oracle_source","oracle_digest","source_date",
    "scope_hash","counts","payload_sha256","panel_status","calibration","table_measurement"];
  const COUNT_FIELDS = ["candidates","rated","provisional","hold","pending","excluded","unresolved"];
  const ROW_FIELDS = ["oracle_id","name","status","score","band","primary_role","secondary_role",
    "components","uncertainty","rationale","oracle_fact_digest","adjudication"];
  const STATUSES = new Set(["RATED","PROVISIONAL","HOLD","PENDING","EXCLUDED"]);
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
  const sha = /^[0-9a-f]{64}$/;
  const err = code => new Error(code);
  const isObj = v => v !== null && typeof v === "object" && !Array.isArray(v);
  const exactFields = (v, names) => isObj(v) && Object.keys(v).length === names.length &&
    names.every(n => Object.hasOwn(v, n));
  const cleanText = (v, max) => typeof v === "string" && v.length <= max && Boolean(v.trim()) &&
    !/[\u0000-\u001F\u007F-\u009F\u202A-\u202E\u2066-\u2069\uD800-\uDFFF]/u.test(v);
  const bandFor = score => {
    if (!Number.isInteger(score) || score % 5 !== 0 || score < 0 || score > 100) return null;
    const hit = BANDS.find(([lo, hi]) => score >= lo && score <= hi);
    return hit ? hit[2] : null;
  };
  const round5 = v => Math.min(100, Math.max(0, Math.round(v / 5) * 5));
  function calendarDay(v) {
    if (typeof v !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
    const d = new Date(v + "T00:00:00Z");
    return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v;
  }
  // Reject duplicate keys JSON.parse would silently drop (incl. escaped spellings).
  function uniqueKeys(text, maxDepth) {
    const tokens = /"(?:\\[\s\S]|[^"\\])*"|[{}[\]:]/g;
    const stack = []; let prior = "";
    for (const [part] of text.matchAll(tokens)) {
      if (part === "{") stack.push(new Set());
      else if (part === "[") stack.push(null);
      else if (part === "}" || part === "]") stack.pop();
      else if (part === ":") {
        const names = stack[stack.length - 1];
        if (!names) throw err("INVALID_RATING_SNAPSHOT");
        const key = JSON.parse(prior);
        if (names.has(key)) throw err("INVALID_RATING_SNAPSHOT");
        names.add(key);
      }
      if (stack.length > maxDepth) throw err("INVALID_RATING_SNAPSHOT");
      prior = part;
    }
  }
  function parseManifest(text) {
    if (typeof text !== "string" || text.length > MAX_MANIFEST_BYTES) throw err("INVALID_RATING_MANIFEST");
    let m; try { m = JSON.parse(text); } catch { throw err("INVALID_RATING_MANIFEST"); }
    uniqueKeys(text, 3);
    if (!exactFields(m, MANIFEST_FIELDS) || m.schema !== SCHEMA ||
      !cleanText(m.dataset_id, 120) || !cleanText(m.model_id, 120) ||
      !sha.test(m.guide_digest || "") || !sha.test(m.formula_digest || "") ||
      !uuid.test(m.commander_oracle_id || "") || !cleanText(m.context_id, 120) ||
      !cleanText(m.oracle_source, 200) || !sha.test(m.oracle_digest || "") ||
      !calendarDay(m.source_date) || !sha.test(m.scope_hash || "") ||
      !sha.test(m.payload_sha256 || "") ||
      !["PANEL","SINGLE_MODEL","NONE"].includes(m.panel_status) ||
      m.calibration !== "NOT_ESTABLISHED" || m.table_measurement !== "UNMEASURED" ||
      !exactFields(m.counts, COUNT_FIELDS) ||
      !COUNT_FIELDS.every(k => Number.isSafeInteger(m.counts[k]) && m.counts[k] >= 0))
      throw err("INVALID_RATING_MANIFEST");
    const c = m.counts;
    if (c.rated + c.provisional + c.hold + c.pending !== c.candidates || c.unresolved > 100000 || c.candidates > MAX_ROWS)
      throw err("RATING_COVERAGE_MISMATCH");
    return Object.freeze({...m, counts: Object.freeze({...c})});
  }
  function checkRow(row, manifest) {
    if (!exactFields(row, ROW_FIELDS) || !uuid.test(row.oracle_id || "") ||
      !cleanText(row.name, 240) || !STATUSES.has(row.status) ||
      !cleanText(row.primary_role, 80) ||
      !(row.secondary_role === null || cleanText(row.secondary_role, 80)) ||
      !cleanText(row.rationale, 1200) || !sha.test(row.oracle_fact_digest || "") ||
      !["PASS","HOLD","NOT_RUN"].includes(row.adjudication))
      throw err("INVALID_RATING_ROW");
    const scored = row.status === "RATED" || row.status === "PROVISIONAL";
    if (scored) {
      if (bandFor(row.score) === null || row.band !== bandFor(row.score) ||
        !Number.isSafeInteger(row.uncertainty) || row.uncertainty < 10 || row.uncertainty > 40 ||
        row.adjudication !== "PASS") throw err("INVALID_RATING_ROW");
      if (row.components !== null) {
        const k = row.components;
        if (!exactFields(k, ["k1","k2","k4","k3"]) ||
          ![k.k1,k.k2,k.k4].every(v => typeof v === "number" && v >= 0 && v <= 100) ||
          !(typeof k.k3 === "number" && k.k3 >= -40 && k.k3 <= 40))
          throw err("INVALID_RATING_ROW");
      }
      if (manifest.panel_status === "NONE" || (row.status === "RATED" && manifest.panel_status !== "PANEL"))
        throw err("RATING_PANEL_REQUIRED");
    } else if (row.score !== null || row.band !== null || row.components !== null ||
      row.uncertainty !== null) throw err("INVALID_RATING_ROW"); // unknown is never 0
    return Object.freeze({...row, components: row.components ? Object.freeze({...row.components}) : null});
  }
  // digestHex: caller-computed SHA-256 of the exact payload bytes (crypto.subtle in browser).
  function parseSnapshot(manifestText, payloadText, digestHex) {
    const manifest = parseManifest(manifestText);
    if (typeof payloadText !== "string" || payloadText.length > MAX_PAYLOAD_BYTES)
      throw err("INVALID_RATING_PAYLOAD");
    if (digestHex !== manifest.payload_sha256) throw err("RATING_PAYLOAD_DIGEST_MISMATCH");
    const lines = payloadText.endsWith("\n") ? payloadText.slice(0, -1).split("\n") : payloadText.split("\n");
    if (!lines.length || lines.length > MAX_ROWS || lines.some(l => !l.trim()))
      throw err("INVALID_RATING_PAYLOAD");
    const rows = [], ids = new Set();
    const tally = {RATED:0, PROVISIONAL:0, HOLD:0, PENDING:0, EXCLUDED:0};
    for (const line of lines) {
      let row; try { row = JSON.parse(line); } catch { throw err("INVALID_RATING_ROW"); }
      uniqueKeys(line, 3);
      const checked = checkRow(row, manifest);
      if (ids.has(checked.oracle_id)) throw err("DUPLICATE_RATING_ID");
      ids.add(checked.oracle_id); tally[checked.status]++; rows.push(checked);
    }
    const c = manifest.counts;
    if (tally.RATED !== c.rated || tally.PROVISIONAL !== c.provisional ||
      tally.HOLD !== c.hold || tally.PENDING !== c.pending || tally.EXCLUDED !== c.excluded ||
      rows.length !== c.candidates + c.excluded) throw err("RATING_COVERAGE_MISMATCH");
    const index = new Map(rows.map(r => [r.oracle_id, r]));
    return Object.freeze({manifest, rows: Object.freeze(rows), index,
      key: [manifest.commander_oracle_id, manifest.model_id, manifest.context_id].join("|")});
  }
  // Atomic ephemeral store: a failed import never discards the active snapshot.
  function createStore() {
    const byDataset = new Map(); let activeId = null;
    return {
      importSnapshot(manifestText, payloadText, digestHex) {
        const snap = parseSnapshot(manifestText, payloadText, digestHex); // throws before any mutation
        const prior = byDataset.get(snap.manifest.dataset_id);
        if (prior && JSON.stringify(prior.manifest) !== JSON.stringify(snap.manifest))
          throw err("RATING_DATASET_CONFLICT");
        if (!prior) byDataset.set(snap.manifest.dataset_id, snap);
        activeId = snap.manifest.dataset_id;
        return byDataset.get(activeId);
      },
      active: () => activeId ? byDataset.get(activeId) : null,
      select(id) { if (!byDataset.has(id)) throw err("UNKNOWN_RATING_DATASET"); activeId = id; return byDataset.get(id); },
      remove(id) { const gone = byDataset.delete(id); if (activeId === id) activeId = null; return gone; },
      datasets: () => [...byDataset.values()].map(s => s.manifest),
    };
  }
  const searchKey = v => v.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
  function query(snap, {text = "", role = "", band = "", status = "", page = 0, pageSize = 25} = {}) {
    if (!Number.isSafeInteger(page) || !Number.isSafeInteger(pageSize) || pageSize < 1 || pageSize > 200) throw err('INVALID_RATING_QUERY');
    const needle = searchKey(String(text));
    const hits = snap.rows.filter(r =>
      (!needle || searchKey(r.name).includes(needle) || r.oracle_id === text.trim().toLowerCase()) &&
      (!role || r.primary_role === role || r.secondary_role === role) &&
      (!band || r.band === band) && (!status || r.status === status));
    hits.sort((a, b) => a.name.localeCompare(b.name) || a.oracle_id.localeCompare(b.oracle_id));
    const pages = Math.max(1, Math.ceil(hits.length / pageSize));
    const at = Math.min(Math.max(0, page), pages - 1);
    return {total: hits.length, page: at, pages, rows: hits.slice(at * pageSize, (at + 1) * pageSize)};
  }
  function compare(snap, idA, idB) {
    const a = snap.index.get(idA), b = snap.index.get(idB);
    if (!a || !b) throw err("UNKNOWN_RATING_ID");
    if (a.score === null || b.score === null)
      return {a, b, delta: null, verdict: "UNKNOWN"}; // missing is not 0, no forced superiority
    const delta = a.score - b.score;
    const overlap = Math.abs(delta) <= a.uncertainty + b.uncertainty;
    return {a, b, delta, verdict: Math.abs(delta) < NOISE_GATE || overlap ? "INDIFFERENT" : delta > 0 ? "A" : "B"};
  }
  const coverage = snap => ({...snap.manifest.counts,
    key: snap.key, model_id: snap.manifest.model_id, context_id: snap.manifest.context_id,
    panel_status: snap.manifest.panel_status, calibration: snap.manifest.calibration,
    table_measurement: snap.manifest.table_measurement, source_date: snap.manifest.source_date});
  async function sha256Hex(buffer) {
    const digest = await crypto.subtle.digest("SHA-256", buffer);
    return [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, "0")).join("");
  }
  // Minimal Finder mount: two local files (manifest + JSONL), ephemeral, no upload, no storage.
  function mount({h, copy}) {
    const store = createStore();
    const manifestField = h("input", {type: "file", accept: ".json,application/json"});
    const payloadField = h("input", {type: "file", accept: ".jsonl,application/x-ndjson"});
    const search = h("input", {type: "search", maxLength: 240});
    const role = h("input", {type: "text", maxLength: 80});
    const statusFilter = h("select", {}, h("option", {value: ""}, copy("All statuses", "Alle Status")),
      ...[...STATUSES].map(v => h("option", {value: v}, v)));
    const bandFilter = h("select", {}, h("option", {value: ""}, copy("All bands", "Alle Bänder")),
      ...BANDS.map(([, , v]) => h("option", {value: v}, v)));
    const prev = h("button", {type: "button"}, copy("Previous", "Zurück"));
    const next = h("button", {type: "button"}, copy("Next", "Weiter"));
    const compareOut = h("p", {class: "note", role: "status"});
    let page = 0; const compared = new Set(); let comparedSnap = null;
    const status = h("p", {role: "status", "aria-live": "polite"});
    const list = h("ul", {"aria-label": copy("Model judgments", "Modellurteile")});
    const summary = h("p", {class: "note"});
    function draw() {
      const snap = store.active();
      if (snap !== comparedSnap) { compared.clear(); comparedSnap = snap; }
      if (!snap) { summary.textContent = ""; list.replaceChildren(); compareOut.textContent = ""; return; }
      const c = coverage(snap);
      summary.textContent = `${snap.manifest.dataset_id} · ${c.model_id} · commander ${snap.manifest.commander_oracle_id} · ${c.context_id} · panel ${c.panel_status} · ${c.source_date} · ` +
        copy(`rated ${c.rated}, provisional ${c.provisional}, hold ${c.hold}, pending ${c.pending}, excluded ${c.excluded}, unresolved ${c.unresolved}. Calibration not established; table unmeasured. Differences under ${NOISE_GATE} points are noise.`,
             `bewertet ${c.rated}, provisorisch ${c.provisional}, Hold ${c.hold}, offen ${c.pending}, ausgeschlossen ${c.excluded}, unaufgelöst ${c.unresolved}. Kalibrierung nicht etabliert; Tisch ungemessen. Differenzen unter ${NOISE_GATE} Punkten sind Rauschen.`);
      const found = query(snap, {text: search.value || "", role: role.value || "",
        status: statusFilter.value || "", band: bandFilter.value || "", page});
      page = found.page;
      list.replaceChildren(...found.rows.map(r => {
        const box = h("input", {type: "checkbox", "aria-label": copy(`Compare ${r.name}`, `${r.name} vergleichen`)});
        box.checked = compared.has(r.oracle_id);
        box.onchange = () => {
          if (store.active() !== snap || comparedSnap !== snap) return;
          box.checked ? compared.add(r.oracle_id) : compared.delete(r.oracle_id);
          drawCompare(snap);
        };
        return h("li", {}, box,
          `${r.name} — ${r.score === null ? copy("unknown", "unbekannt") : `${r.score} (${r.band}) ±${r.uncertainty}`} · ${r.primary_role} · ${r.status}`);
      }));
      prev.disabled = found.page <= 0; next.disabled = found.page >= found.pages - 1;
      status.textContent = copy(`${found.total} cards · page ${found.page + 1}/${found.pages}`,
        `${found.total} Karten · Seite ${found.page + 1}/${found.pages}`);
      drawCompare(snap);
    }
    function drawCompare(snap) {
      if (store.active() !== snap || comparedSnap !== snap) return;
      const ids = [...compared].filter(id => snap.index.has(id));
      if (ids.length !== 2) { compareOut.textContent = copy("Select two cards to compare.", "Zwei Karten zum Vergleich wählen."); return; }
      const c = compare(snap, ids[0], ids[1]);
      compareOut.textContent = c.delta === null
        ? copy(`${c.a.name} vs ${c.b.name}: unknown, no forced superiority.`, `${c.a.name} vs ${c.b.name}: unbekannt, keine erzwungene Überlegenheit.`)
        : copy(`${c.a.name} vs ${c.b.name}: delta ${c.delta}, verdict ${c.verdict} (noise gate ${NOISE_GATE}).`,
               `${c.a.name} vs ${c.b.name}: Differenz ${c.delta}, Ergebnis ${c.verdict} (Rauschgate ${NOISE_GATE}).`);
    }
    let loadTicket = 0;
    async function load() {
      const ticket = ++loadTicket;
      const mf = manifestField.files?.[0], pf = payloadField.files?.[0];
      if (!mf || !pf) return;
      if (mf.size > MAX_MANIFEST_BYTES || pf.size > MAX_PAYLOAD_BYTES) { status.textContent = copy('Import rejected (file too large); previous snapshot kept.', 'Import abgelehnt (Datei zu groß); bisheriger Stand bleibt.'); return; }
      try {
        const [manifestText, payloadBuffer] = await Promise.all([mf.text(), pf.arrayBuffer()]);
        const digest = await sha256Hex(payloadBuffer);
        if (ticket !== loadTicket) return;
        store.importSnapshot(manifestText, new TextDecoder('utf-8', {fatal: true}).decode(payloadBuffer), digest);
        draw();
      } catch (e) { if (ticket !== loadTicket) return; status.textContent = copy(`Import rejected (${e.message}); previous snapshot kept.`,
        `Import abgelehnt (${e.message}); bisheriger Stand bleibt.`); }
    }
    manifestField.onchange = load; payloadField.onchange = load;
    const redraw = () => { page = 0; draw(); };
    search.oninput = redraw; role.oninput = redraw;
    statusFilter.onchange = redraw; bandFilter.onchange = redraw;
    prev.onclick = () => { page -= 1; draw(); };
    next.onclick = () => { page += 1; draw(); };
    const panel = h("section", {class: "rating-import"},
      h("h3", {}, copy("Model judgments (local import)", "Modellurteile (lokaler Import)")),
      h("p", {class: "note"}, copy(
        "Choose a versioned manifest and its JSONL payload on this device. Nothing is uploaded or saved. Structural checks never prove release; unknown is never zero.",
        "Wähle ein versioniertes Manifest und die zugehörige JSONL-Datei auf diesem Gerät. Nichts wird hochgeladen oder gespeichert. Strukturprüfung ist keine Freigabe; unbekannt ist nie null.")),
      h("label", {}, copy("Manifest JSON", "Manifest-JSON"), manifestField),
      h("label", {}, copy("Payload JSONL", "Payload-JSONL"), payloadField),
      h("label", {}, copy("Search name or Oracle ID", "Name oder Oracle-ID suchen"), search),
      h("label", {}, copy("Role", "Rolle"), role),
      h("label", {}, copy("Status", "Status"), statusFilter),
      h("label", {}, copy("Band", "Band"), bandFilter),
      summary, status, prev, next, compareOut, list);
    return {panel, store, draw};
  }
  return {SCHEMA, BANDS, NOISE_GATE, bandFor, round5, parseManifest, parseSnapshot,
    createStore, query, compare, coverage, mount};
})();
