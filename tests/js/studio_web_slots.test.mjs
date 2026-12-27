// The two slots of the web version (integrations/studio_web/slots.js) on a folder in memory.
import assert from "node:assert/strict";
import { test } from "node:test";
import { DATABASE, moveOver, openSlot, readPointer, writePointer } from "../../integrations/studio_web/slots.js";

const missing = () => Object.assign(new Error("missing"), { name: "NotFoundError" });

function memoryFolder() {
  const files = new Map();
  const broken = new Set();
  return {
    files, broken,
    put(name, text) { files.set(name, new TextEncoder().encode(text)); },
    async getFileHandle(name, { create = false } = {}) {
      if (!files.has(name)) { if (!create) throw missing(); files.set(name, new Uint8Array(0)); }
      return {
        async getFile() { const data = files.get(name); return { size: data.length, text: async () => new TextDecoder().decode(data) }; },
        async createSyncAccessHandle() {
          if (broken.has(`open ${name}`)) throw new Error("busy");
          return {
            truncate(size) { files.set(name, files.get(name).slice(0, size)); },
            write(bytes) { if (broken.has(`write ${name}`)) throw new Error("full"); files.set(name, bytes.slice()); return bytes.length; },
            flush() { if (broken.has(`flush ${name}`)) throw new Error("late"); },
            close() {},
          };
        },
      };
    },
    async removeEntry(name) { if (!files.delete(name)) throw missing(); },
  };
}

const slotDatabase = (slot) => `${slot}-${DATABASE}`;

async function used() {
  const folder = memoryFolder();
  folder.put(slotDatabase("a"), "decks");
  const pointer = await writePointer(folder, null, { slot: "a", database: "v1" });
  return { folder, pointer };
}

function steps(folder, { fail = null } = {}) {
  const log = [];
  return {
    log,
    enter: async (slot) => { await openSlot(folder, slot); if (fail === `enter ${slot}`) throw new Error(fail); log.push(`enter ${slot}`); },
    leave: () => log.push("leave"),
    carry: () => { if (fail === "carry") throw new Error(fail); folder.put(slotDatabase("b"), "decks in b"); log.push("carry"); },
  };
}

test("an untouched device has no pointer, also after a cut-off first download", async () => {
  const folder = memoryFolder();
  assert.equal(await readPointer(folder), null);
  folder.put(slotDatabase("a"), "half");
  assert.equal(await readPointer(folder), null);
});

test("the pointer of the first published version is still read", async () => {
  const folder = memoryFolder();
  folder.put("state.json", '{"slot":"b","database":"v0"}');
  folder.put(slotDatabase("b"), "decks");
  folder.put(slotDatabase("a"), "new");
  const old = await readPointer(folder);
  assert.deepEqual(old, { number: 0, slot: "b", database: "v0" });
  await writePointer(folder, old, { slot: "a", database: "v1" });
  assert.equal(folder.files.has("state.json"), false);
  assert.equal((await readPointer(folder)).slot, "a");
});

test("a spoiled pointer never makes a used device look empty", async () => {
  const folder = memoryFolder();
  folder.put("state.json", "");
  folder.put(slotDatabase("b"), "decks");
  assert.deepEqual(await readPointer(folder), { number: 0, slot: "b", database: "unbekannt", recovered: true });
  folder.put(slotDatabase("a"), "also");
  await assert.rejects(readPointer(folder), /nichts verändert/);
});

test("a cut-off pointer write leaves the one before", async () => {
  const { folder, pointer } = await used();
  folder.put(slotDatabase("b"), "decks in b");
  const second = await writePointer(folder, pointer, { slot: "b", database: "v2" });
  assert.equal((await readPointer(folder)).slot, "b");
  folder.put("state-1.json", '{"slot":"a","da');
  assert.equal(second.number, 2);
  assert.deepEqual(await readPointer(folder), pointer);
});

test("the move ends in the new slot and empties the old one", async () => {
  const { folder, pointer } = await used();
  const moved = await moveOver(folder, pointer, { slot: "b", database: "v2" }, steps(folder));
  assert.equal(moved.error, null);
  assert.deepEqual(await readPointer(folder), moved.pointer);
  assert.equal(moved.pointer.slot, "b");
  assert.equal(folder.files.get(slotDatabase("a")).length, 0);
});

for (const spoil of ["", null]) {
  test(`a newest pointer that is ${spoil === null ? "missing" : "spoiled"} after a move still leads to the decks`, async () => {
    const { folder, pointer } = await used();
    await moveOver(folder, pointer, { slot: "b", database: "v2" }, steps(folder));
    folder.put("state-2.json", JSON.stringify(pointer)); // even if the old pointer had stayed
    if (spoil === null) folder.files.delete("state-1.json"); else folder.put("state-1.json", spoil);
    const found = await readPointer(folder);
    assert.equal(found.slot, "b");
    assert.equal(found.recovered, true);
    // Written back, a later cut-off download into the free slot does not make it unclear again.
    const again = await writePointer(folder, found, found);
    folder.put(slotDatabase("a"), "half");
    assert.deepEqual(await readPointer(folder), again);
    assert.equal(again.recovered, undefined);
  });
}

test("the old pointer is gone before its slot is emptied", async () => {
  const { folder, pointer } = await used();
  await moveOver(folder, pointer, { slot: "b", database: "v2" }, steps(folder));
  assert.equal(folder.files.has("state-2.json"), false);
});

for (const fail of ["enter b", "carry"]) {
  test(`a move that fails at "${fail}" goes back with the decks in place`, async () => {
    const { folder, pointer } = await used();
    const plan = steps(folder, { fail });
    const moved = await moveOver(folder, pointer, { slot: "b", database: "v2" }, plan);
    assert.equal(moved.error.message, fail);
    assert.equal(plan.log.at(-1), "enter a");
    assert.deepEqual(await readPointer(folder), pointer);
    assert.equal(new TextDecoder().decode(folder.files.get(slotDatabase("a"))), "decks");
  });
}

for (const kind of ["write", "flush"]) {
  test(`a pointer that fails at ${kind} does not name the new slot`, async () => {
    const { folder, pointer } = await used();
    folder.broken.add(`${kind} state-1.json`).add(`${kind} state-2.json`);
    const moved = await moveOver(folder, pointer, { slot: "b", database: "v2" }, steps(folder));
    assert.ok(moved.error);
    assert.deepEqual(await readPointer(folder), pointer);
  });
}

test("an old slot that cannot be emptied does not undo the move", async () => {
  const { folder, pointer } = await used();
  folder.broken.add(`open ${slotDatabase("a")}`);
  const moved = await moveOver(folder, pointer, { slot: "b", database: "v2" }, steps(folder));
  assert.equal(moved.error, null);
  assert.equal((await readPointer(folder)).slot, "b");
});

test("without a way back the move is fatal", async () => {
  const { folder, pointer } = await used();
  const plan = steps(folder, { fail: "carry" });
  const enter = plan.enter;
  plan.enter = async (slot) => { if (slot === "a") throw new Error("gone"); await enter(slot); };
  await assert.rejects(moveOver(folder, pointer, { slot: "b", database: "v2" }, plan), (error) => error.fatal === true);
});
