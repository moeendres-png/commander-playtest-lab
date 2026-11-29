"use strict";
// Spectator view of a recorded game. The page only shows what the rules engine published
// and what the pilots chose; it never works out a rule itself.

const PHASES = { beginning: "Beginn", precombat_main: "Hauptphase 1", combat: "Kampf", postcombat_main: "Hauptphase 2", end: "Ende" };
const STEPS = { untap: "Enttappen", upkeep: "Versorgung", draw: "Ziehen", precombat_main: "Hauptphase 1", begin_combat: "Kampfbeginn", declare_attackers: "Angreifer ansagen", declare_blockers: "Blocker ansagen", first_combat_damage: "Erstschlagschaden", combat_damage: "Kampfschaden", end_combat: "Kampfende", postcombat_main: "Hauptphase 2", end_turn: "Endsegment", cleanup: "Aufräumen" };
const CLASSES = { priority: "Priorität", mana_payment: "Mana zahlen", choose_object: "Auswahl", choose_use: "Ja oder Nein", target: "Ziel wählen", declare_attacker: "Angreifer ansagen", declare_blocker: "Blocker ansagen", mulligan: "Starthand (Mulligan)", choice: "Wahl", trigger_order: "Reihenfolge", announce_x: "Wert für X", amount: "Anzahl", multi_amount: "Verteilung", mode: "Modus", pile: "Stapelwahl", target_amount: "Zielmenge", replacement_effect: "Ersatzeffekt", order: "Reihenfolge" };
// Table sizes the new-game dialog offers, as numbers of opponents. Two locks, as on the server:
// a game with a human seat follows launch.MAX_RELEASED_PLAY_SEATS, a game of AI seats only follows
// launch.MAX_RELEASED_SEATS (the SIMULATE lock, like the series dialog in paired.js), but on this page only
// up to launch.MAX_PARTIE_SEATS (six: the board ends there; seven and eight seats, E18 #1672, run as series
// only). A size above its lock is not offered and the dialog says so; the server refuses it too. Five and
// six seats are released (conditional Owner go of 2026-11-22, register E16); a guard test keeps both lists
// equal to the server locks.
const OPPONENT_COUNTS_PLAY = [1, 2, 3, 4, 5];
const OPPONENT_COUNTS_AI = [1, 2, 3, 4, 5];
const OPPONENT_COUNTS_MAX = 5; // six seats: the most this page shows (launch.MAX_PARTIE_SEATS)

const DEFAULT_AI_DELAY_MS = 250;
// Keep all 7 entries compatible with test_human_seat_play_1169.py (test_ai_tempo_default_250_and_zero_no_pause_server_and_ui).
// Speed control (#1662): exactly three steps, pause before visible AI steps. Fast-forward never changes it.
const SPEEDS = [[0, "No pause"], [250, "250 ms"], [1000, "1 s"]];

const POOL_COLORS = { white: "Weiß", blue: "Blau", black: "Schwarz", red: "Rot", green: "Grün", colorless: "Farblos" };
const OPTION_TYPES = { pass_priority: "Passen", play_land: "Land spielen", cast_spell: "Zauber wirken", activated_ability: "Fähigkeit aktivieren", mana_ability: "Mana-Fähigkeit", special_action: "Sonderaktion", target: "Ziel", choose_object: "Objekt wählen", attacker: "Angreifer", blocker: "Blocker", mode: "Modus", choice: "Auswahl", mana_payment: "Mana", trigger_order: "Auslöser", yes: "Ja", no: "Nein" };
const PRIORITY_GROUP_ORDER = ["play_land", "cast_spell", "activated_ability", "mana_ability", "special_action"];
function resolvePriorityOptionType(opt) {
  const ot = opt && opt.option_type ? String(opt.option_type) : "";
  const abilityType = opt && opt.metadata && opt.metadata.ability_type ? String(opt.metadata.ability_type).toLowerCase() : "";
  if ((!ot || ot === "activated_ability") && abilityType === "play_land") return "play_land";
  if ((!ot || ot === "activated_ability") && abilityType === "spell") return "cast_spell";
  return ot || "activated_ability";
}

const state = { cohortRecord: null, click: null, clickActive: false, menu: null, openZone: null, focusSeat: null, games: [], gameId: null, header: null, result: null, running: false, interactive: false, humanSeats: [], pendingDecision: null, pendingDecisionId: null, selectedOptions: [], orderList: [], submitting: false, canConcede: false, concededSeats: [], eliminatedSeats: [], concedePendingDecision: false, conceding: false, handsRevealed: false, forcedPasses: null, autoPassAttempt: null, lastOwnPriority: null, stagedHand: null, autoPayPlan: null, autoPayAttempt: null, attackPlan: null, attackPlanAttempt: null, fanOpen: [], fanCollapsed: [], keepStageOnCancel: false, holdToConfirm: true, pollFailures: 0, revision: null, followGen: 0, foreground: 0, pollAbort: null, renderedKey: null, postgame: null, postgameGameId: null, postgameLoadingFor: null, postgameFailedFor: null, ownCombat: StudioPlayP1a.emptyCombatLedger(), combatPreview: null, ff: { on: false, label: "", startTurn: null, stopOnOpponentStack: true }, drag: null, suppressNextClickUntil: 0, hoveredTarget: null, targetModeDismissedId: null, targetPointer: null, frames: [], index: 0, playing: false, timer: 0, facts: {}, noImage: new Set(), lines: [], logRuns: [], logQuery: "", seatKeys: [], poll: 0 };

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
function formatPlayError(error) {
  if (typeof StudioUI !== "undefined" && StudioUI.germanError) return StudioUI.germanError(error);
  const msg = error && error.message ? String(error.message) : String(error || "Unbekannter Fehler");
  if (/Failed to fetch|NetworkError/i.test(msg)) return "Server nicht erreichbar.";
  return msg;
}

const seatName = (seat) => (seat === null || seat === undefined ? "?" : `Sitz ${seat + 1}`);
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
function isCreature(name, card) {
  const fact = state.facts[name];
  if (fact && fact.type_line) return fact.type_line.includes("Creature") || fact.type_line.includes("Vehicle");
  return Boolean(card && (card.power || card.toughness));
}

function localizeActionSuffix(text) {
  return String(text || "")
    .replace(/\bfrom command zone\b/gi, "aus der Kommandozone")
    .replace(/\bfrom graveyard\b/gi, "aus dem Friedhof")
    .replace(/\bfrom exile\b/gi, "aus dem Exil")
    .replace(/\bfrom hand\b/gi, "aus der Hand")
    .replace(/\busing morph\b/gi, "als Morph")
    .replace(/\bwith kicker\b/gi, "mit Kicker")
    .replace(/\busing alternative cost\b/gi, "mit Alternativkosten");
}
function localizeActionText(text) {
  if (!text) return "";
  // labels may carry the engine's reminder markup; the page shows text only
  let s = typeof StudioPrompts !== "undefined"
    ? StudioPrompts.stripHtmlAndNormalize(text)
    : text.replace(/<[^>]*>/g, " ").replace(/Full Game Seat (\d+)/g, "Sitz $1").replace(/\s+/g, " ").trim();
  const pool = /^Spend (\w+) mana from pool$/.exec(s);
  if (pool) return `Mana aus dem Pool ausgeben: ${POOL_COLORS[pool[1].toLowerCase()] || pool[1]}`;
  if (s.includes(" — ")) {
    const idx = s.indexOf(" — ");
    const sourceName = s.slice(0, idx);
    const tail = s.slice(idx + 3);
    if (tail.startsWith("Play ")) {
      const rest = tail.slice(5);
      return rest.toLowerCase() === sourceName.toLowerCase()
        ? `${sourceName} — Land spielen`
        : `${sourceName} — Spiele ${localizeActionSuffix(rest)}`;
    }
    if (tail.startsWith("Cast ")) {
      const rest = tail.slice(5);
      return rest.toLowerCase() === sourceName.toLowerCase()
        ? `${sourceName} — Zauber wirken`
        : `${sourceName} — Wirke ${localizeActionSuffix(rest)}`;
    }
    if (tail.startsWith("Activate: ")) return `${sourceName} — Aktiviere: ${tail.slice(10)}`;
    if (tail.startsWith("Activate ")) return `${sourceName} — Aktiviere ${tail.slice(9)}`;
    if (tail.startsWith("Discard ")) return `${sourceName} — Wirf ab: ${tail.slice(8)}`;
    return s;
  }
  if (typeof StudioPrompts !== "undefined") {
    const known = StudioPrompts.localizeOptionLabel(s);
    if (known !== s) return known;
  }
  if (s.startsWith("Play ")) s = "Spiele " + s.slice(5);
  else if (s.startsWith("Cast ")) s = "Wirke " + s.slice(5);
  else if (s.startsWith("Activate: ")) s = "Aktiviere: " + s.slice(10);
  else if (s.startsWith("Activate ")) s = "Aktiviere " + s.slice(9);
  else if (s.startsWith("Discard ")) s = "Wirf ab: " + s.slice(8);
  else if (s === "Pass priority") s = "Priorität abgeben";
  else if (s === "Cancel mana payment") s = "Zahlung abbrechen";
  else if (s.startsWith("Do not attack with ")) s = `${s.slice(19)} greift nicht an`;
  if (s.includes(" attacks ")) {
    const [att, def] = s.split(" attacks ", 2);
    s = `${att} greift ${def} an`;
  } else if (s.includes(" blocks ")) {
    const [blk, att] = s.split(" blocks ", 2);
    s = `${blk} blockt ${att}`;
  }
  return s;
}

