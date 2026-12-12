import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";

const code = fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_compare.js", import.meta.url), "utf8") + "\n" + fs.readFileSync(new URL("../../src/commander_lab/studio/static/tam_abilities.js", import.meta.url), "utf8");
const outside = () => { throw Error("local view attempted external access"); };
const doc = {activeElement:null};
const {source, decisionSource} = vm.runInNewContext(code + "\n({source:StudioTamProvisional, decisionSource:StudioTamDecision})", {
  document:doc, URL, structuredClone,
  TextDecoder, TextEncoder, fetch: outside, localStorage: {setItem: outside, getItem: outside, removeItem: outside},
});
const id = n => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
const row = (n, fields = {}) => ({
  oracle_id: id(n), name: `Synthetic specimen ${n}`, score_0_100: 67,
  primary_role: "interaction_single", status: "PROVISIONAL_SINGLE_MODEL", oracle_review: "PASS",
  table_evidence: "UNMEASURED", note_de: "Erfundene Begründung zur lokalen Probe.",
  original_row_sha256: n.toString(16).padStart(64, "0"), ...fields,
});
const report = (rows = [row(1)], fields = {}) => ({
  schema: "TAM_PROVISIONAL_CARD_REVIEW_V1", commander: "Tam, the Possibility",
  date: "2026-12-11", calibration: "NOT_ESTABLISHED", table_measurement: "UNMEASURED",
  rows, ...fields,
});
const rows = count => Array.from({length: count}, (_, n) => row(n + 1));
const parse = x => source.parse(JSON.stringify(x));
const encode = value => new TextEncoder().encode(JSON.stringify(value)).buffer;
const file = value => {
  const b = encode(value);
  return {size: b.byteLength, arrayBuffer: async () => b};
};

function fixture(language = "en", storage) {
  let focused = null, live = true, refocused = 0;
  const ownerDocument = {get activeElement() { return focused; }};
  let context = {deck_id: "tam-fixture", branch: "one", revision_id: "initial", draft_stamp: "", epoch: 1};
  class Node {
    constructor(tag, props, children) {
      this.tag = tag;
      this.children = children;
      this.props = {...props};
      this.ownerDocument = ownerDocument;
      Object.assign(this, props);
    }
    get textContent() {return this.children.map(node => node instanceof Node ? node.textContent : node).join(" ");}
    set textContent(value) {this.children = [String(value)];}
    replaceChildren(...children) {this.children = children;}
    append(...items) {this.children.push(...items);}
    focus() {focused = this;}
    contains(other) {return this === other || this.children.some(n => n instanceof Node && n.contains(other));}
    setAttribute(name, value) {this.props[name] = String(value);}
  }
  const h = (tag, props, ...children) => new Node(tag, props, children);
  const copy = (en,de) => language === "de" ? de : en;
  const decision = decisionSource.mount({h, copy, scope:()=>context, live:()=>live, openDraftAction:outside, refocus:()=>{}});
  const local = source.mount({h, decision, copy: (en, de) => language === "de" ? de : en, scope: () => context, live: () => live,
    refocus: () => { focused = null; refocused++; }, storage});
  local.panel.hidden = false;
  function all(node, tag) {
    return node instanceof Node ? [...node.tag === tag ? [node] : [], ...node.children.flatMap(n => all(n, tag))] : [];
  }
  const byId = (tag, id) => all(local.panel, tag).find(node => node.id === id);
  const input = byId("input", "tam-provisional-file"), lookup = byId("input", "tam-provisional-oracle");
  const submit = (...files) => {input.files = files; return input.onchange({currentTarget: input});};
  const filter = value => {lookup.value = value; lookup.oninput();};
  return {local, decision, input, submit, filter, byId, focused: () => focused, all: tag => [...all(local.panel, tag), ...all(decision.tray, tag)],
    text: () => local.panel.textContent + " " + decision.tray.textContent, scope: v => {context = v && {...context, ...v};},
    live: v => {live = v;}, refocused: () => refocused};
}

