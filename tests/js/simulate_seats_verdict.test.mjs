import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const STATIC = fileURLToPath(new URL("../../src/commander_lab/studio/static/", import.meta.url));
const src = (name) => readFileSync(path.join(STATIC, name), "utf8");

function makeDom() {
  const roots = [];
  const h = (tag, props, ...children) => {
    const node = {
      nodeType: 1,
      tag,
      tagName: tag.toUpperCase(),
      className: "",
      props: {},
      children: [],
      isConnected: true,
      dataset: {},
      disabled: false,
      hidden: false,
      listeners: {},
      classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
      style: { setProperty() {} },
      append(...more) {
        this.children.push(...more.flat(9).filter((c) => c !== null && c !== undefined && c !== false));
      },
      appendChild(child) {
        this.append(child);
        return child;
      },
      replaceChildren(...more) {
        this.children = [];
        this.append(...more);
      },
      addEventListener(type, fn) {
        this.listeners[type] = fn;
      },
      setAttribute(key, value) {
        this.props[key] = String(value);
      },
      getAttribute(key) {
        return this.props[key] ?? null;
      },
      hasAttribute(key) {
        return Object.prototype.hasOwnProperty.call(this.props, key);
      },
      querySelector: () => null,
      querySelectorAll: () => [],
      focus() {},
      scrollIntoView() {},
      click() {
        const ev = { preventDefault() {}, target: this };
        if (this.props.onclick) return this.props.onclick(ev);
        if (this.listeners.click) return this.listeners.click(ev);
      },
      set textContent(value) {
        this.children = [String(value)];
      },
      get textContent() {
        return this.children.map((c) => (typeof c === "object" ? c.textContent : String(c))).join(" ");
      },
    };
    for (const [key, value] of Object.entries(props || {})) {
      node.props[key] = value;
      if (key === "value") node.value = value;
      if (key === "id") roots.push(node);
    }
    node.append(...children);
    return node;
  };
  return {
    h,
    byId: (id) => [...roots].reverse().find((n) => n.props.id === id) || null,
    all: (root, out = []) => {
      if (!root || typeof root !== "object") return out;
      out.push(root);
      for (const c of root.children || []) {
        if (typeof c === "object") {
          out.push(c);
          // recurse without double-adding
        }
      }
      return out;
    },
  };
}

function collectNodes(node, out = []) {
  if (!node || typeof node !== "object") return out;
  out.push(node);
  for (const child of node.children || []) collectNodes(child, out);
  return out;
}

function loadEnv(language) {
  const dom = makeDom();
  const doc = {
    documentElement: { lang: language, dataset: { studioPane: "simulate" } },
    addEventListener() {},
    removeEventListener() {},
    getElementById: (id) => dom.byId(id),
    createElement: (tag) => dom.h(tag),
    createElementNS: (_ns, tag) => dom.h(tag),
    createTextNode: (text) => String(text),
    createDocumentFragment: () => dom.h("fragment"),
    querySelector: () => null,
    querySelectorAll: () => [],
    body: dom.h("body"),
  };
  const timers = [];
  const context = {
    console,
    URLSearchParams,
    URL,
    setTimeout: (fn, delay) => {
      const id = timers.length + 1;
      timers.push({ id, fn, delay, cleared: false });
      return id;
    },
    clearTimeout: (id) => {
      const hit = timers.find((t) => t.id === id);
      if (hit) hit.cleared = true;
    },
    document: doc,
    location: { pathname: "/vergleich.html", search: "", href: "http://localhost/vergleich.html" },
    history: { replaceState() {} },
    localStorage: { getItem: () => null, setItem() {} },
    navigator: { language },
    StudioLocale: { language, text: (en, de) => (language === "de" ? de : en) },
    StudioCommander: { current: "Chulane, Teller of Tales", query: "commander=Chulane" },
  };
  context.window = context;
  context.globalThis = context;
  vm.createContext(context);
  const run = (code) => vm.runInContext(code, context);
  for (const name of ["ui.js", "zahl.js", "cohort.js", "run_compare.js", "plancost.js", "paired.js", "deckseries.js", "missioncontrol.js", "runde.js", "simulieren.js"]) {
    run(src(name));
  }
  context.h = dom.h;
  context.$ = (id) => dom.byId(id);
  return { context, dom, run, timers };
}

