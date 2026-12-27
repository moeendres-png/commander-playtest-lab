// Owns the Studio store and runs the Studio (Python) for the page.
//
// One worker per device: it takes a lock, so a second tab never writes to the same store. The
// store lies in two slots. A new data state is unpacked into the free slot, the user's own data
// moves over, and only then the pointer in ``state.json`` changes: a cut-off update leaves the
// old slot in place.

import { loadPyodide } from "./runtime/pyodide.mjs";
import { storeFileSystem } from "./store_fs.js";

const DATABASE = "studio.sqlite3";
const JOURNAL = `${DATABASE}-journal`;
let python = null;
let handle = null;
let release = null;
let folder = null;
let config = null;
let state = null;
let open = {};

const tell = (kind, fields = {}, transfer = []) => postMessage({ kind, ...fields }, transfer);
const step = (text, share = null) => tell("progress", { text, share });

async function fetchBytes(path) {
  const response = await fetch(path, { redirect: "manual", credentials: "same-origin" });
  // Cloudflare Access answers an expired sign-in with a redirect to its sign-in page.
  if (response.type === "opaqueredirect" || response.status === 401 || response.status === 403) throw Object.assign(new Error("sign-in"), { signIn: true });
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return new Uint8Array(await response.arrayBuffer());
}

const hex = (buffer) => [...new Uint8Array(buffer)].map((byte) => byte.toString(16).padStart(2, "0")).join("");

async function fetchChecked(part) {
  let last;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const bytes = await fetchBytes(part.path);
      if (hex(await crypto.subtle.digest("SHA-256", bytes)) !== part.sha256) throw new Error(`${part.path}: Prüfsumme stimmt nicht`);
      return bytes;
    } catch (error) {
      if (error.signIn) throw error;
      last = error;
      await new Promise((done) => setTimeout(done, 800 * (attempt + 1)));
    }
  }
  throw last;
}

const unpack = async (bytes) => new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());

async function readState() {
  try {
    const file = await (await folder.getFileHandle("state.json")).getFile();
    return JSON.parse(await file.text());
  } catch { return null; }
}

async function writeState(next) {
  const access = await (await folder.getFileHandle("state.json", { create: true })).createSyncAccessHandle();
  try {
    const bytes = new TextEncoder().encode(JSON.stringify(next));
    access.truncate(0);
    access.write(bytes, { at: 0 });
    access.flush();
  } finally { access.close(); }
  state = next;
}

async function openSlot(slot) {
  const found = {};
  for (const name of [DATABASE, JOURNAL]) {
    found[name] = await (await folder.getFileHandle(`${slot}-${name}`, { create: true })).createSyncAccessHandle();
  }
  return found;
}

const closeSlot = (handles) => { for (const access of Object.values(handles)) access.close(); };

async function installDatabase(slot) {
  const handles = await openSlot(slot);
  try {
    handles[DATABASE].truncate(0);
    handles[JOURNAL].truncate(0);
    const parts = config.database.parts;
    let done = 0;
    const waiting = parts.map(() => null);
    const load = (index) => { waiting[index] ??= fetchChecked(parts[index]); waiting[index].catch(() => {}); return waiting[index]; };
    for (let index = 0; index < parts.length; index += 1) {
      load(index);
      if (index + 1 < parts.length) load(index + 1); // two at a time: quick, and little memory
      const bytes = await unpack(await load(index));
      waiting[index] = null;
      if (bytes.length !== parts[index].bytes) throw new Error(`${parts[index].path}: Länge stimmt nicht`);
      if (handles[DATABASE].write(bytes, { at: parts[index].at }) !== bytes.length) throw new Error("Auf dem Gerät ist zu wenig Platz frei.");
      done += parts[index].packed;
      step("Kartendaten werden geladen", done / config.database.packed);
    }
    handles[DATABASE].flush();
    if (handles[DATABASE].getSize() !== config.database.bytes) throw new Error("Kartendaten unvollständig");
  } finally { closeSlot(handles); }
}

async function startPython() {
  step("Studio wird gestartet");
  python = await loadPyodide({ indexURL: new URL("./runtime/", import.meta.url).href, env: { COMMANDER_LAB_STUDIO_DATA: "/store", HOME: "/tmp", PYTHONUTF8: "1", PYTHONDONTWRITEBYTECODE: "1" } });
  const archives = await Promise.all(config.archives.map(fetchChecked));
  python.FS.mkdirTree("/app");
  for (const bytes of archives) python.unpackArchive(bytes.buffer, "zip", { extractDir: "/app" });
  python.runPython("import sys; sys.path[:0] = ['/app/site', '/app/src', '/app']");
}

