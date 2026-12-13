"""Active tier-list surfaces show counted usage only (Refs #2123).

No tier letter, strength index, role rank, tier filter/chips or strength
settings may be shown or take effect -- including through a restored legacy
filter preset, a remembered strength setting, or a remembered sort key.
Descriptive usage is n/N with its source/cohort where the payload has them,
and honestly unknown where it does not. The universe snapshot_id is a content
fingerprint (universe:<hex>:<n>), never a date, and only a PRESENT/ZERO_COUNT
component row is a counted observation.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "src" / "commander_lab" / "studio" / "static"


def _js() -> str:
    return (STATIC / "tierliste.js").read_text(encoding="utf-8")


def _html() -> str:
    return (STATIC / "tierliste.html").read_text(encoding="utf-8")


def test_no_active_tier_or_strength_surface() -> None:
    js, html = _js(), _html()
    for token in (
        "tierBadge",
        "previewTierSummary",
        "strengthBox",
        "strengthDetail",
        "strengthCell",
        "roleRank",
        "functionRankCell",
        "rankBand",
        "indexShares",
        "state.strength.tiers",
        "tier_counts",
        "role_ranks",
        "Stärke-Index",
        "Strength Index",
        "data-rank-group",
        "rank-group-toggle",
        "strength-settings",
        "s-preset",
        "rememberedStrength",
        "rememberStrength",
        "studio.strength.settings",
        "cfg.tiers",
        "tiers: [...state.strength.tiers]",
    ):
        assert token not in js, token
        assert token not in html, token
    # The descriptive replacements exist and are wired into hover/detail/summary.
    for token in (
        "function previewUsageSummary(card)",
        "previewUsageSummary(card)",
        "function usageBox(card)",
        "usageBox(card)",
        "function renderStrengthSummary()",
    ):
        assert token in js, token


def test_legacy_sort_and_filter_preset_cannot_take_effect() -> None:
    js = _js()
    sorts = js[js.index("const SORTS = [") : js.index("];", js.index("const SORTS = ["))]
    for gone in ('"strength"', '"confidence"', '"rolerank"'):
        assert gone not in sorts, gone
    # A remembered sort key is restored only if it is still a sort option:
    # legacy strength/percentile/role-rank keys fall back to the default.
    assert "SORTS.some((item) => item[0] === savedSort)" in js
    assert "savedSort.startsWith(PERCENTILE_SORT)" not in js
    assert 'key === "strength"' not in js
    assert 'key === "rolerank"' not in js
    assert 'key === "confidence"' not in js


def test_hover_shows_counted_usage_with_source_or_unknown() -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    js = _js()
    block = js[js.index("function signalCountDenominator(") : js.index("function hideRowPreview()")]
    script = (
        """
const tierCopy = (en, de) => en;
const nf = (v) => String(v);
const StudioUI = { pct: (v, d) => `${(100 * v).toFixed(d)} %` };
const layer = (card, name) => card.layers[name];
let state;
const strengthItem = (card) => state.strength.map.get(card.card_id) || null;
"""
        + block
        + """
const counted = { card_id: "a", tier: "S", index: 91.2, components: [
  { component: "deck_universe", signal: "deck_list_share", status: "PRESENT", value: .25, numerator: 30, denominator: 120 }] };
const unknownCard = { card_id: "b", tier: "U", index: null, components: [] };
const zero = { card_id: "z", components: [
  { component: "deck_universe", signal: "deck_list_share", status: "ZERO_COUNT", value: 0, numerator: 0, denominator: 120 }] };
// Raw numbers ride along on non-counted rows too; they are not a count.
const missingLowest = { card_id: "m", components: [
  { component: "deck_universe", status: "MISSING_AS_LOWEST", numerator: 0, denominator: 120 }] };
const filterCard = { card_id: "f", components: [
  { component: "deck_universe", status: "FILTER_CARD", numerator: 120, denominator: 120 }] };
const overCount = { card_id: "o", components: [
  { component: "deck_universe", status: "PRESENT", numerator: 121, denominator: 120 }] };