test("recognizes exact version, scope and safe reviewed sample; preserves scores and source order", () => {
  const read = parse(report([row(2, {score_0_100: 0}), row(1, {score_0_100: 100, primary_role: "walker"})]));
  assert.equal(read.date, "2026-12-11");
  assert.deepEqual(Array.from(read.rows, x => [x.oracle_id, x.score_0_100]), [[id(2), 0], [id(1), 100]]);
  assert.equal(read.rows[1].primary_role, "walker");
});

test("wrong commander, schema, calendar date, calibration, measured table or unexpected metadata reject the complete file", () => {
  for (const fields of [
    {commander: "Chulane, Teller of Tales"}, {commander: ["Tam, the Possibility"]}, {schema: "other"},
    {date: "2026-02-29"}, {date: "2026-2-02"}, {calibration: "PASS"}, {table_measurement: "MEASURED"},
    {inventory: ["no private payload beyond expected records"]},
  ]) assert.throws(() => parse(report(undefined, fields)));
  assert.equal(parse(report(undefined, {date: "2028-02-29"})).date, "2028-02-29");
});

test("rejects foreign row markers, duplicate identity/digest, malformed ID, roles, numbers and private value fields", () => {
  for (const fields of [
    {oracle_review: "UNKNOWN"}, {status: "QUALIFIED"}, {primary_role: "constructor"}, {table_evidence: "STATS"},
    {name: " "}, {name: "a".repeat(300)}, {name: "fake\u202ename"}, {note_de: "\n"},
    {original_row_sha256: "A".repeat(64)}, {score_0_100: -1}, {score_0_100: 66.5}, {score_0_100: "53"},
    {oracle_id: "arbitrary identity"}, {oracle_id: "01234567-abcd-abcd-abcd-ABCDEF012345"},
    {oracle_id: id(2) + "\n"}, {original_row_sha256: "b".repeat(64) + "\n"}, {name: "\ud800"},
    {price: 5}, {guide_data: "not this contract"},
  ]) assert.throws(() => parse(report([row(1), row(2, fields)])));
  assert.throws(() => parse(report([row(1), row(1, {name: "Same ID, different label"})])));
  assert.throws(() => parse(report([row(1), row(2, {original_row_sha256: row(1).original_row_sha256})])));
  assert.throws(() => parse(report([])));
});

test("duplicate object keys are rejected even when escaped; colons and braces inside text aren't keys", () => {
  const ready = JSON.stringify(report());
  assert.throws(() => source.parse(ready.replace('"rows":', '"rows":[],"rows":')));
  assert.throws(() => source.parse(ready.replace('"oracle_id":', '"oracle_id":"x","oracle_\\u0069d":')));
  assert.equal(parse(report([row(1, {note_de: 'Test {"a": 2, "a": 3} und [:] – nur Text.'})])).rows.length, 1);
  assert.throws(() => source.parse("{"));
  assert.throws(() => source.parse(" ".repeat(source.maxBytes + 1)));
});

test("explicit file only, safe text nodes, separate provenance labels, keyboard clear", async () => {
  const ui = fixture();
  assert.equal(ui.input.disabled, true);
  ui.local.open({focus: true});
  assert.equal(ui.focused(), ui.input);
  assert.equal(ui.all("li").length, 0);
  await ui.submit(file(report([row(1, {name: "<img src=outside>", note_de: "<script>not executable</script>"})])));
  assert.equal(ui.all("li").length, 1);
  assert.equal(ui.all("img").length, 0);
  assert.equal(ui.all("script").length, 0);
  assert.match(ui.text(), /<img src=outside>/);
  assert.match(ui.text(), /<script>not executable<\/script>/);
  assert.match(ui.text(), /format only/);
  assert.match(ui.text(), /file marks the factual Oracle check PASS/);
  assert.match(ui.text(), /Studio did not verify it or the score/);
  assert.doesNotMatch(ui.text(), /independent/i);
  assert.match(ui.text(), /not calibrated|no calibration/i);
  assert.match(ui.text(), /not measured/i);
  const clear = ui.all("button")[0];
  assert.equal(clear.hidden, false);
  clear.onclick();
  assert.equal(ui.all("li").length, 0);
  assert.equal(ui.focused(), ui.input);
});

