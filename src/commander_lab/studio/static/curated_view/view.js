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

function reviewLabel(row) {
  return row.status === 'HOLD' ? 'HOLD' : row.review === 'reviewed' ? 'Gegengeprüft' : 'Einzelurteil';
}

function filterRows(rows, { query = '', role = 'all', review = 'all' } = {}) {
  const q = String(query).trim().toLocaleLowerCase();
  return rows.filter((row) => {
    if (role !== 'all' && row.role !== role) return false;
    if (review === 'hold' ? row.status !== 'HOLD' : review !== 'all' && row.review !== review) return false;
    // An exact displayed label must not match unrelated prose such as “with offensive”.
    if (q === 'h offen') return row.h_working == null;
    return !q || reviewLabel(row).toLocaleLowerCase().includes(q) ||
      Object.values(row).some((value) => String(value ?? '').toLocaleLowerCase().includes(q));
  });
}

function pageRows(rows, page = 0, pageSize = PAGE_SIZE) {
  if (!Number.isInteger(page) || page < 0 || !Number.isInteger(pageSize) || pageSize < 1) return [];
  return rows.slice(page * pageSize, (page + 1) * pageSize);
}

const FREEZE = '10d35c07c8e1f9ab9155769a1f40db0e20e8e6c8eef0dfd813d4355aaf78ca5b';
const DELTA = '0ed2c297d2cfcc94d9695e35690d5bbc582600cdc614b3d557ebc6707e114609';
const JOINED = 'd58a00ea41dda214ba56c2e0ec6230ae1fffc46dbaa022a9ba8f6df4c5e0069a';

async function verify(bytes, digest) {
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  const actual = Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join('');
  if (actual !== digest) throw new Error('SHA-256 stimmt nicht mit dem freigegebenen Snapshot überein.');
}

async function verifiedText(file, digest) {
  if (!file || file.size > 3 * 1024 * 1024) throw new Error('Datei fehlt oder ist zu groß.');
  const bytes = new Uint8Array(await file.arrayBuffer());
  try {
    await verify(bytes, digest);
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } finally { bytes.fill(0); }
}

const key = row => row.deck + ":" + row.oracle_id;

async function readSelection(files) {
  const sources = new Map(files.map(file => [file.name, file]));
  const decks = Object.entries(ALLOWED).filter(([, info]) => sources.has(info.filename));
  if (decks.length !== 1 || files.length !== sources.size ||
      !(files.length === 1 || (files.length === 3 && sources.has('judgments.jsonl') &&
        sources.has('judgments.delta.jsonl')))) {
    throw new Error('Genau eine Deckdatei und optional beide Ergänzungen auswählen.');
  }
  const [deck, info] = decks[0];
  const base = parseRows(await verifiedText(sources.get(info.filename), info.sha256), deck);
  if (files.length === 1) return base;
  const frozen = await verifiedText(sources.get('judgments.jsonl'), FREEZE);
  const delta = await verifiedText(sources.get('judgments.delta.jsonl'), DELTA);
  const changes = new Map(delta.trimEnd().split('\n').map(line => [key(JSON.parse(line)), line]));
  const lines = frozen.trimEnd().split('\n').map(line => changes.get(key(JSON.parse(line))) ?? line);
  await verify(new TextEncoder().encode(lines.join('\n') + '\n'), JOINED);
  return overlayRows(base, lines.map(line => JSON.parse(line)));
}

function overlayRows(base, changes) {
  const overlay = new Map(changes.map(row => [key(row), row]));
  return base.map(row => {
    const replacement = overlay.get(key(row));
    if (!replacement) return row;
    if (row.review !== 'single' || row.name !== replacement.name) throw new Error('Abweichende Kartenidentität.');
    return replacement;
  });
}

// The previous button can be disabled by this very navigation. Return to a
// stable, announced location before the new records, not the end of the page.
function turnPage(delta, changeAndRender, pageStatus) {
  changeAndRender(delta);
  pageStatus.tabIndex = -1;
  pageStatus.focus({ preventScroll: true });
  pageStatus.scrollIntoView({ block: 'start' });
}

