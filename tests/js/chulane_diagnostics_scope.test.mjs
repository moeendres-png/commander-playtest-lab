import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const root = new URL("../../src/commander_lab/studio/static/", import.meta.url);

const app = readFileSync(new URL("app.js", root), "utf8");
const diagnostic = readFileSync(new URL("chulane_diagnostics.js", root), "utf8");

function sourceBetween(source, first, last) {
  const start = source.indexOf(first);
  const end = source.indexOf(last, start);
  assert.ok(start !== -1 && end > start, `missing production code: ${first}`);
  return source.slice(start, end);
}

function fixture({ missing = false, foreignCommander = false, defer = false, virtualCommander = null, selectedCommanderIds = ["c"], wireCommanderIds = null } = {}) {
  const production = [
    sourceBetween(app, "function entries()", "let saveTimer"),
    sourceBetween(app, "function renderSaveState()", "let syncQueue ="),
    sourceBetween(app, "let syncQueue =", "// Another page"),
    sourceBetween(app, "async function adoptForeignDraft()", 'document.addEventListener("visibilitychange"'),
    sourceBetween(app, "function loadEnded()", "function loadRefused("),
    sourceBetween(app, "async function onDeckSelect()", "async function loadBranchNow("),
    sourceBetween(app, "async function ensureUnownedLoadedFor(", "let discardingStaleDraft"),
    sourceBetween(app, "async function loadBranchNow(", "// The saved state"),
    sourceBetween(app, "async function afterExperimentDecision(", "async function openSeriesFromHistory"),
    sourceBetween(app, "const cardsKey = ", "const DRAFT_CHANGED_TEXT"),
    app.includes("let chulaneSavedList = ")
      ? sourceBetween(app, "let chulaneSavedList = ", "function renderOverview(") : "",
    sourceBetween(app, "function renderOverview(", "// BUILD-only presentation adapter"),
    diagnostic,
  ].join("\n");
  const harness = `
    class Element {
      constructor(tag, props, children) { this.tag = tag; this.props = props; this.children = children; }
      append(...children) { this.children.push(...children); }
      replaceChildren(...children) { this.children = children; }
    }
    const h = (tag, props, ...children) => new Element(tag, props, children);
    const text = (value) => value instanceof Element ? value.children.map(text).join(" ")
      : Array.isArray(value) ? value.map(text).join(" ") : String(value ?? "");
    const body = h("main", {}), save = h("div", {});
    const deckSelect = { value: "d2" };
    const $ = (id) => id === "deck-select" ? deckSelect : id === "save-state" ? save
      : body.children.find((el) => el.props?.id === id);
    const COMMANDER = virtualCommander ?? "Chulane, Teller of Tales";
    const state = {
      commanderIds: [...selectedCommanderIds], byId: new Map([["c", { name: COMMANDER }], ["f", { name: "Forest" }]]),
      decks: ["d", "d2"].map((deck_id) => ({ deck_id, branches: [{ branch: "main", revision_id: "r1" }] })),
      renderToken: 0, tab: "state", deckId: null, changeSeq: 0, savedSeq: 0,
      list: new Map(),
    };
    for (const card_id of selectedCommanderIds) state.byId.set(card_id, { name: COMMANDER });
    if (virtualCommander) state.byId.delete("c");
    const exactWireIds = wireCommanderIds ?? [foreignCommander ? "other" : "c"];
    const cards = exactWireIds.map((card_id) => ({ card_id, zone: "commander", quantity: 1 }));
    cards.push({ card_id: "f", zone: "main", quantity: 1 });
    if (missing) cards.push({ card_id: "not-in-pool", zone: "main", quantity: 1 });
    let persistedCards = cards;
    let serverStamp = "start-stamp";
    let resolvePool = null, rejectPool = null, deferRead = false, finishRead = null;
    const requested = [], waiting = [], puts = [];
    let poolReads = 0, returnIncompletePool = false, deferPut = false, finishPut = null;
    const loadPool = async () => {
      poolReads += 1;
      if (returnIncompletePool || !persistedCards.some((card) => card.card_id === "u")) return;
      await new Promise((resolve, reject) => {
        resolvePool = () => { state.byId.set("u", { name: "Synthetic fixture" }); resolve(); };
        rejectPool = () => reject(new Error("pool unavailable"));
      });
    };
    const api = async (path, method, data) => {
      if (path === "/api/revisions/r1") return { cards };
      if (path.includes("play-notes")) return [];
      if (path === "/api/check") return { issues: [], roles: {}, shape: { lands: 0, creatures: 0,
        types: {}, pips: {}, mana_sources: {}, curve: Object.fromEntries([...Array(8).keys()].map(i => [i, 0])) } };
      if (method === "PUT") {
        puts.push(data);
        if (rejectNextPut) {
          rejectNextPut = false;
          throw Object.assign(new Error("draft unavailable"), { status: 503 });
        }
        if (data.expected_updated_at !== serverStamp) throw Object.assign(new Error("conflict"), { status: 409 });
        if (deferPut) {
          deferPut = false;
          await new Promise((resolve) => { finishPut = resolve; });
        }
        if (receipt !== undefined) return receipt;
        persistedCards = data.cards;
        serverStamp = serverStamp === "new-stamp" ? "later-stamp" : "new-stamp";
        return { saved: true, updated_at: serverStamp };
      }
      if (path.endsWith("/draft")) {
        const response = { draft: { base_revision_id: "r1", updated_at: serverStamp, cards: persistedCards } };
        if (deferRead) {
          deferRead = false;
          return new Promise((resolve) => { finishRead = () => resolve(response); });
        }
        return response;
      }
      if (path === "/api/chulane-diagnostics") {
        requested.push(data);
        const result = { scope: data, coverage: { resolved_copies: persistedCards.reduce((sum, card) => sum + card.quantity, 0),
          total_copies: persistedCards.reduce((sum, card) => sum + card.quantity, 0), complete: true } };
        if (defer) return new Promise((resolve) => waiting.push(() => resolve(result)));
        return result;
      }
      throw new Error(path + method);
    };
    let loadSeq = 1, branchLoading = 0, loadFailed = false, failedTarget = null, committing = false;
    const renderDeckOverview = () => {}, buildCopy = (en) => en, StudioUI = { num: String, englishError: (error) => error.message };
    const fail = (error) => { throw error; };
    const cohortName = () => {}, roleName = () => {}, bars = () => {}, qty = () => {};
    const deckTotal = () => {}, add = () => {}, deckCards = () => {}, toast = () => {};
    const showHistory = async () => {}, loadDecks = async () => {}, closeModal = () => {};
    const activeTamAbilityDeck = () => false, document = { hidden: false };
    const flushLocal = async () => {};
    const bindTamAbilityDeck = () => {};
    const recheckTamAbilityScope = () => {}, renderHeader = () => {}, rememberVariant = () => {};
    const renderDeckSelects = () => {};
    function renderDeck() {
      ++state.renderToken;
      body.replaceChildren();
      if (state.tab === "state") renderOverview(body);
    }
    const renderAll = renderDeck;
    // Edits use production changed(); tests flush explicitly instead of waiting 500ms.
    let saveTimer = 0, rejectNextPut = false, receipt;
    const setTimeout = () => 1, clearTimeout = () => {};
  `;
  return new Function("missing", "foreignCommander", "defer", "virtualCommander", "selectedCommanderIds", "wireCommanderIds", harness + production + `
    return {
      async load() { await loadBranchNow(1, "d", "main", 0); },
      async reload() { return loadBranch({discardLocal:true}); },
      shown: () => text(body),
      main: () => [...state.list.entries()],
      requested, waiting, puts,
      adopt: () => afterExperimentDecision("adopted"),
      choose: onDeckSelect,
      foreign(rows, stamp = "foreign-stamp") {
        persistedCards = rows;
        serverStamp = stamp;
        return adoptForeignDraft();
      },
      holdNextRead() { deferRead = true; },
      finishRead: () => finishRead(),
      abortPool: () => rejectPool(),
      finishPool: () => resolvePool(),
      stamp: () => state.draftUpdatedAt,
      poolReads: () => poolReads,
      incompletePool() { returnIncompletePool = true; },
      persisted: () => persistedCards.map((card) => card.card_id),
      show(tab) { state.tab = tab; renderDeck(); },
      addUnresolvedCommander() {
        state.commanderIds.push("second");
        cards.push({ card_id: "second", zone: "commander", quantity: 1 });
      },
      sourceCards: () => [...cards],
      holdNextPut() { deferPut = true; },
      rejectPut() { rejectNextPut = true; },
      notice: () => save.textContent,
      saved: () => state.savedSeq,
      receipt(value) { receipt = value; },
      move(field) {
        if (field === "epoch") loadSeq += 1;
        else state[field] = "changed";
      },
      failedLoad() { loadFailed = true; renderSaveState(); return text(save); },
      finishPut: () => finishPut(),
      pending: () => state.needsDraftPut,
      edit(quantity = 2) {
        state.list.set("f", quantity);
        changed();
      },
      flush: () => syncDraftNow(),
    };
  `)(missing, foreignCommander, defer, virtualCommander, selectedCommanderIds, wireCommanderIds);
}
const settle = () => new Promise((resolve) => setImmediate(resolve));