function answer(frame) {
  if (isPass(frame)) return "passt";
  const parts = [...frame.chosen];
  if (frame.numeric_choice !== undefined) parts.push(String(frame.numeric_choice));
  if (Array.isArray(frame.numeric_choices)) parts.push(frame.numeric_choices.join(", "));
  if (frame.decision_class === "mulligan") return parts[0] === "Take mulligan" ? "nimmt einen Mulligan" : "behält die Hand";
  if (frame.private_selection && !parts.length) return "wählt verdeckt (bis zum Spielende nicht sichtbar)";
  if (frame.decision_class === "declare_blocker" && !parts.length) return "blockt nicht";
  if (frame.decision_class === "declare_attacker" && !parts.length) return "greift nicht an";
  if (frame.decision_class === "choose_use" && parts.length === 1) {
    const translatedPrompt = typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
      ? StudioPrompts.localizePrompt(frame.prompt, "choose_use")
      : (frame.prompt || "");
    const ans = parts[0] === "Yes" ? "Ja" : parts[0] === "No" ? "Nein" : parts[0];
    return translatedPrompt ? `${translatedPrompt} → ${ans}` : ans;
  }
  if (!parts.length) return "wählt nichts";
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
  const who = name === "(verdeckt)" ? "Verdeckte Karte" : name;
  const options = entry.optionIds.map(offeredOption).filter(Boolean);
  if (entry.role === "asked") return `${who}: die Engine fragt jetzt nach dieser Kreatur. Menü mit ${options.length} Möglichkeiten öffnen`;
  if (options.length !== 1) return `${who}: ${options.length} Möglichkeiten, Menü öffnen`;
  const label = localizeActionText(options[0].label || options[0].option_id);
  if (state.click.mode === "staged") return `${who}: ${entryPicked(entry) ? "Auswahl aufheben" : "auswählen"} (${label})`;
  return label;
}
function clickBadge(objectId, entry) {
  if (!entry) return null;
  const picked = entryPicked(entry);
  if (entry.role === "asked") {
    if (state.click.kind === "blocker") return state.selectedOptions.length ? "🛡️ blockt" : "🛡️ blockt?";
    return "⚔️ greift an?";
  }
  if (entry.role === "block-target" && picked) return "🛡️ geblockt";
  if (entry.role === "defender") return "🎯 Angriffsziel";
  if (entry.role === "target" && picked) return "🎯 gewählt";
  if (entry.role === "source") return "⚡ Auslöser";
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
  const maxSel = Number(pending.maximum_selections ?? 0);
  if (state.selectedOptions.includes(optionId)) state.selectedOptions = state.selectedOptions.filter((id) => id !== optionId);
  else if (maxSel <= 1) state.selectedOptions = [optionId];
  else if (state.selectedOptions.length < maxSel) state.selectedOptions = [...state.selectedOptions, optionId];
  else toast(`Höchstens ${maxSel} Auswahlen möglich.`);
  render();
}
// Takes over the decision a poll delivered. Another decision (or none) drops what was picked, opened
// or modelled for the old one at once, not only at the next render.
function adoptPendingDecision(nextDecision) {
  if (!nextDecision || !state.pendingDecision || nextDecision.decision_id !== state.pendingDecision.decision_id) {
    closeBoardMenu(false);
    if (typeof cancelActiveDrag === "function") cancelActiveDrag(false);
    state.selectedOptions = [];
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
function sendBoardOption(optionId) {
  const pending = boardDecision();
  if (!pending || state.submitting) return;
  if (!offeredOption(optionId)) { toast("Diese Möglichkeit bietet die Engine gerade nicht an."); return; }
  closeBoardMenu(false);
  $("modal").hidden = true;
  // the id of the decision the click was made on: the server refuses an answer to an outdated one
  submitHumanChoice({ decision_id: state.click.decisionId, selected_option_ids: [optionId], ordering: [] });
}
function confirmSelection() {
  const pending = boardDecision();
  if (!pending || state.submitting) return;
  if (!state.selectedOptions.every((id) => offeredOption(id))) { toast("Diese Auswahl bietet die Engine gerade nicht an."); return; }
  submitHumanChoice({ decision_id: state.click.decisionId, selected_option_ids: [...state.selectedOptions], ordering: [] });
}
function dispatchBoardTarget(target, anchor) {
  const pending = boardDecision();
  if (!state.clickActive || !pending || state.submitting) return;
  const result = StudioBoardClick.resolve(pending, state.click, target);
  const key = anchor && anchor.dataset ? anchor.dataset.clickKey : null;
  if (result.action === "send") sendBoardOption(result.optionId);
  else if (result.action === "toggle") { closeBoardMenu(false); toggleBoardOption(result.optionId); focusClickKey(key); }
  else if (result.action === "menu") openBoardMenu(anchor, result, key, target.type === "seat" ? seatName(target.seat) : (objectName(target.id) || "Karte"));
  else toast("Dafür bietet die Engine gerade keine Aktion an.");
}
function boardClick(target, anchor) {
  if (Date.now() < state.suppressNextClickUntil || !boardDecision()) return;
  dispatchBoardTarget(target, anchor);
}
function openBoardMenu(anchor, result, key, title) {
  const box = $("board-menu");
  box.textContent = "";
  box.setAttribute("aria-label", `Möglichkeiten für ${title}`);
  box.append(h("div", { class: "board-menu-title" }, title));
  for (const option of result.options) {
    const picked = result.mode === "staged" && state.selectedOptions.includes(option.optionId);
    box.append(h("button", {
      type: "button",
      role: "menuitem",
      class: `board-menu-item${picked ? " picked" : ""}`,
      onclick: () => {
        closeBoardMenu(false);
        if (result.mode === "immediate") sendBoardOption(option.optionId);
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
  return atLiveTail ? pilotStateToFrame(state.pendingDecision) : state.frames[state.index];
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
function elementForBoardTarget(target) {
  if (!target) return null;
  if (target.type === "object" && target.id) return document.querySelector(`[data-object-id="${target.id}"]`);
  if (target.type === "seat" && target.seat !== undefined && target.seat !== null) return document.querySelector(`.seat[data-seat="${target.seat}"]`);
  return null;
}
function visibleCenterOfEl(el) {
  const c = centerOfEl(el);
  if (!c) return null;
  const r = c.rect;
  const sideEl = el.closest ? el.closest("#side") : null;
  const tblEl = el.closest ? el.closest("#table") : null;
  const boundsEl = sideEl || tblEl;
  if (boundsEl && typeof boundsEl.getBoundingClientRect === "function") {
    const br = boundsEl.getBoundingClientRect();
    if (r.bottom < br.top + 4 || r.top > br.bottom - 4) return null;
  }
  if (c.y < 0 || c.y > window.innerHeight || c.x < 0 || c.x > window.innerWidth) return null;
  return c;
}
function resolveTargetSourceAnchor(anchor) {
  if (anchor && anchor.type === "object" && anchor.id) {
    const onBoard = document.querySelector(`[data-object-id="${anchor.id}"]`) || document.querySelector(`[data-stack-object-id="${anchor.id}"]`);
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
  const colors = { target: "var(--accent)", attack: "var(--bad)", block: "var(--good)", spell: "var(--warn)", land: "var(--warn)", action: "var(--warn)" };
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
    const objEl = node && node.closest ? node.closest("[data-object-id]") : null;
    if (objEl && objEl.dataset && objEl.dataset.objectId) {
      const cand = { type: "object", id: objEl.dataset.objectId };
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
  if (notifyUser && hadDrag) toast("Ziehen abgebrochen — keine Aktion ausgelöst.", 1800);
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
          toast("Außerhalb des Spielfelds losgelassen — keine Aktion ausgeführt.", 1800);
          return;
        }
        if (dragSnapshot.kind === "hand") {
          const info = dragSnapshot.info;
          if (!info || !offeredOption(dragSnapshot.primaryOptionId)) {
            toast("Diese Aktion ist in der aktuellen Entscheidung nicht mehr verfügbar.");
            return;
          }
          if (dragSnapshot.actionKind === "cast_spell" && state.stagedHand && state.stagedHand.objectId === dragSnapshot.objectId) {
            startStagedCast(info, true);
          } else {
            onHandCardActivate(info, isAtLiveTail());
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
          toast("Kein gültiges Ziel unter dem Zeiger — keine Aktion ausgelöst.", 1800);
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
  toast("Ziel-Modus ausgeblendet (Zauber bleibt in Auswahl).", 2200);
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
    const from = document.querySelector(`[data-object-id="${state.click.asked}"]`);
    if (from) {
      const a = from.getBoundingClientRect();
      for (const optionId of state.selectedOptions) {
        const to = document.querySelector(`[data-object-id="${optionId}"]`);
        if (!to) continue;
        const b = to.getBoundingClientRect();
        appendCurvedArrow(svg, a.left + a.width / 2, a.top + a.height / 2, b.left + b.width / 2, b.top + b.height / 2, "block", false);
      }
    }
  }
  if (state.drag) {
    const srcCoords = centerOfEl(state.drag.sourceEl) || { x: state.drag.clientX, y: state.drag.clientY };
    const tgtCoords = state.hoveredTarget ? centerOfEl(elementForBoardTarget(state.hoveredTarget)) : null;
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
      const tc = centerOfEl(targetEl);
      if (tc) appendCurvedArrow(svg, src.x, src.y, tc.x, tc.y, "target", false);
    }
    if (!state.drag) {
      const hoverCoords = state.hoveredTarget ? centerOfEl(elementForBoardTarget(state.hoveredTarget)) : null;
      if (hoverCoords) {
        appendCurvedArrow(svg, src.x, src.y, hoverCoords.x, hoverCoords.y, "target", true);
      } else if (state.targetPointer) {
        appendCurvedArrow(svg, src.x, src.y, state.targetPointer.x, state.targetPointer.y, "target", true);
      }
    }
  }
}
const BAR_HINTS = {
  priority: "Klicke eine leuchtende Karte (Hand oder Brett) oder gib die Priorität ab.",
  mana_payment: "Klicke eine leuchtende Mana-Quelle.",
  target: "Klicke ein leuchtendes Ziel (Karte, Spielerfeld, Friedhof oder Exil).",
  attacker: "Klicke ein Angriffsziel oder die leuchtende Kreatur für das Menü.",
  blocker: "Klicke die Angreifer, die geblockt werden sollen, und bestätige.",
  trigger_order: "Die Quelle des Auslösers leuchtet; die Reihenfolge legst du in der Liste fest."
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
  const hint = boardHasClickables(model) ? (BAR_HINTS[model.kind] || "") : "Die Möglichkeiten dieser Entscheidung liegen nicht auf dem Brett (zum Beispiel in der Bibliothek): wähle in der Liste.";
  bar.append(h("b", { class: "board-bar-title" }, lead), h("span", { class: "board-bar-hint" }, hint));
  const tm = typeof StudioDragTargetUX !== "undefined"
    ? StudioDragTargetUX.resolveTargetMode(pending, model, currentFrameObj(), state.targetModeDismissedId)
    : { active: false, paused: false };
  if (tm.active) {
    bar.append(
      h("span", { class: "target-mode-pill", id: "target-mode-pill" }, `🎯 Ziel-Modus aktiv${tm.sourceName ? `: ${tm.sourceName}` : ""}`),
      h("button", { type: "button", class: "small", id: "target-mode-toggle", onclick: () => dismissTargetMode() }, "Ausblenden (Esc)")
    );
  } else if (tm.paused) {
    bar.append(
      h("button", {
        type: "button",
        class: "small",
        id: "target-mode-toggle",
        onclick: () => { state.targetModeDismissedId = null; render(); }
      }, "🎯 Ziel-Modus einblenden")
    );
  }
  if (state.attackPlan) {
    const plan = state.attackPlan;
    bar.append(
      h("span", { class: "attack-plan-pill", role: "status" }, `⚔️ Attack plan: ${plan.total} × ${plan.name} → ${plan.defenderLabel} — ${plan.remaining} to declare`),
      h("button", { type: "button", class: "small", onclick: () => { state.attackPlan = null; render(); } }, "Cancel plan")
    );
  }
  if (model.mode === "staged") bar.append(h("span", { class: "board-bar-count" }, `${state.selectedOptions.length} von ${maxSel} gewählt (mindestens ${minSel})`));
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
    const label = count === 0 && minSel === 0 ? (model.kind === "blocker" ? "Nicht blocken" : "Bestätigen (0 gewählt)") : "Auswahl bestätigen";
    bar.append(h("button", { type: "button", class: "primary", disabled: state.submitting || count < minSel || count > maxSel, onclick: confirmSelection }, label));
  }
  bar.hidden = false;
}

// ---- cards ---------------------------------------------------------------------------------
function cardFace(name) {
  if (state.noImage.has(name) || name === "(verdeckt)") return h("div", { class: "nocard" }, name);
  const img = h("img", { alt: name, loading: "lazy", referrerpolicy: "no-referrer", src: `/img-name?name=${encodeURIComponent(name)}` });
  img.addEventListener("error", () => { state.noImage.add(name); img.replaceWith(h("div", { class: "nocard" }, name)); });
  return img;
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
  const typeText = fact && fact.type_line ? fact.type_line : "Öffentliche Kartendetails nicht im Cache";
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
function showPreview(name, event, meta) {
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
  move(event);
}
function hover(el, name, getMeta) {
  const resolveMeta = () => (typeof getMeta === "function" ? getMeta() : (getMeta || null));
  el.addEventListener("mouseenter", (event) => showPreview(name, event, resolveMeta()));
  el.addEventListener("mousemove", move);
  el.addEventListener("mouseleave", () => { $("preview").hidden = true; });
  // keyboard focus shows the same enlarged preview next to the card
  el.addEventListener("focus", () => {
    if (!el.matches(":focus-visible")) return;
    const rect = el.getBoundingClientRect();
    showPreview(name, { clientX: rect.right, clientY: rect.top + rect.height / 2 }, resolveMeta());
  });
  el.addEventListener("blur", () => { $("preview").hidden = true; });
}
function showCardZoom(name, meta) {
  if (!name || name === "(verdeckt)") return;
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
      : "keine freien Quellen auf dem Brett";
    details.append(h("div", { class: "card-zoom-reason" }, `Geplante Mana-Quellen (Vorschau): ${srcText}`));
  }
  const actions = h("div", { class: "card-zoom-actions" });
  if (meta && typeof meta.onPlay === "function") {
    actions.append(h("button", {
      type: "button",
      class: "primary",
      onclick: () => { $("modal").hidden = true; meta.onPlay(); }
    }, meta.playLabel || "Aktion wählen"));
  }
  actions.append(h("button", { type: "button", onclick: () => { $("modal").hidden = true; } }, "Schließen (Esc)"));
  details.append(actions);
  box.append(art, details);
  $("modal").hidden = false;
  const closeBtn = actions.querySelector("button");
  if (closeBtn) closeBtn.focus();
}
const zoomMetaRegistry = new WeakMap();
function bindCardZoom(el, name, getMeta) {
  if (!el || !name || name === "(verdeckt)") return;
  const resolveMeta = () => (typeof getMeta === "function" ? getMeta() : (getMeta || null));
  zoomMetaRegistry.set(el, { name, resolveMeta });
  el.dataset.zoomName = name;
  const openZoom = (event) => {
    if (event.type === "contextmenu" && (state.drag || currentTargetMode().active)) return;
    event.preventDefault();
    event.stopPropagation();
    showCardZoom(name, resolveMeta());
  };
  el.addEventListener("contextmenu", openZoom);
  el.addEventListener("click", (event) => {
    if (event.shiftKey) openZoom(event);
  });
}
function move(event) {
  const box = $("preview");
  // beside the pointer: to its right, or to its left when the right edge of the window is too close
  const previewW = Math.min(520, box.offsetWidth || 440);
  const previewH = Math.min(390, box.offsetHeight || 350);
  const right = event.clientX + 18;
  box.style.left = `${Math.max(8, right + previewW > window.innerWidth ? event.clientX - 18 - previewW : right)}px`;
  box.style.top = `${Math.max(8, Math.min(event.clientY - 120, window.innerHeight - previewH - 10))}px`;
}
function isStagedManaSource(objectId) {
  if (!objectId || !state.stagedHand || !Array.isArray(state.stagedHand.sourceObjectIds)) return false;
  return state.stagedHand.sourceObjectIds.includes(objectId);
}
function cardTile(name, options = {}) {
  // A group tile (#1938) speaks for its copies through the badge grammar: the click layer below
  // runs on the primary copy (the one the engine asks about, else the first offered copy), the
  // count badge and the right-click menu address the whole group. Drag stays single-tile only.
  const group = options.count > 1 && options.group ? options.group : null;
  const groupView = group && typeof StudioBadgeUX !== "undefined" && state.clickActive && state.click
    ? StudioBadgeUX.describeGroup(group, state.click, state.selectedOptions, Number((state.pendingDecision || {}).maximum_selections ?? 0))
    : null;
  const effectiveObjectId = options.objectId || (groupView ? groupView.primaryId : null);
  const groupDimmed = Boolean(groupView && state.click && SELECTING_KINDS.includes(state.click.kind) && boardHasClickables(state.click) && groupView.offeredCount === 0);
  const entry = clickEntry(effectiveObjectId);
  const answerable = Boolean(entry) && clickAction({ type: "object", id: effectiveObjectId }) !== "none";
  const picked = Boolean(entry) && entry.optionIds.some((id) => state.selectedOptions.includes(id));
  const manaPreviewSrc = isStagedManaSource(effectiveObjectId);
  const permDragCfg = typeof StudioDragTargetUX !== "undefined"
    ? StudioDragTargetUX.classifyPermanentDrag(options.objectId, name, state.pendingDecision, state.click, isAtLiveTail(), state.submitting, Boolean(state.ff && state.ff.on))
    : { draggable: false };
  const classes = [
    "card",
    options.tapped && "tapped",
    options.small && "small",
    options.attacking && "attacking",
    options.blocking && "blocking",
    options.targeted && "targeted",
    manaPreviewSrc && "mana-preview-source",
    entry && "legal",
    entry && `role-${entry.role}`,
    answerable && "clickable",
    picked && "picked",
    groupView && groupView.pickedCount > 0 && "group-picked",
    groupView && groupView.offeredCount > 0 && groupView.pickedCount === groupView.offeredCount && "group-all-picked",
    !entry && clickDimmed(options.objectId) && "dimmed",
    !entry && groupDimmed && "dimmed"
  ].filter(Boolean).join(" ");
  const props = { class: classes, title: permDragCfg.draggable ? `${options.title || name} — ziehen: ${permDragCfg.dropHint}` : (options.title || name) };
  if (options.objectId) props["data-object-id"] = options.objectId;
  // a group tile (#1935) names its member copies; the badge grammar of #1938 addresses them.
  // The projection is lossy by design: slots without a published id are dropped, never invented.
  const memberIds = Array.isArray(options.memberIds) ? options.memberIds.filter((id) => typeof id === "string" && id) : [];
  if (memberIds.length) props["data-member-ids"] = memberIds.join(",");
  if (permDragCfg.draggable) {
    props["data-draggable"] = "1";
    props.draggable = false;
  }
  let el;
  if (answerable) {
    Object.assign(props, { type: "button", "data-click-key": `obj:${effectiveObjectId}`, "aria-label": clickAria(name, entry), onclick: (event) => { if (event.shiftKey || Date.now() < state.suppressNextClickUntil) return; boardClick({ type: "object", id: effectiveObjectId }, event.currentTarget); } });
    if (groupView && groupView.menu) {
      // the group tile keeps the copy's own label and adds how the whole group is addressed
      props["aria-label"] = `${clickAria(name, entry)} — group of ${options.count} copies: a click addresses one copy; the count badge and right-click offer all copies, an exact number, or single copies.`;
    }
    el = h("button", props, cardFace(name));
  } else {
    el = h("div", props, cardFace(name));
  }
  if (permDragCfg.draggable) {
    bindPointerDrag(el, () => StudioDragTargetUX.classifyPermanentDrag(options.objectId, name, state.pendingDecision, state.click, isAtLiveTail(), state.submitting, Boolean(state.ff && state.ff.on)));
  }
  if (groupView && groupView.menu) {
    el.addEventListener("contextmenu", (event) => { event.preventDefault(); event.stopPropagation(); openGroupMenu(el, group); });
  }
  if (options.count > 1) {
    const badgeAction = groupView ? groupView.badgeAction : "none";
    if (badgeAction !== "none") {
      const badgeTitles = {
        all: "Select all copies (click again to take them all back out)",
        choose: "Attack with an exact number of these copies",
        fan: "Show the copies individually"
      };
      const badge = h("span", { class: "badge count badge-all", role: "button", title: badgeTitles[badgeAction] }, `×${options.count}`);
      badge.addEventListener("click", (event) => { event.preventDefault(); event.stopPropagation(); groupBadgeGesture(el, group, badgeAction); });
      badge.addEventListener("contextmenu", (event) => { event.preventDefault(); event.stopPropagation(); openGroupMenu(el, group); });
      el.append(badge);
    } else {
      el.append(h("span", { class: "badge count" }, `×${options.count}`));
    }
  }
  if (options.pt) el.append(h("span", { class: `badge pt${options.damage ? " hurt" : ""}` }, options.pt));
  if (options.counters) el.append(h("span", { class: "badge counter" }, options.counters));
  if (manaPreviewSrc) el.append(h("span", { class: "badge mana-src", title: "Geplante Mana-Quelle (Vorschau)" }, "💧"));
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
    el.append(h("span", { class: outClass, title: `Kampf-Vorschau: ${combatOutcome.text}` }, `${combatOutcome.icon} ${combatOutcome.outcome === "dies" ? "Stirbt" : (combatOutcome.outcome === "uncertain" ? "Offen" : "Überlebt")}`));
  }
  hover(el, name);
  bindCardZoom(el, name);
  return el;
}
function grouped(cards) {
  // Identical permanents (same name, same state) share one tile with a count. A copy the current
  // decision points at stays in its group (#1938, MP-13): the badge grammar addresses the copies
  // deterministically — a tile click takes the first offered copy (or the one the engine asks
  // about), the badge takes all of them, a right-click an exact number, and the fan shows single
  // copies — so a click never has to guess between twins even without splitting the group. A
  // permanent with a combat-preview outcome still splits: its per-copy outcome badge is display,
  // not a click. (The aggregation package #1935 extends this key with face_down and a canonical
  // counters form and adds the member ids — objectIds — the grammar consumes when present.)
  //
  // MERGE NOTE — serial merge #1935 first, then #1938 (the grammar needs #1935's membership):
  // 1. In grouped(), keep #1935's extended key (face_down, canonical counters form, objectIds)
  //    and the combat-preview component (previewOwn); drop ONLY the `own` component (the
  //    click split) — this grammar replaces it, because primaryId addresses the asked copy.
  // 2. Re-host BOTH assertions of the #1935 aggregation test onto this grammar, not just the
  //    group sizes: ownSizes == [1, 11] AND ownSingleIds == ["t5"] (same test in
  //    test_play_aggregation_1935.py). After the merge the twelve identical copies stay one
  //    group of 12 even while t5 is clicked, and t5 is the copy the tile click addresses
  //    (StudioBadgeUX.primaryId, pinned in test_play_badge_grammar_1938.py).
  // 3. seatPanel() overlap: #1935 changed the land/creature predicates there (printed land
  //    creatures sit with the creatures via isLandCreature), while #1938 restructured the same
  //    lines (landCards/otherCards feeding groupTiles). The merged seatPanel must combine
  //    #1935's predicates with #1938's groupTiles rendering — neither side wins wholesale.
  const groups = new Map();
  for (const card of cards) {
    const previewOwn = card.object_id && state.combatPreview && state.combatPreview.creatureOutcomes && state.combatPreview.creatureOutcomes[card.object_id] ? card.object_id : null;
    const key = JSON.stringify([card.name, card.tapped, card.power, card.toughness, card.damage, card.counters || null, previewOwn]);
    const entry = groups.get(key) || { card, count: 0 };
    entry.count += 1; groups.set(key, entry);
  }
  return [...groups.values()];
}
function permanentTile({ card, count, objectIds }, frame) {
  const counters = card.counters ? Object.entries(card.counters).map(([type, amount]) => `${amount} ${type}`).join(", ") : null;
  const pt = isCreature(card.name, card) ? `${card.power}/${card.toughness}${card.damage ? ` −${card.damage}` : ""}` : null;
  let attacking = false;
  let blocking = false;
  let targeted = false;
  let combatBadge = null;
  if (frame) {
    if (frame.combat) {
      const atk = (frame.combat.attacks || []).find((a) => a.attacker === card.name);
      if (atk) {
        attacking = true;
        combatBadge = `⚔️ ${atk.target}`;
      }
      const blk = (frame.combat.blocks || []).find((b) => b.blocker === card.name);
      if (blk) {
        blocking = true;
        combatBadge = `🛡️ ${blk.attacker}`;
      }
    }
    if (frame.targets && frame.targets.includes(card.name)) {
      targeted = true;
      combatBadge = "🎯 Ziel";
    }
  }
  return cardTile(card.name, {
    tapped: card.tapped,
    count,
    pt,
    damage: card.damage,
    counters,
    attacking,
    blocking,
    targeted,
    combatBadge,
    objectId: count === 1 ? card.object_id : null,
    // membership interface of #1935 (objectIds on the group entry), consumed by #1938: without
    // it the group descriptor carries memberIds null and the badge grammar degrades to the
    // tile click on the first offered copy — no id is ever invented here
    memberIds: count > 1 && Array.isArray(objectIds) ? objectIds : null,
    group: count > 1
      ? { name: card.name, count, firstId: card.object_id || null, memberIds: Array.isArray(objectIds) ? objectIds : null }
      : null
  });
}

// ---- group badge grammar (#1938, MP-13) -----------------------------------------------------
// The wiring for StudioBadgeUX: gestures on a group tile become selections, a fan or an attack
// plan. Every option id sent here was offered by the pending decision itself; the group layer
// only chooses which offered copies a gesture means. Selections are applied in one pass (the
// same invariants toggleOption keeps: only offered ids, never past the decision's limit is the
// pure layer's job to compute — applyGroupSelection re-checks every id against the decision).
function groupDescriptor(entry) {
  if (!entry || !(entry.count > 1)) return null;
  return {
    name: entry.card.name,
    count: entry.count,
    firstId: entry.card.object_id || null,
    memberIds: Array.isArray(entry.objectIds) ? entry.objectIds : null
  };
}
function groupTiles(entry, cards, frame) {
  const group = groupDescriptor(entry);
  if (group && typeof StudioBadgeUX !== "undefined") {
    const model = state.clickActive ? state.click : null;
    const maxSel = Number((state.pendingDecision || {}).maximum_selections ?? 0);
    const fan = StudioBadgeUX.fanState(group, model, { open: state.fanOpen, collapsed: state.fanCollapsed }, state.selectedOptions, maxSel);
    if (fan.fan) {
      const view = model ? StudioBadgeUX.describeGroup(group, model, state.selectedOptions, maxSel) : null;
      const head = h("div", { class: "fan-head" },
        h("span", { class: "fan-title" }, `${group.name} ×${group.count}`),
        view && view.pickedCount ? h("span", { class: "fan-picked" }, `${view.pickedCount} selected`) : null,
        h("button", { type: "button", class: "small fan-collapse", onclick: () => collapseFan(fan.key) }, "Collapse"));
      const tiles = [];
      for (const id of group.memberIds) {
        const card = cards.find((c) => c && c.object_id === id);
        if (card) tiles.push(permanentTile({ card, count: 1, objectIds: [id] }, frame));
      }
      return [h("div", { class: "fan-cluster", "data-fan-key": fan.key }, head, ...tiles)];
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
}
function collapseFan(key) {
  state.fanCollapsed = [...new Set([...state.fanCollapsed, key])];
  state.fanOpen = state.fanOpen.filter((k) => k !== key);
  render();
}
function applyGroupSelection(add, remove) {
  const pending = boardDecision();
  if (!pending) return;
  const removeSet = new Set(remove.map(String));
  let next = state.selectedOptions.filter((id) => !removeSet.has(String(id)));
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
  const item = (label, fn) => h("button", { type: "button", role: "menuitem", class: "board-menu-item", onclick: () => { closeBoardMenu(false); fn(); } }, label);
  if (choices.kind === "attack") {
    for (const k of choices.counts) box.append(item(`Attack with exactly ${k} of ${group.count}`, () => openAttackDefenderMenu(anchor, group, k)));
  } else if (choices.kind === "select") {
    for (const k of choices.counts) box.append(item(`Select exactly ${k} ${k === 1 ? "copy" : "copies"}`, () => applyExactK(group, k)));
    box.append(item(`Select all ${choices.offeredCount} copies`, () => applyBadgeSelection(group)));
  }
  if (view.known && view.offeredCount >= 1) box.append(item("Pick a single copy…", () => openFan(group)));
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
      onclick: () => { closeBoardMenu(false); startAttackPlan(group, k, defender, pending); }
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
  render();
}
// The attack plan of #1938 answers declare-attacker decisions for the planned group, one offered
// option at a time — the auto-pay shape: it fires only on a fresh decision, never while a submit
// or fast-forward is running, and it ends the moment a decision does not match (StudioBadgeUX
// decides), telling the human when fewer copies attacked than planned.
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
  plan.remaining = step.remainingAfter;
  plan.answered += 1;
  state.attackPlanAttempt = pending.decision_id;
  if (plan.remaining <= 0) state.attackPlan = null;
  submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [step.optionId], ordering: [] });
  return true;
}

// ---- table ---------------------------------------------------------------------------------
function toggleFocusSeat(seat) {
  const next = Number.isInteger(seat) && state.focusSeat !== seat ? seat : null;
  state.focusSeat = next;
  closeBoardMenu(false);
  render();
}
function seatPanel(player, frame) {
  const info = seatInfo(player.seat);
  const winners = (state.result && state.result.winner_seats) || [];
  const last = state.index === state.frames.length - 1 && !state.running;
  const isTargetSeat = Boolean(
    frame.combat &&
    (frame.combat.attacks || []).some((atk) => {
      const tgt = atk.target || "";
      // the engine names a player "Full Game Seat N" with N = seat + 1 (the bridge's seat names);
      // a 0-based reading would also mark the seat after the attacked one (#1661)
      return (
        tgt === `Sitz ${player.seat + 1}` ||
        tgt === `Full Game Seat ${player.seat + 1}` ||
        tgt === `p${player.seat}` ||
        tgt === `Seat ${player.seat}` ||
        tgt === `Seat ${player.seat + 1}`
      );
    })
  );
  const humanPending = Boolean(state.interactive && state.pendingDecision && state.pendingDecision.seat === player.seat);
  const atSeatLiveTail = state.interactive
    ? Boolean(state.running && state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1))
    : Boolean(state.running && state.index >= Math.max(0, state.frames.length - 1));
  const waitInfo = typeof StudioTurnBar !== "undefined" && StudioTurnBar.buildWaitingInfo
    ? StudioTurnBar.buildWaitingInfo(frame, state.interactive && state.running ? state.pendingDecision : null, { seatName, classLabelOf: (c) => CLASSES[c] || c, humanSeats: state.humanSeats, running: state.running, interactive: state.interactive, atLiveTail: atSeatLiveTail })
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
  const boardEmpty = !player.battlefield || player.battlefield.length === 0;
  const seatClick = seatEntry(player.seat);
  const seatAnswerable = Boolean(seatClick) && clickAction({ type: "seat", seat: player.seat }) !== "none";
  const inZone = (zone) => state.clickActive && Object.values(state.click.objects).some((entry) => entry.zone === zone && entry.seat === player.seat);
  const classes = [
    "seat",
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
    boardEmpty && "board-empty",
    isFocused && "focused",
    isCompactTile && "compact-tile",
    player.lost && "out",
    last && winners.includes(player.seat) && "winner"
  ].filter(Boolean).join(" ");
  const landCards = player.battlefield.filter((card) => isLand(card.name));
  const otherCards = player.battlefield.filter((card) => !isLand(card.name));
  const lands = grouped(landCards);
  const others = grouped(otherCards);
  const yard = h("button", { type: "button", class: `stat link${inZone("graveyard") ? " zone-legal" : ""}`, title: "Friedhof ansehen", onclick: () => showZone(player, "graveyard") }, `Friedhof ${player.graveyard.length}`);
  const exileList = player.exile || [];
  const exileCount = player.exile_count || exileList.length;
  const exileStat = exileCount
    ? h("button", {
        type: "button",
        class: `stat link${inZone("exile") ? " zone-legal" : ""}`,
        title: "Exil ansehen",
        onclick: () => showZone(player, "exile")
      }, `Exil ${exileCount}`)
    : null;
  const lifeCls = [
    "life",
    lifeInfo.dangerLevel === "warn" && "warn low",
    lifeInfo.dangerLevel === "critical" && "critical low",
    lifeInfo.eliminated && "eliminated"
  ].filter(Boolean).join(" ");
  const cmdMatrix = typeof StudioBoardUX !== "undefined"
    ? StudioBoardUX.buildCommanderMatrix(frame, player.seat, seatName)
    : null;
  const seatCombatEff = state.combatPreview && state.combatPreview.seatEffects
    ? state.combatPreview.seatEffects[player.seat]
    : null;
  const seatDeltaPill = seatCombatEff && (seatCombatEff.delta !== 0 || !seatCombatEff.certain)
    ? h("span", {
        class: `seat-life-preview${seatCombatEff.lethal ? " lethal" : (seatCombatEff.delta > 0 ? " gain" : "")}`,
        title: seatCombatEff.certain ? "Kampf-Vorschau aus offenen Informationen" : "Kampf-Vorschau (mit Unsicherheiten)"
      }, seatCombatEff.delta !== 0
        ? `${seatCombatEff.certain ? "" : "≈ "}→ ${seatCombatEff.newLife} (${seatCombatEff.delta > 0 ? `+${seatCombatEff.delta}` : seatCombatEff.delta}${seatCombatEff.lethal ? " 💀" : ""})`
        : "≈ offen")
    : null;
  return h("div", { class: classes, "data-seat": String(player.seat) },
    h("div", { class: "seat-head" },
      h("span", { class: lifeCls, "data-danger": lifeInfo.dangerLevel }, String(lifeInfo.displayLife)),
      seatDeltaPill,
      h("b", { class: `s${player.seat}` }, seatName(player.seat)),
      h("span", null, seatLabel(player.seat)),
      h("span", { class: "muted" }, info.deck_id || ""),
      info.pilot === "Mensch" && h("span", { class: "pill good", title: "Von dir gesteuert" }, "Mensch"),
      humanPending && h("span", { class: "pill warn" }, "Du bist am Zug!"),
      seatWaiting && !humanPending && h("span", { class: "pill warn" }, "⏳ Warten auf Entscheidung"),
      seatCasting && h("span", { class: "pill casting" }, castingInfo.label),
      frame.active_seat === player.seat && h("span", { class: "pill good" }, "am Zug"),
      isTargetSeat && h("span", { class: "pill bad" }, "⚔️ Ziel"),
      seatAnswerable && h("button", {
        type: "button",
        class: `seat-pick${entryPicked(seatClick) ? " picked" : ""}`,
        "data-click-key": `seat:${player.seat}`,
        "aria-label": seatAria(player.seat, seatClick),
        onclick: (event) => boardClick({ type: "seat", seat: player.seat }, event.currentTarget)
      }, seatClickText(seatClick)),
      info.style !== undefined && info.pilot !== "Mensch" && h("span", { class: "pill", title: `KI-Stil: ${info.style} (${info.style_name || ""})` }, `Stil ${info.style}`),
      info.deck_plan && h("span", { class: "pill link", title: "Spielplan ansehen (abgeleitet)", onclick: () => showDeckPlan(seatName(player.seat), info.deck_plan) }, "Plan"),
      player.lost && h("span", { class: "pill bad" }, "ausgeschieden"),
      last && winners.includes(player.seat) && h("span", { class: "pill warn" }, "Sieger"),
      h("button", {
        type: "button",
        class: "seat-focus-btn",
        "aria-pressed": isFocused ? "true" : "false",
        title: isFocused ? "Zurück zum Tisch-Raster" : `Sitz ${player.seat + 1} groß im Fokus anzeigen`,
        onclick: () => toggleFocusSeat(player.seat)
      }, isFocused ? "⊞ Raster" : "🔍 Fokus")),
    h("div", { class: "seat-head" },
      h("span", { class: "stat" }, `Hand ${player.hand_count ?? "?"}`),
      h("span", { class: "stat" }, `Bibliothek ${player.library_count ?? "?"}`),
      yard,
      exileStat,
      player.poison ? h("span", { class: "stat" }, `Gift ${player.poison}`) : null,
      player.mana_pool
        ? (typeof StudioPrompts !== "undefined" && StudioPrompts.renderManaPoolPips
            ? StudioPrompts.renderManaPoolPips(h, player.mana_pool)
            : h("span", { class: "stat" }, `Mana ${Object.entries(player.mana_pool).map(([color, amount]) => `${amount} ${POOL_COLORS[color] || color}`).join(", ")}`))
        : null),
    frame.commanders ? commanderLine(frame.commanders[player.seat] || { commanders: [], received: [] }, cmdMatrix) : null,
    player.command.length ? h("div", null, h("div", { class: "zone-title" }, "Kommandozone"), h("div", { class: "cards" }, player.command.map((name, at) => cardTile(name, { small: true, objectId: (player.command_ids || [])[at] })))) : null,
    h("div", { class: "zone-title" }, `Spielfeld (${player.battlefield.length})`),
    h("div", { class: "cards" }, others.flatMap((item) => groupTiles(item, otherCards, frame))),
    lands.length ? h("div", { class: "cards lands" }, lands.flatMap((item) => groupTiles(item, landCards, frame))) : null);
}
function seatAria(seat, entry) {
  const options = entry.optionIds.map(offeredOption).filter(Boolean);
  const who = `${seatName(seat)} (${seatLabel(seat)})`;
  if (options.length !== 1) return `${who}: ${options.length} Möglichkeiten, Menü öffnen`;
  const label = localizeActionText(options[0].label || options[0].option_id);
  return state.click.mode === "staged" ? `${who}: ${entryPicked(entry) ? "Auswahl aufheben" : "auswählen"} (${label})` : `${who}: ${label}`;
}
function seatClickText(entry) {
  if (state.click.kind === "attacker") return "⚔️ Angreifen";
  return entryPicked(entry) ? "✓ Ziel" : "🎯 Ziel wählen";
}
function showList(title, names, ids, zoneKey) {
  finishConfirmModal(false);
  const box = $("modal-box"); box.textContent = ""; box.className = "plain";
  box.dataset.zone = zoneKey || "";
  box.append(h("h2", null, title), names.length ? h("div", { class: "cards" }, names.map((name, at) => cardTile(name, { objectId: (ids || [])[at] }))) : h("p", { class: "muted" }, "leer"), h("p", null, h("button", { type: "button", onclick: () => { $("modal").hidden = true; } }, "Schließen")));
  $("modal").hidden = false;
}
function showZone(player, zone) {
  const graveyard = zone === "graveyard";
  showList(`${graveyard ? "Friedhof" : "Exil"} von ${seatName(player.seat)}`, graveyard ? player.graveyard : (player.exile || []), player[`${zone}_ids`], `${player.seat}:${zone}`);
}
function showDeckPlan(title, plan) {
  finishConfirmModal(false);
  const box = $("modal-box"); box.textContent = ""; box.className = "plain"; box.dataset.zone = "";
  const combos = Array.isArray(plan.combos) ? plan.combos : [];
  const winAxes = Array.isArray(plan.win_axes) ? plan.win_axes : [];
  const tutors = Array.isArray(plan.tutor_priorities) ? plan.tutor_priorities : [];
  const protect = Array.isArray(plan.protection_targets) ? plan.protection_targets : [];
  const details = h("div", { class: "plan-details" },
    h("p", null, h("b", null, "Fokus: "), plan.focus || "–"),
    h("p", null, h("b", null, "Gewinn-Plan: "), plan.win_condition || "–"),
    winAxes.length ? h("p", null, h("b", null, "Gewinn-Achsen: "), winAxes.join(" · ")) : null,
    h("p", null, h("b", null, "Motoren: "), (plan.engines || []).join(", ") || "–"),
    h("p", null, h("b", null, "Antworten: "), (plan.answers || []).join(", ") || "–"),
    plan.key_cards && plan.key_cards.length ? h("p", null, h("b", null, "Schlüsselkarten: "), plan.key_cards.join(", ")) : null,
    tutors.length ? h("p", null, h("b", null, "Tutor-Priorität: "), tutors.slice(0, 8).join(", ")) : null,
    protect.length ? h("p", null, h("b", null, "Schutz-Ziele: "), protect.slice(0, 8).join(", ")) : null
  );
  const children = [
    h("h2", null, `Spielplan (${title})`),
    h("p", { class: "muted" }, `Herkunft: ${plan.provenance || "abgeleitet, nicht gemessen"}`),
    details
  ];
  if (combos.length) {
    children.push(
      h("h3", null, `Combo-Linien (${combos.length})`),
      h("ul", null, combos.slice(0, 12).filter((combo) => combo && typeof combo === "object").map((combo) => {
        const cardsText = Array.isArray(combo.cards) ? combo.cards.join(" + ") : "";
        const resultText = combo.result ? ` → ${combo.result}` : "";
        return h("li", null, `${cardsText}${resultText}`);
      }))
    );
  }
  children.push(h("p", null, h("button", { type: "button", onclick: () => { $("modal").hidden = true; } }, "Schließen")));
  box.append(...children);
  $("modal").hidden = false;
}

// Commander facts of the live decision, exactly as the engine published them in pilot_state.commander_status:
// the commanders a seat owns (with the casts from the command zone, or null when unknown) and the combat
// damage a seat has taken from each commander. Nothing is added up or derived here; the engine publishes
// no commander tax, so the page says so instead of working it out.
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
    seatRow(owner).commanders.push({ name: typeof entry.name === "string" ? entry.name : "?", casts });
    for (const hit of Array.isArray(entry.commander_damage_to_player) ? entry.commander_damage_to_player : []) {
      const target = hit && seatOf(hit.player_id);
      if (target === null || target === undefined || !Number.isFinite(hit.total)) continue;
      seatRow(target).received.push({ fromSeat: owner, fromName: typeof entry.name === "string" ? entry.name : "?", total: hit.total });
    }
  }
  return bySeat;
}
function commanderLine(info, matrix) {
  if (!info) return null;
  const owned = info.commanders.map((c) => h("span", { class: "stat", title: "Die Engine meldet die Casts aus der Kommandozone, aber keine Commander-Steuer: die Seite rechnet sie nicht aus." },
    `${c.name}: ${c.casts === null ? "Casts unbekannt" : `${c.casts}× aus der Kommandozone`} · Steuer unbekannt`));
  let matrixNodes;
  if (matrix && Array.isArray(matrix.rows)) {
    matrixNodes = matrix.rows.length
      ? matrix.rows.map((r) => h("span", {
          class: `cmd-dmg-chip${r.level === "lethal" ? " lethal" : r.level === "warn" ? " warn" : ""}`,
          "data-dmg-level": r.level,
          title: "Kampfschaden dieses Kommandanten an diesem Spieler, Wert der Engine (nie über verschiedene Kommandanten summiert)"
        }, `${r.total} von ${r.fromName} (${r.seatLabel})`, r.badgeText ? ` ${r.badgeText}` : null))
      : [h("span", { class: "cmd-dmg-chip", title: "Die Engine meldet keinen Kommandantenschaden an diesem Spieler" }, "keiner")];
  } else {
    matrixNodes = info.received.length
      ? info.received.map((r) => h("span", { class: "stat", title: "Kampfschaden dieses Kommandanten an diesem Spieler, Wert der Engine" }, `${r.total} von ${r.fromName} (${seatName(r.fromSeat)})`))
      : [h("span", { class: "stat", title: "Die Engine meldet keinen Kommandantenschaden an diesem Spieler" }, "keiner")];
  }
  return h("div", { class: "commander-line" }, ...owned, h("div", { class: "cmd-dmg-matrix" }, h("span", { class: "muted" }, "Kommandantenschaden erhalten:"), ...matrixNodes));
}
function pilotStateToFrame(pending) {
  const ps = (pending && pending.pilot_state) || {};
  const playersRaw = Array.isArray(ps.players) ? ps.players : [];
  const activeId = ps.active_player_id;
  let activeSeat = null;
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
async function submitHumanChoice(payload, opts) {
  if (!state.gameId || !state.pendingDecision || state.submitting) return;
  if (!state.ff.on) ffStatus("");
  state.submitting = true;
  clearTimeout(state.poll); state.followGen += 1; abortHeldRequest();
  renderHumanDecision();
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
    state.selectedOptions = [];
    state.orderList = [];
    await loadMore({ prefetched: reply && reply.state });
    go(Math.max(0, state.frames.length - 1));
  } catch (error) {
    // A click or button that arrives after the decision moved on (or that the engine refuses) is
    // never silent: say what happened, then show the table as the engine has it now.
    const stale = error.status === 422 || error.status === 409;
    toast(stale
      ? `Die Engine hat diese Antwort nicht angenommen (${error.message}). Vermutlich hat sich die Entscheidung inzwischen geändert; der Tisch wird neu geladen, bitte wähle noch einmal.`
      : `Entscheidung abgelehnt: ${error.message}`, 8000);
    endFastForward(`the engine did not accept the answer (${error.message})`);
    state.selectedOptions = [];
    if (stale) { try { await loadMore(); } catch (reloadError) { /* the next poll tries again */ } }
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
  if (state.pendingDecision) maybeAutoPassHuman(state.pendingDecision);
  follow();
}
function endFastForward(reason) {
  if (!state.ff.on) return;
  state.ff = { on: false, label: "", startTurn: null, stopOnOpponentStack: true };
  state.autoPassAttempt = null; // a pass that was never sent must not block the next try
  ffStatus(`Stopped: ${reason}.`, "stop");
  renderPassElement();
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
  box.textContent = `Neue Entscheidung für ${seatName(pending.seat)}: ${CLASSES[pending.decision_class] || pending.decision_class}. ${promptText} ${count} Möglichkeiten.`;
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
    box.textContent = "Aufgabe vorgemerkt — wirksam nach Abschluss dieser offenen Entscheidung.";
    return;
  }
  if (state.interactive && isHumanSpectator()) {
    const concededSet = new Set(Array.isArray(state.concededSeats) ? state.concededSeats : []);
    const hasConceded = state.humanSeats.some((seat) => concededSet.has(seat));
    box.hidden = false;
    box.className = "spectator-status eliminated";
    box.textContent = state.running
      ? "Du bist ausgeschieden — Zuschauer-Modus"
      : hasConceded
        ? "Du hast aufgegeben — Partie beendet (Zuschauer-Ansicht)"
        : "Du bist ausgeschieden — Partie beendet (Zuschauer-Ansicht)";
    return;
  }
  box.hidden = true;
  box.className = "spectator-status";
  box.textContent = "";
}
function renderHumanDecision() {
  const panel = $("human-decision");
  const concedebtn = $("concede-btn");
  renderSpectatorStatus();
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
  const options = Array.isArray(pending.legal_options) ? pending.legal_options : [];
  const minSel = Number(pending.minimum_selections ?? 0);
  const maxSel = Number(pending.maximum_selections ?? 0);
  const ctx = pending.context || {};
  const numericLegs = Array.isArray(ctx.numeric_legs) ? ctx.numeric_legs : null;
  const hasJointNumeric = Boolean(numericLegs && numericLegs.length);
  const hasScalarNumeric = !hasJointNumeric && (dc === "announce_x" || dc === "amount" || ctx.numeric_min !== undefined || ctx.numeric_max !== undefined);
  const hasNumeric = hasScalarNumeric || hasJointNumeric;
  const isOrder = (dc === "trigger_order" || dc === "order") && !(minSel === 1 && maxSel === 1);
  const isSingleImmediate = !hasNumeric && !isOrder && minSel === 1 && maxSel === 1;
  const title = CLASSES[dc] || dc;
  const headerText = `${seatName(pending.seat)} · ${title}`;
  const localizedPrompt = typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
    ? StudioPrompts.localizePrompt(pending, dc)
    : (pending.prompt || "");
  const groupLabel = `${title}: ${localizedPrompt || "Optionen"}`;
  panel.append(h("h3", null, headerText));
  if (localizedPrompt) {
    const promptNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
      ? StudioPrompts.renderRichGameText(h, localizedPrompt)
      : [localizedPrompt];
    panel.append(h("div", { class: "human-prompt" }, ...promptNodes));
  }
  if (state.concedePendingDecision) {
    panel.append(h("div", { class: "concede-pending-note", role: "status" }, "Aufgabe vorgemerkt — die Regel-Engine wartet noch auf den Abschluss dieser offenen Entscheidung; danach scheidet dein Sitz aus."));
  }

  if (isOrder) {
    const byId = new Map(options.map((o) => [String(o.option_id), o]));
    panel.append(h("div", { class: "human-counter" }, "Reihenfolge festlegen (oberster Eintrag zuerst)"));
    const listEl = h("div", { class: "human-options", role: "group", "aria-label": `${title}: Reihenfolge` });
    state.orderList.forEach((optId, idx) => {
      const opt = byId.get(optId) || { label: optId };
      const upBtn = h("button", { type: "button", "aria-label": `Nach oben: ${localizeActionText(opt.label || optId)}`, disabled: idx === 0 || state.submitting, onclick: () => {
        const next = [...state.orderList];
        [next[idx - 1], next[idx]] = [next[idx], next[idx - 1]];
        state.orderList = next;
        renderHumanDecision();
      } }, "↑");
      const downBtn = h("button", { type: "button", "aria-label": `Nach unten: ${localizeActionText(opt.label || optId)}`, disabled: idx === state.orderList.length - 1 || state.submitting, onclick: () => {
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
      }) }, "Reihenfolge bestätigen")));
    return;
  }

  let numericInput = null;
  const legEntries = [];
  let confirmButton = null;
  let totalStatusEl = null;
  const totalMin = hasJointNumeric ? Number(ctx.numeric_total_min ?? 0) : 0;
  const totalMax = hasJointNumeric ? Number(ctx.numeric_total_max ?? 999) : 0;

  const isJointValid = () => {
    if (!hasJointNumeric) return true;
    let sum = 0;
    for (const entry of legEntries) {
      const val = Number(entry.input.value);
      if (!Number.isInteger(val) || val < entry.min || val > entry.max) return false;
      sum += val;
    }
    return sum >= totalMin && sum <= totalMax;
  };

  if (hasJointNumeric) {
    const legsBox = h("div", { class: "human-options" });
    totalStatusEl = h("div", { class: "human-counter" }, "");
    const updateJointState = () => {
      const sum = legEntries.reduce((acc, item) => acc + (Number(item.input.value) || 0), 0);
      totalStatusEl.textContent = `Summe: ${sum} (erlaubt: ${totalMin}..${totalMax})`;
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
        : `Teil ${idx + 1}`;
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
      legsBox.append(h("div", { class: "human-numeric" },
        h("label", null, ...legNodes, input)));
    });
    panel.append(totalStatusEl, legsBox);
    updateJointState();
  } else if (hasScalarNumeric) {
    const nMin = ctx.numeric_min !== undefined ? Number(ctx.numeric_min) : 0;
    const nMax = ctx.numeric_max !== undefined ? Number(ctx.numeric_max) : 99;
    numericInput = h("input", { type: "number", min: String(nMin), max: String(nMax), value: String(nMin), "aria-label": "Zahlenwert wählen" });
    panel.append(h("div", { class: "human-numeric" },
      h("label", null, `Wert (${nMin}..${nMax}) `, numericInput)));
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
      }, "Priorität abgeben (Pass)");
      if (typeof bindHoldToConfirmButton === "function") {
        bindHoldToConfirmButton(panelPassBtn, panelPassHold, onPassClick);
      }
      panel.append(h("div", { class: "human-actions", role: "group", "aria-label": "Priorität abgeben" }, panelPassBtn));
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
      const grpTitle = OPTION_TYPES[grpKey] || grpKey || "Aktion";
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
      panel.append(h("div", { class: "human-counter" }, "Nächsten Auslöser wählen (wird als Nächstes auf den Stapel gelegt)"));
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
    panel.append(listEl);
    return;
  }

  const chosenCount = state.selectedOptions.length;
  if (options.length || maxSel > 0) {
    panel.append(h("div", { class: "human-counter" }, `${chosenCount} von ${maxSel} gewählt (mindestens ${minSel})`));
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

  const validCount = chosenCount >= minSel && chosenCount <= maxSel && isJointValid();
  const confirmLabel = !hasNumeric && minSel === 0 && chosenCount === 0
    ? (dc === "declare_attacker" ? "Nicht angreifen" : dc === "declare_blocker" ? "Nicht blocken" : "Bestätigen (0 gewählt)")
    : "Auswahl bestätigen";
  confirmButton = h("button", {
    type: "button",
    class: "primary",
    disabled: state.submitting || !validCount,
    onclick: () => {
      const body = { decision_id: pending.decision_id, selected_option_ids: [...state.selectedOptions], ordering: [] };
      if (hasJointNumeric) {
        body.numeric_choices = legEntries.map((entry) => Number(entry.input.value));
      } else if (numericInput) {
        const val = Number(numericInput.value);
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
  banner.textContent = `BRIDGE_AHEAD_OF_QUALIFICATION · Bridge-JAR ${jarShort} · Status ${header.bridge_qualification_state || "unbekannt"} (nicht durch versiegelte Epoche abgedeckt)`;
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
      if (txt.endsWith(": nicht geblockt") && typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt) {
        const prefix = txt.slice(0, -": nicht geblockt".length);
        txt = `${StudioPrompts.localizePrompt(prefix, "declare_blockers")}: nicht geblockt`;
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
  const badgeText = uncertain ? "⚠️ Mit Unsicherheiten" : "✓ Aus offenen Infos eindeutig";
  box.append(
    h("div", { class: "combat-preview-head" },
      h("span", { class: "combat-preview-title" }, "Kampf-Vorschau (Oracle's Eye)"),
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
        : `${eff.certain ? "" : "≈ "}${sign} Leben`;
      return h("span", { class: cls }, `${eff.label}: ${eff.delta !== 0 ? lifePart : "offen (Unsicherheit)"}${eff.lethal ? " · Tödlich" : ""}`);
    });
  if (seatChips.length) {
    box.append(h("div", { class: "combat-preview-seats" }, ...seatChips));
  }
  box.append(
    h("ul", { class: "combat-preview-list" }, preview.clashes.map((clash) =>
      h("li", { class: `combat-preview-row${clash.staged ? " staged" : ""}` },
        h("div", null, `${clash.staged ? "[Auswahl] " : ""}${clash.summaryText}`),
        clash.reasons && clash.reasons.length
          ? h("div", { class: "combat-preview-row-note" }, `Unsicher: ${clash.reasons.join("; ")}`)
          : null
      )
    ))
  );
  box.hidden = false;
}

function refreshCombatPreviewLive() {
  const atLiveTail = state.interactive && state.running && state.pendingDecision && state.index >= Math.max(0, state.frames.length - 1);
  const frame = atLiveTail ? pilotStateToFrame(state.pendingDecision) : state.frames[state.index];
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
    toast("Diese Karte ist in der aktuellen Entscheidung nicht als legale Option angeboten.");
    return;
  }
  const sourceObjectIds = info.manaPreview && Array.isArray(info.manaPreview.sourceObjectIds)
    ? info.manaPreview.sourceObjectIds
    : [];
  state.stagedHand = {
    name: info.name,
    objectId: info.objectId,
    optionIds: info.optionIds || [optId],
    sourceObjectIds,
    manaCost: info.manaPreview ? info.manaPreview.manaCost : "",
    plannedNames: info.manaPreview ? info.manaPreview.plannedSources.map((s) => s.name) : [],
    cancelNote: null
  };
  state.autoPayPlan = useAutoPay
    ? { active: true, stagedName: info.name, stagedObjectId: info.objectId, sourceObjectIds, stepCount: 0 }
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
    toast("Auto-Mana gestoppt (Schrittlimit) — bitte verbleibendes Mana manuell wählen.");
    return false;
  }
  const nextId = typeof StudioHandUX !== "undefined" && StudioHandUX.nextAutoPayOptionId
    ? StudioHandUX.nextAutoPayOptionId(pending, plan.sourceObjectIds)
    : null;
  if (!nextId || !offeredOption(nextId)) {
    plan.active = false;
    toast("Auto-Mana benötigt deine Wahl unter den angebotenen Mana-Quellen.");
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
    toast("Kein Abbruch dieser Zahlung von der Engine angeboten.");
    return;
  }
  state.autoPayPlan = null;
  state.keepStageOnCancel = true;
  const sourceTitle = (pending.source_object && pending.source_object.name) || pending.source || "Zauber";
  if (!state.stagedHand) {
    state.stagedHand = { name: sourceTitle, objectId: null, optionIds: [], sourceObjectIds: [], manaCost: "", plannedNames: [] };
  }
  state.stagedHand.cancelNote = typeof StudioHandUX !== "undefined" && StudioHandUX.CANCEL_PAYMENT_HINT
    ? StudioHandUX.CANCEL_PAYMENT_HINT
    : "Zahlung zurückgenommen — Zauber bleibt im Staging; Quellen können neu gewählt werden.";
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
  const titleText = staged ? staged.name : (pendingSrcName || "Mana zahlen");
  const costText = staged && staged.manaCost ? ` ${staged.manaCost}` : "";
  const titleNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, `${titleText}${costText}`)
    : [`${titleText}${costText}`];
  let sourceSummary = "Wähle eine von der Engine angebotene Zahlung oder breche sauber ab.";
  if (staged && staged.cancelNote && !inManaPay) {
    sourceSummary = staged.cancelNote;
  } else if (staged && staged.plannedNames && staged.plannedNames.length) {
    sourceSummary = `Mana-Vorschau (ungedappte Quellen): ${staged.plannedNames.join(", ")}`;
  }
  const actions = h("div", { class: "mana-stage-actions" });
  if (inManaPay) {
    const cancelOpt = typeof StudioHandUX !== "undefined" && StudioHandUX.findCancelManaOption
      ? StudioHandUX.findCancelManaOption(pending)
      : null;
    const autoStepId = typeof StudioHandUX !== "undefined" && StudioHandUX.nextAutoPayOptionId
      ? StudioHandUX.nextAutoPayOptionId(pending, staged ? staged.sourceObjectIds : [])
      : null;
    if (autoStepId && offeredOption(autoStepId)) {
      actions.append(h("button", {
        type: "button",
        class: "primary",
        disabled: state.submitting,
        onclick: () => submitHumanChoice({ decision_id: pending.decision_id, selected_option_ids: [autoStepId], ordering: [] })
      }, "Auto-Mana Schritt zahlen"));
    }
    if (cancelOpt) {
      const cancelBtnLabel = typeof StudioHandUX !== "undefined" && StudioHandUX.CANCEL_PAYMENT_LABEL
        ? StudioHandUX.CANCEL_PAYMENT_LABEL
        : "Zahlung zurücknehmen";
      actions.append(h("button", {
        type: "button",
        disabled: state.submitting,
        onclick: triggerCancelManaPayment
      }, cancelBtnLabel));
    }
  } else if (staged && pending && pending.decision_class === "priority" && state.humanSeats.includes(pending.seat)) {
    const liveInfo = (frame && frame.handClassified || []).find((c) => (staged.objectId && c.objectId === staged.objectId) || c.name === staged.name);
    if (liveInfo && liveInfo.primaryOptionId && offeredOption(liveInfo.primaryOptionId)) {
      actions.append(
        h("button", {
          type: "button",
          class: "primary",
          disabled: state.submitting,
          onclick: () => startStagedCast(liveInfo, true)
        }, "Zauber wirken (Auto-Mana)"),
        h("button", {
          type: "button",
          disabled: state.submitting,
          onclick: () => startStagedCast(liveInfo, false)
        }, "Manuell zahlen")
      );
    }
    actions.append(h("button", { type: "button", onclick: clearStagedHand }, "Staging schließen"));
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
  const zoomBtn = h("button", {
    type: "button",
    class: "hand-zoom-btn",
    title: `${name} vergrößern (Rechtsklick / Z)`,
    "aria-label": `${name} vergrößern`,
    onclick: (event) => {
      event.preventDefault();
      event.stopPropagation();
      showCardZoom(name, {
        handInfo: info,
        zoneLabel: "Hand",
        onPlay: isPlayableNow ? () => onHandCardActivate(info, true) : null,
        playLabel: info && info.actionKind === "play_land" ? "Land spielen" : "In Mana-Vorschau / Wirken"
      });
    }
  }, "🔍");
  const artFace = state.noImage.has(name) || name === "(verdeckt)"
    ? h("div", { class: "nocard" }, name)
    : (() => {
        const img = h("img", { alt: name, loading: "eager", draggable: false, referrerpolicy: "no-referrer", src: `/img-name?name=${encodeURIComponent(name)}` });
        img.addEventListener("error", () => { state.noImage.add(name); img.replaceWith(h("div", { class: "nocard" }, name)); });
        return img;
      })();
  const art = h("div", { class: "hand-card-art" }, artFace);
  const body = h("div", { class: "hand-card-body" },
    h("div", { class: "hand-card-head" },
      h("span", { class: "hand-card-name" }, name),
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
    "aria-label": `${name} — ${info ? `${info.badgeLabel}: ${info.reasonText}` : "Handkarte"}`,
    title: handDragCfg.draggable ? `${name}: ${info.reasonText} (oder aufs Brett ziehen)` : (info ? `${name}: ${info.reasonText}` : name),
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
    onPlay: isPlayableNow ? () => onHandCardActivate(info, true) : null,
    playLabel: info && info.actionKind === "play_land" ? "Land spielen" : "In Mana-Vorschau / Wirken"
  });
  hover(mainBtn, name, () => ({ handInfo: info, zoneLabel: "Hand" }));
  bindCardZoom(mainBtn, name, getZoomMeta);
  bindCardZoom(cardEl, name, getZoomMeta);
  return cardEl;
}
function onHandCardActivate(info, atLiveTail) {
  if (!info) return;
  if (atLiveTail && info.playableNow && info.primaryOptionId && offeredOption(info.primaryOptionId)) {
    if (info.actionKind === "play_land") {
      submitHumanChoice({ decision_id: state.pendingDecision.decision_id, selected_option_ids: [info.primaryOptionId], ordering: [] });
      return;
    }
    const preview = info.manaPreview;
    if (info.actionKind === "cast_spell" && preview && preview.hasCost) {
      state.stagedHand = {
        name: info.name,
        objectId: info.objectId,
        optionIds: info.optionIds,
        sourceObjectIds: preview.sourceObjectIds || [],
        manaCost: preview.manaCost || "",
        plannedNames: (preview.plannedSources || []).map((s) => s.name),
        cancelNote: null
      };
      render();
      return;
    }
    submitHumanChoice({ decision_id: state.pendingDecision.decision_id, selected_option_ids: [info.primaryOptionId], ordering: [] });
    return;
  }
  toast(`${info.name}: ${info.reasonText}`);
}
function renderHandDock(handOwner, handSeat, revealedNote, frame, atLiveTail) {
  const dock = $("hand-dock");
  const titleEl = $("hand-title");
  const summaryEl = $("hand-summary");
  const handEl = $("hand");
  if (!handEl) return;
  const names = handOwner && Array.isArray(handOwner.hand) ? handOwner.hand : [];
  const ids = handOwner && Array.isArray(handOwner.hand_ids) ? handOwner.hand_ids : [];
  const isHumanOwn = state.humanSeats.includes(handSeat);
  const ownTurnNow = Boolean(frame && frame.active_seat === handSeat && isHumanOwn);
  if (dock) dock.classList.toggle("own-turn", ownTurnNow);
  if (titleEl) titleEl.textContent = `Hand von ${seatName(handSeat)}${revealedNote}`;
  const density = typeof StudioHandUX !== "undefined" && StudioHandUX.fanDensityClass
    ? StudioHandUX.fanDensityClass(names.length)
    : "fan-normal";
  handEl.className = `cards hand-fan ${density}`;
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
  if (frame) frame.handClassified = classified;

  if (summaryEl) {
    summaryEl.textContent = "";
    summaryEl.append(h("span", { class: "pill" }, `${names.length} Karten`));
    const playableCount = classified.filter((c) => c.status === "playable").length;
    const blockedCount = classified.filter((c) => c.status === "blocked").length;
    if (isHumanOwn && names.length) {
      if (playableCount > 0) summaryEl.append(h("span", { class: "pill good" }, `${playableCount} spielbar`));
      if (blockedCount > 0) summaryEl.append(h("span", { class: "pill warn" }, `${blockedCount} gesperrt`));
    }
    summaryEl.append(h("span", { class: "muted" }, "Rechtsklick / Umschalt+Klick / Z = Karten-Zoom"));
  }

  renderManaStageBar(frame, atLiveTail);

  if (!names.length) {
    handEl.append(h("span", { class: "muted" }, handOwner && handOwner.hand ? "leer" : "nicht sichtbar"));
    return;
  }
  names.forEach((name, at) => {
    const info = classified[at] || { name, objectId: ids[at] || null, status: "waiting", badgeIcon: "", badgeLabel: "Hand", reasonText: "Handkarte" };
    handEl.append(handCardTile(name, at, info, atLiveTail));
  });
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
    toast("Kritisches Fenster: Zum Passen kurz gedrückt halten (oder Leertaste).", 2400);
  });
}

function renderPhaseBar(frame, atLiveTail) {
  const bar = $("phase-bar");
  if (!bar) return;
  if (typeof StudioTurnBar === "undefined") { bar.hidden = true; return; }
  bar.textContent = "";
  const isAtLive = frame ? (state.interactive ? Boolean(atLiveTail) : state.index >= Math.max(0, state.frames.length - 1)) : true;
  const pending = atLiveTail && state.interactive && state.running ? state.pendingDecision : null;
  const timeline = StudioTurnBar.buildPhaseTimeline(frame);
  const waitInfo = StudioTurnBar.buildWaitingInfo(frame, pending, {
    seatName,
    classLabelOf: (c) => CLASSES[c] || c,
    humanSeats: state.humanSeats,
    running: state.running,
    interactive: state.interactive,
    atLiveTail: isAtLive
  });
  const track = h("div", { class: "phase-track", role: "list", "aria-label": "Phasen des Zugs" });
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
    timeline.turn !== null ? h("span", { class: "pill" }, `Zug ${timeline.turn}`) : null,
    h("span", { class: waitCls, "data-waiting-seat": waitInfo.waitingSeat !== null ? String(waitInfo.waitingSeat) : "" }, waitInfo.bannerText));
  bar.append(track, waitBox);
  bar.hidden = false;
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
        toast("Diese Auswahl bietet die Engine gerade nicht an.");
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
      action.nothingLeft ? h("span", { class: "pill good", "data-nothing-left": "1" }, "Nichts mehr zu tun") : null,
      action.requireHold ? h("span", { class: "pill warn" }, "Hold-to-Confirm aktiv") : null),
    h("div", { class: "decision-bar-hint" }, action.hintText));
  bar.append(meta, btn);
  bar.hidden = false;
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
  if (!rail.length) {
    stack.append(h("span", { class: "muted" }, "leer"));
    return;
  }
  for (const item of rail) {
    const cardZoomName = item.zoomCardName || (!item.faceDown && !item.isAbility && item.name ? item.name : null);
    const body = h("div", { class: "stack-item-body" },
      h("div", { class: "stack-item-head" },
        item.orderLabel ? h("span", { class: "stack-order-badge" }, item.orderLabel) : (item.isTop && h("span", { class: "pill warn" }, "oben")),
        item.kindLabel ? h("span", { class: "pill" }, item.kindLabel) : null,
        h("span", { class: "stack-item-name" }, item.displayName),
        cardZoomName && typeof showCardZoom === "function" && h("button", {
          type: "button",
          class: "zoom-mini-btn",
          title: `${cardZoomName} vergrößern`,
          "aria-label": `${cardZoomName} vergrößern`,
          onclick: (event) => { event.stopPropagation(); showCardZoom(cardZoomName, { zoneLabel: "Stapel" }); }
        }, "🔍")),
      item.controllerLabel && h("div", { class: "stack-item-meta" }, `Quelle / Kontrolle: ${item.controllerLabel}`),
      h("div", { class: "stack-item-targets" }, `Ziel: ${item.targetSummary || (item.targetsPublished ? item.targets.join(", ") : "kein Ziel veröffentlicht")}`)
    );
    const tile = item.isAbility
      ? null
      : cardTile(item.faceDown ? "(verdeckt)" : item.name, { small: true, objectId: item.objectId });
    const rowEl = h("div", {
      class: `stack-item${item.isTop ? " top" : ""}`,
      role: "listitem",
      "data-stack-order": String(item.orderNumber || ""),
      "data-stack-object-id": item.objectId || null,
      onclick: cardZoomName && typeof showCardZoom === "function"
        ? (event) => {
            if (event && event.shiftKey) return;
            if (event && event.target && event.target.closest && event.target.closest("button")) return;
            showCardZoom(cardZoomName, { zoneLabel: "Stapel" });
          }
        : null
    }, tile, body);
    if (cardZoomName && typeof bindCardZoom === "function") bindCardZoom(rowEl, cardZoomName, () => ({ zoneLabel: "Stapel" }));
    stack.append(rowEl);
  }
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
        newGame: () => { void newGame(); },
        retry: () => { if (state.gameId) void openGame(state.gameId); },
        gamesList: async () => {
          try {
            await listGames(state.gameId);
            const s = $("game-select");
            if (s) s.focus();
          } catch (error) {
            toast(`Spieleliste nicht erreichbar: ${formatPlayError(error)}`);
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
    engineStartBusy = StudioUI.createBusyView({
      id: "engine-start-busy",
      title: "XMage-Engine startet …",
      stages: [
        { afterSec: 0, text: "Java-Prozess und Brücke werden initialisiert …" },
        { afterSec: 3, text: "Decks werden geladen, geprüft und gemischt …" },
        { afterSec: 12, text: "Starthände und erste Priorität werden vorbereitet …" },
        { afterSec: 25, text: "Der Kaltstart braucht einen Moment länger — die Engine arbeitet …" },
      ],
      lines: 3,
    });
  }
  return engineStartBusy;
}
const POSTGAME_OUTCOMES = {
  won: "Gewonnen (won)",
  lost: "Verloren (lost)",
  draw: "Unentschieden (draw)",
  incomplete: "Unvollständig (incomplete)",
};
function buildReplaceCardHref(cardName, revisionId) {
  return `index.html?replace=${encodeURIComponent(cardName || "")}&revision=${encodeURIComponent(revisionId || "")}`;
}
function formatPostgameDuration(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(Number(seconds))) return "unbekannt";
  const total = Math.max(0, Math.round(Number(seconds)));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return mins > 0 ? `${mins} min ${secs} s` : `${secs} s`;
}
function postgameDataClassBadge(dataClass) {
  if (dataClass === StudioCohort.PLAYED) {
    return h("span", {
      class: "pill good postgame-data-class",
      title: "Von einem Menschen gespielt (PLAYED_GAME): zählt in keiner Simulationszahl.",
    }, "PLAYED_GAME · Gespielte Partie");
  }
  if (dataClass === StudioCohort.SIMULATED) {
    return h("span", {
      class: "pill warn postgame-data-class",
      title: "Simulierte Partie (SIMULATED_RESULT): KI auf allen Plätzen.",
    }, "SIMULATED_RESULT · Simuliert");
  }
  return h("span", {
    class: "pill warn postgame-data-class",
    title: "Herkunft dieser Partie ist unbekannt.",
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
              }, "Diese Karte ersetzen →"))))
      : h("p", { class: "muted" }, "Keine"));
}
function renderPostgameSheet(postgame, container) {
  const box = container || $("postgame-sheet");
  if (!box) return;
  if (!postgame) {
    box.hidden = true;
    box.replaceChildren();
    return;
  }
  const gameId = postgame.game_id || state.gameId || "";
  const dataClass = postgame.data_class || StudioCohort.UNKNOWN;
  const outcomeKey = postgame.outcome || "incomplete";
  const outcomeText = POSTGAME_OUTCOMES[outcomeKey] || outcomeKey;
  const jarFull = postgame.bridge_jar_sha256 ? String(postgame.bridge_jar_sha256) : "";
  const jarShort = jarFull ? jarFull.slice(0, 12) : "–";
  const epochText = postgame.bridge_qualification_state
    || (state.header && state.header.covered_by_sealed_epoch ? "versiegelt" : "unbekannt");
  const turnsText = postgame.total_turns !== null && postgame.total_turns !== undefined
    ? String(postgame.total_turns)
    : "unbekannt";
  const durationText = formatPostgameDuration(postgame.duration_seconds);
  const clicksText = postgame.human_clicks !== null && postgame.human_clicks !== undefined
    ? String(postgame.human_clicks)
    : "unbekannt";

  const drawn = Array.isArray(postgame.cards_drawn) ? postgame.cards_drawn : [];
  const cast = Array.isArray(postgame.cards_cast) ? postgame.cards_cast : [];
  const leftInHand = Array.isArray(postgame.cards_left_in_hand) ? postgame.cards_left_in_hand : [];
  const cardChoices = [...new Set([...drawn, ...cast, ...leftInHand])];
  const notes = Array.isArray(postgame.notes) ? postgame.notes : [];

  const cardSelect = h("select", { class: "postgame-note-card", "aria-label": "Karte für Notiz (optional)" },
    h("option", { value: "" }, "(Allgemeine Notiz ohne Karte)"),
    cardChoices.map((card) => h("option", { value: card }, card)));
  const noteInput = h("textarea", {
    class: "postgame-note-text",
    rows: "2",
    placeholder: "Notiz zur Partie oder Karte …",
    "aria-label": "Notiztext",
  });
  const saveBtn = h("button", { type: "submit", class: "primary postgame-note-save" }, "Notiz speichern");
  const noteForm = h("form", {
    class: "postgame-note-form",
    onsubmit: async (event) => {
      if (event && typeof event.preventDefault === "function") event.preventDefault();
      const text = String(noteInput.value || "").trim();
      if (!text) {
        toast("Bitte zuerst einen Notiztext eingeben.");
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
        toast("Notiz gespeichert.");
      } catch (error) {
        toast(`Notiz konnte nicht gespeichert werden: ${formatPlayError(error)}`);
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
              note.card_name ? h("b", null, note.card_name) : h("span", { class: "muted" }, "Allgemein"),
              note.action_hint ? h("span", { class: "pill warn" }, note.action_hint) : null,
              ts ? h("span", { class: "muted" }, ts) : null),
            h("div", { class: "postgame-note-body" }, note.note_text || ""));
        }))
    : h("p", { class: "muted" }, "Noch keine Notizen zu dieser Partie.");

  const children = [
    h("div", { class: "postgame-head" },
      h("h3", null, "Nachspiel-Blatt"),
      postgameDataClassBadge(dataClass)),
    h("div", { class: "postgame-meta" },
      h("span", { class: "postgame-stat" }, `Ergebnis: ${outcomeText}`),
      h("span", { class: "postgame-stat", title: jarFull ? `Bridge-JAR SHA-256: ${jarFull}` : "" }, `Bridge-JAR: ${jarShort}`),
      h("span", { class: "postgame-stat" }, `Epoche: ${epochText}`),
      h("span", { class: "postgame-stat" }, `Züge: ${turnsText}`),
      h("span", { class: "postgame-stat" }, `Dauer: ${durationText}`),
      h("span", { class: "postgame-stat" }, `Eigene Klicks: ${clicksText}`)),
    renderPostgameCardList("Gezogen", drawn, postgame.revision_id),
    renderPostgameCardList("Gewirkt", cast, postgame.revision_id),
    renderPostgameCardList("Auf der Hand geblieben", leftInHand, postgame.revision_id),
    h("div", { class: "postgame-notes" },
      h("h4", null, `Notizen (${notes.length})`),
      notesList,
      noteForm),
  ];
  const safeChildren = typeof StudioUI !== "undefined" && StudioUI.kids ? StudioUI.kids(...children) : children.filter(Boolean);
  box.replaceChildren(...safeChildren);
  if (box.dataset) box.dataset.gameId = gameId;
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
function renderView() {
  renderBridgeBanner();
  if (state.ff.on && !state.running) endFastForward("die Partie ist zu Ende");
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
  const frame = atLiveTail ? pilotStateToFrame(state.pendingDecision) : state.frames[state.index];
  // board clicks exist only on the live decision of the human, never on a recorded frame
  state.clickActive = Boolean(atLiveTail && state.click && state.click.kind !== "none" && state.click.decisionId === state.pendingDecision.decision_id && !state.submitting && !state.ff.on);
  const clickSig = state.clickActive ? JSON.stringify([state.click.decisionId, state.selectedOptions]) : "";
  const table = $("table");
  if (!frame) {
    state.seatKeys = [];
    state.combatPreview = null;
    if (typeof renderCombatPreview === "function") renderCombatPreview(null);
    if ($("table-mode-bar")) $("table-mode-bar").hidden = true;
    if ($("replay-timeline")) $("replay-timeline").hidden = true;
    if (typeof renderPhaseBar === "function") renderPhaseBar(null, false);
    if (typeof renderDecisionBar === "function") renderDecisionBar(null, false);
    if (state.running) {
      const busy = typeof syncEngineStartBusy === "function" ? syncEngineStartBusy(true) : null;
      if (busy) {
        if (table.firstElementChild !== busy.el || table.children.length !== 1) {
          table.replaceChildren(busy.el);
        }
      } else {
        table.replaceChildren(h("div", { class: "empty" }, "Die Engine startet und mischt die Decks. Gleich geht es los."));
      }
    } else {
      if (typeof syncEngineStartBusy === "function") syncEngineStartBusy(false);
      table.textContent = "";
      if (state.result && state.result.status !== "finished") {
        table.append(buildResultErrorCard(state.result));
      } else {
        table.append(h("div", { class: "empty" }, `Diese Partie hat keine Entscheidung aufgezeichnet. ${endText()}`));
      }
    }
    $("where").textContent = "";
    return;
  }
  if (typeof syncEngineStartBusy === "function") syncEngineStartBusy(false);
  if (state.focusSeat !== null && !frame.players.some((p) => p.seat === state.focusSeat)) {
    state.focusSeat = null;
  }
  if (typeof StudioBoardUX !== "undefined" && StudioBoardUX.gridModeClass) {
    table.className = StudioBoardUX.gridModeClass(frame.players.length, state.focusSeat).join(" ");
  } else if (table.classList && typeof table.classList.toggle === "function") {
    table.classList.toggle("one", frame.players.length <= 1);
  } else {
    table.className = frame.players.length <= 1 ? "one" : "";
  }
  const modeBar = $("table-mode-bar");
  if (modeBar) {
    modeBar.textContent = "";
    if (state.focusSeat !== null) {
      modeBar.append(
        h("span", null, "Fokus-Ansicht: ", h("b", { class: `s${state.focusSeat}` }, seatName(state.focusSeat)), ` · ${seatLabel(state.focusSeat)}`),
        h("button", { type: "button", class: "seat-focus-btn", onclick: () => toggleFocusSeat(null) }, "⊞ Zurück zum Raster (Esc)")
      );
      modeBar.hidden = false;
    } else {
      modeBar.hidden = true;
    }
  }
  const finished = state.index === state.frames.length - 1 && !state.running;
  const banner = finished ? `banner:${JSON.stringify(state.result)}` : "";
  const humanPendingSeat = state.interactive && state.pendingDecision ? state.pendingDecision.seat : null;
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
  const keys = frame.players.map((player) => JSON.stringify([player, frame.active_seat, frame.seat, humanPendingSeat, waitSeatSig, castingSig, frame.commanders, state.focusSeat, finished, clickSig, stagedSourcesSig, previewSig]));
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
  frame.players.forEach((player, position) => {
    if (state.seatKeys[position] === keys[position]) return;
    const panel = seatPanel(player, frame);
    const old = table.children[position + offset];
    if (old) old.replaceWith(panel); else table.append(panel);
  });
  state.seatKeys = keys;

  const now = $("now"); now.textContent = "";
  const rawAskPrompt = typeof StudioPrompts !== "undefined" && StudioPrompts.localizePrompt
    ? StudioPrompts.localizePrompt(frame.prompt, frame.decision_class)
    : frame.prompt;
  const askSummary = [CLASSES[frame.decision_class] || frame.decision_class, rawAskPrompt, frame.source ? `Quelle: ${frame.source}` : null, `${frame.options} Möglichkeiten`].filter(Boolean).join(" · ");
  const askNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, askSummary)
    : [askSummary];
  const whatText = atLiveTail ? "Wartet auf deine Entscheidung" : answer(frame);
  const whatNodes = typeof StudioPrompts !== "undefined" && StudioPrompts.renderRichGameText
    ? StudioPrompts.renderRichGameText(h, whatText)
    : [whatText];
  now.append(
    h("div", { class: "who" }, h("span", { class: `s${frame.seat}` }, seatName(frame.seat)), ` · ${seatLabel(frame.seat)}`),
    h("div", { class: "what" }, ...whatNodes),
    h("div", { class: "ask" }, ...askNodes),
    h("div", { class: "hint" }, "Der Spielstand zeigt den Tisch zum Zeitpunkt der Frage; das Ergebnis der gewählten Aktion wird im nächsten Schritt sichtbar."));
  renderOwnCombat(frame, atLiveTail);
  if (typeof renderCombatPreview === "function") renderCombatPreview(state.combatPreview);
  renderStackRail(frame, atLiveTail);
  const actor = frame.players.find((player) => player.seat === frame.seat);
  const handOwner = actor && Array.isArray(actor.hand)
    ? actor
    : (state.interactive && state.humanSeats.length
        ? frame.players.find((player) => state.humanSeats.includes(player.seat) && Array.isArray(player.hand)) || actor
        : actor);
  const handSeat = handOwner ? handOwner.seat : frame.seat;
  const revealedNote = state.handsRevealed && !state.humanSeats.includes(handSeat) ? " (nach Spielende aufgedeckt)" : "";
  if (typeof renderHandDock === "function") {
    renderHandDock(handOwner, handSeat, revealedNote, frame, atLiveTail);
  } else {
    $("hand-title").textContent = `Hand von ${seatName(handSeat)}${revealedNote}`;
    const hand = $("hand"); hand.textContent = "";
    if (handOwner && handOwner.hand && handOwner.hand.length) handOwner.hand.forEach((name, at) => hand.append(cardTile(name, { small: !state.humanSeats.includes(handSeat), objectId: (handOwner.hand_ids || [])[at] })));
    else hand.append(h("span", { class: "muted" }, handOwner && handOwner.hand ? "leer" : "nicht sichtbar"));
  }

  $("position").value = String(state.index);
  const phase = frame.phase ? (STEPS[frame.step] || PHASES[frame.phase] || frame.phase) : "Spielbeginn";
  const resultSkipped = state.result && state.result.forced_decisions_skipped;
  const skippedCount = (typeof resultSkipped === "number" && Number.isFinite(resultSkipped) && resultSkipped >= 0)
    ? resultSkipped
    : (typeof state.forcedPasses === "number" && Number.isFinite(state.forcedPasses) && state.forcedPasses >= 0 ? state.forcedPasses : 0);
  const skippedSuffix = skippedCount > 0 ? ` (+ ${skippedCount} erzwungene Pässe)` : "";
  const decisionPosText = atLiveTail
    ? `Entscheidung ${frame.n} (Live)`
    : `Entscheidung ${frame.n} von ${state.frames.length}`;
  $("where").textContent = `Zug ${frame.turn ?? "?"} · ${phase} · ${decisionPosText}${skippedSuffix}${state.running ? " (Partie läuft noch)" : ""}`;
  // a graveyard or exile list that is open follows the decision (targets in it are clickable)
  const openKey = $("modal").hidden ? "" : ($("modal-box").dataset.zone || "");
  if (openKey && $("modal-box").dataset.sig !== clickSig) {
    const [openSeat, openName] = openKey.split(":");
    const owner = frame.players.find((player) => player.seat === Number(openSeat));
    if (owner) { showZone(owner, openName); $("modal-box").dataset.sig = clickSig; }
  }
  drawBlockLinks();
  if (typeof renderPhaseBar === "function") renderPhaseBar(frame, atLiveTail);
  if (typeof renderDecisionBar === "function") renderDecisionBar(frame, atLiveTail);
  if (typeof renderReplayTimeline === "function") renderReplayTimeline();
  for (const line of document.querySelectorAll("#log .here")) line.classList.remove("here");
  const line = lineFor(state.index);
  if (line) {
    line.classList.add("here");
    const logEl = $("log");
    const closedGroup = line.closest ? line.closest("details.log-group-tile:not([open])") : null;
    const targetEl = closedGroup || line;
    if (logEl && typeof targetEl.offsetTop === "number" && typeof logEl.clientHeight === "number") {
      const baseTop = typeof logEl.offsetTop === "number" && targetEl.offsetParent !== logEl ? logEl.offsetTop : 0;
      logEl.scrollTop = Math.max(0, (targetEl.offsetTop - baseTop) - Math.round(logEl.clientHeight / 3));
    }
  }
}
function endText() {
  const result = state.result || {};
  if (result.status !== "finished") {
    if (result.game_reached_engine_end === true && result.shutdown_disposition) {
      const base = `Partie zu Ende gespielt, Engine-Prozess endete nicht sauber (${result.shutdown_disposition}), Ergebnis nicht gewertet.`;
      const uncredited = Array.isArray(result.uncredited_winner_seats) ? result.uncredited_winner_seats : [];
      return uncredited.length
        ? `${base} (Engine-Sieger, nicht gewertet: ${uncredited.map((seat) => `${seatName(seat)} (${seatLabel(seat)})`).join(", ")})`
        : base;
    }
    const rawMsg = result.failure_message ? String(result.failure_message) : "";
    const rawClass = result.failure_class ? String(result.failure_class) : "";
    if (rawMsg.includes("DECISION_TIMEOUT") || rawClass === "DECISION_TIMEOUT") {
      return "Die Partie wurde beendet: die Engine hat ein Entscheidungslimit gemeldet. Im Studio gibt es kein Zeitlimit; bitte die Partie neu starten.";
    }
    if (rawMsg === "abgebrochen") return "Die Partie wurde nicht zu Ende gespielt (abgebrochen).";
    if (typeof StudioUI !== "undefined" && StudioUI.classifyError && (rawClass || rawMsg)) {
      const info = StudioUI.classifyError(result, { context: "game" });
      return `${info.title}: ${info.sentence}`;
    }
    const reason = rawMsg || rawClass || "abgebrochen";
    return `Die Partie wurde nicht zu Ende gespielt (${reason}).`;
  }
  const winners = result.winner_seats || [];
  return winners.length ? `Partie beendet. Sieger: ${winners.map((seat) => `${seatName(seat)} (${seatLabel(seat)})`).join(", ")}` : "Partie beendet ohne Sieger.";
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
        title: `${info.cardName} vergrößern`,
        "aria-label": `${info.cardName} vergrößern`,
        onclick: (event) => { event.stopPropagation(); showCardZoom(info.cardName, { zoneLabel: "Verlauf" }); }
      }, `🃏 ${info.cardName}`)
    : null;
  const mainRow = h("div", {
    class: "log-tile-main",
    title: info.fullText,
    onclick: (event) => {
      if (event.shiftKey) return;
      if (StudioReplay.isReplayAvailable(state)) { setPlaying(false); go(index); return; }
      if (info.cardName && typeof showCardZoom === "function") showCardZoom(info.cardName, { zoneLabel: "Verlauf" });
    }
  },
    h("span", { class: "log-icon", "aria-hidden": "true" }, info.icon),
    h("span", { class: `tag s${frame.seat}` }, `S${(frame.seat ?? 0) + 1}`),
    h("span", { class: "log-short" }, ...shortNodes),
    cardBtn);
  const detailBox = info.hasExtraDetail
    ? h("details", { class: "log-detail" },
        h("summary", null, "Volltext / Regeldetails anzeigen"),
        h("div", { class: "log-detail-body" }, ...fullNodes, info.promptText ? ` (${info.promptText})` : ""))
    : null;
  const el = h("div", {
    class: "line log-tile",
    "data-log-kind": info.kind,
    "data-card-name": info.cardName || ""
  }, mainRow, detailBox);
  if (info.cardName && typeof bindCardZoom === "function") bindCardZoom(el, info.cardName, () => ({ zoneLabel: "Verlauf" }));
  return el;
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
      log.append(h("div", { class: "line turn" }, `Zug ${frame.turn}: `, h("span", { class: `s${frame.active_seat}` }, `${seatName(frame.active_seat)} · ${seatLabel(frame.active_seat)}`)));
    }
    if (before) {
      for (const player of frame.players) {
        const old = before.players.find((entry) => entry.seat === player.seat);
        if (!old) continue;
        if (old.life !== player.life && old.life !== null && player.life !== null) {
          breakRun();
          const shownOld = old.lost && old.life < 0 ? 0 : old.life;
          const shownNew = player.lost && player.life < 0 ? 0 : player.life;
          log.append(h("div", { class: "line event" }, `${seatName(player.seat)}: Leben ${shownOld} auf ${shownNew}`));
        }
        if (!old.lost && player.lost) {
          breakRun();
          log.append(h("div", { class: "line event" }, `${seatName(player.seat)} scheidet aus`));
        }
      }
    }
    if (isMinor(frame)) continue;
    const ansText = answer(frame);
    if (typeof StudioBoardUX === "undefined" || !StudioBoardUX.classifyLogEntry) {
      const el = h("div", { class: "line", onclick: () => { if (!StudioReplay.isReplayAvailable(state)) return; setPlaying(false); go(index); } }, h("span", { class: `tag s${frame.seat}` }, `S${(frame.seat ?? 0) + 1}`), ansText);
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
              onclick: (event) => { event.stopPropagation(); showCardZoom(info.cardName, { zoneLabel: "Verlauf" }); }
            }, `🃏 ${info.cardName}`)
          : null;
        const detailsEl = h("details", { class: "log-group-tile", "data-collapse-count": String(activeRun.items.length) },
          h("summary", null,
            h("span", { class: "log-icon", "aria-hidden": "true" }, info.icon),
            h("span", { class: `tag s${frame.seat}` }, `S${(frame.seat ?? 0) + 1}`),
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
      for (const entry of turns) select.append(h("option", { value: String(entry.turn) }, `Zug ${entry.turn}`));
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
function go(index) { state.index = Math.max(0, Math.min(state.frames.length - 1, index)); render(); }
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
      milestones.push({ index: i, label: `Zug ${f.turn}`, kind: "turn" });
    }
    for (const p of f.players || []) {
      if (p && p.lost && !lostSeen.has(p.seat)) {
        lostSeen.add(p.seat);
        milestones.push({ index: i, label: `💀 ${seatName(p.seat)} ausgeschieden`, kind: "elim" });
      }
    }
  }
  if (!milestones.length) {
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
  tl.append(h("span", { class: "muted" }, "Zeitleiste:"));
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
  $("play").textContent = active ? "⏸ Anhalten" : "▶ Abspielen";
  clearTimeout(state.timer);
  if (active) tick();
}
function tick() {
  if (!state.playing || !StudioReplay.isReplayAvailable(state)) { setPlaying(false); return; }
  if (state.index >= state.frames.length - 1) {
    // a running AI game keeps playing as frames arrive; a finished one stops at its end
    if (!state.running) { setPlaying(false); return; }
  } else step(1);
  state.timer = setTimeout(tick, Number($("speed").value));
}