function jumpToComparison(event, count) {
  event.preventDefault();
  count.focus({ preventScroll: true });
  count.scrollIntoView({ block: 'start' });
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { jumpToComparison, turnPage, overlayRows, readSelection, ALLOWED, isAllowedDigest, parseRows, filterRows, pageRows };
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
  const resetFilters = document.getElementById('reset-filters');
  const compare = document.getElementById('compare');
  const count = document.getElementById('count');
  const selected = new Set();
  let rows = [];
  let page = 0;
  let generation = 0;

  function clear(message = 'Keine Datei geöffnet.') {
    generation += 1;
    rows = [];
    selected.clear();
    compare.replaceChildren();
    count.textContent = '';
    page = 0;
    records.replaceChildren();
    viewer.hidden = true;
    pageStatus.textContent = '';
    resetFilters.hidden = true;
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

  function record(row, comparing) {
    const article = document.createElement('article');
    article.className = 'record';
    const title = document.createElement('h3');
    title.textContent = row.name;
    const context = document.createElement('p');
    const status = reviewLabel(row);
    context.textContent = [row.h_working == null ? 'H offen' : 'H ' + row.h_working,
      status, row.status ? 'Partial V2' : 'RC2', row.role].join(' · ');
    const reason = document.createElement('p');
    reason.textContent = row.reason;
    article.append(title, context, reason);
    if (row.limitations || row.condition) {
      const note = document.createElement('p');
      note.textContent = 'Bedingung: ' + (row.limitations || row.condition);
      article.append(note);
    }
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.id = row.oracle_id;
    button.addEventListener('click', () => {
      if (selected.has(row)) selected.delete(row);
      else if (selected.size < 4) selected.add(row);
      updateComparison();
      if (comparing) (compare.querySelector('button') || search).focus();
    });
    article.append(button);
    if (!comparing) {
      const jump = document.createElement('a');
      jump.href = '#count';
      jump.className = 'jump-compare';
      jump.hidden = true;
      jump.addEventListener('click', event => jumpToComparison(event, count));
      article.append(jump);
      const details = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = 'Quelldetails';
      const dl = document.createElement('dl');
      dl.className = 'fields';
      for (const [key, value] of Object.entries(row)) {
        const dt = document.createElement('dt');
        dt.textContent = key;
        const dd = document.createElement('dd');
        dd.textContent = appendValue(value);
        dl.append(dt, dd);
      }
      details.append(summary, dl);
      article.append(details);
    }
    return article;
  }

  function updateComparison() {
    count.textContent = 'Vergleich · ' + selected.size + ' von 4 Karten ausgewählt';
    compare.replaceChildren(...Array.from(selected, row => record(row, true)));
    const ids = new Set(Array.from(selected, row => row.oracle_id));
    for (const button of viewer.querySelectorAll('button[data-id]')) {
      const active = ids.has(button.dataset.id);
      button.textContent = active ? 'Aus Vergleich entfernen' : 'Vergleichen';
      button.setAttribute('aria-label', button.textContent + ': ' + button.parentElement.querySelector('h3').textContent);
      button.disabled = !active && ids.size === 4;
      const jump = button.parentElement.querySelector('.jump-compare');
      if (jump) {
        jump.hidden = !active;
        jump.textContent = active ? `Zum Vergleich (${ids.size})` : '';
      }
    }
  }

  function render() {
    const filtered = filterRows(rows, { query: search.value, role: roleFilter.value, review: reviewFilter.value });
    const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    page = Math.min(page, pages - 1);
    const slice = pageRows(filtered, page);
    const fragment = document.createDocumentFragment();
    for (const row of slice) fragment.append(record(row, false));
    records.replaceChildren(fragment);
    updateComparison();
    resetFilters.hidden = filtered.length !== 0;
    pageStatus.textContent = filtered.length === 0
      ? '0 Treffer mit diesen Filtern in dieser Datei. Das ist keine Aussage über Spielhäufigkeit oder Stärke.'
      : `${filtered.length} passende Einzeldatensätze · Seite ${page + 1} von ${pages}`;
    for (const id of ['previous', 'previous-bottom']) document.getElementById(id).disabled = page <= 0;
    for (const id of ['next', 'next-bottom']) document.getElementById(id).disabled = page >= pages - 1;
  }

  async function load(files) {
    clear('Dateien werden lokal geprüft …');
    const current = generation;
    if (!files.length) return clear();
    try {
      const loaded = await readSelection(files);
      if (current !== generation) return;
      rows = loaded;
      const roles = [...new Set(rows.map((row) => row.role).filter((value) => typeof value === 'string'))].sort((a, b) => a.localeCompare(b));
      roleFilter.replaceChildren(new Option('Alle Rollen', 'all'), ...roles.map((role) => new Option(role, role)));
      viewer.hidden = false;
      const reviewed = rows.filter(row => row.review === 'reviewed').length;
      const held = rows.filter(row => row.status === 'HOLD').length;
      const version = files.length === 1 ? 'RC2 · ohne Nachprüfung V2' : 'RC2 + Partial V2';
      status.textContent = `${rows[0].deck} · ${version} · ${reviewed}/${rows.length} gegengeprüft · ${rows.length - reviewed} Einzelurteile (davon ${held} HOLD)`;
      render();
    } catch (error) {
      if (current === generation) clear(`Datei nicht geöffnet: ${error.message}`);
    }
  }

  input.addEventListener('change', () => { const files = Array.from(input.files || []); input.value = ''; void load(files); });
  document.getElementById('clear').addEventListener('click', () => { input.value = ''; clear(); });
  search.addEventListener('input', () => { page = 0; render(); });
  roleFilter.addEventListener('change', () => { page = 0; render(); });
  reviewFilter.addEventListener('change', () => { page = 0; render(); });
  resetFilters.addEventListener('click', () => {
    search.value = '';
    roleFilter.value = 'all';
    reviewFilter.value = 'all';
    page = 0;
    render();
    search.focus();
  });
  function changePage(delta) {
    page += delta;
    render();
  }
  for (const [id, delta] of [['previous', -1], ['previous-bottom', -1], ['next', 1], ['next-bottom', 1]]) {
    document.getElementById(id).addEventListener('click', () => turnPage(delta, changePage, pageStatus));
  }
  window.addEventListener('pagehide', () => { clear('Ansicht geschlossen; Arbeitsspeicher geleert.'); input.value = ''; });
  input.disabled = false;
}