test("does not call diagnostics for a partially projected or foreign-commander saved list", async () => {
  for (const flags of [{ missing: true }, { foreignCommander: true }]) {
    const f = fixture(flags);
    // An unprojectable claimed persisted draft must not bind its CAS receipt.
    if (flags.missing || flags.foreignCommander) {
      await assert.rejects(() => f.load(), /without losing cards/);
      assert.notEqual(f.stamp(), "start-stamp");
      assert.equal(f.requested.length, 0);
      continue;
    }
    await f.load();
    await settle();
    assert.deepEqual(f.main(), [["f", 1]]);
    assert.equal(f.requested.length, 0);
    assert.match(f.shown(), /Diagnostics unavailable/);
    assert.doesNotMatch(f.shown(), /Coverage:/);
  }
});

test("clears already-painted coverage when the comparison adoption makes the base stale", async () => {
  const f = fixture();
  await f.load();
  await settle();
  assert.match(f.shown(), /Coverage: 2 \/ 2/);
  await f.adopt();
  assert.match(f.shown(), /Diagnostics unavailable/);
  assert.doesNotMatch(f.shown(), /Coverage:/);
  assert.equal(f.requested.length, 1);
});

test("leaves no late coverage after a stale transition", async () => {
  const f = fixture({ defer: true });
  await f.load();
  assert.equal(f.waiting.length, 1);
  await f.adopt();
  f.waiting[0]();
  await settle();
  assert.match(f.shown(), /Diagnostics unavailable/);
  assert.doesNotMatch(f.shown(), /Coverage:/);
});