test("cancel, rejected replacement and malformed UTF-8 never leave a previous result visible", async () => {
  const ui = fixture();
  ui.local.open();
  await ui.submit(file(report()));
  assert.equal(ui.all("li").length, 1);
  await ui.submit(file(report(undefined, {commander: "other"})));
  assert.equal(ui.all("li").length, 0);
  assert.match(ui.text(), /not the supported Tam review format/i);
  await ui.submit(file(report()));
  await ui.submit({size: 1, arrayBuffer: async () => Uint8Array.of(0xff).buffer});
  assert.equal(ui.all("li").length, 0);
  assert.match(ui.text(), /could not be read/i);
  await ui.submit(file(report()));
  await ui.submit();
  assert.equal(ui.all("li").length, 0);
});

test("input cap prevents reading oversized local files; size is checked again after read", async () => {
  const ui = fixture();
  ui.local.open();
  let called = false;
  await ui.submit({size: source.maxBytes + 1, arrayBuffer: async () => {called = true;}});
  assert.equal(called, false);
  assert.match(ui.text(), /too large/i);
  await ui.submit({size: 1, arrayBuffer: async () => new Uint8Array(source.maxBytes + 1).buffer});
  assert.match(ui.text(), /too large/i);
  assert.equal(ui.all("li").length, 0);
  const exact = new Uint8Array(source.maxBytes).fill(32);
  exact.set(new Uint8Array(encode(report())));
  await ui.submit({size: exact.byteLength, arrayBuffer: async () => exact.buffer});
  assert.equal(ui.all("li").length, 1);
});

test("replaced read, old context and deselection do not revive the imported view", async () => {
  const ui = fixture();
  ui.local.open();
  let resolve;
  const delayed = () => ({size: 1, arrayBuffer: () => new Promise(done => {resolve = done;})});
  const first = ui.submit(delayed());
  const firstDone = resolve;
  await ui.submit(file(report([row(2)])));
  firstDone(encode(report()));
  await first;
  assert.match(ui.text(), /Synthetic specimen 2/);
  assert.doesNotMatch(ui.text(), /Synthetic specimen 1/);
  const second = ui.submit(delayed());
  ui.scope({branch: "two", epoch: 2});
  ui.local.recheck();
  ui.scope({branch: "one", epoch: 3});
  ui.local.recheck();
  resolve(encode(report()));
  await second;
  assert.equal(ui.all("li").length, 0);
  await ui.submit(file(report()));
  ui.live(false);
  ui.local.recheck();
  assert.equal(ui.input.disabled, true);
  assert.equal(ui.all("li").length, 0);
  ui.live(true);
  ui.local.open();
  assert.equal(ui.all("li").length, 0);
  ui.scope(null);
  ui.local.recheck();
  let called = false;
  await ui.submit({size: 1, arrayBuffer: async () => {called = true;}});
  assert.equal(called, false);
});

test("matches only the exact Oracle identity; no fuzzy name, prefix, case or unknown match", async () => {
  const ui = fixture();
  ui.local.open();
  const other = "abcdefab-0123-4567-89ab-cdef1234abcd";
  await ui.submit(file(report([row(1, {name:"Same name"}), row(2, {name:"Same name", oracle_id:other})])));
  assert.equal(ui.all("li").length, 2);
  ui.filter(id(1));
  assert.equal(ui.all("li").length, 1);
  assert.match(ui.all("li")[0].textContent, new RegExp(id(1)));
  for (const invalid of ["Same name", id(1).slice(0, -1), id(1) + " ", other.toUpperCase()]) {
    ui.filter(invalid);
    assert.equal(ui.all("li").length, 0);
    assert.match(ui.text(), /exact lower-case Oracle ID/);
  }
  ui.filter(id(3));
  assert.match(ui.text(), /No local review/);
  ui.filter("");
  assert.equal(ui.all("li").length, 2);
  ui.input.oncancel();
  assert.equal(ui.all("li").length, 0);
});


