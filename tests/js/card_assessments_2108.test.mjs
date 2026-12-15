import test from "node:test";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
import {createRequire} from "node:module";
const A = createRequire(import.meta.url)("../../src/commander_lab/studio/static/card_assessments.js");

test("Bands are explicit filters only. Null and zero stay distinct.", () => {
  const values = [0,5,10,15,20,25,30,35,40,45,50,55,60,65,70,75,80,85,90,95,100];
  for (const [i,h] of values.entries()) assert.equal(A.range({h}),String(15*Math.floor(i/3)));
  for (const h of [null,NaN,undefined,-5,2,"0",55.3,105]) assert.equal(A.range({h}),"none");
  const rows = [{h:0,name:"Zero",role:"ramp",land:false},{h:null,name:"Hold",role:"Landfall",land:true}];
  assert.deepEqual(A.filter(rows,"","all","all","0"),[rows[0]]);
  assert.deepEqual(A.filter(rows,"FaLl","land","all","all"),[rows[1]]);
  assert.deepEqual(A.filter(rows,"","mana","all","all"),[rows[0]]);
});

test("Only same-context scoped data, never old versions or another commander", () => {
  const actual = {deck:"tam",commander:A.decks.tam,players:6,bracket:3,snapshot:"drift"};
  for (const changed of [{deck:"chulane"},{players:4},{players:8},{bracket:4},{bracket:5},{}])
    assert.throws(() => A.project({...actual,...changed},"tam"),/scope/);
});

test("No count differs from counted zero. No server text may impersonate an image.", () => {
  assert.deepEqual(A.inclusion({n:0,total:2}),{n:0,total:2});
  for (const obs of [null,{n:0,total:0},{n:1,total:null},{n:3,total:2},{n:"2",total:3}]) assert.equal(A.inclusion(obs),null);
  for (const url of ["https://cards.scryfall.io.evil.invalid/x","//cards.scryfall.io/x","javascript:evil()","https://u@cards.scryfall.io/x","https://cards.scryfall.io:8080/x"])
    assert.equal(A.imageURL(url),"");
  assert.equal(A.imageURL("https://cards.scryfall.io/normal/test.jpg"),"https://cards.scryfall.io/normal/test.jpg");
});

test("Exact names precede incidental role matches without changing the catalog", () => {
  const match = {name:"Counterspell",role:"interaction"};
  const incidental = {name:"Absorb",role:"counterspell"};
  const rows = [incidental,match];
  assert.deepEqual(A.filter(rows," COUNTERSPELL ","all","all","all"),[match,incidental]);
  assert.deepEqual(rows,[incidental,match]);
});

test("Functional filters include matching card types, keywords and observed role vocabulary", () => {
  const cases = [
    ["walker","Chandra, Torch of Defiance","mana and value","Legendary Planeswalker — Chandra",[]],
    ["walker","The Royal Scions","card filtering","Legendary Planeswalker — Will Rowan",[]],
    ["walker","Evolution Sage","landfall counter support","Creature",["Proliferate","Landfall"]],
    ["landfall","Avenger of Zendikar","board finisher","Creature",["Landfall"]],
    ["interact","Swords to Plowshares","creature exile","Instant",[]],
    ["interact","Path to Exile","creature exile","Instant",[]],
    ["mana","Sol Ring","acceleration","Artifact",[]],
  ];
  for (const [lane,name,role,type,keywords] of cases) {
    const row = {name,role,facts:{type,keywords}};
    assert.deepEqual(A.filter([row,{name:"Other",role:""}],"",lane,"all","all"),[row]);
  }
});

test("An unavailable side keeps the opposite face and retry, with stale events ignored", () => {
  const source = readFileSync(new URL("../../src/commander_lab/studio/static/tierliste.js", import.meta.url), "utf8");
  const snippet = source.slice(source.indexOf("function inspectionImage("), source.indexOf("// A board handoff"));
  const h = (tag, props, ...children) => ({tag,...props,children,replaceChildren(...next){this.children=next;}});
  const preview = new Function("h","tierCopy","document",snippet+"\nreturn inspectionImage;")(h,en=>en,{});
  const [frame,controls] = preview({name:"Test",image_url_front:"f",image_url_back:"b"}).children;
  const [flip,retry] = controls.children;
  const front = frame.children[0];
  assert.equal(front.referrerPolicy,"no-referrer");
  front.onerror();
  assert.ok(!flip.hidden && !retry.hidden);
  flip.onclick();
  assert.equal(frame.children[0].src,"b");
  front.onerror();
  assert.equal(frame.children[0].src,"b");
  assert.ok(retry.hidden);
  flip.onclick();
  frame.children[0].onerror();
  retry.onclick();
  assert.equal(frame.children[0].src,"f");
  assert.ok(retry.hidden);
  assert.ok(preview({name:"Test",image_url_front:"f"}).children[1].children[0].hidden);
});

