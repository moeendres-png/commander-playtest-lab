import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_compare.js", import.meta.url), "utf8") + "\n" + fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_abilities.js", import.meta.url), "utf8");
const id = n => `00000000-0000-0000-0000-00000000000${n}`;
const variant = {deck_id: "tam", branch: "main", revision_id: "R", draft_stamp: "", epoch: 0};
const fixture = (n, fields = {}) => ({oracle_id:id(n),name:`Card ${n}`,oracle_text:"Each opponent …",
  catalog_date:"2026-12-10", facts:["opponents_text"], guide_notes:[], inclusion:[], ...fields});
const notes = (fields={}) => ({source_title:"Test guide", source_url:"https://example.invalid",
  source_date:"2026-12-09", relationship:"recommended_for_role", transfer_en:"Seven separate turns",
  transfer_de:"Sieben getrennte Züge", recommendation:{roles:["recovery"],why_en:"Test",why_de:"Test"},...fields});

function setup({withMana = false, visible = () => true, paymentVisible = visible} = {}) {
  const mana = withMana ? fs.readFileSync(new URL(
    "../../src/commander_lab/studio/static/tam_payability.js", import.meta.url), "utf8") : "";
  const document = {activeElement: null};
  const finder = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_discovery.js", import.meta.url), "utf8");
  const source = vm.runInNewContext(mana + "\n" + finder + "\n" + code + "\nStudioTamDecision", {URL, document, structuredClone});
  const h = (tag, props, ...children) => ({
    tag, props, children: children.filter(v=>v!==null&&v!==undefined),
    append(...items) {this.children.push(...items);},
    focus() {document.activeElement=this;},
    replaceChildren(...items) {this.children=items;},
    contains(child) {return this===child || all(this, v=>v===child).length>0;},
  });
  const all = (node, match) => !node?.tag ? [] :
    [...(match(node)?[node]:[]), ...node.children.flatMap(n=>all(n,match))];
  const contents = node => !node?.tag ? String(node) :
    (node.textContent ?? node.children.map(contents).join(" "));
  let current = {...variant}, enabled = true, callCount = 0, rescue = 0;
  let stillSelected;
  const ui = source.mount({h, copy: en=>en, scope:()=>current, live:()=>enabled, visible, paymentVisible,
    refocus:()=>rescue++, openDraftAction:(_id,_name,_anchor, fn)=>{callCount++; stillSelected=fn;}});
  return {source, document, ui, all:(predicate)=>all(ui.tray,predicate), body:()=>contents(ui.tray),
    calls:()=>callCount, fallback:()=>rescue, actionValid:()=>stillSelected?.(),
    set: values=>{current=values;}, stop:()=>{enabled=false;},
    add: (item, extras = null) => ui.add(item, ui.ticket(), () => true, extras)};
}

// Exercise the real decision-table scenario map and payment controls together.
function manaTable(visible, paymentVisible = visible) {
  const t = setup({withMana: true, visible, paymentVisible});
  const control = label => t.all(n => n.tag === "label" && n.children.includes(label))[0]
    ?.children.find(child => child?.tag)?.props;
  const change = (label, value) => control(label).onchange({target: {value}});
  const confirmation = () => control("Use only selected resources and stated effects");
  const confirm = () => confirmation().onchange({target: {checked: true}});
  const add = index => t.all(n => n.tag === "button" && n.children.includes("Use in mana scenario"))
    [index].props.onclick();
  const remove = n => t.all(node => node.tag === "button" &&
    node.children.includes("Remove from scenario: Card " + n))[0].props.onclick();
  const pending = () => {
    assert.ok(!confirmation().checked);
    assert.doesNotMatch(t.body(), /[Pp]ayable under| → |Remaining:/);
  };
  return {...t, control, change, confirmation, confirm, addScenario: add, remove, pending};
}

test("a walker being cast cannot supply its own mana or the simultaneous activation", () => {
  const t = manaTable();
  t.add(fixture(1, {type_line:"Legendary Planeswalker — A", mana_cost:"{G}",
    decision:{mana_modes:[{kind:"free", colors:["G"], amount:1}]}}));
  t.addScenario(0);
  t.change("Goal", "cast_walker");
  t.change("Tam", "on_board");
  t.change("Planeswalker", id(1)); t.confirm();
  assert.match(t.body(), /Not payable under/);
  assert.equal(t.control("Card 1 tapped / unable"), undefined);
  for (const land of ["Plains", "Island", "Swamp", "Mountain", "Forest"])
    t.change("Assumed " + land, "1");
  t.change("Goal", "walker_and_activation"); t.confirm();
  assert.match(t.body(), /Not payable under/);
  t.change("Assumed Forest", "2"); t.confirm();
  assert.match(t.body(), /Payable under/);
  assert.doesNotMatch(t.body(), /Card 1 G →/);
  t.change("Goal", "activation"); t.change("Assumed Forest", "0"); t.confirm();
  assert.match(t.body(), /Card 1 G →/);
  t.change("Tam", "command_zone"); t.change("Goal", "cast_tam"); t.confirm();
  assert.match(t.body(), /Card 1 G →/);
});

test("exclude only the cast target, not a second unknown source; never inherit a target tap", () => {
  const t = manaTable();
  for (const n of [1, 2]) {
    t.add(fixture(n, {type_line:"Legendary Planeswalker — A", mana_cost:"{2}{R}{R}"}));
    t.addScenario(n - 1);
  }
  t.change("Goal", "cast_walker"); t.change("Tam", "on_board");
  t.change("Planeswalker", id(1)); t.confirm();
  assert.match(t.body(), /Unknown – missing state or mana modes/);
  const old = t.control("Card 2 tapped / unable");
  old.onchange({target:{checked:true}}); t.confirm();
  assert.match(t.body(), /Not payable under/);
  const stale = t.confirmation();
  t.change("Planeswalker", id(2)); t.pending();
  assert.equal(t.control("Card 2 tapped / unable"), undefined);
  t.change("Planeswalker", id(1)); t.pending();
  old.onchange({target:{checked:true}}); stale.onchange({target:{checked:true}});
  t.pending(); assert.ok(!t.control("Card 2 tapped / unable").checked);
  t.confirm(); assert.match(t.body(), /Unknown – missing state or mana modes/);
  t.remove(2); t.confirm(); assert.match(t.body(), /Not payable under/);
  t.change("Assumed Mountain", "3"); t.confirm(); assert.match(t.body(), /Payable under/);
  t.set({...variant, revision_id:"R2"}); t.ui.recheck(); t.pending();
  assert.doesNotMatch(t.body(), /Remove from scenario:/);
});

