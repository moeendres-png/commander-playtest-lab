import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const daten = readFileSync(new URL("../../src/commander_lab/studio/static/daten.js", import.meta.url), "utf8");
const start = daten.indexOf("async function loadAll()");
const loadAllSource = daten.slice(start, daten.indexOf("\n}\n", start) + 3);
const SECTIONS = ["renderBridge", "renderSources", "renderCollection", "renderRoles", "renderCorpus",
  "renderLayersAndRecipes"];

test("every data section is rendered once per load (R5-build-ui-25)", async () => {
  const calls = [];
  const node = () => ({ value: "c", textContent: "", replaceChildren() {} });
  const context = {
    $: node, h: node, copy: (en) => en, nf: String,
    StudioCommander: { current: "c", shortName: (name) => name },
    StudioUI: { setControlsBusy() {}, createBusyView: () => ({ el: null, stop() {} }),
      request: () => Promise.resolve({}), fail: (message) => calls.push(message) },
  };
  for (const name of SECTIONS) context[name] = () => calls.push(name);
  await runInNewContext(`let loadTicket = 0;\n${loadAllSource}loadAll()`, context);
  assert.deepEqual([...calls].sort(), [...SECTIONS].sort());
});
