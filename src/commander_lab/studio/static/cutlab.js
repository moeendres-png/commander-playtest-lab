"use strict";

const cutlabGerman = typeof StudioLocale !== "undefined" && StudioLocale.language === "de";
// Guided cut to exactly 100 cards (#1418): one suggestion after another (cut, reject, later),
// locks, role minimums as a visible, editable guardrail, a what-if swap, and the final list
// with its ADD/CUT patch. Suggestion order and deltas come from /api/cut-lab (measured figures
// only); the Owner's marks never change the order. Rendered from app.js (renderCutLab).

const CutLab = { deckKey: "", locked: new Set(), rejected: [], deferred: [], minimums: null, start: null, whatIf: null, lastKey: "", lastResult: null };

function cutLabStorageKey(deckKey) { return `studio.cutlab.${deckKey || "none"}`; }

function cutLabLoad(deckId) {
  if (CutLab.deckKey === deckId) return;
  CutLab.deckKey = deckId; CutLab.locked = new Set(); CutLab.rejected = []; CutLab.deferred = []; CutLab.minimums = null; CutLab.start = null; CutLab.whatIf = null;
  try {
    const saved = JSON.parse(localStorage.getItem(cutLabStorageKey(deckId)) || "null");
    if (saved && Array.isArray(saved.locked)) CutLab.locked = new Set(saved.locked);
    if (saved && saved.minimums && typeof saved.minimums === "object") CutLab.minimums = saved.minimums;
  } catch (error) { /* view setting only */ }
}

function cutLabSave() {
  try { localStorage.setItem(cutLabStorageKey(CutLab.deckKey), JSON.stringify({ locked: [...CutLab.locked], minimums: CutLab.minimums })); } catch (error) { /* view setting only */ }
}

function cutSigned(value) { return (Number(value) > 0 ? "+" : "") + StudioUI.num(value, 0); }

function cutDeltaList(h, item, deps) {
  const rows = [];
  if (item.curve_bucket !== null && item.curve_bucket !== undefined) rows.push((cutlabGerman ? `Kurve: Manawert ${item.curve_bucket === 7 ? "7+" : StudioUI.num(item.curve_bucket, 0)} −1` : `Curve: mana value ${item.curve_bucket === 7 ? "7+" : StudioUI.num(item.curve_bucket, 0)} −1`));
  if (item.lands_delta) rows.push((cutlabGerman ? `Länder ${cutSigned(item.lands_delta)}` : `Lands ${cutSigned(item.lands_delta)}`));
  const pips = Object.entries(item.pips_delta || {});
  if (pips.length) rows.push((cutlabGerman ? "Farbsymbole " : "Color symbols ") + pips.map(([colour, delta]) => `${colour} ${cutSigned(delta)}`).join(", "));
  for (const [role, change] of Object.entries(item.role_change || {})) {
    rows.push(`${deps.roleName(role)}: ${StudioUI.num(change.before, 0)} → ${StudioUI.num(change.after, 0)}` + (change.minimum !== null && change.minimum !== undefined ? (cutlabGerman ? ` (Mindestzahl ${StudioUI.num(change.minimum, 0)})` : ` (minimum ${StudioUI.num(change.minimum, 0)})`) : ""));
  }
  if (!Object.keys(item.role_change || {}).length) rows.push((cutlabGerman ? "keine Rolle bekannt" : "no known role"));
  return h("ul", { class: "cut-deltas" }, rows.map((text) => h("li", {}, text)));
}

function cutFreqText(item) {
  if (item.of === null || item.of === undefined) return (cutlabGerman ? "keine Quelldecks" : "no source decks");
  if (item.decks === null || item.decks === undefined) return (cutlabGerman ? `Häufigkeit unbekannt (kein Quelldeck nennt die Karte; Gruppe ${StudioUI.num(item.of, 0)} Decks)` : `Usage unknown (no source deck lists this card; group: ${StudioUI.num(item.of, 0)} decks)`);
  return (cutlabGerman ? `${StudioUI.num(item.decks, 0)} / ${StudioUI.num(item.of, 0)} Quelldecks` : `${StudioUI.num(item.decks, 0)} / ${StudioUI.num(item.of, 0)} source decks`) + (item.of ? ` (${StudioUI.num(100 * item.decks / item.of, 1)} %)` : "");
}

function cutLabMinimumsDefault(deps) {
  const reference = deps.reference() || {};
  const spans = reference.roles || {};
  const out = {};
  for (const [role, span] of Object.entries(spans)) if (span && typeof span.p25 === "number") out[role] = Math.floor(span.p25);
  return out;
}