test("removing the selected walker never transfers its payment to another walker", () => {
  const t = manaTable();
  t.add(fixture(1, {type_line:"Legendary Planeswalker — A", mana_cost:"{G}"}));
  t.add(fixture(2, {type_line:"Legendary Planeswalker — B", mana_cost:"{U}"}));
  t.addScenario(0); t.addScenario(1);
  t.change("Goal", "cast_walker");
  t.change("Assumed Forest", "1"); t.change("Assumed Island", "1");
  t.change("Planeswalker", id(2)); t.confirm();
  assert.match(t.body(), /Island U →/);
  const stale = t.confirmation();
  t.remove(2);
  assert.doesNotMatch(t.body(), /Forest G →/);
  t.pending();
  assert.match(t.body(), /Selected planeswalker is no longer available/);
  assert.equal(t.confirmation().disabled, true);
  t.addScenario(1); t.pending();
  assert.equal(t.confirmation().disabled, true);
  t.change("Planeswalker", id(1)); t.pending();
  stale.onchange({target: {checked: true}}); t.pending();
  t.confirm();
  assert.match(t.body(), /Forest G →/);
  assert.doesNotMatch(t.body(), /Island U →/);
  t.change("Planeswalker", id(2)); t.change("Planeswalker", id(1)); t.pending();
  t.confirm(); t.remove(2); t.pending();
  t.confirm(); assert.match(t.body(), /Forest G →/);
  t.change("Goal", "walker_and_activation"); t.pending();
  t.remove(1); t.pending();
  assert.equal(t.confirmation().disabled, true);
});

test("returning to a walker and card resource needs a new exact confirmation", () => {
  const t = manaTable();
  t.add(fixture(1, {type_line:"Legendary Planeswalker — A", mana_cost:"{G}"}));
  t.add(fixture(2, {type_line:"Legendary Planeswalker — B", mana_cost:"{U}"}));
  t.add(fixture(3, {type_line:"Artifact", decision:{mana_modes:[{kind:"free", colors:["G"]}]}}));
  t.add(fixture(4, {type_line:"Artifact", decision:{mana_modes:[{kind:"free", colors:["U"]}]}}));
  t.addScenario(0); t.addScenario(2);
  t.change("Goal", "cast_walker");
  t.change("Planeswalker", id(1));
  t.confirm();
  assert.match(t.body(), /Card 3 G →/);
  assert.doesNotMatch(t.body(), /Card 4 U →/);
  const stale = t.confirmation();
  t.remove(1); t.remove(3);
  t.addScenario(1); t.addScenario(3);
  t.change("Planeswalker", id(2));
  t.pending(); t.confirm();
  assert.match(t.body(), /Card 4 U →/);
  t.remove(2); t.remove(4);
  t.addScenario(0); t.addScenario(2);
  t.change("Planeswalker", id(1));
  t.pending();
  stale.onchange({target:{checked:true}});
  t.pending();
  t.confirm();
  assert.match(t.body(), /Card 3 G →/);
  assert.doesNotMatch(t.body(), /Card 4 U →/);
});

test("the same Oracle ID with changed face facts requires a fresh selection", () => {
  const t = manaTable();
  t.add(fixture(1, {type_line:"Legendary Planeswalker — A", mana_cost:"{G}"}));
  t.addScenario(0);
  t.change("Goal", "cast_walker");
  assert.equal(t.confirmation().disabled, true);
  t.change("Planeswalker", id(1)); t.change("Assumed Forest", "1"); t.confirm();
  assert.match(t.body(), /Forest G →/);
  t.all(n => n.tag === "button" && n.props["aria-label"]?.includes("Remove Card 1"))[0].props.onclick();
  t.add(fixture(1, {type_line:"Legendary Planeswalker — B", mana_cost:"{G}"}));
  assert.match(t.body(), /Forest G →/); // Comparison alone cannot modify the scenario.
  t.addScenario(0);
  t.pending();
  assert.equal(t.confirmation().disabled, true);
  assert.match(t.body(), /Selected planeswalker is no longer available/);
});

test("Tam-only goals need no walker but confirmation stays local to the exact scenario", () => {
  const t = manaTable();
  for (const land of ["Plains", "Island", "Swamp", "Mountain", "Forest"])
    t.change("Assumed " + land, "1");
  t.confirm(); assert.match(t.body(), /Payable under/);
  t.change("Goal", "activation"); t.pending();
  t.change("Tam", "on_board"); t.confirm(); assert.match(t.body(), /Payable under/);
  t.add(fixture(1, {type_line:"Land"}));
  t.addScenario(0); t.pending();
  t.confirm(); assert.match(t.body(), /Payable under/);
  t.control("Card 1 tapped / unable").onchange({target:{checked:true}}); t.pending();
  t.confirm(); t.change("Assumed Island", "0"); t.pending();
  t.confirm(); t.change("Land played this turn", "yes"); t.pending();
  const stale = t.confirmation();
  t.set({...variant, branch:"B"}); t.ui.recheck();
  t.set({...variant}); t.ui.recheck();
  stale.onchange({target: {checked:true}}); t.pending();
  assert.equal(t.control("Assumed Forest").value, "0");
  assert.doesNotMatch(t.body(), /Remove from scenario:/);
});

test("hidden comparison controls cannot mutate the scenario or confirm it", () => {
  let visible = true;
  const t = manaTable(() => visible);
  t.change("Assumed Forest", "2"); t.change("Assumed Island", "1");
  visible = false;
  t.confirm(); t.pending();
  t.change("Assumed Forest", "4"); t.change("Goal", "activation");
  visible = true;
  assert.equal(t.control("Assumed Forest").value, "2");
  t.confirm(); assert.match(t.body(), /Payable under/);
  // A stale event during a scope transition must not mutate even before a recheck.
  t.set({...variant, branch:"B"});
  t.change("Assumed Forest", "3");
  assert.equal(t.control("Assumed Forest").value, "0");
  t.pending();
});

test("incomplete and non-integral assumptions never count as a basic or a tax", () => {
  const t = manaTable();
  t.change("Assumed Forest", "1"); t.change("Assumed Island", "2");
  t.confirm(); assert.match(t.body(), /Payable under/);
  for (const [label, limit, restore] of [["Assumed Forest", 5, "1"], ["Assumed commander tax", 20, "0"]]) {
    for (const invalid of ["0.1", "", "  ", "-1", "1e0", "NaN", "Infinity", "0x1", String(limit + 1)]) {
      t.change(label, invalid);
      t.pending();
      assert.equal(t.confirmation().disabled, true, invalid);
      assert.match(t.body(), /Unknown.*whole numbers/);
      t.confirm(); t.pending();
      t.change(label, restore); t.pending();
      assert.ok(!t.confirmation().disabled);
      t.confirm(); assert.match(t.body(), /Payable under/);
    }
    t.change(label, String(limit)); t.pending();
    assert.ok(!t.confirmation().disabled);
    t.change(label, restore); t.confirm();
    const beforeEdit = t.confirmation();
    t.control(label).oninput({target:{value:""}});
    t.pending();
    assert.equal(t.confirmation().disabled, true);
    t.control(label).oninput({target:{value:restore}});
    beforeEdit.onchange({target:{checked:true}});
    t.pending();
    t.confirm(); assert.match(t.body(), /Payable under/);
  }
});

