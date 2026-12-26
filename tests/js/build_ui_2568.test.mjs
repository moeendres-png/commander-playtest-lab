import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = (name) => readFileSync(new URL(`../../src/commander_lab/studio/static/${name}`, import.meta.url), "utf8");
const app = read("app.js");
// One top-level function of a page script, cut at its closing brace in column 0.
function cut(source, name) {
  const at = source.search(new RegExp(`^(async )?function ${name}\\(`, "m"));
  assert.ok(at >= 0, `${name} not found`);
  return source.slice(at, source.indexOf("\n}\n", at) + 3);
}
const later = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return { promise, resolve, reject }; };
const tick = () => new Promise((resolve) => setImmediate(resolve));

test("an engine check belongs to the variant it was run for (R5-build-ui-03)", async () => {
  const answers = [];
  const state = { decks: [{ deck_id: "d", branches: [{ branch: "main", revision_id: "r1" }, { branch: "b", revision_id: "r2" }] }],
    deckId: "d", branch: "main", changeSeq: 0, savedSeq: 0, byId: new Map(), list: new Map() };
  const noop = () => {};
  const context = { state, loadSeq: 1, api: (path) => {
    if (path === "/api/engine-check") { const answer = later(); answers.push(answer); return answer.promise; }
    if (path.endsWith("/draft")) return Promise.resolve({ draft: null });
    return Promise.resolve(path.includes("play-notes") ? [] : { revision_id: "r2", cards: [] });
  }, entries: () => [], renderDeck: noop, fail: noop, ensureUnownedLoadedFor: async () => {}, loadPool: async () => {},
    withCollectionIds: (cards) => cards, requireEditableList: noop, useCards: noop, bindTamAbilityDeck: noop,
    rememberVariant: noop, renderDeckSelects: noop, renderSaveState: noop, renderAll: noop };
  const page = runInNewContext(`${cut(app, "runEngineCheck")}${cut(app, "loadBranchNow")}({ runEngineCheck, loadBranchNow })`, context);

  const first = page.runEngineCheck();
  answers[0].resolve({ status: "PASS" });
  await first;
  assert.equal(state.engineCheck.result.status, "PASS");
  await page.loadBranchNow(1, "d", "b", 0);
  assert.equal(state.engineCheck, null, "the passed result of main must not show for variant b");

  const second = page.runEngineCheck(); // on b, answers only after the switch back
  await page.loadBranchNow(1, "d", "main", 0);
  answers[1].resolve({ status: "PASS" });
  await second;
  assert.equal(state.engineCheck, null, "a late answer for another variant is dropped");
});

test("a tier list that cannot load says so and offers a retry (R5-build-ui-01)", () => {
  const tier = read("tierliste.js");
  const body = { replaceChildren(...children) { this.children = children; } };
  const toasts = [];
  let reloads = 0;
  const context = { state: {}, $: () => body, h: (tag, props, ...children) => ({ tag, props, children }),
    tierCopy: (en) => en, tierError: (error) => error.detail, fail: (error) => toasts.push(error), closeModal() {},
    COMMANDER: "Chulane", location: { reload: () => reloads++ } };
  const failed = runInNewContext(`${cut(tier, "tierInitFailed")}tierInitFailed`, context);
  failed({ status: 404, detail: "commander not in the collection: Chulane" });
  assert.equal(body.children.length, 1, "the busy card must be replaced");
  const card = body.children[0];
  assert.match(JSON.stringify(card), /collection import/);
  card.children.find((item) => item?.tag === "button").props.onclick();
  assert.equal(reloads, 1);
  assert.equal(toasts.length, 1);
  body.children = null;
  context.state.data = { cards: [] };
  failed({ status: 500, detail: "boom" });
  assert.equal(body.children, null, "a loaded table stays on screen");
  assert.match(tier, /init\(\)\.catch\(tierInitFailed\)\.finally\(endTierInitBusy\)/);
});