function renderCutMinimums(h, deps, rerender) {
  const minimums = CutLab.minimums || {};
  const roles = Object.keys(minimums).sort((a, b) => deps.roleName(a).localeCompare(deps.roleName(b)));
  return h("details", { id: "cut-minimums" },
    h("summary", {}, (cutlabGerman ? `Rollen-Mindestzahlen (Leitplanke, ${StudioUI.num(roles.length, 0)} Rollen)` : `Role minimums (guardrail, ${StudioUI.num(roles.length, 0)} roles)`)),
    h("p", { class: "note" }, (cutlabGerman ? "Standard: unteres Quartil der Vergleichsgruppe, abgerundet. Ein Vorschlag, der eine Rolle darunter drückt, kommt später und sagt es. Rollen sind nicht für jede Karte bekannt." : "Default: the comparison group's lower quartile, rounded down. Suggestions that take a role below its minimum are shown later and explain why. Not every card has role data.")),
    h("div", { class: "table-wrap" }, h("table", {}, h("tbody", {}, roles.map((role) => h("tr", {},
      h("td", {}, deps.roleName(role)),
      h("td", {}, h("input", { type: "number", min: "0", max: "40", value: String(minimums[role]), "aria-label": (cutlabGerman ? `Mindestzahl ${deps.roleName(role)}` : `Minimum for ${deps.roleName(role)}`),
        onchange: (event) => { const value = Math.max(0, Math.min(40, parseInt(event.target.value, 10) || 0)); CutLab.minimums[role] = value; cutLabSave(); rerender(); } }))))))));
}

async function renderWhatIf(h, box, item, deps) {
  const commanders = new Set(deps.commanderIds());
  const candidates = deps.pool().filter((card) => !card.basic && card.available > 0 && !deps.inDeck(card.card_id) && !commanders.has(card.card_id));
  const listId = "cut-whatif-list";
  const input = h("input", { type: "search", list: listId, placeholder: (cutlabGerman ? "Karte aus dem Pool" : "Card from the pool"), "aria-label": (cutlabGerman ? "Karte für den Was-wäre-wenn-Tausch" : "Card for the what-if swap") });
  const out = h("div", { id: "cut-whatif-result" });
  const run = async () => {
    const card = candidates.find((entry) => entry.name === input.value);
    if (!card) { out.replaceChildren(h("p", { class: "muted" }, (cutlabGerman ? "Bitte eine freie Karte aus dem Pool wählen." : "Choose an available card from the pool."))); return; }
    out.replaceChildren(h("p", { class: "muted" }, (cutlabGerman ? "Wird berechnet …" : "Calculating …")));
    try {
      const diff = await deps.api("/api/cut-lab/what-if", "POST", { cards: deps.entries(), cut: item.card_id, add: card.card_id, cohort: deps.cohort() });
      const curve = Object.entries(diff.curve_deltas).filter(([, v]) => v.base !== v.target).map(([k, v]) => (cutlabGerman ? `MW ${k === "7" ? "7+" : k}: ${StudioUI.num(v.base, 0)} → ${StudioUI.num(v.target, 0)}` : `MV ${k === "7" ? "7+" : k}: ${StudioUI.num(v.base, 0)} → ${StudioUI.num(v.target, 0)}`));
      const roles = Object.entries(diff.role_deltas || {}).map(([role, v]) => `${deps.roleName(role)} ${StudioUI.num(v.base, 0)} → ${StudioUI.num(v.target, 0)}`);
      const colours = Object.entries(diff.colour_deltas || {}).filter(([, v]) => v.base_pips !== v.target_pips || v.base_sources !== v.target_sources).map(([c, v]) => (cutlabGerman ? `${c}: Symbole ${StudioUI.num(v.base_pips, 0)} → ${StudioUI.num(v.target_pips, 0)}, Land-Quellen ${StudioUI.num(v.base_sources, 0)} → ${StudioUI.num(v.target_sources, 0)}` : `${c}: symbols ${StudioUI.num(v.base_pips, 0)} → ${StudioUI.num(v.target_pips, 0)}, land sources ${StudioUI.num(v.base_sources, 0)} → ${StudioUI.num(v.target_sources, 0)}`));
      const added = diff.added[0];
      out.replaceChildren(
        h("ul", {},
          h("li", {}, (cutlabGerman ? "Kurve: " : "Curve: ") + (curve.join(" · ") || (cutlabGerman ? "unverändert" : "unchanged"))),
          h("li", {}, (cutlabGerman ? "Rollen: " : "Roles: ") + (roles.join(" · ") || (cutlabGerman ? "unverändert" : "unchanged"))),
          h("li", {}, (cutlabGerman ? "Farben: " : "Colors: ") + (colours.join(" · ") || (cutlabGerman ? "unverändert" : "unchanged"))),
          h("li", {}, `${card.name}: ` + cutFreqText(added || {}))),
        h("button", { type: "button", class: "primary", onclick: () => { deps.swap(item.card_id, card.card_id); } }, (cutlabGerman ? `Tausch übernehmen: ${item.name} raus, ${card.name} rein` : `Apply swap: ${item.name} raus, ${card.name} rein`)));
    } catch (error) { out.replaceChildren(h("p", { class: "warn" }, (cutlabGerman ? "Der Tausch konnte nicht berechnet werden." : "Could not calculate the swap."))); deps.fail(error); }
  };
  box.append(h("h4", {}, (cutlabGerman ? "Was, wenn stattdessen …" : "What if you swapped …")),
    h("datalist", { id: listId }, candidates.slice(0, 1500).map((card) => h("option", { value: card.name }))),
    h("div", { class: "actions" }, input, h("button", { type: "button", onclick: run }, (cutlabGerman ? "Zahlen zeigen" : "Show numbers"))), out);
}