test("bounded full collection retains every strict check even after the visible page", () => {
  const historical = rows(1653);
  assert.equal(parse(report(historical)).rows.at(-1).oracle_id, id(1653));
  const datedLong = report(historical.map(r => ({...r, name: "界".repeat(240), note_de: "界".repeat(800)})));
  assert.ok(encode(datedLong).byteLength < source.maxBytes);
  assert.equal(parse(datedLong).rows.length, 1653);
  assert.equal(parse(report(rows(2000))).rows.length, 2000);
  assert.throws(() => parse(report(rows(2001))));
  for (const contamination of [row(3), row(1654, {original_row_sha256: row(133).original_row_sha256}),
    row(1654, {oracle_review: "UNKNOWN"}), row(1654, {commander: "foreign"})]) {
    assert.throws(() => parse(report([...historical, contamination])));
  }
  const raw = JSON.stringify(report(historical));
  assert.throws(() => source.parse(raw.replace('"name":"Synthetic specimen 1653"',
    '"name":"discarded","n\\u0061me":"Synthetic specimen 1653"')));
});

test("full local collection uses bounded pagination, direct jump and whole-file exact lookup", async () => {
  const ui = fixture();
  ui.local.open();
  await ui.submit(file(report(rows(1653).reverse())));
  const button = name => ui.all("button").find(b => b.textContent === name);
  const [clear, previous, next] = ["Clear active review", "Previous", "Next"].map(button);
  const page = ui.byId("select", "tam-provisional-page");
  const [pages] = ui.all("nav");
  assert.equal(pages.hidden, false);
  assert.equal(page.value, "1");
  assert.equal(ui.all("li").length, 12);
  assert.match(ui.all("li")[0].textContent, /Synthetic specimen 1653\b/);
  assert.match(ui.text(), /Showing 1–12 of 1653/);
  assert.equal(previous.props["aria-disabled"], "true");
  previous.onclick();
  assert.equal(page.value, "1");

  next.focus();
  next.onclick();
  assert.equal(ui.focused(), next);
  assert.equal(page.value, "2");
  assert.match(ui.text(), /Showing 13–24 of 1653/);
  page.value = "138";
  page.onchange();
  assert.equal(ui.all("li").length, 9);
  assert.match(ui.all("li").at(-1).textContent, /Synthetic specimen 1\b/);
  assert.equal(next.props["aria-disabled"], "true");
  next.onclick();
  assert.equal(page.value, "138");
  previous.onclick();
  assert.equal(page.value, "137");
  for (const forged of ["", "-1", "138.5", "999"]) {
    page.value = forged;
    page.onchange();
    assert.equal(page.value, "137");
  }
  ui.filter(id(1));
  assert.equal(pages.hidden, true);
  assert.equal(ui.all("li").length, 1);
  assert.match(ui.all("li")[0].textContent, new RegExp(id(1)));
  ui.filter("");
  assert.equal(page.value, "137");
  assert.equal(pages.hidden, false);
  assert.equal(ui.all("li").length, 12);

  page.focus();
  ui.scope({epoch: 2});
  ui.local.recheck();
  assert.equal(ui.refocused(), 1);
  assert.equal(pages.hidden, true);
  assert.equal(page.children.length, 0);
  assert.equal(ui.all("li").length, 0);
  next.onclick();
  clear.onclick();
  assert.equal(ui.all("li").length, 0);
  await ui.submit(file(report(rows(13))));
  assert.equal(page.value, "1");
  assert.equal(ui.all("li").length, 12);
  ui.input.oncancel();
  assert.equal(pages.hidden, true);
  assert.equal(page.children.length, 0);
  assert.equal(ui.all("li").length, 0);
});