test("2-8 seats: pod preset click preserves chosen seat count and podName recognizes 2..8 presets", () => {
  const { dom, run } = loadEnv("en");
  const StudioRound = run("StudioRound");
  const StudioSeries = run("StudioSeries");
  const sevenPrecon = ["p1", "p2", "p3", "p4", "p5", "p6", "p7"];
  const sevenMixed = ["m1", "m2", "m3", "m4", "m5", "m6", "m7"];
  const allOpps = [...sevenPrecon, ...sevenMixed].map((id) => ({ deck_id: id, name: id, commanders: [id] }));
  const table = {
    decks: [{ deck_id: "d1", name: "Mine", commanders: ["Chulane"], branches: [{ revision_id: "rev1", branch: "main", cards: 100 }] }],
    opponents: allOpps,
    pods: { precon: sevenPrecon, mixed: sevenMixed },
  };
  const root = dom.h("div");
  for (const seats of [2, 3, 5, 6, 7, 8]) {
    const initialOpps = sevenPrecon.slice(0, seats - 1).map((id) => ({ id, playStyle: 0.5 }));
    const mounted = StudioRound.mount(root, {
      table,
      min: 2,
      max: 8,
      own: "rev1",
      opponents: initialOpps,
      center: [],
    });
    const mixedBtn = collectNodes(root).find((n) => n.tag === "button" && n.textContent.includes("Mixed table"));
    assert.ok(mixedBtn, `Mixed table button exists at ${seats} seats`);
    mixedBtn.click();
    assert.equal(mounted.round.opponents.length, seats - 1, `preset preserved ${seats} seats`);
    assert.deepEqual(mounted.round.opponents.map((o) => o.id), sevenMixed.slice(0, seats - 1));
    assert.equal(StudioSeries.podName(mounted.round.opponents.map((o) => o.id), table.pods), "mixed");
  }
  assert.equal(StudioSeries.podName(["m2", "m1"], table.pods), "custom");
  assert.equal(StudioSeries.podName([], table.pods), "custom");
});

test("paired.js renders structured error card on start failure", async () => {
  const { context, dom } = loadEnv("en");
  const body = dom.h("main");
  const deps = {
    h: dom.h,
    api: async (url, method) => {
      if (url === "/api/simulations/paired" && method === "POST") {
        throw Object.assign(new Error("Invalid deck"), { status: 422, detail: "Ungültiges Commander-Deck: 62 von 100 Karten und 1 Commander (erforderlich: genau 100 Karten und 1 bis 2 Commander). Bitte vor dem Start im Deckbau anpassen." });
      }
      if (url.includes("/api/simulations/paired-plan")) return { budget_pairs: 40, reference_effect_pp: 5, assumptions: {} };
      return { baselines: [] };
    },
    decks: () => [{ name: "Chulane", deck_id: "d1", branches: [{ branch: "main", revision_id: "rev-a", cards: 100 }, { branch: "var", revision_id: "rev-b", cards: 62 }] }],
    currentDeckId: () => "d1",
    currentRevision: () => "rev-b",
    commanderQuery: "commander=Chulane",
    commander: "Chulane",
    entries: () => [],
    fail: () => "err",
    toast() {},
    openCard() {},
    goBuild() {},
    poolCardById: () => null,
    pollPaired() {},
    setActivePaired() {},
    activePaired: () => null,
    pairedHistory: () => [],
    readinessAudit: () => null,
    setReadinessAudit() {},
    token: () => 1,
    isCurrent: () => true,
  };
  context.renderPairedComparisonSection(body, deps);
  await new Promise((r) => setImmediate(r));
  const form = collectNodes(body).find((n) => n.tag === "form");
  const baseSel = collectNodes(body).find((n) => n.props.id === "paired-base-select");
  const varSel = collectNodes(body).find((n) => n.props.id === "paired-variant-select");
  baseSel.value = "rev-a";
  varSel.value = "rev-b";
  await form.props.onsubmit({ preventDefault() {} });
  const errSlot = collectNodes(body).find((n) => n.props.id === "paired-start-error");
  assert.ok(errSlot && errSlot.children.length > 0, "structured error card rendered on paired start failure");
  assert.match(errSlot.textContent, /100|deck|builder/i);
});