test("A direct deck action requires a single explicit commander and exact identifiers", () => {
  const source = readFileSync(new URL("../../src/commander_lab/studio/static/tierliste.js", import.meta.url), "utf8");
  const text = source.slice(source.indexOf("function inspectionTarget("), source.indexOf("async function inspectOwned("));
  const oid = "6ad8011d-3471-4369-9d68-b264cc027487";
  for (const [deck,commander] of Object.entries(A.decks)) {
    const resolve = new Function("COMMANDER",text+"\nreturn inspectionTarget;")(commander);
    const query = new URLSearchParams({commander});
    const hash = new URLSearchParams({inspect:"sol",oracle:oid});
    assert.deepEqual(resolve(hash,query),{deck,id:"sol",oid});
    const other = new URLSearchParams({commander:deck === "tam" ? A.decks.chulane : A.decks.tam});
    for (const invalid of ["","commander=","commander=unknown",other,query+"&"+query,query+"&"+other,query+"&deck=other",query+"&players=8"])
      assert.equal(resolve(hash,new URLSearchParams(invalid)),null);
    for (const invalid of ["","inspect=sol",hash+"&"+hash,hash+"&deck=other","inspect=sol&oracle=bad","inspect=&oracle="+oid])
      assert.equal(resolve(new URLSearchParams(invalid),query),null);
  }
});

test("Closing the inspection stops before any full pool request, even on a valid link", async () => {
  const source = readFileSync(new URL("../../src/commander_lab/studio/static/tierliste.js", import.meta.url), "utf8");
  const start = source.indexOf("  const request = typeof location");
  const guard = source.slice(start, source.indexOf("  dataBanner().catch(", start));
  assert.ok(start > 0 && guard.includes("await inspectOwned("));
  const run = new Function("location","inspectionTarget","initDecks","inspectOwned","endInspection",
    "return (async () => {"+guard+"\nreturn 'pool';})();");
  const url = {hash:"#inspect=sol&oracle=oid",search:"?commander=name"};
  const route = (accepted, result, location=url) => run(location,()=>accepted && {id:"sol",oid:"oid"},()=>Promise.resolve(),
    async()=>result,(id)=>id === "oid" ? "closed" : "invalid");
  assert.equal(await route(true,{expanded:false}),"closed");
  assert.equal(await route(true,{expanded:true}),"pool");
  assert.equal(await route(false,null),"invalid");
  assert.equal(await route(true,null),"invalid");
  assert.equal(await route(false,null,{hash:""}),"pool");
});

test("Return focus uses one exact identity from the current commander, never a stale list position", () => {
  const data = {catalog:[{id:"a"},{id:"b"}],panels:[{id:"p"}],owned:[{id:"b"},{id:"c"}]};
  const resolve = (id,deck="tam") => A.returnRow(data,
    new URL("https://example.invalid/?" + new URLSearchParams({commander:A.decks[deck]}) + "#focus=" + id),"tam");
  assert.deepEqual(resolve("b"),{group:"catalog",index:1});
  assert.deepEqual(resolve("p"),{group:"panels",index:0});
  assert.deepEqual(resolve("c"),{group:"owned",index:1});
  assert.equal(resolve("b","chulane"),null);
  assert.equal(resolve("b&focus=b"),null);
  assert.equal(resolve("missing"),null);
  assert.equal(A.returnRow(data,new URL("https://example.invalid/#focus=b"),"tam"),null);
});

test("A pending quick edit keeps its dialog, focus and result channel on close", () => {
  const source = readFileSync(new URL("../../src/commander_lab/studio/static/tierliste.js", import.meta.url), "utf8");
  const text = source.slice(source.indexOf("function closeModal()"),source.indexOf("function trapModalFocus"));
  const modal = {hidden:false};
  let hidden = 0, focused = 0;
  const state = {modalTicket:42, finishInspect:() => ++hidden};
  const el = id => id === "modal" ? modal : id === "inspect-status" ? {focus(){++focused;}} : null;
  new Function("$","state","pendingDeckChanges",text+"\ncloseModal();")(el,state,1);
  assert.equal(modal.hidden,false);
  assert.equal(state.modalTicket,42);
  assert.equal(hidden,0);
  assert.equal(focused,1);
});