test("tier overview keeps the frozen edges and off-grid V1 values separate in German", async () => {
  const ui = fixture("de");
  ui.local.open();
  const values = [0, 10, 15, 25, 30, 40, 45, 55, 60, 70, 75, 85, 90, 100, 67, 87];
  await ui.submit(file(report(values.map((score, i) => row(i + 1, {
    score_0_100: score, name: "Fiktiver Kartenname " + score,
  })))));
  ui.all("button").find(b => b.textContent === "Tierliste").onclick();
  assert.match(ui.text(), /16 Checks in dieser Datei.*Anzahl ist unbekannt/);
  const labels = ["Außergewöhnlich", "Hohe Priorität", "Solide Option", "Füllt die Rolle",
    "Nische / Test", "Eher ersetzen", "Keine tragfähige Rolle"];
  for (const [i, label] of labels.entries()) {
    const button = ui.all("button").find(b => b.props["aria-label"] === label + " anzeigen: 2 Checks");
    button.onclick();
    assert.equal(button.props["aria-pressed"], "true");
    assert.deepEqual(ui.all("li").map(el => el.children[0].textContent),
      values.slice(12 - i * 2, 14 - i * 2).map(v => "Fiktiver Kartenname " + v));
  }
  ui.all("button").find(b => /außerhalb der v0.3R6-Skala: 2/.test(b.textContent)).onclick();
  assert.deepEqual(ui.all("li").map(el => el.children[0].textContent),
    ["Fiktiver Kartenname 67", "Fiktiver Kartenname 87"]);
  assert.match(ui.text(), /nicht kalibriert/);
  assert.match(ui.all("li")[0].textContent, /Importierte vorläufige Einzelmodell-Einschätzung/);
});

for (const localFirst of [true, false]) {
  test(`V1 conflict stays unknown in comparison (${localFirst ? "local" : "catalog"} first)`, async () => {
    const ui = fixture();
    ui.local.open();
    const card = {oracle_id: id(1), name: "Catalog card", oracle_text: "Catalog text"};
    const pin = item => ui.decision.add(item, ui.decision.ticket(), () => true);
    const tray = () => ui.decision.tray.textContent;
    if (!localFirst) assert.equal(pin(card), true);
    await ui.submit(file(report([row(1, {name:"Different card", score_0_100:88})])));
    if (localFirst) {
      ui.all("button").find(b => b.textContent === "Compare").onclick();
      assert.match(tray(), /88\/100/);
      assert.equal(pin(card), true);
    }
    assert.match(tray(), /Catalog card/);
    assert.doesNotMatch(tray(), /88\/100|Different card|Erfundene Begründung/);
    assert.match(tray(), /Unknown.*name/i);
    assert.match(ui.local.panel.textContent, /Different card/); // File itself is not changed.
    const conflict = ui.all("button").find(b => b.textContent === "Compare");
    assert.equal(conflict.props["aria-pressed"], "false");
    assert.equal(conflict.props["aria-disabled"], "true");
    assert.equal(conflict.disabled, true);
    assert.match(ui.all("li")[0].textContent, /name conflict/i);
    const before = tray(), live = ui.decision.requestFor(id(1));
    conflict.onclick(); conflict.onclick(); // bypass the native disabled attribute
    assert.equal(tray(), before);
    assert.equal(live(), true);
    await ui.submit(file(report([row(1, {name:"  CATALOG    card ", score_0_100:0})])));
    assert.match(tray(), /0\/100.*provisional local rating/);
    const exact = ui.all("button").find(b => b.textContent === "Compare");
    assert.equal(exact.props["aria-pressed"], "true");
    assert.equal(exact.disabled, false);
    assert.doesNotMatch(ui.all("li")[0].textContent, /name conflict/i);
    conflict.onclick();
    assert.match(tray(), /0\/100/);
    exact.onclick();
    assert.equal(ui.all("article").length, 0);
    assert.equal(pin(card), true);
    assert.match(tray(), /0\/100/);
    assert.equal(pin({...card, name:"Another catalog name"}), false);
    assert.doesNotMatch(tray(), /0\/100|Erfundene Begründung/);
    assert.match(tray(), /Catalog card/);
    assert.equal(exact.props["aria-pressed"], "true", "pin identity is independent of score presence");
    exact.onclick();
    assert.equal(ui.all("article").length, 0);
  });
}