for (const lang of ["en", "de"]) {
  test(`qualification gate, SIMULATED_RESULT, unified 4-way verdict & no raw stop codes (${lang})`, () => {
    const { context, dom, run } = loadEnv(lang);
    const verdictBetter = {
      key: "BETTER",
      pairs_completed: 24,
      budget_pairs: 40,
      difference_pp: 18.5,
      difference_ci95_pp: [6.2, 30.8],
      p_value: 0.0042,
      y_pp: 14.0,
      label_en: "Better (B > A)",
      label_de: "Besser (B > A)",
      detail_en: "Variant B outperformed base A (+18.5 pp, 95% CI [+6.2 pp; +30.8 pp], p = 0.0042, 24/40 pairs).",
      detail_de: "Variante B liegt vor Basis A (+18,5 pp, 95 %-CI [+6,2 pp; +30,8 pp], p = 0,0042, 24/40 Paare).",
    };
    const job = {
      series_id: "p-6seats",
      status: "completed",
      pod: "precon",
      base_ref: "rev-a",
      variant_ref: "rev-b",
      budget_pairs: 40,
      pairs_attempted: 24,
      games_played: 48,
      games_planned_max: 80,
      seed_plan: { run_mode: "decide", player_count: 6, first_seed: 1000, last_seed: 1005 },
      tested_seats: [0, 1, 2, 3, 4, 5],
      bridge_qualification: { status: "ALIGNED_WITH_SEALED_EPOCH", covered_by_sealed_epoch: false, outside_qualified_seat_range: true },
      bridge_qualification_states: ["ALIGNED_WITH_SEALED_EPOCH"],
      covered_by_sealed_epoch: false,
      outside_qualified_seat_range: true,
      result: {
        status: "DECIDED",
        answer: "ABOVE",
        stop_reason: "DECIDED_ABOVE",
        pairs_completed: 24,
        pairs_censored: 0,
        pairs_played: 24,
        base_rate: 0.125,
        variant_rate: 0.31,
        difference_pp: 18.5,
        difference_ci95_pp: [6.2, 30.8],
        decision_ci_pp: [3.1, 33.9],
        decision_level_pct: 99.0,
        detectable_difference_pp: 14.0,
        variant_only_wins: 8,
        baseline_only_wins: 1,
        tied_pairs: 15,
        sign_test_p_value: 0.039062,
        covered_by_sealed_epoch: false,
        outside_qualified_seat_range: true,
        bridge_qualification_states: ["ALIGNED_WITH_SEALED_EPOCH"],
        verdict: verdictBetter,
        pairs: [],
      },
    };
    const pairedNode = context.renderPairedMonitor(dom.h, job, { token: () => 1 });
    const pairedText = pairedNode.textContent;
    assert.ok(pairedText.includes("SIMULATED_RESULT"), "paired card shows SIMULATED_RESULT");
    assert.ok(!pairedText.includes("DECIDED_ABOVE"), "must not leak raw DECIDED_ABOVE");
    assert.ok(!pairedText.includes("BUDGET_EXHAUSTED"), "must not leak raw BUDGET_EXHAUSTED");
    assert.ok(pairedText.includes("24 / 40") || pairedText.includes("24/40"), "shows n/N completed of planned");
    if (lang === "en") {
      assert.ok(pairedText.includes("Better (B > A)"));
      assert.match(pairedText, /outside 4-seat/i);
    } else {
      assert.ok(pairedText.includes("Besser (B > A)"));
      assert.match(pairedText, /4-Sitz-Qualifizierung|außerhalb der 4-Sitz/i);
    }

    // History card (deckseries.js) in EN & DE
    const dsData = {
      series: [{
        series_id: "ds-6",
        created_at: "2026-12-30T10:00:00Z",
        status: "completed",
        status_text: "abgeschlossen",
        counts_as_result: true,
        base_ref: "rev-a",
        variant_ref: "rev-b",
        pod: "precon",
        table_size: 6,
        table_size_check: "matched",
        table_size_source: "Plan",
        outside_qualified_seat_range: true,
        covered_by_sealed_epoch: false,
        pairs_planned: 40,
        pairs_completed: 24,
        pairs_attempted: 24,
        pairs_censored: 0,
        difference_pp: 18.5,
        difference_ci95_pp: [6.2, 30.8],
        decision_ci_pp: [3.1, 33.9],
        decision_level_pct: 99,
        run_mode: "decide",
        stop_reason: "DECIDED_ABOVE",
        seeds: [1000, 1001],
        tested_seats: [0, 1, 2, 3, 4, 5],
        bridge_jar_sha256s: ["abcdef1234567890"],
        bridge_qualification_states: ["ALIGNED_WITH_SEALED_EPOCH"],
        pilots: ["policy"],
        slot_alignment_state: "aligned",
        verdict: verdictBetter,
      }],
      by_revision: { "rev-b": [{ series_id: "ds-6", role: "variant" }] },
      zahlen: [],
      reifegrad: {
        befunde: {
          "ds-6": {
            belegt: true,
            stufe: "R1",
            stufe_text: "R1",
            n: 24,
            N: 40,
            bezug: "Paare",
            tisch_text: "6 Sitze",
            stand: { bezug: "aktuell", text: "aktuell" },
            empfehlungsfaehig: false,
            empfehlungsfaehig_gruende: [],
            hinweise: [],
          },
        },
      },
    };
    const dsHistory = [
      { revision_id: "rev-a", created_at: "2026-12-29T10:00:00Z", branch: "main" },
      { revision_id: "rev-b", created_at: "2026-12-30T10:00:00Z", branch: "swap" },
    ];
    const dsNode = context.deckSeriesTable(dom.h, dsData, dsHistory, { open() {} });
    const dsText = dsNode.textContent;
    assert.ok(dsText.includes("SIMULATED_RESULT"), "deckseries row shows SIMULATED_RESULT");
    assert.ok(!dsText.includes("DECIDED_ABOVE"), "deckseries must not leak raw DECIDED_ABOVE");
    if (lang === "en") {
      assert.ok(dsText.includes("Better (B > A)"));
      assert.match(dsText, /outside 4-seat/i);
      assert.ok(dsText.includes("Library slots aligned to base"));
    } else {
      assert.ok(dsText.includes("Besser (B > A)"));
      assert.match(dsText, /außerhalb der 4-Sitz/i);
      assert.ok(dsText.includes("Bibliotheksplätze an Basis ausgerichtet"));
    }

    // Mission Control localized in DE as well as EN
    const mcSlot = dom.h("div");
    context.renderMissionControl(mcSlot, { h: dom.h, api: async () => [] });
    if (lang === "de") {
      assert.ok(mcSlot.textContent.includes("Laufende und letzte Serien"));
      assert.ok(!mcSlot.textContent.includes("Running and recent series"));
    } else {
      assert.ok(mcSlot.textContent.includes("Running and recent series"));
    }
  });
}

