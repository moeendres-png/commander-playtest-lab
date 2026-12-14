import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { File } from 'node:buffer';
import { webcrypto } from 'node:crypto';
import { runInNewContext } from 'node:vm';
import { gunzipSync } from 'node:zlib';

const studio = new URL('../../src/commander_lab/studio/', import.meta.url);
const source = readFileSync(new URL('static/curated_view/view.js', studio), 'utf8');
const publicBytes = gunzipSync(readFileSync(new URL('comparison.jsonl.gz', studio)));
const encoded = publicBytes.toString('base64');

function viewerFixture(snapshot = encoded) {
  function element() {
    return {
      value: '', hidden: false, children: [], events: {}, dataset: {},
      append(...children) { this.children.push(...children); },
      replaceChildren(...children) { this.children = children; },
      addEventListener(type, cb) { this.events[type] = cb; },
      querySelectorAll() { return []; },
      setAttribute() {},
    };
  }
  const elements = new Map(), events = new Map();
  let holdNextDigest, digests = 0, completed = 0;
  const get = id => {
    if (!elements.has(id)) elements.set(id, element());
    return elements.get(id);
  };
  get('review').value = 'all';
  get('viewer').hidden = true;
  if (snapshot !== null) {
    elements.set('canonical-data', {content: {textContent: snapshot}, remove() { elements.delete('canonical-data'); }});
  }
  const document = {
    getElementById: id => id === 'canonical-data' ? elements.get(id) : get(id),
    createDocumentFragment: element,
    createElement: element,
  };
  const window = {
    location: {hash: '#idea-chulane'},
    addEventListener(type, listener) { events.set(type, listener); },
  };
  const crypto = {subtle: {async digest(algorithm, bytes) {
    digests += 1;
    const wait = holdNextDigest;
    holdNextDigest = undefined;
    if (wait) await wait;
    try { return await webcrypto.subtle.digest(algorithm, bytes); }
    finally { completed += 1; }
  }}};
  runInNewContext(source, {
    document, window, File, crypto, TextEncoder, TextDecoder, atob,
    Option: function Option(label, value) { Object.assign(this, {label, value}); },
  });
  return {
    get, digests: () => digests, completed: () => completed,
    hide: persisted => events.get('pagehide')?.({persisted}),
    show: persisted => events.get('pageshow')?.({persisted}),
    clear: () => get('clear').events.click(),
    select: file => {
      const field = get('source-file');
      field.files = [file];
      field.value = 'local-picker';
      field.events.change();
      field.files = [];
      assert.equal(field.value, '');
    },
    delayNextDigest: () => {
      let release;
      holdNextDigest = new Promise(resolve => { release = resolve; });
      return release;
    },
  };
}

async function until(predicate) {
  for (let tries = 0; tries < 200; tries += 1) {
    if (predicate()) return;
    await new Promise(resolve => setTimeout(resolve, 10));
  }
  assert.ok(predicate(), 'Viewer never reached the expected state');
}
const loaded = f => !f.get('viewer').hidden;
const tick = () => new Promise(resolve => setImmediate(resolve));
const manualFile = () => new File([publicBytes.subarray(645943, 3228224)], 'chulane.jsonl');

test('restores only verified shipped comparison on persisted pageshow, without reusing filters', async () => {
  const f = viewerFixture();
  await until(() => loaded(f));
  assert.match(f.get('status').textContent, /^chulane · RC2 \+ Partial V2.*HOLD/);
  assert.equal(f.get('compare').children.length, 2);
  const old = f.digests();
  f.get('search').value = 'previous local search';
  f.hide(true);
  assert.equal(loaded(f), false);
  assert.equal(f.get('search').value, '');
  assert.equal(f.get('compare').children.length, 0);
  f.show(false);
  assert.equal(f.digests(), old);
  assert.equal(loaded(f), false);
  f.show(true);
  await until(() => loaded(f));
  assert.equal(f.digests(), old * 2);
  assert.match(f.get('status').textContent, /^chulane · RC2 \+ Partial V2.*HOLD/);
  assert.equal(f.get('compare').children.length, 2);
  f.hide(false);
  f.show(true);
  await tick();
  assert.equal(loaded(f), false);
  assert.equal(f.digests(), old * 2);
});

test('explicit Clear and manual overrides do not restore even when bytes are canonical', async () => {
  const f = viewerFixture();
  await until(() => loaded(f));
  f.clear(); f.hide(true); f.show(true);
  await tick();
  assert.equal(loaded(f), false);
  assert.equal(f.get('status').textContent, 'Ansicht geschlossen; Vergleich geleert.');

  const g = viewerFixture();
  await until(() => loaded(g));
  g.select(new File([publicBytes], 'CPL-Karten.jsonl'));
  await until(() => loaded(g));
  const old = g.digests();
  g.hide(true); g.show(true);
  await tick();
  assert.equal(loaded(g), false);
  assert.equal(g.digests(), old);

  const manual = viewerFixture(null);
  manual.select(manualFile());
  await until(() => loaded(manual));
  const count = manual.digests();
  manual.hide(true); manual.show(true);
  await tick();
  assert.equal(loaded(manual), false);
  assert.equal(manual.digests(), count);
});

test('rejects invalid same-size shipped bytes and never retries them during restore', async () => {
  const bad = Buffer.from(publicBytes);
  bad[100] ^= 1;
  const f = viewerFixture(bad.toString('base64'));
  await until(() => /Datei nicht geöffnet:.*SHA-256/.test(f.get('status').textContent));
  assert.equal(loaded(f), false);
  const old = f.digests();
  f.hide(true); f.show(true);
  await tick();
  assert.equal(loaded(f), false);
  assert.equal(f.digests(), old);
});

test('stale restore cannot undo Clear or replace a competing manual import', async () => {
  const f = viewerFixture();
  await until(() => loaded(f));
  const initial = f.completed();
  f.hide(true);
  const release = f.delayNextDigest();
  f.show(true);
  const old = f.digests();
  await until(() => f.digests() > old);
  f.clear();
  release();
  await until(() => f.completed() === initial * 2);
  await tick();
  assert.equal(loaded(f), false);
  assert.equal(f.get('status').textContent, 'Keine Datei geöffnet.');

  const g = viewerFixture();
  await until(() => loaded(g));
  const rounds = g.completed();
  g.hide(true);
  const done = g.delayNextDigest();
  g.show(true);
  const first = g.digests();
  await until(() => g.digests() > first);
  g.select(manualFile());
  await until(() => loaded(g));
  assert.match(g.get('status').textContent, /^chulane · RC2 · ohne Nachprüfung V2/);
  done();
  await until(() => g.completed() === rounds * 2 + 1);
  await tick();
  assert.match(g.get('status').textContent, /^chulane · RC2 · ohne Nachprüfung V2/);
});