// The card window with stand-in nodes: enough to type, click a button and look at the fields again.
function cardWindow(api) {
  const made = [], failures = [];
  const h = (tag, props, ...children) => { const node = { tag, props: props || {}, children: children.flat(9), value: "", isConnected: true }; made.push(node); return node; };
  const box = { replaceChildren() { for (const node of made) node.isConnected = false; }, append() {} };
  const modal = { hidden: true };
  const noop = () => {};
  const state = { cohorts: [], commanderIds: [], universe: null, subset: null };
  const context = { state, h, api, $: (id) => (id === "modal" ? modal : box), image: () => h("img"), cardImageUrl: () => "",
    buildCopy: (en) => en, buildNum: String, buildError: (e) => e.message, StudioUI: { fail: (e) => failures.push(e) }, renderPool: noop,
    renderLabelFilter: noop, labelList: (text) => text.split(",").map((s) => s.trim()).filter(Boolean), qty: () => 0, visibleCohortEntries: () => [],
    mana: () => "", tierMark: () => "", collectionNote: () => "", buildSimStatus: () => "", ratingSummaryText: () => "",
    unownedReasonsText: () => "", allocationDetail: () => null, maxCopies: () => 1, add: noop, closeModal: noop, COMMANDER: "c",
    activeScope: () => null, renderSwapBox: noop, renderDuelBox: noop, renderCardTrendBox: noop, showStrengthBreakdown: noop,
    StudioKartenverstaendnis: { fill: noop, fillV4: noop }, StudioCommander: { query: "" } };
  const asked = [], reply = { discard: true };
  context.window = { confirm: (text) => { asked.push(text); return reply.discard; } };
  const extra = ["keepTypedNote", "closeModal"].filter((name) => app.includes(`\nfunction ${name}(`)).map((name) => cut(app, name)).join("");
  const [open, close] = runInNewContext(`${app.match(/^let markQueue.*$/m)[0]}\n${extra}${cut(app, "openCard")}[openCard, closeModal]`, context);
  const fields = () => ({ note: made.findLast((n) => n.tag === "textarea"), labels: made.findLast((n) => n.props.id === "card-labels") });
  const press = (label) => made.findLast((n) => n.tag === "button" && n.children.includes(label)).props.onclick();
  return { open, close, fields, press, modal, failures, state, asked, reply };
}
const sample = () => ({ card_id: "x", name: "X", note: "old", labels: [], favorite: false, excluded: false, basic: true, roles: [] });
const stored = (path, method, body) => (path.includes("?") ? new Promise(() => {}) : Promise.resolve(path.endsWith("/labels") ? { labels: body.labels } : {}));

test("a typed note survives the re-render after another button (R5-build-ui-07)", async () => {
  const page = cardWindow(stored), card = sample();
  page.open(card);
  page.fields().note.value = "typed, not saved";
  page.fields().labels.value = "ramp ,draw";
  page.press("☆ Favorite");
  await tick();
  assert.equal(page.fields().note.value, "typed, not saved");
  assert.equal(page.fields().labels.value, "ramp ,draw");
  page.press("Save labels");
  await tick();
  assert.equal(page.fields().note.value, "typed, not saved", "saving the labels keeps the note");
  assert.equal(page.fields().labels.value, "ramp, draw", "saved labels read as stored");
  page.modal.hidden = true; // closed: the unsaved text is given up
  page.open(card);
  assert.equal(page.fields().note.value, "old");
});

for (const [loader, extra, cache] of [["loadSimilarDecks", "similarCacheKey", "similarDecks"], ["loadLandAdvisor", null, "landAdvisor"]]) {
  test(`${loader}: an older answer never replaces the newer one (R5-build-ui-02)`, async () => {
    const answers = [];
    const state = { changeSeq: 0, cohort: "all", list: new Map() };
    const load = runInNewContext(`${extra ? cut(app, extra) : ""}${cut(app, loader)}${loader}`, { state, COMMANDER: "c", entries: () => [],
      api: () => { const answer = later(); answers.push(answer); return answer.promise; }, renderDeck() {}, fail() {}, $: () => null });
    load();
    state.changeSeq = 1;
    load();
    answers[1].resolve("new");
    await tick();
    answers[0].resolve("old");
    await tick();
    assert.equal(state[cache].data, "new");
    load();
    assert.equal(answers.length, 2, "the current figures are not asked for again");
    state[cache] = { key: "other view", data: "x" }; // the one-page overview fills the same slot
    load();
    assert.equal(answers.length, 3, "a slot overwritten elsewhere is loaded again");
  });
}