test("SR32 & evidence invariants: legacy verdict fails closed on unknown n/p, hides verdict on explore/partial/unconfirmed, and preserves BRIDGE_AHEAD_OF_QUALIFICATION", () => {
  const { context, dom, run } = loadEnv("en");

  // 1. Legacy fallback: missing pairs_completed -> NOT_EVALUABLE and "unknown" (never 0)
  const missingN = context.pairedCanonicalVerdict({ difference_pp: 12, difference_ci95_pp: [2, 22], sign_test_p_value: 0.01 }, { budget_pairs: 40 });
  assert.equal(missingN.key, "NOT_EVALUABLE");
  assert.equal(missingN.n, null);
  assert.ok(missingN.detail.includes("unknown / 40"), `expected unknown/40, got: ${missingN.detail}`);

  // 2. Legacy fallback: pVal === null (UNKNOWN) -> NEVER BETTER; sequential decision_ci crossing 0 -> NEVER BETTER
  const nullP = context.pairedCanonicalVerdict({
    pairs_completed: 20, difference_pp: 15, difference_ci95_pp: [5, 25], variant_only_wins: 14, baseline_only_wins: 6,
  }, { budget_pairs: 40 });
  assert.equal(nullP.key, "NOT_DECIDABLE");

  const seqCrossing = context.pairedCanonicalVerdict({
    pairs_completed: 20, difference_pp: 10, difference_ci95_pp: [2, 18], decision_ci_pp: [-1, 21],
    decision_alpha: 0.005, sign_test_p_value: 0.02, variant_only_wins: 15, baseline_only_wins: 5,
  }, { budget_pairs: 40 });
  assert.equal(seqCrossing.key, "NOT_DECIDABLE");

  // 3. SR32: renderPairedVerdictBanner suppressed for explore, estimate, and summary_partial
  const betterRes = {
    pairs_completed: 20, difference_pp: 20, difference_ci95_pp: [8, 32], sign_test_p_value: 0.002,
    variant_only_wins: 16, baseline_only_wins: 4,
    verdict: { key: "BETTER", label_en: "Better (B > A)", label_de: "Besser (B > A)", pairs_completed: 20, budget_pairs: 40 },
  };
  assert.equal(context.renderPairedVerdictBanner(dom.h, betterRes, { seed_plan: { run_mode: "explore" } }), null);
  assert.equal(context.renderPairedVerdictBanner(dom.h, betterRes, { seed_plan: { run_mode: "estimate" } }), null);
  assert.equal(context.renderPairedVerdictBanner(dom.h, betterRes, { seed_plan: { run_mode: "decide" }, summary_partial: true }), null);
  assert.notEqual(context.renderPairedVerdictBanner(dom.h, betterRes, { seed_plan: { run_mode: "decide" }, summary_partial: false }), null);

  // 4. SR32: missioncontrol.js & deckseries.js suppress BETTER verdict on explore/partial/unconfirmed runs
  const mcExplore = context.missionRecentPairedModel({
    series_id: "mc-exp", status: "completed", seed_plan: { run_mode: "explore", player_count: 4 },
    budget_pairs: 20, pairs_attempted: 20, result: betterRes,
  });
  assert.equal(mcExplore.verdict, null);
  const mcPartial = context.missionRecentPairedModel({
    series_id: "mc-part", status: "cancelled", summary_partial: true, seed_plan: { run_mode: "decide", player_count: 4 },
    budget_pairs: 40, pairs_attempted: 20, result: betterRes,
  });
  assert.equal(mcPartial.verdict, null);

  const dsUnconfirmed = context.deckSeriesTable(dom.h, {
    series: [{
      series_id: "ds-exp", created_at: "2026-12-30T10:00:00Z", status: "completed", status_text: "abgeschlossen",
      counts_as_result: true, base_ref: "rev-a", variant_ref: "rev-b", pod: "precon", table_size: 4,
      table_size_check: "matched", table_size_source: "Plan", pairs_planned: 20, pairs_completed: 20,
      pairs_attempted: 20, pairs_censored: 0, difference_pp: 20, difference_ci95_pp: [8, 32],
      decision_ci_pp: null, decision_level_pct: null, run_mode: "explore", stop_reason: "BUDGET_EXHAUSTED",
      seeds: [1], tested_seats: [0], bridge_jar_sha256s: ["abc"], bridge_qualification_states: ["ALIGNED_WITH_SEALED_EPOCH"],
      pilots: ["policy"], slot_alignment_state: "aligned", verdict: betterRes.verdict,
    }],
    by_revision: { "rev-b": [{ series_id: "ds-exp", role: "variant" }] },
    zahlen: [], reifegrad: { befunde: {} },
  }, [{ revision_id: "rev-a", created_at: "2026-12-29T10:00:00Z", branch: "main" }, { revision_id: "rev-b", created_at: "2026-12-30T10:00:00Z", branch: "swap" }], { open() {} });
  assert.ok(!dsUnconfirmed.textContent.includes("Better (B > A)"), "explore row must not show BETTER verdict pill");

  // 5. AGENTS.md §10: BRIDGE_AHEAD_OF_QUALIFICATION is never hidden behind outsideSeats, and null table_size never renders "0 seats"
  const pairedAhead = context.renderPairedMonitor(dom.h, {
    series_id: "ps-ahead", status: "completed", pod: "precon", base_ref: "rev-a", variant_ref: "rev-b",
    budget_pairs: 20, pairs_attempted: 20, games_played: 40, games_planned_max: 40,
    seed_plan: { run_mode: "decide", player_count: 6 },
    outside_qualified_seat_range: true, covered_by_sealed_epoch: false,
    bridge_qualification: { status: "BRIDGE_AHEAD_OF_QUALIFICATION", covered_by_sealed_epoch: false, outside_qualified_seat_range: true },
    bridge_qualification_states: ["BRIDGE_AHEAD_OF_QUALIFICATION"],
    result: { ...betterRes, status: "DECIDED", answer: "ABOVE", stop_reason: "DECIDED_ABOVE", covered_by_sealed_epoch: false, outside_qualified_seat_range: true, bridge_qualification_states: ["BRIDGE_AHEAD_OF_QUALIFICATION"] },
  }, { api: async () => ({}), setActivePaired() {}, pollPaired() {}, fail() {}, replayOf: () => null });
  assert.ok(pairedAhead.textContent.includes("BRIDGE_AHEAD_OF_QUALIFICATION"), "paired monitor must keep BRIDGE_AHEAD_OF_QUALIFICATION visible for 6-seat run");
});