state = { view: "commander",
  strength: { status: "ready", map: new Map([["a", counted], ["b", unknownCard], ["z", zero], ["m", missingLowest], ["f", filterCard], ["o", overCount]]),
    result: { universe: { profile: "pool-x", snapshot_id: "universe:0123456789abcdef:120" },
              universe_choice: { kind: "profile", profile: "pool-x", denominator: 120, snapshot_id: "universe:0123456789abcdef:120" } } },
  universe: { name: "pool-x", spread: null, summary: { denominator: 120, snapshot_id: "universe:0123456789abcdef:120" } } };
const out = {
  counted: previewUsageSummary({ card_id: "a" }),
  unknown: previewUsageSummary({ card_id: "b" }),
  missing: previewUsageSummary({ card_id: "zzz" }),
  zero: previewUsageSummary({ card_id: "z" }),
  missingLowest: previewUsageSummary({ card_id: "m" }),
  filterCard: previewUsageSummary({ card_id: "f" }),
  overCount: previewUsageSummary({ card_id: "o" }),
};
state.view = "global";
out.global = previewUsageSummary({ card_id: "g", layers: { observed_deck: { items: [] } } });
console.log(JSON.stringify(out));
"""
    )
    result = subprocess.run([node, "-e", script], capture_output=True, text=True, check=True)
    out = json.loads(result.stdout)
    assert "30/120" in out["counted"]
    # The snapshot id is named as a snapshot; the date stays honestly unknown.
    assert "pool-x" in out["counted"]
    assert "snapshot universe:0123456789abcdef:120" in out["counted"]
    assert "date unknown" in out["counted"] and "as of" not in out["counted"]
    assert "0/120" in out["zero"]  # a counted zero is an observation
    for case in ("missingLowest", "filterCard", "overCount"):
        assert "unknown" in out[case].lower(), (case, out[case])
        assert "/120" not in out[case], (case, out[case])
    for value in out.values():
        assert "Tier" not in value and "Index" not in value and "91" not in value, value
    assert "unknown" in out["unknown"].lower()
    assert "unknown" in out["missing"].lower()


def test_tierliste_init_runs_without_reference_error() -> None:
    """Load the whole tierliste.js and run init() against a DOM stub.

    Token greps cannot catch an undefined constant on the init path (the
    SORT_KEY/PRESET_KEY ReferenceError shipped exactly that way), so the real
    script executes here: a remembered legacy sort key ("strength") and a
    remembered preset are in storage, init must recall them under their
    original keys, fall back to the default sort, and never reach fail().
    The commander fill never resolves, so init suspends at its first await
    after the synchronous setup this test covers.
    """
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    script = (
        """
