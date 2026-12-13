import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = readFileSync(new URL("../../scripts/research_h/preview.js", import.meta.url), "utf8");
const {parse, mount} = vm.runInNewContext(code + "\nResearchH", {crypto:globalThis.crypto, TextDecoder, TextEncoder});
const sha = text => createHash("sha256").update(text).digest("hex");
const commander = "c92c7744-0c92-4a36-9ada-4ffca812009e";
const row = ["10000000-0000-4000-8000-000000000001","Example",sha("faces"),"draw",0,0,null,null,"single","text","constraint"];
function sample(items = [row], change = () => {}) {
  const keys = [commander,"TAM_WALKERS_H1",6,"B3","2026-12-11",sha("source")];
  const body = items.map(i=>JSON.stringify(i)).join("\n")+"\n";
  const m = ["RESEARCH_H_V1",...keys,items.length,sha(body),sha(JSON.stringify([...keys,...items.map(r=>r.slice(0,3))]))];
  change(m);
  return Buffer.from(JSON.stringify(m)+"\n"+body);
}
const edit = (index,value) => row.map((v,i)=>i===index?value:v);
test("keeps zero, unknown, hold, and supplemental pair distinct",async()=>{
  for (const fields of [[0,0,null,null,"single"],[null,null,null,null,"unknown"],[null,25,null,90,"hold"],[25,null,25,30,"reviewed"]]) {
    const data = [...row.slice(0,4),...fields,...row.slice(9)];
    assert.equal((await parse(sample([data]),"tam")).rows[0][4],fields[0]);
  }
});
test("rejects foreign, incomplete, colliding and invented claims",async()=>{
  for (const [k,v] of [[0,commander],[0,[row[0]]],[1," "],[2,"x"],[4,5],[4,false],[4,2],[5,null],[6,0],[7,10],[8,"PASS"],[9,""],[10,"\n"]]) {
    await assert.rejects(parse(sample([edit(k,v)]),"tam"));
  }
  for (const [k,v] of [[0,"RATING_SNAPSHOT_V2"],[1,row[0]],[2,"X"],[3,8],[4,"B5"],[5,"2026-02-31"],[6,[]],[7,2],[8,sha("")],[9,sha("")]]) {
    await assert.rejects(parse(sample([row],m=>m[k]=v),"tam"));
  }
  await assert.rejects(parse(sample(),"chulane"));
  await assert.rejects(parse(sample([row,row]),"tam"));
  await assert.rejects(parse(sample().subarray(0,-1),"tam"));
  const stale = JSON.parse(sample().toString().split("\n")[0])[9];
  await assert.rejects(parse(sample([edit(2,sha("reordered faces"))],m=>m[9]=stale),"tam"));
});
test("clear, deck, file, pagehide invalidate both late success and failure",async()=>{
  for (const event of ["clear","deck","file","pagehide"]) for (const fail of [true,false]) {
    let finish, hide;
    const elements = Object.fromEntries("deck file open clear status review query cards range prev next".split(" ")
      .map(k=>[k,{value:"",replaceChildren(){}}]));
    const one = {size:500,arrayBuffer:()=>new Promise((resolve,reject)=>{
      finish = () => fail ? reject(Error("late")) : resolve(sample());
    })};
    elements.file.files = [];
    mount({getElementById:k=>elements[k]}, {addEventListener:(k,fn)=>hide=fn});
    elements.deck.value="tam"; elements.deck.onchange(); elements.file.files=[one]; elements.file.onchange();
    const pending=elements.open.onclick();
    if (event==="pagehide") hide();
    else if (event==="clear") elements.clear.onclick();
    else elements[event].onchange();
    const before=elements.status.textContent;
    finish(); await pending;
    assert.equal(elements.status.textContent,before);
    assert.equal(elements.review.hidden,true);
  }
});

test("recomputed claims cannot establish trust; late digest cannot reopen cleared data", async () => {
  const rehashed = sample([edit(2,sha("untrusted but internally consistent"))]);
  const result = await parse(rehashed,"tam");
  assert.deepEqual(Object.keys(result).sort(),["day","rows","rubric"]);
  let release, notify;
  const started = new Promise(resolve=>notify=resolve);
  const api = vm.runInNewContext(code+"\nResearchH", {TextDecoder,TextEncoder,crypto:{subtle:{
    digest:async(alg,b) => {
      if (!release) { notify(); await new Promise(resolve=>release=resolve); }
      return globalThis.crypto.subtle.digest(alg,b);
    }
  }}});
  const nodes=Object.fromEntries("deck file open clear status review query cards range prev next".split(" ")
    .map(k=>[k,{value:"",replaceChildren(){}}]));
  nodes.file.files=[];
  api.mount({getElementById:k=>nodes[k]}, {addEventListener(){}});
  nodes.deck.value="tam"; nodes.deck.onchange();
  nodes.file.files=[{size:rehashed.length,arrayBuffer:async()=>rehashed}]; nodes.file.onchange();
  const pending=nodes.open.onclick();
  await started; nodes.clear.onclick(); release(); await pending;
  assert.equal(nodes.status.textContent,"Cleared.");
  assert.equal(nodes.review.hidden,true);
});
