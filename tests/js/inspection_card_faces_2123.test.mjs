import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("../../src/commander_lab/studio/static/tierliste.js", import.meta.url), "utf8");
const first = source.indexOf("function inspectionImage(");
const last = source.indexOf("// A board handoff", first);
const factory = new Function("h", "tierCopy", "document", "$", source.slice(first, last) + "\nreturn inspectionImage;");
const d = { activeElement: null };
const h = (tag, props, ...children) => ({
  tag, children, ...props, textContent: children.join(""),
  replaceChildren(...nodes) { this.children = nodes; },
  focus() { d.activeElement = this; }
});
const create = factory(h, x => x, d, () => h("button", {}));
const card = { name: "Test", text: "First\nline\n//\nSecond", image_url_front: "/front", image_url_back: "/reverse" };

function widget(c) {
  const oracle = h("div", {}, c.text || "No rules text.");
  const [frame, actions] = create(c, oracle).children;
  return { oracle, frame, flip: actions.children[0], retry: actions.children[1] };
}

test("comparison sets Oracle text and image in lockstep, preserving flip focus and rejecting a late error", () => {
  const {oracle, frame, flip, retry} = widget(card);
  const old = frame.children[0];
  assert.equal(oracle.textContent, "First\nline");
  assert.equal(old.src, "/front");
  flip.focus();
  flip.onclick();
  old.onerror();
  assert.equal(oracle.textContent, "Second");
  assert.equal(frame.children[0].src, "/reverse");
  assert.equal(d.activeElement, flip);
  assert.equal(retry.hidden, true);
  frame.children[0].onerror();
  assert.equal(retry.hidden, false);
  assert.equal(oracle.textContent, "Second");
  flip.onclick();
  assert.equal(oracle.textContent, "First\nline");
  assert.equal(frame.children[0].src, "/front");
});
test("single-faced, unstructured and blank face text never borrows from a different face", () => {
  const single = widget({...card, image_url_back: null});
  assert.equal(single.flip.hidden, true);
  assert.equal(single.oracle.textContent, card.text);
  const unknown = widget({...card, text: "Single string without boundaries"});
  unknown.flip.onclick();
  assert.equal(unknown.oracle.textContent, "Single string without boundaries");
  const blank = widget({...card, text: "First\n//\n"});
  blank.flip.onclick();
  assert.equal(blank.oracle.textContent, "No rules text.");
});
test("the verified comparison handoff passes its own live Oracle node into the face UI", () => {
  assert.match(source, /const oracle = h\("div", \{class:"modal-oracle", id:"modal-oracle", "aria-live":"polite"\}/);
  assert.match(source, /oracle,\s+h\("div", \{class:"layer"\}/);
  assert.match(source, /inspectionImage\(card, oracle\)\)\);/);
});
