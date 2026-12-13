import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("../../src/commander_lab/studio/static/cardtrend.js", import.meta.url), "utf8");
const h = (tag, props, ...children) => ({ tag, props, children: children.flat() });
const row = { card_id: "c", status: "ok", recent_hits: 0, recent_total: 60, recent_share: 0,
  older_hits: 20, older_total: 60, older_share: 0.333333, diff: -0.333333,
  direction: "falling", ci_low: -0.459, ci_high: -0.21, excludes_zero: true };
async function render(item, extra = {}, language = "en") {
  const { cardTrendCell, cardTrendSortValue, cardTrendHeaderLabel, renderCardTrendBox } = new Function(
    "StudioUI", "StudioLocale", source + ";return { cardTrendCell, cardTrendSortValue, cardTrendHeaderLabel, renderCardTrendBox }"
  )({num: String, pct: n => n * 100 + "%"}, {language});
  const data = { source: "archidekt", bracket: "bracket:4", data_as_of: "2026-11-17", status: "ok",
    recent_days: 180, min_arrow_diff: 0.02, min_decks_per_window: 20, recent_total: 60, older_total: 60,
    map: new Map(item ? [["c", item]] : []), ...extra };
  let body;
  await renderCardTrendBox({ replaceChildren: (...nodes) => { body = JSON.stringify(nodes); } },
    {card_id: "c"}, {h, loadTrend: async () => data});
  return { body, header: cardTrendHeaderLabel(data, "edhrec", ""), cell: cardTrendCell(h, data, "c"), order: cardTrendSortValue(data, "c") };
}

test("missing and contradictory observations cannot manufacture zeros, arrows or sorting", async () => {
  for (const item of [null, ...[{recent_hits: null}, {recent_hits: true}, {recent_hits: -1}, {older_hits: 61},
    {older_hits: 1.5}, {recent_total: 59}, {recent_share: 0.2}, {card_id: "other"}, {diff: 0.5},
    {status: "future"}].map(change => ({...row, ...change}))]) {
    const {body, cell, order} = await render(item);
    assert.match(body, /No verified counts/);
    assert.doesNotMatch(body, /0 \/ 60|window has no decks|▼|▲|strength index/);
    assert.equal(cell.children[0], "unknown");
    assert.equal(order, null);
  }
  assert.match((await render(null, {}, "de")).body, /Keine verlässlichen Zählwerte/);
});

test("observed zero, rounded fraction and source stay visible; empty window is different", async () => {
  const {body, cell, order} = await render(row);
  assert.match(body, /0 \/ 60/);
  assert.match(body, /20 \/ 60/);
  assert.match(body, /Archidekt.*Bracket 4.*2026-11-17/);
  assert.match(cell.children[0], /▼/);
  assert.equal(order, row.diff);
  const empty = await render({...row, recent_total: 0, recent_share: null, status: "unknown", diff: null,
    direction: "unknown", ci_low: null, ci_high: null, excludes_zero: false},
    {status: "unknown", recent_total: 0});
  assert.match(empty.body, /window has no decks/);
  assert.match(empty.body, /20 \/ 60/);
  assert.doesNotMatch(empty.body, /0 \/ 0/);
  assert.equal(empty.order, null);
});

test("neither missing eligibility nor contradictory metadata supports directional claims", async () => {
  for (const [item, extra = {}] of [
    [{direction: "rising"}], [{ci_low: 0.1, ci_high: -0.5}], [{ci_high: 0}],
    [{ci_high: 0.01}], [{ci_low: -0.2}], [{ci_high: null}], [{excludes_zero: "true"}],
    [{direction: "flat"}], [{}, {min_arrow_diff: 0.4}], [{}, {min_arrow_diff: null}],
    [{}, {min_decks_per_window: false}], [{}, {min_decks_per_window: 61}],
    [{status: "unknown", direction: "unknown", diff: null, ci_low: null, ci_high: null,
      excludes_zero: false}, {status: "unknown"}],
    [{status: "new_in_recent_window", direction: "new_in_recent_window",
      older_hits: 0, older_total: 0, older_share: null, recent_hits: 1, recent_share: 0.016667}, {older_total: 0}],
    [{recent_total: 2, older_total: 2, older_hits: 1, older_share: 0.5,
      diff: -0.5, ci_low: -0.7}, {recent_total: 2, older_total: 2}],
  ]) {
    const {body, cell, order} = await render({...row, ...item}, extra);
    assert.equal(order, null);
    assert.equal(cell.children[0], "unknown");
    assert.doesNotMatch(body, /window has no decks \(recent: 60, older: 60|▼|▲|only observed in the recent window/);
  }
});

test("qualified new observations, small samples, rising and flat have distinct treatment", async () => {
  const rising = {...row, recent_hits: 40, recent_share: 0.666667, diff: 0.333333,
    ci_low: 0.1, ci_high: 0.5, direction: "rising"};
  assert.match((await render(rising)).cell.children[0], /▲/);
  const flat = await render({...rising, direction: "flat"}, {min_arrow_diff: 0.4});
  assert.equal(flat.order, rising.diff);
  assert.doesNotMatch(flat.cell.children[0], /▲|▼/);
  const newCard = {...rising, older_hits: 0, older_share: 0, diff: 0.666667, ci_high: 0.9,
    status: "new_in_recent_window", direction: "new_in_recent_window"};
  const first = await render(newCard, {}, "de");
  assert.match(first.body, /Beobachtungszeitraum/);
  assert.doesNotMatch(first.body, /Erscheinungstermin/);
  assert.equal(first.order, null);
  const thin = await render({...row, status: "too_few_data", direction: "too_few_data",
    diff: null, ci_low: null, ci_high: null, excludes_zero: false}, {status: "too_few_data", min_decks_per_window: 61});
  assert.match(thin.body, /0 \/ 60/);
  assert.equal(thin.cell.children[0], "too little data");
  assert.equal(thin.order, null);
});

test("unattested scopes cannot borrow the requested source or offer plausible trend controls", async () => {
  for (const extra of [{source: undefined}, {source: "edhrec+archidekt"}, {source: "EDHREC"},
    {bracket: "bracket:8"}, {bracket: false}, {bracket: undefined}, {recent_days: "garbled"},
    {recent_days: 0}, {recent_days: 3651}, {recent_days: 1.5}]) {
    const {body, header, cell, order} = await render(row, extra);
    assert.equal(order, null);
    assert.equal(cell.children[0], "unknown");
    for (const text of [body, header, cell.props.title]) {
      assert.match(text, /not verified/);
      assert.doesNotMatch(text, /EDHREC|Archidekt|select|▼|▲|0 \/ 60/);
    }
  }
  const fractional = await render({...row, recent_share: 0.0000004});
  assert.equal(fractional.order, null);
  assert.equal(fractional.cell.children[0], "unknown");
  for (const bracket of [null, "", "bracket:1", "bracket:5"]) {
    for (const days of [1, 3650]) {
      const result = await render(row, {source: "edhrec", bracket, recent_days: days});
      assert.equal(result.order, row.diff);
      assert.match(result.header, /EDHREC/);
      assert.ok(result.body.includes('"' + days + ' days"'));
    }
  }
});
