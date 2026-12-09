"use strict";
// Test harness (node): runs shell.js with a fake DOM and prints the header it builds for the page
// language given as argv[2] ("de" or "en") and the select setting argv[3] ("none" or "").
const fs = require("fs");
const path = require("path");
const lang = process.argv[2];
const select = process.argv[3] || "";

class FakeNode {
  constructor(tag) { this.tagName = String(tag).toUpperCase(); this.nodeType = 1; this.children = []; this.attrs = {}; this.dataset = {}; }
  append(...items) { for (const item of items) this.children.push(typeof item === "string" ? { nodeType: 3, text: item } : item); }
  setAttribute(key, value) { this.attrs[key] = String(value); }
  getAttribute(key) { return this.attrs[key] ?? null; }
}
const header = new FakeNode("header");
header.id = "brand";
header.dataset = { title: "Games" };
if (select) header.dataset.select = select;
const documentObj = {
  documentElement: { lang },
  currentScript: { previousElementSibling: header },
  getElementById: () => header,
  createElement: (tag) => new FakeNode(tag),
  createElementNS: (ns, tag) => new FakeNode(tag),
};
function ser(node) {
  if (node.nodeType === 3) return node.text;
  return { tag: node.tagName, attrs: node.attrs, kids: node.children.map(ser) };
}
new Function("document", fs.readFileSync(path.join(process.cwd(), "shell.js"), "utf8"))(documentObj);
console.log(JSON.stringify(ser(header)));
