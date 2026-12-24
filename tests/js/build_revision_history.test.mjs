import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const src = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const part = (from, to) => {
  const pos = src.indexOf(from), end = src.indexOf(to, pos);
  assert.ok(pos >= 0 && end > pos);
  return src.slice(pos, end);
};
const code = [
  part("function withCollectionIds(", 'document.addEventListener("visibilitychange"'),
  part("function requireEditableList(", "// The saved state"),
  part("const cardsKey = ", "const DRAFT_CHANGED_TEXT"),
  part("async function showHistory()", "// B2b"),
  "showHistory",
].join("\n");

test("History guards missing IDs, retries hydration, and never applies a stale or changed list", async () => {
  const state = { deckId: "deck", branch: "main", baseRevision: "now", changeSeq: 0,
    draftUpdatedAt: "", byId: new Map(), commanderIds: ["cmd"], includeUnowned: true };
  const rows = [{ revision_id: "old", created_at: "2026-01-01", cards: 2 }];
  const revision = { revision_id: "old", cards: [
    { card_id: "cmd", quantity: 1, zone: "commander" },
    { card_id: "alias", quantity: 1, zone: "main" },
  ] };
  let click, poolReads = 0, onRead = () => {};
  const button = { isConnected: true }, modal = { hidden: true };
  const events = [];
  const open = runInNewContext(code, {
    state, loadSeq: 1, branchLoading: 0, committing: false, loadFailed: false,
    api: async path => path.endsWith("/history") ? rows : (onRead(), revision),
    loadPool: async () => { if (++poolReads === 2) state.byId.set("alias", {}); },
    ensureUnownedLoadedFor: async () => {},
    $: id => id === "modal" ? modal : { replaceChildren() {} },
    h: (tag, props, label) => { if (label === "Load") click = () => props.onclick({currentTarget:button}); },
    buildCopy: en => en, StudioUI: { num: String },
    bindTamAbilityDeck: () => events.push("bind"), useCards: () => events.push("apply"),
    closeModal: () => { modal.hidden = true; }, changed: () => events.push("save"),
    fail: e => { assert.match(e.message, /without losing cards/); events.push("blocked"); },
    toast: () => {},
  });
  await open();
  await click();
  assert.deepEqual(events, ["blocked"]);
  assert.equal(modal.hidden, false);
  await click();
  assert.equal(poolReads, 2);
  assert.deepEqual(events, ["blocked", "bind", "apply", "save"]);
  events.length = 0;
  await open();
  revision.cards[0].card_id = "foreign";
  await click();
  assert.deepEqual(events, ["blocked"]);
  revision.cards[0].card_id = "cmd";
  onRead = () => { state.changeSeq++; };
  await click();
  assert.deepEqual(events, ["blocked"]);
});

test("filtering after a refused first load cannot turn one edit into a new draft", () => {
  const state = { baseRevision: null, dirty: false, needsDraftPut: false, changeSeq: 0,
    list: new Map([["partial", 1]]) };
  const notices = [];
  runInNewContext(part("function changed() {", "// One save after the other") + "\nchanged();",
    { state, toast: message => notices.push(message), buildCopy: en => en });
  assert.equal(state.list.size, 0);
  assert.equal(state.changeSeq, 0);
  assert.equal(state.dirty, false);
  assert.equal(state.needsDraftPut, false);
  assert.equal(notices.length, 1);
});
