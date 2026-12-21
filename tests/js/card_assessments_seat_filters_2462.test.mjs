import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

// #2462 · Switching the seat count (4-8P) reloads the pool but must keep the Finder filters.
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

const gate = {release_status: "STOP", live_sf_tiers_enabled: false};
function payload(deck, players) {
  const commander = deck === "chulane" ? "Chulane, Teller of Tales" : "Tam, the Possibility";
  const cards = [
    ["Owned Mana Rock", "relevant_owned", "ramp mana rock", 80],
    ["Owned Draw Engine", "relevant_owned", "draw engine", 70],
    ["Budget Mana Rock", "relevant_within_budget", "ramp mana rock", 65],
    ["Budget Draw Engine", "relevant_within_budget", "draw engine", 55],
  ];
  return {
    deck, commander, players, bracket_scoring_removed: true, h_determines_tier_alone: true,
    release_gate: gate, collection_available: true, include_hidden: false,
    rows: cards.map(([name, pool_status, role, h], n) => ({
      oracle_id: `synthetic-${n}`, name, pool_status, role, land: false, h, h_base: h, tier: null,
      owned: pool_status === "relevant_owned", status: "single", scaling_delta: 0,
      scaling_direction: "neutral", type_line: "Artifact",
    })),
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
  const fetch = url => {
    if (url === "/api/card-assessments/tam") return Promise.resolve({ok: false});
    return new Promise(resolve => {
      const seats = Number(new URL(home + url).searchParams.get("players"));
      inflight.push(() => resolve({ok: true, json: async () => payload(deck, seats)}));
    });
  };
  by("find").value = "";  // a text input starts empty
  runInNewContext([script("finder_pool_view.js"), script("card_assessments.js")].join("\n"), {
    Option: class extends Element {
      constructor(label, value) { super("option", {}, label); this.value = value; }
    },
    document: {getElementById: by, querySelectorAll: () => []},
    window: {addEventListener() {}}, location: {href: home + "/card_assessments.html"},
    fetch, URL, URLSearchParams, StudioCommander: {current: payload(deck, 6).commander},
    StudioUI: {el: (tag, attrs, ...children) => new Element(tag, attrs, ...children)},
    StudioLocale: {language: "en", text: english => english},
  });
  return {
    by,
    async finish() {
      assert.equal(inflight.length, 1, "there is one new pool request");
      inflight.shift()();
      await new Promise(resolve => setImmediate(resolve));
      assert.equal(by("workspace").hidden, false, by("loading").textContent);
    },
    chooseSeats(seats) {
      const button = by("seats-switch").children.find(x => x.attrs["data-players"] === String(seats));
      assert.ok(button);
      button.onclick();
    },
    names: () => by("results").children
      .map(x => x.children[0]?.textContent ?? "")
      .filter(text => /Owned|Budget/.test(text))
      .map(text => /(Owned|Budget) (Mana Rock|Draw Engine)/.exec(text)[0]),
  };
}

test("#2462: seat change keeps owner and role filters and the filtered result", async () => {
  const x = fixture();
  await x.finish();
  assert.equal(x.names().length, 4);
  x.by("pool-filter").value = "relevant_owned";
  x.by("pool-filter").events.change();
  x.by("lane").value = "mana";
  x.by("lane").events.change();
  assert.deepEqual(x.names(), ["Owned Mana Rock"]);
  for (const seats of [8, 4, 5, 7, 6]) {
    x.chooseSeats(seats);
    await x.finish();
    assert.equal(x.by("pool-filter").value, "relevant_owned", `owner filter at ${seats}P`);
    assert.equal(x.by("lane").value, "mana", `role filter at ${seats}P`);
    assert.deepEqual(x.names(), ["Owned Mana Rock"], `filtered rows at ${seats}P`);
  }
});

test("#2462: seat change keeps the search text, status, scaling filter and band", async () => {
  const x = fixture();
  await x.finish();
  x.by("find").value = "mana";
  x.by("stage").value = "single";
  x.by("scaling-filter").value = x.by("scaling-filter").options[1].value;
  x.by("sort-mode").value = x.by("sort-mode").options[1].value;
  const kept = {
    scaling: x.by("scaling-filter").value,
    sort: x.by("sort-mode").value,
  };
  x.by("stage").events.change();
  x.chooseSeats(8);
  await x.finish();
  assert.equal(x.by("find").value, "mana");
  assert.equal(x.by("stage").value, "single");
  assert.equal(x.by("scaling-filter").value, kept.scaling);
  assert.equal(x.by("sort-mode").value, kept.sort);
});

test("#2462: the explicit reset control still clears every filter", async () => {
  const x = fixture();
  await x.finish();
  x.by("pool-filter").value = "relevant_owned";
  x.by("lane").value = "mana";
  x.by("find").value = "mana";
  const reset = x.by("reset");
  assert.ok(reset.events.click || reset.onclick, "reset control is wired");
  (reset.events.click || reset.onclick)();
  assert.equal(x.by("pool-filter").value, "all");
  assert.equal(x.by("lane").value, "all");
  assert.equal(x.by("find").value, "");
});