test("awaits a current confirmed draft PUT before using the submitted list and returned stamp", async () => {
  const f = fixture();
  await f.load();
  await settle();
  f.edit();
  assert.match(f.shown(), /Diagnostics unavailable/);
  assert.equal(f.requested.length, 1);
  await f.flush();
  await settle();
  assert.equal(f.requested.length, 2);
  assert.deepEqual([f.requested[1].kind, f.requested[1].draft_stamp], ["draft", "new-stamp"]);
  assert.match(f.shown(), /Coverage: 3 \/ 3/);
});

test("cannot adopt a remote draft stamp before projecting the complete list or after projection fails", async () => {
  const f = fixture();
  await f.load();
  await settle();
  const foreign = f.foreign([...f.sourceCards(), { card_id: "u", zone: "main", quantity: 1 }]);
  await settle();
  assert.equal(f.stamp(), "start-stamp");
  assert.match(f.shown(), /Diagnostics unavailable/);
  assert.doesNotMatch(f.shown(), /Coverage:/);
  f.abortPool();
  await foreign;
  assert.equal(f.stamp(), "start-stamp");
  assert.doesNotMatch(f.shown(), /Coverage:/);
  f.edit();
  await f.flush();
  assert.equal(f.puts.length, 1);
  assert.equal(f.puts[0].expected_updated_at, "start-stamp");
  assert.deepEqual(f.persisted(), ["c", "f", "u"]);
});