// ---- loading -------------------------------------------------------------------------------
async function ensureCardFacts(names) {
  const missing = [...new Set(names)].filter((name) => name && name !== "(verdeckt)" && !(name in state.facts));
  if (!missing.length) return;
  try { Object.assign(state.facts, await api("/api/public-cards", "POST", { names: missing.slice(0, 2000) })); } catch (error) { /* without card data the board is shown unsorted */ }
  for (const name of missing) if (!(name in state.facts)) state.facts[name] = null;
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
  Object.assign(state, { frames: [], lines: [], logRuns: [], seatKeys: [] });
  $("log").textContent = ""; $("table").textContent = ""; delete $("table").dataset.banner;
}
async function loadMoreOnce(hold, prefetched) {
  let added = false;
  const gameId = state.gameId;
  let holdThis = Boolean(hold) && state.foreground === 0;
  let ready = prefetched || null;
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
      state.handsRevealed = true;
      resetFrames();
      added = true;
      continue;
    }
    if (page.frames.length && page.start !== requestedStart) continue; // stale page: ask again
    state.header = page.header;
    state.cohortRecord = { cohort: page.cohort, played_seats: page.played_seats, table_size: page.table_size };
    renderCohortPill();
    state.result = page.result;
    state.running = page.running;
    state.revision = state.interactive ? StudioFollow.parseRevision(page) : null;
    const rawForced = page.forced_passes_answered_by_engine;
    if (typeof rawForced === "number" && Number.isFinite(rawForced) && rawForced >= 0) {
      state.forcedPasses = rawForced;
    } else if (rawForced === null || !state.interactive) {
      state.forcedPasses = null;
    }
    if (state.interactive) {
      state.humanSeats = Array.isArray(page.human_seats) ? page.human_seats : [];
      adoptPendingDecision(page.pending_decision || null);
      if (typeof ensureCardFacts === "function" && typeof collectPilotStateCardNames === "function" && page.pending_decision && page.pending_decision.pilot_state) {
        await ensureCardFacts(collectPilotStateCardNames(page.pending_decision.pilot_state));
        if (state.gameId !== gameId) return false;
      }
      state.canConcede = Boolean(page.can_concede);
      state.concededSeats = Array.isArray(page.conceded_seats) ? page.conceded_seats : [];
      state.eliminatedSeats = Array.isArray(page.eliminated_seats) ? page.eliminated_seats : [];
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
    if (page.frames.length) {
      const from = state.frames.length;
      state.frames.push(...page.frames);
      await loadFacts(from);
      if (state.gameId !== gameId) return false;
      appendLog(from);
      added = true;
    }
    if (state.frames.length >= page.total) break;
  }
  state.index = Math.max(0, Math.min(state.index, state.frames.length - 1));
  $("position").max = String(Math.max(0, state.frames.length - 1));
  return added;
}
async function openGame(gameId) {
  if (typeof syncEngineStartBusy === "function") syncEngineStartBusy(false);
  setPlaying(false); clearTimeout(state.poll); abortHeldRequest(); state.followGen += 1;
  const listed = state.games.find((entry) => entry.game_id === gameId);
  const listedInteractive = Boolean(listed && listed.header && Array.isArray(listed.header.human_seats) && listed.header.human_seats.length);
  Object.assign(state, { gameId, cohortRecord: null, focusSeat: null, frames: [], lines: [], logRuns: [], logQuery: "", index: 0, seatKeys: [], header: null, result: null, postgame: null, postgameGameId: null, postgameLoadingFor: null, postgameFailedFor: null, interactive: listedInteractive, humanSeats: [], pendingDecision: null, pendingDecisionId: null, selectedOptions: [], orderList: [], submitting: false, canConcede: false, concededSeats: [], eliminatedSeats: [], concedePendingDecision: false, conceding: false, handsRevealed: false, forcedPasses: null, autoPassAttempt: null, lastOwnPriority: null, stagedHand: null, autoPayPlan: null, autoPayAttempt: null, attackPlan: null, attackPlanAttempt: null, fanOpen: [], fanCollapsed: [], keepStageOnCancel: false, pollFailures: 0, revision: null, ownCombat: StudioPlayP1a.emptyCombatLedger(), combatPreview: null, ff: { on: false, label: "", startTurn: null, stopOnOpponentStack: true } });
  if ($("postgame-sheet")) { $("postgame-sheet").hidden = true; $("postgame-sheet").textContent = ""; if ($("postgame-sheet").dataset) delete $("postgame-sheet").dataset.gameId; }
  if ($("log-search")) $("log-search").value = "";
  if ($("table-mode-bar")) $("table-mode-bar").hidden = true;
  ffStatus(""); showConnectionLost(0, ""); renderCohortPill();
  $("log").textContent = ""; $("table").textContent = ""; delete $("table").dataset.banner;
  await loadMore();
  const header = state.header || {};
  const jarShort = header.bridge_jar_sha256 ? String(header.bridge_jar_sha256).slice(0, 12) : "–";
  const epochLabel = header.covered_by_sealed_epoch ? "versiegelt" : (header.bridge_qualification_state || "unbekannt");
  // The same reading as the pill (the server's cohort), so the two statements never differ.
  const cohort = StudioCohort.cohortOf(state.cohortRecord);
  const modeLabel = cohort === StudioCohort.PLAYED ? "Mensch gegen KI" : cohort === StudioCohort.SIMULATED ? `KI: ${header.pilot || "?"}` : "Herkunft unbekannt";
  const seedLabel = header.seed !== undefined && header.seed !== null ? `Seed ${header.seed}` : "Seed unbekannt";
  $("game-info").textContent = `${seedLabel} · Regeln: XMage ${String(header.engine_commit || "").slice(0, 10) || "–"} · Bridge-JAR: ${jarShort} · Epoche: ${epochLabel} · ${modeLabel} · begonnen ${header.started_at || "–"}`;
  $("table").classList.toggle("one", (header.seats || []).length <= 1);
  if (state.interactive && state.frames.length) state.index = state.frames.length - 1;
  render();
  follow();
  // The session takes the speed control value when the game opens.
  if (state.interactive && state.running) setAiDelay(Number($("speed").value));
}
const POLL_FAILURES_BEFORE_BANNER = 2;
function showConnectionLost(failures, detail) {
  const banner = $("conn-status");
  if (!banner) return;
  banner.hidden = failures < POLL_FAILURES_BEFORE_BANNER;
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
        "Verbindung zum Studio unterbrochen. Die Seite versucht es automatisch weiter — ob die Partie weiterläuft, ist unbekannt."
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
        }, "Erneut versuchen"),
        h("button", {
          type: "button",
          onclick: async () => {
            try {
              await listGames(state.gameId);
              const sel = $("game-select");
              if (sel) sel.focus();
            } catch (error) {
              toast(`Spieleliste nicht erreichbar: ${formatPlayError(error)}`);
            }
          },
        }, "Zur Spieleliste")
      ),
      safeDetail
        ? h("details", { class: "conn-status-details" },
            h("summary", {}, "Technische Details"),
            h("span", {}, `${failures} Abfragen fehlgeschlagen: ${safeDetail}`))
        : null
    )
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
      toast("Die Partie existiert nicht mehr (gelöscht).");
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
    if (added && atEnd && !state.playing) go(Math.max(0, state.frames.length - 1));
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
  const cohortMark = StudioCohort.mark(game);
  const res = game.result || {};
  const reachedEnd = Boolean(game.game_reached_engine_end || res.game_reached_engine_end);
  const shutdownDisp = game.shutdown_disposition || res.shutdown_disposition || "";
  const finished = res.status === "finished" || game.status === "finished";
  const hasFailureReason = Boolean(res.failure_class || (res.failure_message && res.failure_message !== "abgebrochen"));
  let end = "abgebrochen";
  if (game.running) {
    end = "läuft";
  } else if (finished) {
    end = `Sieger ${(res.winner_seats || []).map(seatName).join(", ") || "keiner"}`;
  } else if (reachedEnd && shutdownDisp) {
    end = `nicht gewertet (${shutdownDisp})`;
  } else if (hasFailureReason) {
    const label = (typeof StudioUI !== "undefined" && StudioUI.mapFailureReason)
      ? StudioUI.mapFailureReason(res.failure_class || res.failure_message)
      : String(res.failure_class || "Fehler");
    end = `fehlgeschlagen (${label})`;
  }
  const skipped = Number(res.forced_decisions_skipped || 0);
  const skippedPart = skipped > 0 ? ` (+ ${skipped} erzwungene Pässe)` : "";
  const parts = [
    seats || (res.failure_class === "start_failed" ? "Start fehlgeschlagen" : game.game_id || "Partie"),
    hdr.seed !== undefined && hdr.seed !== null ? `Seed ${hdr.seed}` : null,
    `${game.frames ?? 0} Entscheidungen${skippedPart}`,
    end,
  ].filter(Boolean);
  return `${cohortMark ? `[${cohortMark.cohort === StudioCohort.PLAYED ? "Mensch" : cohortMark.text}] ` : ""}${parts.join(" · ")}`;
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

