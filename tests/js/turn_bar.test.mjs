// FAIL-before / unit tests for P3 PLAY UX improvements:
// - turn_bar.js: declare_attacker hold_attacker primary button + tightened isCriticalPassWindow
// - boardclick.js & partie.js: 1-click declare_blocker & up-to-1 (minSel=0, maxSel=1) + numeric quick presets
// - hand_ux.js: smarter unambiguous nextAutoPayOptionId
// - freunde.js: DBS paste summary & commander candidate helpers
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const STATIC = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../src/commander_lab/studio/static"
);
const StudioTurnBar = require(path.join(STATIC, "turn_bar.js"));
const StudioBoardClick = require(path.join(STATIC, "boardclick.js"));
const StudioHandUX = require(path.join(STATIC, "hand_ux.js"));

// ---- 1. turn_bar.js: declare_attacker hold_attacker primary action ----

test("declare_attacker with minSel=1, maxSel=1 and hold_attacker binds enabled primary option", () => {
  const pending = {
    decision_id: "da-1",
    seat: 0,
    decision_class: "declare_attacker",
    minimum_selections: 1,
    maximum_selections: 1,
    legal_options: [
      { option_id: "hold-1", option_type: "hold_attacker", label: "Do not attack with Thopter Token" },
      { option_id: "atk-2", option_type: "declare_attacker", label: "Thopter Token attacks Full Game Seat 2" }
    ]
  };
  const action = StudioTurnBar.buildPrimaryAction(pending, [], null, {});
  assert.equal(action.kind, "option");
  assert.equal(action.optionId, "hold-1");
  assert.equal(action.disabled, false);
  assert.match(action.label, /Do not attack/i);
});

test("declare_attacker without hold_attacker (forced attack) stays disabled and never fabricates", () => {
  const pending = {
    decision_id: "da-goad",
    seat: 0,
    decision_class: "declare_attacker",
    minimum_selections: 1,
    maximum_selections: 1,
    legal_options: [
      { option_id: "atk-2", option_type: "declare_attacker", label: "Bears attacks Full Game Seat 2" }
    ]
  };
  const action = StudioTurnBar.buildPrimaryAction(pending, [], null, {});
  assert.equal(action.kind, "confirm_selection");
  assert.equal(action.disabled, true);
});

// ---- 2. turn_bar.js: tightened isCriticalPassWindow ----

test("isCriticalPassWindow reserves Hold-to-Confirm for genuinely critical passes", () => {
  const players = [{ seat: 0, player_id: "p0" }, { seat: 1, player_id: "p1" }];
  const passOpt = { option_id: "pass", option_type: "pass_priority", label: "Pass priority" };
  const manaOpt = { option_id: "tap-forest", option_type: "mana_ability", label: "Forest — {T}: Add {G}" };
  const landOpt = { option_id: "play-forest", option_type: "play_land", label: "Play Forest" };
  const spellOpt = { option_id: "cast-counter", option_type: "cast_spell", label: "Cast Counterspell" };
  const actOpt = { option_id: "act-top", option_type: "activated_ability", label: "Activate Sensei's Divining Top" };

  // CRITICAL: own Main phase, empty stack, playable land or castable spell
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt, landOpt],
    pilot_state: { active_player_id: "p0", step: "precombat_main", stack: [], players }
  }), true);

  // CRITICAL: opponent spell on stack AND you have a castable spell / ability
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt, spellOpt],
    pilot_state: { active_player_id: "p1", step: "precombat_main", stack: [{ object_id: "s1", name: "Cyclonic Rift", controller_id: "p1" }], players }
  }), true);

  // CRITICAL: combat step AND you have a non-mana response
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt, actOpt],
    pilot_state: { active_player_id: "p1", step: "declare_blockers", stack: [], players }
  }), true);

  // NON-CRITICAL: only a mana ability available (own main, opp step, or stack)
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt, manaOpt],
    pilot_state: { active_player_id: "p0", step: "precombat_main", stack: [], players }
  }), false);
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt, manaOpt],
    pilot_state: { active_player_id: "p1", step: "precombat_main", stack: [{ object_id: "s1", name: "Cyclonic Rift", controller_id: "p1" }], players }
  }), false);

  // NON-CRITICAL: pass-only even with opponent spell on stack or in combat
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt],
    pilot_state: { active_player_id: "p1", step: "declare_blockers", stack: [], players }
  }), false);
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt],
    pilot_state: { active_player_id: "p1", step: "precombat_main", stack: [{ object_id: "s1", name: "Cyclonic Rift", controller_id: "p1" }], players }
  }), false);

  // NON-CRITICAL: opponent's non-combat step with empty stack and only an optional activated ability (no spell)
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt, actOpt],
    pilot_state: { active_player_id: "p1", step: "upkeep", stack: [], players }
  }), false);

  // NON-CRITICAL: passing to resolve own spell on stack
  assert.equal(StudioTurnBar.isCriticalPassWindow({
    seat: 0, actor_id: "p0", decision_class: "priority",
    legal_options: [passOpt, landOpt],
    pilot_state: { active_player_id: "p0", step: "precombat_main", stack: [{ object_id: "s2", name: "Sol Ring", controller_id: "p0" }], players }
  }), false);
});

