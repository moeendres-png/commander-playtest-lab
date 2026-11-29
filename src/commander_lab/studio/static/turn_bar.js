"use strict";
// Always-visible Phase/Step timeline, persistent waiting-seat state,
// 3 named response profiles with fail-safe Interrupt-Table halt evaluation,
// and unified Decision Action Bar with "Nothing left to do" & Hold-to-Confirm (#1822, #1823).
// Strictly read-only UI projection over engine-published state and legal_options.

const StudioTurnBar = (() => {
  const PHASES = [
    {
      key: "beginning",
      label: "Beginning",
      steps: [
        { key: "untap", label: "Untap" },
        { key: "upkeep", label: "Upkeep" },
        { key: "draw", label: "Draw step" }
      ]
    },
    {
      key: "precombat_main",
      label: "Main 1",
      steps: [{ key: "precombat_main", label: "Main phase 1" }]
    },
    {
      key: "combat",
      label: "Combat",
      steps: [
        { key: "begin_combat", label: "Beginning of combat" },
        { key: "declare_attackers", label: "Declare attackers" },
        { key: "declare_blockers", label: "Declare blockers" },
        { key: "first_combat_damage", label: "First-strike damage" },
        { key: "combat_damage", label: "Combat damage" },
        { key: "end_combat", label: "End of combat" }
      ]
    },
    {
      key: "postcombat_main",
      label: "Main 2",
      steps: [{ key: "postcombat_main", label: "Main phase 2" }]
    },
    {
      key: "end",
      label: "End",
      steps: [
        { key: "end_turn", label: "End step" },
        { key: "cleanup", label: "Cleanup" }
      ]
    }
  ];

  const KNOWN_STEPS = new Set(PHASES.flatMap((p) => p.steps.map((s) => s.key)));

  const STEP_TO_PHASE = {};
  const STEP_LABELS = {};
  for (const p of PHASES) {
    for (const s of p.steps) {
      STEP_TO_PHASE[s.key] = p.key;
      STEP_LABELS[s.key] = s.label;
    }
  }

  const RESPONSE_PROFILES = {
    full_control: {
      id: "full_control",
      label: "Full control",
      shortHint: "Stops at every priority window.",
      defaultHalts: {
        haltStackNonEmpty: true,
        haltCombat: true,
        haltOwnMain: true,
        haltOpponentEndStep: true,
        haltPlayableOptions: true
      }
    },
    big_moments: {
      id: "big_moments",
      label: "Hold big moments",
      shortHint: "Stops at the stack/triggers, combat, your own main phase and an opponent's end step.",
      defaultHalts: {
        haltStackNonEmpty: true,
        haltCombat: true,
        haltOwnMain: true,
        haltOpponentEndStep: true,
        haltPlayableOptions: true
      }
    },
    auto_pass: {
      id: "auto_pass",
      label: "Auto-pass",
      shortHint: "Passes routine priority, but stops at marked halt events & unknown effects.",
      defaultHalts: {
        haltStackNonEmpty: true,
        haltCombat: true,
        haltOwnMain: false,
        haltOpponentEndStep: false,
        haltPlayableOptions: true
      }
    }
  };

  function defaultHaltConfig(modeId) {
    const profile = RESPONSE_PROFILES[modeId] || RESPONSE_PROFILES.big_moments;
    return { ...profile.defaultHalts };
  }

  function normKey(raw) {
    return typeof raw === "string" ? raw.trim().toLowerCase() : "";
  }

  function activeSeatFromPilotState(ps) {
    if (!ps || typeof ps !== "object") return null;
    const players = Array.isArray(ps.players) ? ps.players : [];
    if (ps.active_player_id) {
      const found = players.find((p) => p && p.player_id === ps.active_player_id);
      if (found && Number.isInteger(found.seat)) return found.seat;
    }
    return Number.isInteger(ps.active_seat) ? ps.active_seat : null;
  }

  function buildPhaseTimeline(frame) {
    const rawStep = normKey(frame && frame.step);
    const rawPhase = normKey(frame && frame.phase);
    const activePhaseKey = STEP_TO_PHASE[rawStep] || (PHASES.some((p) => p.key === rawPhase) ? rawPhase : null);
    const activeIdx = activePhaseKey ? PHASES.findIndex((p) => p.key === activePhaseKey) : -1;

    const phases = PHASES.map((phase, idx) => {
      const state = activeIdx < 0 ? "upcoming" : idx < activeIdx ? "done" : idx === activeIdx ? "active" : "upcoming";
      return {
        key: phase.key,
        label: phase.label,
        state,
        steps: phase.steps.map((s) => ({
          key: s.key,
          label: s.label,
          active: s.key === rawStep
        }))
      };
    });

    const activeStepLabel = STEP_LABELS[rawStep] || (activeIdx >= 0 ? PHASES[activeIdx].label : "Spielbeginn");
    return {
      turn: frame && Number.isInteger(frame.turn) ? frame.turn : null,
      phaseKey: activePhaseKey,
      stepKey: rawStep || null,
      activeStepLabel,
      phases
    };
  }

  function buildWaitingInfo(frame, pendingDecision, options) {
    const opts = options && typeof options === "object" ? options : {};
    const seatName = typeof opts.seatName === "function" ? opts.seatName : (s) => (s === null || s === undefined ? "?" : `Seat ${s + 1}`);
    const classLabelOf = typeof opts.classLabelOf === "function" ? opts.classLabelOf : (c) => c || "Decision";
    const humanSeats = Array.isArray(opts.humanSeats) ? opts.humanSeats : [];
    const running = Boolean(opts.running);
    const interactive = Boolean(opts.interactive);
    const atLiveTail = opts.atLiveTail !== false;

    if (running && !frame && !pendingDecision) {
      return {
        waitingSeat: null,
        activeSeat: null,
        isHumanWaiting: false,
        badgeLabel: "Engine starting",
        bannerText: "XMage engine starting …"
      };
    }

    if (interactive && running && pendingDecision && atLiveTail) {
      const waitSeat = Number.isInteger(pendingDecision.seat) ? pendingDecision.seat : null;
      const isHuman = waitSeat !== null && humanSeats.includes(waitSeat);
      const clsLabel = classLabelOf(pendingDecision.decision_class);
      return {
        waitingSeat: waitSeat,
        activeSeat: activeSeatFromPilotState(pendingDecision.pilot_state) ?? (frame ? frame.active_seat : null),
        isHumanWaiting: isHuman,
        badgeLabel: isHuman ? "Your decision" : `Waiting for ${seatName(waitSeat)}`,
        bannerText: isHuman
          ? `Waiting for you (${seatName(waitSeat)}) · ${clsLabel}`
          : `Waiting for ${seatName(waitSeat)} · ${clsLabel}`
      };
    }

    if (running && frame && !atLiveTail) {
      return {
        waitingSeat: null,
        activeSeat: Number.isInteger(frame.active_seat) ? frame.active_seat : null,
        isHumanWaiting: false,
        badgeLabel: "Looking back",
        bannerText: `Historical step (turn ${frame.turn ?? "?"} · live game continues)`
      };
    }

    if (running && frame) {
      const waitSeat = Number.isInteger(frame.seat) ? frame.seat : frame.active_seat;
      return {
        waitingSeat: waitSeat,
        activeSeat: Number.isInteger(frame.active_seat) ? frame.active_seat : null,
        isHumanWaiting: false,
        badgeLabel: `Waiting for ${seatName(waitSeat)}`,
        bannerText: `Waiting for ${seatName(waitSeat)} · turn ${frame.turn ?? "?"}`
      };
    }

    if (!running && frame) {
      return {
        waitingSeat: null,
        activeSeat: Number.isInteger(frame.active_seat) ? frame.active_seat : null,
        isHumanWaiting: false,
        badgeLabel: "Game finished",
        bannerText: "Recorded game — replay / review"
      };
    }

    return {
      waitingSeat: null,
      activeSeat: null,
      isHumanWaiting: false,
      badgeLabel: "Ready",
      bannerText: "Choose or start a game."
    };
  }

  // Evaluates whether auto-pass MUST halt for `pending` under the selected response mode
  // and Interrupt-Table configuration. Fail-safe: non-priority, missing pilot_state, unknown step,
  // or any matching halt trigger returns `{ action: "stop", reason }`.
  function evaluateResponseProfile(pending, modeId, haltConfig) {
    if (!pending || typeof pending !== "object") {
      return { action: "stop", reason: "no open decision" };
    }
    const mode = modeId in RESPONSE_PROFILES ? modeId : "big_moments";
    if (mode === "full_control") {
      return { action: "stop", reason: "Full control is on — every halt stays open" };
    }
    if (pending.decision_class !== "priority") {
      return { action: "stop", reason: "not a priority prompt (the decision stays with the human)" };
    }
    const options = Array.isArray(pending.legal_options) ? pending.legal_options : [];
    const passOpt = options.find((opt) => opt && opt.option_type === "pass_priority");
    if (!passOpt || !passOpt.option_id) {
      return { action: "stop", reason: "the engine offered no pass option" };
    }
    const ps = pending.pilot_state;
    if (!ps || typeof ps !== "object") {
      return { action: "stop", reason: "game state missing (fail-safe halt)" };
    }
    const step = normKey(ps.step);
    if (!step || !KNOWN_STEPS.has(step)) {
      return { action: "stop", reason: `unknown game step "${ps.step || "?"}" (fail-safe halt)` };
    }

    const activeSeat = activeSeatFromPilotState(ps);
    if (activeSeat === null) {
      return { action: "stop", reason: "active seat unknown (fail-safe halt)" };
    }
    const stack = Array.isArray(ps.stack) ? ps.stack : [];
    const halts = Object.assign(defaultHaltConfig(mode), haltConfig && typeof haltConfig === "object" ? haltConfig : {});
    const isOwnTurn = activeSeat === pending.seat;
    const otherOptions = options.filter((opt) => opt && opt.option_type !== "pass_priority");

    // 1. Triggers / spells on the stack (Interrupt-Table top rule)
    if (halts.haltStackNonEmpty && stack.length > 0) {
      const top = stack[0];
      const topName = top && !top.face_down && top.name ? top.name : "Stack entry";
      return { action: "stop", reason: `Halt at stack/trigger: ${topName}` };
    }

    // 2. Playable cards/abilities available in hand/board
    if (halts.haltPlayableOptions && otherOptions.length > 0) {
      return { action: "stop", reason: `${otherOptions.length} playable actions available` };
    }

    // 3. Combat reaction windows
    if (halts.haltCombat && (step === "begin_combat" || step === "declare_attackers" || step === "declare_blockers" || step === "first_combat_damage" || step === "combat_damage")) {
      return { action: "stop", reason: `Halt in combat (${STEP_LABELS[step] || step})` };
    }

    // 4. Own main phase priority
    if (halts.haltOwnMain && isOwnTurn && (step === "precombat_main" || step === "postcombat_main")) {
      return { action: "stop", reason: `Halt in your own ${STEP_LABELS[step] || "main phase"}` };
    }

    // 5. Opponent End-of-Turn instant window
    if (halts.haltOpponentEndStep && !isOwnTurn && step === "end_turn") {
      return { action: "stop", reason: "Halt in the opponent's end step" };
    }

    return {
      action: "pass",
      optionId: String(passOpt.option_id),
      reason: RESPONSE_PROFILES[mode].label
    };
  }

  function isCriticalPassWindow(pending, frame) {
    if (!pending || pending.decision_class !== "priority") return false;
    const ps = pending.pilot_state || {};
    const stack = Array.isArray(ps.stack) ? ps.stack : (frame && Array.isArray(frame.stack) ? frame.stack : []);
    if (stack.length > 0) return true;
    const step = normKey(ps.step || (frame && frame.step));
    if (step === "begin_combat" || step === "declare_attackers" || step === "declare_blockers" || step === "combat_damage" || step === "first_combat_damage") {
      return true;
    }
    const options = Array.isArray(pending.legal_options) ? pending.legal_options : [];
    const otherCount = options.filter((o) => o && o.option_type !== "pass_priority").length;
    return otherCount > 0;
  }

  // The board bar's pass button asks this before it binds a plain click (#1822): a pass in a
  // critical window needs Hold-to-Confirm unless the player switched the setting off — the
  // same rule the decision bar applies in buildPrimaryAction (requireHold).
  function shouldRequireHoldToConfirm(pending, frame, opts) {
    const cfg = opts && typeof opts === "object" ? opts : {};
    if (cfg.holdToConfirm === false) return false;
    return isCriticalPassWindow(pending, frame);
  }

  function buildPrimaryAction(pending, selectedOptions, frame, opts) {
    if (!pending || typeof pending !== "object") return null;
    const cfg = opts && typeof opts === "object" ? opts : {};
    const dc = String(pending.decision_class || "choice");
    const options = Array.isArray(pending.legal_options) ? pending.legal_options : [];
    const selected = Array.isArray(selectedOptions) ? selectedOptions : [];
    const minSel = Number(pending.minimum_selections ?? 0);
    const maxSel = Number(pending.maximum_selections ?? 0);
    const ps = pending.pilot_state || {};
    const step = normKey(ps.step || (frame && frame.step));
    const stack = Array.isArray(ps.stack) ? ps.stack : (frame && Array.isArray(frame.stack) ? frame.stack : []);
    const activeSeat = activeSeatFromPilotState(ps) ?? (frame ? frame.active_seat : null);
    const isOwnTurn = activeSeat !== null && activeSeat === pending.seat;
    const holdSetting = cfg.holdToConfirm !== false;

    if (dc === "priority") {
      const passOpt = options.find((o) => o && o.option_type === "pass_priority");
      if (!passOpt) return null;
      const otherCount = options.filter((o) => o && o.option_type !== "pass_priority").length;
      const nothingLeft = otherCount === 0;
      const isEndLike = isOwnTurn && stack.length === 0 && (step === "postcombat_main" || step === "end_turn");
      const baseVerb = nothingLeft
        ? (isEndLike ? "Nothing left to do — end turn" : "Nothing left to do — pass priority")
        : (isEndLike ? "Pass the turn" : "Pass priority");
      const critical = isCriticalPassWindow(pending, frame);
      return {
        kind: "pass_priority",
        optionId: String(passOpt.option_id),
        label: baseVerb,
        nothingLeft,
        critical,
        requireHold: Boolean(holdSetting && critical),
        disabled: false,
        hintText: holdSetting && critical
          ? "Critical window: hold to pass (or press Space)."
          : nothingLeft
            ? "No useful action is offered any more — clicking on passes priority."
            : `${otherCount} other options available on hand/battlefield.`
      };
    }

    if (dc === "mulligan") {
      const keepOpt = options.find((o) => /keep/i.test(String(o.label || "")));
      if (keepOpt && options.length === 2 && minSel === 1 && maxSel === 1) {
        return {
          kind: "option",
          optionId: String(keepOpt.option_id),
          label: "Keep opening hand",
          nothingLeft: false,
          critical: false,
          requireHold: false,
          disabled: false,
          hintText: "Keeps the current opening hand (or choose Mulligan on the right)."
        };
      }
    }

    if (dc === "declare_attacker") {
      return {
        kind: "confirm_selection",
        label: selected.length > 0 ? `Attack with ${selected.length} attacker${selected.length === 1 ? "" : "s"}` : "Do not attack (Continue)",
        nothingLeft: selected.length === 0,
        critical: false,
        requireHold: false,
        disabled: selected.length < minSel || (maxSel > 0 && selected.length > maxSel),
        hintText: "Choose attacking creatures/targets on the battlefield or confirm 0 attackers."
      };
    }

    if (dc === "declare_blocker") {
      return {
        kind: "confirm_selection",
        label: selected.length > 0 ? `Declare blockers (${selected.length})` : "Do not block (Continue)",
        nothingLeft: selected.length === 0,
        critical: false,
        requireHold: false,
        disabled: selected.length < minSel || (maxSel > 0 && selected.length > maxSel),
        hintText: "Click blockers and attackers, or confirm without a block."
      };
    }

    if ((dc === "trigger_order" || dc === "order") && !(minSel === 1 && maxSel === 1)) {
      return {
        kind: "confirm_order",
        label: "Confirm order",
        nothingLeft: false,
        critical: false,
        requireHold: false,
        disabled: false,
        hintText: "Sort the triggers on the right and confirm the order."
      };
    }

    const ctx = pending.context && typeof pending.context === "object" ? pending.context : {};
    const hasNumeric = Boolean(
      (Array.isArray(ctx.numeric_legs) && ctx.numeric_legs.length > 0) ||
      dc === "announce_x" ||
      dc === "x_value" ||
      dc === "amount" ||
      dc === "multi_amount" ||
      ctx.numeric_min !== undefined ||
      ctx.numeric_max !== undefined
    );
    if (hasNumeric) {
      return {
        kind: "focus_panel",
        label: "Enter the number on the right",
        nothingLeft: false,
        critical: false,
        requireHold: false,
        disabled: false,
        hintText: "Enter the number(s) in the decision panel on the right and confirm there."
      };
    }

    if (dc === "mana_payment") {
      return {
        kind: "info_only",
        label: "Choose a mana source or cancel",
        nothingLeft: false,
        critical: false,
        requireHold: false,
        disabled: true,
        hintText: "Choose a mana source on the battlefield, in the pool, or use the staging bar."
      };
    }

    if (minSel === 1 && maxSel === 1 && options.length === 1) {
      return {
        kind: "option",
        optionId: String(options[0].option_id),
        label: "Confirm the only option",
        nothingLeft: true,
        critical: false,
        requireHold: false,
        disabled: false,
        hintText: "Only this option is available."
      };
    }

    if (minSel === 0 || maxSel > 1) {
      return {
        kind: "confirm_selection",
        label: selected.length > 0 ? `Confirm selection (${selected.length})` : "Confirm selection",
        nothingLeft: false,
        critical: false,
        requireHold: false,
        disabled: selected.length < minSel || (maxSel > 0 && selected.length > maxSel),
        hintText: `Choose ${minSel}..${maxSel} options and confirm.`
      };
    }

    return {
      kind: "focus_panel",
      label: "Choose an option from the list/battlefield",
      nothingLeft: false,
      critical: false,
      requireHold: false,
      disabled: false,
      hintText: "Jumps to the open decision list."
    };
  }

  return {
    PHASES,
    RESPONSE_PROFILES,
    defaultHaltConfig,
    buildPhaseTimeline,
    buildWaitingInfo,
    evaluateResponseProfile,
    isCriticalPassWindow,
    shouldRequireHoldToConfirm,
    buildPrimaryAction
  };
})();
if (typeof globalThis !== "undefined") globalThis.StudioTurnBar = StudioTurnBar;
if (typeof module !== "undefined") module.exports = StudioTurnBar;