test("classifies only bound sourced evidence and never invents usage or dates", () => {
  const {source} = setup();
  const out = source.capture(fixture(1,{
    ownership:"missing", catalog_date:"2026-02-31", oracle_roles:["restricted_fixing","prototype"], guide_roles:["fixing"],
    guide_notes:[notes(),notes({source_url:"https://test:pw@example.invalid"}),notes({relationship:"discussed"})],
    inclusion:[
      {source:"local_tam_decklists", cohort:"tam:a", n:0,total:10,status:"recorded"},
      {source:"imported_edhrec_view", cohort:"tam:b", n:4,total:3,status:"recorded"},
      {source:"imported_edhrec_view", cohort:"tam:c", n:4,total:10,status:"lower_bound"},
      {source:"constructor",cohort:"tam:d",n:1,total:10,status:"recorded"},
    ],
  }));
  assert.equal(out.date,""); assert.equal(out.ownership,"unknown"); assert.equal(out.opponentWording,true);
  assert.deepEqual([...out.oracleRoles],["restricted_fixing"]);
  assert.deepEqual(Array.from(out.notes, n=>n.recommendation?.roles[0]??null),["recovery",null]);
  assert.deepEqual(Array.from(out.usage, r=>[r.cohort,r.status,r.result]),[
    ["tam:a","recorded","0/10"],["tam:b","unknown",""],["tam:c","lower_bound","4/10"],
  ]);
});

test("four selections only, new cards never replace previous choices silently; no write on any pin", () => {
  const t = setup();
  assert.ok(t.add(fixture(1))); assert.ok(t.add(fixture(2))); assert.ok(t.add(fixture(3)));
  assert.ok(t.add(fixture(4))); assert.ok(t.add(fixture(5)));
  assert.match(t.body(), /Four cards pinned/);
  assert.deepEqual(t.all(n=>n.tag==="article").map(n=>n.props["aria-label"]),["Card 1","Card 2","Card 3","Card 4"]);
  assert.equal(t.calls(),0);
  t.all(n=>n.tag==="button"&&n.props["aria-label"]?.includes("Card 1"))[0].props.onclick({});
  assert.equal(t.document.activeElement.props.id,"tam-decision-heading");
  assert.ok(t.add(fixture(5)));
  assert.deepEqual(t.all(n=>n.tag==="article").map(n=>n.props["aria-label"]),["Card 2","Card 3","Card 4","Card 5"]);
});

test("discovery pin is revoked by captured authority and cannot revive across A→B→A", () => {
  const t = setup();
  const unapproved = t.ui.action(fixture(1), () => false);
  unapproved.props.onclick(); assert.equal(t.all(n=>n.tag==="article").length,0);
  const old = t.ui.action(fixture(1),() => true);
  old.props.onclick(); assert.equal(t.all(n=>n.tag==="article").length,1);
  const deadAction = t.all(n=>n.tag==="footer")[0].children[0];
  deadAction.props.onclick({currentTarget:deadAction});
  assert.equal(t.calls(),1); assert.equal(t.actionValid(),true);
  t.set({...variant,branch:"B",epoch:1}); assert.equal(t.ui.recheck(),false);
  assert.equal(t.fallback(),1); assert.equal(t.actionValid(),false);
  t.set({...variant,epoch:2}); t.ui.recheck();
  old.props.onclick(); deadAction.props.onclick({currentTarget:deadAction});
  assert.equal(t.all(n=>n.tag==="article").length,0); assert.equal(t.calls(),1);
});

test("opt-in artifacts can upgrade only their matched explicit pin; closed session invalidates", () => {
  const t = setup(); const i=fixture(1,{ownership:"not_owned"}); let allowed;
  assert.ok(t.add(i)); assert.doesNotMatch(t.body(),/Authorized extra/);
  assert.ok(t.add(i,(live,ownership)=>{allowed=live;assert.equal(ownership,"not_owned");return {annotation:"Authorized extra"};}));
  assert.match(t.body(),/Authorized extra/); assert.equal(allowed(),true);
  t.stop(); t.ui.recheck(); assert.equal(allowed(),false); assert.doesNotMatch(t.body(),/Authorized extra/);
});

test("absence is not zero and coverage is not passed off as performance", () => {
  const t = setup();
  t.add(fixture(1,{limited:true,guide_notes:[notes()],inclusion:[]}));
  assert.match(t.body(),/No matching usage evidence recorded/); assert.match(t.body(),/Partial coverage/);
  assert.match(t.body(),/Idea for 6–8 seats, not measured/);
  assert.doesNotMatch(t.body(),/0\/0|\bnull\b/);
  assert.equal(t.ui.key({...variant,epoch:"0"}),null);
});

// Cross-component regression: only Finder data delivery is stubbed. Real dialog
// control mounts the actual shortlist and decision table into the same node tree.
const shortlistCode = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_shortlist.js", import.meta.url), "utf8");
const rolesCode = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_draft_roles.js", import.meta.url), "utf8");

