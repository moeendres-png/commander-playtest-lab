"""Commander-specific Finder facets (BUILD #2123); no source, deck or ranking writes."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src/commander_lab/studio/static"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js required")
def test_finder_focus_selection_and_stack() -> None:
    script = (STATIC / "finder_focus.js").read_text(encoding="utf-8")
    probe = r"""
const assert = require("node:assert/strict");
const tam = "Tam, the Possibility", chu = "Chulane, Teller of Tales";
function h(tag, props, ...children) {
  return {
    ...props, tag, children,
    setAttribute(k,v) { this[k] = v; },
    getAttribute(k) { return this[k]; },
    removeAttribute(k) { delete this[k]; },
    replaceChildren(...kids) { this.children = kids; },
  };
}
const make = (name,missing=false) => {
  const host = h("div", { hidden: true });
  const api = StudioFinderFocus.mount({
    host, h, commander: name, copy: (en,de)=>en,
    scope: () => ({ missing, free: !missing }),
    refresh() {}, switchScope: async () => {},
  });
  return { api, host };
};
assert.equal(make("Other").api, null);
const rows = [
  { type_line: "Creature", text: "Landfall — Whenever a land enters under your control, draw a card." },
  { type_line: "Land", text: "{T}: Add {G}." },
  { type_line: "Artifact", text: "{T}: Add one mana of any color." },
  { type_line: "Sorcery", text: "Search your library for a basic land card, put it onto the battlefield tapped, then shuffle." },
  { type_line: "Enchantment", text: "At the beginning of each draw step, proliferate." },
  { type_line: "Legendary Planeswalker — Test", text: "+1: Draw two cards." },
  { type_line: "Instant", text: "Destroy target planeswalker." },
  { roles: ["mana_dork", "card_advantage"] },
  { roles: ["landfall"] },
  {},
];
const {api,host} = make(chu);
const before = JSON.stringify(rows);
assert.equal(api.apply(rows), rows);
const controls = host.children[0].children[1].children;
assert.deepEqual(controls.map(b=>b.children[2].textContent), ["10","3","2","3"]);
assert.equal(controls[0]["aria-pressed"], "true");
controls[2].onclick();
assert.equal(api.key(), "landfall");
assert.deepEqual(api.apply(rows), [rows[0],rows[8]]);
assert.equal(controls[2]["aria-pressed"], "true");
assert.equal(api.label(),"Landfall");
assert.equal(api.matches(rows[4]),false);
assert.deepEqual(api.apply([rows[1],rows[8]]),[rows[8]]);
assert.deepEqual(api.apply([]),[]);
api.apply([], true);
assert.equal(controls[2].children[2].textContent,"\u2013");
api.restore("draw");
assert.deepEqual(api.apply(rows),[rows[0],rows[5],rows[7]]);
api.clear();
assert.equal(api.label(), "");
const candidates = make(tam,true);
candidates.api.apply([{ in_collection: false, owned: 0, text: "Proliferate." }]);
assert.equal(candidates.host.children[1].children[0].textContent,"No confirmed copies · budget unverified");
assert.equal(candidates.host.children[0].children[0].children[1]["aria-pressed"],"true");
const t = make(tam).api;
t.restore("landfall");
assert.equal(t.key(), "");
t.restore("mana");
assert.deepEqual(t.apply(rows),[rows[2],rows[3],rows[7]]);
t.restore("walkers");
assert.deepEqual(t.apply(rows),[rows[5]]);
t.restore("proliferate");
assert.deepEqual(t.apply(rows),[rows[4]]);
assert.equal(JSON.stringify(rows),before);
console.log(JSON.stringify({ok:true}));
"""
    done = subprocess.run(
        ["node", "-e", script + "\n" + probe], text=True, capture_output=True, check=True
    )
    assert json.loads(done.stdout) == {"ok": True}