// ---- 3. boardclick.js & partie.js: 1-click for minSel=0, maxSel=1 & numeric presets ----

test("boardclick uses immediate 1-click mode for minSel=0, maxSel=1 blockers and up-to-1 targets", () => {
  const blocker = {
    decision_id: "blk-1",
    decision_class: "declare_blocker",
    seat: 0,
    minimum_selections: 0,
    maximum_selections: 1,
    legal_options: [
      { option_id: "att-1", option_type: "declare_blocker", label: "Hunter blocks Bear", metadata: { blocker_id: "b-1", attacker_id: "att-1" } }
    ],
    pilot_state: {
      players: [
        { seat: 0, battlefield: [{ object_id: "b-1", name: "Hunter" }] },
        { seat: 1, battlefield: [{ object_id: "att-1", name: "Bear" }] }
      ],
      stack: []
    }
  };
  const bm = StudioBoardClick.build(blocker);
  assert.equal(bm.kind, "blocker");
  assert.equal(bm.mode, "immediate");
  assert.deepEqual(StudioBoardClick.resolve(blocker, bm, { type: "object", id: "att-1" }), { action: "send", optionId: "att-1" });

  // Multi-blocker (maxSel=2) stays staged
  const multiBlocker = { ...blocker, decision_id: "blk-2", maximum_selections: 2 };
  const mbm = StudioBoardClick.build(multiBlocker);
  assert.equal(mbm.mode, "staged");

  // Up-to-1 target (minSel=0, maxSel=1) is immediate
  const upToOne = {
    decision_id: "tgt-1",
    decision_class: "target",
    seat: 0,
    minimum_selections: 0,
    maximum_selections: 1,
    legal_options: [
      { option_id: "att-1", option_type: "target", label: "Bear", metadata: { object_id: "att-1", zone: "battlefield" } }
    ],
    pilot_state: blocker.pilot_state
  };
  const tm = StudioBoardClick.build(upToOne);
  assert.equal(tm.mode, "immediate");
  assert.deepEqual(StudioBoardClick.resolve(upToOne, tm, { type: "object", id: "att-1" }), { action: "send", optionId: "att-1" });
});