function linkedFinder(localStorage, purchase={}) {
  const document = {activeElement: null};
  const calls = [];
  let waitingDiscovery, waitingBudget;
  let activeVariant = variant, eligible = true;
  class Node {
    constructor(tag, props = {}, ...items) {
      this.tag = tag;
      this.children = [];
      this.attributes = {...props};
      this.listeners = {};
      Object.assign(this, props);
      this.append(...items);
    }
    get ownerDocument() {return document;}
    get disabled() {return this.nativeDisabled === true;}
    set disabled(value) {
      this.nativeDisabled = value;
      // Disabling the focused native control drops focus in the browser.
      if (value && document.activeElement === this) document.activeElement = root;
    }
    get isConnected() {return this === root || Boolean(this.parentElement?.isConnected);}
    get childNodes() {return this.children;}
    get firstChild() {return this.children[0];}
    get lastElementChild() {return this.children.findLast(node => node instanceof Node);}
    get textContent() {return this.children.map(node => node instanceof Node ? node.textContent : node).join("");}
    set textContent(value) {this.replaceChildren(String(value));}
    append(...items) {
      for (const item of items.flat().filter(item => item !== null && item !== undefined)) {
        if (item instanceof Node) {
          const previous = item.parentElement;
          if (previous) previous.children.splice(previous.children.indexOf(item), 1);
          item.parentElement = this;
        }
        this.children.push(item);
      }
    }
    replaceChildren(...items) {
      for (const item of this.children) if (item instanceof Node) item.parentElement = null;
      this.children = [];
      this.append(...items);
    }
    contains(node) {return this === node || this.children.some(child => child instanceof Node && child.contains(node));}
    cloneNode(deep) {
      return new Node(this.tag, this.attributes, ...(deep ? this.children.map(
        item => item instanceof Node ? item.cloneNode(true) : item) : []));
    }
    focus() {if (this.isConnected && !this.hidden) document.activeElement = this;}
    setAttribute(key, value) {this.attributes[key] = value;}
    addEventListener(type, fn) {(this.listeners[type] ||= []).push(fn);}
    click() {if (this.disabled) return; this.focus(); return this.onclick?.({currentTarget: this});}
  }
  const h = (tag, props, ...children) => new Node(tag, props, ...children);
  const root = h("main");
  const box = h("div");
  const modal = h("div", {hidden:true}, box);
  const detail = fixture(1, {ownership:"not_owned"});
  const other = fixture(2, {ownership:"unknown"});
  const states = ["interesting","test","consider_buying"].map(marker =>
    ({marker, enabled: marker === "test", generation: marker === "test" ? 1 : 0}));
  const card = {oracle_id:detail.oracle_id, name:detail.name,
    image_front:"https://cards.scryfall.io/normal/test/front.png"};
  const guide = {source:"cardmarket_guide",currency:"EUR",eur_cents:345,as_of:"2026-12-10",basis:"trend",finish:null};
  const source = vm.runInNewContext(shortlistCode + "\n" + rolesCode + "\n" + code + "\nStudioTamAbilities", {
    TextDecoder, TextEncoder, URL, URLSearchParams, document, structuredClone, localStorage, StudioTamDiscovery:{mount:({h,cardActions}) => {
      const shortlistSlot = h("div");
      return {shortlistSlot,panel:h("section", {id:"test-picker"}, shortlistSlot,
        h("div",{id:"test-one"},cardActions(detail,()=>true)),
        h("div",{id:"test-two"},cardActions(other,()=>true)),
        h("div",{id:"test-three"},cardActions(fixture(3),()=>true)),
        h("div",{id:"test-four"},cardActions(fixture(4),()=>true))),open(){},recheck(){}};
    }},
  });
  const control = source.control({h,modal,box, closeModal(){modal.hidden=true;source.closed();},
    shortlistScope:()=>activeVariant, canOpen:()=>eligible,
    addToDraft:async()=>{calls.push("DRAFT");return true;},api:async(url, verb="GET")=>{
      const parsed = new URL(url,"http://127.0.0.1");
      calls.push(verb+" "+parsed.pathname);
      assert.equal(verb,"GET");
      if (parsed.pathname === "/api/tam/shortlist") {
        if (parsed.searchParams.get("selection") === "budget") {
          assert.deepEqual([...parsed.searchParams.keys()].sort(),
            ["branch", "deck_id", "draft_stamp", "oracle_id", "revision_id", "selection"]);
          assert.equal(parsed.searchParams.get("oracle_id"), card.oracle_id);
          const payload = {oracle_id: card.oracle_id, alternative: {
            kind: "owned", oracle_id: id(2), name: "Already collected peer", in_draft: false,
          }};
          const pending = waitingBudget;
          waitingBudget = null;
          return pending || payload;
        }
        return {card,states,guide,purchase_eligible:true,budget_available:true,...purchase};
      }
      if (parsed.pathname === "/api/tam/draft-roles") {
        assert.deepEqual(Object.fromEntries(parsed.searchParams), {
          deck_id:"tam", branch:"main", revision_id:"R", draft_stamp:"",
        });
        throw new Error("matrix tested separately");
      }
      if (parsed.pathname === "/api/tam/discovery") {
        const response = waitingDiscovery;
        waitingDiscovery = null;
        return response || detail;
      }
      throw new Error("unexpected route");
    }});
  root.append(control, modal);
  const locate = (parent, predicate) => parent instanceof Node
    ? (predicate(parent) ? parent : parent.children.map(node => locate(node,predicate)).find(Boolean))
    : null;
  const byId = id => locate(root, node=>node.id===id);
  const button = (parent,text) => locate(parent,node=>node.tag==="button"&&node.textContent===text);
  const tray = () => locate(root,node=>node.class==="tam-decision");
  const drawer = () => locate(root,node=>node.attributes["aria-labelledby"]==="tam-shortlist-heading");
  const pin = n => button(byId(["test-one","test-two","test-three","test-four"][n-1]),"Compare this card").click();
  const open = async (expectQuote=true) => {
    const anchor = button(tray(),"Open card options");
    anchor.click();
    await new Promise(resolve=>setImmediate(resolve));
    if (expectQuote) assert.match(drawer().textContent,/Cardmarket EUR Trend/);
    else assert.doesNotMatch(drawer().textContent,/Cardmarket EUR Trend|Reference price/);
    return anchor;
  };
  byId("tam-discovery-open").click();
  return {document, calls, byId, button, tray, drawer, pin, open,
    setVariant(value) {activeVariant = value; source.recheckScope();},
    revoke() {eligible = false; source.recheckScope();},
    holdNextBudget() {
      let resolveResponse;
      waitingBudget = new Promise(resolve => {resolveResponse=resolve;});
      return (alternative = {kind:"owned", oracle_id:id(2), name:"Stale peer", in_draft:false}) =>
        resolveResponse({oracle_id:card.oracle_id, alternative});
    },
    refuseNextDiscovery() {
    let rejectResponse;
    waitingDiscovery = new Promise((_resolve, reject) => {rejectResponse = reject;});
    return () => rejectResponse(new Error("synthetic read failure"));
  }};
}

test("re-comparing from a pin's options closes the stale drawer immediately and restores comparison focus", async () => {
  const t = linkedFinder();
  t.pin(1);
  const oldAnchor = await t.open();
  const drawer = t.drawer();
  const oldImage = t.button(drawer,"Show front image");
  const oldMarker = t.button(drawer,"Interesting");
  const oldTransfer = t.button(drawer,"Add to current draft");
  await t.button(drawer,"Compare this card").click();
  assert.equal(drawer.hidden,true,"stale price/marker/transfer drawer must not stay visible");
  assert.equal(drawer.childNodes.length,0);
  assert.equal(oldAnchor.isConnected,false);
  assert.equal(t.document.activeElement.id,"tam-decision-heading");
  assert.match(t.tray().textContent,/Decision table · 1\/4/);
  assert.match(t.tray().textContent,/Cardmarket EUR Trend/);
  await oldImage.click(); await oldMarker.click(); await oldTransfer.click();
  assert.deepEqual(t.calls,["GET /api/tam/shortlist","GET /api/tam/discovery"]);
});

test("removing a pin retires its options without a GET or write", async () => {
  const t = linkedFinder();
  t.pin(1);
  await t.open();
  const drawer = t.drawer();
  const oldTransfer = t.button(drawer,"Add to current draft");
  t.button(t.tray(),"Remove").click();
  assert.equal(drawer.hidden,true,"no orphaned price or disabled state for removed card");
  assert.equal(drawer.childNodes.length,0);
  assert.equal(t.document.activeElement.id,"tam-decision-heading");
  assert.match(t.tray().textContent,/Decision table · 0\/4/);
  await oldTransfer.click();
  assert.deepEqual(t.calls,["GET /api/tam/shortlist"]);
});

test("unrelated pin leaves an authorized options drawer and its Back anchor intact", async () => {
  const t = linkedFinder();
  t.pin(1);
  const anchor = await t.open();
  t.pin(2);
  assert.equal(t.drawer().hidden,false);
  assert.match(t.drawer().textContent,/Cardmarket EUR Trend/);
  assert.equal(anchor.isConnected,true);
  t.button(t.drawer(),"Back to Finder").click();
  assert.equal(t.drawer().hidden,true);
  assert.equal(t.document.activeElement,anchor);
  assert.deepEqual(t.calls,["GET /api/tam/shortlist"]);
});


test("a delayed refusal preserves Compare focus, prevents duplicate reads, and permits retry", async () => {
  const t = linkedFinder();
  t.pin(1);
  await t.open();
  const drawer = t.drawer();
  const compare = t.button(drawer,"Compare this card");
  const refuse = t.refuseNextDiscovery();
  const waiting = compare.click();
  await compare.click();
  const focusWhileWaiting = t.document.activeElement;
  refuse();
  await waiting;
  assert.equal(focusWhileWaiting===compare,true,"pending Compare must remain the focused control");
  assert.equal(t.document.activeElement===compare,true,"refusal leaves Compare focus available for keyboard retry");
  assert.match(drawer.textContent,/Card unavailable for comparison/);
  assert.deepEqual(t.calls,["GET /api/tam/shortlist","GET /api/tam/discovery"]);
  await compare.click();
  assert.equal(t.document.activeElement.id,"tam-decision-heading");
  assert.equal(drawer.hidden,true);
  assert.deepEqual(t.calls,["GET /api/tam/shortlist","GET /api/tam/discovery","GET /api/tam/discovery"]);
});

