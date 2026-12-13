import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const start = source.indexOf("function renderBatchEngineHint(");
assert.ok(start >= 0, "missing advisory preflight");
const snippet = source.slice(start, source.indexOf("function renderBatchSimulations(", start));

function mount() {
  const requests = [];
  const state = { tab: "sim" };
  const h = (tag, props, ...children) => ({ tag, ...props, children, isConnected: true, append(...nodes) { children.push(...nodes); } });
  const api = (...args) => new Promise((resolve, reject) => {
    requests.push({ args, resolve, reject });
  });
  const body = h("div", {});
  const batch = [];
  vm.runInNewContext(snippet + "\nrenderSimulations(body);", {
    state, h, body, api, renderBatchSimulations: node => batch.push(node),
  });
  const slot = body.children.find(node => node.id === "batch-engine-hint");
  assert.equal(body.children[body.children.indexOf(slot) + 1], batch[0]);
  const [status, refresh] = slot.children;
  assert.equal(status.role, "status");
  assert.equal(refresh.type, "button");
  assert.equal(requests.length, 1);
  assert.deepEqual(requests[0].args, ["/api/table"]);
  return { status, refresh, requests, state, batch };
}

const tick = () => new Promise(resolve => setImmediate(resolve));

test("missing and configured engine are advisory only, with a manual read and no launch", async () => {
  const { requests, status, refresh, batch } = mount();
  requests[0].resolve({ engine: { ready: false, reason: "private-path" } });
  await tick();
  assert.match(status.textContent, /XMage fehlt.*kein Serienstart/);
  assert.doesNotMatch(status.textContent, /private-path/);
  refresh.onclick();
  assert.deepEqual(requests[1].args, ["/api/table"]);
  assert.doesNotMatch(status.textContent, /fehlt/);
  requests[1].resolve({ engine: { ready: true } });
  await tick();
  assert.match(status.textContent, /Laufzeit nicht geprüft/);
  assert.equal(requests.length, 2);
  assert.equal(batch.length, 1);
});

test("incomplete responses and read failures stay unknown", async () => {
  for (const payload of [null, {}, { engine: null }, { engine: { ready: "false" } }, { engine: { ready: 1 } }, new Error("private-path")]) {
    const { requests, status } = mount();
    if (payload instanceof Error) requests[0].reject(payload);
    else requests[0].resolve(payload);
    await tick();
    assert.match(status.textContent, /unbekannt/);
    assert.doesNotMatch(status.textContent, /private-path|fehlt|erkannt/);
  }
});

test("late replies cannot replace a newer check, update a detached view or outlive SIMULATE", async () => {
  for (const reason of ["refresh", "detach", "route"]) {
    const { requests, status, state, refresh } = mount();
    if (reason === "refresh") {
      refresh.onclick();
      requests[1].resolve({ engine: { ready: true } });
      await tick();
    } else if (reason === "detach") status.isConnected = false;
    else state.tab = "list";
    const before = status.textContent;
    requests[0].resolve({ engine: { ready: false } });
    await tick();
    assert.equal(status.textContent, before);
    if (reason !== "refresh") {
      refresh.onclick();
      assert.equal(requests.length, 1);
    }
  }
});
