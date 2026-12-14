import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const root = new URL('../../', import.meta.url);
const require = createRequire(import.meta.url);
const core = require(fileURLToPath(new URL('src/commander_lab/studio/static/curated_view/view.js', root)));
const html = await readFile(new URL('src/commander_lab/studio/static/curated_view/index.html', root), 'utf8');

test('viewer is a standalone, offline, storage-free German file page', () => {
  assert.match(html, /<html lang="de">/);
  assert.match(html, /Content-Security-Policy/);
  assert.match(html, /connect-src 'none'/);
  assert.match(html, /accept="\.jsonl,application\/jsonl,text\/plain"/);
  assert.doesNotMatch(html, /https?:\/\//i);
  const source = String(require('node:fs').readFileSync(fileURLToPath(new URL('src/commander_lab/studio/static/curated_view/view.js', root))));
  assert.doesNotMatch(source, /fetch\s*\(|localStorage|sessionStorage|indexedDB|XMLHttpRequest|import\s*\(/);
});

test('accepts only the two exact manifest SHA-256 digests', () => {
  assert.deepEqual(Object.keys(core.ALLOWED).sort(), ['chulane', 'tam']);
  for (const [deck, entry] of Object.entries(core.ALLOWED)) {
    assert.equal(entry.sha256.length, 64);
    assert.equal(core.isAllowedDigest(deck, entry.sha256), true);
    assert.equal(core.isAllowedDigest(deck, '0'.repeat(64)), false);
  }
  assert.equal(core.isAllowedDigest('other', core.ALLOWED.tam.sha256), false);
});

test('parses JSONL strictly and rejects malformed, wrong-deck, and duplicate records', () => {
  const valid = JSON.stringify({ deck: 'tam', name: 'A', oracle_id: 'a', role: 'r', review: 'single' });
  assert.equal(core.parseRows(`${valid}\n`, 'tam').length, 1);
  assert.throws(() => core.parseRows(`${valid}\nnot json\n`, 'tam'), /Zeile 2/);
  assert.throws(() => core.parseRows(JSON.stringify({ deck: 'chulane' }), 'tam'), /Deck/);
  assert.throws(() => core.parseRows(`${valid}\n${valid}`, 'tam'), /doppelt/);
});

test('filters preserve original records and page slices are bounded', () => {
  const rows = [
    { deck: 'tam', name: 'Alpha', oracle_id: '1', role: 'ramp', review: 'reviewed', reason: 'note' },
    { deck: 'tam', name: 'Beta', oracle_id: '2', role: 'draw', review: 'single', reason: 'other' },
  ];
  const found = core.filterRows(rows, { query: 'NOTE', role: 'all', review: 'all' });
  assert.deepEqual(found, [rows[0]]);
  assert.deepEqual(core.filterRows(rows, { query: '', role: 'ramp', review: 'single' }), []);
  assert.deepEqual(core.pageRows(rows, 1, 1), [rows[1]]);
  assert.deepEqual(core.pageRows(rows, 8, 1), []);
});

test('records H, B3, six-player and provisional limits visibly', () => {
  assert.match(html, /vorläufig/i);
  assert.match(html, /B3/);
  assert.match(html, /6 Spieler/);
  assert.match(html, /keine Rangliste|keine Gesamtwertung/i);
});

test('rejects mixed, incomplete, duplicate, oversized and modified snapshots', async () => {
  const file = name => ({name, size: 2, arrayBuffer: async () => new Uint8Array([0, 1]).buffer});
  const base = file('tam.jsonl');
  for (const files of [[], [base, base], [base, file('chulane.jsonl')],
    [base, file('judgments.jsonl')], [file('judgments.delta.jsonl')]]) {
    await assert.rejects(core.readSelection(files), /Deckdatei/);
  }
  await assert.rejects(core.readSelection([{...base, size: 4 * 1024 * 1024}]), /groß/);
  await assert.rejects(core.readSelection([base]), /SHA-256/);
});

test('partial overlay binds deck, ID and exact name; HOLD never carries the old H', () => {
  const a = {deck: 'tam', oracle_id: 'a', name: 'A', review: 'single', h_working: 85};
  const b = {...a, oracle_id: 'b', name: 'B'};
  const hold = {...a, review: 'single', status: 'HOLD', h_working: null};
  const otherDeck = {...b, deck: 'chulane', review: 'reviewed'};
  const rows = core.overlayRows([a, b], [otherDeck, hold]);
  assert.deepEqual(rows, [hold, b]);
  assert.equal(a.h_working, 85);
  assert.deepEqual(core.filterRows(rows, {review: 'hold'}), [hold]);
  assert.deepEqual(core.filterRows(rows, {review: 'single'}), rows);
  assert.deepEqual(core.filterRows(rows, {review: 'reviewed'}), []);
  assert.throws(() => core.overlayRows([a], [{...hold, name: 'B'}]), /identität/);
  assert.throws(() => core.overlayRows([{...a, review: 'reviewed'}], [hold]), /identität/);
});

test('BUILD, Tam Finder and Tier List link to the same isolated viewer without state', async () => {
  const local = new URL('src/commander_lab/studio/static/', root);
  for (const name of ['index.html', 'tierliste.html', 'tam_abilities.js']) {
    const source = await readFile(new URL(name, local), 'utf8');
    assert.match(source, /href(?:=|: )"curated_view\/index.html",? target(?:=|: )"_blank",? rel(?:=|: )"noopener noreferrer"/);
    assert.match(source, /Local research · read only/);
    assert.match(source, /Lokale Forschung · nur lesen/);
  }
  const offline = new URL('scripts/curated_view/index.html', root);
  const href = (await readFile(offline, 'utf8')).match(/href="([^"]+)"/)[1];
  assert.equal(new URL(href, offline).href, new URL('curated_view/index.html', local).href);
});

test('page changes orient readers at the updated result count, even at either boundary', () => {
  for (const delta of [1, -1]) {
    const events = [];
    const indicator = {
      focus() {
        assert.equal(this.tabIndex, -1);
        events.push('focus: ' + this.textContent);
      },
      scrollIntoView(options) { events.push(options.block); },
    };
    core.turnPage(delta, step => { indicator.textContent = 'page ' + (2 + step); }, indicator);
    assert.deepEqual(events, ['focus: page ' + (2 + delta), 'start']);
  }
});

test('German search matches the displayed status and keeps a HOLD distinct from a scored single', () => {
  const checked = { review: 'reviewed', role: 'draw', h_working: 0, reason: 'with offensive pump' };
  const once = { review: 'single', role: 'mana', h_working: 55 };
  const held = { review: 'single', role: 'mana', status: 'HOLD', h_working: null };
  const rows = [checked, once, held];
  assert.deepEqual(core.filterRows(rows, { query: ' GEGENGEPRÜFT ' }), [checked]);
  assert.deepEqual(core.filterRows(rows, { query: 'Einzelurteil' }), [once]);
  assert.deepEqual(core.filterRows(rows, { query: 'hold', review: 'single' }), [held]);
  assert.deepEqual(core.filterRows(rows, { query: 'H offen' }), [held]);
  assert.deepEqual(core.filterRows(rows, { query: 'single' }), [once, held]);
  assert.deepEqual(core.filterRows(rows, { query: 'reviewed' }), [checked]);
  assert.deepEqual(core.filterRows(rows, { query: 'Gegengeprüft', role: 'mana' }), []);
  assert.deepEqual(core.filterRows(rows, { query: 'Einzelurteil', review: 'hold' }), []);
  assert.match(html, /id="reset-filters" type="button" hidden/);
});

test('explicit compare jump focuses the status without changing the document fragment', () => {
  const events = [];
  core.jumpToComparison({ preventDefault() { events.push('prevent'); } }, {
    focus(options) { events.push(options.preventScroll); },
    scrollIntoView(options) { events.push(options.block); },
  });
  assert.deepEqual(events, ['prevent', true, 'start']);
  assert.match(html, /id="count" role="status" tabindex="-1"/);
});

test('coverage partitions by actual review state without counting HOLD twice', () => {
  const rows = [
    { review: 'reviewed', h_working: 65 },
    { review: 'single', h_working: 0 },
    { review: 'single', status: 'HOLD', h_working: null },
  ];
  assert.deepEqual(core.coverage(rows), { all: 3, reviewed: 1, scored: 1, hold: 1 });
  assert.deepEqual(core.filterRows(rows, { review: 'scored' }), [rows[1]]);
  assert.deepEqual(core.filterRows(rows, { review: 'hold' }), [rows[2]]);
});

test('a combined file is strictly length- and digest-bound', async () => {
  await assert.rejects(core.readBundle({ size: 10 }), /Unvollständige/);
  const bytes = new Uint8Array(3375510).fill(1);
  await assert.rejects(core.readBundle({ size: bytes.length, arrayBuffer: async () => bytes.buffer }), /SHA-256/);
  assert.ok(bytes.every(value => value === 0));
});

test('only fixed ideas select an unambiguous pair under the right commander', () => {
  const tam = ['Arcane Signet', 'Farseek'].map(name => ({ deck: 'tam', name }));
  const chulane = ['Lotus Cobra', 'Tireless Provisioner'].map(name => ({ deck: 'chulane', name }));
  const bundle = { tam, chulane };
  for (const deck of ['tam', 'chulane']) {
    assert.deepEqual(core.sourcePair('#idea-' + deck, bundle), { deck, rows: bundle[deck] });
  }
  for (const fragment of ['', '#count', '#idea-tam&extra', '#__proto__']) {
    assert.equal(core.sourcePair(fragment, bundle), null);
  }
  for (const invalid of [[], [tam[0]], [...tam, tam[0]], [tam[0], { ...tam[1], deck: 'chulane' }]]) {
    assert.deepEqual(core.sourcePair('#idea-tam', { tam: invalid }), { deck: 'tam', rows: [] });
  }
});
