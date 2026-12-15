import test from "node:test";
import assert from "node:assert/strict";
import {createRequire} from "node:module";
const require = createRequire(import.meta.url);
const {compare} = require("../../src/commander_lab/studio/static/draft_review.js");
const card = (card_id, quantity = 1, zone = "main") => ({card_id, quantity, zone});
const cmd = card("c", 1, "commander");
const base = {deckId: "deck", branch: "main", revision: "a", cards: [cmd, card("land", 38), card("in", 1)]};
const state = {deckId: "deck", branch: "main", baseRevision: "a", reviewBase: base};

test("read-only revision diff keeps a one-for-one exchange visible, including basic copies", () => {
  const now = [cmd, card("land", 37), card("new", 2)];
  const draft = structuredClone(now);
  assert.deepEqual(compare(state, now), {
    before: 40, after: 40, added: 2, removed: 2,
    changes: [{id:"land", from:38, to:37}, {id:"in", from:1, to:0}, {id:"new", from:0, to:2}],
  });
  assert.deepEqual(now, draft);
  assert.deepEqual(compare(state, [...base.cards].reverse()), {before:40, after:40, added:0, removed:0, changes:[]});
});

test("no baseline, wrong revision, variant, commander, conflict or stale base cannot yield zero changes", () => {
  for (const next of [{reviewBase:null}, {deckId:"wrong"}, {branch:"other"}, {baseRevision:"b"},
    {draftConflict:true}, {baseStale:true}]) assert.equal(compare({...state, ...next}, base.cards), null);
  for (const rows of [[card("x",1,"commander")], [], [cmd,cmd], [cmd, card("x",2,"side")],
    [cmd,card("",2)], [cmd,card("x",0)], [cmd,card("x","2")], [cmd,card("x"),card("x")],
    [cmd,card("x",Number.MAX_SAFE_INTEGER)]]) {
    assert.equal(compare(state, rows), null);
    assert.equal(compare({...state,reviewBase:{...base,cards:rows}}, base.cards), null);
  }
});

test("compare the current local editor, not the last acknowledged draft", () => {
  const edited = [cmd, card("land", 39), card("in")];
  const saved = {...state, baseRevision:"b",reviewBase:{...base, revision:"b", cards:edited}};
  assert.equal(compare({...state,needsDraftPut:true}, edited).added, 1);
  assert.equal(compare(saved, edited).added, 0);
  assert.equal(compare(saved, edited.concat(card("extra"))).added, 1);
});