test("matching local A → conflicting B → matching A rebinds without giving B control of a catalog pin", async () => {
  const ui = fixture("de");
  ui.local.open();
  const select = () => ui.all("button").find(b => b.textContent === "Vergleichen");
  const load = (name, score) => ui.submit(file(report([row(1, {name, score_0_100:score})])));
  const tray = () => ui.decision.tray.textContent;
  assert.equal(ui.decision.add({oracle_id:id(1), name:"A", oracle_text:"Text"}, ui.decision.ticket(), () => true), true);
  await load("A", 20);
  const old = select();
  assert.match(tray(), /20\/100/);
  await load("B", 95);
  const conflict = select();
  assert.equal(conflict.disabled, true);
  assert.match(ui.all("li")[0].textContent, /Namenskonflikt/);
  old.onclick(); conflict.onclick(); conflict.onclick();
  assert.match(tray(), /Unbekannt · widersprüchliche Kartennamen/);
  assert.doesNotMatch(tray(), /20\/100|95\/100/);
  await load("A", 65);
  conflict.onclick();
  assert.match(tray(), /65\/100/);
  await load("B", 95);
  ui.all("button").find(b => b.textContent === "Entfernen").onclick();
  assert.equal(ui.all("article").length, 0);
  assert.equal(select().props["aria-pressed"], "false");
});

test("whole-file discovery is separate from exact identity and compare is opt-in and bounded", async () => {
  const ui = fixture();
  ui.local.open();
  const names = [row(454, {name: "Écho // Back"}), row(1653, {name: "Écho // Back"}),
    row(2000, {name: "Echo Walker", primary_role: "walker"})];
  await ui.submit(file(report([...rows(453), ...names])));
  const name = ui.byId("input", "tam-provisional-name");
  const role = ui.byId("select", "tam-provisional-role");
  name.value = "echo"; name.oninput();
  assert.equal(ui.all("li").length, 3);
  const compareButtons = () => ui.all("button").filter(b => b.textContent === "Compare");
  assert.equal(ui.all("article").length, 0);
  assert.match(compareButtons()[0].props["aria-label"], new RegExp(id(454)));
  assert.match(compareButtons()[1].props["aria-label"], new RegExp(id(1653)));
  assert.equal(compareButtons()[2].props["aria-label"], "Compare Echo Walker");
  compareButtons()[0].onclick();
  compareButtons()[1].onclick();
  assert.equal(ui.all("article").length, 2);
  assert.match(ui.all("article")[0].textContent, new RegExp(id(454)));
  assert.match(ui.all("article")[1].textContent, new RegExp(id(1653)));
  assert.match(ui.text(), /same primary role/);
  assert.equal(compareButtons()[2].props["aria-disabled"], "false");
  compareButtons()[2].onclick();  // Third picks do not evict prior identities.
  assert.match(ui.all("article")[0].textContent, new RegExp(id(454)));
  role.value = "walker"; role.onchange();
  assert.equal(ui.all("li").length, 1);
  ui.filter(id(454));
  assert.match(ui.all("li")[0].textContent, new RegExp(id(454)));
  ui.all("button").find(b => b.textContent === "Tier list").onclick();
  assert.equal(ui.all("article").length, 3);
  const removeButtons = ui.all("button").filter(b => b.textContent === "Remove");
  assert.match(removeButtons[0].props["aria-label"], new RegExp(id(454)));
  assert.match(removeButtons[1].props["aria-label"], new RegExp(id(1653)));
  removeButtons[0].onclick();
  assert.equal(ui.all("article").length, 2);
  ui.all("button").find(b => b.textContent === "Search & compare").onclick();
  assert.match(ui.all("li")[0].textContent, new RegExp(id(454)));
  const stale = compareButtons().find(button => button.props["aria-label"].includes(id(454)));
  assert.ok(stale);
  const pending = ui.submit({size: 1, arrayBuffer: async () => encode(report(names))});
  stale.onclick();
  await pending;
  assert.ok(compareButtons().some(button => button.props["aria-label"].includes(id(454))));
  stale.onclick();  // Same Oracle ID in new file is not the former row instance.
  assert.equal(ui.all("article").length, 0);
});

