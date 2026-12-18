import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const script = name => readFileSync(
  new URL(`../../src/commander_lab/studio/static/${name}`, import.meta.url), "utf8"
);

class Element {
  constructor(tag, attrs, ...children) {
    this.tag = tag;
    this.attrs = attrs;
    this.hidden = attrs.hidden || false;
    this.disabled = attrs.disabled || false;
    this.onclick = attrs.onclick;
    this.events = {};
    this.replaceChildren(...children);
  }
  replaceChildren(...children) {
    this.children = children.flat(Infinity).filter(x => x !== null && x !== undefined);
    if (this.options.length && !this.options.some(o => o.value === this.value)) {
      this.value = this.options[0].value;
    }
  }
  get options() { return this.children.filter(x => x.tag === "option"); }
  get textContent() { return this.children.map(x => x.textContent ?? String(x)).join(""); }
  set textContent(text) { this.replaceChildren(text); }
  append(...children) { this.children.push(...children); }
  addEventListener(name, fn) { this.events[name] = fn; }
  querySelector() { return null; }
  setAttribute(name, val) { this.attrs[name] = val; }
  focus() {}
}

const defaultGate = {
  release_status: "RELEASED_NONLAND_L3_LAND_HOLD",
  live_sf_tiers_enabled: true,
  nonland_sf_tiers_enabled: true,
  land_sf_tiers_enabled: false,
};
function payload(deck, players, showHidden, qualifies = true) {
  const commander = deck === "chulane" ? "Chulane, Teller of Tales" : "Tam, the Possibility";
  const gate = qualifies ? defaultGate : {release_status: "STOP", live_sf_tiers_enabled: false};
  const cards = [
    ["Owned Relic", "relevant_owned", false, 80 + (players - 6) * 5, qualifies ? (players === 8 ? "S" : players === 4 ? "B" : "A") : null],
    ["Untiered Working Card", "relevant_within_budget", false, 95, null],
    ["Test Instant", "relevant_within_budget", false, 65, null],
    ["Holdout Land", "relevant_owned", true, 70, null],
    ["Unknown Price", "budget_unknown", false, null, null],
    ["Hidden Expensive Card", "over_budget_hidden", false, 90, null],
  ];
  return {
    deck, commander, players, rows: cards
      .map(([name, pool_status, land, h, tier], n) => ({
        oracle_id: `synthetic-${deck}-${n}`, name, pool_status, land, h, tier,
        owned: pool_status === "relevant_owned", status: h === null ? "unrated" : "reviewed",
        h_base: n === 0 ? 80 : h, scaling_delta: n === 0 ? h - 80 : 0,
        scaling_direction: n === 0 ? "positive" : "neutral",
        type_line: land ? "Land" : "Artifact",
      }))
      .filter(row => showHidden || row.pool_status !== "over_budget_hidden"),
    bracket_scoring_removed: true, h_determines_tier_alone: true,
    release_gate: gate, collection_available: true, include_hidden: showHidden,
  };
}

function fixture(deck = "chulane") {
  const profile = new Map();
  const by = id => {
    if (!profile.has(id)) profile.set(id, new Element("div", {}));
    return profile.get(id);
  };
  const inflight = [];
  const home = "https://studio.example.invalid";
  const commander = payload(deck, 6, false).commander;
  let qualifies = true;
  const fetch = url => {
    if (url === "/api/card-assessments/tam") return Promise.resolve({ok: false});
    assert.ok(url.startsWith(`/api/finder-pool/${deck}?`), url);
    return new Promise(resolve => {
      const params = new URL(home + url).searchParams;
      const seats = Number(params.get("players"));
      const showHidden = params.get("include_hidden") === "true";
      inflight.push({
        seats, showHidden,
        finish: () => resolve({ok: true, json: async () => payload(deck, seats, showHidden, qualifies)}),
      });
    });
  };
  runInNewContext([
    script("finder_pool_view.js"),
    script("card_assessments.js"),
  ].join("\n"), {
    Option: class extends Element {
      constructor(label, value) { super("option", {}, label); this.value = value; }
    },
    document: {getElementById: by, querySelectorAll: () => []},
    window: {addEventListener() {}}, location: {href: home + "/card_assessments.html"},
    fetch, URL, URLSearchParams, StudioCommander: {current: commander},
    StudioUI: {el: (tag, attrs, ...children) => new Element(tag, attrs, ...children)},
    StudioLocale: {language: "en", text: english => english},
  });
  const clickCompare = name => {
    const row = by("results").children.find(x => x.children[0]?.textContent?.includes(name));
    const control = row?.children[1];
    assert.ok(control, `missing compare control for ${name}`);
    assert.equal(control.disabled, false, `compare control disabled for ${name}`);
    control.onclick();
  };
  return {
    by, clickCompare, stop: () => { qualifies = false; },
    async finish(seats, hidden = false) {
      assert.equal(inflight.length, 1, "there is one new pool request");
      const req = inflight.shift();
      assert.equal(req.seats, seats);
      assert.equal(req.showHidden, hidden);
      req.finish();
      await new Promise(resolve => setImmediate(resolve));
      assert.equal(by("workspace").hidden, false, by("loading").textContent);
    },
    chooseSeats(seats) {
      const button = by("seats-switch").children.find(x => x.attrs["data-players"] === String(seats));
      assert.ok(button);
      button.onclick();
      assert.equal(by("workspace").hidden, true, "old score is not visible during fetch");
    },
    toggleHidden(show) { by("toggle-hidden").events.change({target: {checked: show}}); },
    count: () => by("compare-grid").children.length,
    text: () => by("compare-grid").textContent,
  };
}

for (const deck of ["chulane", "tam"]) {
  test(`#2108 ${deck}: comparison retains cards and re-renders context-correct H and qualified tier`, async () => {
    const x = fixture(deck);
    await x.finish(6);
    x.clickCompare("Owned Relic");
    x.clickCompare("Untiered Working Card");
    assert.equal(x.count(), 2);
    assert.match(x.text(), /A · H 80/);
    x.chooseSeats(8);
    await x.finish(8);
    assert.equal(x.count(), 2);
    assert.match(x.by("compare-count").textContent, /8P.*2 \/ 4/);
    assert.match(x.text(), /S · H 90/);
    assert.doesNotMatch(x.text(), /A · H 80|S · H 95/);
    x.stop();
    x.chooseSeats(6);
    await x.finish(6);
    assert.equal(x.count(), 2);
    assert.equal(x.by("sf-strip").hidden, true);
    assert.match(x.text(), /H 80/);
    assert.doesNotMatch(x.text(), /[SAB] · H/);
  });
}

test("#2108: hiding over-budget comparison cards frees a slot without dropping eligible selections", async () => {
  const x = fixture();
  await x.finish(6);
  x.toggleHidden(true);
  await x.finish(6, true);
  for (const name of ["Owned Relic", "Untiered Working Card", "Test Instant", "Hidden Expensive Card"]) {
    x.clickCompare(name);
  }
  assert.equal(x.count(), 4);
  x.toggleHidden(false);
  await x.finish(6);
  assert.equal(x.count(), 3);
  assert.doesNotMatch(x.text(), /Hidden Expensive Card/);
  x.clickCompare("Unknown Price");
  assert.equal(x.count(), 4);
  assert.match(x.text(), /Unknown Price/);
  assert.match(x.text(), /budget unknown/i);
});