test("partie.js renderHumanDecision gives 1-click options + skip for min=0,max=1 and numeric quick presets", () => {
  const src = fs.readFileSync(path.join(STATIC, "partie.js"), "utf8");
  const body = src.slice(src.indexOf("function renderHumanDecision("), src.indexOf("function renderBridgeBanner("));

  function mountDecision(pending) {
    const buttons = [];
    const inputs = [];
    const submits = [];
    const makeEl = (tag, props, ...children) => {
      const flatKids = children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false);
      const el = {
        tag, props: props || {}, value: props && props.value !== undefined ? String(props.value) : "",
        disabled: Boolean(props && props.disabled), children: flatKids,
        listeners: {}, textContent: flatKids.filter((c) => typeof c === "string").join(""),
        className: (props && props.class) || "", hidden: false, dataset: {},
        append(...kids) { this.children.push(...kids.flat(Infinity).filter(Boolean)); },
        replaceChildren(...kids) { this.children = kids.flat(Infinity).filter(Boolean); },
        addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
        setAttribute() {}
      };
      if (tag === "button") buttons.push(el);
      if (tag === "input") inputs.push(el);
      return el;
    };
    const panel = makeEl("div");
    const ctx = {
      h: makeEl,
      $: (id) => (id === "human-decision" ? panel : null),
      state: {
        interactive: true, running: true, submitting: false,
        humanSeats: [0], pendingDecision: pending, pendingDecisionId: pending.decision_id,
        selectedOptions: [], orderList: [], ff: { on: false }
      },
      CLASSES: { declare_blocker: "Declare blockers", target: "Choose target", announce_x: "Value for X", amount: "Amount" },
      isHumanSpectator: () => false, isAtLiveTail: () => true,
      renderSpectatorStatus: () => {}, renderBoardBar: () => {}, closeBoardMenu: () => {},
      maybeAutoPassHuman: () => false, announceDecision: () => {},
      StudioBoardClick: { build: () => ({ decisionId: pending.decision_id }) },
      renderPassElement: () => {}, renderPrecommitGuard: () => {},
      localizeActionText: (s) => s,
      submitHumanChoice: (b) => submits.push(JSON.parse(JSON.stringify(b))),
      seatName: () => "Seat 1",
      document: { activeElement: null }
    };
    vm.createContext(ctx);
    vm.runInContext(body, ctx);
    ctx.renderHumanDecision();
    return { buttons, inputs, submits };
  }

  // Case A: minSel=0, maxSel=1 declare_blocker -> 1 click on option submits immediately; Skip button submits []
  const blk = mountDecision({
    decision_id: "db-1", decision_class: "declare_blocker", seat: 0,
    minimum_selections: 0, maximum_selections: 1, prompt: "Choose blocker",
    legal_options: [{ option_id: "att-1", label: "Hunter blocks Bear" }]
  });
  const blockBtn = blk.buttons.find((b) => b.textContent.includes("Hunter blocks Bear"));
  const skipBtn = blk.buttons.find((b) => /Do not block/i.test(b.textContent));
  assert.ok(blockBtn, "blocker option button rendered");
  assert.ok(skipBtn, "explicit Do not block button rendered");
  blockBtn.props.onclick();
  assert.deepEqual(blk.submits[0], { decision_id: "db-1", selected_option_ids: ["att-1"], ordering: [] });
  skipBtn.props.onclick();
  assert.deepEqual(blk.submits[1], { decision_id: "db-1", selected_option_ids: [], ordering: [] });

  // Case B: announce_x with bounded range 0..5 -> quick preset chips submit in 1 click
  const numSmall = mountDecision({
    decision_id: "nx-5", decision_class: "announce_x", seat: 0,
    minimum_selections: 0, maximum_selections: 0, prompt: "Choose X",
    legal_options: [], context: { numeric_min: 0, numeric_max: 5 }
  });
  const presetButtons = numSmall.buttons.filter((b) => b.className.includes("human-numeric-preset"));
  assert.ok(presetButtons.length >= 4, `expected numeric preset buttons, got ${presetButtons.length}`);
  const chip3 = presetButtons.find((b) => b.textContent.trim() === "3");
  assert.ok(chip3, "chip for 3 rendered in 0..5 range");
  chip3.props.onclick();
  assert.deepEqual(numSmall.submits[0], {
    decision_id: "nx-5", selected_option_ids: [], ordering: [], numeric_choice: 3
  });

  // Case C: bounded wider range 0..20 -> includes Max (20) preset chip
  const numWide = mountDecision({
    decision_id: "am-20", decision_class: "amount", seat: 0,
    minimum_selections: 0, maximum_selections: 0, prompt: "Pay life",
    legal_options: [], context: { numeric_min: 0, numeric_max: 20 }
  });
  const widePresets = numWide.buttons.filter((b) => b.className.includes("human-numeric-preset"));
  const maxChip = widePresets.find((b) => /Max\s*\(20\)|^20$/.test(b.textContent.trim()));
  assert.ok(maxChip, "Max preset chip rendered for bounded 0..20");
  maxChip.props.onclick();
  assert.deepEqual(numWide.submits[0], {
    decision_id: "am-20", selected_option_ids: [], ordering: [], numeric_choice: 20
  });
});

// ---- 4. hand_ux.js: smarter unambiguous nextAutoPayOptionId ----