function mount(handles) {
  python.FS.mkdirTree("/store");
  python.FS.mount(storeFileSystem(python.FS, handles), {}, "/store");
  open = handles;
}

function unmount() {
  python.FS.unmount("/store");
  closeSlot(open);
  open = {};
}

const backend = (name) => python.pyimport("backend")[name];

function exportState() {
  backend("export_user_state")("/tmp/stand.json.gz");
  const bytes = python.FS.readFile("/tmp/stand.json.gz");
  python.FS.unlink("/tmp/stand.json.gz");
  return bytes;
}

function importState(bytes) {
  python.FS.writeFile("/tmp/einlesen.json.gz", bytes);
  try { return JSON.parse(backend("replace_user_state")("/tmp/einlesen.json.gz")); } finally { python.FS.unlink("/tmp/einlesen.json.gz"); }
}

async function start(message) {
  config = message.config;
  await new Promise((ready, refuse) => {
    navigator.locks.request("studio-store", { ifAvailable: true }, (lock) => {
      if (!lock) { refuse(Object.assign(new Error("locked"), { locked: true })); return undefined; }
      ready();
      return new Promise((done) => { release = done; });
    });
  });
  folder = await (await navigator.storage.getDirectory()).getDirectoryHandle("studio", { create: true });
  state = await readState();
  const fresh = !state;
  const update = state && state.database !== config.database.version;
  let known = message.known && state && message.known.database === state.database ? message.known : null;
  const other = state && state.slot === "a" ? "b" : "a";

  const booted = startPython();
  booted.catch(() => {});
  if (fresh) {
    await installDatabase("a");
    await writeState({ slot: "a", database: config.database.version });
    known = { values: {}, counter: null };
  }
  await booted;
  mount(await openSlot(state.slot));
  handle = backend("handle");
  let report = JSON.parse(backend("start")(JSON.stringify(known ?? { values: {}, counter: -1 })));
  let notice = null;

  if (update) {
    try {
      step("Neue Kartendaten werden geladen", 0);
      const own = exportState();
      await installDatabase(other);
      const before = state.slot;
      unmount();
      try {
        mount(await openSlot(other));
        backend("start")(JSON.stringify({ values: {}, counter: null }));
        report = importState(own).state;
        await writeState({ slot: other, database: config.database.version });
        const old = await openSlot(before);
        for (const access of Object.values(old)) access.truncate(0);
        closeSlot(old);
      } catch (error) {
        unmount();
        mount(await openSlot(before));
        report = JSON.parse(backend("start")(JSON.stringify({ values: {}, counter: -1 })));
        throw error;
      }
    } catch (error) {
      if (error.signIn) throw error;
      notice = `Die neuen Kartendaten ließen sich nicht übernehmen. Dein bisheriger Stand läuft unverändert weiter. (${shortReason(error)})`;
    }
  }
  tell("ready", { report, database: state.database, notice });
}

const shortReason = (error) => String(error && error.message ? error.message : error).trim().split("\n").pop().slice(0, 300);

async function answer(message) {
  const result = await handle(message.method, message.target, JSON.stringify(message.headers), python.toPy(new Uint8Array(message.body || 0)).tobytes());
  const [status, headers, body, report] = result;
  result.destroy();
  const buffer = body instanceof Uint8Array ? body.slice() : body.toJs({ create_pyproxies: false }).slice();
  if (body.destroy) body.destroy();
  for (const access of Object.values(open)) access.flush();
  tell("answer", { id: message.id, status, headers: JSON.parse(headers), body: buffer.buffer, report: JSON.parse(report) }, [buffer.buffer]);
}

let queue = Promise.resolve();
onmessage = ({ data }) => {
  queue = queue.then(async () => {
    try {
      if (data.kind === "start") await start(data);
      else if (data.kind === "ask") await answer(data);
      else if (data.kind === "export") { const bytes = exportState(); tell("exported", { id: data.id, body: bytes }); }
      else if (data.kind === "import") { const result = importState(new Uint8Array(data.body)); tell("imported", { id: data.id, rows: result.rows, report: result.state }); }
      else if (data.kind === "stop") { if (python) unmount(); if (release) release(); tell("stopped"); }
    } catch (error) {
      console.error(error);
      tell("failed", { id: data.id, during: data.kind, reason: shortReason(error), signIn: Boolean(error.signIn), locked: Boolean(error.locked) });
    }
  });
};