test("mechanical jobs survive a pin without turning an example into a recommendation", () => {
  const t = setup();
  const note = notes({relationship:"listed_in_example",recommendation:null,transfer_en:"",transfer_de:"",
    mechanics_url:"https://example.invalid/oracle",jobs:["self_combat","blocker_now","constructor","made_up"]});
  t.add(fixture(1,{guide_notes:[note]}));
  assert.match(t.body(),/Attack limit protects this walker only/);
  assert.match(t.body(),/Makes blockers with a loyalty activation/);
  assert.doesNotMatch(t.body(),/Guide recommendation|made_up|constructor/);
  const c=t.source.capture(fixture(2,{guide_notes:[{...note,mechanics_url:"http://example.invalid"}]}));
  assert.deepEqual([...c.notes[0].jobs],[]);
});

function pickLocalReview(input) {
  const raw = new TextEncoder().encode(JSON.stringify({
    schema: "TAM_PROVISIONAL_CARD_REVIEW_V1", commander: "Tam, the Possibility",
    date: "2026-01-02", calibration: "NOT_ESTABLISHED", table_measurement: "UNMEASURED",
    rows: [{oracle_id:id(1), name:"Synthetic local only", score_0_100:45, primary_role:"land",
      status:"PROVISIONAL_SINGLE_MODEL", oracle_review:"PASS", table_evidence:"UNMEASURED",
      note_de:"Fiktive Begründung", original_row_sha256:"b".repeat(64)}],
  })).buffer;
  return input.onchange({currentTarget:{files:[{size:raw.byteLength, arrayBuffer: async()=>raw}]}});
}

test("local review is an isolated Finder tab with keyboard navigation and revocation", async () => {
  const t = linkedFinder();
  const buttons = t.byId("tam-view-provisional").parentElement;
  const keys = buttons.listeners.keydown[0];
  const key = value => keys({key:value, preventDefault() {}});
  t.byId("tam-view-discovery").focus();
  key("ArrowRight");
  assert.equal(t.document.activeElement.id, "tam-view-provisional");
  key("ArrowLeft");
  assert.equal(t.document.activeElement.id, "tam-view-discovery");
  key("End");
  assert.equal(t.document.activeElement.id, "tam-view-deck-check");
  t.byId("tam-view-provisional").click();
  const panel = t.byId("tam-panel-provisional");
  const input = t.byId("tam-provisional-file");
  assert.equal(panel.hidden, false);
  assert.equal(t.byId("tam-view-provisional").attributes["aria-selected"], "true");
  assert.equal(t.byId("tam-shortlist-open").hidden, true);

  const pick = () => pickLocalReview(input);
  const before = [...t.calls];
  await pick();
  assert.match(panel.textContent,/Synthetic local only/);
  assert.deepEqual(t.calls,before);
  t.byId("tam-view-discovery").click();
  assert.equal(t.byId("tam-shortlist-open").hidden, false);
  assert.equal(panel.hidden, true);
  assert.doesNotMatch(panel.textContent,/Synthetic local only/);
  const reviewTab = t.byId("tam-view-provisional");
  reviewTab.click();
  assert.match(panel.textContent,/Synthetic local only/);
  await pick();

  input.focus();
  t.setVariant(null); // Same Tam dialog stays open; only its draft-dependent scope disappears.
  assert.equal(panel.hidden, false);
  assert.equal(input.disabled, true);
  assert.equal(t.document.activeElement, reviewTab);
  assert.doesNotMatch(panel.textContent,/Synthetic local only/);
  t.setVariant(variant);
  assert.equal(input.disabled, false);
  assert.equal(t.document.activeElement, reviewTab,"restoring authority must not move focus back");
  assert.doesNotMatch(panel.textContent,/Synthetic local only/,"previous import never revives");

  await pick();
  const lookup = t.byId("tam-provisional-oracle");
  lookup.focus();
  t.setVariant({...variant,draft_stamp:"new"});
  assert.equal(t.document.activeElement, reviewTab,"a hidden lookup must not keep focus");
  assert.doesNotMatch(panel.textContent,/Synthetic local only/);

  await pick();
  input.focus();
  t.setVariant({...variant,branch:"B",epoch:1});
  assert.equal(t.document.activeElement, input,"do not steal from an input that remains enabled");
  assert.doesNotMatch(panel.textContent,/Synthetic local only/);
  await pick();
  t.revoke();
  assert.doesNotMatch(panel.textContent,/Synthetic local only/);
  assert.deepEqual(t.calls,before);
});

function sameListAdoption(t, pending = null) {
  const app = fs.readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
  const start = app.indexOf("async function adoptForeignDraft() {");
  const end = app.indexOf('document.addEventListener("visibilitychange"', start);
  assert.ok(start >= 0 && end > start);
  const cards = [{card_id:"fixture-tam", zone:"commander", quantity:1},
    {card_id:"fixture-kept", zone:"main", quantity:1}];
  const state = {deckId:variant.deck_id, branch:variant.branch, baseRevision:variant.revision_id,
    tab:"list", changeSeq:0, savedSeq:0, draftUpdatedAt:variant.draft_stamp, tamDraftApply:pending};
  const calls = [];
  const adopt = vm.runInNewContext(app.slice(start,end) + "\nadoptForeignDraft", {
    state, committing:false, loadSeq:variant.epoch, document:{hidden:false},
    entries:() => cards,
    activeTamAbilityDeck:() => true,
    bindTamAbilityDeck() {
      const current = state.tamDraftApply?.load === variant.epoch ? null
        : {...variant,draft_stamp:state.draftUpdatedAt};
      t.setVariant(current);
    },
    api:async (...args) => {calls.push(args); return {draft:{cards:[...cards],
      base_revision_id:variant.revision_id,updated_at:"new-same-list-stamp"}};},
  });
  return {state, calls, adopt};
}

test("same-list foreign draft adoption invalidates the Finder with the new stamp before rebinding", async () => {
  const t = linkedFinder();
  const review = t.byId("tam-view-provisional");
  review.click();
  const panel = t.byId("tam-panel-provisional");
  const input = t.byId("tam-provisional-file");
  await pickLocalReview(input);
  assert.match(panel.textContent,/Synthetic local only/);

  const {state, calls, adopt} = sameListAdoption(t);
  const lookup = t.byId("tam-provisional-oracle");
  lookup.focus();
  await adopt();
  assert.equal(state.draftUpdatedAt, "new-same-list-stamp");
  assert.doesNotMatch(panel.textContent,/Synthetic local only/);
  assert.equal(t.document.activeElement, review);
  assert.deepEqual(calls, [["/api/decks/tam/branches/main/draft"]],"adoption is a read, not a local review write");
});