test("nextAutoPayOptionId resolves unambiguous assigned dual land, mono-color needed, and skips ambiguous source for clear one", () => {
  const dualDecision = {
    decision_id: "mp-dual",
    decision_class: "mana_payment",
    prompt: "Pay {U}",
    legal_options: [
      { option_id: "opt-g", option_type: "mana_ability", metadata: { source_object_id: "b-pool" }, label: "Breeding Pool — {T}: Add {G}." },
      { option_id: "opt-u", option_type: "mana_ability", metadata: { source_object_id: "b-pool" }, label: "Breeding Pool — {T}: Add {U}." },
      { option_id: "opt-cancel", option_type: "cancel_mana_payment", label: "Cancel" }
    ]
  };
  // Mono-color needed in prompt resolves dual land unambiguously
  assert.equal(StudioHandUX.nextAutoPayOptionId(dualDecision, ["b-pool"]), "opt-u");

  // Explicit staged plannedSources with assigned color resolves even without prompt
  const dualNoPrompt = { ...dualDecision, prompt: "" };
  assert.equal(
    StudioHandUX.nextAutoPayOptionId(dualNoPrompt, [{ objectId: "b-pool", assigned: "G" }]),
    "opt-g"
  );
  // Generic assigned ("1") on dual land without mono-color prompt STILL fails closed
  assert.equal(
    StudioHandUX.nextAutoPayOptionId(dualNoPrompt, [{ objectId: "b-pool", assigned: "1" }]),
    null
  );

  // Multiple mana_pool options resolve when prompt needs single mono-color
  const poolChoice = {
    decision_id: "mp-pool",
    decision_class: "mana_payment",
    prompt: "Pay {U}",
    legal_options: [
      { option_id: "pool-g", option_type: "mana_pool", metadata: { advances_payment: true, color: "G" }, label: "Spend {G}" },
      { option_id: "pool-u", option_type: "mana_pool", metadata: { advances_payment: true, color: "U" }, label: "Spend {U}" }
    ]
  };
  assert.equal(StudioHandUX.nextAutoPayOptionId(poolChoice, []), "pool-u");

  // Skips ambiguous dual land to tap unambiguous basic land first
  const mixedSources = {
    decision_id: "mp-mix",
    decision_class: "mana_payment",
    prompt: "Pay {1}{G}",
    legal_options: [
      { option_id: "opt-g", option_type: "mana_ability", metadata: { source_object_id: "b-pool" }, label: "Breeding Pool — {T}: Add {G}." },
      { option_id: "opt-u", option_type: "mana_ability", metadata: { source_object_id: "b-pool" }, label: "Breeding Pool — {T}: Add {U}." },
      { option_id: "opt-f", option_type: "mana_ability", metadata: { source_object_id: "b-forest" }, label: "Forest — {T}: Add {G}." }
    ]
  };
  assert.equal(StudioHandUX.nextAutoPayOptionId(mixedSources, ["b-pool", "b-forest"]), "opt-f");

  // Bridge metadata.mana_type and "Spend <color> mana from pool" labels
  const bridgePoolChoice = {
    decision_id: "mp-bridge-pool",
    decision_class: "mana_payment",
    prompt: "Pay {U}",
    legal_options: [
      { option_id: "pool-g", option_type: "mana_pool", metadata: { mana_type: "green" }, label: "Spend green mana from pool" },
      { option_id: "pool-u", option_type: "mana_pool", metadata: {}, label: "Spend blue mana from pool" }
    ]
  };
  assert.equal(StudioHandUX.nextAutoPayOptionId(bridgePoolChoice, []), "pool-u");

  // turn_bar isCriticalPassWindow treats metadata.mana_ability === true as mana-only
  const manaOnlyMeta = {
    seat: 0,
    decision_class: "priority",
    pilot_state: { phase: "PRECOMBAT_MAIN", step: "PRECOMBAT_MAIN", active_player_id: "p0", stack: [], players: [{ seat: 0, player_id: "p0" }] },
    legal_options: [
      { option_id: "pass", option_type: "pass_priority", label: "Pass" },
      { option_id: "m1", option_type: "activate_ability", metadata: { mana_ability: true }, label: "Tap Forest" }
    ]
  };
  assert.equal(StudioTurnBar.isCriticalPassWindow(manaOnlyMeta), false);
});