function snapshot(api) {
  const source = readFileSync(new URL("../../src/commander_lab/studio/static/tierliste.js", import.meta.url), "utf8");
  const fragment = source.slice(source.indexOf("async function inspectDraftSnapshot("),source.indexOf("async function inspectOwned("));
  return new Function("api","COMMANDER",fragment+";return inspectDraftSnapshot;")(api,A.decks.tam);
}
const currentDeck = (draft=1, revision="latest") => ({deck_id:"A",commanders:[A.decks.tam],branches:[{branch:"v/1",revision_id:revision,has_draft:draft}]});
const basic = {card_id:"forest",zone:"main",quantity:5};

test("Ambiguous mutation checks the exact draft via GET, never another edit or an old revision", async () => {
  const calls = [];
  const read = snapshot(async (...args) => {
    calls.push(args);
    if (args[0]==="/api/decks") return [currentDeck()];
    return {draft:{cards:[basic,{card_id:"tam",zone:"commander",quantity:1}]}};
  });
  assert.deepEqual([...await read("A","v/1")],[["forest",5]]);
  assert.deepEqual(calls,[["/api/decks"],["/api/decks/A/branches/v%2F1/draft"],["/api/decks"]]);
});

test("An explicit null draft resolves only through the current branch revision", async () => {
  const calls = [];
  const read = snapshot(async (...args) => {
    calls.push(args);
    if (args[0]==="/api/decks") return [currentDeck(null)];
    if (args[0].endsWith("/draft")) return {draft:null};
    return {cards:[basic]};
  });
  assert.deepEqual([...await read("A","v/1")],[["forest",5]]);
  assert.deepEqual(calls,[["/api/decks"],["/api/decks/A/branches/v%2F1/draft"],["/api/revisions/latest"],["/api/decks"]]);
});

test("Unknown, failed, crossed or ambiguous draft reads never yield a writable empty deck", async () => {
  for (const decks of [[],[currentDeck(),currentDeck()],[{...currentDeck(),commanders:[A.decks.chulane]}],
    [{...currentDeck(),branches:[{branch:"other",revision_id:"latest"}]}]]) {
    const read=snapshot(async path=>{assert.equal(path,"/api/decks");return decks;});
    await assert.rejects(read("A","v/1"), /Unverified/);
  }
  for(const payload of [{},{draft:{}},{draft:{cards:[basic,basic]}},{draft:{cards:[{...basic,zone:"extra"}]}},
    ...[null,-1,0,2.1,"1"].map(quantity=>({draft:{cards:[{...basic,quantity}]}}))]) {
    const read=snapshot(async path=>path==="/api/decks"?[currentDeck()]:payload);
    await assert.rejects(read("A","v/1"), /Unverified/);
  }
  await assert.rejects(snapshot(async()=>{throw new Error("offline");})("A","v/1"),/offline/);
});

test("A concurrently saved, cleared or newly created draft cannot enable a stale relative action", async () => {
  for (const [before,draft,after,reads] of [
    [currentDeck(),null,currentDeck(null,"new"),2],
    [currentDeck(null),{cards:[basic]},currentDeck(),2],
    [currentDeck(),{cards:[basic],base_revision_id:"old"},currentDeck(),2],
    [currentDeck(null),null,currentDeck(null,"new"),4],
    [currentDeck(null),null,currentDeck(),4],
    [currentDeck(),{cards:[basic]},currentDeck(null,"new"),3],
    [currentDeck(),{cards:[basic]},currentDeck(1,"new"),3],
  ]) {
    const calls = [];
    const read=snapshot(async (...args) => {
      assert.equal(args.length,1);
      const path=args[0];
      calls.push(path);
      if (path==="/api/decks") return [calls.length===1 ? before : after];
      if (path.endsWith("/draft")) return {draft};
      return {cards:[]};
    });
    await assert.rejects(read("A","v/1"), /changed/);
    assert.equal(calls.length,reads);
  }
  for(const flag of [false,0,2,"1",undefined]) {
    const bad=currentDeck();
    bad.branches[0].has_draft=flag;
    await assert.rejects(snapshot(async()=>[bad])("A","v/1"),/Unverified/);
  }
});