test("a list replaced without an edit gets fresh figures (R5-build-ui-04)", async () => {
  const answers = [];
  const state = { changeSeq: 0, cohort: "all", list: new Map(), byId: new Map([["a", {}]]) };
  const page = runInNewContext(`${cut(app, "useCards")}${cut(app, "similarCacheKey")}${cut(app, "loadLandAdvisor")}({ useCards, loadLandAdvisor, similarCacheKey })`, {
    state, entries: () => [], toast() {}, renderDeck() {}, fail() {}, $: () => null,
    api: () => { const answer = later(); answers.push(answer); return answer.promise; } });
  page.loadLandAdvisor();
  answers[0].resolve("old list");
  await tick();
  const before = page.similarCacheKey();
  page.useCards([{ card_id: "a", quantity: 1, zone: "main" }]); // adoption, undo, another tab's draft
  assert.equal(state.changeSeq, 0, "nothing is unsent");
  page.loadLandAdvisor();
  assert.equal(answers.length, 2);
  assert.notEqual(page.similarCacheKey(), before);
  // the one-page overview shares these slots and must build the same kind of key
  assert.match(read("overview.js"), /const cacheKey = .*deps\.changeSeq\}\|\$\{deps\.listGen \|\| 0\}\|/);
  assert.match(app, /changeSeq: state\.changeSeq,\s+listGen: state\.listGen,/);
});