test("settled same-list adoption re-enables the file chooser in the binding recheck", async () => {
  for (const active of [0, 1]) {
    const t = linkedFinder();
    const tab = t.byId("tam-view-provisional");
    tab.click();
    const file = t.byId("tam-provisional-file");
    const panel = t.byId("tam-panel-provisional");
    await pickLocalReview(file);
    const pending = {load:variant.epoch, active, requested:"old", applied:null};
    const {state, calls, adopt} = sameListAdoption(t, pending);
    t.setVariant(null);
    assert.equal(file.disabled, true);
    assert.doesNotMatch(panel.textContent,/Synthetic local only/);

    await adopt();
    assert.equal(state.tamDraftApply, active ? pending : null);
    assert.equal(file.disabled, Boolean(active), "a settled guard must be clear before the binding recheck");
    assert.equal(pending.applied, "new-same-list-stamp");
    assert.equal(pending.requested, pending.applied);
    assert.equal(t.document.activeElement, tab);
    assert.doesNotMatch(panel.textContent,/Synthetic local only/);
    assert.deepEqual(calls, [["/api/decks/tam/branches/main/draft"]]);
  }
});

test("decision rows split mana purposes, dedupe subtypes, label guide evidence", () => {
  const t = setup();
  const decision = {
    cast_planeswalkers: {status: "cast_only", colors: ["W", "U"]},
    tam_activation: {status: "not_for_activation", colors: []},
    walker_functions: [{function: "protection", evidence: "guide"}, {function: "team_combat", evidence: "job"}],
    planeswalker_subtypes: ["Chandra"],
    guide_coverage: {recommended_rows: 183, recommended_cards: 105, resolved_identities: 104, unresolved_names: 1, in_finder_pack: 25, pack_size: 32, retrieved_at: "2026-12-11", table_evidence: "four_player"},
  };
  t.add(fixture(1, {decision}));
  t.add(fixture(2, {decision: {...decision, planeswalker_subtypes: ["Chandra", "Tam"],
    cast_planeswalkers: {status: "unknown", colors: []},
    tam_activation: {status: "conditional", colors: ["R"]}}}));
  const body = t.body();
  assert.match(body, /Casting planeswalkers:\s+restricted to casting · WU/);
  assert.match(body, /Tam’s WUBRG activation:\s+cannot pay the activation/);
  assert.match(body, /Casting planeswalkers:\s+unknown/);
  assert.match(body, /Tam’s WUBRG activation:\s+conditional · R/);
  assert.match(body, /Walker function \/ protection \/ recovery:\s+Protection \(guide-described\) · Restricts attacks against your walkers \(mechanical job\)/);
  assert.match(body, /hypothetical board \(each once, no guarantee\): Chandra · Tam/);
  assert.match(body, /183 positive guide statements on 105 raw names \(104 resolved identities, 1 unknown\); 25\/32 packaged starter cards\. Guides for a standard four-player context; no measured 6–8-seat suitability\./);
  assert.doesNotMatch(body, /win rate|guaranteed/i);
});

test("missing decision data renders unknown, never zero or a rating", () => {
  const t = setup();
  t.add(fixture(1));
  assert.match(t.body(), /Casting planeswalkers:\s+unknown/);
  assert.match(t.body(), /Tam’s WUBRG activation:\s+unknown/);
  assert.doesNotMatch(t.body(), /Guide evidence:/);
});

test("browser snapshot controls stay isolated in the local review tab and never call Studio APIs", async () => {
  const values = new Map(), storageCalls = [];
  const t = linkedFinder({
    getItem(key) {storageCalls.push("get"); return values.get(key) ?? null;},
    setItem(key, value) {storageCalls.push("set"); values.set(key, value);},
    removeItem(key) {storageCalls.push("remove"); values.delete(key);},
  });
  const review = t.byId("tam-view-provisional");
  const panel = t.byId("tam-panel-provisional");
  const before = [...t.calls];
  review.click();
  const input = t.byId("tam-provisional-file"), remember = t.byId("tam-provisional-remember");
  const restore = t.byId("tam-provisional-restore"), forget = t.byId("tam-provisional-forget");
  await pickLocalReview(input);
  assert.deepEqual(storageCalls, []);
  remember.click();
  assert.equal(values.size, 1);
  assert.deepEqual(storageCalls, ["set"]);
  t.byId("tam-view-discovery").click();
  assert.equal(panel.hidden, true);
  assert.doesNotMatch(panel.textContent, /Synthetic local only/);
  restore.onclick(); forget.onclick(); remember.onclick();
  assert.deepEqual(storageCalls, ["set"], "stale hidden actions must not access the snapshot");
  review.click();
  assert.match(panel.textContent, /Synthetic local only/, "the committed file survives same-scope tab navigation without a storage read");
  restore.click();
  assert.match(panel.textContent, /Synthetic local only/);
  assert.deepEqual(storageCalls, ["set", "get"]);
  t.setVariant(null);
  assert.equal(restore.disabled, true);
  assert.equal(t.document.activeElement, review);
  assert.doesNotMatch(panel.textContent, /Synthetic local only/);
  restore.onclick(); forget.onclick();
  assert.deepEqual(storageCalls, ["set", "get"]);
  t.setVariant(variant);
  assert.doesNotMatch(panel.textContent, /Synthetic local only/);
  forget.click();
  assert.equal(values.size, 0);
  assert.deepEqual(storageCalls, ["set", "get", "remove"]);
  t.revoke();
  restore.onclick(); forget.onclick();
  assert.deepEqual(storageCalls, ["set", "get", "remove"]);
  assert.deepEqual(t.calls, before);
});

test("incomplete guide coverage is not rendered", () => {
  const t = setup();
  t.add(fixture(1, {decision: {guide_coverage: {recommended_cards: 105}}}));
  assert.doesNotMatch(t.body(), /Guide evidence:/);
});

test("same-valued scope returning after revocation cannot revive a previous discovery click", () => {
  const t = setup();
  const old = t.ui.action(fixture(1), () => true);
  t.set({...variant, branch:"B"}); t.ui.recheck();
  t.set({...variant}); t.ui.recheck();
  old.props.onclick();
  assert.equal(t.all(n=>n.tag==="article").length, 0);
});

test("in-flight detail cannot attach to a removed then reselected Oracle ID", () => {
  const t = setup(), card = fixture(1);
  t.add(card);
  const old = t.ui.requestFor(card.oracle_id);
  t.all(n=>n.tag==="button" && n.props["aria-label"]?.includes("Remove Card 1"))[0].props.onclick({});
  t.add(card); assert.equal(old(),false);
  assert.equal(t.ui.requestFor(card.oracle_id)(),true);
});

test("Tier-first compare survives switching to Finder, without a private request; explicit clear removes it", async () => {
  const t = linkedFinder(), before = [...t.calls];
  t.byId("tam-view-provisional").click();
  const panel = t.byId("tam-panel-provisional");
  await pickLocalReview(t.byId("tam-provisional-file"));
  const stale = t.button(panel,"Compare"); stale.click();
  t.byId("tam-view-discovery").click();
  t.pin(2);
  assert.match(t.tray().textContent,/Synthetic local only/);
  assert.match(t.tray().textContent,/Card 2/);
  assert.match(t.tray().textContent,/45\/100/);
  t.byId("tam-view-provisional").click();
  stale.click(); // old tab control must not remove the same selected row.
  assert.match(t.tray().textContent,/Synthetic local only/);
  t.button(panel,"Clear active review").click();
  assert.doesNotMatch(t.tray().textContent,/Synthetic local only/);
  assert.match(t.tray().textContent,/Card 2/);
  assert.deepEqual(t.calls,before);
});

