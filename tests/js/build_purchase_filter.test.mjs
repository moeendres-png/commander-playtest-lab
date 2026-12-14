import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import StudioSearch from "../../src/commander_lab/studio/static/search.js";
import StudioWishlist from "../../src/commander_lab/studio/static/wishlist.js";

const src = readFileSync(new URL("../../src/commander_lab/studio/static/app.js", import.meta.url), "utf8");
const part = (from, to) => {
  const pos = src.indexOf(from), end = src.indexOf(to, pos);
  assert.ok(pos >= 0 && end > pos);
  return src.slice(pos, end);
};
const code = [
  part("function filtered(", "function cardImageUrl("),
  part("function hiddenPurchaseMatch(", "// ---------- deck ----------"),
  "renderPoolContent",
].join("\n");

function fixture() {
  const card = { card_id: "purchase", name: "Ajani Goldmane", names_de: ["Ajani Goldmähne"],
    owned: 0, available: 0, labels: [], roles: [], group: "walker", colors: "W" };
  const state = { pool: [card], commanderIds: [], includeUnowned: true, colors: new Set(), shown: 120, view: "grid" };
  let button, focus = false, count = 0;
  const fields = {
    q: { value: " Ajani Goldmane ", focus() { focus = true; } },
    "f-free": { checked: true, dispatchEvent(e) { assert.equal(e.type, "input"); count++; } },
    "f-unowned": { checked: true },
    "pool-body": { contains(el) { return button === el; }, replaceChildren() { button = null; }, append() {} },
  };
  const render = runInNewContext(code, {
    state, StudioSearch, StudioWishlist, StudioUI: { num: String }, Event,
    $: id => fields[id] ?? { value: "" }, buildCopy: text => text, updateFilterChip() {}, renderActiveChips() {},
    h(tag, props) { if (props.id === "show-purchase-match") button = props; },
    tile: x => x, sortValue: () => null, qty: () => 0,
  });
  return { fields, card, state, draw() { render(); return button; }, snapshot: () => [count, focus] };
}

test("explicit purchase recovery relaxes only availability, preserving query and focus", () => {
  const f = fixture();
  for (const q of [" Ajani Goldmane ", "ajani goldmähne"]) {
    f.fields.q.value = q;
    const button = f.draw();
    assert.equal(button.type, "button");
    assert.equal(f.fields["f-free"].checked, true);
    assert.deepEqual(f.snapshot(), [0, false]);
  }
  const action = f.draw();
  action.onclick({ currentTarget: action });
  assert.equal(f.fields["f-free"].checked, false);
  assert.equal(f.fields["f-unowned"].checked, true);
  assert.equal(f.fields.q.value, "ajani goldmähne");
  assert.deepEqual(f.snapshot(), [1, true]);
  assert.equal(f.draw(), null);
});

test("do not offer a purchase for a partial query, unknown or reserved ownership, disabled pool or other exclusions", () => {
  for (const change of [
    f => f.fields.q.value = "", f => f.fields.q.value = "Ajani", f => f.fields.q.value = "mv<=",
    f => f.fields["f-unowned"].checked = false, f => f.state.includeUnowned = false,
    f => f.card.owned = null, f => f.card.owned = 1, f => f.card.excluded = true,
    f => f.fields["type-filter"] = { value: "land" }, f => f.state.commanderIds.push(f.card.card_id),
    f => f.state.colors.add("B"), f => f.fields["f-fav"] = { checked: true },
  ]) {
    const f = fixture();
    const action = f.draw();
    change(f);
    assert.equal(f.draw(), null, String(change));
    action.onclick({ currentTarget: action });
    assert.equal(f.fields["f-free"].checked, true);
    assert.deepEqual(f.snapshot(), [0, false]);
  }
});