test("accepts a foreign stamp only with its fully projected list and refreshes the Overview", async () => {
  const f = fixture();
  await f.load();
  await settle();
  const foreign = f.foreign([...f.sourceCards(), { card_id: "u", zone: "main", quantity: 1 }]);
  await settle();
  assert.equal(f.stamp(), "start-stamp");
  f.finishPool();
  await foreign;
  await settle();
  assert.equal(f.stamp(), "foreign-stamp");
  assert.deepEqual(f.main(), [["f", 1], ["u", 1]]);
  assert.equal(f.requested.at(-1).draft_stamp, "foreign-stamp");
  assert.match(f.shown(), /Coverage: 3 \/ 3/);
  assert.deepEqual(f.puts, []);
});

test("preserves the prior stamp when a draft from another tab changes only the commander", async () => {
  const f = fixture();
  await f.load();
  await settle();
  f.show("list");
  await f.foreign([ { card_id: "other", zone: "commander", quantity: 1 }, f.sourceCards()[1] ]);
  assert.equal(f.stamp(), "start-stamp");
  f.show("state");
  assert.match(f.shown(), /Diagnostics unavailable/);
  assert.equal(f.requested.length, 1);
});

test("refreshes the saved scope when the outer deck switch finishes", async () => {
  const f = fixture();
  await f.load();
  await settle();
  await f.choose();
  await settle();
  assert.equal(f.requested.at(-1).deck_id, "d2");
  assert.match(f.shown(), /Coverage: 2 \/ 2/);
});

test("does not suppress a second unresolved commander before counting commander slots", async () => {
  const f = fixture();
  f.addUnresolvedCommander();
  await f.load();
  await settle();
  assert.equal(f.requested.length, 0);
  assert.match(f.shown(), /Diagnostics unavailable/);
});

test("adopts an exact foreign list despite an unowned virtual commander omitted from the owned pool", async () => {
  for (const virtualCommander of ["Tam, the Possibility", "Chulane, Teller of Tales"]) {
    const f = fixture({ virtualCommander });
    await f.load();
    await f.foreign(f.sourceCards().map((card) => card.zone === "main" ? {...card, quantity: 2} : card));
    await settle();
    assert.deepEqual(f.main(), [["f", 2]], virtualCommander);
    assert.equal(f.stamp(), "foreign-stamp", virtualCommander);
    assert.equal(f.puts.length, 0, virtualCommander);
    assert.equal(f.requested.length, 0, "an unverified commander must not receive diagnostics");
  }
});

test("an older foreign draft GET cannot roll back a newer accepted route receipt and editor", async () => {
  const f = fixture();
  await f.load();
  const threeForests = f.sourceCards().map((card) => card.zone === "main" ? {...card, quantity: 3} : card);
  const twoForests = f.sourceCards().map((card) => card.zone === "main" ? {...card, quantity: 2} : card);
  f.holdNextRead();
  const old = f.foreign(twoForests, "stamp-1");
  await f.foreign(threeForests, "stamp-2");
  f.finishRead();
  await old;
  await settle();
  assert.equal(f.stamp(), "stamp-2");
  assert.deepEqual(f.main(), [["f", 3]]);
  assert.match(f.shown(), /Coverage: 4 \/ 4/);
  assert.equal(f.puts.length, 0);
});