test("selected-face opt-in retains control focus and readable Oracle during loading, failure and retry", async () => {
  const t = linkedFinder(); t.pin(1); await t.open();
  const tray = t.tray(), load = t.button(tray,"Load this face · Scryfall");
  assert.ok(load, "the validated open drawer enriches this exact pin without re-comparing");
  load.click(); assert.equal(t.document.activeElement,load); assert.equal(load.hidden,false);
  const walk = (n, check) => !n?.tag ? null : check(n) ? n : n.children.map(child=>walk(child,check)).find(Boolean);
  const oracle = walk(tray,n=>n.class==="tam-dc-face-oracle");
  const img = walk(tray,n=>n.tag==="img");
  assert.equal(oracle.hidden,false);assert.equal(img.hidden,true);
  img.listeners.error[0]();
  assert.equal(oracle.hidden,false);assert.match(oracle.textContent,/Image unavailable/);
  assert.match(load.textContent,/Retry image/);load.click();
  const images=[]; const all=n=>{if(n?.tag){if(n.tag==="img")images.push(n);n.children.forEach(all);}};all(tray);
  images.at(-1).listeners.load[0]();assert.equal(oracle.hidden,true);
  assert.equal(t.document.activeElement,load);assert.equal(load.textContent,"Read Oracle text");
  load.click();assert.equal(oracle.hidden,false);assert.equal(load.textContent,"Show loaded image");
  load.click();assert.equal(oracle.hidden,true);
  assert.deepEqual(t.calls,["GET /api/tam/shortlist"]);
});

test("budget only loads from a separate click in the open, confirmed nonowned selection", async () => {
  const t = linkedFinder();
  t.pin(1);
  await t.open();
  const drawer = t.drawer();
  assert.deepEqual(t.calls, ["GET /api/tam/shortlist"]);
  assert.doesNotMatch(drawer.textContent, /Already collected peer/);
  await t.button(drawer, "Check same-job alternative").click();
  assert.deepEqual(t.calls, ["GET /api/tam/shortlist", "GET /api/tam/shortlist"]);
  assert.match(drawer.textContent, /Already owned: Already collected peer/);
  assert.doesNotMatch(drawer.textContent.split("Already owned:")[1], /EUR|reference price/i);
});

test("server-denied purchase scope exposes no budget action or price, even if a number was present", async () => {
  const t = linkedFinder(undefined, {purchase_eligible:false, budget_available:true});
  t.pin(1);
  await t.open(false);
  const drawer = t.drawer();
  assert.equal(t.button(drawer, "Check same-job alternative"), undefined);
  assert.doesNotMatch(t.tray().textContent,/Cardmarket EUR Trend/);
  assert.deepEqual(t.calls, ["GET /api/tam/shortlist"]);
});

test("a lower separate estimate is not called cheaper than the displayed Cardmarket trend", async () => {
  const t = linkedFinder();
  t.pin(1);
  await t.open();
  const resolve = t.holdNextBudget();
  const pending = t.button(t.drawer(), "Check same-job alternative").click();
  resolve({kind:"cheaper", oracle_id:id(2), name:"Peer", source:"scryfall_finder_estimate",
    currency:"EUR", finish:"nonfoil", as_of:"2026-12-09", eur_cents:400, reference_eur_cents:425});
  await pending;
  const text = t.drawer().textContent;
  assert.match(text, /Cardmarket EUR Trend · 3\.45 EUR · As of 2026-12-10/);
  assert.match(text, /Scryfall estimates · Nonfoil · As of 2026-12-09 · Selected card: 4\.25 EUR · Peer: 4\.00 EUR/);
  assert.doesNotMatch(text, /Lower-price alternative|cheaper than|savings/i);
  assert.deepEqual(t.calls, ["GET /api/tam/shortlist", "GET /api/tam/shortlist"]);
});

test("an owned trend is optional collection information, not a budget recommendation", async () => {
  const t = linkedFinder(undefined, {purchase_eligible:false, budget_available:false,
    collection_guide:{collection_basis:"exact",source:"cardmarket_guide",currency:"EUR",eur_cents:345,
      as_of:"2026-12-10",basis:"trend",finish:"nonfoil",
      printing:{product_id:71,scryfall_id:id(1),set_code:"tst",collector_number:"1"}}});
  t.pin(1);
  await t.open();
  const summary = t.drawer().lastElementChild.children.find(el => el.tag === "details")?.firstChild;
  assert.equal(summary?.tag, "summary");
  assert.equal(summary.parentElement.tag, "details");
  assert.notEqual(summary.parentElement.open, true);
  assert.match(summary.textContent, /Already owned/);
  assert.doesNotMatch(summary.textContent, /EUR/);
  assert.match(summary.parentElement.textContent, /Owned printing/);
  assert.equal(t.button(t.drawer(), "Check same-job alternative"), undefined);
  assert.doesNotMatch(t.tray().textContent, /Owned printing/, "no transfer onto a not-owned pin");
  assert.deepEqual(t.calls, ["GET /api/tam/shortlist"]);
});

test("a stale budget answer cannot reappear after the reference is removed", async () => {
  const t = linkedFinder();
  t.pin(1);
  await t.open();
  const drawer = t.drawer();
  const staleButton = t.button(drawer, "Check same-job alternative");
  const release = t.holdNextBudget();
  const reading = staleButton.click();
  await staleButton.click(); // At most one explicit read in flight for the selected card.
  assert.equal(t.calls.length, 2);
  t.button(t.tray(),"Remove").click();
  release();
  await reading;
  await staleButton.click();
  assert.equal(t.calls.length, 2);
  assert.equal(drawer.hidden,true);
  assert.equal(drawer.childNodes.length,0);
  assert.doesNotMatch(t.tray().textContent,/Stale peer/);
});