function buildOpponentSelect(precons, revisions) {
  const groups = [
    h("optgroup", { label: "Precons" },
      (precons || []).map((deck) => h("option", { value: deck.deck_id }, `${deck.commanders.join(" + ")} · ${deck.name} ${deck.year}`)))
  ];
  if (Array.isArray(revisions) && revisions.length) {
    groups.push(
      h("optgroup", { label: "Eigene Deck-Stände" },
        revisions.map((entry) => h("option", { value: entry.id }, entry.label)))
    );
  }
  return h("select", { class: "opp-deck" }, ...groups);
}

async function rematchLastTable() {
  const saved = readLastTable();
  if (!saved) { syncRematchButton(); await newGame(); return; }
  const btn = $("rematch-btn");
  if (btn) btn.disabled = true;
  try {
    const table = await api("/api/table");
    if (!table || !table.engine || !table.engine.ready) {
      await newGame();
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
      await newGame();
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
    const made = await api("/api/games", "POST", body);
    writeLastTable({
      revision_id: saved.revision_id,
      human: Boolean(saved.human),
      count: oppList.length,
      opponents: oppList,
      ownStyle: ownStyleVal,
      oppStyles: oppStyleVals,
    });
    await listGames(made.game_id);
    if (!made.interactive) setPlaying(true);
  } catch (error) {
    toast(`Nochmal fehlgeschlagen: ${formatPlayError(error)}`);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function newGame(wantedRevision) {
  let table;
  try { table = await api("/api/table"); } catch (error) { toast(`Fehler: ${error.message}`); return; }
  finishConfirmModal(false);
  const box = $("modal-box"); box.textContent = ""; box.className = "plain"; box.dataset.zone = "";
  const close = h("button", { type: "button", onclick: () => { $("modal").hidden = true; } }, "Schließen");
  box.append(h("h2", null, "Neue Partie"));
  $("modal").hidden = false;
  if (!table.engine.ready) {
    box.append(h("p", null, "Die Regel-Engine ist auf diesem Rechner noch nicht eingerichtet."), h("p", { class: "muted" }, table.engine.reason), h("p", null, close));
    return;
  }
  const revisions = table.decks.flatMap((deck) => deck.branches.map((branch) => ({ id: branch.revision_id, label: `${deck.name} · ${branch.branch} (${branch.cards} Karten)`, cards: branch.cards })));
  if (!revisions.length) { box.append(h("p", null, "Es gibt noch kein gespeichertes Deck. Speichere zuerst im Deckbau einen Stand."), h("p", null, close)); return; }
  const savedTable = readLastTable();
  const own = h("select", null, revisions.map((entry) => h("option", { value: entry.id }, entry.label)));
  const hasWanted = typeof wantedRevision === "string" && wantedRevision.length > 0;
  const preselected = hasWanted && revisions.some((entry) => entry.id === wantedRevision);
  if (preselected) {
    own.value = wantedRevision;
  } else if (!hasWanted && savedTable && revisions.some((entry) => entry.id === savedTable.revision_id)) {
    own.value = savedTable.revision_id;
  } else if (!own.value && revisions.length) {
    own.value = revisions[0].id;
  }
  const styleOptions = () => [
    h("option", { value: "0.0" }, "0.0 · Aggressiv"),
    h("option", { value: "0.25" }, "0.25 · Druckvoll"),
    h("option", { value: "0.5", selected: true }, "0.50 · Ausgeglichen"),
    h("option", { value: "0.75" }, "0.75 · Defensiv"),
    h("option", { value: "1.0" }, "1.00 · Kontrollierend")
  ];
  const ownStyle = h("select", { class: "style-pick" }, ...styleOptions());
  ownStyle.value = (savedTable && savedTable.ownStyle !== undefined) ? normalizeStyleOption(savedTable.ownStyle) : "0.5";
  const humanPlay = h("input", { type: "checkbox" });
  if (savedTable && typeof savedTable.human === "boolean") humanPlay.checked = savedTable.human;
  ownStyle.disabled = humanPlay.checked;
  // Owner decision 2026-11-17: in PLAY nobody has a time limit and no timeout ends the game.
  const timeoutNote = h("p", { class: "muted", hidden: !humanPlay.checked }, "Kein Zeitlimit: Die Partie wartet unbegrenzt auf deine Entscheidung.");
  const count = h("select", null);
  const sizeNote = h("p", { class: "muted", hidden: true });
  const offeredCounts = () => (humanPlay.checked ? OPPONENT_COUNTS_PLAY : OPPONENT_COUNTS_AI);
  // The sizes of the current lock; a table above it is not offered and the note says why. Six seats
  // are recorded and can be replayed from the frames, but the semantic replay proof (tape) stops at five.
  const fillCounts = (preferredCount = null) => {
    const counts = offeredCounts();
    const wanted = Number.isInteger(preferredCount) ? preferredCount : (Number(count.value) || 3);
    count.textContent = "";
    for (const n of counts) count.append(h("option", { value: String(n) }, `${n + 1} Spieler`));
    count.value = String(counts.includes(wanted) ? wanted : counts[counts.length - 1]);
    const lines = [];
    const topOffered = counts[counts.length - 1] + 1; // players at the biggest offered table
    if (topOffered < OPPONENT_COUNTS_MAX + 1) lines.push(`${topOffered + 1 === OPPONENT_COUNTS_MAX + 1 ? "6" : `${topOffered + 1} bis 6`} Spieler sind noch nicht freigegeben (Owner-Entscheid); der Server lehnt sie ab.`);
    if (Number(count.value) === OPPONENT_COUNTS_MAX) lines.push("6 Spieler: Die Partie wird aufgezeichnet und lässt sich nachspielen. Einen Replay-Nachweis (Semantik-Replay) gibt es bisher nur bis 5 Sitze.");
    sizeNote.textContent = lines.join(" ");
    sizeNote.hidden = lines.length === 0;
  };
  const seats = h("div", { class: "seat-picks" });
  const validOppIds = new Set([...table.opponents.map((deck) => deck.deck_id), ...revisions.map((entry) => entry.id)]);
  const pickUnusedOpponent = (used) => {
    const unusedPrecons = table.opponents.filter((deck) => !used.has(deck.deck_id));
    if (unusedPrecons.length) return unusedPrecons[Math.floor(Math.random() * unusedPrecons.length)].deck_id;
    const unusedRevs = revisions.filter((entry) => !used.has(entry.id));
    if (unusedRevs.length) return unusedRevs[Math.floor(Math.random() * unusedRevs.length)].id;
    return table.opponents[0] ? table.opponents[0].deck_id : revisions[0].id;
  };
  const fill = (initialOpponents = null, initialOppStyles = null) => {
    const chosen = Array.isArray(initialOpponents) ? initialOpponents : [...seats.querySelectorAll(".opp-deck")].map((el) => el.value);
    const chosenStyles = Array.isArray(initialOppStyles) ? initialOppStyles : [...seats.querySelectorAll(".opp-style")].map((el) => el.value);
    seats.textContent = "";
    const used = new Set();
    for (let index = 0; index < Number(count.value); index += 1) {
      let value = chosen[index];
      if (!value || !validOppIds.has(value) || used.has(value)) value = pickUnusedOpponent(used);
      used.add(value);
      const select = buildOpponentSelect(table.opponents, revisions);
      select.value = value;
      const sSelect = h("select", { class: "opp-style style-pick" }, ...styleOptions());
      if (chosenStyles[index] !== undefined) sSelect.value = normalizeStyleOption(chosenStyles[index]);
      seats.append(h("label", null, `Sitz ${index + 2} (KI) `, select, " Stil ", sSelect));
    }
  };
  const initialCount = savedTable && Number.isInteger(savedTable.count) ? savedTable.count : null;
  fillCounts(initialCount);
  fill(savedTable ? savedTable.opponents : null, savedTable ? savedTable.oppStyles : null);
  count.addEventListener("change", () => { fillCounts(); fill(); });
  humanPlay.addEventListener("change", () => {
    ownStyle.disabled = humanPlay.checked;
    timeoutNote.hidden = !humanPlay.checked;
    fillCounts(); fill();
  });
  const applyPod = (preset) => {
    // never more seats than the current list offers (after a rollback of a lock a preset may name more)
    const offered = offeredCounts();
    const ids = preset.slice(0, offered[offered.length - 1]);
    if (!ids.length) return;
    count.value = String(ids.length);
    fillCounts();
    seats.textContent = "";
    ids.forEach((id, index) => {
      const select = buildOpponentSelect(table.opponents, revisions);
      select.value = id;
      const sSelect = h("select", { class: "opp-style style-pick" }, ...styleOptions());
      seats.append(h("label", null, `Sitz ${index + 2} (KI) `, select, " Stil ", sSelect));
    });
  };
  const podButtons = table.pods ? Object.entries(table.pods).map(([name, ids]) =>
    h("button", { type: "button", onclick: () => applyPod(ids) }, `Pod: ${name}`)) : [];
  const seed = h("input", { type: "number", min: "0", max: "2000000000", value: String(Math.floor(Math.random() * 1000000)) });
  const go = h("button", { type: "button", class: "primary" }, "Partie starten");
  const note = h("div", { class: "muted" });
  go.addEventListener("click", async () => {
    const opponents = [...seats.querySelectorAll(".opp-deck")].map((el) => el.value);
    const oppStyles = [...seats.querySelectorAll(".opp-style")].map((el) => Number(el.value));
    const seatStyles = [Number(ownStyle.value), ...oppStyles];
    if (new Set(opponents).size !== opponents.length) { note.textContent = "Jeder Sitz braucht ein anderes Deck."; return; }
    go.disabled = true; note.textContent = "Die Engine startet (gemessen ca. 6–10 Sekunden).";
    try {
      const body = {
        revision_id: own.value,
        opponent_ids: opponents,
        seed: Number(seed.value) || 0,
        style: Number(ownStyle.value),
        seat_styles: seatStyles
      };
      if (humanPlay.checked) {
        body.human_seats = [0];
        body.decision_timeout_seconds = 0; // explicit: unlimited, the bridge default of 120 s must not apply
        body.ai_delay_ms = Number($("speed").value);
      }
      const made = await api("/api/games", "POST", body);
      writeLastTable({
        revision_id: own.value,
        human: Boolean(humanPlay.checked),
        count: opponents.length,
        opponents,
        ownStyle: Number(ownStyle.value),
        oppStyles,
      });
      $("modal").hidden = true;
      await listGames(made.game_id);
      if (!made.interactive) setPlaying(true);
    } catch (error) {
      note.replaceChildren(
        typeof StudioUI !== "undefined" && StudioUI.renderErrorCard
          ? StudioUI.renderErrorCard(StudioUI.classifyError(error, { context: "start" }), {
              build: () => { location.href = "index.html"; },
              retry: () => { go.click(); },
            })
          : `Start nicht möglich: ${formatPlayError(error)}`
      );
      go.disabled = false;
    }
  });
  const qual = table.engine && table.engine.bridge_qualification;
  const qualNotice = qual && qual.status && !qual.covered_by_sealed_epoch
    ? [h("p", { class: "pill warn inline-warn", title: qual.reason || "" }, `${qual.status} · nicht durch versiegelte Epoche abgedeckt`)]
    : [];
  box.append(
    h("p", { class: "muted" }, `XMage entscheidet jede Regel (${table.engine && table.engine.pin ? table.engine.pin.slice(0, 10) : "gepinnt"}). Du kannst Platz 1 selbst spielen oder alle Plätze von der KI führen lassen.`),
    ...(table.engine && table.engine.warning ? [h("p", { class: "pill warn inline-warn" }, table.engine.warning)] : []),
    ...qualNotice,
    h("div", { class: "form" },
      h("label", null, humanPlay, " Sitz 1 selbst spielen (Mensch)"),
      h("label", null, "Dein Deck auf Sitz 1 ", own, " Stil ", ownStyle),
      timeoutNote,
      h("label", null, "Tisch ", count),
      sizeNote,
      seats,
      h("div", { class: "actions" },
        h("button", { type: "button", onclick: () => { seats.textContent = ""; fill(); } }, "Andere Gegner würfeln"),
        ...podButtons),
      h("label", null, "Seed ", seed)),
    ...(typeof wantedRevision === "string" && !preselected ? [h("p", { class: "pill warn" }, "Der gewünschte Stand ist nicht mehr gespeichert. Bitte ein Deck wählen.")] : []),
    note, h("p", null, go, " ", close));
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
function openConfirmModal({ title, message, confirmLabel = "Bestätigen", cancelLabel = "Abbrechen", danger = false }) {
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
    state.lines = [];
    state.logRuns = [];
    state.focusSeat = null;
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
  for (const [delay, label] of SPEEDS) $("speed").append(h("option", { value: String(delay) }, label));
  $("speed").value = String(DEFAULT_AI_DELAY_MS);
  $("speed").title = "Pause before visible AI steps (forced steps and priority passes run without a pause)";
  $("speed").addEventListener("change", async () => {
    if (state.interactive && state.running && state.gameId) {
      try { await api(`/api/play/${encodeURIComponent(state.gameId)}/speed`, "POST", { ai_delay_ms: Number($("speed").value) }); } catch (error) { /* ignore speed update errors */ }
    }
  });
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
  $("game-select").addEventListener("change", () => openGame($("game-select").value));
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
      title: "Partie aufgeben?",
      message: "Möchtest du diese Partie wirklich aufgeben? Dein Sitz scheidet aus und du wechselst in den Zuschauer-Modus.",
      confirmLabel: "Partie aufgeben",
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
          ? "Aufgabe vorgemerkt — wirksam nach dieser offenen Entscheidung."
          : "Partie aufgegeben — du bist ausgeschieden (Zuschauer-Modus).",
        5000
      );
      render();
      await loadMore();
      render();
      refreshTitles();
    } catch (error) {
      toast(`Aufgeben fehlgeschlagen: ${formatPlayError(error)}`);
    } finally {
      state.conceding = false;
      render();
    }
  });
  $("delete-game").addEventListener("click", async () => {
    if (!state.gameId) return;
    const confirmed = await openConfirmModal({
      title: "Partie löschen?",
      message: `Soll die Partie „${state.gameId}“ wirklich dauerhaft gelöscht werden?`,
      confirmLabel: "Partie löschen",
      danger: true,
    });
    if (!confirmed) return;
    try {
      await api(`/api/games/${encodeURIComponent(state.gameId)}`, "DELETE");
      toast("Partie gelöscht.");
      const any = await listGames();
      if (!any) {
        $("table").classList.add("one");
        $("table").textContent = "";
        $("table").append(h("div", { class: "empty" },
          h("h2", null, "Noch keine Partie aufgezeichnet"),
          h("p", null, "Eine Partie wird von der Regel-Engine XMage gespielt, mit einer KI auf jedem Platz, und dabei mitgeschrieben. Starte eine mit „Neue Partie“.")));
      }
    } catch (error) {
      toast(`Fehler beim Löschen: ${formatPlayError(error)}`);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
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
      const zoomEl = target && target.closest ? target.closest("[data-zoom-name]") : null;
      if (zoomEl) {
        event.preventDefault();
        const entry = zoomMetaRegistry.get(zoomEl);
        showCardZoom(zoomEl.dataset.zoomName, entry ? entry.resolveMeta() : null);
        return;
      }
    }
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
      const objEl = node && node.closest ? node.closest("[data-object-id]") : null;
      if (objEl && objEl.dataset && objEl.dataset.objectId && state.click.objects[objEl.dataset.objectId]) {
        nextTarget = { type: "object", id: objEl.dataset.objectId };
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
  }, { passive: true });
  // A click on any decision control while a run is going stops the run (the click itself still works).
  document.addEventListener("click", (event) => {
    if (!state.ff.on || !event.target || !event.target.closest) return;
    if (event.target.closest("#pass-element")) return;
    if (event.target.closest("#human-decision, #decision-bar, #board-bar, #board-menu, .clickable, .hand-card, .seat-pick")) endFastForward("you clicked a decision control");
  }, true);
  document.addEventListener("click", (event) => {
    if (!$("board-menu").hidden && !event.target.closest("#board-menu, .clickable, .seat-pick")) closeBoardMenu(false);
  });
  $("table").addEventListener("scroll", () => { closeBoardMenu(false); drawBlockLinks(); }, { passive: true });
  if ($("side")) $("side").addEventListener("scroll", () => { closeBoardMenu(false); drawBlockLinks(); }, { passive: true });
  window.addEventListener("resize", () => { closeBoardMenu(false); drawBlockLinks(); });
  if ($("log-search")) {
    $("log-search").addEventListener("input", () => {
      state.logQuery = $("log-search").value || "";
      if (typeof filterLog === "function") filterLog();
    });
  }
  let any = false;
  try { any = await listGames(new URLSearchParams(location.search).get("partie") || new URLSearchParams(location.search).get("game")); } catch (error) { toast(`Partien konnten nicht geladen werden: ${error.message}`); return; }
  const query = new URLSearchParams(location.search);
  if (query.get("neu") === "1") {
    history.replaceState(null, "", location.pathname); // a reload must not reopen the dialog
    await newGame(query.get("revision") || "");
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
      h("h2", null, "Noch keine Partie aufgezeichnet"),
      h("p", null, "Eine Partie wird von der Regel-Engine XMage gespielt, mit einer KI auf jedem Platz, und dabei mitgeschrieben. Starte eine mit „Neue Partie“.")));
  }
}
start();
