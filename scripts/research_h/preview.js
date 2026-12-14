"use strict";
// Refs #2272. Offline-only research H v1. The source and face digests are
// claims, not trusted roster evidence. No API for attaching rows to Studio.
const ResearchH = (() => {
  const decks = new Map([
    ["tam", ["c92c7744-0c92-4a36-9ada-4ffca812009e", "TAM_WALKERS_H1"]],
    ["chulane", ["ebf7ce9b-9e5e-4557-9e28-76556997f0ee", "CHULANE_FINITE_H1"]]
  ]);
  const limit = 32 * 1024 * 1024;
  const valid = ok => { if (!ok) throw Error("Invalid research file"); };
  const sha = v => typeof v === "string" && /^[a-f0-9]{64}$/.test(v);
  const score = v => Number.isInteger(v) && v >= 0 && v <= 100 && v % 5 === 0;
  const text = (v, n) => typeof v === "string" && v.length <= n && !!v.trim() &&
    !/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069\ud800-\udfff]/u.test(v);
  async function digest(bytes) {
    const hash = await crypto.subtle.digest("SHA-256", bytes);
    return Array.from(new Uint8Array(hash), x => x.toString(16).padStart(2, "0")).join("");
  }
  function tuple(line, count) {
    valid(line.length <= 8192);
    const v = JSON.parse(line);
    valid(Array.isArray(v) && v.length === count && JSON.stringify(v) === line);
    return v;
  }
  async function parse(bytes, deck) {
    valid(decks.has(deck) && bytes.byteLength <= limit);
    const split = bytes.indexOf(10);
    valid(split > 0 && split < 8192 && bytes.at(-1) === 10);
    const decode = b => new TextDecoder("utf-8", {fatal:true, ignoreBOM:true}).decode(b);
    const [format, commander, rubric, seats, bracket, day, source, n, payload, scope] =
      tuple(decode(bytes.subarray(0, split)), 10);
    const [expected, profile] = decks.get(deck);
    valid(format === "RESEARCH_H_V1" && commander === expected && rubric === profile &&
      seats === 6 && bracket === "B3" && sha(source) && sha(payload) && sha(scope) &&
      Number.isInteger(n) && n > 0 && n <= 20000 && typeof day === "string" &&
      /^\d{4}-\d{2}-\d{2}$/.test(day) && new Date(day).toISOString().slice(0, 10) === day);
    const body = bytes.subarray(split + 1);
    valid(await digest(body) === payload);
    const lines = decode(body).slice(0, -1).split("\n", n + 1);
    valid(lines.length === n);
    const keys = [commander, rubric, seats, bracket, day, source];
    let last = "";
    const rows = lines.map(line => {
      const row = tuple(line, 11);
      const [id, name, faces, role, h, first, supplement, peer, status, reason, constraint] = row;
      valid(typeof id === "string" && /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id) &&
        id > last && id !== commander && text(name,240) && sha(faces) && text(role,120) &&
        text(reason,1200) && text(constraint,1200));
      last = id; keys.push([id, name, faces]);
      for (const v of [h, first, supplement, peer]) valid(v === null || score(v));
      const primary = first ?? supplement;
      valid(first === null || supplement === null);
      valid((status === "unknown" && h === null && primary === null && peer === null) ||
        (status === "hold" && h === null) ||
        (status === "single" && score(h) && h === primary && peer === null) ||
        (status === "reviewed" && score(primary) && score(peer) && score(h) &&
          (h === primary || h === peer)));
      return row;
    });
    valid(await digest(new TextEncoder().encode(JSON.stringify(keys))) === scope);
    return {day, rubric, rows: rows.sort((a,b) => a[1].localeCompare(b[1],"en"))};
  }

  function mount(doc, win) {
    const el = id => doc.getElementById(id);
    const deck = el("deck"), file = el("file"), open = el("open"), query = el("query");
    const pageSize = 25;
    let generation = 0, page = 0, rows = [];
    function reset(message, keepFile = false) {
      ++generation;
      rows = []; page = 0; query.value = "";
      if (!keepFile) file.value = "";
      file.disabled = !decks.has(deck.value);
      open.disabled = file.disabled || !file.files.length;
      el("cards").replaceChildren(); el("range").textContent = "";
      el("review").hidden = true; el("status").textContent = message;
    }
    function draw() {
      const q = query.value.toLowerCase().trim();
      const hits = rows.filter(r => [r[0],r[1],r[3]].some(s => s.toLowerCase().includes(q)));
      const start = page * pageSize;
      el("prev").disabled = page === 0; el("next").disabled = start + pageSize >= hits.length;
      el("range").textContent = hits.length ? `${start+1}–${Math.min(start+pageSize,hits.length)} of ${hits.length}` : "No results";
      el("cards").replaceChildren(...hits.slice(start, start + pageSize).map(row => {
        const [id, name, , role, h, first, supplement, peer, status, why, caveat] = row;
        const card = doc.createElement("article");
        function add(tag, value) {
          const node = doc.createElement(tag); node.textContent = value; card.append(node);
        }
        add("h2", name); add("small", id);
        add("p", `${role} · Preliminary H: ${h ?? "unknown"} · ${status}`);
        add("p", why); add("p", "Conditions / review: " + caveat);
        add("small", `First: ${first ?? "—"} · Supplement: ${supplement ?? "—"} · Second: ${peer ?? "—"}`);
        return card;
      }));
    }
    deck.onchange = () => reset("Select a file for this deck.");
    file.onchange = () => reset("Previous data cleared. Confirm to read this file.", true);
    el("clear").onclick = () => reset("Cleared.");
    win.addEventListener("pagehide", () => reset("Cleared."));
    query.oninput = () => { page = 0; draw(); };
    el("prev").onclick = () => { if (!el("prev").disabled) { --page; draw(); } };
    el("next").onclick = () => { if (!el("next").disabled) { ++page; draw(); } };
    open.onclick = async () => {
      const key = deck.value, selected = file.files[0];
      if (!selected || open.disabled) return;
      const ticket = ++generation;
      open.disabled = true;
      const current = () => ticket === generation && deck.value === key && file.files[0] === selected;
      el("status").textContent = "Checking bytes and structure…";
      try {
        valid(selected.size > 0 && selected.size <= limit);
        const bytes = new Uint8Array(await selected.arrayBuffer());
        if (!current()) return;
        const result = await parse(bytes, key);
        if (!current()) return;
        rows = result.rows;
        el("status").textContent = `${result.rubric} · ${result.day} · ${rows.length} file rows. Schema and internal hashes match. Source and Studio binding NOT verified.`;
        draw(); el("review").hidden = false;
      } catch {
        if (current()) reset("Cannot verify this file. Check format, scope and local cryptography support.");
      }
    };
    reset(el("status").textContent);
  }
  return {parse, mount};
})();
if (typeof document !== "undefined") ResearchH.mount(document, window);