async function renderCutLab(body, deps) {
  const { h } = deps;
  cutLabLoad(deps.deckId());
  if (CutLab.minimums === null) { CutLab.minimums = cutLabMinimumsDefault(deps); }
  const total = deps.total();
  if (CutLab.start === null && total > 100) CutLab.start = deps.entries();
  const rerender = () => deps.rerender();
  const box = h("div", { id: "cut-lab" });
  body.append(box);
  box.append(h("p", { id: "cut-counter", class: total === 100 ? "" : "warn" }, (cutlabGerman ? `${StudioUI.num(total, 0)} / 100 Karten` : `${StudioUI.num(total, 0)} / 100 cards`) + (total > 100 ? (cutlabGerman ? ` · noch ${StudioUI.num(total - 100, 0)} zu kürzen` : ` · ${StudioUI.num(total - 100, 0)} to cut`) : total < 100 ? (cutlabGerman ? ` · ${StudioUI.num(100 - total, 0)} fehlen` : ` · ${StudioUI.num(100 - total, 0)} missing`) : (cutlabGerman ? " · genau 100" : " · exactly 100"))));
  const basics = deps.deckCards().filter((card) => card.basic);
  if (basics.length) {
    box.append(h("p", { id: "cut-basics" }, (cutlabGerman ? "Standardländer: " : "Basic lands: "), ...basics.flatMap((card) => [
      `${card.name} ${StudioUI.num(deps.qty(card.card_id), 0)}× `,
      h("button", { type: "button", class: "small", "aria-label": `${card.name} −1`, onclick: () => { deps.remove(card); } }, "−"), " ",
      h("button", { type: "button", class: "small", "aria-label": `${card.name} +1`, onclick: () => { deps.add(card); } }, "+"), "  "])));
  }
  if (CutLab.locked.size) {
    box.append(h("p", { id: "cut-locked" }, (cutlabGerman ? `Gesperrt (${StudioUI.num(CutLab.locked.size, 0)}): ` : `Locked (${StudioUI.num(CutLab.locked.size, 0)}): `), ...[...CutLab.locked].flatMap((cardId, index) => {
      const card = deps.card(cardId);
      return [index ? ", " : "", card ? card.name : cardId, " ", h("button", { type: "button", class: "small", "aria-label": (cutlabGerman ? "Sperre lösen" : "Unlock"), onclick: () => { CutLab.locked.delete(cardId); cutLabSave(); rerender(); } }, "×")];
    })));
  }
  box.append(renderCutMinimums(h, deps, rerender));
  if (total === 100 && CutLab.start) {
    const token = deps.token();
    let finish;
    try {
      finish = await deps.api("/api/cut-lab/finish", "POST", { start: CutLab.start, cards: deps.entries() });
    } catch (error) { if (deps.isCurrent(token)) { box.append(h("p", { class: "warn" }, (cutlabGerman ? "Der Abschluss konnte nicht berechnet werden." : "Could not calculate the final list."))); deps.fail(error); } return; }
    if (!deps.isCurrent(token)) return;
    box.append(h("h3", {}, (cutlabGerman ? "Abschluss: genau 100 Karten" : "Final list: exactly 100 cards")),
      h("h4", {}, (cutlabGerman ? "Änderungen gegenüber dem Start (ADD/CUT)" : "Changes from the starting list (ADD/CUT)")), h("textarea", { id: "cut-patch", rows: "8", readonly: true }, finish.patch_text),
      h("h4", {}, (cutlabGerman ? "Liste" : "List")), h("textarea", { id: "cut-list", rows: "8", readonly: true }, finish.list_text),
      h("div", { class: "actions" },
        h("button", { type: "button", class: "primary", onclick: () => { deps.saveRevision(); } }, (cutlabGerman ? "Als Stand speichern" : "Save as revision")),
        h("button", { type: "button", onclick: () => { CutLab.start = null; CutLab.rejected = []; CutLab.deferred = []; rerender(); } }, (cutlabGerman ? "Neu beginnen" : "Start over"))));
    return;
  }
  if (total <= 100) {
    box.append(h("p", { class: "muted" }, (cutlabGerman ? "Das Kürzen beginnt, wenn die Liste mehr als 100 Karten hat." : "Cutting starts when the list has more than 100 cards.")));
    return;
  }
  const token = deps.token();
  const request = { cards: deps.entries(), locked: [...CutLab.locked], rejected: CutLab.rejected, deferred: CutLab.deferred, role_minimums: CutLab.minimums || {}, cohort: deps.cohort() };
  const requestKey = JSON.stringify(request);
  let result;
  if (requestKey === CutLab.lastKey && CutLab.lastResult) {
    result = CutLab.lastResult; // a re-render with the same list (e.g. after the draft was saved): no reload, no flicker
  } else {
    try {
      result = await deps.api("/api/cut-lab", "POST", request);
    } catch (error) { if (deps.isCurrent(token)) { box.append(h("p", { class: "warn" }, (cutlabGerman ? "Vorschläge konnten nicht berechnet werden." : "Could not calculate suggestions."))); deps.fail(error); } return; }
    CutLab.lastKey = requestKey; CutLab.lastResult = result;
  }
  if (!deps.isCurrent(token)) return;
  const item = result.suggestions[0];
  if (!item) {
    box.append(h("p", { id: "cut-none" }, (cutlabGerman ? "Kein Vorschlag übrig: alle Karten sind gesperrt, abgelehnt oder Standardländer." : "No suggestions left: all cards are locked, dismissed, or basic lands.")),
      h("button", { type: "button", onclick: () => { CutLab.rejected = []; CutLab.deferred = []; rerender(); } }, (cutlabGerman ? "Abgelehnte wieder vorschlagen" : "Bring back dismissed suggestions")));
    return;
  }
  const card = deps.card(item.card_id);
  const suggestion = h("div", { class: "sim-box", id: "cut-suggestion" },
    h("p", { class: "muted" }, (cutlabGerman ? `Vorschlag 1 von ${StudioUI.num(result.suggestions.length, 0)}` : `Suggestion 1 of ${StudioUI.num(result.suggestions.length, 0)}`) + (item.group === "unknown" ? (cutlabGerman ? " · Häufigkeit unbekannt" : " · usage unknown") : "") + (item.deferred ? (cutlabGerman ? " · zurückgestellt" : " · deferred") : "")),
    h("h3", {}, h("a", { href: "#", class: "nm", onclick: (event) => { event.preventDefault(); if (card) deps.openCard(card); } }, item.name), item.quantity > 1 ? (cutlabGerman ? ` (${StudioUI.num(item.quantity, 0)}× im Deck)` : ` (${StudioUI.num(item.quantity, 0)}× in the deck)`) : ""),
    h("p", {}, cutFreqText(item) + (result.cohort.small ? (cutlabGerman ? " · kleine Gruppe (unter 30)" : " · small group (under 30)") : "")),
    item.below_minimum.length ? h("p", { class: "warn" }, (cutlabGerman ? "Unter der Mindestzahl: " : "Below minimum: ") + item.below_minimum.map(deps.roleName).join(", ")) : "",
    item.combo_parts.length ? h("p", { class: "note" }, h("span", { class: "chip chip-static" }, (cutlabGerman ? "Kombo-Teil" : "combo piece")), " " + item.combo_parts.map((cards) => cards.join(" + ")).join(" · ")) : "",
    cutDeltaList(h, item, deps),
    h("p", { id: "cut-evidence", class: "muted" }, (cutlabGerman ? "Simulation (SIMULIERT, Reifegrad): " : "Simulation (SIMULATED, maturity): "), deckSeriesCardEvidence(deps.evidenceH || h)),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "primary", id: "cut-accept", onclick: () => { if (card) deps.remove(card); } }, (cutlabGerman ? "Kürzen" : "Cut")),
      h("button", { type: "button", id: "cut-reject", onclick: () => { CutLab.rejected.push(item.card_id); rerender(); } }, (cutlabGerman ? "Ablehnen" : "Dismiss")),
      h("button", { type: "button", id: "cut-defer", onclick: () => { CutLab.deferred = CutLab.deferred.filter((id) => id !== item.card_id).concat([item.card_id]); rerender(); } }, (cutlabGerman ? "Später" : "Later")),
      h("button", { type: "button", id: "cut-lock", onclick: () => { CutLab.locked.add(item.card_id); cutLabSave(); rerender(); } }, (cutlabGerman ? "Sperren" : "Lock"))));
  box.append(suggestion);
  await renderWhatIf(h, suggestion, item, deps);
  box.append(h("p", { class: "note" }, result.order));
}
