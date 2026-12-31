"use strict";
// Spectator view of a recorded game. The page only shows what the rules engine published
// and what the pilots chose; it never works out a rule itself.

const PHASES = { beginning: "Beginning", precombat_main: "Main phase 1", combat: "Combat", postcombat_main: "Main phase 2", end: "End" };
const STEPS = { untap: "Untap", upkeep: "Upkeep", draw: "Draw step", precombat_main: "Main phase 1", begin_combat: "Beginning of combat", declare_attackers: "Declare attackers", declare_blockers: "Declare blockers", first_combat_damage: "First-strike damage", combat_damage: "Combat damage", end_combat: "End of combat", postcombat_main: "Main phase 2", end_turn: "End step", cleanup: "Cleanup" };
const CLASSES = { priority: "Priority", mana_payment: "Pay mana", choose_object: "Selection", choose_use: "Yes or no", target: "Choose target", declare_attacker: "Declare attackers", declare_blocker: "Declare blockers", mulligan: "Opening hand (mulligan)", choice: "Choice", trigger_order: "Order", announce_x: "Value for X", amount: "Amount", multi_amount: "Distribution", mode: "Mode", pile: "Pile choice", target_amount: "Target amount", replacement_effect: "Replacement effect", order: "Order" };
// Table sizes a rematch may start, as numbers of opponents. Two locks, as on the server:
// a game with a human seat follows launch.MAX_RELEASED_PLAY_SEATS, a game of AI seats only follows
// launch.MAX_RELEASED_SEATS (the SIMULATE lock, like the series dialog in paired.js), but on this page only
// up to launch.MAX_PARTIE_SEATS (six: the board ends there; seven and eight seats, E18 #1672, run as series
// only). A size above its lock is not started; the server refuses it too. Five and
// six seats are released (conditional Owner go of 2026-11-22, register E16); a guard test keeps both lists
// equal to the server locks.
const OPPONENT_COUNTS_PLAY = [1, 2, 3, 4, 5];
const OPPONENT_COUNTS_AI = [1, 2, 3, 4, 5];

const DEFAULT_AI_DELAY_MS = 250;
// Keep all 7 entries compatible with test_human_seat_play_1169.py (test_ai_tempo_default_250_and_zero_no_pause_server_and_ui).
// Speed control (#1662): exactly three steps, pause before visible AI steps. Fast-forward never changes it.
const SPEEDS = [[0, "No pause"], [250, "250 ms"], [1000, "1 s"]];

// MP-18 (#1943) broadcast ticker state: module-level on purpose (the state literal above is a
// pinned shape). tickerLethalNow is the per-seat lethal projection of the frame currently
// rendered; it is recomputed from the frame on every renderView pass, never accumulated.
let tickerLethalNow = [];
let tickerSlowOnLethal = false;
let tickerFlashTimer = 0;
let tickerFlashKey = null;

const POOL_COLORS = { white: "White", blue: "Blue", black: "Black", red: "Red", green: "Green", colorless: "Colorless" };
const OPTION_TYPES = { pass_priority: "Pass", play_land: "Play land", cast_spell: "Cast spell", activated_ability: "Activate ability", mana_ability: "Mana ability", special_action: "Special action", target: "Target", choose_object: "Choose object", attacker: "Attacker", blocker: "Blocker", mode: "Mode", choice: "Choice", mana_payment: "Mana", trigger_order: "Trigger", yes: "Yes", no: "No" };
const PRIORITY_GROUP_ORDER = ["play_land", "cast_spell", "activated_ability", "mana_ability", "special_action"];
function resolvePriorityOptionType(opt) {
  const ot = opt && opt.option_type ? String(opt.option_type) : "";
  const abilityType = opt && opt.metadata && opt.metadata.ability_type ? String(opt.metadata.ability_type).toLowerCase() : "";
  if ((!ot || ot === "activated_ability") && abilityType === "play_land") return "play_land";
  if ((!ot || ot === "activated_ability") && abilityType === "spell") return "cast_spell";
  return ot || "activated_ability";
}

const state = { cohortRecord: null, click: null, clickActive: false, menu: null, openZone: null, focusSeat: null, grudgeSeat: null, radarHighlight: null, games: [], gameId: null, header: null, result: null, running: false, interactive: false, humanSeats: [], pendingDecision: null, pendingDecisionId: null, selectedOptions: [], orderList: [], submitting: false, canConcede: false, concededSeats: [], eliminatedSeats: [], concedePendingDecision: false, conceding: false, handsRevealed: false, forcedPasses: null, autoPassAttempt: null, lastOwnPriority: null, stagedHand: null, autoPayPlan: null, autoPayAttempt: null, attackPlan: null, attackPlanAttempt: null, fanOpen: [], fanCollapsed: [], keepStageOnCancel: false, holdToConfirm: true, precommitArm: null, precommitMachine: null, pollFailures: 0, revision: null, snapshotStore: null, followGen: 0, foreground: 0, pollAbort: null, renderedKey: null, postgame: null, postgameGameId: null, postgameLoadingFor: null, postgameFailedFor: null, liveCommanders: null, liveCommandersGameId: null, prevLifeFrame: null, prevLifeIndex: -1, prevLifeGameId: null, seatLifeDeltas: {}, stackExpanded: false, ownCombat: StudioPlayP1a.emptyCombatLedger(), combatPreview: null, ff: { on: false, label: "", startTurn: null, stopOnOpponentStack: true }, drag: null, suppressNextClickUntil: 0, hoveredTarget: null, targetModeDismissedId: null, targetPointer: null, frames: [], index: 0, playing: false, timer: 0, facts: {}, noImage: new Set(), shownImage: new Set(), lines: [], logRuns: [], logQuery: "", eventFilter: "all", eventOpen: false, eventShown: 0, eventLifeStart: 0, eventCache: null, logPinned: false, seatKeys: [], recapTracker: null, recapCursor: 0, recapChips: [], poll: 0, appliedTable: null, director: { active: false, tempo: "1x", haltedAt: null, haltSeats: [], haltTurn: null } };

const $ = (id) => document.getElementById(id);
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") el.className = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key in el) el[key] = value;
    else el.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return el;
}
async function api(path, method = "GET", body, signal) {
  const options = { method, headers: { "X-Studio": "1" } };
  if (signal) options.signal = signal;
  if (body !== undefined) { options.headers["Content-Type"] = "application/json"; options.body = JSON.stringify(body); }
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = response.statusText;
    try { detail = (await response.json()).detail || detail; } catch (error) { /* keep status text */ }
    const failure = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    failure.status = response.status;
    throw failure;
  }
  return response.json();
}
let toastTimer = 0;
function toast(text, milliseconds = 3500) {
  const box = $("toast"); box.textContent = text; box.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { box.hidden = true; }, milliseconds);
}
// A table script that did not load is a real fault (the page lists them in partie.html before this file):
// the board still draws, but it says so out loud instead of silently dropping poison, commander damage or P/T.
const missingModuleNotes = new Set();
function noteMissingModule(file) {
  if (missingModuleNotes.has(file)) return;
  missingModuleNotes.add(file);
  if (typeof console !== "undefined") console.error(`table script did not load: ${file}`);
  toast(`A table script did not load (${[...missingModuleNotes].join(", ")}): poison, commander damage and power/toughness may be missing. Reload the page.`, 60000);
}
function formatPlayError(error) {
  const msg = error && error.message ? String(error.message) : String(error || "Unknown error");
  if (/Failed to fetch|NetworkError/i.test(msg)) return "Server not reachable.";
  if (typeof StudioUI !== "undefined" && StudioUI.englishError) return StudioUI.englishError(error);
  return msg;
}

// In a game with friends a seat carries the name of the person on it.
const seatName = (seat) => {
  if (seat === null || seat === undefined) return "?";
  const rows = typeof state !== "undefined" && state && state.header && Array.isArray(state.header.seats) ? state.header.seats : [];
  const row = rows.find((entry) => entry && entry.seat === seat);
  return row && typeof row.player_name === "string" && row.player_name ? row.player_name : `Seat ${seat + 1}`;
};
// The short tag of the log lines: the name where a person sits, S1, S2 … at an unnamed table.
const seatTag = (seat) => {
  const name = seatName(seat ?? 0);
  return /^Seat \d+$/.test(name) ? `S${(seat ?? 0) + 1}` : name.length > 10 ? `${name.slice(0, 9)}…` : name;
};
// The pill in the header says what the open game is, from the server's reading of the game log
// (`cohort`, `played_seats`, `table_size`; StudioCohort). Nothing is guessed here: with no record yet it claims
// nothing, and an unreadable origin is never worded as a simulation (#1662).
function renderCohortPill() {
  const pill = $("sim-pill");
  const view = StudioCohort.pill(state.cohortRecord);
  pill.className = view.cls;
  pill.title = view.title;
  pill.textContent = view.text;
}
function seatInfo(seat) { return ((state.header && state.header.seats) || []).find((entry) => entry.seat === seat) || {}; }
function seatLabel(seat) {
  const info = seatInfo(seat);
  return info.commanders && info.commanders.length ? info.commanders.join(" + ") : (info.deck_id || seatName(seat));
}
const { isPass, isMinor } = StudioReplay; // one definition, shared with replay.js
function isLand(name) { const fact = state.facts[name]; return Boolean(fact && fact.type_line && fact.type_line.split("//")[0].includes("Land")); }
function isLandCreature(name) {
  // MTR 4.7 row order (#1935): a permanent printed as both Land and Creature (Dryad Arbor) sits in
  // the creature row, not the land row. The check reads the same local card facts as isLand: the
  // frame publishes no live card types (#1933 audit Q6), so a land that is a creature only through
  // an animation effect (printed "Land") stays in the land row; that case is not decidable from
  // the published data and is not guessed here.
  const fact = state.facts[name];
  if (!fact || !fact.type_line) return false;
  const front = fact.type_line.split("//")[0];
  return front.includes("Land") && front.includes("Creature");
}
function isCreature(name, card) {
  const fact = state.facts[name];
  if (fact && fact.type_line) return fact.type_line.includes("Creature") || fact.type_line.includes("Vehicle");
  return Boolean(card && (card.power || card.toughness));
}

function localizeActionSuffix(text) {
  return String(text || "")
    .replace(/\bfrom command zone\b/gi, "from the command zone")
    .replace(/\bfrom graveyard\b/gi, "from the graveyard")
    .replace(/\bfrom exile\b/gi, "from exile")
    .replace(/\bfrom hand\b/gi, "from your hand")
    .replace(/\busing morph\b/gi, "as a morph")
    .replace(/\bwith kicker\b/gi, "with kicker")
    .replace(/\busing alternative cost\b/gi, "with alternative cost");
}
function localizeActionText(text) {
  if (!text) return "";
  // labels may carry the engine's reminder markup; the page shows text only
  let s = typeof StudioPrompts !== "undefined"
    ? StudioPrompts.stripHtmlAndNormalize(text)
    : text.replace(/<[^>]*>/g, " ").replace(/Full Game Seat (\d+)/g, "Seat $1").replace(/\s+/g, " ").trim();
  // at a table with friends every seat has a person's name
  if (typeof state !== "undefined" && state.header && state.header.private_seats) s = s.replace(/\bSeat (\d+)\b/g, (_seat, number) => seatName(Number(number) - 1));
  const pool = /^Spend (\w+) mana from pool$/.exec(s);
  if (pool) return `Spend mana from pool: ${POOL_COLORS[pool[1].toLowerCase()] || pool[1]}`;
  if (s.includes(" — ")) {
    const idx = s.indexOf(" — ");
    const sourceName = s.slice(0, idx);
    const tail = s.slice(idx + 3);
    if (tail.startsWith("Play ")) {
      const rest = tail.slice(5);
      return rest.toLowerCase() === sourceName.toLowerCase()
        ? `${sourceName} — Play land`
        : `${sourceName} — Play ${localizeActionSuffix(rest)}`;
    }
    if (tail.startsWith("Cast ")) {
      const rest = tail.slice(5);
      return rest.toLowerCase() === sourceName.toLowerCase()
        ? `${sourceName} — Cast spell`
        : `${sourceName} — Cast ${localizeActionSuffix(rest)}`;
    }
    if (tail.startsWith("Activate: ")) return `${sourceName} — Activate: ${tail.slice(10)}`;
    if (tail.startsWith("Activate ")) return `${sourceName} — Activate ${tail.slice(9)}`;
    if (tail.startsWith("Discard ")) return `${sourceName} — Discard: ${tail.slice(8)}`;
    return s;
  }
  if (typeof StudioPrompts !== "undefined") {
    const known = StudioPrompts.localizeOptionLabel(s);
    if (known !== s) return known;
  }
  if (s.startsWith("Play ")) s = "Play " + s.slice(5);
  else if (s.startsWith("Cast ")) s = "Cast " + s.slice(5);
  else if (s.startsWith("Activate: ")) s = "Activate: " + s.slice(10);
  else if (s.startsWith("Activate ")) s = "Activate " + s.slice(9);
  else if (s.startsWith("Discard ")) s = "Discard: " + s.slice(8);
  else if (s === "Pass priority") s = "Pass priority";
  else if (s === "Cancel mana payment") s = "Cancel payment";
  else if (s.startsWith("Do not attack with ")) s = `${s.slice(19)} does not attack`;
  if (s.includes(" attacks ")) {
    const [att, def] = s.split(" attacks ", 2);
    s = `${att} attacks ${def}`;
  } else if (s.includes(" blocks ")) {
    const [blk, att] = s.split(" blocks ", 2);
    s = `${blk} blocks ${att}`;
  }
  return s;
}

function answer(frame) {
  if (isPass(frame)) return "passes";
  const parts = [...frame.chosen];
  if (frame.numeric_choice !== undefined) parts.push(String(frame.numeric_choice));
  if (Array.isArray(frame.numeric_choices)) parts.push(frame.numeric_choices.join(", "));
  if (frame.decision_class === "mulligan") return parts[0] === "Take mulligan" ? "takes a mulligan" : "keeps the hand";
  if (frame.private_selection && !parts.length) return "chooses in secret (hidden until the game ends)";
  if (frame.decision_class === "declare_blocker" && !parts.length) return "does not block";
  if (frame.decision_class === "declare_attacker" && !parts.length) return "does not attack";
  if (frame.decision_class === "choose_use" && parts.length === 1) {
    const translatedPrompt = typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
      ? StudioPrompts.localizePrompt(frame.prompt, "choose_use")
      : (frame.prompt || "");
    const ans = parts[0] === "Yes" ? "Yes" : parts[0] === "No" ? "No" : parts[0];
    return translatedPrompt ? `${translatedPrompt} → ${ans}` : ans;
  }
  if (!parts.length) return "chooses nothing";
  const text = parts.map((part) => {
    const clean = part.includes(" — ") ? part.split(" — ").slice(1).join(" — ").replace("{this}", part.split(" — ")[0]) : part;
    return localizeActionText(clean);
  }).join("; ");
  return frame.decision_class === "priority" ? text : `${CLASSES[frame.decision_class] || frame.decision_class}: ${text}`;
}

// ---- board clicks (boardclick.js maps, the engine decides) -----------------------------------------
// A card or a player field is clickable only if the pending decision offers an option for it; a click
// sends exactly that option's id (one unique option), toggles it (several to choose from, the page
// confirms) or opens a menu of the offered options. Nothing here answers a decision by itself.
const SELECTING_KINDS = ["target", "attacker", "blocker", "trigger_order", "mana_payment"];
const SVG_NS = "http://www.w3.org/2000/svg";
function offeredOption(optionId) {
  const options = (state.pendingDecision && state.pendingDecision.legal_options) || [];
  return options.find((option) => String(option.option_id) === optionId) || null;
}
function clickEntry(objectId) { return state.clickActive && objectId ? (state.click.objects[objectId] || null) : null; }
function seatEntry(seat) { return state.clickActive ? (state.click.seats[String(seat)] || null) : null; }
// A decision whose options sit off the board (a library card, a number) lights nothing up and dims nothing.
function boardHasClickables(model) { return Object.keys(model.objects).length > 0 || Object.keys(model.seats).length > 0; }
function clickDimmed(objectId) { return state.clickActive && Boolean(objectId) && SELECTING_KINDS.includes(state.click.kind) && boardHasClickables(state.click) && !state.click.objects[objectId]; }
function clickAction(target) {
  if (!state.clickActive) return "none";
  return StudioBoardClick.resolve(state.pendingDecision, state.click, target).action;
}
function objectName(objectId) {
  const pilot = state.pendingDecision && state.pendingDecision.pilot_state;
  if (!pilot || !objectId) return null;
  const rows = [];
  for (const player of pilot.players || []) for (const zone of ["battlefield", "hand", "command", "graveyard", "exile"]) rows.push(...(player[zone] || []));
  rows.push(...(pilot.stack || []));
  const found = rows.find((row) => row && row.object_id === objectId);
  return found && !found.face_down && found.name ? found.name : null;
}
function entryPicked(entry) { return Boolean(entry) && entry.optionIds.some((id) => state.selectedOptions.includes(id)); }
function clickAria(name, entry) {
  const who = name === "(verdeckt)" ? "Face-down card" : name;
  const options = entry.optionIds.map(offeredOption).filter(Boolean);
  if (entry.role === "asked") return `${who}: the engine is asking about this creature now. Open the menu with ${options.length} options`;
  if (options.length !== 1) return `${who}: ${options.length} options, open menu`;
  const label = localizeActionText(options[0].label || options[0].option_id);
  if (state.click.mode === "staged") return `${who}: ${entryPicked(entry) ? "deselect" : "select"} (${label})`;
  return label;
}
function clickBadge(objectId, entry) {
  if (!entry) return null;
  const picked = entryPicked(entry);
  if (entry.role === "asked") {
    if (state.click.kind === "blocker") return state.selectedOptions.length ? "🛡️ blocks" : "🛡️ blocks?";
    return "⚔️ attacks?";
  }
  if (entry.role === "block-target" && picked) return "🛡️ blocked";
  if (entry.role === "defender") return "🎯 Attack target";
  if (entry.role === "target" && picked) return "🎯 chosen";
  if (entry.role === "source") return "⚡ Trigger";
  return null;
}
function focusClickKey(key) {
  if (!key) return;
  const el = document.querySelector(`[data-click-key="${key}"]`);
  if (el) el.focus();
}
// The board model belongs to one decision. While a poll is still loading, the pending decision can
// already be a newer one: then no board click, menu or confirmation may answer anything.
function boardDecision() {
  const pending = state.pendingDecision;
  return pending && state.click && state.click.decisionId === pending.decision_id ? pending : null;
}
// The option list (also for decisions with a number) toggles against the pending decision itself.
function toggleOption(optionId) {
  const pending = state.pendingDecision;
  if (!pending || !offeredOption(optionId)) return;
  // a changed selection disarms a pending misclick guard
  if (typeof clearPrecommitArm === "function") clearPrecommitArm(); else state.precommitArm = null;
  const maxSel = Number(pending.maximum_selections ?? 0);
  if (state.selectedOptions.includes(optionId)) state.selectedOptions = state.selectedOptions.filter((id) => id !== optionId);
  else if (maxSel <= 1) state.selectedOptions = [optionId];
  else if (state.selectedOptions.length < maxSel) state.selectedOptions = [...state.selectedOptions, optionId];
  else toast(`At most ${maxSel} selections possible.`);
  render();
}
// Takes over the decision a poll delivered. Another decision (or none) drops what was picked, opened
// or modelled for the old one at once, not only at the next render.
function adoptPendingDecision(nextDecision) {
  if (!nextDecision || !state.pendingDecision || nextDecision.decision_id !== state.pendingDecision.decision_id) {
    closeBoardMenu(false);
    if (typeof cancelActiveDrag === "function") cancelActiveDrag(false);
    state.selectedOptions = [];
    if (typeof clearPrecommitArm === "function") clearPrecommitArm(); else state.precommitArm = null;
    state.click = null;
    state.clickActive = false;
    // a group fan belongs to one decision (#1938): it collapses back when the decision moves on
    state.fanOpen = [];
    state.fanCollapsed = [];
    state.hoveredTarget = null;
    state.targetModeDismissedId = null;
    state.targetPointer = null;
  }
  state.pendingDecision = nextDecision;
  if (!nextDecision) {
    state.autoPayPlan = null;
    if (!state.keepStageOnCancel) state.stagedHand = null;
    return;
  }
  const ps = nextDecision.pilot_state || {};
  // Bold-UX C4 (#2031): freeze the newest live commander state for the match report.
  // commanderRows folds pilot_state.commander_status into the frame.commanders shape;
  // the recorded frames never carry that field, so without this freeze a game watched
  // live would still show "not recorded" commander columns once it ends. A decision
  // without a commander status keeps the previous freeze (it is the freshest the
  // client legitimately saw).
  const frozenCommanders = typeof commanderRows === "function" ? commanderRows(ps) : null;
  if (frozenCommanders) {
    state.liveCommanders = frozenCommanders;
    state.liveCommandersGameId = state.gameId;
  }
  if (nextDecision.decision_class === "priority" && state.humanSeats.includes(nextDecision.seat)) {
    state.lastOwnPriority = {
      seat: nextDecision.seat,
      decision_id: nextDecision.decision_id,
      turn: ps.turn_number ?? null,
      step: ps.step ?? null,
      stackCount: Array.isArray(ps.stack) ? ps.stack.length : 0,
      legal_options: Array.isArray(nextDecision.legal_options) ? nextDecision.legal_options : []
    };
  }
  if (nextDecision.decision_class === "mana_payment") {
    return;
  }
  state.autoPayPlan = null;
  if (nextDecision.decision_class === "priority" && state.keepStageOnCancel && state.stagedHand) {
    state.keepStageOnCancel = false;
    return;
  }
  if (nextDecision.decision_class === "priority" && !state.keepStageOnCancel) {
    state.stagedHand = null;
  }
}
function toggleBoardOption(optionId) {
  if (boardDecision()) toggleOption(optionId);
}
function menuOptionsForIds(optionIds) {
  const seen = new Set();
  const options = [];
  for (const rawId of Array.isArray(optionIds) ? optionIds : []) {
    const id = String(rawId);
    if (seen.has(id)) continue;
    const opt = offeredOption(id);
    if (!opt) continue;
    seen.add(id);
    options.push({ optionId: String(opt.option_id), label: opt.label || String(opt.option_id) });
  }
  return options;
}
function sendBoardOption(optionId) {
  const pending = boardDecision();
  if (!pending || state.submitting) return;
  if (!offeredOption(optionId)) { toast("The engine does not offer this option right now."); return; }
  closeBoardMenu(false);
  $("modal").hidden = true;
  // the id of the decision the click was made on: the server refuses an answer to an outdated one
  submitHumanChoice({ decision_id: state.click.decisionId, selected_option_ids: [optionId], ordering: [] });
}
function confirmSelection() {
  const pending = boardDecision();
  if (!pending || state.submitting) return;
  if (!state.selectedOptions.every((id) => offeredOption(id))) { toast("The engine does not offer this selection right now."); return; }
  submitHumanChoice({ decision_id: state.click.decisionId, selected_option_ids: [...state.selectedOptions], ordering: [] });
}
function dispatchBoardTarget(target, anchor) {
  const pending = boardDecision();
  if (!state.clickActive || !pending || state.submitting) return;
  const result = StudioBoardClick.resolve(pending, state.click, target);
  const key = anchor && anchor.dataset ? anchor.dataset.clickKey : null;
  if (result.action === "send") sendBoardOption(result.optionId);
  else if (result.action === "toggle") { closeBoardMenu(false); toggleBoardOption(result.optionId); focusClickKey(key); }
  else if (result.action === "menu") openBoardMenu(anchor, result, key, target.type === "seat" ? seatName(target.seat) : (objectName(target.id) || "Card"));
  else toast("The engine offers no action for this right now.");
}
function boardClick(target, anchor) {
  if (Date.now() < state.suppressNextClickUntil || !boardDecision()) return;
  dispatchBoardTarget(target, anchor);
}
function openBoardMenu(anchor, result, key, title, onPick) {
  const box = $("board-menu");
  box.textContent = "";
  box.setAttribute("aria-label", `Options for ${title}`);
  box.append(h("div", { class: "board-menu-title" }, title));
  for (const option of result.options) {
    const picked = result.mode === "staged" && state.selectedOptions.includes(option.optionId);
    box.append(h("button", {
      type: "button",
      role: "menuitem",
      class: `board-menu-item${picked ? " picked" : ""}`,
      onclick: () => {
        closeBoardMenu(false);
        if (typeof onPick === "function") onPick(option.optionId);
        else if (result.mode === "immediate") sendBoardOption(option.optionId);
        else { toggleBoardOption(option.optionId); focusClickKey(key); }
      }
    }, ...(typeof StudioPrompts !== "undefined"
      ? StudioPrompts.renderRichGameText(h, `${picked ? "✓ " : ""}${localizeActionText(option.label)}`)
      : [`${picked ? "✓ " : ""}${localizeActionText(option.label)}`])));
  }
  state.menu = { key };
  box.hidden = false;
  const rect = anchor && anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: 40, right: 40, top: 40, bottom: 40 };
  const width = box.offsetWidth;
  const height = box.offsetHeight;
  const below = rect.bottom + 6;
  box.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - width - 8))}px`;
  box.style.top = `${Math.max(8, below + height > window.innerHeight - 8 ? rect.top - height - 6 : below)}px`;
  const first = box.querySelector("button");
  if (first) first.focus();
}
function closeBoardMenu(restoreFocus) {
  const box = $("board-menu");
  if (!box || box.hidden) return false;
  const key = state.menu && state.menu.key;
  box.hidden = true;
  box.textContent = "";
  state.menu = null;
  if (restoreFocus) focusClickKey(key);
  return true;
}
function isAtLiveTail() {
  return Boolean(state.interactive && state.running && state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1));
}
function currentFrameObj() {
  const atLiveTail = isAtLiveTail();
  return atLiveTail ? pilotStateToFrame(state.pendingDecision) : shownFrame();
}
// While another person decides, the newest step is the table as it lies now (`table_now`): the log
// gets that step only with the answer. An earlier step stays the recorded one.
function shownFrame() {
  const now = state.tableNow;
  return now && state.running && !state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1)
    ? now : state.frames[state.index];
}
function currentTargetMode() {
  if (!isAtLiveTail() || state.ff.on || state.submitting || typeof StudioDragTargetUX === "undefined") return { active: false, paused: false };
  return StudioDragTargetUX.resolveTargetMode(state.pendingDecision, state.click, currentFrameObj(), state.targetModeDismissedId);
}
function centerOfEl(el) {
  if (!el || typeof el.getBoundingClientRect !== "function") return null;
  const r = el.getBoundingClientRect();
  if (!r || (r.width === 0 && r.height === 0)) return null;
  return { x: r.left + r.width / 2, y: r.top + r.height / 2, rect: r };
}
// A permanent is on the board either as its own tile (data-object-id) or as a member of a group
// tile (#1938): the group tile names its members in data-member-ids and, when the decision
// addresses exactly one of them without a choice, that copy in data-primary-id. Anchors (arrows,
// click feedback) fall back to the group tile that lists the id; a pointer hit on a group tile
// resolves to its primary copy only. When the decision offers several copies of a group and names
// none, a drop or hover on the group tile resolves to nothing (fail-closed: the human opens the
// fan and aims at a single copy).
function objectElementFor(id) {
  if (!id) return null;
  const own = document.querySelector(`[data-object-id="${id}"]`);
  if (own) return own;
  for (const el of document.querySelectorAll("[data-member-ids]")) {
    if (el.dataset.memberIds.split(",").includes(id)) return el;
  }
  return null;
}
function boardObjectIdOf(node) {
  if (!node || !node.closest) return null;
  const own = node.closest("[data-object-id]");
  if (own && own.dataset && own.dataset.objectId) return own.dataset.objectId;
  const group = node.closest("[data-primary-id]");
  return group && group.dataset && group.dataset.primaryId ? group.dataset.primaryId : null;
}
function elementForBoardTarget(target) {
  if (!target) return null;
  if (target.type === "object" && target.id) return objectElementFor(target.id);
  if (target.type === "seat" && target.seat !== undefined && target.seat !== null) return document.querySelector(`.seat[data-seat="${target.seat}"]`);
  return null;
}
function overflowingSeatWellOf(el) {
  return typeof StudioTableLayout !== "undefined" && StudioTableLayout.overflowingWellFor
    ? StudioTableLayout.overflowingWellFor(el)
    : null;
}
function visibleCenterOfEl(el) {
  const c = centerOfEl(el);
  if (!c) return null;
  const r = c.rect;
  const sideEl = el.closest ? el.closest("#side") : null;
  const tblEl = el.closest ? el.closest("#table") : null;
  const well = overflowingSeatWellOf(el);
  const railBody = el.closest ? el.closest("#side-body") : null;
  const boundsEl = well || (railBody && railBody.clientHeight > 0 ? railBody : sideEl) || tblEl;
  if (boundsEl && typeof boundsEl.getBoundingClientRect === "function") {
    const br = boundsEl.getBoundingClientRect();
    if (well ? c.y < br.top || c.y > br.bottom : r.bottom < br.top + 4 || r.top > br.bottom - 4) return null;
  }
  if (c.y < 0 || c.y > window.innerHeight || c.x < 0 || c.x > window.innerWidth) return null;
  return c;
}
function cardLinkCenter(el) {
  // Above/below a local fold the object still exists, but an arrow into another seat
  // would misleadingly suggest the clipped object is displayed there.
  return overflowingSeatWellOf(el) ? visibleCenterOfEl(el) : centerOfEl(el);
}
function resolveTargetSourceAnchor(anchor) {
  if (anchor && anchor.type === "object" && anchor.id) {
    const onBoard = objectElementFor(anchor.id) || document.querySelector(`[data-stack-object-id="${anchor.id}"]`);
    const c = visibleCenterOfEl(onBoard);
    if (c) return c;
  }
  if (anchor && (anchor.type === "stack_top" || anchor.type === "object")) {
    const topStackEl = document.querySelector('#stack [data-stack-order="1"]');
    const c = visibleCenterOfEl(topStackEl);
    if (c) return c;
  }
  return centerOfEl($("target-mode-pill")) || centerOfEl($("board-bar")) || centerOfEl($("human-decision")) || { x: Math.round(window.innerWidth / 2), y: 80 };
}
function ensureArrowMarkers(svg) {
  const defs = document.createElementNS(SVG_NS, "defs");
  const colors = { target: "var(--accent)", attack: "var(--bad)", block: "var(--good)", spell: "var(--warn)", land: "var(--warn)", action: "var(--warn)", grudge: "var(--warn)" };
  for (const [kind, color] of Object.entries(colors)) {
    const marker = document.createElementNS(SVG_NS, "marker");
    marker.setAttribute("id", `arrow-head-${kind}`);
    marker.setAttribute("viewBox", "0 0 10 10");
    marker.setAttribute("refX", "8");
    marker.setAttribute("refY", "5");
    marker.setAttribute("markerWidth", "5.5");
    marker.setAttribute("markerHeight", "5.5");
    marker.setAttribute("orient", "auto-start-reverse");
    const tri = document.createElementNS(SVG_NS, "path");
    tri.setAttribute("d", "M 0 1.2 L 9 5 L 0 8.8 z");
    tri.setAttribute("fill", color);
    marker.append(tri);
    defs.append(marker);
  }
  svg.append(defs);
}
function appendCurvedArrow(svg, x1, y1, x2, y2, kind = "target", preview = false) {
  const geom = typeof StudioDragTargetUX !== "undefined" && StudioDragTargetUX.computeCurvedArrowPath
    ? StudioDragTargetUX.computeCurvedArrowPath(x1, y1, x2, y2)
    : { d: `M ${Math.round(x1)} ${Math.round(y1)} L ${Math.round(x2)} ${Math.round(y2)}` };
  const dot = document.createElementNS(SVG_NS, "circle");
  dot.setAttribute("class", `board-arrow-origin ${kind}`);
  dot.setAttribute("cx", String(Math.round(x1)));
  dot.setAttribute("cy", String(Math.round(y1)));
  dot.setAttribute("r", "5");
  svg.append(dot);
  const path = document.createElementNS(SVG_NS, "path");
  path.setAttribute("class", `board-arrow ${kind}${preview ? " preview" : ""}`);
  path.setAttribute("d", geom.d);
  path.setAttribute("marker-end", `url(#arrow-head-${kind})`);
  svg.append(path);
}
function syncHoverHighlights() {
  for (const node of document.querySelectorAll(".drop-target-hover, .target-aimed, .attack-hover")) {
    node.classList.remove("drop-target-hover", "target-aimed", "attack-hover");
  }
  if (!state.hoveredTarget) return;
  const el = elementForBoardTarget(state.hoveredTarget);
  if (!el) return;
  if (state.drag) {
    el.classList.add("drop-target-hover");
    if (state.drag.kind === "attacker") el.classList.add("attack-hover");
  } else {
    el.classList.add("target-aimed");
  }
}
function hitTestDragTarget(clientX, clientY, dragCfg) {
  const stack = typeof document.elementsFromPoint === "function" ? document.elementsFromPoint(clientX, clientY) : [];
  const overHand = stack.some((el) => el && el.closest && el.closest("#hand-dock"));
  const tableEl = $("table");
  const overTableRect = (() => {
    if (!tableEl || typeof tableEl.getBoundingClientRect !== "function") return false;
    const r = tableEl.getBoundingClientRect();
    return clientX >= r.left && clientX <= r.right && clientY >= r.top && clientY <= r.bottom;
  })();
  const overBoard = !overHand && (stack.some((el) => el && el.closest && (el.closest("#table") || el.closest(".seat"))) || overTableRect);
  let target = null;
  for (const node of stack) {
    const hitId = boardObjectIdOf(node);
    if (hitId) {
      const cand = { type: "object", id: hitId };
      if (StudioDragTargetUX.isLegalDropTarget(dragCfg, cand, state.click)) {
        target = cand;
        break;
      }
    }
    const seatEl = node && node.closest ? node.closest(".seat[data-seat]") : null;
    if (seatEl && seatEl.dataset && seatEl.dataset.seat !== undefined) {
      const cand = { type: "seat", seat: Number(seatEl.dataset.seat) };
      if (StudioDragTargetUX.isLegalDropTarget(dragCfg, cand, state.click)) {
        target = cand;
        break;
      }
    }
  }
  return { overBoard, target };
}
function cancelActiveDrag(notifyUser) {
  if (state.drag && typeof state.drag.cleanup === "function") state.drag.cleanup();
  const hadDrag = Boolean(state.drag);
  state.drag = null;
  state.hoveredTarget = null;
  if (hadDrag && notifyUser) {
    state.suppressNextClickUntil = Date.now() + 400;
    const armClickSuppressOnRelease = () => {
      state.suppressNextClickUntil = Date.now() + 250;
      document.removeEventListener("pointerup", armClickSuppressOnRelease, true);
      document.removeEventListener("pointercancel", armClickSuppressOnRelease, true);
      document.removeEventListener("pointerdown", clearSuppress, true);
    };
    const clearSuppress = () => {
      state.suppressNextClickUntil = 0;
      document.removeEventListener("pointerup", armClickSuppressOnRelease, true);
      document.removeEventListener("pointercancel", armClickSuppressOnRelease, true);
      document.removeEventListener("pointerdown", clearSuppress, true);
    };
    document.addEventListener("pointerup", armClickSuppressOnRelease, true);
    document.addEventListener("pointercancel", armClickSuppressOnRelease, true);
    document.addEventListener("pointerdown", clearSuppress, true);
  }
  const ghost = $("drag-ghost");
  if (ghost) {
    ghost.hidden = true;
    ghost.textContent = "";
  }
  if ($("table")) $("table").classList.remove("drop-zone-active");
  for (const el of document.querySelectorAll(".dragging-source")) el.classList.remove("dragging-source");
  syncHoverHighlights();
  drawBlockLinks();
  if (hadDrag && typeof refreshCombatPreviewLive === "function") refreshCombatPreviewLive();
  if (notifyUser && hadDrag) toast("Drag cancelled — no action triggered.", 1800);
  return hadDrag;
}
function bindPointerDrag(el, configFn) {
  if (!el || typeof el.addEventListener !== "function" || typeof StudioDragTargetUX === "undefined") return;
  el.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || event.shiftKey || state.drag) return;
    if (event.target && event.target.closest && event.target.closest(".hand-zoom-btn, .seat-focus-btn")) return;
    const cfg = configFn();
    if (!cfg || !cfg.draggable) return;
    const startX = event.clientX;
    const startY = event.clientY;
    let started = false;
    const cleanup = () => {
      document.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerup", onUp);
      document.removeEventListener("pointercancel", onCancel);
    };
    const updatePosition = (cx, cy) => {
      if (!state.drag) return;
      state.drag.clientX = cx;
      state.drag.clientY = cy;
      const ghost = $("drag-ghost");
      if (ghost && !ghost.hidden) {
        ghost.style.left = `${Math.max(8, Math.min(cx + 14, window.innerWidth - 220))}px`;
        ghost.style.top = `${Math.max(8, Math.min(cy + 14, window.innerHeight - 90))}px`;
      }
      const hit = hitTestDragTarget(cx, cy, cfg);
      state.drag.overBoard = hit.overBoard;
      const prevTarget = state.hoveredTarget;
      state.hoveredTarget = hit.target;
      syncHoverHighlights();
      drawBlockLinks();
      if (JSON.stringify(prevTarget) !== JSON.stringify(hit.target) && (cfg.kind === "attacker" || cfg.kind === "blocker") && typeof refreshCombatPreviewLive === "function") {
        refreshCombatPreviewLive();
      }
    };
    const onMove = (moveEv) => {
      if (!started) {
        const dist = Math.hypot(moveEv.clientX - startX, moveEv.clientY - startY);
        if (dist < StudioDragTargetUX.DRAG_THRESHOLD_PX) return;
        started = true;
        closeBoardMenu(false);
        if ($("preview")) $("preview").hidden = true;
        state.drag = Object.assign({}, cfg, { sourceEl: el, clientX: moveEv.clientX, clientY: moveEv.clientY, overBoard: false, cleanup });
        el.classList.add("dragging-source");
        if (cfg.dropMode === "board" && $("table")) $("table").classList.add("drop-zone-active");
        const ghost = $("drag-ghost");
        if (ghost) {
          ghost.textContent = "";
          ghost.append(h("div", { class: "drag-ghost-title" }, cfg.name), h("div", { class: "drag-ghost-hint" }, cfg.dropHint));
          ghost.hidden = false;
        }
      }
      updatePosition(moveEv.clientX, moveEv.clientY);
    };
    const onCancel = () => {
      cleanup();
      if (started) cancelActiveDrag(false);
    };
    const onUp = (upEv) => {
      cleanup();
      if (!started || !state.drag) return;
      updatePosition(upEv.clientX, upEv.clientY);
      const dragSnapshot = state.drag;
      const hit = hitTestDragTarget(upEv.clientX, upEv.clientY, dragSnapshot);
      const dropTarget = hit.target;
      const dropAnchor = elementForBoardTarget(dropTarget);
      state.suppressNextClickUntil = Date.now() + 300;
      cancelActiveDrag(false);
      if (dragSnapshot.dropMode === "board") {
        if (!hit.overBoard) {
          toast("Released outside the play area — no action taken.", 1800);
          return;
        }
        if (dragSnapshot.kind === "hand") {
          const info = dragSnapshot.info;
          const offered = info && (
            (Array.isArray(info.optionIds) && info.optionIds.some((id) => Boolean(offeredOption(id)))) ||
            (dragSnapshot.primaryOptionId && Boolean(offeredOption(dragSnapshot.primaryOptionId)))
          );
          if (!offered) {
            toast("This action is no longer available in the current decision.");
            return;
          }
          const singleOption = !Array.isArray(info.optionIds) || info.optionIds.length <= 1;
          if (dragSnapshot.actionKind === "cast_spell" && singleOption && state.stagedHand && state.stagedHand.objectId === dragSnapshot.objectId) {
            startStagedCast(info, true);
          } else {
            onHandCardActivate(info, isAtLiveTail(), dragSnapshot.sourceEl);
          }
          return;
        }
        if (dragSnapshot.kind === "permanent_action") {
          const pending = boardDecision();
          if (pending && state.clickActive) {
            dispatchBoardTarget({ type: "object", id: dragSnapshot.objectId }, dragSnapshot.sourceEl);
          }
          return;
        }
      } else if (dragSnapshot.dropMode === "targets") {
        if (dropTarget && StudioDragTargetUX.isLegalDropTarget(dragSnapshot, dropTarget, state.click)) {
          dispatchBoardTarget(dropTarget, dropAnchor || dragSnapshot.sourceEl);
        } else {
          toast("No valid target under the pointer — no action triggered.", 1800);
        }
      }
    };
    document.addEventListener("pointermove", onMove);
    document.addEventListener("pointerup", onUp);
    document.addEventListener("pointercancel", onCancel);
  });
}
function dismissTargetMode() {
  const tm = currentTargetMode();
  if (!tm.active || !state.pendingDecision) return false;
  state.targetModeDismissedId = String(state.pendingDecision.decision_id);
  state.hoveredTarget = null;
  state.targetPointer = null;
  syncHoverHighlights();
  render();
  toast("Target mode hidden (the spell stays selected).", 2200);
  return true;
}
// Lines and curved targeting/combat arrows (#1821).
function drawBlockLinks() {
  const svg = $("board-links");
  if (!svg) return;
  svg.textContent = "";
  const tm = currentTargetMode();
  const hasBlockerLines = Boolean(state.clickActive && state.click && state.click.kind === "blocker" && state.click.asked && state.selectedOptions && state.selectedOptions.length);
  if (!hasBlockerLines && !state.drag && !tm.active) return;
  if (typeof document.createElementNS !== "function") return;
  ensureArrowMarkers(svg);
  if (hasBlockerLines) {
    const from = objectElementFor(state.click.asked);
    if (from) {
      const a = cardLinkCenter(from);
      for (const optionId of state.selectedOptions) {
        const b = cardLinkCenter(objectElementFor(optionId));
        if (a && b) appendCurvedArrow(svg, a.x, a.y, b.x, b.y, "block", false);
      }
    }
  }
  if (state.drag) {
    const srcCoords = centerOfEl(state.drag.sourceEl) || { x: state.drag.clientX, y: state.drag.clientY };
    const tgtCoords = state.hoveredTarget ? cardLinkCenter(elementForBoardTarget(state.hoveredTarget)) : null;
    const tx = tgtCoords ? tgtCoords.x : state.drag.clientX;
    const ty = tgtCoords ? tgtCoords.y : state.drag.clientY;
    appendCurvedArrow(svg, srcCoords.x, srcCoords.y, tx, ty, state.drag.arrowKind || "target", !tgtCoords);
  }
  if (tm.active && state.click) {
    const src = resolveTargetSourceAnchor(tm.sourceAnchor);
    for (const optId of state.selectedOptions) {
      const entryObj = Object.entries(state.click.objects || {}).find(([, v]) => v && v.optionIds && v.optionIds.includes(optId));
      const entrySeat = !entryObj ? Object.entries(state.click.seats || {}).find(([, v]) => v && v.optionIds && v.optionIds.includes(optId)) : null;
      const targetEl = entryObj ? elementForBoardTarget({ type: "object", id: entryObj[0] }) : (entrySeat ? elementForBoardTarget({ type: "seat", seat: Number(entrySeat[0]) }) : null);
      const tc = cardLinkCenter(targetEl);
      if (tc) appendCurvedArrow(svg, src.x, src.y, tc.x, tc.y, "target", false);
    }
    if (!state.drag) {
      const hoverCoords = state.hoveredTarget ? cardLinkCenter(elementForBoardTarget(state.hoveredTarget)) : null;
      if (hoverCoords) {
        appendCurvedArrow(svg, src.x, src.y, hoverCoords.x, hoverCoords.y, "target", true);
      } else if (state.targetPointer) {
        appendCurvedArrow(svg, src.x, src.y, state.targetPointer.x, state.targetPointer.y, "target", true);
      }
    }
  }
}
// MP-25 (#1950): the grudge web of the toggled seat on its own overlay — at most
// the GRUDGE_ARC_LIMIT strongest directed conflict arcs with fact labels, drawn
// from the seat panels' DOM anchors. Zero prompt overlay: while the human
// decision prompt is open at the live tail, the overlay stays empty.
function drawGrudgeLinks() {
  const svg = $("grudge-links");
  if (!svg) return;
  svg.textContent = "";
  if (!Number.isInteger(state.grudgeSeat)) return;
  if (typeof document.createElementNS !== "function") return;
  const promptOpen = Boolean(state.interactive && state.running && state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1));
  if (promptOpen) return;
  if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.buildGrudgeWeb || !StudioBoardUX.grudgeArcsForSeat) return;
  const frame = currentFrameObj();
  if (!frame) return;
  const web = StudioBoardUX.buildGrudgeWeb(frame, seatName);
  if (!web) return;
  const arcs = StudioBoardUX.grudgeArcsForSeat(web, state.grudgeSeat);
  if (!arcs.length) return;
  ensureArrowMarkers(svg);
  for (const arc of arcs) {
    const fromC = visibleCenterOfEl(elementForBoardTarget({ type: "seat", seat: arc.from }));
    const toC = visibleCenterOfEl(elementForBoardTarget({ type: "seat", seat: arc.to }));
    if (!fromC || !toC) continue;
    appendCurvedArrow(svg, fromC.x, fromC.y, toC.x, toC.y, "grudge", false);
    const geom = typeof StudioDragTargetUX !== "undefined" && StudioDragTargetUX.computeCurvedArrowPath
      ? StudioDragTargetUX.computeCurvedArrowPath(fromC.x, fromC.y, toC.x, toC.y)
      : null;
    if (!geom) continue;
    // Midpoint of the quadratic curve at t = 0.5: 0.25*P0 + 0.5*C + 0.25*P2.
    const label = document.createElementNS(SVG_NS, "text");
    label.setAttribute("class", "grudge-arc-label");
    label.setAttribute("x", String(Math.round(0.25 * fromC.x + 0.5 * geom.cx + 0.25 * toC.x)));
    label.setAttribute("y", String(Math.round(0.25 * fromC.y + 0.5 * geom.cy + 0.25 * toC.y)));
    label.textContent = arc.label;
    svg.append(label);
  }
}
const BAR_HINTS = {
  priority: "Click a highlighted card (hand or battlefield) or pass priority.",
  mana_payment: "Click a highlighted mana source.",
  target: "Click a highlighted target (card, player area, graveyard or exile).",
  attacker: "Click an attack target or the highlighted creature for the menu.",
  blocker: "Click the attackers that should be blocked, and confirm.",
  trigger_order: "The source of the trigger is highlighted; set the order in the list."
};
function renderBoardBar(pending, model) {
  const bar = $("board-bar");
  if (!bar) return;
  bar.textContent = "";
  if (!pending || !model || model.kind === "none") { bar.hidden = true; return; }
  const minSel = Number(pending.minimum_selections ?? 0);
  const maxSel = Number(pending.maximum_selections ?? 0);
  const askedName = model.asked ? objectName(model.asked) : null;
  const lead = askedName && (model.kind === "attacker" || model.kind === "blocker")
    ? `${CLASSES[pending.decision_class] || ""}: ${askedName}`
    : (CLASSES[pending.decision_class] || pending.decision_class);
  const hint = boardHasClickables(model) ? (BAR_HINTS[model.kind] || "") : "The options of this decision are not on the battlefield (for example in the library): choose in the list.";
  bar.append(h("b", { class: "board-bar-title" }, lead), h("span", { class: "board-bar-hint" }, hint));
  const tm = typeof StudioDragTargetUX !== "undefined"
    ? StudioDragTargetUX.resolveTargetMode(pending, model, currentFrameObj(), state.targetModeDismissedId)
    : { active: false, paused: false };
  if (tm.active) {
    bar.append(
      h("span", { class: "target-mode-pill", id: "target-mode-pill" }, `🎯 Target mode active${tm.sourceName ? `: ${tm.sourceName}` : ""}`),
      h("button", { type: "button", class: "small", id: "target-mode-toggle", onclick: () => dismissTargetMode() }, "Hide", h("span", { class: "key-hint" }, " (Esc)"))
    );
  } else if (tm.paused) {
    bar.append(
      h("button", {
        type: "button",
        class: "small",
        id: "target-mode-toggle",
        onclick: () => { state.targetModeDismissedId = null; render(); }
      }, "🎯 Show target mode")
    );
  }
  if (state.attackPlan) {
    const plan = state.attackPlan;
    bar.append(
      h("span", { class: "attack-plan-pill", role: "status" }, `⚔️ Attack plan: ${plan.total} × ${plan.name} → ${plan.defenderLabel} — ${plan.remaining} to declare`),
      h("button", { type: "button", class: "small", onclick: () => { state.attackPlan = null; render(); } }, "Cancel plan")
    );
  }
  if (model.mode === "staged") bar.append(h("span", { class: "board-bar-count" }, `${state.selectedOptions.length} of ${maxSel} chosen (at least ${minSel})`));
  for (const optionId of model.loose) {
    const option = offeredOption(optionId);
    if (!option) continue;
    const passPriorityOpt = option.option_type === "pass_priority";
    // In staged mode a loose option only toggles the selection — the commit is the separate
    // confirm button, which is never hold-guarded; the hold protects the immediate pass only.
    const needsHold = Boolean(
      passPriorityOpt &&
      model.mode !== "staged" &&
      typeof StudioTurnBar !== "undefined" &&
      StudioTurnBar.shouldRequireHoldToConfirm &&
      StudioTurnBar.shouldRequireHoldToConfirm(pending, null, { holdToConfirm: state.holdToConfirm })
    );
    const activateLoose = () => {
      if (!boardDecision()) return;
      if (model.mode === "staged") toggleBoardOption(optionId);
      else sendBoardOption(optionId);
    };
    const btn = h("button", {
      type: "button",
      class: `${passPriorityOpt ? "primary" : ""}${needsHold ? " hold-confirm-btn" : ""}`.trim(),
      disabled: state.submitting,
      onclick: needsHold && typeof bindHoldToConfirmButton === "function" ? null : activateLoose,
    }, ...(typeof StudioPrompts !== "undefined"
      ? StudioPrompts.renderRichGameText(h, localizeActionText(option.label || optionId))
      : [localizeActionText(option.label || optionId)]));
    if (needsHold && typeof bindHoldToConfirmButton === "function") {
      bindHoldToConfirmButton(btn, true, activateLoose);
    }
    bar.append(btn);
  }
  if (model.mode === "staged") {
    const count = state.selectedOptions.length;
    const label = count === 0 && minSel === 0 ? (model.kind === "blocker" ? "Do not block" : "Confirm (0 chosen)") : "Confirm selection";
    bar.append(h("button", { type: "button", class: "primary", disabled: state.submitting || count < minSel || count > maxSel, onclick: confirmSelection }, label));
  } else if (model.mode === "immediate" && minSel === 0) {
    const skipLabel = model.kind === "blocker" ? "Do not block" : model.kind === "attacker" ? "Do not attack" : "Skip (choose 0)";
    bar.append(h("button", {
      type: "button",
      class: "primary",
      disabled: state.submitting,
      onclick: () => {
        if (!boardDecision() || state.submitting) return;
        submitHumanChoice({ decision_id: state.click.decisionId, selected_option_ids: [], ordering: [] });
      }
    }, skipLabel));
  }
  bar.hidden = false;
}

// ---- cards ---------------------------------------------------------------------------------
function cardFace(name, art = false) {
  if (name === "(verdeckt)") return h("div", { class: "nocard facedown-back" }, "Face down");
  if (state.noImage.has(name)) return h("div", { class: "nocard" }, name);
  return namedImage(name, name, art);
}
// The card picture, with the name in its place until it is here: a slow picture never leaves an
// empty card. A picture this page has shown before is used at once, so a redraw does not flicker.
// ``art``: only the illustration, for the tiles on the battlefield.
function namedImage(name, label, art = false) {
  const key = art ? `art:${name}` : name;
  const img = h("img", { alt: label, draggable: false, referrerpolicy: "no-referrer", src: `/img-name?name=${encodeURIComponent(name)}${art ? "&art=true" : ""}` });
  if (state.shownImage.has(key)) {
    img.addEventListener("error", () => { state.noImage.add(name); img.replaceWith(h("div", { class: "nocard" }, label)); });
    return img;
  }
  const text = h("div", { class: "nocard" }, label);
  img.addEventListener("load", () => { state.shownImage.add(key); text.replaceWith(img); });
  img.addEventListener("error", () => { state.noImage.add(name); });
  return text;
}
function fillCardMetaNodes(container, name, meta, compact) {
  container.textContent = "";
  const fact = state.facts[name] || null;
  const costText = fact && typeof fact.mana_cost === "string" ? fact.mana_cost : "";
  const costNodes = costText && typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, costText)
    : (costText ? [costText] : []);
  const titleCls = compact ? "card-preview-title" : "card-zoom-header";
  container.append(h("div", { class: titleCls },
    h("span", null, name),
    costNodes.length ? h("span", { class: "card-zoom-cost" }, ...costNodes) : null));
  const typeText = fact && fact.type_line ? fact.type_line : "Public card details not in the cache";
  const ptText = fact && (fact.power !== null && fact.power !== undefined || fact.toughness !== null && fact.toughness !== undefined)
    ? `${fact.power ?? "?"}/${fact.toughness ?? "?"}`
    : null;
  container.append(h("div", { class: compact ? "card-preview-type" : "card-zoom-meta" },
    h("span", null, typeText),
    ptText ? h("span", { class: "pill" }, ptText) : null,
    meta && meta.zoneLabel ? h("span", { class: "pill" }, meta.zoneLabel) : null));
  const handInfo = meta && meta.handInfo ? meta.handInfo : null;
  if (handInfo) {
    const rCls = handInfo.status === "playable" || handInfo.status === "staged" ? "playable" : handInfo.status === "blocked" ? "blocked" : "";
    const reasonNodes = handInfo.reasonText && typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
      ? StudioPrompts.renderRichGameText(h, `${handInfo.badgeIcon || ""} ${handInfo.badgeLabel}: ${handInfo.reasonText}`.trim())
      : [`${handInfo.badgeIcon || ""} ${handInfo.badgeLabel}: ${handInfo.reasonText || ""}`.trim()];
    container.append(h("div", { class: `${compact ? "card-preview-reason" : "card-zoom-reason"} ${rCls}`.trim() }, ...reasonNodes));
  }
  const oracle = fact && typeof fact.oracle_text === "string" ? fact.oracle_text.trim() : "";
  if (oracle) {
    const oracleNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
      ? StudioPrompts.renderRichGameText(h, oracle)
      : [oracle];
    container.append(h("div", { class: compact ? "card-preview-oracle" : "card-zoom-oracle" }, ...oracleNodes));
  }
}
function showPreview(name, target, meta) {
  if (name === "(verdeckt)") return;
  const box = $("preview");
  const img = box.querySelector("img") || box.firstChild;
  const info = $("preview-info");
  if (state.noImage.has(name)) {
    if (img) img.hidden = true;
  } else if (img) {
    img.hidden = false;
    img.referrerPolicy = "no-referrer";
    img.onerror = () => {
      state.noImage.add(name);
      img.hidden = true;
    };
    img.src = `/img-name?name=${encodeURIComponent(name)}`;
  }
  if (info) fillCardMetaNodes(info, name, meta, true);
  box.hidden = false;
  placePreview(target);
}
let previewTimer = 0;
function hidePreview() {
  clearTimeout(previewTimer);
  $("preview").hidden = true;
}
function hover(el, name, getMeta) {
  const resolveMeta = () => (typeof getMeta === "function" ? getMeta() : (getMeta || null));
  // a short wait: crossing the table with the pointer does not flash a card for everything on the way
  el.addEventListener("mouseenter", () => {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(() => { if (el.isConnected !== false) showPreview(name, el, resolveMeta()); }, $("preview").hidden ? 160 : 0);
  });
  el.addEventListener("mouseleave", hidePreview);
  bindHoldToRead(el, name, resolveMeta);
  // keyboard focus shows the same enlarged preview next to the card
  el.addEventListener("focus", () => {
    if (!el.matches(":focus-visible")) return;
    showPreview(name, el, resolveMeta());
  });
  el.addEventListener("blur", hidePreview);
}
// Touch: hold a finger on a card to read it, lift the finger and it is gone. The hold is never a move:
// the tap that ends it is swallowed, and a finger that moves away scrolls or drags as before.
function bindHoldToRead(el, name, resolveMeta) {
  let timer = 0, startX = 0, startY = 0, reading = false;
  const stop = () => {
    clearTimeout(timer);
    // the table may have been drawn anew under the finger: the tile itself then hears nothing
    for (const type of ["pointerup", "pointercancel"]) window.removeEventListener(type, stop, true);
    if (!reading) return;
    reading = false;
    hidePreview();
    state.suppressNextClickUntil = Date.now() + 400;
  };
  el.addEventListener("pointerdown", (event) => {
    if (event.pointerType !== "touch") return;
    startX = event.clientX; startY = event.clientY;
    clearTimeout(timer);
    for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, stop, true);
    timer = setTimeout(() => { reading = true; showPreview(name, null, resolveMeta()); }, 350);
  });
  el.addEventListener("pointermove", (event) => {
    if (!reading && Math.hypot(event.clientX - startX, event.clientY - startY) > 10) clearTimeout(timer);
  });
  for (const type of ["pointerup", "pointercancel", "pointerleave"]) el.addEventListener(type, stop);
}
function showCardZoom(name, meta) {
  if (!name || name === "(verdeckt)") return;
  if (typeof StudioHandUX !== "undefined" && StudioHandUX.hideHandPortal) StudioHandUX.hideHandPortal();
  $("preview").hidden = true;
  finishConfirmModal(false);
  const box = $("modal-box");
  box.textContent = "";
  box.className = "card-zoom-modal";
  box.dataset.zone = "";
  const art = h("div", { class: "card-zoom-art" });
  if (state.noImage.has(name)) {
    art.append(h("div", { class: "nocard zoom-fallback" }, name));
  } else {
    const img = h("img", { alt: name, referrerpolicy: "no-referrer", src: `/img-name?name=${encodeURIComponent(name)}` });
    img.addEventListener("error", () => {
      state.noImage.add(name);
      img.replaceWith(h("div", { class: "nocard zoom-fallback" }, name));
    });
    art.append(img);
  }
  const details = h("div", { class: "card-zoom-details" });
  fillCardMetaNodes(details, name, meta, false);
  const handInfo = meta && meta.handInfo ? meta.handInfo : null;
  if (handInfo && handInfo.manaPreview && handInfo.manaPreview.hasCost) {
    const mp = handInfo.manaPreview;
    const srcText = mp.plannedSources.length
      ? mp.plannedSources.map((s) => s.name).join(", ")
      : "no free sources on the battlefield";
    details.append(h("div", { class: "card-zoom-reason" }, `Planned mana sources (preview): ${srcText}`));
  }
  // Keyword reminders (#2030, N4): the zoom lists the card's printed keywords with the
  // reminder sentences of the static reference table in keywords.js — the same table
  // the tile badges use, so hover text and zoom text can never drift apart. The names
  // resolve through printedKeywordNames with the tile's precedence: the frame card
  // object the zoom was opened from (meta.frameCard, carried by the tile) first,
  // then the facts, then the combat-extraction subset. The table is reference text,
  // not engine data and not a complete rule; keywords granted by other cards are
  // not published by the frame and are not listed. A keyword outside the table
  // shows the honest note instead of a guessed sentence.
  if (typeof StudioKeywords !== "undefined" && StudioKeywords.zoomModel) {
    const kwNames = typeof printedKeywordNames === "function"
      ? printedKeywordNames(meta && meta.frameCard ? meta.frameCard : null, name)
      : StudioKeywords.resolveKeywords({ fact: state.facts[name] || null });
    const kwEntries = StudioKeywords.zoomModel(kwNames || []);
    if (kwEntries.length) {
      const kwBox = h("div", { class: "card-zoom-keywords" });
      kwBox.append(h("div", { class: "card-zoom-keywords-title" }, "Keywords — reminder text (reference, not the full rule)"));
      for (const entry of kwEntries) {
        kwBox.append(h("div", { class: "card-zoom-keyword" },
          h("span", { class: "kw-name" }, entry.name),
          h("span", { class: "kw-text" }, entry.text || (entry.kind === "ability-word" ? StudioKeywords.ABILITY_WORD_NOTE : StudioKeywords.NO_REMINDER_NOTE))));
      }
      details.append(kwBox);
    }
  }
  const actions = h("div", { class: "card-zoom-actions" });
  if (meta && typeof meta.onPlay === "function") {
    actions.append(h("button", {
      type: "button",
      class: "primary",
      onclick: (event) => { event.stopPropagation(); $("modal").hidden = true; meta.onPlay(); }
    }, meta.playLabel || "Choose action"));
  }
  const closeBtn = h("button", { type: "button", onclick: () => { $("modal").hidden = true; } }, "Close (Esc)");
  actions.append(closeBtn);
  details.append(actions);
  box.append(art, details);
  $("modal").hidden = false;
  closeBtn.focus();
}
const zoomMetaRegistry = new WeakMap();
function bindCardZoom(el, name, getMeta) {
  if (!el || !name || name === "(verdeckt)") return;
  const resolveMeta = () => (typeof getMeta === "function" ? getMeta() : (getMeta || null));
  zoomMetaRegistry.set(el, { name, resolveMeta });
  el.dataset.zoomName = name;
  const openZoom = (event) => {
    if (event.type === "contextmenu" && (state.drag || currentTargetMode().active)) return;
    if (event.type === "contextmenu" && event.pointerType === "touch") { event.preventDefault(); return; } // holding shows the card (bindHoldToRead)
    event.preventDefault();
    event.stopPropagation();
    showCardZoom(name, resolveMeta());
  };
  el.addEventListener("contextmenu", openZoom);
  el.addEventListener("click", (event) => {
    if (event.shiftKey) openZoom(event);
  });
}
// The enlarged card stands in the middle of the table, large enough to read, and steps aside when it
// would lie over the very card it shows. It does not follow the pointer, so the text can be read.
function placePreview(target) {
  const box = $("preview");
  const width = box.offsetWidth || 340, height = box.offsetHeight || 480;
  const room = window.innerWidth, gap = 24;
  let left = (room - width) / 2;
  const rect = target && typeof target.getBoundingClientRect === "function" ? target.getBoundingClientRect() : null;
  if (rect && rect.right > left - gap && rect.left < left + width + gap) {
    const toRight = rect.right + gap, toLeft = rect.left - gap - width;
    if (toRight + width <= room - 8) left = toRight;
    else if (toLeft >= 8) left = toLeft;
  }
  box.style.left = `${Math.max(8, Math.min(left, room - width - 8))}px`;
  box.style.top = `${Math.max(8, (window.innerHeight - height) / 2)}px`;
}
function isStagedManaSource(objectId) {
  if (!objectId || !state.stagedHand || !Array.isArray(state.stagedHand.sourceObjectIds)) return false;
  return state.stagedHand.sourceObjectIds.includes(objectId);
}
// On a battlefield tile a keyword is one small sign; the words stand in the enlarged card.
const KEYWORD_ICONS = {
  flying: "🕊", reach: "🏹", deathtouch: "☠", lifelink: "♥", trample: "🐾", vigilance: "👁", haste: "⚡", menace: "😈",
  "first strike": "⚔", "double strike": "⚔", hexproof: "🛡", ward: "🛡", shroud: "🛡", protection: "🛡", indestructible: "💎", defender: "🧱", flash: "✦",
};
// The colour of a tile's frame, read from the printed mana cost and type line.
function cardColour(name) {
  const fact = state.facts[name];
  if (!fact) return "none";
  const colours = [...new Set(String(fact.mana_cost || "").match(/[WUBRG]/g) || [])];
  if (colours.length > 1) return "multi";
  if (colours.length === 1) return colours[0].toLowerCase();
  return /\bLand\b/.test(fact.type_line || "") ? "land" : "none";
}
function cardTile(name, options = {}) {
  // A group tile (#1938) speaks for its copies through the badge grammar. A tile click addresses
  // one copy only when that is no choice between copies (the copy the engine asks about, or the
  // single copy it offers); when it offers several, the click opens the fan of single copies and
  // the human picks. The count badge (click, right-click) and the G key address the
  // whole group. Every id used here was offered by the pending decision itself.
  const group = options.count > 1 && options.group ? options.group : null;
  const groupView = group && typeof StudioBadgeUX !== "undefined" && state.clickActive && state.click
    ? StudioBadgeUX.describeGroup(group, state.click, state.selectedOptions, Number((state.pendingDecision || {}).maximum_selections ?? 0))
    : null;
  const effectiveObjectId = options.objectId || (groupView ? groupView.primaryId : null);
  const fanOpener = Boolean(groupView && !effectiveObjectId && groupView.ambiguous && groupView.known);
  const groupDimmed = Boolean(groupView && state.click && SELECTING_KINDS.includes(state.click.kind) && boardHasClickables(state.click) && groupView.offeredCount === 0);
  const entry = clickEntry(effectiveObjectId);
  const answerable = Boolean(entry) && clickAction({ type: "object", id: effectiveObjectId }) !== "none";
  const picked = Boolean(entry) && entry.optionIds.some((id) => state.selectedOptions.includes(id));
  const manaPreviewSrc = isStagedManaSource(effectiveObjectId);
  const permDragCfg = typeof StudioDragTargetUX !== "undefined"
    ? StudioDragTargetUX.classifyPermanentDrag(effectiveObjectId, name, state.pendingDecision, state.click, isAtLiveTail(), state.submitting, Boolean(state.ff && state.ff.on))
    : { draggable: false };
  const classes = [
    "card",
    options.tapped && "tapped",
    options.faceDown && "face-down",
    options.small && "small",
    options.attacking && "attacking",
    options.blocking && "blocking",
    options.targeted && "targeted",
    options.scaleClass && options.scaleClass,
    manaPreviewSrc && "mana-preview-source",
    (entry || fanOpener) && "legal",
    entry && `role-${entry.role}`,
    (answerable || fanOpener) && "clickable",
    picked && "picked",
    groupView && groupView.pickedCount > 0 && "group-picked",
    groupView && groupView.offeredCount > 0 && groupView.pickedCount === groupView.offeredCount && "group-all-picked",
    !entry && !fanOpener && clickDimmed(options.objectId) && "dimmed",
    !entry && !fanOpener && groupDimmed && "dimmed"
  ].filter(Boolean).join(" ");
  const visibleName = name === "(verdeckt)" ? "Face-down" : name;
  const props = { class: classes, title: permDragCfg.draggable ? `${options.title || visibleName} — drag: ${permDragCfg.dropHint}` : (options.title || visibleName) };
  if (options.objectId) props["data-object-id"] = options.objectId;
  // a group tile (#1935) names its member copies; it carries no data-object-id itself, so it is
  // neither a click target nor something the motion pipeline moves (the badge grammar of #1938
  // addresses the members through this list)
  const memberIds = Array.isArray(options.memberIds) ? options.memberIds.filter((id) => typeof id === "string" && id) : [];
  if (memberIds.length) props["data-member-ids"] = memberIds.join(",");
  if (group && typeof StudioBadgeUX !== "undefined") props["data-group-key"] = StudioBadgeUX.groupKey(group);
  if (group && effectiveObjectId) props["data-primary-id"] = effectiveObjectId;
  if (permDragCfg.draggable) {
    props["data-draggable"] = "1";
    props.draggable = false;
  }
  let el;
  const groupNote = group && groupView && groupView.menu
    ? ` — group of ${options.count} copies: press G, or right-click the count badge, for all copies, an exact number or single copies.`
    : "";
  if (answerable) {
    Object.assign(props, { type: "button", "data-click-key": `obj:${effectiveObjectId}`, "aria-label": clickAria(name, entry), onclick: (event) => { if (event.shiftKey || Date.now() < state.suppressNextClickUntil) return; boardClick({ type: "object", id: effectiveObjectId }, event.currentTarget); } });
    if (groupNote) props["aria-label"] = `${clickAria(name, entry)}${groupNote}`;
    el = h("button", props, cardFace(name, Boolean(options.art)));
  } else if (fanOpener) {
    Object.assign(props, {
      type: "button",
      "data-click-key": `grp:${StudioBadgeUX.groupKey(group)}`,
      "aria-label": `${name}: group of ${options.count} copies, the engine offers ${groupView.offeredCount} of them. Open the copies one by one to choose.`,
      onclick: (event) => { if (event.shiftKey || Date.now() < state.suppressNextClickUntil) return; openFan(group); }
    });
    el = h("button", props, cardFace(name, Boolean(options.art)));
  } else {
    el = h("div", props, cardFace(name, Boolean(options.art)));
  }
  if (permDragCfg.draggable) {
    bindPointerDrag(el, () => StudioDragTargetUX.classifyPermanentDrag(options.objectId, name, state.pendingDecision, state.click, isAtLiveTail(), state.submitting, Boolean(state.ff && state.ff.on)));
  }
  if (groupView && groupView.menu) {
    // right-click on the tile stays the card zoom of the page; the keyboard reaches the group menu
    // with G (the right-click of the count badge below is the pointer route)
    el.onkeydown = (event) => {
      if (event.key !== "g" && event.key !== "G") return;
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      event.stopPropagation();
      openGroupMenu(el, group);
    };
  }
  if (options.count > 1) {
    const badgeAction = groupView ? groupView.badgeAction : "none";
    if (badgeAction !== "none") {
      const badgeTitles = {
        all: "Select all copies (click again to take them all back out)",
        choose: "Attack with an exact number of these copies",
        fan: "Show the copies individually"
      };
      const badge = h("span", { class: "badge count badge-all", title: badgeTitles[badgeAction] }, `×${options.count}`);
      badge.addEventListener("click", (event) => { event.preventDefault(); event.stopPropagation(); groupBadgeGesture(el, group, badgeAction); });
      badge.addEventListener("contextmenu", (event) => { event.preventDefault(); event.stopPropagation(); openGroupMenu(el, group); });
      el.append(badge);
    } else if (groupView && groupView.disabledReason) {
      el.append(h("span", { class: "badge count badge-disabled", title: groupView.disabledReason }, `×${options.count}`));
    } else {
      el.append(h("span", { class: "badge count" }, `×${options.count}`));
    }
  }
  if (options.sumPt) el.append(h("span", { class: "badge sumpt" }, options.sumPt));
  if (options.pt) el.append(h("span", { class: "badge pt", title: "Power / toughness as the engine reports them" }, options.pt));
  if (options.damage) el.append(h("span", { class: "badge damage-pill", title: "Damage marked on this permanent (the toughness above is not reduced)" }, options.damage));
  if (Array.isArray(options.counters) && options.counters.length) {
    el.append(h("span", { class: "badge-stack counter-stack" }, options.counters.slice(0, 2).map((pill) => h("span", { class: "badge counter-pill", title: pill.text }, pill.text)), options.counters.length > 2 ? h("span", { class: "badge counter-pill", title: options.counters.slice(2).map((pill) => pill.text).join(", ") }, `+${options.counters.length - 2}`) : null));
  }
  if (options.ownerMarker) el.append(h("span", { class: "badge owner-mark", title: `Owned by ${seatName(options.ownerMarker.ownerSeat)}, controlled by ${seatName(options.ownerMarker.controllerSeat)}` }, options.ownerMarker.text));
  if (manaPreviewSrc) el.append(h("span", { class: "badge mana-src", title: "Planned mana source (preview)" }, "💧"));
  const badge = options.combatBadge || clickBadge(options.objectId, entry);
  if (badge) {
    const bClass = `badge combat${options.blocking ? " blocking" : ""}${options.targeted ? " targeted" : ""}`;
    el.append(h("span", { class: bClass, title: badge }, badge));
  }
  const combatOutcome = options.objectId && state.combatPreview && state.combatPreview.creatureOutcomes
    ? state.combatPreview.creatureOutcomes[options.objectId]
    : null;
  if (combatOutcome) {
    const outClass = `badge preview-${combatOutcome.outcome === "dies" ? "dies" : (combatOutcome.outcome === "uncertain" ? "uncertain" : "survives")}`;
    el.append(h("span", { class: outClass, title: `Combat preview: ${combatOutcome.text}` }, `${combatOutcome.icon} ${combatOutcome.outcome === "dies" ? "Dies" : (combatOutcome.outcome === "uncertain" ? "Open" : "Survives")}`));
  }
  // Keyword badges (#2030, N4): up to three printed keywords on the tile's lower edge,
  // "+N" beyond that (the zoom lists all of them). Hover on a badge shows the
  // reminder sentence of the static reference table in keywords.js — the same sentence
  // the zoom lists, from the same table. A keyword without a table entry keeps its
  // badge and carries the honest note the zoom prints next to its name (the
  // no-reminder note, or the ability-word note) as title and aria-label instead of
  // a sentence, so the missing explanation is never silent. The badges are display
  // only: a click on them is the tile's click, no gesture of their own (the badge
  // grammar of #1938 is not reinvented here).
  const kwModel = Array.isArray(options.keywords) && typeof StudioKeywords !== "undefined" && StudioKeywords.badgeModel
    ? StudioKeywords.badgeModel(options.keywords)
    : null;
  if (kwModel && kwModel.visible.length) {
    const kwRow = h("span", { class: "kw-row" });
    for (const entry of kwModel.visible) {
      const kwNote = entry.text ? null
        : (entry.kind === "ability-word" ? StudioKeywords.ABILITY_WORD_NOTE : StudioKeywords.NO_REMINDER_NOTE);
      const kwProps = { class: "badge kw", "aria-label": entry.text ? `${entry.name}: ${entry.text}` : `${entry.name}: ${kwNote}` };
      kwProps.title = entry.text || kwNote;
      const icon = KEYWORD_ICONS[String(entry.name).toLowerCase()];
      if (icon) kwProps["data-icon"] = icon;
      kwRow.append(h("span", kwProps, entry.short));
    }
    if (kwModel.overflow > 0) {
      kwRow.append(h("span", { class: "badge kw more", title: "More printed keywords on this card — open the card zoom (right-click or Shift+click) to see all of them" }, `+${kwModel.overflow}`));
    }
    el.append(kwRow);
  }
  // a tile on the battlefield shows the illustration, so the name and the card's colour stand beside it
  if (options.art) {
    el.classList.add(`frame-${cardColour(name)}`);
    if (!options.faceDown) el.append(h("span", { class: "perm-name", "aria-hidden": "true" }, name.split(" // ")[0]));
  }
  hover(el, name);
  // The zoom meta carries the frame card object this tile was built from (#2030),
  // so the zoom resolves the printed keywords from that object first — the tile's
  // precedence — instead of from the facts alone.
  bindCardZoom(el, name, options.frameCard ? () => ({ frameCard: options.frameCard }) : undefined);
  return el;
}
function grouped(cards) {
  // Identical permanents share one tile with a count (#1935, MP-05 partial form). The key covers
  // the per-copy state the frame publishes (#1933 audit Q6): name, tapped, power, toughness, damage,
  // counters (order-independent), face-down, and owner/controller seat. A field the frame does not
  // publish is absent on every member and so cannot split a group; nothing is invented for it. The
  // full 12-field key of the issue (summoning sickness, attachments, phased-out, combat group) needs
  // a bridge extension. A permanent with a combat-preview outcome, and every face-down permanent,
  // stays its own tile. A copy the current decision offers stays inside its group (#1938, MP-13):
  // the badge grammar addresses single copies deterministically (the copy the engine asks about, the
  // one offered copy, or the fan of single copies), so a click never has to guess between twins
  // without splitting the group. Each entry also carries the member object ids (objectIds: one
  // slot per member, in encounter order, null where the frame publishes no id), the membership
  // interface the badge grammar builds on.
  const groups = new Map();
  let position = 0;
  for (const card of cards) {
    position += 1;
    // a face-down permanent is never stacked: its tile stands alone
    const faceDown = typeof StudioPermanentState !== "undefined"
      ? StudioPermanentState.isFaceDown(card)
      : (card.face_down === true || card.name === "(verdeckt)");
    const faceDownOwn = faceDown ? (card.object_id || `face-down-${position}`) : null;
    const previewOwn = card.object_id && state.combatPreview && state.combatPreview.creatureOutcomes && state.combatPreview.creatureOutcomes[card.object_id] ? card.object_id : null;
    const countersKey = card.counters ? Object.keys(card.counters).sort().map((type) => [type, card.counters[type]]) : null;
    const attKey = Array.isArray(card.attachments) ? card.attachments.map((a) => (a && (a.name || a.object_id)) || "").sort() : null;
    const seatKey = (seat) => (Number.isInteger(seat) ? seat : null);
    const key = JSON.stringify([card.name, card.tapped, card.power, card.toughness, card.damage, countersKey, previewOwn, faceDownOwn, seatKey(card.owner_seat), seatKey(card.controller_seat), Boolean(card.summoning_sick), Boolean(card.is_token), Boolean(card.phased_out), attKey]);
    const entry = groups.get(key) || { card, count: 0, objectIds: [] };
    entry.count += 1;
    entry.objectIds.push(typeof card.object_id === "string" ? card.object_id : null);
    groups.set(key, entry);
  }
  return [...groups.values()];
}
function permanentTile({ card, count, objectIds }, frame) {
  if (typeof StudioPermanentState === "undefined") noteMissingModule("permanent_state.js");
  const model = typeof StudioPermanentState !== "undefined"
    ? StudioPermanentState.tileModel(card, isCreature(card.name, card))
    : {
        pt: null,
        damage: null,
        damageAmount: null,
        counters: [],
        faceDown: card.face_down === true || card.name === "(verdeckt)",
        ownerMarker: null
      };
  let attacking = false;
  let blocking = false;
  let targeted = false;
  let combatBadge = null;
  if (frame) {
    const tileIds = new Set(
      [card.object_id, ...(Array.isArray(objectIds) ? objectIds : [])].filter(
        (id) => typeof id === "string" && id
      )
    );
    const hasSeatContext = Number.isInteger(frame.active_seat) && Number.isInteger(card.controller_seat);
    if (frame.combat) {
      const atk = (frame.combat.attacks || []).find((a) => {
        if (a.attacker_id) return tileIds.has(a.attacker_id);
        return a.attacker === card.name && (!hasSeatContext || card.controller_seat === frame.active_seat);
      });
      if (atk) {
        attacking = true;
        combatBadge = `⚔️ ${atk.target}`;
      }
      const blk = (frame.combat.blocks || []).find((b) => {
        if (b.blocker_id) return tileIds.has(b.blocker_id);
        return b.blocker === card.name && (!hasSeatContext || card.controller_seat !== frame.active_seat);
      });
      if (blk) {
        blocking = true;
        combatBadge = `🛡️ ${blk.attacker}`;
      }
    }
    const targetedById = Array.isArray(frame.target_ids) && frame.target_ids.length
      ? frame.target_ids.some((id) => tileIds.has(id))
      : Boolean(frame.targets && frame.targets.includes(card.name));
    if (targetedById) {
      targeted = true;
      combatBadge = "🎯 Target";
    }
  }
  // Scale Theatre (MP-27, #1952): the aggregated stack tile carries a weight class from
  // its published count; banner classes (tier >= 3) also show the summed P/T of the stack.
  const weight = typeof StudioBoardUX !== "undefined" && StudioBoardUX.stackWeight
    ? StudioBoardUX.stackWeight(count)
    : null;
  const sumPt = weight && weight.tier >= 3 && typeof StudioBoardUX !== "undefined" && StudioBoardUX.stackSumPT
    ? StudioBoardUX.stackSumPT(card, count, (state.facts[card.name] || {}).type_line)
    : null;
  // Keyword badges (#2030, N4): the tile names the card's PRINTED keywords, resolved
  // by printedKeywordNames (below) — the one resolution the card zoom shares, with
  // the frame card object first. The card object also travels into the tile options
  // (frameCard) so the zoom opened from this tile resolves from the very same
  // object instead of falling back to the facts alone.
  const keywordNames = typeof printedKeywordNames === "function" ? printedKeywordNames(card, card.name) : null;
  const tile = cardTile(card.name, {
    tapped: card.tapped,
    count,
    pt: model.pt,
    damage: model.damage,
    counters: model.counters,
    ownerMarker: model.ownerMarker,
    faceDown: model.faceDown,
    attacking,
    blocking,
    targeted,
    combatBadge,
    scaleClass: weight ? weight.className : null,
    sumPt,
    keywords: keywordNames,
    frameCard: card,
    art: true,
    objectId: count === 1 ? card.object_id : null,
    memberIds: count > 1 && Array.isArray(objectIds) ? objectIds : null,
    // the group descriptor of the badge grammar (#1938); no id is invented for a missing slot
    group: count > 1
      ? { name: card.name, count, firstId: card.object_id || null, memberIds: Array.isArray(objectIds) ? objectIds : null }
      : null
  });
  tile.classList.add("perm");
  return tile;
}

// Printed-keyword resolution for one card (#2030, N4), the ONE resolution both
// surfaces share — the board tile (permanentTile above) and the card zoom
// (showCardZoom) — so they can never resolve different names for the same card.
// Precedence, following enrichCard (combat_preview_ux.js): keywords the frame
// card object itself carries first, then the public facts (the store's keywords
// column, served by /api/public-cards), then — only when neither carries a
// list — the combat-preview oracle-text extraction, an honest subset of nine
// combat keywords. Keywords granted by other cards are not published by the
// frame and are never claimed; face-down cards resolve to nothing
// (StudioKeywords guards it). Returns null when the keywords module is
// unavailable.
function printedKeywordNames(card, name) {
  const kwFact = state.facts[name] || null;
  const kwPrinted = (card && Array.isArray(card.keywords) && card.keywords.length)
    || (kwFact && Array.isArray(kwFact.keywords) && kwFact.keywords.length);
  return typeof StudioKeywords !== "undefined" && StudioKeywords.resolveKeywords
    ? StudioKeywords.resolveKeywords({
        card: card || null,
        fact: kwFact,
        combatBooleans: !kwPrinted && typeof StudioCombatPreviewUX !== "undefined" && StudioCombatPreviewUX.extractKeywords
          ? StudioCombatPreviewUX.extractKeywords({ oracle_text: kwFact ? kwFact.oracle_text : null, keywords: kwFact ? kwFact.keywords : null })
          : null,
      })
    : null;
}

// ---- group badge grammar (#1938, MP-13) -----------------------------------------------------
// The wiring for StudioBadgeUX: gestures on a group tile become selections, a fan or an attack
// plan. Every option id used here was offered by the pending decision itself; the group layer only
// chooses which offered copies a gesture means, never answers a decision on its own, and never
// picks a copy for the human when the engine offers several (that is the fan). A selection is
// only staged (state.selectedOptions, the same list toggleOption keeps) and the human confirms it
// as before; the one automatic sequence is the attack plan the human started (below).
function groupDescriptor(entry) {
  if (!entry || !(entry.count > 1)) return null;
  return {
    name: entry.card.name,
    count: entry.count,
    firstId: entry.card.object_id || null,
    memberIds: Array.isArray(entry.objectIds) ? entry.objectIds : null
  };
}
// The tiles of one group entry: the group tile, or — while its fan is open — a collapse tile
// followed by the single copies as ordinary tiles in the same row (so the row paging and its
// alert pills keep working). Staged prompts that ask for several targets open the fan on their
// own; the fan belongs to the decision and collapses back with it.
function groupTiles(entry, cards, frame) {
  const group = groupDescriptor(entry);
  if (group && typeof StudioBadgeUX !== "undefined") {
    const model = state.clickActive ? state.click : null;
    const maxSel = Number((state.pendingDecision || {}).maximum_selections ?? 0);
    const fan = StudioBadgeUX.fanState(group, model, { open: state.fanOpen, collapsed: state.fanCollapsed }, state.selectedOptions, maxSel);
    if (fan.fan) {
      const view = model ? StudioBadgeUX.describeGroup(group, model, state.selectedOptions, maxSel) : null;
      const collapse = h("button", {
        type: "button", class: "perm fan-collapse", "data-fan-key": fan.key,
        title: "Collapse the copies back into one tile",
        onclick: () => collapseFan(fan.key)
      }, h("b", null, `${group.name} ×${group.count}`), h("span", { class: "fan-picked" }, view && view.pickedCount ? `${view.pickedCount} selected` : "Collapse"));
      const tiles = [collapse];
      for (const id of group.memberIds) {
        const card = cards.find((c) => c && c.object_id === id);
        if (!card) continue;
        const tile = permanentTile({ card, count: 1, objectIds: [id] }, frame);
        tile.classList.add("fan-member");
        tiles.push(tile);
      }
      return tiles;
    }
  }
  return [permanentTile(entry, frame)];
}
function openFan(group) {
  if (typeof StudioBadgeUX === "undefined") return;
  const key = StudioBadgeUX.groupKey(group);
  state.fanOpen = [...new Set([...state.fanOpen, key])];
  state.fanCollapsed = state.fanCollapsed.filter((k) => k !== key);
  closeBoardMenu(false);
  render();
  const collapse = document.querySelector(`[data-fan-key="${key}"]`);
  if (collapse) collapse.focus();
}
function collapseFan(key) {
  state.fanCollapsed = [...new Set([...state.fanCollapsed, key])];
  state.fanOpen = state.fanOpen.filter((k) => k !== key);
  render();
  // the collapse tile that held the focus is gone: the group tile of this key takes it
  const tile = document.querySelector(`[data-group-key="${key}"]`);
  if (tile && typeof tile.focus === "function") tile.focus();
}
function applyGroupSelection(add, remove) {
  const pending = boardDecision();
  if (!pending) return;
  // a changed selection disarms a pending misclick guard, as toggleOption does
  if (typeof clearPrecommitArm === "function") clearPrecommitArm(); else state.precommitArm = null;
  const removeSet = new Set(remove.map(String));
  const next = state.selectedOptions.filter((id) => !removeSet.has(String(id)));
  for (const id of add) {
    if (!next.includes(id) && offeredOption(id)) next.push(id);
  }
  state.selectedOptions = next;
  render();
}
function applyBadgeSelection(group) {
  const pending = boardDecision();
  if (!pending || typeof StudioBadgeUX === "undefined") return;
  const plan = StudioBadgeUX.badgeSelection(group, state.click, state.selectedOptions, Number(pending.maximum_selections ?? 0));
  applyGroupSelection(plan.add, plan.remove);
  if (plan.shortfall > 0) toast(`Only part of the group could be selected: this decision allows fewer selections than the ${plan.offeredCount} offered copies.`);
}
function applyExactK(group, k) {
  const pending = boardDecision();
  if (!pending || typeof StudioBadgeUX === "undefined") return;
  const plan = StudioBadgeUX.exactKSelection(group, state.click, state.selectedOptions, Number(pending.maximum_selections ?? 0), k);
  applyGroupSelection(plan.add, plan.remove);
  if (plan.shortfall > 0) toast(`Exactly ${k} copies were requested, but only ${plan.chosen} could be selected within this decision's selection limit.`);
}
function groupBadgeGesture(anchor, group, action) {
  if (action === "all") applyBadgeSelection(group);
  else if (action === "choose") openGroupMenu(anchor, group);
  else if (action === "fan") openFan(group);
}
function positionGroupMenu(box, anchor) {
  const rect = anchor && anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: 40, right: 40, top: 40, bottom: 40 };
  const width = box.offsetWidth;
  const height = box.offsetHeight;
  const below = rect.bottom + 6;
  box.style.left = `${Math.max(8, Math.min(rect.left, window.innerWidth - width - 8))}px`;
  box.style.top = `${Math.max(8, below + height > window.innerHeight - 8 ? rect.top - height - 6 : below)}px`;
  const first = box.querySelector("button");
  if (first) first.focus();
}
function openGroupMenu(anchor, group) {
  const pending = boardDecision();
  if (!pending || !state.clickActive || typeof StudioBadgeUX === "undefined") return;
  const maxSel = Number(pending.maximum_selections ?? 0);
  const view = StudioBadgeUX.describeGroup(group, state.click, state.selectedOptions, maxSel);
  const choices = StudioBadgeUX.countChoices(group, state.click, state.selectedOptions, maxSel);
  const box = $("board-menu");
  box.textContent = "";
  box.setAttribute("aria-label", `Copies of ${group.name}`);
  box.append(h("div", { class: "board-menu-title" }, `${group.name} ×${group.count}`));
  const item = (label, fn) => h("button", { type: "button", role: "menuitem", class: "board-menu-item", onclick: (event) => { event.stopPropagation(); closeBoardMenu(false); fn(); } }, label);
  const note = (text) => h("div", { class: "board-menu-note", role: "note" }, text);
  if (choices.kind === "attack") {
    for (const k of choices.counts) box.append(item(`Attack with exactly ${k} of ${group.count}`, () => openAttackDefenderMenu(anchor, group, k)));
    box.append(note("The engine asks about one copy at a time; only copies it offers can attack."));
  } else if (choices.kind === "select") {
    for (const k of choices.counts) box.append(item(`Select exactly ${k} ${k === 1 ? "copy" : "copies"}`, () => applyExactK(group, k)));
    const allPossible = choices.counts.length;
    if (view.badgeAction === "all" && allPossible >= 2) {
      box.append(item(`Select all ${allPossible} possible copies`, () => applyBadgeSelection(group)));
    } else if (allPossible >= 1) {
      // "all" would be the same as "exactly 1" (or the decision's options do not map one to one):
      // shown disabled with its reason instead of being a silent no-op
      const reason = allPossible === 1 ? "This decision allows only one selection, so \"all\" is the same as exactly 1." : "The options of this decision do not map one to one onto these copies.";
      box.append(h("button", { type: "button", role: "menuitem", class: "board-menu-item disabled", "aria-disabled": "true", title: reason, onclick: (event) => { event.stopPropagation(); toast(reason); } }, "Select all copies (unavailable)"));
    }
    if (allPossible < choices.offeredCount) {
      const unit = allPossible === 1 ? "selection" : "selections";
      box.append(note(allPossible ? `This decision allows at most ${allPossible} ${unit}, fewer than the ${choices.offeredCount} offered copies.` : "This decision allows no selection here."));
    }
  }
  if (view.known && view.offeredCount >= 1) box.append(item("Pick a single copy…", () => openFan(group)));
  if (!box.querySelector("button")) box.append(note(view.disabledReason || "The engine offers no action for these copies right now."));
  state.menu = { key: anchor && anchor.dataset ? anchor.dataset.clickKey : null };
  box.hidden = false;
  positionGroupMenu(box, anchor);
}
function openAttackDefenderMenu(anchor, group, k) {
  const pending = boardDecision();
  if (!pending || typeof StudioBadgeUX === "undefined") return;
  const defenders = StudioBadgeUX.attackDefenderOptions(pending);
  if (!defenders.length) { toast("The engine offers no defender choice for this creature."); return; }
  const box = $("board-menu");
  box.textContent = "";
  box.setAttribute("aria-label", `Defender for ${group.name}`);
  box.append(h("div", { class: "board-menu-title" }, `${group.name}: attack with ${k} — choose the defender`));
  for (const defender of defenders) {
    box.append(h("button", {
      type: "button", role: "menuitem", class: "board-menu-item",
      onclick: (event) => { event.stopPropagation(); closeBoardMenu(false); startAttackPlan(group, k, defender, pending); }
    }, localizeActionText(defender.label)));
  }
  state.menu = { key: anchor && anchor.dataset ? anchor.dataset.clickKey : null };
  box.hidden = false;
  positionGroupMenu(box, anchor);
}
function startAttackPlan(group, k, defender, pending) {
  const total = Math.max(1, Math.min(Math.trunc(Number(k) || 1), group.count));
  const rest = defender.attackerName && defender.label.startsWith(`${defender.attackerName} attacks `)
    ? defender.label.slice(defender.attackerName.length + " attacks ".length)
    : "";
  const seat = typeof StudioBoardClick !== "undefined" && StudioBoardClick.seatOfPlayer
    ? StudioBoardClick.seatOfPlayer(pending, defender.defenderId, rest)
    : null;
  state.attackPlan = {
    name: group.name,
    memberIds: [...group.memberIds],
    defenderId: defender.defenderId,
    defenderLabel: seat !== null ? seatName(seat) : (rest || defender.label),
    seat: pending.seat,
    total,
    remaining: total,
    answered: 0
  };
  state.attackPlanAttempt = null;
  // the render answers the decision on screen (it asks about a copy of this group) through
  // maybeApplyAttackPlan, like any later declare-attacker decision
  render();
}
// The attack plan answers declare-attacker decisions for the planned group one decision at a time,
// each with the one option the decision itself offers for the creature it asks about and the
// defender the human chose (StudioBadgeUX.attackPlanStep decides). It fires only on a fresh
// decision (the auto-pay shape), never while a submit or fast-forward runs, and it ends the moment
// a decision does not match, telling the human when fewer copies attacked than planned.
function maybeApplyAttackPlan(pending) {
  const plan = state.attackPlan;
  if (!plan || !pending || state.submitting || state.ff.on) return false;
  if (pending.decision_id === state.attackPlanAttempt) return false;
  if (typeof StudioBadgeUX === "undefined") { state.attackPlan = null; return false; }
  const step = StudioBadgeUX.attackPlanStep(plan, pending);
  if (step.action === "end") {
    state.attackPlan = null;
    if (step.reason !== "complete" && plan.answered < plan.total) {
      toast(`Attack plan stopped: ${plan.answered} of ${plan.total} copies of ${plan.name} attacked ${plan.defenderLabel}. The remaining copies are yours to declare by hand.`);
    }
    return false;
  }
  // one send per decision; the plan advances only when the engine accepted the answer, and a refusal
  // (or a send that did not happen) ends the plan, so no later decision is answered on its account
  state.attackPlanAttempt = pending.decision_id;
  submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [step.optionId], ordering: [] }, {
    onAccepted: () => {
      if (state.attackPlan !== plan) return;
      plan.answered += 1;
      plan.remaining = step.remainingAfter;
      if (plan.remaining <= 0) state.attackPlan = null;
    },
    onRejected: (why) => {
      if (state.attackPlan !== plan) return;
      state.attackPlan = null;
      if (why !== "error") toast(`Attack plan stopped: ${plan.answered} of ${plan.total} copies of ${plan.name} attacked ${plan.defenderLabel}. The remaining copies are yours to declare by hand.`);
    }
  });
  return true;
}

// ---- table ---------------------------------------------------------------------------------
function toggleFocusSeat(seat) {
  const next = Number.isInteger(seat) && state.focusSeat !== seat ? seat : null;
  state.focusSeat = next;
  closeBoardMenu(false);
  render();
}
// MP-25 (#1950): toggle the grudge web of one seat (its strongest directed
// conflict arcs, engine-published commander damage only).
function toggleGrudgeSeat(seat) {
  state.grudgeSeat = Number.isInteger(seat) && state.grudgeSeat !== seat ? seat : null;
  closeBoardMenu(false);
  render();
}
function fortressLineNode(fortress, lifeInfo) {
  // The fill width is set as a DOM property, not an inline style attribute
  // (the static guards ban inline style keys in the studio JS).
  const fill = h("span", { class: "fortress-fill" });
  fill.style.width = `${fortress.widthPct}%`;
  return h("div", { class: `fortress-line tier-${fortress.tier}`, title: `Fortress line: ${lifeInfo.displayLife} life (logarithmic scale, full from 200)` }, fill);
}
// MP-22 (#1947): per-render torch projection, recomputed by renderView from the published frame and
// consumed by seatPanel. The pure model lives in StudioBoardUX (torchModel). The torch is
// geometry-free: it styles seats (colour/outline only) and adds a small compass to the phase bar;
// it never switches the view, and the focus lock stays manual. (The horseshoe arc layout is a later
// package, #1947 / build plan.)
let viewLayout = { torch: null, compass: null };
// Turn direction as observed on the recorded frames up to the current one (the pure
// StudioBoardUX.turnDirectionInfo): without a direction-carrying transition the torch runs clockwise
// as a display projection and `observed` is false, so the next seat is marked "projected".
// Display only: the engine alone owns the real turn order.
function turnDirectionState(frame) {
  const cur = frame && Number.isInteger(frame.active_seat) ? frame.active_seat : null;
  if (cur === null || !Array.isArray(frame.players) || !frame.players.length) {
    return { direction: 1, observed: false };
  }
  if (typeof StudioBoardUX !== "undefined" && StudioBoardUX.turnDirectionInfo) {
    const last = Math.min(state.index, state.frames.length - 1);
    const lostOf = (f) => (Array.isArray(f.players) ? f.players.filter((p) => p && p.lost).map((p) => p.seat) : []);
    const history = [];
    for (let i = 0; i <= last; i++) {
      const f = state.frames[i];
      if (f) history.push({ seat: f.active_seat, lost: lostOf(f) });
    }
    history.push({ seat: cur, lost: lostOf(frame) }); // the live frame is not in state.frames
    return StudioBoardUX.turnDirectionInfo(history, cur, frame.players.length);
  }
  return { direction: 1, observed: false };
}
function buildTorchCompass(torch) {
  if (typeof document.createElementNS !== "function") return null;
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "torch-compass");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("role", "img");
  svg.setAttribute("data-torch", "compass");
  const title = document.createElementNS(SVG_NS, "title");
  title.textContent = `Turn order: ${seatName(torch.activeSeat)} is active${torch.nextSeat !== null ? ` · next: ${seatName(torch.nextSeat)} (projected)` : ""}`;
  svg.append(title);
  svg.setAttribute(
    "aria-label",
    `Turn order compass: ${seatName(torch.activeSeat)} is active${torch.nextSeat !== null ? `, ${seatName(torch.nextSeat)} is next (projected)` : ""}`
  );
  const ring = document.createElementNS(SVG_NS, "circle");
  ring.setAttribute("class", "torch-ring");
  ring.setAttribute("cx", "50");
  ring.setAttribute("cy", "50");
  ring.setAttribute("r", "38");
  svg.append(ring);
  if (torch.arcPath) {
    const defs = document.createElementNS(SVG_NS, "defs");
    const marker = document.createElementNS(SVG_NS, "marker");
    marker.setAttribute("id", "torch-arrow-head");
    marker.setAttribute("viewBox", "0 0 10 10");
    marker.setAttribute("refX", "8");
    marker.setAttribute("refY", "5");
    marker.setAttribute("markerWidth", "5.5");
    marker.setAttribute("markerHeight", "5.5");
    marker.setAttribute("orient", "auto-start-reverse");
    const tri = document.createElementNS(SVG_NS, "path");
    tri.setAttribute("d", "M 0 1.2 L 9 5 L 0 8.8 z");
    tri.setAttribute("class", "torch-arrow-head");
    marker.append(tri);
    defs.append(marker);
    svg.append(defs);
    const arc = document.createElementNS(SVG_NS, "path");
    arc.setAttribute("class", "torch-arc");
    arc.setAttribute("d", torch.arcPath);
    arc.setAttribute("marker-end", "url(#torch-arrow-head)");
    svg.append(arc);
  }
  for (const node of torch.nodes) {
    const circle = document.createElementNS(SVG_NS, "circle");
    circle.setAttribute("class", `torch-node ${node.state}`);
    circle.setAttribute("cx", String(node.x));
    circle.setAttribute("cy", String(node.y));
    circle.setAttribute("r", node.state === "active" ? "8" : "6.5");
    svg.append(circle);
  }
  return svg;
}
// MP-17 (#1942): the ONE layout truth for the grid, the mode bar and the panels alike: the applied
// table renderView froze (state.appliedTable), or, before the first freeze exists, the frame's own
// contraction model (a rejoin whose very first render already sits at the live tail with a decision
// open has no frozen table yet). The table contracts only when a seat is lost, never per AI turn.
function effectiveTableLayout(frame, contractionModel) {
  if (state.appliedTable) return state.appliedTable;
  if (contractionModel) return contractionModel;
  return typeof StudioBoardUX !== "undefined" && StudioBoardUX.tableContractionModel
    ? StudioBoardUX.tableContractionModel(frame.players)
    : null;
}
function playSeatDecision() {
  const pending = state.pendingDecision;
  if (!isAtLiveTail() || isHumanSpectator() || state.submitting || state.ff.on ||
      !Number.isInteger(pending.seat) || !state.humanSeats.includes(pending.seat) ||
      state.eliminatedSeats?.includes(pending.seat) ||
      typeof pending.decision_id !== "string" || !pending.decision_id.trim() ||
      pending.decision_id !== state.pendingDecisionId) return null;
  const panel = $("human-decision");
  return panel && !panel.hidden ? pending : null;
}

// Poll failures, submissions and deletion can refresh just the command strip.
// Retire its seat indication too, without re-rendering any decision controls.
function syncSeatDecision(pending) {
  for (const badge of $("table")?.querySelectorAll?.("[data-seat-decision]") || []) {
    const seat = badge.closest(".seat");
    if (!seat) continue;
    const show = Boolean(pending && badge.dataset.seatDecision === pending.decision_id &&
      seat.dataset.seat === String(pending.seat));
    badge.hidden = !show;
    seat.classList.toggle("human-turn", show);
  }
}
// The seat in front of the viewer: the human's own, else the first seat. A place on the page, not a rule.
function homeSeat() { return state.humanSeats.length ? state.humanSeats[0] : 0; }
function seatPanel(player, frame) {
  const info = seatInfo(player.seat);
  // MP-17 (#1942): a seat the applied layout has taken over as eliminated renders as a slim memorial
  // plaque (its plate, the published zone counts, and the honest "unknown" stamp data) instead of the
  // full panel. renderView freezes the applied layout while a human decision is open, so a panel never
  // changes shape mid-targeting; the finished end frame keeps the classic full table.
  const viewFinished = state.index === state.frames.length - 1 && !state.running;
  const layoutModel = viewFinished ? null : effectiveTableLayout(frame);
  const isPlaque = Boolean(layoutModel && layoutModel.lostSeats.includes(player.seat));
  // MP-23 (#1948): AI seats get a commander-art playmat, a geometric seat emblem and, from turn 3,
  // style tags derived purely from public counters (StudioBoardUX: lands on the battlefield,
  // commander damage the engine published). A human seat gets no emblem and no tags; a seat whose pilot
  // the header does not name gets neither, not a guess. Every seat lies on its commander's art. The art is the commander's card image
  // through the page's one card-image route (no referrer, public name only); it is background only.
  const isAiSeat = typeof StudioBoardUX !== "undefined" && StudioBoardUX.isAiSeatPilot(info.pilot) && !state.humanSeats.includes(player.seat);
  const playmatName = typeof StudioBoardUX !== "undefined"
    ? StudioBoardUX.playmatArtName([
        ...(Array.isArray(info.commanders) ? info.commanders : []),
        ...(((frame.commanders || {})[player.seat] || {}).commanders || []).map((c) => c && c.name),
        ...(player.command || []),
      ])
    : null;
  const showPlaymat = Boolean(playmatName) && !state.noImage.has(playmatName) && !isPlaque;
  const playmatNode = showPlaymat
    ? (() => {
        const img = h("img", { class: "seat-playmat", alt: "", "aria-hidden": "true", loading: "lazy", referrerpolicy: "no-referrer", src: `/img-name?name=${encodeURIComponent(playmatName)}` });
        img.addEventListener("error", () => {
          state.noImage.add(playmatName);
          const panel = img.closest(".seat");
          if (panel) panel.classList.remove("has-playmat");
          img.remove();
        });
        return img;
      })()
    : null;
  const emblem = isAiSeat ? StudioBoardUX.seatEmblem(player.seat) : null;
  const styleTags = isAiSeat ? StudioBoardUX.seatStyleTags(frame, player.seat, (name) => { const fact = state.facts[name]; return fact && typeof fact.type_line === "string" ? isLand(name) : null; }) : [];
  const winners = (state.result && state.result.winner_seats) || [];
  const last = state.index === state.frames.length - 1 && !state.running;
  const isTargetSeat = Boolean(
    frame.combat &&
    (frame.combat.attacks || []).some((atk) => {
      const tgt = atk.target || "";
      // Displayed seat numbers start at one. Only the legacy "Seat 0" label is unambiguous.
      return (
        tgt === `Full Game Seat ${player.seat + 1}` ||
        tgt === `p${player.seat}` ||
        (player.seat === 0 && tgt === "Seat 0") ||
        tgt === `Seat ${player.seat + 1}`
      );
    })
  );
  const tickerHit = (typeof tickerLethalNow !== "undefined" ? tickerLethalNow : []).find((r) => r.seat === player.seat && r.lethal) || null;
  const ownDecision = playSeatDecision();
  const humanPending = Boolean(ownDecision && !player.lost && !player.left && ownDecision.seat === player.seat);
  const atSeatLiveTail = state.interactive
    ? Boolean(state.running && state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1))
    : Boolean(state.running && state.index >= Math.max(0, state.frames.length - 1));
  const waitInfo = typeof StudioTurnBar !== "undefined" && StudioTurnBar.buildWaitingInfo
    ? StudioTurnBar.buildWaitingInfo(frame, state.interactive && state.running ? state.pendingDecision : null, { seatName, classLabelOf: (c) => CLASSES[c] || c, humanSeats: state.humanSeats, running: state.running, interactive: state.interactive, atLiveTail: atSeatLiveTail || state.index >= Math.max(0, state.frames.length - 1), waitingForSeat: state.waitingForSeat })
    : null;
  const seatWaiting = Boolean(waitInfo && waitInfo.waitingSeat === player.seat);
  const lifeInfo = typeof StudioBoardUX !== "undefined"
    ? StudioBoardUX.lifeStatus(player)
    : {
        displayLife: player.lost ? 0 : (player.life === null ? "?" : player.life),
        dangerLevel: player.lost ? "eliminated" : (player.life !== null && player.life <= 5 ? "critical" : (player.life !== null && player.life <= 10 ? "warn" : "ok")),
        eliminated: Boolean(player.lost),
      };
  const castingInfo = typeof StudioBoardUX !== "undefined"
    ? StudioBoardUX.detectCastingSeat(frame, atSeatLiveTail ? state.pendingDecision : null)
    : null;
  const seatCasting = Boolean(castingInfo && castingInfo.seat === player.seat && !player.lost);
  const isFocused = state.focusSeat === player.seat;
  const isCompactTile = state.focusSeat !== null && state.focusSeat !== player.seat;
  // MP-22 (#1947): passing-torch spotlight of this seat (public: active seat, ring order)
  const torch = viewLayout.torch;
  const isTorchActive = Boolean(torch && torch.activeSeat === player.seat && !isPlaque);
  const isTorchNext = Boolean(torch && torch.nextSeat === player.seat && !player.lost && !isPlaque);
  const boardEmpty = !player.battlefield || player.battlefield.length === 0;
  const seatClick = seatEntry(player.seat);
  const seatAnswerable = Boolean(seatClick) && clickAction({ type: "seat", seat: player.seat }) !== "none";
  const inZone = (zone) => state.clickActive && Object.values(state.click.objects).some((entry) => entry.zone === zone && entry.seat === player.seat);
  const isRadarPair = Boolean(
    state.radarHighlight &&
    (state.radarHighlight.fromSeat === player.seat || state.radarHighlight.victimSeat === player.seat)
  );
  const classes = [
    "seat",
    isRadarPair && "radar-highlight",
    seatAnswerable && "targetable",
    entryPicked(seatClick) && "picked",
    frame.active_seat === player.seat && "active",
    frame.seat === player.seat && "acting",
    humanPending && "human-turn",
    seatWaiting && "waiting-decision",
    seatCasting && "casting-spotlight",
    lifeInfo.dangerLevel === "warn" && "life-warn",
    lifeInfo.dangerLevel === "critical" && "life-critical",
    isTargetSeat && "attacked",
    tickerHit && "ticker-lethal-seat",
    boardEmpty && "board-empty",
    state.humanSeats.includes(player.seat) && "own",
    player.seat === homeSeat() && "home",
    isFocused && "focused",
    isCompactTile && "compact-tile",
    isPlaque && "plaque",
    layoutModel && layoutModel.duel && !isPlaque && "duel-seat",
    isTorchActive && "torch-active",
    isTorchNext && "torch-next",
    showPlaymat && "has-playmat",
    player.lost && "out",
    last && winners.includes(player.seat) && "winner"
  ].filter(Boolean).join(" ");
  const landCards = player.battlefield.filter((card) => isLand(card.name) && !isLandCreature(card.name));
  const otherCards = player.battlefield.filter((card) => !isLand(card.name) || isLandCreature(card.name));
  const lands = grouped(landCards);
  const others = grouped(otherCards);
  const yard = h("button", { type: "button", class: `stat link${inZone("graveyard") ? " zone-legal" : ""}`, "data-seat-control": "graveyard", title: "View graveyard", onclick: () => showZone(player, "graveyard") }, `Graveyard ${player.graveyard.length}`);
  const exileList = player.exile || [];
  const exileCount = player.exile_count || exileList.length;
  const exileStat = exileCount
    ? h("button", {
        type: "button",
        class: `stat link${inZone("exile") ? " zone-legal" : ""}`,
        "data-seat-control": "exile",
        title: "View exile",
        onclick: () => showZone(player, "exile")
      }, `Exile ${exileCount}`)
    : null;
  const lifeCls = [
    "life",
    lifeInfo.dangerLevel === "warn" && "warn low",
    lifeInfo.dangerLevel === "critical" && "critical low",
    lifeInfo.eliminated && "eliminated"
  ].filter(Boolean).join(" ");
  // Scale Theatre fortress line (MP-27, #1952): logarithmic life line from 80, full at 200.
  const fortress = !player.lost && typeof StudioBoardUX !== "undefined" && StudioBoardUX.fortressLine
    ? StudioBoardUX.fortressLine(player.life)
    : null;
  // Scale Theatre milestone plaques (MP-27, #1952): colour step at the 6/8 cast-count
  // thresholds, one notch per published cast. The cast counts come straight from the
  // frame's published commander entries (buildCommanderMatrix was removed with table
  // v2); the plaque line stays outside the plate on purpose: the engine does not
  // report the tax in the milestone plaque; the engine-published tax shows in the dock.
  const ownCommanders = frame.commanders && frame.commanders[player.seat]
    ? (frame.commanders[player.seat].commanders || [])
    : [];
  const plaqueNodes = typeof StudioBoardUX !== "undefined" && StudioBoardUX.commanderMilestonePlaque
    ? ownCommanders.map((c) => {
        const casts = Number.isInteger(c.casts_from_command) ? c.casts_from_command : (Number.isInteger(c.casts) ? c.casts : null);
        const plaque = StudioBoardUX.commanderMilestonePlaque(casts);
        return plaque
          ? h("span", {
              class: `tax-plaque ${plaque.level}`,
              title: `Milestone: ${plaque.notches} casts from the command zone — the engine does not report the tax itself.`
            }, `${"✦".repeat(plaque.notches)} ${c.name}: ${plaque.notches} Casts`)
          : null;
      }).filter(Boolean)
    : [];
  const grudgeWeb = typeof StudioBoardUX !== "undefined" && StudioBoardUX.buildGrudgeWeb
    ? StudioBoardUX.buildGrudgeWeb(frame, seatName)
    : null;
  const grudgeArcs = grudgeWeb && StudioBoardUX.grudgeArcsForSeat
    ? StudioBoardUX.grudgeArcsForSeat(grudgeWeb, player.seat)
    : [];
  const seatCombatEff = state.combatPreview && state.combatPreview.seatEffects
    ? state.combatPreview.seatEffects[player.seat]
    : null;
  const projectedActive = Boolean(
    state.combatPreview &&
    state.combatPreview.visible &&
    seatCombatEff &&
    seatCombatEff.newLife !== null &&
    seatCombatEff.newLife !== undefined &&
    (seatCombatEff.delta !== 0 || !seatCombatEff.certain)
  );
  const mainLifeText = projectedActive
    ? `${seatCombatEff.certain ? "" : "≈ "}${seatCombatEff.newLife}${seatCombatEff.lethal ? " 💀" : ""}`
    : lifeInfo.displayLife;
  const currentLifeText = projectedActive ? String(lifeInfo.displayLife) : null;
  const seatLifeDelta = (state.seatLifeDeltas && state.seatLifeDeltas[player.seat]) || null;
  // status pills by priority; the plate shows the first two (the seat border and the title carry the rest)
  const statusCandidates = [
    player.lost && ["eliminated", h("span", { class: "pill bad", title: "This seat is out of the game" }, "eliminated")],
    last && winners.includes(player.seat) && ["Winner", h("span", { class: "pill warn" }, "Winner")],
    humanPending && ["Your decision", h("span", { class: "pill warn", title: "Your decision",
      "data-seat-decision": ownDecision.decision_id }, "Your decision")],
    seatCasting && [castingInfo.label, h("span", { class: "pill casting", title: castingInfo.label }, "✨ Casting")],
    seatWaiting && !humanPending && ["waiting for a decision", h("span", { class: "pill warn", title: "Waiting for a decision" }, "⏳ Waiting")],
    isTargetSeat && !player.lost && ["attacked (target)", h("span", { class: "pill bad" }, "⚔️ Target")],
    frame.active_seat === player.seat && ["active turn", h("span", { class: "pill good" }, "active turn")]
  ].filter(Boolean);
  // the plate shows the first one or two; the rest stay readable in its title, so no status is lost
  const shownStatus = statusCandidates.slice(0, frame.players.length >= 5 ? 1 : 2);
  const droppedStatus = statusCandidates.slice(shownStatus.length).map((entry) => entry[0]);
  const narrowPlate = frame.players.length >= 5;
  const ownSeat = state.humanSeats.includes(player.seat);
  const commanderInfo = frame.commanders ? frame.commanders[player.seat] : null;
  const poolNode = player.mana_pool
    ? (typeof StudioPrompts !== "undefined" && StudioPrompts.renderManaPoolPips
        ? StudioPrompts.renderManaPoolPips(h, player.mana_pool)
        : h("span", { class: "stat" }, `Mana ${Object.entries(player.mana_pool).map(([color, amount]) => `${amount} ${POOL_COLORS[color] || color}`).join(", ")}`))
    : null;
  if (typeof StudioSeatPlate === "undefined") noteMissingModule("seat_plate.js");
  // MP-25 (#1950): the grudge toggle rides in the plate's extra nodes, next to the focus button;
  // the arcs themselves render as board links (drawGrudgeLinks) while state.grudgeSeat is this seat.
  const grudgeNode = !isPlaque && grudgeArcs.length ? h("button", {
    type: "button",
    class: "seat-grudge-btn",
    "aria-pressed": state.grudgeSeat === player.seat ? "true" : "false",
    title: "Public conflict arcs for this seat — engine-published commander damage only",
    onclick: () => toggleGrudgeSeat(player.seat)
  }, state.grudgeSeat === player.seat ? "Hide grudges" : "Grudges") : null;
  const plateArgs = {
    seat: player.seat,
    own: ownSeat,
    lifeText: mainLifeText,
    currentLifeText,
    lifeDelta: seatLifeDelta,
    danger: projectedActive && seatCombatEff.lethal ? "critical" : lifeInfo.dangerLevel,
    name: ownSeat && !narrowPlate ? `${seatName(player.seat)} · You` : seatName(player.seat),
    label: seatLabel(player.seat),
    nameTitle: [seatLabel(player.seat), isTorchNext ? "Next in turn order" : null, info.deck_id, info.pilot === "Mensch" ? "Human" : null, info.style !== undefined && info.pilot !== "Mensch" ? `AI style ${info.style} (${info.style_name || ""})` : null, droppedStatus.length ? `Also: ${droppedStatus.join(", ")}` : null].filter(Boolean).join(" · "),
    poison: player.poison,
    chips: typeof StudioSeatPlate !== "undefined" ? StudioSeatPlate.markRises(StudioSeatPlate.damageChips(commanderInfo ? commanderInfo.received : []), player.seat) : [],
    hasMatrix: Boolean(frame.commanders),
    onMatrix: (event) => showCommanderMatrix(frame, event.currentTarget, player.seat),
    statusNodes: [tickerHit ? h("span", { class: "pill bad ticker-lethal-chip", "data-ticker-lethal": String(player.seat), title: tickerHit.lethalText }, `💀 ${tickerHit.sumText}`) : null, typeof StudioSeatPlate !== "undefined" && StudioSeatPlate.renderOutOfRangeBadge ? StudioSeatPlate.renderOutOfRangeBadge(h, player) : null, ...shownStatus.map((entry) => entry[1])].filter(Boolean),
    maxChips: narrowPlate ? 1 : 2,
    extraNodes: [poolNode, grudgeNode].filter(Boolean),
    pickNode: seatAnswerable ? h("button", {
      type: "button",
      class: `seat-pick${entryPicked(seatClick) ? " picked" : ""}`,
      "data-click-key": `seat:${player.seat}`,
      "aria-label": seatAria(player.seat, seatClick),
      onclick: (event) => boardClick({ type: "seat", seat: player.seat }, event.currentTarget)
    }, seatClickText(seatClick)) : null,
    focusNode: isPlaque ? null : h("button", {
      type: "button",
      class: "seat-focus-btn",
      "aria-pressed": isFocused ? "true" : "false",
      title: isFocused ? "Back to the table grid" : `Show seat ${player.seat + 1} large in focus`,
      onclick: () => toggleFocusSeat(player.seat)
    }, isFocused ? "⊞" : "🔍", h("span", { class: "btn-text" }, isFocused ? " Grid" : " Focus"))
  };
  // if the seat-plate module failed to load, the plate degrades to life, name and the seat controls
  // instead of taking the whole board render down with it
  const plate = typeof StudioSeatPlate !== "undefined"
    ? StudioSeatPlate.buildPlate(h, plateArgs)
    : h("div", { class: `seat-plate danger-${plateArgs.danger}` },
        h("span", { class: lifeCls, "data-danger": plateArgs.danger, title: "Life total" }, String(plateArgs.lifeText)),
        plateArgs.currentLifeText ? h("span", { class: "life-current", title: "Current life total before combat" }, `now ${plateArgs.currentLifeText}`) : null,
        plateArgs.lifeDelta && plateArgs.lifeDelta.text ? h("span", { class: `life-delta-ghost ${plateArgs.lifeDelta.sign}`, "aria-hidden": "true" }, plateArgs.lifeDelta.text) : null,
        h("b", { class: `seat-name s${player.seat}`, title: plateArgs.nameTitle || plateArgs.name }, plateArgs.name),
        plateArgs.label ? h("span", { class: "seat-label", title: plateArgs.label }, plateArgs.label) : null,
        Number.isFinite(player.poison) && player.poison > 0 ? h("span", { class: "poison-pill", title: `${player.poison} poison counters` }, `☠ ${player.poison}`) : null,
        ...plateArgs.statusNodes,
        ...plateArgs.extraNodes,
        plateArgs.pickNode,
        plateArgs.focusNode);
  const planButton = info.deck_plan ? h("button", { type: "button", class: "stat link", "data-seat-control": "plan", title: "View game plan (derived)", onclick: () => showDeckPlan(seatName(player.seat), info.deck_plan) }, "Plan") : null;
  // the seat emblem and the public style tags sit in the stats column beside the plan link: the
  // plate line is full (inline, they clipped the plate and truncated the seat name at 5-6 seats)
  const emblemNode = emblem ? h("span", { class: `seat-emblem shape-${emblem.shape}`, "data-shape": emblem.shape, role: "img", "aria-label": emblem.label, title: emblem.label }) : null;
  const tagNodes = styleTags.map((tag) => h("span", { class: "pill seat-tag", "data-tag": tag.kind, title: `${tag.label} — ${tag.title}`, "aria-label": tag.label }, tag.short || tag.label));
  const planNode = emblemNode || tagNodes.length ? h("span", { class: "stat-tags" }, emblemNode, planButton, ...tagNodes) : planButton;
  const stats = typeof StudioSeatPlate !== "undefined"
    ? StudioSeatPlate.buildStats(h, {
        own: ownSeat,
        handCount: player.hand_count,
        libraryCount: player.library_count,
        yardNode: yard,
        exileNode: exileStat,
        planNode
      })
    : h("div", { class: "zone-stats" },
        h("span", { class: "hand-count stat", title: "Cards in this hand" }, `Hand ${Number.isFinite(player.hand_count) ? player.hand_count : "—"}`),
        h("span", { class: "stat" }, `Library ${Number.isFinite(player.library_count) ? player.library_count : "—"}`),
        yard,
        exileStat,
        planNode);
  if (isPlaque) {
    // the dead board stays inspectable through the zone viewers; placement, loss reason and causer are
    // A-22 data the bridge does not publish (#1905): stated as unknown, never derived from the order
    return h("div", { class: classes, "data-seat": String(player.seat) },
      plate,
      h("div", { class: "plaque-stats" },
        h("span", { class: "stat", title: "Cards in this hand, the count is public" }, `Hand ${Number.isFinite(player.hand_count) ? player.hand_count : "—"}`),
        h("span", { class: "stat" }, `Library ${Number.isFinite(player.library_count) ? player.library_count : "—"}`),
        yard,
        exileStat),
      h("div", { class: "plaque-unknown", title: "Placement, loss reason and causer are not published by the engine bridge (#1905), so they are shown as unknown instead of being derived." },
        h("span", null, "Placement: unknown"), h("span", null, "·"), h("span", null, "Reason: unknown"), h("span", null, "·"), h("span", null, "Eliminated by: unknown")));
  }
  const panel = h("div", { class: classes, "data-seat": String(player.seat) },
    playmatNode,
    plate,
    fortress ? fortressLineNode(fortress, lifeInfo) : null,
    plaqueNodes.length ? h("div", { class: "commander-line plaques" }, ...plaqueNodes) : null,
    h("div", { class: "seat-well", "data-seat-well": seatName(player.seat) },
      permLine(player.seat, "others", [...commandTiles(player), ...others.flatMap((item) => groupTiles(item, otherCards, frame))]),
      permLine(player.seat, "lands", lands.flatMap((item) => groupTiles(item, landCards, frame)), stats)),
    h("div", { class: "seat-well-hint", "aria-hidden": "true" }));
  return panel;
}
// the first tile of every line that the question offers is swiped into view
function showOfferedTiles() {
  const table = $("table");
  table.scrollTop = table.scrollHeight;
  for (const row of table.querySelectorAll(".perm-row")) {
    const tile = row.querySelector(".card.legal");
    if (!tile) continue;
    const box = row.closest(".seat.home") ? row : row.closest(".seat-well");
    const at = tile.getBoundingClientRect(), room = box.getBoundingClientRect();
    if (at.right > room.right || at.left < room.left) box.scrollLeft += at.left - room.left - room.width / 3;
  }
}
// one battlefield row: tiles in a single line, paged with the pills by table_layout.js (#1933)
function permLine(seat, key, tiles, side) {
  return h("div", { class: `perm-line ${key}` }, h("div", { class: "perm-row", "data-row-key": `${seat}:${key}` }, tiles), side || null);
}
// the command zone stays clickable as before; it now sits first in the row as a marked tile
function commandTiles(player) {
  return (player.command || []).map((name, at) => {
    const tile = cardTile(name, { objectId: (player.command_ids || [])[at], title: `${name} (command zone)`, art: true });
    tile.classList.add("perm", "cmd");
    tile.append(h("span", { class: "badge cmd-mark", title: "In the command zone" }, "♛"));
    return tile;
  });
}
function seatAria(seat, entry) {
  const options = entry.optionIds.map(offeredOption).filter(Boolean);
  const who = `${seatName(seat)} (${seatLabel(seat)})`;
  if (options.length !== 1) return `${who}: ${options.length} options, open menu`;
  const label = localizeActionText(options[0].label || options[0].option_id);
  return state.click.mode === "staged" ? `${who}: ${entryPicked(entry) ? "deselect" : "select"} (${label})` : `${who}: ${label}`;
}
function seatClickText(entry) {
  if (state.click.kind === "attacker") return "⚔️ Attack";
  return entryPicked(entry) ? "✓ Target" : "🎯 Choose target";
}
function showList(title, names, ids, zoneKey) {
  finishConfirmModal(false);
  const box = $("modal-box"); box.textContent = ""; box.className = "plain";
  box.dataset.zone = zoneKey || "";
  box.append(h("h2", null, title), names.length ? h("div", { class: "cards" }, names.map((name, at) => cardTile(name, { objectId: (ids || [])[at] }))) : h("p", { class: "muted" }, "empty"), h("p", null, h("button", { type: "button", onclick: () => { $("modal").hidden = true; } }, "Close")));
  $("modal").hidden = false;
}
function showZone(player, zone) {
  const graveyard = zone === "graveyard";
  showList(`${graveyard ? "Graveyard" : "Exile"} of ${seatName(player.seat)}`, graveyard ? player.graveyard : (player.exile || []), player[`${zone}_ids`], `${player.seat}:${zone}`);
}
function showDeckPlan(title, plan) {
  finishConfirmModal(false);
  const box = $("modal-box"); box.textContent = ""; box.className = "plain"; box.dataset.zone = "";
  const combos = Array.isArray(plan.combos) ? plan.combos : [];
  const winAxes = Array.isArray(plan.win_axes) ? plan.win_axes : [];
  const tutors = Array.isArray(plan.tutor_priorities) ? plan.tutor_priorities : [];
  const protect = Array.isArray(plan.protection_targets) ? plan.protection_targets : [];
  const details = h("div", { class: "plan-details" },
    h("p", null, h("b", null, "Focus: "), plan.focus || "–"),
    h("p", null, h("b", null, "Win plan: "), plan.win_condition || "–"),
    winAxes.length ? h("p", null, h("b", null, "Win axes: "), winAxes.join(" · ")) : null,
    h("p", null, h("b", null, "Engines: "), (plan.engines || []).join(", ") || "–"),
    h("p", null, h("b", null, "Answers: "), (plan.answers || []).join(", ") || "–"),
    plan.key_cards && plan.key_cards.length ? h("p", null, h("b", null, "Key cards: "), plan.key_cards.join(", ")) : null,
    tutors.length ? h("p", null, h("b", null, "Tutor priority: "), tutors.slice(0, 8).join(", ")) : null,
    protect.length ? h("p", null, h("b", null, "Protection targets: "), protect.slice(0, 8).join(", ")) : null
  );
  const children = [
    h("h2", null, `Game plan (${title})`),
    h("p", { class: "muted" }, `Origin: ${plan.provenance || "derived, not measured"}`),
    details
  ];
  if (combos.length) {
    children.push(
      h("h3", null, `Combo lines (${combos.length})`),
      h("ul", null, combos.slice(0, 12).filter((combo) => combo && typeof combo === "object").map((combo) => {
        const cardsText = Array.isArray(combo.cards) ? combo.cards.join(" + ") : "";
        const resultText = combo.result ? ` → ${combo.result}` : "";
        return h("li", null, `${cardsText}${resultText}`);
      }))
    );
  }
  children.push(h("p", null, h("button", { type: "button", onclick: () => { $("modal").hidden = true; } }, "Close")));
  box.append(...children);
  $("modal").hidden = false;
}

// Commander facts of the live decision, exactly as the engine published them in pilot_state.commander_status:
// the commanders a seat owns (with the casts from the command zone, or null when unknown) and the combat
// damage a seat has taken from each commander. Nothing is added up or derived here; the commander tax is
// shown only when the engine published it (commander_tax), otherwise the page says it is unknown.
function commanderRows(ps) {
  // no list from the engine (missing, wrong type, empty) means unknown: the page then shows no commander line at all
  if (!ps || !Array.isArray(ps.commander_status) || !ps.commander_status.length) return null;
  const status = ps.commander_status;
  const players = ps && Array.isArray(ps.players) ? ps.players : [];
  const seatOf = (playerId) => { const found = players.find((p) => p && p.player_id === playerId); return found && Number.isInteger(found.seat) ? found.seat : null; };
  const bySeat = {};
  const seatRow = (seat) => (bySeat[seat] = bySeat[seat] || { commanders: [], received: [] });
  for (const entry of status) {
    if (!entry || typeof entry !== "object") continue;
    const owner = seatOf(entry.owner_id);
    if (owner === null) continue;
    const casts = Number.isInteger(entry.casts_from_command) ? entry.casts_from_command : null;
    // the tax is the engine's own figure (bridge: Rules Core cost rule); never worked out from the casts here
    const row = { name: typeof entry.name === "string" ? entry.name : "?", casts };
    if (Number.isInteger(entry.commander_tax) && entry.commander_tax >= 0) row.tax = entry.commander_tax;
    seatRow(owner).commanders.push(row);
    for (const hit of Array.isArray(entry.commander_damage_to_player) ? entry.commander_damage_to_player : []) {
      const target = hit && seatOf(hit.player_id);
      if (target === null || target === undefined || !Number.isFinite(hit.total)) continue;
      seatRow(target).received.push({ fromSeat: owner, fromName: typeof entry.name === "string" ? entry.name : "?", total: hit.total });
    }
  }
  // A status whose entries resolve to no seat at this table is as unknown as no
  // status at all: returning the empty object here would let the caller freeze
  // it and call the commander end state known, so the seats would read "none"
  // where nothing was ever recorded.
  return Object.keys(bySeat).length ? bySeat : null;
}
// The matrix of all seats in one dialog: the engine's own totals per commander, a dash where it reported none.
function showCommanderMatrix(frame, opener, seat) {
  const dialog = $("commander-matrix-modal");
  if (dialog.open) return;
  closeActiveModal(false);
  const close = () => dialog.close();
  if (typeof StudioSeatPlate === "undefined") {
    dialog.replaceChildren(
      h("h2", null, "Commander damage matrix"),
      h("p", { class: "muted" }, "Commander damage matrix unavailable (seat plate module not loaded)."),
      h("p", null, h("button", { type: "button", onclick: close }, "Close")));
  } else {
    const model = StudioSeatPlate.matrix(frame.commanders, frame.players.map((p) => p.seat));
    const outgoing = typeof StudioBoardUX !== "undefined" && StudioBoardUX.buildCommanderOutgoing
      ? StudioBoardUX.buildCommanderOutgoing(frame)
      : null;
    dialog.replaceChildren(...StudioSeatPlate.buildMatrixDialog(h, model, seatName, close, outgoing));
  }
  const title = dialog.querySelector("h2");
  title.id = "commander-matrix-title";
  title.tabIndex = -1;
  title.autofocus = true;
  const gameId = state.gameId;
  const launcher = opener.classList.contains("cmd-chip-more") ? ".cmd-chip-more" : ".cmd-matrix-btn";
  dialog.onclick = (event) => {
    if (event.target !== dialog) return;
    const rect = dialog.getBoundingClientRect();
    if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) close();
  };
  dialog.onclose = () => {
    if (dialog.open) return;
    // A live update can replace the whole seat plate or remove the overflow chip.
    const sameGame = state.gameId === gameId;
    const plate = sameGame ? $("table").querySelector(`[data-seat="${seat}"] .seat-plate`) : null;
    const candidates = [sameGame ? opener : null, plate?.querySelector(launcher), plate?.querySelector(".cmd-matrix-btn"), $("game-menu-btn")];
    for (const candidate of candidates) {
      if (!candidate?.isConnected) continue;
      candidate.focus();
      if (document.activeElement === candidate) break;
    }
  };
  dialog.showModal();
  dialog.scrollTop = 0;
  title.focus({ preventScroll: true });
}

function renderCommanderRadar(frame) {
  const bar = $("cmd-radar");
  if (!bar) return;
  bar.textContent = "";
  const pairs = typeof StudioBoardUX !== "undefined" && StudioBoardUX.buildLethalRadar
    ? StudioBoardUX.buildLethalRadar(frame, seatName)
    : [];
  if (!pairs.length) {
    bar.hidden = true;
    return;
  }
  bar.append(h("span", { class: "cmd-radar-title" }, "Commander radar (≥15/21)"));
  for (const pair of pairs) {
    const active = Boolean(
      state.radarHighlight &&
      state.radarHighlight.fromSeat === pair.fromSeat &&
      state.radarHighlight.victimSeat === pair.victimSeat
    );
    bar.append(h("button", {
      type: "button",
      class: `cmd-radar-item ${pair.level}${active ? " active" : ""}`,
      "aria-pressed": active ? "true" : "false",
      title: `${pair.fromName} (${pair.fromLabel}) → ${pair.victimLabel}: ${pair.total}/21 (${pair.remaining} remaining, rule 903.10a; engine decides)`,
      onclick: () => {
        const same = state.radarHighlight && state.radarHighlight.fromSeat === pair.fromSeat && state.radarHighlight.victimSeat === pair.victimSeat;
        state.radarHighlight = same ? null : { fromSeat: pair.fromSeat, victimSeat: pair.victimSeat };
        if (typeof render === "function") render();
      }
    }, `${pair.fromLabel} (${pair.fromName}) → ${pair.victimLabel}: ${pair.total}/21 (${pair.remaining} left)`));
  }
  bar.hidden = false;
}
function pilotStateToFrame(pending) {
  const ps = (pending && pending.pilot_state) || {};
  const playersRaw = Array.isArray(ps.players) ? ps.players : [];
  const activeId = ps.active_player_id;
  let activeSeat = null;
  const seatOfPlayerId = (playerId) => {
    const found = typeof playerId === "string" ? playersRaw.find((q) => q && q.player_id === playerId) : null;
    return found && Number.isInteger(found.seat) ? found.seat : null;
  };
  const players = playersRaw.map((p) => {
    if (activeId && p.player_id === activeId) activeSeat = p.seat;
    const cardName = (c) => (c && c.face_down ? "(verdeckt)" : (c && c.name) || "?");
    const objectIdOf = (c) => (c && typeof c.object_id === "string" ? c.object_id : null);
    const row = {
      seat: p.seat,
      life: p.life ?? null,
      poison: p.poison_counters || 0,
      hand_count: p.hand_count ?? null,
      library_count: p.library_count ?? null,
      lost: Boolean(p.has_lost),
      won: Boolean(p.has_won),
      battlefield: (p.battlefield || []).map((c) => {
        const rawCounters = c && c.counters;
        let counters = null;
        if (Array.isArray(rawCounters)) {
          const map = {};
          for (const entry of rawCounters) {
            if (entry && entry.type && Number(entry.count) > 0) map[entry.type] = Number(entry.count);
          }
          if (Object.keys(map).length) counters = map;
        } else if (rawCounters && typeof rawCounters === "object" && Object.keys(rawCounters).length) {
          counters = rawCounters;
        }
        const rowCard = {
          object_id: c && typeof c.object_id === "string" ? c.object_id : null,
          name: cardName(c),
          tapped: Boolean(c.tapped),
          power: c.power,
          toughness: c.toughness,
          damage: c.damage
        };
        if (counters) rowCard.counters = counters;
        // as the engine sends them: a face-down permanent is flagged, the controller and (when the frame
        // carries it) the owner are named by seat; nothing is inferred
        if (c && c.face_down === true) rowCard.face_down = true;
        const controllerSeat = seatOfPlayerId(c && c.controller_id);
        if (controllerSeat !== null) rowCard.controller_seat = controllerSeat;
        const ownerSeat = seatOfPlayerId(c && c.owner_id);
        if (ownerSeat !== null) rowCard.owner_seat = ownerSeat;
        return rowCard;
      }),
      graveyard: (p.graveyard || []).map(cardName),
      graveyard_ids: (p.graveyard || []).map(objectIdOf),
      command: (p.command || []).map(cardName),
      command_ids: (p.command || []).map(objectIdOf),
      exile_count: p.exile_count || (p.exile || []).length,
      exile: (p.exile || []).map(cardName),
      exile_ids: (p.exile || []).map(objectIdOf)
    };
    if (typeof p.in_range === "boolean") row.in_range = p.in_range;
    if (Array.isArray(p.hand)) { row.hand = p.hand.map(cardName); row.hand_ids = p.hand.map(objectIdOf); }
    if (p.mana_pool && typeof p.mana_pool === "object") row.mana_pool = p.mana_pool;
    return row;
  });
  const stack = (ps.stack || []).map((s) => (s && s.face_down ? "(verdeckt)" : (s && s.name) || "?"));
  const stackIds = (ps.stack || []).map((s) => (s && typeof s.object_id === "string" ? s.object_id : null));
  const stackControllers = (ps.stack || []).map((s) => {
    const cid = s && typeof s.controller_id === "string" ? s.controller_id : null;
    const found = cid ? playersRaw.find((p) => p && p.player_id === cid) : null;
    return found && Number.isInteger(found.seat) ? found.seat : null;
  });
  const commanders = commanderRows(ps);
  return {
    n: state.frames.length + 1,
    commanders,
    turn: ps.turn_number ?? null,
    phase: ps.phase ?? null,
    step: ps.step ?? null,
    active_seat: activeSeat,
    seat: pending.seat,
    acting_for_seat: Number.isInteger(pending.acting_for_seat) ? pending.acting_for_seat : null,
    decision_class: pending.decision_class,
    prompt: pending.prompt || "",
    options: (pending.legal_options || []).length,
    chosen: [],
    players,
    stack,
    stack_ids: stackIds,
    stack_controllers: stackControllers
  };
}

// opts.autoPassReason marks an automatic pass: its log line is written only after the engine
// accepted the answer (play_p1a.js submitAnswer), a refused pass leaves no line.
// The answer asks for the state from the frames the page holds (start, #1578): the server sends it
// with its acceptance, built like a state request, so no second request follows. The follow loop is
// stopped first, so its held request cannot take those frames in between; it starts again once no
// further answer is on its way.
// ---- pre-commitment protection (#1946, MP-21; logic in precommit_ux.js) --------------------------
// A lossy misclick shape is armed, not sent: the first send shows the compact guard strip, the
// identical second send (same decision, same selection, same ordering, via any control or the
// strip's own button) goes through with exactly the same payload. Machine-driven sends (the
// fast-forward auto-pass) never arm a guard. The arm state machine is pure logic in
// precommit_ux.js (StudioPreCommitUX.createArmMachine); this page keeps one instance on the
// state and mirrors its current record on state.precommitArm for the guard strip.
function precommitArmMachine() {
  if (typeof StudioPreCommitUX === "undefined" || typeof StudioPreCommitUX.createArmMachine !== "function") return null;
  if (!state.precommitMachine) state.precommitMachine = StudioPreCommitUX.createArmMachine();
  return state.precommitMachine;
}
function clearPrecommitArm() {
  const machine = precommitArmMachine();
  if (machine) machine.clear();
  state.precommitArm = null;
}
function renderPrecommitGuard() {
  const box = $("precommit-guard");
  if (!box) return;
  const arm = state.precommitArm;
  const pending = state.pendingDecision;
  if (!arm || !pending || !arm.payload || arm.payload.decision_id !== pending.decision_id) {
    box.hidden = true;
    box.textContent = "";
    return;
  }
  box.textContent = "";
  box.append(
    h("span", { class: "precommit-guard-text" }, `⚠ ${arm.message}`),
    h("button", {
      type: "button", class: "small primary", disabled: state.submitting,
      onclick: () => { const payload = arm.payload; submitHumanChoice({ ...payload }); }
    }, arm.confirmLabel || "Run anyway"),
    h("button", {
      type: "button", class: "small",
      onclick: () => { clearPrecommitArm(); renderPrecommitGuard(); }
    }, "Back")
  );
  box.hidden = false;
}

// opts.onAccepted / opts.onRejected (the attack plan of #1938): the plan counts an answer only once
// the engine accepted it, and any path that does not send or is refused ends the plan.
async function submitHumanChoice(payload, opts) {
  const rejected = (why) => { if (opts && typeof opts.onRejected === "function") opts.onRejected(why); };
  if (!state.gameId || !state.pendingDecision || state.submitting) { rejected("not-sent"); return; }
  if (!(opts && opts.autoPassReason) && typeof StudioPreCommitUX !== "undefined") {
    const guard = StudioPreCommitUX.evaluateGuard(state.pendingDecision, payload.selected_option_ids, state.facts);
    if (guard) {
      const machine = precommitArmMachine();
      const signature = StudioPreCommitUX.signatureFor(state.pendingDecision, payload, guard.kind);
      // The machine consumes the arm on the identical second send; without the module's
      // machine (never in this build) the mirrored record alone carries the comparison.
      const confirmed = machine
        ? machine.confirmSend(signature) === "send"
        : Boolean(state.precommitArm && state.precommitArm.signature === signature);
      if (!confirmed) {
        const record = {
          kind: guard.kind, message: guard.message,
          confirmLabel: guard.confirmLabel, payload: { ...payload }
        };
        if (machine) machine.arm(signature, record);
        state.precommitArm = machine ? machine.current() : { signature, ...record };
        renderPrecommitGuard();
        toast(guard.message, 6000);
        rejected("guard");
        return;
      }
      state.precommitArm = null; // the identical second send confirms; the arm is consumed
      renderPrecommitGuard();
    }
  }
  if (!state.ff.on) ffStatus("");
  state.submitting = true;
  clearTimeout(state.poll); state.followGen += 1; abortHeldRequest();
  renderHumanDecision();
  if (typeof renderPlayLiveCommand === "function") renderPlayLiveCommand();
  let reply = null;
  const sent = Object.assign({}, payload, { start: state.frames.length });
  try {
    await StudioPlayP1a.submitAnswer({
      getPendingDecision: () => state.pendingDecision,
      post: (body) => api(`/api/play/${encodeURIComponent(state.gameId)}/decision`, "POST", body),
      getLedger: () => state.ownCombat,
      setLedger: (ledger) => { state.ownCombat = ledger; },
      logAutoPass: appendAutoPassLog,
      keepReply: (answer) => { reply = answer; }
    }, sent, opts);
    if (opts && typeof opts.onAccepted === "function") opts.onAccepted();
    state.selectedOptions = [];
    state.orderList = [];
    if (typeof clearPrecommitArm === "function") clearPrecommitArm(); else state.precommitArm = null;
    await loadMore({ prefetched: reply && reply.state });
    state.index = Math.max(0, state.frames.length - 1);
    if (typeof clearDirectorHaltOffFrame === "function") clearDirectorHaltOffFrame();
  } catch (error) {
    // A click or button that arrives after the decision moved on (or that the engine refuses) is
    // never silent: say what happened, then show the table as the engine has it now.
    const refused = error.status === 422 || error.status === 409;
    toast(refused
      ? `The engine did not accept this answer (${error.message}). The decision has probably changed in the meantime; the table is being reloaded, please choose again.`
      : `No answer from the Studio yet (${formatPlayError(error)}). Reloading the current table state …`, 8000);
    endFastForward(refused
      ? `the engine did not accept the answer (${error.message})`
      : `no answer from the Studio yet (${formatPlayError(error)})`);
    rejected("error");
    state.selectedOptions = [];
    if (typeof clearPrecommitArm === "function") clearPrecommitArm(); else state.precommitArm = null;
    try { await loadMore(); } catch (reloadError) { /* the next poll tries again */ }
  } finally {
    state.submitting = false;
    render();
    // the drawing may already have sent the next answer (fast-forward, auto-pass): that answer
    // starts the follow loop when it is done, a held request now would take its frames
    if (!state.submitting) follow();
  }
}

// ---- the one pass element (#1662; fast-forward Owner decision 2026-11-17) -------------------------
// Space = pass once, Enter = continue, Shift+Enter = to my turn. Buttons and keys both go through
// runPassAction. A run ("continue" / "to my turn") answers a priority question of the human with the
// pass option the engine offered and nothing else (vorspulen.js decides; every other decision stops
// it). It never touches the speed control.
function ffStatus(text, kind) {
  const box = $("ff-status");
  if (!box) return;
  box.textContent = text || "";
  box.hidden = !text;
  box.className = `ff-status${kind ? ` ${kind}` : ""}`;
}
function appendAutoPassLog(line) {
  const log = $("log");
  if (!log || !line) return;
  const el = h("div", { class: "line event auto-pass" },
    h("span", { class: `tag s${line.seat}` }, line.tag),
    h("span", null, line.text));
  log.append(el);
  state.lines.push({ index: Math.max(0, state.frames.length - 1), el });
}
function renderPassElement() {
  const wrap = $("pass-element");
  if (!wrap) return;
  wrap.hidden = !(state.interactive && state.running && !isHumanSpectator());
  const running = state.ff.on;
  const pressed = { "pass-continue": running && state.ff.label === "Continue", "pass-to-my-turn": running && state.ff.label === "To my turn" };
  for (const id of Object.keys(pressed)) {
    const button = $(id);
    if (button) button.setAttribute("aria-pressed", pressed[id] ? "true" : "false");
  }
}
function currentTurn() {
  const pending = state.pendingDecision;
  if (pending && pending.pilot_state && Number.isInteger(pending.pilot_state.turn_number)) return pending.pilot_state.turn_number;
  const last = state.frames[state.frames.length - 1];
  return last && Number.isInteger(last.turn) ? last.turn : null;
}
// The only place a pass of the pass element is built: the offered pass_priority option, on a
// priority question, or nothing.
function passOnce() {
  const pending = state.pendingDecision;
  if (!pending || state.submitting || pending.decision_class !== "priority") return false;
  const passOpt = (pending.legal_options || []).find((o) => o && o.option_type === "pass_priority");
  if (!passOpt) return false;
  submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [passOpt.option_id], ordering: [] });
  return true;
}
function startFastForward(action) {
  if (state.ff.on || !state.interactive || !state.running) return;
  state.ff = { on: true, label: action.label, startTurn: currentTurn(), stopOnOpponentStack: Boolean(action.stopOnOpponentStack) };
  ffStatus(`${action.label} running: only the engine's pass option is sent on priority. It stops at any other question${action.stopOnOpponentStack ? ", at an opponent object on the stack" : ""} and at my turn.`, "run");
  renderPassElement();
  if (typeof renderPlayLiveCommand === "function") renderPlayLiveCommand();
  if (state.pendingDecision) maybeAutoPassHuman(state.pendingDecision);
  follow();
}
function endFastForward(reason) {
  if (!state.ff.on) return;
  state.ff = { on: false, label: "", startTurn: null, stopOnOpponentStack: true };
  state.autoPassAttempt = null; // a pass that was never sent must not block the next try
  ffStatus(`Stopped: ${reason}.`, "stop");
  renderPassElement();
  if (typeof renderPlayLiveCommand === "function") renderPlayLiveCommand();
  clearTimeout(state.poll);
  follow();
}
// Buttons and keys alike: a click on a running button stops the run; otherwise the action is the
// one vorspulen.js maps from the key.
// A click on the pass element in a critical window, with "hold to confirm" on, does not pass:
// the hold-guarded pass button of the decision bar (or the Space key) is the way there.
function clickNeedsHold() {
  const pending = state.pendingDecision;
  return Boolean(
    pending &&
    typeof StudioTurnBar !== "undefined" &&
    StudioTurnBar.shouldRequireHoldToConfirm &&
    StudioTurnBar.shouldRequireHoldToConfirm(pending, null, { holdToConfirm: state.holdToConfirm })
  );
}
function runPassAction(key, shiftKey, fromClick = false) {
  if (typeof StudioFastForward === "undefined") return false;
  const action = StudioFastForward.shortcutAction(key, shiftKey);
  if (!action) return false;
  if (state.ff.on) { endFastForward("stopped by you"); return true; }
  if (!state.interactive || !state.running || state.submitting || isHumanSpectator()) return false;
  if (fromClick && clickNeedsHold()) {
    toast("Critical moment: hold the pass button in the decision bar, or press Space, to pass here.", 6000);
    return false;
  }
  if (action.kind === "pass_once") return passOnce();
  startFastForward(action);
  return true;
}
async function setAiDelay(milliseconds) {
  if (!state.interactive || !state.running || !state.gameId) return;
  try { await api(`/api/play/${encodeURIComponent(state.gameId)}/speed`, "POST", { ai_delay_ms: milliseconds }); } catch (error) { toast(`Speed could not be set: ${error.message}`); }
}

function maybeAutoPassHuman(pending) {
  if (!pending || state.submitting || !state.ff.on || pending.decision_id === state.autoPassAttempt) return false;
  // The pass option of the engine on a priority question, otherwise the run stops.
  const verdict = StudioFastForward.verdict(pending, {
    startTurn: state.ff.startTurn,
    stopOnOpponentStack: state.ff.stopOnOpponentStack,
    labelOf: (value) => CLASSES[value] || value
  });
  if (verdict.action !== "pass") { endFastForward(verdict.reason); return false; }
  state.autoPassAttempt = pending.decision_id;
  submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [verdict.optionId], ordering: [] },
    { autoPassReason: state.ff.label });
  return true;
}

function announceDecision(pending) {
  const box = $("sr-announce");
  if (!box) return;
  const count = Array.isArray(pending.legal_options) ? pending.legal_options.length : 0;
  const promptText = typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
    ? StudioPrompts.localizePrompt(pending, pending.decision_class)
    : (pending.prompt || "");
  box.textContent = `New decision for ${seatName(pending.seat)}: ${CLASSES[pending.decision_class] || pending.decision_class}. ${promptText} ${count} options.`;
}
function isHumanSpectator() {
  if (!state.interactive || !state.humanSeats.length || state.concedePendingDecision) return false;
  const elim = new Set(Array.isArray(state.eliminatedSeats) ? state.eliminatedSeats : []);
  const frame = state.frames && state.frames.length ? state.frames[state.frames.length - 1] : null;
  const players = frame && Array.isArray(frame.players) ? frame.players : [];
  return state.humanSeats.every((seat) => {
    if (elim.has(seat)) return true;
    const p = players.find((pl) => pl.seat === seat);
    return Boolean(p && (p.lost || p.left));
  });
}
function renderSpectatorStatus() {
  const box = $("spectator-status");
  if (!box) return;
  if (state.interactive && state.running && state.concedePendingDecision) {
    box.hidden = false;
    box.className = "spectator-status pending";
    box.textContent = "Concession queued — takes effect after this open decision is finished.";
    return;
  }
  if (state.interactive && isHumanSpectator()) {
    const concededSet = new Set(Array.isArray(state.concededSeats) ? state.concededSeats : []);
    const hasConceded = state.humanSeats.some((seat) => concededSet.has(seat));
    box.hidden = false;
    box.className = "spectator-status eliminated";
    box.textContent = state.running
      ? "You are eliminated — spectator mode"
      : hasConceded
        ? "You conceded — game finished (spectator view)"
        : "You are eliminated — game finished (spectator view)";
    return;
  }
  box.hidden = true;
  box.className = "spectator-status";
  box.textContent = "";
}
// MP-24 (#1949): table-overview panel in the side rail. The toggle switches this panel
// between the threat board (public telemetry per seat) and the combined commander-damage
// view; the per-seat commander line on the table itself is untouched. All values come
// from StudioBoardUX.buildThreatBoard over the current frame — published values only,
// and the mana dimension stays "not published" (Bridge-Schema-Audit #1933 Q7), it is
// never estimated from lands, the mana pool, or card text.
let threatPanelView = "threat";
function threatFillNode(seat, width) {
  // The fill width is set as a DOM property, not an inline style attribute
  // (the static guards ban inline style keys in the studio JS).
  const fill = h("span", { class: `threat-fill s${seat}` });
  fill.style.width = `${width}%`;
  return fill;
}
function threatRawTitle(board, row) {
  const parts = board.dimensions.map((dim) => `${dim.label} ${row.values[dim.key] === null ? "unknown" : row.values[dim.key]}`);
  parts.push("Mana (open/total) not published");
  return parts.join(" · ");
}
function renderThreatPanel(frame) {
  const box = $("threat-panel");
  if (!box) return;
  if (!frame || !Array.isArray(frame.players) || !frame.players.length || typeof StudioBoardUX === "undefined" || !StudioBoardUX.buildThreatBoard) {
    box.hidden = true;
    box.textContent = "";
    return;
  }
  const board = StudioBoardUX.buildThreatBoard(frame, {
    seatNameFn: seatName,
    isLandName: (name) => isLand(name),
    isCreatureCard: (name, card) => isCreature(name, card)
  });
  box.hidden = false;
  box.textContent = "";
  const tabButton = (view, label) => h("button", {
    type: "button",
    class: `threat-tab${threatPanelView === view ? " active" : ""}`,
    "aria-pressed": threatPanelView === view ? "true" : "false",
    onclick: () => { threatPanelView = view; render(); }
  }, label);
  box.append(h("div", { class: "threat-head" },
    h("h3", null, "Table overview"),
    h("div", { class: "threat-tabs", role: "group", "aria-label": "Table overview view" },
      tabButton("threat", "Threat board"),
      tabButton("matrix", "Commander damage"))));
  if (threatPanelView === "matrix") {
    // The rows read the published commander facts directly (frame.commanders,
    // projected by commanderRows): the per-seat matrix helper was removed from
    // board_ux.js with table v2, whose seat plates carry the same published
    // data as damage chips. Pairwise per single commander, never summed.
    const wrap = h("div", { class: "threat-matrix" });
    for (const player of frame.players) {
      const info = frame.commanders ? frame.commanders[player.seat] : null;
      if (!info || typeof info !== "object") continue;
      const rows = (Array.isArray(info.received) ? info.received : [])
        .map((hit) => {
          const total = hit && Number.isFinite(hit.total) ? Number(hit.total) : 0;
          return {
            fromSeat: hit && Number.isInteger(hit.fromSeat) ? hit.fromSeat : null,
            fromName: hit && typeof hit.fromName === "string" && hit.fromName ? hit.fromName : "?",
            total,
            level: total >= 21 ? "lethal" : total >= 15 ? "warn" : "normal",
          };
        })
        .sort((a, b) => b.total - a.total || (a.fromSeat ?? 99) - (b.fromSeat ?? 99));
      wrap.append(h("div", { class: "threat-matrix-row" },
        h("b", { class: `s${player.seat}` }, seatName(player.seat)),
        rows.length
          ? rows.map((hit) => h("span", {
              class: `pill threat-cmd${hit.level === "lethal" ? " lethal" : hit.level === "warn" ? " warn" : ""}`,
              title: `Commander damage received from ${hit.fromName}`
            }, `${hit.fromName}: ${hit.total}`))
          : h("span", { class: "muted" }, "no commander damage received")));
    }
    if (!wrap.children.length) wrap.append(h("div", { class: "muted" }, "Commander damage is not published for this frame."));
    box.append(wrap);
    return;
  }
  const list = h("div", { class: "threat-rows" });
  for (const row of board.rows) {
    const cells = board.dimensions.map((dim) => {
      const value = row.values[dim.key];
      const width = row.barWidths[dim.key];
      return h("div", { class: "threat-dim", title: `${dim.label}: ${value === null ? "unknown" : value}` },
        h("span", { class: "threat-dim-label" }, dim.label),
        h("span", { class: "threat-dim-value" }, value === null ? "?" : String(value)),
        h("span", { class: "threat-bar" }, width === null ? null : threatFillNode(row.seat, width)));
    });
    // The mana dimension is shown as not published, never as a number: the bridge does
    // not serialise producible colours per land (#1933 Q7), and a count of untapped
    // lands would be an estimate, not the published value.
    cells.push(h("div", { class: "threat-dim threat-mana", title: "Mana (open/total): not published by the engine" },
      h("span", { class: "threat-dim-label" }, "Mana (open/total)"),
      h("span", { class: "threat-dim-value muted" }, "not published")));
    list.append(h("div", { class: `threat-row${row.lost ? " out" : ""}`, "data-seat": String(row.seat) },
      h("div", { class: "threat-seat" },
        h("b", { class: `s${row.seat}` }, seatName(row.seat)),
        row.lost ? h("span", { class: "pill bad" }, "eliminated") : null,
        row.wreath
          ? h("span", { class: "pill threat-wreath", title: `Board & resource leader — ${threatRawTitle(board, row)}` }, "👑 Board & resource leader")
          : null),
      ...cells));
  }
  box.append(list);
  box.append(h("div", { class: "muted threat-note" }, "Public values only. The wreath marks a board & resource lead, not a win chance. Mana by colour is not published by the engine."));
}
function renderHumanDecision() {
  const panel = $("human-decision");
  const concedebtn = $("concede-btn");
  renderSpectatorStatus();
  if (typeof renderDirectorPanel === "function") renderDirectorPanel();
  if (concedebtn) {
    concedebtn.hidden = !(state.interactive && state.running && state.canConcede && !isHumanSpectator());
    concedebtn.disabled = Boolean(state.conceding);
  }
  const showLiveHumanCtrls = Boolean(state.interactive && state.running && !isHumanSpectator());
  const holdWrap = $("hold-confirm-wrap");
  if (holdWrap) holdWrap.hidden = !showLiveHumanCtrls;
  renderPassElement();
  const pending = state.interactive && state.running ? state.pendingDecision : null;
  if (!pending) {
    panel.hidden = true;
    panel.textContent = "";
    panel.dataset.sig = "";
    state.click = null;
    closeBoardMenu(false);
    renderBoardBar(null, null);
    return;
  }
  const isNew = state.pendingDecisionId !== pending.decision_id;
  if (isNew) {
    state.pendingDecisionId = pending.decision_id;
    state.selectedOptions = [];
    // a decision the render newly adopts disarms a guard armed for the previous one
    // (adoptPendingDecision clears on its own path; the render adoption is the second door)
    if (typeof clearPrecommitArm === "function") clearPrecommitArm(); else state.precommitArm = null;
    state.orderList = (pending.legal_options || []).map((opt) => String(opt.option_id));
    closeBoardMenu(false);
  }
  if (maybeAutoPassHuman(pending)) return;
  if (typeof maybeAutoPayMana === "function" && maybeAutoPayMana(pending)) return;
  if (typeof maybeApplyAttackPlan === "function" && maybeApplyAttackPlan(pending)) return;
  if (state.ff.on) {
    panel.hidden = true; panel.textContent = ""; panel.dataset.sig = "";
    state.click = null;
    closeBoardMenu(false);
    renderBoardBar(null, null);
    return;
  }
  if (isNew) announceDecision(pending);
  // on a phone the table shares its room with the question: the own side stays in view
  if (isNew && window.innerWidth <= 1000) requestAnimationFrame(showOfferedTiles);
  if (!state.click || state.click.decisionId !== pending.decision_id) state.click = StudioBoardClick.build(pending);
  // The poll renders again every moment: an unchanged decision keeps its panel, so a typed number,
  // an open menu and the keyboard focus survive.
  const panelSig = JSON.stringify([pending.decision_id, state.selectedOptions, state.orderList, state.submitting, state.concedePendingDecision, state.targetModeDismissedId]);
  if (!panel.hidden && panel.dataset.sig === panelSig) return;
  panel.dataset.sig = panelSig;
  panel.hidden = false;
  panel.textContent = "";
  renderBoardBar(pending, state.click);
  const dc = pending.decision_class || "choice";
  panel.dataset.kind = dc;
  const options = Array.isArray(pending.legal_options) ? pending.legal_options : [];
  const minSel = Number(pending.minimum_selections ?? 0);
  const maxSel = Number(pending.maximum_selections ?? 0);
  const ctx = pending.context || {};
  const numericLegs = Array.isArray(ctx.numeric_legs) ? ctx.numeric_legs : null;
  const hasJointNumeric = Boolean(numericLegs && numericLegs.length);
  const hasScalarNumeric = !hasJointNumeric && (dc === "announce_x" || dc === "amount" || ctx.numeric_min !== undefined || ctx.numeric_max !== undefined);
  const hasNumeric = hasScalarNumeric || hasJointNumeric;
  const isOrder = (dc === "trigger_order" || dc === "order") && !(minSel === 1 && maxSel === 1);
  const isSingleImmediate = !hasNumeric && !isOrder && (minSel === 1 || minSel === 0) && maxSel === 1;
  const title = CLASSES[dc] || dc;
  const headerText = `${seatName(pending.seat)} · ${title}`;
  const localizedPrompt = typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
    ? StudioPrompts.localizePrompt(pending, dc)
    : (pending.prompt || "");
  const groupLabel = `${title}: ${localizedPrompt || "Options"}`;
  panel.append(h("h3", null, headerText));
  if (localizedPrompt) {
    const promptNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
      ? StudioPrompts.renderRichGameText(h, localizedPrompt)
      : [localizedPrompt];
    panel.append(h("div", { class: "human-prompt" }, ...promptNodes));
  }
  if (state.concedePendingDecision) {
    panel.append(h("div", { class: "concede-pending-note", role: "status" }, "Concession queued — the rules engine is still waiting for this open decision to finish; after that your seat is eliminated."));
  }

  if (isOrder) {
    const byId = new Map(options.map((o) => [String(o.option_id), o]));
    panel.append(h("div", { class: "human-counter" }, "Set the order (top entry first)"));
    const listEl = h("div", { class: "human-options", role: "group", "aria-label": `${title}: Order` });
    state.orderList.forEach((optId, idx) => {
      const opt = byId.get(optId) || { label: optId };
      const upBtn = h("button", { type: "button", "aria-label": `Move up: ${localizeActionText(opt.label || optId)}`, disabled: idx === 0 || state.submitting, onclick: () => {
        const next = [...state.orderList];
        [next[idx - 1], next[idx]] = [next[idx], next[idx - 1]];
        state.orderList = next;
        renderHumanDecision();
      } }, "↑");
      const downBtn = h("button", { type: "button", "aria-label": `Move down: ${localizeActionText(opt.label || optId)}`, disabled: idx === state.orderList.length - 1 || state.submitting, onclick: () => {
        const next = [...state.orderList];
        [next[idx], next[idx + 1]] = [next[idx + 1], next[idx]];
        state.orderList = next;
        renderHumanDecision();
      } }, "↓");
      listEl.append(h("div", { class: "order-row" },
        h("span", { class: "order-label" }, ...(typeof StudioPrompts !== "undefined"
          ? StudioPrompts.renderRichGameText(h, `${idx + 1}. ${localizeActionText(opt.label || optId)}`)
          : [`${idx + 1}. ${localizeActionText(opt.label || optId)}`])),
        upBtn, downBtn));
    });
    panel.append(listEl);
    panel.append(h("div", { class: "human-actions" },
      h("button", { type: "button", class: "primary", disabled: state.submitting, onclick: () => submitHumanChoice({
        decision_id: pending.decision_id,
        selected_option_ids: [],
        ordering: [...state.orderList]
      }) }, "Confirm order")));
    return;
  }

  let numericInput = null;
  const legEntries = [];
  let confirmButton = null;
  let totalStatusEl = null;
  const totalMin = hasJointNumeric ? Number(ctx.numeric_total_min ?? 0) : 0;
  const totalMax = hasJointNumeric ? Number(ctx.numeric_total_max ?? 999) : 0;

  const parseStrictInt = (raw) => {
    const text = String(raw ?? "").trim();
    if (!/^-?\d+$/.test(text)) return null;
    const val = Number(text);
    return Number.isSafeInteger(val) ? val : null;
  };

  const numericPresetValues = (minVal, maxVal, explicitMax) => {
    if (!Number.isInteger(minVal) || !Number.isInteger(maxVal) || maxVal < minVal) return [];
    const span = maxVal - minVal;
    if (span <= 6) {
      const chips = [];
      for (let v = minVal; v <= maxVal; v += 1) chips.push({ value: v, label: String(v) });
      return chips;
    }
    const candidates = [minVal, minVal + 1, minVal + 2];
    if (explicitMax && maxVal <= 1000) {
      const mid = Math.floor((minVal + maxVal) / 2);
      if (mid > minVal + 2 && mid < maxVal) candidates.push(mid);
      candidates.push(maxVal);
    } else {
      candidates.push(minVal + 3, minVal + 5);
    }
    const seen = new Set();
    const out = [];
    for (const v of candidates) {
      if (v < minVal || v > maxVal || seen.has(v)) continue;
      seen.add(v);
      const isMax = explicitMax && maxVal <= 1000 && v === maxVal;
      out.push({ value: v, label: isMax ? `Max (${v})` : String(v) });
    }
    return out;
  };

  const isJointValid = () => {
    if (!hasJointNumeric) return true;
    let sum = 0;
    for (const entry of legEntries) {
      const val = parseStrictInt(entry.input.value);
      if (val === null || val < entry.min || val > entry.max) return false;
      sum += val;
    }
    return sum >= totalMin && sum <= totalMax;
  };

  let scalarMin = 0;
  let scalarMax = 99;
  const isScalarValid = () => {
    if (!hasScalarNumeric || !numericInput) return true;
    const val = parseStrictInt(numericInput.value);
    return val !== null && val >= scalarMin && val <= scalarMax;
  };

  if (hasJointNumeric) {
    const legsBox = h("div", { class: "human-options" });
    totalStatusEl = h("div", { class: "human-counter" }, "");
    const updateJointState = () => {
      const hasInvalid = legEntries.some((item) => parseStrictInt(item.input.value) === null);
      const sum = legEntries.reduce((acc, item) => acc + (parseStrictInt(item.input.value) ?? 0), 0);
      totalStatusEl.textContent = hasInvalid
        ? `Sum: invalid (allowed: ${totalMin}..${totalMax})`
        : `Sum: ${sum} (allowed: ${totalMin}..${totalMax})`;
      if (confirmButton) {
        const chosenCount = state.selectedOptions.length;
        const validSel = chosenCount >= minSel && chosenCount <= maxSel;
        confirmButton.disabled = state.submitting || !validSel || !isJointValid();
      }
    };
    numericLegs.forEach((leg, idx) => {
      const lMin = Number(leg.min ?? 0);
      const lMax = Number(leg.max ?? 99);
      const legLabel = leg.prompt
        ? (typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
            ? StudioPrompts.localizePrompt(String(leg.prompt), dc)
            : localizeActionText(String(leg.prompt)))
        : `Part ${idx + 1}`;
      const input = h("input", {
        type: "number",
        min: String(lMin),
        max: String(lMax),
        value: String(lMin),
        "aria-label": `${legLabel} (${lMin}..${lMax})`
      });
      input.addEventListener("input", updateJointState);
      legEntries.push({ input, min: lMin, max: lMax });
      const legText = `${legLabel} (${lMin}..${lMax}) `;
      const legNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
        ? StudioPrompts.renderRichGameText(h, legText)
        : [legText];
      const legPresets = numericPresetValues(lMin, lMax, leg.max !== undefined);
      const legPresetBar = legPresets.length
        ? h("div", { class: "human-numeric-presets", role: "group", "aria-label": `Quick values for ${legLabel}` },
            legPresets.map((chip) => h("button", {
              type: "button",
              class: "human-numeric-preset",
              disabled: state.submitting,
              onclick: () => {
                input.value = String(chip.value);
                updateJointState();
              }
            }, chip.label)))
        : null;
      legsBox.append(h("div", { class: "human-numeric" },
        h("label", null, ...legNodes, input),
        legPresetBar));
    });
    panel.append(totalStatusEl, legsBox);
    updateJointState();
  } else if (hasScalarNumeric) {
    scalarMin = ctx.numeric_min !== undefined ? Number(ctx.numeric_min) : 0;
    scalarMax = ctx.numeric_max !== undefined ? Number(ctx.numeric_max) : 99;
    numericInput = h("input", { type: "number", min: String(scalarMin), max: String(scalarMax), value: String(scalarMin), "aria-label": "Choose a number" });
    const updateScalarState = () => {
      if (confirmButton) {
        const chosenCount = state.selectedOptions.length;
        const validSel = chosenCount >= minSel && chosenCount <= maxSel;
        confirmButton.disabled = state.submitting || !validSel || !isScalarValid();
      }
    };
    numericInput.addEventListener("input", updateScalarState);
    const immediateScalarSubmit = options.length === 0 && minSel === 0 && maxSel === 0;
    const scalarPresets = numericPresetValues(scalarMin, scalarMax, ctx.numeric_max !== undefined);
    const scalarPresetBar = scalarPresets.length
      ? h("div", { class: "human-numeric-presets", role: "group", "aria-label": "Quick values" },
          scalarPresets.map((chip) => h("button", {
            type: "button",
            class: "human-numeric-preset",
            disabled: state.submitting,
            onclick: () => {
              numericInput.value = String(chip.value);
              updateScalarState();
              if (immediateScalarSubmit && !state.submitting) {
                const body = { decision_id: pending.decision_id, selected_option_ids: [], ordering: [] };
                if (dc === "multi_amount") body.numeric_choices = [chip.value];
                else body.numeric_choice = chip.value;
                submitHumanChoice(body);
              }
            }
          }, chip.label)))
      : null;
    panel.append(h("div", { class: "human-numeric" },
      h("label", null, `Value (${scalarMin}..${scalarMax}) `, numericInput),
      scalarPresetBar));
  }

  if (isSingleImmediate && dc === "priority") {
    const passOpt = options.find((opt) => opt.option_type === "pass_priority");
    if (passOpt) {
      const panelPassHold = Boolean(
        state.holdToConfirm &&
        typeof StudioTurnBar !== "undefined" &&
        StudioTurnBar.isCriticalPassWindow &&
        StudioTurnBar.isCriticalPassWindow(pending)
      );
      const onPassClick = () => submitHumanChoice({
        decision_id: pending.decision_id,
        selected_option_ids: [passOpt.option_id],
        ordering: []
      });
      const panelPassBtn = h("button", {
        type: "button",
        class: `primary${panelPassHold ? " hold-confirm-btn" : ""}`,
        disabled: state.submitting,
        onclick: typeof bindHoldToConfirmButton === "function" ? null : onPassClick
      }, "Pass priority");
      if (typeof bindHoldToConfirmButton === "function") {
        bindHoldToConfirmButton(panelPassBtn, panelPassHold, onPassClick);
      }
      panel.append(h("div", { class: "human-actions", role: "group", "aria-label": "Pass priority" }, panelPassBtn));
    }
    const listEl = h("div", { class: "human-options" });
    const otherOpts = options.filter((opt) => opt.option_type !== "pass_priority");
    const groups = new Map();
    for (const opt of otherOpts) {
      const grpKey = resolvePriorityOptionType(opt);
      if (!groups.has(grpKey)) groups.set(grpKey, []);
      groups.get(grpKey).push(opt);
    }
    const orderedKeys = [...groups.keys()].sort((a, b) => {
      const ia = PRIORITY_GROUP_ORDER.indexOf(a);
      const ib = PRIORITY_GROUP_ORDER.indexOf(b);
      if (ia !== -1 && ib !== -1) return ia - ib;
      if (ia !== -1) return -1;
      if (ib !== -1) return 1;
      return 0;
    });
    for (const grpKey of orderedKeys) {
      const members = groups.get(grpKey) || [];
      const grpTitle = OPTION_TYPES[grpKey] || grpKey || "Action";
      listEl.append(h("div", { class: "human-opt-group", role: "group", "aria-label": grpTitle, "data-option-type": grpKey },
        h("div", { class: "human-opt-group-title" }, grpTitle),
        members.map((opt) => {
          const text = localizeActionText(opt.label || opt.option_id);
          const rich = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
            ? StudioPrompts.renderRichGameText(h, text)
            : [text];
          return h("button", {
            type: "button",
            class: "human-opt",
            disabled: state.submitting,
            onclick: () => submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [opt.option_id], ordering: [] })
          }, ...rich);
        })));
    }
    if (otherOpts.length) panel.append(listEl);
    return;
  }

  if (isSingleImmediate) {
    if (dc === "trigger_order") {
      panel.append(h("div", { class: "human-counter" }, "Choose the next trigger (it is put on the stack next)"));
    }
    const listEl = h("div", { class: "human-options", role: "group", "aria-label": groupLabel });
    for (const opt of options) {
      const text = localizeActionText(opt.label || opt.option_id);
      const rich = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
        ? StudioPrompts.renderRichGameText(h, text)
        : [text];
      listEl.append(h("button", {
        type: "button",
        class: "human-opt legal-target",
        disabled: state.submitting,
        onclick: () => submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [opt.option_id], ordering: [] })
      }, ...rich));
    }
    if (options.length) panel.append(listEl);
    if (minSel === 0) {
      const skipLabel = dc === "declare_blocker" ? "Do not block" : dc === "declare_attacker" ? "Do not attack" : "Skip (choose 0)";
      panel.append(h("div", { class: "human-actions" },
        h("button", {
          type: "button",
          class: "primary",
          disabled: state.submitting,
          onclick: () => submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [], ordering: [] })
        }, skipLabel)));
    }
    return;
  }

  const chosenCount = state.selectedOptions.length;
  if (options.length || maxSel > 0) {
    panel.append(h("div", { class: "human-counter" }, `${chosenCount} of ${maxSel} chosen (at least ${minSel})`));
  }
  const listEl = h("div", { class: "human-options", role: "group", "aria-label": groupLabel });
  for (const opt of options) {
    const optId = String(opt.option_id);
    const active = state.selectedOptions.includes(optId);
    const text = localizeActionText(opt.label || optId);
    const rich = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
      ? StudioPrompts.renderRichGameText(h, text)
      : [text];
    listEl.append(h("button", {
      type: "button",
      class: `human-opt legal-target${active ? " selected" : ""}`,
      "aria-pressed": active ? "true" : "false",
      disabled: state.submitting,
      onclick: () => toggleOption(optId)
    }, active ? "✓ " : "", ...rich));
  }
  if (options.length) panel.append(listEl);

  const validCount = chosenCount >= minSel && chosenCount <= maxSel && isJointValid() && isScalarValid();
  const confirmLabel = !hasNumeric && minSel === 0 && chosenCount === 0
    ? (dc === "declare_attacker" ? "Do not attack" : dc === "declare_blocker" ? "Do not block" : "Confirm (0 chosen)")
    : "Confirm selection";
  confirmButton = h("button", {
    type: "button",
    class: "primary",
    disabled: state.submitting || !validCount,
    onclick: () => {
      const body = { decision_id: pending.decision_id, selected_option_ids: [...state.selectedOptions], ordering: [] };
      if (hasJointNumeric) {
        const parsed = legEntries.map((entry) => parseStrictInt(entry.input.value));
        if (parsed.some((val) => val === null) || !isJointValid()) return;
        body.numeric_choices = parsed;
      } else if (numericInput) {
        const val = parseStrictInt(numericInput.value);
        if (val === null || !isScalarValid()) return;
        if (dc === "multi_amount") body.numeric_choices = [val];
        else body.numeric_choice = val;
      }
      submitHumanChoice(body);
    }
  }, confirmLabel);
  panel.append(h("div", { class: "human-actions" }, confirmButton));
}

function renderBridgeBanner() {
  const banner = $("bridge-status");
  if (!banner) return;
  const header = state.header;
  if (!header || header.covered_by_sealed_epoch) {
    banner.hidden = true;
    banner.textContent = "";
    return;
  }
  const jarShort = header.bridge_jar_sha256 ? String(header.bridge_jar_sha256).slice(0, 12) : "–";
  banner.textContent = `BRIDGE_AHEAD_OF_QUALIFICATION · Bridge JAR ${jarShort} · Status ${header.bridge_qualification_state || "unknown"} (not covered by the sealed epoch)`;
  banner.title = banner.textContent;
  banner.hidden = false;
}

function renderOwnCombat(frame, atLiveTail) {
  const box = $("own-combat");
  if (!box) return;
  // the ledger is cleaned up only at the live end; a rewind just hides the box (play_p1a.js)
  const view = StudioPlayP1a.ownCombatView(state.ownCombat, frame, Boolean(atLiveTail), state.interactive);
  state.ownCombat = view.ledger;
  box.textContent = "";
  if (!view.visible) {
    box.hidden = true;
    return;
  }
  box.append(
    h("div", { class: "own-combat-title" }, state.ownCombat.label),
    h("ul", { class: "own-combat-list" }, state.ownCombat.entries.map((entry) => {
      let txt = String(entry.text || "");
      if (txt.endsWith(": not blocked") && typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt) {
        const prefix = txt.slice(0, -": not blocked".length);
        txt = `${StudioPrompts.localizePrompt(prefix, "declare_blockers")}: not blocked`;
      } else {
        txt = localizeActionText(txt);
      }
      return h("li", null, ...(typeof StudioPrompts !== "undefined"
        ? StudioPrompts.renderRichGameText(h, txt)
        : [txt]));
    }))
  );
  box.hidden = false;
}

function computeCurrentCombatPreview(frame, atLiveTail) {
  if (typeof StudioCombatPreviewUX === "undefined" || !StudioCombatPreviewUX.evaluateCombatPreview || !frame) {
    state.combatPreview = null;
    return null;
  }
  const latestFrame = Array.isArray(state.frames) && state.frames.length ? state.frames[state.frames.length - 1] : null;
  const preview = StudioCombatPreviewUX.evaluateCombatPreview(frame, atLiveTail ? state.pendingDecision : null, {
    selectedOptions: state.selectedOptions,
    ownCombat: state.ownCombat,
    hoveredTarget: state.hoveredTarget,
    drag: state.drag,
    seatName,
    isLand: typeof isLand === "function" ? isLand : null,
    facts: state.facts,
    fallbackCombat: atLiveTail && latestFrame && latestFrame.combat && latestFrame.turn === frame.turn && latestFrame.phase === "combat" ? latestFrame.combat : null
  });
  state.combatPreview = preview;
  return preview;
}

function clashObjectIds(clash) {
  if (!clash) return [];
  const ids = [];
  if (clash.attackerId) ids.push(String(clash.attackerId));
  if (Array.isArray(clash.blockers)) {
    for (const b of clash.blockers) {
      if (b && b.blockerId) ids.push(String(b.blockerId));
    }
  }
  return ids;
}

function highlightClashTiles(ids, active) {
  const table = typeof $ === "function" ? $("table") : null;
  if (!table || !table.querySelectorAll) return;
  const want = new Set(Array.isArray(ids) ? ids.map(String) : []);
  if (!want.size) return;
  for (const el of table.querySelectorAll("[data-object-id]")) {
    const id = el.dataset && el.dataset.objectId ? String(el.dataset.objectId) : "";
    if (!id || !want.has(id)) continue;
    if (active) el.classList.add("clash-hover");
    else el.classList.remove("clash-hover");
  }
}

function renderCombatPreview(preview) {
  const box = $("combat-preview");
  if (!box) return;
  box.textContent = "";
  if (!preview || !preview.visible) {
    box.hidden = true;
    box.className = "combat-preview";
    return;
  }
  const uncertain = preview.certainty === "uncertain";
  box.className = `combat-preview ${uncertain ? "uncertain" : "certain"}`;
  const badgeText = uncertain ? "⚠️ With uncertainties" : "✓ Clear from open information";
  box.append(
    h("div", { class: "combat-preview-head" },
      h("span", { class: "combat-preview-title" }, "Combat preview (Oracle's Eye)"),
      h("span", { class: `combat-preview-badge ${uncertain ? "uncertain" : "certain"}` }, badgeText)
    )
  );
  if (preview.uncertaintyReasons && preview.uncertaintyReasons.length) {
    box.append(
      h("p", { class: "combat-preview-warn" }, preview.uncertaintyReasons.slice(0, 3).join(" · "))
    );
  }
  const seatChips = Object.values(preview.seatEffects || {})
    .filter((eff) => eff && (eff.delta !== 0 || !eff.certain))
    .map((eff) => {
      const sign = eff.delta > 0 ? `+${eff.delta}` : String(eff.delta);
      const cls = `combat-life-chip${eff.lethal ? " lethal" : (eff.delta > 0 ? " gain" : (eff.delta < 0 ? " loss" : ""))}`;
      const lifePart = eff.currentLife !== null
        ? `${eff.currentLife} → ${eff.newLife} (${eff.certain ? "" : "≈ "}${sign})`
        : `${eff.certain ? "" : "≈ "}${sign} life`;
      return h("span", { class: cls }, `${eff.label}: ${eff.delta !== 0 ? lifePart : "open (uncertainty)"}${eff.lethal ? " · Lethal" : ""}`);
    });
  if (seatChips.length) {
    box.append(h("div", { class: "combat-preview-seats" }, ...seatChips));
  }
  box.append(
    h("ul", { class: "combat-preview-list" }, preview.clashes.map((clash) => {
      const ids = clashObjectIds(clash);
      const rowProps = { class: `combat-preview-row${clash.staged ? " staged" : ""}` };
      if (ids.length) {
        rowProps.tabIndex = 0;
        rowProps.onmouseenter = () => highlightClashTiles(ids, true);
        rowProps.onmouseleave = () => highlightClashTiles(ids, false);
        rowProps.onfocusin = () => highlightClashTiles(ids, true);
        rowProps.onfocusout = () => highlightClashTiles(ids, false);
      }
      return h("li", rowProps,
        h("div", null, `${clash.staged ? "[Selected] " : ""}${clash.summaryText}`),
        clash.reasons && clash.reasons.length
          ? h("div", { class: "combat-preview-row-note" }, `Uncertain: ${clash.reasons.join("; ")}`)
          : null
      );
    }))
  );
  box.hidden = false;
}

function refreshCombatPreviewLive() {
  const atLiveTail = state.interactive && state.running && state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1);
  const frame = atLiveTail ? pilotStateToFrame(state.pendingDecision) : shownFrame();
  if (!frame) {
    state.combatPreview = null;
    renderCombatPreview(null);
    return;
  }
  const preview = computeCurrentCombatPreview(frame, atLiveTail);
  renderCombatPreview(preview);
}

function clearStagedHand() {
  state.stagedHand = null;
  state.autoPayPlan = null;
  state.keepStageOnCancel = false;
  render();
}
function startStagedCast(info, useAutoPay) {
  const pending = state.pendingDecision;
  if (!pending || state.submitting) return;
  const optId = info && info.primaryOptionId;
  if (!optId || !offeredOption(optId)) {
    toast("This card is not offered as a legal option in the current decision.");
    return;
  }
  const sourceObjectIds = info.manaPreview && Array.isArray(info.manaPreview.sourceObjectIds)
    ? info.manaPreview.sourceObjectIds
    : [];
  const plannedSources = info.manaPreview && Array.isArray(info.manaPreview.plannedSources)
    ? info.manaPreview.plannedSources.map((s) => ({ objectId: s.objectId, assigned: s.assigned || null }))
    : [];
  state.stagedHand = {
    name: info.name,
    objectId: info.objectId,
    optionIds: info.optionIds || [optId],
    sourceObjectIds,
    plannedSources,
    manaCost: info.manaPreview ? info.manaPreview.manaCost : "",
    plannedNames: info.manaPreview ? info.manaPreview.plannedSources.map((s) => s.name) : [],
    cancelNote: null
  };
  state.autoPayPlan = useAutoPay
    ? { active: true, stagedName: info.name, stagedObjectId: info.objectId, sourceObjectIds, plannedSources, stepCount: 0 }
    : null;
  state.autoPayAttempt = null;
  submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [optId], ordering: [] });
}
function maybeAutoPayMana(pending) {
  if (!pending || pending.decision_class !== "mana_payment") return false;
  const plan = state.autoPayPlan;
  if (!plan || !plan.active || state.submitting) return false;
  if (pending.decision_id === state.autoPayAttempt) return false;
  if (plan.stepCount >= 16) {
    plan.active = false;
    toast("Auto-mana stopped (step limit) — please choose the remaining mana manually.");
    return false;
  }
  const planned = Array.isArray(plan.plannedSources) && plan.plannedSources.length ? plan.plannedSources : plan.sourceObjectIds;
  const nextId = typeof StudioHandUX !== "undefined" && StudioHandUX.nextAutoPayOptionId
    ? StudioHandUX.nextAutoPayOptionId(pending, planned)
    : null;
  if (!nextId || !offeredOption(nextId)) {
    plan.active = false;
    toast("Auto-mana needs your choice among the offered mana sources.");
    return false;
  }
  plan.stepCount += 1;
  state.autoPayAttempt = pending.decision_id;
  submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [nextId], ordering: [] });
  return true;
}
function triggerCancelManaPayment() {
  const pending = state.pendingDecision;
  if (!pending || state.submitting) return;
  const cancelOpt = typeof StudioHandUX !== "undefined" && StudioHandUX.findCancelManaOption
    ? StudioHandUX.findCancelManaOption(pending)
    : null;
  if (!cancelOpt || !cancelOpt.option_id) {
    toast("The engine offers no cancellation of this payment.");
    return;
  }
  state.autoPayPlan = null;
  state.keepStageOnCancel = true;
  const sourceTitle = (pending.source_object && pending.source_object.name) || pending.source || "Spell";
  if (!state.stagedHand) {
    state.stagedHand = { name: sourceTitle, objectId: null, optionIds: [], sourceObjectIds: [], plannedSources: [], manaCost: "", plannedNames: [] };
  }
  state.stagedHand.cancelNote = typeof StudioHandUX !== "undefined" && StudioHandUX.CANCEL_PAYMENT_HINT
    ? StudioHandUX.CANCEL_PAYMENT_HINT
    : "Payment taken back — the spell stays in staging; sources can be chosen again.";
  submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [cancelOpt.option_id], ordering: [] });
}
function renderManaStageBar(frame, atLiveTail) {
  const bar = $("mana-stage-bar");
  if (!bar) return;
  bar.textContent = "";
  const pending = atLiveTail && state.interactive && state.running ? state.pendingDecision : null;
  const inManaPay = Boolean(pending && pending.decision_class === "mana_payment");
  const staged = state.stagedHand;
  if (!staged && !inManaPay) {
    bar.hidden = true;
    return;
  }
  const pendingSrcName = pending && ((pending.source_object && pending.source_object.name) || pending.source);
  const titleText = staged ? staged.name : (pendingSrcName || "Pay mana");
  bar.dataset.mode = inManaPay ? "pay" : "stage"; // the board bar offers the cancellation of a payment, too
  const costText = staged && staged.manaCost ? ` ${staged.manaCost}` : "";
  const titleNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, `${titleText}${costText}`)
    : [`${titleText}${costText}`];
  let sourceSummary = "Choose a payment offered by the engine, or cancel cleanly.";
  if (staged && staged.cancelNote && !inManaPay) {
    sourceSummary = staged.cancelNote;
  } else if (staged && staged.plannedNames && staged.plannedNames.length) {
    sourceSummary = `Mana preview (untapped sources): ${staged.plannedNames.join(", ")}`;
  }
  const actions = h("div", { class: "mana-stage-actions" });
  if (inManaPay) {
    const cancelOpt = typeof StudioHandUX !== "undefined" && StudioHandUX.findCancelManaOption
      ? StudioHandUX.findCancelManaOption(pending)
      : null;
    const stagedPlanned = staged && Array.isArray(staged.plannedSources) && staged.plannedSources.length
      ? staged.plannedSources
      : (staged ? staged.sourceObjectIds : []);
    const autoStepId = typeof StudioHandUX !== "undefined" && StudioHandUX.nextAutoPayOptionId
      ? StudioHandUX.nextAutoPayOptionId(pending, stagedPlanned)
      : null;
    if (autoStepId && offeredOption(autoStepId)) {
      actions.append(h("button", {
        type: "button",
        class: "primary",
        disabled: state.submitting,
        onclick: () => submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [autoStepId], ordering: [] })
      }, "Pay auto-mana step"));
    }
    if (cancelOpt) {
      const cancelBtnLabel = typeof StudioHandUX !== "undefined" && StudioHandUX.CANCEL_PAYMENT_LABEL
        ? StudioHandUX.CANCEL_PAYMENT_LABEL
        : "Take back payment";
      actions.append(h("button", {
        type: "button",
        disabled: state.submitting,
        title: "Keyboard: Z",
        onclick: triggerCancelManaPayment
      }, cancelBtnLabel), h("span", { class: "muted" }, "Key Z"));
    }
  } else if (staged && pending && pending.decision_class === "priority" && state.humanSeats.includes(pending.seat)) {
    const liveInfo = (snapshotStore().annotation(frame, "handClassified") || []).find((c) => (staged.objectId && c.objectId === staged.objectId) || c.name === staged.name);
    if (liveInfo && liveInfo.primaryOptionId && offeredOption(liveInfo.primaryOptionId)) {
      actions.append(
        h("button", {
          type: "button",
          class: "primary",
          disabled: state.submitting,
          onclick: () => startStagedCast(liveInfo, true)
        }, "Cast spell (auto-mana)"),
        h("button", {
          type: "button",
          disabled: state.submitting,
          onclick: () => startStagedCast(liveInfo, false)
        }, "Pay manually")
      );
    }
    actions.append(h("button", { type: "button", onclick: clearStagedHand }, "Close staging"));
  }
  bar.append(
    h("span", { class: "mana-stage-title" }, "Staging:", ...titleNodes),
    h("span", { class: "mana-stage-sources" }, sourceSummary),
    actions
  );
  bar.hidden = false;
}
function handCardTile(name, index, info, atLiveTail) {
  const fact = state.facts[name] || null;
  const costText = fact && typeof fact.mana_cost === "string" ? fact.mana_cost : "";
  const costNodes = costText && typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, costText)
    : (costText ? [costText] : []);
  const typeText = fact && fact.type_line ? fact.type_line.split("//")[0].trim() : "";
  const ptText = fact && (fact.power !== null && fact.power !== undefined || fact.toughness !== null && fact.toughness !== undefined)
    ? `${fact.power ?? "?"}/${fact.toughness ?? "?"}`
    : null;
  const playability = info ? info.status : "waiting";
  const isPlayableNow = Boolean(atLiveTail && info && info.playableNow && !state.submitting && !state.ff.on);
  const badgeCls = `hand-play-badge ${playability}`;
  const visibleName = name === "(verdeckt)" ? "Face-down" : name;
  const hasMultipleOptions = Boolean(info && Array.isArray(info.optionIds) && info.optionIds.length > 1);
  const handPlayLabel = hasMultipleOptions
    ? "Choose action"
    : (info && info.actionKind === "play_land" ? "Play land" : "To mana preview / cast");
  const zoomBtn = h("button", {
    type: "button",
    class: "hand-zoom-btn",
    title: `Enlarge ${visibleName} (right-click / Z)`,
    "aria-label": `Enlarge ${visibleName}`,
    onclick: (event) => {
      event.preventDefault();
      event.stopPropagation();
      showCardZoom(name, {
        handInfo: info,
        zoneLabel: "Hand",
        onPlay: isPlayableNow ? () => onHandCardActivate(info, true, zoomBtn) : null,
        playLabel: handPlayLabel
      });
    }
  }, "🔍");
  const artFace = state.noImage.has(name) || name === "(verdeckt)"
    ? h("div", { class: "nocard" }, visibleName)
    : namedImage(name, visibleName);
  const art = h("div", { class: "hand-card-art" }, artFace);
  const body = h("div", { class: "hand-card-body" },
    h("div", { class: "hand-card-head" },
      h("span", { class: "hand-card-name" }, visibleName),
      costNodes.length ? h("span", { class: "hand-card-cost" }, ...costNodes) : null),
    typeText ? h("div", { class: "hand-card-type" }, typeText) : null,
    h("div", { class: "hand-card-state" },
      h("span", { class: badgeCls, title: info ? info.reasonText : "" }, `${info ? info.badgeIcon : ""} ${info ? info.badgeLabel : ""}`.trim()),
      ptText ? h("span", { class: "hand-card-pt" }, ptText) : null));
  const handDragCfg = typeof StudioDragTargetUX !== "undefined"
    ? StudioDragTargetUX.classifyHandDrag(info, state.pendingDecision, atLiveTail, state.submitting, Boolean(state.ff && state.ff.on))
    : { draggable: false };
  const mainBtn = h("button", {
    type: "button",
    class: "hand-card-main",
    draggable: false,
    "aria-label": `${visibleName} — ${info ? `${info.badgeLabel}: ${info.reasonText}` : "Hand card"}`,
    title: handDragCfg.draggable ? `${visibleName}: ${info.reasonText} (or drag onto the battlefield)` : (info ? `${visibleName}: ${info.reasonText}` : visibleName),
    onclick: (event) => {
      if (event.shiftKey || Date.now() < state.suppressNextClickUntil) return;
      onHandCardActivate(info, atLiveTail);
    }
  }, art, body);
  const cardEl = h("div", {
    class: "hand-card",
    "data-object-id": info && info.objectId ? info.objectId : null,
    "data-playability": playability,
    "data-reason-class": info && info.reasonClass ? info.reasonClass : null,
    "data-draggable": handDragCfg.draggable ? "1" : null
  }, mainBtn, zoomBtn);
  if (handDragCfg.draggable) {
    bindPointerDrag(cardEl, () => {
      const cfg = StudioDragTargetUX.classifyHandDrag(info, state.pendingDecision, isAtLiveTail(), state.submitting, Boolean(state.ff && state.ff.on));
      if (cfg.draggable) cfg.info = info;
      return cfg;
    });
  }
  const getZoomMeta = () => ({
    handInfo: info,
    zoneLabel: "Hand",
    onPlay: isPlayableNow ? () => onHandCardActivate(info, true, cardEl) : null,
    playLabel: handPlayLabel
  });
  bindCardZoom(mainBtn, name, getZoomMeta);
  bindCardZoom(cardEl, name, getZoomMeta);
  bindHoldToRead(cardEl, name, getZoomMeta);
  return cardEl;
}
function onHandCardActivate(info, atLiveTail, anchor) {
  if (!info) return;
  const rawIds = Array.isArray(info.optionIds) && info.optionIds.length
    ? info.optionIds
    : (info.primaryOptionId ? [info.primaryOptionId] : []);
  const offeredIds = [...new Set(rawIds.map(String))].filter((id) => Boolean(offeredOption(id)));
  if (atLiveTail && info.playableNow && offeredIds.length > 1) {
    let anchorEl = anchor || null;
    if (!anchorEl && info.objectId && typeof document !== "undefined" && document.querySelectorAll) {
      for (const el of document.querySelectorAll("#hand .hand-card[data-object-id]")) {
        if (el.dataset && el.dataset.objectId === info.objectId) {
          anchorEl = el;
          break;
        }
      }
    }
    const pendingDecisionId = state.pendingDecision.decision_id;
    openBoardMenu(
      anchorEl,
      { mode: "immediate", options: menuOptionsForIds(offeredIds) },
      info.objectId ? `hand:${info.objectId}` : null,
      info.name || "Card",
      (optionId) => {
        if (!state.pendingDecision || state.pendingDecision.decision_id !== pendingDecisionId || state.submitting || !offeredOption(optionId)) {
          toast("The engine does not offer this option right now.");
          return;
        }
        submitHumanChoice({ decision_id: pendingDecisionId, selected_option_ids: [optionId], ordering: [] });
      }
    );
    return;
  }
  if (atLiveTail && info.playableNow && offeredIds.length === 1) {
    const singleId = offeredIds[0];
    if (info.actionKind === "play_land") {
      submitHumanChoice({ decision_id: state.pendingDecision.decision_id, selected_option_ids: [singleId], ordering: [] });
      return;
    }
    const preview = info.manaPreview;
    if (info.actionKind === "cast_spell" && preview && preview.hasCost) {
      state.stagedHand = {
        name: info.name,
        objectId: info.objectId,
        optionIds: offeredIds,
        sourceObjectIds: preview.sourceObjectIds || [],
        plannedSources: (preview.plannedSources || []).map((s) => ({ objectId: s.objectId, assigned: s.assigned || null })),
        manaCost: preview.manaCost || "",
        plannedNames: (preview.plannedSources || []).map((s) => s.name),
        cancelNote: null
      };
      render();
      return;
    }
    submitHumanChoice({ decision_id: state.pendingDecision.decision_id, selected_option_ids: [singleId], ordering: [] });
    return;
  }
  toast(`${info.name}: ${info.reasonText}`);
}
// Near-hand dock (#1936, MP-06 partial form): the command zone stays fixed on the left of the
// hand fan and the castable tray on its right; both live OUTSIDE the scrolling #hand element, so
// scrolling a large hand never moves them. All data comes from StudioHandUX.buildNearHandDock —
// a frame join over this frame's zone arrays and the engine's legal_options (#1933 Q4); the page
// adds no zone or playability information of its own. Commander tax honesty (#1169): the dock shows
// the tax only when the engine published it (pilot_state.commander_status[].commander_tax);
// without it the dock says "Commander tax unknown" — a "+N tax" figure is never derived from the
// cast count here.
function renderNearHandDock(handOwner, handSeat, frame, atLiveTail) {
  const commandEl = $("near-command");
  const trayEl = $("castable-tray");
  if (!commandEl && !trayEl) return;
  const pending = atLiveTail && state.pendingDecision
    && (state.pendingDecision.seat === handSeat || state.pendingDecision.acting_for_seat === handSeat)
    && state.pendingDecision.decision_class === "priority"
    ? state.pendingDecision
    : null;
  const legalOptions = pending && Array.isArray(pending.legal_options) ? pending.legal_options : [];
  const commanderInfo = frame && frame.commanders && frame.commanders[handSeat] ? frame.commanders[handSeat] : { commanders: [] };
  const dockData = typeof StudioHandUX !== "undefined" && StudioHandUX.buildNearHandDock
    ? StudioHandUX.buildNearHandDock(handOwner, legalOptions, commanderInfo.commanders)
    : { command: [], castables: [] };
  if (commandEl) {
    commandEl.textContent = "";
    commandEl.hidden = !dockData.command.length;
    if (dockData.command.length) {
      commandEl.append(h("div", { class: "zone-title" }, "Command zone"));
      const tiles = h("div", { class: "cards" });
      for (const entry of dockData.command) {
        if (entry.name) tiles.append(cardTile(entry.name, { small: true, objectId: entry.objectId }));
      }
      commandEl.append(tiles);
      for (const entry of dockData.command) {
        commandEl.append(h("div", {
          class: "near-command-tax",
          title: entry.taxKnown
            ? "Commander tax as published by the rules engine: extra generic mana for the next cast from the command zone."
            : "The engine did not publish a commander tax for this commander: the page does not work it out."
        }, `${entry.name || "?"}: ${entry.casts === null ? "Casts unknown" : `${entry.casts}× cast from the command zone`} · ${entry.taxKnown ? `Commander tax: +${entry.tax}` : "Commander tax unknown"}`));
      }
    }
  }
  if (trayEl) {
    trayEl.textContent = "";
    trayEl.hidden = !dockData.castables.length;
    if (dockData.castables.length) {
      trayEl.append(h("div", { class: "zone-title" }, "Playable from exile / graveyard"));
      for (const entry of dockData.castables) {
        const btn = h("button", {
          type: "button",
          class: "castable-card",
          "data-object-id": entry.objectId,
          "data-zone": entry.zone,
          title: `${entry.name || "?"} — playable from ${entry.zoneLabel.toLowerCase()}, as offered by the engine`,
          onclick: (event) => {
            if (!pending) return;
            const rawIds = Array.isArray(entry.optionIds) && entry.optionIds.length
              ? entry.optionIds
              : (entry.primaryOptionId ? [entry.primaryOptionId] : []);
            const offered = [...new Set(rawIds.map(String))].filter((id) => Boolean(offeredOption(id)));
            if (offered.length > 1) {
              const pendingDecisionId = pending.decision_id;
              openBoardMenu(
                event.currentTarget,
                { mode: "immediate", options: menuOptionsForIds(offered) },
                null,
                entry.name || "Card",
                (optionId) => {
                  if (!state.pendingDecision || state.pendingDecision.decision_id !== pendingDecisionId || state.submitting || !offeredOption(optionId)) {
                    toast("The engine does not offer this option right now.");
                    return;
                  }
                  submitHumanChoice({ decision_id: pendingDecisionId, selected_option_ids: [optionId], ordering: [] });
                }
              );
            } else if (offered.length === 1) {
              submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [offered[0]], ordering: [] });
            }
          }
        },
          h("span", { class: "pill castable-zone-pill", "data-zone": entry.zone }, entry.zoneLabel),
          h("span", { class: "castable-name" }, entry.name || "?"));
        trayEl.append(btn);
      }
    }
  }
}
function renderHandDock(handOwner, handSeat, revealedNote, frame, atLiveTail) {
  const dock = $("hand-dock");
  const titleEl = $("hand-title");
  const summaryEl = $("hand-summary");
  const handEl = $("hand");
  if (!handEl) return;
  if (typeof StudioHandUX !== "undefined" && StudioHandUX.hideHandPortal) StudioHandUX.hideHandPortal();
  const names = handOwner && Array.isArray(handOwner.hand) ? handOwner.hand : [];
  const ids = handOwner && Array.isArray(handOwner.hand_ids) ? handOwner.hand_ids : [];
  const isControlledHand = Boolean(
    atLiveTail &&
    state.pendingDecision &&
    state.humanSeats.includes(state.pendingDecision.seat) &&
    Number.isInteger(state.pendingDecision.acting_for_seat) &&
    state.pendingDecision.acting_for_seat === handSeat &&
    state.pendingDecision.acting_for_seat !== state.pendingDecision.seat
  );
  const isHumanOwn = state.humanSeats.includes(handSeat) || isControlledHand;
  const ownTurnNow = Boolean(frame && frame.active_seat === handSeat && isHumanOwn);
  if (dock) dock.classList.toggle("own-turn", ownTurnNow);
  if (dock) dock.classList.toggle("controlling-turn", isControlledHand);
  if (titleEl) titleEl.textContent = `Hand of ${seatName(handSeat)}${revealedNote}`;
  handEl.className = "cards hand-fan";
  handEl.textContent = "";

  const classified = typeof StudioHandUX !== "undefined" && StudioHandUX.classifyHandCards
    ? StudioHandUX.classifyHandCards(names, ids, {
        pendingDecision: atLiveTail ? state.pendingDecision : null,
        frame,
        handSeat,
        humanSeats: state.humanSeats,
        facts: state.facts,
        lastOwnPriority: atLiveTail ? state.lastOwnPriority : null,
        stagedObjectId: state.stagedHand ? state.stagedHand.objectId : null
      })
    : [];
  if (frame) snapshotStore().annotate(frame, "handClassified", classified);

  if (summaryEl) {
    summaryEl.textContent = "";
    if (isControlledHand) summaryEl.append(h("span", { class: "pill controlled-hand", "data-controlled-seat": String(handSeat) }, `Controlling ${seatName(handSeat)}'s hand`));
    summaryEl.append(h("span", { class: "pill" }, `${names.length} cards`));
    if (handOwner && handOwner.hand_outdated) summaryEl.append(h("span", { class: "pill warn", title: "Your hand has changed. The page shows the new cards with your next decision." }, "changed"));
    const playableCount = classified.filter((c) => c.status === "playable").length;
    const blockedCount = classified.filter((c) => c.status === "blocked").length;
    if (isHumanOwn && names.length) {
      if (playableCount > 0) summaryEl.append(h("span", { class: "pill good" }, `${playableCount} playable`));
      if (blockedCount > 0) summaryEl.append(h("span", { class: "pill warn" }, `${blockedCount} blocked`));
    }
    summaryEl.append(h("span", { class: "muted" }, "Right-click / Shift+click / Z = card zoom"));
  }

  renderManaStageBar(frame, atLiveTail);
  if (typeof renderNearHandDock === "function") renderNearHandDock(handOwner, handSeat, frame, atLiveTail);

  if (!names.length) {
    handEl.append(h("span", { class: "muted" }, handOwner && handOwner.hand ? "empty" : "not visible"));
  } else {
    names.forEach((name, at) => {
      const info = classified[at] || { name, objectId: ids[at] || null, status: "waiting", badgeIcon: "", badgeLabel: "Hand", reasonText: "Hand card" };
      handEl.append(handCardTile(name, at, info, atLiveTail));
    });
  }
  if (typeof StudioHandUX !== "undefined") {
    if (StudioHandUX.bindHandScrolling) StudioHandUX.bindHandScrolling(handEl, summaryEl, names.length, { window, document });
    if (StudioHandUX.bindHandHover) StudioHandUX.bindHandHover(handEl, { window, document });
  }
}

let lastKeyActivateAt = 0;
function bindHoldToConfirmButton(btn, requireHold, onConfirm) {
  if (!btn || typeof btn.addEventListener !== "function") {
    if (btn) btn.onclick = () => { if (!state.submitting) onConfirm(); };
    return;
  }
  if (!requireHold) {
    btn.addEventListener("click", () => { if (!state.submitting) onConfirm(); });
    return;
  }
  btn.dataset.holdRequired = "1";
  let timer = 0;
  let completed = false;
  const resetHold = () => {
    clearTimeout(timer);
    timer = 0;
    btn.classList.remove("holding");
  };
  btn.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || btn.disabled || state.submitting) return;
    completed = false;
    btn.classList.add("holding");
    timer = setTimeout(() => {
      completed = true;
      resetHold();
      if (!state.submitting) onConfirm();
    }, 420);
  });
  btn.addEventListener("pointerup", resetHold);
  btn.addEventListener("pointerleave", resetHold);
  btn.addEventListener("pointercancel", resetHold);
  btn.addEventListener("contextmenu", (event) => {
    if (btn.classList.contains("holding")) event.preventDefault();
  });
  btn.addEventListener("click", (event) => {
    if (completed) {
      completed = false;
      return;
    }
    // Keyboard activation (Enter / Space on focused button after recent keydown) passes directly.
    if (event.detail === 0 && Date.now() - lastKeyActivateAt < 1000) {
      lastKeyActivateAt = 0;
      if (!state.submitting) onConfirm();
      return;
    }
    event.preventDefault();
    toast("Critical window: hold briefly to pass (or press Space).", 2400);
  });
}

function renderPhaseBar(frame, atLiveTail) {
  const bar = $("phase-bar");
  if (!bar) return;
  if (typeof StudioTurnBar === "undefined") { bar.hidden = true; return; }
  bar.textContent = "";
  // at the newest step the page is live, also while another person (and not this page) decides
  const isAtLive = frame ? Boolean(atLiveTail) || state.index >= Math.max(0, state.frames.length - 1) : true;
  const pending = atLiveTail && state.interactive && state.running ? state.pendingDecision : null;
  const timeline = StudioTurnBar.buildPhaseTimeline(frame);
  const waitInfo = StudioTurnBar.buildWaitingInfo(frame, pending, {
    seatName,
    classLabelOf: (c) => CLASSES[c] || c,
    humanSeats: state.humanSeats,
    running: state.running,
    interactive: state.interactive,
    atLiveTail: isAtLive,
    waitingForSeat: state.waitingForSeat
  });
  const track = h("div", { class: "phase-track", role: "list", "aria-label": "Phases of the turn" });
  for (const phase of timeline.phases) {
    const activeSub = phase.steps.find((s) => s.active);
    const subLabel = activeSub && activeSub.label !== phase.label ? activeSub.label : null;
    track.append(h("div", {
      class: `phase-node ${phase.state}`,
      role: "listitem",
      "aria-current": phase.state === "active" ? "step" : null,
      title: phase.steps.map((s) => s.label).join(" · ")
    },
      h("span", null, phase.label),
      phase.state === "active" && subLabel ? h("span", { class: "phase-step-badge" }, subLabel) : null));
  }
  const waitCls = `waiting-banner ${waitInfo.isHumanWaiting ? "human" : waitInfo.waitingSeat !== null ? "other" : ""}`.trim();
  const waitBox = h("div", { class: "phase-waiting" },
    timeline.turn !== null ? h("span", { class: "pill" }, `Turn ${timeline.turn}`) : null,
    h("span", { class: waitCls, "data-waiting-seat": waitInfo.waitingSeat !== null ? String(waitInfo.waitingSeat) : "" }, waitInfo.bannerText));
  // MP-22 (#1947): the passing-torch compass sits in the free space of the phase bar (the controls
  // row keeps its width): ring + arrow only, no numerals
  if (viewLayout.compass) bar.append(track, viewLayout.compass, waitBox); else bar.append(track, waitBox);
  bar.hidden = false;
}

// These jumps only scroll the sidebar and move focus. They never answer a decision.
function focusPlayRail(target) {
  const rail = $("side-body");
  if (!rail || !target || target.hidden || rail.clientHeight <= 0) return;
  rail.scrollTop += target.getBoundingClientRect().top - rail.getBoundingClientRect().top;
  target.focus({ preventScroll: true });
}

function renderPlayLiveCommand() {
  const bar = $("play-live-command");
  if (!bar) return;
  const panel = $("human-decision");
  const context = $("play-live-context");
  const prompt = $("play-live-prompt");
  const decisionBtn = $("play-jump-decision");
  const stackBtn = $("play-jump-stack");
  // The strip exists only where partie.css shows it; below that viewport the
  // buttons are display:none, so they must not keep keyboard focus either.
  const desktop = typeof window === "undefined" || !window.matchMedia
    || window.matchMedia("(min-width: 1200px) and (min-height: 800px)").matches;
  const visible = desktop && Boolean($("game")?.classList.contains("fixed-overview")) && state.running;
  const lostConnection = state.pollFailures >= POLL_FAILURES_BEFORE_BANNER;
  // One failed poll already makes the shown frame possibly stale: the strip
  // stops presenting its question as current until a poll succeeds again.
  const staleFrame = state.pollFailures > 0;
  const current = staleFrame ? null : playSeatDecision();
  syncSeatDecision(current);
  const pending = visible ? current : null;
  const stackReady = visible && Boolean($("stack")?.querySelector('[data-stack-order="1"]'));
  const focus = document.activeElement;
  bar.hidden = !visible;
  decisionBtn.hidden = !pending;
  stackBtn.hidden = !stackReady;
  bar.classList.toggle("is-awaiting", Boolean(pending));
  const recorded = state.index < Math.max(0, state.frames.length - 1);
  const label = lostConnection ? "Connection lost · last received frame"
    : state.submitting ? "Sending your answer…"
    : state.ff.on ? "Fast-forward in progress"
    : isHumanSpectator() ? "Spectating"
    : staleFrame ? "Connection interrupted · last received frame"
    : pending ? `Your decision · ${seatName(pending.seat)} · ${CLASSES[pending.decision_class] || pending.decision_class}`
    : recorded ? "Viewing a recorded frame"
    : "No decision for you · last received frame";
  if (context.textContent !== label) context.textContent = label;
  const text = pending && (typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
    ? StudioPrompts.localizePrompt(pending, pending.decision_class)
    : pending.prompt) || "";
  if (prompt.textContent !== text) prompt.textContent = text;
  if (prompt.title !== text) prompt.title = text;
  prompt.hidden = !text;
  if ((focus === decisionBtn && !pending) || (focus === stackBtn && !stackReady)) {
    // Retire focus from a jump that just vanished (stale frame, narrow
    // resize, deleted game) to a visible passive target, never to <body>.
    const target = visible ? context
      : state.running && panel && !panel.hidden ? panel : $("game-menu-btn");
    if (target) {
      if (target === panel) panel.tabIndex = -1;
      target.focus({ preventScroll: true });
    }
  }
}

function renderDecisionBar(frame, atLiveTail) {
  const bar = $("decision-bar");
  if (!bar) return;
  bar.textContent = "";
  const pending = atLiveTail && state.interactive && state.running && !isHumanSpectator() ? state.pendingDecision : null;
  if (!pending || state.ff.on || typeof StudioTurnBar === "undefined") {
    bar.hidden = true;
    return;
  }
  const action = StudioTurnBar.buildPrimaryAction(pending, state.selectedOptions, frame, { holdToConfirm: state.holdToConfirm });
  if (!action) { bar.hidden = true; return; }
  const btnCls = [
    "decision-primary-btn",
    !action.nothingLeft && "primary",
    action.nothingLeft && "nothing-left",
    action.requireHold && "critical-hold hold-confirm-btn"
  ].filter(Boolean).join(" ");
  const btn = h("button", {
    type: "button",
    id: "decision-primary-btn",
    "data-kind": action.kind,
    class: btnCls,
    disabled: Boolean(state.submitting || action.disabled)
  }, action.label);
  const executePrimary = () => {
    if (action.kind === "pass_priority" || action.kind === "option") {
      if (action.optionId && offeredOption(action.optionId)) {
        submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [action.optionId], ordering: [] });
      }
      return;
    }
    if (action.kind === "confirm_selection") {
      if (!state.selectedOptions.every((id) => offeredOption(id))) {
        toast("The engine does not offer this selection right now.");
        return;
      }
      submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [...state.selectedOptions], ordering: [] });
      return;
    }
    if (action.kind === "confirm_order") {
      submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [], ordering: [...state.orderList] });
      return;
    }
    if (action.kind === "focus_panel") {
      const target = $("human-decision") && $("human-decision").querySelector("input:not([disabled]), button:not([disabled])");
      if (target) target.focus();
    }
  };
  bindHoldToConfirmButton(btn, Boolean(action.requireHold), executePrimary);

  const meta = h("div", { class: "decision-bar-meta" },
    h("div", { class: "decision-bar-state" },
      h("span", null, `${seatName(pending.seat)} · ${CLASSES[pending.decision_class] || pending.decision_class}`),
      action.nothingLeft ? h("span", { class: "pill good", "data-nothing-left": "1" }, "Nothing left to do") : null,
      action.requireHold ? h("span", { class: "pill warn" }, "Hold-to-Confirm active") : null),
    h("div", { class: "decision-bar-hint" }, action.hintText));
  bar.append(meta, btn);
  bar.hidden = false;
}

// #1904: display-only grouping of identical abilities on the stack. The group key is built
// ONLY from fields the frame itself publishes for each stack object (bridge redactor:
// object_id, name, face_down, controller_id — XmageFullGameStateRedactor) as projected by
// StudioPlayP1a.buildStackRail: the controller id, the verbatim published name (for an
// ability that is the engine text "stack ability (<label>)", source included exactly where
// the engine prints it) and the published targets. Nothing is parsed out of the text and no
// source identity is guessed — the frame publishes no source-object id for stack objects,
// so a group states only: this published label appears N times for the same controller with
// the same published targets. Only consecutive runs are grouped, so the visible order stays
// exactly the engine's order; spells and face-down objects always keep their own row, and
// the underlying rail list is never changed.
function stackGroupKey(item) {
  if (!item || !item.isAbility || item.faceDown) return null;
  if (!item.name || !item.controllerId) return null;
  const targets = Array.isArray(item.targets) ? item.targets.join("\u0001") : "";
  return [item.controllerId, item.name, targets].join("\u0000");
}
function groupStackRail(rail) {
  const groups = [];
  for (const item of Array.isArray(rail) ? rail : []) {
    const key = stackGroupKey(item);
    const last = groups[groups.length - 1];
    if (key && last && last.key === key) last.items.push(item);
    else groups.push({ key, items: [item] });
  }
  return groups;
}

function highlightStackSource(objectId, active) {
  if (!objectId) return;
  const table = typeof $ === "function" ? $("table") : null;
  if (!table || !table.querySelectorAll) return;
  const want = String(objectId);
  for (const el of table.querySelectorAll("[data-object-id]")) {
    const id = el.dataset && el.dataset.objectId ? String(el.dataset.objectId) : "";
    if (id !== want) continue;
    if (active) el.classList.add("stack-source-hover");
    else el.classList.remove("stack-source-hover");
  }
}

function renderStackRail(frame, atLiveTail) {
  const stack = $("stack");
  if (!stack) return;
  stack.textContent = "";
  const countBadge = $("stack-count");
  const pilotState = atLiveTail && state.pendingDecision && state.pendingDecision.pilot_state
    ? state.pendingDecision.pilot_state
    : {
        players: (frame.players || []).map((p, idx) => ({ seat: p.seat, player_id: `s${p.seat}` })),
        stack: (frame.stack || []).map((name, at) => ({
          name: name === "(verdeckt)" ? null : name,
          face_down: name === "(verdeckt)",
          object_id: (frame.stack_ids || [])[at] || null,
          controller_id: Array.isArray(frame.stack_controllers) && Number.isInteger(frame.stack_controllers[at])
            ? `s${frame.stack_controllers[at]}`
            : null,
        }))
      };
  const rawRail = StudioPlayP1a.buildStackRail(pilotState, seatName);
  const rail = typeof StudioBoardUX !== "undefined" && StudioBoardUX.annotateStackRail
    ? StudioBoardUX.annotateStackRail(rawRail, state.facts)
    : rawRail;
  if (countBadge) countBadge.textContent = rail.length ? `(${rail.length})` : "";
  const summary = $("stack-top");
  if (summary) {
    // The pinned readout is display-only, from the exact same normalized first entry
    // as the tab. No fallback to a lower item or any face-down name.
    const top = rail[0];
    const label = top ? top.displayName : Array.isArray(pilotState.stack) ? "Stack empty" : "Stack not reported";
    const controller = top ? `Controller: ${top.controllerLabel || "unknown"}` : "";
    const key = JSON.stringify([label, controller]);
    if (summary.dataset.stackKey !== key) {
      summary.dataset.stackKey = key;
      summary.replaceChildren(
        h("span", { class: "stack-top-heading" }, "Top of stack"),
        h("strong", { class: "stack-top-name", title: label }, label)
      );
      if (controller) summary.append(h("span", { class: "stack-top-controller", title: controller }, controller));
    }
  }
  // Scale Theatre STACK WAR (MP-27, #1952): published depth >= 4 from >= 2 seats gilds the
  // rail and dims the table by 15 %; the resolution ladder caps at 5 steps. The pentatonic
  // resolution tone belongs to the MP-16 audio engine and is deliberately not faked here.
  const war = typeof StudioBoardUX !== "undefined" && StudioBoardUX.stackWarState
    ? StudioBoardUX.stackWarState(rail)
    : { active: false, depth: rail.length, seatCount: 0, ladder: 0 };
  if (stack.classList) stack.classList.toggle("stack-war", war.active);
  // The dim class rides on #game, not on #table: renderView owns #table's className
  // (grid mode), and the seat panels below it are the dim targets.
  const gameEl = $("game");
  if (gameEl && gameEl.classList) gameEl.classList.toggle("stack-war-dim", war.active);
  // The banner is a status element of its own, beside the list: a role="list" holds list items only.
  const warBanner = $("stack-war-banner");
  if (warBanner) {
    warBanner.hidden = !war.active;
    warBanner.textContent = war.active
      ? `⚔ STACK WAR · Depth ${war.depth} · ${war.seatCount} seats · ${"●".repeat(war.ladder)}${"○".repeat(5 - war.ladder)}`
      : "";
  }
  if (typeof StudioStackRail !== "undefined") StudioStackRail.applyTab(StudioStackRail.chooseTab(rail.length, state.sideTab || null));
  const showExpand = typeof StudioStackRail !== "undefined" && StudioStackRail.needsExpand && StudioStackRail.needsExpand(rail);
  if (!showExpand && state.stackExpanded) state.stackExpanded = false;
  if (stack.classList) stack.classList.toggle("stack-rail-expanded", Boolean(showExpand && state.stackExpanded));
  if (!rail.length) {
    stack.append(h("span", { class: "muted" }, "empty"));
    return;
  }
  if (showExpand) {
    stack.append(h("button", {
      type: "button",
      class: "stack-expand-btn",
      "aria-expanded": state.stackExpanded ? "true" : "false",
      onclick: () => { state.stackExpanded = !state.stackExpanded; renderStackRail(frame, atLiveTail); }
    }, state.stackExpanded ? `Collapse full stack (${rail.length})` : `Expand full stack (${rail.length})`));
  }
  for (const group of groupStackRail(rail)) {
    const item = group.items[0];
    const groupCount = group.items.length;
    const cardZoomName = item.zoomCardName || (!item.faceDown && !item.isAbility && item.name ? item.name : null);
    const ctrlChip = typeof StudioStackRail !== "undefined" && StudioStackRail.controllerChip
      ? StudioStackRail.controllerChip(item)
      : (item.controllerLabel ? { label: item.controllerLabel, seatClass: Number.isInteger(item.controllerSeat) ? `s${item.controllerSeat}` : "muted" } : null);
    const body = h("div", { class: "stack-item-body" },
      h("div", { class: "stack-item-head" },
        item.orderLabel ? h("span", { class: "stack-order-badge" }, item.orderLabel) : (item.isTop && h("span", { class: "pill warn" }, "Top")),
        item.kindLabel ? h("span", { class: "pill" }, item.kindLabel) : null,
        ctrlChip ? h("span", { class: `stack-controller-chip ${ctrlChip.seatClass}`, title: `Controller: ${ctrlChip.label}` }, ctrlChip.label) : null,
        h("span", { class: "stack-item-name" }, item.displayName),
        groupCount > 1 ? h("span", { class: "pill stack-group-count", "data-group-count": String(groupCount) }, `×${groupCount}`) : null,
        cardZoomName && typeof showCardZoom === "function" && h("button", {
          type: "button",
          class: "zoom-mini-btn",
          title: `Enlarge ${cardZoomName}`,
          "aria-label": `Enlarge ${cardZoomName}`,
          onclick: (event) => { event.stopPropagation(); showCardZoom(cardZoomName, { zoneLabel: "Stack" }); }
        }, "🔍")),
      item.controllerLabel && h("div", { class: "stack-item-meta" }, `Source / controller: ${item.controllerLabel}`),
      h("div", { class: "stack-item-targets" }, `Target: ${item.targetSummary || (item.targetsPublished ? item.targets.join(", ") : "no target published")}`)
    );
    const tile = item.isAbility
      ? null
      : cardTile(item.faceDown ? "(verdeckt)" : item.name, { small: true, objectId: item.objectId });
    const rowProps = {
      class: `stack-item${item.isTop ? " top" : ""} ${typeof StudioStackRail !== "undefined" ? StudioStackRail.edgeClass(item.controllerSeat) : ""}`.trim(),
      role: "listitem",
      "data-stack-order": String(item.orderNumber || ""),
      "data-stack-object-id": item.objectId || null,
      "data-stack-group-count": groupCount > 1 ? String(groupCount) : null,
      onclick: cardZoomName && typeof showCardZoom === "function"
        ? (event) => {
            if (event && event.shiftKey) return;
            if (event && event.target && event.target.closest && event.target.closest("button")) return;
            showCardZoom(cardZoomName, { zoneLabel: "Stack" });
          }
        : null
    };
    if (item.objectId) {
      rowProps.tabIndex = 0;
      rowProps.onmouseenter = () => highlightStackSource(item.objectId, true);
      rowProps.onmouseleave = () => highlightStackSource(item.objectId, false);
      rowProps.onfocusin = () => highlightStackSource(item.objectId, true);
      rowProps.onfocusout = () => highlightStackSource(item.objectId, false);
    }
    const rowEl = h("div", rowProps, tile, body);
    if (cardZoomName && typeof bindCardZoom === "function") bindCardZoom(rowEl, cardZoomName, () => ({ zoneLabel: "Stack" }));
    stack.append(rowEl);
  }
}

// Scale Theatre mega-hit shockwave (MP-27, #1952): when the displayed frame advances by
// exactly one step and a seat lost >= 15 life or gained >= 10 permanents between the two
// published frames, one canvas shockwave (< 250 ms) fires at that seat's panel. Jumps of
// more than one frame (scrubbing, fast-forward) never fire it; reduced-motion neither.
let shockwaveRunning = false;
function noteScaleFrame(frame) {
  const prev = state.fxFrame;
  state.fxFrame = { gameId: state.gameId, index: state.index, frame };
  if (!prev || prev.gameId !== state.gameId || prev.index + 1 !== state.index || !prev.frame || prev.frame === frame) return;
  if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.detectMegaHit) return;
  const hits = StudioBoardUX.detectMegaHit(prev.frame.players, frame.players);
  if (hits.length) fireShockwave(hits[0].seat);
}
function fireShockwave(seat) {
  if (shockwaveRunning) return;
  if (typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const canvas = $("fx-canvas");
  const panel = document.querySelector(`[data-seat="${seat}"]`);
  if (!canvas || !panel || !canvas.getContext) return;
  const rect = panel.getBoundingClientRect();
  // The ring belongs to its seat: radius and centre come from the panel, and the drawing is
  // clipped to the panel as well, so it never reaches the neighbouring seats.
  const ring = typeof StudioBoardUX !== "undefined" && StudioBoardUX.shockwaveRing ? StudioBoardUX.shockwaveRing(rect) : null;
  if (!ring) return;
  const { cx, cy } = ring;
  canvas.width = window.innerWidth;
  canvas.height = window.innerHeight;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const gold = (getComputedStyle(document.documentElement).getPropertyValue("--gold") || "").trim() || "#d4af37";
  shockwaveRunning = true;
  const started = performance.now();
  const duration = 240;
  const maxR = ring.maxR;
  const step = (nowMs) => {
    const t = (nowMs - started) / duration;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (t >= 1) {
      shockwaveRunning = false;
      return;
    }
    ctx.save();
    ctx.beginPath();
    ctx.rect(rect.left, rect.top, rect.width, rect.height);
    ctx.clip();
    ctx.beginPath();
    ctx.arc(cx, cy, Math.max(1, maxR * t), 0, Math.PI * 2);
    ctx.globalAlpha = 0.85 * (1 - t);
    ctx.strokeStyle = gold;
    ctx.lineWidth = 3 * (1 - t) + 1;
    ctx.stroke();
    ctx.restore();
    requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// Draws the page and notes what it drew (#1578): the follow loop compares StudioFollow.viewKey of
// the state with the note and skips a drawing that would show the same again.
function render() {
  renderView();
  state.renderedKey = StudioFollow.viewKey(viewState());
}
function viewState() {
  return {
    gameId: state.gameId, revision: state.revision, frames: state.frames.length, index: state.index,
    running: state.running, interactive: state.interactive,
    pendingDecisionId: state.pendingDecision ? state.pendingDecision.decision_id : null,
    handsRevealed: state.handsRevealed, canConcede: state.canConcede,
    resultStatus: state.result ? state.result.status || "?" : null,
    fastForward: state.ff.on, autoPassAttempt: state.autoPassAttempt, submitting: state.submitting,
    playing: state.playing, focusSeat: state.focusSeat
  };
}
function buildResultErrorCard(result) {
  if (typeof StudioUI !== "undefined" && StudioUI.renderErrorCard && StudioUI.classifyError) {
    return StudioUI.renderErrorCard(
      StudioUI.classifyError(result, { context: "game" }),
      {
        newGame: () => { newGame(); },
        retry: () => { if (state.gameId) void openGame(state.gameId); },
        deleteGame: () => { const btn = $("delete-game"); if (btn) btn.click(); },
        gamesList: async () => {
          try {
            await listGames(state.gameId);
            focusGameList();
          } catch (error) {
            toast(`Game list not reachable: ${formatPlayError(error)}`);
          }
        },
      }
    );
  }
  return h("div", { class: "banner" }, endText());
}
let engineStartBusy = null;
let engineStartControlsLocked = false;
function syncEngineStartBusy(waiting) {
  const ctrls = [$("speed"), $("pass-once"), $("pass-continue"), $("pass-to-my-turn")];
  if (!waiting) {
    if (engineStartBusy) {
      engineStartBusy.stop();
      engineStartBusy = null;
    }
    if (engineStartControlsLocked && typeof StudioUI !== "undefined" && StudioUI.setControlsBusy) {
      StudioUI.setControlsBusy(ctrls, false);
      engineStartControlsLocked = false;
    }
    return null;
  }
  if (!engineStartControlsLocked && typeof StudioUI !== "undefined" && StudioUI.setControlsBusy) {
    StudioUI.setControlsBusy(ctrls, true);
    engineStartControlsLocked = true;
  }
  if (!engineStartBusy && typeof StudioUI !== "undefined" && StudioUI.createBusyView) {
    // No stage list: the start request reports no phases, so the view names only what is
    // true — the engine is starting and the table appears with the first decision. The
    // elapsed-time badge of the busy view is the one real progress signal there is.
    engineStartBusy = StudioUI.createBusyView({
      id: "engine-start-busy",
      title: "XMage engine starting …",
      stages: [
        { afterSec: 0, text: "The engine is starting — a cold start can take up to a minute. The table appears as soon as the first decision is available." },
      ],
      lines: 3,
    });
  }
  return engineStartBusy;
}
const POSTGAME_OUTCOMES = {
  won: "Won",
  lost: "Lost",
  draw: "Draw",
  incomplete: "Incomplete",
};
function buildReplaceCardHref(cardName, revisionId) {
  return `index.html?replace=${encodeURIComponent(cardName || "")}&revision=${encodeURIComponent(revisionId || "")}`;
}
function formatPostgameDuration(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(Number(seconds))) return "unknown";
  const total = Math.max(0, Math.round(Number(seconds)));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return mins > 0 ? `${mins} min ${secs} s` : `${secs} s`;
}
function postgameDataClassBadge(dataClass) {
  if (dataClass === StudioCohort.PLAYED) {
    return h("span", {
      class: "pill good postgame-data-class",
      title: "Played by a human (PLAYED_GAME): counts in no simulation figure.",
    }, "PLAYED_GAME · Played game");
  }
  if (dataClass === StudioCohort.SIMULATED) {
    return h("span", {
      class: "pill warn postgame-data-class",
      title: "Simulated game (SIMULATED_RESULT): AI on all seats.",
    }, "SIMULATED_RESULT · Simulated");
  }
  return h("span", {
    class: "pill warn postgame-data-class",
    title: "The origin of this game is unknown.",
  }, dataClass || StudioCohort.UNKNOWN);
}
function renderPostgameCardList(title, cards, revisionId) {
  const list = Array.isArray(cards) ? cards : [];
  return h("div", { class: "postgame-card-section" },
    h("h4", null, `${title} (${list.length})`),
    list.length
      ? h("ul", { class: "postgame-card-list" },
          list.map((card) =>
            h("li", { class: "postgame-card-item" },
              h("span", { class: "postgame-card-name" }, card),
              " ",
              h("a", {
                class: "postgame-replace-link",
                href: buildReplaceCardHref(card, revisionId),
              }, "Replace this card →"))))
      : h("p", { class: "muted" }, "None"));
}
// Bold-UX C4 (#2031): the match report inside the postgame sheet — winner stage, end
// balance, arch-enemy line, key moments and the report actions. The model is
// StudioBoardUX.buildMatchReport: pure projections of the recorded frames plus the
// commander end state frozen while the game was watched live (state.liveCommanders).
// A game opened from the list has no frozen end state, so its commander columns read
// "not recorded" — never a value loaded or invented afterwards. Without the model
// (node harnesses lift this file without board_ux.js) the sheet keeps its plain form.
function renderMatchReport(postgame, gameId) {
  if (typeof StudioBoardUX === "undefined" || typeof StudioBoardUX.buildMatchReport !== "function") return null;
  const frames = Array.isArray(state.frames) ? state.frames : [];
  const infos = frames.map((frame) =>
    typeof StudioBoardUX.classifyLogEntry === "function"
      ? StudioBoardUX.classifyLogEntry(frame, answer(frame), state.facts)
      : null);
  const tableSeats = Array.isArray(postgame.table_seats) ? postgame.table_seats : [];
  const commanderNamesBySeat = {};
  const deckBySeat = {};
  for (const row of tableSeats) {
    if (!row || !Number.isInteger(row.seat)) continue;
    if (Array.isArray(row.commanders) && row.commanders.length) commanderNamesBySeat[row.seat] = row.commanders;
    if (typeof row.deck_id === "string" && row.deck_id) deckBySeat[row.seat] = row.deck_id;
  }
  const commandersEnd = state.liveCommandersGameId && state.liveCommandersGameId === gameId
    ? state.liveCommanders
    : null;
  if (commandersEnd) {
    for (const [seatKey, info] of Object.entries(commandersEnd)) {
      const seat = Number(seatKey);
      if (!Number.isInteger(seat) || commanderNamesBySeat[seat]) continue;
      const names = (info && Array.isArray(info.commanders) ? info.commanders : [])
        .map((entry) => (entry ? entry.name : null))
        .filter((name) => typeof name === "string" && name && name !== "?");
      if (names.length) commanderNamesBySeat[seat] = names;
    }
  }
  const report = StudioBoardUX.buildMatchReport(
    frames, infos, commandersEnd, commanderNamesBySeat, seatName, postgame.recorded_lost_seats,
  );
  const turnsText = postgame.total_turns !== null && postgame.total_turns !== undefined
    ? String(postgame.total_turns)
    : "unknown";
  const durationText = formatPostgameDuration(postgame.duration_seconds);
  const stageMeta = h("div", { class: "match-stage-meta" }, `Turns: ${turnsText} · Duration: ${durationText}`);

  const winners = Array.isArray(postgame.winner_seats)
    ? postgame.winner_seats.filter((seat) => Number.isInteger(seat))
    : [];
  let stage;
  if (winners.length) {
    const winnerNodes = winners.map((seat) => {
      const names = commanderNamesBySeat[seat] || [];
      const artName = names.length ? names[0] : null;
      let art = null;
      if (artName && !state.noImage.has(artName)) {
        art = h("img", { class: "match-stage-art", alt: artName, loading: "lazy", referrerpolicy: "no-referrer", src: `/img-name?name=${encodeURIComponent(artName)}` });
        art.addEventListener("error", () => {
          state.noImage.add(artName);
          art.remove();
        });
      }
      return h("div", { class: "match-stage-winner" },
        art,
        h("div", { class: "match-stage-text" },
          h("span", { class: "match-stage-label" }, "Winner"),
          h("span", { class: "match-stage-name" }, names.length ? names.join(" + ") : seatName(seat)),
          h("span", { class: "match-stage-seat" }, seatName(seat))));
    });
    stage = h("div", { class: "match-stage" }, ...winnerNodes, stageMeta);
  } else {
    stage = h("div", { class: "match-stage" },
      h("div", { class: "match-stage-text" },
        h("span", { class: "match-stage-label" }, "Result"),
        // a cancelled or failed game has no winner either, but it is not a draw
        h("span", { class: "match-stage-name" }, postgame.outcome === "incomplete" ? "Not finished — no result" : "Draw — no winner")),
      stageMeta);
  }

  const pairList = (entries, renderEntry) => (entries.length
    ? h("ul", { class: "match-pair-list" }, entries.map(renderEntry))
    : h("span", { class: "muted" }, "none"));
  const balanceRows = report.balance.map((row) => {
    const names = commanderNamesBySeat[row.seat] || [];
    const commanderLabel = names.length ? names.join(" + ") : (deckBySeat[row.seat] || "—");
    const takenCell = row.taken === null
      ? h("span", { class: "muted" }, "not recorded")
      : pairList(row.taken, (hit) => h("li", null, `${hit.total} from ${hit.fromName} (${seatName(hit.fromSeat)})`));
    const dealtCell = row.dealt === null
      ? h("span", { class: "muted" }, "not recorded")
      : pairList(row.dealt, (hit) => h("li", null, `${hit.total} to ${seatName(hit.toSeat)} (${hit.fromName})`));
    let eliminationText;
    if (row.elimination.state === "out") {
      eliminationText = row.elimination.turn !== null && row.elimination.turn !== undefined
        ? `Out #${row.elimination.order} · Turn ${row.elimination.turn}`
        : `Out #${row.elimination.order}`;
    } else if (row.elimination.state === "out_unordered") {
      eliminationText = "Out · order not recorded";
    } else if (row.elimination.state === "not_recorded") {
      eliminationText = "not recorded";
    } else {
      eliminationText = "In at the end";
    }
    return h("tr", null,
      h("td", null, seatName(row.seat)),
      h("td", null, commanderLabel),
      h("td", null, row.life === null ? "not recorded" : String(row.life)),
      h("td", null, takenCell),
      h("td", null, dealtCell),
      h("td", null, eliminationText));
  });
  const balance = h("div", { class: "match-balance-section" },
    h("h4", null, "End balance"),
    h("table", { class: "match-balance" },
      h("thead", null, h("tr", null,
        h("th", null, "Seat"),
        h("th", null, "Commander"),
        h("th", null, "Life"),
        h("th", null, "Commander damage taken"),
        h("th", null, "Commander damage dealt"),
        h("th", null, "Elimination"))),
      h("tbody", null, ...balanceRows)));

  const archEnemy = report.archEnemy
    ? h("p", { class: "match-archenemy" },
        `Arch-enemy of the game: ${report.archEnemy.fromName} (${seatName(report.archEnemy.fromSeat)}) dealt ${report.archEnemy.total} commander damage to ${seatName(report.archEnemy.toSeat)}.`)
    : null;

  const momentItems = report.moments.map((moment) => {
    const lines = [];
    if (moment.kind === "clash") {
      if (moment.lethal) lines.push("Lethal clash");
      if (moment.largestStack) {
        const stackTrigger = (moment.triggers || []).find((trigger) => trigger.kind === "stack");
        if (stackTrigger) lines.push(`Largest stack · ${stackTrigger.peak} on the stack`);
      }
      lines.push(...(moment.lines || []));
    } else {
      lines.push(moment.label);
    }
    const turnText = moment.turn !== null && moment.turn !== undefined ? `Turn ${moment.turn}` : "Turn unknown";
    const jump = Number.isInteger(moment.index)
      ? h("button", {
          type: "button",
          class: "match-moment-jump",
          onclick: () => {
            if (typeof StudioReplay === "undefined" || !StudioReplay.isReplayAvailable(state)) return;
            setPlaying(false);
            go(moment.index);
            const sheet = $("postgame-sheet");
            if (sheet && sheet.classList) sheet.classList.remove("match-report");
          },
        }, "Replay at this moment")
      : null;
    return h("li", { class: "match-moment" },
      h("div", { class: "match-moment-lines" },
        h("span", { class: "match-moment-turn" }, turnText),
        lines.map((line) => h("span", { class: "match-moment-line" }, line))),
      jump);
  });
  const moments = report.moments.length
    ? h("div", { class: "match-moments-section" },
        h("h4", null, "Key moments"),
        h("ul", { class: "match-moments" }, ...momentItems))
    : null;

  // first in the report, so that the way back to the table never has to be scrolled to
  // a game with friends goes on in the lobby, where everybody sits down again
  const withFriends = Boolean(state.header && state.header.private_seats);
  const actions = h("div", { class: "match-actions" },
    withFriends ? h("a", { class: "match-rematch button-link", href: "freunde.html" }, "Back to the lobby") : h("button", {
      type: "button",
      class: "match-rematch",
      onclick: () => { if (typeof rematchLastTable === "function") void rematchLastTable(); },
    }, "Rematch"),
    h("a", {
      class: "match-export",
      href: `/api/games/${encodeURIComponent(gameId)}/export`,
      download: `${gameId}.json`,
    }, "Export game record (JSON)"),
    h("button", {
      type: "button",
      class: "match-close",
      onclick: () => {
        const sheet = $("postgame-sheet");
        if (sheet && sheet.classList) sheet.classList.remove("match-report");
      },
    }, "Close report"),
    h("button", {
      type: "button",
      class: "match-open",
      onclick: () => {
        const sheet = $("postgame-sheet");
        if (sheet && sheet.classList) sheet.classList.add("match-report");
      },
    }, "Open report"));

  return h("div", { class: "match-report-body" }, actions, stage, balance, archEnemy, moments, renderRecordedDamage(postgame.recorded_damage));
}
function renderRecordedDamage(rows) {
  const panel = h("details", { class: "postgame-notes" }, h("summary", {}, "Recorded damage to players"));
  if (!Array.isArray(rows) || !rows.length) {
    panel.append(h("p", { class: "muted" }, Array.isArray(rows)
      ? "No player damage recorded."
      : "Damage log unavailable for this game."));
    return panel;
  }
  const headings = ["Recipient", "Source", "Type", "Damage", "Hits"];
  const head = h("thead", {}, h("tr", {}, headings.map((label) => h("th", { scope: "col" }, label))));
  const body = h("tbody", {}, rows.map((row) => h("tr", {},
    h("td", {}, Number.isInteger(row.seat) ? seatName(row.seat) : "Unknown seat"),
    h("td", {}, row.source || "Unknown source"),
    h("td", {}, row.combat === true ? "Combat" : row.combat === false ? "Noncombat" : "Unknown"),
    h("td", {}, String(row.amount)),
    h("td", {}, String(row.events)))));
  panel.append(
    h("p", { class: "muted" }, "XMage events grouped by recipient, public source name and damage type."),
    h("div", { class: "table-wrap" }, h("table", {}, head, body)));
  return panel;
}
function renderPostgameSheet(postgame, container) {
  const box = container || $("postgame-sheet");
  if (!box) return;
  if (!postgame) {
    box.hidden = true;
    box.replaceChildren();
    if (box.classList) box.classList.remove("match-report");
    return;
  }
  const gameId = postgame.game_id || state.gameId || "";
  const dataClass = postgame.data_class || StudioCohort.UNKNOWN;
  const outcomeKey = postgame.outcome || "incomplete";
  const outcomeText = POSTGAME_OUTCOMES[outcomeKey] || outcomeKey;
  const jarFull = postgame.bridge_jar_sha256 ? String(postgame.bridge_jar_sha256) : "";
  const jarShort = jarFull ? jarFull.slice(0, 12) : "–";
  const epochText = postgame.bridge_qualification_state
    || (state.header && state.header.covered_by_sealed_epoch ? "sealed" : "unknown");
  const turnsText = postgame.total_turns !== null && postgame.total_turns !== undefined
    ? String(postgame.total_turns)
    : "unknown";
  const durationText = formatPostgameDuration(postgame.duration_seconds);
  const clicksText = postgame.human_clicks !== null && postgame.human_clicks !== undefined
    ? String(postgame.human_clicks)
    : "unknown";

  const drawn = Array.isArray(postgame.cards_drawn) ? postgame.cards_drawn : [];
  const cast = Array.isArray(postgame.cards_cast) ? postgame.cards_cast : [];
  const leftInHand = Array.isArray(postgame.cards_left_in_hand) ? postgame.cards_left_in_hand : [];
  const cardChoices = [...new Set([...drawn, ...cast, ...leftInHand])];
  const notes = Array.isArray(postgame.notes) ? postgame.notes : [];

  const cardSelect = h("select", { class: "postgame-note-card", "aria-label": "Card for the note (optional)" },
    h("option", { value: "" }, "(General note without a card)"),
    cardChoices.map((card) => h("option", { value: card }, card)));
  const noteInput = h("textarea", {
    class: "postgame-note-text",
    rows: "2",
    placeholder: "Note on the game or a card …",
    "aria-label": "Note text",
  });
  const saveBtn = h("button", { type: "submit", class: "primary postgame-note-save" }, "Save note");
  const noteForm = h("form", {
    class: "postgame-note-form",
    onsubmit: async (event) => {
      if (event && typeof event.preventDefault === "function") event.preventDefault();
      const text = String(noteInput.value || "").trim();
      if (!text) {
        toast("Please enter a note text first.");
        return;
      }
      if (!gameId) return;
      saveBtn.disabled = true;
      try {
        const body = { note_text: text };
        if (cardSelect.value) body.card_name = cardSelect.value;
        await api(`/api/games/${encodeURIComponent(gameId)}/notes`, "POST", body);
        noteInput.value = "";
        await loadPostgameSheet(gameId, box);
        toast("Note saved.");
      } catch (error) {
        toast(`Note could not be saved: ${formatPlayError(error)}`);
      } finally {
        saveBtn.disabled = false;
      }
    },
  },
    h("div", { class: "postgame-note-fields" }, cardSelect, noteInput, saveBtn));

  const notesList = notes.length
    ? h("ul", { class: "postgame-notes-list" },
        notes.map((note) => {
          const ts = note.created_at ? String(note.created_at).slice(0, 16).replace("T", " ") : "";
          return h("li", { class: "postgame-note-item" },
            h("div", { class: "postgame-note-meta" },
              note.card_name ? h("b", null, note.card_name) : h("span", { class: "muted" }, "General"),
              note.action_hint ? h("span", { class: "pill warn" }, note.action_hint) : null,
              ts ? h("span", { class: "muted" }, ts) : null),
            h("div", { class: "postgame-note-body" }, note.note_text || ""));
        }))
    : h("p", { class: "muted" }, "No notes on this game yet.");

  const matchReport = postgame.finished ? renderMatchReport(postgame, gameId) : null;

  const children = [
    h("div", { class: "postgame-head" },
      h("h3", null, "Postgame sheet"),
      postgameDataClassBadge(dataClass)),
    h("div", { class: "postgame-meta" },
      h("span", { class: "postgame-stat" }, `Result: ${outcomeText}`),
      h("span", { class: "postgame-stat", title: jarFull ? `Bridge JAR SHA-256: ${jarFull}` : "" }, `Bridge JAR: ${jarShort}`),
      h("span", { class: "postgame-stat" }, `Epoch: ${epochText}`),
      h("span", { class: "postgame-stat" }, `Turns: ${turnsText}`),
      h("span", { class: "postgame-stat" }, `Duration: ${durationText}`),
      h("span", { class: "postgame-stat" }, `Own clicks: ${clicksText}`)),
    matchReport || renderRecordedDamage(postgame.recorded_damage),
    renderPostgameCardList("Drawn", drawn, postgame.revision_id),
    renderPostgameCardList("Cast", cast, postgame.revision_id),
    renderPostgameCardList("Left in hand", leftInHand, postgame.revision_id),
    h("div", { class: "postgame-notes" },
      h("h4", null, `Notes (${notes.length})`),
      notesList,
      noteForm),
  ];
  const safeChildren = typeof StudioUI !== "undefined" && StudioUI.kids ? StudioUI.kids(...children) : children.filter(Boolean);
  box.replaceChildren(...safeChildren);
  if (box.dataset) box.dataset.gameId = gameId;
  // Bold-UX C4 (#2031): a finished game with a report opens as the full view over the
  // table; "Close report" in the report drops the class and the sheet stays in the rail.
  if (box.classList) box.classList.toggle("match-report", Boolean(matchReport));
  box.hidden = false;
}
async function loadPostgameSheet(gameId, targetContainer = null) {
  const container = targetContainer || $("postgame-sheet");
  if (!gameId || !container) return null;
  state.postgameLoadingFor = gameId;
  state.postgameFailedFor = null;
  try {
    const postgame = await api(`/api/games/${encodeURIComponent(gameId)}/postgame`);
    if (state.gameId && state.gameId !== gameId) return null;
    if (state.running && !postgame.finished) {
      container.hidden = true;
      return null;
    }
    state.postgame = postgame;
    state.postgameGameId = gameId;
    renderPostgameSheet(postgame, container);
    return postgame;
  } catch (error) {
    if (!state.gameId || state.gameId === gameId) {
      state.postgameFailedFor = gameId;
      container.hidden = true;
    }
    return null;
  } finally {
    if (state.postgameLoadingFor === gameId) state.postgameLoadingFor = null;
  }
}
// MP-18 (#1943): the ticker shares the log's event classification (StudioBoardUX.classifyLogEntry
// via buildTickerEvent) and projects lethal tension from the published frame values only.
// A pending human decision yields the bar instantly: the ticker is simply not rendered in that
// pass (0 ms — no transition, no timer), the prompt surface owns the space.
function computeTickerData(frame, atLiveTail) {
  const empty = { lethal: [], events: [], humanPrompt: false };
  if (!frame || typeof StudioBoardUX === "undefined") { tickerLethalNow = []; return empty; }
  const humanPrompt = Boolean(
    atLiveTail && state.pendingDecision && state.humanSeats.includes(state.pendingDecision.seat)
  );
  if (humanPrompt) { tickerLethalNow = []; return { lethal: [], events: [], humanPrompt: true }; }
  let combatFrame = frame;
  if (
    !frame.combat && atLiveTail && state.pendingDecision &&
    state.pendingDecision.pilot_state && state.pendingDecision.pilot_state.combat
  ) {
    combatFrame = Object.assign({}, frame, { combat: state.pendingDecision.pilot_state.combat });
  }
  const lethal = typeof StudioBoardUX.evaluateTickerLethal === "function"
    ? StudioBoardUX.evaluateTickerLethal(combatFrame, state.facts, seatName)
    : [];
  const events = [];
  if (typeof StudioBoardUX.detectTickerEliminations === "function") {
    const prev = atLiveTail
      ? state.frames[state.index]
      : (state.index > 0 ? state.frames[state.index - 1] : null);
    if (prev && prev !== frame) {
      events.push(...StudioBoardUX.detectTickerEliminations(prev, frame, seatName));
    }
  }
  if (typeof StudioBoardUX.buildTickerEvent === "function") {
    const own = StudioBoardUX.buildTickerEvent(frame, answer(frame), state.facts, seatName);
    if (own) events.push(own);
  }
  tickerLethalNow = lethal;
  return { lethal, events, humanPrompt: false };
}

function flashTickerCard(event) {
  if (!event || !event.cardName || typeof document === "undefined" || !document.querySelectorAll) return;
  const key = `${state.gameId || ""}:${state.index}:${event.kind}:${event.cardName}`;
  if (tickerFlashKey === key) return;
  tickerFlashKey = key;
  const name = event.cardName;
  const matched = [];
  for (const el of document.querySelectorAll("#table .card")) {
    const title = el.getAttribute("title") || "";
    if (title === name || title.startsWith(`${name} —`)) matched.push(el);
  }
  if (!matched.length) return;
  for (const el of matched) el.classList.add("ticker-flash");
  clearTimeout(tickerFlashTimer);
  tickerFlashTimer = setTimeout(() => {
    for (const el of matched) el.classList.remove("ticker-flash");
  }, 300);
}

function renderTickerBar(data) {
  tickerLethalNow = data ? data.lethal : [];
  const bar = $("ticker");
  if (!bar) return;
  const lethalHits = tickerLethalNow.filter((r) => r.lethal);
  const events = data ? data.events : [];
  if (!data || data.humanPrompt || (!events.length && !lethalHits.length)) {
    bar.hidden = true;
    bar.textContent = "";
    return;
  }
  bar.textContent = "";
  for (const hit of lethalHits) {
    bar.append(h("span", { class: "ticker-lethal", "data-lethal-seat": String(hit.seat) }, `💀 ${hit.lethalText}`));
  }
  // Eliminations are never displaced: a frame can carry both an elimination and its own
  // event (the lethal cast or attack is the same frame in which a seat drops out), so every
  // elimination renders alongside the latest remaining event instead of competing with it
  // for the single latest-event slot. The bar already renders a variable number of spans
  // (the lethal hits), and the frame's own event keeps the ellipsis slot and the card flash.
  const eliminations = events.filter((e) => e && e.kind === "elimination");
  const rest = events.filter((e) => e && e.kind !== "elimination");
  const latest = rest.length ? rest[rest.length - 1] : null;
  for (const event of [...eliminations, ...(latest ? [latest] : [])]) {
    bar.append(h("span", { class: `ticker-event ticker-kind-${event.kind}`, "data-ticker-kind": event.kind },
      `${event.icon} ${event.seatLabel ? `${event.seatLabel} · ` : ""}${event.text}`));
  }
  if (latest) flashTickerCard(latest);
  bar.hidden = false;
}

function renderView() {
  // MP-12 (#1937): capture the board cards' positions before the state DOM changes; the cosmetic
  // animation layer (StudioMotion) replays the movement after the render and never delays it.
  const motionBefore = typeof StudioMotion !== "undefined" ? StudioMotion.captureRects($("table")) : null;
  renderBridgeBanner();
  if (state.ff.on && !state.running) endFastForward("the game is over");
  renderHumanDecision();
  renderReplayControls();
  const postgameSheet = $("postgame-sheet");
  if (postgameSheet) {
    const ended = Boolean(state.gameId && !state.running && state.result);
    if (!ended) {
      postgameSheet.hidden = true;
    } else if (state.postgame && state.postgame.game_id === state.gameId) {
      if (postgameSheet.hidden || (postgameSheet.dataset && postgameSheet.dataset.gameId !== state.gameId)) {
        renderPostgameSheet(state.postgame, postgameSheet);
      }
    } else if (state.postgameLoadingFor !== state.gameId && state.postgameFailedFor !== state.gameId) {
      void loadPostgameSheet(state.gameId);
    }
  }
  const atLiveTail = state.interactive && state.running && state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1);
  const frame = atLiveTail ? pilotStateToFrame(state.pendingDecision) : shownFrame();
  // board clicks exist only on the live decision of the human, never on a recorded frame
  state.clickActive = Boolean(atLiveTail && state.click && state.click.kind !== "none" && state.click.decisionId === state.pendingDecision.decision_id && !state.submitting && !state.ff.on);
  const clickSig = state.clickActive ? JSON.stringify([state.click.decisionId, state.selectedOptions]) : "";
  const table = $("table");
  const game = $("game");
  if (game && game.classList) game.classList.toggle("fixed-overview", Boolean(
    frame && state.running && state.interactive && frame.players.length >= 5
  ));
  if (!frame) {
    state.seatKeys = [];
    viewLayout = { torch: null, compass: null };
    state.combatPreview = null;
    if (typeof renderCombatPreview === "function") renderCombatPreview(null);
    if (typeof renderThreatPanel === "function") renderThreatPanel(null);
    if ($("table-mode-bar")) $("table-mode-bar").hidden = true;
    if ($("replay-timeline")) $("replay-timeline").hidden = true;
    if (typeof renderPhaseBar === "function") renderPhaseBar(null, false);
    if (typeof renderDecisionBar === "function") renderDecisionBar(null, false);
    renderPlayLiveCommand();
    if (state.running && Number.isInteger(state.waitingForSeat) && !state.pendingDecision) {
      // the engine is up: another person decides first (who starts, the opening hand)
      if (typeof syncEngineStartBusy === "function") syncEngineStartBusy(false);
      table.replaceChildren(h("div", { class: "empty" }, `${seatName(state.waitingForSeat)} decides first. Your table appears in a moment.`));
    } else if (state.running) {
      const busy = typeof syncEngineStartBusy === "function" ? syncEngineStartBusy(true) : null;
      if (busy) {
        if (table.firstElementChild !== busy.el || table.children.length !== 1) {
          table.replaceChildren(busy.el);
        }
      } else {
        table.replaceChildren(h("div", { class: "empty" }, "The engine is starting and shuffling the decks. The game begins shortly."));
      }
    } else {
      if (typeof syncEngineStartBusy === "function") syncEngineStartBusy(false);
      table.textContent = "";
      if (state.result && state.result.status !== "finished") {
        table.append(buildResultErrorCard(state.result));
      } else {
        table.append(h("div", { class: "empty" }, `This game recorded no decision. ${endText()}`));
      }
    }
    $("where").textContent = "";
    if (typeof renderTickerBar === "function") renderTickerBar(null);
    if (typeof StudioMotion !== "undefined") StudioMotion.finishAll();
    return;
  }
  if (typeof syncEngineStartBusy === "function") syncEngineStartBusy(false);
  if (state.focusSeat !== null && !frame.players.some((p) => p.seat === state.focusSeat)) {
    state.focusSeat = null;
  }
  if (state.grudgeSeat !== null && !frame.players.some((p) => p.seat === state.grudgeSeat)) {
    state.grudgeSeat = null;
  }
  // MP-22 (#1947): passing-torch projection for this frame. The torch never changes the layout or the
  // view; the next seat is always a projection of the ring order (the engine owns the turn order).
  const directionState = turnDirectionState(frame);
  const torchModel = typeof StudioBoardUX !== "undefined" && StudioBoardUX.torchModel
    ? StudioBoardUX.torchModel(frame.players, frame.active_seat, directionState.direction)
    : null;
  viewLayout = { torch: torchModel, compass: torchModel ? buildTorchCompass(torchModel) : null };
  // MP-17 (#1942): the table contracts around the seats still in the game: the grid follows the
  // survivor count, eliminated seats become memorial plaques, and at two survivors the table is the
  // final duel. Public input only (the published lost flags); it moves only when a seat is lost, never
  // per AI turn, and not while a human decision is open (the applied layout stays frozen then, panels
  // included: no layout jump during target selection). The finished end frame keeps the classic table.
  const viewFinished = state.index === state.frames.length - 1 && !state.running;
  const contractionModel = typeof StudioBoardUX !== "undefined" && StudioBoardUX.tableContractionModel
    ? StudioBoardUX.tableContractionModel(frame.players)
    : null;
  if (viewFinished) state.appliedTable = null;
  else if (contractionModel && !atLiveTail) state.appliedTable = contractionModel;
  const layoutModel = viewFinished ? null : effectiveTableLayout(frame, contractionModel);
  // a focus on a seat the applied layout shows as a plaque is released (a plaque has no board to enlarge)
  if (layoutModel && state.focusSeat !== null && layoutModel.lostSeats.includes(state.focusSeat)) state.focusSeat = null;
  if (layoutModel && layoutModel.contracted && typeof StudioBoardUX !== "undefined" && StudioBoardUX.contractionGridClasses) {
    table.className = StudioBoardUX.contractionGridClasses(layoutModel, state.focusSeat).join(" ");
  } else if (typeof StudioBoardUX !== "undefined" && StudioBoardUX.gridModeClass) {
    table.className = StudioBoardUX.gridModeClass(frame.players.length, state.focusSeat).join(" ");
  } else if (table.classList && typeof table.classList.toggle === "function") {
    table.classList.toggle("one", frame.players.length <= 1);
  } else {
    table.className = frame.players.length <= 1 ? "one" : "";
  }
  const modeBar = $("table-mode-bar");
  if (modeBar) {
    // The bar is rebuilt only when its content changes (focus seat, duel seats or their life totals), not on
    // every render: the FINALE status is a live region and must not be re-created per frame.
    const duelAlive = layoutModel && layoutModel.duel ? layoutModel.aliveSeats : null;
    const duelLife = (seat) => {
      const p = frame.players.find((q) => q.seat === seat);
      const lifeInfo = p && typeof StudioBoardUX !== "undefined" ? StudioBoardUX.lifeStatus(p) : null;
      return lifeInfo ? String(lifeInfo.displayLife) : "?";
    };
    const barKey = JSON.stringify([state.focusSeat, duelAlive ? duelAlive.map((seat) => [seat, duelLife(seat)]) : null]);
    if (modeBar.dataset.barKey !== barKey) {
      modeBar.dataset.barKey = barKey;
      modeBar.textContent = "";
      if (state.focusSeat !== null) {
        modeBar.append(
          h("span", null, "Focus view: ", h("b", { class: `s${state.focusSeat}` }, seatName(state.focusSeat)), ` · ${seatLabel(state.focusSeat)}`),
          h("button", { type: "button", class: "seat-focus-btn", onclick: () => toggleFocusSeat(null) }, "⊞ Back to the grid", h("span", { class: "key-hint" }, " (Esc)"))
        );
      }
      if (duelAlive) {
        // MP-17 (#1942): FINALE banner for the last two seats: names and life totals as published; the
        // head-to-head commander damage is on the two plates (the received-damage chips)
        const [duelA, duelB] = duelAlive;
        modeBar.append(h("span", { class: "finale-banner", role: "status" },
          "🏆 FINALE — ", h("b", { class: `s${duelA}` }, seatName(duelA)), ` · ${duelLife(duelA)} life`,
          " vs ", h("b", { class: `s${duelB}` }, seatName(duelB)), ` · ${duelLife(duelB)} life`));
      }
    }
    modeBar.hidden = state.focusSeat === null && !duelAlive;
  }
  const finished = state.index === state.frames.length - 1 && !state.running;
  const banner = finished ? `banner:${JSON.stringify(state.result)}` : "";
  const ownDecision = atLiveTail ? playSeatDecision() : null;
  const humanPendingSeat = ownDecision ? [ownDecision.seat, ownDecision.decision_id] : null;
  const tableSig = layoutModel && layoutModel.contracted ? JSON.stringify([layoutModel.lostSeats, layoutModel.duel]) : "";
  const layoutSig = tableSig + JSON.stringify(torchModel ? [torchModel.activeSeat, torchModel.nextSeat, torchModel.direction] : null);
  const fanSig = (state.fanOpen && state.fanOpen.length) || (state.fanCollapsed && state.fanCollapsed.length) ? JSON.stringify([state.fanOpen, state.fanCollapsed]) : "";
  const stagedSourcesSig = state.stagedHand && Array.isArray(state.stagedHand.sourceObjectIds) ? state.stagedHand.sourceObjectIds : [];
  const waitSeatSig = atLiveTail && state.interactive && state.running && state.pendingDecision ? state.pendingDecision.seat : frame.seat;
  const castingSig = typeof StudioBoardUX !== "undefined" && StudioBoardUX.detectCastingSeat
    ? StudioBoardUX.detectCastingSeat(frame, atLiveTail ? state.pendingDecision : null)
    : null;
  const previewObj = typeof computeCurrentCombatPreview === "function"
    ? computeCurrentCombatPreview(frame, atLiveTail)
    : null;
  const previewSig = previewObj && previewObj.visible
    ? JSON.stringify([
        previewObj.certainty,
        previewObj.clashes.map((c) => [c.attackerId, c.attackerSeat, c.defenderSeat, c.certainty, c.playerDamage, c.blockers.map((b) => [b.blockerId, b.dies])]),
        Object.entries(previewObj.seatEffects || {}).map(([s, e]) => [s, e.delta, e.newLife, e.certain, e.lethal])
      ])
    : "";
  const tickerData = typeof computeTickerData === "function"
    ? computeTickerData(frame, atLiveTail)
    : { lethal: [], events: [], humanPrompt: false };
  const tickerSig = JSON.stringify(tickerData.lethal.map((r) => [r.seat, r.lethal, r.incomingLife, r.incomingPoison, r.uncertain]));
  const prevFrameForDelta = state.prevLifeGameId === state.gameId && state.prevLifeFrame && state.index === state.prevLifeIndex + 1
    ? state.prevLifeFrame
    : null;
  state.seatLifeDeltas = typeof StudioSeatPlate !== "undefined" && StudioSeatPlate.lifeDeltas
    ? StudioSeatPlate.lifeDeltas(prevFrameForDelta, frame)
    : {};
  const keys = frame.players.map((player) => JSON.stringify([player, frame.active_seat, frame.seat, humanPendingSeat, waitSeatSig, castingSig, frame.commanders, state.focusSeat, state.radarHighlight, finished, clickSig, stagedSourcesSig, tickerSig, state.seatLifeDeltas[player.seat] || null, previewSig, fanSig, layoutSig]));
  if (table.dataset.banner !== banner || keys.length !== state.seatKeys.length) {
    table.textContent = ""; state.seatKeys = []; table.dataset.banner = banner;
    if (finished) {
      if (state.result && state.result.status !== "finished") {
        table.append(buildResultErrorCard(state.result));
      } else {
        table.append(h("div", { class: "banner" }, endText()));
      }
    }
  }
  const offset = finished ? 1 : 0;
  const wells = typeof StudioTableLayout !== "undefined" && StudioTableLayout.scrollWellsEnabled(table);
  frame.players.forEach((player, position) => {
    if (state.seatKeys[position] === keys[position]) return;
    const panel = seatPanel(player, frame);
    const old = table.children[position + offset];
    if (old) {
      if (wells) StudioTableLayout.replaceSeatKeepingWell(old, panel);
      else old.replaceWith(panel);
    } else table.append(panel);
  });
  state.seatKeys = keys;
  state.prevLifeFrame = frame;
  state.prevLifeIndex = state.index;
  state.prevLifeGameId = state.gameId;
  if (typeof renderTickerBar === "function") renderTickerBar(tickerData);
  if (typeof renderCommanderRadar === "function") renderCommanderRadar(frame);
  if (typeof StudioTableLayout !== "undefined") { StudioTableLayout.fitRows(table); StudioTableLayout.observe(table); }

  const now = $("now"); now.textContent = "";
  const rawAskPrompt = typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
    ? StudioPrompts.localizePrompt(frame.prompt, frame.decision_class)
    : frame.prompt;
  const askLabel = CLASSES[frame.decision_class] || frame.decision_class;
  const askSummary = [askLabel, rawAskPrompt === askLabel ? null : rawAskPrompt, frame.source ? `Source: ${frame.source}` : null, typeof frame.options === "number" ? `${frame.options} options` : null].filter(Boolean).join(" · ");
  const askNodes = frame === state.tableNow ? [] : typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, askSummary)
    : [askSummary];
  const whatText = atLiveTail ? "Waiting for your decision" : frame === state.tableNow ? "is deciding" : answer(frame);
  const whatNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, whatText)
    : [whatText];
  now.append(
    h("div", { class: "who" }, h("span", { class: `s${frame.seat}` }, seatName(frame.seat)), ` · ${seatLabel(frame.seat)}`),
    h("div", { class: "what" }, ...whatNodes),
    h("div", { class: "ask" }, ...askNodes),
    h("div", { class: "hint" }, "The game state shows the table at the time of the question; the result of the chosen action becomes visible in the next step."));
  renderOwnCombat(frame, atLiveTail);
  if (typeof renderCombatPreview === "function") renderCombatPreview(state.combatPreview);
  renderStackRail(frame, atLiveTail);
  renderPlayLiveCommand();
  if (typeof renderThreatPanel === "function") renderThreatPanel(frame);
  if (typeof noteScaleFrame === "function") noteScaleFrame(frame);
  const actor = frame.players.find((player) => player.seat === frame.seat);
  const controlledSeat = atLiveTail && state.pendingDecision
    && Number.isInteger(state.pendingDecision.acting_for_seat)
    && state.pendingDecision.acting_for_seat !== state.pendingDecision.seat
    ? state.pendingDecision.acting_for_seat
    : null;
  const controlledOwner = controlledSeat !== null
    ? frame.players.find((player) => player.seat === controlledSeat && Array.isArray(player.hand))
    : null;
  const handOwner = controlledOwner
    || (actor && Array.isArray(actor.hand)
      ? actor
      : (state.interactive && state.humanSeats.length
          ? frame.players.find((player) => state.humanSeats.includes(player.seat) && Array.isArray(player.hand)) || actor
          : actor));
  const handSeat = handOwner ? handOwner.seat : frame.seat;
  const controllingNote = controlledOwner ? ` (controlling ${seatName(handSeat)}'s turn)` : "";
  const revealedNote = controllingNote || (state.handsRevealed && !state.humanSeats.includes(handSeat) ? " (revealed after the game ended)" : "");
  if (typeof renderHandDock === "function") {
    renderHandDock(handOwner, handSeat, revealedNote, frame, atLiveTail);
  } else {
    $("hand-title").textContent = `Hand of ${seatName(handSeat)}${revealedNote}`;
    const hand = $("hand"); hand.textContent = "";
    if (handOwner && handOwner.hand && handOwner.hand.length) handOwner.hand.forEach((name, at) => hand.append(cardTile(name, { small: !state.humanSeats.includes(handSeat), objectId: (handOwner.hand_ids || [])[at] })));
    else hand.append(h("span", { class: "muted" }, handOwner && handOwner.hand ? "empty" : "not visible"));
  }

  $("position").value = String(state.index);
  const phase = frame.phase ? (STEPS[frame.step] || PHASES[frame.phase] || frame.phase) : "Game start";
  const resultSkipped = state.result && state.result.forced_decisions_skipped;
  const skippedCount = (typeof resultSkipped === "number" && Number.isFinite(resultSkipped) && resultSkipped >= 0)
    ? resultSkipped
    : (typeof state.forcedPasses === "number" && Number.isFinite(state.forcedPasses) && state.forcedPasses >= 0 ? state.forcedPasses : 0);
  const skippedSuffix = skippedCount > 0 ? ` (+ ${skippedCount} forced passes)` : "";
  const decisionPosText = atLiveTail
    ? `Decision ${frame.n} (live)`
    : `Decision ${frame.n} of ${state.frames.length}`;
  $("where").textContent = `Turn ${frame.turn ?? "?"} · ${phase} · ${decisionPosText}${skippedSuffix}${state.running ? " (game still running)" : ""}`;
  // a graveyard or exile list that is open follows the decision (targets in it are clickable)
  const openKey = $("modal").hidden ? "" : ($("modal-box").dataset.zone || "");
  if (openKey && $("modal-box").dataset.sig !== clickSig) {
    const [openSeat, openName] = openKey.split(":");
    const owner = frame.players.find((player) => player.seat === Number(openSeat));
    if (owner) { showZone(owner, openName); $("modal-box").dataset.sig = clickSig; }
  }
  drawBlockLinks();
  if (typeof drawGrudgeLinks === "function") drawGrudgeLinks();
  if (typeof renderPhaseBar === "function") renderPhaseBar(frame, atLiveTail);
  if (typeof renderDecisionBar === "function") renderDecisionBar(frame, atLiveTail);
  if (typeof renderPrecommitGuard === "function") renderPrecommitGuard();
  if (typeof renderReplayTimeline === "function") renderReplayTimeline();
  for (const line of document.querySelectorAll("#log .here")) line.classList.remove("here");
  const line = lineFor(state.index);
  if (line) {
    line.classList.add("here");
    const logEl = $("log");
    const closedGroup = line.closest ? line.closest("details.log-group-tile:not([open])") : null;
    const targetEl = closedGroup || line;
    // #1904: a pinned log keeps the reader's scroll position — the follow-scroll below is
    // skipped, so the view no longer jumps away while the game (and the log) moves on.
    if (!state.logPinned && logEl && typeof targetEl.offsetTop === "number" && typeof logEl.clientHeight === "number") {
      const baseTop = typeof logEl.offsetTop === "number" && targetEl.offsetParent !== logEl ? logEl.offsetTop : 0;
      logEl.scrollTop = Math.max(0, (targetEl.offsetTop - baseTop) - Math.round(logEl.clientHeight / 3));
    }
  }
  // MP-12 (#1937): the state DOM above is already final and clickable; only now do the cosmetic
  // FLIP/enter animations replay the movement it made.
  if (motionBefore && typeof StudioMotion !== "undefined") StudioMotion.playSnapshot($("table"), motionBefore);
}
function endText() {
  const result = state.result || {};
  if (result.status !== "finished") {
    if (result.game_reached_engine_end === true && result.shutdown_disposition) {
      const base = `Game played to the end, but the engine process did not exit cleanly (${result.shutdown_disposition}); result not counted.`;
      const uncredited = Array.isArray(result.uncredited_winner_seats) ? result.uncredited_winner_seats : [];
      return uncredited.length
        ? `${base} (engine winners, not counted: ${uncredited.map((seat) => `${seatName(seat)} (${seatLabel(seat)})`).join(", ")})`
        : base;
    }
    const rawMsg = result.failure_message ? String(result.failure_message) : "";
    const rawClass = result.failure_class ? String(result.failure_class) : "";
    if (rawMsg.includes("DECISION_TIMEOUT") || rawClass === "DECISION_TIMEOUT") {
      return "The game was ended: the engine reported a decision limit. The Studio has no time limit; please restart the game.";
    }
    if (rawMsg === "abgebrochen") return "The game was not played to the end (cancelled).";
    if (typeof StudioUI !== "undefined" && StudioUI.classifyError && (rawClass || rawMsg)) {
      const info = StudioUI.classifyError(result, { context: "game" });
      return `${info.title}: ${info.sentence}`;
    }
    const reason = rawMsg || rawClass || "cancelled";
    return `The game was not played to the end (${reason}).`;
  }
  const winners = result.winner_seats || [];
  return winners.length ? `Game finished. Winner: ${winners.map((seat) => `${seatName(seat)} (${seatLabel(seat)})`).join(", ")}` : "Game finished without a winner.";
}

// ---- log -----------------------------------------------------------------------------------
function lineFor(index) {
  let found = null;
  for (const entry of state.lines) { if (entry.index > index) break; found = entry.el; }
  return found;
}
function buildLogTile(index, frame, info, ansText) {
  const shortNodes = typeof StudioPrompts !== "undefined" ? StudioPrompts.renderRichGameText(h, info.shortText) : [info.shortText];
  const fullNodes = typeof StudioPrompts !== "undefined" ? StudioPrompts.renderRichGameText(h, info.fullText) : [info.fullText];
  const cardBtn = info.cardName && typeof showCardZoom === "function"
    ? h("button", {
        type: "button",
        class: "log-card-btn",
        title: `Enlarge ${info.cardName}`,
        "aria-label": `Enlarge ${info.cardName}`,
        onclick: (event) => { event.stopPropagation(); showCardZoom(info.cardName, { zoneLabel: "Log" }); }
      }, `🃏 ${info.cardName}`)
    : null;
  const mainRow = h("div", {
    class: "log-tile-main",
    title: info.fullText,
    onclick: (event) => {
      if (event.shiftKey) return;
      if (StudioReplay.isReplayAvailable(state)) { setPlaying(false); go(index); return; }
      if (info.cardName && typeof showCardZoom === "function") showCardZoom(info.cardName, { zoneLabel: "Log" });
    }
  },
    h("span", { class: "log-icon", "aria-hidden": "true" }, info.icon),
    h("span", { class: `tag s${frame.seat}` }, seatTag(frame.seat)),
    h("span", { class: "log-short" }, ...shortNodes),
    cardBtn);
  const detailBox = info.hasExtraDetail
    ? h("details", { class: "log-detail" },
        h("summary", null, "Show full text / rule details"),
        h("div", { class: "log-detail-body" }, ...fullNodes, info.promptText ? ` (${info.promptText})` : ""))
    : null;
  const el = h("div", {
    class: "line log-tile",
    "data-log-kind": info.kind,
    "data-card-name": info.cardName || ""
  }, mainRow, detailBox);
  if (info.cardName && typeof bindCardZoom === "function") bindCardZoom(el, info.cardName, () => ({ zoneLabel: "Log" }));
  return el;
}
// #1904: pinnable game log. The pin is a pure view setting of this browser (localStorage,
// same pattern as app.js/buildlist.js): it survives reloads and reconnects, is restored at
// boot, and never touches game state. While pinned, renderView skips its follow-scroll, so
// the reader's position in the log stays put while the game moves on.
const LOG_PIN_KEY = "studio.partie.logPinned";
function readLogPinned() {
  try { return localStorage.getItem(LOG_PIN_KEY) === "1"; } catch (error) { return false; }
}
function applyLogPin() {
  const btn = $("log-pin");
  if (!btn) return;
  btn.setAttribute("aria-pressed", state.logPinned ? "true" : "false");
  btn.textContent = state.logPinned ? "📌 Pinned" : "📌 Pin";
  btn.classList.toggle("active", Boolean(state.logPinned));
}
function setLogPinned(on) {
  state.logPinned = Boolean(on);
  try { localStorage.setItem(LOG_PIN_KEY, state.logPinned ? "1" : "0"); } catch (error) { /* view setting only */ }
  applyLogPin();
}
function filterLog() {
  const log = $("log");
  if (!log) return;
  const q = (state.logQuery || "").trim().toLowerCase();
  for (const node of [...log.children]) {
    if (node.classList && node.classList.contains("log-group-tile") && node.querySelectorAll) {
      for (const inner of node.querySelectorAll(".log-tile")) inner.hidden = false;
    }
    if (!q) { node.hidden = false; continue; }
    const hay = (node.textContent || "").toLowerCase();
    node.hidden = !hay.includes(q);
  }
}
// ---- PLAY audio (MP-16, #1941): Web-Audio-Murmur-Gate ---------------------
// Sounds are derived only from engine-confirmed frames, and only for frames
// that arrive live after a game's initial load (audioLiveArmed) — never for
// replayed or backfilled history. The engine itself lives in audio_ux.js.
let audioEngine = null;
let audioLiveArmed = false;
function armAudioLive() { audioLiveArmed = true; }
function disarmAudioLive() { audioLiveArmed = false; }
function studioAudio() {
  if (audioEngine || typeof StudioAudioUX === "undefined") return audioEngine;
  try {
    audioEngine = StudioAudioUX.createEngine();
    audioEngine.attach();
  } catch (error) { audioEngine = null; }
  return audioEngine;
}
// The mute button's face. aria-pressed follows the label: pressed = sound on.
function audioButtonState(muted) {
  return muted
    ? { pressed: "false", label: "🔇 Sound off" }
    : { pressed: "true", label: "🔊 Sound on" };
}
// An attack's target arrives as the seat label of the game log; the published attack carries no
// seat index. "Sitz N" is the label recorded game logs contain (data, compared against); the
// page's own labels ("Seat N" or the commander names) are matched through seatName/seatLabel.
function audioTargetSeat(frame) {
  const attacks = frame && frame.combat && Array.isArray(frame.combat.attacks) ? frame.combat.attacks : [];
  for (const attack of attacks) {
    const raw = attack && attack.target !== null && attack.target !== undefined ? String(attack.target) : "";
    if (!raw) continue;
    const sitz = /^Sitz\s+(\d+)$/.exec(raw);
    if (sitz) return Number(sitz[1]) - 1;
    for (const player of frame.players || []) {
      if (raw === seatName(player.seat) || raw === seatLabel(player.seat)) return player.seat;
    }
  }
  return null;
}
function emitAudioForFrames(from) {
  // Audio must never disturb the game (FEEL-35): the whole derivation runs
  // fail-closed — a malformed frame or an engine error ends the sound for
  // this batch, never the load it rides on.
  try {
  const engine = studioAudio();
  if (!engine || !audioLiveArmed) return;
  const battlefieldCount = (frame) => (frame.players || []).reduce((sum, p) => sum + (Array.isArray(p.battlefield) ? p.battlefield.length : 0), 0);
  for (let index = from; index < state.frames.length; index += 1) {
    const frame = state.frames[index];
    const before = index > 0 ? state.frames[index - 1] : null;
    const view = {
      humanSeats: state.humanSeats || [],
      humanSeat: (state.humanSeats || [])[0],
      seatCount: Array.isArray(frame.players) ? frame.players.length : 0
    };
    if (before) {
      for (const player of frame.players || []) {
        const old = (before.players || []).find((entry) => entry.seat === player.seat);
        if (!old) continue;
        if (!old.lost && player.lost) engine.play({ kind: "elimination", actorSeat: player.seat }, view);
        if (typeof old.hand_count === "number" && typeof player.hand_count === "number" && player.hand_count > old.hand_count) {
          engine.play({ kind: "draw", actorSeat: player.seat }, view);
        }
      }
      if (battlefieldCount(before) - battlefieldCount(frame) >= 4) {
        engine.play({ kind: "wipe", actorSeat: frame.seat }, view);
      }
    }
    if (isMinor(frame)) continue;
    if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.classifyLogEntry) continue;
    const info = StudioBoardUX.classifyLogEntry(frame, answer(frame), state.facts);
    let kind = null;
    if (info.kind === "land") kind = "land";
    else if (info.kind === "trigger") kind = "trigger";
    else if (info.kind === "mana") kind = "mana";
    else if (info.kind === "block") kind = "block";
    else if (info.kind === "attack") kind = "attack";
    else if (info.kind === "cast") {
      kind = "cast";
      const seatCommanders = frame.commanders && frame.commanders[frame.seat];
      const names = seatCommanders && Array.isArray(seatCommanders.commanders) ? seatCommanders.commanders.map((c) => c.name) : [];
      if (info.cardName && names.includes(info.cardName)) kind = "commander_cast";
    }
    if (!kind) continue;
    const event = { kind, actorSeat: frame.seat };
    if (kind === "attack") event.targetSeat = audioTargetSeat(frame);
    engine.play(event, view);
  }
  } catch (error) { /* sound is decoration: swallow and let the load continue */ }
}
function appendLog(from) {
  const log = $("log");
  const threshold = typeof StudioBoardUX !== "undefined" ? StudioBoardUX.TRIGGER_COLLAPSE_THRESHOLD : 5;
  const breakRun = () => {
    if (Array.isArray(state.logRuns) && state.logRuns.length) {
      const last = state.logRuns[state.logRuns.length - 1];
      if (!last.closed) last.closed = true;
    }
  };
  for (let index = from; index < state.frames.length; index += 1) {
    const frame = state.frames[index];
    const before = index > 0 ? state.frames[index - 1] : null;
    if (frame.turn !== null && (!before || before.turn !== frame.turn) && frame.active_seat !== null) {
      breakRun();
      log.append(h("div", { class: "line turn" }, `Turn ${frame.turn}: `, h("span", { class: `s${frame.active_seat}` }, `${seatName(frame.active_seat)} · ${seatLabel(frame.active_seat)}`)));
    }
    if (before) {
      for (const player of frame.players) {
        const old = before.players.find((entry) => entry.seat === player.seat);
        if (!old) continue;
        if (old.life !== player.life && old.life !== null && player.life !== null) {
          breakRun();
          const shownOld = old.lost && old.life < 0 ? 0 : old.life;
          const shownNew = player.lost && player.life < 0 ? 0 : player.life;
          log.append(h("div", { class: "line event" }, `${seatName(player.seat)}: life ${shownOld} to ${shownNew}`));
        }
        if (!old.lost && player.lost) {
          breakRun();
          log.append(h("div", { class: "line event" }, `${seatName(player.seat)} is eliminated`));
        }
      }
    }
    if (isMinor(frame)) continue;
    const ansText = answer(frame);
    if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.classifyLogEntry) {
      const el = h("div", { class: "line", onclick: () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); go(index); } }, h("span", { class: `tag s${frame.seat}` }, seatTag(frame.seat)), ansText);
      log.append(el);
      state.lines.push({ index, el });
      continue;
    }
    const info = StudioBoardUX.classifyLogEntry(frame, ansText, state.facts);
    const tileEl = buildLogTile(index, frame, info, ansText);
    const runs = state.logRuns || (state.logRuns = []);
    const activeRun = runs.length ? runs[runs.length - 1] : null;
    if (info.collapseKey && activeRun && !activeRun.closed && activeRun.key === info.collapseKey) {
      activeRun.items.push({ index, tileEl });
      if (activeRun.items.length === threshold) {
        const itemsBox = h("div", { class: "log-group-items" });
        const countEl = h("span", { class: "log-group-count" }, `×${activeRun.items.length}`);
        const cardBtn = info.cardName && typeof showCardZoom === "function"
          ? h("button", {
              type: "button",
              class: "log-card-btn",
              onclick: (event) => { event.stopPropagation(); showCardZoom(info.cardName, { zoneLabel: "Log" }); }
            }, `🃏 ${info.cardName}`)
          : null;
        const detailsEl = h("details", { class: "log-group-tile", "data-collapse-count": String(activeRun.items.length) },
          h("summary", null,
            h("span", { class: "log-icon", "aria-hidden": "true" }, info.icon),
            h("span", { class: `tag s${frame.seat}` }, seatTag(frame.seat)),
            countEl,
            h("span", null, info.collapseTitle),
            cardBtn),
          itemsBox);
        activeRun.items[0].tileEl.replaceWith(detailsEl);
        for (let k = 1; k < activeRun.items.length - 1; k += 1) {
          activeRun.items[k].tileEl.remove();
        }
        for (const item of activeRun.items) {
          item.tileEl.hidden = false;
          itemsBox.append(item.tileEl);
        }
        activeRun.groupEl = detailsEl;
        activeRun.countEl = countEl;
        activeRun.itemsBox = itemsBox;
      } else if (activeRun.items.length > threshold && activeRun.groupEl) {
        activeRun.countEl.textContent = `×${activeRun.items.length}`;
        activeRun.groupEl.dataset.collapseCount = String(activeRun.items.length);
        activeRun.itemsBox.append(tileEl);
      } else {
        log.append(tileEl);
      }
      state.lines.push({ index, el: tileEl });
    } else {
      breakRun();
      log.append(tileEl);
      state.lines.push({ index, el: tileEl });
      if (info.collapseKey) {
        runs.push({ key: info.collapseKey, closed: false, items: [{ index, tileEl }], groupEl: null, countEl: null, itemsBox: null });
      }
    }
  }
  if (state.logQuery) filterLog();
}

// ---- clash recaps (#1951, MP-26): one non-blocking chip per big clash in the right rail -----
// The derivation lives in board_ux.js (StudioBoardUX.observeRecapFrame): snapshot differences
// of published frame values only. This wiring feeds it each recorded frame exactly once, in
// stream order, together with the shared log classification of the same frame — the same
// classifyLogEntry call appendLog makes, so the recap grows no classifier of its own — and
// renders what it returns. A chip never names a key card: the frames publish no event type
// that could identify one (bridge audit #1933, Q8). Chips are passive rail content: they
// never take focus and never intercept a decision. The call sites in loadMoreOnce,
// resetFrames and openGame sit behind typeof guards: the node harnesses lift those
// functions out of this file on their own, where the recap helpers do not exist.
function resetRecap() {
  state.recapTracker = typeof StudioBoardUX !== "undefined" && StudioBoardUX.createRecapTracker
    ? StudioBoardUX.createRecapTracker()
    : null;
  state.recapCursor = 0;
  state.recapChips = [];
  renderRecapRail();
}
function observeRecapFrames() {
  if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.observeRecapFrame || !StudioBoardUX.createRecapTracker) return;
  if (!state.recapTracker) state.recapTracker = StudioBoardUX.createRecapTracker();
  while (state.recapCursor < state.frames.length) {
    const frame = state.frames[state.recapCursor];
    state.recapCursor += 1;
    const info = StudioBoardUX.classifyLogEntry ? StudioBoardUX.classifyLogEntry(frame, answer(frame), state.facts) : null;
    const recap = StudioBoardUX.observeRecapFrame(state.recapTracker, frame, info);
    if (recap) showRecapChip(recap);
  }
}
function showRecapChip(recap) {
  if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.buildRecapView) return;
  const view = StudioBoardUX.buildRecapView(recap, seatName);
  if (!view) return;
  state.recapChips = [view, ...(state.recapChips || [])].slice(0, 3);
  renderRecapRail();
}
function renderRecapRail() {
  const rail = $("recap-rail");
  if (!rail) return;
  rail.textContent = "";
  const chips = state.recapChips || [];
  rail.hidden = chips.length === 0;
  for (const view of chips) {
    rail.append(h("section", { class: "recap-chip" },
      h("div", { class: "recap-chip-head" },
        h("span", { class: "recap-chip-title" }, view.title),
        h("button", {
          type: "button",
          class: "recap-chip-close",
          "aria-label": "Dismiss recap",
          onclick: () => {
            state.recapChips = (state.recapChips || []).filter((entry) => entry !== view);
            renderRecapRail();
          },
        }, "×")),
      h("ul", { class: "recap-chip-lines" }, view.lines.map((line) => h("li", null, line)))));
  }
}

// ---- playback (finished games only; replay.js navigates loaded frames without extra requests) --
function isInteractive(target) {
  return Boolean(target && target.closest && target.closest("button, a[href], input, select, textarea, summary, [contenteditable], [role=button]"));
}
function renderReplayControls() {
  const box = $("replay-controls");
  if (!box) return;
  const available = StudioReplay.isReplayAvailable(state);
  box.hidden = !available;
  const turns = available ? StudioReplay.listTurns(state.frames) : [];
  const select = $("turn-jump");
  if (select) {
    const sig = turns.map((entry) => entry.turn).join(",");
    if (select.dataset.turns !== sig) {
      select.dataset.turns = sig;
      select.textContent = "";
      for (const entry of turns) select.append(h("option", { value: String(entry.turn) }, `Turn ${entry.turn}`));
    }
    const frame = available ? state.frames[state.index] : null;
    const turnValue = frame && Number.isInteger(frame.turn) ? String(frame.turn) : "";
    if (turnValue && turns.some((entry) => String(entry.turn) === turnValue)) select.value = turnValue;
    select.disabled = !available || turns.length === 0;
  }
  const atStart = !available || state.index <= 0;
  const atEnd = !available || state.index >= state.frames.length - 1;
  const prevIdx = available ? StudioReplay.prevTurn(state.frames, state.index) : 0;
  $("first").disabled = atStart;
  $("prev-turn").disabled = !available || prevIdx === state.index;
  $("back").disabled = atStart;
  $("play").disabled = !available;
  $("next").disabled = atEnd;
  $("next-turn").disabled = atEnd;
  $("skip").disabled = !available;
  $("position").disabled = !available;
  const note = $("replay-note");
  if (note) note.hidden = !(available && state.interactive);
  if (!available && state.playing) setPlaying(false);
}
function go(index) {
  state.index = Math.max(0, Math.min(state.frames.length - 1, index));
  if (typeof clearDirectorHaltOffFrame === "function") clearDirectorHaltOffFrame();
  render();
}
// ---- event index (#2032, Bold-UX C5): the classified full view behind the milestone chips ---
// The model is StudioReplay.buildEventIndex over the recorded frames, fed with the log's one
// classification — the same classifyLogEntry call appendLog makes, over the same answer text —
// so the index is a second view onto the log's classification, never a second classifier.
// The built list is cached on the frame count and the card-fact count: render() runs on every
// frame step, and rebuilding there would reclassify the whole game per step. The call sites
// sit behind typeof guards, like the recap's: the node harnesses lift partie.js functions on
// their own, where StudioReplay may be a stub without the index model.
function eventIndexEvents(kind) {
  if (typeof StudioReplay === "undefined" || !StudioReplay.buildEventIndex) return [];
  if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.classifyLogEntry) return [];
  const frames = Array.isArray(state.frames) ? state.frames : [];
  const key = `${frames.length}|${Object.keys(state.facts || {}).length}`;
  if (!state.eventCache || state.eventCache.key !== key) {
    const events = StudioReplay.buildEventIndex(
      frames,
      (frame, facts) => StudioBoardUX.classifyLogEntry(frame, answer(frame), facts),
      state.facts,
    );
    state.eventCache = { key, events };
  }
  if (StudioReplay.LIFE_CHANGES_FILTER && kind === StudioReplay.LIFE_CHANGES_FILTER.kind) {
    state.eventCache.lifeChanges ??= StudioReplay.buildLifeChangeIndex(frames);
    return state.eventCache.lifeChanges;
  }
  return state.eventCache.events;
}

function eventIndexRow(event, active) {
  const row = h("button", {
    type: "button",
    class: `event-row${active ? " active" : ""}`,
    "data-frame-index": String(event.frameIndex),
    "data-kind": event.kind,
    title: event.label,
    onclick: () => {
      setPlaying(false);
      go(event.frameIndex);
      if (event.kind === StudioReplay.LIFE_CHANGES_FILTER?.kind) focusEventRow(event);
    },
  },
    event.icon ? h("span", { class: "log-icon", "aria-hidden": "true" }, event.icon) : null,
    Number.isInteger(event.seat) ? h("span", { class: `tag s${event.seat}` }, seatTag(event.seat)) : null,
    Number.isInteger(event.turn) ? h("span", { class: "muted" }, `Turn ${event.turn}`) : null,
    h("span", { class: "event-label" }, event.cardName || event.label),
    event.cardName && event.label && event.label !== event.cardName ? h("span", { class: "muted" }, event.label) : null);
  if (event.cardName) {
    if (typeof hover === "function") hover(row, event.cardName, () => ({ zoneLabel: "Replay" }));
    if (typeof bindCardZoom === "function") bindCardZoom(row, event.cardName, () => ({ zoneLabel: "Replay" }));
  }
  return row;
}

function focusEventRow(target) {
  const tl = $("replay-timeline");
  if (!tl || typeof tl.querySelectorAll !== "function") return;
  const rows = [...tl.querySelectorAll(".event-row")];
  const row = rows.find((el) => el.dataset && el.dataset.frameIndex === String(target.frameIndex) && el.dataset.kind === target.kind)
    || rows.find((el) => el.dataset && el.dataset.frameIndex === String(target.frameIndex));
  if (row && typeof row.focus === "function") row.focus();
}

// Arrow keys walk the filtered stream only: the handler sits on the index list itself, so it
// never competes with the global replay keys (ArrowLeft/ArrowRight step frames, Space plays).
// Walking jumps the view to the event's frame; the re-render keeps the walk inside the list
// by focusing the row the walk landed on.
function onEventIndexKeydown(event) {
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  if (typeof StudioReplay === "undefined" || !StudioReplay.filterEventIndex || !StudioReplay.stepEvent) return;
  const events = StudioReplay.filterEventIndex(eventIndexEvents(state.eventFilter), state.eventFilter);
  if (!events.length) return;
  event.preventDefault();
  const target = StudioReplay.stepEvent(events, state.index, event.key === "ArrowDown" ? 1 : -1);
  if (!target) return;
  if (target.kind === StudioReplay.LIFE_CHANGES_FILTER?.kind && !state.eventShown) {
    // Follow the keyboard target in a bounded window, not by expanding the whole prefix.
    const limit = StudioReplay.EVENT_INDEX_RENDER_LIMIT;
    state.eventLifeStart = Math.floor(events.indexOf(target) / limit) * limit;
  }
  setPlaying(false);
  go(target.frameIndex);
  focusEventRow(target);
}

function renderEventIndex(events) {
  const box = h("div", { class: "event-index" });
  // The same typeof guard as the model's other call sites: a stub StudioReplay without
  // the index model (the node harnesses) renders an empty box instead of throwing.
  if (typeof StudioReplay === "undefined" || !StudioReplay.filterEventIndex || !StudioReplay.EVENT_INDEX_FILTERS) return box;
  const lifeFilter = StudioReplay.LIFE_CHANGES_FILTER;
  const showingLife = Boolean(lifeFilter && state.eventFilter === lifeFilter.kind);
  const filtered = showingLife ? eventIndexEvents(lifeFilter.kind) : StudioReplay.filterEventIndex(events, state.eventFilter);
  const counts = {};
  for (const event of events) counts[event.kind] = (counts[event.kind] || 0) + 1;
  const filters = h("div", { class: "event-filters", role: "group", "aria-label": "Filter events" });
  for (const filter of [...StudioReplay.EVENT_INDEX_FILTERS, lifeFilter].filter(Boolean)) {
    const count = filter.kind === "all" ? events.length : (counts[filter.kind] || 0);
    filters.append(h("button", {
      type: "button",
      class: `timeline-chip${state.eventFilter === filter.kind ? " active" : ""}`,
      "aria-pressed": state.eventFilter === filter.kind ? "true" : "false",
      "data-life-filter": filter === lifeFilter ? "true" : null,
      onclick: () => {
        state.eventFilter = filter.kind;
        state.eventShown = 0;
        state.eventLifeStart = 0;
        renderReplayTimeline();
        if (filter === lifeFilter) $("replay-timeline").querySelector("[data-life-filter]")?.focus();
      },
    }, filter === lifeFilter ? filter.label : `${filter.label} (${count})`));
  }
  box.append(filters);
  const expanded = state.eventShown > 0;
  const start = showingLife && !expanded ? (state.eventLifeStart || 0) : 0;
  const limit = expanded ? (showingLife ? filtered.length : state.eventShown) : StudioReplay.EVENT_INDEX_RENDER_LIMIT;
  const shown = filtered.slice(start, start + limit);
  // The current stop is the last shown event on or before the viewed frame.
  let activePos = -1;
  for (let i = 0; i < shown.length; i += 1) {
    if (shown[i].frameIndex <= state.index) activePos = i;
    else break;
  }
  const list = h("div", { class: "event-list", role: "list", "aria-label": "Game events", onkeydown: onEventIndexKeydown });
  if (!filtered.length) list.append(h("span", { class: "muted" }, showingLife ? "No recorded life changes." : "No events in this class."));
  shown.forEach((event, i) => list.append(eventIndexRow(event, i === activePos)));
  box.append(list);
  if (filtered.length > shown.length) {
    box.append(h("button", {
      type: "button",
      class: "timeline-chip event-more",
      onclick: () => {
        const target = showingLife ? StudioReplay.stepEvent(filtered, state.index + 1, -1) : null;
        state.eventShown = filtered.length;
        renderReplayTimeline();
        if (target) focusEventRow(target);
      },
    }, `Show all ${filtered.length} events`));
  }
  return box;
}

function renderReplayTimeline() {
  const tl = $("replay-timeline");
  if (!tl) return;
  const available = StudioReplay.isReplayAvailable(state);
  if (!available || !Array.isArray(state.frames) || !state.frames.length) {
    tl.hidden = true;
    tl.textContent = "";
    return;
  }
  const milestones = [];
  let lastTurn = null;
  const lostSeen = new Set();
  for (let i = 0; i < state.frames.length; i += 1) {
    const f = state.frames[i];
    if (!f) continue;
    if (Number.isInteger(f.turn) && f.turn !== lastTurn) {
      lastTurn = f.turn;
      milestones.push({ index: i, label: `Turn ${f.turn}`, kind: "turn" });
    }
    for (const p of f.players || []) {
      if (p && p.lost && !lostSeen.has(p.seat)) {
        lostSeen.add(p.seat);
        milestones.push({ index: i, label: `💀 ${seatName(p.seat)} eliminated`, kind: "elim" });
      }
    }
  }
  const events = eventIndexEvents();
  const lifeOnly = !events.length && StudioReplay.LIFE_CHANGES_FILTER
    && eventIndexEvents(StudioReplay.LIFE_CHANGES_FILTER.kind).length > 0;
  if (!milestones.length && !events.length && !lifeOnly) {
    tl.hidden = true;
    tl.textContent = "";
    return;
  }
  // Keep elimination milestones always + evenly sample turns to fit cleanly in ~18 chips
  const elims = milestones.filter((m) => m.kind === "elim");
  const turns = milestones.filter((m) => m.kind === "turn");
  const maxTurns = Math.max(4, 18 - elims.length);
  const stride = turns.length > maxTurns ? Math.ceil(turns.length / maxTurns) : 1;
  const picked = [
    ...turns.filter((_, idx) => idx === 0 || idx === turns.length - 1 || idx % stride === 0),
    ...elims,
  ].sort((a, b) => a.index - b.index);
  tl.textContent = "";
  tl.append(h("span", { class: "muted" }, "Timeline:"));
  for (let k = 0; k < picked.length; k += 1) {
    const m = picked[k];
    const nextIdx = k + 1 < picked.length ? picked[k + 1].index : state.frames.length;
    const isCurrent = state.index >= m.index && state.index < nextIdx;
    tl.append(h("button", {
      type: "button",
      class: `timeline-chip${m.kind === "elim" ? " elim" : ""}${isCurrent ? " active" : ""}`,
      onclick: () => { setPlaying(false); go(m.index); },
    }, m.label));
  }
  // C5 (#2032): the milestones stay the compact view; the classified event index is the
  // expandable full view behind its toggle chip. The chip renders only when the index
  // model is there — a stub StudioReplay without it (the node harnesses) gets no toggle
  // whose click would throw in renderEventIndex.
  if (typeof StudioReplay !== "undefined" && StudioReplay.buildEventIndex && StudioReplay.filterEventIndex && StudioReplay.EVENT_INDEX_FILTERS) {
    tl.append(h("button", {
      type: "button",
      class: `timeline-chip${state.eventOpen ? " active" : ""}`,
      "aria-expanded": state.eventOpen ? "true" : "false",
      onclick: () => { state.eventOpen = !state.eventOpen; renderReplayTimeline(); },
    }, state.eventOpen ? "Hide events" : lifeOnly ? "Events" : `Events (${events.length})`));
    if (state.eventOpen) tl.append(renderEventIndex(events));
  }
  tl.hidden = false;
}
function step(direction) {
  if (!StudioReplay.isReplayAvailable(state)) return;
  const skipMinor = $("skip").checked;
  const nextIndex = direction >= 0
    ? StudioReplay.stepForward(state.frames, state.index, skipMinor)
    : StudioReplay.stepBackward(state.frames, state.index, skipMinor);
  go(nextIndex);
}
function prevTurn() {
  if (!StudioReplay.isReplayAvailable(state)) return;
  go(StudioReplay.prevTurn(state.frames, state.index));
}
function nextTurn() {
  if (!StudioReplay.isReplayAvailable(state)) return;
  go(StudioReplay.nextTurn(state.frames, state.index));
}
function setPlaying(on) {
  const active = Boolean(on) && StudioReplay.isReplayAvailable(state);
  state.playing = active;
  $("play").textContent = active ? "⏸ Pause" : "▶ Play";
  clearTimeout(state.timer);
  if (active) tick();
}
function tick() {
  if (!state.playing || !StudioReplay.isReplayAvailable(state)) { setPlaying(false); return; }
  if (state.index >= state.frames.length - 1) {
    // a running AI game keeps playing as frames arrive; a finished one stops at its end
    if (!state.running) { setPlaying(false); return; }
  } else step(1);
  let delay = Number($("speed").value);
  // MP-18 (#1943): optional auto-slow — while a declared attack is lethal at a seat, the
  // playback tempo halves for this combat phase only (the AI delay on the server is untouched).
  if (delay > 0 && typeof tickerSlowOnLethal !== "undefined" && tickerSlowOnLethal && typeof tickerLethalNow !== "undefined" && tickerLethalNow.some((r) => r.lethal)) delay *= 2;
  state.timer = setTimeout(tick, delay);
}

// ---- loading -------------------------------------------------------------------------------
async function ensureCardFacts(names) {
  const missing = [...new Set(names)].filter((name) => name && name !== "(verdeckt)" && !(name in state.facts));
  if (!missing.length) return;
  const batch = missing.slice(0, 2000);
  try {
    Object.assign(state.facts, await api("/api/public-cards", "POST", { names: batch }));
  } catch (error) {
    /* keep facts absent so a later request retries */
    return;
  }
  for (const name of batch) if (!(name in state.facts)) state.facts[name] = null;
}
function collectPilotStateCardNames(ps) {
  const names = [];
  if (!ps || typeof ps !== "object") return names;
  for (const player of ps.players || []) {
    for (const zone of ["battlefield", "hand", "command", "graveyard", "exile"]) {
      for (const item of player[zone] || []) {
        const n = typeof item === "string" ? item : (item && item.name);
        if (n && n !== "(verdeckt)") names.push(n);
      }
    }
  }
  for (const item of ps.stack || []) {
    const n = typeof item === "string" ? item : (item && !item.face_down && item.name);
    if (n && n !== "(verdeckt)") names.push(n);
  }
  return names;
}
async function loadFacts(from) {
  const names = [];
  for (const frame of state.frames.slice(from)) {
    for (const player of frame.players || []) {
      for (const card of player.battlefield || []) if (card && card.name) names.push(card.name);
      for (const zone of ["hand", "command", "graveyard", "exile"]) {
        for (const n of player[zone] || []) if (typeof n === "string" && n) names.push(n);
      }
    }
    for (const n of frame.stack || []) if (typeof n === "string" && n) names.push(n);
    if (frame.source) names.push(String(frame.source));
  }
  await ensureCardFacts(names);
}
// MP-01 (#1934): the frames of a game enter only through the snapshot store, which freezes
// them, stamps a monotone localSeq (its own counter, not engine state) and drops late packets (see snapshot_store.js). A new
// game — and the reload when the hands are revealed — starts a fresh store, so its versions
// count that game's snapshots from 1.
function snapshotStore() {
  if (!state.snapshotStore) {
    if (typeof StudioSnapshotStore === "undefined") {
      // A missing script is a real fault: say so, and keep the board drawing without the store's guarantees.
      noteMissingModule("snapshot_store.js");
      const notes = new WeakMap();
      state.snapshotStore = {
        admit: (packet) => ({ accepted: packet.frames, discarded: 0, stalePacket: false, gap: false }),
        revision: () => null,
        annotate: (frame, key, value) => { if (frame) notes.set(frame, { ...notes.get(frame), [key]: value }); },
        annotation: (frame, key) => (frame && notes.has(frame) ? notes.get(frame)[key] : undefined)
      };
    } else {
      state.snapshotStore = StudioSnapshotStore.createStore();
    }
  }
  return state.snapshotStore;
}
function resetSnapshotStore() {
  state.snapshotStore = null; // the next snapshotStore() call starts a fresh one
}
// One load at a time: loads run one after the other, so two calls never ask for the same frames
// and an older answer can never overwrite a newer pending decision.
let loadTail = Promise.resolve();
// opts.hold: the follow loop asks the server to hold the request until the game changed (#1593).
// Every other load (after an own answer, a concede, a reload) is wanted now, so it ends a held
// request that is still waiting, and a held request that has not started yet is asked plainly.
// opts.prefetched: a state the server already sent (with an own answer); used instead of the first
// request when StudioFollow.usableAnswerState accepts it, otherwise the page asks as before.
function loadMore(opts) {
  const hold = Boolean(opts && opts.hold);
  const prefetched = (opts && opts.prefetched) || null;
  if (!hold) { state.foreground += 1; abortHeldRequest(); }
  const run = loadTail.then(() => loadMoreOnce(hold, prefetched));
  loadTail = run.catch(() => { /* the caller of this load sees the error */ });
  if (!hold) { const done = () => { state.foreground -= 1; }; run.then(done, done); }
  return run;
}
function abortHeldRequest() {
  if (state.pollAbort) { state.pollAbort.abort(); state.pollAbort = null; }
}
function resetFrames() {
  // The frames are loaded again from the start after a reset (hands revealed):
  // that reload is catch-up, never live — disarm the audio gate so the history
  // stays silent; loadMoreOnce re-arms it when the reload finishes (#1941).
  if (typeof disarmAudioLive === "function") disarmAudioLive();
  Object.assign(state, { frames: [], lines: [], logRuns: [], seatKeys: [], appliedTable: null, eventCache: null, eventShown: 0, eventLifeStart: 0, prevLifeFrame: null, prevLifeIndex: -1, prevLifeGameId: null, seatLifeDeltas: {}, radarHighlight: null });
  if ($("cmd-radar")) { $("cmd-radar").textContent = ""; $("cmd-radar").hidden = true; }
  resetSnapshotStore();
  if (typeof resetDirector === "function") resetDirector();
  $("log").textContent = ""; $("table").textContent = ""; delete $("table").dataset.banner;
  if (typeof resetRecap === "function") resetRecap();
}
async function loadMoreOnce(hold, prefetched) {
  let added = false;
  const gameId = state.gameId;
  let holdThis = Boolean(hold) && state.foreground === 0;
  let ready = prefetched || null;
  let loadedTotal = null;
  let sawGap = false;
  for (;;) {
    const requestedStart = state.frames.length;
    let page;
    if (ready && StudioFollow.usableAnswerState(ready, gameId, requestedStart, state.revision)) {
      page = ready;
    } else {
      const endpoint = StudioFollow.statePath(gameId, requestedStart, state.interactive, state.revision, holdThis);
      let controller = null;
      if (holdThis && state.interactive && state.revision !== null) { controller = new AbortController(); state.pollAbort = controller; }
      try {
        page = await api(endpoint, "GET", undefined, controller ? controller.signal : undefined);
      } finally {
        if (controller && state.pollAbort === controller) state.pollAbort = null;
      }
    }
    ready = null; // a state sent with an answer is used once, for the first page only
    holdThis = false; // the pages after the first one are asked for at once
    if (state.gameId !== gameId) return false; // another game was opened meanwhile
    const hasHumans = Boolean(page.interactive || (page.header && Array.isArray(page.header.human_seats) && page.header.human_seats.length));
    if (hasHumans && !state.interactive) {
      state.interactive = true;
      continue;
    }
    if (state.interactive && page.hands_revealed && !state.handsRevealed && state.frames.length) {
      // The game ended while this page watched it: the frames held so far were served without the
      // AI hands. Load them again from the start, once, now that the server reveals them.
      // That list also holds the AI passes the running game left out, so it is numbered anew:
      // remember the viewed decision, not its position (#2566).
      state.handsRevealed = true;
      state.reanchor = { gameId, shown: state.index, atEnd: state.index >= state.frames.length - 1 };
      resetFrames();
      added = true;
      continue;
    }
    if (page.frames.length && page.start !== requestedStart) continue; // stale page: ask again
    // A page older than the revision the snapshot store is bound to is a late packet: take over
    // nothing from it (not its revision, header, result or pending decision) and end this load.
    // The follow loop asks again from the revision the page still holds.
    const heldRevision = snapshotStore().revision();
    const pageRevision = state.interactive ? StudioFollow.parseRevision(page) : null;
    if (pageRevision !== null && heldRevision !== null && pageRevision < heldRevision) break;
    state.header = page.header;
    state.cohortRecord = { cohort: page.cohort, played_seats: page.played_seats, table_size: page.table_size };
    renderCohortPill();
    state.result = page.result;
    state.running = page.running;
    state.waitingForSeat = page.running && Number.isInteger(page.waiting_for_seat) ? page.waiting_for_seat : null;
    state.tableNow = page.running && page.table_now && typeof page.table_now === "object" ? { ...page.table_now, n: (page.total || 0) + 1 } : null;
    state.revision = state.interactive ? StudioFollow.parseRevision(page) : null;
    const rawForced = page.forced_passes_answered_by_engine;
    if (typeof rawForced === "number" && Number.isFinite(rawForced) && rawForced >= 0) {
      state.forcedPasses = rawForced;
    } else if (rawForced === null || !state.interactive) {
      state.forcedPasses = null;
    }
    if (state.interactive) {
      if (page.running && typeof page.ai_delay_ms === "number" && Number.isFinite(page.ai_delay_ms)) {
        lastServerAiDelay = page.ai_delay_ms;
      }
      state.humanSeats = Array.isArray(page.human_seats) ? page.human_seats : [];
      const prevDecisionId = state.pendingDecision ? state.pendingDecision.decision_id : null;
      adoptPendingDecision(page.pending_decision || null);
      if (page.pending_decision && page.pending_decision.decision_id !== prevDecisionId && state.humanSeats.includes(page.pending_decision.seat) && typeof studioAudio === "function") {
        const engine = studioAudio();
        if (engine) engine.alertPriority({ humanSeats: state.humanSeats, humanSeat: state.humanSeats[0], seatCount: 0 });
      }
      if (typeof ensureCardFacts === "function" && typeof collectPilotStateCardNames === "function" && page.pending_decision && page.pending_decision.pilot_state) {
        await ensureCardFacts(collectPilotStateCardNames(page.pending_decision.pilot_state));
        if (state.gameId !== gameId) return false;
      }
      state.canConcede = Boolean(page.can_concede);
      // absent: an older log read from disk; openGame has cleared both for another game
      if (Array.isArray(page.conceded_seats)) state.concededSeats = page.conceded_seats;
      if (Array.isArray(page.eliminated_seats)) state.eliminatedSeats = page.eliminated_seats;
      state.concedePendingDecision = Boolean(page.concede_pending_decision);
      state.handsRevealed = Boolean(page.hands_revealed);
    } else {
      state.humanSeats = [];
      state.pendingDecision = null;
      state.canConcede = false;
      state.concededSeats = [];
      state.eliminatedSeats = [];
      state.concedePendingDecision = false;
      state.handsRevealed = false;
    }
    const verdict = snapshotStore().admit({
      frames: page.frames,
      start: page.start,
      revision: state.interactive ? StudioFollow.parseRevision(page) : null
    });
    if (typeof page.total === "number") loadedTotal = page.total;
    if (verdict.gap) { sawGap = true; break; } // the packet does not continue the held frames: ask again later
    if (verdict.accepted.length) {
      const from = state.frames.length;
      state.frames.push(...verdict.accepted);
      await loadFacts(from);
      if (state.gameId !== gameId) return false;
      appendLog(from);
      if (typeof observeRecapFrames === "function") observeRecapFrames();
      if (typeof emitAudioForFrames === "function") emitAudioForFrames(from);
      added = true;
    }
    if (state.frames.length >= page.total) break;
  }
  if (typeof armAudioLive === "function") armAudioLive(); // initial catch-up finished: frames arriving from now on are live
  const anchor = state.reanchor;
  if (anchor && anchor.gameId === gameId && state.frames.length
    && !sawGap && (loadedTotal === null || state.frames.length >= loadedTotal)) {
    state.reanchor = null;
    let left = anchor.atEnd ? -1 : anchor.shown;
    // the same rule as games.is_hidden_ai_pass: these frames were not in the list viewed before
    const at = state.frames.findIndex((frame) => {
      const passed = { priority: "Pass priority", choose_use: "No" }[frame.decision_class];
      const answered = passed && Array.isArray(frame.chosen) && frame.chosen.length === 1 && frame.chosen[0] === passed;
      if ((answered || frame.declined === true) && !state.humanSeats.includes(frame.seat)) return false;
      left -= 1;
      return left === -1;
    });
    state.index = at < 0 ? state.frames.length - 1 : at;
  }
  state.index = Math.max(0, Math.min(state.index, state.frames.length - 1));
  $("position").max = String(Math.max(0, state.frames.length - 1));
  return added;
}
let lastServerAiDelay = null;
async function openGame(gameId) {
  if (typeof syncEngineStartBusy === "function") syncEngineStartBusy(false);
  setPlaying(false); clearTimeout(state.poll); abortHeldRequest(); state.followGen += 1;
  lastServerAiDelay = null;
  state.reanchor = null;
  if (typeof disarmAudioLive === "function") disarmAudioLive();
  const listed = state.games.find((entry) => entry.game_id === gameId);
  const listedInteractive = Boolean(listed && listed.header && Array.isArray(listed.header.human_seats) && listed.header.human_seats.length);
  Object.assign(state, { gameId, cohortRecord: null, focusSeat: null, grudgeSeat: null, radarHighlight: null, frames: [], lines: [], logRuns: [], logQuery: "", eventFilter: "all", eventOpen: false, eventShown: 0, eventLifeStart: 0, eventCache: null, index: 0, seatKeys: [], appliedTable: null, header: null, result: null, postgame: null, postgameGameId: null, postgameLoadingFor: null, postgameFailedFor: null, liveCommanders: null, liveCommandersGameId: null, prevLifeFrame: null, prevLifeIndex: -1, prevLifeGameId: null, seatLifeDeltas: {}, interactive: listedInteractive, humanSeats: [], pendingDecision: null, pendingDecisionId: null, selectedOptions: [], orderList: [], submitting: false, canConcede: false, concededSeats: [], eliminatedSeats: [], concedePendingDecision: false, conceding: false, handsRevealed: false, forcedPasses: null, autoPassAttempt: null, lastOwnPriority: null, stagedHand: null, autoPayPlan: null, autoPayAttempt: null, attackPlan: null, attackPlanAttempt: null, fanOpen: [], fanCollapsed: [], keepStageOnCancel: false, pollFailures: 0, revision: null, snapshotStore: null, ownCombat: StudioPlayP1a.emptyCombatLedger(), combatPreview: null, recapTracker: null, recapCursor: 0, recapChips: [], ff: { on: false, label: "", startTurn: null, stopOnOpponentStack: true }, director: { active: false, tempo: "1x", haltedAt: null, haltSeats: [], haltTurn: null } });
  if ($("postgame-sheet")) { $("postgame-sheet").hidden = true; $("postgame-sheet").textContent = ""; if ($("postgame-sheet").dataset) delete $("postgame-sheet").dataset.gameId; }
  if (typeof renderRecapRail === "function") renderRecapRail();
  if ($("log-search")) $("log-search").value = "";
  if (typeof StudioSeatPlate !== "undefined") StudioSeatPlate.resetPulses();
  if ($("table-mode-bar")) $("table-mode-bar").hidden = true;
  ffStatus(""); showConnectionLost(0, ""); renderCohortPill();
  $("log").textContent = ""; $("table").textContent = ""; delete $("table").dataset.banner;
  try {
    await loadMore();
    if (state.gameId !== gameId) return;
    const header = state.header || {};
    const jarShort = header.bridge_jar_sha256 ? String(header.bridge_jar_sha256).slice(0, 12) : "–";
    const epochLabel = header.covered_by_sealed_epoch ? "sealed" : (header.bridge_qualification_state || "unknown");
    // The same reading as the pill (the server's cohort), so the two statements never differ.
    const cohort = StudioCohort.cohortOf(state.cohortRecord);
    const modeLabel = cohort === StudioCohort.PLAYED ? "Human vs. AI" : cohort === StudioCohort.SIMULATED ? `AI: ${header.pilot || "?"}` : "Origin unknown";
    const seedLabel = header.seed !== undefined && header.seed !== null ? `Seed ${header.seed}` : "Seed unknown";
    $("game-info").textContent = `${seedLabel} · Rules: XMage ${String(header.engine_commit || "").slice(0, 10) || "–"} · Bridge JAR: ${jarShort} · Epoch: ${epochLabel} · ${modeLabel} · started ${header.started_at || "–"}`;
    $("game-info").title = $("game-info").textContent;
    $("table").classList.toggle("one", (header.seats || []).length <= 1);
    if (state.interactive && state.frames.length) state.index = state.frames.length - 1;
    const speedEl = $("speed");
    if (state.interactive && lastServerAiDelay !== null && speedEl) {
      const value = String(lastServerAiDelay);
      const hasOption = speedEl.options && [...speedEl.options].some((opt) => String(opt.value) === value);
      if (!speedEl.options || hasOption) speedEl.value = value;
    }
    render();
    follow();
  } catch (error) {
    if (state.gameId !== gameId) return;
    const detail = formatPlayError(error);
    state.running = false;
    state.result = { status: "failed", failure_class: "load_failed", failure_message: detail };
    if ($("game-info")) {
      $("game-info").textContent = `Could not open game: ${detail}`;
      $("game-info").title = $("game-info").textContent;
    }
    if ($("table")) {
      $("table").replaceChildren(buildResultErrorCard(state.result));
    }
    toast(`Game could not be opened: ${detail}`, 8000);
  }
}
const POLL_FAILURES_BEFORE_BANNER = 2;
function showConnectionLost(failures, detail) {
  const banner = $("conn-status");
  if (!banner) return;
  banner.hidden = failures < POLL_FAILURES_BEFORE_BANNER;
  if (typeof renderPlayLiveCommand === "function") renderPlayLiveCommand();
  if (banner.hidden) {
    banner.replaceChildren();
    return;
  }
  const safeDetail = (typeof StudioUI !== "undefined" && StudioUI.sanitizeTechnicalText)
    ? StudioUI.sanitizeTechnicalText(detail || "")
    : String(detail || "");
  banner.replaceChildren(
    ...StudioUI.kids(
      h("span", { class: "conn-status-msg" },
        `Connection to the Studio lost — ${failures} checks in a row failed. The page keeps retrying automatically; whether the game is still running is unknown.`
      ),
      h("span", { class: "conn-status-actions" },
        h("button", {
          type: "button",
          class: "primary",
          onclick: async () => {
            if (!state.gameId) return;
            try {
              await loadMore({ hold: false });
              state.pollFailures = 0;
              showConnectionLost(0, "");
              render();
              if (state.running) follow();
            } catch (error) {
              state.pollFailures += 1;
              showConnectionLost(state.pollFailures, error.message);
            }
          },
        }, "Reconnect"),
        h("button", {
          type: "button",
          onclick: async () => {
            try {
              await listGames(state.gameId);
              focusGameList();
            } catch (error) {
              toast(`Game list not reachable: ${formatPlayError(error)}`);
            }
          },
        }, "Back to the game list")
      ),
      safeDetail
        ? h("details", { class: "conn-status-details" },
            h("summary", {}, "Technical details"),
            h("span", {}, `${failures} checks failed: ${safeDetail}`))
        : null
    )
  );
}
// ---- director mode (#1953, MP-28): watch the rest of the game from the director's chair ----
// After the human's own elimination the spectator view and the continued run already exist
// (bridge audit #1933, Q10: the server loop plays the game to its end on its own). New here are
// only the entry panel with its short summary, the tempo switch on the existing speed endpoint,
// the life chart over the recorded frames, and one halt in the follow loop: at the "to the next
// knockout" tempo the page stops jumping to the newest frame at the first frame that publishes a
// new elimination — a viewing halt only; the game itself keeps running on the server. The chart
// always shows the full recorded frame history: the halt holds the board view, not the chart.
// Placement and the engine's loss reason are bridge data (A-22, #1905) and are never derived
// here — the summary shows "unknown" for both, except for the one fact the page's own flow
// knows: that the human conceded. The call sites in renderHumanDecision, followTick, resetFrames,
// listGames and go sit behind typeof guards: the node harnesses lift those functions out of this
// file on their own, where the director helpers do not exist.
// Tempo ladder on the existing speed system (setAiDelay posts ai_delay_ms, server range
// 0–5000): 1x is the existing "1 s" step, 4x the existing default step of 250 ms, and the
// knockout tempo is "No pause" (0 ms) with the halt armed.
const DIRECTOR_TEMPOS = [["1x", 1000], ["2x", 500], ["4x", 250], ["knockout", 0]];
function freshDirectorState() {
  return { active: false, tempo: "1x", haltedAt: null, haltSeats: [], haltTurn: null };
}
function resetDirector() {
  state.director = freshDirectorState();
}
function directorTempoDelay(tempo) {
  const row = DIRECTOR_TEMPOS.find(([name]) => name === tempo);
  return row ? row[1] : 1000;
}
function applyDirectorTempo() {
  const d = state.director;
  if (!d || !d.active) return;
  void setAiDelay(directorTempoDelay(d.tempo));
}
function enterDirectorMode() {
  if (!state.running || !isHumanSpectator()) return;
  const tempo = state.director && state.director.tempo ? state.director.tempo : "1x";
  state.director = { ...freshDirectorState(), active: true, tempo };
  applyDirectorTempo();
  render();
}
function exitDirectorMode() {
  resetDirector();
  if (document.body && document.body.classList) document.body.classList.remove("director-mode");
  if (state.interactive && state.running) void setAiDelay(Number($("speed").value));
  render();
}
function setDirectorTempo(tempo) {
  const d = state.director;
  if (!d || !d.active) return;
  if (d.haltedAt !== null) resumeDirector();
  state.director.tempo = tempo;
  applyDirectorTempo();
  render();
}
function resumeDirector() {
  const d = state.director;
  if (!d || !d.active) return;
  d.haltedAt = null;
  d.haltSeats = [];
  d.haltTurn = null;
  go(Math.max(0, state.frames.length - 1));
}
// Navigating away from the halt frame ends the halt (review P3-1 on #1953): the halt
// record was only cleared by resumeDirector, a tempo change and the resets, so a manual
// jump on the timeline — above all to the live tail — moved the view but left the record
// behind, and the panel kept showing "Held at the knockout" and offering Resume while
// the view already sat at the live end. go() is the one navigation funnel, so it releases
// the halt whenever it lands the view on a frame other than the halt frame. Landing
// exactly on the halt frame keeps it — followTick's own go(directorTailTarget()) lands
// there when a halt is taken, so the hold itself is untouched — and with the record
// cleared, directorTailTarget re-arms: the next knockout halts the view again.
function clearDirectorHaltOffFrame() {
  const d = state.director;
  if (!d || d.haltedAt === null || state.index === d.haltedAt) return;
  d.haltedAt = null;
  d.haltSeats = [];
  d.haltTurn = null;
}
// The follow loop's tail target: normally the newest frame. With the knockout tempo armed and
// no halt taken yet, the first frame after the current view that publishes a new elimination —
// the view then sits before the tail, so later follow ticks no longer advance it.
function directorTailTarget() {
  const last = Math.max(0, state.frames.length - 1);
  const d = state.director;
  if (!d || !d.active || d.tempo !== "knockout" || d.haltedAt !== null) return last;
  if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.nextKnockoutIndex) return last;
  const hit = StudioBoardUX.nextKnockoutIndex(state.frames, state.index);
  if (!hit) return last;
  d.haltedAt = hit.index;
  d.haltSeats = hit.seats;
  d.haltTurn = hit.turn;
  return hit.index;
}
// The short summary after the human's own elimination, only from published values: the frames
// (elimination turn, life start to 0) and the one flow fact the page knows itself (a concede).
// Commander damage is not computed here and stays "unknown".
function directorSummaryLines(seat) {
  const lines = [];
  const conceded = (Array.isArray(state.concededSeats) ? state.concededSeats : []).includes(seat);
  const info = typeof StudioBoardUX !== "undefined" && StudioBoardUX.seatEliminationInfo
    ? StudioBoardUX.seatEliminationInfo(state.frames, seat)
    : null;
  if (conceded) lines.push(`Reason: you conceded${info && info.turn !== null ? ` (turn ${info.turn})` : ""}`);
  else lines.push("Reason: unknown — the engine does not publish why a seat lost");
  lines.push("Placement: unknown — the engine does not publish placements");
  if (info && info.turn !== null && !conceded) lines.push(`Eliminated in turn ${info.turn}`);
  if (info && info.startLife !== null) lines.push(`Life: ${info.startLife} → 0`);
  lines.push("Commander damage taken: unknown");
  return lines;
}
function directorLifeChart() {
  const wrap = h("div", { class: "director-chart-wrap" });
  if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.lifeHistorySeries) return wrap;
  if (typeof document.createElementNS !== "function") return wrap;
  const series = StudioBoardUX.lifeHistorySeries(state.frames);
  if (!series.length) return wrap;
  const width = 264;
  const height = 72;
  const pad = 4;
  const maxLife = Math.max(40, ...series.flatMap((entry) => entry.points.map((p) => p.life)));
  const maxIndex = Math.max(1, state.frames.length - 1);
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "director-chart");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Life totals over the recorded frames");
  for (const entry of series) {
    if (entry.points.length >= 2) {
      const pts = entry.points.map((p) => `${Math.round(pad + (p.index / maxIndex) * (width - 2 * pad))},${Math.round(height - pad - (p.life / maxLife) * (height - 2 * pad))}`).join(" ");
      const line = document.createElementNS(SVG_NS, "polyline");
      line.setAttribute("class", `director-line dl-${entry.seat}`);
      line.setAttribute("points", pts);
      svg.append(line);
    } else if (entry.points.length === 1) {
      const p = entry.points[0];
      const dot = document.createElementNS(SVG_NS, "circle");
      dot.setAttribute("class", `director-dot dl-${entry.seat}`);
      dot.setAttribute("cx", String(Math.round(pad + (p.index / maxIndex) * (width - 2 * pad))));
      dot.setAttribute("cy", String(Math.round(height - pad - (p.life / maxLife) * (height - 2 * pad))));
      dot.setAttribute("r", "2.5");
      svg.append(dot);
    }
  }
  wrap.append(svg);
  wrap.append(h("div", { class: "director-legend" },
    series.map((entry) => h("span", { class: `s${entry.seat}` },
      `${seatName(entry.seat)}: ${entry.currentLife === null ? "?" : entry.currentLife}${entry.lost ? " (out)" : ""}`))));
  return wrap;
}
function renderDirectorPanel() {
  const panel = $("director-panel");
  if (!panel) return;
  const d = state.director;
  if (document.body && document.body.classList) {
    document.body.classList.toggle("director-mode", Boolean(d && d.active));
  }
  panel.textContent = "";
  if (!state.interactive || !isHumanSpectator()) { panel.hidden = true; return; }
  if (!d || !d.active) {
    if (!state.running) { panel.hidden = true; return; }
    panel.hidden = false;
    panel.className = "director-panel entry";
    const seat = state.humanSeats[0];
    panel.append(
      h("h3", { class: "director-title" }, "You are out — how do you want to continue?"),
      h("ul", { class: "director-summary" }, directorSummaryLines(seat).map((line) => h("li", null, line))),
      h("div", { class: "director-actions" },
        state.header && state.header.private_seats ? null : h("button", { type: "button", onclick: () => { newGame(); } }, "New game"),
        h("button", { type: "button", onclick: () => enterDirectorMode() }, "Director mode — keep watching"))
    );
    return;
  }
  panel.hidden = false;
  panel.className = "director-panel active";
  const halted = d.haltedAt !== null;
  const status = !state.running
    ? "The game has ended."
    : halted
      ? `Held at the knockout: ${(d.haltSeats || []).map((s) => seatName(s)).join(", ")} eliminated${d.haltTurn !== null ? ` in turn ${d.haltTurn}` : ""}. The game keeps running on the server.`
      : d.tempo === "knockout"
        ? "Running with no pause to the next knockout — the view will hold there."
        : `Watching live at ${d.tempo}.`;
  panel.append(
    h("h3", { class: "director-title" }, "Director mode"),
    h("div", { class: "director-tempos", role: "group", "aria-label": "Director tempo" },
      DIRECTOR_TEMPOS.map(([name, delay]) => h("button", {
        type: "button",
        "aria-pressed": d.tempo === name ? "true" : "false",
        title: name === "knockout" ? "No pause: run to the next knockout, then hold the view there" : `${name}: ${delay} ms pause before visible AI steps`,
        onclick: () => setDirectorTempo(name),
      }, name === "knockout" ? "To next knockout" : name))),
    h("p", { class: "director-status" }, status),
    halted && state.running ? h("button", { type: "button", class: "primary", onclick: () => resumeDirector() }, "Resume — catch up to the live game") : null,
    directorLifeChart(),
    h("button", { type: "button", onclick: () => exitDirectorMode() }, "Exit director mode")
  );
}
// The follow loop (#1593). While a live game of a human runs, the page asks the server to hold each
// state request until the game changed, so a new decision shows up as soon as the engine published
// it, not at the next fixed interval. Without a revision from the server, or after a failed request,
// the fixed intervals of StudioFollow.legacyIntervalMs apply. Frames are always requested from the
// number the page already holds, so a dropped connection loses none.
function follow() {
  clearTimeout(state.poll);
  abortHeldRequest();
  state.followGen += 1;
  if (!state.running) return;
  armFollow(state.followGen, false, false, 0);
}
function armFollow(generation, held, failed, elapsedMs, changed) {
  clearTimeout(state.poll);
  const delay = StudioFollow.nextDelayMs({
    interactive: state.interactive, fastForward: state.ff.on, hasPendingDecision: Boolean(state.pendingDecision),
    revision: state.revision, failed, held, changed: Boolean(changed), elapsedMs
  });
  state.poll = setTimeout(() => followTick(generation), delay);
}
async function followTick(generation) {
  const atEnd = state.index >= state.frames.length - 1;
  const held = state.interactive && state.revision !== null;
  const revisionBefore = state.revision;
  const startedAt = performance.now();
  let added = null;
  let failed = false;
  try {
    added = await loadMore({ hold: held });
  } catch (error) {
    if (error.name === "AbortError") {
      // An own load ended the held request: ask again once it is done (unless a newer loop took over).
      if (generation === state.followGen) armFollow(generation, false, false, 0);
      return;
    }
    if (error.status === 404) {
      // The game is gone (deleted): that is not a lost connection; stop following it.
      state.running = false;
      if (typeof renderPlayLiveCommand === "function") renderPlayLiveCommand();
      toast("The game no longer exists (deleted).");
      refreshTitles();
      return;
    }
    // No silent retry: after a few failures in a row the page says the connection is lost.
    failed = true;
    state.pollFailures += 1;
    showConnectionLost(state.pollFailures, error.message);
  }
  if (added !== null) {
    state.pollFailures = 0;
    showConnectionLost(0, "");
    if (added && atEnd && !state.playing) go(typeof directorTailTarget === "function" ? directorTailTarget() : Math.max(0, state.frames.length - 1));
    else if (StudioFollow.viewKey(viewState()) !== state.renderedKey) render();
  }
  if (!state.running) {
    if (state.gameId && state.result && (!state.postgame || state.postgame.game_id !== state.gameId) && state.postgameLoadingFor !== state.gameId && state.postgameFailedFor !== state.gameId) {
      void loadPostgameSheet(state.gameId);
    }
    refreshTitles();
    return;
  }
  if (generation !== state.followGen) return; // a newer follow loop took over
  armFollow(generation, held, failed, performance.now() - startedAt, state.revision !== revisionBefore);
}
async function refreshTitles() {
  try { state.games = await api("/api/games"); } catch (error) { return; }
  for (const option of $("game-select").options) {
    const game = state.games.find((entry) => entry.game_id === option.value);
    if (game) option.textContent = gameTitle(game);
  }
}
function gameTitle(game) {
  const hdr = game.header || {};
  const seats = (hdr.seats || []).map((seat) => (seat.commanders || []).join(" + ") || seat.deck_id).filter(Boolean).join(" · ");
  const cohortMark = StudioCohort.mark(game, "en");
  const res = game.result || {};
  const reachedEnd = Boolean(game.game_reached_engine_end || res.game_reached_engine_end);
  const shutdownDisp = game.shutdown_disposition || res.shutdown_disposition || "";
  const finished = res.status === "finished" || game.status === "finished";
  const hasFailureReason = Boolean(res.failure_class || (res.failure_message && res.failure_message !== "abgebrochen"));
  let end = "cancelled";
  if (game.running) {
    end = "running";
  } else if (finished) {
    end = `Winner ${(res.winner_seats || []).map(seatName).join(", ") || "none"}`;
  } else if (reachedEnd && shutdownDisp) {
    end = `not counted (${shutdownDisp})`;
  } else if (hasFailureReason) {
    const label = (typeof StudioUI !== "undefined" && StudioUI.mapFailureReason)
      ? StudioUI.mapFailureReason(res.failure_class || res.failure_message)
      : String(res.failure_class || "Error");
    end = `failed (${label})`;
  }
  const skipped = Number(res.forced_decisions_skipped || 0);
  const skippedPart = skipped > 0 ? ` (+ ${skipped} forced passes)` : "";
  const parts = [
    seats || (res.failure_class === "start_failed" ? "Start failed" : game.game_id || "Game"),
    hdr.seed !== undefined && hdr.seed !== null ? `Seed ${hdr.seed}` : null,
    `${game.frames ?? 0} decisions${skippedPart}`,
    end,
  ].filter(Boolean);
  return `${cohortMark ? `[${cohortMark.cohort === StudioCohort.PLAYED ? "Human" : cohortMark.text}] ` : ""}${parts.join(" · ")}`;
}
// ---- new game ------------------------------------------------------------------------------
const LAST_TABLE_STORAGE_KEY = "studio.play.lastTable";
const STYLE_OPTION_VALUES = ["0.0", "0.25", "0.5", "0.75", "1.0"];

function normalizeStyleOption(value) {
  const str = String(value ?? "");
  if (STYLE_OPTION_VALUES.includes(str)) return str;
  const num = Number(value);
  if (Number.isFinite(num)) {
    const matched = STYLE_OPTION_VALUES.find((opt) => Number(opt) === num);
    if (matched) return matched;
  }
  return "0.5";
}

function readLastTable() {
  try {
    const raw = localStorage.getItem(LAST_TABLE_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || typeof parsed.revision_id !== "string" || !Array.isArray(parsed.opponents) || !parsed.opponents.length) {
      return null;
    }
    return parsed;
  } catch (error) {
    return null;
  }
}

function writeLastTable(entry) {
  try {
    localStorage.setItem(LAST_TABLE_STORAGE_KEY, JSON.stringify(entry));
  } catch (error) { /* private mode: no memory */ }
  syncRematchButton();
}

function syncRematchButton() {
  const btn = $("rematch-btn");
  if (!btn) return;
  btn.hidden = !readLastTable();
}


async function rematchLastTable() {
  const saved = readLastTable();
  if (!saved) { syncRematchButton(); newGame(); return; }
  const btn = $("rematch-btn");
  if (btn) btn.disabled = true;
  try {
    const table = await api("/api/table");
    if (!table || !table.engine || !table.engine.ready) {
      newGame();
      return;
    }
    const revisions = (table.decks || []).flatMap((deck) => (deck.branches || []).map((branch) => branch.revision_id));
    const revSet = new Set(revisions);
    const oppSet = new Set([...(table.opponents || []).map((deck) => deck.deck_id), ...revisions]);
    const offered = saved.human ? OPPONENT_COUNTS_PLAY : OPPONENT_COUNTS_AI;
    const oppList = saved.opponents.map((id) => String(id));
    const valid = revSet.has(saved.revision_id)
      && offered.includes(oppList.length)
      && new Set(oppList).size === oppList.length
      && oppList.every((id) => oppSet.has(id));
    if (!valid) {
      newGame();
      return;
    }
    const ownStyle = { value: normalizeStyleOption(saved.ownStyle) };
    const ownStyleVal = Number(ownStyle.value);
    const oppStyleVals = oppList.map((_, idx) => {
      const raw = Array.isArray(saved.oppStyles) ? saved.oppStyles[idx] : undefined;
      return Number(normalizeStyleOption(raw));
    });
    const body = {
      revision_id: saved.revision_id,
      opponent_ids: oppList,
      seed: Math.floor(Math.random() * 1000000),
      style: Number(ownStyle.value),
      seat_styles: [ownStyleVal, ...oppStyleVals],
    };
    if (saved.human) {
      body.human_seats = [0];
      body.decision_timeout_seconds = 0; // explicit: unlimited, the bridge default of 120 s must not apply
      body.ai_delay_ms = Number($("speed").value);
    }
    const rawSavedFree = saved.freeMulligans;
    const parsedSavedFree = (rawSavedFree !== undefined && rawSavedFree !== null && rawSavedFree !== "" && typeof rawSavedFree !== "boolean")
      ? Number(rawSavedFree)
      : NaN;
    const savedFree = Number.isFinite(parsedSavedFree)
      ? Math.max(0, Math.min(7, Math.floor(parsedSavedFree)))
      : null;
    if (savedFree !== null) body.free_mulligans = savedFree;
    const savedRange = typeof StudioSeatPlate !== "undefined" && StudioSeatPlate.normalizeTableOptions
      ? StudioSeatPlate.normalizeTableOptions({ rangeOfInfluence: saved.rangeOfInfluence }).rangeOfInfluence
      : (["ALL", "ONE", "TWO"].includes(String(saved.rangeOfInfluence || "ALL").toUpperCase())
          ? String(saved.rangeOfInfluence || "ALL").toUpperCase()
          : "ALL");
    if (savedRange !== "ALL") body.range_of_influence = savedRange;
    const made = await api("/api/games", "POST", body);
    writeLastTable({
      revision_id: saved.revision_id,
      human: Boolean(saved.human),
      count: oppList.length,
      opponents: oppList,
      ownStyle: ownStyleVal,
      oppStyles: oppStyleVals,
      freeMulligans: savedFree,
      rangeOfInfluence: savedRange,
    });
    await listGames(made.game_id);
    if (!made.interactive) setPlaying(true);
  } catch (error) {
    toast(`Rematch failed: ${formatPlayError(error)}`);
  } finally {
    if (btn) btn.disabled = false;
  }
}

// The list of games sits in the menu of the page: open it when it is closed, then go to the list.
function focusGameList() {
  const list = $("game-select"), menu = $("game-menu");
  if (menu && menu.hidden) $("game-menu-btn").click();
  if (list) list.focus();
}
// A new table is put together in the lobby (spielen.html), the one place for it.
function newGame(wantedRevision) {
  location.href = typeof wantedRevision === "string" ? `spielen.html?revision=${encodeURIComponent(wantedRevision)}` : "spielen.html";
}
let activeConfirmResolve = null;
let modalReturnFocus = null;
function finishConfirmModal(confirmed = false) {
  const box = $("modal-box");
  if (box) delete box.dataset.confirmOpen;
  const resolve = activeConfirmResolve;
  activeConfirmResolve = null;
  const ret = modalReturnFocus;
  modalReturnFocus = null;
  if (ret && ret.isConnected && ret.focus) {
    try { ret.focus({ preventScroll: true }); } catch (_) { ret.focus(); }
  }
  if (resolve) resolve(Boolean(confirmed));
}
function closeActiveModal(confirmed = false) {
  const modal = $("modal");
  if (modal && !modal.hidden) modal.hidden = true;
  finishConfirmModal(confirmed);
}
function openConfirmModal({ title, message, confirmLabel = "Confirm", cancelLabel = "Cancel", danger = false }) {
  if (activeConfirmResolve) closeActiveModal(false);
  const modal = $("modal");
  const box = $("modal-box");
  if (!modal || !box) return Promise.resolve(false);
  modalReturnFocus = (typeof document !== "undefined" && document.activeElement) ? document.activeElement : null;
  box.textContent = "";
  box.className = "plain";
  box.dataset.zone = "";
  box.dataset.sig = "";
  box.dataset.confirmOpen = "1";
  return new Promise((resolve) => {
    activeConfirmResolve = resolve;
    const cancelBtn = h("button", { type: "button", id: "confirm-cancel", onclick: () => closeActiveModal(false) }, cancelLabel);
    const okBtn = h("button", { type: "button", id: "confirm-ok", class: danger ? "danger" : "primary", onclick: () => closeActiveModal(true) }, confirmLabel);
    box.append(
      h("div", { class: "confirm-dialog", role: "dialog", "aria-modal": "true", "aria-labelledby": "confirm-modal-title" },
        h("h2", { id: "confirm-modal-title", class: "confirm-dialog-title" }, title),
        h("p", { class: "confirm-dialog-text" }, message),
        h("div", { class: "confirm-dialog-actions" }, cancelBtn, okBtn)));
    modal.hidden = false;
    if (cancelBtn.focus) cancelBtn.focus();
  });
}
async function listGames(wanted) {
  state.games = await api("/api/games");
  const select = $("game-select"); select.textContent = "";
  for (const game of state.games) select.append(h("option", { value: game.game_id }, gameTitle(game)));
  if (!state.games.length) {
    state.gameId = null;
    state.cohortRecord = null;
    renderCohortPill();
    state.interactive = false;
    state.running = false;
    state.pendingDecision = null;
    state.canConcede = false;
    state.forcedPasses = null;
    state.frames = [];
    resetSnapshotStore();
    state.lines = [];
    state.logRuns = [];
    if (typeof resetRecap === "function") resetRecap();
    if (typeof resetDirector === "function") resetDirector();
    state.focusSeat = null;
    state.grudgeSeat = null;
    if ($("table-mode-bar")) $("table-mode-bar").hidden = true;
    if ($("replay-timeline")) { $("replay-timeline").hidden = true; $("replay-timeline").textContent = ""; }
    if ($("stack-count")) $("stack-count").textContent = "";
    state.ownCombat = StudioPlayP1a.emptyCombatLedger();
    state.combatPreview = null;
    state.postgame = null;
    state.postgameGameId = null;
    state.postgameLoadingFor = null;
    state.postgameFailedFor = null;
    if ($("postgame-sheet")) { $("postgame-sheet").hidden = true; $("postgame-sheet").textContent = ""; if ($("postgame-sheet").dataset) delete $("postgame-sheet").dataset.gameId; }
    $("game-info").textContent = "";
    $("now").textContent = "";
    if ($("own-combat")) { $("own-combat").textContent = ""; $("own-combat").hidden = true; }
    if ($("combat-preview")) { $("combat-preview").textContent = ""; $("combat-preview").hidden = true; }
    $("stack").textContent = "";
    $("hand").textContent = "";
    $("log").textContent = "";
    $("position").value = "0";
    $("position").max = "0";
    $("where").textContent = "";
    renderHumanDecision();
    renderReplayControls();
    if (typeof renderPhaseBar === "function") renderPhaseBar(null, false);
    if (typeof renderDecisionBar === "function") renderDecisionBar(null, false);
    return false;
  }
  const first = state.games.some((game) => game.game_id === wanted) ? wanted : state.games[0].game_id;
  select.value = first;
  $("table").classList.remove("one");
  await openGame(first);
  return true;
}
async function start() {
  syncRematchButton();
  if (typeof StudioStackRail !== "undefined") StudioStackRail.mountTabs((tab) => { state.sideTab = tab; if (tab === "log") render(); });
  $("play-jump-decision")?.addEventListener("click", () => {
    renderPlayLiveCommand();
    if ($("play-live-command").hidden || $("play-jump-decision").hidden) return;
    const panel = $("human-decision");
    panel.tabIndex = -1;
    focusPlayRail(panel);
  });
  $("play-jump-stack")?.addEventListener("click", () => {
    renderPlayLiveCommand();
    if ($("play-live-command").hidden || $("play-jump-stack").hidden || typeof StudioStackRail === "undefined") return;
    state.sideTab = "stack";
    StudioStackRail.applyTab("stack");
    focusPlayRail($("side-tab-stack"));
  });
  for (const [delay, label] of SPEEDS) $("speed").append(h("option", { value: String(delay) }, label));
  $("speed").value = String(DEFAULT_AI_DELAY_MS);
  $("speed").title = "Pause before visible AI steps (forced steps and priority passes run without a pause)";
  $("speed").addEventListener("change", async () => {
    if (state.interactive && state.running && state.gameId) {
      try { await api(`/api/play/${encodeURIComponent(state.gameId)}/speed`, "POST", { ai_delay_ms: Number($("speed").value) }); } catch (error) { /* ignore speed update errors */ }
    }
  });
  const tickerSlowToggle = $("ticker-slow");
  if (tickerSlowToggle) {
    tickerSlowToggle.addEventListener("change", () => { tickerSlowOnLethal = Boolean(tickerSlowToggle.checked); });
  }
  // MP-12 (#1937): cosmetic animation speed (1x / 2x / Instant) — a pure view setting, separate
  // from the server-side AI delay above; animations never block input and a click finishes them.
  const motionSelect = $("motion-speed");
  if (motionSelect && typeof StudioMotion !== "undefined") {
    for (const level of StudioMotion.SPEED_LEVELS) motionSelect.append(h("option", { value: level.id }, level.label));
    motionSelect.value = StudioMotion.getSpeedId();
    motionSelect.title = "Cosmetic animation speed: 1×, 2× or instant. Animations never block input; a click finishes them at once.";
    motionSelect.addEventListener("change", () => StudioMotion.setSpeedId(motionSelect.value));
    StudioMotion.install(document);
  } else if (motionSelect) {
    motionSelect.disabled = true;
    noteMissingModule("motion.js");
  }
  for (const [id, key, shiftKey] of [["pass-once", " ", false], ["pass-continue", "Enter", false], ["pass-to-my-turn", "Enter", true]]) {
    $(id).addEventListener("click", () => runPassAction(key, shiftKey, true));
  }
  $("first").addEventListener("click", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); go(0); });
  $("prev-turn").addEventListener("click", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); prevTurn(); });
  $("back").addEventListener("click", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); step(-1); });
  $("next").addEventListener("click", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); step(1); });
  $("next-turn").addEventListener("click", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); nextTurn(); });
  $("turn-jump").addEventListener("change", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); go(StudioReplay.jumpToTurn(state.frames, Number($("turn-jump").value))); });
  $("play").addEventListener("click", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(!state.playing); });
  $("position").addEventListener("input", () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); go(Number($("position").value)); });
  $("game-select").addEventListener("change", () => { void openGame($("game-select").value); });
  $("modal").addEventListener("click", (event) => { if (event.target === $("modal")) closeActiveModal(false); });
  // Hold-to-Confirm from the DOM on startup (soft-reload safe).
  if ($("hold-confirm-toggle")) state.holdToConfirm = Boolean($("hold-confirm-toggle").checked);
  if ($("hold-confirm-toggle")) {
    $("hold-confirm-toggle").addEventListener("change", () => {
      state.holdToConfirm = Boolean($("hold-confirm-toggle").checked);
      render();
    });
  }
  $("concede-btn").addEventListener("click", async () => {
    if (!state.gameId || !state.interactive || !state.running || state.conceding) return;
    const confirmed = await openConfirmModal({
      title: "Concede the game?",
      message: "Do you really want to concede this game? Your seat is eliminated and you switch to spectator mode.",
      confirmLabel: "Concede game",
      danger: true,
    });
    if (!confirmed) return;
    state.conceding = true;
    render();
    try {
      const res = await api(`/api/play/${encodeURIComponent(state.gameId)}/concede`, "POST", {});
      state.canConcede = false;
      if (res && typeof res.seat === "number" && !state.concededSeats.includes(res.seat)) {
        state.concededSeats = [...state.concededSeats, res.seat];
      }
      state.concedePendingDecision = Boolean(res && res.concede_pending_decision);
      if (res && res.eliminated && typeof res.seat === "number" && !state.eliminatedSeats.includes(res.seat)) {
        state.eliminatedSeats = [...state.eliminatedSeats, res.seat];
      }
      toast(
        state.concedePendingDecision
          ? "Concession queued — takes effect after this open decision."
          : "Game conceded — you are eliminated (spectator mode).",
        5000
      );
      render();
      await loadMore();
      render();
      refreshTitles();
    } catch (error) {
      toast(`Concede failed: ${formatPlayError(error)}`);
    } finally {
      state.conceding = false;
      render();
    }
  });
  $("delete-game").addEventListener("click", async () => {
    if (!state.gameId) return;
    const confirmed = await openConfirmModal({
      title: "Delete the game?",
      message: `Do you really want to delete the game “${state.gameId}” permanently?`,
      confirmLabel: "Delete game",
      danger: true,
    });
    if (!confirmed) return;
    try {
      await api(`/api/games/${encodeURIComponent(state.gameId)}`, "DELETE");
      toast("Game deleted.");
      const any = await listGames();
      if (!any) {
        $("table").classList.add("one");
        $("table").textContent = "";
        $("table").append(h("div", { class: "empty" },
          h("h2", null, "No game recorded yet"),
          h("p", null, "A game is played by the XMage rules engine, with an AI on every seat, and recorded as it goes. Start one with “New game”.")));
      }
    } catch (error) {
      toast(`Error while deleting: ${formatPlayError(error)}`);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const matrix = $("commander-matrix-modal");
    if (matrix?.open) {
      // Close is the only dialog action. Prevent native Tab from falling out to browser chrome,
      // but leave Escape and button activation to the native dialog.
      if (event.key === "Tab") {
        event.preventDefault();
        matrix.querySelector("button").focus();
      }
      return; // PLAY and replay shortcuts never run behind the matrix.
    }
    if (event.key === "Enter" || event.key === " ") lastKeyActivateAt = Date.now();
    if (event.key === "Escape") { if (state.ff && state.ff.on) { endFastForward("stopped by you"); return; } if (cancelActiveDrag(true)) return; if (dismissTargetMode()) return; if (closeBoardMenu(true)) return; if (!$("modal").hidden) { $("modal").hidden = true; finishConfirmModal(false); return; } if (state.focusSeat !== null) { toggleFocusSeat(null); return; } return; }
    if (event.key === "Tab" && $("modal") && !$("modal").hidden && $("modal-box") && $("modal-box").dataset.confirmOpen === "1") {
      const items = [...$("modal-box").querySelectorAll("button:not([disabled])")];
      if (items.length) {
        event.preventDefault();
        const at = items.indexOf(document.activeElement);
        const nextIdx = at < 0 ? (event.shiftKey ? items.length - 1 : 0) : (at + (event.shiftKey ? -1 : 1) + items.length) % items.length;
        items[nextIdx].focus();
      }
      return;
    }
    const target = event.target;
    const field = target && target.closest ? target.closest("input, select, textarea") : null;
    if (field && field.type !== "range") return;
    if (event.key === "z" || event.key === "Z") {
      // MP-21 (#1946): while a mana payment is open, Z is the engine's native payment cancel
      // (the offered cancel_mana_payment option, sent via triggerCancelManaPayment). It wins
      // over the card zoom in exactly this state — the payment is the open commitment, and a
      // click-focused card must not swallow the key. Everywhere else Z stays the zoom.
      if (state.interactive && state.running && !isHumanSpectator() && !($("modal") && !$("modal").hidden)
        && typeof StudioPreCommitUX !== "undefined" && StudioPreCommitUX.cancelOptionId(state.pendingDecision)) {
        event.preventDefault();
        if (!event.repeat && !state.submitting) {
          if (state.ff.on) endFastForward("stopped by you");
          triggerCancelManaPayment();
        }
        return;
      }
      const zoomEl = target && target.closest ? target.closest("[data-zoom-name]") : null;
      if (zoomEl) {
        event.preventDefault();
        const entry = zoomMetaRegistry.get(zoomEl);
        showCardZoom(zoomEl.dataset.zoomName, entry ? entry.resolveMeta() : null);
        return;
      }
    }
    // A keyboard scroll/focus destination keeps native navigation. Space/Enter there
    // are not game shortcuts; the payment cancellation above still applies.
    if (target && (target.id === "human-decision" || target.id === "play-live-context"
      || target.classList?.contains("seat-well"))) return;
    if (!StudioReplay.isReplayAvailable(state)) {
      const modalOpen = Boolean($("modal") && !$("modal").hidden);
      if (!modalOpen && !isInteractive(target) && state.interactive && state.running) {
        // keys and buttons share runPassAction; the page preventDefaults only what it handled
        // a held key repeats: only the first press starts or stops a run
        if (event.repeat && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); return; }
        if (runPassAction(event.key, event.shiftKey)) event.preventDefault();
      }
      return;
    }
    // Space belongs to a focused button, link or field (it activates it); only without such a
    // focus does it toggle the playback.
    if (event.key === " ") { if (isInteractive(target)) return; event.preventDefault(); setPlaying(!state.playing); }
    else if (event.key === "ArrowRight") { event.preventDefault(); setPlaying(false); if (event.shiftKey) nextTurn(); else step(1); }
    else if (event.key === "ArrowLeft") { event.preventDefault(); setPlaying(false); if (event.shiftKey) prevTurn(); else step(-1); }
  });
  $("new-game").addEventListener("click", () => newGame());
  if ($("rematch-btn")) $("rematch-btn").addEventListener("click", () => rematchLastTable());
  // board menu: arrow keys move inside it, a click elsewhere or a scroll closes it (Esc is above)
  $("board-menu").addEventListener("keydown", (event) => {
    const items = [...$("board-menu").querySelectorAll("button")];
    const at = items.indexOf(document.activeElement);
    if (event.key === "ArrowDown") { event.preventDefault(); items[(at + 1) % items.length].focus(); }
    else if (event.key === "ArrowUp") { event.preventDefault(); items[(at - 1 + items.length) % items.length].focus(); }
    else if (event.key === "Tab") { event.preventDefault(); items[(at + (event.shiftKey ? -1 : 1) + items.length) % items.length].focus(); }
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") event.stopPropagation();
  });
  document.addEventListener("contextmenu", (event) => {
    if (cancelActiveDrag(true)) { event.preventDefault(); return; }
    if (dismissTargetMode()) { event.preventDefault(); }
  });
  document.addEventListener("pointermove", (event) => {
    if (state.drag || !state.clickActive) return;
    const tm = currentTargetMode();
    if (!tm.active) return;
    const stack = typeof document.elementsFromPoint === "function" ? document.elementsFromPoint(event.clientX, event.clientY) : [];
    const tableEl = $("table");
    const tr = tableEl && typeof tableEl.getBoundingClientRect === "function" ? tableEl.getBoundingClientRect() : null;
    const inTable = Boolean(tr && event.clientX >= tr.left && event.clientX <= tr.right && event.clientY >= tr.top && event.clientY <= tr.bottom);
    let nextTarget = null;
    for (const node of stack) {
      const hitId = boardObjectIdOf(node);
      if (hitId && state.click.objects[hitId]) {
        nextTarget = { type: "object", id: hitId };
        break;
      }
      const seatEl = node && node.closest ? node.closest(".seat[data-seat]") : null;
      if (seatEl && seatEl.dataset && seatEl.dataset.seat !== undefined && state.click.seats[String(seatEl.dataset.seat)]) {
        nextTarget = { type: "seat", seat: Number(seatEl.dataset.seat) };
        break;
      }
    }
    state.hoveredTarget = nextTarget;
    state.targetPointer = inTable ? { x: event.clientX, y: event.clientY } : null;
    syncHoverHighlights();
    drawBlockLinks();
    if (typeof drawGrudgeLinks === "function") drawGrudgeLinks();
  }, { passive: true });
  // A click on any decision control while a run is going stops the run (the click itself still works).
  document.addEventListener("click", (event) => {
    if (!state.ff.on || !event.target || !event.target.closest) return;
    if (event.target.closest("#pass-element")) return;
    if (event.target.closest("#human-decision, #decision-bar, #board-bar, #board-menu, .clickable, .hand-card, .seat-pick")) endFastForward("you clicked a decision control");
  }, true);
  document.addEventListener("click", (event) => {
    if (!$("board-menu").hidden && Date.now() >= state.suppressNextClickUntil && !event.target.closest("#board-menu, .clickable, .seat-pick, .hand-card-main, .castable-card")) closeBoardMenu(false);
  });
  $("table").addEventListener("scroll", (event) => {
    // A redraw can restore a local scroll offset; do not close a newly opened menu for that.
    if (event.target === $("table")) closeBoardMenu(false);
    drawBlockLinks();
    if (typeof drawGrudgeLinks === "function") drawGrudgeLinks();
  }, { capture: true, passive: true });
  if ($("side")) $("side").addEventListener("scroll", (event) => {
    if (event.target === $("side") || event.target === $("side-body")) closeBoardMenu(false);
    drawBlockLinks();
  }, { capture: true, passive: true });
  window.addEventListener("resize", () => { closeBoardMenu(false); drawBlockLinks(); if (typeof drawGrudgeLinks === "function") drawGrudgeLinks(); renderPlayLiveCommand(); });
  if ($("log-search")) {
    $("log-search").addEventListener("input", () => {
      state.logQuery = $("log-search").value || "";
      if (typeof filterLog === "function") filterLog();
    });
  }
  const audioBtn = $("audio-mute");
  if (audioBtn) {
    const syncAudioBtn = () => {
      const engine = studioAudio();
      const muted = engine ? engine.getSettings().muted : false;
      const face = audioButtonState(muted);
      audioBtn.setAttribute("aria-pressed", face.pressed);
      audioBtn.textContent = face.label;
    };
    audioBtn.addEventListener("click", () => { const engine = studioAudio(); if (engine) engine.toggleMute(); syncAudioBtn(); });
    syncAudioBtn();
  }
  state.logPinned = readLogPinned();
  applyLogPin();
  if ($("log-pin")) {
    $("log-pin").addEventListener("click", () => { setLogPinned(!state.logPinned); });
  }
  let any = false;
  try { any = await listGames(new URLSearchParams(location.search).get("partie") || new URLSearchParams(location.search).get("game")); } catch (error) { toast(`Games could not be loaded: ${error.message}`); return; }
  const query = new URLSearchParams(location.search);
  if (query.get("neu") === "1") {
    newGame(query.get("revision")); // an older link to the former dialog
    return;
  }
  try {
    const pendingToast = sessionStorage.getItem("studio.pendingToast");
    if (pendingToast) {
      sessionStorage.removeItem("studio.pendingToast");
      toast(pendingToast, 5500);
    }
  } catch (error) { /* private mode: no session storage */ }
  if (!any) {
    $("table").classList.add("one");
    $("table").textContent = "";
    $("table").append(h("div", { class: "empty" },
      h("h2", null, "No game recorded yet"),
      h("p", null, "A game is played by the XMage rules engine, with an AI on every seat, and recorded as it goes. Start one with “New game”.")));
  }
}
start();
