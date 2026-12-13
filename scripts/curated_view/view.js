'use strict';

const ALLOWED = Object.freeze({
  chulane: Object.freeze({
    filename: 'chulane.jsonl',
    sha256: '2ea7a8edd3cfe9e35be82cb2b5c99653ac2613844f9bbf606df663e6b989910f',
  }),
  tam: Object.freeze({
    filename: 'tam.jsonl',
    sha256: 'a5611908070423a4857f4b8415ed786aec1d2655f812e590844809dd69a3cdaa',
  }),
});
const PAGE_SIZE = 50;

function isAllowedDigest(deck, digest) {
  return Boolean(ALLOWED[deck] && digest === ALLOWED[deck].sha256);
}

function parseRows(text, deck) {
  if (typeof text !== 'string' || !ALLOWED[deck]) throw new Error('Unbekannte Quelldatei.');
  const lines = text.split('\n');
  if (lines[lines.length - 1] === '') lines.pop();
  if (!lines.length) throw new Error('Die Datei enthält keine Datensätze.');
  const seen = new Set();
  return lines.map((line, index) => {
    let row;
    try { row = JSON.parse(line); } catch { throw new Error(`Ungültiges JSON in Zeile ${index + 1}.`); }
    if (!row || typeof row !== 'object' || Array.isArray(row) || row.deck !== deck) {
      throw new Error(`Deck oder Datensatz in Zeile ${index + 1} ist ungültig.`);
    }
    if (typeof row.oracle_id !== 'string' || !row.oracle_id || seen.has(row.oracle_id)) {
      throw new Error(`Oracle-ID in Zeile ${index + 1} fehlt oder ist doppelt.`);
    }
    seen.add(row.oracle_id);
    return row;
  });
}

function filterRows(rows, { query = '', role = 'all', review = 'all' } = {}) {
  const q = String(query).trim().toLocaleLowerCase();
  return rows.filter((row) => {
    if (role !== 'all' && row.role !== role) return false;
    if (review !== 'all' && row.review !== review) return false;
    return !q || Object.values(row).some((value) => String(value ?? '').toLocaleLowerCase().includes(q));
  });
}

function pageRows(rows, page = 0, pageSize = PAGE_SIZE) {
  if (!Number.isInteger(page) || page < 0 || !Number.isInteger(pageSize) || pageSize < 1) return [];
  return rows.slice(page * pageSize, (page + 1) * pageSize);
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { ALLOWED, isAllowedDigest, parseRows, filterRows, pageRows };
}

if (typeof document !== 'undefined') {
  const input = document.getElementById('source-file');
  const status = document.getElementById('status');
  const viewer = document.getElementById('viewer');
  const records = document.getElementById('records');
  const search = document.getElementById('search');
  const roleFilter = document.getElementById('role');
  const reviewFilter = document.getElementById('review');
  const pageStatus = document.getElementById('page-status');
  let rows = [];
  let page = 0;
  let generation = 0;

  function clear(message = 'Keine Datei geöffnet.') {
    generation += 1;
    rows = [];
    page = 0;
    records.replaceChildren();
    viewer.hidden = true;
    pageStatus.textContent = '';
    roleFilter.replaceChildren(new Option('Alle Rollen', 'all'));
    search.value = '';
    reviewFilter.value = 'all';
    status.textContent = message;
  }

  function appendValue(value) {
    if (value === null) return 'null';
    if (typeof value === 'string') return value;
    return JSON.stringify(value);
  }

  function render() {
    const filtered = filterRows(rows, { query: search.value, role: roleFilter.value, review: reviewFilter.value });
    const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    page = Math.min(page, pages - 1);
    const slice = pageRows(filtered, page);
    const fragment = document.createDocumentFragment();
    for (const row of slice) {
      const article = document.createElement('article');
      article.className = 'record';
      const title = document.createElement('h3');
      title.textContent = typeof row.name === 'string' ? row.name : String(row.oracle_id || 'Datensatz');
      article.append(title);
      const dl = document.createElement('dl');
      dl.className = 'fields';
      for (const [key, value] of Object.entries(row)) {
        const dt = document.createElement('dt');
        dt.textContent = key;
        const dd = document.createElement('dd');
        dd.textContent = appendValue(value);
        dl.append(dt, dd);
      }
      article.append(dl);
      fragment.append(article);
    }
    records.replaceChildren(fragment);
    pageStatus.textContent = `${filtered.length} passende Einzeldatensätze · Seite ${page + 1} von ${pages}`;
    for (const id of ['previous', 'previous-bottom']) document.getElementById(id).disabled = page <= 0;
    for (const id of ['next', 'next-bottom']) document.getElementById(id).disabled = page >= pages - 1;
  }

  async function load(file) {
    clear('Datei wird lokal geprüft …');
    const current = generation;
    if (!file) return clear();
    const candidate = Object.entries(ALLOWED).find(([, info]) => info.filename === file.name);
    if (!candidate) {
      status.textContent = 'Nicht freigegeben: nur tam.jsonl oder chulane.jsonl aus diesem Snapshot sind zulässig.';
      return;
    }
    if (file.size > 3 * 1024 * 1024) return clear('Datei zu groß für diesen Snapshot.');
    let bytes;
    try {
      bytes = new Uint8Array(await file.arrayBuffer());
      if (current !== generation) { bytes.fill(0); return; }
      const hash = await crypto.subtle.digest('SHA-256', bytes);
      if (current !== generation) { bytes.fill(0); return; }
      const digest = Array.from(new Uint8Array(hash), (byte) => byte.toString(16).padStart(2, '0')).join('');
      if (!isAllowedDigest(candidate[0], digest)) throw new Error('SHA-256 stimmt nicht mit dem freigegebenen Snapshot überein.');
      const text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
      bytes.fill(0);
      bytes = null;
      const loaded = parseRows(text, candidate[0]);
      if (current !== generation) return;
      rows = loaded;
      const roles = [...new Set(rows.map((row) => row.role).filter((value) => typeof value === 'string'))].sort((a, b) => a.localeCompare(b));
      roleFilter.replaceChildren(new Option('Alle Rollen', 'all'), ...roles.map((role) => new Option(role, role)));
      viewer.hidden = false;
      status.textContent = `${candidate[1].filename} geprüft · ${rows.length} Datensätze · lokal im Arbeitsspeicher`;
      render();
    } catch (error) {
      if (bytes) bytes.fill(0);
      if (current === generation) clear(`Datei nicht geöffnet: ${error.message}`);
    }
  }

  input.addEventListener('change', () => { void load(input.files && input.files[0]); });
  document.getElementById('clear').addEventListener('click', () => { input.value = ''; clear(); });
  search.addEventListener('input', () => { page = 0; render(); });
  roleFilter.addEventListener('change', () => { page = 0; render(); });
  reviewFilter.addEventListener('change', () => { page = 0; render(); });
  for (const [id, delta] of [['previous', -1], ['previous-bottom', -1], ['next', 1], ['next-bottom', 1]]) {
    document.getElementById(id).addEventListener('click', () => { page += delta; render(); });
  }
  window.addEventListener('pagehide', () => { clear('Ansicht geschlossen; Arbeitsspeicher geleert.'); input.value = ''; });
}
