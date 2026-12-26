"""Tam picker shortcuts, live guide details and stale-response controls."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


def test_workspace_shortcuts_read_only_with_honest_empty_and_stale_states() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not available")
    # Exercise the shipped discovery module and its asynchronous API boundary.
    # This fixture supplies only the DOM operations used by that boundary.
    script = r"""
        const assert = require("node:assert/strict");
        const vm = require("node:vm");
        const fs = require("node:fs");
        const body = {};
        const document = {body, activeElement: body};
        function h(tag, props, ...children) {
          const el = {tag, props:{...props}, children, connected:true, handlers:{},
            value: props.value ?? (tag === "select" ? children[0].props.value : ""),
            checked: props.checked ?? false, hidden: props.hidden ?? false,
            setAttribute(key, value) { this.props[key] = value; },
            removeAttribute(key) { delete this.props[key]; },
            addEventListener(name, fn) { this.handlers[name] = fn; },
            // The DOM method accepts (Node or DOMString), not the optional
            // child convention used by the Studio's h() helper.
            replaceChildren(...items) {
              this.children = items.map(item => item && typeof item === "object" ? item : String(item));
            },
            append(...items) { this.children.push(...items); },
            focus() { document.activeElement = this; },
            contains(node) { return this === node || this.children.some(c => c?.contains?.(node)); },
            get isConnected() { return this.connected; },
          };
          return el;
        }
        const walk = function* (node) {
          if (!node || typeof node !== "object") return;
          yield node;
          for (const child of node.children || []) yield* walk(child);
        };
        const hasText = (node, value) => node?.textContent === value ||
          (node?.children || []).some(c => c === value || hasText(c,value));
        const source = fs.readFileSync(process.argv[1],"utf8");
        const picker = vm.runInNewContext(source + "; StudioTamDiscovery", {document,URLSearchParams});
        let scope = {deck_id:"synthetic",branch:"main",revision_id:"r1",draft_stamp:"",epoch:1};
        const calls = [];
        const fixture = {oracle_id:"00000000-0000-4000-8000-000000000022",
          name:"Synthetic option", ownership:"unknown", type_line:"Planeswalker",
          guide_notes:[], sample:null};
        let answer = {rows:[fixture],next_offset:null};
        let resolve, reject;
        const api = (...args) => {
          assert.equal(args.length,1,"navigation sends only GET");
          const url = new URL(args[0],"http://localhost");
          calls.push(Object.fromEntries(url.searchParams));
          assert.equal(url.pathname,"/api/tam/discovery");
          if (url.searchParams.has("oracle_id")) return new Promise((done,fail)=>{resolve=done;reject=fail;});
          return answer ? Promise.resolve(answer) : Promise.reject({status:503,detail:"store_unavailable"});
        };
        const ui = picker.mount({h,api,scope:()=>scope,live:()=>true});
        const nodes = pred => [...walk(ui.panel)].filter(pred);
        const button = name => nodes(n=>n.tag==="button" && n.children[0]===name)[0];
        const press = name => {
          const el = button(name);
          assert.ok(el,"missing control: "+name);
          el.focus();
          el.props.onclick({currentTarget:el});
          return el;
        };
        const flush=()=>new Promise(done=>setImmediate(done));
        function request(group, facet, owned, query="") {
          const value=calls.at(-1);
          assert.equal(value.group,group);
          assert.equal(value.facet,facet);
          assert.equal(value.owned,String(owned));
          assert.equal(value.query,query);
          assert.equal(value.offset,"0");
          assert.equal(value.branch,"main");
        }
        (async()=>{
          assert.equal(calls.length,0);
          ui.open();
          await flush();
          request("planeswalkers","all",false);
          const order = nodes(n=>n.tag==="select" && n.props["aria-label"]==="Result order")[0];
          assert.ok(order);
          assert.equal(calls.at(-1).sort,"name_asc");
          assert.ok(order.children.some(n=>n.props.value==="guide_first"));
          const ordering = nodes(n=>n.tag==="p" && n.children.some(
            t=>typeof t==="string" && t.includes("Brackets 3, 4 and 5")))[0];
          assert.ok(ordering);
          assert.equal(ordering.hidden,true);
          answer={...answer,evidence_order:"attributed_guide_only"};
          order.value="guide_first";
          order.handlers.change();
          await flush();
          assert.equal(calls.at(-1).sort,"guide_first");
          assert.equal(ordering.hidden,false);
          order.value="name_asc";
          order.handlers.change();
          await flush();
          assert.equal(calls.at(-1).sort,"name_asc");
          assert.equal(ordering.hidden,true);
          const guide=press("Guide walker picks");
          await flush();
          request("planeswalkers","guide",false);
          assert.equal(guide.props["aria-pressed"],"true");
          assert.equal(document.activeElement,guide);
          const allWalkers=press("All Planeswalkers");
          await flush();
          request("planeswalkers","all",false);
          assert.equal(allWalkers.props["aria-pressed"],"true");
          assert.equal(guide.props["aria-pressed"],"false");
          assert.equal(document.activeElement,allWalkers);
          answer={rows:[],next_offset:null};
          const fixing=press("Mana lands");
          await flush();
          request("lands","fixing",false);
          assert.equal(guide.props["aria-pressed"],"false");
          assert.equal(allWalkers.props["aria-pressed"],"false");
          assert.equal(fixing.props["aria-pressed"],"true");
          assert.equal(button("Clear filters").hidden,false);
          press("Clear filters");
          await flush();
          request("lands","all",false);
          assert.equal(button("Clear filters").hidden,true);
          answer={rows:[fixture],next_offset:null};
          press("Table support");
          await flush();
          request("support","multiplayer",false);
          const owned=press("My collection");
          await flush();
          request("support","multiplayer",true);
          assert.equal(owned.props["aria-pressed"],"true");
          const inspector=nodes(n=>n.tag==="section" && n.props["class"]==="tam-selection")[0];
          assert.ok(inspector);
          const baseDetail={...fixture,oracle_text:"Ordinary printed effect",facts:[],inclusion:[]};
          press(fixture.name);
          resolve(baseDetail);
          await flush();
          assert.equal(hasText(inspector,baseDetail.oracle_text),true);
          assert.equal(hasText(inspector,"null"),false);
          assert.equal(nodes(n=>n.props["class"]==="tam-guide-pick").length,0);
          const note={roles:["protection"],recommendation:{
            roles:["protection"],why_en:"Protect your walkers",why_de:"Planeswalker schützen",
          },source_url:"https://example.invalid/guide",source_title:"Synthetic Guide",source_date:"2026-12-10",
            note_en:"Protect the table position",note_de:"Die Feldposition schützen",
            scope_en:"Sample tabletop context",scope_de:"Beispiel-Tischkontext"};
          press(fixture.name);
          resolve({...baseDetail,guide_notes:[note]});
          await flush();
          const picks=nodes(n=>n.props["class"]==="tam-guide-pick");
          assert.equal(picks.length,1);
          assert.equal(hasText(picks[0],"Guide pick"),true);
          assert.equal(hasText(picks[0],"Protect your walkers"),true);
          const sourceLink=[...walk(picks[0])].find(n=>n.tag==="a" && n.props.href===note.source_url);
          assert.ok(sourceLink);
          assert.equal(hasText(sourceLink,"Synthetic Guide · Source date: 2026-12-10"),true);
          assert.match(sourceLink.props.title,/otherwise, the date the source was checked/);
          assert.equal(hasText(inspector,"null"),false);
          answer={...answer,evidence_order:"attributed_guide_only"};
          order.value="guide_first";
          order.handlers.change();
          await flush();
          assert.equal(ordering.hidden,false);
          const trigger=press(fixture.name);
          assert.equal(calls.at(-1).oracle_id,fixture.oracle_id);
          assert.equal(trigger.props["aria-current"],"true");
          scope={...scope,branch:"sibling",epoch:2};
          ui.recheck();
          resolve({...fixture,oracle_text:"STALE SENTINEL",facts:[],inclusion:[]});
          await flush();
          assert.equal(trigger.props["aria-current"],undefined);
          assert.equal(ordering.hidden,true,"A stale branch must not display the old ordering note");
          assert.equal(hasText(ui.panel,"STALE SENTINEL"),false);
          assert.equal(document.activeElement.props.id,"tam-discovery-query");
          assert.equal(hasText(ui.panel,"The variant changed. Reopen the card picker."),true);
          ui.open();
          await flush();
          press(fixture.name);
          resolve({...fixture,oracle_id:"wrong"});
          await flush();
          assert.equal(hasText(ui.panel,"Card unavailable for this variant."),true);
          const busy="The Studio store is busy. Try again.";
          press(fixture.name);
          reject({status:503,detail:"store_unavailable"});
          await flush();
          assert.equal(hasText(ui.panel,busy),true,"a busy store is not a wrong deck (card)");
          answer=null;
          press("Table support");
          await flush();
          assert.equal(nodes(n=>n.textContent===busy).length>0,true,"a busy store is not a wrong deck (list)");
          assert.equal(hasText(ui.panel,"Discovery is unavailable for this variant."),false);
          console.log(JSON.stringify([
            "quick filters","guide sort opt-in and bracket disclosure","empty recovery","guide and no-guide details","stale and wrong card rejection",
          ]));
        })().catch(error=>{console.error(error);process.exitCode=1;});
    """
    result = subprocess.run(
        [node, "-e", script, str(STATIC / "tam_discovery.js")],
        check=False,
        text=True,
        capture_output=True,
        timeout=5,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == [
        "quick filters",
        "guide sort opt-in and bracket disclosure",
        "empty recovery",
        "guide and no-guide details",
        "stale and wrong card rejection",
    ]
