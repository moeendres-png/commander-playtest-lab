// Which of the two slots holds the store, and the move from one to the other.
//
// The pointer is written to two files in turn, each with a rising number. A write that is cut off
// spoils one of them at most; the other still names the slot with the user's decks. A pointer that
// cannot be read is never taken for an empty device.

export const DATABASE = "studio.sqlite3";
export const JOURNAL = `${DATABASE}-journal`;
const FIRST = "state.json"; // the first published version had one file only
const POINTERS = ["state-1.json", "state-2.json"];
const SLOTS = ["a", "b"];
const pointerFile = (number) => POINTERS[number % 2];

async function existing(folder, name) {
  try { return await (await folder.getFileHandle(name)).getFile(); } catch (error) {
    if (error && error.name === "NotFoundError") return null;
    throw error;
  }
}

function parsed(text) {
  try {
    const value = JSON.parse(text);
    return value && SLOTS.includes(value.slot) && typeof value.database === "string" ? { number: 0, ...value } : null;
  } catch { return null; }
}

/** The pointer, or null on a device without a store. ``recovered``: found without a valid pointer. */
export async function readPointer(folder) {
  let best = null;
  let spoiled = false;
  for (const name of [FIRST, ...POINTERS]) {
    const file = await existing(folder, name);
    if (!file) continue;
    const found = parsed(await file.text());
    if (!found) spoiled = true;
    else if (!best || found.number > best.number) best = found;
  }
  if (!best && !spoiled) return null;
  // Once a pointer was written, a filled slot is a whole store. A pointer to an empty slot beside a
  // filled one is out of date: the newest one was lost.
  const filled = [];
  for (const slot of SLOTS) {
    const file = await existing(folder, `${slot}-${DATABASE}`);
    if (file && file.size) filled.push(slot);
  }
  if (!filled.length) return null;
  if (best && filled.includes(best.slot)) return best;
  if (filled.length > 1) throw new Error("Es ist unklar, welcher der zwei Speicherplätze der aktuelle ist. Es wurde nichts verändert.");
  return { number: best ? best.number : 0, slot: filled[0], database: "unbekannt", recovered: true };
}

export async function writePointer(folder, previous, next) {
  const pointer = { slot: next.slot, database: next.database, number: (previous ? previous.number : 0) + 1 };
  const access = await (await folder.getFileHandle(pointerFile(pointer.number), { create: true })).createSyncAccessHandle();
  try {
    const bytes = new TextEncoder().encode(JSON.stringify(pointer));
    access.truncate(0);
    if (access.write(bytes, { at: 0 }) !== bytes.length) throw new Error("Auf dem Gerät ist zu wenig Platz frei.");
    access.flush();
  } finally { access.close(); }
  try { await folder.removeEntry(FIRST); } catch { /* not there */ }
  return pointer;
}

export async function openSlot(folder, slot) {
  const found = {};
  try {
    for (const name of [DATABASE, JOURNAL]) {
      found[name] = await (await folder.getFileHandle(`${slot}-${name}`, { create: true })).createSyncAccessHandle();
    }
  } catch (error) { closeSlot(found); throw error; }
  return found;
}

export function closeSlot(handles) { for (const access of Object.values(handles)) access.close(); }

/** Switch from the slot of ``previous`` to ``next``. ``enter(slot)`` mounts a slot, ``carry()``
 * brings the user's data into the new one, ``leave()`` unmounts. If anything fails before the new
 * pointer stands, the previous slot is mounted again and its pointer stays. If even that fails, the error is
 * marked ``fatal``: the Studio must not go on without its store. */
export async function moveOver(folder, previous, next, { enter, leave, carry }) {
  let pointer;
  leave();
  try {
    await enter(next.slot);
    await carry();
    pointer = await writePointer(folder, previous, next);
  } catch (error) {
    try {
      leave();
      // The failed write may have reached the disk after all: only the previous pointer may stay.
      await folder.removeEntry(pointerFile(previous.number + 1)).catch((missing) => { if (missing.name !== "NotFoundError") throw missing; });
      await enter(previous.slot);
      return { pointer: previous, error };
    } catch (second) { throw Object.assign(second, { fatal: true }); }
  }
  try {
    // The old pointer goes before its slot is emptied: it must never be the only readable one.
    if (previous.number) await folder.removeEntry(pointerFile(previous.number));
    const old = await openSlot(folder, previous.slot);
    try { for (const access of Object.values(old)) access.truncate(0); } finally { closeSlot(old); }
  } catch (error) { console.warn("studio-web: alter Speicherplatz bleibt belegt", error); }
  return { pointer, error: null };
}