test("Deck prüfen blocks hidden options and face loads, then restores all four pins and the existing EUR annotation", async () => {
  const t = linkedFinder();
  for (const n of [1,2,3,4]) t.pin(n);
  assert.equal(t.calls.length,0,"a pin is not a request for private price data");
  const staleOption = await t.open();
  const staleDrawerImage = t.button(t.drawer(),"Show front image");
  const staleCompareImage = t.button(t.tray(),"Load this face · Scryfall");
  const staleRemove = t.button(t.tray(),"Remove");
  const staleShortlist = t.byId("tam-shortlist-open");
  const staleBudget = t.button(t.drawer(),"Check same-job alternative");
  const releaseBudget = t.holdNextBudget();
  const budgetRead = staleBudget.click();
  assert.ok(staleCompareImage,"current selected options attached authorized media to the exact pin");
  assert.match(t.tray().textContent,/Cardmarket EUR Trend/);
  t.byId("tam-view-deck-check").click();
  assert.equal(t.byId("tam-panel-deck-check").hidden,false);
  assert.equal(t.byId("tam-view-deck-check").attributes["aria-selected"],"true");
  assert.equal(t.tray().parentElement.hidden,true);
  assert.equal(t.tray().parentElement.inert,true);
  assert.equal(t.drawer().hidden,true);
  releaseBudget();
  await budgetRead;
  const expected = ["GET /api/tam/shortlist","GET /api/tam/shortlist","GET /api/tam/draft-roles"];
  assert.deepEqual(t.calls,expected);
  await staleBudget.click();
  await staleOption.click();
  staleDrawerImage.click();
  staleCompareImage.click();
  staleRemove.click();
  await staleShortlist.click();
  assert.deepEqual(t.calls,expected);
  assert.equal(t.drawer().hidden,true);
  assert.equal(t.drawer().childNodes.length,0);
  assert.equal(staleCompareImage.textContent,"Load this face · Scryfall");
  assert.match(t.tray().textContent,/Decision table · 4\/4/);
  t.byId("tam-view-discovery").click();
  assert.equal(t.tray().parentElement.hidden,false);
  assert.equal(t.tray().parentElement.inert,false);
  for (const n of [1,2,3,4]) assert.match(t.tray().textContent,new RegExp(`Card ${n}`));
  assert.match(t.tray().textContent,/Cardmarket EUR Trend/);
  await t.open();
  assert.deepEqual(t.calls,[...expected,"GET /api/tam/shortlist"]);
});

test("mana scenario accepts more than two explicit cards while keeping four comparison slots and bounded search", () => {
  const t = manaTable();
  const uid = n => `00000000-0000-0000-0000-${String(n).padStart(12, "0")}`;
  const removePin = index => t.all(n => n.tag === "button" && n.children.includes("Remove"))[index].props.onclick();
  const colors = ["W", "U", "B", "R", "G"];
  // Add 5 distinct single-color sources + 1 planeswalker (6 scenario cards total), cycling through the 4 comparison slots.
  for (let i = 0; i < 5; i++) {
    const n = i + 1;
    t.add(fixture(n, {oracle_id: uid(n), name: `Source ${n}`,
      decision: {mana_modes: [{kind: "free", colors: [colors[i]], amount: 1}]}}));
    const buttons = t.all(el => el.tag === "button" && el.children.includes("Use in mana scenario"));
    buttons[buttons.length - 1].props.onclick();
    if (i >= 3) removePin(0); // Free a comparison slot without touching the scenario.
  }
  t.add(fixture(6, {oracle_id: uid(6), name: "Walker 6",
    type_line: "Legendary Planeswalker — Test", mana_cost: "{1}{G}"}));
  const walkerBtns = t.all(el => el.tag === "button" && el.children.includes("Use in mana scenario"));
  walkerBtns[walkerBtns.length - 1].props.onclick();

  assert.match(t.body(), /Decision table · 4\/4/);
  assert.match(t.body(), /Scenario cards \(6\/32\)/);
  t.change("Tam", "on_board");
  t.change("Goal", "activation");
  t.pending();
  t.confirm();
  assert.match(t.body(), /Payable under these assumptions/);
  for (let i = 1; i <= 5; i++) assert.match(t.body(), new RegExp(`Source ${i} ${colors[i - 1]} →`));

  // Walker + activation needs 1 extra G (since Tam discounts {1} generic to 0, leaving {G} + WUBRG).
  t.change("Goal", "walker_and_activation");
  t.change("Planeswalker", uid(6));
  t.pending();
  t.confirm();
  assert.match(t.body(), /Not payable under these assumptions/);
  t.change("Assumed Forest", "1");
  t.pending();
  t.confirm();
  assert.match(t.body(), /Payable under these assumptions/);

  // close() clears both scenario state and scenarioList DOM buttons.
  t.ui.close();
  assert.match(t.body(), /Scenario cards \(0\/32\)/);
  assert.doesNotMatch(t.body(), /Remove from scenario:/);
});

test("mana scenario enforces MAX_RESOURCES (32) cap and bounded solver search_limit with assumed basics", () => {
  const t = manaTable();
  const uid = n => `00000000-0000-0000-0000-${String(n).padStart(12, "0")}`;
  const removePin = index => t.all(n => n.tag === "button" && n.children.includes("Remove"))[index].props.onclick();
  for (let n = 1; n <= 32; n++) {
    t.add(fixture(n, {oracle_id: uid(n), name: `Card ${n}`,
      decision: {mana_modes: [{kind: "free", colors: ["G"], amount: 1}]}}));
    const buttons = t.all(el => el.tag === "button" && el.children.includes("Use in mana scenario"));
    buttons[buttons.length - 1].props.onclick();
    removePin(0);
  }
  assert.match(t.body(), /Scenario cards \(32\/32\)/);

  // 33rd distinct card is rejected cleanly with the limit message.
  t.add(fixture(33, {oracle_id: uid(33), name: "Card 33",
    decision: {mana_modes: [{kind: "free", colors: ["U"], amount: 1}]}}));
  const buttons33 = t.all(el => el.tag === "button" && el.children.includes("Use in mana scenario"));
  buttons33[buttons33.length - 1].props.onclick();
  assert.match(t.body(), /Maximum 32 scenario cards selected/);
  assert.match(t.body(), /Scenario cards \(32\/32\)/);

  // 32 scenario cards + 1 assumed basic = 33 active sources > MAX_RESOURCES => search_limit (unknown, never payable).
  t.change("Assumed Island", "1");
  t.confirm();
  assert.match(t.body(), /Unknown – search limit reached/);
  assert.doesNotMatch(t.body(), /Payable under/);

  // Removing one scenario card brings count to 31/32 and allows adding Card 33.
  t.remove(1);
  assert.match(t.body(), /Scenario cards \(31\/32\)/);
  const buttons33Again = t.all(el => el.tag === "button" && el.children.includes("Use in mana scenario"));
  buttons33Again[buttons33Again.length - 1].props.onclick();
  assert.match(t.body(), /Scenario cards \(32\/32\)/);
  assert.match(t.body(), /Remove from scenario: Card 33/);
});

// #2459 review P2: the "Use in mana scenario" action follows the payment section, not the comparison.
test("the mana action does nothing while the payment section is hidden, even if comparison is visible", () => {
  let payment = true;
  const t = manaTable(() => true, () => payment);
  const card = fixture(1, {type_line: "Legendary Planeswalker — A", mana_cost: "{G}"});
  t.add(card);
  payment = false; // for example the provisional or rating-import view
  t.addScenario(0);
  t.add(fixture(2, {type_line: "Legendary Planeswalker — A", mana_cost: "{G}"}));
  assert.equal(t.all(n => n.tag === "button" && String(n.children[0]).startsWith("Remove from scenario")).length, 0);
  assert.doesNotMatch(t.body(), /Selected for mana scenario/);
  payment = true;
  t.addScenario(0);
  assert.equal(t.all(n => n.tag === "button" && n.children.includes("Remove from scenario: Card 1")).length, 1);
  // Removal is guarded the same way.
  payment = false;
  t.remove(1);
  assert.equal(t.all(n => n.tag === "button" && n.children.includes("Remove from scenario: Card 1")).length, 1);
});