test("an arbitrary compatible V1 file does not establish a method or table size in either language", async () => {
  for (const lang of ["en", "de"]) {
    const de = lang === "de";
    const ui = fixture(lang);
    ui.local.open();
    await ui.submit(file(report([row(1, {score_0_100: 67}), row(2, {score_0_100: 95})])));
    const assertNeutral = () => {
      assert.doesNotMatch(ui.text(), /4-player|four-player|4er|judged in its own role|in ihrer eigenen Rolle beurteilt/i);
      assert.match(ui.all("li")[0].textContent, de ? /Importierte vorläufige Einzelmodell-Einschätzung/
        : /Imported preliminary single-model opinion/);
    };
    assertNeutral();
    ui.all("button").find(b => b.textContent === (de ? "Tierliste" : "Tier list")).onclick();
    assertNeutral();
    const tierPanel = ui.all("section").find(el => el.props["aria-labelledby"] === "tam-local-tier-heading");
    assert.equal(tierPanel.hidden, false);
    assert.match(tierPanel.textContent, de ? /nennt weder die Bewertungsmethode noch die Tischgröße/
      : /does not identify a rating method or table size/);
  }
});

function privateStorage() {
  const values = new Map(), calls = [];
  let fail = false;
  return {values, calls, fail: value => {fail = value;}, access: () => ({
    getItem(key) {calls.push("get"); if (fail) throw Error("blocked"); return values.get(key) ?? null;},
    setItem(key, value) {calls.push("set"); if (fail) throw Error("quota"); values.set(key, value);},
    removeItem(key) {calls.push("remove"); if (fail) throw Error("blocked"); values.delete(key);},
  })};
}
const storageButton = (ui, name) => ui.byId("button", "tam-provisional-" + name);

test("explicit browser-local snapshot preserves complete reviews across remount; default is still ephemeral", async () => {
  const store = privateStorage(), data = report(rows(1653));
  const first = fixture("en", store.access);
  first.local.open();
  await first.submit(file(data));
  assert.deepEqual(store.calls, []);
  storageButton(first, "remember").onclick();
  assert.equal(store.values.size, 1);
  assert.deepEqual(JSON.parse([...store.values.values()][0]), data);
  storageButton(first, "remember").onclick();
  assert.equal(store.values.size, 1);
  assert.deepEqual(JSON.parse([...store.values.values()][0]), data);
  first.local.reset();
  assert.equal(first.all("li").length, 0);
  const reopened = fixture("de", store.access);
  reopened.local.open();
  assert.deepEqual(store.calls, ["set", "set"]);
  assert.equal(reopened.all("li").length, 0);
  storageButton(reopened, "restore").onclick();
  assert.match(reopened.text(), /1653/);
  reopened.filter(id(1653));
  assert.equal(reopened.all("li").length, 1);
  assert.match(reopened.all("li")[0].textContent, new RegExp(id(1653)));
  storageButton(reopened, "forget").onclick();
  assert.equal(store.values.size, 0);
  assert.equal(reopened.all("li").length, 1); // forgetting disk does not erase the active view
  reopened.local.reset();
  storageButton(reopened, "restore").onclick();
  assert.equal(reopened.all("li").length, 0);
});