test("older hydration cannot clear a newer invalid-commander conflict or retain stale diagnostics", async () => {
  const f = fixture();
  await f.load();
  await settle();
  const old = f.foreign([...f.sourceCards(), {card_id:"u", zone:"main", quantity:1}], "stamp-1");
  await settle();
  await f.foreign(f.sourceCards().map((card) => card.zone === "commander" ? {...card, card_id:"other"} : card), "stamp-2");
  f.finishPool();
  await old;
  await settle();
  assert.equal(f.stamp(), "start-stamp");
  assert.deepEqual(f.main(), [["f", 1]]);
  assert.doesNotMatch(f.shown(), /Coverage:/);
  assert.equal(f.puts.length, 0);
});

test("repeated focus adopts the newest draft after one shared in-flight pool load", async () => {
  const f = fixture();
  await f.load();
  const older = [...f.sourceCards(), {card_id:"u", zone:"main", quantity:1}];
  const newer = older.map((card) => card.card_id === "f" ? {...card, quantity:3} : card);
  const a = f.foreign(older, "stamp-1");
  await settle();
  const b = f.foreign(newer, "stamp-2");
  await settle();
  assert.equal(f.poolReads(), 1);
  assert.equal(f.stamp(), "start-stamp");
  f.finishPool();
  await Promise.all([a, b]);
  await settle();
  assert.equal(f.stamp(), "stamp-2");
  assert.deepEqual(f.main(), [["f", 3], ["u", 1]]);
  assert.match(f.shown(), /Coverage: 5 \/ 5/);
  assert.equal(f.puts.length, 0);
});

test("a newer draft with no missing main cards does not wait on stale hydration", async () => {
  const f = fixture();
  await f.load();
  const older = [...f.sourceCards(), {card_id:"u", zone:"main", quantity:1}];
  const newer = f.sourceCards().map((card) => card.card_id === "f" ? {...card, quantity:3} : card);
  const a = f.foreign(older, "stamp-1");
  await settle();
  await f.foreign(newer, "stamp-2");
  assert.equal(f.poolReads(), 1);
  assert.equal(f.stamp(), "stamp-2");
  assert.deepEqual(f.main(), [["f", 3]]);
  await settle();
  assert.match(f.shown(), /Coverage: 4 \/ 4/);
  f.finishPool();
  await a;
  await settle();
  assert.match(f.shown(), /Coverage: 4 \/ 4/);
  assert.equal(f.puts.length, 0);
});

test("reloading an unavailable foreign draft cannot buy CAS authority on a lossy list", async () => {
  const f = fixture();
  await f.load();
  const foreign = f.foreign([...f.sourceCards(), {card_id:"u", zone:"main", quantity:1}], "persisted");
  await settle();
  f.abortPool();
  await foreign;
  f.incompletePool();
  await assert.rejects(() => f.reload(), /without losing cards/);
  assert.equal(f.poolReads(), 2, "reload retried the purchase pool despite the enabled toggle");
  assert.equal(f.stamp(), "start-stamp");
  f.edit();
  await f.flush();
  assert.equal(f.puts[0].expected_updated_at, "start-stamp");
  assert.deepEqual(f.persisted(), ["c", "f", "u"]);
  assert.doesNotMatch(f.shown(), /Coverage:/);
});

test("reloading rejects a persisted draft whose Commander differs from the original revision", async () => {
  const f = fixture();
  await f.load();
  await f.foreign(f.sourceCards().map((card) => card.zone === "commander" ? {...card, card_id:"other"} : card), "foreign");
  await assert.rejects(() => f.reload(), /without losing cards/);
  assert.equal(f.stamp(), "start-stamp");
  assert.deepEqual(f.main(), [["f", 1]]);
  assert.doesNotMatch(f.shown(), /Coverage:/);
});