const fs = require("fs");
const vm = require("vm");
const elements = new Map();
function makeEl(tag, props, kids) {
  const el = {
    tagName: String(tag || "div").toUpperCase(), attributes: {}, children: [],
    listeners: {}, style: {}, hidden: false, value: "", checked: false,
    open: false, disabled: false, textContent: "", scrollTop: 0, scrollLeft: 0,
    offsetWidth: 300, offsetHeight: 220,
    classList: { _s: new Set(), add(c) { this._s.add(c); },
      remove(c) { this._s.delete(c); }, contains(c) { return this._s.has(c); },
      toggle(c, f) { if (f === undefined) f = !this._s.has(c);
        if (f) this._s.add(c); else this._s.delete(c); return f; } },
    setAttribute(k, v) { this.attributes[k] = String(v);
      if (k === "value") this.value = String(v); },
    getAttribute(k) { return this.attributes[k] ?? null; },
    addEventListener(t, fn) { (this.listeners[t] = this.listeners[t] || []).push(fn); },
    replaceChildren(...nodes) {
      this.children = nodes.flat(Infinity)
        .filter((n) => n !== null && n !== undefined && n !== false);
      this.textContent = this.children
        .map((n) => (typeof n === "string" ? n : n.textContent || "")).join("");
      for (const n of this.children) if (n && n.id) elements.set(n.id, n);
    },
    append(...nodes) {
      const flat = nodes.flat(Infinity)
        .filter((n) => n !== null && n !== undefined && n !== false);
      this.children.push(...flat);
      this.textContent += flat
        .map((n) => (typeof n === "string" ? n : n.textContent || "")).join("");
    },
    querySelector() { return null; }, querySelectorAll() { return []; },
    contains() { return false; }, focus() {}, click() {},
    getBoundingClientRect() { return { left: 0, top: 0, bottom: 10, width: 100, height: 10 }; },
  };
  Object.defineProperty(el, "options",
    { get() { return this.children.filter((c) => c && c.tagName === "OPTION"); } });
  Object.defineProperty(el, "selectedOptions",
    { get() { return this.options.filter((o) => o.value === this.value); } });
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined) continue;
    if (k === "id") { el.id = v; elements.set(v, el); }
    else if (k === "class") {
      String(v).split(/\\s+/).filter(Boolean).forEach((c) => el.classList.add(c));
    } else if (k.startsWith("on") && typeof v === "function") el[k] = v;
    else el.setAttribute(k, v);
  }
  const addKids = (arr) => { for (const i of arr) {
    if (Array.isArray(i)) addKids(i);
    else if (i !== null && i !== undefined && i !== false) {
      el.children.push(i);
      el.textContent += typeof i === "string" ? i : i.textContent || "";
    } } };
  addKids(kids || []);
  return el;
}
const stored = { "studio.tier.sort": "strength", "studio.tier.preset": "compact" };
const recalled = [], failures = [];
const sandbox = {
  console, setTimeout, clearTimeout, setInterval, clearInterval,
  CSS: { escape: (s) => s },
  localStorage: { getItem: (k) => stored[k] ?? null,
    setItem: (k, v) => { stored[k] = String(v); },
    removeItem: (k) => { delete stored[k]; } },
  window: { innerWidth: 1600, innerHeight: 900, addEventListener() {} },
  document: { activeElement: null, body: makeEl("body", {}, []),
    getElementById: (id) => {
      if (!elements.has(id)) elements.set(id, makeEl("div", { id }, []));
      return elements.get(id);
    },
    addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] },
  StudioCommander: { current: "Test Commander", shortName: () => "Test",
    fill: () => new Promise(() => {}) },
  StudioUI: {
    h: (tag, props, ...kids) => makeEl(tag, props, kids),
    num: (v, d) => Number(v).toFixed(d),
    numFlex: (v, d) => Number(v).toFixed(d),
    numSig: (v, d) => Number(v).toPrecision(d),
    pct: (r, d) => `${(Number(r) * 100).toFixed(d)} %`,
    limitNumber: (v) => v,
    request: () => new Promise(() => {}), toast() {},
    fail: (e) => { failures.push(String((e && e.stack) || e)); },
    englishError: (e) => String(e), germanError: (e) => String(e),
    recall: (k, fb) => { recalled.push(k); return stored[k] ?? fb; },
    remember: (k, v) => { stored[k] = String(v); },
    createBusyView: () => ({ el: makeEl("div", {}, []), stop() {} }),
    setControlsBusy() {}, dataState: () => new Promise(() => {}),
  },
};
sandbox.window.document = sandbox.document;
vm.createContext(sandbox);
try {
  vm.runInContext(fs.readFileSync(TIERLISTE_PATH, "utf8"), sandbox,
    { filename: "tierliste.js" });
} catch (e) { failures.push("load: " + String((e && e.stack) || e)); }
setTimeout(() => {
  console.log(JSON.stringify({ failures, recalled,
    sortValue: elements.get("sort") ? elements.get("sort").value : null,
    sortOptions: elements.get("sort")
      ? elements.get("sort").options.map((o) => o.value) : [] }));
}, 50);
"""
    ).replace("TIERLISTE_PATH", json.dumps(str(STATIC / "tierliste.js")))

    def run(stored_sort: str) -> dict:
        variant = script.replace(
            '"studio.tier.sort": "strength"', f'"studio.tier.sort": {json.dumps(stored_sort)}'
        )
        result = subprocess.run([node, "-e", variant], capture_output=True, text=True, check=True)
        return json.loads(result.stdout)

    out = run("strength")
    assert out["failures"] == [], out["failures"]
    # The remembered sort/preset are recalled under their original keys.
    assert "studio.tier.preset" in out["recalled"]
    assert "studio.tier.sort" in out["recalled"]
    # The legacy "strength" sort is not an option and never takes effect.
    assert "strength" not in out["sortOptions"]
    assert out["sortValue"] == "spread"
    # A remembered sort that is still an option is restored.
    restored = run("name")
    assert restored["failures"] == [], restored["failures"]
    assert restored["sortValue"] == "name"