test("snapshot replacement is validated; corrupt data and denied storage never masquerade as saved or restored", async () => {
  const store = privateStorage(), ui = fixture("en", store.access);
  ui.local.open();
  await ui.submit(file(report([row(1)])));
  storageButton(ui, "remember").onclick();
  const original = [...store.values.values()][0];
  await ui.submit(file(report([row(2), row(2)])));
  storageButton(ui, "remember").onclick();
  assert.equal([...store.values.values()][0], original);
  await ui.submit(file(report([row(3)])));
  store.fail(true);
  storageButton(ui, "remember").onclick();
  assert.match(ui.text(), /could not save/i);
  assert.equal([...store.values.values()][0], original);
  storageButton(ui, "forget").onclick();
  assert.match(ui.text(), /could not remove/i);
  assert.equal([...store.values.values()][0], original);
  store.fail(false);
  store.values.set([...store.values.keys()][0], '{"not":"a review"}');
  storageButton(ui, "restore").onclick();
  assert.match(ui.text(), /invalid saved review/i);
  assert.match(ui.all("li")[0].textContent, /Synthetic specimen 3/);
  storageButton(ui, "remember").onclick();
  assert.equal(JSON.parse([...store.values.values()][0]).rows[0].oracle_id, id(3));
});

test("revoked scopes cannot access storage and a successful explicit restore cancels a late file read", async () => {
  const store = privateStorage(), ui = fixture("en", store.access);
  ui.local.open();
  await ui.submit(file(report([row(1)])));
  storageButton(ui, "remember").onclick();
  const before = store.calls.length;
  ui.live(false);
  ui.local.recheck();
  for (const action of ["remember", "restore", "forget"]) {
    assert.equal(storageButton(ui, action).disabled, true);
    storageButton(ui, action).onclick();
  }
  assert.equal(store.calls.length, before);
  assert.equal(ui.all("li").length, 0);
  ui.live(true);
  ui.scope({epoch: 2});
  ui.local.recheck();
  assert.equal(ui.all("li").length, 0);
  let resolve;
  const pending = ui.submit({size: 1, arrayBuffer: () => new Promise(done => {resolve = done;})});
  storageButton(ui, "restore").onclick();
  resolve(encode(report([row(2)])));
  await pending;
  assert.match(ui.all("li")[0].textContent, /Synthetic specimen 1/);
  ui.scope({epoch: 3});
  ui.local.recheck();
  assert.equal(ui.all("li").length, 0);
  assert.equal(store.values.size, 1);
});

test("restored snapshot must satisfy both byte and row caps and every strict row constraint", async () => {
  const store = privateStorage(), ui = fixture("en", store.access);
  ui.local.open();
  await ui.submit(file(report([row(1)])));
  storageButton(ui, "remember").onclick();
  const key = [...store.values.keys()][0];
  const overBytes = "界".repeat(Math.floor(source.maxBytes / 3) + 1);
  assert.ok(overBytes.length <= source.maxBytes);
  for (const invalid of [
    overBytes,
    JSON.stringify(report(rows(2001))),
    JSON.stringify(report([row(1), row(1)])),
    JSON.stringify(report([row(1, {table_evidence: "MEASURED"})])),
  ]) {
    store.values.set(key, invalid);
    storageButton(ui, "restore").onclick();
    assert.match(ui.text(), /invalid saved review/i);
    assert.match(ui.all("li")[0].textContent, /Synthetic specimen 1/);
    assert.equal(store.values.get(key), invalid); // Do not silently delete or overwrite malformed storage.
  }
  store.values.set(key, JSON.stringify(report(rows(2000))));
  storageButton(ui, "restore").onclick();
  assert.match(ui.text(), /Restored the saved local review: 2000 reviews/);
  ui.filter(id(2000));
  assert.equal(ui.all("li").length, 1);
  assert.match(ui.all("li")[0].textContent, new RegExp(id(2000)));
});