test("draft and revision agreement cannot overwrite the alternate branch's or a partner's Commander", async () => {
  for (const flags of [
    { selectedCommanderIds: ["c"], wireCommanderIds: ["alt"] },
    { selectedCommanderIds: ["p1"], wireCommanderIds: ["p1", "p2"] },
  ]) {
    const f = fixture(flags);
    await assert.rejects(() => f.load(), /without losing cards/);
    assert.notEqual(f.stamp(), "start-stamp");
    assert.equal(f.requested.length, 0);
    assert.equal(f.puts.length, 0);
    assert.deepEqual(f.persisted(), [...flags.wireCommanderIds, "f"]);
  }
});

test("loads a different selected Commander or full partner projection without dropping Commander rows", async () => {
  for (const ids of [["alt"], ["p1", "p2"]]) {
    const f = fixture({ selectedCommanderIds:ids, wireCommanderIds:ids });
    await f.load();
    f.edit();
    await f.flush();
    assert.equal(f.puts[0].expected_updated_at, "start-stamp");
    assert.deepEqual(f.persisted(), [...ids, "f"]);
  }
});

test("an edit made during a successful draft PUT stays pending until saved separately", async () => {
  const f = fixture();
  await f.load();
  f.edit(2);
  f.holdNextPut();
  const first = f.flush();
  await settle();
  assert.equal(f.puts.length, 1);
  f.edit(3);
  f.finishPut();
  await first;
  assert.equal(f.pending(), true);
  assert.equal(f.notice(), "Draft not saved yet");
  assert.deepEqual(f.main(), [["f", 3]]);
  assert.equal(f.puts[0].cards.find((card) => card.card_id === "f").quantity, 2);

  await f.flush();
  assert.equal(f.pending(), false);
  assert.equal(f.puts.length, 2);
  assert.equal(f.puts[1].expected_updated_at, "new-stamp");
  assert.equal(f.puts[1].cards.find((card) => card.card_id === "f").quantity, 3);
});

test("an edit revokes draft confirmation immediately and a failed PUT cannot restore it", async () => {
  const f = fixture();
  await f.load();
  assert.match(f.notice(), /^Draft saved/);
  f.edit(2);
  assert.equal(f.notice(), "Draft not saved yet");
  f.rejectPut();
  await assert.rejects(() => f.flush(), /draft unavailable/);
  assert.equal(f.notice(), "Draft not saved yet");
  assert.equal(f.stamp(), "start-stamp");
  f.edit(3);
  await f.flush();
  assert.equal(f.stamp(), "new-stamp");
  assert.match(f.notice(), /^Draft saved/);
});

test("a malformed 2xx cannot confirm the edit, advance savedSeq or replace the CAS stamp", async () => {
  for (const invalid of [null, {}, {updated_at:"next"}, {saved:false, updated_at:"next"},
    {saved:1, updated_at:"next"}, {saved:true}, {saved:true, updated_at:123},
    {saved:true, updated_at:" "}, {saved:true, updated_at:"start-stamp"},
    {saved:true, updated_at:" start-stamp "}]) {
    const f = fixture();
    await f.load();
    const before = f.saved();
    f.edit(2);
    f.receipt(invalid);
    await assert.rejects(() => f.flush(), /Draft save not confirmed/);
    assert.equal(f.saved(), before);
    assert.equal(f.pending(), true);
    assert.equal(f.notice(), "Draft not saved yet");
    assert.equal(f.stamp(), "start-stamp");
    assert.match(f.failedLoad(), /Draft not saved yet/);
    assert.doesNotMatch(f.failedLoad(), /Changes are still saved/);
    f.receipt(undefined);
    await f.flush();
    assert.equal(f.puts[1].expected_updated_at, "start-stamp");
    assert.equal(f.stamp(), "new-stamp");
    assert.equal(f.pending(), false);
    assert.equal(f.saved(), before + 1);
  }
});

test("late acknowledgement cannot acquire authority in a different draft context", async () => {
  for (const field of ["deckId", "branch", "baseRevision", "draftUpdatedAt", "epoch"]) {
    const f = fixture();
    await f.load();
    f.edit(2);
    f.holdNextPut();
    const pending = f.flush();
    await settle();
    f.move(field);
    const before = [f.stamp(), f.saved(), f.notice()];
    f.finishPut();
    await pending;
    assert.deepEqual([f.stamp(), f.saved(), f.notice()], before, field);
    assert.equal(f.pending(), true);
  }
});