test("a lost connection keeps the paired monitor polling and says so (R5-build-ui-06)", async () => {
  const timers = [];
  let fails = 1;
  const state = { activePaired: { series_id: "s", status: "running" }, tab: "list" };
  const poll = runInNewContext(`${cut(app, "pollPaired")}pollPaired`, { state, console: { warn() {} }, clearTimeout() {},
    setTimeout: (run) => timers.push(run),
    api: async () => { if (fails-- > 0) throw new Error("Failed to fetch"); return { series_id: "s", status: "running" }; } });
  poll("s");
  await timers[0]();
  assert.equal(timers.length, 2, "the next poll is armed");
  assert.equal(state.activePaired.pollError, true);
  await timers[1]();
  assert.equal(state.activePaired.pollError, undefined);
  assert.match(read("paired.js"), /job\.pollError \? h\("p", \{ class: "note warn", id: "paired-monitor-poll-error" \}/);
});

test("a failed overview request is named as failed, not as still loading (R5-build-ui-05)", async () => {
  let fails = true, renders = 0;
  const made = [];
  const h = (tag, props, ...children) => { const node = { tag, props: props || {}, children: children.flat(9), isConnected: true }; node.append = () => {}; node.replaceChildren = (...next) => { node.children = next; }; made.push(node); return node; };
  const boxes = { "modal-box": h("div"), modal: { hidden: true } };
  const context = { StudioUI: { num: String, numFlex: String, pct: String }, document: { getElementById: (id) => boxes[id] }, window: {} };
  const render = runInNewContext(`${read("overview.js")}\nrenderDeckOverview`, context);
  const api = async () => { if (fails) throw new Error("boom"); return { bracket: null, remedies: [], layers: [] }; };
  const deps = { h, api, entries: () => [], fail() {}, token: () => 1, isCurrent: () => true, cohortName: String, roleName: String, openCard() {},
    shape: null, reference: {}, deckCards: () => [], commanderCards: () => [], deckRoles: {}, pool: [], small: 30, cohort: "all", combos: null,
    issues: [], dirty: false, deckTotal: () => 0, qty: () => 0, bars: () => h("div"), commander: "c", rerender: () => renders++,
    getLandAdvisor: () => null, setLandAdvisor() {}, getCastability: () => null, setCastability() {}, getDeckFacts: () => null, setDeckFacts() {},
    getDeckDoctor: () => null, setDeckDoctor() {}, getLayers: () => null, setLayers() {} };
  const body = h("div");
  let root;
  body.append = (node) => { root = node; };
  await render(body, deps);
  const shown = JSON.stringify(root);
  assert.doesNotMatch(shown, /Loading bracket|Loading data gaps|Checking for differences|loading or unavailable/);
  assert.equal(shown.match(/Not available: the request failed\./g).length, 5);
  made.findLast((n) => n.tag === "button" && n.children.includes("Try again")).props.onclick();
  assert.equal(renders, 1);

  // the expanded view opened while loading is filled when the answers arrive
  fails = false;
  const done = render(body, deps);
  made.findLast((n) => n.tag === "button" && n.children.includes("Expand view")).props.onclick();
  await done;
  assert.match(JSON.stringify(boxes["modal-box"].children), /Addressing gaps/);
  assert.doesNotMatch(JSON.stringify(boxes["modal-box"].children), /Checking for differences/);
});

test("a card name with a colon is a plain search, not an unknown field (R5-build-ui-19)", () => {
  const context = { module: { exports: {} } };
  context.window = context;
  const search = runInNewContext(`${read("search.js")}\nStudioSearch`, context);
  const card = { name: "Summon: Bahamut", type_line: "Creature", text: "" };
  assert.notEqual(search.rank(card, "Summon: Bahamut"), null);
  assert.equal(search.rank({ name: "Sol Ring", type_line: "Artifact", text: "" }, "Summon: Bahamut"), null);
  assert.equal(search.rank(card, "foo:bar"), null, "a field with a value is still refused");
});

test("the deck browser keeps the newest answer (R5-build-ui-26)", async () => {
  const decks = read("decks.js");
  const answers = [], rendered = [];
  const node = { value: "", checked: false, replaceChildren() {} };
  const state = {};
  const context = { state, $: () => node, StudioUI: { loading: () => "" }, copy: (en) => en, parseCardList: () => [], URLSearchParams,
    api: () => { const answer = later(); answers.push(answer); return answer.promise; }, renderBrowser: () => rendered.push(state.data), h: () => ({}), deckBrowserError: String };
  const load = runInNewContext(`${decks.match(/^let browserTicket.*$/m)?.[0] || ""}\n${cut(decks, "loadBrowser")}loadBrowser`, context);
  const first = load(), second = load();
  answers[1].resolve("new");
  await second;
  answers[0].resolve("old");
  await first;
  assert.deepEqual(rendered, ["new"]);
  assert.match(cut(decks, "openDeckDetail"), /api\(`\/api\/deck-browser\/[^\n]*\n\s*if \(mine !== detailTicket\) return;/);
});

test("a mark that could not be saved is not shown as saved (R5-build-ui-08)", async () => {
  const sent = [];
  let fails = true;
  const page = cardWindow((path, method, body) => { if (path.includes("?")) return new Promise(() => {}); sent.push(body); return fails ? Promise.reject(new Error("no")) : Promise.resolve({}); });
  const card = sample();
  page.open(card);
  page.press("☆ Favorite");
  await tick();
  assert.equal(card.favorite, false);
  assert.equal(page.failures.length, 1);
  fails = false;
  page.press("☆ Favorite");
  page.press("Exclude"); // before the first answer: must not undo the favorite
  await tick();
  assert.deepEqual([card.favorite, card.excluded, sent.at(-1).favorite], [true, true, true]);
});

test("an older card trend never replaces the newer one (R5-build-ui-09)", async () => {
  const answers = [];
  const state = { cardTrendDays: 30, cardTrendSource: "a" };
  const load = runInNewContext(`${cut(app, "loadCardTrend")}loadCardTrend`, { state, StudioCommander: { query: "" }, StudioUI: {}, $: () => null, renderPool() {},
    api: () => { const answer = later(); answers.push(answer); return answer.promise; } });
  const first = load();
  state.cardTrendReq = null; // the settings changed
  const second = load();
  answers[1].resolve({ tag: "new" });
  await second;
  answers[0].resolve({ tag: "old" });
  await first;
  assert.equal(state.cardTrend.tag, "new");
});

test("a failed history or series request is reported (R5-build-ui-10)", async () => {
  const failures = [];
  const open = runInNewContext(`${cut(app, "openSeriesFromHistory")}openSeriesFromHistory`, { state: {}, closeModal() {}, renderDeck() {},
    api: async () => { throw new Error("no"); }, fail: (error) => failures.push(error.message) });
  await open("s");
  assert.deepEqual(failures, ["no"]);
  assert.match(app, /\$\("history"\)\.addEventListener\("click", \(\) => showHistory\(\)\.catch\(fail\)\);/);
});

test("a card panel that could not load can be closed (R5-build-ui-16)", async () => {
  let shown = [], closed = 0;
  const content = { replaceChildren(...nodes) { shown = nodes; }, append(node) { shown.push(node); }, contains: () => true, focus() {} };
  const modal = { hidden: true };
  const open = runInNewContext(`${cut(read("tierliste.js"), "openCard")}openCard`, { state: { modalTicket: 0, view: "global" }, COMMANDER: "c", closeModal: () => closed++, hideRowPreview() {},
    $: (id) => ({ modal, "modal-box": content }[id] || null), document: { activeElement: null, body: { classList: { add() {} } } },
    h: (tag, props, ...children) => ({ tag, props, children }), tierCopy: (en) => en, tierError: (error) => error.message,
    api: async () => { throw new Error("no"); } });
  await open({ card_id: "x", name: "X" });
  assert.doesNotMatch(JSON.stringify(shown), /Loading/);
  shown.flatMap((n) => [n, ...n.children]).find((n) => n?.tag === "button").props.onclick();
  assert.equal(closed, 1);
});

test("an older role audit never replaces the newer one (R5-build-ui-18)", async () => {
  const answers = [];
  const state = { view: "global" };
  const load = runInNewContext(`${cut(read("tierliste.js"), "loadRoleAudit")}loadRoleAudit`, { state, COMMANDER: "c", renderRoleAuditPanel() {},
    api: () => { const answer = later(); answers.push(answer); return answer.promise; } });
  const first = load();
  state.view = "commander";
  const second = load();
  answers[1].resolve("new");
  await second;
  answers[0].resolve("old");
  await first;
  assert.equal(state.roleAudit, "new");
});

test("an older sample hand never replaces the newer one (R5-build-ui-23)", async () => {
  const cast = read("castability.js");
  const at = cast.indexOf("  async function loadSampleHand()");
  const source = `${cast.match(/^ *let handTicket.*$/m)?.[0] || ""}\n${cast.slice(at, cast.indexOf("\n  }\n", at) + 4)}`;
  const answers = [], shown = [];
  const load = runInNewContext(`${source}loadSampleHand`, { st: {}, token: 1, handSection: { replaceChildren() {} }, renderSampleHandUI: (hand) => shown.push(hand),
    deps: { entries: () => [], isCurrent: () => true, api: () => { const answer = later(); answers.push(answer); return answer.promise; } } });
  const first = load(), second = load();
  answers[1].resolve("new");
  await second;
  answers[0].resolve("old");
  await first;
  assert.deepEqual(shown, ["new"]);
});

test("a late build list leaves another window alone (R5-build-ui-29)", async () => {
  const box = { shown: [], replaceChildren(...nodes) { for (const n of this.shown) n.isConnected = false; this.shown = nodes; } };
  const modal = { hidden: true };
  const answer = later();
  const show = runInNewContext(`${cut(read("buildlist.js"), "showBuildList")}showBuildList`, { buildlistGerman: false, document: { getElementById: (id) => (id === "modal" ? modal : box) } });
  const done = show({ h: (tag, props, ...children) => ({ tag, props, children, isConnected: true }), api: () => answer.promise, entries: () => [], state: {}, fail() {} });
  box.replaceChildren("card window");
  answer.reject(new Error("no"));
  await done;
  assert.deepEqual(box.shown, ["card window"]);
});

test("an unreadable allocation is unknown, not free (R5-build-ui-30)", async () => {
  const h = (tag, props, ...children) => ({ tag, props, children });
  const context = { StudioUI: { num: String } };
  const page = runInNewContext(`${read("allocation.js")}\n({ loadAllocation, unallocatedCopies, allocationDetail })`, context);
  await page.loadAllocation(async () => { throw new Error("no"); });
  assert.equal(page.unallocatedCopies({ card_id: "x", available: 3 }), "unknown");
  assert.match(JSON.stringify(page.allocationDetail(h, { card_id: "x", available: 3 })), /Copy allocation is unknown/);
  await page.loadAllocation(async () => ({ cards: {} }));
  assert.equal(page.unallocatedCopies({ card_id: "x", available: 3 }), 3);
});

test("a clicked series that cannot be loaded says so (R5-build-ui-31)", async () => {
  const sim = read("simulieren.js");
  const at = sim.indexOf("  async function show(id");
  const source = `${sim.slice(at, sim.indexOf("\n    if (state.shown !== id) return;\n    const key", at))}\n  }\n`;
  const failures = [], timers = [];
  let status = 404;
  const state = { drawn: "key of a", batch: { batch_id: "a", status: "running" } };
  const show = runInNewContext(`${source}show`, { state, running: (batch) => batch.status === "running", fail: (error) => failures.push(error.status),
    clearTimeout() {}, setTimeout: (run) => timers.push(run), api: async () => { throw Object.assign(new Error("no"), { status }); } });
  await show("b");
  assert.deepEqual(failures, [404]);
  assert.equal(state.shown, "a", "the running series on screen keeps refreshing");
  assert.equal(timers.length, 1);
  status = 503;
  await show("a");
  assert.equal(failures.length, 1, "a passing fault of the shown series is retried silently");
  assert.equal(timers.length, 2);
});

for (const [button, what] of [["☆ Favorite", "mark"], ["Save labels", "labels"]]) {
  test(`a late ${what} answer does not reopen or replace the card window (R5-build-ui-07)`, async () => {
    const saves = [];
    const page = cardWindow((path, method, body) => {
      if (method !== "PUT") return new Promise(() => {});
      const answer = later(); saves.push(() => answer.resolve({ labels: body.labels })); return answer.promise;
    });
    const b = { ...sample(), card_id: "y", name: "Y" };
    page.open(sample());
    page.press(button);
    await tick();
    page.open(b);
    page.fields().note.value = "typed on Y";
    saves[0]();
    await tick();
    assert.equal(page.state.modalCardId, "y", "card window Y stays");
    assert.equal(page.fields().note.value, "typed on Y");
    page.press(button);
    await tick();
    page.reply.discard = true;
    page.close();
    saves[1]();
    await tick();
    assert.equal(page.modal.hidden, true, "a closed window stays closed");
  });
}

test("an unsaved note is only discarded after a question (R5-build-ui-07)", () => {
  const page = cardWindow(stored), b = { ...sample(), card_id: "y", name: "Y" };
  page.open(sample());
  page.close();
  page.open(sample());
  page.open(b);
  assert.equal(page.asked.length, 0, "nothing typed, nothing to ask");
  page.fields().note.value = "typed, not saved";
  page.reply.discard = false;
  page.close();
  assert.equal(page.modal.hidden, false);
  page.open(sample());
  assert.equal(page.state.modalCardId, "y");
  assert.equal(page.fields().note.value, "typed, not saved");
  page.open(b); // the same card again keeps the text without a question
  assert.equal(page.asked.length, 2);
  page.reply.discard = true;
  page.open(sample());
  assert.equal(page.state.modalCardId, "x");
  page.fields().note.value = "typed again";
  page.close();
  assert.equal(page.modal.hidden, true);
  page.close(); // already closed (Escape): no second question
  assert.equal(page.asked.length, 4);
});

for (const [button, field] of [["Save note", "note"], ["Save labels", "labels"]]) {
  test(`closing while the typed ${field} is being saved asks nothing (R5-build-ui-07)`, async () => {
    const saves = [];
    const page = cardWindow((path, method) => {
      if (method !== "PUT") return new Promise(() => {});
      const answer = later(); saves.push(answer); return answer.promise;
    });
    page.open(sample());
    page.fields()[field].value = "typed";
    page.press(button);
    await tick();
    page.press("Add to deck"); // redraws the window while the save is running
    page.close();
    assert.equal(page.asked.length, 0, "exactly this text is being saved");
    page.open(sample());
    page.fields()[field].value = "typed more";
    page.close();
    assert.equal(page.asked.length, 1, "other text is not saved by that request");
    saves[0].reject(new Error("no"));
    await tick();
    page.open(sample());
    page.fields()[field].value = "typed";
    page.close();
    assert.equal(page.asked.length, 2, "a failed save is no longer pending");
  });
}

test("a drawn land without known colours reads like the hand rows (R3a-build-03)", () => {
  const cast = read("castability.js");
  const at = cast.indexOf("  function renderSampleHandUI(");
  const h = (tag, props, ...children) => ({ tag, props, children: children.flat(9) });
  let shown;
  const render = runInNewContext(`${cast.slice(at, cast.indexOf("\n  }\n", at) + 4)}renderSampleHandUI`, { h, st: {}, castabilityGerman: true, StudioUI: { num: String }, deps: {},
    handSection: { replaceChildren(...nodes) { shown = nodes; } } });
  render({ extra_draws: [{ is_land: true, produced_colours: [], turn_drawn: 1, name: "L" }] });
  assert.match(JSON.stringify(shown), /Land \(farblos\/unbekannt\)/);
});
