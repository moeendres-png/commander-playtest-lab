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

test("catalog placeholders are not ownership evidence; collection counts stay local to each row", () => {
  const script = [
    part("const UNOWNED_REASON_LABELS", "function hudDeps("),
    part("function cell(", "// Count every active filter"),
    "({ wishlistBadge, collectionNote, cell })",
  ].join("\n");
  for (const de of [false, true]) {
    const { wishlistBadge, collectionNote, cell } = runInNewContext(script, {
      StudioWishlist, StudioUI: { numFlex: String }, buildNum: String,
      buildCopy: (en, german) => de ? german : en,
      h: (tag, props, text) => ({ tag, ...props, text }),
    });
    const row = Object.freeze({ oracle_id: "shared", card_id: "catalog", name: "Alias", in_collection: false,
      wishlist_candidate: true, owned: 0, available: 0, reserved: 0, selected_by: ["planeswalker"] });
    const unknown = de ? "unbekannt" : "unknown";
    const badge = wishlistBadge(row);
    assert.ok(badge.text.includes(unknown));
    assert.ok(badge.text.endsWith("Planeswalker"));
    assert.ok(badge.title.includes(unknown));
    assert.ok(collectionNote(row).includes(unknown));
    for (const key of ["owned", "available", "reserved"]) assert.equal(cell(row, key).text, unknown);
    assert.equal(StudioWishlist.isUnowned(row), true); // no filter or purchase eligibility change
    const zero = { ...row, card_id: "lot", in_collection: true, wishlist_candidate: false, selected_by: [] };
    assert.ok(wishlistBadge(zero).text.includes(de ? "0 im Besitz" : "0 owned"));
    assert.equal(cell(zero, "owned").text, "0");
    for (const reserved of [0, 1]) {
      const owned = { ...zero, name: "Local name", owned: 1, available: 1 - reserved, reserved };
      assert.equal(wishlistBadge(owned), null);
      assert.ok(collectionNote(owned).includes(de ? "1 im Besitz" : "1 owned"));
      assert.equal(cell(owned, "available").text, String(1 - reserved));
      assert.equal(cell(owned, "reserved").text, String(reserved));
      assert.equal(cell(row, "owned").text, unknown);
    }
  }
});