test("exact-list colour coverage explains unknowns without suppressing measured zeroes", async () => {
  for (const german of [false, true]) {
    const render = async (mana, complete = true) => {
      const ui = new Function(diagnostic + "\nreturn StudioChulaneDiagnostics;")();
      const scope = { kind: "draft", deck_id: "chulane", branch: "main", draft_stamp: "a" };
      const h = (tag, props, ...children) => ({
        children, replaceChildren(...items) { this.children = items; },
      });
      const text = node => node?.children ? text(node.children)
        : Array.isArray(node) ? node.map(text).join(" ") : String(node ?? "");
      let section;
      ui.mount({ append(el) { section = el; } }, {
        h, german, scope: () => scope, isCurrent: () => true,
        api: async () => ({ scope, coverage: { complete }, mana }),
      });
      await settle();
      return text(section);
    };
    const mana = {
      lands_search: 1, lands_search_unknown: 0, modal_land_backs: 0, lands_unknown_colours: 0,
      land_drops: [{ turn: 1, draws: 8, p_at_least: 0.75 }],
      colour_requirements: [{ requirement: "G", turns: [{ turn: 1, p_colours_given_lands: null }] }],
    };
    const label = german ? "Suchländer: 1" : "Search lands: 1";
    const note = await render(mana);
    assert.ok(note.includes(label));
    assert.match(note, /75 %/);
    assert.doesNotMatch(note, /T1 |: 0\b/);
    assert.ok(!(await render(mana, false)).includes(label));
    const shortDraft = await render({ ...mana, lands: 1, lands_search: 0,
      land_drops: [{ turn: 1, draws: 8, p_at_least: null }] });
    assert.match(shortDraft, german ? /kein Ergebnis unter der Mindestland-Bedingung/ : /no conditional result/);
    const landless = await render({ ...mana, lands: 0, lands_search: 0, modal_land_backs: 1,
      land_drops: [{ turn: 1, draws: 8, p_at_least: 0 }] });
    assert.match(landless, german ? /Land-Rückseiten: 1/ : /land backs: 1/);
    assert.match(landless, german ? /0 %.*Ohne Land-Vorderseiten/ : /0 %.*with no land fronts/);
    assert.match(await render({ ...mana, unknown_type: 2 }), german ? /Typ: 2/ : /type: 2/);
    assert.match(await render({ ...mana, lands_search: null, modal_land_backs: 1 }),
      german ? /Land-Rückseiten: 1/ : /land backs: 1/);
    mana.colour_requirements[0].turns.push({ turn: 2, p_colours_given_lands: 0 });
    assert.match(await render(mana), german ? /T1 unbekannt · T2 0 %/ : /T1 unknown · T2 0 %/);
  }
});

test("manual same-deck A/B: bind B's hash, reject stale replies, keep private export scoped", async () => {
  for (const german of [false, true]) {
    const decks = [
        { deck_id: "foreign", branches: [{ branch: "no", revision_id: "other" }] },
        { deck_id: "chulane", branches: [{ branch: "a", revision_id: "chulane@aaaaaaaaaaaaaaaa" },
          { branch: "b", revision_id: "chulane@bbbbbbbbbbbbbbbb" }] },
      ];
    const ui = new Function("state", diagnostic + "\nreturn StudioChulaneDiagnostics;")({ decks });
    const nodes = [];
    function h(tag, props, ...children) {
      const node = {
        tag, ...props, children: children.flat(),
        replaceChildren(...items) { this.children = items.flat(); },
        append(item) { this.children.push(item); },
        replaceWith(item) { this.replacement = item; },
        focus() { this.focused = true; },
      };
      nodes.push(node);
      return node;
    }
    const current = { kind: "draft", deck_id: "chulane", branch: "main", draft_stamp: "now",
      revision_id: "chulane@0" };
    const digest = "b".repeat(64);
    const pending = [];
    const api = async (path, method, body) => {
      assert.equal(path, "/api/chulane-diagnostics");
      assert.equal(method, "POST");
      if (!body.compare) return { scope: current, deck_hash: digest };
      const { compare, ...scope } = body;
      assert.deepEqual(compare, { ...current, expected_hash: digest });
      return new Promise((resolve, reject) => pending.push({ resolve, reject, scope, compare }));
    };
    ui.mount(h("div", {}), { h, german, api, isCurrent: () => true, scope: () => current });
    await new Promise(resolve => setImmediate(resolve));
    const pick = nodes.find(n => n.id === "chulane-baseline");
    const status = nodes.find(n => n.role === "status");
    const result = nodes[nodes.indexOf(status) + 1];
    assert.equal(pick.children.length, 3);
    const choose = index => { pick.value = pick.children[index].value; return pick.onchange(); };
    function reply(item, extra = {}) {
      item.resolve({ scope: item.scope, deck_hash: "a".repeat(64),
        compare: { scope: item.compare, deck_hash: digest, identical: false,
          slot_deltas: [{ zone: "main", name: "Forest", quantity_a: 15, quantity_b: 16, delta: 1 }],
          ...extra } });
    }
    const old = choose(1), middle = choose(2), latest = choose(1);
    reply(pending[2]);
    await latest;
    assert.ok(result.children.some(n => n.tag === "button"));
    pending[1].reject(new Error("stale"));
    reply(pending[0], { scope: current });
    await Promise.all([old, middle]);
    assert.match(status.textContent, /: 1$/);
    for (const bad of [{ deck_hash: "c".repeat(64) }, { scope: current }, null]) {
      const request = choose(1);
      assert.equal(result.children.length, 0);
      if (bad) reply(pending.at(-1), bad);
      else pending.at(-1).reject(new Error("409"));
      await request;
      assert.match(status.textContent, /unavailable|nicht verfügbar/);
      assert.equal(result.children.length, 0);
    }
    const cancelled = choose(2);
    await choose(0);
    reply(pending.at(-1));
    await cancelled;
    assert.equal(status.textContent, "");
    assert.equal(result.children.length, 0);
  }
});

test("manual ramp comparison uses the confirmed response only, with no subsequent requests", async () => {
  for (const german of [false, true]) {
    const ui = new Function(diagnostic + "\nreturn StudioChulaneDiagnostics;")();
    const nodes = [];
    function h(tag, props, ...children) {
      const node = { tag, ...props, children: children.flat(), replaceChildren(...items) {
        this.children = items.flat();
      }, append(item) { this.children.push(item); } };
      nodes.push(node);
      return node;
    }
    const scope = { kind: "draft", deck_id: "one", branch: "main", draft_stamp: "now" };
    const source = { name: "One", card_id: "one", oracle_text: "Printed text", available_lower_bound: 1 };
    const requests = [];
    const api = async (...args) => {
      requests.push(args);
      return { scope, ramp_options: { sources: [source], options: [{ ...source, name: "Two", card_id: "two" }] } };
    };
    const root = h("div", {});
    ui.mount(root, { h, german, api, isCurrent: () => true, scope: () => scope });
    await new Promise(resolve => setImmediate(resolve));
    const select = nodes.find(n => n.id === "ramp-available");
    const result = nodes.find(n => n.children.includes(select) && n.tag === "label");
    const status = nodes.find(n => n.children.includes(result)).children[1];
    select.value = "two";
    select.onchange();
    assert.match(status.textContent, /Two.*Printed text/);
    select.value = "";
    select.onchange();
    assert.equal(status.textContent, "");
    assert.deepEqual(requests, [["/api/chulane-diagnostics", "POST", scope]]);
    ui.invalidate(root.children[0], { h, german });
    assert.equal(root.children[0].children.length, 2);
  }
});
